import io
import json

import pytest

from app import deskfree as D
from quantscreen.journal import Journal


@pytest.fixture
def j(tmp_path):
    return Journal(tmp_path / "j.db")


class Proc:
    def __init__(self, events):
        self.stdout = io.StringIO("".join(json.dumps(e) + "\n" for e in events))
        self.signals = []

    def wait(self, timeout=None):
        return 0

    def send_signal(self, s):
        self.signals.append(s)


EVENTS = [{"type": "status", "text": "Planning the research..."}, {"type": "status", "agent": "risk", "text": "Risk Analysis: events"}, {"type": "status", "agent": "risk", "text": "x", "done": True},
          {"type": "text", "text": "No trade [1]."}, {"type": "sources", "sources": [{"n": 1, "text": "card"}]}, {"type": "check", "numbers": ["77"]}, {"type": "events", "text": "Event risk: NFP"},
          {"type": "end", "session": "abcd1234", "seconds": 61.2, "agents": 1, "data_calls": 3}]


def test_a_question_goes_out_and_the_answer_comes_back(j):
    d = D.ask("should I trade gold?", journal=j)
    assert d["status"] == "queued" and not d["online"]
    D.beat(j)
    q, pushes = D.claim(j), []
    assert q["question"] == "should I trade gold?" and D.claim(j) is None
    D.answer(q, j, popen=lambda *a, **k: Proc(EVENTS), push=lambda q, b, ok: pushes.append(ok))
    v = D.view(d["id"], j)
    assert v["status"] == "done" and v["online"] and v["text"] == "No trade [1]." and v["session"] == "abcd1234" and v["not_found"] == ["77"] and v["events"] == "Event risk: NFP"
    assert v["agents"]["risk"] == {"last": "events", "done": True} and v["seconds"] == 61 and pushes == [True]


def test_a_dropped_connection_does_not_lose_the_answer(j, monkeypatch):
    d = D.ask("gold?", journal=j)
    q, real, calls, pushes = D.claim(j), D.save, [], []

    def flaky(*a, **k):
        calls.append(1)
        if len(calls) in (2, 3, 4):
            raise OSError("no network")
        return real(*a, **k)
    monkeypatch.setattr(D, "save", flaky)
    monkeypatch.setattr(D.time, "sleep", lambda s: None)
    D.answer(q, j, popen=lambda *a, **k: Proc(EVENTS), tick=0, push=lambda q, b, ok: pushes.append(ok))
    assert D.view(d["id"], j)["status"] == "done" and pushes == [True]


def test_stopping_ends_the_run_and_sends_nothing(j):
    d = D.ask("gold?", journal=j)
    q = D.claim(j)
    assert D.stop(d["id"], j)["status"] == "cancelled"
    p = Proc(EVENTS)
    D.answer(q, j, popen=lambda *a, **k: p, tick=0, push=lambda *a: pytest.fail("pushed"))
    assert p.signals and D.view(d["id"], j)["status"] == "cancelled"


def test_no_answer_is_an_error_not_silence(j):
    d = D.ask("gold?", journal=j)
    D.answer(D.claim(j), j, popen=lambda *a, **k: Proc([]), push=lambda *a: None)
    assert D.view(d["id"], j)["status"] == "error" and "Ollama" in D.view(d["id"], j)["error"]


def test_limits_expiry_and_a_restart(j):
    with pytest.raises(D.Refused):
        D.ask(" ", journal=j)
    with pytest.raises(D.Refused):
        D.ask("x" * 2001, journal=j)
    old = D.ask("old", journal=j, now=1_000_000)
    assert D.view(old["id"], j)["status"] == "expired" and D.claim(j) is None
    ids = [D.ask(f"q{i}", journal=j)["id"] for i in range(D.MAX_WAITING)]
    with pytest.raises(D.Refused):
        D.ask("one more", journal=j)
    q = D.claim(j)
    D.tidy(j)
    assert D.view(q["id"], j)["status"] == "queued"
    D.claim(j)
    D.tidy(j)
    assert D.view(q["id"], j)["status"] == "error" and len(set(ids)) == D.MAX_WAITING


def test_the_market_on_screen_is_added_only_when_none_is_named(j):
    assert "on my screen is US100" in D.ask("should I take it?", market="US100", journal=j)["question"]
    assert "screen" not in D.ask("should I buy gold?", market="US100", journal=j)["question"]
    assert "screen" not in D.ask("should I take it?", market="x; rm -rf", journal=j)["question"]


def test_the_question_is_one_argument_and_the_model_is_free():
    c = D.command({"question": "--model evil; rm -rf /", "session": None})
    assert c[-1] == "--print=--model evil; rm -rf /" and "--free" in c and "--resume" not in c


def test_only_the_owner_can_use_it(monkeypatch):
    from fastapi.testclient import TestClient
    from app import server
    monkeypatch.setenv("PUSH_SECRET", "right-code")
    c = TestClient(server.app)
    for call in (lambda h: c.post("/api/desk/free", json={"question": "x"}, headers=h), lambda h: c.get(f"/api/desk/free/{'a' * 32}", headers=h),
                 lambda h: c.post(f"/api/desk/free/{'a' * 32}/stop", headers=h)):
        assert call({}).status_code == 403 and call({"X-Push-Secret": "wrong"}).status_code == 403
