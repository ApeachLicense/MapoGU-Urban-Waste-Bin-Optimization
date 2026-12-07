"""Construct demand, tourism priority and gap scores from grid features."""
import numpy as np

FEATURES = {
    "population": "population_total_lb",
    "food": "food_count",
    "convenience": "convenience_count",
}


def normalize(values):
    values = np.asarray(values, dtype=float)
    if not values.size:
        return values
    if np.any(np.isinf(values)) or np.any(values < 0):
        raise ValueError("Demand inputs must be finite and nonnegative")
    values = np.nan_to_num(values, nan=0.0)
    lower, upper = values.min(), values.max()
    if lower == upper:
        return np.full_like(values, float(upper > 0))
    return (values - lower) / (upper - lower)


def demand_scores(grid, weights, tourism_lambda):
    if set(weights) != set(FEATURES):
        raise ValueError("Demand weights must correspond to the three model inputs")
    coefficients = np.array([weights[name] for name in FEATURES], dtype=float)
    if (not np.isfinite(coefficients).all() or np.any(coefficients < 0)
            or not np.isclose(coefficients.sum(), 1)):
        raise ValueError("Demand weights must be nonnegative and sum to one")
    if not np.isfinite(tourism_lambda) or tourism_lambda < 0:
        raise ValueError("Tourism priority must be nonnegative")
    scaled = np.column_stack([normalize(grid[column]) for column in FEATURES.values()])
    demand = scaled @ coefficients
    tourism = normalize(grid["tourism_count"])
    return demand, tourism, demand * (1 + tourism_lambda * tourism)


def gap_score(weighted_demand, nearest_existing_m, radius_m):
    if not np.isfinite(radius_m) or radius_m <= 0:
        raise ValueError("Service radius must be positive")
    return weighted_demand * np.minimum(nearest_existing_m / radius_m, 1)
