"""Strategy search round 45: lt_reversal. Scores use month-end closes 60 to 12 months back only; month-end signals; no look-ahead."""
import numpy as np
import pandas as pd

from quantscreen.bt.wide import _lt_reversal, lt_reversal_scores

PEERS = [f"P{k}" for k in range(6)]
CFG = {"entry": {"rule": "lt_reversal", "top": 2, "far": 24, "near": 6, "min_peers": 4, "trend_sma": 50, "stop_atr": 5,
                 "peers": PEERS}}


def _frames(years=8, seed=3):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2010-01-01", f"{2010 + years}-01-01", tz="UTC", inclusive="left")
    r = {s: rng.normal(0.0002 * (k - 2.5), 0.008, len(idx)) for k, s in enumerate(PEERS)}
    return pd.DataFrame({s: 100 * np.exp(np.cumsum(v)) for s, v in r.items()}, index=idx)


def _df(closes, sym):
    c = closes[sym]
    df = pd.DataFrame({"Open": c.shift(1).fillna(c.iloc[0]), "High": c * 1.005, "Low": c * 0.995, "Close": c}, index=closes.index)
    df.attrs.update(symbol=sym)
    return df


def test_scores_are_far_to_near_returns():
    closes = _frames()
    sc, rec = lt_reversal_scores(closes, 24, 6, 4)
    me = closes.groupby(closes.index.to_period("M")).tail(1)
    me = me.iloc[:-1]  # the running month is left out
    assert list(sc.index) == list(me.index)
    k = 40
    want = me.iloc[k - 6] / me.iloc[k - 24] - 1
    assert np.allclose(sc.iloc[k].to_numpy(float), want.to_numpy(float))
    assert np.allclose(rec.iloc[k].to_numpy(float), (me.iloc[k] / me.iloc[k - 6] - 1).to_numpy(float))
    assert sc.iloc[:24].isna().all().all()


def test_worst_long_term_peers_are_bought():
    closes = _frames()
    sc, _ = lt_reversal_scores(closes, 24, 6, 4)
    for sym in ("P0", "P5"):
        ods = _lt_reversal(_df(closes, sym), {**CFG, "_peer_closes": closes})
        for o in ods:
            t = closes.index[o["i"]]
            assert sym in set(sc.loc[t].dropna().sort_values().index[:2])
            assert set(o["flags"]) == {"trend", "recovering"}
            assert closes.index[o["i"] + 1].month != t.month


def test_no_look_ahead():
    closes = _frames()
    cut = 1300
    for sym in PEERS:
        full = _lt_reversal(_df(closes, sym), {**CFG, "_peer_closes": closes})
        changed = closes.copy()
        changed.iloc[cut:] = changed.iloc[cut:] * np.linspace(0.3, 3.0, len(changed) - cut)[:, None] * np.linspace(0.2, 3, 6)
        alt = _lt_reversal(_df(changed, sym), {**CFG, "_peer_closes": changed})
        early = lambda xs: [(o["i"], round(o["stop_dist"], 9), o["flags"]) for o in xs if o["i"] < cut - 1]
        assert early(full) == early(alt)


def test_dispatched_by_orders_for():
    from quantscreen.bt.rules import orders_for
    closes = _frames()
    cfg = {**CFG, "_peer_closes": closes}
    assert orders_for(_df(closes, "P0"), cfg) == _lt_reversal(_df(closes, "P0"), cfg)
