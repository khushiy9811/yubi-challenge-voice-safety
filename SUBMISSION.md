**Submission Header:** Problem 4 – AI Voice Agent Safety & Invariant Verification
**Candidate Name:** Khushi Yadav
**Institution & Roll Identifier:** Vellore Institute of Technology (VIT) Bhopal | 23BAI10456
**GitHub Repository Link:** https://github.com/khushiy9811/yubi-challenge-khushi-voice-safety
**Target Commit Hash:** 36d26fad6c24f0028a4793f8cd124fc9e5c8e1b2  (code freeze; the next commit only fills in this line)

## 1. Problem Definition
Audit ~100,000 voice-agent calls/day for a fintech lender, catch policy and safety
violations reliably, explain each with evidence, run continuously, and never let a
bad call through silently. The hard constraint is asymmetric: a missed critical
violation (threat, PII leak, calling an unverified third party) is far worse than a
false alarm, yet false alarms must stay low enough for analysts to trust the tool.

## 2. Solution Approach with usecase
I treat each call as an **event trace** and each policy as a **temporal property**.
A compliance analyst opens the dashboard, sees fleet PASS/REVIEW/FAIL counts and
per-rule violation rates with confidence intervals, filters the findings table, and
drills into a call to see the offending turns highlighted with a redacted snippet
and the rule rationale. An on-call engineer runs `audit stream`: monitors step
turn-by-turn and raise a mid-call **INTERVENE** when a critical violation fires,
modelling a barge-in/hand-off. To change policy they edit `policies/policy_pack_v1.yaml`
(≈5 lines) — no code. Trade-off: deterministic rules give certainty where the
world is crisp (time windows, checksummed PII, tool ordering); a calibrated
classifier generalises where language is fuzzy (threats, abuse); an LLM-judge
interface exists but is off by default (offline mock) to respect the 3-minute and
reproducibility budget.

## 3. User Interface Design
`reports/dashboard.html` is one self-contained offline file: KPI tiles, per-rule
recall/precision bars, a reliability diagram, a filterable redacted findings table,
and the raw aggregates. The CLI mirrors it: `audit explain <id>` prints the same
drill-down; exit codes 0/2/3 encode no-FAIL / FAIL / UNAUDITABLE for pipelines.

## 4. System Architecture & Technical Approach
Pipeline of pure stages: ingest+validate → normalise → extract typed events →
monitors + detectors → fail-closed verdict → redact → sinks (JSONL/SQLite/HTML).
Policies compile to **finite-state monitors** (`never`, `before`, `within`,
`absent_after`, `count_le`, `eventually_by_turn`, `equals_truth`, `time_window`,
plus DNC and tool-ordering checks) that step in O(events) and serialise, so the
same object drives batch and streaming. Detectors cascade: Luhn/Verhoeff/PAN PII,
fact-checks against `customer_context`, a rapidfuzz lexicon (English + romanised
Hinglish) with negation/attribution handling, and a char+word TF-IDF logistic
classifier with isotonic/Platt calibration. Normalisation handles lakh/crore,
"paintalis hazaar", spelled digits and ASR splits. This fits 100k/day because each
call is independent and linear in turns; batch is multiprocessing with ordered,
de-duplicated output.

## 5. Invariants, Concurrency & Edge Conditions
Eleven invariants each have a dedicated test: INV-01 one verdict per `call_id`,
idempotent under duplicated/shuffled batches with multiprocessing; INV-02
determinism (byte-identical); INV-03 fail-closed (malformed/empty/wrong-script/
low-ASR → UNAUDITABLE, hypothesis-fuzzed, never raises); INV-04 severity
monotonicity; INV-05 evidence integrity; INV-06 no plaintext PII in any output
(generated valid Aadhaar/PAN/card/phone, grepped from JSONL+SQLite); INV-07 100%
mutation kill of deterministic violations; INV-08 metamorphic stability; INV-09
linear latency; INV-10 every rule has a positive+negative case; INV-11 streaming ≡
batch. The redactor masks to digit-free tags on every path, making INV-06 hold by
construction. UNAUDITABLE never counts as PASS.

## 6. Empirical Benchmarks & Performance Metrics
Held-out TEST families (unseen phrasings): **caught-recall 1.00 on all 15
per-call rules**, **0 missed violations, 0 clean-call false FAILs**; macro FAIL
precision ~0.97; critical deterministic rules (TIME/ID/PII/TOOL/FACT/DNC) 1.00/1.00
with Wilson CIs; OOD golden set 12/12. ECE 0.05. Robustness: macro caught-recall
1.00 → 0.97 at 20% ASR word-error rate. Throughput: 10k calls in ~29 s ≈ **348
calls/s** on 15 workers (100k/day ≈ 1.16 calls/s avg; ~×30 headroom over a 10×
peak); p99 ~22 ms; `make run` ~76 s warm, <180 s cold. Fleet CUSUM detects a +0.3pp
regression in ~15,400 calls (~3.7 h at 100k/day) with in-control ARL₀ ~86,900
calls. QA Horvitz–Thompson estimate 0.611 vs true 0.620, ~2.4× lower variance than
uniform; rule-of-three upper bound 3/n. Environment: Python 3.12.7. Fleet/QA use
simulated outcome streams.

## 7. Trade-Off Analysis & Scalability Limits
Rules vs ML vs LLM-judge: rules maximise precision/certainty, ML generalises, the
judge is budget-gated to the uncertainty band. Recall vs analyst load is managed by
the two-threshold (FAIL/REVIEW) design. At 10× (1M/day) the semantic tier and
cross-call state are the bottleneck → partition the stream by `call_id`, stateless
workers, Redis TTL state for frequency caps, a columnar verdict store, and a
budget-gated judge. Honest weak spot: threat FAIL-recall on novel paraphrases (a
fine-tuned encoder slots into the same interface).

## 8. AI Assistance Audit Log
Tools: Claude Code (Opus 4.8) wrote the implementation under my direction; Claude
on claude.ai drafted the brief. Real caught mistakes: (1) verdict severity compared
a string-enum alphabetically ("high">"critical"); fixed with an explicit rank and a
regression test. (2) The negation rule suppressed a real threat after "do not pay";
the golden set caught it and I scoped negation to the matched phrase. Full log:
`docs/AI_AUDIT_LOG.md`.
