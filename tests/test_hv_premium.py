"""Strategy search round 47: hv_premium. The signal is a 50-session volume high from volumes up to the signal bar only; later bars
never change an earlier order; fills are at the next open and one position is held at a time."""
import numpy as np
import pandas as pd

from quantscreen.bt.wide import _hv_premium, orders

CFG = {"entry": {"rule": "hv_premium", "lookback": 50, "hold": 20, "stop_atr": 5}}


def _df(n=1500, seed=5):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2012-01-02", periods=n, tz="UTC")
    c = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.015, n)))
    v = np.exp(rng.normal(14, 0.5, n))
    return pd.DataFrame({"Open": c * 1.001, "High": c * 1.02, "Low": c * 0.98, "Close": c, "Volume": v}, index=idx)


def test_signals_are_volume_highs_one_at_a_time():
    df = _df()
    od = _hv_premium(df, CFG)
    assert len(od) > 10 and orders(df, CFG) == od
    v, c = df["Volume"].to_numpy(), df["Close"].to_numpy()
    for o in od:
        i = o["i"]
        assert v[i] > v[i - 49:i].max()
        assert o["type"] == "market" and o["valid_until"] == i + 1 and o["max_bars"] == 21 and o["side"] == 1
        assert o["flags"]["up_day"] == (c[i] > c[i - 1])
    for a, b in zip(od, od[1:]):
        assert b["i"] > a["i"] + 1 + 20


def test_no_look_ahead():
    df = _df()
    full = _hv_premium(df, CFG)
    cut = 900
    d2 = df.copy()
    d2.iloc[cut + 1:, :4] = d2.iloc[cut + 1:, :4].to_numpy() * 1.7
    d2.iloc[cut + 1:, 4] = d2.iloc[cut + 1:, 4].to_numpy() * 9.0
    alt = _hv_premium(d2, CFG)
    early = lambda xs: [(o["i"], round(o["stop_dist"], 9), o["flags"]) for o in xs if o["i"] <= cut]
    assert early(full) == early(alt) and len(early(full)) > 5


def test_zero_volume_window_is_skipped():
    df = _df()
    df.iloc[300:310, 4] = 0.0
    od = _hv_premium(df, CFG)
    assert not any(301 <= o["i"] <= 359 for o in od)
