"""Callout timing for the turn-of-month and index-trend emails (quantscreen/notify/research_mail.py). No network, nothing sent."""
import pandas as pd

from quantscreen.notify import research_mail as RM


def setup(monkeypatch, data_to="2026-11-30", entry="2026-12-30", us="hold"):
    files = {"calendar_forward.json": {"markets": {"US500": {"next_turn_of_month_entry": entry, "data_to": data_to, "trend_condition_now": "above", "trend": {"position": us}},
                                                   "DE40": {"next_turn_of_month_entry": entry, "data_to": data_to, "trend_condition_now": "below", "trend": {"position": "out"}}}},
             "replication.json": {"results": {}}}
    sent = []
    monkeypatch.setattr(RM, "_load", lambda n: files.get(n, {}))
    monkeypatch.setattr(RM, "was_sent", lambda k: False)
    monkeypatch.setattr(RM, "_deliver", lambda mail, key, preview, log: sent.append((key, mail["subject"])) or True)
    return sent


def test_turn_of_month_mails_the_trading_day_before_entry_only(monkeypatch):
    sent = setup(monkeypatch)
    assert not RM.turn_of_month(now=pd.Timestamp("2026-12-28 13:00", tz="Europe/London"))
    assert not RM.turn_of_month(now=pd.Timestamp("2026-12-29 09:00", tz="Europe/London"))  # too early in the day
    assert RM.turn_of_month(now=pd.Timestamp("2026-12-29 13:00", tz="Europe/London"))
    assert sent[0][0] == "tom:2026-12-30" and "out Wed 06 Jan" in sent[0][1]  # 1 Jan is a holiday: trading day 3 is 6 Jan


def test_trend_mail_needs_data_to_the_month_end(monkeypatch):
    setup(monkeypatch, data_to="2026-11-27")  # the nightly run hasn't reached the 30 Nov month-end
    assert not RM.trend(now=pd.Timestamp("2026-12-01 08:00", tz="Europe/London"))
    sent = setup(monkeypatch, data_to="2026-11-30")
    assert RM.trend(now=pd.Timestamp("2026-12-01 08:00", tz="Europe/London"))
    assert sent[0][0] == "trend:2026-11" and "1 in, 1 out" in sent[0][1]
    assert not RM.trend(now=pd.Timestamp("2026-12-09 08:00", tz="Europe/London"))  # past the first week: stale, not sent


def test_trend_mail_never_calls_a_stopped_market_in(monkeypatch):
    sent = setup(monkeypatch, us="stopped")
    RM._load("calendar_forward.json")["markets"]["US500"]["trend"]["stopped_on"] = "2026-11-20"
    assert RM.trend(now=pd.Timestamp("2026-12-01 08:00", tz="Europe/London"))
    assert "0 in, 2 out" in sent[0][1]  # above its line, but the rule was stopped out
    sent = setup(monkeypatch, us=None)  # an older file without the rule's positions: send nothing rather than guess
    assert not RM.trend(now=pd.Timestamp("2026-12-01 08:00", tz="Europe/London")) and not sent


def test_trend_position_follows_the_tested_rule():
    import numpy as np
    from research import forward_calendar as FC
    idx = pd.bdate_range("2024-01-01", "2026-11-30")
    up = pd.DataFrame({"Close": np.linspace(100, 200, len(idx))}, index=idx)
    none = pd.DataFrame()
    p = FC.trend_position("^FTSE", up, none)
    assert p["position"] == "hold" and p["month_end"] == "2026-11-30"  # the last bar is the month's last trading day
    assert FC.trend_position("^FTSE", up.iloc[:-1], none)["month_end"] == "2026-10-30"  # November not finished yet
    stop = pd.DataFrame({"signal_time": [pd.Timestamp(p["since"], tz="UTC")], "exit_time": ["2026-11-20"], "exit_reason": ["stop"]})
    q = FC.trend_position("^FTSE", up, stop)
    assert q["position"] == "stopped" and q["stopped_on"] == "2026-11-20"
    down = up.copy()
    down.iloc[-3:] = 50.0
    assert FC.trend_position("^FTSE", down, none)["position"] == "out"
    turn = up.copy()
    turn.loc["2026-10-20":"2026-10-30"] = 50.0  # October failed, November passes: a new signal on the last bar
    assert FC.trend_position("^FTSE", turn, none)["position"] == "buy"
    assert FC._month_done("^STOXX50E", pd.Timestamp("2026-12-30"))  # the 1 Jan 2027 e-mail called EU50 out on November's close
    assert FC._month_done("^GDAXI", pd.Timestamp("2026-12-30")) and not FC._month_done("^GSPC", pd.Timestamp("2026-12-30"))


def test_big_money_panel_lean_and_flat_term_structure(monkeypatch):
    import numpy as np
    from quantscreen import bigmoney_panel as B
    idx = pd.bdate_range("2026-01-01", periods=40)
    cols = {"^VIX": 15.0, "^VIX3M": 18.0, "^VVIX": 90.0, "^SKEW": 130.0, "^TNX": 4.0, "DX-Y.NYB": 100.0, "HYG": 80.0, "LQD": 110.0, "CL=F": 70.0, "GC=F": 3000.0}
    df = pd.DataFrame({k: np.full(40, v) for k, v in cols.items()}, index=idx)
    df.loc[idx[-1], "HYG"], df.loc[idx[-1], "DX-Y.NYB"] = 81.0, 99.0  # credit up, dollar down: with contango, three risk-on readings
    monkeypatch.setattr(B, "_closes", lambda: df)
    monkeypatch.setattr(B, "_labels", lambda: {})
    p = B.panel()
    assert p["ok"] and "risk-on" in p["line"]
    assert all(r["label"].startswith("context only") for r in p["rows"])
    df2 = df.copy()
    df2["^VIX"] = 18.1
    monkeypatch.setattr(B, "_closes", lambda: df2)
    row = next(r for r in B.panel()["rows"] if r["key"] == "contango")
    assert row["lean"] is None and row["reading"].startswith("flat")


def test_turnaround_tuesday_heads_up_only_on_monday_20_utc_with_a_1pct_drop(monkeypatch):
    sent = setup(monkeypatch)
    mon20 = pd.Timestamp("2026-12-07 20:05", tz="UTC")
    assert RM.turnaround_tuesday(now=mon20, moves={"US500": -1.3, "US100": -0.4})
    assert sent[-1][0] == "tt:2026-12-07" and "US500" in sent[-1][1]
    assert not RM.turnaround_tuesday(now=mon20, moves={"US500": -0.5})          # no 1% drop: nothing
    assert not RM.turnaround_tuesday(now=pd.Timestamp("2026-12-08 20:05", tz="UTC"), moves={"US500": -2.0})  # Tuesday: not due


def test_turnaround_tuesday_follows_new_york_time_in_summer(monkeypatch):
    sent = setup(monkeypatch)
    assert RM.turnaround_tuesday(now=pd.Timestamp("2027-06-07 19:05", tz="UTC"), moves={"US100": -1.5})  # 15:05 New York in summer
    assert not RM.turnaround_tuesday(now=pd.Timestamp("2027-06-07 20:05", tz="UTC"), moves={"US100": -1.5})  # after the close


def test_tracker_stats_status_rules():
    import numpy as np
    from research.tracker import stats
    t = lambda r: pd.DataFrame({"net_r": r, "exit_time": pd.date_range("2026-12-01", periods=len(r)).astype(str),
                                "signal_time": pd.date_range("2026-12-01", periods=len(r), tz="UTC").astype(str)})
    assert stats(t([]), 0.1)["closed"] == 0
    s = stats(t([0.5, -1.0, 1.0]), 0.1)
    assert s["status"] == "TESTING" and s["closed"] == 3 and s["eur"] == round(0.5 * 50, 2) and s["losing_run_now"] == 0
    good = stats(t(list(np.tile([1.0, -0.5], 20))), 0.1)
    assert good["status"] == "ON TRACK, NOT PROVEN" and good["ci95"]
    bad = stats(t([-1.0] * 35), 0.5)
    assert bad["status"] == "AVOID" and bad["losing_run_now"] == 35
