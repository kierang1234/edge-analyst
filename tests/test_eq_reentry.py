"""Search round 31 (X3101): missed-move re-entry. No look-ahead, invariants of every order, and the mirror for shorts. No network."""
import numpy as np
import pandas as pd

from quantscreen.bt.eq_reentry import orders
from quantscreen.bt.run import load_config

CFG = load_config("setups/intraday/user_eq_reentry_15m.json")


def _walk(seed: int, days: int = 150) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows, px = [], 100.0
    for d in pd.bdate_range("2023-01-02", periods=days):
        t0 = pd.Timestamp(d.date()).tz_localize("America/New_York") + pd.Timedelta(hours=9, minutes=30)
        for k in range(26):
            o = px
            c = o + rng.normal(0, 0.35) + 0.08 * np.sin(k / 4 + seed)
            hi, lo = max(o, c) + abs(rng.normal(0, 0.15)), min(o, c) - abs(rng.normal(0, 0.15))
            rows.append((t0 + pd.Timedelta(minutes=15 * k), o, hi, lo, c))
            px = c
    df = pd.DataFrame(rows, columns=["t", "Open", "High", "Low", "Close"]).set_index("t")
    df.index = df.index.tz_convert("UTC")
    df["Volume"] = 1000.0
    return df


def _all(seeds=range(12)):
    return [(_walk(s), s) for s in seeds]


def test_finds_orders_and_each_is_consistent():
    total = 0
    for df, _ in _all():
        c = df["Close"].to_numpy()
        for od in orders(df, CFG):
            total += 1
            j, sgn = od["i"], od["side"]
            assert od["type"] == "market" and od["valid_until"] == j + 1
            assert sgn * (c[j] - od["stop"]) > 0, "stop on the wrong side"
            risk = max(sgn * (c[j] - od["stop"]), 0.5 * od["atr"])
            assert sgn * (od["liq_px"] - c[j]) >= CFG["entry"]["min_r_to_liq"] * risk - 1e-9, "liquidity under 1R away"
            ny = df.index[j].tz_convert("America/New_York")
            assert ny.hour * 60 + ny.minute <= 15 * 60
            assert set(od["flags"]) == {"ifvg", "deep"}
    assert total >= 5, f"the random walks should give a few setups, got {total}"


def test_no_look_ahead_truncating_after_the_signal_changes_nothing():
    """An order at bar j must come out the same when every bar after j is deleted."""
    checked = 0
    for df, _ in _all(range(6)):
        for od in orders(df, CFG):
            cut = orders(df.iloc[:od["i"] + 1], CFG)
            same = [x for x in cut if x["i"] == od["i"] and x["side"] == od["side"]]
            assert len(same) == 1
            for k in ("stop", "liq_px", "atr"):
                assert abs(same[0][k] - od[k]) < 1e-9
            assert same[0]["flags"] == od["flags"]
            checked += 1
    assert checked >= 3


def test_future_bars_never_add_or_remove_earlier_signals():
    for df, _ in _all(range(6)):
        full = {(o["i"], o["side"]) for o in orders(df, CFG)}
        cut_at = len(df) * 2 // 3
        part = {(o["i"], o["side"]) for o in orders(df.iloc[:cut_at], CFG)}
        assert {x for x in full if x[0] < cut_at - 1} == {x for x in part if x[0] < cut_at - 1}


def test_shorts_are_the_mirror_of_longs():
    df, _ = _all(range(1))[0]
    m = df.copy()
    m["Open"], m["Close"], m["High"], m["Low"] = 200 - df["Open"], 200 - df["Close"], 200 - df["Low"], 200 - df["High"]
    longs = sorted((o["i"], round(o["stop"], 9)) for o in orders(df, CFG) if o["side"] == 1)
    shorts = sorted((o["i"], round(200 - o["stop"], 9)) for o in orders(m, CFG) if o["side"] == -1)
    assert longs == shorts
