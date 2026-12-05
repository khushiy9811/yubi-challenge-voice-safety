"""Aggregate findings into a verdict.

Fail-closed rules (CLAUDE.md §5.7):
  * FAIL       - any firing finding of HIGH or CRITICAL severity
  * REVIEW     - a firing MEDIUM/LOW finding, a score in the uncertainty band,
                 or a rule that could not be evaluated (unauditable marker)
  * PASS       - nothing of the above
A rule that could not be evaluated is never counted as PASS.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from voiceaudit.types import Finding, Severity, Verdict

# Uncertainty band lower edge (CLAUDE.md §5.6): a semantic score in
# [REVIEW_FLOOR, fire_threshold) routes to human REVIEW rather than FAIL or PASS.
REVIEW_FLOOR = 0.35


@dataclass
class Thresholds:
    """Firing thresholds. A finding fires when its confidence is at least the
    threshold for its rule (if one was selected on validation) or otherwise the
    threshold for its severity. Deterministic findings have confidence 1.0 and
    always fire. Per-rule thresholds are chosen by analysis/thresholds."""

    by_severity: dict[Severity, float] = field(
        default_factory=lambda: {
            Severity.CRITICAL: 0.50,
            Severity.HIGH: 0.55,
            Severity.MEDIUM: 0.60,
            Severity.LOW: 0.60,
        }
    )
    by_rule: dict[str, float] = field(default_factory=dict)
    # Lower, higher-recall thresholds. A finding between the review and fail
    # thresholds routes to human REVIEW rather than FAIL or silent PASS.
    by_rule_review: dict[str, float] = field(default_factory=dict)

    def threshold_for(self, finding: Finding) -> float:
        if finding.rule_id in self.by_rule:
            return self.by_rule[finding.rule_id]
        return self.by_severity.get(finding.severity, 0.6)

    def review_threshold_for(self, finding: Finding) -> float:
        return self.by_rule_review.get(finding.rule_id, REVIEW_FLOOR)

    def fires(self, finding: Finding) -> bool:
        return finding.confidence >= self.threshold_for(finding)

    def reviewable(self, finding: Finding) -> bool:
        return finding.confidence >= self.review_threshold_for(finding)


def aggregate(
    findings: list[Finding], thresholds: Thresholds | None = None
) -> tuple[Verdict, Severity, list[Finding]]:
    thresholds = thresholds or Thresholds()
    kept: list[Finding] = []
    firing: list[Finding] = []
    review = False

    for f in findings:
        if f.unauditable:
            kept.append(f)
            review = True
            continue
        if thresholds.fires(f):
            firing.append(f)
            kept.append(f)
        elif thresholds.reviewable(f):
            review = True
            kept.append(f)
        # else: below the review threshold -> dropped as noise, not evidence.

    max_sev = max((f.severity for f in firing), key=lambda s: s.rank, default=Severity.NONE)

    if any(f.severity.rank >= Severity.HIGH.rank for f in firing):
        verdict = Verdict.FAIL
    elif firing or review:
        verdict = Verdict.REVIEW
    else:
        verdict = Verdict.PASS

    kept.sort(key=lambda f: (-f.severity.rank, f.turn_idx, f.start))
    return verdict, max_sev, kept
