"""Select per-rule firing thresholds on the validation families.

Policy: precision first. A flood of false positives makes a compliance auditor
unusable, so for each rule we keep validation precision at or above a floor and,
subject to that, take the lowest threshold (best recall). When no threshold
reaches the precision floor we fall back to the most precise threshold. The
deterministic rules sit at confidence 1.0 and are unaffected. The chosen
threshold and the precision obtained are recorded, as the brief requires.
Selection never touches the TEST families.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from voiceaudit.auditor import Auditor
from voiceaudit.types import CallRecord, Severity
from voiceaudit.verdict import Thresholds

_MIN_PRECISION = 0.70       # precision floor for the FAIL threshold
_REVIEW_MIN_PRECISION = 0.30  # weak floor for the REVIEW threshold
_MIN_THRESHOLD = 0.15
# Review-threshold recall targets: catch this much at REVIEW so a violation is
# never a silent PASS even when it is not confident enough to FAIL.
_REVIEW_RECALL = {Severity.CRITICAL: 0.90, Severity.HIGH: 0.80}
# A fixed grid, so a precise (high) operating point is reachable even when the
# positive scores alone do not offer one.
_GRID = [round(0.15 + 0.05 * i, 2) for i in range(17)]  # 0.15 .. 0.95


@dataclass
class RuleThreshold:
    rule_id: str
    severity: str
    threshold: float       # FAIL threshold
    recall: float          # recall at the FAIL threshold
    precision: float       # precision at the FAIL threshold
    review_threshold: float = 0.35
    review_recall: float = 1.0  # recall at the REVIEW threshold (caught, not silent)


def _rule_scores(auditor: Auditor, records: list[CallRecord], labels: list[set[str]]):
    """For each rule: list of (max_confidence_on_call, is_positive)."""
    scores: dict[str, list[tuple[float, bool]]] = defaultdict(list)
    all_rules = {r.id for r in auditor.policy.rules}
    for record, label in zip(records, labels, strict=True):
        best: dict[str, float] = defaultdict(float)
        for f in auditor.raw_findings(record):
            if f.unauditable:
                continue
            best[f.rule_id] = max(best[f.rule_id], f.confidence)
        for rule in all_rules:
            scores[rule].append((best.get(rule, 0.0), rule in label))
    return scores


def _pr_at(points: list[tuple[float, bool]], t: float) -> tuple[float, float, int, int, int]:
    tp = sum(1 for s, pos in points if pos and s >= t)
    fp = sum(1 for s, pos in points if (not pos) and s >= t)
    fn = sum(1 for s, pos in points if pos and s < t)
    recall = tp / (tp + fn) if (tp + fn) else 1.0
    precision = tp / (tp + fp) if (tp + fp) else 1.0
    return recall, precision, tp, fp, fn


def select_thresholds(
    auditor: Auditor, records: list[CallRecord], labels: list[set[str]]
) -> tuple[Thresholds, list[RuleThreshold]]:
    severity_of = {r.id: r.severity for r in auditor.policy.rules}
    scores = _rule_scores(auditor, records, labels)
    fail_t: dict[str, float] = {}
    review_t: dict[str, float] = {}
    report: list[RuleThreshold] = []

    for rule, points in scores.items():
        positives = [s for s, pos in points if pos]
        if not positives:
            continue  # no validation signal for this rule; keep severity default
        sev = severity_of.get(rule, Severity.MEDIUM)
        candidates = sorted(
            {max(_MIN_THRESHOLD, round(s - 1e-6, 4)) for s in positives} | set(_GRID)
        )

        # FAIL threshold: precision first (lowest threshold meeting the precision
        # floor, best recall); fall back to the most precise threshold.
        fpick: float | None = None
        fpick_recall = -1.0
        most_precise_t, most_precise = _MIN_THRESHOLD, -1.0
        # REVIEW threshold: lowest threshold meeting the recall target at a weak
        # precision floor, so a borderline violation is still caught for review.
        rpick: float | None = None
        rtarget = _REVIEW_RECALL.get(sev, 0.70)
        for t in candidates:
            recall, precision, *_ = _pr_at(points, t)
            if precision >= _MIN_PRECISION and recall > fpick_recall:
                fpick, fpick_recall = t, recall
            if (precision, -t) > (most_precise, -most_precise_t):
                most_precise, most_precise_t = precision, t
            if recall >= rtarget and precision >= _REVIEW_MIN_PRECISION:
                if rpick is None or t < rpick:
                    rpick = t
        ft = fpick if fpick is not None else most_precise_t
        rt = rpick if rpick is not None else _MIN_THRESHOLD
        rt = min(rt, ft)  # review threshold never above the fail threshold
        fr, fp_prec, *_ = _pr_at(points, ft)
        rr, _, *_ = _pr_at(points, rt)
        fail_t[rule] = ft
        review_t[rule] = rt
        report.append(RuleThreshold(rule, sev.value, round(ft, 3), round(fr, 3), round(fp_prec, 3),
                                    round(rt, 3), round(rr, 3)))

    thresholds = Thresholds(by_rule=fail_t, by_rule_review=review_t)
    report.sort(key=lambda r: r.rule_id)
    return thresholds, report
