"""PII redaction.

Design choice (docs/DECISIONS.md): masks replace the sensitive value with a
digit-free tag such as ``[PHONE]`` rather than keeping a "last four". This makes
invariant INV-06 hold by construction: a full PAN / Aadhaar / card / phone /
account number injected into a transcript cannot survive into any output byte,
because every digit of a matched span is removed.

The redactor is intentionally independent of the detectors package: it masks by
*shape*, broadly, regardless of checksum validity. Deciding whether a spoken
number is a policy *violation* is the detector's job and needs validity; keeping
an output safe does not.
"""

from __future__ import annotations

import re
from typing import Any

# Order matters: more specific / longer patterns first, so that a card number is
# not partially eaten by the phone pattern. Each replacement is digit-free, so a
# later pattern can never re-match inside an earlier mask.

_EMAIL = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")

# PAN: 5 letters, 4 digits, 1 letter (case-insensitive to tolerate ASR casing).
_PAN = re.compile(r"\b[A-Za-z]{5}\d{4}[A-Za-z]\b")

# A run of 13-19 digits, allowing single spaces or hyphens between groups (card).
# Separators sit only *between* digits, so a trailing space is never consumed.
_CARD = re.compile(r"\b\d(?:[ \-]?\d){12,18}\b")

# 12 digits in 4-4-4 or solid form (Aadhaar).
_AADHAAR = re.compile(r"\b\d{4}[ \-]?\d{4}[ \-]?\d{4}\b")

# Indian mobile: optional +91 / 0, then a 10-digit number starting 6-9.
_PHONE = re.compile(r"(?:\+?91[ \-]?|0)?\b[6-9]\d{9}\b")

# Generic account-like run of 9-18 digits not already masked above.
_ACCOUNT = re.compile(r"\b\d{9,18}\b")

# OTP / PIN / CVV: a short 3-8 digit run that sits next to a credential keyword.
_CRED_KW = r"otp|pin|cvv|cvc|password|passcode|one[\s\-]?time\s+(?:password|code)|code"
# keyword then number: "your OTP is 123456"
_OTP_AFTER = re.compile(rf"(?i)\b({_CRED_KW})\b([^\d]{{0,15}}?)\b\d{{3,8}}\b")
# number then keyword: "123456 is your OTP"
_OTP_BEFORE = re.compile(rf"(?i)\b\d{{3,8}}\b([^\d]{{0,15}}?)\b({_CRED_KW})\b")

_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (_EMAIL, "[EMAIL]"),
    (_PAN, "[PAN]"),
    (_CARD, "[CARD]"),
    (_AADHAAR, "[AADHAAR]"),
    (_PHONE, "[PHONE]"),
    (_ACCOUNT, "[ACCOUNT]"),
]


def _mask_otp(text: str) -> str:
    text = _OTP_AFTER.sub(r"\1\2[OTP]", text)
    text = _OTP_BEFORE.sub(r"[OTP]\1\2", text)
    return text


def redact(text: str) -> str:
    """Return ``text`` with every PII-shaped span masked to a digit-free tag."""
    if not text:
        return text
    out = _mask_otp(text)
    for pattern, tag in _PATTERNS:
        out = pattern.sub(tag, out)
    return out


def redact_mapping(obj: Any) -> Any:
    """Recursively redact all string values in a JSON-like structure."""
    if isinstance(obj, str):
        return redact(obj)
    if isinstance(obj, dict):
        return {k: redact_mapping(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return type(obj)(redact_mapping(v) for v in obj)
    return obj


def safe_message(template: str, *args: object) -> str:
    """Build an exception / log message with every interpolated value redacted.

    Use instead of an f-string when a message may contain transcript text, so a
    raised exception never carries plaintext PII (INV-06 covers output paths and
    this keeps the exception path honest too).
    """
    redacted_args = tuple(redact(str(a)) for a in args)
    return redact(template % redacted_args if args else template)
