"""Setups from the patterns: direction, entry, stop, target and which categories agree. The same code for the live scanner and the backtest.
Rules: research/live_scanner/PREREG.md. Every setup is known at `known`, the close of its BOS candle, from candles closed by then."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from ..data.sessions import ET, ny_close
from ..engine.smc import blocks as B
from . import patterns as P

CATEGORIES = ("trend", "sweep", "structure and zone", "momentum", "volume", "SMT")


@dataclass(frozen=True)
class Setup:
    strategy: str
    tf: str
    side: int
    known: pd.Timestamp        # UTC close of the BOS candle
    bar: int
    entry: float
    stop: float
    target: float
    zone: str                  # "FVG" or "order block"
    trend: int                 # +1 with, -1 against, 0 unknown
    categories: tuple
    anchor: str                # what was swept / diverged: one id per market, side, strategy, timeframe and anchor
    r_after_cost: float
    marks: dict = field(default_factory=dict, compare=False)      # what to draw: times and prices


def four_hour_bos(d15: pd.DataFrame, rules: dict) -> list:
    """(close time, side) of each displaced BOS on closed 4h candles: 09:30-13:30 and 13:30-close New York."""
    t = d15.index.tz_convert(ET)
    half = (t.hour * 60 + t.minute >= 13 * 60 + 30).astype(int)
    g = d15.assign(End=d15.index + P.M15).groupby([t.normalize(), half])
    d = g.agg({"Open": "first", "High": "max", "Low": "min", "Close": "last", "End": "max"})
    if len(d):
        day, h = d.index[-1]
        due = min(day + pd.Timedelta(hours=13, minutes=30), ny_close(day.date())) if h == 0 else ny_close(day.date())
        if d["End"].iloc[-1] < pd.Timestamp(due).tz_convert("UTC"):
            d = d.iloc[:-1]                                             # still forming
    o, h, l, c = (d[k].to_numpy(float) for k in P.OHLC)
    ev = B.bos_events(o, h, l, c, B.atr(h, l, c, rules["atr"]), rules["swing_candles"], rules["bos"]["body_atr"])
    return [(d["End"].iloc[e.i], e.side) for e in ev if e.displacement]


def trend_at(p: P.Patterns, up: list) -> np.ndarray:
    """Side of the latest BOS one timeframe up that had closed by each candle's close (0 = none yet)."""
    if not up:
        return np.zeros(len(p.c), int)
    times, sides = pd.DatetimeIndex([x[0] for x in up]), np.array([x[1] for x in up])
    k = times.searchsorted(p.close_time, "right") - 1
    return np.where(k >= 0, sides[np.maximum(k, 0)], 0)


def volume_ratio(p: P.Patterns, sessions: int) -> np.ndarray:
    t = p.idx.tz_convert(ET)
    v = pd.Series(p.v)
    return (v / v.groupby(np.asarray(t.hour * 60 + t.minute)).transform(lambda s: s.shift(1).rolling(sessions).mean())).to_numpy()


def taken_at(p: P.Patterns) -> np.ndarray:
    """First bar on which each level was reached after it became usable (a very large number if never)."""
    out = np.full(len(p.levels), 10 ** 9)
    for k, lv in enumerate(p.levels):
        b = min(lv.end, len(p.c) - 1) + 1
        hit = (p.h[lv.start:b] >= lv.price) if lv.side < 0 else (p.l[lv.start:b] <= lv.price)
        if hit.any():
            out[k] = lv.start + int(hit.argmax())
    return out


def _held(p, side, extreme, a, b) -> bool:
    if a > b:
        return True
    return p.l[a:b + 1].min() >= extreme if side > 0 else p.h[a:b + 1].max() <= extreme


def _anchors(p: P.Patterns, strategy: str, within: int):
    """(BOS, extreme, anchor text, what to draw) for one strategy; the latest qualifying anchor for each BOS."""
    if strategy == "power_of_3":
        by = {(e.i, e.side): e for e in p.bos}
        for x in p.power_of_3:
            yield by[(x.known, x.side)], x.extreme, f"range {p.idx[x.start].isoformat()}", {
                "range": [p.idx[x.start].isoformat(), p.idx[x.end].isoformat(), x.bot, x.top], "sweep": [p.idx[x.sweep].isoformat(), x.extreme, None, "false break"]}
        return
    xs = p.sweeps if strategy == "sweep" else p.smt
    for e in p.bos:
        ok = [x for x in xs if x.side == e.side and 0 <= e.i - x.known <= within]
        if not ok:
            continue
        x = max(ok, key=lambda x: x.known)
        if strategy == "sweep":
            ext, frm, name = x.extreme, x.known + 1, f"{' + '.join(x.names)} {p.idx[x.pierce].isoformat()}"
            mark = {"sweep": [p.idx[x.pierce].isoformat(), x.extreme, x.price, " + ".join(x.names)]}
        else:
            ext, frm, name = float(p.l[x.last] if x.side > 0 else p.h[x.last]), x.last + 1, f"divergence {p.idx[x.last].isoformat()}"
            arr = p.l if x.side > 0 else p.h
            mark = {"smt": [p.idx[x.prev].isoformat(), float(arr[x.prev]), p.idx[x.last].isoformat(), float(arr[x.last])]}
        if _held(p, e.side, ext, frm, e.i):
            yield e, float(ext), name, mark


def find_setups(p: P.Patterns, up: list, strategy: str, cfg: dict, cost_pct: float) -> list:
    n, w = cfg["bos_within"], len(p.c)
    trend, vol, rsi, taken = trend_at(p, up), volume_ratio(p, cfg["volume_sessions"]), B.rsi(p.c), taken_at(p)
    ob = {(z.born, z.side): z for z in p.order_blocks}
    price, start = np.array([x.price for x in p.levels]), np.array([x.start for x in p.levels])
    end, lside = np.array([x.end for x in p.levels]), np.array([x.side for x in p.levels])
    near = lambda xs, e: any(x.side == e.side and 0 <= e.i - x.known <= n for x in xs)
    out = []
    for e, extreme, anchor, mark in _anchors(p, strategy, n):
        i, s, a = e.i, e.side, p.atr[e.i]
        if i >= w or not np.isfinite(a):
            continue
        gaps = [z for z in p.fvgs if z.side == s and z.src >= e.leg_start and z.born <= i and P.fvg_state(z, i, p.h[:i + 1], p.l[:i + 1]) in ("open", "partly filled")]
        if gaps:
            z, zone = max(gaps, key=lambda z: z.born), "FVG"
            entry = (z.top + z.bot) / 2
        elif (i, s) in ob:
            z, zone = ob[(i, s)], "order block"
            entry = z.top if s > 0 else z.bot
        else:
            continue
        if s * (p.c[i] - entry) <= 0:
            continue
        stop = extreme - s * cfg["stop_beyond_atr"] * a
        if s * (entry - stop) <= 0:
            continue
        if abs(entry - stop) < cfg["min_stop_atr"] * a:
            stop = entry - s * cfg["min_stop_atr"] * a
        risk, cost = abs(entry - stop), entry * cost_pct / 100
        ok = (lside == -s) & (start <= i) & (end >= i) & (taken > i) if len(price) else np.array([], bool)
        dist = s * (price[ok] - entry)
        r = (dist - cost) / (risk + cost)
        good = r >= cfg["min_r"]
        if not good.any():
            continue
        k = int(np.argmin(np.where(good, dist, np.inf)))
        rising = i > 0 and s * (rsi[i] - rsi[i - 1]) > 0
        cats = [c for c, yes in zip(CATEGORIES, (trend[i] == s, near(p.sweeps, e), True, s * (rsi[i] - 50) > 0 and rising,
                                                  vol[i] >= cfg["volume_ratio"], near(p.smt, e))) if yes]
        ts = lambda j: p.idx[int(j)].isoformat()
        marks = {"zone": [ts(z.src), float(z.bot), float(z.top)], "bos": [ts(e.swing_i), float(e.level), ts(i)], **mark}
        out.append(Setup(strategy, p.tf, s, p.close_time[i], i, float(entry), float(stop), float(entry + s * dist[k]), zone, int(trend[i] * s),
                         tuple(cats), anchor, float(r[k]), marks))
    return out


def scan(d15: pd.DataFrame, partner15: pd.DataFrame | None, rules: dict, cfg: dict, cost_pct: float) -> list:
    """Every setup on both timeframes and all strategies, from closed regular-session 15m candles."""
    p15, p60 = P.analyse(d15, "15m", rules, partner15), P.analyse(d15, "1h", rules, partner15)
    up = {"15m": [(p60.close_time[e.i], e.side) for e in p60.bos], "1h": four_hour_bos(d15, rules)}
    out = [s for p in (p15, p60) for st in cfg["strategies"] for s in find_setups(p, up[p.tf], st, cfg, cost_pct)]
    return sorted(out, key=lambda s: (s.known, s.tf, s.strategy))
