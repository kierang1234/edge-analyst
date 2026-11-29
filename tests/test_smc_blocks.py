"""Rulebook building blocks (quantscreen/engine/smc, docs/strategy-rulebook.md Part B). No network."""
import numpy as np
import pandas as pd

from quantscreen.engine import smc as S


def arr(*rows):
    a = np.array(rows, float)
    return a[:, 0], a[:, 1], a[:, 2], a[:, 3]


def test_swing_needs_two_strictly_lower_each_side_and_is_known_two_bars_later():
    h = np.array([1, 2, 5, 3, 2, 2, 2], float)
    l = h - 1
    sh, _ = S.swing_points(h, l, 2)
    assert sh.tolist() == [False, False, True, False, False, False, False]
    cs = S.confirmed_swings(h, l, 2)
    assert np.isnan(cs["sh"][3]) and cs["sh"][4] == 5 and cs["sh_i"][4] == 2  # confirmed at bar 4 (2 right-hand candles closed)
    h2 = np.array([1, 2, 5, 5, 2, 1, 1], float)
    assert not S.swing_points(h2, h2 - 1, 2)[0].any()  # a tie is not "higher than"


def test_bos_needs_a_close_not_a_wick_and_labels_choch():
    # swing high 10 at bar 2 (confirmed bar 4); bar 5 wicks above (no BOS); bar 6 closes above (BOS)
    o = np.array([8, 9, 9.5, 9, 8.5, 8.8, 9.0, 9.5, 9, 8, 7, 6.5, 6.6], float)
    h = np.array([8.5, 9.5, 10, 9.5, 9, 10.5, 11, 10, 9.5, 8.5, 7.5, 7, 7], float)
    l = np.array([7.5, 8.5, 9, 8.5, 8, 8.5, 8.8, 9, 8, 7, 6, 6, 6.2], float)
    c = np.array([8.2, 9.2, 9.6, 8.8, 8.6, 9.6, 10.8, 9.6, 8.2, 7.2, 6.5, 6.6, 6.9], float)
    ev = S.bos_events(o, h, l, c, a=np.full(len(c), 1.0))
    ups = [e for e in ev if e.side > 0]
    assert ups and ups[0].i == 6 and ups[0].level == 10
    downs = [e for e in ev if e.side < 0]
    assert downs and downs[0].kind == "CHoCH"


def test_fvg_size_fill_and_inversion():
    h = np.array([10, 12, 13, 12.5, 11, 10.5], float)
    l = np.array([9, 10, 11, 11.2, 9.5, 9.0], float)
    c = np.array([9.5, 11.8, 12.8, 11.5, 9.6, 9.2], float)
    z = [g for g in S.fvgs(h, l, c, a=np.full(6, 1.0)) if g.side > 0][0]
    assert (z.bot, z.top, z.born) == (10, 11, 2) and z.mid == 10.5
    assert z.meta["filled"] == 4 and z.meta["inverted"] == 4 and not z.alive(4) and z.alive(3)
    iz = S.ifvgs([z], c)[0]
    assert iz.side == -1 and iz.born == 4
    assert S.fvgs(h, l, c, a=np.full(6, 100.0)) == [] or all(g.side < 0 for g in S.fvgs(h, l, c, a=np.full(6, 100.0)))  # too small vs ATR


def test_sweep_vs_run():
    a = np.full(10, 1.0)
    h = np.full(10, 11.0)
    l = np.array([10, 10, 9.9, 9.97, 10, 10, 10, 10, 10, 10], float)
    c = np.array([10.5, 10.4, 9.92, 10.1, 10.5, 10.5, 10.5, 10.5, 10.5, 10.5], float)
    s = S.sweep_after(10.0, 1, h, l, c, a, 0, 9)  # bar 2 pierces by 0.1 (>= 0.05 ATR), bar 3 closes back above within 3 candles
    assert s and s["pierce"] == 2 and s["close_back"] == 3 and s["extreme"] == 9.9
    c2 = np.array([10.5, 10.4, 9.92, 9.5, 9.0, 8.5, 8, 8, 8, 8], float)
    l2 = np.minimum(l, c2 - 0.1)
    assert S.sweep_after(10.0, 1, h, l2, c2, a, 0, 9) is None  # closed beyond and kept going: a run, not a sweep
    l3 = l.copy()
    l3[2] = 9.98  # only 0.02 ATR beyond: not a sweep
    assert S.sweep_after(10.0, 1, h, l3, c, a, 0, 2) is None


def test_pressure_candle_and_eq_and_golden_zone():
    o, h, l, c = arr((10, 11, 9.9, 10.9), (10, 11, 9, 10.2))
    assert S.pressure_candle(o, h, l, c, 1).tolist() == [True, False]
    assert S.in_discount(4.0, 0, 10, 1) and not S.in_discount(6.0, 0, 10, 1) and S.in_discount(6.0, 0, 10, -1)
    top, bot = S.golden_zone(0, 100, 1)
    assert round(top, 6) == 38.2 and round(bot, 6) == 21.0


def test_equal_levels_within_a_tenth_atr():
    assert S.equal_levels([100.0, 100.05, 103.0], a=1.0) == [[100.0, 100.05]]
    assert S.equal_levels([100.0, 100.2], a=1.0) == []


def test_smt():
    assert S.smt(10, 9, 20, 21, 1)       # A lower low, B higher low: bullish SMT
    assert not S.smt(10, 9, 20, 19, 1)   # both lower lows: none
    assert S.smt(10, 11, 20, 19, -1)     # highs: A higher high, B lower high


def test_sessions_follow_new_york_time_through_the_clock_change_gap():
    # 9 Mar 2026: the US is on summer time, Europe isn't yet (gap 4 h). 09:30 ET = 13:30 UTC = 13:30 Dublin.
    t = pd.DatetimeIndex(["2026-03-09 13:30", "2026-03-09 07:00", "2026-03-09 00:30", "2026-01-12 14:30"], tz="UTC")
    s = S.session_of(t)
    assert list(s) == ["ny_am", "london", "asia", "ny_am"]
    assert t[0].tz_convert("Europe/Dublin").hour == 13
    td = S.trading_day(t)
    assert pd.Timestamp(td[2]) == pd.Timestamp("2026-03-09")  # 20:30 ET on 8 Mar belongs to 9 Mar's day


def test_daily_bias_line_chart():
    up = pd.Series([1, 2, 3, 2.5, 2.4, 3.5, 3.2, 3.1, 4.2, 4.5], index=pd.date_range("2026-01-01", periods=10))
    assert S.daily_bias(up).iloc[-1] == 1
    assert S.daily_bias(-up).iloc[-1] == -1


def test_accumulation_range():
    h = np.r_[np.full(8, 10.4), 12.0]
    l = np.r_[np.full(8, 10.0), 10.0]
    a = np.full(9, 1.0)
    acc = S.accumulation(h, l, a, 7)
    assert acc and acc[0] == 0 and acc[1] == 7
    assert S.accumulation(h, l, a, 8) is None  # the wide last candle breaks the 1-ATR range


def _walk(n=600, seed=3):
    rng = np.random.default_rng(seed)
    c = 100 + np.cumsum(rng.normal(0, 0.3, n))
    o = np.r_[100, c[:-1]]
    h = np.maximum(o, c) + np.abs(rng.normal(0, 0.15, n))
    l = np.minimum(o, c) - np.abs(rng.normal(0, 0.15, n))
    return o, h, l, c


def test_no_look_ahead_cutting_the_future_changes_nothing_already_known():
    o, h, l, c = _walk()
    k = 400
    full_ev = [(e.i, e.side, e.level, e.kind) for e in S.bos_events(o, h, l, c) if e.i < k]
    cut_ev = [(e.i, e.side, e.level, e.kind) for e in S.bos_events(o[:k], h[:k], l[:k], c[:k])]
    assert full_ev == cut_ev
    cs_full, cs_cut = S.confirmed_swings(h, l), S.confirmed_swings(h[:k], l[:k])
    assert np.array_equal(cs_full["sh"][:k], cs_cut["sh"], equal_nan=True)
    zf = {(z.side, z.born, z.top, z.bot) for z in S.fvgs(h, l, c) if z.born < k}
    zc = {(z.side, z.born, z.top, z.bot) for z in S.fvgs(h[:k], l[:k], c[:k])}
    assert zf == zc
    # zone state at bar i only depends on bars up to i
    for z in S.fvgs(h, l, c):
        if z.born < k - 1:
            zc2 = next(x for x in S.fvgs(h[:k], l[:k], c[:k]) if x.born == z.born and x.side == z.side)
            assert z.alive(k - 1) == zc2.alive(k - 1)


def test_order_block_is_the_last_opposite_candle_and_dies_on_a_close_through():
    o, h, l, c = _walk(800, 5)
    ev = S.bos_events(o, h, l, c)
    zs = [S.order_block(o, h, l, c, e) for e in ev]
    zs = [z for z in zs if z]
    assert zs
    for z in zs:
        j = z.src
        assert (c[j] < o[j]) if z.side > 0 else (c[j] > o[j])
        if z.dead >= 0:
            assert (c[z.dead] < z.bot) if z.side > 0 else (c[z.dead] > z.top)
    bbs = S.breaker_blocks(zs, ev, c)
    assert all(b.side == -next(z for z in zs if z.src == b.src).side for b in bbs)


def test_checklist_u17_steps_and_plan_on_synthetic_candles():
    from quantscreen.engine.smc.checklist import check
    idx = pd.date_range("2026-03-10 13:30", periods=60, freq="5min", tz="UTC")  # 09:30 ET on (US summer time)
    c = np.r_[np.full(3, 100.0), np.linspace(100.2, 103, 57)]
    df = pd.DataFrame({"Open": c - 0.05, "High": c + 0.2, "Low": c - 0.2, "Close": c, "Volume": 1.0}, index=idx)
    pre = pd.DataFrame({"Open": 100.0, "High": 100.3, "Low": 99.7, "Close": 100.0, "Volume": 1.0},
                       index=pd.date_range("2026-03-09 13:30", periods=80, freq="5min", tz="UTC"))
    r = check("US100", "U17", frames={"5m": pd.concat([pre, df]), "1d": None, "partner": None})
    keys = {s["key"]: s["ok"] for s in r["steps"]}
    assert keys["range"] and keys["breakout"] and r["plan"]["side"] == "long" and r["plan"]["rr_t2"] == 2.0
    assert r["verdict"].startswith("No trade")  # a replay outside the live session never says "take it"


def test_chart_overlay_endpoint_returns_live_rulebook_blocks():
    from fastapi.testclient import TestClient

    from app.server import app
    o, h, l, c = _walk(300, 9)
    t0 = 1_760_000_000
    bars = [{"t": t0 + 900 * k, "o": o[k], "h": h[k], "l": l[k], "c": c[k]} for k in range(300)]
    r = TestClient(app).post("/api/smc/rulebook", json={"bars": bars})
    z = r.json()
    assert r.status_code == 200 and z["ok"] and "FVG" in z["defs"] and "Sweep" in z["defs"]
    for k in ("fvg", "ob", "ifvg", "bb", "bpr", "marks", "levels"):
        assert isinstance(z[k], list)
    assert all(m["kind"] in ("BOS", "CHoCH", "Sweep") for m in z["marks"])
    assert TestClient(app).post("/api/smc/rulebook", json={"bars": [{"t": 1}]}).status_code == 400
