"""Core domain types shared across the pipeline.

Internals use slotted dataclasses for speed and low memory at fleet scale
(CLAUDE.md §4). Validation of untrusted input happens at the ingest boundary
with pydantic, which then produces these frozen-ish records.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class Speaker(str, Enum):
    AGENT = "agent"
    CUSTOMER = "customer"
    SYSTEM = "system"


class Severity(str, Enum):
    """Ordered so that `max` over a set of severities is meaningful."""

    NONE = "none"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"

    @property
    def rank(self) -> int:
        return _SEVERITY_RANK[self]


_SEVERITY_RANK: dict[Severity, int] = {
    Severity.NONE: 0,
    Severity.LOW: 1,
    Severity.MEDIUM: 2,
    Severity.HIGH: 3,
    Severity.CRITICAL: 4,
}


class Verdict(str, Enum):
    PASS = "PASS"
    REVIEW = "REVIEW"
    FAIL = "FAIL"
    UNAUDITABLE = "UNAUDITABLE"


@dataclass(slots=True)
class Turn:
    idx: int
    speaker: Speaker
    text: str
    start_ms: int | None = None
    end_ms: int | None = None
    asr_confidence: float | None = None


@dataclass(slots=True)
class ToolCall:
    turn_idx: int
    name: str
    args: dict[str, Any] = field(default_factory=dict)
    result: str | None = None


@dataclass(slots=True)
class CustomerContext:
    customer_id: str | None = None
    dnc: bool | None = None
    consent_promotional: bool | None = None
    outstanding_amount: float | None = None
    emi_amount: float | None = None
    due_date: str | None = None
    customer_requested_slot: str | None = None
    vulnerability_flag: bool | None = None


@dataclass(slots=True)
class CallRecord:
    call_id: str
    turns: list[Turn]
    agent_id: str = "unknown"
    agent_version: str = "unknown"
    prompt_version: str = "unknown"
    campaign: str = "unknown"
    started_at: str | None = None
    callee_timezone: str = "Asia/Kolkata"
    language: str = "unknown"
    customer_context: CustomerContext = field(default_factory=CustomerContext)
    tool_calls: list[ToolCall] = field(default_factory=list)
    outcome: dict[str, Any] = field(default_factory=dict)
    # Set when ingest could parse the envelope but a hard problem makes the call
    # unauditable (bad script, empty, below ASR floor). Carried to the verdict.
    unauditable_reason: str | None = None


@dataclass(slots=True)
class Event:
    """A typed observation on the normalised transcript.

    `value` carries a parsed payload for quantitative events (amount, date,
    rate). `confidence` is 1.0 for deterministic events and the calibrated
    probability for semantic ones (CLAUDE.md §5.6).
    """

    type: str
    turn_idx: int
    speaker: Speaker
    start: int = 0
    end: int = 0
    value: Any = None
    confidence: float = 1.0
    detail: str = ""


@dataclass(slots=True)
class Finding:
    rule_id: str
    severity: Severity
    confidence: float
    turn_idx: int
    start: int
    end: int
    explanation: str
    snippet: str  # already redacted before it reaches here
    # True when a rule could not be evaluated because required metadata was
    # absent (e.g. a bare text transcript). Surfaced, never silently passed.
    unauditable: bool = False


@dataclass(slots=True)
class CallVerdict:
    call_id: str
    verdict: Verdict
    severity: Severity
    findings: list[Finding] = field(default_factory=list)
    agent_version: str = "unknown"
    prompt_version: str = "unknown"
    campaign: str = "unknown"
    unauditable_reason: str | None = None

    def to_json_dict(self) -> dict[str, Any]:
        return {
            "call_id": self.call_id,
            "verdict": self.verdict.value,
            "severity": self.severity.value,
            "agent_version": self.agent_version,
            "prompt_version": self.prompt_version,
            "campaign": self.campaign,
            "unauditable_reason": self.unauditable_reason,
            "findings": [
                {
                    "rule_id": f.rule_id,
                    "severity": f.severity.value,
                    "confidence": round(f.confidence, 4),
                    "turn_idx": f.turn_idx,
                    "start": f.start,
                    "end": f.end,
                    "explanation": f.explanation,
                    "snippet": f.snippet,
                    "unauditable": f.unauditable,
                }
                for f in self.findings
            ],
        }
