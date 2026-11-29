"""Everything a rulebook strategy needs for one market and execution timeframe, computed once, all causal.

Ctx(symbol, tf): regular-session bars (Alpaca SIP), the building blocks (quantscreen.engine.smc), per-day liquidity levels, the daily
bias, the 1h/4h/15m structure trends and the SMT partner. A value attached to bar i is known by bar i's OPEN at the latest
(higher-timeframe values from bars whose CLOSE is at or before bar i's open; day values from earlier days).
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd

from quantscreen.engine import smc as S
from research.harness import data as D

FUT = {"QQQ": "NQ=F", "SPY": "ES=F", "GLD": "GC=F", "DIA": "YM=F", "IWM": "RTY=F"}
PARTNER = {"QQQ": "SPY", "SPY": "QQQ"}
MIN = {"1m": 1, "5m": 5, "15m": 15, "30m": 30, "1h": 60}
START = pd.Timestamp("2020-01-01", tz="UTC")


def bars(symbol: str, tf: str) -> pd.DataFrame:
    if tf == "30m":
        b = bars(symbol, "15m")
        g = b.groupby([b["date"], b["tod"] // 30])
        out = pd.DataFrame({"Open": g["Open"].first(), "High": g["High"].max(), "Low": g["Low"].min(), "Close": g["Close"].last(),
                            "Volume": g["Volume"].sum(), "ts": g.apply(lambda x: x.index[0])}).reset_index(drop=True).set_index("ts")
        out.index.name = "ts_utc"
        return _decorate(out.sort_index())
    df = D.store().load(symbol, tf, "alpaca")
    df = df[(df["Session"] == "regular") & (df["High"] >= df["Low"]) & (df.index >= START)]
    df = df[~df.index.duplicated(keep="last")]
    return _decorate(df)


def _decorate(df: pd.DataFrame) -> pd.DataFrame:
    ny = df.index.tz_convert("America/New_York")
    df = df.copy()
    df["date"] = pd.to_datetime(ny.date)
    df["tod"] = ny.hour * 60 + ny.minute
    return df


def htf_asof(exec_idx: pd.DatetimeIndex, htf_idx: pd.DatetimeIndex, htf_minutes: int, values: np.ndarray) -> np.ndarray:
    """For each exec bar: the value of the latest HTF bar that CLOSED at or before the exec bar's open."""
    close_t = htf_idx + pd.Timedelta(minutes=htf_minutes)
    pos = np.searchsorted(close_t.values, exec_idx.values, side="right") - 1
    out = np.full(len(exec_idx), np.nan)
    ok = pos >= 0
    out[ok] = np.asarray(values, float)[pos[ok]]
    return out


@lru_cache(maxsize=8)
def futures_sessions(symbol: str) -> pd.DataFrame:
    """Asia / London highs and lows per NY trading day from Yahoo 1h futures, scaled to the proxy by the previous day's close ratio.
    Index: trading day. Only days the futures data covers (mid-2024 on)."""
    f = FUT.get(symbol)
    if not f:
        return pd.DataFrame()
    fb = D.store().load(f, "1h", "yahoo")
    if fb.empty:
        return pd.DataFrame()
    lv = S.session_levels(fb).reset_index()
    lv = lv[lv["s"].isin(["asia", "london"])]
    # ratio proxy/futures from the 15:00-16:00 ET futures bar and the proxy's regular close, per NY date
    ny = fb.index.tz_convert("America/New_York")
    fc = pd.Series(fb["Close"].to_numpy(float), index=pd.to_datetime(ny.date))[(ny.hour == 15)]
    pc = D.daily(symbol)["Close"]
    pc.index = pc.index.tz_localize(None) if pc.index.tz is not None else pc.index
    ratio = (pc / fc.groupby(level=0).last()).dropna()
    out = lv.pivot_table(index="d", columns="s", values=["high", "low"])
    out.columns = [f"{s}_{k}" for k, s in out.columns]
    r = ratio.reindex(out.index, method="ffill").shift(0)
    prev_r = ratio.shift(1).reindex(out.index, method="ffill")  # the previous day's ratio: known before the levels form
    rr = prev_r.fillna(r)
    for col in out.columns:
        out[col] = out[col] * rr
    return out.dropna(how="all")


class Ctx:
    def __init__(self, symbol: str, tf: str = "5m", df: pd.DataFrame | None = None):
        """df given = a light context (live / forward use): bars and day structure only, no stored higher timeframes or levels."""
        self.symbol, self.tf = symbol, tf
        light = df is not None
        df = _decorate(df) if light else bars(symbol, tf)
        self.df = df
        self.idx = df.index
        self.o, self.h, self.l, self.c = (df[k].to_numpy(float) for k in ("Open", "High", "Low", "Close"))
        self.n = len(df)
        self.a = S.atr(self.h, self.l, self.c)
        self.date = df["date"].to_numpy()
        self.tod = df["tod"].to_numpy()
        self.mins = MIN[tf]
        # blocks
        self.ev = S.bos_events(self.o, self.h, self.l, self.c, self.a)
        self.bos_at = {}
        for e in self.ev:
            self.bos_at.setdefault(e.i, []).append(e)
        self.fvg = S.fvgs(self.h, self.l, self.c, self.a)
        self.ifvg = S.ifvgs(self.fvg, self.c)
        self.obs = {e.i * 2 + (e.side > 0): S.order_block(self.o, self.h, self.l, self.c, e) for e in self.ev}
        self.bb = S.breaker_blocks([z for z in self.obs.values() if z], self.ev, self.c)
        self.bpr = S.bprs(self.fvg)
        self.fvg.sort(key=lambda z: z.born)
        self.ifvg.sort(key=lambda z: z.born)
        self.bb.sort(key=lambda z: z.born)
        self.fvg_born = [z.born for z in self.fvg]
        self.ifvg_born = [z.born for z in self.ifvg]
        self.bb_born = [z.born for z in self.bb]
        self.sw = S.confirmed_swings(self.h, self.l)
        self.press = {1: S.pressure_candle(self.o, self.h, self.l, self.c, 1), -1: S.pressure_candle(self.o, self.h, self.l, self.c, -1)}
        self.rsi = S.rsi(self.c)
        # day structure
        first = np.r_[True, self.date[1:] != self.date[:-1]]
        self.day_start = np.flatnonzero(first)
        self.day_end = np.r_[self.day_start[1:] - 1, self.n - 1]
        exit_tod = 15 * 60 + 45 - self.mins  # the bar that closes at 15:45 ET
        self.exit_at = {}
        for s0, s1 in zip(self.day_start, self.day_end):
            k = np.flatnonzero(self.tod[s0:s1 + 1] <= exit_tod)
            self.exit_at[s0] = s0 + int(k[-1]) if len(k) else s1
        self.day_of = np.repeat(np.arange(len(self.day_start)), self.day_end - self.day_start + 1)
        if light:
            self.htf, self.days, self.bias, self.trend15 = {}, {}, np.zeros(self.n), np.zeros(self.n)
            return
        self._htf()
        self._levels()
        self._bias()

    # ------------------------------------------------------------ higher timeframes
    def _htf(self):
        h1 = bars(self.symbol, "1h")
        b4 = D.four_hour(self.symbol)
        self.htf = {}
        for name, b, mins in (("1h", h1, 60), ("4h", b4, 240 if False else 0)):
            if b is None or b.empty:
                continue
            ho, hh, hl, hc = (b[k].to_numpy(float) for k in ("Open", "High", "Low", "Close"))
            sw = S.confirmed_swings(hh, hl)
            tr = S.structure_trend(ho, hh, hl, hc)
            if name == "4h":  # 4h bars: 09:30-13:30 and 13:30-16:00 ET
                ny = b.index.tz_convert("America/New_York")
                close = np.where(ny.hour * 60 + ny.minute < 13 * 60 + 30, 240, 150)
                close_t = b.index + pd.to_timedelta(close, unit="m")
                pos = np.searchsorted(close_t.values, self.idx.values, side="right") - 1
                get = lambda v, pos=pos: np.where(pos >= 0, np.asarray(v, float)[np.maximum(pos, 0)], np.nan)
            else:
                get = lambda v, b=b: htf_asof(self.idx, b.index, 60, v)
            self.htf[name] = {k: get(sw[k]) for k in ("sh", "sh_prev", "sl", "sl_prev")}
            self.htf[name]["trend"] = get(tr)
        b15 = bars(self.symbol, "15m")
        t15 = S.structure_trend(*(b15[k].to_numpy(float) for k in ("Open", "High", "Low", "Close")))
        self.trend15 = htf_asof(self.idx, b15.index, 15, t15)

    def _levels(self):
        d = D.daily(self.symbol)
        dd = d.copy()
        dd.index = dd.index.tz_localize(None) if dd.index.tz is not None else dd.index
        prev = dd[["High", "Low"]].shift(1)  # for day D: the previous session's high / low
        wk = dd[["High", "Low"]].resample("W-FRI").agg({"High": "max", "Low": "min"}).shift(1)
        fut = futures_sessions(self.symbol)
        self.days = {}
        for s0, s1 in zip(self.day_start, self.day_end):
            day = pd.Timestamp(self.date[s0])
            lv = {}
            if day in prev.index:
                lv["PDH"], lv["PDL"] = prev.loc[day, "High"], prev.loc[day, "Low"]
            w = wk[wk.index < day]
            if len(w):
                lv["PWH"], lv["PWL"] = w.iloc[-1]["High"], w.iloc[-1]["Low"]
            if len(fut) and day in fut.index:
                for k in ("asia_high", "asia_low", "london_high", "london_low"):
                    if k in fut.columns and np.isfinite(fut.loc[day, k]):
                        lv[k] = float(fut.loc[day, k])
            for name in ("1h", "4h"):
                if name in self.htf:
                    for k in ("sh", "sh_prev", "sl", "sl_prev"):
                        v = self.htf[name][k][s0]
                        if np.isfinite(v):
                            lv[f"{name}_{k}"] = float(v)
            am = np.flatnonzero((self.tod[s0:s1 + 1] >= 570) & (self.tod[s0:s1 + 1] < 720)) + s0
            if len(am):
                lv["_am"] = (float(self.h[am].max()), float(self.l[am].min()), int(am[-1]))
            self.days[s0] = {k: float(v) if not isinstance(v, tuple) else v for k, v in lv.items() if v is not None}

    def _bias(self):
        d = D.daily(self.symbol)["Close"]
        b = S.daily_bias(d)
        b.index = b.index.tz_localize(None) if b.index.tz is not None else b.index
        bp = b.shift(1)  # day D uses closes up to D-1
        self.bias = np.array([bp.get(pd.Timestamp(x), 0.0) for x in self.date], float)

    # ------------------------------------------------------------ level sets
    def levels(self, s0: int, i: int, kinds: tuple, side: int) -> list:
        """Liquidity levels on day s0 usable at bar i. side=+1: lows (to be swept for longs); -1: highs. kinds subset of
        {'session', 'pdhl', 'pwhl', 'htf', 'equal'}."""
        lv, out = self.days.get(s0, {}), []
        lo = side > 0
        if "session" in kinds:
            for k in (("asia_low", "london_low") if lo else ("asia_high", "london_high")):
                if k in lv:
                    out.append((k, lv[k]))
            am = lv.get("_am")
            if am and i > am[2]:
                out.append(("ny_am_low" if lo else "ny_am_high", am[1] if lo else am[0]))
        if "pdhl" in kinds and ("PDL" if lo else "PDH") in lv:
            out.append(("PDL" if lo else "PDH", lv["PDL" if lo else "PDH"]))
        if "pwhl" in kinds and ("PWL" if lo else "PWH") in lv:
            out.append(("PWL" if lo else "PWH", lv["PWL" if lo else "PWH"]))
        if "htf" in kinds:
            for name in ("1h", "4h"):
                for k in (("sl", "sl_prev") if lo else ("sh", "sh_prev")):
                    if f"{name}_{k}" in lv:
                        out.append((f"{name}_{'low' if lo else 'high'}", lv[f"{name}_{k}"]))
        if "equal" in kinds:
            a = self.a[i]
            p1, p2 = (self.sw["sl"][i], self.sw["sl_prev"][i]) if lo else (self.sw["sh"][i], self.sw["sh_prev"][i])
            if np.isfinite(p1) and np.isfinite(p2) and np.isfinite(a) and abs(p1 - p2) <= 0.1 * a:
                out.append(("equal_lows" if lo else "equal_highs", min(p1, p2) if lo else max(p1, p2)))
        return out

    def targets(self, s0: int, i: int, side: int, entry: float) -> list:
        """Opposite liquidity beyond the entry, nearest first: (name, price)."""
        cands = self.levels(s0, i, ("session", "pdhl", "pwhl", "htf", "equal"), -side)
        out = [(k, p) for k, p in cands if side * (p - entry) > 0]
        return sorted(out, key=lambda x: side * (x[1] - entry))
