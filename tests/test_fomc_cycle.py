"""Strategy search round 41: fomc_cycle. Even-week windows from the scheduled calendar only; entry after the signal bar; no look-ahead."""
import numpy as np
import pandas as pd

from quantscreen.bt.wide import _fomc_cycle, _fomc_windows

PEERS = ["US", "A"]
CFG = {"entry": {"rule": "fomc_cycle", "stop_atr": 3, "trend_sma": 50, "peers": PEERS}}


def _closes(n=900, seed=3):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2012-01-02", periods=n, tz="UTC")
    return pd.DataFrame({s: 100 * np.exp(np.cumsum(rng.normal(0.0002, 0.01, n))) for s in PEERS}, index=idx)


def _df(closes, sym):
    c = closes[sym]
    df = pd.DataFrame({"Open": c.shift(1).fillna(c.iloc[0]) * 1.001, "High": c * 1.01, "Low": c * 0.99, "Close": c}, index=closes.index)
    df.attrs.update(symbol=sym)
    return df


def _meetings(closes):
    return [str(d.date()) for d in closes.index[60::32]]


def test_windows_are_even_weeks_and_do_not_overlap_the_next_week0():
    closes = _closes()
    cal, ms = closes.index, _meetings(closes)
    w = _fomc_windows(cal, ms)
    pos = {str(d.date()): k for k, d in enumerate(cal)}
    starts = [pos[m] for m in ms]
    assert {x[2] for x in w} == {0, 2, 4, 6}
    for lo, hi, wk in w:
        a, b = cal.get_loc(lo), cal.get_loc(hi)
        p = max(s for s in starts if s <= a + 1)  # the cycle's decision day
        off = {0: -1, 2: 10, 4: 20, 6: 30}[wk]
        assert a - p == off and b - a <= 4
        later = [s for s in starts if s > p]
        if later:
            assert b < later[0] - 1
    los = sorted(cal.get_loc(x[0]) for x in w)
    his = sorted(cal.get_loc(x[1]) for x in w)
    assert all(h < l2 for h, l2 in zip(his, los[1:]))


def test_orders_enter_inside_the_window_and_exit_after_it():
    closes = _closes()
    ms = _meetings(closes)
    df = _df(closes, "A")
    od = _fomc_cycle(df, {**CFG, "_peer_closes": closes, "_fomc_dates": ms})
    w = {x[0]: x for x in _fomc_windows(closes.index, ms)}
    assert len(od) > 20
    for o in od:
        lo, hi, wk = w[df.index[o["i"] + 1]]
        assert df.index[o["i"]] < lo and df.index[o["exit_open"] - 1] == hi and o["side"] == 1
        assert o["flags"]["week0"] == (wk == 0)


def test_no_look_ahead():
    closes = _closes()
    ms = _meetings(closes)
    cut = 600
    full = _fomc_cycle(_df(closes, "A"), {**CFG, "_peer_closes": closes, "_fomc_dates": ms})
    changed = closes.copy()
    changed.iloc[cut:] = changed.iloc[cut:] * np.linspace(0.3, 3.0, len(changed) - cut)[:, None]
    alt = _fomc_cycle(_df(changed, "A"), {**CFG, "_peer_closes": changed, "_fomc_dates": ms})
    early = lambda xs: [(o["i"], o["exit_open"], round(o["stop_dist"], 9), o["flags"]) for o in xs if o["i"] < cut - 1]
    assert early(full) == early(alt) and len(early(full)) > 10
