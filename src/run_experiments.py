"""Run the Mapo pilot comparisons and sensitivity scenarios."""
import json
from itertools import product

import geopandas as gpd
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree
from scipy.spatial.distance import cdist

from src.demand_model import demand_scores, gap_score
from src.evaluation import evaluate_distances, nearest_after_installation
from src.optimization import solve_mclp
from src.settings import ROOT

BASELINE_LAMBDA = 0.5
SENSITIVITY_WEIGHTS = {
    "population_focused": {"population": 0.6, "food": 0.2, "convenience": 0.2},
    "retail_focused": {"population": 0.2, "food": 0.5, "convenience": 0.3},
}


def inputs(processed):
    grid = gpd.read_file(processed / "demand_grid.gpkg").sort_values("grid_id").reset_index(drop=True)
    candidates = (gpd.read_file(processed / "candidate_sites.gpkg")
                  .sort_values("candidate_id").reset_index(drop=True))
    facilities = gpd.read_file(processed / "existing_bins.gpkg")
    if any(layer.crs.to_epsg() != 5179 for layer in (grid, candidates, facilities)):
        raise ValueError("The experiment requires metric EPSG:5179 layers")
    facilities = facilities.loc[facilities["accepts_general"]].copy()
    return grid, candidates, facilities


def scenario_settings(config):
    for radius, budget in product(config["service_radius_m"], config["new_bin_budget"]):
        yield "baseline", config["demand_weights"], BASELINE_LAMBDA, radius, budget
    settings = {"baseline": config["demand_weights"], **SENSITIVITY_WEIGHTS}
    for (profile, weights), priority in product(settings.items(), config["tourism_lambda"]):
        if (profile, priority) != ("baseline", BASELINE_LAMBDA):
            yield profile, weights, priority, 200, 30


def run(config, processed):
    grid, sites, facilities = inputs(processed)
    grid_xy = grid[["x_m", "y_m"]].to_numpy()
    site_xy = sites[["x_m", "y_m"]].to_numpy()
    if facilities.empty:
        grid_existing, site_existing = np.full(len(grid), np.inf), np.full(len(sites), np.inf)
    else:
        bins_xy = np.column_stack((facilities.geometry.x, facilities.geometry.y))
        current = cKDTree(bins_xy)
        grid_existing, site_existing = current.query(grid_xy)[0], current.query(site_xy)[0]
    candidate_distances = cdist(grid_xy, site_xy)
    associated_grid = cKDTree(grid_xy).query(site_xy)[1]
    population_order = np.argsort(
        -grid["population_total_lb"].to_numpy()[associated_grid], kind="stable"
    )
    distance_order = np.argsort(-site_existing, kind="stable")
    rng = np.random.default_rng(config["random_seed"])
    random_orders = [rng.permutation(len(sites)) for _ in range(config["random_repeats"])]

    output_rows, selected_layers = [], []
    for profile, weights, priority, radius, budget in scenario_settings(config):
        _, tourism, demand = demand_scores(grid, weights, priority)
        gap = gap_score(demand, grid_existing, radius)
        gap_order = np.argsort(-gap[associated_grid], kind="stable")
        maximum = min(budget, len(sites))
        result = solve_mclp(
            candidate_distances <= radius, grid_existing <= radius, demand,
            budget, config["solver_time_limit_s"],
        )
        existing = evaluate_distances(grid_existing, demand, tourism, radius)
        settings = {
            "weight_profile": profile, "tourism_lambda": priority, "radius_m": radius,
            "budget": budget, **{f"{name}_weight": value for name, value in weights.items()},
        }
        methods = {
            "population": [population_order[:maximum]], "distance": [distance_order[:maximum]],
            "gap": [gap_order[:maximum]], "mclp": [result.selected],
            "random": [order[:maximum] for order in random_orders],
        }
        for method, choices in methods.items():
            for repeat, selected in enumerate(choices, start=1):
                distance = nearest_after_installation(grid_existing, candidate_distances, selected)
                metrics = evaluate_distances(distance, demand, tourism, radius)
                increase = (
                    metrics["weighted_coverage"] - existing["weighted_coverage"]
                    if existing["weighted_coverage"] is not None else None
                )
                output_rows.append({
                    **settings, "method": method, "repeat": repeat, "new_sites": len(selected),
                    "solver_status": result.status if method == "mclp" else None,
                    "solver_relative_gap": result.relative_gap if method == "mclp" else None,
                    **metrics, "increase_over_existing": increase,
                })
        if len(result.selected):
            selected_layers.append(sites.iloc[result.selected].assign(**settings))
        print(f"{profile} lambda={priority} r={radius} K={budget}: {result.status}", flush=True)
    decisions = pd.concat(selected_layers, ignore_index=True) if selected_layers else sites.iloc[:0]
    return pd.DataFrame(output_rows), decisions


def main():
    config = json.loads((ROOT / "config" / "experiment.json").read_text(encoding="utf-8"))
    metrics, sites = run(config, ROOT / "data" / "processed")
    output = ROOT / "results"
    output.mkdir(parents=True, exist_ok=True)
    metrics.to_csv(output / "scenario_metrics.csv", index=False)
    sites.to_file(output / "selected_candidates.gpkg", layer="selected_candidates", driver="GPKG", index=False)


if __name__ == "__main__":
    main()
