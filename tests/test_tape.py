import numpy as np
import pandas as pd

from quantscreen import tape


def _raw(days, last_vol=200.0):
    idx = pd.bdate_range(end=days[-1], periods=len(days)) if False else pd.DatetimeIndex(days)
    close = pd.DataFrame({s: np.linspace(100, 110, len(idx)) for s in tape.TAPE.values()}, index=idx)
    vol = pd.DataFrame({s: [100.0] * (len(idx) - 2) + [last_vol, 50.0] for s in tape.TAPE.values()}, index=idx)
    vol["EURUSD=X"] = 0.0
    return pd.concat({"Close": close, "Volume": vol}, axis=1)


def test_change_is_against_the_last_completed_close_and_running_bar_is_price():
    days = list(pd.bdate_range("2026-10-01", "2026-12-07"))
    now = pd.Timestamp("2026-12-07 15:00", tz="America/New_York").timestamp()  # Monday 10:00 NY: today's bar is running
    raw = _raw(days)
    out = tape.build(fetch=lambda s: pd.DataFrame({"Close": raw["Close"][s], "Volume": raw["Volume"][s]}), now=now)
    r = next(x for x in out["rows"] if x["market"] == "US100")
    c = np.linspace(100, 110, len(days))
    assert r["running"] is True and r["last"] == round(c[-1], 2)
    assert r["prev_close"] == round(c[-2], 2)
    assert r["chg_pct"] == round((c[-1] / c[-2] - 1) * 100, 2)
    assert r["vol_ratio"] == 2.0  # the last COMPLETED session (200) over the 20 before it (100); today's partial volume ignored


def test_no_volume_is_none_and_missing_market_listed():
    days = list(pd.bdate_range("2026-10-01", "2026-12-07"))
    now = pd.Timestamp("2026-12-07 22:00", tz="UTC").timestamp()  # 17:00 NY: today is complete
    raw = _raw(days)
    raw[("Close", "^VIX")] = np.nan
    out = tape.build(fetch=lambda s: pd.DataFrame({"Close": raw["Close"][s], "Volume": raw["Volume"][s]}), now=now)
    eur = next(x for x in out["rows"] if x["market"] == "EURUSD")
    assert eur["vol_ratio"] is None and eur["running"] is False
    assert "VIX" in out["missing"]
