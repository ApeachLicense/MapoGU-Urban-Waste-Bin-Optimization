"""Download official bin inventories and Seoul's monthly population archives."""
import argparse
import csv
import hashlib
import io
import json
import math
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlencode
from zipfile import BadZipFile, ZipFile

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from src.settings import ROOT

KST = timezone(timedelta(hours=9))
SEOUL_FILES = "https://datafile.seoul.go.kr/bigfile/iot/inf/nio_download.do?useCache=false"
POPULATION_MONTHS = ("202609", "202610", "202611")
NATIONAL_DATASET = "https://www.data.go.kr/data/15129450/standard.do"


@dataclass(frozen=True)
class PublicFile:
    folder: str
    name: str
    dataset: str
    url: str
    period: str | None = None
    form: dict[str, str] | None = None
    archive_member: str = ".csv"
    expected_rows: int | None = None
    attachment_params: dict[str, str] | None = None


def seoul_file(folder, name, dataset_id, sequence, period):
    page = f"https://data.seoul.go.kr/dataList/{dataset_id}/S/1/datasetView.do"
    form = {"infId": dataset_id, "seqNo": "", "seq": sequence, "infSeq": "1"}
    return PublicFile(folder, name, page, SEOUL_FILES, period, form)


BIN_FILES = (
    PublicFile(
        "waste_bins", "mapo_bins_20260305.csv",
        "https://www.mapo.go.kr/site/main/openData/view?dataId=150",
        "https://www.mapo.go.kr/site/main/file/download/uu/08b0a6680410420c9f1815b20994e050",
        "2026-03-05",
    ),
    seoul_file("waste_bins", "seoul_bins_202511.xlsx", "OA-15069", "6", "2025-11"),
)
GRID_FILE = PublicFile(
    "population_grid", "seoul_grid_250m_epsg5179.zip",
    "https://data.seoul.go.kr/dataVisual/seoul/seoulStay.do", SEOUL_FILES,
    form={"infId": "DOWNLOAD", "infSeq": "4", "seqNo": "", "seq": "29"},
    archive_member=".shp",
)
SPATIAL_FILES = (
    seoul_file("bus_stops", "seoul_bus_stops_20261102.xlsx", "OA-15067", "60", "2026-11-02"),
    PublicFile(
        "mapo_spatial", "mapo_boundary_20251105.zip",
        "https://www.data.go.kr/data/15150317/fileData.do",
        "https://www.data.go.kr/cmm/cmm/fileDownload.do",
        "2025-11-05", archive_member=".shp",
        attachment_params={
            "atchFileId": "FILE_000000003514016", "fileDetailSn": "1",
            "dataNm": "서울특별시 마포구_원클릭도시정보 경계_20251105",
        },
    ),
    PublicFile(
        "mapo_spatial", "mapo_district_plans_20240909.zip",
        "https://www.data.go.kr/data/15136218/fileData.do",
        "https://www.data.go.kr/cmm/cmm/fileDownload.do",
        "2024-09-09", archive_member=".shp",
        attachment_params={
            "atchFileId": "FILE_000000003020208", "fileDetailSn": "1",
            "dataNm": "서울특별시 마포구_원클릭도시정보시스템 지구단위계획상세_20240909",
        },
    ),
)
POPULATION_FILES = {
    month: (
        seoul_file(
            "population_domestic", f"250_LOCAL_RESD_{month}.zip", "OA-22784", month[2:], month
        ),
        seoul_file(
            "population_short_term_foreign", f"250_FORN_TEMP_{month}.zip",
            "OA-22786", month[2:], month,
        ),
    )
    for month in POPULATION_MONTHS
}


def national_files():
    """Use the standard-data portal's public download metadata."""
    response = requests.get(
        "https://www.data.go.kr/download/columList.json",
        params={"pk": "15129450", "ext": "JSON"},
        headers={"Referer": NATIONAL_DATASET},
        timeout=(12, 60),
    )
    response.raise_for_status()
    metadata = response.json()
    table = metadata["tableVO"]
    total_rows = int(metadata["totalCount"])
    if total_rows < 1:
        raise ValueError("No rows in the national standard data")
    page_size = 10_000
    params = {
        "publicDataPk": "15129450", "colNmList": table["colNmList"],
        "totalCount": total_rows, "svcTableNm": table["svcTableNm"], "perPage": page_size,
    }
    return [
        PublicFile(
            "waste_bins", f"national_standard_page_{page:04d}.json", NATIONAL_DATASET,
            "https://www.data.go.kr/download/standard.json?"
            + urlencode({**params, "page": page}, doseq=True),
            expected_rows=min(page_size, total_rows - (page - 1) * page_size),
        )
        for page in range(1, math.ceil(total_rows / page_size) + 1)
    ]


def inspect_file(path, spec):
    if path.suffix in {".zip", ".xlsx"}:
        with ZipFile(path) as archive:
            names = archive.namelist()
            if path.suffix == ".xlsx" and "xl/workbook.xml" not in names:
                raise ValueError("Invalid Excel workbook")
            if path.suffix == ".zip" and not any(
                n.lower().endswith(spec.archive_member) for n in names
            ):
                raise ValueError(f"ZIP has no {spec.archive_member} file")
        return {"archive_entries": len(names)}
    if path.suffix == ".json":
        payload = json.loads(path.read_bytes())
        rows = payload.get("data") if isinstance(payload, dict) else payload
        if not isinstance(rows, list) or not rows or not isinstance(rows[0], dict):
            raise ValueError("Invalid standard data response")
        if spec.expected_rows is not None and len(rows) != spec.expected_rows:
            raise ValueError("National page row count does not match the published count")
        if not {"SGG_NM", "CRTR_YMD", "LAT", "LOT"}.issubset(rows[0]):
            raise ValueError("Missing columns in national data")
        return {"rows": len(rows)}

    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "cp949"):
        try:
            text = raw.decode(encoding)
        except UnicodeDecodeError:
            continue
        rows = list(csv.reader(io.StringIO(text, newline="")))
        if rows and len(rows[0]) > 1 and len(rows) > 1 and not text.lstrip().startswith("<"):
            return {"rows": len(rows) - 1, "encoding": encoding}
    raise ValueError("Invalid CSV")


def download(spec):
    folder = ROOT / "data" / "raw" / spec.folder
    folder.mkdir(parents=True, exist_ok=True)
    output_file = folder / spec.name
    manifest = output_file.with_suffix(output_file.suffix + ".manifest.json")
    if output_file.is_file() and manifest.is_file():
        try:
            metadata = json.loads(manifest.read_bytes())
        except ValueError:
            metadata = {}
        if (
            isinstance(metadata, dict)
            and metadata.get("download_url") == spec.url
            and metadata.get("form") == spec.form
            and metadata.get("attachment_params") == spec.attachment_params
        ):
            with output_file.open("rb") as file:
                if metadata.get("sha256") == hashlib.file_digest(file, "sha256").hexdigest():
                    return f"{spec.name}: already downloaded"
    with TemporaryDirectory(prefix=".download-", dir=folder) as staging:
        target = Path(staging) / spec.name
        digest = hashlib.sha256()
        with requests.Session() as session:
            session.trust_env = False
            session.mount("https://", HTTPAdapter(max_retries=Retry(
                total=2, backoff_factor=1, status_forcelist=(500, 502, 503, 504),
                allowed_methods={"GET", "POST"}, respect_retry_after_header=False,
            )))
            if spec.attachment_params:
                check = session.post(
                    "https://www.data.go.kr/cmm/cmm/check-limit.json",
                    data={key: spec.attachment_params[key] for key in ("atchFileId", "fileDetailSn")},
                    headers={"Referer": spec.dataset, "X-Requested-With": "XMLHttpRequest"},
                    timeout=(12, 60),
                )
                check.raise_for_status()
                if check.json().get("needCaptcha"):
                    raise ValueError("The public data portal requires manual download verification")
            with session.request(
                "POST" if spec.form else "GET", spec.url, data=spec.form,
                params=spec.attachment_params,
                headers={"Referer": spec.dataset}, timeout=(12, 60), stream=True,
            ) as response:
                response.raise_for_status()
                with target.open("wb") as file:
                    for chunk in response.iter_content(chunk_size=1024 * 1024):
                        file.write(chunk)
                        digest.update(chunk)
        details = inspect_file(target, spec)
        metadata = {
            "dataset": spec.dataset, "download_url": spec.url, "form": spec.form,
            "attachment_params": spec.attachment_params,
            "period": spec.period, "collected_at_kst": datetime.now(KST).isoformat(),
            "format": target.suffix[1:], "bytes": target.stat().st_size,
            "sha256": digest.hexdigest(), **details,
        }
        manifest_tmp = Path(staging) / manifest.name
        manifest_tmp.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
        target.replace(output_file)
        manifest_tmp.replace(manifest)
    return f"{spec.name}: {metadata['bytes']:,} bytes"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bins", action="store_true")
    parser.add_argument("--grid", action="store_true")
    parser.add_argument("--spatial", action="store_true")
    parser.add_argument("--population-month", choices=POPULATION_MONTHS, action="append")
    args = parser.parse_args()
    files = list(BIN_FILES) if args.bins else []
    if args.grid:
        files.append(GRID_FILE)
    if args.spatial:
        files.extend(SPATIAL_FILES)
    for month in dict.fromkeys(args.population_month or ()):
        files.extend(POPULATION_FILES[month])
    if not files:
        parser.error("Specify --bins, --grid, --spatial, or --population-month")
    failed = False
    if args.bins:
        try:
            files.extend(national_files())
        except (requests.RequestException, KeyError, TypeError, ValueError) as error:
            failed = True
            print(f"National standard data metadata: {error}", flush=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        downloads = [(spec, pool.submit(download, spec)) for spec in files]
        for spec, task in downloads:
            try:
                print(task.result(), flush=True)
            except (requests.RequestException, ValueError, BadZipFile, OSError) as error:
                failed = True
                print(f"{spec.name}: {error}", flush=True)
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
