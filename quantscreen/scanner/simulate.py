"""What a setup would have done, minute by minute, with the delays of a real alert (research/live_scanner/PREREG.md, "Timing")."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from ..data.sessions import ET, ny_close

MIN = 60 * 10 ** 9


@dataclass
class Minutes:
    """Regular-session 1m candles as arrays, with each session's start and end."""
    t: np.ndarray            # open times, ns UTC
    o: np.ndarray
    h: np.ndarray
    l: np.ndarray
    c: np.ndarray
    day: np.ndarray          # session number of each minute
    last: np.ndarray         # last minute of each session
    dates: list

    @classmethod
    def of(cls, d: pd.DataFrame) -> "Minutes":
        k = d.index.tz_convert(ET).normalize()
        first = np.r_[True, k[1:] != k[:-1]]
        no = np.cumsum(first) - 1
        return cls(d.index.as_unit("ns").asi8, *(d[x].to_numpy(float) for x in ("Open", "High", "Low", "Close")), no,
                   np.r_[np.flatnonzero(first)[1:] - 1, len(d) - 1], [x.date() for x in k[first]])


def blackout(t: int, news: np.ndarray, before: int, after: int) -> bool:
    k = np.searchsorted(news, t - after * MIN)
    return bool(k < len(news) and news[k] <= t + before * MIN)


def _first(x) -> int:
    return int(np.argmax(x)) if x.any() else 10 ** 9


def _exit(m: Minutes, s, a: int, b: int) -> tuple:
    """(bar, price, reason) from minute a's open to minute b's close; stop first when a minute touches both."""
    lo, hi = m.l[a:b + 1], m.h[a:b + 1]
    st, tg = (lo <= s.stop, hi >= s.target) if s.side > 0 else (hi >= s.stop, lo <= s.target)
    i, j = _first(st), _first(tg)
    if i == j == 10 ** 9:
        return b, m.c[b], "time"
    k = a + min(i, j)
    level, why = (s.stop, "stop") if i <= j else (s.target, "target")
    beyond = s.side * (m.o[k] - level) * (-1 if why == "stop" else 1) > 0
    return k, (m.o[k] if beyond else level), why


def run(m: Minutes, s, cfg: dict, cost_pct: float, year_long: float, year_short: float, news: np.ndarray, spread_pct: float) -> dict:
    """status: traded, missed, expired or news. r = after costs, r_gross = before, r_perfect = filled at the entry itself, after costs."""
    known = s.known.as_unit("ns").value if hasattr(s.known, "as_unit") else pd.Timestamp(s.known).value
    step = 15 if s.tf == "15m" else 60
    close = ny_close(s.known.tz_convert(ET).date()).tz_convert("UTC").as_unit("ns").value
    a0, a1 = np.searchsorted(m.t, [known, known + cfg["candle_delay_min"] * MIN])
    end = np.searchsorted(m.t, min(close, known + cfg["expiry_candles"][s.tf] * step * MIN))
    half = s.entry * spread_pct / 200
    touch = lambda a, b: (m.l[a:b] + half <= s.entry) if s.side > 0 else (m.h[a:b] - half >= s.entry)
    reach = lambda a, b: (m.h[a:b] >= s.target) if s.side > 0 else (m.l[a:b] <= s.target)
    if a1 >= end:
        return {"status": "expired"}
    if touch(a0, a1).any() or reach(a0, a1).any():
        return {"status": "missed"}
    nb, na = cfg["news_before_min"], cfg["news_after_min"]
    if blackout(int(m.t[a1]), news, nb, na):
        return {"status": "news"}
    i, j = _first(touch(a1, end)), _first(reach(a1, end))
    if i == 10 ** 9 and j == 10 ** 9:
        return {"status": "expired"}
    if j <= i:
        return {"status": "missed"}
    k = a1 + i
    if blackout(int(m.t[k]) + MIN, news, nb, na):
        return {"status": "news"}
    return after_entry(m, s, k, int(m.t[k]) + MIN, cfg, cost_pct, year_long, year_short)


def after_entry(m: Minutes, s, k: int, alert: int, cfg: dict, cost_pct: float, year_long: float, year_short: float) -> dict:
    """What followed an ENTRY alert sent at `alert` (ns UTC), price having reached the entry in minute k. Used by the backtest and by live tracking."""
    risk = abs(s.entry - s.stop)
    reach = lambda a, b: (m.h[a:b] >= s.target) if s.side > 0 else (m.l[a:b] <= s.target)
    f = int(np.searchsorted(m.t, alert + cfg["fill_delay_min"] * MIN))
    if f >= len(m.t) or m.day[f] != m.day[k]:
        return {"status": "expired", "touched": True, "alert": pd.Timestamp(alert, tz="UTC")}
    d = min(m.day[k] + cfg["hold_sessions"][s.tf] - 1, len(m.last) - 1)
    b = int(m.last[d])
    year = year_long if s.side > 0 else year_short

    def result(fill, x, price):
        nights = (m.dates[m.day[x]] - m.dates[m.day[k]]).days
        gross = s.side * (price - fill) / risk
        cost = s.entry * (cost_pct + year / 365 * nights) / 100 / risk
        return gross, cost
    out = {"status": "traded", "alert": pd.Timestamp(alert, tz="UTC"), "entry_time": pd.Timestamp(m.t[f], tz="UTC")}
    px, pp, pw = _exit(m, s, k + 1, b)                               # perfect fill: the touching minute can only lose
    if (m.l[k] <= s.stop) if s.side > 0 else (m.h[k] >= s.stop):
        px, pp = k, s.stop
    g, c = result(s.entry, px, pp)
    out["r_perfect"] = g - c
    st = (m.l[k:f] <= s.stop) if s.side > 0 else (m.h[k:f] >= s.stop)
    tg = reach(k, f)
    if st.any() and _first(st) <= _first(tg):
        x = k + _first(st)
        g, c = result(s.entry, x, s.stop)
        why, fill = "stop before fill", s.entry
    elif tg.any():
        return {"status": "missed", "touched": True, "alert": pd.Timestamp(alert, tz="UTC")}
    else:
        fill = m.o[f]
        if s.side * (fill - s.stop) <= 0:
            g, c = result(s.entry, f, s.stop)
            x, why, fill = f, "stop before fill", s.entry
        elif s.side * (s.target - fill) <= 0:
            return {"status": "missed", "touched": True, "alert": pd.Timestamp(alert, tz="UTC")}
        else:
            x, price, why = _exit(m, s, f, b)
            g, c = result(fill, x, price)
    return {**out, "fill": float(fill), "exit_time": pd.Timestamp(m.t[x], tz="UTC") + pd.Timedelta(minutes=1), "why": why,
            "r_gross": float(g), "cost_r": float(c), "r": float(g - c)}
