"""Risk-weighted stratified QA sampling with a Horvitz-Thompson estimator.

Human reviewers are scarce (about 500/day), so REVIEW calls and high scores get
a higher inclusion probability. The HT estimator corrects for the unequal
probabilities to give an unbiased estimate of the true fleet violation rate, and
its variance is compared against uniform sampling (CLAUDE.md §5.8).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from voiceaudit.types import CallVerdict, Verdict


def _risk_score(v: CallVerdict) -> float:
    if v.verdict == Verdict.FAIL:
        return 1.0
    if v.verdict == Verdict.REVIEW:
        return 0.6
    if v.verdict == Verdict.UNAUDITABLE:
        return 0.3
    return 0.05  # PASS: still a small chance so the estimate stays unbiased


def inclusion_probabilities(verdicts: list[CallVerdict], capacity: int) -> np.ndarray:
    weights = np.array([_risk_score(v) for v in verdicts], dtype=float)
    expected = capacity * weights / weights.sum()
    return np.clip(expected, 1e-6, 1.0)


@dataclass
class HTEstimate:
    estimate: float
    variance: float
    uniform_variance: float
    n_sampled: int


def risk_weighted_sample(verdicts: list[CallVerdict], capacity: int, seed: int = 0) -> list[int]:
    rng = np.random.default_rng(seed)
    pi = inclusion_probabilities(verdicts, capacity)
    draws = rng.random(len(verdicts))
    return [i for i in range(len(verdicts)) if draws[i] < pi[i]]


def horvitz_thompson(
    verdicts: list[CallVerdict], truth: list[int], capacity: int, seed: int = 0
) -> HTEstimate:
    """Estimate the true violation rate from a risk-weighted sample. ``truth[i]``
    is the ground-truth violation indicator (from a human review; in the study it
    comes from injection labels)."""
    n = len(verdicts)
    pi = inclusion_probabilities(verdicts, capacity)
    sampled = risk_weighted_sample(verdicts, capacity, seed)
    total = sum(truth[i] / pi[i] for i in sampled)
    estimate = total / n
    # HT variance under Poisson sampling.
    var = sum((1 - pi[i]) / (pi[i] ** 2) * (truth[i] ** 2) for i in sampled) / (n * n)
    # Uniform sampling of the same expected size, for comparison.
    p_uniform = min(1.0, capacity / n)
    p_hat = np.mean(truth) if truth else 0.0
    uniform_var = p_hat * (1 - p_hat) / max(1, int(capacity)) if p_uniform < 1 else 0.0
    return HTEstimate(estimate=float(estimate), variance=float(var),
                      uniform_variance=float(uniform_var), n_sampled=len(sampled))
