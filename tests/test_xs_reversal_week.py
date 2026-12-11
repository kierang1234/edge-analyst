"""Strategy search round 37: xs_reversal_week. Week-end signals from closes up to that date; buys the week's relative losers; no look-ahead."""
import numpy as np
import pandas as pd

from quantscreen.bt.wide import _xs_reversal_week

PEERS = list("ABCDEFGH")
CFG = {"entry": {"rule": "xs_reversal_week", "top": 2, "lookback": 5, "trend_sma": 50, "stop_atr": 3, "peers": PEERS}}


def _frames(n=900, seed=3):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2012-01-02", periods=n, tz="UTC")
    return pd.DataFrame({s: 100 * np.exp(np.cumsum(rng.normal(0.0002, 0.01, n))) for s in PEERS}, index=idx)


def _df(closes, sym):
    c = closes[sym]
    df = pd.DataFrame({"Open": c.shift(1).fillna(c.iloc[0]), "High": c * 1.005, "Low": c * 0.995, "Close": c}, index=closes.index)
    df.attrs.update(symbol=sym)
    return df


def test_entries_are_the_weeks_worst_and_fill_next_week():
    closes = _frames()
    ret = closes / closes.shift(5) - 1
    for sym in PEERS:
        for o in _xs_reversal_week(_df(closes, sym), {**CFG, "_peer_closes": closes}):
            t = closes.index[o["i"]]
            assert t.weekday() == 4 and closes.index[o["i"] + 1].isocalendar()[1] != t.isocalendar()[1]
            assert sym in set(ret.loc[t].sort_values().index[:2])
            assert set(o["flags"]) == {"trend", "down"} and o["side"] == 1
            if "exit_open" in o:
                assert o["exit_open"] > o["i"] + 1


def test_no_look_ahead():
    closes = _frames()
    cut = 600
    for sym in PEERS:
        full = _xs_reversal_week(_df(closes, sym), {**CFG, "_peer_closes": closes})
        changed = closes.copy()
        changed.iloc[cut:] = changed.iloc[cut:] * np.linspace(0.3, 3.0, len(changed) - cut)[:, None] * np.linspace(0.2, 3, len(PEERS))
        alt = _xs_reversal_week(_df(changed, sym), {**CFG, "_peer_closes": changed})
        early = lambda xs: [(o["i"], round(o["stop_dist"], 9), o["flags"]) for o in xs if o["i"] < cut - 1]
        assert early(full) == early(alt)
