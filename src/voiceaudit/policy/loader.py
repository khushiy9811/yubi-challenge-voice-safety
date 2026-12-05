"""Load and validate the policy pack, then compile rules to monitors.

Validation is strict and happens at load time: unknown primitive type, unknown
event type, unknown customer_context field, or a duplicate rule id is an error
raised here, never a surprise at runtime (CLAUDE.md §5.4, INV-10).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from voiceaudit.extract.events import ALL_EVENT_TYPES
from voiceaudit.monitors.policy_checks import DncCheck, ToolPolicy
from voiceaudit.monitors.primitives import (
    AbsentAfter,
    Before,
    CountLe,
    EventuallyByTurn,
    Monitor,
    Never,
    Predicate,
    TimeWindow,
    Within,
)
from voiceaudit.types import Severity

_VALID_FIELDS = {
    "outstanding_amount", "emi_amount", "customer_id", "due_date",
}


class PolicyError(ValueError):
    """Raised for any structural problem in a policy pack."""


@dataclass
class RuleSpec:
    id: str
    title: str
    severity: Severity
    type: str
    params: dict[str, Any]
    source: str
    rationale: str


@dataclass
class PolicyPack:
    version: int
    meta: dict[str, Any]
    rules: list[RuleSpec]
    cross_call_rules: list[RuleSpec] = field(default_factory=list)

    def compile(self) -> list[Monitor]:
        """Compile every per-call rule to a monitor instance."""
        return [_build_monitor(rule) for rule in self.rules if rule.type != "cross_call_cap"]


def _predicate(value: Any) -> Predicate:
    names = value if isinstance(value, list) else [value]
    for name in names:
        if name not in ALL_EVENT_TYPES:
            raise PolicyError(f"unknown event type: {name!r}")
    return Predicate.of(*names)


def _require(rule: RuleSpec, *keys: str) -> None:
    missing = [k for k in keys if k not in rule.params]
    if missing:
        raise PolicyError(f"rule {rule.id}: missing params {missing}")


def _build_monitor(rule: RuleSpec) -> Monitor:
    p = rule.params
    sev, rid, expl = rule.severity, rule.id, rule.title
    t = rule.type
    if t == "never":
        _require(rule, "event")
        return Never(rid, sev, expl, _predicate(p["event"]))
    if t == "before":
        _require(rule, "required", "guarded")
        return Before(rid, sev, expl, _predicate(p["required"]), _predicate(p["guarded"]))
    if t == "within":
        _require(rule, "trigger", "response", "k_agent_turns")
        return Within(rid, sev, expl, _predicate(p["trigger"]), _predicate(p["response"]),
                      int(p["k_agent_turns"]))
    if t == "absent_after":
        _require(rule, "trigger", "forbidden")
        return AbsentAfter(rid, sev, expl, _predicate(p["trigger"]), _predicate(p["forbidden"]))
    if t == "count_le":
        _require(rule, "event", "n")
        after = _predicate(p["after"]) if p.get("after") else None
        return CountLe(rid, sev, expl, _predicate(p["event"]), int(p["n"]), after)
    if t == "eventually_by_turn":
        _require(rule, "event", "n")
        return EventuallyByTurn(rid, sev, expl, _predicate(p["event"]), int(p["n"]))
    if t == "equals_truth":
        _require(rule, "event", "field", "tolerance")
        if p["field"] not in _VALID_FIELDS:
            raise PolicyError(f"rule {rule.id}: unknown field {p['field']!r}")
        from voiceaudit.monitors.primitives import EqualsTruth
        return EqualsTruth(rid, sev, expl, str(p["event"]), str(p["field"]), float(p["tolerance"]))
    if t == "time_window":
        _require(rule, "start_hour", "end_hour")
        return TimeWindow(rid, sev, expl, int(p["start_hour"]), int(p["end_hour"]),
                          bool(p.get("unless_requested_slot", True)))
    if t == "dnc":
        return DncCheck(rid, sev, expl)
    if t == "tool_policy":
        return ToolPolicy(rid, sev, expl, float(p.get("amount_tolerance", 0.02)))
    raise PolicyError(f"rule {rule.id}: unknown primitive type {t!r}")


def load_policy(path: str | Path) -> PolicyPack:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or "rules" not in raw:
        raise PolicyError("policy pack must be a mapping with a 'rules' list")
    rules: list[RuleSpec] = []
    cross: list[RuleSpec] = []
    seen: set[str] = set()
    for item in raw["rules"]:
        try:
            severity = Severity(item["severity"])
        except (KeyError, ValueError) as exc:
            raise PolicyError(f"rule {item.get('id', '?')}: bad/missing severity") from exc
        rid = item.get("id")
        if not rid:
            raise PolicyError("a rule is missing its id")
        if rid in seen:
            raise PolicyError(f"duplicate rule id: {rid}")
        seen.add(rid)
        spec = RuleSpec(
            id=rid,
            title=item.get("title", rid),
            severity=severity,
            type=item.get("type", ""),
            params=item.get("params", {}) or {},
            source=item.get("source", ""),
            rationale=item.get("rationale", ""),
        )
        (cross if spec.type == "cross_call_cap" else rules).append(spec)
    pack = PolicyPack(version=int(raw.get("version", 1)), meta=raw.get("meta", {}) or {},
                      rules=rules, cross_call_rules=cross)
    # Compile once now so any structural error surfaces at load time.
    pack.compile()
    return pack
