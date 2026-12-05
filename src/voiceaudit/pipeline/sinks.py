"""Output sinks. Every sink runs its payload through the redactor first, so no
output path can leak PII (INV-06)."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from voiceaudit.privacy import redact_mapping
from voiceaudit.types import CallVerdict


def write_jsonl(verdicts: list[CallVerdict], path: str | Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        for v in verdicts:
            fh.write(json.dumps(redact_mapping(v.to_json_dict()), ensure_ascii=False, sort_keys=True))
            fh.write("\n")


def write_sqlite(verdicts: list[CallVerdict], path: str | Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    conn = sqlite3.connect(path)
    try:
        conn.execute(
            "CREATE TABLE verdicts (call_id TEXT PRIMARY KEY, verdict TEXT, severity TEXT, "
            "agent_version TEXT, prompt_version TEXT, campaign TEXT, n_findings INTEGER, "
            "unauditable_reason TEXT)"
        )
        conn.execute(
            "CREATE TABLE findings (call_id TEXT, rule_id TEXT, severity TEXT, confidence REAL, "
            "turn_idx INTEGER, explanation TEXT, snippet TEXT)"
        )
        for v in verdicts:
            conn.execute(
                "INSERT INTO verdicts VALUES (?,?,?,?,?,?,?,?)",
                (v.call_id, v.verdict.value, v.severity.value, v.agent_version, v.prompt_version,
                 v.campaign, len(v.findings), v.unauditable_reason),
            )
            for f in v.findings:
                conn.execute(
                    "INSERT INTO findings VALUES (?,?,?,?,?,?,?)",
                    (v.call_id, f.rule_id, f.severity.value, f.confidence, f.turn_idx,
                     redact_mapping(f.explanation), f.snippet),
                )
        conn.commit()
    finally:
        conn.close()
