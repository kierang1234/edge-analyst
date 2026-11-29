"""Filter tests (research/registry.md 'Filter tests'): each fixed filter applied to a strategy's walk-forward record.

The record was picked walk-forward, so a fixed filter applied to it is an out-of-sample test of the filter. Every filter x cell is a
counted trial (TESTS_PER_CELL). Only data public before the signal: previous completed daily bars, filings by public date.
"""
from __future__ import annotations

import sqlite3
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from . import data as D
from .protocol import day_ci

ROOT = Path(__file__).resolve().parents[2]
NAMES = ("trend200", "vix_term", "vix_level", "events", "rvol", "insider90")
TESTS_PER_CELL = len(NAMES)


def _ny_date(ts: pd.Series) -> pd.DatetimeIndex:
    return pd.DatetimeIndex(ts.dt.tz_convert("America/New_York").dt.normalize().dt.tz_localize(None))


def _prev_daily(symbol: str, dates: pd.DatetimeIndex, col: str) -> np.ndarray:
    d = D.daily(symbol)
    if d.empty:
        return np.full(len(dates), np.nan)
    s = d[col].shift(1)  # the value at the close BEFORE the signal's session
    s.index = s.index.tz_localize(None) if s.index.tz is not None else s.index
    return s.reindex(dates).to_numpy(float)


@lru_cache(maxsize=1)
def event_days() -> set:
    """FOMC decision days (data/altdata.db, 2021 on) and NFP days (first Friday of the month: approximate, 2008 on)."""
    days = set()
    db = ROOT / "data" / "altdata.db"
    if db.exists():
        con = sqlite3.connect(db)
        for (ts,) in con.execute("select ts_utc from events where kind='fomc'"):
            days.add(pd.Timestamp(ts[:10]))
        con.close()
    for m in pd.date_range("2008-01-01", "2027-01-01", freq="MS"):
        f = m + pd.offsets.Week(weekday=4) if m.weekday() != 4 else m
        days.add(pd.Timestamp(f.date()))
    return days


@lru_cache(maxsize=1)
def insider_buys() -> pd.DataFrame:
    db = ROOT / "data" / "altdata.db"
    if not db.exists():
        return pd.DataFrame(columns=["symbol", "filing_date", "value"])
    con = sqlite3.connect(db)
    t = pd.read_sql("select symbol, filing_date, code, value from insider where code in ('P','S')", con)
    con.close()
    t["filing_date"] = pd.to_datetime(t["filing_date"])
    t["signed"] = np.where(t["code"] == "P", 1, -1) * t["value"].fillna(0).abs()
    return t


def masks(rec: pd.DataFrame, meta: dict, group: str) -> dict:
    d = _ny_date(rec["signal_time"])
    side = rec["side"].to_numpy(int)
    ctx = D.context()
    cidx = ctx.index.tz_localize(None) if ctx.index.tz is not None else ctx.index
    ctx = ctx.set_axis(cidx)
    out = {}
    trend = np.zeros(len(rec))
    for s in rec["symbol"].unique():
        k = (rec["symbol"] == s).to_numpy()
        ref = "QQQ" if group == "stocks" else s
        c, m = _prev_daily(ref, d[k], "Close"), _prev_daily(ref, d[k], "sma200")
        trend[k] = np.sign(c - m)
    out["trend200"] = (trend * side) > 0
    vr = ctx["vix_ratio"].reindex(d).to_numpy(float)
    out["vix_term"] = np.where(side > 0, vr < 1, vr >= 1)
    vx = ctx["vix"].reindex(d).to_numpy(float)
    out["vix_level"] = np.where(side > 0, vx < 25, True)
    ev = event_days()
    if meta["tf"] == "1d":
        fd, xd = _ny_date(rec["fill_time"]), _ny_date(rec["exit_time"])
        out["events"] = np.array([not any((a + pd.Timedelta(days=k)) in ev for k in range(-1, (b - a).days + 2)) for a, b in zip(fd, xd)])
    else:
        out["events"] = np.array([x not in ev for x in d])  # intraday: no FOMC / NFP on the session (NFP is pre-open; FOMC 14:00 ET)
    if meta["tf"] != "1d" and "rvol" in rec:
        out["rvol"] = rec["rvol"].to_numpy(float) >= 1.5
    if group == "stocks":
        ib = insider_buys()
        ok = []
        for s, t in zip(rec["symbol"], d):
            x = ib[(ib["symbol"] == s) & (ib["filing_date"] < t) & (ib["filing_date"] >= t - pd.Timedelta(days=90))]
            ok.append(x["signed"].sum() > 0)
        out["insider90"] = np.array(ok)
    return out


def apply_all(rec: pd.DataFrame, meta: dict, group: str) -> dict:
    if rec.empty:
        return {}
    base = rec["net_r"].mean()
    res = {}
    for k, m in masks(rec, meta, group).items():
        g = rec[np.asarray(m, bool)]
        if len(g) < 10:
            res[k] = {"trades": int(len(g)), "win_pct": None, "avg_r": float("nan"), "delta_r": float("nan"), "ci95": None}
            continue
        r = g["net_r"].to_numpy(float)
        lo, hi = day_ci(r, _ny_date(g["signal_time"]).date)
        res[k] = {"trades": int(len(g)), "win_pct": round(float((r > 0).mean() * 100), 1), "avg_r": round(float(r.mean()), 4),
                  "delta_r": round(float(r.mean() - base), 4), "ci95": [None if lo is None else round(lo, 4), None if hi is None else round(hi, 4)]}
    return res
