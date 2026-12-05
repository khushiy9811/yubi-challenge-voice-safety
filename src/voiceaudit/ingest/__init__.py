"""Ingest boundary: validate untrusted input and convert to domain records.

Two input formats are accepted (CLAUDE.md §4):
  * JSONL matching schemas/call_record.schema.json
  * plain-text transcripts with ``Agent:`` / ``Customer:`` line prefixes

Anything that cannot be audited safely becomes a record carrying
``unauditable_reason`` rather than an exception, so the pipeline fails closed.
"""

from voiceaudit.ingest.loaders import (
    ASR_FLOOR,
    iter_jsonl_records,
    iter_records,
    parse_record,
    parse_text_transcript,
)

__all__ = [
    "iter_records",
    "iter_jsonl_records",
    "parse_record",
    "parse_text_transcript",
    "ASR_FLOOR",
]
