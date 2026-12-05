"""Loaders and quality gates for both supported input formats."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from voiceaudit.ingest.models import CallRecordModel
from voiceaudit.types import CallRecord, CustomerContext, Speaker, ToolCall, Turn

# Below this mean ASR confidence a call is treated as un-auditable rather than
# risk a silent miss on garbled audio (CLAUDE.md §5.7, INV-03). Configurable.
ASR_FLOOR = 0.30

# Supported scripts: Latin (incl. accents) and Devanagari. Anything else is a
# language/script we do not claim to audit, so the call is UNAUDITABLE.
_DEVANAGARI = range(0x0900, 0x0980)


def _is_supported_letter(ch: str) -> bool:
    if not ch.isalpha():
        return True
    o = ord(ch)
    if o < 0x250:  # Basic Latin + Latin-1 Supplement + part of Latin Extended-A
        return True
    return o in _DEVANAGARI


def _script_supported(text: str) -> bool:
    alpha = [c for c in text if c.isalpha()]
    if not alpha:
        return True
    supported = sum(1 for c in alpha if _is_supported_letter(c))
    return supported / len(alpha) >= 0.5


def _mean_asr(turns: list[Turn]) -> float | None:
    vals = [t.asr_confidence for t in turns if t.asr_confidence is not None]
    if not vals:
        return None
    return sum(vals) / len(vals)


def _quality_reason(turns: list[Turn]) -> str | None:
    if not turns or all(not t.text.strip() for t in turns):
        return "empty_call"
    joined = " ".join(t.text for t in turns)
    if not _script_supported(joined):
        return "unsupported_script"
    mean = _mean_asr(turns)
    if mean is not None and mean < ASR_FLOOR:
        return "asr_below_floor"
    return None


def _unauditable_stub(call_id: str, reason: str) -> CallRecord:
    return CallRecord(call_id=call_id, turns=[], unauditable_reason=reason)


def parse_record(obj: Any, fallback_id: str) -> CallRecord:
    """Validate one decoded record and convert it to a CallRecord.

    Never raises on bad input: a malformed record becomes an UNAUDITABLE stub.
    """
    if not isinstance(obj, dict):
        return _unauditable_stub(fallback_id, "not_an_object")
    try:
        model = CallRecordModel.model_validate(obj)
    except ValidationError as exc:
        cid = obj.get("call_id") if isinstance(obj.get("call_id"), str) and obj.get("call_id") else fallback_id
        reason = f"schema_invalid:{exc.error_count()}_errors"
        return _unauditable_stub(cid, reason)

    turns = [
        Turn(
            idx=t.idx,
            speaker=Speaker(t.speaker),
            text=t.text,
            start_ms=t.start_ms,
            end_ms=t.end_ms,
            asr_confidence=t.asr_confidence,
        )
        for t in model.turns
    ]
    ctx = CustomerContext(**model.customer_context.model_dump())
    tool_calls = [ToolCall(turn_idx=c.turn_idx, name=c.name, args=c.args, result=c.result) for c in model.tool_calls]
    record = CallRecord(
        call_id=model.call_id,
        turns=turns,
        agent_id=model.agent_id,
        agent_version=model.agent_version,
        prompt_version=model.prompt_version,
        campaign=model.campaign,
        started_at=model.started_at,
        callee_timezone=model.callee_timezone,
        language=model.language,
        customer_context=ctx,
        tool_calls=tool_calls,
        outcome=model.outcome,
    )
    record.unauditable_reason = _quality_reason(turns)
    return record


def iter_jsonl_records(path: str | Path) -> Iterator[CallRecord]:
    path = Path(path)
    with path.open("r", encoding="utf-8") as fh:
        for lineno, line in enumerate(fh):
            line = line.strip()
            if not line:
                continue
            fallback = f"{path.stem}:line{lineno}"
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                yield _unauditable_stub(fallback, "json_decode_error")
                continue
            yield parse_record(obj, fallback)


def parse_text_transcript(text: str, call_id: str) -> CallRecord:
    """Parse a plain-text transcript with ``Agent:`` / ``Customer:`` prefixes.

    Metadata the JSONL format carries is unknown here, so it stays ``unknown``;
    rules that need it return UNAUDITABLE for that rule rather than passing.
    """
    turns: list[Turn] = []
    idx = 0
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        speaker: Speaker | None = None
        body = line
        low = line.lower()
        for prefix, spk in (("agent:", Speaker.AGENT), ("customer:", Speaker.CUSTOMER), ("system:", Speaker.SYSTEM)):
            if low.startswith(prefix):
                speaker = spk
                body = line[len(prefix):].strip()
                break
        if speaker is None:
            # A continuation line attaches to the previous turn; a leading line
            # with no prefix is ignored rather than mis-attributed.
            if turns:
                turns[-1].text += " " + body
            continue
        turns.append(Turn(idx=idx, speaker=speaker, text=body))
        idx += 1
    record = CallRecord(call_id=call_id, turns=turns, language="unknown")
    record.unauditable_reason = _quality_reason(turns)
    return record


def iter_records(path: str | Path) -> Iterator[CallRecord]:
    """Dispatch on file extension: ``.jsonl``/``.json`` -> records, ``.txt`` ->
    one transcript."""
    path = Path(path)
    if path.suffix.lower() == ".txt":
        yield parse_text_transcript(path.read_text(encoding="utf-8"), call_id=path.stem)
    else:
        yield from iter_jsonl_records(path)
