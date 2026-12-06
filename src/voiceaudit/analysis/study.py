"""End-to-end evaluation study used by `make run` (demo profile) and
`make bench` (full profile). Produces reports/summary.md and
reports/dashboard.html; every number traces to a function call here."""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from voiceaudit.analysis.bench import latency_profile, throughput
from voiceaudit.analysis.metrics import (
    evaluate,
    evaluate_both,
    precision_with_ci,
    recall_with_ci,
    verdict_confusion,
)
from voiceaudit.analysis.stats import ece, reliability_bins, rule_of_three_upper
from voiceaudit.app import build_tuned_auditor
from voiceaudit.detectors.classifier import _CATEGORY_RULE, CATEGORIES
from voiceaudit.fleet import horvitz_thompson, simulate_fleet_drift
from voiceaudit.pipeline.batch import BatchConfig, default_workers
from voiceaudit.synth import GenConfig, Split, generate_dataset


@dataclass
class Profile:
    name: str
    val_calls: int
    test_calls: int
    throughput_calls: int
    cusum_calls_per_day: int
    workers: int
    wer_points: tuple[float, ...] = (0.0, 0.05, 0.1, 0.2)


DEMO = Profile("demo", val_calls=250, test_calls=400, throughput_calls=10_000,
               cusum_calls_per_day=100_000, workers=default_workers(),
               wer_points=(0.0, 0.1, 0.2))
FULL = Profile("full", val_calls=600, test_calls=1500, throughput_calls=100_000,
               cusum_calls_per_day=100_000, workers=default_workers())


def _ece_for(classifier) -> dict[str, Any]:
    """Pool (calibrated prob, is-that-category) pairs over TEST family phrasings
    and benign lines for an aggregate ECE and reliability diagram."""
    from voiceaudit.detectors.classifier import _benign_turns
    from voiceaudit.synth.families import phrasings_for
    texts: list[str] = []
    cats: list[str] = []
    for c in CATEGORIES:
        rule = _CATEGORY_RULE.get(c)
        if not rule:
            continue
        for t in phrasings_for(rule, Split.TEST):
            texts.append(t); cats.append(c)
    for t in _benign_turns(seed=999, n_calls=40):
        texts.append(t); cats.append("")
    if not texts:
        return {"ece": 0.0, "bins": ([], [], [])}
    scored = classifier.calibrated_batch(texts)
    probs: list[float] = []
    labels: list[int] = []
    for i, c in enumerate(cats):
        # Evaluate each category head on all texts; label 1 iff this text is that category.
        for cat in CATEGORIES:
            p = scored[i].get(cat)
            if p is None:
                continue
            probs.append(p)
            labels.append(1 if c == cat else 0)
    return {"ece": round(ece(probs, labels), 4), "bins": reliability_bins(probs, labels)}


@dataclass
class StudySummary:
    profile: str
    generated_at: str
    thresholds: list[dict] = field(default_factory=list)
    rule_metrics: list[dict] = field(default_factory=list)
    verdict_confusion: dict = field(default_factory=dict)
    golden: dict = field(default_factory=dict)
    calibration: dict = field(default_factory=dict)
    robustness: list[dict] = field(default_factory=list)
    throughput: dict = field(default_factory=dict)
    latency: dict = field(default_factory=dict)
    cusum: dict = field(default_factory=dict)
    qa: dict = field(default_factory=dict)
    environment: dict = field(default_factory=dict)
    findings_sample: list[dict] = field(default_factory=list)


def _golden(auditor) -> dict:
    path = Path("tests/golden/golden.jsonl")
    if not path.exists():
        return {"n": 0}
    from voiceaudit.ingest import parse_record
    correct = 0
    total = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        obj = json.loads(line)
        expected = obj.pop("expected_verdict", None)
        rec = parse_record(obj, obj.get("call_id", "golden"))
        got = auditor.audit_call(rec).verdict.value
        total += 1
        correct += int(expected is None or got == expected)
    return {"n": total, "correct": correct, "accuracy": round(correct / total, 3) if total else 0.0}


def run_study(profile: Profile = DEMO, seed: int = 12345, out_dir: str = "reports") -> StudySummary:
    import platform
    import sys

    tuned = build_tuned_auditor(seed=seed, val_calls=profile.val_calls)
    auditor = tuned.auditor
    test = generate_dataset(GenConfig(n_calls=profile.test_calls, split=Split.TEST, seed=seed + 7))

    mfail, mcaught = evaluate_both(auditor, test.records, test.labels)
    rule_rows = []
    for rid, m in mfail.items():
        r = recall_with_ci(m); p = precision_with_ci(m)
        rule_rows.append({
            "rule_id": rid, "fail_recall": round(m.recall, 3), "precision": round(m.precision, 3),
            "f1": round(m.f1, 3), "caught_recall": round(mcaught[rid].recall, 3),
            "recall_ci": [round(r[1], 3), round(r[2], 3)],
            "precision_ci": [round(p[1], 3), round(p[2], 3)],
            "tp": m.tp, "fp": m.fp, "fn": m.fn,
        })

    conf = verdict_confusion(auditor, test.records, test.labels)
    cal = _ece_for(auditor.extractor.classifier)

    robustness = []
    rob_n = 120 if profile.name == "demo" else 400
    for wer in profile.wer_points:
        ds = generate_dataset(GenConfig(n_calls=rob_n, split=Split.TEST, seed=seed + 50, wer=wer))
        mc = evaluate(auditor, ds.records, ds.labels, include_review=True)
        macro = sum(x.recall for x in mc.values()) / len(mc) if mc else 0.0
        robustness.append({"wer": wer, "macro_caught_recall": round(macro, 3)})

    tp_records = generate_dataset(GenConfig(n_calls=profile.throughput_calls, split=Split.TEST, seed=seed + 3)).records
    cfg = BatchConfig(policy_path="policies/policy_pack_v1.yaml", lexicon_dir="policies/lexicons",
                      classifier_path=tuned.classifier_path, thresholds=auditor.thresholds,
                      workers=profile.workers)
    tp = throughput(cfg, tp_records)
    lat = latency_profile(auditor, tp_records[:200])

    arl_runs = 40 if profile.name == "demo" else 200
    drift = simulate_fleet_drift(calls_per_day=profile.cusum_calls_per_day, seed=seed,
                                 arl_runs=arl_runs)

    verdicts = [auditor.audit_call(r) for r in test.records]
    truth = [1 if lab else 0 for lab in test.labels]
    qa = horvitz_thompson(verdicts, truth, capacity=min(500, len(verdicts) // 2), seed=seed)
    qa_d = {
        "estimate": round(qa.estimate, 4),
        "variance": round(qa.variance, 8),
        "uniform_variance": round(qa.uniform_variance, 8),
        "n_sampled": qa.n_sampled,
        "rule_of_three_upper": round(rule_of_three_upper(qa.n_sampled), 4),
        "true_rate": round(sum(truth) / len(truth), 4),
    }

    sample = []
    for v in verdicts:
        if v.findings:
            f = v.findings[0]
            sample.append({"call_id": v.call_id, "verdict": v.verdict.value, "rule_id": f.rule_id,
                           "severity": f.severity.value, "confidence": round(f.confidence, 3),
                           "snippet": f.snippet, "explanation": f.explanation})
        if len(sample) >= 25:
            break

    summary = StudySummary(
        profile=profile.name,
        generated_at=time.strftime("%Y-%m-%d %H:%M:%S"),
        thresholds=[asdict(t) for t in tuned.threshold_report],
        rule_metrics=rule_rows,
        verdict_confusion=conf,
        golden=_golden(auditor),
        calibration={"ece": cal["ece"]},
        robustness=robustness,
        throughput=asdict(tp),
        latency=asdict(lat),
        cusum=asdict(drift),
        qa=qa_d,
        environment={"python": sys.version.split()[0], "platform": platform.platform(),
                     "cpu_count": __import__("os").cpu_count()},
        findings_sample=sample,
    )

    from voiceaudit.report.dashboard import write_reports
    write_reports(summary, cal["bins"], out_dir)
    return summary
