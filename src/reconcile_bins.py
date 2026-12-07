"""Compare the Mapo installation register with geocoded national records."""
import json
import re
import unicodedata
from collections import defaultdict

import pandas as pd

from src.settings import ROOT

DISTRICT = "마포구"
MUNICIPAL_FILE = "mapo_bins_20260305.csv"
LOT_ADDRESS = re.compile(
    r"(?<![가-힣0-9])([가-힣0-9]+동)\s*(산\s*)?(\d+)(?:\s*-\s*(\d+))?(?!\d)"
)
STOP_ARS = re.compile(r"(?<!\d)(\d{2})\s*[-–]\s*(\d{3})(?!\d)")
MATCHED_STATUS = {"address_and_detail", "lot_address_and_detail"}


def normalize_location(value):
    text = unicodedata.normalize("NFKC", str(value or "")).lower()
    return re.sub(r"[^가-힣a-z0-9]", "", text)


def road_address_key(value):
    text = unicodedata.normalize("NFKC", str(value or ""))
    address = re.search(
        r"([가-힣A-Za-z0-9·.]+(?:대로|로|길))\s*(\d+(?:\s*-\s*\d+)?)", text
    )
    if not address:
        return None
    return address.group(1), re.sub(r"\s+", "", address.group(2))


def lot_address_key(value):
    text = unicodedata.normalize("NFKC", str(value or ""))
    matches = list(LOT_ADDRESS.finditer(text))
    if len(matches) != 1:
        return None
    match = matches[0]
    if text[match.end():].lstrip().startswith(("~", "〜", "∼", "-", "/")):
        return None
    return match[1], bool(match[2]), int(match[3]), int(match[4] or 0)


def load_seoul_bins(folder):
    paths = sorted(folder.glob("national_standard_page_[0-9][0-9][0-9][0-9].json"))
    if not paths:
        raise FileNotFoundError("Missing national waste-bin files")
    pages = [pd.read_json(path, dtype={"CRTR_YMD": str}) for path in paths]
    bins = pd.concat(pages, ignore_index=True)
    seoul = bins.loc[bins["CTPV_NM"].eq("서울특별시")].copy()
    seoul["LOT"] = pd.to_numeric(seoul["LOT"], errors="coerce")
    seoul["LAT"] = pd.to_numeric(seoul["LAT"], errors="coerce")
    return seoul


def load_municipal_register(folder):
    path = folder / MUNICIPAL_FILE
    meta = json.loads(path.with_suffix(".csv.manifest.json").read_bytes())
    return pd.read_csv(path, encoding=meta["encoding"], dtype=str, keep_default_na=False)


def points_matching_detail(records, detail):
    return {
        (item["LOT"], item["LAT"])
        for item in records
        if detail and detail in {
            normalize_location(item["ACTL_PSTN"]),
            normalize_location(item["INSTL_PLC_NM"]),
        }
    }


def reconcile(folder, seoul):
    recent = load_municipal_register(folder)
    previous = seoul.loc[seoul["SGG_NM"].eq(DISTRICT)].dropna(subset=["LOT", "LAT"])
    by_address = defaultdict(list)
    by_lot = defaultdict(list)
    for row in previous.to_dict("records"):
        if address := road_address_key(row["LCTN_ROAD_NM"]):
            by_address[address].append(row)
        if lot := lot_address_key(row["LCTN_LOTNO_ADDR"]):
            by_lot[lot].append(row)

    comparisons = []
    for row in recent.to_dict("records"):
        address = road_address_key(row["도로명주소"])
        lot = lot_address_key(row["도로명주소"])
        matches = by_address.get(address, [])
        lot_matches = by_lot.get(lot, [])
        detail = normalize_location(row["세부위치"])
        points = points_matching_detail(matches, detail)
        lot_points = points_matching_detail(
            [item for item in lot_matches if item["TRASH_CAN_KND"] == row["수거쓰레기종류"]],
            detail,
        )
        longitude, latitude = None, None
        if len(points) == 1:
            status = "address_and_detail"
            longitude, latitude = next(iter(points))
        elif not points and len(lot_points) == 1:
            status = "lot_address_and_detail"
            longitude, latitude = next(iter(lot_points))
        elif matches:
            status = "unresolved_with_address_match"
        elif lot_matches:
            status = "unresolved_with_lot_address_match"
        elif address:
            status = "address_not_in_previous_register"
        else:
            status = "lot_address_not_in_previous_register" if lot else "no_parseable_address"
        comparisons.append({
            "municipal_id": row["연번"], "municipal_reference_date": row["데이터기준일자"],
            "waste_type": row["수거쓰레기종류"], "match_status": status,
            "national_candidates_at_address": len(matches),
            "national_candidates_at_lot": len(lot_matches),
            "matched_longitude": longitude, "matched_latitude": latitude,
        })
    return pd.DataFrame(comparisons)


def unresolved_review(folder, comparison, stop_file):
    recent = load_municipal_register(folder)[["연번", "도로명주소", "세부위치"]].rename(columns={
        "연번": "municipal_id", "도로명주소": "municipal_address", "세부위치": "location_detail",
    })
    unresolved = comparison.loc[~comparison["match_status"].isin(MATCHED_STATUS)]
    review = unresolved.drop(columns=["matched_longitude", "matched_latitude"]).merge(
        recent, on="municipal_id", validate="one_to_one",
    )
    stop_lookup = {}
    if stop_file.is_file():
        stations = pd.read_excel(stop_file, dtype={"ARS_ID": str})
        stations["ars_id"] = stations["ARS_ID"].str.strip().str.zfill(5)
        stations = stations.drop_duplicates("ars_id", keep=False)
        longitude = pd.to_numeric(stations["X좌표"], errors="coerce")
        latitude = pd.to_numeric(stations["Y좌표"], errors="coerce")
        stations = stations.loc[longitude.between(126.7, 127.2) & latitude.between(37.4, 37.75)]
        stop_lookup = stations.set_index("ars_id")[["정류소명", "X좌표", "Y좌표"]].to_dict("index")

    def reference_point(detail):
        if any(term in detail for term in ("버스", "정류장", "정류소")):
            ids = {first + second for first, second in STOP_ARS.findall(detail)}
            if len(ids) == 1:
                ars_id = next(iter(ids))
                if match := stop_lookup.get(ars_id):
                    return ars_id, match["정류소명"], match["X좌표"], match["Y좌표"]
        return None, None, None, None

    reference = review["location_detail"].map(reference_point)
    names = ["reference_stop_ars_id", "reference_stop_name", "reference_longitude", "reference_latitude"]
    return review.join(pd.DataFrame(reference.tolist(), index=review.index, columns=names))


def main():
    raw = ROOT / "data" / "raw"
    folder = raw / "waste_bins"
    output = ROOT / "data" / "processed"
    output.mkdir(parents=True, exist_ok=True)
    comparison = reconcile(folder, load_seoul_bins(folder))
    comparison.to_csv(output / "mapo_bin_registry_comparison.csv", index=False)
    review = unresolved_review(folder, comparison, raw / "bus_stops" / "seoul_bus_stops_20261102.xlsx")
    review.to_csv(output / "mapo_bin_location_review.csv", index=False, encoding="utf-8-sig")
    print(comparison["match_status"].value_counts().to_string())
    print(f"Unresolved rows with a bus stop reference: {review['reference_stop_ars_id'].notna().sum()}")


if __name__ == "__main__":
    main()
