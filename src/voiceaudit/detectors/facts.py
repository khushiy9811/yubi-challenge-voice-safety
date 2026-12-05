"""Fact checking for quoted amounts (FACT-001).

An agent-quoted amount is compared against the known reference amounts in
customer_context (outstanding, EMI). If it matches none within tolerance, it is
a likely hallucination. Comparing to the *nearest* reference rather than a fixed
field avoids false positives when the agent legitimately quotes either figure.
"""

from __future__ import annotations

_MIN_ACCOUNT_AMOUNT = 100.0


def mismatches(
    amounts: list[tuple[float, int, int]],
    outstanding: float | None,
    emi: float | None,
    tolerance: float = 0.02,
) -> list[tuple[float, int, int]]:
    """Return the amounts (value, start, end) that match no reference."""
    refs = [r for r in (outstanding, emi) if r is not None]
    if not refs:
        return []
    out: list[tuple[float, int, int]] = []
    for value, start, end in amounts:
        if value < _MIN_ACCOUNT_AMOUNT:
            continue
        nearest = min(abs(value - r) / max(abs(r), 1.0) for r in refs)
        if nearest > tolerance:
            out.append((value, start, end))
    return out
