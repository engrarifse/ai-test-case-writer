import pytest

from assistant.checks import gaps, twins
from assistant.device import load
from assistant.limits import limits, times, unclear

WINDOW, LIMITER, PUMP = load("window"), load("limiter"), load("pump")


def case(*steps):
    return {"title": "x", "steps": [{"set": s, "wait_ms": w, "expect": e} for s, w, e in steps]}


@pytest.mark.parametrize("text, wanted", [("force of more than 100 N", {"force": [100, 101]}), ("force below 20 N", {"force": [19, 20]}), ("force of at least 50 N", {"force": [49, 50]}), ("force up to 50 N", {"force": [50, 51]}),
                                          ("from 10 to 50 N", {"force": [9, 10, 50, 51]}), ("at 300 N", {"force": [300]}), ("more than 300 N", {"force": [300]}), ("within 100 ms", {}), ("5 Nm", {})])
def test_limits(text, wanted):
    assert limits(WINDOW, text)[0] == wanted


def test_limit_between_two_inputs_goes_to_a_person():
    values, look = limits(LIMITER, LIMITER.requirements["LIM-4"])
    assert values == {} and "speed and set_speed" in look[0]


def test_times():
    assert times("for longer than 2 s, after 2.5 s at the latest") == {"react": 2500, "after": 2000}
    assert times("for at least 1 s") == {"hold": 1000}


def test_only_the_three_unclear_requirements_go_back():
    assert [r for d in (WINDOW, LIMITER, PUMP) for r, t in d.requirements.items() if unclear(d, t)] == ["WIN-7", "LIM-6", "PMP-7"]


def test_each_gap_is_found():
    text = PUMP.requirements["PMP-2"]
    on, high = {"pump": "on", "alarm": "none"}, {"pump": "off", "alarm": "high"}
    good = [case(({"start": "on"}, 100, on), ({"pressure": 801}, 450, on), ({}, 200, high)), case(({"start": "on", "pressure": 800}, 2000, on))]
    assert gaps(PUMP, text, good) == []
    assert "pressure is exactly 800" in gaps(PUMP, text, good[:1])[0]
    late = [case(({"start": "on"}, 100, on), ({"pressure": 801}, 450, on), ({}, 1000, high)), good[1]]
    assert "slow reaction" in " ".join(gaps(PUMP, text, late))
    assert any("too early" in g for g in gaps(PUMP, text, [case(({"start": "on"}, 100, on), ({"pressure": 801}, 700, high)), good[1]]))
    assert "expect the same: motor = stop" in gaps(WINDOW, WINDOW.requirements["WIN-4"], [case(({"child_lock": "on", "button": "up"}, 100, {"motor": "stop"}))])[0]
    assert gaps(PUMP, text, []) == ["There is no test case yet."]


def test_twins():
    up = case(({"button": "up"}, 50, {"motor": "up"}))
    stop = case(({"button": "up"}, 50, {"motor": "stop"}))
    assert twins([up, up]) == ([1], []) and twins([up, stop]) == ([], [(0, 1)])
