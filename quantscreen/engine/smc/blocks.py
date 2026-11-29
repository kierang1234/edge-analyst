"""The rulebook's building blocks (docs/strategy-rulebook.md, Part B), exactly as defined there, on completed candles.

Every function takes numpy arrays of one timeframe (oldest first) and returns values that are KNOWN at the close of the bar they are
stamped on: a swing point exists only from the bar that closes its right-hand candles; a zone exists only from the close of the candle
that completes it. Defaults are the rulebook's [bracketed] values.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

# ---------------------------------------------------------------- basics

WINDOW = 5000  # how far ahead a zone's later state is looked up (bars); beyond it a zone simply stays "alive" (never used that late)


def _first(mask: np.ndarray, offset: int) -> int:
    k = np.flatnonzero(mask)
    return int(offset + k[0]) if len(k) else -1



def atr(h, l, c, n: int = 14) -> np.ndarray:
    """ATR(14) on this timeframe (simple mean of true range), known at each bar's close."""
    h, l, c = (np.asarray(x, float) for x in (h, l, c))
    pc = np.r_[np.nan, c[:-1]]
    tr = np.nanmax(np.vstack([h - l, np.abs(h - pc), np.abs(l - pc)]), axis=0)
    return pd.Series(tr).rolling(n, min_periods=n).mean().to_numpy()


def body(o, c):
    return np.abs(np.asarray(c, float) - np.asarray(o, float))


# ---------------------------------------------------------------- swings

def swing_points(h, l, n: int = 2) -> tuple:
    """(is_swing_high[p], is_swing_low[p]): the candle's high is higher than the n candles on EACH side (strictly); same for lows.
    A pivot at p is known only at bar p + n (its right-hand candles closed): use confirmed_swings() for anything causal."""
    h, l = np.asarray(h, float), np.asarray(l, float)
    m = len(h)
    sh, sl = np.zeros(m, bool), np.zeros(m, bool)
    if m < 2 * n + 1:
        return sh, sl
    from numpy.lib.stride_tricks import sliding_window_view as sw
    H, L = sw(h, 2 * n + 1), sw(l, 2 * n + 1)
    mid_h, mid_l = H[:, n], L[:, n]
    others_h = np.delete(H, n, axis=1)
    others_l = np.delete(L, n, axis=1)
    sh[n:m - n] = (mid_h[:, None] > others_h).all(axis=1)
    sl[n:m - n] = (mid_l[:, None] < others_l).all(axis=1)
    return sh, sl


def confirmed_swings(h, l, n: int = 2) -> dict:
    """At each bar i: the most recent swing high / low CONFIRMED by i's close (pivot p with p + n <= i), and the one before it.
    Keys: sh, sh_i, sh_prev, sh_prev_i, sl, sl_i, sl_prev, sl_prev_i (nan / -1 when none)."""
    h, l = np.asarray(h, float), np.asarray(l, float)
    is_h, is_l = swing_points(h, l, n)
    m = len(h)
    out = {k: np.full(m, np.nan) for k in ("sh", "sh_prev", "sl", "sl_prev")}
    out.update({k: np.full(m, -1, int) for k in ("sh_i", "sh_prev_i", "sl_i", "sl_prev_i")})
    lh = lhp = ll = llp = (np.nan, -1)
    for i in range(m):
        p = i - n
        if p >= 0:
            if is_h[p]:
                lhp, lh = lh, (h[p], p)
            if is_l[p]:
                llp, ll = ll, (l[p], p)
        out["sh"][i], out["sh_i"][i] = lh
        out["sh_prev"][i], out["sh_prev_i"][i] = lhp
        out["sl"][i], out["sl_i"][i] = ll
        out["sl_prev"][i], out["sl_prev_i"][i] = llp
    return out


# ---------------------------------------------------------------- structure

@dataclass
class Bos:
    i: int            # the bar whose CLOSE broke the swing
    side: int         # +1 bullish (close above a swing high), -1 bearish
    level: float      # the swing broken
    swing_i: int      # the swing's own bar
    kind: str         # "BOS" or "CHoCH" (first break against the prior order flow)
    displacement: bool = False
    leg_start: int = -1   # the extreme the move started from (dealing-range anchor)


def bos_events(o, h, l, c, a=None, n: int = 2, disp_body_atr: float = 1.2) -> list:
    """Every BOS: a candle CLOSES beyond the most recent confirmed swing (each swing breaks once). CHoCH = against the previous BOS."""
    o, h, l, c = (np.asarray(x, float) for x in (o, h, l, c))
    a = atr(h, l, c) if a is None else a
    s = confirmed_swings(h, l, n)
    out, flow, used_h, used_l = [], 0, set(), set()
    for i in range(1, len(c)):
        lv, si = s["sh"][i - 1], s["sh_i"][i - 1]
        if si >= 0 and si not in used_h and c[i] > lv:
            used_h.add(si)
            st = int(si + np.argmin(l[si:i + 1]))
            out.append(Bos(i, 1, float(lv), int(si), "BOS" if flow >= 0 else "CHoCH", displacement(o, c, a, st, i, 1, disp_body_atr), st))
            flow = 1
        lv, si = s["sl"][i - 1], s["sl_i"][i - 1]
        if si >= 0 and si not in used_l and c[i] < lv:
            used_l.add(si)
            st = int(si + np.argmax(h[si:i + 1]))
            out.append(Bos(i, -1, float(lv), int(si), "BOS" if flow <= 0 else "CHoCH", displacement(o, c, a, st, i, -1, disp_body_atr), st))
            flow = -1
    return out


def displacement(o, c, a, start: int, end: int, side: int, body_atr: float = 1.2) -> bool:
    """At least one candle in [start, end] in the move's direction with body >= 1.2 ATR, or 3 candles in a row in that direction."""
    run = 0
    for k in range(max(start, 0), end + 1):
        d = c[k] - o[k]
        if side * d > 0:
            run += 1
            if (np.isfinite(a[k]) and abs(d) >= body_atr * a[k]) or run >= 3:
                return True
        else:
            run = 0
    return False


def order_flow(events: list, i: int) -> int:
    """Direction of the most recent BOS at or before bar i (0 if none)."""
    last = [e for e in events if e.i <= i]
    return last[-1].side if last else 0


# ---------------------------------------------------------------- zones

@dataclass
class Zone:
    kind: str          # "OB", "FVG", "IFVG", "BB", "BPR"
    side: int          # +1 support (longs), -1 resistance (shorts)
    top: float
    bot: float
    born: int          # bar at whose close it exists
    src: int = -1      # creating candle (OB candle / FVG candle 1)
    dead: int = -1     # bar at which it became invalid / filled / inverted (-1 = alive)
    meta: dict = field(default_factory=dict)

    @property
    def mid(self) -> float:
        return (self.top + self.bot) / 2

    def alive(self, i: int) -> bool:
        return self.born <= i and (self.dead < 0 or i < self.dead)


def order_block(o, h, l, c, ev: Bos, full_candle: bool = True, lookback: int = 5) -> Zone | None:
    """The last opposite-colour candle before the displacement that caused this BOS (bullish OB = last down candle before the up-move),
    searched from the move's start back `lookback` candles. Zone: full candle [default] or open -> low (bullish) / open -> high (bearish)."""
    st = ev.leg_start
    for j in range(st, max(st - lookback, 0) - 1, -1):
        if (c[j] < o[j]) if ev.side > 0 else (c[j] > o[j]):
            if full_candle:
                top, bot = h[j], l[j]
            else:
                top, bot = (o[j], l[j]) if ev.side > 0 else (h[j], o[j])
            z = Zone("OB", ev.side, float(top), float(bot), born=ev.i, src=j, meta={"bos_i": ev.i})
            seg = c[ev.i + 1:ev.i + 1 + WINDOW]  # invalid once a later candle closes through it
            z.dead = _first(seg < z.bot if z.side > 0 else seg > z.top, ev.i + 1)
            return z
    return None


def fvgs(h, l, c, a=None, min_atr: float = 0.15) -> list:
    """Every FVG (candles 1 and 3 don't overlap, gap >= 0.15 ATR), born at candle 3's close, with its later state:
    meta['filled'] = bar where price traded through the whole gap; meta['inverted'] = bar where a candle CLOSED through the far side
    (it becomes an IFVG of the opposite side from that close). `dead` = the first of the two."""
    h, l, c = (np.asarray(x, float) for x in (h, l, c))
    a = atr(h, l, c) if a is None else a
    out = []
    for k in range(2, len(c)):
        if not np.isfinite(a[k]):
            continue
        if l[k] > h[k - 2] and l[k] - h[k - 2] >= min_atr * a[k]:
            out.append(Zone("FVG", 1, float(l[k]), float(h[k - 2]), born=k, src=k - 2))
        if h[k] < l[k - 2] and l[k - 2] - h[k] >= min_atr * a[k]:
            out.append(Zone("FVG", -1, float(l[k - 2]), float(h[k]), born=k, src=k - 2))
    for z in out:
        a0, a1 = z.born + 1, z.born + 1 + WINDOW
        f = _first(l[a0:a1] <= z.bot if z.side > 0 else h[a0:a1] >= z.top, a0)
        v = _first(c[a0:a1] < z.bot if z.side > 0 else c[a0:a1] > z.top, a0)
        if f >= 0 and (v < 0 or f <= v):
            z.meta["filled"] = f
        if v >= 0:
            z.meta["inverted"] = v
        ends = [v for v in (z.meta.get("filled"), z.meta.get("inverted")) if v is not None]
        z.dead = min(ends) if ends else -1
    return out


def ifvgs(fvg_list: list, c) -> list:
    """Inverse FVGs: each FVG a candle CLOSED through the far side of, now working the opposite way, born at that close and dead
    when a later candle closes back through it."""
    c = np.asarray(c, float)
    out = []
    for z in fvg_list:
        k = z.meta.get("inverted")
        if k is None:
            continue
        iz = Zone("IFVG", -z.side, z.top, z.bot, born=k, src=z.src, meta={"from_fvg": z.born})
        seg = c[k + 1:k + 1 + WINDOW]
        iz.dead = _first(seg < iz.bot if iz.side > 0 else seg > iz.top, k + 1)
        out.append(iz)
    return out


def breaker_blocks(obs: list, events: list, c) -> list:
    """An OB that a candle closed through, where the move that broke it also made a BOS (opposite side) by that time or soon after
    (within 20 bars): the OB then works the opposite way, born at the BOS close."""
    import bisect
    c = np.asarray(c, float)
    by_side = {s: sorted(e.i for e in events if e.side == s) for s in (1, -1)}
    out = []
    for z in obs:
        if z is None or z.dead < 0:
            continue
        ix = by_side[-z.side]
        k = bisect.bisect_left(ix, z.dead)
        if k >= len(ix) or ix[k] > z.dead + 20:
            continue
        bi = ix[k]
        bb = Zone("BB", -z.side, z.top, z.bot, born=bi, src=z.src, meta={"ob_born": z.born, "bos_i": bi})
        seg = c[bi + 1:bi + 1 + WINDOW]
        bb.dead = _first(seg < bb.bot if bb.side > 0 else seg > bb.top, bi + 1)
        out.append(bb)
    return out


def bprs(fvg_list: list) -> list:
    """Balanced price ranges: a bullish and a bearish FVG that overlap while both are alive; the overlap is the zone, born when the later
    one completes. Side: the direction of the most recent of the two (the latest displacement)."""
    out, active = [], {1: [], -1: []}
    for z in sorted(fvg_list, key=lambda x: x.born):
        opp = active[-z.side]
        opp[:] = [u for u in opp if u.alive(z.born)]
        for u in opp:
            top, bot = min(u.top, z.top), max(u.bot, z.bot)
            if top > bot:
                bull, bear = (z, u) if z.side > 0 else (u, z)
                out.append(Zone("BPR", z.side, top, bot, born=z.born, meta={"bull": bull.born, "bear": bear.born}))
        active[z.side].append(z)
    return out


def equilibrium(lo: float, hi: float) -> float:
    return (lo + hi) / 2


def in_discount(price: float, lo: float, hi: float, side: int) -> bool:
    """Longs only below EQ (discount), shorts only above EQ (premium)."""
    eq = equilibrium(lo, hi)
    return price < eq if side > 0 else price > eq


def golden_zone(lo: float, hi: float, side: int) -> tuple:
    """(top, bottom) of the 0.618-0.79 retracement of the leg lo -> hi (longs) or hi -> lo (shorts); 0.706 inside it."""
    rng = hi - lo
    if side > 0:
        return hi - 0.618 * rng, hi - 0.79 * rng
    return lo + 0.79 * rng, lo + 0.618 * rng


def fib_extension_079(level: float, leg: float, side: int) -> float:
    """The 0.79 extension beyond a level for a leg of size `leg` (U16): price pushed 79% beyond the level before reversing."""
    return level + side * 0.79 * leg


def pressure_candle(o, h, l, c, side: int, close_pct: float = 0.30, body_pct: float = 0.50) -> np.ndarray:
    """Close in the top 30% of the range (longs) / bottom 30% (shorts) and body >= 50% of the range, in the trade direction."""
    o, h, l, c = (np.asarray(x, float) for x in (o, h, l, c))
    rng = np.where(h - l > 0, h - l, np.nan)
    pos = (c - l) / rng
    b = np.abs(c - o) / rng
    if side > 0:
        return (c > o) & (pos >= 1 - close_pct) & (b >= body_pct)
    return (c < o) & (pos <= close_pct) & (b >= body_pct)


# ---------------------------------------------------------------- liquidity

def sweep_after(level: float, side: int, h, l, c, a, start: int, end: int, min_atr: float = 0.05, within: int = 3) -> dict | None:
    """The first sweep of `level` in [start, end]. side=+1: a sweep of a LOW (price trades below by >= 0.05 ATR, then a candle closes
    back above within 3 candles, the piercing candle included) -> bullish. side=-1: a sweep of a HIGH -> bearish.
    Returns {pierce, close_back, extreme} or None. A close beyond that never closes back inside within 3 candles is a run, not a sweep."""
    for j in range(start, min(end, len(c) - 1) + 1):
        if not np.isfinite(a[j]):
            continue
        beyond = (l[j] <= level - min_atr * a[j]) if side > 0 else (h[j] >= level + min_atr * a[j])
        if not beyond:
            continue
        for k in range(j, min(j + within - 1, len(c) - 1) + 1):
            if (c[k] > level) if side > 0 else (c[k] < level):
                ext = float(np.min(l[j:k + 1]) if side > 0 else np.max(h[j:k + 1]))
                return {"pierce": j, "close_back": k, "extreme": ext, "level": level, "side": side}
        return None  # it ran: no sweep of this level
    return None


def liquidity_run(o, h, l, c, a, levels_up: np.ndarray, levels_dn: np.ndarray, body_atr: float = 1.5) -> list:
    """Run candles: body >= 1.5 ATR closing beyond an old high (levels_up[i]) / low (levels_dn[i]) AND leaving an FVG (this candle is
    candle 2 of an FVG completed by the next candle). Born at the FVG's completion."""
    out = []
    for i in range(1, len(c) - 1):
        if not np.isfinite(a[i]) or body(o[i], c[i]) < body_atr * a[i]:
            continue
        if c[i] > o[i] and np.isfinite(levels_up[i]) and c[i] > levels_up[i] and l[i + 1] > h[i - 1]:
            out.append({"i": i, "born": i + 1, "side": 1, "fvg": (float(l[i + 1]), float(h[i - 1])), "start": float(o[i])})
        if c[i] < o[i] and np.isfinite(levels_dn[i]) and c[i] < levels_dn[i] and h[i + 1] < l[i - 1]:
            out.append({"i": i, "born": i + 1, "side": -1, "fvg": (float(l[i - 1]), float(h[i + 1])), "start": float(o[i])})
    return out


def equal_levels(prices: list, a: float, tol_atr: float = 0.1) -> list:
    """Equal highs / lows: groups of two or more swing prices within 0.1 ATR of each other -> the group's extreme level."""
    ps = sorted(prices)
    out, grp = [], []
    for p in ps:
        if grp and p - grp[0] > tol_atr * a:
            if len(grp) >= 2:
                out.append(grp)
            grp = []
        grp.append(p)
    if len(grp) >= 2:
        out.append(grp)
    return out


SESSIONS_ET = {"asia": ((20, 0), (24, 0)), "london": ((2, 0), (5, 0)), "ny_am": ((9, 30), (12, 0)), "ny_pm": ((13, 30), (16, 0))}


def session_of(idx: pd.DatetimeIndex) -> np.ndarray:
    """Which rulebook session each bar's OPEN falls in (ET, converted from UTC with the tz database, so the weeks when the US and
    Europe change clocks on different dates are right)."""
    ny = idx.tz_convert("America/New_York")
    m = ny.hour * 60 + ny.minute
    out = np.full(len(idx), "", dtype=object)
    for name, ((h0, m0), (h1, m1)) in SESSIONS_ET.items():
        out[(m >= h0 * 60 + m0) & (m < h1 * 60 + m1)] = name
    return out


def trading_day(idx: pd.DatetimeIndex) -> np.ndarray:
    """The NY trading day a bar belongs to: the Asia session (20:00-24:00 ET) belongs to the NEXT day."""
    ny = idx.tz_convert("America/New_York")
    d = pd.to_datetime(ny.date)
    return np.where(ny.hour >= 20, d + pd.Timedelta(days=1), d).astype("datetime64[ns]")


def session_levels(df: pd.DataFrame) -> pd.DataFrame:
    """Per NY trading day: Asia / London / NY AM / NY PM highs and lows, and the time each session ENDS (a level is usable only after).
    df: any intraday bars with a UTC index and High/Low columns."""
    s = session_of(df.index)
    d = trading_day(df.index)
    t = pd.DataFrame({"d": d, "s": s, "h": df["High"].to_numpy(float), "l": df["Low"].to_numpy(float)}, index=df.index)
    t = t[t["s"] != ""]
    g = t.groupby(["d", "s"])
    out = g.agg(high=("h", "max"), low=("l", "min"))
    out["last_bar"] = g.apply(lambda x: x.index.max())
    return out


def daily_bias(closes: pd.Series, n: int = 2) -> pd.Series:
    """Line chart of daily closes: bullish (+1) if the last close is above the previous swing high OF CLOSES, or closes make higher highs
    and higher lows; bearish (-1) the reverse; else neutral (0). Value at day D uses closes up to and including D (use it for D+1)."""
    c = closes.to_numpy(float)
    sw = confirmed_swings(c, c, n)
    out = np.zeros(len(c))
    for i in range(len(c)):
        sh, shp, sl, slp = sw["sh"][i], sw["sh_prev"][i], sw["sl"][i], sw["sl_prev"][i]
        bull = (np.isfinite(sh) and c[i] > sh) or (np.isfinite(shp) and np.isfinite(slp) and sh > shp and sl > slp)
        bear = (np.isfinite(sl) and c[i] < sl) or (np.isfinite(shp) and np.isfinite(slp) and sh < shp and sl < slp)
        out[i] = 1 if bull and not bear else -1 if bear and not bull else 0
    return pd.Series(out, index=closes.index)


def structure_trend(o, h, l, c, n: int = 2) -> np.ndarray:
    """Order flow at each bar: the side of the latest BOS (the 4h / 1h bias in the rulebook)."""
    ev = bos_events(o, h, l, c, n=n)
    out = np.zeros(len(c))
    for e in ev:
        out[e.i:] = e.side
    return out


def smt(a_lows_prev: float, a_lows_last: float, b_lows_prev: float, b_lows_last: float, side: int) -> bool:
    """SMT at matching swing points. side=+1 (bullish): one market makes a lower low while the other makes a higher low.
    side=-1 (bearish): pass the HIGHS; one makes a higher high while the other makes a lower high."""
    if not all(np.isfinite([a_lows_prev, a_lows_last, b_lows_prev, b_lows_last])):
        return False
    if side > 0:
        return (a_lows_last < a_lows_prev and b_lows_last > b_lows_prev) or (b_lows_last < b_lows_prev and a_lows_last > a_lows_prev)
    return (a_lows_last > a_lows_prev and b_lows_last < b_lows_prev) or (b_lows_last > b_lows_prev and a_lows_last < a_lows_prev)


def accumulation(h, l, a, end: int, min_bars: int = 6, max_atr: float = 1.0) -> tuple | None:
    """Power of 3 accumulation ending at bar `end`: the longest window of >= 6 candles up to `end` whose high-low range is <= 1 ATR.
    -> (start, end, range_high, range_low) or None."""
    if not np.isfinite(a[end]):
        return None
    best = None
    for k in range(min_bars, 80):
        s = end - k + 1
        if s < 0:
            break
        hi, lo = np.max(h[s:end + 1]), np.min(l[s:end + 1])
        if hi - lo <= max_atr * a[end]:
            best = (s, end, float(hi), float(lo))
        else:
            break
    return best


def session_profile(prev: dict) -> str:
    """Rulebook profiles from the previous session's behaviour: {'ranged': bool, 'false_break': bool, 'reversed': bool}.
    (a) ranged -> expect false break then reversal; (b) made the false break -> expect reversal; (c) false-broke and reversed -> continue."""
    if prev.get("false_break") and prev.get("reversed"):
        return "c"
    if prev.get("false_break"):
        return "b"
    if prev.get("ranged"):
        return "a"
    return ""


def rsi(c, n: int = 14) -> np.ndarray:
    c = np.asarray(c, float)
    d = np.diff(c, prepend=np.nan)
    up = pd.Series(np.where(d > 0, d, 0.0)).ewm(alpha=1 / n, adjust=False).mean()
    dn = pd.Series(np.where(d < 0, -d, 0.0)).ewm(alpha=1 / n, adjust=False).mean()
    out = (100 - 100 / (1 + up / dn.replace(0, np.nan))).to_numpy()
    out[:n] = np.nan
    return out
