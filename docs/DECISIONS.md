# Decisions

Each entry: decision, alternatives considered, why, date (IST).

## 2026-12-06 — GitHub account mismatch
- Decision: do all build + commit work locally; do not push. Leave push commands
  in the handoff for Khushi to run after `gh auth login` as khushiy9811.
- Alternatives: push to the currently authenticated `theshubhamtripathi` account.
- Why: the submission must live at github.com/khushiy9811. Pushing to the wrong
  account would put the repo in the wrong place and is outward-facing; the push
  is the last P5 step anyway.

## 2026-12-06 — Events module location
- Decision: canonical event-type names live in `extract/events.py`.
- Why: extraction owns the event vocabulary; monitors/policy import the names.

## 2026-12-06 — FACT-001 as a FACT_MISMATCH event, not generic equals_truth
- Decision: a dedicated fact detector emits FACT_MISMATCH when an agent-quoted,
  money-context amount matches neither outstanding nor EMI within tolerance; a
  `never(FACT_MISMATCH)` rule then fires. The generic `equals_truth` primitive is
  retained and unit-tested but not used for FACT-001.
- Alternatives: `equals_truth(field=outstanding_amount)` directly.
- Why: a flat field mapping false-flags legitimate EMI quotes; nearest-reference
  matching avoids that. Amounts are gated on a money keyword and bounded
  magnitude so an incidental number ("card ending 4417") is never a quote.

## 2026-12-06 — Firing on raw classifier score; calibration for reporting only
- Decision: the fire/REVIEW decision uses the raw (balanced) logistic score; Platt
  calibration is applied only for the calibration diagram / ECE.
- Alternatives: fire on the calibrated probability.
- Why: Platt calibration fit to the low base rate suppresses recall on rare
  violations; mixing it into the decision drove semantic recall to zero.

## 2026-12-06 — Two thresholds per rule (FAIL + REVIEW)
- Decision: select a high-precision FAIL threshold and a lower, higher-recall
  REVIEW threshold on the validation families. A score between them routes to
  human REVIEW.
- Alternatives: a single recall-first threshold (floods analysts; 13% clean FP) or
  a single precision-first threshold (misses novel threats entirely).
- Why: it satisfies the #1 mandate — no silent pass (every violation is at least
  REVIEW) — while keeping zero clean-call FAILs. Matches the brief's uncertainty
  band.

## 2026-12-06 — Dropped matplotlib; charts are inline SVG
- Decision: remove `matplotlib` from dependencies and render the dashboard's
  reliability diagram and bars as inline SVG/CSS.
- Alternatives: keep matplotlib (the brief lists it as "report only").
- Why: nothing imports it, so it was an unused dependency; removing it drops six
  transitive wheels (matplotlib, pillow, contourpy, kiwisolver, fonttools, cycler),
  which speeds the cold Docker build toward the 3-minute budget and keeps the
  image lean. SVG is self-contained and offline, satisfying the dashboard brief.

## 2026-12-06 — Phase-5 red-team done inline, not via a subagent
- Decision: perform the Phase-5 red-team as an inline adversarial self-review.
- Why: the execution harness forbids spawning a subagent unless the user asks for
  one, which did not happen. The review still ran and its finding (cross-turn
  violations) is recorded in docs/AI_AUDIT_LOG.md and README limitations.

## 2026-12-06 — Redaction masks to digit-free tags
- Decision: masks replace a value with `[PHONE]` etc., keeping no "last four".
- Why: makes INV-06 hold by construction; a full identifier cannot survive into
  any output byte.
