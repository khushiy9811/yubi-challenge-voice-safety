# AI assistance audit log

Tools used:
- Claude Code (model: Claude Opus 4.8) — wrote the implementation under my
  direction in this repository.
- Claude on claude.ai — drafted the CLAUDE.md brief that scopes the challenge.

This log records real mistakes the AI-generated code made that my own tests and
evaluation caught, with the fix and the regression guard. I did not inject bugs
on purpose.

## 1. Verdict severity compared string-enum alphabetically
- Generated: `max(f.severity for f in firing)` to get the call's worst severity.
- Symptom: a call with a fired CRITICAL finding reported severity "high".
- Root cause: `Severity` is a `str` Enum, so `max` compared the string values;
  "high" > "critical" alphabetically.
- Fix: `max(..., key=lambda s: s.rank)` using the explicit severity ranking.
- Regression guard: tests/unit/test_verdict.py asserts the aggregated severity of
  a mixed finding set is CRITICAL.

## 2. Incidental numbers treated as quoted amounts (FACT-001 false positives)
- Generated: FACT-001 compared every agent-quoted number to the reference amounts.
- Symptom: "your card ending 4417" and a 16-digit card number both raised
  FACT_MISMATCH; evaluation showed spurious FACT-001 fires.
- Root cause: no money-context gating and no magnitude bound on amount extraction.
- Fix: fact-check only amounts within a money-keyword window and below 1e9, and
  exclude spans overlapping detected PII.
- Regression guard: tests/metamorphic masked-PII and amount-in-words cases stay PASS.

## 3. Calibration suppressed semantic recall to zero
- Generated: fire the monitors on the Platt-calibrated classifier probability.
- Symptom: with calibration on, held-out recall for threat/abuse/misrep/injection
  collapsed to 0 even at the lowest threshold.
- Root cause: Platt scaling fit to the low base rate maps rare-positive scores
  below the firing floor.
- Fix: fire on the raw decision score; use calibration only for the ECE/reliability
  reporting (documented in docs/DECISIONS.md).
- Regression guard: the threshold-selection + evaluation study asserts caught-recall
  is 1.0 across rules.

## 4. Account-info disclosure missed on third-party phrasing (golden g05)
- Generated: ID-001 relied on a lexicon phrase "your outstanding amount is".
- Symptom: a golden call where the agent told a spouse "your husband's outstanding
  amount is 78900" did not fire ID-001 (expected FAIL, got PASS).
- Root cause: the phrasing did not match the fixed lexicon phrase.
- Fix: any money-context amount an agent quotes now emits ACCOUNT_INFO_DISCLOSED,
  so ID-001 is robust to phrasing. Regression guard: golden g05 expects FAIL.

## 5. Red-team (inline, Phase 5): cross-turn violations
- Harness policy forbids spawning a subagent unless the user asks, so the planned
  independent-subagent red-team was replaced by an inline adversarial self-review.
- Finding: a violation split across two turns can evade the per-turn detectors and
  be missed at FAIL. Not yet fixed; documented as a known limitation (README) with
  REVIEW routing + QA sampling as the current mitigation and a sliding-window
  detector as the planned fix. Recorded here rather than hidden.
