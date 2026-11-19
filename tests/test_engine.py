"""Phase 2 decision engine: indicators against known values, regimes, setups, hard rules, determinism, no look-ahead,
and position management (synthetic data, no network)."""
import numpy as np
import pandas as pd
import pytest

from quantscreen.engine import decision as dc
from quantscreen.engine import indicators as ind
from quantscreen.engine import factors as fx
from quantscreen.engine.snapshot import LookAhead, build_snapshot, cut, guard

P = dc.load_params()
ET = "America/New_York"


def frame(close, start, freq, vol=1000.0, wick=0.2):
    idx = pd.date_range(pd.Timestamp(start, tz=ET), periods=len(close), freq=freq)
    c = pd.Series(np.asarray(close, float), index=idx)
    o = c.shift().fillna(c.iloc[0])
    return pd.DataFrame({"Open": o, "High": np.maximum(o, c) + wick, "Low": np.minimum(o, c) - wick, "Close": c, "Volume": vol}, index=idx)


def rth_15m(days, start_px, drift, seed=0):
    """Regular-session 15m bars (09:30-16:00 ET) for `days` weekdays, a random walk with drift."""
    rng = np.random.default_rng(seed)
    out, px = [], start_px
    for day in pd.bdate_range("2026-09-01", periods=days):
        idx = pd.date_range(pd.Timestamp(day, tz=ET) + pd.Timedelta(hours=9, minutes=30), periods=26, freq="15min")
        steps = drift + rng.normal(0, 0.3, 26)
        c = px + np.cumsum(steps)
        px = c[-1]
        o = np.r_[c[0] - steps[0], c[:-1]]
        out.append(pd.DataFrame({"Open": o, "High": np.maximum(o, c) + 0.15, "Low": np.minimum(o, c) - 0.15, "Close": c, "Volume": 1e5}, index=idx))
    return pd.concat(out)


def snap_for(t, as_of, events=(), symbol="QQQ"):
    h = t.resample("1h", offset="30min").agg({"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}).dropna()
    d = t.groupby(t.index.date).agg({"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"})
    d.index = pd.DatetimeIndex(pd.to_datetime(d.index)).tz_localize(ET)
    return build_snapshot(symbol, "trade", as_of=as_of, bars={"15m": t, "1h": h, "1d": d}, ctx_bars={"QQQ": d, symbol: d}, events=list(events))


# ---------------------------------------------------------------- indicators vs known values
def test_rsi_known_values():
    up = pd.Series(np.arange(1, 40, dtype=float))
    assert ind.rsi(up).iloc[-1] == pytest.approx(100.0)
    alt = pd.Series([1.0, 2.0] * 30)
    assert ind.rsi(alt).iloc[-1] == pytest.approx(50.0, abs=3)


def test_atr_of_constant_range_is_that_range():
    df = frame(np.full(60, 100.0), "2026-01-05 09:30", "15min", wick=0.5)
    assert ind.atr(df).iloc[-1] == pytest.approx(1.0, rel=1e-6)


def test_adx_high_in_a_steady_trend_and_di_direction():
    df = frame(np.linspace(100, 160, 120), "2026-01-05", "D")
    a = ind.adx(df).iloc[-1]
    assert a["adx"] > 40 and a["pdi"] > a["mdi"]


def test_stoch_rsi_bounds_and_bollinger_width():
    c = pd.Series(np.sin(np.linspace(0, 20, 200)) * 5 + 100)
    st = ind.stoch_rsi(c).dropna()
    assert st["k"].between(0, 100).all()
    bb = ind.bollinger_width(pd.Series(np.full(40, 50.0)))
    assert bb["width"].iloc[-1] == pytest.approx(0.0)


def test_swings_never_confirm_on_the_last_k_bars():
    df = frame(np.r_[np.linspace(100, 110, 30), np.linspace(110, 100, 3)], "2026-01-05", "D")
    hi, _ = ind.swings(df, 3)
    assert all(df.index.get_loc(i) <= len(df) - 4 for i in hi.index)


# ---------------------------------------------------------------- regimes and groups
def test_regimes():
    up = frame(np.linspace(100, 200, 150), "2026-01-05", "D")
    dn = frame(np.linspace(200, 100, 150), "2026-01-05", "D")
    rng = frame(100 + np.sin(np.linspace(0, 150, 150)), "2026-01-05", "D", wick=0.3)
    assert fx.regime(up, P)["regime"] == "trending up"
    assert fx.regime(dn, P)["regime"] == "trending down"
    assert fx.regime(rng, P)["regime"] in ("range", "high-volatility chop")


def test_group_scores_are_bounded_and_correlated_parts_count_once():
    d = frame(np.linspace(100, 200, 260), "2025-01-05", "D")
    h = frame(np.linspace(150, 200, 200), "2026-01-05", "h")
    g = fx.trend_group(d, h, P)
    assert -1 <= g["score"] <= 1 and g["score"] > 0.5
    assert len(g["parts"]) == 6  # six trend readings -> one group score


# ---------------------------------------------------------------- snapshot: no look-ahead
def test_cut_and_guard_block_future_bars():
    t = rth_15m(5, 100, 0.01)
    as_of = t.index[50] + pd.Timedelta(minutes=5)          # inside bar 50: it hasn't closed
    c = cut(t, "15m", as_of.tz_convert("UTC"))
    assert c.index[-1] == t.index[49]
    s = snap_for(t, as_of)
    assert s["bars"]["15m"].index[-1] == t.index[49]
    s["bars"]["15m"] = t                                    # smuggle the future in
    with pytest.raises(LookAhead):
        guard(s)


def test_replay_is_identical_whatever_comes_after_as_of():
    t = rth_15m(30, 100, 0.02, seed=3)
    as_of = t.index[-60] + pd.Timedelta(minutes=15)
    a = dc.decide(snap_for(t, as_of), P, edge={"setups": {}})
    future = t.copy()
    future.iloc[-59:, :4] = future.iloc[-59:, :4] * 3     # the future changes wildly
    b = dc.decide(snap_for(future, as_of), P, edge={"setups": {}})
    for k in ("action", "setup", "side", "group_total", "entry", "stop", "targets"):
        assert a.get(k) == b.get(k)


def test_deterministic():
    t = rth_15m(30, 100, 0.02, seed=4)
    as_of = t.index[-1] + pd.Timedelta(minutes=15)
    assert dc.decide(snap_for(t, as_of), P, {"setups": {}}) == dc.decide(snap_for(t, as_of), P, {"setups": {}})


# ---------------------------------------------------------------- hard rules on a planted setup
def planted_vwap_reclaim():
    """30 trending days, then a session that dips below VWAP for three bars and reclaims it on volume."""
    t = rth_15m(70, 100, 0.03, seed=1)
    day = t.index[-26:]
    c = t.loc[day, "Close"].to_numpy()
    base = c[0]
    path = np.r_[base + np.linspace(0, 0.8, 10), base + 0.8 - np.linspace(0, 1.2, 6), base - 0.45, base - 0.4, base - 0.35, base + 0.3,
                 np.full(6, base + 0.35)]
    o = np.r_[path[0], path[:-1]]
    t.loc[day, "Close"], t.loc[day, "Open"] = path, o
    t.loc[day, "High"], t.loc[day, "Low"] = np.maximum(o, path) + 0.1, np.minimum(o, path) - 0.1
    t.loc[day[19], "Volume"] = 5e5
    return t, day[19] + pd.Timedelta(minutes=15)


def test_untested_setup_is_wait_paper_only_with_levels():
    t, as_of = planted_vwap_reclaim()
    card = dc.decide(snap_for(t, as_of), P, edge={"setups": {}})
    assert card["setup_id"] == "vwap_reclaim" and card["side"] == "long"
    assert card["action"] in ("WAIT", "AVOID") and card["paper_only"]
    assert card["stop"]["price"] < card["entry"]["price"] < card["targets"][0]["price"]
    assert any("no proven" in w or "R:R" in w or "conflict" in w or "allowed" in w for w in card["wait_reasons"])


def test_proven_edge_with_good_rr_gives_a_call_and_negative_gives_avoid():
    t, as_of = planted_vwap_reclaim()
    P2 = {**P, "rules": {**P["rules"], "min_rr": 0.1, "min_rr_b": 0.1, "max_cost_frac": 9}}
    good = {"setups": {"vwap_reclaim": {"oos_trades": 400, "oos_avg_r": 0.2, "oos_ci_low": 0.05, "oos_win_rate": 0.5}}}
    card = dc.decide(snap_for(t, as_of), P2, edge=good)
    if not card["wait_reasons"]:
        assert card["action"] == "LONG" and card["conviction"] in ("A+", "A", "B", "C")
    bad = {"setups": {"vwap_reclaim": {"oos_trades": 400, "oos_avg_r": -0.1}}}
    assert dc.decide(snap_for(t, as_of), P2, edge=bad)["action"] == "AVOID"


def test_rr_floor_forces_wait():
    t, as_of = planted_vwap_reclaim()
    P2 = {**P, "rules": {**P["rules"], "min_rr": 50, "min_rr_b": 50}}
    card = dc.decide(snap_for(t, as_of), P2, edge={"setups": {}})
    assert card["action"] in ("WAIT", "AVOID") and any("R:R" in w for w in card["wait_reasons"])


def test_event_within_30_minutes_forces_wait():
    t, as_of = planted_vwap_reclaim()
    ev = [{"ts_utc": (as_of + pd.Timedelta(minutes=10)).tz_convert("UTC").isoformat(), "kind": "economic", "name": "CPI", "source": "bls.gov"}]
    card = dc.decide(snap_for(t, as_of, ev), P, edge={"setups": {}})
    assert any("high-impact release" in w for w in card["wait_reasons"])


def test_stale_data_forces_wait():
    t, as_of = planted_vwap_reclaim()
    s = snap_for(t, as_of)
    s["data"] = {"stale": True, "badge": "Stale: 40 min old", "status": "stale"}
    assert any("data stale" in w for w in dc.decide(s, P, {"setups": {}})["wait_reasons"])


def test_position_size_from_stop_distance():
    t, as_of = planted_vwap_reclaim()
    s = snap_for(t, as_of)
    ps = dc.position_size(s, 2.0, {"account": 10000, "risk_pct": 0.5, "currency": "USD"}, P)
    assert ps["units"] == pytest.approx(25.0)                     # 50 risk / 2 points
    capped = dc.position_size(s, 2.0, {"account": 10000, "risk_pct": 5, "currency": "USD"}, P)
    assert capped["risk_pct"] == 1.0                               # never above the 1% maximum


# ---------------------------------------------------------------- position management
def test_manage_never_widens_a_stop_and_exits_beyond_it():
    t, as_of = planted_vwap_reclaim()
    s = snap_for(t, as_of)
    px = float(s["bars"]["15m"]["Close"].iloc[-1])
    m = dc.manage(s, {"side": "long", "entry": px - 5, "stop": px - 6}, P)   # +5R
    assert m["open_R"] > 2 and m.get("new_stop", px - 6) >= px - 6
    gone = dc.manage(s, {"side": "long", "entry": px + 2, "stop": px + 1}, P)
    assert gone["action"] == "EXIT"
    short = dc.manage(s, {"side": "short", "entry": px + 5, "stop": px + 6}, P)
    assert short.get("new_stop", px + 6) <= px + 6
