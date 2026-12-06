"""Throughput and latency benchmarks.

Compares against the fleet requirement: 100k calls/day ~ 1.16 calls/s average,
with a 10x peak factor assumed. Every number here comes from a timed run.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np

from voiceaudit.auditor import Auditor
from voiceaudit.pipeline.batch import BatchConfig, audit_records
from voiceaudit.types import CallRecord

_CALLS_PER_DAY = 100_000
_AVG_RATE = _CALLS_PER_DAY / 86_400  # ~1.16 calls/s
_PEAK_FACTOR = 10


@dataclass
class ThroughputResult:
    n_calls: int
    wall_seconds: float
    calls_per_second: float
    workers: int
    headroom_vs_peak: float  # calls_per_second / (avg_rate * peak_factor)


@dataclass
class LatencyResult:
    p50_ms: float
    p95_ms: float
    p99_ms: float
    n: int


def throughput(auditor_cfg: BatchConfig, records: list[CallRecord]) -> ThroughputResult:
    start = time.perf_counter()
    audit_records(records, auditor_cfg)
    wall = time.perf_counter() - start
    cps = len(records) / wall if wall > 0 else 0.0
    return ThroughputResult(
        n_calls=len(records), wall_seconds=round(wall, 2), calls_per_second=round(cps, 1),
        workers=auditor_cfg.workers, headroom_vs_peak=round(cps / (_AVG_RATE * _PEAK_FACTOR), 1),
    )


def latency_profile(auditor: Auditor, records: list[CallRecord]) -> LatencyResult:
    times_ms: list[float] = []
    for r in records:
        t0 = time.perf_counter()
        auditor.audit_call(r)
        times_ms.append((time.perf_counter() - t0) * 1000)
    arr = np.asarray(times_ms)
    return LatencyResult(
        p50_ms=round(float(np.percentile(arr, 50)), 3),
        p95_ms=round(float(np.percentile(arr, 95)), 3),
        p99_ms=round(float(np.percentile(arr, 99)), 3),
        n=len(records),
    )
