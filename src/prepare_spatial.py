"""Build the projected Mapo pilot demand grid, existing facilities and candidates."""
import json
from zipfile import ZipFile

import geopandas as gpd
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from src.reconcile_bins import DISTRICT, load_seoul_bins
from src.settings import ROOT

METRIC_CRS = "EPSG:5179"
GENERAL_WASTE = {"일반쓰레기", "일반쓰레기+재활용쓰레기"}
TOURISM_TYPES = {"12", "14", "28"}
ROADSIDE_STOPS = {"일반차로", "마을버스", "가로변시간", "가로변전일"}
PLAN_LAYERS = {
    "pedestrian_road": "UPIS_C_UQ164_RO).shp",
    "pedestrian_passage": "UPIS_C_UQ164_PW).shp",
}


def read_zip_layer(path, suffix, documented_crs=None):
    with ZipFile(path) as archive:
        members = [member for member in archive.namelist() if member.endswith(suffix)]
    if len(members) != 1:
        raise ValueError(f"Expected one {suffix} layer in {path.name}")
    frame = gpd.read_file(f"/vsizip/{path.resolve().as_posix()}/{members[0]}")
    if frame.crs is None:
        if documented_crs is None:
            raise ValueError(f"The coordinate reference system is missing in {path.name}")
        frame = frame.set_crs(documented_crs)
    return frame.to_crs(METRIC_CRS)


def projected_points(frame, longitude, latitude):
    x = pd.to_numeric(frame[longitude], errors="coerce")
    y = pd.to_numeric(frame[latitude], errors="coerce")
    valid = x.between(126.7, 127.2) & y.between(37.4, 37.75)
    points = gpd.points_from_xy(x[valid], y[valid], crs="EPSG:4326")
    return gpd.GeoDataFrame(frame.loc[valid].copy(), geometry=points).to_crs(METRIC_CRS)


def api_rows(folder):
    manifests = sorted(folder.glob("*/manifest.json"))
    if not manifests:
        raise FileNotFoundError(f"Missing API data in {folder}")
    latest = manifests[-1]
    manifest = json.loads(latest.read_bytes())
    rows = []
    for page in manifest["pages"]:
        payload = json.loads((latest.parent / page["file"]).read_bytes())
        items = payload.get("response", payload)["body"]["items"]
        rows.extend(items["item"] if isinstance(items, dict) else items)
    if len(rows) != manifest["total_rows"]:
        raise ValueError(f"Unexpected row count in {latest}")
    return pd.DataFrame(rows), manifest["collected_at_kst"]


def grid_counts(points, grid, categories):
    # Identical boundary points are assigned once with a stable grid ID tie-break.
    joined = points.sjoin(grid[["grid_id", "geometry"]], predicate="intersects")
    joined = joined.sort_values("grid_id").loc[lambda data: ~data.index.duplicated()]
    count = joined.groupby("grid_id")[categories].sum().astype(int)
    return count, len(joined)


def locate_existing(folder):
    national = load_seoul_bins(folder)
    national["accepts_general"] = national["TRASH_CAN_KND"].isin(GENERAL_WASTE)
    points = projected_points(national, "LOT", "LAT")
    points["bin_id"] = points.index.map(lambda index: f"national_{index:05d}")
    bins = points[[
        "bin_id", "SGG_NM", "TRASH_CAN_KND", "CRTR_YMD", "LOT", "LAT",
        "accepts_general", "geometry",
    ]].rename(columns={
        "SGG_NM": "district", "TRASH_CAN_KND": "waste_type", "CRTR_YMD": "reference_date",
        "LOT": "longitude", "LAT": "latitude",
    })
    return bins, len(national) - len(bins)


def candidate_sites(raw, boundary, bins, minimum_clearance_m):
    source = raw / "bus_stops" / "seoul_bus_stops_20261102.xlsx"
    stops = pd.read_excel(source, dtype={"NODE_ID": str})
    if stops["NODE_ID"].duplicated().any():
        raise ValueError("Bus stop identifiers are duplicated")
    stops = stops.loc[stops["정류소타입"].isin(ROADSIDE_STOPS)]
    stops = projected_points(stops, "X좌표", "Y좌표")
    stops["candidate_id"] = "stop_" + stops["NODE_ID"]
    stops["label"] = stops["정류소명"]
    stops["source"] = "roadside_bus_stop"
    columns = ["candidate_id", "label", "source", "geometry"]
    frames = [stops.loc[stops.geometry.within(boundary), columns]]

    plan = raw / "mapo_spatial" / "mapo_district_plans_20240909.zip"
    for kind, suffix in PLAN_LAYERS.items():
        designated = read_zip_layer(plan, suffix, "EPSG:2097")
        designated = designated.set_geometry(designated.geometry.make_valid()).clip(
            boundary, keep_geom_type=True
        ).explode(index_parts=False, ignore_index=True)
        designated = designated.loc[~designated.geometry.is_empty].copy()
        designated["geometry"] = designated.representative_point()
        designated["candidate_id"] = kind + "_" + designated.index.astype(str)
        designated["label"] = "보행자전용도로" if kind == "pedestrian_road" else "공공보행통로"
        designated["source"] = kind
        frames.append(designated[columns])

    candidates = pd.concat(frames, ignore_index=True)
    coordinates = np.column_stack((candidates.geometry.x, candidates.geometry.y))
    existing_xy = np.column_stack((bins.geometry.x, bins.geometry.y))
    distance = cKDTree(existing_xy).query(coordinates)[0]
    candidates["distance_to_any_bin_m"] = distance
    candidates["x_m"] = coordinates[:, 0]
    candidates["y_m"] = coordinates[:, 1]
    # Prefer the official pedestrian-space polygon when coordinates coincide.
    candidates = candidates.sort_values(["source", "candidate_id"]).drop_duplicates(["x_m", "y_m"])
    before_clearance = len(candidates)
    candidates = candidates.loc[candidates["distance_to_any_bin_m"] >= minimum_clearance_m].copy()
    candidates["field_verification_required"] = True
    if candidates.empty:
        raise ValueError("No candidate sites satisfy the study filter")
    return candidates, before_clearance - len(candidates)


def assemble(raw, processed, config):
    metric_boundary = read_zip_layer(
        raw / "mapo_spatial" / "mapo_boundary_20251105.zip", "LP_AA_SGG.shp",
    )
    study_boundary = metric_boundary.loc[metric_boundary["SGG_CD"].eq(config["district_code"])].copy()
    if len(study_boundary) != 1:
        raise ValueError("The study district boundary did not resolve uniquely")
    study_boundary = study_boundary.set_geometry(study_boundary.geometry.make_valid())
    boundary = study_boundary.geometry.iloc[0]

    grid = read_zip_layer(raw / "population_grid" / "seoul_grid_250m_epsg5179.zip", "match.shp")
    grid = grid[["CELL_ID", "geometry"]].rename(columns={"CELL_ID": "grid_id"})
    grid = grid.set_geometry(grid.geometry.make_valid())
    if not grid["grid_id"].is_unique:
        raise ValueError("Spatial grid identifiers are not unique")
    demand = grid.clip(boundary, keep_geom_type=True)
    demand = demand.loc[demand.geometry.area > 0].copy()
    hourly = pd.read_csv(processed / "population_hourly.csv")
    if not set(hourly["grid_id"]).issubset(grid["grid_id"]):
        raise ValueError("Population identifiers do not exist in the official grid")
    population = (hourly.groupby(["grid_id", "population"])["mean_published_total"].sum()
                  .unstack(fill_value=0).div(24).add_prefix("population_"))
    demand = demand.join(population, on="grid_id")
    demand[population.columns] = demand[population.columns].fillna(0)
    demand["population_total_lb"] = demand[population.columns].sum(axis=1)
    landmarks = demand.representative_point()
    demand["x_m"] = landmarks.x
    demand["y_m"] = landmarks.y

    stores, store_date = api_rows(raw / "stores")
    if not stores["bizesId"].is_unique or not stores["signguCd"].astype(str).eq(
        config["district_code"]
    ).all():
        raise ValueError("Unexpected store identifiers or district")
    stores["food_count"] = stores["indsLclsCd"].eq("I2")
    stores["convenience_count"] = stores["indsSclsCd"].eq("G20405")
    stores = stores.loc[stores["food_count"] | stores["convenience_count"]]
    store_counts, stores_joined = grid_counts(
        projected_points(stores, "lon", "lat"), demand, ["food_count", "convenience_count"]
    )
    tourism, tourism_date = api_rows(raw / "tourism")
    if not tourism["contentid"].is_unique:
        raise ValueError("Unexpected duplicate tourism identifiers")
    tourism = tourism.loc[tourism["contenttypeid"].astype(str).isin(TOURISM_TYPES)].copy()
    tourism["tourism_count"] = True
    tourism_counts, tourism_joined = grid_counts(
        projected_points(tourism, "mapx", "mapy"), demand, ["tourism_count"]
    )
    demand = demand.join(store_counts, on="grid_id").join(tourism_counts, on="grid_id")
    point_count_columns = ["food_count", "convenience_count", "tourism_count"]
    demand[point_count_columns] = demand[point_count_columns].fillna(0).astype(int)

    bins, invalid_bins = locate_existing(raw / "waste_bins")
    candidates, excluded_sites = candidate_sites(
        raw, boundary, bins, config["candidate_min_clearance_m"]
    )
    mapo = bins.loc[bins["district"].eq(DISTRICT)]
    summary = {
        "period": config["period_candidate"], "crs": METRIC_CRS,
        "grids": len(demand), "grids_with_population": int(demand["population_total_lb"].gt(0).sum()),
        "population_cells_outside_boundary": len(set(population.index) - set(demand["grid_id"])),
        "store_snapshot_kst": store_date, "tourism_snapshot_kst": tourism_date,
        "eligible_store_rows": len(stores), "stores_joined": stores_joined,
        "eligible_tourism_rows": len(tourism), "tourism_joined": tourism_joined,
        "mapped_point_counts": {column: int(demand[column].sum()) for column in point_count_columns},
        "national_seoul_rows_invalid": invalid_bins, "seoul_bins": len(bins), "mapo_bins": len(mapo),
        "mapo_bins_outside_boundary": int((~mapo.geometry.intersects(boundary)).sum()),
        "mapo_general_bins": int(mapo["accepts_general"].sum()),
        "existing_general_districts": sorted(bins.loc[bins.accepts_general, "district"].unique()),
        "candidate_count": len(candidates), "candidate_sources": candidates["source"].value_counts().to_dict(),
        "candidate_sites_excluded_for_proximity": excluded_sites,
    }
    return {
        "demand_grid": demand.sort_values("grid_id"), "existing_bins": bins,
        "candidate_sites": candidates, "study_boundary": study_boundary,
    }, summary


def main():
    config = json.loads((ROOT / "config" / "experiment.json").read_text(encoding="utf-8"))
    processed = ROOT / "data" / "processed"
    layers, summary = assemble(ROOT / "data" / "raw", processed, config)
    for layer, frame in layers.items():
        frame.to_file(processed / f"{layer}.gpkg", layer=layer, driver="GPKG", index=False)
    metadata = json.dumps(summary, ensure_ascii=False, indent=2)
    (processed / "spatial_summary.json").write_text(metadata + "\n", encoding="utf-8")
    print(metadata)


if __name__ == "__main__":
    main()
