"""The free AI agent layer (quantscreen/agents): the evidence pack is computed in code from completed bars, the gate is code, the model
fallback order (Groq -> OpenRouter -> Ollama) with one JSON retry and a request budget, the graph's fallbacks, the review log,
settlement and the does-it-predict report. No network: every model reply is faked."""
import json

import numpy as np
import pandas as pd
import pytest

from quantscreen.agents import evidence, gate, graph, llm, report, store
from quantscreen.agents.__main__ import fake_setup, fake_snap


# ---------------- evidence pack ----------------

def test_evidence_pack_is_json_and_numbers_come_from_code():
    ev = evidence.build(fake_setup(), fake_snap())
    json.dumps(ev)  # JSON-safe
    assert ev["rr_after_costs"] == 2.93  # the setup's own after-cost R to T2
    for tf in ("1d", "1h", "15m"):
        t = ev["timeframes"][tf]
        assert t["available"] and t["trend"] in ("up", "down", "mixed")
        assert 0 <= t["stoch_rsi_k"] <= 100
        assert t["volume_vs_20avg"] > 0
    assert ev["setup"]["entry"] == 21000.0 and ev["headlines"] == ["TEST headline: nothing real"]


def test_volume_ratio_is_last_bar_against_previous_20():
    idx = pd.date_range("2026-01-01", periods=40, freq="1h", tz="UTC")
    df = pd.DataFrame({"Open": 100.0, "High": 101.0, "Low": 99.0, "Close": np.linspace(100, 110, 40), "Volume": 100.0}, index=idx)
    df.iloc[-1, df.columns.get_loc("Volume")] = 300.0
    assert evidence.tf_summary(df)["volume_vs_20avg"] == 3.0


def test_too_few_bars_is_reported_not_guessed():
    assert evidence.tf_summary(None) == {"available": False, "why": "fewer than 30 completed bars"}


def test_session_levels_only_once_the_session_has_ended():
    # 15m bars from 19:00 ET to 03:00 ET: Asia (20:00-24:00 ET) has ended, London (02:00-05:00) has not
    idx = pd.date_range(pd.Timestamp("2026-12-03 19:00", tz="America/New_York"), pd.Timestamp("2026-12-04 03:00", tz="America/New_York"),
                        freq="15min").tz_convert("UTC")
    c = np.linspace(100, 110, len(idx))
    df = pd.DataFrame({"Open": c, "High": c + 1, "Low": c - 1, "Close": c}, index=idx)
    lv = evidence.session_levels(df, 105.0)
    assert lv["asia"] is not None and lv["london"] is None
    assert lv["asia"]["price_vs"] in ("inside", "above high", "below low")


def test_reward_risk_prefers_the_final_target():
    assert evidence.reward_risk({"r_t1": 1.5, "r_t2": 2.5}) == 2.5
    assert evidence.reward_risk({"r_t1": 1.5}) == 1.5
    assert evidence.reward_risk({}) is None


# ---------------- gate ----------------

def _rv(score):
    return {"final": {"score": score, "verdict": "TAKE"}}


def test_gate_needs_score_and_rr():
    assert gate.decide(_rv(7), 2.0)["pass"] is True
    assert gate.decide(_rv(6.9), 3.0)["pass"] is False
    assert gate.decide(_rv(9), 1.9)["pass"] is False
    assert gate.decide(_rv(9), None)["pass"] is False
    assert gate.decide(_rv(8), 2.5, min_score=8.5)["pass"] is False  # configurable
    assert gate.decide({"final": None}, 3.0)["label"] == "unreviewed"


def test_filter_alerts_shadow_sends_everything_gating_holds_only_failures():
    s = [{"key": "a", "agent": {"gate": {"pass": True}}}, {"key": "b", "agent": {"gate": {"pass": False}}},
         {"key": "c", "agent": {"gate": {"pass": None}}}, {"key": "d"}]
    send, held = gate.filter_alerts(s, {"enabled": True, "shadow": True})
    assert len(send) == 4 and not held
    send, held = gate.filter_alerts(s, {"enabled": False, "shadow": False})
    assert len(send) == 4
    send, held = gate.filter_alerts(s, {"enabled": True, "shadow": False})
    assert [x["key"] for x in send] == ["a", "c", "d"] and [x["key"] for x in held] == ["b"]  # unreviewed goes out (labelled)


# ---------------- fallback chain ----------------

class R:
    def __init__(self, code, content=None):
        self.status_code, self.text, self._c = code, "", content

    def json(self):
        return {"choices": [{"message": {"content": self._c}}]}


GOOD = json.dumps({"score": 8, "verdict": "TAKE", "confluences_for": ["x"], "red_flags": [], "invalidation": "y", "one_line_summary": "z"})
P = [("groq", "g", "m1", {}), ("groq", "g", "m2", {}), ("openrouter", "o", "m3:free", {}), ("ollama", "l", "qwen", {})]


def _post(script):
    calls = []

    def post(url, headers, model, messages, timeout, provider):
        calls.append(f"{provider}:{model}")
        return script[len(calls) - 1]
    return post, calls


@pytest.fixture(autouse=True)
def _reset():
    llm.reset()
    yield
    llm.reset()


def test_first_good_answer_wins():
    post, calls = _post([R(200, GOOD)])
    obj, model = llm.complete([], graph.Review, llm.Budget(4, 5), post=post, providers=P)
    assert model == "groq:m1" and obj.score == 8 and calls == ["groq:m1"]


def test_rate_limit_skips_the_whole_provider():
    post, calls = _post([R(429), R(200, GOOD)])
    _, model = llm.complete([], graph.Review, llm.Budget(4, 5), post=post, providers=P)
    assert calls == ["groq:m1", "openrouter:m3:free"] and model == "openrouter:m3:free"


def test_retired_model_tries_the_next_model_of_the_same_provider():
    post, calls = _post([R(404), R(200, GOOD)])
    _, model = llm.complete([], graph.Review, llm.Budget(4, 5), post=post, providers=P)
    assert model == "groq:m2"


def test_bad_json_is_retried_once_then_moves_on():
    post, calls = _post([R(200, "not json"), R(200, GOOD)])
    _, model = llm.complete([], graph.Review, llm.Budget(4, 5), post=post, providers=P)
    assert calls == ["groq:m1", "groq:m1"] and model == "groq:m1"
    llm.reset()
    bad = json.dumps({"score": 15, "verdict": "MAYBE"})  # out of range / not allowed: pydantic rejects it
    post, calls = _post([R(200, bad), R(200, bad), R(200, GOOD)])
    _, model = llm.complete([], graph.Review, llm.Budget(4, 5), post=post, providers=P)
    assert calls == ["groq:m1", "groq:m1", "groq:m2"] and model == "groq:m2"


def test_budget_caps_requests_and_everything_failing_is_unavailable():
    post, calls = _post([R(200, "x")] * 10)
    with pytest.raises(llm.Unavailable):
        llm.complete([], graph.Review, llm.Budget(3, 5), post=post, providers=P)
    assert len(calls) == 3
    llm.reset()
    post, calls = _post([R(500)] * 10)
    with pytest.raises(llm.Unavailable):
        llm.complete([], graph.Review, llm.Budget(9, 5), post=post, providers=P)
    assert calls == ["groq:m1", "openrouter:m3:free", "ollama:qwen"]  # each provider once, then give up


def test_no_keys_means_no_models(monkeypatch):
    for k in ("GROQ_API_KEY", "OPENROUTER_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("AGENTS_OLLAMA", "0")
    assert llm.chain() == []
    monkeypatch.setenv("GROQ_API_KEY", "x")
    monkeypatch.setenv("OPENROUTER_API_KEY", "y")
    order = [p for p, _, _, _ in llm.chain()]
    assert order[0] == "groq" and order[-1] == "openrouter"


def test_json_inside_text_and_thinking_tags_is_read():
    assert llm._json_from('<think>hmm {"a":1}</think> Here: {"b": 2}') == {"b": 2}


# ---------------- graph ----------------

def _fake_complete(fail=()):
    def f(messages, schema, budget, post=None, providers=None):
        budget.take()
        kind = "devil" if schema is graph.Devil else ("judge" if "DEVIL'S ADVOCATE" in messages[-1]["content"] else "critic")
        if kind in fail:
            raise llm.Unavailable("down")
        if schema is graph.Devil:
            return graph.Devil(case_against="c", strongest_risks=[], fair_score=4), "fake:m"
        return graph.Review(score=8 if kind == "critic" else 6, verdict="TAKE" if kind == "critic" else "WAIT"), "fake:m"
    return f


def test_graph_runs_three_steps_and_judge_has_the_last_word(monkeypatch):
    monkeypatch.setattr(llm, "complete", _fake_complete())
    rv = graph.review({"x": 1})
    assert rv["status"] == "reviewed" and rv["calls"] == 3 and rv["final"]["score"] == 6 and rv["final"]["stage"] == "judge"


def test_graph_falls_back(monkeypatch):
    monkeypatch.setattr(llm, "complete", _fake_complete(fail=("critic",)))
    assert graph.review({"x": 1})["status"] == "unreviewed"
    monkeypatch.setattr(llm, "complete", _fake_complete(fail=("devil",)))
    rv = graph.review({"x": 1})
    assert rv["final"]["score"] == 8 and "critic only" in rv["final"]["stage"]
    monkeypatch.setattr(llm, "complete", _fake_complete(fail=("judge",)))
    rv = graph.review({"x": 1})
    assert rv["final"]["score"] == 8 and "judge unavailable" in rv["final"]["stage"]


# ---------------- store, settlement, report ----------------

def test_store_save_settle_and_outcome(tmp_path, monkeypatch):
    db = tmp_path / "r.db"
    s = fake_setup()
    s["order"], s["status"] = "BUY at market", "now"
    created = pd.Timestamp("2026-12-03 15:00", tz="UTC")
    monkeypatch.setattr(store.time, "time", lambda: created.timestamp())
    ev = evidence.build(s, fake_snap())
    store.save(s, ev, {"final": {"score": 8, "verdict": "TAKE"}, "models": ["fake:m"], "calls": 3},
               {"pass": True}, {"shadow": True}, path=db)
    assert store.reviewed_keys(path=db) == {s["key"]}
    assert store.gates([s["key"]], path=db)[s["key"]]["gate"]["pass"] is True
    # bars: a rise straight through T1 and T2 after the review
    idx = pd.date_range("2026-12-03 14:00", periods=12, freq="15min", tz="UTC")
    px = np.r_[[21000] * 5, 21060, 21120, 21200, 21200, 21200, 21200, 21200].astype(float)
    bars = pd.DataFrame({"Open": px, "High": px + 5, "Low": px - 5, "Close": px}, index=idx)
    monkeypatch.setattr(store.time, "time", lambda: pd.Timestamp("2026-12-03 23:00", tz="UTC").timestamp())
    body = json.loads(store.connect(db).execute("SELECT body FROM agent_reviews").fetchone()[0])
    body["plan"]["created_utc"] = int(created.timestamp())
    body["plan"]["exit_by_utc"] = int(pd.Timestamp("2026-12-03 21:00", tz="UTC").timestamp())
    with store.connect(db) as c:
        c.execute("UPDATE agent_reviews SET body = ?", (json.dumps(body),))
    assert store.settle(path=db, fetch=lambda sym: bars, log=lambda *a: None) == 1
    df = store.load(path=db)
    assert df["triggered"].iloc[0] == 1 and df["result_r"].iloc[0] > 1.5
    assert store.record_outcome(s["key"], 1.2, path=db) and store.load(path=db)["mine_r"].iloc[0] == 1.2


def test_plan_reads_the_order_type():
    s = fake_setup()
    assert store.plan_for(s)["entry_type"] == "limit"
    s["order"] = "SELL STOP at 21,000"
    assert store.plan_for(s)["entry_type"] == "stop"
    s["order"] = "SHORT market at 21,000"
    assert store.plan_for(s)["entry_type"] == "market"
    assert store.plan_for({**s, "stop": None}) is None


def _df(n, rng, link=0.0):
    score = rng.uniform(0, 10, n)
    r = link * (score - 5) / 5 + rng.normal(0, 1, n)
    return pd.DataFrame({"key": range(n), "verdict": "TAKE", "score": score, "rr": 2.5, "settled_utc": 1, "triggered": 1,
                         "result_r": r, "mine_r": np.nan})


def test_report_says_too_few_under_30_and_no_skill_when_unrelated():
    rng = np.random.default_rng(1)
    assert "Too few to judge" in report.summarise(_df(12, rng))["verdict"]
    rep = report.summarise(_df(200, rng))
    assert "do NOT predict" in rep["verdict"]
    rep = report.summarise(_df(400, rng, link=2.0))
    assert "better results" in rep["verdict"] and rep["rank_corr_ci95"][0] > 0
    assert "do the agent scores" in report.text(rep).lower()


# ---------------- phase 2: n8n webhook ----------------

def test_n8n_post_is_off_without_a_url_and_never_raises(monkeypatch):
    from quantscreen.agents import n8n
    import requests
    monkeypatch.delenv("N8N_WEBHOOK_URL", raising=False)
    assert n8n.post([fake_setup()], log=lambda *a: None) is False
    monkeypatch.setenv("N8N_WEBHOOK_URL", "https://example.invalid/webhook/edge-alert")
    monkeypatch.setenv("N8N_WEBHOOK_SECRET", "s3")

    def boom(*a, **k):
        raise requests.ConnectionError("asleep")
    assert n8n.post([fake_setup()], log=lambda *a: None, http=boom) is False
    seen = {}

    class Ok:
        status_code = 200

    def ok(url, json=None, headers=None, timeout=None):
        seen.update(url=url, body=json, headers=headers, timeout=timeout)
        return Ok()
    assert n8n.post([fake_setup()], log=lambda *a: None, http=ok) is True
    assert seen["headers"]["X-Edge-Secret"] == "s3" and seen["timeout"] <= 6
    row = seen["body"]["setups"][0]
    assert row["news_ticker"] == "^NDX" and row["entry"] == 21000.0


def test_n8n_payload_hides_ai_reviews_in_shadow_mode():
    from quantscreen.agents import n8n
    s = {**fake_setup(), "agent": {"status": "reviewed", "score": 8, "verdict": "TAKE", "gate": {"label": "passed"}}}
    assert n8n.payload([s], {"enabled": True, "shadow": True})["setups"][0]["ai"] is None
    ai = n8n.payload([s], {"enabled": True, "shadow": False})["setups"][0]["ai"]
    assert ai["score"] == 8 and ai["gate"] == "passed"


# ---- phase 3: the weekly report ----------------------------------------------------------------------------------------------------

def test_weekly_week_is_the_last_completed_monday_to_friday():
    import datetime as dt
    from quantscreen.agents.weekly import week_of
    assert week_of(dt.date(2026, 12, 5)) == (dt.date(2026, 11, 30), dt.date(2026, 12, 4))   # Saturday
    assert week_of(dt.date(2026, 12, 6)) == (dt.date(2026, 11, 30), dt.date(2026, 12, 4))   # Sunday
    assert week_of(dt.date(2026, 12, 9)) == (dt.date(2026, 11, 30), dt.date(2026, 12, 4))   # Wednesday: the week before
    assert week_of(dt.date(2026, 12, 4)) == (dt.date(2026, 11, 23), dt.date(2026, 11, 27))  # Friday: not over yet


def test_weekly_paper_counts_only_trades_closed_inside_the_week():
    import datetime as dt
    from quantscreen.agents.weekly import _ts, paper_week
    mon, fri = dt.date(2026, 11, 30), dt.date(2026, 12, 4)
    inside, before, after = _ts(mon) + 3600, _ts(mon) - 3600, _ts(fri) + 86400 + 60
    plans = [{"setup_id": "live.S43", "status": "settled", "triggered": 1, "realised_r": 2.0, "created_utc": inside, "exit_utc": inside},
             {"setup_id": "live.S43", "status": "settled", "triggered": 1, "realised_r": -1.0, "created_utc": before, "exit_utc": inside},
             {"setup_id": "fwd.S2.x", "status": "settled", "triggered": 1, "realised_r": -1.0, "created_utc": before, "exit_utc": before},
             {"setup_id": "live.S25", "status": "settled", "triggered": 1, "realised_r": 5.0, "created_utc": after, "exit_utc": after},
             {"setup_id": "live.S26", "status": "settled", "triggered": 0, "realised_r": None, "created_utc": inside,
              "exit_reason": "not_triggered"}]
    w = paper_week(plans, mon, fri)
    assert w["closed_this_week"] == 2 and w["week"]["trades"] == 2 and w["week"]["total_r"] == 1.0
    assert w["logged_this_week"] == 2 and w["not_filled_this_week"] == 1
    assert w["all_time"]["trades"] == 4 and w["week_best"][0]["strategy"] == "live.S43"
    assert set(w["week_by_family"]) == {"live"}


def test_weekly_agents_section_never_includes_the_users_own_results():
    import datetime as dt
    import pandas as pd
    from quantscreen.agents.weekly import _ts, agents_week
    t = _ts(dt.date(2026, 12, 1))
    df = pd.DataFrame([{"key": f"k{i}", "created_utc": t, "verdict": "WAIT", "gate_pass": 0, "score": 5, "rr": 2.0, "settled_utc": t,
                        "triggered": 1, "result_r": 1.0, "mine_r": 1.5, "shadow": 1} for i in range(3)])
    out = agents_week(df, dt.date(2026, 11, 30), dt.date(2026, 12, 4),
                      {"enabled": True, "shadow": True, "min_score": 7, "min_rr": 2})
    assert out["reviews_this_week"] == 3 and "your_trades" not in json.dumps(out) and out["gate"].startswith("SHADOW")


def test_weekly_numbers_check_flags_invented_figures():
    from quantscreen.agents.weekly import check_numbers
    ev = {"paper": {"week": {"n": 107, "total_r": -3.41, "win_rate": 41.1}}, "week": {"start": "2026-11-30"}}
    ok = "On 2026-11-30 the week had 107 trades, total -3.41R, won 41.1% (too few under 30).\n1. Watch costs."
    assert check_numbers(ok, ev) == []
    assert check_numbers("Won 41% of 107 trades, total -3.4R.", ev) == []          # rounding to fewer decimals is fine
    assert check_numbers("Expectancy was 0.25R over 120 trades.", ev) == ["0.25", "120"]
    assert check_numbers("A speech on December 7th and the 9 Dec FOMC; 120 trades.", ev) == ["120"]  # dates in words aren't figures


def test_weekly_report_survives_a_missing_model_and_keeps_code_tables(tmp_path):
    from quantscreen.agents.weekly import write
    ev = {"week": {"start": "2026-11-30", "end": "2026-12-04"}, "built_utc": "x",
          "paper": {"week": {"trades": 2, "won_pct": 50.0, "avg_r": 0.5, "total_r": 1.0}, "all_time": {"trades": 4},
                    "logged_this_week": 2, "closed_this_week": 2, "week_best": [], "week_worst": []},
          "agents": {"error": "OperationalError"}, "leaders": {"error": "x"}}
    def boom(e, m):
        raise RuntimeError("goose not installed")
    f = write(ev, "qwen3:14b", tmp_path, writer=boom)
    t = f.read_text()
    assert "wasn't available" in t and "too few to judge" in t and "AI critic: unavailable" in t
    assert (tmp_path / "2026-12-04_evidence.json").exists()
    f = write(ev, "m", tmp_path, writer=lambda e, m: "This week 2 trades closed, total 1.0R; 99 more needed.")
    assert "NOT in the evidence** (99)" in f.read_text()


def test_weekly_units_check_flags_r_figures_without_r():
    from quantscreen.agents.weekly import check_units
    ev = {"week": {"max_drawdown_r": 128.01, "avg_r": -0.266, "trades": 470, "won_pct": 38.1}}
    assert check_units("a drawdown of 128.01 over 470 trades", ev) == ["128.01"]
    assert check_units("a drawdown of 128.01R, average -0.266 R, won 38.1% of 470 trades", ev) == []
