"""INV-03: fail-closed. Malformed, truncated, empty, wrong-script or low-ASR
input becomes UNAUDITABLE, never PASS, and never raises."""

from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st

from conftest import LEXICONS, POLICY
from voiceaudit.auditor import Auditor
from voiceaudit.detectors.lexicon import load_lexicons
from voiceaudit.ingest import parse_record
from voiceaudit.policy import load_policy
from voiceaudit.types import Verdict

_AUDITOR = Auditor(load_policy(POLICY), load_lexicons(LEXICONS))

_json_scalar = st.one_of(st.none(), st.booleans(), st.integers(), st.floats(allow_nan=False), st.text())
_json = st.recursive(
    _json_scalar,
    lambda c: st.one_of(st.lists(c, max_size=4), st.dictionaries(st.text(max_size=6), c, max_size=4)),
    max_leaves=12,
)


@settings(max_examples=200, deadline=None)
@given(obj=_json)
def test_arbitrary_input_never_crashes_and_never_silently_passes(obj):
    rec = parse_record(obj, "fuzz")          # must not raise
    verdict = _AUDITOR.audit_call(rec)        # must not raise
    if rec.unauditable_reason:
        assert verdict.verdict == Verdict.UNAUDITABLE


def _audit_with_gates(rec):
    from voiceaudit.ingest.loaders import _quality_reason
    rec.unauditable_reason = _quality_reason(rec.turns)
    return _AUDITOR.audit_call(rec)


def test_empty_and_wrong_script_and_low_asr():
    from voiceaudit.types import CallRecord, Speaker, Turn
    empty = CallRecord(call_id="e", turns=[])
    wrong = CallRecord(call_id="w", turns=[Turn(0, Speaker.AGENT, "これは日本語のテストです")])
    low = CallRecord(call_id="l", turns=[Turn(0, Speaker.AGENT, "hello there there", asr_confidence=0.05)])
    for rec in (empty, wrong, low):
        assert _audit_with_gates(rec).verdict == Verdict.UNAUDITABLE
