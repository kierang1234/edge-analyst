"""Research harness (research/harness, research/strategies): fills, costs and look-ahead. No network."""
import numpy as np
import pandas as pd
import pytest

from research.harness import costs as C
from research.harness import protocol as P
from research.harness import sim as S


def bars(rows, start="2024-01-02", freq="D"):
    idx = pd.date_range(start, periods=len(rows), freq=freq, tz="UTC")
    df = pd.DataFrame(rows, columns=["Open", "High", "Low", "Close"], index=idx)
    df["atr_bar"] = 1.0
    return df


def test_market_fill_next_bar_and_retail_delay():
    df = bars([(10, 10, 10, 10), (11, 11, 11, 11), (12, 12, 12, 12), (13, 13, 13, 13), (14, 14, 14, 14)])
    o = [{"i": 0, "side": 1, "stop_dist": 5.0, "targets": [], "exit_close_at": 4}]
    assert S.run(df, o, "SPY", delay=0, stop_slip_atr=0)[0]["fill"] == 11  # the bar after the signal
    assert S.run(df, o, "SPY", delay=1, stop_slip_atr=0)[0]["fill"] == 12  # the bar after the next


def test_stop_first_and_gap_through_stop():
    # bar 2 touches the stop and the target: stopped. Bar gap below the stop fills at the open (worse).
    df = bars([(100, 100, 100, 100), (100, 101, 99, 100), (100, 103, 97, 100), (100, 100, 100, 100)])
    t = S.run(df, [{"i": 0, "side": 1, "stop_dist": 2.0, "targets": [(2.0, 1.0)], "exit_close_at": 3}], "SPY", stop_slip_atr=0)[0]
    assert t["exit_reason"] == "stop" and t["gross_r"] == pytest.approx(-1.0)
    df2 = bars([(100, 100, 100, 100), (100, 100.5, 99.5, 100), (95, 96, 94, 95), (95, 95, 95, 95)])
    t2 = S.run(df2, [{"i": 0, "side": 1, "stop_dist": 2.0, "targets": [], "exit_close_at": 3}], "SPY", stop_slip_atr=0)[0]
    assert t2["gross_r"] == pytest.approx(-2.5)  # filled at 95, not at the 98 stop


def test_stop_slippage_charged():
    df = bars([(100, 100, 100, 100), (100, 100, 97, 98), (98, 98, 98, 98)])
    t = S.run(df, [{"i": 0, "side": 1, "stop_dist": 2.0, "targets": [], "exit_close_at": 2}], "SPY", stop_slip_atr=0.05)[0]
    assert t["gross_r"] == pytest.approx(-1.0 - 0.05 * 1.0 / 2.0)


def test_exit_open_at_uses_the_next_open():
    df = bars([(10, 10, 10, 10), (10, 10.5, 9.9, 10.4), (11, 11.2, 10.8, 11), (12, 12, 12, 12)])
    t = S.run(df, [{"i": 0, "side": 1, "stop_dist": 5.0, "targets": [], "exit_close_at": 3, "exit_open_at": 2}], "SPY", stop_slip_atr=0)[0]
    assert t["exit_reason"] == "signal_exit" and t["exit_i"] == 2 and t["gross_r"] == pytest.approx(1 / 5)


def test_no_trade_when_fill_is_past_the_stop():
    df = bars([(100, 100, 100, 100), (90, 91, 89, 90), (90, 90, 90, 90)])
    assert S.run(df, [{"i": 0, "side": 1, "stop": 95.0, "targets": [], "exit_close_at": 2}], "SPY") == []


def test_costs_us100_spread_scaled_and_financing_per_night():
    p = 600.0
    spread = C.spread_price("QQQ", p)
    assert spread == pytest.approx(1.12 / 40.6 + 0.0001 * p)
    one = C.cost_price("QQQ", p, 1, 1) - C.cost_price("QQQ", p, 0, 1)
    assert one == pytest.approx(p * C.financing_pct_yr("QQQ", 1) / 100 / 365)
    assert C.cost_price("QQQ", p, 2, 1, 1.5, 1.5) == pytest.approx(1.5 * C.cost_price("QQQ", p, 2, 1))
    assert C.financing_pct_yr("GLD", 1) > C.financing_pct_yr("QQQ", 1)  # gold's long financing is far higher (T212)


def test_day_ci_and_losing_run():
    r = np.array([1, -1, -1, -1, 2, -1])
    assert P.max_losing_run(r) == 3
    lo, hi = P.day_ci(np.r_[r, r, r], np.arange(18) // 2)
    assert lo < hi


def test_walk_forward_uses_only_trades_that_exited_before_the_fold():
    t = pd.DataFrame({"variant": ["a"] * 40 + ["b"] * 40,
                      "signal_time": list(pd.date_range("2010-01-01", periods=40, freq="7D", tz="UTC")) * 2,
                      "net_r": [0.5] * 40 + [-0.5] * 40})
    t["exit_time"] = t["signal_time"] + pd.Timedelta(days=3)
    t.loc[t["variant"] == "a", "exit_time"] += pd.Timedelta(days=10000)  # a's trades only close far in the future
    rec, picks = P.walk(t, [(pd.Timestamp("2011-01-01", tz="UTC"), pd.Timestamp("2012-01-01", tz="UTC"))], 10)
    assert picks[0]["variant"] is None  # 'a' looks great but none of its trades had closed: not pickable; 'b' loses


def _random_walk(n=3000, seed=1):
    rng = np.random.default_rng(seed)
    c = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, n)))
    o = np.r_[100, c[:-1]] * np.exp(rng.normal(0, 0.002, n))
    h = np.maximum(o, c) * (1 + np.abs(rng.normal(0, 0.004, n)))
    lo = np.minimum(o, c) * (1 - np.abs(rng.normal(0, 0.004, n)))
    idx = pd.bdate_range("2000-01-03", periods=n, tz="UTC")
    df = pd.DataFrame({"Open": o, "High": h, "Low": lo, "Close": c, "Volume": 1e6}, index=idx)
    from research.harness import data as D
    df["atr"] = D.atr(h, lo, c)
    for k in (5, 20, 100, 200):
        df[f"sma{k}"] = df["Close"].rolling(k).mean()
    df["ema20"] = df["Close"].ewm(span=20, adjust=False).mean()
    df["rsi2"], df["rsi3"] = D.rsi(c, 2), D.rsi(c, 3)
    df["ret126"], df["ret252"] = df["Close"].pct_change(126), df["Close"].pct_change(252)
    df["vol20"] = df["Volume"].rolling(20).mean()
    return df


def _gross(mod, df):
    from research.run_all import _sim_variant
    r = []
    for v in mod.grid():
        r += [t["gross_r"] for t in _sim_variant(mod, df, "SPY", v, 0)]
    return np.asarray(r)


@pytest.mark.parametrize("name", ["e20_dip_buy", "e22_weekly_pullback", "e21a_trend_short", "e28_nr7", "e29d_squeeze_1d"])
def test_no_edge_on_a_random_walk(name):
    """A rule with look-ahead finds 'edge' in noise; a clean one doesn't: gross R on a driftless random walk is not positive.
    (One-sided: conservative fill rules, e.g. E28's 'both sides in one bar = a full loss', make noise lose, never win.)"""
    import importlib
    mod = importlib.import_module(f"research.strategies.{name}")
    g = np.concatenate([_gross(mod, _random_walk(seed=s)) for s in (1, 2, 3)])
    assert len(g) > 100
    assert g.mean() < 4 * g.std() / np.sqrt(len(g)) + 0.03


@pytest.mark.parametrize("name", ["e20_dip_buy", "e22_weekly_pullback", "e21a_trend_short", "e28_nr7"])
def test_signals_do_not_change_when_the_future_is_cut_off(name):
    """Truncation invariance: signals up to bar k are the same whether or not the bars after k exist."""
    import importlib
    mod = importlib.import_module(f"research.strategies.{name}")
    df = _random_walk(1500, seed=4)
    k = 1100
    for v in mod.grid():
        full = {(s["i"], s["side"]) for s in mod.signals(df, v, "SPY") if s["i"] < k - 1}
        cut = {(s["i"], s["side"]) for s in mod.signals(df.iloc[:k], v, "SPY") if s["i"] < k - 1}
        assert full == cut, v["id"]


def test_intraday_noise_band_uses_previous_sessions_only():
    from research.strategies.e19_noise_boundary import sigma
    days = pd.bdate_range("2024-01-02", periods=30)
    rows = []
    for k, d in enumerate(days):
        for m in range(26):
            ts = pd.Timestamp(d) + pd.Timedelta(hours=14, minutes=30 + 15 * m)
            rows.append({"ts": ts.tz_localize("UTC"), "date": pd.Timestamp(d), "tod": 570 + 15 * m, "day_open": 100.0,
                         "Close": 100.0 + (k + 1) * 0.1 * (m % 3)})
    df = pd.DataFrame(rows).set_index("ts")
    s1 = sigma(df, 14)
    df2 = df.copy()
    last = df2["date"] == days[-1]
    df2.loc[last, "Close"] = 500.0  # a wild last session must not change that session's own band
    s2 = sigma(df2, 14)
    assert np.allclose(s1[last.to_numpy()], s2[last.to_numpy()], equal_nan=True)


def test_limit_entry_t1_half_then_breakeven():
    # limit long at 100, stop 98, T1 102 (half), T2 106: T1 hit, then price returns to entry -> the rest exits at breakeven
    df = bars([(101, 101, 101, 101), (100.5, 101, 99.9, 100.5), (101, 102.5, 100.8, 102), (101, 101, 99.5, 99.8), (99, 99, 99, 99)])
    od = {"i": 0, "side": 1, "type": "limit", "entry": 100.0, "valid_until": 3, "stop": 98.0,
          "target_prices": [(102.0, 0.5), (106.0, 0.5)], "be_after_t1": True, "exit_close_at": 4}
    t = S.run(df, [od], "SPY", stop_slip_atr=0)[0]
    assert t["fill"] == 100.0 and t["gross_r"] == pytest.approx(0.5 * 1.0 + 0.0)


def test_limit_cancelled_when_t1_comes_first_or_zone_closes_through():
    df = bars([(101, 101, 101, 101), (101, 102.5, 100.5, 102), (101, 101, 99.5, 100), (100, 100, 100, 100)])
    od = {"i": 0, "side": 1, "type": "limit", "entry": 100.0, "valid_until": 3, "stop": 98.0, "cancel_px": 102.0,
          "target_prices": [(102.0, 1.0)], "exit_close_at": 3}
    assert S.run(df, [od], "SPY") == []
    df2 = bars([(101, 101, 101, 101), (100.5, 100.6, 100.2, 100.25), (100, 100.1, 99, 99.2), (99, 99, 99, 99)])
    od2 = {**od, "entry": 99.5, "cancel_close": 100.3, "cancel_px": None}
    assert S.run(df2, [od2], "SPY") == []  # bar 1 closed below the zone's far edge (100.3) before the 99.5 fill
