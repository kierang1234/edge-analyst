"""Strategy search round 49: lunar_cycle. Windows come from the calendar only (mean new moons); the trend flag and the stop use
closes up to the signal bar; fills are at the next open; exits at the open after the window."""
import numpy as np
import pandas as pd

from quantscreen.bt.wide import _lunar_cycle, new_moons, orders

CFG = {"entry": {"rule": "lunar_cycle", "stop_atr": 3, "trend_sma": 200, "half_days": 7}}


def _df(n=1500, seed=3):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2010-01-04", periods=n, tz="UTC")
    c = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.01, n)))
    return pd.DataFrame({"Open": c * 1.001, "High": c * 1.01, "Low": c * 0.99, "Close": c, "Volume": 1e6}, index=idx)


def test_known_new_moons():
    nm = new_moons("2024-01-01", "2024-12-31")
    known = ["2024-01-11", "2024-04-08", "2024-10-02"]  # published new moons (UTC)
    for k in known:
        assert min(abs((pd.Timestamp(k, tz="UTC") - x).days) for x in nm) <= 1
    assert len(nm) in (12, 13)


def test_windows_and_fills():
    df = _df()
    od = _lunar_cycle(df, CFG)
    assert len(od) > 50 and orders(df, CFG) == od
    d = df.index
    nms = new_moons("2009-12-01", "2016-12-31")
    for o in od:
        i, ex = o["i"], o["exit_open"]
        nm = min(nms, key=lambda x: abs((d[i + 1] - x).days))
        assert d[i] < nm - pd.Timedelta(days=7) <= d[i + 1]
        assert d[ex - 1] <= nm + pd.Timedelta(days=7) < d[ex]
        assert o["type"] == "market" and o["valid_until"] == i + 1 and o["side"] == 1


def test_no_look_ahead():
    df = _df()
    full = _lunar_cycle(df, CFG)
    cut = 900
    d2 = df.copy()
    d2.iloc[cut + 1:, :4] = d2.iloc[cut + 1:, :4].to_numpy() * 0.6
    alt = _lunar_cycle(d2, CFG)
    early = lambda xs: [(o["i"], o["exit_open"], round(o["stop_dist"], 9), o["flags"]["trend"]) for o in xs if o["exit_open"] <= cut]
    assert early(full) == early(alt) and len(early(full)) > 20
