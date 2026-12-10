"""Screenshot checklist (quantscreen/journal/ict_check.py): no network, synthetic bars."""
import numpy as np
import pandas as pd

from quantscreen.journal import ict_check as C


def _frames(days=40, seed=3):
    rng = np.random.default_rng(seed)
    idx = []
    for d in pd.bdate_range("2026-10-01", periods=days):
        st = pd.Timestamp(d.date()).tz_localize("America/New_York") + pd.Timedelta(minutes=570)
        idx += list(pd.date_range(st, periods=78, freq="5min"))
    idx = pd.DatetimeIndex(idx).tz_convert("UTC")
    c = 100 + np.cumsum(rng.normal(0, 0.15, len(idx)))
    o = np.r_[c[0], c[:-1]]
    h = np.maximum(o, c) + rng.uniform(0, 0.12, len(idx))
    l = np.minimum(o, c) - rng.uniform(0, 0.12, len(idx))
    m5 = pd.DataFrame({"Open": o, "High": h, "Low": l, "Close": c, "Volume": rng.integers(1e5, 5e5, len(idx)).astype(float)}, index=idx)
    h1 = m5.resample("60min", offset="30min").agg({"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}).dropna()
    ny = m5.index.tz_convert("America/New_York")
    d = m5.groupby(pd.DatetimeIndex(ny.date)).agg({"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"})
    return m5, h1, d


def _plan(t, side="long", **kw):
    return {"market": "US100", "direction": side, "created_utc": int(t.timestamp()), "entry": 21000.0, "stop": 20950.0, "tp1": 21100.0,
            "confluences": "ICT daily bias,ICT sweep", **kw}


def test_proxy():
    assert C.proxy({"market": "US100"}) == "QQQ"
    assert C.proxy({"market": "Gold", "price_feed": "GLD"}) == "GLD"
    assert C.proxy({"market": "Oil (WTI)", "price_feed": "CL=F"}) == "USO"
    assert C.proxy({"market": "NVDA"}) == "NVDA"
    assert C.proxy({"market": "Some index 40"}) is None


def test_unknown_outside_data_and_session():
    fr = _frames()
    old = C.check(_plan(pd.Timestamp("2026-08-01 15:00", tz="UTC")), frames=fr)
    assert not old["available"] and all(s["code"] is None for s in old["steps"])
    pre = C.check(_plan(pd.Timestamp("2026-11-03 12:00", tz="UTC")), frames=fr)  # 07:00 New York
    assert not pre["available"] and "New York" in pre["why"]
    assert C.check({"market": "Mystery 40", "direction": "long", "created_utc": 0}, frames=fr)["why"].startswith("No ETF proxy")


def test_reads_only_bars_before_entry():
    m5, h1, d = _frames()
    t = pd.Timestamp("2026-11-12 16:02", tz="UTC")  # 11:02 New York
    full = C.check(_plan(t, "short"), frames=(m5, h1, d))
    ny_day = pd.Timestamp("2026-11-12")
    cut = (m5[m5.index + pd.Timedelta(minutes=5) <= t], h1[h1.index + pd.Timedelta(minutes=60) <= t], d[d.index < ny_day])
    part = C.check(_plan(t, "short"), frames=cut)
    assert full["available"] and part["available"]
    assert [(s["key"], s["code"], s["detail"]) for s in full["steps"]] == [(s["key"], s["code"], s["detail"]) for s in part["steps"]]
    assert full["model"] == part["model"]
    tp = next(s for s in full["steps"] if s["key"] == "TP1 2R")
    assert tp["code"] is True and "2.00R" in tp["detail"]
    short = C.check(_plan(t, "short", stop=21050.0, tp1=20950.0), frames=(m5, h1, d))
    assert next(s for s in short["steps"] if s["key"] == "TP1 2R")["code"] is False  # 1R
    assert {s["key"]: s["you"] for s in full["steps"]}["sweep"] is True
