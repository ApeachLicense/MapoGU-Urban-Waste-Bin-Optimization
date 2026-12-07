"""Collect Mapo-gu store and tourism JSON from the public data portal."""
import argparse
import hashlib
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import quote_plus
from xml.etree import ElementTree

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from src.settings import ROOT, load_keys

KST = timezone(timedelta(hours=9))
API_BASE = "https://apis.data.go.kr"
SOURCES = {
    "stores": {
        "path": "/B553077/api/open/sdsc2/storeListInDong",
        "dataset_id": "15012005",
        "params": {"divId": "signguCd", "key": "11440", "type": "json"},
        "page_size": 1000,
        "id_field": "bizesId",
        "fields": {"bizesId", "indsSclsCd", "lon", "lat", "signguCd"},
    },
    "tourism": {
        "path": "/B551011/KorService2/areaBasedList2",
        "dataset_id": "15101578",
        "params": {
            "lDongRegnCd": "11", "lDongSignguCd": "440", "MobileOS": "ETC",
            "MobileApp": "RPYFinalReport", "_type": "json",
        },
        "page_size": 100,
        "id_field": "contentid",
        "fields": {"contentid", "contenttypeid", "mapx", "mapy", "lDongSignguCd"},
    },
}


class CollectionError(Exception):
    """A collection failure that can be reported without exposing credentials."""


def fetch_page(session, url, params, service_key):
    try:
        response = session.get(
            url, params={**params, "serviceKey": service_key},
            timeout=(10, 45), allow_redirects=False,
        )
    except requests.RequestException as error:
        raise CollectionError(f"Network error ({type(error).__name__})") from None

    raw = response.content
    key_forms = {service_key, quote_plus(service_key), json.dumps(service_key)[1:-1]}
    if any(key.encode() in raw for key in key_forms):
        raise CollectionError("The response included the service key")

    try:
        payload = response.json()
    except ValueError:
        # The gateway may return an XML error even when JSON was requested.
        try:
            root = ElementTree.fromstring(raw)
            code = root.findtext(".//returnReasonCode") or root.findtext(".//resultCode")
        except ElementTree.ParseError:
            code = None
        status = f"HTTP {response.status_code}"
        if code and re.fullmatch(r"[0-9]{1,4}", code):
            status += f", API code {code}"
        raise CollectionError(f"{status}: expected a JSON response") from None

    if response.status_code != 200:
        raise CollectionError(f"HTTP {response.status_code}")

    payload = payload.get("response", payload) if isinstance(payload, dict) else {}
    header = payload.get("header")
    code = str(header.get("resultCode")) if isinstance(header, dict) else ""
    if code not in {"00", "0000"}:
        detail = f" ({code})" if re.fullmatch(r"[0-9]{1,4}", code) else ""
        raise CollectionError(f"Unexpected API result code{detail}")

    body = payload.get("body")
    if not isinstance(body, dict):
        raise CollectionError("Missing API response body")
    return raw, body


def collect(session, name, service_key, output, max_pages):
    spec = SOURCES[name]
    url = API_BASE + spec["path"]
    started = datetime.now(KST)
    output.mkdir(parents=True, exist_ok=True)
    destination = output / started.strftime("%Y%m%dT%H%M%S%f%z")
    with TemporaryDirectory(prefix=".collect-", dir=output) as staging_folder:
        staging = Path(staging_folder)
        pages, seen_ids = [], set()
        expected_count = None
        for page in range(1, max_pages + 1):
            params = {**spec["params"], "numOfRows": spec["page_size"], "pageNo": page}
            raw, body = fetch_page(session, url, params, service_key)
            try:
                count = int(body["totalCount"])
                actual_page = int(body["pageNo"])
            except (KeyError, TypeError, ValueError):
                raise CollectionError("Missing or invalid pagination fields") from None
            if actual_page != page or count < 0 or expected_count not in (None, count):
                raise CollectionError("Page number or totalCount changed unexpectedly")
            expected_count = count

            items = body.get("items")
            if name == "tourism" and isinstance(items, dict):
                items = items.get("item")
            if count == 0 and items in ("", [], None):
                items = []
            if not isinstance(items, list) or any(
                not isinstance(row, dict) or not spec["fields"].issubset(row)
                for row in items
            ):
                raise CollectionError("Unexpected row schema")
            ids = {str(row[spec["id_field"]] or "") for row in items}
            if "" in ids or len(ids) != len(items) or ids.intersection(seen_ids):
                raise CollectionError("Missing or duplicate row IDs")
            seen_ids.update(ids)
            if len(seen_ids) > count or (not items and len(seen_ids) != count):
                raise CollectionError("Row count disagrees with totalCount")

            filename = f"page_{page:04d}.json"
            (staging / filename).write_bytes(raw)
            pages.append({
                "file": filename, "page": page, "rows": len(items),
                "sha256": hashlib.sha256(raw).hexdigest(),
            })
            if len(seen_ids) == count:
                break
        else:
            raise CollectionError(f"Stopped at the configured limit of {max_pages} pages")
        metadata = {
            "dataset": f"https://www.data.go.kr/data/{spec['dataset_id']}/openapi.do",
            "collected_at_kst": started.isoformat(),
            "api_url": url, "filters": spec["params"], "format": "JSON",
            "requested_page_size": spec["page_size"], "total_rows": expected_count,
            "pages": pages,
        }
        (staging / "manifest.json").write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        staging.rename(destination)
    return expected_count, len(pages)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sources", choices=tuple(SOURCES), nargs="+")
    parser.add_argument("--max-pages", type=int, default=100)
    args = parser.parse_args()
    if args.max_pages < 1:
        parser.error("--max-pages must be at least 1")
    service_key = load_keys()["DATA_GO_KR_API_KEY"]
    if not service_key:
        parser.error("Set DATA_GO_KR_API_KEY in .env")
    # urllib3 request and retry records can contain the serviceKey query parameter.
    logging.getLogger("urllib3").setLevel(logging.CRITICAL + 1)
    failed = False
    with requests.Session() as session:
        session.trust_env = False
        session.mount("https://", HTTPAdapter(max_retries=Retry(
            total=2, backoff_factor=1, status_forcelist=(500, 502, 503, 504),
            raise_on_status=False, respect_retry_after_header=False,
        )))
        for name in dict.fromkeys(args.sources):
            try:
                rows, pages = collect(
                    session, name, service_key, ROOT / "data" / "raw" / name, args.max_pages
                )
            except CollectionError as error:
                failed = True
                print(f"{name}: {error}")
            else:
                print(f"{name}: {rows} rows across {pages} pages")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
