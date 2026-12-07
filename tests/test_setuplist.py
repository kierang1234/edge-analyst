"""The setup list describes each setup's history honestly (1 Dec 2026): never 'proven' without an interval above zero, never judged on
under 30 trades, and losing histories are said to lose."""
import json

import pandas as pd

from quantscreen import setuplist as S


def test_verdicts():
    assert S.verdict(None)[0] == 4
    assert "too few" in S.verdict({"trades": 12, "avg_r": 0.5})[1]
    assert S.verdict({"trades": 900, "avg_r": 0.1, "ci95": [0.02, 0.2]})[0] == 0
    assert "not proven" in S.verdict({"trades": 900, "avg_r": 0.1, "ci95": [-0.02, 0.2]})[1]
    assert "break-even" in S.verdict({"trades": 900, "avg_r": -0.01})[1]
    assert "lost money" in S.verdict({"trades": 941, "avg_r": -0.165, "ci95": [-0.26, -0.07]})[1]


def test_history_line_and_book_pooling(monkeypatch):
    line = S.history_line({"trades": 941, "won_pct": 36.3, "avg_r": -0.165, "from": "2023-12-20", "to": "2026-11-20", "sample": "replay"})
    assert "941 past trades" in line and "won 36%" in line and "-0.165R" in line
    led = pd.DataFrame([
        {"strategy": "S43", "group": "cfd_proxies", "variant": "base", "symbol": "QQQ", "trades": 100, "won_pct": 50.0, "net_r": 0.1, "gross_r": 0.12,
         "total_r": 10.0, "first": "2017-01-01", "last": "2026-01-01"},
        {"strategy": "S43", "group": "cfd_proxies", "variant": "base", "symbol": "GLD", "trades": 300, "won_pct": 40.0, "net_r": -0.1, "gross_r": -0.08,
         "total_r": -30.0, "first": "2016-01-01", "last": "2026-02-01"}])
    monkeypatch.setitem(S._LEDGER, "df", led)
    mine, allm = S.book_history("S43", "base", "QQQ")
    assert mine["trades"] == 100 and mine["won_pct"] == 50.0
    assert allm["trades"] == 400 and allm["won_pct"] == 42.5 and allm["avg_r"] == -0.05 and allm["from"] == "2016-01-01"
    assert allm["gross_r"] == -0.03 and allm["cost_r"] == 0.02  # before costs, and the cost per trade
    assert "before costs" in S.history_line(allm)


def test_cfd_record_leaves_out_stocks(tmp_path, monkeypatch):
    """Engine setups on the CFDs are judged on the CFD markets' own record (stocks' 0.27% spread left out), 1 Dec 2026."""
    from quantscreen.edge import cfd_record as C
    run = tmp_path / "reports" / "r1"
    run.mkdir(parents=True)
    rows = [{"symbol": "QQQ", "setup_id": "x", "filled": True, "fill_utc": f"2025-01-{d:02d}T15:00:00Z", "gross_r": 0.2, "cost_r": 0.03,
             "net_r": 0.17} for d in range(1, 21)]
    rows += [{"symbol": "AAPL", "setup_id": "x", "filled": True, "fill_utc": "2025-01-02T15:00:00Z", "gross_r": 0.0, "cost_r": 0.15,
              "net_r": -0.15}] * 50
    pd.DataFrame(rows).to_csv(run / "trades.csv", index=False)
    monkeypatch.setattr(C, "ROOT", tmp_path)
    monkeypatch.setattr(C, "OUT", tmp_path / "out.json")
    o = C.build()
    assert o["setups"]["x"]["trades"] == 20 and o["setups"]["x"]["avg_r"] == 0.17 and o["setups"]["x"]["cost_r"] == 0.03
    assert o["stocks_overall"]["trades"] == 50


def test_late_setups_and_lessons():
    """1 Dec 2026: a setup whose price is already 0.25R+ past its entry toward the target is LATE (never alerted); a mistake tag with
    3+ losing trades becomes a lesson."""
    yours = {"_tag:late entry (chased)": {"trades": 3, "won": 0, "total_r": -1.24, "avg_r": -0.41, "markets": ["GOLD"]},
             "_on_plan": {"trades": 5, "won": 5, "total_r": 6.68, "avg_r": 1.34, "markets": ["OIL"]}}
    s = {"side": "SHORT", "status": "now", "entry": 100.0, "stop": 101.0, "price": 99.6}  # 0.4R past the entry toward the target
    S.mark_late(s, yours)
    assert s["late"] and "0.40R past" in s["late_text"] and "won 0" in s["late_text"]
    ok = {"side": "SHORT", "status": "now", "entry": 100.0, "stop": 101.0, "price": 99.9}
    S.mark_late(ok, yours)
    assert not ok.get("late")
    armed = {"side": "LONG", "status": "armed (if/then)", "entry": 100.0, "stop": 99.0, "price": 101.0}
    S.mark_late(armed, yours)
    assert not armed.get("late")
    ls = S.lessons(yours)
    assert any("late entry (chased)" in x for x in ls) and any("on plan" in x for x in ls)


def test_waiting_limit_past_t1_is_missed():
    s = {"side": "SHORT", "status": "waiting for the limit", "entry": 274.12, "stop": 274.92, "t1": 273.31, "price": 272.46}
    S.mark_late(s, {})
    assert s["late"] and s["late_text"].startswith("MISSED")
    w = {"side": "SHORT", "status": "waiting for the limit", "entry": 274.12, "stop": 274.92, "t1": 273.31, "price": 273.9}
    S.mark_late(w, {})
    assert not w.get("late")


def test_order_plan_limit_and_size(monkeypatch):
    monkeypatch.setattr(S, "_eur_per", lambda ccy: 0.9)
    s = {"side": "LONG", "status": "waiting for the limit", "order": "BUY LIMIT", "entry": 332.98, "stop": 332.19, "t1": 333.77, "t2": 334.57,
         "market": "Gold", "symbol": "GLD", "source": "live scanner", "timeframe": "15m, same day", "valid_until": "15:45",
         "platform": {"entry": 3626.62, "stop": 3617.94, "t1": 3635.30, "t2": 3643.98}}
    pl = S.order_plan(s)
    assert pl["type"] == "Limit" and pl["entry"] == 3626.62 and "your Trading 212 platform" in pl["where"]
    assert abs(pl["units"] - 50 / (8.68 * 0.9)) < 0.01  # EUR 50 at risk over 8.68 points
    assert any("LIMIT order at 3,626.62" in x for x in pl["steps"]) and any("cancel" in x.lower() for x in pl["steps"])


def test_quality_gate():
    base = {"verdict_rank": 1, "history": {"trades": 120, "avg_r": 0.1, "sample": "out-of-sample"}, "live": {"trades": 40, "avg_r": 0.05}, "cost_r": 0.05, "r_t1": 0.95, "r_t2": 1.9, "context": {"events": []}}
    s = dict(base); S.quality(s)
    assert s["alert"] and s["quality_passed"] == 8 and s["alert_why"] == "strong system record"
    t = dict(base, cost_r=0.3); S.quality(t)  # tight stop: the spread is 0.3R
    assert not t["alert"] and "costs small" in t["alert_why"]
    u = dict(base, verdict_rank=3, live={"trades": 40, "avg_r": -0.2}, yours={"trades": 2, "won": 2, "avg_r": 2.3}); S.quality(u)
    assert not u["alert"]  # losing live and only 2 personal trades
    v = dict(base, verdict_rank=3, live={"trades": 10, "avg_r": -0.2}, yours={"trades": 3, "won": 2, "avg_r": 0.8},
             history={"trades": 40, "avg_r": -0.01}); S.quality(v)
    assert v["alert"] and v["alert_why"] == "your own record on this setup"
    thin = dict(v, history={"trades": 16, "avg_r": 0.5}); S.quality(thin)
    assert not thin["alert"]  # 30+ backtest trades needed, the personal route included
    w = dict(base, context={"events": ["JOLTS (Tue 10:00 ET) · SOON"]}); S.quality(w)
    assert not w["alert"]


def test_quality_needs_out_of_sample_and_no_failed_replication():
    base = {"verdict_rank": 1, "cost_r": 0.02, "r_t1": 0.98, "r_t2": 1.98, "context": {"events": []}}
    a = dict(base, history={"trades": 161, "avg_r": 0.06, "sample": "whole history, all 1 markets, in-sample"}); S.quality(a)
    assert not a["alert"] and "in-sample" in a["alert_why"]
    b = dict(base, source="live scanner", symbol="EWU", history={"trades": 215, "avg_r": 0.17, "sample": "out-of-sample walk-forward"}); S.quality(b)
    assert not b["alert"] and "replication" in b["alert_why"]
    c = dict(base, source="live scanner", symbol="GLD", history={"trades": 215, "avg_r": 0.17, "sample": "out-of-sample walk-forward"}); S.quality(c)
    assert c["alert"]


def test_daily_trigger_plan_and_rule_exit_quality(monkeypatch):
    monkeypatch.setattr(S, "_eur_per", lambda ccy: 0.9)
    s = {"id": "N3", "trigger_cfd": 7300.0, "stop_cfd_points": 180.0}
    pl = S._daily_plan(s, "US500")
    assert pl["type"] == "Market" and any("7,300" in x for x in pl["steps"]) and abs(pl["units"] - 50 / (180 * 0.9)) < 0.01
    row = {"verdict_rank": 0, "rule_exit": True, "history": {"trades": 4049, "avg_r": 0.0246, "ci95": [0.008, 0.04], "sample": "unseen data"},
           "context": {"events": []}}
    S.quality(row)
    assert row["alert"] and any("rule exit" in q["check"] and q["ok"] for q in row["quality"])


def test_trigger_email_when_followed_setup_goes_live(monkeypatch):
    sent, marks = [], set()
    import quantscreen.notify.etf_monthly as em
    import quantscreen.notify.emails as emails
    monkeypatch.setattr(em, "was_sent", lambda k: k in marks)
    monkeypatch.setattr(em, "mark", lambda k: marks.add(k))
    monkeypatch.setattr(emails, "send", lambda m: sent.append(m))
    monkeypatch.setattr(S, "watched", lambda: set())
    monkeypatch.setattr(S.pd.Timestamp, "now", staticmethod(lambda tz=None: S.pd.Timestamp("2026-12-02 14:00", tz="UTC")))
    key = "eng:OIL:level_break_retest:long:2026-12-02"
    marks.add(key)  # it was e-mailed while armed
    S.trigger_alerts({"setups": [{"key": key, "status": "armed (if/then)", "side": "LONG", "market": "OIL"}]})
    assert "armed:" + key in marks and not sent
    live = {"key": key, "status": "now", "side": "LONG", "market": "OIL", "name": "x", "plan": {"steps": ["BUY at market now"]}}
    assert S.trigger_alerts({"setups": [live]}) == 1 and sent[0]["subject"].startswith("TAKE IT NOW")
    assert S.trigger_alerts({"setups": [live]}) == 0  # once only


def test_family_labels_daily_held_up_and_intraday_losers():
    from quantscreen.setuplist import family
    assert family({"source": "research (daily)", "strategy": "N3"})[0] == "daily_held_up"
    assert family({"source": "research (daily)", "strategy": "E99"})[0] == "daily"
    f = family({"source": "engine", "history": {"trades": 1849, "avg_r": -0.133}})
    assert f[0] == "intraday_lost" and "1,849" in f[2] and "not a trade" in f[2]
    assert family({"source": "live scanner", "history": {"trades": 12, "avg_r": -0.4}})[0] == "intraday"


def test_losing_record_never_green_from_a_positive_live_sample():
    from quantscreen.setuplist import quality
    s = {"source": "engine", "history": {"trades": 326, "avg_r": -0.25, "sample": "out-of-sample replay"}, "live": {"trades": 51, "avg_r": 0.11},
         "verdict_rank": 1, "r_t1": 1.0, "r_t2": 2.0, "cost_r": 0.05, "yours": {"trades": 2, "won": 2, "avg_r": 2.3}}
    quality(s)
    assert not s["quality"][0]["ok"] and not s["alert"]


def test_same_bet_groups_correlated_setups():
    from quantscreen.setuplist import same_bets, same_bet_text
    s = [{"market": "US100", "side": "SHORT"}, {"market": "US2000", "side": "SHORT"}, {"market": "Oil (WTI)", "side": "SHORT"},
         {"market": "US500", "side": "LONG"}, {"market": "GOLD", "side": "LONG"}]
    assert same_bets(s) == [("US indices", "SHORT", ["US100", "US2000"])]
    assert "take one" in same_bet_text(s)[0].lower()


def test_on_plan_only():
    from quantscreen.setuplist import on_plan
    assert on_plan({"mistakes": None, "direction": "long", "entry": 85.0, "tp1": 85.6})
    assert on_plan({"mistakes": "closed on invalidation,practice account", "direction": "short", "entry": 10, "tp1": 9})
    assert not on_plan({"mistakes": "oversized (2x risk)", "direction": "long", "entry": 1, "tp1": 2})
    assert not on_plan({"mistakes": "", "direction": "long", "entry": 85.03, "tp1": 85.0})  # entered past its own T1


def test_brief_is_plain_and_honest():
    """The plain-English call (7 Dec 2026): paper / watch / skip only, odds from the past record with its sample, break-even win rate,
    technical readings scored against the side, and no real-money go-ahead."""
    import numpy as np
    from quantscreen import setuplist as SL
    t0 = 1_765_000_000
    up = [{"t": t0 + 900 * i, "o": 100 + i * 0.1, "h": 100.3 + i * 0.1, "l": 99.8 + i * 0.1, "c": 100.2 + i * 0.1, "v": 1000.0}
          for i in range(90)]
    base = {"side": "LONG", "entry": 109.0, "stop": 108.0, "t1": 110.0, "t2": 111.0, "r_t1": 0.95, "r_t2": 1.95,
            "chart": {"tf": "15m", "bars": up}, "context": {"events": [], "news": []},
            "history": {"trades": 200, "won_pct": 56.0, "avg_r": 0.08, "ci95": [0.01, 0.15], "sample": "out-of-sample walk-forward"}}
    b = SL.brief(dict(base, alert=True, colour="green"))
    assert b["go"] == "PAPER TRADE" and "not with real money" in b["go_text"] and b["direction"] == "BUY"
    assert "56% of 200 past trades" in b["odds"] and "not a promise" in b["odds"]
    assert "more than 51%" in b["breakeven"] and "(above it)" in b["breakeven"]  # 1 / (1 + 0.95) = 51%
    assert any(t["agrees"] is True and "trend: up" in t["text"] for t in b["technical"])
    assert SL.brief(dict(base, colour="red", verdict="lost money"))["go"] == "SKIP"
    assert SL.brief(dict(base, colour="orange", alert=False, alert_why="fails: fresh data"))["go"] == "WATCH ONLY"
    w = SL.brief(dict(base, history={}, colour="orange"))
    assert w["odds"].startswith("Untested") and w["edge"] is None
    sh = SL.brief(dict(base, side="SHORT", stop=110.0, t1=108.0, t2=107.0, colour="orange"))
    assert any(t["agrees"] is False and "trend: up" in t["text"] for t in sh["technical"])  # an uptrend is against a short
    for x in (b, w, sh):
        assert "go ahead" not in json.dumps(x).lower()


def test_library_setups_fresh_only(tmp_path, monkeypatch):
    import pandas as pd
    from quantscreen import setuplist as SL
    now = pd.Timestamp("2026-12-08 15:00", tz="UTC")
    f = tmp_path / "backtests" / "research"
    f.mkdir(parents=True)
    mk = lambda t: {"test": "Q", "name": "x", "group": "indices: QQQ", "variant": "v", "market": "QQQ", "side": "LONG", "timeframe": "5m",
                    "signal_bar_utc": str(t), "entry": 600.0, "order": "market (next bar's open)", "stop": 598.0, "t1": 604.0, "t2": 606.0,
                    "r_t1": 2.0, "r_t2": 3.0, "record": {"trades": 120, "win_pct": 50, "avg_r": 0.1, "ci95": [0.01, 0.2]},
                    "record_kind": "out-of-sample walk-forward", "why": "backtest status PROMISING", "bars": []}
    (f / "library_live.json").write_text(json.dumps({"setups": [mk(now - pd.Timedelta(minutes=10)), mk(now - pd.Timedelta(hours=3))]}))
    monkeypatch.setattr(SL, "ROOT", tmp_path)
    rows = SL.library_setups(now)
    assert len(rows) == 1 and rows[0]["source"] == "strategy library" and rows[0]["r_t1"] < 2.0  # cost taken off
    assert SL.family(rows[0])[1] == "STRATEGY LIBRARY: PROMISING, NOT PROVEN"
