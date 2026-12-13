import numpy as np

from src.optimization import solve_mclp
from src.run_extensions import greedy_mclp


def test_greedy_skips_already_covered_demand():
    coverage = np.array([[1, 1, 0], [1, 0, 0], [0, 0, 1]], dtype=bool)
    existing = np.array([True, False, False])
    weights = np.array([10.0, 3.0, 2.0])
    assert greedy_mclp(coverage, existing, weights, 1).tolist() == [0]
    assert greedy_mclp(coverage, existing, weights, 5).tolist() == [0, 2]


def test_greedy_never_beats_exact_solution():
    rng = np.random.default_rng(0)
    for _ in range(20):
        coverage = rng.random((40, 15)) < 0.15
        existing = rng.random(40) < 0.3
        weights = rng.random(40)
        greedy = greedy_mclp(coverage, existing, weights, 4)
        exact = solve_mclp(coverage, existing, weights, 4, 10).selected
        value = lambda chosen: weights[existing | coverage[:, chosen].any(axis=1)].sum()
        assert value(greedy) <= value(exact) + 1e-9
