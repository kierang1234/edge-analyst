"""Yahoo's empty 5-day intraday answer around a holiday: the 1-month request stands in, trimmed, with the bars' own times."""
import pandas as pd
import pytest

from quantscreen import providers


def _provider(monkeypatch, frames):
    monkeypatch.setattr(providers, "_cached", lambda key, ttl, fn: fn())
    y = providers.YahooProvider("GC=F")
    asked = []

    class T:
        def history(self, period, interval, auto_adjust):
            asked.append(period)
            return frames.get(period, pd.DataFrame())
    y.t = T()
    return y, asked


def _bars(days):
    ix = pd.date_range("2026-12-01", periods=days * 96, freq="15min", tz="America/New_York")
    return pd.DataFrame({c: 1.0 for c in ("Open", "High", "Low", "Close", "Volume")}, index=ix)


def test_empty_five_days_falls_back_to_a_month(monkeypatch):
    month = _bars(30)
    y, asked = _provider(monkeypatch, {"1mo": month})
    df = y.prices("5d", "15m")
    assert asked == ["5d", "1mo"] and df.index[-1] == month.index[-1]
    assert df.index[-1] - df.index[0] <= pd.Timedelta(days=7)


def test_a_normal_answer_is_not_asked_twice_and_nothing_still_raises(monkeypatch):
    y, asked = _provider(monkeypatch, {"5d": _bars(5)})
    y.prices("5d", "5m")
    assert asked == ["5d"]
    y, _ = _provider(monkeypatch, {})
    with pytest.raises(RuntimeError):
        y.prices("5d", "15m")
