"""Strategy library features: values and no look-ahead (truncating data after bar i never changes values at or before i)."""
import warnings

import numpy as np
import pandas as pd
import pytest

from quantscreen.lib.features import cross, events, price

warnings.filterwarnings("ignore")
T = pd.Timestamp


def intraday(days=30, seed=0, start="2026-02-23"):
    """15m bars 04:00-16:00 New York over `days` weekdays (crosses the 8 Mar 2026 US clock change)."""
    rng = np.random.default_rng(seed)
    idx = []
    for d in pd.bdate_range(start, periods=days):
        local = pd.date_range(f"{d.date()} 04:00", f"{d.date()} 15:45", freq="15min", tz="America/New_York")
        idx += list(local.tz_convert("UTC"))
    idx = pd.DatetimeIndex(idx)
    c = 100 + np.cumsum(rng.normal(0, 0.2, len(idx)))
    o = np.r_[c[0], c[:-1]] + rng.normal(0, 0.05, len(idx))
    h = np.maximum(o, c) + rng.uniform(0, 0.2, len(idx))
    l = np.minimum(o, c) - rng.uniform(0, 0.2, len(idx))
    return pd.DataFrame({"Open": o, "High": h, "Low": l, "Close": c, "Volume": rng.integers(1000, 5000, len(idx)).astype(float)},
                        index=idx)


def daily(n=600, seed=1):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2023-01-02", periods=n, tz="UTC")
    c = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.01, n)))
    return pd.DataFrame({"Open": c, "High": c * 1.005, "Low": c * 0.995, "Close": c, "Volume": 1e6}, index=idx)


def no_lookahead(fn, df, cuts=(300, 555, 731)):
    full = fn(df)
    for k in cuts:
        part = fn(df.iloc[:k])
        a, b = full.iloc[:k], part
        if isinstance(a, pd.Series):
            a, b = a.to_frame(), b.to_frame()
        pd.testing.assert_frame_equal(a.astype(float), b.astype(float), check_names=False, check_freq=False)


@pytest.mark.parametrize("fn", [
    price.atr, price.session_vwap, price.vwap_distance_atr, lambda d: price.opening_range(d, 15), lambda d: price.opening_range(d, 30),
    price.premarket_levels, price.session_extremes, price.gap_pct, lambda d: price.rvol(d)])
def test_intraday_no_lookahead(fn):
    no_lookahead(fn, intraday())


@pytest.mark.parametrize("fn", [
    lambda d: price.trend(d["Close"], 20), lambda d: price.from_high_pct(d["Close"], 252), lambda d: price.range_compression(d),
    lambda d: price.relative_strength(d["Close"], d["Close"] * 1.01, 63)])
def test_daily_no_lookahead(fn):
    no_lookahead(fn, daily(), cuts=(100, 300, 599))


def test_opening_range_only_after_it_ends():
    d = intraday(days=3)
    o = price.opening_range(d, 15)
    ny = d.index.tz_convert("America/New_York")
    first = (ny.hour == 9) & (ny.minute == 30)
    assert o["or_high"][first].isna().all()  # the OR bar itself: not yet known
    nxt = (ny.hour == 9) & (ny.minute == 45)
    assert (o["or_high"][nxt].to_numpy() == d["High"][first].to_numpy()).all()


def test_sessions_follow_new_york_clock_change():
    d = intraday(days=15)
    reg = d[price.regular(d)]
    opens = reg.groupby(reg.index.tz_convert("America/New_York").date).head(1).index
    assert {t.hour for t in opens} == {13, 14}  # 14:30 UTC in February, 13:30 UTC from 9 March


def test_gap_and_premarket():
    d = intraday(days=3)
    g = price.gap_pct(d)
    ny = d.index.tz_convert("America/New_York")
    reg = price.regular(d)
    day2 = ny.date == ny.date[reg][-1]
    o2 = d["Open"][reg & day2].iloc[0]
    prev_close = d["Close"][reg & (ny.date == sorted(set(ny.date))[1])].iloc[-1]
    assert g[reg & day2].iloc[0] == pytest.approx((o2 / prev_close - 1) * 100)
    pm = price.premarket_levels(d)
    assert pm["pm_high"][~reg].isna().all()


def test_breadth():
    idx = pd.bdate_range("2024-01-01", periods=60, tz="UTC")
    up, down = np.linspace(1, 2, 60), np.linspace(2, 1, 60)
    closes = pd.DataFrame({"a": up, "b": up, "c": down, "d": np.r_[np.full(30, np.nan), up[30:]]}, index=idx)
    b = price.breadth(closes, 50)
    assert np.isnan(b.iloc[48]) and b.iloc[-1] == pytest.approx(200 / 3)  # d has too little history: left out


def test_asof_uses_public_time_only():
    ev = pd.DataFrame({"public_utc": pd.to_datetime(["2026-12-04 15:30", "2026-12-04 20:30"], utc=True), "v": [1, 2]})
    out = events.asof(ev, ["2026-12-04 15:29", "2026-12-04 15:30", "2026-12-04 20:29", "2026-12-07 15:00"], ["v"],
                      max_age=pd.Timedelta(days=2))
    assert np.isnan(out["v"].iloc[0]) and list(out["v"].iloc[1:3]) == [1, 1] and np.isnan(out["v"].iloc[3])


def test_surprise_percentile_past_only():
    e = pd.DataFrame({"public_utc": pd.date_range("2020-01-01", periods=12, freq="QS", tz="UTC"),
                      "surprise_pct": [1, 2, 3, 4, 5, 6, 7, 8, 100, -5, 4.5, np.nan]})
    p = events.surprise_percentile(e)
    assert p.iloc[:8].isna().all() and p.iloc[8] == 100 and p.iloc[9] == 0
    p2 = events.surprise_percentile(e.iloc[:9])
    assert p2.iloc[8] == p.iloc[8]


def test_insider_cluster_by_filing_date():
    ins = pd.DataFrame({"filing_date": ["2026-11-02", "2026-11-20", "2026-12-04"], "owner_cik": ["1", "2", "2"],
                        "code": ["P", "P", "P"], "value": [1e5, 2e5, 3e5]})
    c = events.insider_cluster(ins, ["2026-12-04 21:00", "2026-12-05 04:00"], days=30)
    # 4 Dec filing counts only after 22:00 New York (03:00 UTC on 5 Dec); 2 Nov is out of the window
    assert list(c["insiders"]) == [1, 1] and list(c["value"]) == [2e5, 5e5]


def test_analyst_hit_rate_uses_known_outcomes_only():
    close = pd.Series(np.linspace(100, 200, 200), index=pd.bdate_range("2025-01-01", periods=200, tz="UTC"))
    pub = close.index[[10, 12, 40, 80]] + pd.Timedelta(hours=14, minutes=30)
    r = pd.DataFrame({"public_utc": pub, "firm": "X", "action": "up", "pt_change_pct": 5.0})
    out = events.analyst_hit_rate(r, close, horizon=5)
    # the call 2 sessions after the first: the first's outcome isn't known yet
    assert list(out["firm_calls_before"]) == [0, 0, 2, 3] and out["firm_hit_rate_before"].iloc[3] == 100


def test_catalyst_window():
    items = pd.DataFrame({"public_utc": pd.to_datetime(["2026-12-04 14:00", "2026-12-04 15:00"], utc=True),
                          "type": ["results", "other"]})
    c = events.has_catalyst(items, ["2026-12-04 13:59", "2026-12-04 14:30", "2026-12-04 15:30"], minutes=60)
    assert list(c["catalyst"]) == [False, True, False] and c["type"].iloc[1] == "results"


def test_catch_up_rate_training_only():
    a, b = daily(400, 2), daily(400, 3)
    full = cross.catch_up_rate(a, b, "2024-01-01")
    changed = b.copy()
    changed.loc[changed.index >= "2024-01-01", "Close"] *= 3
    assert cross.catch_up_rate(a, changed, "2024-01-01") == full


def test_session_smt_no_lookahead_and_sign():
    a, b = intraday(5, 1), intraday(5, 2)
    no_lookahead(lambda d: cross.session_smt(d, b.loc[d.index]), a, cuts=(100, 150))
    s = cross.session_smt(a, b)
    assert set(s.unique()) <= {-1, 0, 1}


def test_seasonality_training_years_only():
    c = daily(1000)["Close"]
    s1 = cross.seasonality(c, "03-01", 10, [2023, 2024])
    c2 = c.copy()
    c2[c2.index.year == 2025] *= 2
    assert cross.seasonality(c2, "03-01", 10, [2023, 2024]) == s1 and s1["years"] == 2


def test_revenue_growth_by_filing_date_first_figure_kept():
    def f(start, end, val, filed, form="10-Q"):
        return {"start": start, "end": end, "val": val, "filed": filed, "form": form}
    facts = {"facts": {"us-gaap": {"Revenues": {"units": {"USD": [
        f("2025-01-01", "2025-03-31", 100, "2025-04-30"), f("2026-01-01", "2026-03-31", 130, "2026-04-29"),
        f("2026-01-01", "2026-03-31", 999, "2027-02-01", "10-K"),  # later restatement: ignored
        f("2025-01-01", "2025-12-31", 500, "2026-02-01", "10-K")]}}}}}  # 12-month figure: not a quarter
    g = events.revenue_growth(facts, ["2026-04-29 12:00", "2026-04-30 03:00", "2027-03-01 00:00"])
    assert np.isnan(g.iloc[0])  # before the 2026 filing: the 2025 quarter has no prior year
    assert g.iloc[1] == pytest.approx(30) and g.iloc[2] == pytest.approx(30)
