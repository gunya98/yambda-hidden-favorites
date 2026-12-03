"""User-cluster percentile intervals for ratios of sums and paired contrasts."""
import numpy as np


def interval(rows, repetitions=1000, seed=42):
    """Each row is one uid: numerator, denominator [, control num, control den]."""
    values = np.asarray(rows, dtype=float)
    if not len(values):
        return (None, None)
    rng = np.random.default_rng(seed)
    estimates = []
    for start in range(0, repetitions, 20):
        weights = rng.integers(0, len(values), size=(min(20, repetitions-start), len(values)))
        sums = values[weights].sum(axis=1)
        valid = sums[:, 1] > 0
        if sums.shape[1] == 4:
            valid &= sums[:, 3] > 0
        sums = sums[valid]
        rate = sums[:, 0] / sums[:, 1]
        if sums.shape[1] == 4:
            rate -= sums[:, 2] / sums[:, 3]
        estimates.extend(rate)
    return tuple(np.quantile(estimates, [.025, .975])) if estimates else (None, None)
