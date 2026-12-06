import math

import pytest

from voiceaudit.analysis.stats import bootstrap_ci, ece, rule_of_three_upper, wilson_ci


def test_wilson_bounds_and_point():
    p, lo, hi = wilson_ci(8, 10)
    assert p == 0.8 and 0 <= lo < p < hi <= 1
    # Degenerate n=0 returns the widest interval.
    assert wilson_ci(0, 0) == (0.0, 0.0, 1.0)
    # All successes: upper bound is 1, lower < 1.
    _, lo1, hi1 = wilson_ci(10, 10)
    assert hi1 == pytest.approx(1.0) and lo1 < 1.0


def test_bootstrap_ci_brackets_mean():
    vals = [0.0, 1.0] * 50
    mean, lo, hi = bootstrap_ci(vals, n_boot=500, seed=1)
    assert abs(mean - 0.5) < 1e-9 and lo < mean < hi


def test_ece_perfectly_calibrated_is_low():
    probs = [0.0] * 50 + [1.0] * 50
    labels = [0] * 50 + [1] * 50
    assert ece(probs, labels) < 1e-9


def test_rule_of_three():
    assert math.isclose(rule_of_three_upper(300), 0.01)
