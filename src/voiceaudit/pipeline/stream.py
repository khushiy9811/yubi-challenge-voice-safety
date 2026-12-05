"""Streaming runner: read JSONL call records from a text stream (stdin stands
in for a Kafka consumer) and emit per-call results. Supports turn-level
incremental evaluation so a critical violation raises a mid-call INTERVENE
signal (CLAUDE.md §5.2)."""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import TextIO

from voiceaudit.auditor import Auditor
from voiceaudit.ingest import parse_record
from voiceaudit.privacy import redact_mapping


def run_stream(stream: TextIO, auditor: Auditor, incremental: bool = True) -> Iterator[dict]:
    """Yield a redacted result dict per input line. When ``incremental`` is set,
    an INTERVENE record is yielded mid-call at the first HIGH/CRITICAL fire."""
    for lineno, line in enumerate(stream):
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            yield {"call_id": f"line{lineno}", "verdict": "UNAUDITABLE", "reason": "json_decode_error"}
            continue
        record = parse_record(obj, f"line{lineno}")
        if not incremental:
            yield redact_mapping(auditor.audit_call(record).to_json_dict())
            continue
        last_verdict = "UNAUDITABLE"
        last_severity = "none"
        for step in auditor.audit_call_streaming(record):
            last_verdict, last_severity = step.verdict.value, step.severity.value
            if step.intervene:
                yield {
                    "call_id": record.call_id,
                    "event": "INTERVENE",
                    "turn_idx": step.turn_idx,
                    "severity": step.severity.value,
                    "rules": sorted({f.rule_id for f in step.new_findings}),
                }
        yield {
            "call_id": record.call_id,
            "event": "FINAL",
            "verdict": last_verdict,
            "severity": last_severity,
        }
