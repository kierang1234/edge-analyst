"""Strategy search round 22 (gold swing): the rules use only bars and dollar closes up to the signal bar."""
import json

import numpy as np
import pandas as pd

from quantscreen.bt import wide
from quantscreen.bt.costs import trade_cost


def _df(n=900, seed=4):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2015-01-01", periods=n, tz="UTC")
    c = 1200 * np.exp(np.cumsum(rng.normal(0.0003, 0.01, n)))
    o = np.r_[c[0], c[:-1]] * (1 + rng.normal(0, 0.002, n))
    df = pd.DataFrame({"Open": o, "High": np.maximum(o, c) * 1.004, "Low": np.minimum(o, c) * 0.996, "Close": c, "Volume": 1.0}, index=idx)
    dxy = pd.DataFrame({"DX-Y.NYB": 95 * np.exp(np.cumsum(rng.normal(0, 0.004, n)))}, index=idx)
    df.attrs.update(symbol="GC=F", group="gold")
    return df, dxy


def _cfg(name, dxy):
    c = json.load(open(f"setups/search/{name}.json"))
    c["_peer_closes"] = dxy
    return c


def _key(ods, cut):
    return sorted((o["i"], o["side"], round(o["stop_dist"], 9), json.dumps(o.get("flags"), sort_keys=True)) for o in ods if o["i"] < cut)


def test_no_lookahead_both_rules():
    df, dxy = _df()
    cut = 600
    for name in ("search_gold_donchian", "search_gold_dollar_week"):
        full = wide.orders(df, _cfg(name, dxy))
        assert full and {o["side"] for o in full} == {1, -1}
        df2, dxy2 = df.copy(), dxy.copy()
        df2.iloc[cut:, :4] *= 1.5  # change every bar from the cut on, and the dollar too
        dxy2.iloc[cut:] *= 0.5
        df2.attrs.update(df.attrs)
        part = wide.orders(df2, _cfg(name, dxy2))
        assert _key(full, cut) == _key(part, cut), name


def test_rule_definitions():
    df, dxy = _df()
    ods = wide.orders(df, _cfg("search_gold_donchian", dxy))
    c, h, l = df["Close"].to_numpy(), df["High"].to_numpy(), df["Low"].to_numpy()
    for o in ods[:20]:
        i = o["i"]
        if o["side"] == 1:
            assert c[i] > h[i - 20:i].max()
        else:
            assert c[i] < l[i - 20:i].min()
        assert o["trail"] > o["stop_dist"] and o["max_bars"] == 63
    wk = wide.orders(df, _cfg("search_gold_dollar_week", dxy))
    days = df.index.tz_convert(None)
    for o in wk:
        i = o["i"]
        assert days[i].to_period("W-FRI") != days[i + 1].to_period("W-FRI")  # last session of its week
        assert o["max_bars"] == 5


def test_gold_cost_profile_charges_nights():
    a = trade_cost("gold_cfd", "GC=F", 4000.0, 0, 1)
    b = trade_cost("gold_cfd", "GC=F", 4000.0, 10, 1)
    s = trade_cost("gold_cfd", "GC=F", 4000.0, 10, -1)
    assert 0 < a < b and a < s < b  # long nights cost more than short nights
