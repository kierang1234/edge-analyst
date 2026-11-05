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
