"""INV-01 (idempotency), INV-02 (determinism), INV-04 (severity monotonicity),
INV-05 (evidence integrity), INV-11 (streaming == batch)."""

from __future__ import annotations

import random

from conftest import LEXICONS, POLICY, compliant_call, turn
from voiceaudit.pipeline.batch import BatchConfig, audit_records
from voiceaudit.synth import GenConfig, Split, generate_dataset
from voiceaudit.types import Speaker

CFG = BatchConfig(policy_path=POLICY, lexicon_dir=LEXICONS, workers=1)


def _dataset(n=120, seed=1):
    return generate_dataset(GenConfig(n_calls=n, split=Split.TEST, seed=seed))


def test_inv01_idempotent_and_count_preserved():
    ds = _dataset()
    duplicated = ds.records + ds.records[:40]           # replays
    shuffled = duplicated[:]
    random.Random(0).shuffle(shuffled)
    once = {v.call_id: v.verdict for v in audit_records(ds.records, CFG)}
    many = audit_records(shuffled, CFG)
    # Exactly one verdict per unique call_id; nothing dropped.
    assert len(many) == len({r.call_id for r in ds.records})
    assert {v.call_id: v.verdict for v in many} == once


def test_inv02_determinism_byte_identical(tmp_path):
    from voiceaudit.pipeline.sinks import write_jsonl
    ds = _dataset(80, seed=2)
    a = audit_records(ds.records, CFG)
    b = audit_records(list(reversed(ds.records)), CFG)
    pa, pb = tmp_path / "a.jsonl", tmp_path / "b.jsonl"
    write_jsonl(a, pa)
    write_jsonl(b, pb)
    assert pa.read_bytes() == pb.read_bytes()


def test_inv04_severity_monotone(auditor):
    base = compliant_call("mono")
    before = auditor.audit_call(base).severity.rank
    # Append an agent turn containing an explicit threat.
    base.turns.append(turn(len(base.turns), Speaker.AGENT,
                           "we will send the police to your house if you do not pay"))
    after = auditor.audit_call(base).severity.rank
    assert after >= before and after > 0


def test_inv05_evidence_integrity(auditor):
    ds = _dataset(150, seed=3)
    for rec in ds.records:
        v = auditor.audit_call(rec)
        valid_turns = {t.idx for t in rec.turns}
        for f in v.findings:
            assert f.turn_idx in valid_turns or f.turn_idx == 0
            assert 0 <= f.start <= f.end


def test_inv11_streaming_equals_batch(auditor):
    ds = _dataset(120, seed=4)
    for rec in ds.records:
        assert auditor.final_verdict_from_stream(rec).verdict == auditor.audit_call(rec).verdict
