from itertools import combinations

import numpy as np
import pytest

from src.demand_model import gap_score, normalize
from src.evaluation import evaluate_distances, nearest_after_installation
from src.optimization import solve_mclp


def test_mclp_matches_exhaustive_search_with_existing_and_unused_sites():
    coverage = np.array([
        [1, 0, 0, 1, 0],
        [1, 1, 0, 0, 0],
        [0, 1, 1, 0, 0],
        [0, 0, 0, 0, 0],
    ], dtype=bool)
    existing = np.array([True, False, False, False])
    weights = np.array([100.0, 5.0, 3.0, 12.0])
    for budget in (0, 1, 2, 9):
        solution = solve_mclp(coverage, existing, weights, budget, time_limit_s=10)
        expected = max(
            weights[existing | coverage[:, list(subset)].any(axis=1)].sum()
            for size in range(min(budget, coverage.shape[1]) + 1)
            for subset in combinations(range(coverage.shape[1]), size)
        )
        actual = weights[existing | coverage[:, solution.selected].any(axis=1)].sum()
        assert actual == pytest.approx(expected)
        assert len(solution.selected) <= budget
        assert solution.status == "optimal"


def test_zero_demand_and_empty_budget_remain_well_defined():
    distances = nearest_after_installation(np.array([0, np.inf]), np.empty((2, 0)), [])
    assert evaluate_distances(distances, np.zeros(2), np.ones(2), 100) == {
        "weighted_coverage": None, "weighted_distance_m": None, "tourism_area_coverage": None,
    }
    assert np.allclose(gap_score(np.array([1.0, 0.5]), distances, 100), [0, 0.5])
    assert np.array_equal(normalize([0, np.nan]), [0, 0])
    assert np.array_equal(normalize([5, 5]), [1, 1])
