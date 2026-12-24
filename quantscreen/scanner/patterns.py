"""Every pattern the scanner uses, on closed regular-session candles: one piece of code for the live scanner and the backtest.

Built on the rulebook's blocks (quantscreen/engine/smc/blocks.py). Each pattern carries `known`: the bar at whose CLOSE it exists. Reading only
patterns with known <= i gives exactly what a live run saw at bar i's close (tests/test_scanner_patterns.py cuts the future off to check).
1h candles are built from the 15m ones, from 09:30 New York (09:30-10:30, ... and a half-length last one).
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from ..data.sessions import ET, label_sessions
from ..engine.smc import blocks as B

CONFIG = Path(__file__).resolve().parents[2] / "config" / "scanner.yaml"
M15, H1 = pd.Timedelta(minutes=15), pd.Timedelta(hours=1)
OHLC = ["Open", "High", "Low", "Close"]


def load_rules(path: Path = CONFIG) -> dict:
    return yaml.safe_load(Path(path).read_text())


@dataclass(frozen=True)
class Level:
    name: str              # "previous day low", "1h swing high", "equal lows", "Asia high"...
    side: int              # +1 a low (sweeping it is bullish), -1 a high
    price: float
    start: int             # first bar it can be swept on
    end: int               # last bar


@dataclass(frozen=True)
class Sweep:
    side: int
    known: int             # the candle that closed back inside
    pierce: int
    extreme: float
    price: float           # the level (the furthest one, if several went at once)
    names: tuple


@dataclass(frozen=True)
class SMT:
    side: int
    known: int
    prev: int              # this market's two swings
    last: int


@dataclass(frozen=True)
class PowerOf3:
    side: int
    known: int             # the BOS
    start: int             # the range
    end: int
    top: float
    bot: float
    sweep: int             # candle that closed back inside after the false break
    extreme: float


@dataclass
class Patterns:
    tf: str
    idx: pd.DatetimeIndex            # candle open times
    close_time: pd.DatetimeIndex
    o: np.ndarray
    h: np.ndarray
    l: np.ndarray
    c: np.ndarray
    v: np.ndarray
    atr: np.ndarray
    bos: list = field(default_factory=list)            # blocks.Bos with displacement; known = .i
    fvgs: list = field(default_factory=list)           # blocks.Zone; known = .born
    order_blocks: list = field(default_factory=list)   # blocks.Zone; known = .born
    levels: list = field(default_factory=list)
    sweeps: list = field(default_factory=list)
    smt: list = field(default_factory=list)
    power_of_3: list = field(default_factory=list)


# ---------------------------------------------------------------- candles

def regular(df: pd.DataFrame) -> pd.DataFrame:
    """The New York regular session only (half days handled)."""
    return df[label_sessions(df.index, "15m") == "regular"]


def hourly(d15: pd.DataFrame) -> pd.DataFrame:
    """1h candles from regular-session 15m ones. End = when the candle's last 15 minutes closed. The last one may still be forming."""
    g = d15.assign(End=d15.index + M15).groupby((d15.index - pd.Timedelta(minutes=30)).floor("1h") + pd.Timedelta(minutes=30))
    return g.agg({"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum", "End": "max"})


def closed_hourly(d15: pd.DataFrame) -> pd.DataFrame:
    """The same without a candle still forming: complete (60 minutes), or its session is over."""
    d1 = hourly(d15)
    if len(d1):
        from ..data.sessions import ny_close
        t, end = d1.index[-1], d1["End"].iloc[-1]
        if end < min(t + H1, ny_close(t.tz_convert(ET).date()).tz_convert("UTC")):
            d1 = d1.iloc[:-1]
    return d1


# ---------------------------------------------------------------- zones

def fvg_state(z, i: int, h, l) -> str:
    """At bar i's close: open, partly filled (price has traded into it), filled (through all of it), invalidated (a close beyond it)."""
    if z.meta.get("inverted", i + 1) <= i:
        return "invalidated"
    if z.meta.get("filled", i + 1) <= i:
        return "filled"
    a, b = z.born + 1, i + 1
    into = (l[a:b] < z.top) if z.side > 0 else (h[a:b] > z.bot)
    return "partly filled" if into.any() else "open"


def displacement_start(o, c, a, ev, body_atr: float) -> int:
    """First candle of the strong part of the move behind this BOS: the latest big body, or the start of the latest 3+ in a row."""
    run, at = 0, ev.i
    for k in range(ev.leg_start, ev.i + 1):
        d = ev.side * (c[k] - o[k])
        run = run + 1 if d > 0 else 0
        if d > 0 and (d >= body_atr * a[k] or run >= 3):
            at = k - run + 1
    return at


def find_order_block(p: Patterns, ev, rules: dict):
    r = rules["order_block"]
    if r["before"] == "move_start":
        return B.order_block(p.o, p.h, p.l, p.c, ev, True, r["lookback"])
    st = displacement_start(p.o, p.c, p.atr, ev, rules["bos"]["body_atr"])
    return B.order_block(p.o, p.h, p.l, p.c, replace(ev, leg_start=max(st - 1, 0)), True, r["lookback"])


# ---------------------------------------------------------------- liquidity

def _days(idx) -> tuple:
    d = idx.tz_convert(ET).normalize()
    first = np.flatnonzero(np.r_[True, d[1:] != d[:-1]])
    return first, np.r_[first[1:] - 1, len(idx) - 1]


def _day_no(first, i) -> int:
    return int(np.searchsorted(first, i, "right") - 1)


def find_levels(p: Patterns, d1: pd.DataFrame, rules: dict, all_hours: pd.DataFrame | None = None) -> list:
    r, n = rules["levels"], rules["swing_candles"]
    first, last = _days(p.idx)
    out = []

    def until(i):                       # the end of the trading day `max_age_days` after bar i's
        k = _day_no(first, i) + r["max_age_days"]
        return int(last[k]) if k < len(last) else len(p.idx) + 10 ** 6
    if r["previous_day"]:
        for k in range(1, len(first)):
            a, b = first[k - 1], last[k - 1] + 1
            out.append(Level("previous day high", -1, float(p.h[a:b].max()), int(first[k]), int(last[k])))
            out.append(Level("previous day low", 1, float(p.l[a:b].min()), int(first[k]), int(last[k])))
    if r["hourly_swings"]:
        hh, hl = d1["High"].to_numpy(float), d1["Low"].to_numpy(float)
        for mask, arr, name, side in zip(B.swing_points(hh, hl, n), (hh, hl), ("1h swing high", "1h swing low"), (-1, 1)):
            for j in np.flatnonzero(mask):
                s = int(p.idx.searchsorted(d1["End"].iloc[j + n]))        # usable once the confirming 1h candle has closed
                if s < len(p.idx):
                    out.append(Level(name, side, float(arr[j]), s, until(s)))
    if r["equal"]:
        for mask, arr, name, side in zip(B.swing_points(p.h, p.l, n), (p.h, p.l), ("equal highs", "equal lows"), (-1, 1)):
            js = np.flatnonzero(mask)
            for x, j in enumerate(js):
                k = j + n                                                 # the second swing is confirmed here
                if not np.isfinite(p.atr[k]):
                    continue
                for q in js[:x][::-1]:
                    if _day_no(first, j) - _day_no(first, q) > r["max_age_days"]:
                        break
                    if abs(arr[q] - arr[j]) <= r["equal_atr"] * p.atr[k]:
                        ext = max(arr[q], arr[j]) if side < 0 else min(arr[q], arr[j])
                        seg = arr[q:k + 1]
                        if (seg.max() <= ext if side < 0 else seg.min() >= ext) and k + 1 < len(p.idx):    # not already broken in between
                            out.append(Level(name, side, float(ext), int(k + 1), until(k + 1)))
                        break
    if r["sessions"] and all_hours is not None:
        lv = B.session_levels(all_hours)
        step = all_hours.index.to_series().diff().min()
        day = p.idx.tz_convert(ET).normalize().tz_localize(None)
        for (d, s), row in lv.iterrows():
            if s not in ("asia", "london"):
                continue
            bars = np.flatnonzero((day == pd.Timestamp(d)) & (p.idx >= row["last_bar"] + step))
            if len(bars):
                name = {"asia": "Asia", "london": "London"}[s]
                out.append(Level(f"{name} high", -1, float(row["high"]), int(bars[0]), int(bars[-1])))
                out.append(Level(f"{name} low", 1, float(row["low"]), int(bars[0]), int(bars[-1])))
    return out


def find_sweeps(p: Patterns, rules: dict) -> list:
    """Each level is swept, or run through, once. Levels taken by the same candles are one sweep."""
    r, got = rules["sweep"], {}
    for lv in p.levels:
        s = B.sweep_after(lv.price, lv.side, p.h, p.l, p.c, p.atr, lv.start, lv.end, r["min_atr"], r["within"])
        if s:
            got.setdefault((s["close_back"], lv.side), []).append((s["pierce"], s["extreme"], lv))
    out = []
    for (k, side), xs in got.items():
        prices = [x[2].price for x in xs]
        out.append(Sweep(side, k, min(x[0] for x in xs), (min if side > 0 else max)(x[1] for x in xs), min(prices) if side > 0 else max(prices),
                         tuple(sorted({x[2].name for x in xs}))))
    return sorted(out, key=lambda s: (s.known, -s.side))


# ---------------------------------------------------------------- SMT and Power of 3

def find_smt(p: Patterns, q: Patterns, rules: dict) -> list:
    """Divergence between this market (p) and its partner (q) at both markets' last two confirmed swings, once per pair of swings."""
    n, tol = rules["swing_candles"], rules["smt"]["match_candles"]
    ip, iq = p.idx.get_indexer(p.idx.intersection(q.idx)), q.idx.get_indexer(p.idx.intersection(q.idx))
    a, b = B.confirmed_swings(p.h[ip], p.l[ip], n), B.confirmed_swings(q.h[iq], q.l[iq], n)
    out, seen = [], set()
    for i in range(len(ip)):
        for k, side in (("sl", 1), ("sh", -1)):
            a1, a0, b1, b0 = a[k + "_i"][i], a[k + "_prev_i"][i], b[k + "_i"][i], b[k + "_prev_i"][i]
            if min(a0, b0) < 0 or abs(a1 - b1) > tol or abs(a0 - b0) > tol or (side, a0, a1) in seen:
                continue
            if B.smt(a[k + "_prev"][i], a[k][i], b[k + "_prev"][i], b[k][i], side):
                seen.add((side, a0, a1))
                out.append(SMT(side, int(ip[i]), int(ip[a0]), int(ip[a1])))
    return out


def find_power_of_3(p: Patterns, rules: dict) -> list:
    r, s = rules["power_of_3"], rules["sweep"]
    day = p.idx.tz_convert(ET).normalize()
    out, prev = [], None
    for e in range(r["min_candles"] - 1, len(p.c) - 1):
        acc = B.accumulation(p.h, p.l, p.atr, e, r["min_candles"], r["max_atr"])
        nxt = B.accumulation(p.h, p.l, p.atr, e + 1, r["min_candles"], r["max_atr"])
        if acc is None or nxt is not None or day[acc[0]] != day[e]:       # the range must have ended, and sit inside one day
            continue
        a, _, top, bot = acc
        sw = [x for x in (B.sweep_after(lv, sd, p.h, p.l, p.c, p.atr, e + 1, e + r["sweep_within"], s["min_atr"], s["within"])
                          for lv, sd in ((bot, 1), (top, -1))) if x]
        if not sw:
            continue
        w = min(sw, key=lambda x: x["close_back"])
        ev = next((b for b in p.bos if b.side == w["side"] and w["close_back"] <= b.i <= w["close_back"] + r["bos_within"]), None)
        if ev and r["must_hold"] and w["close_back"] < ev.i:
            a1, b1 = w["close_back"] + 1, ev.i + 1
            if (p.l[a1:b1].min() < w["extreme"]) if w["side"] > 0 else (p.h[a1:b1].max() > w["extreme"]):
                ev = None
        if ev and (prev is None or ev.i != prev):
            prev = ev.i
            out.append(PowerOf3(w["side"], ev.i, a, e, top, bot, w["close_back"], w["extreme"]))
    return out


# ---------------------------------------------------------------- everything

def _frame(d15: pd.DataFrame, tf: str, rules: dict) -> Patterns:
    if tf == "15m":
        d, end = d15, d15.index + M15
    else:
        d = closed_hourly(d15)
        end = pd.DatetimeIndex(d["End"])
    o, h, l, c = (d[k].to_numpy(float) for k in OHLC)
    return Patterns(tf, d.index, end, o, h, l, c, d["Volume"].to_numpy(float), B.atr(h, l, c, rules["atr"]))


def analyse(d15: pd.DataFrame, tf: str, rules: dict, partner15: pd.DataFrame | None = None, all_hours: pd.DataFrame | None = None) -> Patterns:
    """d15: CLOSED regular-session 15m candles (see regular()). partner15: the SMT partner's. all_hours: 24-hour candles, for Asia and London."""
    p, n = _frame(d15, tf, rules), rules["swing_candles"]
    p.bos = [e for e in B.bos_events(p.o, p.h, p.l, p.c, p.atr, n, rules["bos"]["body_atr"]) if e.displacement]
    step = M15 if tf == "15m" else H1
    p.fvgs = [z for z in B.fvgs(p.h, p.l, p.c, p.atr, rules["fvg"]["min_atr"])
              if not rules["fvg"]["consecutive"] or p.idx[z.born] - p.idx[z.src] == 2 * step]
    p.order_blocks = [z for z in (find_order_block(p, e, rules) for e in p.bos) if z]
    p.levels = find_levels(p, closed_hourly(d15), rules, all_hours)
    p.sweeps = find_sweeps(p, rules)
    if partner15 is not None:
        p.smt = find_smt(p, _frame(partner15, tf, rules), rules)
    p.power_of_3 = find_power_of_3(p, rules)
    return p
