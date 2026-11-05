"""Log plans from the scan, the dashboards and by hand. The same open plan isn't logged twice."""
from __future__ import annotations

import time

from ..data.costs import cost_row, round_trip
from .db import Journal

DEDUPE_S = 24 * 3600  # one open plan per source / setup / market / horizon / side: the plan as first issued
# Holding windows in settle bars (15m bars intraday, daily bars otherwise), per scan horizon
TRADE_SETTLE = {"15m": ("15m", 2), "1h": ("15m", 5), "hours": ("15m", 16), "day": ("15m", 48), "week": ("1d", 5)}
INVEST_SETTLE = {"day": ("15m", 28), "week": ("1d", 5), "st": ("1d", 40), "mt": ("1d", 130), "lt": ("1d", 260)}
DASH_SETTLE = ("15m", 16)       # trade dashboard plans: the session's next 4 hours
INVEST_LEVELS_SETTLE = ("1d", 40)  # invest dashboard levels: 8 weeks


def _planned_r(direction, entry, stop, tp1, cost):
    risk = abs(entry - stop)
    if not risk:
        return None
    return round(abs(tp1 - entry) / risk - cost / risk, 3)


def log_plan(j: Journal, *, source: str, setup_id: str, market: str, direction: str, entry_type: str,
             entry: float, stop: float, tp1: float, tp2: float | None = None, settle_tf: str = "15m",
             max_hold_bars: int = 16, trigger_window_bars: int | None = None, price_feed: str | None = None,
             price_shift: float = 0.0, timeframe: str | None = None, horizon: str | None = None,
             verdict: str | None = None, snapshot=None, taken: int = 0, off_system: int = 0,
             notes: str | None = None, created_utc: int | None = None, price: float | None = None) -> int | None:
    """Returns the new plan id, or None if the same plan is already open (or the levels make no sense)."""
    direction = direction.lower()
    sgn = 1 if direction == "long" else -1
    if not entry or not stop or not tp1 or (entry - stop) * sgn <= 0 or (tp1 - entry) * sgn <= 0:
        return None
    now = int(time.time())
    if source != "manual":  # the scan re-ranks every few minutes: keep the first version until it settles
        with j.conn() as c:
            dup = c.execute("SELECT id FROM plans WHERE status='open' AND source=? AND setup_id=? AND market=? "
                            "AND COALESCE(horizon,'')=? AND direction=? AND created_utc>?",
                            (source, setup_id, market.upper(), horizon or "", direction, now - DEDUPE_S)).fetchone()
        if dup:
            return None
    cost = round_trip(market, price or entry)
    return j.insert_plan(
        created_utc=created_utc or now, source=source, setup_id=setup_id, market=market.upper(),
        price_feed=price_feed or market.upper(), price_shift=price_shift or 0.0, timeframe=timeframe, horizon=horizon,
        settle_tf=settle_tf, direction=direction, entry_type=entry_type, entry=entry, stop=stop, tp1=tp1, tp2=tp2,
        cost_points=cost, cost_confirmed=int(bool(cost_row(market)["confirmed"])),
        planned_r=_planned_r(direction, entry, stop, tp1, cost), trigger_window_bars=trigger_window_bars or max_hold_bars,
        max_hold_bars=max_hold_bars, verdict=verdict, snapshot=snapshot, taken=taken, off_system=off_system, notes=notes)


def _snap(card: dict) -> dict:
    return {k: v for k, v in card.items() if k not in ("series",)}


def log_scan_cards(j: Journal, cards: list, mode: str, horizon: str) -> int:
    n = 0
    for c in cards:
        p = c.get("plan") or {}
        if mode == "trade":
            settle_tf, hold = TRADE_SETTLE[horizon]
            st = p.get("status")
            etype = "market" if st == "now" else "stop" if p.get("trigger") is not None else "market"
            setup = f"scan.{horizon}.{(p.get('rule') or 'plan').split(':')[0]}"
        else:
            settle_tf, hold = INVEST_SETTLE[horizon]
            etype = "limit" if p.get("stretched") else "market"
            setup = f"scan.invest.{horizon}"
        feed = c.get("feed") or {}
        pid = log_plan(j, source="scan", setup_id=setup, market=c["symbol"], direction=p.get("side", "long"),
                       entry_type=etype, entry=p.get("entry"), stop=p.get("stop"), tp1=p.get("tp1"), tp2=p.get("tp2"),
                       settle_tf=settle_tf, max_hold_bars=hold, price_feed=feed.get("src"), price_shift=feed.get("shift", 0),
                       timeframe=c.get("tf"), horizon=horizon, verdict=c.get("verdict"), snapshot=_snap(c), price=c.get("price"))
        n += pid is not None
    return n


def log_trade_pack(j: Journal, pack: dict) -> int | None:
    p = pack.get("plan") or {}
    if not p.get("entry"):
        return None
    side, price = p["side"], pack["price"]
    if p.get("style") == "breakout":
        etype = "stop"
    else:
        etype = "market" if abs(price - p["entry"]) < 1e-9 else "limit"  # entry at the price, or wait for the zone
    snap = {k: v for k, v in pack.items() if k not in ("series", "levels")}
    return log_plan(j, source="dashboard", setup_id=f"dash.{p.get('style', 'plan')}", market=pack["symbol"],
                    direction=side, entry_type=etype, entry=p["entry"], stop=p["stop"], tp1=p["tp1"], tp2=p.get("tp2"),
                    settle_tf=DASH_SETTLE[0], max_hold_bars=DASH_SETTLE[1], price_feed=pack.get("price_source"),
                    price_shift=(pack.get("basis") or 0) + (pack.get("broker_offset") or 0), timeframe="15m",
                    horizon="intraday", verdict=pack.get("direction"), snapshot=snap, price=price)


def log_invest_levels(j: Journal, pack: dict) -> int | None:
    lv = pack.get("levels") or {}
    if not lv.get("entry") or not lv.get("stop") or not lv.get("t1"):
        return None
    snap = {"quote": pack.get("quote"), "bias": (pack.get("bias") or {}).get("overall"), "odds": pack.get("odds")}
    return log_plan(j, source="invest", setup_id="invest.levels", market=pack["ticker"], direction="long",
                    entry_type="market", entry=lv["entry"], stop=lv["stop"], tp1=lv["t1"], tp2=lv.get("t2"),
                    settle_tf=INVEST_LEVELS_SETTLE[0], max_hold_bars=INVEST_LEVELS_SETTLE[1], price_feed=pack["ticker"],
                    timeframe="1D", horizon="invest", verdict=None, snapshot=snap, price=lv["entry"])
