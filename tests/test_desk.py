"""Research desk (app/desk.py): specs load, citations are numbered from recorded results, and a question runs the lead agent,
specialist agents in parallel and the shared limits, with a fake Claude (no network)."""
from types import SimpleNamespace as NS

import pytest

from app import desk


def test_specs_load_and_every_agent_tool_exists():
    assert {"quant", "macro", "risk", "strategy", "news"} <= set(desk.AGENTS)
    assert {"trade-check", "market-brief", "strategy-review", "risk-assessment"} <= set(desk.SKILLS)
    for a in desk.AGENTS.values():
        assert a["label"] and a["description"] and a["body"]
        for t in a["tools"]:
            assert t in ("web_search", "your_record", "calc") or t in desk.DATA, (a["name"], t)
    assert {"thesis-review", "scenario-analysis"} <= set(desk.SKILLS)


def test_parse_spec_front_matter():
    meta, body = desk.parse_spec("---\nname: x\ntools: [a, b]\nsteps: 4\n---\nHello.")
    assert meta == {"name": "x", "tools": ["a", "b"], "steps": 4} and body == "Hello."


def test_citations_are_numbered_by_first_appearance():
    ev = desk.Evidence()
    for i in range(4):
        ev.add("news", f"r{i}", {"i": i}, "src", "2026-12-05", "t")
    text, src = desk.number_citations("A [e3]. B [e1, e3]. C [e2-e4]. D [e99].", ev)
    assert text == "A [1]. B [1, 2]. C [1, 3, 4]. D."
    assert [s["id"] for s in src] == ["e3", "e1", "e2", "e4"]


def test_an_agent_report_lists_its_own_sources():
    ev = desk.Evidence()
    ev.add("returns_risk", "US100", {}, "Yahoo", "2026-12-04", "quant-1")
    rep = ev.add("run_agent", "quant", "Vol is high [e1].", "Quant Research", "now", "quant-1")
    rep["cites"] = ["e1"]
    text, src = desk.number_citations("Risky [e2].", ev)
    assert text == "Risky [1]." and [s["id"] for s in src] == ["e2", "e1"] and src[0]["text"] == "Quant Research report"


def _resp(*blocks, stop="end_turn"):
    return NS(content=list(blocks), stop_reason=stop, model="claude-sonnet-5-5",
              usage=NS(input_tokens=1000, output_tokens=100, cache_creation_input_tokens=0, cache_read_input_tokens=0))


def _txt(t):
    return NS(type="text", text=t)


def _use(i, name, inp):
    return NS(type="tool_use", id=i, name=name, input=inp)


class FakeClient:
    def __init__(self):
        self.calls = []
        self.beta = NS(messages=NS(create=self.create))

    def create(self, **kw):
        sysmsg = kw["system"][0]["text"]
        msgs = kw["messages"]
        self.calls.append(kw)
        last = msgs[-1]["content"]
        answered = isinstance(last, list) and last and isinstance(last[0], dict) and last[0].get("type") == "tool_result"
        if sysmsg.startswith("You are the lead analyst"):
            if not answered:
                return _resp(_use("m1", "run_agent", {"agent": "quant", "brief": "measure US100"}),
                             _use("m2", "run_agent", {"agent": "strategy", "brief": "records"}), stop="tool_use")
            ids = [r["content"].split("]")[0][1:] for r in last if isinstance(r, dict)]
            return _resp(_txt(f"No trade: nothing is proven [{ids[1]}], and US100 is volatile [{ids[0]}]."))
        if not answered:
            tool = "returns_risk" if "Quant Research" in sysmsg else "strategy_records"
            return _resp(_use("a1", tool, {"symbols": ["US100"]} if tool == "returns_risk" else {}), stop="tool_use")
        rid = last[0]["content"].split("]")[0][1:]
        return _resp(_txt(f"Finding [{rid}]."))


@pytest.fixture
def fake(monkeypatch):
    fc = FakeClient()
    monkeypatch.setattr(desk, "client", lambda key=None: fc)
    monkeypatch.setattr("app.ai.ai_available", lambda: True)
    data = dict(desk.DATA)
    data["returns_risk"] = (lambda symbols, period="1y": ({"vol": 23.5}, "Yahoo daily bars, computed", "2026-12-04", "US100, 1y"),) + data["returns_risk"][1:]
    data["strategy_records"] = (lambda: ({"proven": 0}, "Edge Analyst results files", "2026-12-05", "all strategies"),) + data["strategy_records"][1:]
    monkeypatch.setattr(desk, "DATA", data)
    desk.SESSIONS.clear()
    return fc


def test_a_question_runs_agents_and_answers_with_numbered_sources(fake):
    evs = list(desk.ask(None, "Should I trade US100?", "sk-ant-test"))
    kinds = [e["type"] for e in evs]
    assert kinds[0] == "session" and "text" in kinds and "sources" in kinds and kinds[-1] == "cost"
    text = next(e["text"] for e in evs if e["type"] == "text")
    assert "[e" not in text and "[1]" in text and "[" in text
    src = next(e["sources"] for e in evs if e["type"] == "sources")
    labels = [s["text"] for s in src]
    assert "Strategy Evidence report" in labels and "Quant Research report" in labels
    assert any("returns_risk" in s for s in labels) and any("strategy_records" in s for s in labels)
    cost = evs[-1]
    assert cost["agents"] == 2 and cost["data_calls"] == 2 and cost["usd"] > 0
    agent_calls = [c for c in fake.calls if not c["system"][0]["text"].startswith("You are the lead analyst")]
    assert all(c["model"] == desk.AGENT_MODEL for c in agent_calls)
    assert any(e.get("agent") == "quant" and e.get("done") for e in evs if e["type"] == "status")


def test_the_session_keeps_its_evidence_for_follow_ups(fake):
    sid = next(e for e in list(desk.ask(None, "q1", "sk-ant-test")) if e["type"] == "session")["session_id"]
    list(desk.ask(sid, "q1", "sk-ant-test"))
    assert len(desk.SESSIONS[sid]["ev"].records) == 8  # two questions x (2 data results + 2 reports)


def test_the_data_call_limit_is_shared(fake, monkeypatch):
    monkeypatch.setattr(desk, "MAX_DATA_CALLS", 1)
    evs = list(desk.ask(None, "q", "sk-ant-test"))
    assert evs[-1]["data_calls"] == 1


def test_no_key_no_calls(monkeypatch):
    monkeypatch.setattr("app.ai.ai_available", lambda: False)
    evs = list(desk.ask(None, "q", None))
    assert evs[0]["type"] == "error"


class RecordingClient(FakeClient):
    def create(self, **kw):
        msgs = kw["messages"]
        last = msgs[-1]["content"]
        if kw["system"][0]["text"].startswith("You are the lead analyst"):
            self.calls.append(kw)
            if isinstance(last, str):
                return _resp(_use("r1", "record_view", {"market": "US100", "lean": "neutral", "horizon": "5 sessions", "thesis": "nothing proven"}),
                             stop="tool_use")
            self.result = last[0]["content"]
            return _resp(_txt("No trade."))
        return super().create(**kw)


@pytest.mark.parametrize("owner", [True, False])
def test_views_are_recorded_only_for_the_owner(fake, monkeypatch, owner):
    rc = RecordingClient()
    monkeypatch.setattr(desk, "client", lambda key=None: rc)
    saved = []
    monkeypatch.setattr("quantscreen.deskmemory.record", lambda *a, **k: saved.append(a) or {"market": "US100", "lean": "neutral", "id": "x"})
    list(desk.ask(None, "US100?", "sk-ant-test", can_record=owner))
    assert bool(saved) == owner
    assert ("Recorded" in rc.result) == owner and (("never logged" in rc.result) == (not owner))


def test_calc_records_a_cited_figure_from_a_result():
    t = desk.Turn(desk.Evidence(), None)
    t.ev.add("decision_card", "US100", {"decision": {"entry": 100.0, "stop": 98.0, "tp1": 104.0}}, "engine", "now", "x")
    out, err = desk.run_data_tool(t, "calc", {"expression": "(t1 - entry) / (entry - stop)",
                                               "values": {"t1": "e1:decision.tp1", "entry": "e1:decision.entry", "stop": "e1:decision.stop"}}, "x")
    assert not err and '"value": 2.0' in out and "computed from e1" in out and t.calls == 0  # outside the data-call limit
    assert desk.run_data_tool(t, "calc", {"expression": "__import__('os')", "values": {}}, "x")[1]


def test_your_record_only_for_the_owner(monkeypatch):
    monkeypatch.setattr("quantscreen.setuplist.your_record", lambda: {"x|all": {"trades": 2, "won": 1, "total_r": 0.5, "markets": {"OIL"}, "avg_r": 0.25},
                                                                   "_tag:chased": {"trades": 3, "won": 0, "total_r": -1.5, "markets": {"OIL"}, "avg_r": -0.5}})
    out, err = desk.run_data_tool(desk.Turn(desk.Evidence(), None, can_record=True), "your_record", {}, "x")
    assert not err and "chased" in out and "OIL" in out
    out, _ = desk.run_data_tool(desk.Turn(desk.Evidence(), None, can_record=False), "your_record", {}, "x")
    assert "Not available" in out and "chased" not in out


def test_everyday_market_names_reach_the_tools_as_our_codes(monkeypatch):
    seen = {}
    monkeypatch.setitem(desk.DATA, "setups_now", (lambda market=None: (seen.update(m=market) or {}, "s", None, market), "", {}))
    for said, code in (("NASDAQ", "US100"), ("nasdaq 100", "US100"), ("S&P 500", "US500"), ("gold", "GOLD"), ("XAUUSD", "GOLD"), ("NVDA", "NVDA"), ("QQQ", "QQQ")):
        desk.run_data_tool(desk.Turn(desk.Evidence(), None), "setups_now", {"market": said}, "main")
        assert seen["m"] == code, said
    assert desk.our_codes("returns_risk", {"symbols": ["nasdaq", "TSLA"], "period": "1y"}) == {"symbols": ["US100", "TSLA"], "period": "1y"}
    assert desk.our_codes("stock_analysis", {"ticker": "ES"}) == {"ticker": "ES"}


def test_markets_named_in_a_question():
    assert desk.markets_in("should i trade the nasdaq on monday") == {"nasdaq": "US100"}
    assert set(desk.markets_in("Is gold riskier than the S&P 500 or the dow?").values()) == {"GOLD", "US500", "US30"}
    assert desk.markets_in("is it es or no, and what of my etf?") == {}


def test_another_markets_card_is_refused_when_the_question_names_one(monkeypatch):
    monkeypatch.setitem(desk.DATA, "decision_card", (lambda symbol: ({"stop": 1}, "s", None, symbol), "", {}))
    t = desk.Turn(desk.Evidence(), None)
    t.markets = desk.markets_in("should i trade the nasdaq")
    out, err = desk.run_data_tool(t, "decision_card", {"symbol": "US30"}, "risk")
    assert err and "US100" in out and not t.ev.records
    assert not desk.run_data_tool(t, "decision_card", {"symbol": "nasdaq"}, "risk")[1] and t.ev.records[0]["label"] == "US100"
    t.markets = {}
    assert not desk.run_data_tool(t, "decision_card", {"symbol": "US30"}, "risk")[1]


def test_news_dates_are_readable(monkeypatch):
    class S:
        jsonable = staticmethod(lambda x: x)

        @staticmethod
        def news(market, limit):
            return {"items": [{"title": "Minutes", "published_utc": 1798657200, "first_seen_utc": None}]}
    monkeypatch.setattr(desk, "_server", lambda: S)
    assert desk.t_news("GOLD")[0]["items"][0] == {"title": "Minutes", "published_utc": "2026-12-30 19:00 UTC", "first_seen_utc": None}
