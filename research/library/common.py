"""Shared pieces for the strategy-library study (research/library/PREREG.md): bar loaders with pre-market levels, the operational
sweep / BOS / hold definitions, session-close and time-stop indices, macro event times and order construction.

Every value read at bar i uses bars up to and including i (completed) and items public by bar i's close."""
from __future__ import annotations

import sqlite3
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from research.harness import data as D
from quantscreen.lib.data.base import NYSE_BDAY, et_time
from research.library.fetch import load as cache_load

ROOT = Path(__file__).resolve().parents[2]
NY = "America/New_York"
BAR_MIN = {"5m": 5, "15m": 15, "1h": 60, "4h": 240, "1d": 1440}


# ---------------------------------------------------------------- bars
def _add_basics(df: pd.DataFrame, tf: str) -> pd.DataFrame:
    ny = df.index.tz_convert(NY)
    df["date"] = pd.to_datetime(ny.date)
    df["tod"] = ny.hour * 60 + ny.minute
    df["atr_bar"] = D.atr(df["High"].to_numpy(float), df["Low"].to_numpy(float), df["Close"].to_numpy(float))
    return df


@lru_cache(maxsize=48)
def intraday(sym: str, tf: str = "5m", keep_pre: bool = False) -> pd.DataFrame:
    """Alpaca bars, regular session (plus pre-market rows if keep_pre), with per-day: day_open, prev_close (regular), vwap (regular),
    cumulative RVOL (regular, vs the same time of day over the previous 20 sessions), pm_high / pm_low (04:00-09:30, known from
    09:30), and the previous completed day's daily values (datr, dsma20, pdh, pdl, h20, l20, h20c)."""
    raw = D.store().load(sym, tf, "alpaca")
    if raw.empty:
        return raw
    raw = raw[(raw["High"] >= raw["Low"])]
    raw = raw[~raw.index.duplicated(keep="last")]
    raw = _add_basics(raw.copy(), tf)
    pre = raw[(raw["Session"] == "pre") & (raw["tod"] >= 240)]
    pm = pre.groupby("date").agg(pm_high=("High", "max"), pm_low=("Low", "min"))
    reg = raw[raw["Session"] == "regular"].copy()
    g = reg.groupby("date")
    reg["day_open"] = g["Open"].transform("first")
    reg["prev_close"] = reg["date"].map(g["Close"].last().shift(1))
    tp = (reg["High"] + reg["Low"] + reg["Close"]) / 3
    reg["vwap"] = ((tp * reg["Volume"]).groupby(reg["date"]).cumsum() / reg["Volume"].groupby(reg["date"]).cumsum().replace(0, np.nan))
    reg["cumvol"] = reg["Volume"].groupby(reg["date"]).cumsum()
    piv = reg.pivot_table(index="date", columns="tod", values="cumvol", aggfunc="last")
    base = piv.rolling(20, min_periods=10).mean().shift(1)
    key = base.stack()
    reg["cum_rvol"] = reg["cumvol"].to_numpy() / pd.Series(list(zip(reg["date"], reg["tod"]))).map(key.to_dict()).to_numpy()
    reg["bar_n"] = reg.groupby("date").cumcount()
    out = pd.concat([reg, raw[raw["Session"] == "pre"]]) if keep_pre else reg
    out = out.sort_index()
    out = out.join(pm, on="date")
    d = D.daily(sym)
    if not d.empty:
        dd = pd.DataFrame({"datr": d["atr"], "dsma20": d["sma20"], "dclose": d["Close"], "pdh": d["High"], "pdl": d["Low"],
                           "h20": d["High"].rolling(20).max(), "l20": d["Low"].rolling(20).min(),
                           "h20c": d["Close"].rolling(20).max()})
        dd.index = dd.index.tz_localize(None) if dd.index.tz is not None else dd.index
        # each intraday date gets the LAST COMPLETED session before it (works on the live day, when today's daily row doesn't exist)
        pos = dd.index.searchsorted(out["date"].to_numpy(), side="left") - 1
        vals = dd.to_numpy(float)[np.clip(pos, 0, None)]
        vals[pos < 0] = np.nan
        for n, col in enumerate(dd.columns):
            out[col] = vals[:, n]
    return out


def resample(df: pd.DataFrame, minutes: int) -> pd.DataFrame:
    """Regular-session bars of `minutes` built from completed smaller bars (bar open label), per day."""
    reg = df[df.get("Session", "regular") == "regular"] if "Session" in df else df
    slot = (reg["tod"] - 570) // minutes
    g = reg.groupby([reg["date"], slot])
    out = pd.DataFrame({"Open": g["Open"].first(), "High": g["High"].max(), "Low": g["Low"].min(), "Close": g["Close"].last(),
                        "Volume": g["Volume"].sum(), "ts": g.apply(lambda x: x.index[0]),
                        "vwap": g["vwap"].last(), "cum_rvol": g["cum_rvol"].last()})
    keep = [c for c in ("prev_close", "day_open", "pm_high", "pm_low", "datr", "h20", "l20", "dsma20") if c in reg]
    for c in keep:
        out[c] = g[c].last()
    out = out.reset_index(drop=True).set_index("ts").sort_index()
    return _add_basics(out, f"{minutes}m")


@lru_cache(maxsize=48)
def hourly(sym: str) -> pd.DataFrame:
    h = D.intraday(sym, "1h", "alpaca")
    if h.empty:
        return h
    return h


@lru_cache(maxsize=24)
def four_hour(sym: str) -> pd.DataFrame:
    f = D.four_hour(sym)
    if f.empty:
        return f
    return f


def daily(sym: str) -> pd.DataFrame:
    return D.daily(sym)


# ---------------------------------------------------------------- calendar helpers
def last_bar_by(df: pd.DataFrame, end_tod: int = 955) -> np.ndarray:
    """For each bar: index of the day's last regular bar that CLOSES by end_tod (minutes, New York)."""
    width = int(np.median(np.diff(df["tod"].to_numpy()))) if len(df) > 2 else 5
    width = max(width, 5)
    reg = (df["tod"] >= 570) & (df["tod"] + width <= end_tod)
    pos = pd.Series(np.where(reg, np.arange(len(df)), -1), index=df.index)
    last = pos.groupby(df["date"].to_numpy()).transform("max").to_numpy()
    return last


def sessions_later(df: pd.DataFrame, k: int) -> np.ndarray:
    """For each bar: index of the last bar of the session k sessions after this bar's session (k=0: this session's last bar)."""
    dates = df["date"].to_numpy()
    u, first = np.unique(dates, return_index=True)
    last = np.r_[first[1:] - 1, len(df) - 1]
    pos = np.searchsorted(u, dates)
    tgt = np.minimum(pos + k, len(u) - 1)
    return last[tgt]


def nfp_dates(y0: int = 2015, y1: int = 2026) -> list:
    """BLS rule: the Employment Situation comes out on the third Friday after the reference week (the week, Sun-Sat, containing the
    12th). Exceptions (holidays, shutdowns) are not modelled; a wrong date only adds noise (nothing happens at 08:30)."""
    out = []
    for y in range(y0, y1 + 1):
        for m in range(1, 13):
            d12 = pd.Timestamp(y, m, 12)
            sat = d12 + pd.Timedelta(days=(5 - d12.weekday()) % 7)
            out.append((sat + pd.Timedelta(days=6 + 14)).date())
    return out


def ism_dates(y0: int = 2015, y1: int = 2026) -> list:
    """ISM manufacturing PMI: the first business (NYSE) day of each month, 10:00 New York."""
    return [NYSE_BDAY.rollforward(pd.Timestamp(y, m, 1)).date() for y in range(y0, y1 + 1) for m in range(1, 13)]


@lru_cache(maxsize=1)
def macro_events() -> pd.DataFrame:
    """FOMC 14:00, ISM 10:00, NFP 08:30 New York as UTC times."""
    fomc = pd.to_datetime(pd.read_csv(ROOT / "research" / "lab" / "fomc_dates.csv")["decision_date"])
    rows = [("FOMC", t) for t in et_time(fomc, "14:00")]
    rows += [("ISM", t) for t in et_time(pd.to_datetime(ism_dates()), "10:00")]
    rows += [("NFP", t) for t in et_time(pd.to_datetime(nfp_dates()), "08:30")]
    return pd.DataFrame(rows, columns=["kind", "t"]).sort_values("t").reset_index(drop=True)


# ---------------------------------------------------------------- operational definitions (PREREG "Operational definitions")
def bos_after(h, l, c, k: int, side: int, within: int, upto: int) -> int | None:
    """First bar i in (k, min(k+within, upto)] closing beyond the extreme of bars k..i-1 in `side`'s direction."""
    ext = h[k] if side > 0 else l[k]
    for i in range(k + 1, min(k + within, upto) + 1):
        if (c[i] > ext) if side > 0 else (c[i] < ext):
            return i
        ext = max(ext, h[i]) if side > 0 else min(ext, l[i])
    return None


def swept(h, l, c, i: int, level: float, side: int) -> bool:
    """Bullish sweep (side +1) of a level below: low under it, close back above. Bearish: high over it, close back below."""
    if not np.isfinite(level):
        return False
    return (l[i] < level and c[i] > level) if side > 0 else (h[i] > level and c[i] < level)


def holds(l, h, c, i: int, level: float, atr: float, side: int) -> bool:
    if not np.isfinite(level):
        return False
    return (l[i] <= level + 0.1 * atr and c[i] > level) if side > 0 else (h[i] >= level - 0.1 * atr and c[i] < level)


def order(i: int, side: int, stop: float, ref: float, atr: float, **kw) -> dict:
    """Market order at bar i+1's open; stop at least 0.25 ATR from the signal close; default targets 2R (half, then stop to entry) / 3R."""
    if np.isfinite(atr) and atr > 0:
        stop = min(stop, ref - 0.25 * atr) if side > 0 else max(stop, ref + 0.25 * atr)
    od = {"i": int(i), "side": int(side), "stop": float(stop), "targets": [(2.0, 0.5), (3.0, 0.5)], "be_after_t1": True}
    od.update(kw)
    return od


# ---------------------------------------------------------------- event data (cached by research.library.fetch)
def cached(name: str):
    x = cache_load(name)
    return {} if x is None else x


@lru_cache(maxsize=1)
def insider() -> pd.DataFrame:
    from quantscreen.lib.features.events import insider_public
    con = sqlite3.connect(ROOT / "data" / "altdata.db")
    df = pd.read_sql("select symbol, filing_date, owner_cik, code, value from insider where code in ('P','S')", con)
    return insider_public(df)


class Before:
    """Value of a daily series as of the last session BEFORE a given day (no row for the day itself needed)."""

    def __init__(self, series: pd.Series):
        s = series.copy()
        s.index = s.index.tz_localize(None) if s.index.tz is not None else s.index
        self.idx, self.val = s.index.normalize(), s.to_numpy()

    def get(self, day, default=np.nan):
        p = self.idx.searchsorted(pd.Timestamp(day).tz_localize(None) if pd.Timestamp(day).tzinfo else pd.Timestamp(day), "left") - 1
        return self.val[p] if p >= 0 else default


def items_between(df: pd.DataFrame, a, b) -> pd.DataFrame:
    if df is None or len(df) == 0:
        return df.iloc[0:0] if df is not None else pd.DataFrame()
    p = df["public_utc"]
    return df[(p > a) & (p <= b)]
