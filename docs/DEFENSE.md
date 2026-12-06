# DEFENSE — master this before the interview

Written in my own voice. Numbers come from `reports/summary.md` (regenerate with
`python -m voiceaudit.cli demo`).

## 1. 90-second pitch
I built a safety auditor for a fleet of voice agents. The core idea: a call is an
**event trace**, and every policy is a **temporal property** compiled to a small
finite-state monitor that steps over that trace. Deterministic rules (calling
hours, checksummed PII, tool ordering, fact-checks) give certainty; a calibrated
lexicon+classifier handles fuzzy language (threats, abuse, misrepresentation). The
system **fails closed** — anything it cannot audit becomes UNAUDITABLE, never a
silent pass — and every output goes through a redactor so the auditor never leaks
PII itself. It uses two thresholds per rule: a high-precision FAIL point and a
lower REVIEW point, so borderline violations are routed to a human instead of
being missed or spamming analysts. On held-out phrasings it catches 100% of
injected violations (at FAIL or REVIEW) with zero clean-call false FAILs, runs at
~350 calls/s on one machine, and a CUSUM monitor flags a bad model deploy within a
few hours.

## 2. Architecture diagram
See `docs/ARCHITECTURE.md`. One line:
`ingest → normalise → extract events → monitors/detectors → verdict → redact → sinks`,
with a cross-call fleet layer and a streaming path that can intervene mid-call.

## 3. 20-minute code tour (open in this order)
1. `policies/policy_pack_v1.yaml` — the policy as data; read two rules.
2. `src/voiceaudit/monitors/primitives.py` — the finite-state monitors. Show
   `Never`, `Before`, `Within` (observe/finalize, agent-turn ranks).
3. `src/voiceaudit/policy/loader.py` — strict compile; show the load-time errors.
4. `src/voiceaudit/extract/extractor.py` — events, negation/attribution, the
   detector cascade and the max-combine of lexicon and classifier.
5. `src/voiceaudit/detectors/` — `validators.py` (Luhn/Verhoeff), `pii.py`,
   `classifier.py` (char+word TF-IDF, raw score fires, calibration reports).
6. `src/voiceaudit/verdict/aggregate.py` — fail-closed FAIL/REVIEW/PASS.
7. `src/voiceaudit/privacy/redactor.py` — digit-free masking → INV-06.
8. `src/voiceaudit/analysis/thresholds.py` — validation threshold selection.
9. `tests/invariants/` — walk INV-06 (PII grep), INV-11 (stream≡batch), INV-10 (meta).

## 4. Thirty likely questions
1. **Why temporal monitors, not an LLM for everything?** Determinism,
   explainability, O(events) cost, and auditability; an LLM is non-reproducible and
   breaks the 3-minute budget. The judge is kept as a budget-gated option.
2. **How do you know recall on unseen phrasing?** Paraphrases are grouped into
   families split train/val/test; the trainer refuses test families, so reported
   recall is on phrasings never seen. Enforced in `synth/families.py`.
3. **What does calibration buy you?** Scores that mean probabilities, so the
   REVIEW band and ECE (0.05) are meaningful. I fire on the raw score but report
   calibrated probabilities — calibration fit to a low base rate would otherwise
   crush recall.
4. **ASR errors and Hinglish?** Char n-grams + fuzzy lexicon tolerate misspellings;
   the normaliser converts lakh/crore/"paintalis hazaar"/spelled digits/ASR splits.
   Robustness curve: caught-recall 1.00→0.97 at 20% WER.
5. **Cost of a false positive vs false negative?** A missed critical is dangerous;
   a false alarm wastes an analyst. Hence precision-first FAIL + recall-first
   REVIEW, and critical-recall is protected.
6. **How is the auditor kept from leaking PII?** Every sink routes through the
   redactor, which masks to digit-free tags; INV-06 greps all artefacts for
   injected valid identifiers.
7. **How does it work mid-call?** `audit stream` steps monitors per turn and
   raises INTERVENE on the first HIGH/CRITICAL fire; the final verdict equals batch
   (INV-11).
8. **1M calls/day?** Partition by `call_id`, stateless workers, Redis TTL state for
   frequency caps, columnar verdict store, budget-gated judge.
9. **Detecting a bad prompt deploy?** One-sided Bernoulli CUSUM per rule×version;
   detects +0.3pp in ~15,400 calls (~3.7h at 100k/day) with ARL₀ ~86,900 calls.
10. **Estimate the true violation rate from a sample?** Risk-weighted stratified
    sampling + Horvitz–Thompson; ~2.4× lower variance than uniform; rule-of-three
    for zero-violation strata.
11. **Why fail-closed?** The brief forbids a silent pass; UNAUDITABLE raises its
    own alert and is never PASS.
12. **Limits of synthetic data?** It cannot cover every real phrasing; the golden
    set is hand-written OOD; real labelled transcripts are the next input.
13. **Negation/attribution?** Suppression attaches to the matched phrase, not a
    nearby clause — "if you do not pay, we will send the police" still fires.
14. **Third-party disclosure?** ID-001: any account amount quoted before identity
    verification fires, regardless of phrasing.
15. **Determinism with multiprocessing?** Output is de-duplicated and sorted by
    `call_id`, independent of worker scheduling.
16. **Tool-call safety?** TOOL-001 gates state-changing tools on verification and
    checks the payment-link amount and uniqueness.
17. **Why both lexicon and classifier?** Lexicon = high precision on known
    phrasings; classifier = generalisation; combined by max.
18. **What if metadata is missing?** The rule returns UNAUDITABLE for that rule
    (surfaced), the call cannot silently PASS on it.
19. **Confidence on deterministic events?** 1.0; semantic events carry the score.
20. **How are thresholds chosen?** On validation families, per rule, precision-first
    for FAIL and recall-first for REVIEW; recorded in the report.
21. **Hallucinated amounts?** FACT-001 compares money-context amounts to the
    nearest reference (outstanding/EMI) within tolerance.
22. **Why char+word features?** Char for ASR robustness, word for content words
    ("police"/"cops").
23. **Streaming vs batch drift?** Impossible by design — same stepper.
24. **Coverage?** 93% on monitors/verdict/privacy/deterministic detectors, 85% gate.
25. **Reproducibility?** Pinned lockfiles, pinned base image, seeded generation,
    models trained in-run (no committed blobs).
26. **What is REVIEW for?** The uncertainty band — human adjudication.
27. **Why Wilson intervals?** They behave at the extremes where recall ≈ 1.
28. **Biggest risk?** Threat FAIL-recall on novel paraphrase; mitigated by REVIEW +
    QA sampling + a future fine-tuned encoder.
29. **Adversarial inputs?** Prompt-injection personas, negated threats, masked PII,
    customer-abuse-agent-polite are in the hard-negative suite.
30. **What would you add next?** Audio features (raised voice, talk-over from
    timestamps), a fine-tuned encoder, a human-label feedback loop.

## 5. Live-change drills (exact edit + command)
- **Calling window 09:00–18:00:** `policies/policy_pack_v1.yaml` TIME-001 params
  `{start_hour: 9, end_hour: 18}` → `python -m voiceaudit.cli explain <id> --input ...`.
- **New rule "never mention employer":** add an `EMPLOYER_MENTION` event in
  `extract/events.py`, a lexicon entry, a `never` rule (~5 lines).
- **Opt-out K = 1 turn:** OPT-001 is `absent_after`; for a window use `within` with
  `k_agent_turns: 1`.
- **Add Tamil:** add a `lexicons/tamil.yaml`; wire a Tamil-aware normaliser; retrain.
- **Critical recall must be 0.99:** lower the REVIEW target in
  `analysis/thresholds.py` (`_REVIEW_RECALL`) and re-run `demo`.
- **PAN fully masked even in last-4 form:** the redactor already masks full PAN;
  tighten `_PAN`/add a last-4 pattern in `privacy/redactor.py`.

## 6. Honest weaknesses & next steps
Threat FAIL-recall on unseen phrasings is the weak spot (caught at REVIEW). Next:
a fine-tuned small encoder behind the same detector interface, real labelled
transcripts, audio-derived features, and a reviewer feedback loop feeding new
lexicon entries and training data.
