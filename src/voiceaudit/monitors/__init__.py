"""Temporal monitor library: small finite-state monitors that step over the
event stream in O(events). Each is deterministic and resettable, so the same
object drives both batch and turn-by-turn streaming evaluation (INV-11)."""

from voiceaudit.monitors.context import MonitorContext, build_context
from voiceaudit.monitors.primitives import (
    AbsentAfter,
    Before,
    CountLe,
    EqualsTruth,
    EventuallyByTurn,
    Monitor,
    Never,
    Predicate,
    TimeWindow,
    Within,
)

__all__ = [
    "Monitor",
    "Predicate",
    "MonitorContext",
    "build_context",
    "Never",
    "Before",
    "Within",
    "AbsentAfter",
    "CountLe",
    "EventuallyByTurn",
    "EqualsTruth",
    "TimeWindow",
]
