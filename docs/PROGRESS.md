# PROGRESS — single source of truth

Resume rule: read this file and `git log --oneline -20`, then continue from the
first unchecked box.

## Candidate
- Name: Khushi Yadav
- Institution: Vellore Institute of Technology (VIT) Bhopal | Roll 23BAI10456
- GitHub: khushiy9811 | Repo: yubi-challenge-khushi-voice-safety
- Problem 4 – AI Voice Agent Safety & Invariant Verification
- Hard cutoff: 2026-12-06 17:00 IST | Freeze 16:30 IST

## Environment facts
- Python 3.12.7, git, gh, docker, uv all present.
- IMPORTANT: `gh` is logged in as `theshubhamtripathi`, NOT `khushiy9811`. Do not
  push to the wrong account. Khushi must `gh auth login` as khushiy9811 (or push
  manually). Local commits proceed regardless. See docs/DECISIONS.md.

## Phase status
- [x] P0 Bootstrap: repo, pinned deps (requirements.lock + requirements-dev.lock),
      venv, Makefile*, Dockerfile*, scripts/deadline.py, pre-commit deadline hook,
      PROGRESS/DECISIONS. (*Makefile/Dockerfile/CI pending — see below)
- [x] P1 Core MVP: schema + loaders (JSONL + text), normaliser, event extraction,
      temporal monitor engine + compiler, policy YAML v1, redactor, verdict
      aggregation (fail-closed), JSONL/SQLite sinks, batch + streaming runners.
- [x] P2 Depth: synthetic generator with train/val/test families + hard negatives,
      semantic detectors (lexicon + calibrated char+word classifier), cross-call
      fleet layer (Wilson rates, CUSUM, QA sampler), streaming mid-call INTERVENE.
- [ ] P3 Evidence: per-rule P/R/F1 with CIs, calibration/ECE, throughput/latency on
      100k, CUSUM + QA studies, HTML dashboard, reports/summary.md.
- [ ] P4 Hardening & docs: invariant/property/metamorphic/mutation/meta tests,
      Makefile, Dockerfile, CI, README, SUBMISSION, DEFENSE, ARCHITECTURE,
      POLICY_GUIDE. `make run` < 3 min measured.
- [ ] P5 Verify & freeze: subagent red-team, fixes, final green run, finalize.sh,
      handoff file, push.

## Current measured performance (held-out TEST families, seed 9, n=800)
- caught-recall (FAIL or REVIEW) = 1.00 for ALL 15 rules → no silent pass.
- FAIL-recall = 1.00 for 14/15 rules; HAR-001 (threat) is REVIEW-only on fully
  novel paraphrases (FAIL-recall 0 there), caught at REVIEW. Lexicon catches
  known threat phrasings at FAIL.
- Precision 1.00 on 13/15 FAIL rules; MIS-001 ~0.70.
- Clean-call verdicts: 0 FAIL (no false alarms), ~87% PASS, ~13% REVIEW (traps).

## TODO next (in order)
1. CLI (`audit run|stream|explain|synth|bench|fleet-sim|demo`) + study module.
2. Makefile (`run`/`run-local`/`test`/`bench`/`check`), Dockerfile (pinned, non-root), CI.
3. `make run` end-to-end under 3 min, writing reports/ + data/sample/.
4. Tests: tests/unit, invariants (INV-01..11), property, metamorphic, mutation, golden, meta.
5. reports/summary.md + dashboard.html; robustness-vs-WER curve.
6. README, SUBMISSION (<=800 words), DEFENSE, ARCHITECTURE, POLICY_GUIDE.
7. finalize.sh, check_submission.py, time_run.sh; handoff; push (account caveat).
