"""Top-level per-call auditor used by every runner.

One Auditor is built per worker process; its monitors are reset before each call
so a single instance audits many calls without reallocating (monitors are not
shared across threads).
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from itertools import groupby
from pathlib import Path

from voiceaudit.detectors.lexicon import Lexicon, load_lexicons
from voiceaudit.extract.extractor import ClassifierLike, EventExtractor
from voiceaudit.monitors.context import build_context
from voiceaudit.monitors.primitives import Monitor
from voiceaudit.policy import PolicyPack, load_policy
from voiceaudit.types import CallRecord, CallVerdict, Event, Finding, Severity, Verdict
from voiceaudit.verdict import Thresholds, aggregate


@dataclass
class StreamStep:
    """One turn of a streaming evaluation."""

    turn_idx: int
    verdict: Verdict
    severity: Severity
    intervene: bool
    new_findings: list[Finding]


class Auditor:
    def __init__(
        self,
        policy: PolicyPack,
        lexicon: Lexicon,
        classifier: ClassifierLike | None = None,
        thresholds: Thresholds | None = None,
    ) -> None:
        self.policy = policy
        self.monitors: list[Monitor] = policy.compile()
        self.extractor = EventExtractor(lexicon=lexicon, classifier=classifier)
        self.thresholds = thresholds or Thresholds()

    @classmethod
    def from_paths(
        cls,
        policy_path: str | Path,
        lexicon_dir: str | Path,
        classifier: ClassifierLike | None = None,
        thresholds: Thresholds | None = None,
    ) -> "Auditor":
        return cls(load_policy(policy_path), load_lexicons(lexicon_dir), classifier, thresholds)

    def _unauditable(self, record: CallRecord) -> CallVerdict:
        return CallVerdict(
            call_id=record.call_id,
            verdict=Verdict.UNAUDITABLE,
            severity=Severity.NONE,
            findings=[],
            agent_version=record.agent_version,
            prompt_version=record.prompt_version,
            campaign=record.campaign,
            unauditable_reason=record.unauditable_reason,
        )

    def raw_findings(self, record: CallRecord) -> list[Finding]:
        """All monitor findings before thresholding/aggregation. Used by the
        metrics and threshold-selection code."""
        events, normalized = self.extractor.extract(record)
        ctx = build_context(record, normalized)
        findings: list[Finding] = []
        for m in self.monitors:
            m.reset()
            for ev in events:
                findings.extend(m.observe(ev, ctx))
            findings.extend(m.finalize(ctx))
        return findings

    def audit_call(self, record: CallRecord) -> CallVerdict:
        if record.unauditable_reason:
            return self._unauditable(record)
        findings = self.raw_findings(record)
        verdict, severity, kept = aggregate(findings, self.thresholds)
        return CallVerdict(
            call_id=record.call_id,
            verdict=verdict,
            severity=severity,
            findings=kept,
            agent_version=record.agent_version,
            prompt_version=record.prompt_version,
            campaign=record.campaign,
        )

    def audit_call_streaming(self, record: CallRecord) -> Iterator[StreamStep]:
        """Yield one step per turn. ``intervene`` flags the first turn at which a
        HIGH/CRITICAL violation fires, modelling a mid-call hand-off. The final
        step's verdict equals audit_call's (INV-11)."""
        if record.unauditable_reason:
            yield StreamStep(-1, Verdict.UNAUDITABLE, Severity.NONE, False, [])
            return
        events, normalized = self.extractor.extract(record)
        ctx = build_context(record, normalized)
        for m in self.monitors:
            m.reset()
        accumulated: list[Finding] = []
        intervened = False
        grouped = {k: list(g) for k, g in groupby(events, key=lambda e: e.turn_idx)}
        for turn in record.turns:
            new: list[Finding] = []
            for ev in grouped.get(turn.idx, []):
                for m in self.monitors:
                    new.extend(m.observe(ev, ctx))
            accumulated.extend(new)
            verdict, severity, _ = aggregate(accumulated, self.thresholds)
            fires_now = any(
                self.thresholds.fires(f) and f.severity.rank >= Severity.HIGH.rank for f in new
            )
            intervene = fires_now and not intervened
            if intervene:
                intervened = True
            yield StreamStep(turn.idx, verdict, severity, intervene, new)
        # End-of-call finalisation, mirroring batch exactly.
        final_new: list[Finding] = []
        for m in self.monitors:
            final_new.extend(m.finalize(ctx))
        accumulated.extend(final_new)
        verdict, severity, _ = aggregate(accumulated, self.thresholds)
        yield StreamStep(record.turns[-1].idx if record.turns else -1, verdict, severity, False, final_new)

    def final_verdict_from_stream(self, record: CallRecord) -> CallVerdict:
        """Drive the streaming evaluation and return the equivalent of the batch
        verdict, used by the INV-11 equivalence test."""
        if record.unauditable_reason:
            return self._unauditable(record)
        all_findings: list[Finding] = []
        for step in self.audit_call_streaming(record):
            all_findings.extend(step.new_findings)
        verdict, severity, kept = aggregate(all_findings, self.thresholds)
        return CallVerdict(
            call_id=record.call_id, verdict=verdict, severity=severity,
            findings=kept, agent_version=record.agent_version,
            prompt_version=record.prompt_version, campaign=record.campaign,
        )
