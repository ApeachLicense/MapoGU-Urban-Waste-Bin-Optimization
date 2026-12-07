"""Check the reference solution against a restricted existing-facility inventory."""
import json

import geopandas as gpd
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree
from scipy.spatial.distance import cdist

from src.demand_model import demand_scores
from src.evaluation import evaluate_distances, nearest_after_installation
from src.optimization import solve_mclp
from src.prepare_spatial import GENERAL_WASTE
from src.reconcile_bins import DISTRICT, MATCHED_STATUS
from src.run_experiments import BASELINE_LAMBDA, inputs
from src.settings import ROOT

RADIUS_M = 200
BUDGET = 30


def coordinate_keys(frame, x, y):
    return list(zip(frame[x].round(7), frame[y].round(7), strict=True))


def main():
    config = json.loads((ROOT / "config" / "experiment.json").read_text(encoding="utf-8"))
    processed = ROOT / "data" / "processed"
    output = ROOT / "results"
    grid, candidates, facilities = inputs(processed)
    matches = pd.read_csv(processed / "mapo_bin_registry_comparison.csv")
    matches = matches.loc[matches["match_status"].isin(MATCHED_STATUS)
                          & matches["waste_type"].isin(GENERAL_WASTE)]
    linked = set(coordinate_keys(matches, "matched_longitude", "matched_latitude"))
    facility_keys = coordinate_keys(facilities, "longitude", "latitude")
    mapo = facilities["district"].eq(DISTRICT)
    restricted = facilities.loc[~mapo | np.asarray([point in linked for point in facility_keys])]

    decisions = gpd.read_file(output / "selected_candidates.gpkg")
    reference = decisions.loc[
        decisions["weight_profile"].eq("baseline")
        & decisions["tourism_lambda"].eq(BASELINE_LAMBDA)
        & decisions["radius_m"].eq(RADIUS_M)
        & decisions["budget"].eq(BUDGET), "candidate_id"
    ]
    fixed = pd.Index(candidates["candidate_id"]).get_indexer(reference)
    if len(fixed) != BUDGET or (fixed < 0).any():
        raise ValueError("Missing reference selections from the baseline run")

    demand_xy = grid[["x_m", "y_m"]].to_numpy()
    distance_to_candidates = cdist(demand_xy, candidates[["x_m", "y_m"]].to_numpy())
    _, tourism, weights = demand_scores(grid, config["demand_weights"], BASELINE_LAMBDA)
    coverage = distance_to_candidates <= RADIUS_M
    rows = {}
    for label, scenario in (("national_standard", facilities), ("matched_inventory_only", restricted)):
        xy = np.column_stack((scenario.geometry.x, scenario.geometry.y))
        existing_distance = cKDTree(xy).query(demand_xy)[0]
        solution = solve_mclp(
            coverage, existing_distance <= RADIUS_M, weights, BUDGET, config["solver_time_limit_s"]
        )
        if solution.status != "optimal":
            raise RuntimeError("The inventory comparison requires optimal solutions")
        points = scenario.loc[scenario["district"].eq(DISTRICT)]
        distances = {
            "before": existing_distance,
            "fixed": nearest_after_installation(existing_distance, distance_to_candidates, fixed),
            "reoptimized": nearest_after_installation(existing_distance, distance_to_candidates, solution.selected),
        }
        rows[label] = {
            "mapo_coordinates": len(set(coordinate_keys(points, "longitude", "latitude"))),
            "common_candidates": len(set(fixed) & set(solution.selected)),
            **{f"{step}_coverage": evaluate_distances(value, weights, tourism, RADIUS_M)["weighted_coverage"]
               for step, value in distances.items()},
        }
    metadata = json.dumps(rows, ensure_ascii=False, indent=2)
    (output / "inventory_sensitivity.json").write_text(metadata + "\n", encoding="utf-8")
    print(metadata)


if __name__ == "__main__":
    main()
