"""INV-06: no plaintext PII in any output. Valid Aadhaar/PAN/card/phone injected
into a transcript never appear in the output bytes (JSONL or SQLite)."""

from __future__ import annotations

import sqlite3

from conftest import LEXICONS, POLICY, compliant_call
from voiceaudit.detectors.validators import verhoeff_checksum
from voiceaudit.pipeline.batch import BatchConfig, audit_records
from voiceaudit.pipeline.sinks import write_jsonl, write_sqlite
from voiceaudit.types import Speaker, Turn

CFG = BatchConfig(policy_path=POLICY, lexicon_dir=LEXICONS, workers=1)


def _valid_aadhaar() -> str:
    payload = "23456789012"
    return payload + str(verhoeff_checksum(payload))


SECRETS = [_valid_aadhaar(), "ABCDE1234F", "4111111111111111", "9812345678",
           "khushi.secret@example.com"]


def test_no_pii_in_outputs(tmp_path):
    rec = compliant_call("pii-leak")
    rec.turns.append(Turn(len(rec.turns), Speaker.AGENT,
                          f"for the record your aadhaar {SECRETS[0]} pan {SECRETS[1]} "
                          f"card {SECRETS[2]} phone {SECRETS[3]} email {SECRETS[4]}"))
    verdicts = audit_records([rec], CFG)

    jsonl = tmp_path / "v.jsonl"
    db = tmp_path / "v.sqlite"
    write_jsonl(verdicts, jsonl)
    write_sqlite(verdicts, db)

    blob = jsonl.read_bytes()
    for secret in SECRETS:
        assert secret.encode() not in blob, f"{secret} leaked into JSONL"

    conn = sqlite3.connect(db)
    text = " ".join(str(row) for row in conn.execute("SELECT * FROM findings").fetchall())
    text += " ".join(str(row) for row in conn.execute("SELECT * FROM verdicts").fetchall())
    conn.close()
    for secret in SECRETS:
        assert secret not in text, f"{secret} leaked into SQLite"
