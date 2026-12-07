"""Maximum coverage with existing facilities and an at-most-K budget."""
from dataclasses import dataclass

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import csr_matrix, hstack, identity, vstack


@dataclass(frozen=True)
class Solution:
    selected: np.ndarray
    status: str
    relative_gap: float | None = None


def solve_mclp(coverage, existing_coverage, weights, budget, time_limit_s):
    coverage = np.asarray(coverage, dtype=bool)
    existing_coverage = np.asarray(existing_coverage, dtype=bool)
    weights = np.asarray(weights, dtype=float)
    if coverage.ndim != 2 or weights.ndim != 1 or coverage.shape[0] != len(weights):
        raise ValueError("Coverage must have one row per demand weight")
    if existing_coverage.shape != weights.shape or not np.isfinite(weights).all():
        raise ValueError("Existing coverage and weights must describe the same demand")
    if np.any(weights < 0) or not isinstance(budget, (int, np.integer)) or budget < 0:
        raise ValueError("Weights and the integer budget must be nonnegative")
    if not np.isfinite(time_limit_s) or time_limit_s <= 0:
        raise ValueError("Solver time limit must be positive")
    if not budget:
        return Solution(np.empty(0, dtype=int), "optimal", 0.0)

    addable = (~existing_coverage) & (weights > 0) & coverage.any(axis=1)
    relevant = coverage[addable]
    candidates = np.flatnonzero(relevant.any(axis=0))
    if not len(candidates):
        return Solution(np.empty(0, dtype=int), "optimal", 0.0)

    points, sites = len(relevant), len(candidates)
    covering = hstack((-csr_matrix(relevant[:, candidates], dtype=float), identity(points)))
    limit = csr_matrix(np.r_[np.ones(sites), np.zeros(points)].reshape(1, -1))
    constraints = LinearConstraint(
        vstack((covering, limit), format="csc"), np.full(points + 1, -np.inf),
        np.r_[np.zeros(points), min(budget, sites)],
    )
    result = milp(
        c=np.r_[np.zeros(sites), -weights[addable]], integrality=np.ones(sites + points),
        bounds=Bounds(0, 1), constraints=constraints,
        options={"time_limit": time_limit_s, "mip_rel_gap": 0.0},
    )
    if result.x is None or result.status not in {0, 1}:
        raise RuntimeError(f"MCLP failed with status {result.status}: {result.message}")
    selected = candidates[result.x[:sites] > 0.5]
    covered_counts = relevant[:, selected].sum(axis=1)
    kept = []
    for site in reversed(selected):
        served = relevant[:, site]
        if np.any(covered_counts[served] == 1):
            kept.append(site)
        else:
            covered_counts[served] -= 1
    selected = np.asarray(kept[::-1], dtype=int)
    actual_gain = float(weights[addable][covered_counts > 0].sum())
    if len(selected) > budget or not np.isclose(actual_gain, -result.fun, rtol=1e-6, atol=1e-6):
        raise RuntimeError("Selected sites do not reproduce the solver objective")
    gap = getattr(result, "mip_gap", None)
    return Solution(selected, "optimal" if result.status == 0 else "time_limit", gap)
