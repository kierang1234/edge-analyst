"""Strategy search round 50: us_lead_day. The signal uses only US closes dated before the trade's session and the index's bars up
to the signal bar; fills at the next open, out at that session's close; stale US sessions are skipped."""
import numpy as np
import pandas as pd

from quantscreen.bt.wide import _us_lead_day, orders


def _frames(n=600, seed=5):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2012-01-02", periods=n, tz="UTC")
    c = 100 * np.exp(np.cumsum(rng.normal(0.0002, 0.01, n)))
    df = pd.DataFrame({"Open": c * 1.001, "High": c * 1.01, "Low": c * 0.99, "Close": c, "Volume": 1e6}, index=idx)
    us = pd.DataFrame({"^GSPC": 3000 * np.exp(np.cumsum(rng.normal(0, 0.01, n)))}, index=idx)
    df.attrs.update(symbol="^GDAXI", group="t")
    return df, us


def _cfg(us):
    return {"entry": {"rule": "us_lead_day", "stop_atr": 1, "trend_sma": 200, "z_min": 1, "z_big": 2, "peers": ["^GSPC"]},
            "_peer_closes": us}


def test_signals_follow_previous_us_session():
    df, us = _frames()
    od = _us_lead_day(df, _cfg(us))
    assert len(od) > 50 and orders(df, _cfg(us)) == od
    r = us["^GSPC"].pct_change()
    z = r / r.rolling(20, min_periods=20).std()
    for o in od:
        i = o["i"]
        zu = z.iloc[i]  # same calendar: the US session before j is j-1
        assert abs(zu) >= 1 and o["side"] == (1 if zu > 0 else -1)
        assert o["type"] == "market" and o["valid_until"] == i + 1 and o["max_bars"] == 1 and o["exit_by"] == i + 1
        assert o["flags"]["big"] == bool(abs(zu) >= 2)


def test_no_look_ahead():
    df, us = _frames()
    full = _us_lead_day(df, _cfg(us))
    cut = 400
    d2, u2 = df.copy(), us.copy()
    d2.iloc[cut + 1:, :4] = d2.iloc[cut + 1:, :4].to_numpy() * 0.5
    u2.iloc[cut + 1:] = u2.iloc[cut + 1:].to_numpy() * 1.7
    alt = _us_lead_day(d2, _cfg(u2))
    early = lambda xs: [(o["i"], o["side"], round(o["stop_dist"], 9), o["flags"]) for o in xs if o["i"] < cut]
    assert early(full) == early(alt) and len(early(full)) > 30


def test_stale_us_session_skipped():
    df, us = _frames()
    base = {o["i"] for o in _us_lead_day(df, _cfg(us))}
    # drop one US session: the index traded after the previous US close, so the next session must not trade on stale news
    k = sorted(base)[10] 
    us2 = us.drop(us.index[k])
    od = {o["i"] for o in _us_lead_day(df, _cfg(us2))}
    assert k not in od
