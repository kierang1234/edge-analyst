"""Strategy search round 52: halloween (N4's frozen rule on equity ETFs). Signal = the last October session, fill at the first November
open, out at the close of the last April session; the trend flag uses closes up to the signal bar only."""
import numpy as np
import pandas as pd

from quantscreen.bt.wide import _halloween, orders

CFG = {"entry": {"rule": "halloween", "stop_atr": 5}}


def _df(n=3000, seed=5):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2005-01-03", periods=n, tz="UTC")
    c = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.012, n)))
    return pd.DataFrame({"Open": c * 1.001, "High": c * 1.01, "Low": c * 0.99, "Close": c, "Volume": 1e6}, index=idx)


def test_dates_and_exits():
    df = _df()
    od = _halloween(df, CFG)
    assert len(od) >= 10 and orders(df, CFG) == od
    d = df.index
    for o in od:
        i = o["i"]
        assert d[i].month == 10 and d[i + 1].month == 11 and o["valid_until"] == i + 1 and o["type"] == "market"
        end = i + o["max_bars"]  # engine: fill bar i+1, time exit at the close of bar (i+1) + max_bars - 1
        assert d[end].month == 4 and d[end + 1].month == 5
        sma = df["Close"].iloc[i - 199:i + 1].mean() if i >= 199 else np.nan
        assert o["flags"]["trend"] == bool(np.isfinite(sma) and df["Close"].iloc[i] > sma)


def test_no_look_ahead():
    df = _df()
    full = _halloween(df, CFG)
    for cut in (1000, 1800, 2600):
        part = _halloween(df.iloc[:cut], CFG)
        closed = [o for o in full if o["i"] + o["max_bars"] + 1 < cut]
        assert part[:len(closed)] == closed
        assert all(o["i"] + o["max_bars"] < cut for o in part)  # never a trade whose April close is missing
