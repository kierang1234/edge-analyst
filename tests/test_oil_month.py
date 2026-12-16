"""Strategy search round 42: oil_month ('Striking oil'). Side from oil's completed month only; entry after the month-end; exit fixed
by the calendar; no look-ahead."""
import numpy as np
import pandas as pd

from quantscreen.bt.wide import _oil_month

PEERS = ["OIL", "A"]
CFG = {"entry": {"rule": "oil_month", "stop_atr": 5, "trend_sma": 50, "peers": PEERS}}


def _closes(n=900, seed=5):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2012-01-02", periods=n, tz="UTC")
    return pd.DataFrame({s: 100 * np.exp(np.cumsum(rng.normal(0.0002, 0.015, n))) for s in PEERS}, index=idx)


def _df(closes, sym):
    c = closes[sym]
    df = pd.DataFrame({"Open": c.shift(1).fillna(c.iloc[0]) * 1.001, "High": c * 1.01, "Low": c * 0.99, "Close": c}, index=closes.index)
    df.attrs.update(symbol=sym)
    return df


def test_side_follows_oils_completed_month_and_trades_do_not_overlap():
    closes = _closes()
    df = _df(closes, "A")
    od = _oil_month(df, {**CFG, "_peer_closes": closes})
    assert len(od) > 30 and {o["side"] for o in od} == {1, -1}
    per = closes.index.tz_convert(None).to_period("M")
    for o in od:
        t = df.index[o["i"]]
        nxt = df.index[o["i"] + 1]
        assert per[o["i"]] != per[o["i"] + 1]  # the signal bar is the month's last session; the fill is in the next month
        mon = closes["OIL"][per == per[o["i"]]]
        prev = closes["OIL"][per == per[o["i"]] - 1]
        r = mon.iloc[-1] / prev.iloc[-1] - 1
        assert o["side"] == (1 if r < 0 else -1) and abs(o["oil_month_r"] - r) < 1e-12
        assert nxt > t and o["exit_by"] > o["i"] + 1
        assert per[o["exit_by"] + 1] == per[o["i"] + 1] and per[o["exit_by"] + 2] != per[o["i"] + 1]  # out a session before month-end
    for a, b in zip(od, od[1:]):
        assert b["i"] > a["exit_by"]  # the next month's trade can start: the engine needs i > the previous exit bar


def test_no_look_ahead():
    closes = _closes()
    cut = 600
    full = _oil_month(_df(closes, "A"), {**CFG, "_peer_closes": closes})
    changed = closes.copy()
    changed.iloc[cut:] = changed.iloc[cut:] * np.linspace(0.3, 3.0, len(changed) - cut)[:, None]
    alt = _oil_month(_df(changed, "A"), {**CFG, "_peer_closes": changed})
    early = lambda xs: [(o["i"], o["side"], round(o["stop_dist"], 9), o["flags"]) for o in xs if o["i"] < cut - 1]
    assert early(full) == early(alt) and len(early(full)) > 10


def test_running_month_is_never_a_signal():
    closes = _closes(n=650)
    od = _oil_month(_df(closes, "A"), {**CFG, "_peer_closes": closes})
    per = closes.index.tz_convert(None).to_period("M")
    assert all(per[o["i"]] < per[-1] for o in od)
