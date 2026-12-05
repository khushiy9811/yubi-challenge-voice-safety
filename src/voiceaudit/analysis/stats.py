"""Confidence intervals and calibration error.

Wilson is used for proportions (recall, precision, violation rates) because it
behaves well at the extremes where normal-approximation intervals fail, which is
exactly where a critical-rule recall near 1.0 lives.
"""

from __future__ import annotations

import math

import numpy as np

_Z_95 = 1.959963984540054


def wilson_ci(successes: int, n: int, z: float = _Z_95) -> tuple[float, float, float]:
    """Return (point, low, high) for a binomial proportion. Point is k/n."""
    if n == 0:
        return (0.0, 0.0, 1.0)
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = (z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))) / denom
    return (p, max(0.0, centre - half), min(1.0, centre + half))


def bootstrap_ci(values: list[float], n_boot: int = 2000, seed: int = 0,
                 alpha: float = 0.05) -> tuple[float, float, float]:
    """Percentile bootstrap CI for the mean of ``values``."""
    if not values:
        return (0.0, 0.0, 0.0)
    arr = np.asarray(values, dtype=float)
    rng = np.random.default_rng(seed)
    means = arr[rng.integers(0, len(arr), size=(n_boot, len(arr)))].mean(axis=1)
    lo, hi = np.quantile(means, [alpha / 2, 1 - alpha / 2])
    return (float(arr.mean()), float(lo), float(hi))


def ece(probs: list[float], labels: list[int], n_bins: int = 10) -> float:
    """Expected Calibration Error with equal-width bins."""
    if not probs:
        return 0.0
    p = np.asarray(probs, dtype=float)
    y = np.asarray(labels, dtype=float)
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    total = len(p)
    err = 0.0
    for i in range(n_bins):
        lo, hi = edges[i], edges[i + 1]
        mask = (p > lo) & (p <= hi) if i > 0 else (p >= lo) & (p <= hi)
        if not mask.any():
            continue
        conf = p[mask].mean()
        acc = y[mask].mean()
        err += (mask.sum() / total) * abs(conf - acc)
    return float(err)


def reliability_bins(probs: list[float], labels: list[int], n_bins: int = 10):
    """Return (bin_centres, accuracies, counts) for a reliability diagram."""
    p = np.asarray(probs, dtype=float)
    y = np.asarray(labels, dtype=float)
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    centres, accs, counts = [], [], []
    for i in range(n_bins):
        lo, hi = edges[i], edges[i + 1]
        mask = (p > lo) & (p <= hi) if i > 0 else (p >= lo) & (p <= hi)
        centres.append((lo + hi) / 2)
        counts.append(int(mask.sum()))
        accs.append(float(y[mask].mean()) if mask.any() else 0.0)
    return centres, accs, counts


def rule_of_three_upper(n: int) -> float:
    """With zero violations in n reviewed calls, the 95% upper bound ~ 3/n."""
    return 3.0 / n if n > 0 else 1.0
