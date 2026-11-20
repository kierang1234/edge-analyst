import numpy as np

from quantscreen.data.rvol import rvol_time_of_day


def test_normal_day_is_one_at_every_time(sessions):
    bars = sessions(25)
    r = rvol_time_of_day(bars, "15m", lookback=20)
    last = r[r.index >= bars.index[-26]]
    assert np.allclose(last["cum_rvol"], 1.0)
    assert np.allclose(last["slot_rvol"], 1.0)


def test_double_volume_day_is_two_early_and_late(sessions):
    bars = sessions(25, vol_scale=lambda d: 2.0 if d == 24 else 1.0)
    r = rvol_time_of_day(bars, "15m", lookback=20)
    last = r[r.index >= bars.index[-26]]
    # A full-day average would show ~0.1x at 10:00; time-of-day RVOL shows the real 2x straight away
    assert np.allclose(last["cum_rvol"], 2.0)


def test_no_look_ahead(sessions):
    base = sessions(25)
    later_spike = sessions(25, vol_scale=lambda d: 10.0 if d == 24 else 1.0)
    a = rvol_time_of_day(base, "15m")
    b = rvol_time_of_day(later_spike, "15m")
    early = a.index < base.index[-26]
    assert np.allclose(a[early].fillna(-1), b[early].fillna(-1))


def test_needs_history(sessions):
    r = rvol_time_of_day(sessions(3), "15m", min_sessions=5)
    assert r["cum_rvol"].isna().all()


# ---- 20 Nov 2026 live review: QQQ RVOL read 10.8 on the website from bad Yahoo volume prints
from quantscreen.data.integrity import check_quote, clean_intraday_volume  # noqa: E402
from quantscreen.engine.setups import prepare  # noqa: E402


def test_slots_match_time_of_day_and_bar_size(sessions):
    """Numerator and baseline use the same slot and bar size: a 10:00 bar is compared only with earlier 10:00 bars."""
    bars = sessions(25, vol_scale=lambda d: 3.0 if d == 24 else 1.0)
    r = rvol_time_of_day(bars, "15m")
    today = r[r.index >= bars.index[-26]]
    assert np.allclose(today["slot_rvol"], 3.0)  # U-shaped volume: a full-day average would make the open look >3x
    b30 = sessions(25, tf_min=30, vol_scale=lambda d: 3.0 if d == 24 else 1.0)
    assert np.allclose(rvol_time_of_day(b30, "30m")["cum_rvol"].iloc[-13:], 3.0)


def test_engine_rvol_uses_closed_bars_only(sessions):
    """The engine is handed closed bars; RVOL is the cumulative value at the last of them."""
    bars = sessions(25, vol_scale=lambda d: 2.0 if d == 24 else 1.0).iloc[:-20]  # today, 6 bars in
    p = prepare(bars, {"session": "us", "kind": "stock/etf"})
    assert p["rvol"] == 2.0


def test_bad_volume_prints_are_repaired(sessions):
    """The website got 15m QQQ bars of 75-137M shares (a day's volume is ~50M) next to ~5M bars."""
    bars = sessions(25, vol_scale=lambda d: 2.0 if d == 24 else 1.0)
    bad = bars.copy()
    i = len(bad) - 20
    bad.iloc[i:i + 4, bad.columns.get_loc("Volume")] = 30 * bad["Volume"].iloc[i:i + 4]
    raw = rvol_time_of_day(bad, "15m")["cum_rvol"].iloc[-1]
    fixed = clean_intraday_volume(bad)
    assert fixed.attrs["volume_repaired"] == 4
    r = rvol_time_of_day(fixed, "15m")["cum_rvol"].iloc[-1]
    assert raw > 5 and 1.5 < r < 2.1  # a real 2x day stays visible; the bad prints are gone


def test_real_surges_are_kept(sessions):
    """A genuine 4x day (news) is not touched."""
    bars = sessions(25, vol_scale=lambda d: 4.0 if d == 24 else 1.0)
    assert clean_intraday_volume(bars) is bars


def test_missing_quote_fields_are_unknown_not_fail():
    q = {"price": 136.86, "prev_close": None, "market_cap": None, "forward_pe": None, "beta": None}
    out = check_quote(q, last_close=137.0)
    assert out["status"] == "warn" and "prev_close" in out["missing"] and not any("FAIL" in x for x in out["issues"])
    jump = check_quote({"price": 243.0, "prev_close": 137.0}, None)
    assert any("from the previous close" in x for x in jump["issues"])
