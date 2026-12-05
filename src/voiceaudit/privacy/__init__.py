"""Privacy layer. Every output path (JSONL, SQLite, HTML, logs, exceptions)
passes through the redactor so the auditor never becomes a PII leak itself.
"""

from voiceaudit.privacy.redactor import redact, redact_mapping, safe_message

__all__ = ["redact", "redact_mapping", "safe_message"]
