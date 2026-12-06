"""Strategy search round 21: rotation_b3 (B3's frozen rule on a peer set). No look-ahead, month-end signals, open exits."""
import numpy as np
import pandas as pd

from quantscreen.bt.wide import _rotation_b3

CFG = {"entry": {"rule": "rotation_b3", "top": 1, "peers": ["A", "B", "C"]}}


def _frames(n=900, seed=1):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2010-01-01", periods=n, tz="UTC")
    closes = pd.DataFrame({s: 100 * np.exp(np.cumsum(rng.normal(d, 0.01, n))) for s, d in (("A", 0.0008), ("B", 0.0004), ("C", -0.0002))}, index=idx)
    return closes


def _df(closes, sym):
    c = closes[sym]
    df = pd.DataFrame({"Open": c.shift(1).fillna(c.iloc[0]), "High": c * 1.005, "Low": c * 0.995, "Close": c}, index=closes.index)
    df.attrs.update(symbol=sym)
    return df


def test_signals_on_month_ends_and_exit_at_next_open():
    closes = _frames()
    for sym in "ABC":
        df = _df(closes, sym)
        for od in _rotation_b3(df, {**CFG, "_peer_closes": closes}):
            t = df.index[od["i"]]
            assert t.month != df.index[od["i"] + 1].month  # signal on a month's last bar, filled the next month
            if od.get("exit_open") is not None:
                assert df.index[od["exit_open"] - 1].month != df.index[od["exit_open"]].month
                assert od["exit_open"] > od["i"] + 1


def test_no_look_ahead():
    closes = _frames()
    cut = 700
    for sym in "ABC":
        full = _rotation_b3(_df(closes, sym), {**CFG, "_peer_closes": closes})
        changed = closes.copy()
        changed.iloc[cut:] = changed.iloc[cut:] * np.linspace(0.3, 3.0, len(changed) - cut)[:, None] * np.array([3.0, 0.2, 1.0])
        alt = _rotation_b3(_df(changed, sym), {**CFG, "_peer_closes": changed})
        early = lambda xs: [(o["i"], round(o["stop_dist"], 9)) for o in xs if o["i"] < cut - 1]
        assert early(full) == early(alt)
