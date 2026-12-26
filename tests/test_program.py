import csv
import json
import xml.etree.ElementTree as ET

import pytest

import assistant.__main__ as program
from assistant import evaluate
from assistant.model import Model


@pytest.fixture(autouse=True)
def work(tmp_path, monkeypatch):
    monkeypatch.setattr(program, "WORK", tmp_path)
    return tmp_path


def answers(*given):
    given = list(given)
    return lambda question: given.pop(0) if given else "y"


def approve(work, ask):
    device = program.load("window")
    program.main(["write", "window"])
    args = type("Args", (), {"person": "Person", "again": None})
    return program.review(device, args, program.files("window"), ask)


def test_nothing_runs_without_an_approval(work, capsys):
    program.main(["write", "window"])
    assert program.main(["run", "window"]) == 1 and program.main(["export", "window"]) == 1
    assert "No test case is approved" in capsys.readouterr().out


def test_whole_way(work, capsys):
    # the person says no to the case with the warning, WIN-6-2
    drafts = [d for r in json.loads((program.main(["write", "window"]), (work / "window.json").read_text())[1])["results"] for d in r["drafts"]]
    given = [x for d in drafts for x in (["n", "The window can still go down"] if d["doubts"] else ["y"])]
    assert approve(work, answers(*given)) == 0
    assert program.main(["run", "window"]) == 0
    assert program.main(["run", "window", "--bug", "slow_turn"]) == 1
    assert ET.parse(work / "window-junit.xml").getroot().get("failures") == "1"
    assert program.main(["export", "window"]) == 0
    rows = list(csv.DictReader((work / "window.csv").open(encoding="utf-8-sig")))
    assert {r["Approved by"] for r in rows} == {"Person"} and "WIN-6-2" not in {r["Test case"] for r in rows}
    assert "@WIN-2" in (work / "window.feature").read_text(encoding="utf-8")
    page = (work / "window.html").read_text(encoding="utf-8")
    assert "refused" in page and "Question for the author" in page


def test_stopped_review_keeps_the_decisions(work):
    approve(work, answers("y", "q"))
    assert len(program.approval.approved(program.load("window"), work / "window-approved.yaml")) == 1


def test_decision_can_be_changed(work):
    approve(work, answers())
    given = answers("n", "The window can still go down")
    file = work / "window-approved.yaml"
    before = len(program.approval.approved(program.load("window"), file))
    program.review(program.load("window"), type("Args", (), {"person": "Person", "again": "WIN-6-2"}), program.files("window"), given)
    assert len(program.approval.approved(program.load("window"), file)) == before - 1
    assert program.main(["review", "window", "--person", "Person", "--again", "WIN-9-9"]) == 2


def test_page_shows_text_of_the_model_as_text(work):
    device = program.load("window")
    draft = {"id": "WIN-1-1", "requirement": "WIN-1", "round": 0, "doubts": [], "case": {"title": "<script>x</script>", "steps": [{"set": {}, "wait_ms": 10, "expect": {"motor": "stop"}}]}}
    result = {"requirement": "WIN-1", "text": "x", "questions": [], "gaps": [], "look_at": [], "thrown_away": [], "drafts": [draft]}
    assert "<script>" not in program.report.html(device, [result], "m", {})


def test_measurement_with_prepared_answers():
    result = evaluate.evaluate(Model("demo"), ["window"], lambda t: None)
    rows = result["rows"]
    assert rows["by hand"]["bugs"] == rows["by hand"]["all_bugs"] == 11
    assert rows["AI, first answer"]["bugs"] < rows["AI with checks"]["bugs"] and rows["AI with checks"]["wrong"] == 1
    assert result["second_look"] == {"wrong": 1, "wrong_seen": 1, "right": 11, "right_warned": 0}
    assert "not a real model" in evaluate.table(result)


SAVED = [f for f in sorted((program.ROOT / "results").glob("*.json")) if f.stem != "demo"]


@pytest.mark.parametrize("file", SAVED, ids=[f.stem for f in SAVED])
def test_saved_measurement_can_be_repeated_without_a_model(file):
    saved = json.loads(file.read_text(encoding="utf-8"))

    def no_model(*question):
        pytest.fail("an answer is missing")
    assert evaluate.evaluate(Model(saved["model"], ask=no_model), saved["devices"], lambda t: None) == saved


def test_unknown_bug_and_missing_answers(work):
    approve(work, answers())
    assert program.main(["run", "window", "--bug", "nothing"]) == 2
    assert program.main(["write", "pump"]) == 1
