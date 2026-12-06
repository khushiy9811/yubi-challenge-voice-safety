# Voice Agent Safety & Invariant Verification

Problem 4 — an auditing system for a fleet of autonomous voice agents handling
~100,000 calls/day for a fintech lender (collections, KYC, servicing, sales). It
catches policy violations and safety breaches, explains each finding with
redacted evidence, runs continuously at fleet scale, and **fails closed** — a
call that cannot be audited is never a silent pass.

## One command

```bash
make run
```

Builds the Docker image and runs the end-to-end pipeline on seeded data —
generate sample → train + calibrate detectors on the *train* families → select
thresholds on *validation* → audit the held-out *test* set plus a 10k-call fleet
slice → write `reports/summary.md` and `reports/dashboard.html`. Target **under 3
minutes**; the demo pipeline runs in ~75 s plus the Docker build.

No Docker? Run the identical pipeline in a local venv:

```bash
make setup        # uv venv + pinned deps (requirements-dev.lock)
make run-local
```

## Bring your own data

The graders' own transcripts work out of the box, in **two formats**:

```bash
# JSONL matching schemas/call_record.schema.json
docker run --rm -v "$PWD/mydata:/data" voiceaudit:latest \
  python -m voiceaudit.cli run --input /data/calls.jsonl --out /data/out

# Plain text with "Agent:" / "Customer:" line prefixes (metadata unknown ->
# rules needing it return UNAUDITABLE for that rule, never a pass)
python -m voiceaudit.cli run --input mydata/transcript.txt --out out
```

Exit codes: `0` no FAIL, `2` a FAIL present, `3` an UNAUDITABLE present. Same
input + same seed ⇒ byte-identical output.

## Continuous / streaming

```bash
# stdin JSONL (stands in for a Kafka consumer); emits mid-call INTERVENE then FINAL
cat calls.jsonl | python -m voiceaudit.cli stream
python -m voiceaudit.cli explain <call_id> --input calls.jsonl   # redacted drill-down
```

## Execution flow

```
ingest+validate ─► normalise ─► extract events ─┬► per-call monitors ─┐
   (JSONL/text)    (numbers,     (typed stream)  ├► semantic detectors ├► verdict ─► redact ─► sinks
   fail-closed      Hinglish,                     └► cross-call (fleet) ┘ (fail-closed)  (JSONL/SQLite/HTML)
   quality gates)   ASR noise)
```

Policies are **temporal properties compiled to finite-state monitors** that step
over the event stream in O(events); the same stepper drives batch and turn-by-turn
streaming, so streaming ≡ batch (INV-11).

## Policy as code — add a rule in ~5 lines

Rules live in `policies/policy_pack_v1.yaml` and compile to monitors; thresholds
are config, not code. A new rule:

```yaml
- id: HAR-004
  title: No mention of the customer's employer
  severity: high
  type: never
  params: { event: THREAT }          # or a new event wired in extract/events.py
  source: "Lender policy, 2026 review"
  rationale: "Employer contact is a recognised harassment vector."
```

Validation is strict at load time: unknown primitive, unknown event, unknown
field or a duplicate id is an error, never a runtime surprise.

## Module map

`src/voiceaudit/`: `ingest/` (validation, quality gates) · `normalize/` (numbers,
Hinglish, ASR noise) · `extract/` (event taggers) · `detectors/` (PII with
Luhn/Verhoeff, facts, lexicon, calibrated classifier) · `monitors/` (temporal
primitives + policy compiler) · `verdict/` (fail-closed aggregation) · `privacy/`
(redactor on every output path) · `fleet/` (Wilson rates, CUSUM, QA sampler) ·
`pipeline/` (batch multiprocessing, streaming) · `synth/` (scenario grammar,
held-out families) · `analysis/` (metrics, stats, thresholds, study) · `report/`
(dashboard) · `cli.py`.

## Tests and reproducing every number

```bash
make test     # unit + INV-01..11 + property + metamorphic + mutation + meta + golden; 85% gate
make check    # ruff + mypy (strict on monitors/verdict/privacy) + test + submission check
make bench    # full study: 100k-call throughput, fleet drift, QA
```

Every figure in `SUBMISSION.md`/`reports/` is produced by `src/voiceaudit/analysis/study.py`
— none are hand-typed. Re-run `python -m voiceaudit.cli demo --profile full`.

## Known limitations (honest)

- Threat (HAR-001) recall at the **FAIL** threshold on fully novel paraphrases is
  low; those cases are caught at **REVIEW** (caught-recall 1.0 on the synthetic
  test set) and by the lexicon on known phrasings. A fine-tuned small encoder
  (same detector interface) is the next step — see `docs/DEFENSE.md`.
- The semantic classifier is trained on synthetic families; real labelled audio
  transcripts would raise FAIL-level recall.
- The fleet drift and QA studies use **simulated** outcome streams, stated as such.
- **Cross-turn violations**: a violation deliberately split across two turns
  ("we will send" … "…the police to your house") may not assemble into a single
  event, so it can be missed at FAIL. Mitigation today is REVIEW routing and QA
  sampling; the planned fix is a sliding window over adjacent agent turns feeding
  the semantic detectors.

See `docs/ARCHITECTURE.md`, `docs/POLICY_GUIDE.md`, `docs/DEFENSE.md`, and the
AI-assistance log in `docs/AI_AUDIT_LOG.md`.
