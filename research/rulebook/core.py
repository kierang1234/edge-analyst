"""U1-U19 (docs/strategy-rulebook.md Part C) as order generators for research/harness/sim.py, per research/registry.md amendment 2.

Each strategy: f(cx: dict, v: dict) -> list of orders. cx holds the Ctx objects by timeframe ("5m", "1m", "15m", "30m", "1h") for one
market plus "partner" contexts for SMT. Every order carries `frame` (the Ctx timeframe its indices refer to) and `keep` metadata for
cards (which blocks fired, with prices). v = the variant: exit, stop, entry, filters, etc.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from quantscreen.engine import smc as S

WINDOWS = ((590, 610), (830, 850))  # 09:50-10:10 and 13:50-14:10 ET
FOMC = None


def fomc_days() -> set:
    global FOMC
    if FOMC is None:
        import sqlite3
        from pathlib import Path
        db = Path(__file__).resolve().parents[2] / "data" / "altdata.db"
        FOMC = set()
        if db.exists():
            con = sqlite3.connect(db)
            FOMC = {pd.Timestamp(r[0][:10]) for r in con.execute("select ts_utc from events where kind='fomc'")}
            con.close()
    return FOMC


# ------------------------------------------------------------------ shared pieces

def sweeps(ctx, s0: int, kinds: tuple, win=(570, 900)) -> list:
    """Every first sweep of each level on day s0 inside the time window (bar opens, ET minutes)."""
    s1 = ctx.day_end[ctx.day_of[s0]]
    t = ctx.tod
    span = np.flatnonzero((t[s0:s1 + 1] >= win[0]) & (t[s0:s1 + 1] <= win[1])) + s0
    if not len(span):
        return []
    out = []
    for side in (1, -1):
        lv = ctx.levels(s0, s0, kinds, side)
        am = ctx.days.get(s0, {}).get("_am")
        if "session" in kinds and am:
            lv = [x for x in lv if not x[0].startswith("ny_am")] + [("ny_am_low" if side > 0 else "ny_am_high", am[1] if side > 0 else am[0], am[2] + 1)]
        for item in lv:
            name, level = item[0], item[1]
            st = max(span[0], item[2] if len(item) > 2 else span[0])
            if st > span[-1]:
                continue
            sw = S.sweep_after(level, side, ctx.h, ctx.l, ctx.c, ctx.a, st, span[-1])
            if sw:
                sw["name"] = name
                out.append(sw)
    return sorted(out, key=lambda x: x["close_back"])


def bos_after(ctx, side: int, start: int, end: int):
    for i in range(start, min(end, ctx.n - 1) + 1):
        for e in ctx.bos_at.get(i, ()):
            if e.side == side:
                return e
    return None


def leg(ctx, e) -> tuple:
    """(low, high) of the BOS leg: the leg start to the BOS bar."""
    a, b = e.leg_start, e.i
    return float(ctx.l[a:b + 1].min()), float(ctx.h[a:b + 1].max())


def born_between(zs: list, borns: list, a: int, b: int) -> list:
    import bisect
    return zs[bisect.bisect_left(borns, a):bisect.bisect_right(borns, b)]


def move_fvg(ctx, e, side=None):
    side = side or e.side
    best = None
    for z in born_between(ctx.fvg, ctx.fvg_born, e.leg_start, e.i):
        if z.side == side and z.alive(e.i):
            best = z
    return best


def first_ifvg(ctx, side, a, b):
    return next((z for z in born_between(ctx.ifvg, ctx.ifvg_born, a, b) if z.side == side), None)


def move_ob(ctx, e):
    z = ctx.obs.get(e.i * 2 + (e.side > 0))
    return z if z is not None and z.alive(e.i) else None


def smt_ok(cx, i: int, side: int) -> bool:
    """SMT between this market and its partner at bar i (5m swings, the last two confirmed lows / highs)."""
    ctx, pc = cx["5m"], cx.get("partner")
    if pc is None:
        return False
    j = np.searchsorted(pc.idx.values, ctx.idx.values[i], side="right") - 1
    if j < 0:
        return False
    k = ("sl", "sl_prev") if side > 0 else ("sh", "sh_prev")
    return S.smt(ctx.sw[k[1]][i], ctx.sw[k[0]][i], pc.sw[k[1]][j], pc.sw[k[0]][j], side)


def passes(cx, v: dict, ctx, i: int, side: int, entry: float | None = None, legrng=None) -> bool:
    """The rulebook's filters, as variants switch them on (v['filters'])."""
    f = v.get("filters", ())
    if "bias" in f and ctx.bias[i] != side:
        return False
    if "htf" in f:
        t4, t1 = ctx.htf.get("4h", {}).get("trend"), ctx.htf.get("1h", {}).get("trend")
        if t4 is None or t1 is None or t4[i] != side or t1[i] != side:
            return False
    if "smt" in f and not smt_ok(cx, i if ctx is cx["5m"] else int(np.searchsorted(cx["5m"].idx.values, ctx.idx.values[i], side="right") - 1), side):
        return False
    if "windows" in f and not any(a <= ctx.tod[i] + ctx.mins < b + ctx.mins for a, b in WINDOWS):
        return False
    if "pressure" in f and not ctx.press[side][i]:
        return False
    if "news" in f and pd.Timestamp(ctx.date[i]) in fomc_days() and 13 * 60 + 45 - ctx.mins <= ctx.tod[i] <= 14 * 60 + 15:
        return False
    if "discount" in f and legrng is not None and entry is not None and not S.in_discount(entry, legrng[0], legrng[1], side):
        return False
    return ctx.tod[i] <= 15 * 60 + 30


def finish(ctx, s0: int, od: dict, v: dict, entry_est: float, stop: float, tgts: list | None = None) -> dict | None:
    """Stops, targets, exits and the 2R minimum for one order, per the variant's exit / stop menu."""
    side = od["side"]
    a = ctx.a[od["i"]]
    if not np.isfinite(a) or not np.isfinite(stop):
        return None
    sm = v.get("stop", "rule")
    if sm != "rule":
        k = {"atr1": 1, "atr2": 2, "atr3": 3}[sm]
        stop = entry_est - side * k * a
    risk = side * (entry_est - stop)
    if risk <= 0:
        return None
    if tgts is None:
        tgts = [p for _, p in ctx.targets(s0, od["i"], side, entry_est)]
    em = v.get("exit", "mine")
    od = {**od, "exit_close_at": ctx.exit_at[s0], "frame": ctx.tf}
    if od.get("type", "market") == "market":
        od["stop_dist"] = None
    od["stop"] = float(stop)
    if em in ("mine", "opp"):
        if len(tgts) < (2 if em == "mine" else 1):
            return None
        last = tgts[1] if em == "mine" else tgts[0]
        if side * (last - entry_est) < 2 * risk:  # Part A: at least 2R before costs
            return None
        od["target_prices"] = [(tgts[0], 0.5), (tgts[1], 0.5)] if em == "mine" else [(tgts[0], 1.0)]
        od["be_after_t1"] = em == "mine"
        if od.get("type") == "limit" and v.get("cancel_t1", True):
            od["cancel_px"] = tgts[0]
    elif em in ("r2", "r3"):
        od["targets"] = [(2.0 if em == "r2" else 3.0, 1.0)]
    elif em == "trail":
        od["trail"] = 2 * a
        od["targets"] = []
    od["meta"] = {**od.get("meta", {}), "t1": tgts[0] if tgts else None, "t2": tgts[1] if len(tgts) > 1 else None}
    return od


def entry_order(ctx, s0, v, e, sw, side, mode: str):
    """The sweep -> BOS model's entry by `mode` (bos / ob_edge / ob_mid / fvg_edge / fvg_ce / eq)."""
    lo, hi = leg(ctx, e)
    stop = sw["extreme"] - side * 0.1 * ctx.a[e.i]
    meta = {"sweep": sw["name"], "level": sw["level"], "sweep_extreme": sw["extreme"], "bos": e.level, "bos_i": e.i, "eq": (lo + hi) / 2}
    if mode == "bos":
        od = {"i": e.i, "side": side, "type": "market", "meta": meta}
        return od, float(ctx.c[e.i]), stop, (lo, hi)
    if mode.startswith("ob"):
        z = move_ob(ctx, e)
        if z is None:
            return None
        px = (z.top if side > 0 else z.bot) if mode == "ob_edge" else z.mid
        meta.update(zone="OB", zone_top=z.top, zone_bot=z.bot)
        return {"i": e.i, "side": side, "type": "limit", "entry": px, "valid_until": e.i + 20, "meta": meta}, px, stop, (lo, hi)
    if mode.startswith("fvg"):
        z = move_fvg(ctx, e)
        if z is None:
            return None
        px = (z.top if side > 0 else z.bot) if mode == "fvg_edge" else z.mid
        meta.update(zone="FVG", zone_top=z.top, zone_bot=z.bot)
        return ({"i": e.i, "side": side, "type": "limit", "entry": px, "valid_until": e.i + 20, "cancel_close": z.bot if side > 0 else z.top,
                 "meta": meta}, px, stop, (lo, hi))
    if mode == "eq":
        px = (lo + hi) / 2
        meta.update(zone="EQ")
        return {"i": e.i, "side": side, "type": "limit", "entry": px, "valid_until": e.i + 20, "meta": meta}, px, stop, (lo, hi)
    return None


# ------------------------------------------------------------------ U1-U4, U8: sweep -> BOS family

U1_KINDS = ("session", "htf")


def sweep_bos(cx, v, mode: str, kinds=U1_KINDS, discount=False, ctxname=None) -> list:
    ctx = cx[ctxname or v.get("tf", "5m")]
    out = []
    for s0 in ctx.day_start:
        for sw in sweeps(ctx, s0, v.get("kinds", kinds)):
            side = sw["side"]
            e = bos_after(ctx, side, sw["close_back"], sw["pierce"] + 12)
            if e is None:
                continue
            r = entry_order(ctx, s0, v, e, sw, side, mode)
            if r is None:
                continue
            od, px, stop, lr = r
            if discount and not S.in_discount(px, lr[0], lr[1], side):
                continue
            filt = dict(v)
            if not passes(cx, filt, ctx, e.i, side, px, lr):
                continue
            od = finish(ctx, s0, od, v, px, stop)
            if od:
                out.append(od)
    return out


def u1(cx, v):
    return sweep_bos(cx, {**v, "filters": tuple(set(v.get("filters", ())) | {"bias"})}, v.get("entry", "bos"))


def u2(cx, v):
    return sweep_bos(cx, {**v, "filters": tuple(set(v.get("filters", ())) | {"bias"})}, v.get("entry", "ob_edge"))


def u3(cx, v):
    return sweep_bos(cx, {**v, "filters": tuple(set(v.get("filters", ())) | {"bias"})}, v.get("entry", "fvg_edge"))


def u4(cx, v):
    vv = {**v, "filters": tuple(set(v.get("filters", ())) | {"bias"})}
    a = sweep_bos(cx, vv, "fvg_edge", discount=True)
    seen = {o["meta"]["bos_i"] for o in a}
    b = [o for o in sweep_bos(cx, vv, "ob_edge", discount=True) if o["meta"]["bos_i"] not in seen]
    return a + b


def u8(cx, v):
    ctx = cx[v.get("tf", "5m")]
    out = []
    for s0 in ctx.day_start:
        for sw in sweeps(ctx, s0, U1_KINDS):
            side = sw["side"]
            z = first_ifvg(ctx, side, sw["close_back"], sw["pierce"] + 12)
            if z is None or not passes(cx, v, ctx, z.born, side):
                continue
            px = z.top if side > 0 else z.bot
            stop = sw["extreme"] - side * 0.1 * ctx.a[z.born]
            od = {"i": z.born, "side": side, "type": "limit", "entry": px, "valid_until": z.born + 20, "cancel_close": z.bot if side > 0 else z.top,
                  "meta": {"sweep": sw["name"], "level": sw["level"], "sweep_extreme": sw["extreme"], "zone": "IFVG", "zone_top": z.top, "zone_bot": z.bot}}
            od = finish(ctx, s0, od, v, px, stop)
            if od:
                out.append(od)
    return out


# ------------------------------------------------------------------ lower-timeframe trigger helper

def lower_bos(lo_ctx, side: int, t0, bars: int = 12):
    """First BOS of `side` on the lower timeframe whose candle closes after time t0, within `bars` lower bars."""
    j0 = int(np.searchsorted(lo_ctx.idx.values, np.datetime64(t0), side="left"))
    return bos_after(lo_ctx, side, j0, j0 + bars)


def zone_touch(ctx, side, z_top, z_bot, start, end, need_pressure=False):
    for k in range(start, min(end, ctx.n - 1) + 1):
        inside = (ctx.l[k] <= z_top) if side > 0 else (ctx.h[k] >= z_bot)
        if inside:
            if (ctx.c[k] < z_bot) if side > 0 else (ctx.c[k] > z_top):
                return None  # closed through: invalid
            if not need_pressure or ctx.press[side][k]:
                return k
    return None


def close_time(ctx, i):
    return ctx.idx[i] + pd.Timedelta(minutes=ctx.mins)


# ------------------------------------------------------------------ U5

def u5(cx, v):
    c5, c15 = cx["5m"], cx.get("15m")
    lo_for = {"5m": cx.get("1m"), "15m": c5}
    out = []
    for s0 in c5.day_start:
        t4, t1 = c5.htf.get("4h", {}).get("trend"), c5.htf.get("1h", {}).get("trend")
        if t4 is None or not np.isfinite(t4[s0]) or not t4[s0] or not np.isfinite(t1[s0]):
            continue
        side = int(t4[s0])
        ex = c5 if t1[s0] == side else c15
        lo = lo_for["5m" if ex is c5 else "15m"]
        if ex is None or lo is None:
            continue
        es0 = int(np.searchsorted(ex.idx.values, c5.idx.values[s0], side="left"))
        if es0 >= ex.n or ex.date[es0] != c5.date[s0]:
            continue
        for sw in sweeps(ex, es0, ("htf",)):
            if sw["side"] != side:
                continue
            e = bos_after(ex, side, sw["close_back"], sw["pierce"] + 12)
            if e is None:
                continue
            lo_, hi_ = leg(ex, e)
            zs = [z for z in (move_fvg(ex, e), move_ob(ex, e)) if z is not None]
            zs += [b for b in born_between(ex.bb, ex.bb_born, e.i - 300, e.i) if b.side == side and b.alive(e.i)]
            z_top, z_bot = (max(z.top for z in zs), min(z.bot for z in zs)) if zs else ((lo_ + hi_) / 2, (lo_ + hi_) / 2)
            k = zone_touch(ex, side, z_top, z_bot, e.i + 1, e.i + 20, need_pressure=True)
            if k is None:
                continue
            lb = lower_bos(lo, side, close_time(ex, k))
            if lb is None:
                continue
            ls0 = lo.day_start[lo.day_of[lb.i]]
            if not passes(cx, v, lo, lb.i, side):
                continue
            stop = sw["extreme"] - side * 0.1 * ex.a[e.i]
            od = {"i": lb.i, "side": side, "type": "market", "meta": {"exec": ex.tf, "sweep": sw["name"], "sweep_extreme": sw["extreme"], "bos": e.level,
                                                                      "zone_top": z_top, "zone_bot": z_bot, "lower_bos": lb.level}}
            od = finish(lo, ls0, od, v, float(lo.c[lb.i]), stop)
            if od:
                out.append(od)
    return out


# ------------------------------------------------------------------ U6

def u6(cx, v):
    c = cx.get("30m")
    if c is None:
        return []
    out = []
    for s0, s1 in zip(c.day_start, c.day_end):
        lv = c.days.get(s0, {})
        am = [k for k in range(s0, s1 + 1) if 570 <= c.tod[k] < 720]
        sets = []
        if "london_high" in lv and "london_low" in lv:
            sets.append((lv["london_high"], lv["london_low"], [k for k in range(s0, s1 + 1) if c.tod[k] < 720]))
        if am:
            sets.append((float(c.h[am].max()), float(c.l[am].min()), [k for k in range(s0, s1 + 1) if c.tod[k] >= 780]))
        for hi, lo, ks in sets:
            for k in ks:
                a = c.a[k]
                if not np.isfinite(a):
                    continue
                for side, lvl in ((1, lo), (-1, hi)):
                    near = (c.l[k] <= lvl + 0.1 * a) if side > 0 else (c.h[k] >= lvl - 0.1 * a)
                    back = (c.c[k] > lvl) if side > 0 else (c.c[k] < lvl)
                    if near and back and c.press[side][k]:
                        t4, t1 = c.htf.get("4h", {}).get("trend"), c.htf.get("1h", {}).get("trend")
                        if t4 is None or t4[k] != side or t1[k] != side or not passes(cx, v, c, k, side):
                            continue
                        stop = lvl - side * 0.25 * a
                        od = {"i": k, "side": side, "type": "market", "meta": {"level": lvl, "range": (hi, lo)}}
                        od = finish(c, s0, od, v, float(c.c[k]), stop, tgts=[(hi + lo) / 2, hi if side > 0 else lo])
                        if od:
                            out.append(od)
    return out


# ------------------------------------------------------------------ U7

def u7(cx, v):
    c = cx.get("1h")
    if c is None:
        return []
    out = []
    for s0 in c.day_start:
        lv = c.days.get(s0, {})
        for sw in sweeps(c, s0, ("pdhl", "pwhl"), win=(540, 900)):
            side = sw["side"]
            e = bos_after(c, side, sw["close_back"], min(sw["pierce"] + 12, c.day_end[c.day_of[s0]]))  # same session: 15:45 time stop
            if e is None:
                continue
            if any(((c.c[k] < sw["level"]) if side > 0 else (c.c[k] > sw["level"])) for k in range(sw["close_back"] + 1, e.i)):
                continue
            tgt = lv.get("PDH" if side > 0 else "PDL")
            if tgt is None or not passes(cx, v, c, e.i, side):
                continue
            stop = sw["extreme"] - side * 0.1 * c.a[e.i]
            od = {"i": e.i, "side": side, "type": "market", "meta": {"sweep": sw["name"], "level": sw["level"], "sweep_extreme": sw["extreme"]}}
            od = finish(c, s0, od, {**v, "exit": v.get("exit", "opp")}, float(c.c[e.i]), stop, tgts=[tgt, tgt])
            if od:
                out.append(od)
    return out


# ------------------------------------------------------------------ U9

def u9(cx, v):
    c5, c1 = cx["5m"], cx.get("1m")
    out = []
    for s0 in c5.day_start:
        lv = c5.days.get(s0, {})
        am = lv.get("_am")
        for sw in sweeps(c5, s0, ("session", "htf", "pdhl"), win=(810, 900)):
            side = sw["side"]
            if c5.trend15[sw["close_back"]] != side:
                continue
            e = bos_after(c5, side, sw["close_back"], sw["pierce"] + 12)
            if e is None:
                continue
            z = move_fvg(c5, e) or move_ob(c5, e)
            lo_, hi_ = leg(c5, e)
            zt, zb = (z.top, z.bot) if z is not None else ((lo_ + hi_) / 2, (lo_ + hi_) / 2)
            k = zone_touch(c5, side, zt, zb, e.i + 1, e.i + 20)
            if k is None:
                continue
            tg = [p for _, p in c5.targets(s0, k, side, float(c5.c[k]))]
            if am:
                ext = am[0] if side > 0 else am[1]
                if side * (ext - c5.c[k]) > 0:
                    tg = sorted(set(tg[:1] + [ext]), key=lambda p: side * (p - c5.c[k]))
            stop = sw["extreme"] - side * 0.1 * c5.a[e.i]
            meta = {"sweep": sw["name"], "sweep_extreme": sw["extreme"], "bos": e.level, "zone_top": zt, "zone_bot": zb}
            if v.get("entry", "1m") == "1m" and c1 is not None:
                lb = lower_bos(c1, side, close_time(c5, k))
                if lb is None or not passes(cx, v, c1, lb.i, side):
                    continue
                ls0 = c1.day_start[c1.day_of[lb.i]]
                od = finish(c1, ls0, {"i": lb.i, "side": side, "type": "market", "meta": meta}, v, float(c1.c[lb.i]), stop, tgts=tg)
            else:
                if not passes(cx, v, c5, k, side):
                    continue
                od = finish(c5, s0, {"i": k, "side": side, "type": "market", "meta": meta}, v, float(c5.c[k]), stop, tgts=tg)
            if od:
                out.append(od)
    return out


# ------------------------------------------------------------------ U10

def u10(cx, v):
    ctx, pc = cx["5m"], cx.get("partner")
    if pc is None:
        return []
    out = []
    for e in ctx.ev:
        i, side = e.i, e.side
        k = ("sl", "sl_prev") if side > 0 else ("sh", "sh_prev")
        a_last, a_prev, a_i = ctx.sw[k[0]][i], ctx.sw[k[1]][i], ctx.sw[k[0] + "_i"][i]
        j = int(np.searchsorted(pc.idx.values, ctx.idx.values[i], side="right") - 1)
        if j < 0 or a_i < i - 24:
            continue
        b_last, b_prev = pc.sw[k[0]][j], pc.sw[k[1]][j]
        if not S.smt(a_prev, a_last, b_prev, b_last, side):
            continue
        lagging = (a_last > a_prev) if side > 0 else (a_last < a_prev)  # this market did NOT make the new extreme
        if lagging != (v.get("trade", "lagging") == "lagging"):
            continue
        s0 = ctx.day_start[ctx.day_of[i]]
        if not passes(cx, v, ctx, i, side):
            continue
        stop = a_last - side * 0.1 * ctx.a[i]
        od = finish(ctx, s0, {"i": i, "side": side, "type": "market", "meta": {"smt": True, "swing": a_last, "partner": pc.symbol}}, v,
                    float(ctx.c[i]), stop)
        if od:
            out.append(od)
    return out


# ------------------------------------------------------------------ U11, U13 (return to a zone with a pressure candle)

def zone_return(cx, v, zones, buffer=0.1, name="BPR"):
    ctx = cx["5m"]
    out = []
    for z in zones:
        side = z.side
        if not np.isfinite(ctx.a[z.born]):
            continue
        k = zone_touch(ctx, side, z.top, z.bot, z.born + 1, min(z.born + 60, ctx.day_end[ctx.day_of[z.born]]), need_pressure=True)
        if k is None or not passes(cx, v, ctx, k, side):
            continue
        s0 = ctx.day_start[ctx.day_of[k]]
        stop = (z.bot - buffer * ctx.a[k]) if side > 0 else (z.top + buffer * ctx.a[k])
        od = finish(ctx, s0, {"i": k, "side": side, "type": "market", "meta": {"zone": name, "zone_top": z.top, "zone_bot": z.bot}}, v,
                    float(ctx.c[k]), stop)
        if od:
            out.append(od)
    return out


def u11(cx, v):
    return zone_return(cx, v, cx["5m"].bpr, name="BPR")


def u13(cx, v):
    return zone_return(cx, v, cx["5m"].bb, name="BB")


# ------------------------------------------------------------------ U12

def u12(cx, v):
    ctx = cx["5m"]
    out = []
    for e in ctx.ev:
        side, st = e.side, e.leg_start
        day_end = ctx.day_end[ctx.day_of[e.i]]
        ext = ctx.h[e.i] if side > 0 else ctx.l[e.i]
        start_px = ctx.l[st] if side > 0 else ctx.h[st]
        for k in range(e.i + 1, min(e.i + 60, day_end) + 1):
            top, bot = S.golden_zone(start_px, ext, 1) if side > 0 else S.golden_zone(ext, start_px, -1)
            inzone = (ctx.l[k] <= top and ctx.h[k] >= bot)
            if inzone:
                if (ctx.c[k] < start_px) if side > 0 else (ctx.c[k] > start_px):
                    break
                fv = [z for z in born_between(ctx.fvg, ctx.fvg_born, k - 300, k) if z.side == side and z.alive(k) and z.top >= bot and z.bot <= top]
                if fv and ctx.press[side][k] and passes(cx, v, ctx, k, side):
                    s0 = ctx.day_start[ctx.day_of[k]]
                    stop = start_px - side * 0.1 * ctx.a[k]
                    tg = [ext] + [p for _, p in ctx.targets(s0, k, side, ext)]
                    od = finish(ctx, s0, {"i": k, "side": side, "type": "market", "meta": {"fib_from": start_px, "fib_to": ext, "zone": "golden"}},
                                v, float(ctx.c[k]), stop, tgts=tg)
                    if od:
                        out.append(od)
                    break
            ext = max(ext, ctx.h[k]) if side > 0 else min(ext, ctx.l[k])
    return out


# ------------------------------------------------------------------ U14

def u14(cx, v):
    ctx = cx["5m"]
    out = []
    runs = S.liquidity_run(ctx.o, ctx.h, ctx.l, ctx.c, ctx.a, np.r_[np.nan, ctx.sw["sh"][:-1]], np.r_[np.nan, ctx.sw["sl"][:-1]])
    for r in runs:
        side, k = r["side"], r["born"]
        if k >= ctx.n or ctx.tod[k] > 15 * 60 + 30:
            continue
        top, bot = r["fvg"] if side > 0 else (r["fvg"][0], r["fvg"][1])
        top, bot = max(r["fvg"]), min(r["fvg"])
        px = (top if side > 0 else bot) if v.get("entry", "edge") == "edge" else (top + bot) / 2
        stop = ((bot if side > 0 else top) if v.get("stop14", "fvg") == "fvg" else r["start"]) - side * 0.1 * ctx.a[k]
        if not passes(cx, v, ctx, k, side):
            continue
        s0 = ctx.day_start[ctx.day_of[k]]
        risk = side * (px - stop)
        if risk <= 0:
            continue
        beyond = [p for _, p in ctx.targets(s0, k, side, px + side * 2 * risk)]
        tg = [px + side * 2 * risk] + (beyond[:1] or [px + side * 2 * risk])
        od = {"i": k, "side": side, "type": "limit", "entry": px, "valid_until": k + 20, "cancel_close": bot if side > 0 else top,
              "meta": {"zone": "run FVG", "zone_top": top, "zone_bot": bot}}
        od = finish(ctx, s0, od, {**v, "cancel_t1": False}, px, stop, tgts=tg)
        if od:
            out.append(od)
    return out


# ------------------------------------------------------------------ U15, U18 (Power of 3)

def amd_events(ctx, s0):
    """(range, sweep) pairs: accumulation of 6+ candles within 1 ATR ending 09:30-11:30 ET, then a sweep of an edge within 24 candles."""
    s1 = ctx.day_end[ctx.day_of[s0]]
    out, used = [], -1
    for end in range(s0 + 5, s1 + 1):
        if ctx.tod[end] > 690 or end <= used:
            if ctx.tod[end] > 690:
                break
            continue
        acc = S.accumulation(ctx.h, ctx.l, ctx.a, end)
        if acc is None or (end + 1 <= s1 and S.accumulation(ctx.h, ctx.l, ctx.a, end + 1)):
            continue  # wait for the range to finish
        hi, lo = acc[2], acc[3]
        for side, lvl in ((1, lo), (-1, hi)):
            sw = S.sweep_after(lvl, side, ctx.h, ctx.l, ctx.c, ctx.a, end + 1, min(end + 24, s1))
            if sw:
                out.append(((hi, lo, acc[0], end), sw))
                used = sw["close_back"]
                break
    return out


def profile_ok(ctx, s0) -> bool:
    """Profiles (a)/(b) from the previous NY session: it ranged (a) or made a false break (b) -> expect a reversal today."""
    d = ctx.day_of[s0]
    if d == 0:
        return False
    p0, p1 = ctx.day_start[d - 1], ctx.day_end[d - 1]
    rng = ctx.h[p0:p1 + 1].max() - ctx.l[p0:p1 + 1].min()
    a = np.nanmean(ctx.a[p0:p1 + 1])
    ranged = rng <= 6 * a
    lv = ctx.days.get(p0, {})
    fb = any(S.sweep_after(lv[k], s, ctx.h, ctx.l, ctx.c, ctx.a, p0, p1) for k, s in (("PDL", 1), ("PDH", -1)) if k in lv)
    return S.session_profile({"ranged": ranged, "false_break": bool(fb), "reversed": False}) in ("a", "b")


def u15(cx, v):
    ctx = cx["5m"]
    out = []
    for s0 in ctx.day_start:
        if v.get("profile") and not profile_ok(ctx, s0):
            continue
        for (hi, lo, a0, a1), sw in amd_events(ctx, s0):
            side = sw["side"]
            e = bos_after(ctx, side, sw["close_back"], sw["pierce"] + 12)
            if e is None or not passes(cx, v, ctx, e.i, side):
                continue
            stop = sw["extreme"] - side * 0.1 * ctx.a[e.i]
            far = hi if side > 0 else lo
            od = finish(ctx, s0, {"i": e.i, "side": side, "type": "market", "meta": {"range": (hi, lo), "sweep_extreme": sw["extreme"], "bos": e.level}},
                        v, float(ctx.c[e.i]), stop, tgts=[far, far + side * (hi - lo)])
            if od:
                out.append(od)
    return out


def u18(cx, v):
    ctx = cx["5m"]
    out = []
    for s0 in ctx.day_start:
        for (hi, lo, a0, a1), sw in amd_events(ctx, s0):
            side = sw["side"]
            j = sw["pierce"]
            prev = ctx.sw["sl_i" if side > 0 else "sh_i"][j]
            if prev < 0:
                continue
            ext_i = j + int(np.argmin(ctx.l[j:sw["close_back"] + 1]) if side > 0 else np.argmax(ctx.h[j:sw["close_back"] + 1]))
            div = (ctx.rsi[ext_i] > ctx.rsi[prev]) if side > 0 else (ctx.rsi[ext_i] < ctx.rsi[prev])
            if not div:
                continue
            e = bos_after(ctx, side, sw["close_back"], sw["pierce"] + 12)
            if e is None or not smt_ok(cx, e.i, side):
                continue
            z = move_fvg(ctx, e)
            if z is None:
                continue
            k = next((k for k in range(e.i, min(e.i + 20, ctx.n - 1)) if ((ctx.c[k] > z.top) if side > 0 else (ctx.c[k] < z.bot))), None)
            if k is None or not passes(cx, v, ctx, k, side):
                continue
            px = z.mid
            stop = (z.bot if side > 0 else z.top) - side * 0.1 * ctx.a[k]
            risk = side * (px - stop)
            od = {"i": k, "side": side, "type": "limit", "entry": px, "valid_until": k + 20, "cancel_close": z.bot if side > 0 else z.top,
                  "meta": {"range": (hi, lo), "rsi_div": True, "smt": True, "zone": "FVG CE", "zone_top": z.top, "zone_bot": z.bot}}
            od = finish(ctx, s0, od, {**v, "exit": v.get("exit", "r2"), "cancel_t1": False}, px, stop, tgts=[px + side * 2 * risk, px + side * 3 * risk])
            if od:
                out.append(od)
    return out


# ------------------------------------------------------------------ U16

def u16(cx, v):
    ctx = cx["5m"]
    out = []
    for s0 in ctx.day_start:
        lv = ctx.days.get(s0, {})
        for sw in sweeps(ctx, s0, ("session", "htf")):
            side = sw["side"]
            e = bos_after(ctx, side, sw["close_back"], sw["pierce"] + 12)
            iz = first_ifvg(ctx, side, sw["close_back"], sw["pierce"] + 12)
            if e is None and iz is None:
                continue
            if e is None or (iz is not None and iz.born < e.i):
                trig_i, lo_, hi_ = iz.born, *sorted([sw["extreme"], ctx.c[iz.born]])
                z = iz
            else:
                trig_i = e.i
                lo_, hi_ = leg(ctx, e)
                z = move_fvg(ctx, e)
            px = (z.top if side > 0 else z.bot) if z is not None else (lo_ + hi_) / 2
            asia = lv.get("asia_low" if side > 0 else "asia_high")
            if asia is not None and ((ctx.c[trig_i] < asia) if side > 0 else (ctx.c[trig_i] > asia)):
                continue
            if not passes(cx, v, ctx, trig_i, side):
                continue
            stop = sw["extreme"] - side * 0.1 * ctx.a[trig_i]
            od = {"i": trig_i, "side": side, "type": "limit", "entry": px, "valid_until": trig_i + 20,
                  "meta": {"sweep": sw["name"], "sweep_extreme": sw["extreme"], "zone": "FVG" if z is not None else "EQ"}}
            if z is not None:
                od["cancel_close"] = z.bot if side > 0 else z.top
            od = finish(ctx, s0, od, {**v, "exit": v.get("exit", "opp")}, px, stop)
            if od:
                out.append(od)
    return out


# ------------------------------------------------------------------ U17

def u17(cx, v):
    ctx = cx["5m"]
    out = []
    for s0, s1 in zip(ctx.day_start, ctx.day_end):
        if ctx.tod[s0] != 570 or s0 + 3 > s1:
            continue
        hi, lo = ctx.h[s0:s0 + 3].max(), ctx.l[s0:s0 + 3].min()
        for k in range(s0 + 3, s1 + 1):
            side = 1 if ctx.c[k] > hi else -1 if ctx.c[k] < lo else 0
            if not side:
                continue
            if passes(cx, v, ctx, k, side):
                stop = (lo if side > 0 else hi) if v.get("stop17", "opposite") == "opposite" else (hi + lo) / 2
                tg = None if v.get("exit", "r2") != "mine" else None
                vv = {**v, "exit": v.get("exit", "r2")}
                od = finish(ctx, s0, {"i": k, "side": side, "type": "market", "meta": {"or_high": hi, "or_low": lo}}, vv, float(ctx.c[k]), stop, tgts=tg)
                if od:
                    out.append(od)
            break
    return out


# ------------------------------------------------------------------ U19

def u19(cx, v):
    c5, c1 = cx["5m"], cx.get("1m")
    out = []
    for s0 in c5.day_start:
        lv = c5.days.get(s0, {})
        if not any(k in lv for k in ("asia_high", "london_high")):
            continue
        for sw in sweeps(c5, s0, ("session",), win=(570, 900)):
            if not sw["name"].startswith(("asia", "london")):
                continue
            side = sw["side"]
            e = bos_after(c5, side, sw["close_back"], sw["pierce"] + 12)
            iz = first_ifvg(c5, side, sw["close_back"], sw["pierce"] + 12)
            if e is None and iz is None:
                continue
            if e is not None and (iz is None or e.i <= iz.born):
                trig = e.i
                lo_, hi_ = leg(c5, e)
                z = move_fvg(c5, e)
            else:
                trig = iz.born
                lo_, hi_ = sorted([sw["extreme"], float(c5.c[iz.born])])
                z = iz
            zt, zb = (z.top, z.bot) if z is not None else ((lo_ + hi_) / 2, (lo_ + hi_) / 2)
            opp = sorted([lv[k] for k in (("asia_high", "london_high") if side > 0 else ("asia_low", "london_low")) if k in lv],
                         key=lambda p: side * p)
            stop = sw["extreme"] - side * 0.1 * c5.a[trig]
            meta = {"sweep": sw["name"], "level": sw["level"], "sweep_extreme": sw["extreme"], "zone_top": zt, "zone_bot": zb,
                    "trigger": "BOS" if z is not iz else "IFVG"}
            if v.get("entry", "1m") == "1m" and c1 is not None:
                k = zone_touch(c5, side, zt, zb, trig + 1, trig + 20)
                if k is None:
                    continue
                t0 = close_time(c5, k)
                lb = lower_bos(c1, side, t0)
                j0 = int(np.searchsorted(c1.idx.values, np.datetime64(t0), side="left"))
                lz = first_ifvg(c1, side, j0, j0 + 12)
                li = lz.born if lz is not None else None
                cand = [x for x in ((lb.i if lb else None), li) if x is not None]
                if not cand:
                    continue
                i1 = min(cand)
                if not passes(cx, v, c1, i1, side):
                    continue
                ls0 = c1.day_start[c1.day_of[i1]]
                tg = [p for p in opp if side * (p - c1.c[i1]) > 0]
                od = finish(c1, ls0, {"i": i1, "side": side, "type": "market", "meta": meta}, v, float(c1.c[i1]), stop, tgts=tg)
            else:
                px = zt if side > 0 else zb
                if not passes(cx, v, c5, trig, side):
                    continue
                tg = [p for p in opp if side * (p - px) > 0]
                od = {"i": trig, "side": side, "type": "limit", "entry": px, "valid_until": trig + 20, "meta": meta}
                od = finish(c5, s0, od, v, px, stop, tgts=tg)
            if od:
                out.append(od)
    return out


STRATEGIES = {"U1": u1, "U2": u2, "U3": u3, "U4": u4, "U5": u5, "U6": u6, "U7": u7, "U8": u8, "U9": u9, "U10": u10, "U11": u11,
              "U12": u12, "U13": u13, "U14": u14, "U15": u15, "U16": u16, "U17": u17, "U18": u18, "U19": u19}
NAMES = {"U1": "Sweep + BOS (BOS close)", "U2": "Sweep + BOS + OB retest", "U3": "Sweep + BOS + FVG retest", "U4": "OB/FVG in discount",
         "U5": "Multi-timeframe bias model", "U6": "Session range S/R (30m)", "U7": "Weekly/daily level sweep (1h)", "U8": "Inverse FVG reversal",
         "U9": "NY PM session model", "U10": "SMT divergence", "U11": "BPR return", "U12": "Fib golden zone + FVG", "U13": "Breaker continuation",
         "U14": "Liquidity run continuation", "U15": "Power of 3", "U16": "HTF draw -> LTF reversal", "U17": "15m opening range breakout",
         "U18": "AMD + RSI + SMT", "U19": "Asia/London sweep"}


# ------------------------------------------------------------------ Phase 3 hybrids (registry amendment 3)

def h1(cx, v):
    """U17 + SMT confirmation: the other index has also closed outside its own opening range, same direction, by the same 5m bar."""
    pc = cx.get("partner")
    if pc is None:
        return []
    ors = {}
    for s0, s1 in zip(pc.day_start, pc.day_end):
        if pc.tod[s0] != 570 or s0 + 3 > s1:
            continue
        hi, lo = pc.h[s0:s0 + 3].max(), pc.l[s0:s0 + 3].min()
        brk = {}
        for k in range(s0 + 3, s1 + 1):
            if 1 not in brk and pc.c[k] > hi:
                brk[1] = pc.idx[k]
            if -1 not in brk and pc.c[k] < lo:
                brk[-1] = pc.idx[k]
        ors[pd.Timestamp(pc.date[s0])] = brk
    ctx = cx["5m"]
    out = []
    for od in u17(cx, v):
        side, i = od["side"], od["i"]
        b = ors.get(pd.Timestamp(ctx.date[i]), {}).get(side)
        if b is not None and b <= ctx.idx[i]:
            od["meta"] = {**od["meta"], "smt_confirm": True}
            out.append(od)
    return out


def h2(cx, v):
    return u19(cx, {**v, "filters": tuple(set(v.get("filters", ())) | {"windows", "bias"})})


def h3(cx, v):
    """U10 on 15m: SMT on 15m swings, BOS on the lagging market, limit at the 15m FVG the move left."""
    ctx, pc = cx.get("15m"), cx.get("partner15")
    if ctx is None or pc is None:
        return []
    out = []
    for e in ctx.ev:
        i, side = e.i, e.side
        k = ("sl", "sl_prev") if side > 0 else ("sh", "sh_prev")
        a_last, a_prev, a_i = ctx.sw[k[0]][i], ctx.sw[k[1]][i], ctx.sw[k[0] + "_i"][i]
        j = int(np.searchsorted(pc.idx.values, ctx.idx.values[i], side="right") - 1)
        if j < 0 or a_i < i - 12 or not S.smt(a_prev, a_last, pc.sw[k[1]][j], pc.sw[k[0]][j], side):
            continue
        if not ((a_last > a_prev) if side > 0 else (a_last < a_prev)):
            continue
        z = move_fvg(ctx, e)
        if z is None or not passes(cx, v, ctx, i, side):
            continue
        s0 = ctx.day_start[ctx.day_of[i]]
        px = z.top if side > 0 else z.bot
        stop = a_last - side * 0.1 * ctx.a[i]
        od = {"i": i, "side": side, "type": "limit", "entry": px, "valid_until": i + 20, "cancel_close": z.bot if side > 0 else z.top,
              "meta": {"smt": True, "zone": "15m FVG", "zone_top": z.top, "zone_bot": z.bot}}
        od = finish(ctx, s0, od, {**v, "cancel_t1": False}, px, stop)
        if od:
            out.append(od)
    return out


def h4(cx, v):
    return u12(cx, {**v, "filters": tuple(set(v.get("filters", ())) | {"bias", "htf"})})


HYBRIDS = {"H1": h1, "H2": h2, "H3": h3, "H4": h4}
NAMES.update({"H1": "U17 + SMT confirmation", "H2": "U19 + entry windows + daily bias", "H3": "U10 on 15m, FVG entry", "H4": "U12 with the trend"})
