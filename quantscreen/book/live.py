"""Strategy labels for every trade card, and today's strategy-book signals.

label(): "which strategy is this, and how often did it work?" for any card: book strategies (S1-S11) quote their walk-forward
record; the engine's 7 setups are numbered S12-S18 and quote their out-of-sample replay (config/edge.json). Every rate comes from a
results file, with trades and dates; nothing is estimated here."""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
BOOK = ROOT / "backtests" / "book" / "book.json"
SIGNALS = ROOT / "backtests" / "book" / "signals.json"
EDGE = ROOT / "config" / "edge.json"
ENGINE_IDS = {"opening_range_breakout": "S12", "trend_pullback": "S13", "level_break_retest": "S14", "sweep_reclaim": "S15",
              "vwap_reclaim": "S16", "squeeze_breakout": "S17", "range_reversion": "S18"}
EMAIL_IDS = {"v2": "S10", "v3": "S11"}
_CACHE: dict = {}
SAME_DAY_ONLY = False  # user's call, 22 Nov 2026 (later that day): same-day preferred, but a proven strategy may hold overnight


def _book() -> dict:
    m = BOOK.stat().st_mtime if BOOK.exists() else 0
    if _CACHE.get("book_m") != m:
        _CACHE.update(book_m=m, book=json.loads(BOOK.read_text()) if BOOK.exists() else {"cells": [], "strategies": []})
    return _CACHE["book"]


def group_for(sid: str, symbol: str = "") -> str | None:
    cells = [c for c in _book()["cells"] if c["strategy"] == sid]
    if not cells:
        return None
    if len(cells) == 1:
        return cells[0]["group"]
    s = symbol.upper()
    for c in cells:
        g = c["group"]
        if ("commod" in g and s.endswith("=F")) or ("indices" in g and s in ("SPY", "QQQ", "DIA", "IWM", "^GDAXI", "^FTSE", "US100", "US500", "US30", "US2000", "DE40", "UK100")):
            return g
    return next((c["group"] for c in cells if c["group"] == "stocks"), cells[0]["group"])


def label(sid: str, symbol: str = "", group: str | None = None) -> dict:
    """{'id', 'name', 'status', 'won_pct', 'trades', 'net_r', 'from', 'to', 'sample', 'text'} for strategy sid on symbol's group."""
    if sid in ENGINE_IDS.values():
        return engine_label(next(k for k, v in ENGINE_IDS.items() if v == sid))
    group = group or group_for(sid, symbol)
    c = next((c for c in _book()["cells"] if c["strategy"] == sid and c["group"] == group), None)
    spec = next((s for s in _book().get("strategies", []) if s["id"] == sid), {})
    name = (c or spec).get("name", sid)
    if not c or not (c.get("record") or {}).get("trades"):
        why = (c or {}).get("status", "not tested yet")
        return {"id": sid, "name": name, "group": group, "status": why, "won_pct": None, "trades": 0,
                "text": f"{sid} {name}: no out-of-sample record ({why}); historical accuracy untested"}
    r = c["record"]
    return {"id": sid, "name": name, "group": group, "status": c["status"], "won_pct": r["won_pct"], "trades": r["trades"], "net_r": r["net_r"],
            "from": r["from"], "to": r["to"], "sample": "out-of-sample walk-forward",
            "text": f"{sid} {name} ({group}): won {r['won_pct']:.0f}% of {r['trades']} out-of-sample trades, {r['from']} to {r['to']}, "
                    f"{r['net_r']:+.2f}R a trade after costs. Status: {c['status']}"}


def engine_label(setup: str) -> dict:
    base = setup.replace("_reentry", "")
    sid = ENGINE_IDS.get(base, "S?")
    e = (json.loads(EDGE.read_text()).get("setups", {}) if EDGE.exists() else {}).get(setup) or {}
    from ..engine.setups import NAMES
    name = NAMES.get(base, setup) + (" (re-entry)" if setup.endswith("_reentry") else "")
    if not e.get("oos_trades"):
        return {"id": sid, "name": name, "status": "untested", "won_pct": None, "trades": 0, "text": f"{sid} {name}: historical accuracy untested"}
    return {"id": sid, "name": name, "status": e.get("status"), "won_pct": round(e["oos_win_rate"] * 100, 1), "trades": e["oos_trades"],
            "net_r": e["oos_avg_r"], "from": e.get("oos_from"), "to": e.get("oos_to"), "sample": "out-of-sample engine replay",
            "text": f"{sid} {name}: won {e['oos_win_rate'] * 100:.0f}% of {e['oos_trades']} out-of-sample replay trades, {e.get('oos_from')} to "
                    f"{e.get('oos_to')}, {e['oos_avg_r']:+.2f}R a trade after costs. Status: {e.get('status')}"}


def email_label(rules: str, symbol: str) -> dict:
    sid = EMAIL_IDS.get(str(rules).lower().replace("rules ", ""), "S11")
    return label(sid, symbol, "futures_1h")


# ---------------------------------------------------------------- today's signals
def _bars(symbol: str, tf: str, gid: str, store=None, provider: str = "yahoo") -> pd.DataFrame:
    from .walkforward import load_bars
    if store is not None:
        df = load_bars(symbol, tf, gid, store=store, end=pd.Timestamp.now(tz="UTC") + pd.Timedelta(days=1), provider=provider)
        if len(df):
            return df
    from ..providers import YahooProvider
    df = YahooProvider(symbol).prices("2y" if tf == "1d" else "60d", tf)
    df.index = df.index.tz_convert("UTC")
    return df[df["High"] > df["Low"]]


def _closed(df: pd.DataFrame, tf: str) -> pd.DataFrame:
    from ..data.fresh import closed_daily, closed_intraday
    try:
        return closed_daily(df) if tf == "1d" else closed_intraday(df, tf)
    except Exception:
        return df


def card_for(spec: dict, cell: dict, symbol: str, df: pd.DataFrame, ctx, ins: dict) -> dict | None:
    """A card if the strategy's current variant fires on the last completed bar of df."""
    from ..bt.rules import atr, orders_for
    from .filters import masks
    from .walkforward import TARGETS, base_cfg
    pick = (cell.get("current_pick") or {}).get("variant")
    if not pick or len(df) < 260:
        return None
    v = next((x for x in _variants(spec, cell["group"]) if x["id"] == pick), None)
    cfg = base_cfg(spec)
    if cfg is None or v is None:
        return None
    nxt = df.iloc[[-1]].copy()
    nxt.index = nxt.index + (df.index[-1] - df.index[-2])
    ext = pd.concat([df, nxt])  # a placeholder next bar so a signal on the last completed bar is emitted (its fill is the next open)
    if cfg["entry"]["rule"] == "event":
        from ..bt.events import event_dates, orders_from_events
        from ..altdata.store import AltStore
        ev = event_dates(cfg, AltStore())
        orders = orders_from_events(ext, ev.loc[ev["symbol"] == symbol, "public_date"], cfg)
    else:
        orders = orders_for(ext, cfg)
    last = len(df) - 1
    orders = [o for o in orders if o["i"] == last]
    if not orders:
        return None
    from .filters import NAMES as FN
    mk = masks(df, np.array([last]), [f for f in v["filters"] if f in FN], ctx, cfg["timeframe"] != "1d", symbol, ins)
    for f in v["filters"]:
        if f not in FN:
            mk[f] = [bool((orders[0].get("flags") or {}).get(f))]
    if not all(mk[f][0] for f in v["filters"]):
        return None
    from .walkforward import base_targets, day_trade
    a = atr(df)[last]
    for od in orders:
        od["atr"] = None if np.isnan(a) else float(a)
    orders = day_trade(spec, orders)
    if not orders:
        return None
    o = orders[0]
    px = float(df["Close"].iloc[-1])
    side = o.get("side", 1)
    stop = float(o["stop"]) if o.get("stop") is not None else px - side * float(o["stop_dist"])
    if o.get("max_dist") and abs(px - stop) > o["max_dist"]:
        stop = px - side * o["max_dist"]
    risk = abs(px - stop)
    if risk <= 0:
        return None
    tg = base_targets(spec, cfg) if v["exit"] == "base" else TARGETS[v["exit"]]
    t1, t2 = (px + side * tg[0]["r"] * risk, px + side * tg[-1]["r"] * risk) if tg else (None, None)
    from ..data.costs import round_trip
    cost = round_trip("STOCK" if cell["group"] == "stocks" else symbol, px)
    rr = (abs(t2 - px) - cost) / (risk + cost) if t2 is not None else None
    lab = label(spec["id"], symbol, cell["group"])
    same_day = bool(spec.get("same_day") or cfg["exit"].get("session_close"))
    proven = cell["status"] == "proven" and (same_day or not SAME_DAY_ONLY)
    from ..altdata.calendar import event_risk
    try:
        er = event_risk(symbol, pd.Timestamp.now(tz="UTC"), pd.Timestamp.now(tz="UTC") + pd.Timedelta(days=cfg["exit"].get("max_bars", 1) * 1.5))
    except Exception:
        er = None
    return {"setup_id": spec["id"], "strategy": spec["name"], "variant": pick, "market": symbol, "group": cell["group"], "timeframe": cfg["timeframe"],
            "action": ("LONG" if side > 0 else "SHORT") if proven else "WATCH", "side": "long" if side > 0 else "short",
            "entry_trigger": "market order at the next bar's open after the signal bar" + (" (event made public)" if cfg["entry"]["rule"] == "event" else ""),
            "entry": round(px, 4), "stop": round(stop, 4), "t1": None if t1 is None else round(t1, 4), "t2": None if t2 is None else round(t2, 4), "risk": round(risk, 4),
            "atr": None if np.isnan(a) else round(float(a), 4), "rr_cost_adjusted": round(rr, 2),
            "instrument": instrument(cell["group"], same_day),
            "holding": "same day: sold before the US close" if same_day else f"holds overnight (up to {cfg['exit'].get('max_bars', '?')} bars; as a CFD the nightly fee applies, the stock records assume real shares)",
            "invalidation": (f"price trades through the stop ({stop:.2f}); whatever is left is sold at the US close" if same_day else
                             f"price trades through the stop ({stop:.2f}) before or after the fill; time exit after {cfg['exit'].get('max_bars', 'the session')} bars"),
            "signal_bar": str(df.index[-1]), "event_risk": er, "record": lab,
            "why": ("proven: trade call allowed" if proven else
                    "proven, but it holds overnight and you trade same-day only: watch only" if cell["status"] == "proven" else
                    f"not proven ({'; '.join(cell.get('why_not') or [cell['status']])}): watch only")}


def instrument(group: str, same_day: bool) -> str:
    """How to trade it (user's call, 22 Nov 2026): CFDs for indices and commodities held a day or less; stocks held overnight as real
    shares in Trading 212 Invest (no nightly CFD fee)."""
    stock = group.startswith("stocks") or group.startswith("nasdaq")
    if stock and not same_day:
        return "Trading 212 Invest: buy the shares (not a CFD: the nightly CFD fee turns these multi-day results negative)"
    if stock:
        return "stock CFD (same day): no tested strategy beats the 0.27% stock CFD spread"
    return "Trading 212 CFD (index / commodity), closed the same day" if same_day else "Trading 212 CFD; holds overnight, so the nightly fee applies"


def _variants(spec, gid):
    from .walkforward import load_book, variants
    s = next(x for x in load_book() if x["id"] == spec["id"])
    return variants(s["groups"][gid], s["exits"])


def signals(save: bool = False, only_proven: bool = False, max_markets: int | None = None, store=None) -> dict:
    """Run every strategy's current variant on the last completed bar of each of its markets."""
    from ..altdata.store import AltStore
    from .filters import Context, insider_days
    from .walkforward import load_book, markets
    if store is None:
        try:
            from ..data.store import BarStore
            store = BarStore()
        except Exception:
            store = None
    b = _book()
    spy, vix = _bars("SPY", "1d", "indices", store), _bars("^VIX", "1d", "indices", store)
    ctx = Context(spy, vix)
    try:
        ins = insider_days(AltStore().load("insider"))
    except Exception:
        ins = {}
    specs = {s["id"]: s for s in load_book()}
    cards, errors = [], 0
    for cell in b["cells"]:
        spec = specs.get(cell["strategy"])
        if spec is None or spec["id"] in ("S10", "S11") or (only_proven and cell["status"] != "proven"):
            continue
        if not (cell.get("current_pick") or {}).get("variant"):
            continue  # sitting out today: no variant to run, so no bars to load
        g = spec["groups"][cell["group"]]
        tf = spec["base"]["timeframe"]
        for s in markets(g)[:max_markets]:
            try:
                df = _closed(_bars(s, tf, cell["group"], store, g.get("provider", "yahoo")), tf)
                c = card_for(spec, cell, s, df, ctx, ins)
                if c:
                    cards.append(c)
            except Exception:
                errors += 1
    cards.sort(key=lambda c: (c["action"] == "WATCH", -(c["record"].get("net_r") or -9)))
    out = {"built": str(pd.Timestamp.now(tz="UTC"))[:16], "cards": cards, "errors": errors, "book_built": b.get("built")}
    try:  # the monthly ETF trend rule for Invest (TRIAL): every ETF's state at the last completed month-end
        from .etf_trend import build as etf_build
        out["etf_trend"] = etf_build(store) if store is not None else None
    except Exception as e:
        out["etf_trend"] = {"error": f"{type(e).__name__}: {str(e)[:80]}"}
    try:  # X2501 breakout long hold on the same ETFs (TRIAL, 7 Dec 2026): today's breakouts, holds and recent exits
        from .breakout_hold import build as bh_build
        out["breakout_hold"] = bh_build(store, log=lambda *a: None) if store is not None else None
    except Exception as e:
        out["breakout_hold"] = {"error": f"{type(e).__name__}: {str(e)[:80]}"}
    out["forward"] = _forward(store)
    out["scoreboard"] = _scoreboard(store, out["forward"])
    out["wide"] = _wide(store)  # every menu variant (validation/forward_wide.json, from 2026-11-30)
    if save:
        SIGNALS.write_text(json.dumps(out, indent=1, default=str))
    return out


def _forward(store) -> dict | None:
    """The forward test of the positive strategies (validation/forward_book.json) and its daily paper-trade log: rebuilt every night
    by the signals job; the saved one is carried over only when there is no bar store."""
    try:
        old = json.loads(SIGNALS.read_text()).get("forward") if SIGNALS.exists() else None
    except Exception:
        old = None
    now = pd.Timestamp.now(tz="UTC")
    if store is None:  # every night since 22 Nov 2026 (the user's daily paper-trade log); was weekly
        return old
    try:
        from .forward import run
        return run(now=now)
    except Exception as e:
        import traceback
        where = " < ".join(f"{Path(f.filename).name}:{f.lineno}" for f in traceback.extract_tb(e.__traceback__)[-3:][::-1])
        return {"error": f"{type(e).__name__}: {str(e)[:80]} at {where}", "built": str(now)[:16]}


def _wide(store) -> dict | None:
    """The wide forward test (every menu variant, validation/forward_wide.json), compact summary only."""
    try:
        old = json.loads(SIGNALS.read_text()).get("wide") if SIGNALS.exists() else None
    except Exception:
        old = None
    if store is None:
        return old
    now = pd.Timestamp.now(tz="UTC")
    try:
        from .wideboard import run as wide_run
        return wide_run(now=now)
    except Exception as e:
        import traceback
        where = " < ".join(f"{Path(f.filename).name}:{f.lineno}" for f in traceback.extract_tb(e.__traceback__)[-3:][::-1])
        return {"error": f"{type(e).__name__}: {str(e)[:80]} at {where}", "built": str(now)[:16]}


def _scoreboard(store, fwd_book: dict | None) -> dict | None:
    """Every book strategy virtually traded from 23 Nov 2026 (validation/forward_all.json) and kept or dropped by its fixed rules."""
    try:
        old = json.loads(SIGNALS.read_text()).get("scoreboard") if SIGNALS.exists() else None
    except Exception:
        old = None
    if store is None:
        return old
    now = pd.Timestamp.now(tz="UTC")
    try:
        from .forward import ALL, run
        from .scoreboard import build
        res = run(now=now, prereg=ALL, paper_log=False, trade_rows=True)
        vt = [{**t, "strategy": c["strategy"], "group": c["group"], "name": c.get("name"), "timeframe": c.get("timeframe")}
              for c in res["cells"] for t in c.pop("trades", [])]
        sb = build(res, fwd_book)
        try:  # X1701 (round 17, user's call 1 Dec 2026: "track it"), virtual from 2 Dec: its own pre-registration
            from .forward import X1701
            rx = run(now=now, prereg=X1701, paper_log=False, trade_rows=True)
            vt += [{**t, "strategy": c["strategy"], "group": c["group"], "name": c.get("name"), "timeframe": c.get("timeframe")}
                   for c in rx["cells"] for t in c.pop("trades", [])]
        except Exception as e:
            rx = {"error": f"{type(e).__name__}: {str(e)[:80]}"}
        lab = {}
        for f in sorted((ROOT / "validation").glob("forward_lab_*.json")):  # strategy-lab forward files (4 Dec 2026): each its own start
            try:
                rl = run(now=now, prereg=f, paper_log=False, trade_rows=True)
                vt += [{**t, "strategy": c["strategy"], "group": c["group"], "name": c.get("name"), "timeframe": c.get("timeframe")}
                       for c in rl["cells"] for t in c.pop("trades", [])]
            except Exception as e:
                rl = {"error": f"{type(e).__name__}: {str(e)[:80]}"}
            lab[f.stem] = rl
        sb["virtual_trades"] = vt  # copied into the journal by the hourly job (live_scan.import_forward)
        sb["x1701"] = rx
        sb["lab"] = lab
        return sb
    except Exception as e:
        import traceback
        where = " < ".join(f"{Path(f.filename).name}:{f.lineno}" for f in traceback.extract_tb(e.__traceback__)[-3:][::-1])
        return {"error": f"{type(e).__name__}: {str(e)[:80]} at {where}", "built": str(now)[:16]}


def cached_signals(max_age_s: int = 6 * 3600) -> dict:
    """The saved signals (the nightly job writes them); refreshed here only for proven hourly strategies."""
    out = json.loads(SIGNALS.read_text()) if SIGNALS.exists() else {"cards": [], "built": None}
    out["stale"] = out.get("built") is None or (time.time() - pd.Timestamp(out["built"], tz="UTC").timestamp()) > 36 * 3600
    return out


def tag(card: dict) -> dict:
    """Add card['strategy'] (number, name, historical win rate with trades and dates) to an engine Decision Card."""
    try:
        sid = card.get("setup_id")
        card["strategy"] = engine_label(sid) if sid in ENGINE_IDS or str(sid).replace("_reentry", "") in ENGINE_IDS else None
    except Exception:
        card["strategy"] = None
    return card
