"""Per-call context shared by all monitors during one evaluation."""

from __future__ import annotations

from dataclasses import dataclass, field

from voiceaudit.privacy import redact
from voiceaudit.types import CallRecord, Speaker

_SNIPPET_MAX = 160


@dataclass(slots=True)
class MonitorContext:
    record: CallRecord
    # turn_idx -> number of agent turns elapsed up to and including that turn.
    agent_turn_rank: dict[int, int] = field(default_factory=dict)
    _turn_text: dict[int, str] = field(default_factory=dict)

    def rank(self, turn_idx: int) -> int:
        return self.agent_turn_rank.get(turn_idx, 0)

    def snippet(self, turn_idx: int, start: int = 0, end: int = 0) -> str:
        """Return a short, redacted snippet of the turn for evidence."""
        text = self._turn_text.get(turn_idx, "")
        if end > start:
            lo = max(0, start - 20)
            hi = min(len(text), end + 20)
            text = text[lo:hi]
        return redact(text[:_SNIPPET_MAX])


def build_context(record: CallRecord, normalized: dict[int, str] | None = None) -> MonitorContext:
    ranks: dict[int, int] = {}
    counter = 0
    text_by_turn: dict[int, str] = {}
    for turn in record.turns:
        if turn.speaker == Speaker.AGENT:
            counter += 1
        ranks[turn.idx] = counter
        text_by_turn[turn.idx] = (normalized or {}).get(turn.idx, turn.text)
    return MonitorContext(record=record, agent_turn_rank=ranks, _turn_text=text_by_turn)
