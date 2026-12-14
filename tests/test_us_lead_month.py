"""Strategy search round 40: us_lead_month. Month-end signal from the lead's closes up to that date; entry the next session; no look-ahead."""
import numpy as np
import pandas as pd

from quantscreen.bt.wide import _us_lead_month

PEERS = ["US", "A", "B", "C"]
CFG = {"entry": {"rule": "us_lead_month", "stop_atr": 5, "trend_sma": 50, "peers": PEERS}}


def _frames(n=1200, seed=5):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2010-01-04", periods=n, tz="UTC")
    return pd.DataFrame({s: 100 * np.exp(np.cumsum(rng.normal(0.0002, 0.01, n))) for s in PEERS}, index=idx)


def _df(closes, sym):
    c = closes[sym]
    df = pd.DataFrame({"Open": c.shift(1).fillna(c.iloc[0]) * 1.001, "High": c * 1.01, "Low": c * 0.99, "Close": c}, index=closes.index)
    df.attrs.update(symbol=sym)
    return df


def _month_ends(closes):
    per = closes.index.tz_convert(None).to_period("M")
    return closes.index[np.r_[per[1:] != per[:-1], False]]


def test_entries_follow_an_up_month_in_the_lead_and_exits_a_down_month():
    closes = _frames()
    me = _month_ends(closes)
    us = closes.loc[me, "US"] / closes.loc[me, "US"].shift(1) - 1
    assert _us_lead_month(_df(closes, "US"), {**CFG, "_peer_closes": closes}) == []
    n = 0
    for sym in PEERS[1:]:
        for o in _us_lead_month(_df(closes, sym), {**CFG, "_peer_closes": closes}):
            t = closes.index[o["i"]]
            assert t in me and us.loc[t] > 0 and o["side"] == 1 and set(o["flags"]) == {"lag", "trend"}
            k = list(me).index(t)
            assert k == 0 or not us.iloc[k - 1] > 0  # a new run of up months
            if "exit_open" in o:
                te = closes.index[o["exit_open"] - 1]
                assert te in me and not us.loc[te] > 0
                assert all(us.loc[x] > 0 for x in me if t <= x < te)
            n += 1
    assert n > 10


def test_no_look_ahead():
    closes = _frames()
    cut = 800
    for sym in PEERS[1:]:
        full = _us_lead_month(_df(closes, sym), {**CFG, "_peer_closes": closes})
        changed = closes.copy()
        changed.iloc[cut:] = changed.iloc[cut:] * np.linspace(0.3, 3.0, len(changed) - cut)[:, None] * np.linspace(0.2, 3, len(PEERS))
        alt = _us_lead_month(_df(changed, sym), {**CFG, "_peer_closes": changed})
        early = lambda xs: [(o["i"], round(o["stop_dist"], 9), o["flags"]) for o in xs if o["i"] < cut - 1]
        assert early(full) == early(alt)
