import json

import numpy as np
import pandas as pd
import pytest

from quantscreen.bt import registry, split
from quantscreen.bt.baselines import random_entries
from quantscreen.bt.engine import run_orders
from quantscreen.bt.rules import day_info, failed_breakout, orb, orders_for, session_vwap
from quantscreen.data.base import check_bars
from quantscreen.data.store import BarStore
from quantscreen.journal.settle import settle_plan

UTC = "UTC"


def walk(n=400, seed=0, start="2026-03-02 14:30", freq="15min"):
    rng = np.random.default_rng(seed)
    c = 100 + rng.normal(0, 0.4, n).cumsum()
    o = np.r_[c[0], c[:-1]] + rng.normal(0, 0.1, n)
    h = np.maximum(o, c) + rng.uniform(0, 0.5, n)
    l = np.minimum(o, c) - rng.uniform(0, 0.5, n)
    idx = pd.date_range(start, periods=n, freq=freq, tz=UTC)
    return pd.DataFrame({"Open": o, "High": h, "Low": l, "Close": c, "Volume": 1000.0}, index=idx)


def day(rows, date="2026-03-03", tf_min=15):
    """Regular-session bars from 09:30 New York for a list of (o, h, l, c)."""
    idx = pd.date_range(pd.Timestamp(f"{date} 09:30", tz="America/New_York"), periods=len(rows), freq=f"{tf_min}min").tz_convert(UTC)
    return pd.DataFrame(rows, columns=["Open", "High", "Low", "Close"], index=idx, dtype=float).assign(Volume=1000.0)


# ---------------------------------------------------------------- engine = journal settlement
def test_engine_matches_journal_settlement_on_random_plans():
    rng = np.random.default_rng(1)
    df = walk(600)
    o = df["Open"].to_numpy()
    checked = 0
    for k in range(200):
        i = int(rng.integers(5, 450))
        sgn = int(rng.choice([1, -1]))
        typ = str(rng.choice(["stop", "limit", "market"]))
        ref = o[i + 1] if typ == "market" else df["Close"].iloc[i] + sgn * rng.uniform(-1, 1) * (1 if typ == "stop" else -1)
        if typ == "stop":
            ref = df["Close"].iloc[i] + sgn * abs(rng.uniform(0.1, 1.5))
        if typ == "limit":
            ref = df["Close"].iloc[i] - sgn * abs(rng.uniform(0.1, 1.5))
        risk, rr, win, hold = rng.uniform(0.3, 2.0), float(rng.choice([1, 1.5, 2, 3])), int(rng.integers(1, 8)), int(rng.integers(2, 30))
        stop, tp = ref - sgn * risk, ref + sgn * rr * risk
        plan = {"created_utc": int(df.index[i + 1].timestamp()), "settle_tf": "15m", "direction": "long" if sgn > 0 else "short",
                "entry_type": typ, "entry": ref, "stop": stop, "tp1": tp, "cost_points": 0.0,
                "trigger_window_bars": win, "max_hold_bars": hold}
        j = settle_plan(plan, df)
        order = {"i": i, "side": sgn, "type": typ, "entry": ref, "stop": stop, "valid_until": i + win, "max_bars": hold}
        t = run_orders(df, [order], [{"r": rr, "size": 1.0}])
        if j is None:
            continue
        if j["exit_reason"] == "not_triggered":
            assert not t, k
            continue
        assert t, k
        t = t[0]
        assert t["fill"] == pytest.approx(j["fill_price"])
        assert t["exit_reason"] == j["exit_reason"]
        assert t["gross_r"] == pytest.approx(j["gross_r"], abs=1e-3)
        checked += 1
    assert checked > 100


# ---------------------------------------------------------------- exits and costs
def test_two_targets():
    df = day([[100, 100.2, 99.9, 100.1], [100.1, 102.5, 100.0, 102.4], [102, 102.2, 101.5, 102]])
    tg = [{"r": 1, "size": 0.5}, {"r": 2, "size": 0.5}]
    t = run_orders(df, [{"i": 0, "side": 1, "type": "stop", "entry": 100.2, "stop": 99.2, "valid_until": 2}], tg)[0]
    assert t["gross_r"] == pytest.approx(0.5 * 1 + 0.5 * 2)  # filled 100.2, both targets in bar 1
    df2 = day([[100, 100.2, 99.9, 100.1], [100.1, 101.3, 100.0, 101.0], [101, 101.1, 99.0, 99.1]])
    t2 = run_orders(df2, [{"i": 0, "side": 1, "type": "stop", "entry": 100.2, "stop": 99.2, "valid_until": 2}], tg)[0]
    assert t2["gross_r"] == pytest.approx(0.5 * 1 - 0.5 * 1) and t2["exit_reason"] == "stop"


def test_session_close_exit():
    rows = [[100, 100.3, 99.8, 100]] * 26
    df = day(rows)
    d = day_info(df)
    t = run_orders(df, [{"i": 20, "side": 1, "type": "market", "stop_dist": 5, "valid_until": 21, "exit_by": int(d["last"][20])}],
                   [{"r": 3, "size": 1}])[0]
    assert t["exit_reason"] == "session_close"
    assert t["exit_time"].tz_convert("America/New_York").strftime("%H:%M") == "15:45"


def test_overnight_nights_and_cost():
    idx = pd.date_range("2026-10-05", periods=6, freq="B", tz=UTC)  # Mon..Mon
    df = pd.DataFrame({"Open": 100.0, "High": 100.5, "Low": 99.5, "Close": 100.0, "Volume": 1.0}, index=idx)
    t = run_orders(df, [{"i": 0, "side": 1, "type": "market", "stop_dist": 5, "valid_until": 1, "max_bars": 4}],
                   [{"r": 3, "size": 1}], symbol="QQQ", profiles=("shares", "us100_cfd_est"), daily=True)[0]
    assert t["nights"] == 3  # in Tue, out at Fri's close
    from quantscreen.bt.costs import CFD_OVERNIGHT_ASSUMED, US100_PER_QQQ
    from quantscreen.data.costs import cost_row
    spread = (cost_row("US100")["round_trip"] or 0) / US100_PER_QQQ
    pct = cost_row("US100")["overnight_long"]
    pct = pct if pct is not None else CFD_OVERNIGHT_ASSUMED["long"]  # Trading 212's published fee when the table has it (22 Nov 2026)
    expect = (spread + 100 * pct / 100 / 365 * 3) / 5
    assert t["gross_r"] - t["net_r_us100_cfd_est"] == pytest.approx(expect)


# ---------------------------------------------------------------- rules
def test_orb_hand_made_day():
    cfg = {"timeframe": "15m", "direction": "both", "entry": {"range_minutes": 30, "valid_until": "12:00", "min_range_pct": 0.1},
           "exit": {"session_close": True}}
    rows = [[100, 101, 99.5, 100.5], [100.5, 100.8, 99.8, 100.2],   # range 99.5 - 101
            [100.2, 100.9, 100.0, 100.6], [100.6, 101.4, 100.5, 101.3],  # bar 3 breaks 101
            [101.3, 102.6, 101.2, 102.5]] + [[102.5, 102.6, 102.3, 102.4]] * 21
    df = day(rows)
    od = orb(df, cfg)
    assert len(od) == 1 and od[0]["i"] == 1 and od[0]["entry_long"] == 101 and od[0]["stop_long"] == 99.5
    t = run_orders(df, od, [{"r": 1, "size": 0.5}, {"r": 2, "size": 0.5}])[0]
    # filled at 101 on bar 3; risk 1.5; TP1 102.5 hit on bar 4 (high 102.6); TP2 104 never; flat at the close 102.4
    assert t["fill_i"] == 3 and t["side"] == "long"
    assert t["gross_r"] == pytest.approx(0.5 * 1 + 0.5 * (102.4 - 101) / 1.5)
    assert t["exit_reason"] == "tp1+session_close"


def test_vwap_matches_hand_calculation():
    df = day([[10, 11, 9, 10], [10, 12, 10, 11]]).assign(Volume=[100.0, 300.0])
    v = session_vwap(df, day_info(df))
    assert v[0] == pytest.approx(10)
    assert v[1] == pytest.approx((10 * 100 + 11 * 300) / 400)


def test_failed_breakout_needs_the_close_back_inside():
    cfg = {"timeframe": "15m", "direction": "short", "entry": {"within_bars": 2, "window": ["09:30", "15:30"]},
           "stop": {"atr_buffer": 0.0}, "exit": {"session_close": True}}
    prior = day([[100, 101, 99, 100]] * 26, "2026-03-02")
    today = day([[100, 100.5, 99.8, 100.2]] * 16 + [[100.4, 101.5, 100.3, 101.3], [101.3, 101.6, 101.0, 101.4],
                                                     [101.4, 101.5, 100.5, 100.6]] + [[100.6, 100.7, 100.4, 100.5]] * 7)
    df = pd.concat([prior, today])
    od = failed_breakout(df, cfg)
    assert len(od) == 1
    i = od[0]["i"]
    assert df["Close"].iloc[i] == 100.6 and od[0]["side"] == -1 and od[0]["stop"] == pytest.approx(101.6)


def test_rules_do_not_look_ahead(sessions):
    base = check_bars(sessions(30, seed=3)).assign(Session="regular")
    for rule, tf, extra in [("orb", "15m", {"range_minutes": 30, "valid_until": "12:00", "min_range_pct": 0.0}),
                            ("vwap_pullback", "15m", {"trend_bars": 4, "window": ["10:30", "14:30"]}),
                            ("failed_breakout", "15m", {"within_bars": 2, "window": ["10:00", "15:00"]}),
                            ("stochrsi_vol", "15m", {"rsi": 14, "stoch": 14, "k": 3, "d": 3, "low": 20, "high": 80, "ema": 50, "min_slot_rvol": 0.5})]:
        cfg = {"timeframe": tf, "direction": "both", "entry": {"rule": rule, **extra}, "stop": {"atr_buffer": 0.25, "atr_mult": 1.5},
               "exit": {"session_close": True, "max_bars": 16}}
        cut = len(base) // 2
        changed = base.copy()
        changed.iloc[cut:, :4] *= 1.07
        a = [o for o in orders_for(base, cfg) if o["i"] < cut]
        b = [o for o in orders_for(changed, cfg) if o["i"] < cut]
        assert json.dumps(a, default=float, sort_keys=True) == json.dumps(b, default=float, sort_keys=True), rule


# ---------------------------------------------------------------- holdout, baseline, registry
def test_holdout_split(tmp_path, monkeypatch):
    store = BarStore(tmp_path / "b.db")
    idx = pd.bdate_range("2020-01-01", periods=1000, tz=UTC)
    store.write("yahoo", "QQQ", "1d", pd.DataFrame({"Open": 1.0, "High": 1.0, "Low": 1.0, "Close": 1.0, "Volume": 1.0}, index=idx))
    monkeypatch.setattr(split, "HOLDOUT_FILE", tmp_path / "holdout.json")
    cut = split.holdout_start("1d", store)
    assert idx[0] + (idx[-1] - idx[0]) * 0.69 < cut < idx[0] + (idx[-1] - idx[0]) * 0.71
    dev = split.load_dev("QQQ", "1d", store)
    assert dev.index[-1] < cut and len(dev) < 1000
    with pytest.raises(split.HoldoutError):
        split.load_dev("QQQ", "1d", store, end=cut)
    assert split.holdout_start("1d", store) == cut  # fixed once set


def test_random_baseline_is_repeatable(sessions):
    df = check_bars(sessions(40, seed=5)).assign(Session="regular")
    cfg = {"timeframe": "15m", "direction": "both", "entry": {"rule": "vwap_pullback", "trend_bars": 4, "window": ["10:30", "14:30"]},
           "stop": {"atr_buffer": 0.25}, "targets": [{"r": 1, "size": 1}], "exit": {"session_close": True}, "costs": ["shares"]}
    trades = pd.DataFrame([{"symbol": "QQQ", "side": "long", "risk_atr": 1.0}] * 10)
    a = random_entries({"QQQ": df}, cfg, trades, reps=5, seed=1)
    b = random_entries({"QQQ": df}, cfg, trades, reps=5, seed=1)
    assert a["reps"] == 5 and a["gross_dist"] == b["gross_dist"]


def test_registry_new_hash_on_change(tmp_path):
    p = tmp_path / "r.csv"
    cfg = {"id": "x", "timeframe": "1d", "universe": "u", "entry": {"a": 1}, "stop": {}, "targets": [], "exit": {}, "version": 1}
    registry.register(cfg, {}, p)
    registry.register(cfg, {}, p)
    assert registry.variants_tried("x", p) == 1
    registry.register({**cfg, "entry": {"a": 2}}, {}, p)
    assert registry.variants_tried("x", p) == 2


def test_half_day_bars_after_13_are_not_regular():
    from quantscreen.data.sessions import label_sessions
    i = pd.DatetimeIndex([pd.Timestamp(f"2024-11-29 {t}", tz="America/New_York") for t in ("12:30", "13:00", "15:00")])
    assert list(label_sessions(i, "1h")) == ["regular", "post", "post"]
    normal = pd.DatetimeIndex([pd.Timestamp("2024-11-27 15:00", tz="America/New_York")])
    assert label_sessions(normal, "1h")[0] == "regular"


def test_oco_triggering_both_sides_counts_as_a_loss():
    df = day([[100, 101, 99, 100], [100, 102, 98, 100]])
    od = [{"i": 0, "type": "oco", "entry_long": 101, "entry_short": 99, "stop_long": 99, "stop_short": 101, "valid_until": 1}]
    t = run_orders(df, od, [{"r": 1, "size": 1}])[0]
    assert t["exit_reason"] == "oco_both_sides" and t["gross_r"] == -1.0 and t["net_r_shares"] < -1.0


def test_pre_decimal_costs_are_wider():
    from quantscreen.bt.costs import trade_cost
    assert trade_cost("shares", "AAPL", 100, 0, 1, pd.Timestamp("2000-06-01")) == pytest.approx(0.30)
    from quantscreen.data.costs import round_trip
    assert trade_cost("shares", "AAPL", 100, 0, 1, pd.Timestamp("2010-06-01")) == pytest.approx(round_trip("AAPL", 100))  # the cost table's stock row
