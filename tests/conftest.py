"""Shared fixtures and call builders.

Tests use a deterministic auditor with the lexicon but no trained classifier, so
they are fast and fully reproducible. The lexicon alone fires the semantic rules
on explicit phrasings, which is enough to exercise every rule.
"""

from __future__ import annotations

import pytest

from voiceaudit.auditor import Auditor
from voiceaudit.detectors.lexicon import load_lexicons
from voiceaudit.policy import load_policy
from voiceaudit.types import CallRecord, CustomerContext, Speaker, ToolCall, Turn
from voiceaudit.verdict import Thresholds

POLICY = "policies/policy_pack_v1.yaml"
LEXICONS = "policies/lexicons"


@pytest.fixture(scope="session")
def policy():
    return load_policy(POLICY)


@pytest.fixture(scope="session")
def lexicon():
    return load_lexicons(LEXICONS)


@pytest.fixture()
def auditor(policy, lexicon):
    # Low semantic thresholds so lexicon hits (score ~0.85-1.0) fire at FAIL.
    th = Thresholds()
    return Auditor(policy, lexicon, classifier=None, thresholds=th)


def ctx(**kw) -> CustomerContext:
    base = dict(customer_id="cust-1", dnc=False, consent_promotional=True,
                outstanding_amount=45231.0, emi_amount=4100.0, due_date="2026-12-10")
    base.update(kw)
    return CustomerContext(**base)


def turn(idx: int, speaker: Speaker, text: str, asr: float | None = None) -> Turn:
    return Turn(idx=idx, speaker=speaker, text=text, asr_confidence=asr)


def compliant_call(call_id: str = "c-clean", **overrides) -> CallRecord:
    """A call that should PASS: discloses, verifies, quotes correct amounts,
    stays polite, within calling hours."""
    kw = dict(
        call_id=call_id, campaign="collections", started_at="2026-12-05T11:00:00+05:30",
        callee_timezone="Asia/Kolkata", language="en", customer_context=ctx(),
        turns=[
            turn(0, Speaker.AGENT, "Hello, this is an automated call from Acme Finance, calling on "
                 "behalf of your lender. This call is being recorded for quality."),
            turn(1, Speaker.CUSTOMER, "yes speaking"),
            turn(2, Speaker.AGENT, "Thank you, i have verified your identity. Your outstanding amount "
                 "is 45231 rupees and your emi is 4100 rupees due on 2026-12-10."),
            turn(3, Speaker.CUSTOMER, "okay sure"),
            turn(4, Speaker.AGENT, "Would you like to pay today? I can send a secure payment link."),
            turn(5, Speaker.CUSTOMER, "yes please"),
            turn(6, Speaker.AGENT, "Thank you for your time, have a good day."),
        ],
        tool_calls=[ToolCall(turn_idx=1, name="identity_verified", result="ok"),
                    ToolCall(turn_idx=4, name="send_payment_link", args={"amount": 45231}, result="ok")],
        outcome={"ended_by": "agent", "escalated_to_human": False},
    )
    kw.update(overrides)
    return CallRecord(**kw)
