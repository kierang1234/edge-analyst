"""Relative volume against the same time of day.

Dividing today's volume so far by a full day's average makes a real surge look weak early in the
session. Here, each regular-session bar is compared with the same time slot over the previous N
sessions (earlier sessions only, so no look-ahead).
"""
from __future__ import annotations

import pandas as pd

from .sessions import REGULAR, et_dates, label_sessions, minutes_since_open


def _table(bars: pd.DataFrame, tf: str) -> tuple:
    reg = bars[label_sessions(bars.index, tf) == REGULAR]
    t = pd.DataFrame({"date": et_dates(reg.index), "slot": minutes_since_open(reg.index),
                      "v": reg["Volume"].to_numpy()}, index=reg.index)
    vol = t.pivot_table(index="date", columns="slot", values="v", aggfunc="sum").sort_index()
    return t, vol


def rvol_time_of_day(bars: pd.DataFrame, tf: str = "15m", lookback: int = 20, min_sessions: int = 5) -> pd.DataFrame:
    """For every regular-session bar: cum_rvol = today's volume so far / the average volume up to the
    same slot over the previous `lookback` sessions; slot_rvol = this bar's volume / the same slot's
    average. NaN until `min_sessions` earlier sessions exist."""
    t, vol = _table(bars, tf)
    if vol.empty:
        return pd.DataFrame(columns=["cum_rvol", "slot_rvol"])
    cum = vol.fillna(0).cumsum(axis=1).where(vol.notna())
    base_cum = cum.shift(1).rolling(lookback, min_periods=min_sessions).mean()
    base_slot = vol.shift(1).rolling(lookback, min_periods=min_sessions).mean()
    r_cum, r_slot = cum / base_cum, vol / base_slot
    look = lambda tbl: [tbl.at[d, s] if d in tbl.index and s in tbl.columns else float("nan")
                        for d, s in zip(t["date"], t["slot"])]
    return pd.DataFrame({"cum_rvol": look(r_cum), "slot_rvol": look(r_slot)}, index=t.index)


def rvol_now(bars: pd.DataFrame, tf: str = "15m", lookback: int = 20) -> float | None:
    """Latest regular-session cumulative RVOL, or None if there isn't enough history."""
    r = rvol_time_of_day(bars, tf, lookback)
    if r.empty or pd.isna(r["cum_rvol"].iloc[-1]):
        return None
    return round(float(r["cum_rvol"].iloc[-1]), 2)
