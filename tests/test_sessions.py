import pandas as pd

from quantscreen.data.sessions import label_sessions


def _lab(ts_et: str):
    i = pd.DatetimeIndex([pd.Timestamp(ts_et, tz="America/New_York")]).tz_convert("UTC")
    return label_sessions(i, "15m")[0]


def test_labels_summer_and_winter():
    # 9 Mar 2026: US clocks changed on 8 Mar (EDT, UTC-4). 2 Nov 2026: back to EST (UTC-5) on 1 Nov.
    for day in ("2026-03-09", "2026-11-02", "2026-01-05", "2026-07-06"):
        assert _lab(f"{day} 04:00") == "pre"
        assert _lab(f"{day} 09:15") == "pre"
        assert _lab(f"{day} 09:30") == "regular"
        assert _lab(f"{day} 15:45") == "regular"
        assert _lab(f"{day} 16:00") == "post"
        assert _lab(f"{day} 19:45") == "post"
        assert _lab(f"{day} 20:00") == "closed"
        assert _lab(f"{day} 03:45") == "closed"


def test_utc_input_across_dst():
    # 13:30 UTC is 09:30 in summer (regular) but 08:30 in winter (pre-market)
    summer = pd.DatetimeIndex([pd.Timestamp("2026-07-06 13:30", tz="UTC")])
    winter = pd.DatetimeIndex([pd.Timestamp("2026-01-05 13:30", tz="UTC")])
    assert label_sessions(summer, "15m")[0] == "regular"
    assert label_sessions(winter, "15m")[0] == "pre"


def test_weekend_and_daily():
    sat = pd.DatetimeIndex([pd.Timestamp("2026-11-07 10:00", tz="America/New_York")])
    assert label_sessions(sat, "1h")[0] == "closed"
    assert label_sessions(sat, "1d")[0] == "regular"
