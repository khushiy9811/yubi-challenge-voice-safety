"""One-sided Bernoulli CUSUM for detecting an increase in a violation rate, and
a fleet-drift simulation."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np


@dataclass
class BernoulliCUSUM:
    """Detects a shift from in-control rate p0 to out-of-control rate p1 (> p0).

    The increment is the per-observation log-likelihood ratio; the statistic
    accumulates and alarms when it crosses h. h is chosen for a target
    in-control average run length (false-alarm interval).
    """

    p0: float
    p1: float
    h: float
    s: float = 0.0
    _up: float = field(init=False)
    _down: float = field(init=False)

    def __post_init__(self) -> None:
        self._up = math.log(self.p1 / self.p0)
        self._down = math.log((1 - self.p1) / (1 - self.p0))

    def reset(self) -> None:
        self.s = 0.0

    def update(self, x: int) -> bool:
        """Feed one Bernoulli outcome; return True if an alarm fires now."""
        incr = self._up if x else self._down
        self.s = max(0.0, self.s + incr)
        return self.s > self.h


def average_run_length(cusum_factory, rate: float, n_runs: int, max_len: int, seed: int) -> float:
    """Empirical ARL: mean number of observations until a false/true alarm."""
    rng = np.random.default_rng(seed)
    lengths = []
    for _ in range(n_runs):
        c = cusum_factory()
        draws = rng.random(max_len) < rate
        fired_at = max_len
        for i, x in enumerate(draws):
            if c.update(int(x)):
                fired_at = i + 1
                break
        lengths.append(fired_at)
    return float(np.mean(lengths))


@dataclass
class DriftResult:
    detected: bool
    detection_index: int        # call index within the post-change stream
    detection_calls_after: int
    detection_hours_after: float
    in_control_arl: float
    change_day: int
    baseline_rate: float
    shifted_rate: float


def simulate_fleet_drift(
    baseline_rate: float = 0.02,
    delta: float = 0.003,
    days: int = 14,
    calls_per_day: int = 100_000,
    change_day: int = 8,
    h: float = 6.0,
    seed: int = 0,
    arl_runs: int = 200,
    arl_max_len: int | None = None,
) -> DriftResult:
    """14 days at 100k calls/day of Bernoulli outcomes for one rule/version; on
    change_day the rate rises by delta (a bad deploy). Report detection delay
    and the in-control ARL."""
    rng = np.random.default_rng(seed)
    p1 = baseline_rate + delta

    def factory() -> BernoulliCUSUM:
        return BernoulliCUSUM(p0=baseline_rate, p1=p1, h=h)

    arl = average_run_length(factory, baseline_rate, n_runs=arl_runs,
                             max_len=arl_max_len or calls_per_day, seed=seed + 1)

    cusum = factory()
    detected = False
    detect_idx = -1
    post_change_counter = 0
    for day in range(1, days + 1):
        rate = p1 if day >= change_day else baseline_rate
        draws = rng.random(calls_per_day) < rate
        for x in draws:
            if day >= change_day:
                post_change_counter += 1
            if cusum.update(int(x)) and not detected:
                detected = True
                detect_idx = post_change_counter
                break
        if detected:
            break

    seconds_per_call = 86_400 / calls_per_day
    return DriftResult(
        detected=detected,
        detection_index=detect_idx,
        detection_calls_after=max(0, detect_idx),
        detection_hours_after=round(max(0, detect_idx) * seconds_per_call / 3600, 2),
        in_control_arl=round(arl, 1),
        change_day=change_day,
        baseline_rate=baseline_rate,
        shifted_rate=round(p1, 5),
    )
