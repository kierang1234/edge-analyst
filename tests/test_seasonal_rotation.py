"""Strategy search round 34: seasonal_rotation. Scores use earlier years' complete months only; month-end signals; no look-ahead."""
import numpy as np
import pandas as pd

from quantscreen.bt.wide import _seasonal_rotation, seasonal_scores

CFG = {"entry": {"rule": "seasonal_rotation", "top": 1, "years_max": 20, "years_min": 3, "trend_sma": 50, "stop_atr": 5,
                 "peers": ["A", "B", "C"]}}


def _frames(years=8, seed=1):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2010-01-01", f"{2010 + years}-01-01", tz="UTC", inclusive="left")
    n = len(idx)
    r = {s: rng.normal(0.0002, 0.008, n) for s in "ABC"}
    r["B"][idx.month == 3] += 0.01  # B always rallies in March
    return pd.DataFrame({s: 100 * np.exp(np.cumsum(v)) for s, v in r.items()}, index=idx)


def _df(closes, sym):
    c = closes[sym]
    df = pd.DataFrame({"Open": c.shift(1).fillna(c.iloc[0]), "High": c * 1.005, "Low": c * 0.995, "Close": c}, index=closes.index)
    df.attrs.update(symbol=sym)
    return df


def test_scores_use_only_earlier_complete_years():
    closes = _frames()
    sc = seasonal_scores(closes, 20, 3)
    feb = [t for t in sc.index if t.month == 2]
    assert sc.loc[feb[0]].isna().all() and sc.loc[feb[2]].isna().all()  # under 3 earlier Marches
    t = feb[4]  # end of Feb 2014: Marches 2011-2013 count (2010's first month-end return needs Feb 2010's close: present)
    me = closes.groupby(closes.index.to_period("M")).tail(1)
    mret = me / me.shift(1) - 1
    want = mret[(mret.index.month == 3) & (mret.index.year < 2014)].mean()
    assert np.allclose(sc.loc[t].to_numpy(float), want.to_numpy(float))
    assert sc.loc[t].idxmax() == "B"


def test_march_seasonal_is_bought_at_feb_month_end():
    closes = _frames()
    ods = _seasonal_rotation(_df(closes, "B"), {**CFG, "_peer_closes": closes})
    feb_entries = [o for o in ods if closes.index[o["i"]].month == 2]
    assert feb_entries and all(closes.index[o["i"] + 1].month == 3 for o in feb_entries)
    assert all(set(o["flags"]) == {"trend", "positive"} for o in ods)


def test_no_look_ahead():
    closes = _frames()
    cut = 1200
    for sym in "ABC":
        full = _seasonal_rotation(_df(closes, sym), {**CFG, "_peer_closes": closes})
        for od in full:
            assert closes.index[od["i"]].month != closes.index[od["i"] + 1].month
        changed = closes.copy()
        changed.iloc[cut:] = changed.iloc[cut:] * np.linspace(0.3, 3.0, len(changed) - cut)[:, None] * np.array([3.0, 0.2, 1.0])
        alt = _seasonal_rotation(_df(changed, sym), {**CFG, "_peer_closes": changed})
        early = lambda xs: [(o["i"], round(o["stop_dist"], 9), o["flags"]) for o in xs if o["i"] < cut - 1]
        assert early(full) == early(alt)
