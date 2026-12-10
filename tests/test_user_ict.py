"""Search round 32 (X3201): the user's ICT model. Orders and readings use completed bars only (truncation tests), every order follows
the written rules (bias, discount, stop floor, 2R then opposite liquidity), the daily stop works. No network, no bar store."""
import numpy as np
import pandas as pd

from research.rulebook.ctx import Ctx
from research.search import user_ict as U


def _walk(seed: int, days: int = 120) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows, px = [], 100.0
    for d in pd.bdate_range("2021-01-04", periods=days):
        t0 = pd.Timestamp(d.date()).tz_localize("America/New_York") + pd.Timedelta(hours=9, minutes=30)
        drift = rng.normal(0, 0.02)
        for k in range(78):
            o = px
            c = o + rng.normal(drift, 0.12)
            if rng.random() < 0.03:
                c = o + rng.choice([-1, 1]) * rng.uniform(0.4, 0.8)  # occasional displacement candles
            hi, lo = max(o, c) + abs(rng.normal(0, 0.05)), min(o, c) - abs(rng.normal(0, 0.05))
            rows.append((t0 + pd.Timedelta(minutes=5 * k), o, hi, lo, c, float(rng.integers(500, 1500))))
            px = c
    df = pd.DataFrame(rows, columns=["t", "Open", "High", "Low", "Close", "Volume"]).set_index("t")
    df.index = df.index.tz_convert("UTC")
    return df


def _ctx(df: pd.DataFrame, side_bias: int) -> Ctx:
    """A light Ctx with the stored-data pieces filled in from the same bars: previous-day levels, a fixed bias, a 4H range."""
    ctx = Ctx("TEST", "5m", df=df)
    ctx.df["atr_bar"] = ctx.a
    ctx.bias = np.full(ctx.n, float(side_bias))
    hi = pd.Series(ctx.h).rolling(240, min_periods=1).max().shift(1).to_numpy()
    lo = pd.Series(ctx.l).rolling(240, min_periods=1).min().shift(1).to_numpy()
    ctx.htf = {"4h": {"trend": np.full(ctx.n, float(side_bias)), "sh": hi, "sl": lo}}
    prev = None
    for s0, s1 in zip(ctx.day_start, ctx.day_end):
        ctx.days[s0] = {} if prev is None else {"PDH": prev[0], "PDL": prev[1]}
        prev = (float(ctx.h[s0:s1 + 1].max()), float(ctx.l[s0:s1 + 1].min()))
    return ctx


def _orders(df, side_bias, v=None):
    ctx = _ctx(df, side_bias)
    aux = U.aux_readings(ctx.df, None, set(), set())
    return ctx, U.orders(ctx, aux, v or U.VARIANTS["no_support"], end=pd.Timestamp("2099-01-01"))


def test_orders_follow_the_written_rules():
    total = 0
    for seed in range(8):
        for side in (1, -1):
            df = _walk(seed)
            ctx, ods = _orders(df, side)
            for od in ods:
                total += 1
                s, e, st, i = od["side"], od["entry"], od["stop"], od["i"]
                assert s == side, "trades only with the bias"
                risk = s * (e - st)
                assert risk >= 0.67 * ctx.a[i] - 1e-9, "stop floor"
                (t1, w1), (t2, w2) = od["target_prices"]
                assert abs(s * (t1 - e) - 2 * risk) < 1e-9 and w1 == 0.5 and w2 == 0.5 and s * (t2 - e) >= 2 * risk - 1e-9
                assert od["be_after_t1"] and od["type"] == "limit" and i < od["valid_until"] <= i + 6
                assert any(w[0] <= ctx.tod[i] < w[1] for w in U.WINDOWS)
                eq4 = (ctx.htf["4h"]["sh"][i] + ctx.htf["4h"]["sl"][i]) / 2
                assert s * (e - eq4) < 0, "longs in discount, shorts in premium"
                assert ctx.tod[od["exit_close_at"]] <= U.EXIT_TOD
    assert total >= 5, total


def test_no_look_ahead_in_orders():
    """Cutting every bar after a signal leaves that order's entry, stop and targets unchanged."""
    checked = 0
    for seed in range(4):
        df = _walk(seed)
        _, full = _orders(df, 1)
        for od in full[:6]:
            _, cut = _orders(df.iloc[:od["i"] + 1], 1)
            same = [x for x in cut if x["i"] == od["i"] and x["side"] == od["side"]]
            assert len(same) == 1
            for k in ("entry", "stop", "cancel_px"):
                assert abs(same[0][k] - od[k]) < 1e-9
            assert same[0]["target_prices"] == od["target_prices"]
            checked += 1
    assert checked >= 3


def test_no_look_ahead_in_readings():
    df = _walk(3, days=30)
    ctx = Ctx("TEST", "5m", df=df)
    full = U.aux_readings(ctx.df, None, set(), set())
    k = 1000
    part = U.aux_readings(Ctx("TEST", "5m", df=df.iloc[:k]).df, None, set(), set())
    for name in ("k5", "vavg20", "k1h", "k1h_prev", "chop", "rng", "cumv", "cumv_avg"):
        a, b = np.asarray(full[name][:k], float), np.asarray(part[name], float)
        assert np.allclose(a, b, equal_nan=True), name


def test_daily_stop_after_two_losses_or_two_r():
    t0 = pd.Timestamp("2021-03-01 15:00", tz="UTC")
    mk = lambda m, r: {"group": "g", "variant": "v", "fill_time": t0 + pd.Timedelta(minutes=m), "exit_time": t0 + pd.Timedelta(minutes=m + 10),
                       "net_r": r}
    t = pd.DataFrame([mk(0, -1), mk(20, -1), mk(40, 3), mk(60, 1)])
    assert list(U.daily_stop(t)["net_r"]) == [-1, -1]
    t = pd.DataFrame([mk(0, 2.5), mk(20, 1)])
    assert list(U.daily_stop(t)["net_r"]) == [2.5]  # +2R closed: done for the day
    t = pd.DataFrame([mk(0, 2.5), mk(20, 1), mk(5, -1)])
    kept = U.daily_stop(t).sort_values("fill_time")
    assert list(kept["net_r"]) == [2.5, -1, 1]  # by 20 min the closed trades sum to +1.5R: still allowed


def test_x3202_bias_readings_use_known_data_only():
    df = _walk(5)
    ctx = _ctx(df, 1)
    aux = U.aux_readings(ctx.df, None, set(), set())
    aux["close_loc"] = np.full(ctx.n, 0.8)
    v = U.VARIANTS_X3202["draw_close"]
    assert U.day_bias(ctx, aux, v, ctx.day_start[3], ctx.day_start[3] + 5, None) == 1
    s0 = ctx.day_start[3]
    lv = ctx.days[s0]
    near_high = 1 if lv["PDH"] - ctx.o[s0] < ctx.o[s0] - lv["PDL"] else -1
    if lv["PDL"] < ctx.o[s0] < lv["PDH"]:
        assert U.day_bias(ctx, aux, U.VARIANTS_X3202["draw_near"], s0, s0 + 10, None) == near_high
    # the as-written rule needs the daily and 4H to agree; daily_only does not
    t4 = -np.ones(ctx.n)
    assert U.day_bias(ctx, aux, U.VARIANTS["as_written"], s0, s0, t4) == 0
    assert U.day_bias(ctx, aux, U.VARIANTS_X3202["daily_only"], s0, s0, t4) == 1
    # orders for every reading still pass the truncation check
    for b, v in U.VARIANTS_X3202.items():
        full = U.orders(ctx, aux, v, end=pd.Timestamp("2099-01-01"))
        for od in full[:3]:
            c2 = _ctx(df.iloc[:od["i"] + 1], 1)
            a2 = U.aux_readings(c2.df, None, set(), set())
            a2["close_loc"] = np.full(c2.n, 0.8)
            assert any(x["i"] == od["i"] and abs(x["stop"] - od["stop"]) < 1e-9 for x in U.orders(c2, a2, v, end=pd.Timestamp("2099-01-01"))), b


def test_x3203_drops_only_the_discount_rule():
    """Without premium / discount, every X3201-style order is still there (same entry, stop, targets) and only orders are added."""
    for seed in range(3):
        df = _walk(seed)
        ctx = _ctx(df, 1)
        aux = U.aux_readings(ctx.df, None, set(), set())
        with_d = U.orders(ctx, aux, U.VARIANTS["no_support"], end=pd.Timestamp("2099-01-01"))
        without = U.orders(ctx, aux, {**U.VARIANTS["no_support"], "discount": False}, end=pd.Timestamp("2099-01-01"))
        key = lambda o: (o["i"], o["side"], round(o["entry"], 9), round(o["stop"], 9))
        assert {key(o) for o in with_d} <= {key(o) for o in without}
    assert all(not v["discount"] for v in U.VARIANTS_X3203.values()) and U.RUNS["X3203"]["round"] == 35


def test_x3204_market_entry_keeps_the_setup_and_fills_next_bar():
    from research.harness import sim as SIM
    total = 0
    for seed in range(4):
        df = _walk(seed)
        ctx = _ctx(df, 1)
        aux = U.aux_readings(ctx.df, None, set(), set())
        for od in U.orders(ctx, aux, {**U.VARIANTS_X3204["no_discount"], "support": False}, end=pd.Timestamp("2099-01-01")):
            total += 1
            assert od["type"] == "market" and od["valid_until"] == od["i"] + 1 and "cancel_px" not in od
            px = ctx.c[od["i"]]
            risk = od["side"] * (px - od["stop"])
            assert risk >= 0.67 * ctx.a[od["i"]] - 1e-9 and abs(od["target_prices"][0][0] - (px + od["side"] * 2 * risk)) < 1e-9
            rows = SIM.run(ctx.df, [od], "QQQ", delay=0, atr_col="atr_bar")
            if rows:
                assert rows[0]["fill_i"] == od["i"] + 1 and abs(rows[0]["fill"] - ctx.o[od["i"] + 1]) < 1e-9
    assert total >= 3
    assert U.RUNS["X3204"]["groups"] == ("index_commodity_cfds",)
