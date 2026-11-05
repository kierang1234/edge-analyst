import pandas as pd

from quantscreen.data.base import BarProvider, check_bars
from quantscreen.data.store import BarStore


class FakeProvider(BarProvider):
    name = "fake"

    def __init__(self, frame):
        self.frame = frame

    def bars(self, symbol, tf, start=None, end=None):
        df = self.frame
        return check_bars(df[df.index >= start] if start is not None else df)

    def limits(self):
        return {}


def test_write_twice_keeps_one_copy(tmp_path, sessions):
    s = BarStore(tmp_path / "b.db")
    bars = check_bars(sessions(3))
    s.write("fake", "QQQ", "15m", bars)
    s.write("fake", "QQQ", "15m", bars)
    got = s.load("QQQ", "15m", "fake")
    assert len(got) == len(bars) == 78
    assert (got["Session"] == "regular").all()
    assert str(got.index.tz) == "UTC"


def test_incremental_update_appends(tmp_path, sessions):
    s = BarStore(tmp_path / "b.db")
    full = sessions(5)
    p = FakeProvider(full.iloc[:52])
    s.update("QQQ", "15m", p)
    assert len(s.load("QQQ", "15m", "fake")) == 52
    p.frame = full
    s.update("QQQ", "15m", p)
    got = s.load("QQQ", "15m", "fake")
    assert len(got) == len(full)
    assert got.index.is_monotonic_increasing


def test_weekly_built_from_daily(tmp_path):
    s = BarStore(tmp_path / "b.db")
    idx = pd.bdate_range("2026-10-05", "2026-10-16", tz="UTC")  # two full weeks
    d = pd.DataFrame({"Open": range(10), "High": [x + 1 for x in range(10)], "Low": range(10),
                      "Close": [x + .5 for x in range(10)], "Volume": [100] * 10}, index=idx, dtype=float)
    s.write("fake", "AAPL", "1d", check_bars(d))
    s.update("AAPL", "1w", FakeProvider(d))
    w = s.load("AAPL", "1w", "fake")
    assert len(w) == 2
    assert w["Volume"].tolist() == [500, 500]
    assert w["Open"].iloc[0] == 0 and w["Close"].iloc[0] == 4.5 and w["High"].iloc[1] == 10
