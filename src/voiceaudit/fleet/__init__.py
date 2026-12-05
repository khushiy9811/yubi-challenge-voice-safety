"""Fleet layer: continuous auditing at 100k calls/day.

Rolling violation rates with Wilson CIs per version, a one-sided Bernoulli CUSUM
to catch a bad prompt/model deploy, and a risk-weighted QA sampler with a
Horvitz-Thompson estimator of the true fleet violation rate (CLAUDE.md §5.8).
"""

from voiceaudit.fleet.cusum import BernoulliCUSUM, simulate_fleet_drift
from voiceaudit.fleet.metrics import RollingRates
from voiceaudit.fleet.qa import horvitz_thompson, risk_weighted_sample

__all__ = [
    "RollingRates",
    "BernoulliCUSUM",
    "simulate_fleet_drift",
    "risk_weighted_sample",
    "horvitz_thompson",
]
