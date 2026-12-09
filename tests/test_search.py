from pathlib import Path
"""Strategy search (research/search): wide-stop rules use only earlier bars; stops come from earlier sessions' daily ATR."""
import json

import numpy as np
import pandas as pd

from tests.test_book import _intraday


def _key(o):
    return (o["i"], o["side"], o["type"], round(o.get("entry") or 0, 9), round(o.get("stop") or 0, 9), round(o.get("stop_dist") or 0, 9))


def test_wide_intraday_rules_never_use_later_bars():
    from quantscreen.bt.run import load_config
    from quantscreen.bt.wide import INTRADAY, orders
    df = _intraday(days=90, seed=7)
    seen = 0
    for rule in INTRADAY:
        cfg = load_config(f"setups/search/search_{rule}.json")
        full = orders(df, cfg)
        seen += len(full)
        if not full:
            continue
        cut = full[len(full) // 2]["i"] + 1
        part = orders(df.iloc[:cut + 1], cfg)
        assert [_key(o) for o in full if o["i"] < cut] == [_key(o) for o in part if o["i"] < cut], rule
        for o in full:
            assert o["exit_by"] is not None  # same day
            if o.get("stop") is not None:
                assert o["side"] * (o["entry"] - o["stop"]) > 0
    assert seen > 0


def test_daily_atr_comes_from_earlier_sessions_only():
    from quantscreen.bt.rules import day_info
    from quantscreen.bt.wide import _sessions
    df = _intraday(days=40, seed=3)
    a = _sessions(df, day_info(df))["datr"]
    df2 = df.copy()
    last = day_info(df)["starts"][-1]
    df2.iloc[last:, df2.columns.get_loc("High")] += 50  # change only the last session
    b = _sessions(df2, day_info(df2))["datr"]
    assert np.allclose(a, b, equal_nan=True)


def test_tsmom_exits_the_bar_after_the_close_below_the_average():
    from quantscreen.bt.wide import _daily
    n = 400
    c = np.r_[np.full(250, 100.0), np.linspace(100, 80, 30), np.linspace(80, 130, 60), np.linspace(130, 70, 60)]
    idx = pd.bdate_range("2015-01-01", periods=n, tz="UTC")
    df = pd.DataFrame({"Open": c, "High": c + 1, "Low": c - 1, "Close": c, "Volume": 1e6}, index=idx)
    od = _daily(df, {"entry": {"rule": "tsmom_200"}})
    assert od, "a cross above the 200-day average should signal"
    o = od[0]
    sma = df["Close"].rolling(200).mean().to_numpy()
    first_below = next(k for k in range(o["i"] + 1, n) if c[k] < sma[k])
    assert o["i"] + 1 + o["max_bars"] - 1 == first_below + 1


def test_search_specs_are_pinned():
    from quantscreen.book.walkforward import base_cfg
    import glob
    for f in glob.glob("setups/search/X*_v*.json"):
        s = json.load(open(f))
        if "base" not in s:  # round 18 on: a study with its own runner (X1801 replays the live engine, pinned by engine_params' version)
            assert Path(s["runner"].split()[0]).exists(), f
            continue
        base_cfg(s)


def test_calendar_days_and_monthly_trend():
    from quantscreen.bt.wide import _calendar, _monthly_trend
    idx = []
    for d in pd.bdate_range("2024-01-02", "2024-04-30"):
        if d.strftime("%Y-%m-%d") in ("2024-01-15", "2024-02-19", "2024-03-29"):  # market holidays
            continue
        idx += list(pd.date_range(d + pd.Timedelta(hours=14, minutes=30), periods=26, freq="15min", tz="UTC"))
    idx = pd.DatetimeIndex(idx)
    c = 100 + np.arange(len(idx)) * 0.01
    df = pd.DataFrame({"Open": c, "High": c + 0.2, "Low": c - 0.2, "Close": c, "Volume": 1.0}, index=idx)
    from quantscreen.bt.rules import day_info
    d = day_info(df)
    starts = pd.to_datetime(d["date"][d["starts"]])
    def trade_days(rule):
        out = []
        for o in _calendar(df, {"entry": {"rule": rule}}):
            j = int(np.searchsorted(d["ends"], o["i"])) + 1
            out.append(starts[j].strftime("%Y-%m-%d"))
            assert o["exit_by"] == d["ends"][j] and o["i"] == d["ends"][j - 1]
        return out
    pre = trade_days("preholiday_day")
    assert {"2024-02-16", "2024-03-28"} <= set(pre) and "2024-01-12" not in pre  # January: under 14 sessions for the daily ATR
    tom = trade_days("tom_day")
    assert {"2024-02-29", "2024-03-01", "2024-03-04", "2024-03-05"} <= set(tom) and "2024-03-06" not in tom
    n = 700
    px = np.r_[np.linspace(100, 90, 300), np.linspace(90, 150, 250), np.linspace(150, 80, 150)]
    di = pd.bdate_range("2015-01-01", periods=n, tz="UTC")
    dd = pd.DataFrame({"Open": px, "High": px + 1, "Low": px - 1, "Close": px, "Volume": 1e6}, index=di)
    od = _monthly_trend(dd)
    assert od
    me = np.r_[di.month[1:] != di.month[:-1], False]
    for o in od:
        assert me[o["i"]]  # signals only on a month's last bar


def test_etf_trend_live_state_matches_the_backtest_rule():
    """A live BUY at a month-end is exactly a backtest entry signal at that bar (same rule, same bars)."""
    from quantscreen.book.etf_trend import state
    from quantscreen.bt.wide import _monthly_trend
    rng = np.random.default_rng(4)
    n = 1500
    px = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.012, n)))
    idx = pd.bdate_range("2015-01-01", periods=n, tz="UTC")
    df = pd.DataFrame({"Open": px, "High": px * 1.01, "Low": px * 0.99, "Close": px, "Volume": 1e6}, index=idx)
    entries = {o["i"] for o in _monthly_trend(df)}
    m = idx.tz_convert(None).to_period("M")
    checked = 0
    for i in range(400, n - 2):
        if m[i + 1] != m[i]:
            st = state(df.iloc[:i + 2], today=idx[i + 1])  # the first bar of the next month exists
            assert st["month_end"] == str(idx[i].date())
            assert (st["action"] == "BUY") == (i in entries)
            checked += 1
    assert checked > 30


def test_etf_email_sends_once_per_fresh_month_end(tmp_path, monkeypatch):
    from quantscreen.notify import etf_monthly as M
    monkeypatch.setattr(M, "STATE", tmp_path / "s.json")
    monkeypatch.setattr(M, "_db", lambda: None)
    sent = []
    import quantscreen.notify.emails as em
    monkeypatch.setattr(em, "send", lambda mail: sent.append(mail))
    me = (pd.Timestamp.now().normalize() - pd.Timedelta(days=2)).strftime("%Y-%m-%d")
    rows = [{"market": "XLK", "action": "BUY", "last_close": 100.0, "stop_if_bought_now": 93.0}, {"market": "EEM", "action": "SELL", "last_close": 40.0, "stop_if_bought_now": 37.0},
            {"market": "SPY", "action": "HOLD", "last_close": 600.0, "stop_if_bought_now": 560.0}]
    et = {"rows": rows, "month_end": me, "label": "TRIAL", "how": "h", "why_label": "w", "note": "n", "record": {}}
    import quantscreen.book.live as live
    monkeypatch.setattr(live, "cached_signals", lambda: {"etf_trend": et, "stale": False})
    assert M.maybe_send(log=lambda *_: None) and len(sent) == 1
    assert "XLK" in sent[0]["html"] and "1 to buy, 1 to sell" in sent[0]["subject"]
    assert not M.maybe_send(log=lambda *_: None) and len(sent) == 1  # once per month-end
    et["month_end"] = (pd.Timestamp.now().normalize() - pd.Timedelta(days=25)).strftime("%Y-%m-%d")
    assert not M.maybe_send(log=lambda *_: None)  # a stale month-end is never mailed


def test_bos_liquidity_uses_earlier_bars_and_targets_liquidity():
    from quantscreen.bt.bos_liq import orders
    from quantscreen.bt.engine import run_orders
    df = _intraday(days=120, seed=5)
    cfg = {"timeframe": "15m", "entry": {"rule": "bos_liquidity"}}
    full = orders(df, cfg)
    assert full
    cut = max(full[len(full) // 2]["i"] + 1, 320)
    part = orders(df.iloc[:cut + 1], cfg)
    key = lambda x: (x["i"], x["side"], round(x["stop"], 9), round(x["target_px"], 9), tuple(sorted(x["flags"].items())))
    assert [key(x) for x in full if x["i"] < cut] == [key(x) for x in part if x["i"] < cut]
    c = df["Close"].to_numpy()
    for od in full:  # target on the far side, at least 1R from the signal close; stop on the near side
        assert od["side"] * (od["target_px"] - c[od["i"]]) >= od["side"] * (c[od["i"]] - od["stop"]) - 1e-9
    for t in run_orders(df, full, [], "X", "t", ("shares",)):
        assert t["exit_reason"] in ("stop", "tp1", "session_close")


def test_forward_book_cells_are_pinned_and_frozen():
    import json as _j
    from quantscreen.book.forward import PREREG, _specs
    from quantscreen.book.walkforward import base_cfg, variants
    pre = _j.loads(PREREG.read_text())
    assert pre["forward_start"] == "2026-11-23"
    for c in pre["cells"]:
        sp = _specs(c)
        assert sp, c["strategy"]
        for spec, gid in sp:
            base_cfg(spec)  # the rule is unchanged since registration
            assert c["variant"] in [v["id"] for v in variants(spec["groups"][gid], spec["exits"])]


def test_daily_picks_take_one_trade_per_day_with_the_lowest_cost():
    from quantscreen.book.forward import daily_picks
    t = pd.DataFrame({"signal_time": ["2026-11-23 15:00", "2026-11-23 16:00", "2026-11-24 15:00"], "symbol": ["QQQ", "SPY", "GLD"],
                      "side": ["long", "short", "long"], "fill": [1.0, 2.0, 3.0], "stop": [0.9, 2.1, 2.9], "exit_time": ["a", "b", "c"],
                      "exit_reason": ["tp2", "stop", "session_close"], "gross_r": [1.5, -1.0, 0.2], "net_r": [1.4, -1.2, 0.1]})
    p = daily_picks(t)
    assert [x["day"] for x in p] == ["2026-11-23", "2026-11-24"]
    assert p[0]["market"] == "QQQ" and p[0]["signals_that_day"] == 2  # QQQ costs 0.1R, SPY 0.2R


def test_live_scan_alerts_once_per_setup(monkeypatch, tmp_path):
    from quantscreen.book import live_scan as L
    from quantscreen.notify import etf_monthly as M
    monkeypatch.setattr(M, "STATE", tmp_path / "s.json")
    monkeypatch.setattr(M, "_db", lambda: None)
    s = {"strategy": "X702", "name": "n", "market": "QQQ", "cfd": "US100", "side": "LONG", "signal_bar": "x", "entry": 1.0, "stop": 0.9, "t1": 1.1,
         "t2": 1.2, "valid_until": "y", "status": "waiting for the limit", "last_close": 1.05, "variant": "v", "record": {}, "key": "k1", "cfd_levels": None}
    monkeypatch.setattr(L, "scan", lambda now=None, ttl=0: {"setups": [s, dict(s, key="k2", status="expired (no fill)")]})
    saved = []
    monkeypatch.setattr(L, "save_scan", lambda out, log=print: saved.append(out) or True)  # never the online journal's saved scan
    sent = []
    import quantscreen.notify.emails as em
    monkeypatch.setattr(em, "send", lambda m: sent.append(m))
    mon = pd.Timestamp("2026-11-23 15:05", tz="UTC")
    assert L.alert(now=mon, log=lambda *_: None) == 1 and "X702 LONG US100" in sent[0]["subject"]
    assert L.alert(now=mon, log=lambda *_: None) == 0  # once per setup
    assert L.alert(now=pd.Timestamp("2026-11-22 15:05", tz="UTC"), log=lambda *_: None) == 0  # weekend
    assert len(saved) == 2


def test_tests_never_reach_the_online_journal():
    """conftest blanks DATABASE_URL, so nothing under test can write to the live journal (it overwrote the site's live scan once)."""
    from quantscreen.journal.db import database_url
    from quantscreen.book import live_scan as L
    assert database_url() is None and L._db() is None


def test_min_risk_atr_only_removes_small_stop_setups():
    """Search round 10: min_risk_atr skips setups whose stop is under k ATR from the entry; the rest are unchanged."""
    from quantscreen.bt.ict import orders
    from quantscreen.bt.run import load_config
    df = _intraday(days=120, seed=11)
    base = load_config("setups/search/search_x702.json")
    new = load_config("setups/search/search_x1001.json")
    a, b = orders(df, base), orders(df, new)
    assert len(b) <= len(a)
    keyed = {(o["i"], o["side"]): o for o in a}
    for o in b:
        assert abs(o["entry"] - o["stop"]) >= 1.0 * o["atr"] - 1e-9
        assert keyed[(o["i"], o["side"])]["entry"] == o["entry"]
    assert all(abs(o["entry"] - o["stop"]) < o["atr"] for o in a if (o["i"], o["side"]) not in {(x["i"], x["side"]) for x in b})


def test_down_day_reversal_uses_completed_sessions_only():
    """Round 11: decided on the last bar of a session that closed 1+ daily ATR lower, above its 200-session average; filled at the next
    open, out by that close; truncating the data after a signal never changes earlier orders."""
    from quantscreen.bt.rules import day_info
    from quantscreen.bt.wide import _calendar, _sessions
    df = _intraday(days=320, seed=11)
    cfg = {"entry": {"rule": "down_day_reversal", "down_datr": 0.3, "stop_datr": 1.0}}
    d = day_info(df)
    S = _sessions(df, d)
    full = _calendar(df, cfg)
    assert full
    for o in full:
        j = int(np.searchsorted(d["ends"], o["i"])) + 1
        assert o["i"] == d["ends"][j - 1] and o["exit_by"] == d["ends"][j] and o["type"] == "market"
        assert S["close"][j - 1] - S["close"][j - 2] <= -0.3 * S["datr"][j]
        assert S["close"][j - 1] > S["sma200c"][j - 1]
    cut = full[len(full) // 2]["i"] + 1
    part = _calendar(df.iloc[:cut + 200], cfg)
    assert [_key(o) for o in full if o["i"] < cut] == [_key(o) for o in part if o["i"] < cut]


def test_round12_market_entry_and_fvg_target_use_only_bars_up_to_the_signal():
    """Round 12 (X1201/X1202): the FVG-equilibrium level ahead is built from bars up to the signal bar only (truncating later bars never
    changes it), lies ahead of the break close, and market entries fill at the next bar's open with the stop unchanged."""
    from quantscreen.bt.engine import run_orders
    from quantscreen.bt.ict import orders
    from quantscreen.bt.run import load_config
    df = _intraday(days=160, seed=13)
    cfg = load_config("setups/intraday/ict_ifvg_15m.json")
    full = orders(df, cfg)
    assert full
    c = df["Close"].to_numpy()
    with_gap = [o for o in full if o["fvg_eq_ahead"] is not None]
    assert with_gap
    for o in with_gap:
        assert o["side"] * (o["fvg_eq_ahead"] - c[o["i"]]) > 0
    cut = full[len(full) // 2]["i"] + 1
    part = {(o["i"], o["side"]): o["fvg_eq_ahead"] for o in orders(df.iloc[:cut + 1], cfg)}
    assert all(part[(o["i"], o["side"])] == o["fvg_eq_ahead"] for o in full if o["i"] < cut)
    o = {**{k: v for k, v in full[0].items() if k != "entry"}, "type": "market", "valid_until": full[0]["i"] + 1}
    t = run_orders(df, [o], [{"r": 1, "size": 0.5}, {"r": 2, "size": 0.5}], "QQQ", "X", ("us100_cfd_est",))
    if t:
        assert t[0]["fill"] == df["Open"].iloc[o["i"] + 1] and t[0]["stop"] == o["stop"]


def test_round12_specs_require_frozen_flags_and_market_entry():
    for f, var in (("X1201_v1.json", "stoch_rsi+volume+order_flow+htf_bias"), ("X1202_v1.json", "stoch_rsi+volume+order_flow+discount+htf_bias")):
        s = json.load(open(f"setups/search/{f}"))
        assert s["market_entry"] and "+".join(s["require_flags"]) == var and s["groups"]["cfd_proxies"]["filters"] == []
        assert set(s["exits"]) == {"base", "fvg_eq"}


def _daily_bars(n=400, seed=3):
    rng = np.random.default_rng(seed)
    c = 100 * np.exp(np.cumsum(rng.normal(0.0008, 0.012, n)))
    o = c * (1 + rng.normal(0, 0.003, n))
    h = np.maximum(o, c) * (1 + np.abs(rng.normal(0, 0.004, n)))
    lo = np.minimum(o, c) * (1 - np.abs(rng.normal(0, 0.004, n)))
    idx = pd.date_range("2015-01-01", periods=n, freq="B", tz="UTC")
    return pd.DataFrame({"Open": o, "High": h, "Low": lo, "Close": c, "Volume": 1e6}, index=idx)


def test_dip_buy_e20_signals_use_past_bars_and_exit_after_the_signal():
    """Round 19: signals on completed bars only; the exit open comes after a close above the previous high, inside the 5-bar hold."""
    from quantscreen.bt.run import load_config
    from quantscreen.bt.wide import orders
    df = _daily_bars()
    cfg = load_config("setups/search/search_dip_buy_e20.json")
    full = orders(df, cfg)
    assert full
    c, h = df["Close"].to_numpy(), df["High"].to_numpy()
    for o in full:
        i = o["i"]
        assert c[i] > df["Close"].iloc[i - 199:i + 1].mean()
        assert o["max_bars"] == 5 and o["type"] == "market" and o["valid_until"] == i + 1
        if "exit_open" in o:
            k = o["exit_open"] - 1
            assert i + 1 <= k <= i + 4 and c[k] > h[k - 1]
            assert not any(c[m] > h[m - 1] for m in range(i + 1, k))
    cut = full[len(full) // 2]["i"]
    part = orders(df.iloc[:cut + 1], cfg)  # the signal itself never needs later bars
    assert {o["i"] for o in full if o["i"] <= cut - 1} <= {o["i"] for o in part} | {cut}


def test_engine_exit_open_sells_at_that_open():
    from quantscreen.bt.engine import run_orders
    df = _daily_bars(n=30)
    o = df["Open"].to_numpy()
    od = {"i": 5, "side": 1, "type": "market", "stop_dist": 1000.0, "valid_until": 6, "exit_by": None, "max_bars": 5, "exit_open": 8, "atr": 1.0}
    t = run_orders(df, [od], [], "X", "X1901", ("shares",))[0]
    assert t["exit_reason"] == "signal_exit" and t["exit_i"] == 8
    assert abs(t["gross_r"] - (o[8] - t["fill"]) / t["risk"]) < 1e-9


def test_nfp_day_enters_the_payrolls_session_from_past_bars_only():
    """Round 30: the order is placed on the session before a BLS-rule payrolls Friday, fills at that Friday's open, stop from ATR up
    to the signal bar, out at that close; a back-filled open (equal to the previous close) is skipped; the rule's dates are right."""
    import datetime as dt
    from quantscreen.bt.rules import atr
    from quantscreen.bt.run import load_config
    from quantscreen.bt.wide import nfp_dates, orders
    assert {dt.date(2023, 1, 6), dt.date(2023, 2, 3), dt.date(2019, 12, 6), dt.date(2024, 11, 1)} <= nfp_dates(2019, 2024)
    df = _daily_bars(n=600)
    cfg = load_config("setups/search/search_nfp_day.json")
    full = orders(df, cfg)
    assert len(full) >= 20
    nfp = nfp_dates(2014, 2018)
    a = atr(df)
    for o in full:
        i = o["i"]
        assert df.index[i + 1].date() in nfp and df.index[i].date() not in nfp
        assert o["type"] == "market" and o["valid_until"] == i + 1 and o["exit_by"] == i + 1 and o["max_bars"] == 1
        assert abs(o["stop_dist"] - a[i]) < 1e-9
    cut = full[len(full) // 2]["i"]
    part = orders(df.iloc[:cut + 2], cfg)  # nothing after the fill bar is needed
    assert [_key(o) for o in full if o["i"] <= cut] == [_key(o) for o in part]
    bad = df.copy()
    j = full[0]["i"]
    bad.iloc[j + 1, bad.columns.get_loc("Open")] = bad["Close"].iloc[j]
    assert j not in {o["i"] for o in orders(bad, cfg)}


def test_nfp_day_trade_is_open_to_close_with_index_costs(monkeypatch):
    import research.harness.costs as HC
    from quantscreen.bt.engine import run_orders
    monkeypatch.setattr(HC, "_index_pct", lambda symbol: 0.0001)  # DE40-like 0.01% round trip, independent of the local bar store
    from quantscreen.bt.run import load_config
    from quantscreen.bt.wide import orders
    df = _daily_bars(n=600)
    od = orders(df, load_config("setups/search/search_nfp_day.json"))[0]
    t = run_orders(df, [od], [], "^GDAXI", "X3001", ("eu_index_cfd",))[0]
    j = od["i"] + 1
    assert t["nights"] == 0 and abs(t["fill"] - df["Open"].iloc[j]) < 1e-9
    if t["exit_reason"] != "stop":
        assert abs(t["gross_r"] - (df["Close"].iloc[j] - t["fill"]) / t["risk"]) < 1e-9
    cost_r = t["gross_r"] - t["net_r_eu_index_cfd"]
    assert 0 < cost_r < 0.05  # ~0.01% of the price against a 1 ATR risk


def _monthend_peers(df, seed=11):
    rng = np.random.default_rng(seed)
    n = len(df)
    return pd.DataFrame({"^GSPC": 100 * np.exp(np.cumsum(rng.normal(0.0004, 0.012, n))),
                         "TLT": 100 * np.exp(np.cumsum(rng.normal(0.0001, 0.009, n)))}, index=df.index)


def test_rebal_monthend_uses_closes_up_to_the_signal_and_exits_at_month_end():
    """Round 33: the order sits 4 sessions before a month's last session; its side comes from the stock-minus-bond month-to-date
    spread on closes dated up to the signal bar; out at the month's last close; later bars never change an earlier order."""
    from quantscreen.bt.rules import atr
    from quantscreen.bt.run import load_config
    from quantscreen.bt.wide import orders
    df = _daily_bars(n=700)
    peers = _monthend_peers(df)
    cfg = {**load_config("setups/search/search_rebal_monthend.json"), "_peer_closes": peers}
    full = orders(df, cfg)
    assert len(full) >= 10
    per = df.index.tz_convert(None).to_period("M")
    a = atr(df)
    for o in full:
        i, t = o["i"], o["exit_by"]
        assert t - i == 4 and o["max_bars"] == 4 and per[i] == per[t] and per[t + 1] != per[t] and per[t - 1] == per[t]
        assert abs(o["stop_dist"] - 2 * a[i]) < 1e-9 and o["valid_until"] == i + 1
        base = peers[peers.index.tz_convert(None).to_period("M") < per[i]].iloc[-1]
        now = peers.iloc[i]
        s = (now["^GSPC"] / base["^GSPC"] - 1) - (now["TLT"] / base["TLT"] - 1)
        assert abs(s - o["spread"]) < 1e-12 and abs(s) > 0.02 and o["side"] == (-1 if s > 0 else 1)
        assert o["flags"]["big_spread"] == (abs(s) > 0.04)
    # later peer closes (after the signal bar) don't change the order
    cut = full[len(full) // 2]["i"]
    noisy = peers.copy()
    noisy.iloc[cut + 1:] *= 1.5
    part = [o for o in orders(df, {**cfg, "_peer_closes": noisy}) if o["i"] <= cut]
    assert [(_key(o), o["spread"]) for o in full if o["i"] <= cut] == [(_key(o), o["spread"]) for o in part]
    # the newest month (no session after it yet) is skipped
    last = orders(df.iloc[:full[-1]["exit_by"] + 1], {**cfg, "_peer_closes": peers})
    assert all(o["i"] != full[-1]["i"] for o in last)


def test_index_cfd_profile_charges_a_fee_for_rows_without_one(monkeypatch):
    import research.harness.costs as HC
    from quantscreen.bt.costs import trade_cost
    from quantscreen.data.costs import cost_row
    monkeypatch.setattr(HC, "_index_pct", lambda symbol: 0.0001)
    us500 = cost_row("US500")["overnight_long"]
    c0 = trade_cost("index_cfd", "^DJI", 1000.0, 0, 1)
    c3 = trade_cost("index_cfd", "^DJI", 1000.0, 3, 1)
    assert abs(c0 - 0.1) < 1e-9 and abs((c3 - c0) - 1000 * us500 / 100 / 365 * 3) < 1e-9
    assert abs(trade_cost("index_cfd", "^GSPC", 1000.0, 2, -1) - trade_cost("eu_index_cfd", "^GSPC", 1000.0, 2, -1)) < 1e-12


def test_refresh_jobs_include_lab_daily_markets_and_rule_peers():
    """9 Dec 2026: the nightly refresh also updates the daily markets and rule peers of every strategy-lab forward file."""
    import json
    from pathlib import Path
    from quantscreen.book.walkforward import ROOT, refresh_jobs
    jobs = set(refresh_jobs())
    for f in sorted(Path(ROOT, "validation").glob("forward_lab_*.json")):
        for cell in json.loads(f.read_text())["cells"]:
            spec = json.loads(Path(ROOT, cell["spec_file"]).read_text())
            if spec["base"]["timeframe"] == "1d" and isinstance(spec["groups"][cell["group"]]["markets"], list):
                assert {(s, "1d") for s in spec["groups"][cell["group"]]["markets"]} <= jobs
    assert {("^GSPC", "1d"), ("TLT", "1d"), ("^RUT", "1d")} <= jobs
