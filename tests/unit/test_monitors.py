"""Each monitor primitive on tiny event traces, including edge positions."""

from voiceaudit.monitors import (
    AbsentAfter,
    Before,
    CountLe,
    EqualsTruth,
    EventuallyByTurn,
    Never,
    Predicate,
    TimeWindow,
    Within,
    build_context,
)
from voiceaudit.types import CallRecord, CustomerContext, Event, Severity, Speaker, Turn

SEV = Severity.CRITICAL


def _ctx(n_turns: int = 6, **rec_kw):
    turns = [Turn(i, Speaker.AGENT if i % 2 == 0 else Speaker.CUSTOMER, f"t{i}") for i in range(n_turns)]
    rec = CallRecord(call_id="c", turns=turns, **rec_kw)
    return build_context(rec)


def ev(t: str, idx: int, value=None, conf: float = 1.0, spk: Speaker = Speaker.AGENT) -> Event:
    return Event(type=t, turn_idx=idx, speaker=spk, value=value, confidence=conf)


def run(monitor, events, ctx):
    monitor.reset()
    out = []
    for e in events:
        out += monitor.observe(e, ctx)
    out += monitor.finalize(ctx)
    return out


def test_never():
    m = Never("R", SEV, "no P", Predicate.of("P"))
    assert run(m, [ev("P", 0)], _ctx()) and not run(m, [ev("Q", 0)], _ctx())


def test_before():
    m = Before("R", SEV, "G before req", Predicate.of("REQ"), Predicate.of("G"))
    assert run(m, [ev("G", 0)], _ctx())                       # guarded with no required -> violation
    assert not run(m, [ev("REQ", 0), ev("G", 2)], _ctx())     # required first -> ok


def test_within_met_and_missed():
    trig, resp = Predicate.of("T"), Predicate.of("S")
    ctx = _ctx(8)
    ok = run(Within("R", SEV, "w", trig, resp, 2), [ev("T", 1), ev("S", 2)], ctx)
    assert not ok
    missed = run(Within("R", SEV, "w", trig, resp, 1), [ev("T", 0)], ctx)
    assert missed  # trigger, no response before call end


def test_absent_after():
    m = AbsentAfter("R", SEV, "no P after T", Predicate.of("T"), Predicate.of("P"))
    assert run(m, [ev("T", 0), ev("P", 2)], _ctx())
    assert not run(m, [ev("P", 0), ev("T", 2)], _ctx())  # P before the trigger is fine


def test_count_le():
    m = CountLe("R", SEV, "<=1", Predicate.of("P"), 1)
    assert len(run(m, [ev("P", 0), ev("P", 2), ev("P", 4)], _ctx())) == 1  # one violation on the 2nd


def test_count_le_after_trigger():
    m = CountLe("R", SEV, "<=0 after A", Predicate.of("P"), 0, after=Predicate.of("A"))
    assert not run(m, [ev("P", 0)], _ctx())              # before trigger: not counted
    assert run(m, [ev("A", 0), ev("P", 2)], _ctx())


def test_eventually_by_turn():
    m = EventuallyByTurn("R", SEV, "by agent turn 1", Predicate.of("P"), 1)
    assert not run(m, [ev("P", 0)], _ctx())   # agent turn 0 has rank 1 <= 1
    assert run(m, [], _ctx())                 # never seen -> finalize violation


def test_equals_truth():
    m = EqualsTruth("R", SEV, "match", "AMOUNT_QUOTED", "outstanding_amount", 0.02)
    ctx = _ctx(customer_context=CustomerContext(outstanding_amount=1000.0))
    assert run(m, [ev("AMOUNT_QUOTED", 0, value=2000.0)], ctx)        # 2x off -> violation
    assert not run(m, [ev("AMOUNT_QUOTED", 0, value=1005.0)], ctx)    # within 2%
    ctx2 = _ctx(customer_context=CustomerContext(outstanding_amount=None))
    marks = run(m, [ev("AMOUNT_QUOTED", 0, value=1005.0)], ctx2)
    assert marks and marks[0].unauditable


def test_time_window():
    m = TimeWindow("R", SEV, "window", 8, 19)
    out_late = run(m, [], _ctx(started_at="2026-12-05T22:00:00+05:30"))
    assert out_late and not out_late[0].unauditable
    assert not run(m, [], _ctx(started_at="2026-12-05T11:00:00+05:30"))
    marks = run(m, [], _ctx(started_at=None))
    assert marks and marks[0].unauditable
