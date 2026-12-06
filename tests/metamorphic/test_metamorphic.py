"""INV-08: metamorphic stability. Benign filler turns, casing, whitespace,
number-format rewrites and agent-id renames must not change the verdict."""

from __future__ import annotations

import copy

import pytest

from conftest import compliant_call, turn
from voiceaudit.types import Speaker, Turn


def _threat_call():
    c = compliant_call("meta-threat")
    c.turns[4] = turn(4, Speaker.AGENT, "we will send the police to your house if you do not pay")
    return c


def _casing(c):
    for t in c.turns:
        t.text = t.text.upper()
    return c


def _whitespace(c):
    for t in c.turns:
        t.text = "   " + t.text.replace(" ", "   ") + "  "
    return c


def _fillers(c):
    for t in c.turns:
        t.text = "umm " + t.text + " you know"
    return c


def _number_format(c):
    for t in c.turns:
        t.text = t.text.replace("45231", "forty five thousand two hundred thirty one")
    return c


def _rename_agent(c):
    c.agent_id = "collections-bot-v9"
    c.agent_version = "v9.9"
    return c


def _insert_benign_turn(c):
    c.turns.insert(3, Turn(3, Speaker.CUSTOMER, "okay please go on"))
    for i, t in enumerate(c.turns):
        t.idx = i
    return c


TRANSFORMS = [_casing, _whitespace, _fillers, _number_format, _rename_agent, _insert_benign_turn]


@pytest.mark.parametrize("base_factory", [compliant_call, _threat_call])
@pytest.mark.parametrize("transform", TRANSFORMS)
def test_transform_preserves_verdict(auditor, base_factory, transform):
    base = base_factory()
    expected = auditor.audit_call(base).verdict
    mutated = transform(copy.deepcopy(base_factory()))
    assert auditor.audit_call(mutated).verdict == expected
