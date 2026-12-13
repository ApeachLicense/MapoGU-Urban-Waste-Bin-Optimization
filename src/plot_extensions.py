"""Figures for the extended checks (run after run_experiments and run_extensions)."""
import json

import geopandas as gpd
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.ticker import PercentFormatter
from mpl_toolkits.axes_grid1.anchored_artists import AnchoredSizeBar

from src.settings import ROOT

LABELS = {"mclp": "MCLP", "greedy": "Greedy MCLP", "gap": "Gap", "population": "Population",
          "distance": "Distance", "random": "Random mean"}
COLORS = {"mclp": "#144552", "greedy": "#d99a2b", "gap": "#bd6544", "population": "#6750a4",
          "distance": "#77838e", "random": "#378671"}


def coverage_curves(config, results, output):
    rows = pd.read_csv(results / "scenario_metrics.csv")
    rows = rows.query("weight_profile == 'baseline' and tourism_lambda == 0.5")
    summary = rows.groupby(["radius_m", "budget", "method"], as_index=False)["weighted_coverage"].mean()
    extra = pd.read_csv(output / "greedy_and_ceiling.csv")
    summary = pd.concat([summary, extra.query("method == 'greedy'")[summary.columns]])
    ceilings = extra.groupby("radius_m")["ceiling_coverage"].first()

    fig, axes = plt.subplots(1, 3, figsize=(12, 4), sharey=True, layout="constrained")
    for radius, ax in zip(config["service_radius_m"], axes, strict=True):
        ax.axhline(ceilings[radius], color="#9aa5ad", linestyle=":", linewidth=1.3,
                   label="Ceiling (all candidates)")
        for method, label in LABELS.items():
            subset = summary.loc[summary["radius_m"].eq(radius) & summary["method"].eq(method)]
            subset = subset.sort_values("budget")
            style = {"linestyle": "--", "marker": "s", "markersize": 3} if method == "greedy" else \
                {"marker": "o", "markersize": 3.5}
            ax.plot(subset["budget"], subset["weighted_coverage"], color=COLORS[method],
                    linewidth=2 if method == "mclp" else 1.3, label=label, **style)
        ax.set_title(f"{radius} m service radius")
        ax.set_xlabel("Maximum number of new sites")
        ax.set_ylim(0, 1.02)
        ax.yaxis.set_major_formatter(PercentFormatter(1))
        ax.grid(axis="y", alpha=0.22)
        ax.spines[["top", "right"]].set_visible(False)
    axes[0].set_ylabel("Demand-weighted coverage")
    fig.legend(*axes[0].get_legend_handles_labels(), loc="outside lower center", ncols=7,
               frameon=False, fontsize=9)
    fig.savefig(output / "coverage_curves_v2.png", dpi=180, bbox_inches="tight")
    plt.close(fig)


def aggregation_map(processed, output):
    boundary = gpd.read_file(processed / "study_boundary.gpkg")
    bins = gpd.read_file(processed / "existing_bins.gpkg")
    region = boundary.geometry.iloc[0].buffer(220)
    nearby = bins.loc[bins["accepts_general"] & bins.geometry.intersects(region)]
    sites = pd.read_csv(output / "selected_sites_200m_k30.csv")
    grid_sites = sites.query("method == 'mclp'")
    sub_sites = sites.query("method == 'mclp_subgrid'")
    common = set(grid_sites["candidate_id"]) & set(sub_sites["candidate_id"])

    fig, ax = plt.subplots(figsize=(8.5, 5.5), layout="constrained")
    boundary.plot(ax=ax, facecolor="#edf4f6", edgecolor="#477282", linewidth=1)
    ax.scatter(nearby.geometry.x, nearby.geometry.y, s=11, c="#6f8193", alpha=0.45,
               label="Existing general-waste sites")
    only_grid = grid_sites.loc[~grid_sites["candidate_id"].isin(common)]
    only_sub = sub_sites.loc[~sub_sites["candidate_id"].isin(common)]
    both = grid_sites.loc[grid_sites["candidate_id"].isin(common)]
    ax.scatter(only_grid["x_m"], only_grid["y_m"], s=42, c="#c1532d", edgecolors="white",
               linewidths=0.7, label="Grid-point MCLP only")
    ax.scatter(only_sub["x_m"], only_sub["y_m"], s=42, facecolors="none", edgecolors="#1f6f8b",
               linewidths=1.6, label="Sub-grid MCLP only")
    ax.scatter(both["x_m"], both["y_m"], s=52, c="#144552", marker="D", edgecolors="white",
               linewidths=0.7, label="Selected by both")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.01), ncols=4, frameon=False, fontsize=9)
    ax.add_artist(AnchoredSizeBar(ax.transData, 1000, "1 km", "upper left",
                                  color="#475569", frameon=False, size_vertical=25))
    ax.set_title("200 m | 30 sites | grid-point vs 25 m sub-grid demand", loc="left")
    ax.set_axis_off()
    fig.savefig(output / "aggregation_sites.png", dpi=180, bbox_inches="tight")
    plt.close(fig)


def main():
    config = json.loads((ROOT / "config" / "experiment.json").read_text(encoding="utf-8"))
    output = ROOT / "results" / "extensions"
    coverage_curves(config, ROOT / "results", output)
    aggregation_map(ROOT / "data" / "processed", output)


if __name__ == "__main__":
    main()
