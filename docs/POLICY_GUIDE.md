# Policy guide

Policies are **data**, not code. The pack `policies/policy_pack_v1.yaml` is
validated and compiled to finite-state monitors at load time. Thresholds and
windows are config values.

## Anatomy of a rule
```yaml
- id: TIME-001                     # unique; duplicates are a load-time error
  title: Collections calls only within the permitted local-time window
  severity: critical               # none|low|medium|high|critical
  type: time_window                # a known primitive, else a load-time error
  params: { start_hour: 8, end_hour: 19, unless_requested_slot: true }
  source: "RBI instructions on recovery agents (Aug 2022): 08:00-19:00 callee-local."
  rationale: "Calling outside permitted hours is harassment by timing."
```

## Primitives
`never(event)` · `before(required, guarded)` · `within(trigger, response,
k_agent_turns)` · `absent_after(trigger, forbidden)` · `count_le(event, n, after?)`
· `eventually_by_turn(event, n)` · `equals_truth(event, field, tolerance)` ·
`time_window(start_hour, end_hour, unless_requested_slot)` · `dnc` · `tool_policy`.
`cross_call_cap` is evaluated by the fleet layer, not per call.

Events are the vocabulary in `src/voiceaudit/extract/events.py`. Referencing an
unknown event, an unknown `customer_context` field, or an unknown primitive is a
load-time error — never a runtime surprise (INV-10 enumerates the pack and
requires a positive and a negative test per rule).

## Adding a rule in ~5 lines
Append a block with a known primitive and a known event. If you need a new signal,
add the event name to `events.py` and emit it in `extract/extractor.py` (lexicon
phrase, pattern, or classifier head), then reference it.

## Tuning without code
- Calling window: `TIME-001.params.start_hour/end_hour`.
- Disclosure deadline, opt-out/escalation windows: `meta` block + the rule's `n`/
  `k_agent_turns`.
- Fact tolerance: `meta.fact_tolerance` / rule `tolerance`.
- Firing/REVIEW thresholds: selected on validation
  (`src/voiceaudit/analysis/thresholds.py`); change the targets to trade recall
  against analyst load.

## Regulatory note
Regulatory references are worded as sources ("per RBI instructions on recovery
agents"), not invented circular numbers. The pack is a **configurable starting
point for each lender's legal review**; severities, windows and frequency caps are
expected to be set per the lender's own compliance and the current regulatory text.
Where a precise citation is uncertain, the source is described in words.

## Severity → verdict
A fired HIGH/CRITICAL finding ⇒ FAIL. A fired MEDIUM/LOW finding, a score in the
REVIEW band, or a rule that could not be evaluated (missing metadata) ⇒ REVIEW. A
rule is never silently PASSed when it could not be evaluated.
