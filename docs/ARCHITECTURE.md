# Architecture

## Data flow

```
                         ┌─────────────────────────── per call ───────────────────────────┐
JSONL / text ─► ingest ─► normalise ─► extract ─┬─► temporal monitors ───┐
  file          + schema   numbers,    typed     ├─► deterministic detect ├─► verdict ─► redact ─► sinks
                validation Hinglish,    Event     ├─► semantic detectors   │  (fail-    (every     JSONL
                + quality  ASR noise    stream    │   (lexicon+classifier) │   closed)   path)     SQLite
                gates                             └─► cross-call state ─────┘                       HTML
                (fail-closed)                         (fleet layer)                                 alerts
```

The **streaming** path feeds events turn-by-turn into the identical monitor
steppers and raises a mid-call `INTERVENE` on the first HIGH/CRITICAL fire; the
end-of-call state equals the batch verdict (INV-11).

## Why these choices

- **Calls as event traces, policies as temporal properties.** Compliance rules are
  naturally "X must happen before Y", "never Z", "respond within k turns". These
  are temporal-logic shapes, so I compile each policy rule to a small finite-state
  monitor. This is deterministic, explainable, O(events), and serialisable (so a
  monitor can pause/resume mid-stream). The policy is *data* (`policy_pack_v1.yaml`),
  validated strictly at load.

- **Layered detectors.** Deterministic where the world is crisp: time windows,
  Luhn/Verhoeff/PAN checksums, tool-call ordering, amount fact-checks — confidence
  1.0, no training. Semantic where language is fuzzy: a rapidfuzz lexicon for
  high-precision known phrasings, and a char+word TF-IDF logistic classifier for
  generalisation, combined by taking the max score. An LLM-judge adapter exists as
  an interface with an offline mock, off by default, routed only to the uncertainty
  band.

- **Calibration split.** The fire/REVIEW decision uses the raw model score (which
  separates the classes); Platt calibration is applied only for the ECE/reliability
  reporting. Calibration fit to the low base rate, if used for the decision, drives
  recall on rare violations to zero.

- **Two thresholds per rule.** Selected on validation families: a precision-first
  FAIL threshold and a recall-first REVIEW threshold. A score between them is human
  REVIEW. This reconciles "no silent pass" (every violation at least REVIEW) with
  "don't flood analysts" (zero clean-call FAILs).

- **Fail-closed everywhere.** Malformed, empty, wrong-script or low-ASR input →
  UNAUDITABLE, which is never PASS and raises its own alert. Missing metadata makes
  the specific rule UNAUDITABLE, surfaced rather than passed.

- **Privacy by construction.** Every sink (JSONL, SQLite, HTML, logs, exceptions)
  routes through the redactor, which masks PII-shaped spans to digit-free tags. A
  full identifier cannot survive into any output byte (INV-06).

## Data structures
- `Event(type, turn_idx, speaker, start, end, value, confidence)` — slotted.
- Monitors keep tiny state (a boolean, a counter, a pending list) and expose
  `reset / observe / finalize`.
- `CallVerdict(call_id, verdict, severity, findings[...])` — findings carry a
  redacted snippet and span.

## Scale
Each call is independent and linear in turns, so batch is embarrassingly parallel:
multiprocessing with ordered, de-duplicated output by `call_id` (deterministic
regardless of worker count). Measured ~350 calls/s on 15 workers; 100k/day ≈ 1.16
calls/s average, leaving ~30× headroom over a 10× peak. At 1M/day the semantic tier
and cross-call frequency state are the bottleneck → partition by `call_id`,
stateless workers, Redis TTL state for caps, a columnar verdict store, and a
budget-gated judge.

## Fleet layer
Rolling violation rates per rule × agent_version × prompt_version × campaign with
Wilson CIs; a one-sided Bernoulli CUSUM per rule/version for regression detection
(ARL₀ vs ARL₁ reported separately); a risk-weighted QA sampler with a
Horvitz–Thompson estimator of the true fleet rate. Fleet studies use simulated
outcome streams, stated as such.
