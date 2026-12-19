"""Strategy search round 44: earn_premium. The entry comes from the report a year earlier only; reports published after the
signal's close (including the actual next report) never change the entry or its flag; the exit waits for the report to be public."""
import numpy as np
import pandas as pd

from quantscreen.bt.wide import _earn_premium

CFG = {"entry": {"rule": "earn_premium", "pre": 5, "max_hold": 15, "lag_days": 364, "quiet_days": 300, "stop_atr": 5}}


def _df(n=1500, seed=3):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2012-01-02", periods=n, tz="UTC")
    c = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.015, n)))
    df = pd.DataFrame({"Open": c * 1.001, "High": c * 1.02, "Low": c * 0.98, "Close": c}, index=idx)
    df.attrs.update(symbol="A")
    return df


def _reports(df, shift_days=0):
    d = pd.date_range("2012-02-01", df.index[-1].tz_convert(None), freq="91D")
    pub = [pd.Timestamp(x, tz="America/New_York") + pd.Timedelta(hours=16, minutes=5) + pd.Timedelta(days=shift_days * (k % 3 == 0))
           for k, x in enumerate(d)]
    return pd.DataFrame({"symbol": "A", "public_utc": pd.DatetimeIndex(pub).tz_convert("UTC"),
                         "surprise_pct": [(-1) ** k * 2.0 for k in range(len(pub))]})


def test_entries_and_exits_follow_the_reports():
    df = _df()
    t = _reports(df)
    od = _earn_premium(df, {**CFG, "_earn": t})
    assert len(od) > 10
    closes = (pd.DatetimeIndex(df.index.tz_convert(None).normalize()).tz_localize("America/New_York") + pd.Timedelta(hours=16)).tz_convert("UTC")
    pub = pd.DatetimeIndex(t["public_utc"])
    for o in od:
        i = o["i"]
        later = pub[pub > closes[i]]
        assert not ((pub > closes[i] - pd.Timedelta(days=60)) & (pub <= closes[i])).any()  # the traded report is not out yet
        if "exit_open" in o:
            r = o["exit_open"] - 1
            assert closes[r] > later[0] and (r == i + 1 or closes[r - 1] <= later[0] or r <= i + 1)
            assert o["exit_open"] <= i + 1 + 15
        last = pub[pub <= closes[i]][-1]
        k = list(pub).index(last)
        assert o["flags"]["beat_last"] == (t["surprise_pct"].iloc[k] > 0)
    for a, b in zip(od, od[1:]):
        assert b["i"] > a["i"]


def test_no_look_ahead():
    df = _df()
    t = _reports(df)
    full = _earn_premium(df, {**CFG, "_earn": t})
    cut = 900
    closes_cut = (pd.Timestamp(df.index[cut].tz_convert(None).normalize(), tz="America/New_York") + pd.Timedelta(hours=16)).tz_convert("UTC")
    t2 = t.copy()
    late = t2["public_utc"] > closes_cut
    t2.loc[late, "public_utc"] = t2.loc[late, "public_utc"] + pd.Timedelta(days=9)  # move every later report
    t2.loc[late, "surprise_pct"] = -t2.loc[late, "surprise_pct"]
    d2 = df.copy()
    d2.iloc[cut + 1:] = d2.iloc[cut + 1:] * 1.7
    alt = _earn_premium(d2, {**CFG, "_earn": t2})
    early = lambda xs: [(o["i"], round(o["stop_dist"], 9), o["flags"]) for o in xs if o["i"] < cut - 1]
    assert early(full) == early(alt) and len(early(full)) > 5


def test_entry_is_five_sessions_before_the_date_predicted_a_year_earlier():
    df = _df()
    t = _reports(df)
    od = _earn_premium(df, {**CFG, "_earn": t})
    days = pd.DatetimeIndex(df.index.tz_convert(None).normalize())
    starts = {int(days.searchsorted((p + pd.Timedelta(days=364)).tz_convert(None).normalize())) - 5 for p in t["public_utc"]}
    assert od and all(o["i"] in starts for o in od)
