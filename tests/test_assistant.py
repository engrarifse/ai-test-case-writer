import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from assistant import approval
from assistant import model as model_part
from assistant.device import load
from assistant.model import Model, ModelError, ModelStopped
from assistant.writer import write

WINDOW = load("window")
TEXT = WINDOW.requirements["WIN-2"]


def case(title, *steps):
    return {"title": title, "steps": [{"set": s, "wait_ms": w, "expect": e} for s, w, e in steps]}


UP = ({"button": "up"}, 100, {"motor": "up"})
OVER, AT = case("101 N", UP, ({"force": 101}, 100, {"motor": "down"})), case("100 N", UP, ({"force": 100}, 300, {"motor": "up"}))


class Fake:
    """Gives prepared answers and remembers the questions."""

    def __init__(self, *cases, second=None):
        self.cases, self.second, self.questions = list(cases), second, []

    def __call__(self, label, messages, schema):
        self.questions.append((label, messages[-1]["content"], schema))
        if label.endswith("/second"):
            return self.second or {k: {s: "up" if k == "step_1" else "down" for s in v["properties"]} for k, v in schema["properties"].items() if k != "reason"}
        return self.cases.pop(0) if self.cases else {"cases": []}


def test_gaps_go_back_to_the_model():
    model = Fake({"cases": [OVER]}, {"cases": [AT]})
    result = write(WINDOW, "WIN-2", TEXT, model)
    assert [(d.case["title"], d.round) for d in result.drafts] == [("101 N", 0), ("100 N", 1)] and result.gaps == []
    assert "force is exactly 100" in model.questions[1][1]


def test_model_that_does_not_learn_stops_after_three_rounds():
    model = Fake({"cases": [OVER]}, {"cases": [OVER]}, {"cases": [OVER]}, {"cases": [AT]})
    result = write(WINDOW, "WIN-2", TEXT, model)
    assert len(result.drafts) == 1 and result.gaps and [t["why"] for t in result.thrown_away] == [["the same case is already there"]] * 2


def test_model_hears_why_a_case_was_thrown_away():
    model = Fake({"cases": [case("nothing expected", ({"button": "up"}, 100, {}))]}, {"cases": [OVER, AT]})
    write(WINDOW, "WIN-2", TEXT, model)
    assert "the case checks nothing" in model.questions[1][1]


def test_inputs_that_do_not_change_are_left_out():
    long = case("101 N", ({"ignition": "on", "button": "up", "force": 0}, 100, {"motor": "up"}), ({"ignition": "on", "button": "up", "force": 101}, 100, {"motor": "down"}))
    result = write(WINDOW, "WIN-2", TEXT, Fake({"cases": [long, OVER]}))
    assert [d.case for d in result.drafts] == [OVER] and result.thrown_away[0]["why"] == ["the same case is already there"]


@pytest.mark.parametrize("answer", [None, [], "text", {"cases": "text"}, {"cases": [None]}, {"cases": [case("x", ({"key": "out"}, 50, {"motor": "stop"}))]}])
def test_bad_answers_are_thrown_away(answer):
    result = write(WINDOW, "WIN-2", TEXT, Fake(answer))
    assert result.drafts == [] and result.thrown_away and result.gaps == ["There is no test case yet."]


def test_unclear_requirement_never_reaches_the_model():
    model = Fake()
    result = write(WINDOW, "WIN-7", WINDOW.requirements["WIN-7"], model)
    assert model.questions == [] and "quickly" in result.questions[0]


def test_second_look_does_not_show_the_expected_values_and_warns():
    model = Fake({"cases": [OVER, AT]}, second={"step_1": {"motor": "up"}, "step_2": {"motor": "down"}})
    result = write(WINDOW, "WIN-2", TEXT, model)
    assert [len(d.doubts) for d in result.drafts] == [0, 1]
    assert all("expect" not in q for label, q, _ in model.questions if label.endswith("second"))


def test_cases_against_each_other_are_marked():
    other = case("100 N turns back", UP, ({"force": 100}, 300, {"motor": "down"}))
    result = write(WINDOW, "WIN-2", TEXT, Fake({"cases": [OVER, AT, other]}))
    assert "WIN-2-3" in result.drafts[1].doubts[0] and "WIN-2-2" in result.drafts[2].doubts[0]


def test_approval_ends_when_the_requirement_or_the_case_changes(tmp_path):
    file, draft = tmp_path / "a.yaml", {"id": "WIN-2-1", "requirement": "WIN-2", "case": OVER}
    approval.decide(file, draft, TEXT, True, "Person")
    assert len(approval.approved(WINDOW, file)) == 1
    changed = type(WINDOW)(**{**WINDOW.__dict__, "requirements": {**WINDOW.requirements, "WIN-2": TEXT.replace("100 N", "80 N")}})
    assert approval.approved(changed, file) == []
    file.write_text(file.read_text().replace("force: 101", "force: 200"))
    assert approval.approved(WINDOW, file) == []


def test_refused_case_does_not_count_and_a_person_is_needed(tmp_path):
    file, draft = tmp_path / "a.yaml", {"id": "WIN-2-1", "requirement": "WIN-2", "case": OVER}
    with pytest.raises(ValueError):
        approval.decide(file, draft, TEXT, True, " ")
    approval.decide(file, draft, TEXT, False, "Person", "wrong")
    assert approval.approved(WINDOW, file) == []


@pytest.fixture
def server():
    seen = []

    class Ollama(BaseHTTPRequestHandler):
        """A small copy of the two functions that are used. It is not the real program."""

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append((self.path, body, self.headers.get("Authorization")))
            message = {"message": {"role": "assistant", "content": '{"cases": []}'}}
            data = json.dumps({"error": "model not found"} if body["model"] == "missing" else message if self.path == "/api/chat" else {"choices": [message]}).encode()
            self.send_response(404 if body["model"] == "missing" else 200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    http = HTTPServer(("127.0.0.1", 0), Ollama)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{http.server_port}", seen
    http.shutdown()
    http.server_close()


def test_ollama_is_asked_once_and_the_answer_is_saved(server, tmp_path, monkeypatch):
    monkeypatch.setenv("OLLAMA_HOST_URL", server[0])
    question = ("a", [{"role": "user", "content": "x"}], {"type": "object"})
    assert Model("small:1b", folder=tmp_path)(*question) == {"cases": []} == Model("small:1b", folder=tmp_path)(*question)
    assert len(server[1]) == 1 and server[1][0][0] == "/api/chat" and server[1][0][1]["format"] == {"type": "object"}


def test_other_service_gets_the_key_and_the_key_is_not_saved(server, tmp_path, monkeypatch):
    monkeypatch.setenv("MODEL_KEY", "secret")
    Model("big", server[0], tmp_path)("a", [], {})
    assert server[1][0][0] == "/chat/completions" and server[1][0][2] == "Bearer secret"
    assert "secret" not in (tmp_path / "big.json").read_text()


def test_crashed_model_gets_another_try(tmp_path, monkeypatch):
    monkeypatch.setattr(model_part, "PAUSE", 0)
    tries = []

    def ask(*question):
        tries.append(1)
        if len(tries) < 3:
            raise ModelStopped("crashed")
        return "{}"
    assert Model("small", folder=tmp_path, ask=ask)("a", [], {}) == {} and len(tries) == 3


def test_errors_are_clear(server, tmp_path, monkeypatch):
    monkeypatch.setattr(model_part, "PAUSE", 0)
    monkeypatch.setenv("OLLAMA_HOST_URL", server[0])
    with pytest.raises(ModelError, match="model not found"):
        Model("missing", folder=tmp_path)("a", [], {})
    monkeypatch.setenv("OLLAMA_HOST_URL", "http://127.0.0.1:9")
    with pytest.raises(ModelError, match="Is Ollama running"):
        Model("small", folder=tmp_path)("a", [], {})
    with pytest.raises(ModelError, match="https"):
        Model("big", "http://example.com", tmp_path)("a", [], {})
