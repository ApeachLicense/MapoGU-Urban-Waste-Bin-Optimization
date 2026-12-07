"""Aggregate published Mapo-gu population totals by grid and hour."""
import json
from collections import Counter
from datetime import date
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd

from src.settings import ROOT

FIELDS = ["date", "hour", "district", "grid_id", "total"]
POPULATIONS = {
    "domestic": "250_LOCAL_RESD",
    "short_term_foreign": "250_FORN_TEMP",
}


def read_day(archive, member, expected_day, district):
    with archive.open(member) as stream:
        frame = pd.read_csv(
            stream, encoding="cp949", dtype=str, usecols=range(5), index_col=False,
            keep_default_na=False,
        )
    if list(frame) != ["일자", "시간", "행정동코드", "250M격자", "생활인구합계"]:
        raise ValueError(f"Unexpected population header in {member}")
    frame.columns = FIELDS
    frame = frame.loc[frame["district"].str.strip().str.startswith(district)].copy()
    for field in FIELDS:
        frame[field] = frame[field].str.strip()
    hours = pd.to_numeric(frame["hour"], errors="raise")
    if set(frame["date"]) != {expected_day} or set(hours) != set(range(24)):
        raise ValueError(f"Unexpected date or incomplete daily hours in {member}")
    if frame["grid_id"].eq("").any() or frame.duplicated(FIELDS[:-1]).any():
        raise ValueError(f"Missing grid ID or duplicate population rows in {member}")
    values = pd.to_numeric(frame["total"], errors="coerce")
    masked = frame["total"].eq("*")
    missing = frame["total"].eq("")
    if not np.isfinite(values[~(masked | missing)]).all() or (values < 0).any():
        raise ValueError(f"Invalid population total in {member}")
    frame["hour"] = hours
    frame["published_total"] = values.fillna(0)
    frame["masked_rows"] = masked.astype(int)
    frame["missing_rows"] = missing.astype(int)
    return frame


def aggregate_population(raw_root, population, start, end, district):
    prefix = POPULATIONS[population]
    days = pd.date_range(start, end, freq="D").strftime("%Y%m%d").tolist()
    days_by_month = {}
    for day in days:
        days_by_month.setdefault(day[:6], []).append(day)

    groups = []
    quality = Counter()
    for month, month_days in days_by_month.items():
        path = raw_root / f"population_{population}" / f"{prefix}_{month}.zip"
        with ZipFile(path) as archive:
            members = {Path(name).stem: name for name in archive.namelist()}
            for day in month_days:
                frame = read_day(archive, members[f"{prefix}_{day}"], day, district)
                grouped = frame.groupby(["grid_id", "hour"], sort=False).agg(
                    published_total=("published_total", "sum"),
                    masked_rows=("masked_rows", "sum"),
                    missing_rows=("missing_rows", "sum"),
                )
                grouped["reported_days"] = 1
                groups.append(grouped)
                quality["source_rows"] += len(frame)
        print(f"{population}: {month} processed", flush=True)

    hourly = pd.concat(groups).groupby(level=[0, 1]).sum()
    hourly["mean_published_total"] = hourly["published_total"] / len(days)
    hourly["calendar_days"] = len(days)
    quality.update({
        "days": len(days), "masked_rows": int(hourly["masked_rows"].sum()),
        "missing_rows": int(hourly["missing_rows"].sum()),
        "grid_hours": len(hourly), "grids": hourly.index.get_level_values("grid_id").nunique(),
    })
    return hourly.reset_index(), dict(quality)


def main():
    config = json.loads((ROOT / "config" / "experiment.json").read_text(encoding="utf-8"))
    period = config["period_candidate"]
    start, end = date.fromisoformat(period["start"]), date.fromisoformat(period["end"])
    if start > end:
        raise ValueError("The population period end precedes its start")
    district = config["district_code"]
    output = ROOT / "data" / "processed"
    output.mkdir(parents=True, exist_ok=True)
    summary = {"period": period, "district_code": district, "populations": {}}
    tables = []
    for population in POPULATIONS:
        table, quality = aggregate_population(ROOT / "data" / "raw", population, start, end, district)
        table.insert(0, "population", population)
        tables.append(table)
        summary["populations"][population] = quality
    pd.concat(tables, ignore_index=True).to_csv(output / "population_hourly.csv", index=False)
    (output / "population_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
