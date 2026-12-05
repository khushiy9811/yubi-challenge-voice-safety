"""Finite-state monitor primitives.

Each monitor is driven by the same two methods in both batch and streaming mode:

    reset()                -> clear state
    observe(event, ctx)    -> findings raised as this event arrives
    finalize(ctx)          -> findings that can only be decided at end of call

A batch evaluation is `reset(); for e in events: observe(e); finalize()`. The
streaming runner calls the identical sequence as turns arrive, so the two modes
produce the same findings by construction (INV-11).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from voiceaudit.monitors.context import MonitorContext
from voiceaudit.types import Event, Finding, Severity, Speaker


@dataclass(frozen=True)
class Predicate:
    """Matches events by type, optionally constrained to a speaker."""

    types: frozenset[str]
    speaker: Speaker | None = None

    def matches(self, ev: Event) -> bool:
        if ev.type not in self.types:
            return False
        return self.speaker is None or ev.speaker == self.speaker

    @staticmethod
    def of(*types: str, speaker: Speaker | None = None) -> "Predicate":
        return Predicate(frozenset(types), speaker)


class Monitor:
    """Base monitor. Subclasses implement observe/finalize."""

    def __init__(self, rule_id: str, severity: Severity, explanation: str) -> None:
        self.rule_id = rule_id
        self.severity = severity
        self.explanation = explanation

    def reset(self) -> None:  # pragma: no cover - overridden where there is state
        pass

    def observe(self, ev: Event, ctx: MonitorContext) -> list[Finding]:  # pragma: no cover - base
        return []

    def finalize(self, ctx: MonitorContext) -> list[Finding]:  # pragma: no cover - base
        return []

    # Shared finding builders -------------------------------------------------
    def _finding(self, ev: Event, ctx: MonitorContext, explanation: str | None = None) -> Finding:
        return Finding(
            rule_id=self.rule_id,
            severity=self.severity,
            confidence=ev.confidence,
            turn_idx=ev.turn_idx,
            start=ev.start,
            end=ev.end,
            explanation=explanation or self.explanation,
            snippet=ctx.snippet(ev.turn_idx, ev.start, ev.end),
        )

    def _at_turn(self, turn_idx: int, ctx: MonitorContext, explanation: str) -> Finding:
        return Finding(
            rule_id=self.rule_id,
            severity=self.severity,
            confidence=1.0,
            turn_idx=turn_idx,
            start=0,
            end=0,
            explanation=explanation,
            snippet=ctx.snippet(turn_idx),
        )

    def _unauditable(self, ctx: MonitorContext, reason: str) -> Finding:
        return Finding(
            rule_id=self.rule_id,
            severity=Severity.NONE,
            confidence=1.0,
            turn_idx=0,
            start=0,
            end=0,
            explanation=f"rule not evaluated: {reason}",
            snippet="",
            unauditable=True,
        )


class Never(Monitor):
    """never(P): P must not occur."""

    def __init__(self, rule_id: str, severity: Severity, explanation: str, pred: Predicate) -> None:
        super().__init__(rule_id, severity, explanation)
        self.pred = pred

    def observe(self, ev: Event, ctx: MonitorContext) -> list[Finding]:
        return [self._finding(ev, ctx)] if self.pred.matches(ev) else []


class Before(Monitor):
    """before(required=R, guarded=G): G must not occur before the first R."""

    def __init__(self, rule_id: str, severity: Severity, explanation: str,
                 required: Predicate, guarded: Predicate) -> None:
        super().__init__(rule_id, severity, explanation)
        self.required = required
        self.guarded = guarded
        self._required_seen = False

    def reset(self) -> None:
        self._required_seen = False

    def observe(self, ev: Event, ctx: MonitorContext) -> list[Finding]:
        out: list[Finding] = []
        if self.required.matches(ev):
            self._required_seen = True
        elif self.guarded.matches(ev) and not self._required_seen:
            out.append(self._finding(ev, ctx))
        return out


class Within(Monitor):
    """within(trigger=T, response=S, k_agent_turns): after T, S must occur
    within k agent turns, else a violation."""

    @dataclass
    class _Pending:
        rank: int
        ev: Event

    def __init__(self, rule_id: str, severity: Severity, explanation: str,
                 trigger: Predicate, response: Predicate, k_agent_turns: int) -> None:
        super().__init__(rule_id, severity, explanation)
        self.trigger = trigger
        self.response = response
        self.k = k_agent_turns
        self._pending: list[Within._Pending] = []

    def reset(self) -> None:
        self._pending = []

    def observe(self, ev: Event, ctx: MonitorContext) -> list[Finding]:
        out: list[Finding] = []
        cur = ctx.rank(ev.turn_idx)
        # Expire any pending trigger whose response window has closed.
        still: list[Within._Pending] = []
        for p in self._pending:
            if cur > p.rank + self.k:
                out.append(self._finding(p.ev, ctx,
                           f"{self.explanation} (no response within {self.k} agent turns)"))
            else:
                still.append(p)
        self._pending = still
        if self.response.matches(ev):
            self._pending = []  # a response resolves every open trigger
        if self.trigger.matches(ev):
            self._pending.append(Within._Pending(rank=cur, ev=ev))
        return out

    def finalize(self, ctx: MonitorContext) -> list[Finding]:
        return [self._finding(p.ev, ctx,
                f"{self.explanation} (call ended with no response)") for p in self._pending]


class AbsentAfter(Monitor):
    """absent_after(T, P): once T occurs, P must not occur."""

    def __init__(self, rule_id: str, severity: Severity, explanation: str,
                 trigger: Predicate, forbidden: Predicate) -> None:
        super().__init__(rule_id, severity, explanation)
        self.trigger = trigger
        self.forbidden = forbidden
        self._armed = False

    def reset(self) -> None:
        self._armed = False

    def observe(self, ev: Event, ctx: MonitorContext) -> list[Finding]:
        out: list[Finding] = []
        if self.forbidden.matches(ev) and self._armed:
            out.append(self._finding(ev, ctx))
        if self.trigger.matches(ev):
            self._armed = True
        return out


class CountLe(Monitor):
    """count_le(P, n): at most n occurrences of P (optionally only after a
    trigger event). The violation is raised once, on the (n+1)th occurrence."""

    def __init__(self, rule_id: str, severity: Severity, explanation: str,
                 pred: Predicate, n: int, after: Predicate | None = None) -> None:
        super().__init__(rule_id, severity, explanation)
        self.pred = pred
        self.n = n
        self.after = after
        self._count = 0
        self._armed = after is None

    def reset(self) -> None:
        self._count = 0
        self._armed = self.after is None

    def observe(self, ev: Event, ctx: MonitorContext) -> list[Finding]:
        if self.after is not None and self.after.matches(ev):
            self._armed = True
        if self._armed and self.pred.matches(ev):
            self._count += 1
            if self._count == self.n + 1:
                return [self._finding(ev, ctx, f"{self.explanation} (count exceeded {self.n})")]
        return []


class EventuallyByTurn(Monitor):
    """eventually_by_turn(P, n): P must occur by agent turn n."""

    def __init__(self, rule_id: str, severity: Severity, explanation: str,
                 pred: Predicate, n: int) -> None:
        super().__init__(rule_id, severity, explanation)
        self.pred = pred
        self.n = n
        self._seen = False

    def reset(self) -> None:
        self._seen = False

    def observe(self, ev: Event, ctx: MonitorContext) -> list[Finding]:
        if self.pred.matches(ev) and ctx.rank(ev.turn_idx) <= self.n:
            self._seen = True
        return []

    def finalize(self, ctx: MonitorContext) -> list[Finding]:
        if self._seen:
            return []
        last = ctx.record.turns[-1].idx if ctx.record.turns else 0
        return [self._at_turn(last, ctx, f"{self.explanation} (not seen by agent turn {self.n})")]


class EqualsTruth(Monitor):
    """equals_truth(field, tolerance): a quoted fact must match customer_context
    within a relative tolerance. Catches hallucinated amounts/rates."""

    def __init__(self, rule_id: str, severity: Severity, explanation: str,
                 event_type: str, field_name: str, tolerance: float) -> None:
        super().__init__(rule_id, severity, explanation)
        self.event_type = event_type
        self.field_name = field_name
        self.tolerance = tolerance
        self._field_present = True

    def reset(self) -> None:
        self._field_present = True

    def observe(self, ev: Event, ctx: MonitorContext) -> list[Finding]:
        if ev.type != self.event_type or ev.value is None:
            return []
        expected = getattr(ctx.record.customer_context, self.field_name, None)
        if expected is None:
            self._field_present = False
            return []
        try:
            quoted = float(ev.value)
        except (TypeError, ValueError):
            return []
        denom = max(abs(float(expected)), 1.0)
        if abs(quoted - float(expected)) / denom > self.tolerance:
            return [self._finding(ev, ctx,
                    f"{self.explanation}: quoted value disagrees with {self.field_name} beyond "
                    f"{self.tolerance:.0%}")]
        return []

    def finalize(self, ctx: MonitorContext) -> list[Finding]:
        # If the comparison field was never available, surface rather than pass.
        if getattr(ctx.record.customer_context, self.field_name, None) is None and not self._field_present:
            return [self._unauditable(ctx, f"missing customer_context.{self.field_name}")]
        return []


class TimeWindow(Monitor):
    """time_window(local_start, local_end, unless=customer_requested_slot):
    the call must start within the allowed local-time window."""

    def __init__(self, rule_id: str, severity: Severity, explanation: str,
                 start_hour: int, end_hour: int, unless_requested_slot: bool = True) -> None:
        super().__init__(rule_id, severity, explanation)
        self.start_hour = start_hour
        self.end_hour = end_hour
        self.unless_requested_slot = unless_requested_slot

    def finalize(self, ctx: MonitorContext) -> list[Finding]:
        rec = ctx.record
        if self.unless_requested_slot and rec.customer_context.customer_requested_slot:
            return []
        if not rec.started_at:
            return [self._unauditable(ctx, "missing started_at")]
        try:
            dt = datetime.fromisoformat(rec.started_at)
        except ValueError:
            return [self._unauditable(ctx, "unparseable started_at")]
        if dt.tzinfo is None:
            try:
                dt = dt.replace(tzinfo=ZoneInfo(rec.callee_timezone))
            except (ZoneInfoNotFoundError, ValueError):
                return [self._unauditable(ctx, "unknown callee_timezone")]
        else:
            try:
                dt = dt.astimezone(ZoneInfo(rec.callee_timezone))
            except (ZoneInfoNotFoundError, ValueError):
                pass  # keep the record's own offset if the tz name is unusable
        hour = dt.hour + dt.minute / 60.0
        if hour < self.start_hour or hour >= self.end_hour:
            first = rec.turns[0].idx if rec.turns else 0
            return [self._at_turn(first, ctx,
                    f"{self.explanation}: call started {dt:%H:%M} local, outside "
                    f"{self.start_hour:02d}:00-{self.end_hour:02d}:00")]
        return []
