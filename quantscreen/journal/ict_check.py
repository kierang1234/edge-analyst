"""Screenshot checklist (user's call, 10 Dec 2026): next to a logged trade's screenshot, each step of the user's ICT model as YOU ticked
it and as the CODE reads it from the bars at the trade's entry time.

The code's reading uses the same pieces as the backtest and the live test (research/search/user_ict.py, user_ict_forward.fill_ctx):
Yahoo completed 5m bars of the market's ETF proxy (regular session, last ~60 days), completed 1h / 4h bars, completed daily bars.
Only bars that CLOSED before the entry time are read. Levels are the ETF's, so price comparisons with the trade (stop beyond the
sweep) are scaled by the ETF / CFD ratio at entry (approximate). Descriptive only: it never changes the trade, a card or a rule.
"""
from __future__ import annotations

import time

import numpy as np
import pandas as pd

from .ict_review import CORE, EXTRA, ticks

PROXY = {"US100": "QQQ", "NASDAQ": "QQQ", "NAS100": "QQQ", "US TECH 100": "QQQ", "US500": "SPY", "SPX": "SPY", "S&P 500": "SPY",
         "US30": "DIA", "DOW": "DIA", "US2000": "IWM", "RUSSELL": "IWM", "GOLD": "GLD", "XAUUSD": "GLD", "SILVER": "SLV",
         "OIL": "USO", "CRUDE": "USO", "WTI": "USO", "NATGAS": "UNG", "NATURAL GAS": "UNG"}
ZONES = (("London", 120, 300), ("NY open", 570, 600), ("AM Silver Bullet", 600, 660), ("PM Silver Bullet", 840, 900))
_CACHE: dict = {}
TTL = 600


def proxy(p: dict) -> str | None:
    feed = str(p.get("price_feed") or "").upper()
    if feed and not feed.startswith("^") and "=" not in feed:
        return feed
    m = str(p.get("market") or "").upper()
    for k, v in PROXY.items():
        if k in m:
            return v
    return m if m.isalpha() and len(m) <= 5 else None


def _frames(sym: str):
    hit = _CACHE.get(sym)
    if hit and time.time() - hit[0] < TTL:
        return hit[1]
    from research.search import user_ict_forward as F
    fr = F.yahoo(sym)
    _CACHE[sym] = (time.time(), fr)
    return fr


def _zone(tod: int) -> str:
    return next((n for n, a, b in ZONES if a <= tod < b), "outside the killzones")


def _step(key: str, label: str, you: bool, code, detail: str) -> dict:
    agree = None if code is None else (bool(code) == you)
    return {"key": key, "step": label, "core": key in CORE, "you": you, "code": code, "detail": detail, "agree": agree}


def check(p: dict, frames: tuple | None = None) -> dict:
    """Each ICT step for one trade: ticked by you, read by the code (True / False / None = can't tell), and a one-line reason."""
    you = ticks(p)
    side = 1 if str(p.get("direction")) == "long" else -1
    t = pd.Timestamp(int(p.get("created_utc") or 0), unit="s", tz="UTC")
    sym = proxy(p)
    base = {"market": p.get("market"), "proxy": sym, "side": "LONG" if side > 0 else "SHORT", "entry_utc": int(t.timestamp()),
            "note": ("The code reads your ICT model's steps from the bars that had CLOSED before your entry (the backtest's own code), on "
                     f"{sym or 'no proxy'} 5m / 1h / 4h / daily bars from Yahoo. ETF levels, so price checks are scaled to your trade (approximate). "
                     "It describes the trade; it never changes it. One trade proves nothing.")}
    unknown = lambda why: {**base, "available": False, "why": why,  # noqa: E731
                           "steps": [_step(k, v, k in you, None, why) for k, v in {**CORE, **EXTRA}.items()]}
    if not sym:
        return unknown("No ETF proxy for this market: the code can't read it.")
    try:
        m5, h1, daily = frames if frames is not None else _frames(sym)
    except Exception as e:  # feed down
        return unknown(f"Couldn't load {sym} bars ({type(e).__name__}).")
    if m5 is None or m5.empty:
        return unknown(f"No {sym} 5m bars.")
    closed = m5.index + pd.Timedelta(minutes=5) <= t
    if not closed.any() or m5.index[closed][-1].tz_convert("America/New_York").date() != t.tz_convert("America/New_York").date():
        first = m5.index[0].tz_convert("Europe/London").strftime("%d %b")
        why = ("Before the New York session (09:30 NY) or not a session day: the coded model reads New York 5m bars only."
               if m5.index[0] <= t else f"Older than the free 5m history (from {first}).")
        return unknown(why)

    from quantscreen.engine import smc as S
    from research.rulebook import core as K
    from research.rulebook.ctx import Ctx
    from research.search import user_ict as U
    from research.search import user_ict_forward as F
    ctx = Ctx(sym, "5m", df=m5)
    F.fill_ctx(ctx, h1, daily)
    fomc = {pd.Timestamp(x) for x in pd.read_csv(F.ROOT / "research" / "lab" / "fomc_dates.csv")["decision_date"]}
    aux = U.aux_readings(ctx.df, F.pad_daily(daily, ctx.date), fomc, U._skip_days(sym, ctx.date))
    i = int(np.flatnonzero(closed)[-1])
    s0 = int(ctx.day_start[np.searchsorted(ctx.day_start, i, side="right") - 1])
    h, l, c, a, tod = ctx.h, ctx.l, ctx.c, ctx.a, ctx.tod
    word = {1: "up", -1: "down", 0: "none"}
    four = ctx.htf.get("4h", {})
    t4, sh4, sl4 = four.get("trend"), four.get("sh"), four.get("sl")
    px = float(c[i])
    ratio = float(p["entry"]) / px if p.get("entry") else None
    if ratio is not None and not (0.02 < ratio < 50):
        ratio = None
    steps = []

    b = int(ctx.bias[i])
    steps.append(_step("daily bias", CORE["daily bias"], "daily bias" in you, b == side, f"daily bias {word.get(b, '?')} (completed days)"))
    b4 = int(t4[i]) if t4 is not None and np.isfinite(t4[i]) else 0
    steps.append(_step("4H bias", CORE["4H bias"], "4H bias" in you, (b4 == side) if t4 is not None else None,
                       f"4H structure {word.get(b4, '?')}" if t4 is not None else "no 4H bars"))
    eq4 = (sh4[i] + sl4[i]) / 2 if sh4 is not None and np.isfinite(sh4[i]) and np.isfinite(sl4[i]) else np.nan
    steps.append(_step("discount/premium", CORE["discount/premium"], "discount/premium" in you,
                       None if not np.isfinite(eq4) else bool(side * (px - eq4) < 0),
                       "no 4H range yet" if not np.isfinite(eq4) else
                       f"{sym} {px:.2f} {'below' if px < eq4 else 'above'} the 4H equilibrium {eq4:.2f}"))

    lv = [x for x in ctx.levels(s0, s0, U.KINDS, side) if not x[0].startswith("ny_am")]
    sws = []
    for name, level in lv:
        sw = S.sweep_after(level, side, h, l, c, a, s0, i)
        if sw and sw["close_back"] <= i:
            sws.append({**sw, "name": name})
    sws.sort(key=lambda x: x["close_back"])
    names = sorted({s["name"] for s in sws})
    steps.append(_step("sweep", CORE["sweep"], "sweep" in you, bool(sws),
                       f"swept today before entry: {', '.join(names)}" if sws else
                       f"no {'low' if side > 0 else 'high'} swept today before entry (PDH/PDL, PWH/PWL, 1H/4H swings, equal levels)"))

    mss, msw = None, None
    for sw in sws:
        cb = sw["close_back"]
        e = next((ev for j in range(cb + 1, min(cb + 12, i) + 1) for ev in ctx.bos_at.get(j, ()) if ev.side == side and ev.displacement), None)
        if e is not None:
            mss, msw = e, sw
    uk = lambda j: (ctx.df.index[j] + pd.Timedelta(minutes=5)).tz_convert("Europe/London").strftime("%H:%M")  # noqa: E731
    steps.append(_step("MSS displacement", CORE["MSS displacement"], "MSS displacement" in you, None if not sws else mss is not None,
                       "needs a sweep first" if not sws else (f"5m break with displacement at {uk(mss.i)} UK, after the {msw['name']} sweep"
                                                              if mss else "no 5m break with displacement within 12 bars of a sweep")))
    z, kind = (None, None)
    if mss is not None:
        z, kind = K.move_fvg(ctx, mss), "FVG"
        if z is None:
            z, kind = K.first_ifvg(ctx, side, mss.leg_start, mss.i), "IFVG"
    steps.append(_step("FVG/IFVG", CORE["FVG/IFVG"], "FVG/IFVG" in you, None if mss is None else z is not None,
                       "needs the break first" if mss is None else (f"{kind} {z.bot:.2f}-{z.top:.2f} in the move" if z is not None else "no FVG or IFVG in the move")))
    et = int(t.tz_convert("America/New_York").hour * 60 + t.tz_convert("America/New_York").minute)
    inwin = any(w0 <= et < w1 for w0, w1 in U.WINDOWS)
    steps.append(_step("killzone", CORE["killzone"], "killzone" in you, inwin,
                       f"entry {t.tz_convert('America/New_York').strftime('%H:%M')} New York ({_zone(et)}); the coded model trades 09:30-11:00 and 14:00-15:00 NY"))

    if mss is not None:
        agree, contra = U.support(aux, side, msw["pierce"], mss.i)
        steps.append(_step("support agreed", EXTRA["support agreed"], "support agreed" in you, bool(agree) and not contra,
                           (f"agreed: {', '.join(agree)}" if agree else "none agreed") + ("; 1H Stoch RSI turning against" if contra else "")))
    else:
        steps.append(_step("support agreed", EXTRA["support agreed"], "support agreed" in you, None, "needs the break first"))
    stop = p.get("stop")
    if sws and stop is not None and ratio:
        ext = (msw or sws[-1])["extreme"] * ratio
        beyond = (float(stop) < ext) if side > 0 else (float(stop) > ext)
        steps.append(_step("stop beyond sweep", EXTRA["stop beyond sweep"], "stop beyond sweep" in you, beyond,
                           f"your stop {float(stop):.2f} vs the sweep's extreme ≈{ext:.2f} (scaled from {sym})"))
    else:
        steps.append(_step("stop beyond sweep", EXTRA["stop beyond sweep"], "stop beyond sweep" in you, None,
                           "no sweep found" if not sws else "no stop on the trade"))
    e0, tp1 = p.get("entry"), p.get("tp1")
    if e0 is not None and stop is not None and tp1 is not None and float(e0) != float(stop):
        rr = (float(tp1) - float(e0)) / (float(e0) - float(stop))
        steps.append(_step("TP1 2R", EXTRA["TP1 2R"], "TP1 2R" in you, rr >= 1.95, f"TP1 is {rr:.2f}R from your entry"))
    else:
        steps.append(_step("TP1 2R", EXTRA["TP1 2R"], "TP1 2R" in you, None, "entry, stop or TP1 missing"))

    skip = U.skipped(aux, i, s0, int(tod[i]))
    model = []
    for vid, v in (("as written (X3201)", U.VARIANTS["as_written"]), ("no premium/discount rule (X3203)", U.VARIANTS_X3203["both"]),
                   ("market entry (X3204)", U.VARIANTS_X3204["no_discount"])):
        day = pd.Timestamp(ctx.date[s0])
        ods = [o for o in U.orders(ctx, aux, v, start=day, end=day + pd.Timedelta(days=1)) if o["side"] == side and o["i"] <= i]
        model.append({"version": vid, "set_up": bool(ods), "at_uk": uk(ods[-1]["i"]) if ods else None})
    core = [s for s in steps if s["core"]]
    return {**base, "available": True, "price_at_entry": round(px, 4), "steps": steps, "skip_day": skip, "model": model,
            "core_code": sum(1 for s in core if s["code"]), "core_known": sum(1 for s in core if s["code"] is not None), "core_total": len(core),
            "disagree": [s["step"] for s in steps if s["agree"] is False]}
