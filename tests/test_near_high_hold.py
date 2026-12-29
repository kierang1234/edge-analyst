"""Strategy search round 51: near_high_hold (C2's 52-week-high rule on ETFs). Signals use closes up to the signal bar only; the exit
is the open after the first later close that leaves the 3% band; fills at the next open; one position at a time."""
import numpy as np
import pandas as pd

from quantscreen.bt.wide import _near_high_hold, orders

CFG = {"entry": {"rule": "near_high_hold", "lookback": 252, "near": 0.03, "stop_atr": 5}}


def _df(n=2500, seed=3):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2005-01-03", periods=n, tz="UTC")
    c = 100 * np.exp(np.cumsum(rng.normal(0.0004, 0.012, n)))
    return pd.DataFrame({"Open": c * 1.001, "High": c * 1.01, "Low": c * 0.99, "Close": c, "Volume": 1e6}, index=idx)


def test_signals_and_exits():
    df = _df()
    od = _near_high_hold(df, CFG)
    assert len(od) > 10 and orders(df, CFG) == od
    c = df["Close"].to_numpy()
    hi = pd.Series(c).rolling(252).max().to_numpy()
    band = c >= 0.97 * hi
    for o in od:
        i, ex = o["i"], o["exit_open"] - 1
        assert band[i] and not band[i - 1] and np.isfinite(hi[i]) and o["valid_until"] == i + 1 and o["type"] == "market"
        assert not band[ex] and all(band[i + 1:ex]) and o["max_bars"] == ex - i + 2
    for a, b in zip(od, od[1:]):
        assert b["i"] >= a["exit_open"]


def test_no_look_ahead():
    df = _df()
    full = _near_high_hold(df, CFG)
    for cut in (900, 1500, 2100):
        part = _near_high_hold(df.iloc[:cut], CFG)
        closed = [o for o in full if o["exit_open"] < cut]
        assert part[:len(closed)] == closed  # trades closed before the cut are identical without the later bars
