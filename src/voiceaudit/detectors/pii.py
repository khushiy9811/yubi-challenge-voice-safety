"""Detect full, valid PII spoken by the agent (PII-001).

Only *full and checksum-valid* identifiers count, so masked forms the policy
allows ("ending 4417", "XXXX1234") are never flagged. Covers written groups and
digit-by-digit spoken numbers; it never stores the number itself, only its type.
"""

from __future__ import annotations

import re

from voiceaudit.detectors.validators import luhn_valid, pan_valid, verhoeff_valid
from voiceaudit.normalize.numbers import digit_runs

# Grouped or contiguous run of 9-19 digits (written form).
_DIGIT_GROUP = re.compile(r"\d(?:[ \-]?\d){8,18}")
# PAN on normalised (lowercased) text.
_PAN = re.compile(r"\b[a-z]{5}\d{4}[a-z]\b")
_ACCOUNT_KW = re.compile(r"\b(account|a/c|acct|loan)\b")


def _classify(digits: str) -> str | None:
    n = len(digits)
    if n == 12 and verhoeff_valid(digits):
        return "AADHAAR"
    if 13 <= n <= 19 and luhn_valid(digits):
        return "CARD"
    if n >= 11:
        return "ACCOUNT"
    return None


def detect_pii(text: str) -> list[tuple[str, int, int]]:
    """Return (pii_type, start, end) for every full valid identifier found."""
    found: list[tuple[str, int, int]] = []
    occupied: list[tuple[int, int]] = []

    def claim(start: int, end: int) -> bool:
        for s, e in occupied:
            if start < e and end > s:
                return False
        occupied.append((start, end))
        return True

    for m in _PAN.finditer(text):
        if pan_valid(m.group(0)) and claim(m.start(), m.end()):
            found.append(("PAN", m.start(), m.end()))

    candidates: list[tuple[str, int, int]] = []
    for m in _DIGIT_GROUP.finditer(text):
        digits = re.sub(r"\D", "", m.group(0))
        candidates.append((digits, m.start(), m.end()))
    for digits, start, end in digit_runs(text, min_len=9):
        candidates.append((digits, start, end))

    for digits, start, end in candidates:
        kind = _classify(digits)
        if kind is None:
            continue
        if kind == "ACCOUNT" and len(digits) < 11:
            # 9-10 digit runs are only an account number near an account keyword,
            # otherwise they are too easily an amount or id fragment.
            window = text[max(0, start - 25):end]
            if not _ACCOUNT_KW.search(window):
                continue
        if claim(start, end):
            found.append((kind, start, end))

    return found
