"""Strategy search round 48: dip_hold. Signals use closes up to the signal bar only (200-day average, RSI(2)); the recovery exit
uses each later bar's own close against highs before it; fills are at the next open and one position is held at a time."""
import numpy as np
import pandas as pd

from quantscreen.bt.wide import _dip_hold, _rsi_wilder, orders

CFG = {"entry": {"rule": "dip_hold", "rsi2_below": 10, "stop_atr": 4, "exit_high_days": 10, "max_days": 40}}


def _df(n=1500, seed=7):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2010-01-04", periods=n, tz="UTC")
    c = 100 * np.exp(np.cumsum(rng.normal(0.0006, 0.012, n)))
    return pd.DataFrame({"Open": c * 1.001, "High": c * 1.01, "Low": c * 0.99, "Close": c, "Volume": 1e6}, index=idx)


def test_signals_and_exits():
    df = _df()
    od = _dip_hold(df, CFG)
    assert len(od) > 10 and orders(df, CFG) == od
    c, h = df["Close"].to_numpy(), df["High"].to_numpy()
    sma = df["Close"].rolling(200).mean().to_numpy()
    r2 = _rsi_wilder(c, 2)
    ends = []
    for o in od:
        i = o["i"]
        assert c[i] > sma[i] and r2[i] < 10 and o["side"] == 1 and o["type"] == "market" and o["valid_until"] == i + 1
        assert o["max_bars"] == 40
        if "exit_open" in o:
            k = o["exit_open"] - 1
            assert c[k] > h[k - 10:k].max() and k + 1 <= i + 40
            assert not any(c[j] > h[j - 10:j].max() for j in range(i + 1, k))
            ends.append((i, o["exit_open"]))
        else:
            ends.append((i, i + 40))
    for (a, ea), (b, _) in zip(ends, ends[1:]):
        assert b > ea


def test_no_look_ahead():
    df = _df()
    full = _dip_hold(df, CFG)
    cut = 900
    d2 = df.copy()
    d2.iloc[cut + 1:, :4] = d2.iloc[cut + 1:, :4].to_numpy() * 0.6
    alt = _dip_hold(d2, CFG)
    early = lambda xs: [(o["i"], round(o["stop_dist"], 9)) for o in xs if o["i"] <= cut - 45]
    assert early(full) == early(alt) and len(early(full)) > 5
