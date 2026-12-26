import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from assistant.checks import gaps
from assistant.device import by_hand, form_errors, load, play
from assistant.limits import unclear
from devices.software import DEVICES

ALL = [(name, r, c) for name in DEVICES for r, c in by_hand(name)]
BUGS = [(name, bug) for name, software in DEVICES.items() for bug in software.BUGS]


@pytest.mark.parametrize("name, requirement, case", ALL, ids=[f"{r} {c['title']}" for _, r, c in ALL])
def test_cases_by_hand_pass(name, requirement, case):
    device = load(name)
    assert form_errors(device, case) == []
    assert play(device, case) is None


@pytest.mark.parametrize("name, bug", BUGS)
def test_cases_by_hand_find_every_bug(name, bug):
    device = load(name)
    assert any(play(device, c, bug) for _, c in by_hand(name))


@pytest.mark.parametrize("name", DEVICES)
def test_cases_by_hand_have_no_gap(name):
    device, cases = load(name), by_hand(name)
    for requirement, text in device.requirements.items():
        if not unclear(device, text):
            assert gaps(device, text, [c for r, c in cases if r == requirement]) == [], requirement


STEP = {"set": {"button": "up"}, "wait_ms": 50, "expect": {"motor": "up"}}


@pytest.mark.parametrize("case, word", [
    ("text", "title and steps"), ({"title": "", "steps": [STEP]}, "title"), ({"title": "x", "steps": []}, "1 to 8"), ({"title": "x", "steps": [{"set": {}}]}, "needs set"), ({"title": "x", "steps": [STEP], "approved": True}, "nothing else"),
    ({"title": "x", "steps": [{**STEP, "set": {"key": "out"}}]}, "not an input"), ({"title": "x", "steps": [{**STEP, "expect": {"button": "up"}}]}, "not an output"), ({"title": "x", "steps": [{**STEP, "set": {"force": 301}}]}, "0 to 300"),
    ({"title": "x", "steps": [{**STEP, "set": {"force": True}}]}, "whole number"), ({"title": "x", "steps": [{**STEP, "expect": {"motor": "left"}}]}, "up, down, stop"), ({"title": "x", "steps": [{**STEP, "wait_ms": 55}]}, "steps of 10"),
    ({"title": "x", "steps": [{**STEP, "wait_ms": 10**9}]}, "wait_ms"), ({"title": "x", "steps": [{**STEP, "expect": {}}]}, "checks nothing")])
def test_wrong_form_is_explained(case, word):
    assert any(word in e for e in form_errors(load("window"), case))


JSON = st.recursive(st.none() | st.booleans() | st.integers() | st.floats(allow_nan=False) | st.text(max_size=5), lambda x: st.lists(x, max_size=3) | st.dictionaries(st.sampled_from(["title", "steps", "set", "wait_ms", "expect", "motor", "force"]), x, max_size=5), max_leaves=12)


@settings(max_examples=300, deadline=None, derandomize=True)
@given(JSON)
def test_no_answer_of_a_model_stops_the_program(answer):
    device = load("window")
    if not form_errors(device, answer):
        play(device, answer)
