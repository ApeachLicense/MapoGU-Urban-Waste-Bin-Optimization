"""Compute consistent coverage and distance metrics for site-selection methods."""
import numpy as np


def nearest_after_installation(existing_distance, candidate_distance, selected):
    if not len(selected):
        return existing_distance.copy()
    return np.minimum(existing_distance, candidate_distance[:, selected].min(axis=1))


def evaluate_distances(distance, weights, tourism_priority, radius_m):
    covered = distance <= radius_m
    relevant = weights > 0
    tourism = tourism_priority > 0
    weight_total = weights.sum()
    tourism_total = weights[tourism].sum()
    return {
        "weighted_coverage": float(weights[covered].sum() / weight_total) if weight_total else None,
        "weighted_distance_m": (
            float(np.average(distance[relevant], weights=weights[relevant]))
            if weight_total and np.isfinite(distance[relevant]).all() else None
        ),
        "tourism_area_coverage": (
            float(weights[covered & tourism].sum() / tourism_total) if tourism_total else None
        ),
    }
