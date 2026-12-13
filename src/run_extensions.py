"""Extended checks for the Mapo pilot (added after the first report draft).

1. Greedy MCLP as a coverage-aware heuristic baseline.
2. Candidate-pool ceiling: coverage if every candidate were installed.
3. Demand-definition robustness: re-optimise under each weight/lambda setting, a
   daytime population definition and a log-scaled normalisation, then count shared
   sites and the loss from keeping the reference 30 sites (regret).
4. Sub-grid evaluation: score each method on 25 m lattice points inside every cell
   and on individual store points, to check the grid-centroid aggregation error.
"""
import json

import geopandas as gpd
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree
from scipy.spatial.distance import cdist
from shapely import contains_xy

from src.demand_model import demand_scores, gap_score
from src.evaluation import evaluate_distances, nearest_after_installation
from src.optimization import solve_mclp
from src.prepare_spatial import api_rows, projected_points
from src.run_experiments import BASELINE_LAMBDA, SENSITIVITY_WEIGHTS, inputs
from src.settings import ROOT

RADIUS_M = 200
BUDGET = 30
DAYTIME_HOURS = range(9, 21)  # 09:00-20:59
LATTICE_M = 25.0


def greedy_mclp(coverage, existing_coverage, weights, budget):
    """Pick, one at a time, the site that adds the most uncovered demand."""
    coverage = np.asarray(coverage, dtype=bool)
    covered = np.asarray(existing_coverage, dtype=bool).copy()
    weights = np.asarray(weights, dtype=float)
    selected = []
    for _ in range(budget):
        gains = (weights * ~covered) @ coverage
        gains[selected] = -1.0
        best = int(np.argmax(gains))
        if gains[best] <= 0:
            break
        selected.append(best)
        covered |= coverage[:, best]
    return np.asarray(selected, dtype=int)


def coverage_share(covered, weights):
    total = weights.sum()
    return float(weights[covered].sum() / total) if total else None


def daytime_population(processed, grid, hours):
    hourly = pd.read_csv(processed / "population_hourly.csv")
    hourly = hourly.loc[hourly["hour"].isin(list(hours))]
    totals = hourly.groupby("grid_id")["mean_published_total"].sum() / len(hours)
    return grid["grid_id"].map(totals).fillna(0.0).to_numpy()


def lattice_points(grid, spacing):
    """Regular points inside each clipped cell; returns xy and owning cell index."""
    xy, owner = [], []
    for index, polygon in enumerate(grid.geometry):
        minx, miny, maxx, maxy = polygon.bounds
        xs = np.arange(minx + spacing / 2, maxx, spacing)
        ys = np.arange(miny + spacing / 2, maxy, spacing)
        gx, gy = np.meshgrid(xs, ys)
        gx, gy = gx.ravel(), gy.ravel()
        inside = contains_xy(polygon, gx, gy)
        if not inside.any():
            point = polygon.representative_point()
            gx, gy, inside = np.array([point.x]), np.array([point.y]), np.array([True])
        xy.append(np.column_stack((gx[inside], gy[inside])))
        owner.append(np.full(inside.sum(), index))
    return np.vstack(xy), np.concatenate(owner)


def store_points(raw, boundary):
    stores, _ = api_rows(raw / "stores")
    keep = stores["indsLclsCd"].eq("I2") | stores["indsSclsCd"].eq("G20405")
    points = projected_points(stores.loc[keep], "lon", "lat")
    points = points.loc[points.within(boundary)]
    return np.column_stack((points.geometry.x, points.geometry.y))


def main():
    config = json.loads((ROOT / "config" / "experiment.json").read_text(encoding="utf-8"))
    processed, raw = ROOT / "data" / "processed", ROOT / "data" / "raw"
    output = ROOT / "results" / "extensions"
    output.mkdir(parents=True, exist_ok=True)

    grid, sites, facilities = inputs(processed)
    grid_xy = grid[["x_m", "y_m"]].to_numpy()
    site_xy = sites[["x_m", "y_m"]].to_numpy()
    existing_tree = cKDTree(np.column_stack((facilities.geometry.x, facilities.geometry.y)))
    grid_existing = existing_tree.query(grid_xy)[0]
    site_existing = existing_tree.query(site_xy)[0]
    candidate_distances = cdist(grid_xy, site_xy)
    associated_grid = cKDTree(grid_xy).query(site_xy)[1]
    limit = config["solver_time_limit_s"]

    # ---- 1-2. Greedy baseline and candidate ceiling over every radius and budget.
    _, tourism, demand = demand_scores(grid, config["demand_weights"], BASELINE_LAMBDA)
    curve_rows = []
    for radius in config["service_radius_m"]:
        cover = candidate_distances <= radius
        existing_cover = grid_existing <= radius
        ceiling = coverage_share(existing_cover | cover.any(axis=1), demand)
        for budget in config["new_bin_budget"]:
            exact = solve_mclp(cover, existing_cover, demand, budget, limit).selected
            greedy = greedy_mclp(cover, existing_cover, demand, budget)
            for method, chosen in (("mclp", exact), ("greedy", greedy)):
                distance = nearest_after_installation(grid_existing, candidate_distances, chosen)
                curve_rows.append({
                    "radius_m": radius, "budget": budget, "method": method,
                    "new_sites": len(chosen), "ceiling_coverage": ceiling,
                    **evaluate_distances(distance, demand, tourism, radius),
                })
    curves = pd.DataFrame(curve_rows)
    curves.to_csv(output / "greedy_and_ceiling.csv", index=False)

    # Ceiling by candidate source at the reference radius.
    cover = candidate_distances <= RADIUS_M
    existing_cover = grid_existing <= RADIUS_M
    source_rows = []
    for source in ["all", *sorted(sites["source"].unique())]:
        mask = np.ones(len(sites), bool) if source == "all" else sites["source"].eq(source).to_numpy()
        reach = existing_cover | cover[:, mask].any(axis=1)
        solution = solve_mclp(cover[:, mask], existing_cover, demand, BUDGET, limit)
        chosen = np.flatnonzero(mask)[solution.selected]
        distance = nearest_after_installation(grid_existing, candidate_distances, chosen)
        source_rows.append({
            "source": source, "candidates": int(mask.sum()),
            "useful_candidates": int((cover[:, mask] & ~existing_cover[:, None]
                                      & (demand > 0)[:, None]).any(axis=0).sum()),
            "ceiling_coverage": coverage_share(reach, demand),
            "k30_coverage": evaluate_distances(distance, demand, tourism, RADIUS_M)["weighted_coverage"],
        })
    pd.DataFrame(source_rows).to_csv(output / "candidate_sources.csv", index=False)

    # ---- 3. Robustness of the 200 m / 30-site recommendation.
    reference = solve_mclp(cover, existing_cover, demand, BUDGET, limit).selected
    daytime = daytime_population(processed, grid, DAYTIME_HOURS)
    day_grid = grid.assign(population_total_lb=daytime)
    log_grid = grid.assign(**{
        column: np.log1p(grid[column]) for column in
        ("population_total_lb", "food_count", "convenience_count")
    })
    variants = []
    for (profile, weights) in {"baseline": config["demand_weights"], **SENSITIVITY_WEIGHTS}.items():
        for priority in config["tourism_lambda"]:
            variants.append((f"{profile} / lambda={priority}", grid, weights, priority))
    variants += [
        ("daytime population 09-21h", day_grid, config["demand_weights"], BASELINE_LAMBDA),
        ("log1p normalisation", log_grid, config["demand_weights"], BASELINE_LAMBDA),
    ]
    robust_rows = []
    for label, frame, weights, priority in variants:
        _, _, weight = demand_scores(frame, weights, priority)
        best = solve_mclp(cover, existing_cover, weight, BUDGET, limit).selected
        covered_best = existing_cover | cover[:, best].any(axis=1)
        covered_ref = existing_cover | cover[:, reference].any(axis=1)
        robust_rows.append({
            "variant": label,
            "existing_coverage": coverage_share(existing_cover, weight),
            "reoptimized_coverage": coverage_share(covered_best, weight),
            "reference_sites_coverage": coverage_share(covered_ref, weight),
            "common_sites": len(set(best) & set(reference)),
            "spearman_with_reference_demand": float(
                pd.Series(weight).rank().corr(pd.Series(demand).rank())
            ),
        })
    robust = pd.DataFrame(robust_rows)
    robust["regret_pp"] = 100 * (robust["reoptimized_coverage"] - robust["reference_sites_coverage"])
    robust.to_csv(output / "robustness.csv", index=False)
    population_spearman = float(pd.Series(daytime).rank().corr(grid["population_total_lb"].rank()))

    # ---- 4. Sub-grid evaluation at 200 m / 30 sites.
    gap = gap_score(demand, grid_existing, RADIUS_M)
    rng = np.random.default_rng(config["random_seed"])
    random_orders = [rng.permutation(len(sites)) for _ in range(config["random_repeats"])]
    methods = {
        "existing": [np.empty(0, dtype=int)],
        "population": [np.argsort(-grid["population_total_lb"].to_numpy()[associated_grid],
                                  kind="stable")[:BUDGET]],
        "distance": [np.argsort(-site_existing, kind="stable")[:BUDGET]],
        "gap": [np.argsort(-gap[associated_grid], kind="stable")[:BUDGET]],
        "random": [order[:BUDGET] for order in random_orders],
        "greedy": [greedy_mclp(cover, existing_cover, demand, BUDGET)],
        "mclp": [reference],
    }
    lattice_xy, owner = lattice_points(grid, LATTICE_M)
    lattice_weight = demand[owner] / np.bincount(owner, minlength=len(grid))[owner]
    lattice_existing = existing_tree.query(lattice_xy)[0]
    lattice_sites = cdist(lattice_xy, site_xy)
    boundary = gpd.read_file(processed / "study_boundary.gpkg").geometry.union_all()
    shop_xy = store_points(raw, boundary)
    shop_existing = existing_tree.query(shop_xy)[0]
    shop_sites = cdist(shop_xy, site_xy)

    # Disaggregated MCLP: optimise directly on the lattice points.
    lattice_cover = lattice_sites <= RADIUS_M
    lattice_existing_cover = lattice_existing <= RADIUS_M
    # Points with the same coverage pattern are merged into one demand group.
    pattern = np.column_stack((np.packbits(lattice_cover, axis=1), lattice_existing_cover))
    group = np.unique(pattern, axis=0, return_inverse=True)[1].ravel()
    grouped_weight = np.bincount(group, weights=lattice_weight)
    first = np.unique(group, return_index=True)[1]
    sub_solution = solve_mclp(lattice_cover[first], lattice_existing_cover[first],
                              grouped_weight, BUDGET, limit).selected
    methods["mclp_subgrid"] = [sub_solution]

    sub_rows = []
    for method, choices in methods.items():
        for repeat, chosen in enumerate(choices, start=1):
            grid_distance = nearest_after_installation(grid_existing, candidate_distances, chosen)
            lattice_distance = nearest_after_installation(lattice_existing, lattice_sites, chosen)
            shop_distance = nearest_after_installation(shop_existing, shop_sites, chosen)
            sub_rows.append({
                "method": method, "repeat": repeat, "new_sites": len(chosen),
                "grid_point_coverage": coverage_share(grid_distance <= RADIUS_M, demand),
                "subgrid_coverage": coverage_share(lattice_distance <= RADIUS_M, lattice_weight),
                "store_point_coverage": float(np.mean(shop_distance <= RADIUS_M)),
            })
    subgrid = pd.DataFrame(sub_rows)
    subgrid.to_csv(output / "subgrid_evaluation.csv", index=False)
    chosen_sites = []
    for method in ("mclp", "greedy", "mclp_subgrid"):
        picked = sites.iloc[methods[method][0]][["candidate_id", "label", "source", "x_m", "y_m"]]
        chosen_sites.append(picked.assign(method=method))
    pd.concat(chosen_sites).to_csv(output / "selected_sites_200m_k30.csv", index=False)
    # How far each reference site is from the nearest site picked by another method.
    nearby = {}
    for method in ("greedy", "mclp_subgrid"):
        gaps = cKDTree(site_xy[methods[method][0]]).query(site_xy[reference])[0]
        nearby[method] = {f"within_{d}m": float(np.mean(gaps <= d)) for d in (1, 150, 250)}

    summary = {
        "radius_m": RADIUS_M, "budget": BUDGET, "lattice_spacing_m": LATTICE_M,
        "lattice_points": int(len(lattice_xy)), "store_points": int(len(shop_xy)),
        "daytime_hours": [min(DAYTIME_HOURS), max(DAYTIME_HOURS)],
        "daytime_vs_24h_population_spearman": population_spearman,
        "subgrid_mclp_common_with_reference": len(set(sub_solution) & set(reference)),
        "greedy_common_with_reference": len(set(methods["greedy"][0]) & set(reference)),
        "reference_sites_near_alternative": nearby,
        "reference_sources": sites.iloc[reference]["source"].value_counts().to_dict(),
    }
    (output / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False),
                                         encoding="utf-8")
    print(curves.query("radius_m == 200").round(4).to_string())
    print(pd.DataFrame(source_rows).round(4).to_string())
    print(robust.round(4).to_string())
    print(subgrid.groupby("method").mean(numeric_only=True).round(4).to_string())
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
