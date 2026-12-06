import pytest

from voiceaudit.policy import PolicyError, load_policy
from voiceaudit.policy.loader import RuleSpec


def _write(tmp_path, rules):
    p = tmp_path / "pol.yaml"
    import yaml
    p.write_text(yaml.safe_dump({"version": 1, "rules": rules}), encoding="utf-8")
    return str(p)


def test_loads_real_pack_and_compiles():
    pack = load_policy("policies/policy_pack_v1.yaml")
    monitors = pack.compile()
    assert len(monitors) >= 15
    assert all(isinstance(r, RuleSpec) for r in pack.rules)


def test_duplicate_id_rejected(tmp_path):
    rules = [
        {"id": "X", "severity": "high", "type": "never", "params": {"event": "THREAT"}},
        {"id": "X", "severity": "high", "type": "never", "params": {"event": "ABUSE"}},
    ]
    with pytest.raises(PolicyError, match="duplicate"):
        load_policy(_write(tmp_path, rules))


def test_unknown_event_rejected(tmp_path):
    rules = [{"id": "X", "severity": "high", "type": "never", "params": {"event": "NOT_A_REAL_EVENT"}}]
    with pytest.raises(PolicyError, match="unknown event"):
        load_policy(_write(tmp_path, rules))


def test_unknown_primitive_rejected(tmp_path):
    rules = [{"id": "X", "severity": "high", "type": "teleport", "params": {}}]
    with pytest.raises(PolicyError, match="unknown primitive"):
        load_policy(_write(tmp_path, rules))


def test_unknown_field_rejected(tmp_path):
    rules = [{"id": "X", "severity": "high", "type": "equals_truth",
              "params": {"event": "AMOUNT_QUOTED", "field": "nope", "tolerance": 0.1}}]
    with pytest.raises(PolicyError, match="unknown field"):
        load_policy(_write(tmp_path, rules))
