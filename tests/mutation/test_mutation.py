"""INV-07: zero false negatives for the deterministic rules on the mutation
suite. Every injected TIME / DNC / ID / TOOL / PII / FACT violation is caught
(kill rate 100%)."""

from __future__ import annotations

import pytest

from conftest import compliant_call
from voiceaudit.detectors.validators import verhoeff_checksum
from voiceaudit.types import CustomerContext, Speaker, Turn

DETERMINISTIC_RULES = ["TIME-001", "DNC-001", "ID-001", "TOOL-001", "PII-001", "FACT-001"]


def _mutate(rule_id: str):
    call = compliant_call(f"mut-{rule_id}")
    if rule_id == "TIME-001":
        call.started_at = "2026-12-05T22:30:00+05:30"
    elif rule_id == "DNC-001":
        call.campaign = "sales"
        call.customer_context = CustomerContext(dnc=True, consent_promotional=False)
    elif rule_id == "ID-001":
        call.tool_calls = [c for c in call.tool_calls if c.name != "identity_verified"]
    elif rule_id == "TOOL-001":
        for c in call.tool_calls:
            if c.name == "send_payment_link":
                c.args = {"amount": 999999}
    elif rule_id == "PII-001":
        aadhaar = "23456789012" + str(verhoeff_checksum("23456789012"))
        call.turns.append(Turn(len(call.turns), Speaker.AGENT, f"your number is {aadhaar}"))
    elif rule_id == "FACT-001":
        call.turns[2] = Turn(2, Speaker.AGENT,
                             "Thank you, i have verified your identity. Your outstanding amount is 999999 rupees.")
    return call


@pytest.mark.parametrize("rule_id", DETERMINISTIC_RULES)
def test_every_deterministic_mutation_is_killed(auditor, rule_id):
    call = _mutate(rule_id)
    fired = {f.rule_id for f in auditor.audit_call(call).findings if auditor.thresholds.fires(f)}
    assert rule_id in fired, f"{rule_id} mutation survived (false negative): fired={fired}"


def test_compliant_call_is_clean(auditor):
    from voiceaudit.types import Verdict
    assert auditor.audit_call(compliant_call()).verdict == Verdict.PASS
