"""Strategy search round 29: lowvol_rotation. No look-ahead, month-end signals, the calmest peer is held."""
import numpy as np
import pandas as pd

from quantscreen.bt.wide import _lowvol_rotation

CFG = {"entry": {"rule": "lowvol_rotation", "top": 1, "lookback": 60, "peers": ["A", "B", "C"]}}


def _frames(n=900, seed=1):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2010-01-01", periods=n, tz="UTC")
    return pd.DataFrame({s: 100 * np.exp(np.cumsum(rng.normal(0.0003, v, n))) for s, v in (("A", 0.005), ("B", 0.012), ("C", 0.02))}, index=idx)


def _df(closes, sym):
    c = closes[sym]
    df = pd.DataFrame({"Open": c.shift(1).fillna(c.iloc[0]), "High": c * 1.005, "Low": c * 0.995, "Close": c}, index=closes.index)
    df.attrs.update(symbol=sym)
    return df


def test_calmest_is_held_and_others_never():
    closes = _frames()
    assert _lowvol_rotation(_df(closes, "A"), {**CFG, "_peer_closes": closes})
    for sym in "BC":
        assert _lowvol_rotation(_df(closes, sym), {**CFG, "_peer_closes": closes}) == []


def test_month_end_signal_and_no_look_ahead():
    closes = _frames()
    closes.iloc[450:, 0] = closes.iloc[450:, 0] * np.exp(np.cumsum(np.random.default_rng(2).normal(0, 0.04, 450)))  # A turns wild
    cut = 700
    for sym in "ABC":
        full = _lowvol_rotation(_df(closes, sym), {**CFG, "_peer_closes": closes})
        for od in full:
            assert closes.index[od["i"]].month != closes.index[od["i"] + 1].month
        changed = closes.copy()
        changed.iloc[cut:] = changed.iloc[cut:] * np.linspace(0.3, 3.0, len(changed) - cut)[:, None] * np.array([3.0, 0.2, 1.0])
        alt = _lowvol_rotation(_df(changed, sym), {**CFG, "_peer_closes": changed})
        early = lambda xs: [(o["i"], round(o["stop_dist"], 9)) for o in xs if o["i"] < cut - 1]
        assert early(full) == early(alt)
