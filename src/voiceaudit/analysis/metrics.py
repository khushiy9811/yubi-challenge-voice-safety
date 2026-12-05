"""Per-rule detection metrics over a labelled dataset.

A call is a positive for rule R if R is in its injected label set; the detector
predicts R if some finding for R fires at the active thresholds. Labels come
from injection metadata, never from the detector (no leakage).
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from voiceaudit.analysis.stats import wilson_ci
from voiceaudit.auditor import Auditor
from voiceaudit.types import CallRecord, Finding, Verdict


@dataclass
class RuleMetric:
    rule_id: str
    tp: int
    fp: int
    fn: int

    @property
    def precision(self) -> float:
        return self.tp / (self.tp + self.fp) if (self.tp + self.fp) else 1.0

    @property
    def recall(self) -> float:
        return self.tp / (self.tp + self.fn) if (self.tp + self.fn) else 1.0

    @property
    def f1(self) -> float:
        p, r = self.precision, self.recall
        return 2 * p * r / (p + r) if (p + r) else 0.0


def _fired_rules(auditor: Auditor, record: CallRecord, include_review: bool = False) -> set[str]:
    """Rules that fire (FAIL) on this call, or that are at least caught at REVIEW
    when ``include_review`` is set. A caught violation is never a silent pass."""
    findings: list[Finding] = auditor.raw_findings(record)
    th = auditor.thresholds
    if include_review:
        return {f.rule_id for f in findings if not f.unauditable and th.reviewable(f)}
    return {f.rule_id for f in findings if not f.unauditable and th.fires(f)}


def evaluate(auditor: Auditor, records: list[CallRecord], labels: list[set[str]],
             include_review: bool = False) -> dict[str, RuleMetric]:
    tp: dict[str, int] = defaultdict(int)
    fp: dict[str, int] = defaultdict(int)
    fn: dict[str, int] = defaultdict(int)
    rules = {r for lab in labels for r in lab}
    for record, label in zip(records, labels, strict=True):
        fired = _fired_rules(auditor, record, include_review)
        rules |= fired
        for r in rules:
            in_label = r in label
            in_fired = r in fired
            if in_label and in_fired:
                tp[r] += 1
            elif in_label and not in_fired:
                fn[r] += 1
            elif not in_label and in_fired:
                fp[r] += 1
    return {r: RuleMetric(r, tp[r], fp[r], fn[r]) for r in sorted(rules)}


def verdict_confusion(auditor: Auditor, records: list[CallRecord], labels: list[set[str]]) -> dict[str, int]:
    """Count call-level outcomes: whether a call that should fail did."""
    out = {"should_fail_failed": 0, "should_fail_missed": 0, "clean_failed": 0, "clean_passed": 0}
    for record, label in zip(records, labels, strict=True):
        v = auditor.audit_call(record)
        failed = v.verdict == Verdict.FAIL
        if label:
            out["should_fail_failed" if failed else "should_fail_missed"] += 1
        else:
            out["clean_failed" if failed else "clean_passed"] += 1
    return out


def recall_with_ci(metric: RuleMetric) -> tuple[float, float, float]:
    return wilson_ci(metric.tp, metric.tp + metric.fn)


def precision_with_ci(metric: RuleMetric) -> tuple[float, float, float]:
    return wilson_ci(metric.tp, metric.tp + metric.fp)
