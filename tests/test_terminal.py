"""The `edge` terminal (app/terminal/): the local model's replies, plan mode, stopping, sessions, the figure check, export and commands.
No network and no model: Ollama's replies are faked."""
import json
import stat
from types import SimpleNamespace as NS

import pytest

pytest.importorskip("prompt_toolkit")
pytest.importorskip("rich")

from app import desk
from app.terminal import core, export, local, store
from app.terminal import ui as tui


NFP = [{"when_utc": "2027-01-08T13:30:00+00:00", "event": "Jobs report (NFP)", "symbol": ""}]


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "HOME", tmp_path / "edge")
    monkeypatch.setitem(desk.DATA, "returns_risk", (lambda symbols, period="1y": ({"vol": 29.13, "corr": 0.3529}, "Yahoo", "2026-12-31", ", ".join(symbols)),
                                                    "risk", desk.DATA["returns_risk"][2]))
    monkeypatch.setattr(desk, "t_events", lambda m, days=7: ({"stale": False, "age_days": 1, "events": NFP}, "calendar", None, m))


class Reply:
    """Ollama's streamed reply."""
    status_code = 200

    def __init__(self, text="", calls=()):
        msg = {"role": "assistant", "content": text, "tool_calls": [{"function": {"name": n, "arguments": a}} for n, a in calls]}
        self.lines = [json.dumps({"message": msg, "done": False}).encode(),
                      json.dumps({"message": {"content": ""}, "done": True, "done_reason": "stop", "prompt_eval_count": 50, "eval_count": 7}).encode()]

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def iter_lines(self):
        yield from self.lines


@pytest.fixture
def ollama(monkeypatch):
    sent, replies = [], []

    def post(url, json=None, **kw):
        sent.append(json)
        return replies.pop(0)
    monkeypatch.setattr(local.requests, "post", post)
    return NS(sent=sent, replies=replies)


def run(q="How volatile is gold?", session=None, mode="auto"):
    r = core.Run(session or store.Session(), q, "edge-weekly:latest", mode)
    return r, list(r.events())


def test_a_question_uses_a_tool_cites_it_and_is_saved_privately(ollama):
    ollama.replies += [Reply(calls=[("returns_risk", {"symbols": ["GOLD"]})]), Reply("Volatility is 29.13% [e1], correlation 0.353 [e1].")]
    r, evs = run()
    assert r.answer == "Volatility is 29.13% [1], correlation 0.353 [1]."
    assert [e["type"] for e in evs][-1] == "end" and "check" not in [e["type"] for e in evs]
    assert next(e for e in evs if e["type"] == "tool")["label"] == "GOLD"
    assert ollama.sent[1]["messages"][-1]["role"] == "tool" and "29.13" in ollama.sent[1]["messages"][-1]["content"]
    assert "web_search" not in json.dumps(ollama.sent[0]["tools"])
    assert stat.S_IMODE(r.session.path.stat().st_mode) == 0o600


def test_a_resumed_session_remembers_answers_and_results(ollama):
    ollama.replies += [Reply(calls=[("returns_risk", {"symbols": ["GOLD"]})]), Reply("29.13% [e1]."), Reply("As before, 29.13% [e1].")]
    r, _ = run()
    again = store.Session.load(r.session.id)
    r2, evs = run("And now?", again)
    assert r2.answer == "As before, 29.13% [1]."
    said = json.dumps(ollama.sent[-1]["messages"])
    assert "How volatile is gold?" in said and "e1 returns_risk GOLD" in said


def test_plan_mode_cannot_fetch_data(ollama):
    ollama.replies += [Reply(calls=[("returns_risk", {"symbols": ["GOLD"]}), ("update_plan", {"steps": [{"text": "Measure gold", "state": "pending"}]})]),
                       Reply("1. Measure gold.")]
    r, evs = run(mode="plan")
    assert r.session.ev.records == [] and r.session.turns[-1]["plan_ready"]
    assert next(e for e in evs if e["type"] == "plan")["steps"][0]["text"] == "Measure gold"
    assert {t["function"]["name"] for t in ollama.sent[0]["tools"]} == set(desk.SKILLS) | {"update_plan"}


def test_agents_take_turns_and_report(ollama):
    ollama.replies += [Reply(calls=[("quant", {"brief": "gold vol"})]), Reply(calls=[("returns_risk", {"symbols": ["GOLD"]})]),
                       Reply("Vol 29.13 [e1]."), Reply("Gold is volatile [e2].")]
    r, evs = run()
    assert r.answer == "Gold is volatile [1]."
    assert [s["id"] for s in r.session.turns[-1]["sources"]] == ["e2", "e1"]


def test_an_agent_that_read_nothing_is_sent_back_and_told_the_market(ollama):
    ollama.replies += [Reply(calls=[("quant", {"brief": "vol"})]), Reply("Let me try again."), Reply(calls=[("returns_risk", {"symbols": ["nasdaq"]})]),
                       Reply("Vol 29.13 [e1]."), Reply("Volatile [e2].")]
    r, _ = run("how risky is the nasdaq")
    assert r.session.ev.records[0]["label"] == "US100" and r.session.ev.records[1]["payload"] == "Vol 29.13 [e1]."
    brief = next(m for m in ollama.sent[1]["messages"] if m["role"] == "user")["content"]
    assert '"nasdaq" is US100' in brief and "read nothing yet" in ollama.sent[2]["messages"][-1]["content"]


def test_the_news_tool_and_the_news_agent_are_not_confused(ollama, monkeypatch):
    monkeypatch.setitem(desk.DATA, "news", (lambda market=None, limit=20: ({"items": ["Fed minutes"]}, "feed", None, market), "news", desk.DATA["news"][2]))
    ollama.replies += [Reply(calls=[("news_agent", {"brief": "gold news"})]), Reply(calls=[("news", {"market": "GOLD"})]), Reply("Fed minutes [e1]."), Reply("Quiet [e2].")]
    r, _ = run()
    assert [x["tool"] for x in r.session.ev.records] == ["news", "run_agent"]
    names = [t["function"]["name"] for t in ollama.sent[0]["tools"]]
    assert len(names) == len(set(names)) and {"news", "news_agent", "quant"} <= set(names)


def test_a_call_ollama_hides_is_recovered_and_an_empty_reply_is_an_error(ollama):
    hidden = Reply()
    hidden.lines[0] = json.dumps({"message": {"content": ""}, "logprobs": [{"token": '<tool_call>\n{"name": "trade-check", '},
                                  {"token": '"arguments": {"market": "US500"}}\n</tool_call>'}]}).encode()
    ollama.replies += [hidden, Reply("No trade."), Reply("No trade.")]
    r, evs = run()
    assert r.answer == "No trade." and "trade-check" in json.dumps(evs)
    playbook = ollama.sent[1]["messages"][-1]["content"]
    assert "trade check answers" in playbook and "quant = Quant Research" in playbook and "not data" in playbook
    ollama.replies += [Reply()]
    r, evs = run()
    assert evs[-1]["type"] == "error" and "empty reply" in evs[-1]["text"] and not r.session.turns


def test_a_stopped_question_is_not_saved(ollama):
    ollama.replies += [Reply("x")]
    r = core.Run(store.Session(), "q", "edge-weekly:latest", "auto")
    r.cancel.set()
    assert [e["type"] for e in r.events()][-1] == "stopped" and not r.session.turns and not r.session.path.exists()


def test_ollama_down_is_said_plainly(monkeypatch):
    def post(*a, **k):
        raise local.requests.ConnectionError("no")
    monkeypatch.setattr(local.requests, "post", post)
    r, evs = run()
    assert evs[-1]["type"] == "error" and "Open the Ollama app" in evs[-1]["text"]


def test_invented_figures_are_flagged_even_when_an_agent_wrote_them():
    ev = desk.Evidence()
    ev.add("returns_risk", "GOLD", {"vol": 29.1349, "win_rate": 0.424, "px": 6311.32}, "Yahoo", None, "main")
    ev.add("run_agent", "quant", "The win rate is 71%.", "Quant", None, "main")
    ok = "On 7 Dec at 14:30, volatility 29.13%, 29%, win rate 42.4%, price 6,311.32, over 5 sessions [1, 2]."
    assert core.figure_check(ok, ev, "") == []
    assert core.figure_check("It wins 71% of the time and pays 3.5R.", ev, "") == ["71", "3.5"]
    assert core.figure_check("Risking 250 euros", ev, "I have 250") == []


def test_long_conversations_shorten_old_results_then_refuse():
    msgs = [{"role": "system", "content": "s"}] + [{"role": "tool", "content": "x" * 6000} for _ in range(6)]
    out = local.fit(msgs, 0, 8000)
    assert "shortened to fit" in out[1]["content"] and out[-1]["content"] == "x" * 6000 and len(msgs[1]["content"]) == 6000
    with pytest.raises(desk.BackendError):
        local.fit([{"role": "user", "content": "x" * 60000}], 0, 8000)


def test_an_answer_without_data_goes_back_once_then_is_marked(ollama):
    ollama.replies += [Reply("The card says WAIT and risk analysis agrees."), Reply(calls=[("returns_risk", {"symbols": ["GOLD"]})]), Reply("29.13% [e1].")]
    r, evs = run()
    assert r.answer == "29.13% [1]." and "no agent has" in ollama.sent[1]["messages"][-1]["content"] and "uncited" not in [e["type"] for e in evs]
    ollama.replies += [Reply("The card says WAIT."), Reply("Still WAIT.")]
    r, evs = run()
    assert "uncited" in [e["type"] for e in evs] and r.session.turns[-1]["uncited"] and core.UNCITED in export.answer_md(r.session.turns[-1])


def test_sessions_list_and_delete(ollama):
    ollama.replies += [Reply("ok"), Reply("ok")]
    r, _ = run("First question")
    assert store.sessions()[0]["title"] == "First question"
    assert not store.delete("../config") and store.delete(r.session.id) and store.sessions() == []


def test_your_own_agents_and_skills_join_the_desk(monkeypatch):
    monkeypatch.setattr(desk, "AGENTS", dict(desk.AGENTS))
    monkeypatch.setattr(desk, "SKILLS", dict(desk.SKILLS))
    (store.HOME / "agents").mkdir(parents=True)
    (store.HOME / "skills" / "gold-check").mkdir(parents=True)
    (store.HOME / "agents" / "charts.md").write_text("---\nname: charts\ndescription: Reads charts\ntools: [returns_risk]\n---\nRead the chart.")
    (store.HOME / "agents" / "bad.md").write_text("---\nname: bad\ndescription: x\ntools: [place_order]\n---\nNo.")
    (store.HOME / "skills" / "gold-check" / "SKILL.md").write_text("---\nname: gold-check\ndescription: Check gold\n---\nMethod.")
    notes = store.load_own()
    assert desk.AGENTS["charts"]["from"] == "yours" and "gold-check" in desk.SKILLS and "bad" not in desk.AGENTS
    assert len(notes) == 1 and "place_order" in notes[0]
    run_agent = next(t for t in desk.MAIN_TOOLS if t["name"] == "run_agent")
    assert "charts" in run_agent["input_schema"]["properties"]["agent"]["enum"]
    monkeypatch.undo()
    store.load_own()


TURN = {"q": "Gold?", "raw": "", "text": "## View\n\n**No trade** [1].\n\n- one\n- two\n\n| A | B |\n|---|---|\n| 1 | 2 |", "unsourced": ["9.9"],
        "sources": [{"n": 1, "id": "e1", "text": "returns_risk GOLD (Yahoo)"}], "model": "m", "mode": "auto", "at": 1798840000, "seconds": 3, "plan_ready": False}


def test_export_never_overwrites_and_keeps_the_warning(tmp_path):
    s = store.Session()
    s.turns.append(TURN)
    a, b = export.save(s, "md", str(tmp_path / "x")), export.save(s, "md", str(tmp_path / "x"))
    assert (a.name, b.name) == ("x.md", "x-2.md") and "[1] returns_risk GOLD" in a.read_text() and "not found in the sources: 9.9" in a.read_text()
    pytest.importorskip("fpdf")
    if export.FONTS.exists():
        assert export.save(s, "pdf", str(tmp_path / "x.pdf")).read_bytes()[:4] == b"%PDF"


def test_event_risk_is_added_by_code_and_follows_the_conversation(ollama, monkeypatch):
    ask = [Reply(calls=[("returns_risk", {"symbols": ["GOLD"]})]), Reply("No trade: volatility 29.13% [e1].")]
    ollama.replies += ask
    r, evs = run("Should I trade gold?")
    text = next(e["text"] for e in evs if e["type"] == "events")
    assert "GOLD" in text and "Fri 8 Jan 13:30 Jobs report (NFP)" in text and text in export.answer_md(r.session.turns[-1])
    ollama.replies += [Reply("The stop stays [e1].")]
    assert "GOLD" in next(e["text"] for e in run("what about the stop?", r.session)[1] if e["type"] == "events")
    monkeypatch.setattr(desk, "t_events", lambda m, days=7: ({"stale": True, "age_days": 9.5, "events": []}, "calendar", None, m))
    assert "9.5 days old" in core.event_risk(["GOLD"]) and "nothing listed" not in core.event_risk(["GOLD"])
    monkeypatch.setattr(desk, "t_events", lambda m, days=7: 1 / 0)
    assert "could not be read" in core.event_risk(["GOLD"])


def test_commands_modes_and_login(monkeypatch, capsys):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(local, "models", lambda: ["edge-weekly:latest"])
    a = tui.App(store.Session(), "edge-weekly:latest")
    for c, _ in tui.COMMANDS:
        assert c == "exit" or hasattr(a, "c_" + c)
    assert a.handle("/exit") == "exit"
    a.handle("/nope")
    a.handle("/status")
    out = capsys.readouterr().out
    assert "not a command" in out and "research and paper trading only" in out
    a.handle("/login")
    a.handle("not-a-key")
    assert "anthropic_key" not in store.config()
    a.handle("/login")
    a.handle("sk-ant-test-123")
    assert "sk-ant-test" not in capsys.readouterr().out and stat.S_IMODE((store.HOME / "config.json").stat().st_mode) == 0o600
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    sent = []
    monkeypatch.setattr(a, "submit", sent.append)
    a.mode, a.plan_ready = "plan", True
    a.handle("")
    assert sent == [core.RUN_PLAN] and a.mode == "auto"


def test_no_order_tools():
    names = {t["name"] for t in desk.MAIN_TOOLS} | set(desk.DATA)
    assert not [n for n in names if any(w in n for w in ("order", "buy", "sell", "execute", "broker"))]
