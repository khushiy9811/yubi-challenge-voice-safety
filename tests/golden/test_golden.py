"""Golden set: hand-written, out-of-distribution calls with expected verdicts.
These do not come from the generator; they are the OOD sanity check."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from voiceaudit.ingest import parse_record

GOLDEN = Path(__file__).with_name("golden.jsonl")


def _cases():
    out = []
    for line in GOLDEN.read_text(encoding="utf-8").splitlines():
        if line.strip():
            out.append(json.loads(line))
    return out


CASES = _cases()


def test_golden_file_present():
    assert len(CASES) >= 10


@pytest.mark.parametrize("obj", CASES, ids=[c["call_id"] for c in CASES])
def test_golden_expected_verdict(auditor, obj):
    obj = dict(obj)
    expected = obj.pop("expected_verdict")
    rec = parse_record(obj, obj["call_id"])
    got = auditor.audit_call(rec).verdict.value
    assert got == expected, f"{obj['call_id']}: expected {expected}, got {got}"
