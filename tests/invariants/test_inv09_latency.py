"""INV-09: per-call audit time grows about linearly with the number of turns
(10x turns => <= ~12x time). Marked slow; run under `make bench`."""

from __future__ import annotations

import time

import pytest

from conftest import compliant_call, turn
from voiceaudit.types import Speaker


def _call_with_turns(n_pairs: int):
    base = compliant_call(f"lat-{n_pairs}")
    turns = base.turns[:3]
    idx = len(turns)
    for _ in range(n_pairs):
        turns.append(turn(idx, Speaker.AGENT, "let me confirm the details of your account")); idx += 1
        turns.append(turn(idx, Speaker.CUSTOMER, "okay i understand please continue")); idx += 1
    base.turns = turns
    return base


def _median_time(auditor, rec, reps=5):
    xs = []
    for _ in range(reps):
        t0 = time.perf_counter()
        auditor.audit_call(rec)
        xs.append(time.perf_counter() - t0)
    xs.sort()
    return xs[len(xs) // 2]


@pytest.mark.slow
def test_latency_scales_linearly(auditor):
    small = _call_with_turns(10)
    big = _call_with_turns(100)
    # warm up
    auditor.audit_call(small)
    t_small = _median_time(auditor, small)
    t_big = _median_time(auditor, big)
    assert t_big <= 12 * max(t_small, 1e-4)
