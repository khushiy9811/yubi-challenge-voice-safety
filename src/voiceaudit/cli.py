"""Command line interface.

    audit demo        full study on seeded data, writes reports/ (used by make run)
    audit run         audit an input file (bring-your-own-data), writes verdicts
    audit stream      audit JSONL from stdin, emitting INTERVENE + FINAL records
    audit explain     print a redacted drill-down for one call
    audit synth       generate seeded synthetic calls as JSONL
    audit bench       full-scale study (100k throughput, fleet drift)
    audit fleet-sim   CUSUM fleet-drift simulation only

Exit codes for `run`: 0 = no FAIL, 2 = a FAIL is present, 3 = an UNAUDITABLE is
present (fail-closed; UNAUDITABLE is never a silent pass).
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any

from voiceaudit.app import DEFAULT_LEXICONS, DEFAULT_POLICY, build_tuned_auditor
from voiceaudit.ingest import iter_records
from voiceaudit.privacy import redact
from voiceaudit.types import CallRecord, Verdict


def _record_to_dict(r: CallRecord) -> dict[str, Any]:
    return {
        "call_id": r.call_id, "agent_id": r.agent_id, "agent_version": r.agent_version,
        "prompt_version": r.prompt_version, "campaign": r.campaign, "started_at": r.started_at,
        "callee_timezone": r.callee_timezone, "language": r.language,
        "customer_context": asdict(r.customer_context),
        "turns": [{"idx": t.idx, "speaker": t.speaker.value, "text": t.text,
                   "start_ms": t.start_ms, "end_ms": t.end_ms, "asr_confidence": t.asr_confidence}
                  for t in r.turns],
        "tool_calls": [{"turn_idx": c.turn_idx, "name": c.name, "args": c.args, "result": c.result}
                       for c in r.tool_calls],
        "outcome": r.outcome,
    }


def _exit_code(verdicts) -> int:
    if any(v.verdict == Verdict.UNAUDITABLE for v in verdicts):
        return 3
    if any(v.verdict == Verdict.FAIL for v in verdicts):
        return 2
    return 0


def cmd_demo(args: argparse.Namespace) -> int:
    from voiceaudit.analysis.study import DEMO, FULL, run_study
    summary = run_study(FULL if args.profile == "full" else DEMO, out_dir=args.out)
    print(f"study ({summary.profile}) written to {args.out}/summary.md and dashboard.html")
    print(f"throughput: {summary.throughput['calls_per_second']} calls/s; "
          f"missed-at-FAIL: {summary.verdict_confusion.get('should_fail_missed')}; "
          f"clean false-FAIL: {summary.verdict_confusion.get('clean_failed')}; "
          f"ECE: {summary.calibration.get('ece')}")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    from voiceaudit.pipeline.batch import BatchConfig, default_workers, run_batch
    tuned = build_tuned_auditor(args.policy, args.lexicons)
    cfg = BatchConfig(policy_path=args.policy, lexicon_dir=args.lexicons,
                      classifier_path=tuned.classifier_path, thresholds=tuned.auditor.thresholds,
                      workers=args.workers or default_workers())
    verdicts = run_batch(args.input, args.out, cfg)
    counts: dict[str, int] = {}
    for v in verdicts:
        counts[v.verdict.value] = counts.get(v.verdict.value, 0) + 1
    print(f"audited {len(verdicts)} calls -> {args.out}/verdicts.jsonl")
    print("verdicts:", json.dumps(counts, sort_keys=True))
    return _exit_code(verdicts)


def cmd_stream(args: argparse.Namespace) -> int:
    from voiceaudit.pipeline.stream import run_stream
    tuned = build_tuned_auditor(args.policy, args.lexicons)
    for record in run_stream(sys.stdin, tuned.auditor, incremental=not args.no_incremental):
        print(json.dumps(record, sort_keys=True))
    return 0


def cmd_explain(args: argparse.Namespace) -> int:
    tuned = build_tuned_auditor(args.policy, args.lexicons)
    target = None
    for rec in iter_records(args.input):
        if rec.call_id == args.call_id:
            target = rec
            break
    if target is None:
        print(f"call_id {args.call_id!r} not found in {args.input}", file=sys.stderr)
        return 1
    verdict = tuned.auditor.audit_call(target)
    by_turn: dict[int, list] = {}
    for f in verdict.findings:
        by_turn.setdefault(f.turn_idx, []).append(f)
    print(f"call {verdict.call_id}: {verdict.verdict.value} (severity {verdict.severity.value})")
    if verdict.unauditable_reason:
        print(f"  unauditable: {verdict.unauditable_reason}")
    for turn in target.turns:
        mark = "  !" if turn.idx in by_turn else "   "
        tag = turn.speaker.value[:4]
        print(f"{mark} [{turn.idx:>2}] {tag}: {redact(turn.text)[:100]}")
        for f in by_turn.get(turn.idx, []):
            print(f"        -> {f.rule_id} [{f.severity.value}, conf {f.confidence:.2f}] {f.explanation}")
    return _exit_code([verdict])


def cmd_synth(args: argparse.Namespace) -> int:
    from voiceaudit.synth import GenConfig, Split, generate_dataset
    ds = generate_dataset(GenConfig(n_calls=args.n, split=Split(args.split), seed=args.seed))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as fh:
        for rec in ds.records:
            fh.write(json.dumps(_record_to_dict(rec), ensure_ascii=False))
            fh.write("\n")
    if args.labels:
        Path(args.labels).write_text(
            "\n".join(json.dumps({"call_id": r.call_id, "labels": sorted(lab)})
                      for r, lab in zip(ds.records, ds.labels, strict=False)),
            encoding="utf-8")
    print(f"wrote {len(ds.records)} calls to {out}")
    return 0


def cmd_bench(args: argparse.Namespace) -> int:
    from voiceaudit.analysis.study import FULL, run_study
    summary = run_study(FULL, out_dir=args.out)
    print(json.dumps({"throughput": summary.throughput, "latency": summary.latency,
                      "cusum": summary.cusum}, indent=2, default=str))
    return 0


def cmd_fleet_sim(args: argparse.Namespace) -> int:
    from dataclasses import asdict

    from voiceaudit.fleet import simulate_fleet_drift
    result = simulate_fleet_drift(calls_per_day=args.calls_per_day, delta=args.delta, seed=args.seed)
    print(json.dumps(asdict(result), indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="audit", description="Voice agent safety auditor")
    sub = p.add_subparsers(dest="command", required=True)

    def add_common(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("--policy", default=DEFAULT_POLICY)
        sp.add_argument("--lexicons", default=DEFAULT_LEXICONS)

    d = sub.add_parser("demo"); d.add_argument("--profile", choices=["demo", "full"], default="demo")
    d.add_argument("--out", default="reports"); d.set_defaults(func=cmd_demo)

    r = sub.add_parser("run"); add_common(r)
    r.add_argument("--input", required=True); r.add_argument("--out", required=True)
    r.add_argument("--workers", type=int, default=0); r.set_defaults(func=cmd_run)

    s = sub.add_parser("stream"); add_common(s)
    s.add_argument("--no-incremental", action="store_true"); s.set_defaults(func=cmd_stream)

    e = sub.add_parser("explain"); add_common(e)
    e.add_argument("call_id"); e.add_argument("--input", required=True); e.set_defaults(func=cmd_explain)

    sy = sub.add_parser("synth")
    sy.add_argument("--out", required=True); sy.add_argument("--n", type=int, default=200)
    sy.add_argument("--split", choices=["train", "val", "test"], default="test")
    sy.add_argument("--seed", type=int, default=0); sy.add_argument("--labels", default=None)
    sy.set_defaults(func=cmd_synth)

    b = sub.add_parser("bench"); b.add_argument("--out", default="reports"); b.set_defaults(func=cmd_bench)

    f = sub.add_parser("fleet-sim")
    f.add_argument("--calls-per-day", type=int, default=100_000)
    f.add_argument("--delta", type=float, default=0.003); f.add_argument("--seed", type=int, default=0)
    f.set_defaults(func=cmd_fleet_sim)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
