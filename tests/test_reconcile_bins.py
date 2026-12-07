import json

import pandas as pd

from src.reconcile_bins import MUNICIPAL_FILE, lot_address_key, reconcile


def test_lot_address_normalization_distinguishes_mountain_subnumber_and_range():
    assert lot_address_key("서울특별시 마포구 아현동 114-2") == ("아현동", False, 114, 2)
    assert lot_address_key("아현동 산 114 - 2") == ("아현동", True, 114, 2)
    assert lot_address_key("아현동 114-2~115") is None


def test_lot_matching_requires_same_description_type_and_one_point(tmp_path):
    latest = pd.DataFrame([{
        "연번": "1", "도로명주소": "아현동114-2", "세부위치": "시설 입구 앞",
        "수거쓰레기종류": "일반쓰레기", "데이터기준일자": "2026-03-05",
    }])
    path = tmp_path / MUNICIPAL_FILE
    latest.to_csv(path, index=False)
    path.with_suffix(".csv.manifest.json").write_text(json.dumps({"encoding": "utf-8"}))
    match = {
        "SGG_NM": "마포구", "LOT": 126.95, "LAT": 37.55, "LCTN_ROAD_NM": "",
        "LCTN_LOTNO_ADDR": "서울특별시 마포구 아현동 114-2", "ACTL_PSTN": "",
        "INSTL_PLC_NM": "시설입구 앞", "TRASH_CAN_KND": "일반쓰레기",
    }
    same_address = {**match, "LOT": 126.951, "TRASH_CAN_KND": "재활용쓰레기"}
    resolved = reconcile(tmp_path, pd.DataFrame([match, same_address])).iloc[0]
    assert resolved["match_status"] == "lot_address_and_detail"
    assert resolved["matched_longitude"] == 126.95

    second_point = {**match, "LOT": 126.952}
    unresolved = reconcile(tmp_path, pd.DataFrame([match, same_address, second_point])).iloc[0]
    assert unresolved["match_status"] == "unresolved_with_lot_address_match"
    assert pd.isna(unresolved["matched_longitude"])
