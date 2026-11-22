import numpy as np
import pandas as pd
import pytest

from quantscreen.journal.db import Journal
from quantscreen.journal.importers import import_generic, import_trading212
from quantscreen.journal.log import log_plan, log_scan_cards
from quantscreen.journal.settle import settle_open, settle_plan
from quantscreen.journal.stats import report, summarise

T0 = pd.Timestamp("2026-11-03 14:30", tz="UTC")  # 09:30 New York


def bars(rows, start=T0, step="15min"):
    idx = pd.date_range(start, periods=len(rows), freq=step, tz="UTC")
    return pd.DataFrame(rows, columns=["Open", "High", "Low", "Close"], index=idx, dtype=float)


def plan(**kw):
    p = {"created_utc": int(T0.timestamp()), "settle_tf": "15m", "direction": "long", "entry_type": "stop",
         "entry": 100.0, "stop": 98.0, "tp1": 104.0, "cost_points": 0.2, "trigger_window_bars": 4, "max_hold_bars": 6}
    p.update(kw)
    return p


HIST = [[99, 99.5, 98.8, 99.2]]  # one bar before the plan, so history reaches back far enough


def with_hist(rows):
    return bars(HIST + rows, start=T0 - pd.Timedelta(minutes=15))


def test_hand_worked_long_stop_entry_hits_target():
    # bar 1: no trigger (high 99.9). bar 2: trades through 100 -> filled at 100. bar 3: high 104.5 -> TP1.
    b = with_hist([[99.5, 99.9, 99.1, 99.6], [99.7, 101.0, 99.6, 100.8], [100.9, 104.5, 100.5, 104.2]])
    r = settle_plan(plan(), b)
    assert r["triggered"] == 1 and r["exit_reason"] == "tp1"
    assert r["fill_price"] == 100 and r["exit_price"] == 104
    assert r["gross_r"] == 2.0 and r["realised_r"] == pytest.approx(1.9)   # 2R minus 0.2 / 2 cost
    assert r["mfe_r"] == pytest.approx(2.25)                               # high 104.5 = 4.5 / 2
    assert r["mae_r"] == pytest.approx(0.2)                                # low 99.6 = 0.4 / 2
    assert r["session"] == "US regular"


def test_bar_touching_both_counts_as_stop():
    b = with_hist([[100.0, 104.5, 97.9, 101.0]])
    r = settle_plan(plan(entry_type="market"), b)
    assert r["exit_reason"] == "stop" and r["gross_r"] == -1.0 and r["realised_r"] == pytest.approx(-1.1)


def test_gap_through_stop_fills_at_open():
    b = with_hist([[100.0, 100.5, 99.5, 100.2], [97.0, 97.5, 96.5, 97.2]])
    r = settle_plan(plan(entry_type="market"), b)
    assert r["exit_reason"] == "stop" and r["exit_price"] == 97 and r["gross_r"] == -1.5
    assert r["realised_r"] == pytest.approx(-1.6)


def test_not_triggered_after_window_and_open_before():
    rows = [[99.0, 99.5, 98.9, 99.2]] * 4
    assert settle_plan(plan(), with_hist(rows[:2])) is None            # window not over yet
    r = settle_plan(plan(), with_hist(rows))
    assert r["exit_reason"] == "not_triggered" and r["triggered"] == 0


def test_time_exit_and_short_mirror():
    rows = [[100.0, 100.6, 99.4, 100.2]] * 5 + [[100.2, 100.8, 99.9, 100.5]]
    r = settle_plan(plan(entry_type="market"), with_hist(rows))
    assert r["exit_reason"] == "time" and r["exit_price"] == 100.5 and r["gross_r"] == pytest.approx(0.25)
    short = plan(direction="short", entry=100.0, stop=102.0, tp1=96.0, entry_type="stop")
    b = with_hist([[100.5, 100.6, 99.8, 99.9], [99.9, 100.0, 95.5, 95.8]])
    r = settle_plan(short, b)
    assert r["fill_price"] == 100 and r["exit_reason"] == "tp1" and r["gross_r"] == 2.0


def test_no_data_when_history_starts_after_plan():
    r = settle_plan(plan(), bars([[99, 100, 98, 99]], start=T0 + pd.Timedelta(hours=1)))
    assert r["exit_reason"] == "no_data"


def test_dedupe_and_settle_open(tmp_path):
    j = Journal(tmp_path / "j.db")
    card = {"symbol": "US100", "price": 100.0, "tf": "1H", "verdict": "LONG",
            "plan": {"side": "long", "entry": 100.0, "stop": 98.0, "tp1": 104.0, "tp2": 107.0, "status": "pending",
                     "trigger": 100.0, "rule": "breakout: close beyond"}, "feed": {"src": "NQ=F", "shift": 0.0}}
    assert log_scan_cards(j, [card], "trade", "hours") == 1
    assert log_scan_cards(j, [card], "trade", "hours") == 0      # same open plan: not logged twice
    p = j.plans()[0]
    assert p["entry_type"] == "stop" and p["setup_id"] == "scan.hours.breakout" and p["planned_r"] == pytest.approx(2 - __import__("quantscreen.data.costs", fromlist=["round_trip"]).round_trip("US100", 100.0) / 2)
    j.update_plan(p["id"], created_utc=int(T0.timestamp()))
    b = with_hist([[99.7, 101.0, 99.6, 100.8], [100.9, 104.5, 100.5, 104.2]])
    out = settle_open(j, fetch=lambda feed, tf, shift: b)
    assert out["settled"] == 1
    assert j.get(p["id"])["exit_reason"] == "tp1"


def test_bad_levels_not_logged(tmp_path):
    j = Journal(tmp_path / "j.db")
    assert log_plan(j, source="manual", setup_id="manual", market="QQQ", direction="long", entry_type="market",
                    entry=100, stop=101, tp1=104) is None


def test_stats_known_sequence():
    s = summarise(np.array([2, -1, -1, -1, 2, 0.5]))
    assert s["n"] == 6 and s["win_rate"] == 50.0 and s["expectancy"] == pytest.approx(0.25)  # (2-1-1-1+2+0.5)/6
    assert s["max_drawdown"] == 3.0 and s["longest_losing_streak"] == 3
    assert s["avg_win"] == 1.5 and s["avg_loss"] == -1.0 and s["profit_factor"] == pytest.approx(1.5)


def test_report_splits_taken_and_skipped(tmp_path):
    j = Journal(tmp_path / "j.db")
    for i, (taken, r) in enumerate([(1, 2.0), (0, -1.0), (1, -1.0), (0, 1.0)]):
        pid = log_plan(j, source="manual", setup_id="s", market="QQQ", direction="long", entry_type="market",
                       entry=100 + i, stop=99 + i, tp1=102 + i, taken=taken)
        j.update_plan(pid, status="settled", triggered=1, realised_r=r, gross_r=r, exit_utc=i, session="US regular")
    rep = report(j.plans())
    g = {x["key"]: x for x in rep["groups"]["taken"]}
    assert g["taken"]["n"] == 2 and g["taken"]["expectancy"] == 0.5
    assert g["skipped"]["n"] == 2 and g["skipped"]["expectancy"] == 0.0


def test_import_trading212_fifo(tmp_path):
    j = Journal(tmp_path / "j.db")
    csv = ("Action,Time,ISIN,Ticker,Name,No. of shares,Price / share,Currency (Price / share),Result\n"
           "Market buy,2026-10-01 14:00:00,US0,QQQ,Invesco QQQ,2,600,USD,\n"
           "Market buy,2026-10-02 14:00:00,US0,QQQ,Invesco QQQ,1,610,USD,\n"
           "Market sell,2026-10-05 15:00:00,US0,QQQ,Invesco QQQ,2.5,620,USD,45\n")
    out = import_trading212(j, csv)
    assert out["added"] == 2 and out["still_open"] == {"QQQ": 0.5}
    pnl = sorted(t["pnl"] for t in j.trades())
    assert pnl == [5.0, 40.0]       # 2 x (620-600) and 0.5 x (620-610)
    assert import_trading212(j, csv)["duplicates"] == 2


def test_import_generic_r(tmp_path):
    j = Journal(tmp_path / "j.db")
    csv = ("date_open,date_close,symbol,side,entry,stop,exit,qty,fees,setup,notes\n"
           "2026-11-03 14:45,2026-11-03 16:10,US100,short,27850,27890,27770,1,2,ORB,\n")
    assert import_generic(j, csv, "FX Replay")["added"] == 1
    t = j.trades()[0]
    assert t["r"] == pytest.approx((80 - 2) / 40) and t["pnl"] == 78


def test_market_fill_already_past_target_exits_at_fill():
    # plan levels left behind by a gap: long target 104 but the market opens at 105
    b = with_hist([[105.0, 105.5, 104.8, 105.2]])
    r = settle_plan(plan(entry_type="market"), b)
    assert r["exit_reason"] == "tp1" and r["exit_price"] == 105 and r["gross_r"] == 0.0
