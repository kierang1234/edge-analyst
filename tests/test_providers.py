import pandas as pd
import pytest

from quantscreen.data import alpaca
from quantscreen.data.base import check_bars, weekly_from_daily
from quantscreen.data.providers import get_provider


def test_check_bars_contract():
    idx = pd.DatetimeIndex(["2026-11-04 10:00", "2026-11-04 09:45", "2026-11-04 10:00"], tz="America/New_York")
    df = pd.DataFrame({"Open": [1, 2, 3], "High": [1, 2, 3], "Low": [1, 2, 3], "Close": [1, None, 3],
                       "Volume": [1, 1, 1], "Extra": 0}, index=idx)
    out = check_bars(df)
    assert list(out.columns) == ["Open", "High", "Low", "Close", "Volume"]
    assert str(out.index.tz) == "UTC" and out.index.is_monotonic_increasing and out.index.is_unique
    assert not out["Close"].isna().any()


def test_naive_index_rejected():
    df = pd.DataFrame({"Open": [1], "High": [1], "Low": [1], "Close": [1], "Volume": [1]},
                      index=pd.DatetimeIndex(["2026-11-04"]))
    with pytest.raises(ValueError):
        check_bars(df)


def test_alpaca_unavailable_without_keys(monkeypatch, tmp_path):
    monkeypatch.delenv("APCA_API_KEY_ID", raising=False)
    monkeypatch.delenv("APCA_API_SECRET_KEY", raising=False)
    monkeypatch.setattr(alpaca, "ROOT", tmp_path)
    monkeypatch.setattr(alpaca, "load_dotenv", lambda path=None: None)
    p = alpaca.AlpacaBars()
    assert p.available is False
    with pytest.raises(RuntimeError, match="keys not set"):
        p.bars("QQQ", "1d")


def test_alpaca_errors_never_contain_keys(monkeypatch):
    monkeypatch.setenv("APCA_API_KEY_ID", "FAKEKEY123")
    monkeypatch.setenv("APCA_API_SECRET_KEY", "FAKESECRET456")

    class Resp:
        status_code = 403
        text = "forbidden"

    import requests
    monkeypatch.setattr(requests, "get", lambda *a, **k: Resp())
    with pytest.raises(RuntimeError) as e:
        alpaca.AlpacaBars().bars("QQQ", "1d")
    assert "FAKEKEY123" not in str(e.value) and "FAKESECRET456" not in str(e.value)


def test_get_provider():
    assert get_provider("yahoo").name == "yahoo"
    with pytest.raises(ValueError):
        get_provider("nope")


def test_weekly_from_daily_stamps_first_day():
    idx = pd.bdate_range("2026-10-05", periods=5, tz="UTC")
    d = pd.DataFrame({"Open": 1.0, "High": 2.0, "Low": 0.5, "Close": 1.5, "Volume": 10.0}, index=idx)
    w = weekly_from_daily(d)
    assert len(w) == 1 and w.index[0] == idx[0] and w["Volume"].iloc[0] == 50
