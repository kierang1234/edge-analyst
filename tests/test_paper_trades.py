"""Automatic virtual trades from the live scanner (23 Nov 2026): half off at T1, the rest at T2 or the stop, flat by the close."""
import pandas as pd
import pytest

from quantscreen.book import live_scan
from quantscreen.journal.db import Journal
from quantscreen.journal.settle import settle_plan
from tests.test_journal import T0, bars, plan, with_hist

CLOSE = int((T0 + pd.Timedelta(minutes=60)).timestamp())  # flat by: only the first 4 bars after the plan count


def limit_plan(**kw):  # long limit at 100, stop 98, T1 102 (1R), T2 104 (2R), cost 0.2 points = 0.1R
    return plan(entry_type="limit", entry=100.0, stop=98.0, tp1=102.0, tp2=104.0, scale_half=1, max_hold_bars=40, **kw)


def test_half_at_t1_then_t2():
    b = with_hist([[100.5, 100.6, 99.9, 100.2], [100.2, 102.3, 100.1, 102.0], [102.0, 104.2, 101.5, 104.0]])
    r = settle_plan(limit_plan(), b)
    assert r["exit_reason"] == "tp2" and r["fill_price"] == 100
    assert r["gross_r"] == pytest.approx(1.5) and r["realised_r"] == pytest.approx(1.4)


def test_half_at_t1_then_stop_on_the_rest():
    b = with_hist([[100.5, 100.6, 99.9, 100.2], [100.2, 102.3, 100.1, 102.0], [101.0, 101.2, 97.5, 98.0]])
    r = settle_plan(limit_plan(), b)
    assert r["exit_reason"] == "tp1+stop" and r["gross_r"] == pytest.approx(0.0)


def test_stop_first_on_a_bar_touching_both():
    b = with_hist([[100.5, 100.6, 99.9, 100.2], [100.0, 102.5, 97.9, 101.0]])
    assert settle_plan(limit_plan(), b)["exit_reason"] == "stop"


def test_flat_by_the_close_and_running_before_it():
    rows = [[100.5, 100.6, 99.9, 100.2], [100.2, 101.0, 99.5, 100.8], [100.8, 101.2, 100.0, 101.0], [101.0, 101.5, 100.5, 101.0]]
    early = pd.Timestamp(CLOSE - 600, unit="s", tz="UTC")
    assert settle_plan(limit_plan(exit_by_utc=CLOSE), with_hist(rows), now=early) is None  # bars stop before the close: still running
    later = with_hist(rows + [[101.0, 103.0, 100.9, 102.9]])  # a bar after the close exists but doesn't count
    r = settle_plan(limit_plan(exit_by_utc=CLOSE), later)
    assert r["exit_reason"] == "time" and r["exit_price"] == 101.0 and r["gross_r"] == pytest.approx(0.5)


def test_no_fill_before_the_close_is_not_triggered():
    rows = [[101.0, 101.5, 100.5, 101.0]] * 4 + [[99.0, 99.5, 98.5, 99.0]]  # the touch comes after the close
    r = settle_plan(limit_plan(exit_by_utc=CLOSE, trigger_window_bars=10), with_hist(rows))
    assert r["exit_reason"] == "not_triggered"


def test_old_plans_settle_as_before():
    b = with_hist([[99.5, 99.9, 99.1, 99.6], [99.7, 101.0, 99.6, 100.8], [100.9, 104.5, 100.5, 104.2]])
    assert settle_plan(plan(), b)["gross_r"] == 2.0  # no scale_half / exit_by_utc: one target, unchanged


SETUP = {"strategy": "S43", "name": "OTE", "market": "QQQ", "cfd": "US100", "side": "SHORT", "signal_bar": "2026-11-23 15:00",
         "entry": 500.0, "stop": 502.0, "t1": 498.0, "t2": 496.0, "valid_until": "x", "status": "waiting for the limit",
         "variant": "v", "record": {}, "key": "S43:QQQ:2026-11-23T15:00:00+00:00:-1", "signal_utc": int(T0.timestamp()),
         "fill_window_bars": 6, "exit_by_utc": CLOSE, "cost_profile": "us100_cfd_est"}


def test_paper_logs_each_setup_once(tmp_path, monkeypatch):
    j = Journal(tmp_path / "j.db")
    monkeypatch.setattr(live_scan, "scan", lambda now=None, ttl=0: {"setups": [dict(SETUP)]})
    monkeypatch.setattr("quantscreen.journal.settle._bars", lambda *a: bars([[500, 500.5, 499.5, 500]]))
    now = pd.Timestamp("2026-11-23 16:05", tz="UTC")  # a Monday, New York session
    assert live_scan.paper(now, journal=j, log=lambda *_: None)["logged"] == 1
    assert live_scan.paper(now, journal=j, log=lambda *_: None)["logged"] == 0
    p = j.plans()[0]
    assert p["source"] == "paper" and p["setup_id"] == "live.S43" and p["direction"] == "short" and p["entry_type"] == "limit"
    assert p["tp2"] == 496.0 and p["scale_half"] == 1 and p["exit_by_utc"] == CLOSE and p["cost_points"] > 0 and p["taken"] == 0


def test_paper_also_checks_the_previous_weekday(tmp_path, monkeypatch):
    j = Journal(tmp_path / "j.db")
    asked = []

    def fake(now=None, ttl=0):
        asked.append(now)
        return {"setups": [dict(SETUP, key=f"k{now.date()}")]}
    monkeypatch.setattr(live_scan, "scan", fake)
    monkeypatch.setattr("quantscreen.journal.settle._bars", lambda *a: bars([[500, 500.5, 499.5, 500]]))
    r = live_scan.paper(pd.Timestamp("2026-11-23 07:28", tz="UTC"), journal=j, log=lambda *_: None)  # Monday morning
    assert r["logged"] == 2 and str(asked[1]) == "2026-11-20 21:00:00+00:00"  # Friday's late setups too
    asked.clear()
    assert live_scan.paper(pd.Timestamp("2026-11-22 16:05", tz="UTC"), journal=j, log=lambda *_: None)["logged"] == 0  # Sunday: Friday's, already logged
    assert len(asked) == 1


def test_paper_summary_counts_only_paper_plans(tmp_path):
    j = Journal(tmp_path / "j.db")
    f = live_scan.plan_fields(dict(SETUP))
    pid = j.insert_plan(**f)
    j.update_plan(pid, status="settled", triggered=1, realised_r=1.4, gross_r=1.5, exit_reason="tp2", exit_utc=1)
    j.insert_plan(**dict(f, card_id="live:other", status="settled", triggered=0, exit_reason="not_triggered"))
    j.insert_plan(**dict(f, source="manual", card_id=None))  # the user's own trade: never in the summary
    s = live_scan.paper_summary(j)
    assert s["logged"] == 2 and s["not_filled"] == 1 and s["overall"]["n"] == 1 and s["by_strategy"]["live.S43"]["total_r"] == 1.4


def test_live_setup_says_limit_not_sell_now():
    """24 Nov 2026: a SHORT headline was read as 'sell now'. The callout names the limit and says no fill means no trade."""
    from quantscreen.book import live_scan as L
    s = {"side": "SHORT", "cfd": "Silver", "market": "SLV", "entry": 39.4334, "valid_until": "2026-11-23 19:30",
         "cfd_levels": {"entry": 43.61, "stop": 43.82, "t1": 43.4, "t2": 43.19}}
    w = L.order_words(s)
    assert w["order"] == "SELL LIMIT"
    assert "Not a sell now" in w["how"] and "43.61" in w["how"] and "rises" in w["how"] and "no trade" in w["how"]
    assert L.order_words({**s, "side": "LONG"})["order"] == "BUY LIMIT"
    full = {**s, **w, "strategy": "S43", "name": "OTE", "stop": 39.62, "t1": 39.24, "t2": 39.05, "signal_bar": "2026-11-23 17:30",
            "status": "waiting for the limit", "last_close": 39.3, "record": {}}
    m = L.email([full])
    assert "SELL LIMIT Silver" in m["subject"] and "Not a sell now" in m["html"]


def test_forward_trades_go_into_the_journal_once(tmp_path):
    """25 Nov 2026: every book strategy's closed forward trades (the nightly simulator) are copied into the journal as virtual trades,
    once each, with the simulator's own result; the summary groups them per strategy and market group."""
    import pandas as pd
    from quantscreen.book import forward as F
    from quantscreen.book import live_scan as L
    from quantscreen.journal import Journal
    t = pd.DataFrame([{"variant": "base", "symbol": "GLD", "side": -1, "signal_time": pd.Timestamp("2026-11-24 15:00", tz="UTC"),
                       "fill_time": pd.Timestamp("2026-11-24 15:15", tz="UTC"), "exit_time": pd.Timestamp("2026-11-24 17:00", tz="UTC"),
                       "fill": 300.0, "stop": 302.0, "risk": 2.0, "exit_reason": "tp2", "gross_r": 1.5, "net_r": 1.45}])
    rows = F.trade_list(t)
    assert rows[0]["side"] == -1 and rows[0]["exit_time"].startswith("2026-11-24T17:00")
    sb = {"virtual_trades": [{**rows[0], "strategy": "S43", "group": "cfd_proxies", "name": "OTE", "timeframe": "15m"}]}
    j = Journal(tmp_path / "j.db")
    assert L.import_forward(j, sb, log=lambda *_: None) == 1
    assert L.import_forward(j, sb, log=lambda *_: None) == 0  # once only
    p = j.plans("source='paper'")[0]
    assert p["setup_id"] == "fwd.S43.cfd_proxies" and p["direction"] == "short" and p["status"] == "settled"
    assert p["realised_r"] == 1.45 and p["gross_r"] == 1.5 and p["tp1"] == 298.0
    s = L.paper_summary(j)
    assert s["by_strategy"]["fwd.S43.cfd_proxies"]["n"] == 1
    assert L.forward_fields({**sb["virtual_trades"][0], "exit_time": None}) is None  # still open: not copied


def test_trade_list_skips_rows_without_a_result():
    import numpy as np
    import pandas as pd
    from quantscreen.book import forward as F
    from quantscreen.book import live_scan as L
    t = pd.DataFrame([{"symbol": "X", "side": 1, "signal_time": pd.Timestamp("2026-11-24", tz="UTC"), "fill_time": None,
                       "exit_time": pd.Timestamp("2026-11-25", tz="UTC"), "fill": 10.0, "stop": None, "exit_reason": "time",
                       "gross_r": None, "net_r": 0.2},
                      {"symbol": "Y", "side": -1, "signal_time": pd.Timestamp("2026-11-24", tz="UTC"), "fill_time": None,
                       "exit_time": pd.Timestamp("2026-11-25", tz="UTC"), "fill": None, "stop": 5.0, "exit_reason": "x",
                       "gross_r": np.nan, "net_r": np.nan}])
    rows = F.trade_list(t)
    assert len(rows) == 1 and rows[0]["stop"] is None and rows[0]["gross_r"] is None
    assert L.forward_fields({**rows[0], "strategy": "S1", "group": "stocks"}) is None  # no stop: no R, not copied


def test_import_forward_keeps_rows_without_gross_r(tmp_path):
    """26 Nov 2026: S10/S11 forward trades have gross_r None; float(None) raised and stopped every import."""
    from quantscreen.book.live_scan import import_forward
    from quantscreen.journal import Journal
    base = {"side": 1, "signal_time": "2026-11-24T15:00:00+00:00", "fill_time": "2026-11-24T16:00:00+00:00",
            "exit_time": "2026-11-24T23:00:00+00:00", "fill": 86.47, "stop": 85.4639, "exit_reason": "settled",
            "group": "futures_1h", "timeframe": "1h"}
    rows = [{**base, "symbol": "BZ=F", "strategy": "S10", "gross_r": None, "net_r": 1.6619},
            {**base, "symbol": "CL=F", "strategy": "S1", "gross_r": 0.5, "net_r": 0.45},
            {**base, "symbol": "GC=F", "strategy": "S1", "gross_r": 0.5, "net_r": None}]
    j = Journal(tmp_path / "j.db")
    assert import_forward(j, {"virtual_trades": rows}, log=lambda *a: None) == 2
    p = {x["market"]: x for x in j.plans("source='paper'")}
    assert p["BZ=F"]["gross_r"] is None and p["BZ=F"]["realised_r"] == 1.6619 and p["CL=F"]["gross_r"] == 0.5
    assert import_forward(j, {"virtual_trades": rows}, log=lambda *a: None) == 0


def test_scanner_covers_every_15m_strategy_twice():
    from quantscreen.book import live_scan as L
    st = L.strategies()
    ids = {s["id"] for s in st}
    from quantscreen.book.live import cached_signals
    rows = (cached_signals().get("scoreboard") or {}).get("rows", [])
    dropped = {r["strategy"] for r in rows if r["group"] == "cfd_proxies" and r["status"] == "DROPPED"}  # S34 since 1 Jan 2027
    assert {"S43", "S25", "S26", "X702", "S34", "S40"} - dropped <= ids and not ids & dropped and len(L.MARKETS) == 18
    assert all(s["spec"]["base"]["timeframe"] == "15m" for s in st)
    s43 = [s for s in st if s["id"] == "S43"]
    assert {s["variant"] for s in s43} == {"stoch_rsi+volume+order_flow+htf_bias", "base"} and sum(s["every_signal"] for s in s43) == 1


def test_market_entry_setup(monkeypatch):
    import numpy as np
    import pandas as pd
    from quantscreen.book import live_scan as L
    idx = pd.date_range("2026-11-27 14:30", periods=40, freq="15min", tz="UTC")
    px = np.linspace(100, 101, 40)
    df = pd.DataFrame({"Open": px, "High": px + 0.2, "Low": px - 0.2, "Close": px, "Volume": 1e5}, index=idx)
    monkeypatch.setattr("quantscreen.bt.rules.orders_for", lambda d, c: [{"i": 39, "side": -1, "type": "market", "stop_dist": 0.5, "valid_until": 40}])
    monkeypatch.setattr("quantscreen.book.walkforward.base_cfg", lambda spec: {})
    strat = {"id": "S34", "name": "Range mean reversion (15m)", "variant": "base", "spec": {"groups": {"cfd_proxies": {"cost": "us100_cfd_est"}}},
             "record": None, "every_signal": True}
    out = L.setups_for("SPY", df, strat, pd.Timestamp("2026-11-27 17:30", tz="UTC"))
    assert len(out) == 1
    s = out[0]
    assert s["entry_type"] == "market" and s["status"] == "enter at market now" and s["stop"] == round(s["entry"] + 0.5, 4)
    w = L.order_words(s)
    assert w["order"] == "SELL AT MARKET"
    p = L.plan_fields(s)
    assert p["entry_type"] == "market" and p["trigger_window_bars"] == 1 and p["setup_id"] == "live.S34.base"
    assert "untested" in L.record_words(s)


def test_site_reads_the_saved_scan_and_never_scans_when_online(monkeypatch):
    from quantscreen.book import live_scan as L
    monkeypatch.setattr("quantscreen.journal.db.database_url", lambda: "postgres://x")
    monkeypatch.setattr(L, "scan_background", lambda: (_ for _ in ()).throw(AssertionError("scanned on the server")))
    monkeypatch.setattr(L, "load_scan", lambda: None)
    assert "No saved scan yet" in L.for_site()["note"]
    monkeypatch.setattr(L, "load_scan", lambda: {"setups": [1], "saved_age_min": 3})
    assert L.for_site()["setups"] == [1]


def test_bias_uses_completed_daily_and_hourly_candles_only():
    import numpy as np
    import pandas as pd
    from quantscreen.book import live_scan as L
    days = pd.date_range("2026-06-01", "2026-11-25", freq="B")
    daily = pd.DataFrame({"Open": np.arange(len(days)) + 100.0, "High": np.arange(len(days)) + 101.0, "Low": np.arange(len(days)) + 99.0,
                          "Close": np.arange(len(days)) + 100.5, "Volume": 1e6}, index=days)  # a steady uptrend
    idx = pd.date_range("2026-11-20 14:30", periods=400, freq="15min", tz="UTC")
    px = 200 - np.arange(400) * 0.05  # a steady intraday downtrend
    df15 = pd.DataFrame({"Open": px, "High": px + 0.1, "Low": px - 0.1, "Close": px, "Volume": 1e5}, index=idx)
    sig = idx[300]
    b = L.bias_at(df15, daily, sig)
    assert b["daily"]["score"] >= 2 and b["hourly"]["score"] <= -2
    assert pd.Timestamp(b["daily"]["as_of"]).date() < sig.tz_convert("America/New_York").date()  # today's daily bar is not used
    assert pd.Timestamp(b["hourly"]["as_of"], tz="UTC") + pd.Timedelta(hours=1) <= sig + pd.Timedelta(minutes=15)
    # later bars never change the reading at that signal
    later = df15.copy()
    later.loc[later.index > sig, ["Open", "High", "Low", "Close"]] = 999.0
    assert L.bias_at(later, daily, sig) == b
    assert not L.bias_agrees(b, "LONG") and not L.bias_agrees(b, "SHORT")
    assert L.bias_agrees({"daily": {"score": 3}, "hourly": {"score": 2}}, "LONG")
    assert L.bias_agrees({"daily": {"score": -4}, "hourly": {"score": -2.5}}, "SHORT")
    assert not L.bias_agrees({"daily": None, "hourly": {"score": 5}}, "LONG")


def test_bias_copy_gets_its_own_setup_id_and_no_second_email():
    from quantscreen.book import live_scan as L
    s = {"strategy": "S43", "name": "ICT optimal trade entry (15m)", "cfd": "US100", "side": "LONG", "market": "QQQ", "entry": 100.0, "stop": 99.0, "t1": 101.0, "t2": 102.0, "signal_utc": 1795633200,
         "fill_window_bars": 8, "exit_by_utc": 1795640400, "cost_profile": "us100_cfd_est", "key": "S43:bias:QQQ:t:1", "bias_variant": True}
    assert L.plan_fields(s)["setup_id"] == "live.S43.bias"
    assert "daily and hourly bias" in L.record_words(s)


# --- fill window of a setup logged while its session is still forming (fix, 5 Dec 2026) ---------------------------------

def _session_bars(n: int, day: str = "2026-12-04") -> pd.DataFrame:
    idx = pd.date_range(pd.Timestamp(f"{day} 09:30", tz="America/New_York"), periods=n, freq="15min").tz_convert("UTC")
    px = [100.0 + 0.1 * k for k in range(n)]
    return pd.DataFrame({"Open": px, "High": [p + 0.2 for p in px], "Low": [p - 0.2 for p in px], "Close": px, "Volume": 1000.0}, index=idx)


def _capped_orders(df, cfg):
    """Like bt/ict.py: a limit valid for 8 bars, but never past the last bar present in its session."""
    from quantscreen.bt.rules import day_info
    d = day_info(df)
    b = 4
    return [{"i": b, "side": 1, "type": "limit", "entry": 99.0, "stop": 98.0, "valid_until": int(max(min(b + 8, d["last"][b]), b + 1)),
             "exit_by": int(d["last"][b]), "max_bars": None, "flags": {}}]


def _strat():
    return {"id": "S43", "name": "test", "variant": "base", "spec": {"groups": {"cfd_proxies": {"cost": "x"}}}, "record": None,
            "every_signal": True}


def test_pad_session_runs_to_the_last_bar_of_the_session():
    p = live_scan.pad_session(_session_bars(5))
    assert len(p) == 26 and str(p.index[-1].tz_convert("America/New_York"))[11:16] == "15:45"
    assert (p["Close"].iloc[5:] == p["Close"].iloc[4]).all() and (p["Volume"].iloc[5:] == 0).all()
    assert len(live_scan.pad_session(_session_bars(26))) == 26  # a finished session is unchanged


def test_setup_logged_right_after_its_signal_bar_keeps_the_full_fill_window(monkeypatch):
    import quantscreen.bt.rules as R
    import quantscreen.book.walkforward as WF
    monkeypatch.setattr(R, "orders_for", _capped_orders)
    monkeypatch.setattr(WF, "base_cfg", lambda spec: {})
    now = pd.Timestamp("2026-12-04 15:00", tz="UTC")
    early = live_scan.setups_for("QQQ", _session_bars(5), _strat(), now)  # only the signal bar exists so far
    full = live_scan.setups_for("QQQ", _session_bars(26), _strat(), now)  # the whole session
    assert early[0]["fill_window_bars"] == full[0]["fill_window_bars"] == 8
    assert early[0]["status"] == "waiting for the limit"


def test_a_touch_after_the_fill_window_is_not_a_fill(monkeypatch):
    import quantscreen.bt.rules as R
    import quantscreen.book.walkforward as WF
    monkeypatch.setattr(R, "orders_for", _capped_orders)
    monkeypatch.setattr(WF, "base_cfg", lambda spec: {})
    df = _session_bars(26)
    df.iloc[20, df.columns.get_loc("Low")] = 98.5  # touches the 99.0 limit 16 bars after the signal: outside its 8-bar window
    s = live_scan.setups_for("QQQ", df, _strat(), pd.Timestamp("2026-12-04 21:00", tz="UTC"))[0]
    assert s["status"] == "expired (no fill)"


def test_paper_plans_wait_for_the_finished_session():
    """Live-scanner virtual trades (source paper) settle only PAPER_SETTLE_DELAY_S after the close, from the finished bars."""
    from quantscreen.journal.settle import PAPER_SETTLE_DELAY_S
    b = with_hist([[100.5, 100.6, 99.9, 100.2], [100.0, 100.5, 97.5, 98.0]])  # filled, then stopped before the close
    p = limit_plan(exit_by_utc=CLOSE, source="paper")
    close = pd.Timestamp(CLOSE, unit="s", tz="UTC")
    assert settle_plan(p, b, now=close - pd.Timedelta(minutes=30)) is None
    assert settle_plan(p, b, now=close + pd.Timedelta(seconds=PAPER_SETTLE_DELAY_S - 60)) is None
    r = settle_plan(p, b, now=close + pd.Timedelta(seconds=PAPER_SETTLE_DELAY_S))
    assert r["exit_reason"] == "stop"
    other = limit_plan(exit_by_utc=CLOSE, source="alert")  # other plans (e.g. alerts the user may take) settle as before
    assert settle_plan(other, b, now=close - pd.Timedelta(minutes=30))["exit_reason"] == "stop"
