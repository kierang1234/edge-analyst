"""Daily bars still forming never reach the store (1 Dec 2026: a part-day Nikkei bar was stored at 00:54 UTC)."""
import pandas as pd

from quantscreen.data.yahoo import drop_forming_daily


def _df(days):
    idx = pd.DatetimeIndex([pd.Timestamp(d, tz="UTC") for d in days])
    return pd.DataFrame({"Close": range(len(days))}, index=idx)


def test_asian_next_day_bar_dropped():
    df = _df(["2026-11-27", "2026-11-30", "2026-12-01"])  # Tokyo trading on 1 Dec while New York is still 30 Nov evening
    out = drop_forming_daily(df, pd.Timestamp("2026-12-01 00:54", tz="UTC"))
    assert str(out.index[-1].date()) == "2026-11-30"


def test_us_bar_kept_after_close_and_dropped_before():
    df = _df(["2026-11-27", "2026-11-30"])
    assert len(drop_forming_daily(df, pd.Timestamp("2026-12-01 00:54", tz="UTC"))) == 2  # 19:54 New York: 30 Nov is done
    assert len(drop_forming_daily(df, pd.Timestamp("2026-11-30 18:00", tz="UTC"))) == 1  # 13:00 New York: still trading
