import numpy as np
import pandas as pd

from quantscreen.data.base import check_bars
from quantscreen.data.quality import check_frame
from quantscreen.data.sessions import label_sessions


def _frame(bars):
    b = check_bars(bars)
    return b.assign(Session=label_sessions(b.index, "15m"))


def test_clean_data_has_no_findings(sessions):
    q = check_frame(_frame(sessions(10)), "15m")
    assert q["short_days"] == 0 and q["bad_ohlc"] == 0 and q.get("outliers", 0) == 0 and q["zero_volume_regular"] == 0


def test_detects_gap_bad_bar_outlier_zero_volume(sessions):
    b = sessions(10).copy()
    b = b.drop(b.index[100])                       # gap: one missing bar
    b.iloc[150, b.columns.get_loc("High")] = b["Low"].iloc[150] - 1   # high below low
    b.iloc[200:, :4] = b.iloc[200:, :4] * 1.3      # +30% jump: outlier
    b.iloc[220, b.columns.get_loc("Volume")] = 0   # zero volume in the session
    q = check_frame(_frame(b), "15m")
    assert q["short_days"] == 1
    assert q["bad_ohlc"] == 1
    assert q["outliers"] >= 1
    assert q["zero_volume_regular"] == 1


def test_duplicates_are_counted_at_fetch(sessions):
    b = sessions(2)
    dup = pd.concat([b, b.iloc[:3]])
    out = check_bars(dup)
    assert out.attrs["dropped_duplicates"] == 3 and len(out) == len(b)


def test_staleness():
    idx = pd.DatetimeIndex([pd.Timestamp("2026-11-04 14:30", tz="UTC") + pd.Timedelta(minutes=15 * i) for i in range(40)])
    df = pd.DataFrame({"Open": 1.0, "High": 1.1, "Low": 0.9, "Close": 1.0, "Volume": 10.0}, index=idx)
    df["Session"] = label_sessions(idx, "15m")
    q = check_frame(df, "15m", now=idx[-1] + pd.Timedelta(minutes=45))
    assert q["stale_min"] == 30
