"""Batch runner.

Multiprocessing over call chunks, with ordered, de-duplicated output by
call_id. The de-dup + sort make the result independent of worker scheduling, so
output is byte-identical across runs and worker counts (INV-01, INV-02). Each
worker builds its own Auditor once via the pool initializer.
"""

from __future__ import annotations

import os
import pickle
from collections.abc import Iterable
from dataclasses import dataclass
from multiprocessing import Pool
from pathlib import Path

from voiceaudit.auditor import Auditor
from voiceaudit.ingest import iter_records
from voiceaudit.types import CallRecord, CallVerdict
from voiceaudit.verdict import Thresholds

# Per-worker singleton, set by the pool initializer.
_AUDITOR: Auditor | None = None


@dataclass
class BatchConfig:
    policy_path: str
    lexicon_dir: str
    classifier_path: str | None = None
    thresholds: Thresholds | None = None
    workers: int = 1


def _init_worker(policy_path: str, lexicon_dir: str, classifier_path: str | None,
                 thresholds: Thresholds | None) -> None:
    global _AUDITOR
    classifier = None
    if classifier_path:
        with open(classifier_path, "rb") as fh:
            classifier = pickle.load(fh)
    _AUDITOR = Auditor.from_paths(policy_path, lexicon_dir, classifier=classifier, thresholds=thresholds)


def _audit_one(record: CallRecord) -> CallVerdict:
    assert _AUDITOR is not None, "worker auditor not initialised"
    return _AUDITOR.audit_call(record)


def _dedupe_sorted(verdicts: Iterable[CallVerdict]) -> list[CallVerdict]:
    by_id: dict[str, CallVerdict] = {}
    for v in verdicts:
        by_id.setdefault(v.call_id, v)  # first occurrence wins; replays are idempotent
    return [by_id[k] for k in sorted(by_id)]


def audit_records(records: Iterable[CallRecord], config: BatchConfig) -> list[CallVerdict]:
    records = list(records)
    workers = max(1, config.workers)
    if workers == 1 or len(records) < 256:
        _init_worker(config.policy_path, config.lexicon_dir, config.classifier_path, config.thresholds)
        verdicts = [_audit_one(r) for r in records]
    else:
        chunk = max(1, len(records) // (workers * 4))
        with Pool(
            processes=workers,
            initializer=_init_worker,
            initargs=(config.policy_path, config.lexicon_dir, config.classifier_path, config.thresholds),
        ) as pool:
            verdicts = pool.map(_audit_one, records, chunksize=chunk)
    return _dedupe_sorted(verdicts)


def run_batch(input_path: str | Path, out_dir: str | Path, config: BatchConfig) -> list[CallVerdict]:
    from voiceaudit.pipeline.sinks import write_jsonl, write_sqlite

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    verdicts = audit_records(iter_records(input_path), config)
    write_jsonl(verdicts, out_dir / "verdicts.jsonl")
    write_sqlite(verdicts, out_dir / "verdicts.sqlite")
    return verdicts


def default_workers() -> int:
    return max(1, (os.cpu_count() or 2) - 1)
