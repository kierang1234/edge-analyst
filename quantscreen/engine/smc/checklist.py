"""Checklist mode and trade cards in the rulebook's own words (docs/strategy-rulebook.md), on live completed candles.

check(market, strategy) walks the strategy's rules in order on today's NY session: bias -> session levels -> sweep -> BOS / IFVG -> zone ->
discount/premium -> SMT -> time window -> news -> R:R >= 2. Every rule is ✓ / ✗ / ? (data missing). "No trade" if any REQUIRED rule fails.
Data: Yahoo futures 5m (all sessions, so Asia and London exist), about 10 minutes delayed: labelled. Decision support only: it never
places an order.
"""
from __future__ import annotations

import time

import numpy as np
import pandas as pd

from . import blocks as S

FUT = {"US100": "NQ=F", "US500": "ES=F", "GOLD": "GC=F", "OIL": "CL=F"}
PARTNER = {"US100": "US500", "US500": "US100"}
SUPPORTED = ("U1", "U2", "U3", "U4", "U17", "U19")
REQUIRED = {"U1": ("bias", "sweep", "bos", "rr"), "U2": ("bias", "sweep", "bos", "zone", "rr"), "U3": ("bias", "sweep", "bos", "zone", "rr"),
            "U4": ("bias", "sweep", "bos", "zone", "discount", "rr"), "U17": ("range", "breakout", "rr"),
            "U19": ("levels", "sweep", "bos", "zone", "rr")}
_CACHE: dict = {}


def _fetch(sym: str, interval: str, period: str) -> pd.DataFrame:
    key = (sym, interval, period)
    hit = _CACHE.get(key)
    if hit and time.time() - hit[0] < 120:
        return hit[1]
    import yfinance as yf
    df = yf.Ticker(sym).history(period=period, interval=interval, prepost=True, auto_adjust=False)
    if df.empty:
        return df
    df.index = df.index.tz_convert("UTC")
    mins = {"5m": 5, "1h": 60, "1d": 1440}[interval]
    if interval != "1d":
        df = df[df.index + pd.Timedelta(minutes=mins) <= pd.Timestamp.now(tz="UTC")]  # completed candles only
    else:
        df = df.iloc[:-1]
    df = df[["Open", "High", "Low", "Close", "Volume"]]
    _CACHE[key] = (time.time(), df)
    return df


def _today(df: pd.DataFrame) -> tuple:
    td = S.trading_day(df.index)
    last = td[-1]
    return df[td == last], pd.Timestamp(last)


def _et(ts) -> str:
    return pd.Timestamp(ts).tz_convert("America/New_York").strftime("%H:%M ET")


def _dub(ts) -> str:
    return pd.Timestamp(ts).tz_convert("Europe/Dublin").strftime("%H:%M Dublin")


def _px(x) -> str:
    return f"{x:,.2f}"


def check(market: str, strategy: str, frames: dict | None = None, now: pd.Timestamp | None = None) -> dict:
    market, strategy = market.upper(), strategy.upper()
    if market not in FUT:
        raise ValueError(f"checklist markets: {', '.join(FUT)}")
    if strategy not in SUPPORTED:
        return {"market": market, "strategy": strategy, "supported": False,
                "note": f"Checklist mode automates {', '.join(SUPPORTED)} so far; {strategy}'s rules are listed in docs/strategy-rulebook.md."}
    fr = frames or {"5m": _fetch(FUT[market], "5m", "5d"), "1d": _fetch(FUT[market], "1d", "1y")}
    if market in PARTNER and "partner" not in fr:
        fr["partner"] = _fetch(FUT[PARTNER[market]], "5m", "5d")
    df = fr["5m"]
    if df is None or len(df) < 100:
        return {"market": market, "strategy": strategy, "supported": True, "verdict": "No trade", "steps": [],
                "note": "No live data from Yahoo right now: no trade."}
    o, h, l, c = (df[k].to_numpy(float) for k in ("Open", "High", "Low", "Close"))
    a = S.atr(h, l, c)
    ny = df.index.tz_convert("America/New_York")
    tod = ny.hour * 60 + ny.minute
    td = S.trading_day(df.index)
    today = td[-1]
    in_day = td == today
    sess = S.session_of(df.index)
    steps, plan, story = [], {}, []

    def add(key, rule, ok, detail):
        steps.append({"key": key, "rule": rule, "ok": ok, "detail": detail, "required": key in REQUIRED[strategy]})

    # bias (daily line chart of closes)
    d1 = fr.get("1d")
    bias = 0
    if d1 is not None and len(d1) > 10:
        bias = int(S.daily_bias(d1["Close"]).iloc[-1])
    add("bias", "Daily bias (line chart of closes)", None if d1 is None else bias != 0,
        {1: "bullish: prefer longs", -1: "bearish: prefer shorts", 0: "neutral: smaller size or no trade"}[bias])

    # session levels (today's Asia / London; previous day high/low)
    lv = {}
    for name in ("asia", "london"):
        m = in_day & (sess == name)
        if m.any():
            lv[f"{name}_high"], lv[f"{name}_low"] = float(h[m].max()), float(l[m].min())
    prev = np.flatnonzero(td < today)
    if len(prev):
        pd_mask = (td == td[prev[-1]]) & np.isin(sess, ["ny_am", "ny_pm"])
        if pd_mask.any():
            lv["PDH"], lv["PDL"] = float(h[pd_mask].max()), float(l[pd_mask].min())
    add("levels", "Session levels marked (Asia 20:00-00:00 ET, London 02:00-05:00 ET, PDH/PDL)", bool(lv),
        ", ".join(f"{k.replace('_', ' ')} {_px(v)}" for k, v in lv.items()) or "not available yet")
    now_tod = tod[-1]
    if strategy == "U17":
        return _u17(market, df, a, tod, in_day, steps, add, bias, fr)
    # sweep of a session level in the NY session
    ny_idx = np.flatnonzero(in_day & (tod >= 570) & (tod <= 900))
    sw = None
    if len(ny_idx):
        cands = []
        for k, v in lv.items():
            if strategy == "U19" and not k.startswith(("asia", "london")):
                continue
            side = 1 if k.endswith("low") or k == "PDL" else -1
            s = S.sweep_after(v, side, h, l, c, a, ny_idx[0], ny_idx[-1])
            if s:
                s["name"] = k
                cands.append(s)
        if cands:
            sw = sorted(cands, key=lambda x: x["close_back"])[-1]
    if sw:
        side = sw["side"]
        story.append(f"{sw['name'].replace('_', ' ').title()} swept at {_px(sw['level'])} ({_et(df.index[sw['pierce']])}, {_dub(df.index[sw['pierce']])})")
    add("sweep", "Liquidity sweep: beyond a level by 0.05 ATR+, then a close back inside within 3 candles", bool(sw),
        story[-1] if sw else "no session level swept in today's NY session yet")
    if not sw:
        return _out(market, strategy, steps, plan, story, df, lv)
    if strategy in ("U1", "U2", "U3", "U4") and bias and bias != side:
        steps[0]["ok"] = False
        steps[0]["detail"] += f" (the sweep points {'long' if side > 0 else 'short'}: against the bias)"
    # BOS / IFVG in the reversal direction within 12 candles
    ev = [e for e in S.bos_events(o, h, l, c, a) if e.side == side and sw["close_back"] <= e.i <= sw["pierce"] + 12]
    fv = S.fvgs(h, l, c, a)
    iv = [z for z in S.ifvgs(fv, c) if z.side == side and sw["close_back"] <= z.born <= sw["pierce"] + 12]
    e = ev[0] if ev else None
    trig = e.i if e else (iv[0].born if (iv and strategy == "U19") else None)
    if e:
        story.append(f"5m BOS {'up' if side > 0 else 'down'} at {_px(e.level)} ({_et(df.index[e.i])})")
    elif trig is not None:
        story.append(f"5m IFVG {_px(iv[0].bot)}-{_px(iv[0].top)} ({_et(df.index[trig])})")
    add("bos", "Break of structure (a CLOSE beyond the last swing)" + (" or IFVG" if strategy == "U19" else "") + " within 12 candles",
        trig is not None, story[-1] if trig is not None else "no BOS in the reversal direction within 12 candles of the sweep")
    if trig is None:
        return _out(market, strategy, steps, plan, story, df, lv)
    st = e.leg_start if e else sw["pierce"]
    lo, hi = float(l[st:trig + 1].min()), float(h[st:trig + 1].max())
    eq = (lo + hi) / 2
    z = None
    for zz in fv:
        if zz.side == side and st <= zz.born <= trig and zz.alive(len(c) - 1):
            z = zz
    ob = S.order_block(o, h, l, c, e) if e else None
    if strategy == "U2":
        z = ob if ob and ob.alive(len(c) - 1) else None
    if strategy == "U1":
        entry = float(c[trig])
        zone_txt = "entry at the BOS close"
    elif z is not None:
        entry = z.top if side > 0 else z.bot
        zone_txt = f"5m {z.kind} {_px(z.bot)}-{_px(z.top)}"
    else:
        entry = eq if strategy == "U19" else None
        zone_txt = f"EQ {_px(eq)}" if entry else "no live zone"
    if strategy != "U1":
        add("zone", "Zone to enter (OB / FVG / EQ of the move)", entry is not None, zone_txt)
        if entry is None:
            return _out(market, strategy, steps, plan, story, df, lv)
        back = (l[trig + 1:] <= entry).any() if side > 0 else (h[trig + 1:] >= entry).any()
        story.append(f"price {'back in' if back else 'not yet back in'} the {zone_txt}")
    disc = S.in_discount(entry, lo, hi, side)
    story[-1] += f" ({'discount, below' if side > 0 else 'premium, above'} EQ {_px(eq)})" if disc else f" (NOT in {'discount' if side > 0 else 'premium'}: EQ {_px(eq)})"
    add("discount", "Entry in discount (longs) / premium (shorts) of the dealing range", disc, f"entry {_px(entry)} vs EQ {_px(eq)}")
    # SMT
    pdf = fr.get("partner")
    smt = None
    if pdf is not None and len(pdf) > 50:
        ps = S.confirmed_swings(pdf["High"].to_numpy(float), pdf["Low"].to_numpy(float))
        ms = S.confirmed_swings(h, l)
        j = int(np.searchsorted(pdf.index.values, df.index.values[trig], side="right") - 1)
        k = ("sl", "sl_prev") if side > 0 else ("sh", "sh_prev")
        if j >= 0:
            smt = S.smt(ms[k[1]][trig], ms[k[0]][trig], ps[k[1]][j], ps[k[0]][j], side)
            if smt:
                story.append(f"SMT: {PARTNER[market]} made a {'higher low' if side > 0 else 'lower high'}")
    add("smt", f"SMT with {PARTNER.get(market, '–')}", smt, "confirmed" if smt else ("not present" if smt is not None else "no partner market"))
    # time window and news
    win = any(lo_ <= now_tod <= hi_ for lo_, hi_ in ((590, 610), (830, 850)))
    add("window", "Inside an entry window (09:50-10:10 or 13:50-14:10 ET)", win, f"now {_et(df.index[-1] + pd.Timedelta(minutes=5))}")
    news_ok, news_txt = _news(market)
    add("news", "No high-impact news within 15 minutes", news_ok, news_txt)
    # plan and R:R
    stop = sw["extreme"] - side * 0.1 * a[trig]
    risk = side * (entry - stop)
    if strategy == "U19":
        tg = sorted([v for k, v in lv.items() if k.startswith(("asia", "london")) and k.endswith("high" if side > 0 else "low") and side * (v - entry) > 0],
                    key=lambda p: side * p)
    else:
        tg = sorted([v for v in lv.values() if side * (v - entry) > 0], key=lambda p: side * (p - entry))
    t1, t2 = (tg + [None, None])[:2]
    t2 = t2 if t2 is not None else t1
    rr = side * ((t2 or entry) - entry) / risk if risk > 0 and t2 is not None else None
    add("rr", "Reward at least 2R before costs (to T2)", None if rr is None else rr >= 2, "no opposite liquidity beyond the entry" if rr is None else f"{rr:.1f}R")
    plan = {"side": "long" if side > 0 else "short", "entry": round(entry, 2), "stop": round(stop, 2), "t1": None if t1 is None else round(t1, 2),
            "t2": None if t2 is None else round(t2, 2), "risk_points": round(risk, 2), "rr_t2": None if rr is None else round(rr, 2)}
    story.append(f"entry {_px(entry)}, stop {_px(stop)}" + (f", T1 {_px(t1)}" if t1 else "") + (f", T2 {_px(t2)}" if t2 and t2 != t1 else ""))
    return _out(market, strategy, steps, plan, story, df, lv)


def _u17(market, df, a, tod, in_day, steps, add, bias, fr):
    o, h, l, c = (df[k].to_numpy(float) for k in ("Open", "High", "Low", "Close"))
    first = np.flatnonzero(in_day & (tod >= 570) & (tod < 585))
    story, plan = [], {}
    if len(first) < 3:
        add("range", "Opening range: the 09:30-09:45 ET 15m candle", False, "the first 15 minutes haven't finished yet")
        return _out(market, "U17", steps, plan, story, df, {})
    hi, lo = float(h[first].max()), float(l[first].min())
    story.append(f"opening range {_px(lo)}-{_px(hi)}")
    add("range", "Opening range: the 09:30-09:45 ET 15m candle", True, story[-1])
    after = np.flatnonzero(in_day & (tod >= 585))
    k = next((k for k in after if c[k] > hi or c[k] < lo), None)
    if k is None:
        add("breakout", "A 5m candle closes outside the range", False, "no 5m close outside the range yet")
        return _out(market, "U17", steps, plan, story, df, {})
    side = 1 if c[k] > hi else -1
    story.append(f"5m close {'above' if side > 0 else 'below'} at {_px(c[k])} ({_et(df.index[k])})")
    add("breakout", "A 5m candle closes outside the range", True, story[-1])
    entry, stop = float(c[k]), (lo if side > 0 else hi)
    risk = side * (entry - stop)
    plan = {"side": "long" if side > 0 else "short", "entry": round(entry, 2), "stop": round(stop, 2), "t1": round(entry + side * 2 * risk, 2),
            "t2": round(entry + side * 2 * risk, 2), "risk_points": round(risk, 2), "rr_t2": 2.0}
    add("rr", "Target 2R (time stop 15:45 ET)", risk > 0, f"risk {_px(risk)} points")
    news_ok, news_txt = _news(market)
    add("news", "No high-impact news within 15 minutes", news_ok, news_txt)
    story.append(f"entry {_px(entry)}, stop {_px(stop)}, target {_px(plan['t1'])} (2R)")
    return _out(market, "U17", steps, plan, story, df, {"OR high": hi, "OR low": lo})


def _news(market: str) -> tuple:
    try:
        from ...altdata.calendar import event_window
        now = pd.Timestamp.now(tz="UTC")
        w = event_window(market, now - pd.Timedelta(minutes=15), now + pd.Timedelta(minutes=15))
        if w["events"]:
            return False, "; ".join(f"{r['event']} {r['when_et']}" for r in w["events"][:2])
        return True, "nothing high-impact within 15 minutes" + (" (calendar snapshot stale)" if w.get("stale") else "")
    except Exception as e:  # noqa: BLE001
        return None, f"calendar unavailable ({type(e).__name__})"


def _out(market, strategy, steps, plan, story, df, levels) -> dict:
    req_fail = [s for s in steps if s["required"] and s["ok"] is False]
    req_missing = [s for s in steps if s["required"] and s["ok"] is None]
    verdict = "No trade" if req_fail or req_missing or not plan else "All required rules met (paper / your call)"
    now = pd.Timestamp.now(tz="UTC")
    ages = (now - (df.index[-1] + pd.Timedelta(minutes=5))).total_seconds() / 60 if len(df) else None
    ny = now.tz_convert("America/New_York")
    live = ny.weekday() < 5 and 570 <= ny.hour * 60 + ny.minute <= 930 and ages is not None and ages <= 20
    replay = None
    if not live:
        replay = (f"Replay of the session ending {df.index[-1].tz_convert('America/New_York'):%a %d %b %H:%M ET}: the NY session isn't open "
                  f"for new entries now (09:30-15:30 ET) or the data is {ages:.0f} min old.") if len(df) else "No data."
        verdict = "No trade (" + ("market closed" if ages is None or ages > 20 or ny.weekday() >= 5 else "outside the entry hours") + ")"
    return {"market": market, "strategy": strategy, "supported": True, "verdict": verdict, "steps": steps, "plan": plan,
            "story": f"{strategy}: " + " → ".join(story) if story else "", "levels": levels,
            "failed": [s["rule"] for s in req_fail], "data": {"source": f"Yahoo {FUT[market]} 5m, completed candles", "delayed": True,
                                                            "last_bar_et": _et(df.index[-1]) if len(df) else None,
                                                            "age_min": None if ages is None else round(ages, 1)},
            "replay": replay, "note": "Decision support only. Rules from docs/strategy-rulebook.md; measured results on the My strategies page."}
