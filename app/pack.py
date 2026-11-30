"""Builds the per-ticker data pack the website renders and Claude reasons over."""
from __future__ import annotations

import math
import re
import time
from datetime import date, datetime

import numpy as np
import pandas as pd

from quantscreen.bias import _resample, multi_timeframe
from quantscreen.bigmoney import big_money
from quantscreen.daytrade import trade_pack
from quantscreen.flow import phase3
from quantscreen.providers import YahooProvider
from quantscreen.quality import phase1
from quantscreen.screener import trade_levels

TICKER_RE = re.compile(r"^[A-Z0-9][A-Z0-9.\-=^]{0,11}$")
_PACKS: dict = {}  # ticker -> (built_at, pack)


def _trim(cache: dict, keep: int = 60) -> None:
    """Drop the oldest entries so memory stays bounded on small hosts."""
    if len(cache) > keep:
        for k in sorted(cache, key=lambda k: cache[k][0])[: len(cache) - keep]:
            cache.pop(k, None)


def clean_ticker(t: str) -> str:
    t = (t or "").strip().upper().lstrip("$")
    if not TICKER_RE.match(t):
        raise ValueError(f"'{t}' doesn't look like a ticker symbol")
    return t


def jsonable(x):
    """Recursively convert numpy/pandas values to JSON-safe Python types."""
    if isinstance(x, dict):
        return {str(k): jsonable(v) for k, v in x.items() if not str(k).startswith("_")}
    if isinstance(x, (list, tuple)):
        return [jsonable(v) for v in x]
    if isinstance(x, (np.bool_, bool)):
        return bool(x)
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (float, np.floating)):
        return None if math.isnan(x) or math.isinf(x) else round(float(x), 4)
    if isinstance(x, (pd.Timestamp, datetime, date)):
        return str(x)[:19]
    return x


def _series(df: pd.DataFrame, n: int) -> list:
    df = df.dropna(subset=["Close"]).iloc[-n:]
    c = df["Close"]
    e8, e21, e50 = (c.ewm(span=s, adjust=False).mean() for s in (8, 21, 50))
    idx = df.index.tz_localize(None) if getattr(df.index, "tz", None) is not None else df.index
    return [{"t": int(pd.Timestamp(t).timestamp()), "o": round(float(r.Open), 4), "h": round(float(r.High), 4),
             "l": round(float(r.Low), 4), "c": round(float(r.Close), 4), "v": int(r.Volume),
             "e8": round(float(a), 4), "e21": round(float(b), 4), "e50": round(float(d), 4)}
            for t, r, a, b, d in zip(idx, df.itertuples(), e8, e21, e50)]


def _safe(fn, *a):
    try:
        return fn(*a)
    except Exception as e:  # one failing section shouldn't sink the page
        return {"error": f"{type(e).__name__}: {e}"}


def build_pack(ticker: str, max_age_s: int = 300) -> dict:
    ticker = clean_ticker(ticker)
    hit = _PACKS.get(ticker)
    if hit and time.time() - hit[0] < max_age_s:
        return hit[1]
    y = YahooProvider(ticker)
    try:
        daily = y.prices("max")
    except Exception:
        daily = None
    if daily is None or daily.empty:
        raise ValueError(f"No price data found for {ticker}")
    try:
        info = y.info() or {}
    except Exception:  # company profile can be blocked on cloud hosts; price data still works
        info = {}
    p3 = _safe(phase3, ticker)
    frame = p3.pop("_frame", None) if isinstance(p3, dict) else None
    d = daily.copy()
    d.index = d.index.tz_localize(None) if d.index.tz is not None else d.index
    pack = {
        "ticker": ticker,
        "name": info.get("shortName") or info.get("longName") or ticker,
        "sector": info.get("sector"), "industry": info.get("industry"),
        "quote": {"price": info.get("currentPrice") or info.get("regularMarketPrice") or float(d["Close"].iloc[-1]),
                  "prev_close": info.get("previousClose"), "market_cap": info.get("marketCap"),
                  "forward_pe": info.get("forwardPE"), "beta": info.get("beta"),
                  "fifty_two_week_high": info.get("fiftyTwoWeekHigh"), "fifty_two_week_low": info.get("fiftyTwoWeekLow"),
                  "short_pct_float": info.get("shortPercentOfFloat"),
                  "analyst_target": info.get("targetMeanPrice"), "recommendation": info.get("recommendationKey")},
        "bias": _safe(multi_timeframe, ticker),
        "fundamentals": _safe(phase1, ticker),
        "technicals": p3,
        "big_money": _safe(big_money, ticker),
        "levels": trade_levels(frame) if frame is not None else None,
        "series": {
            "1H": _series(y.prices("60d", "1h"), 400),
            "1D": _series(d, 300),
            "1W": _series(_resample(d, "W-FRI"), 260),
            "1M": _series(_resample(d, "ME"), 240),
        },
        "built_at": datetime.now().isoformat(timespec="seconds"),
    }
    pack.update(invest_data(ticker, daily))
    pack["decision"] = decision_card(ticker, "invest", fundamentals=pack.get("fundamentals"))
    from quantscreen.data.integrity import check_quote, measured_reach
    pack["integrity"] = check_quote(pack["quote"], float(d["Close"].iloc[-2]) if len(d) > 1 else None)
    if pack["integrity"]["issues"] and isinstance(pack.get("decision"), dict):
        pack["decision"]["notes"] = (pack["decision"].get("notes") or []) + [f"Data check: {x}" for x in pack["integrity"]["issues"]]
    reach = measured_reach(d, pct=75)
    lv = pack.get("levels") or {}
    if reach and lv.get("entry") and lv.get("t2") and lv["t2"] > lv["entry"] * (1 + reach):
        cap = round(lv["entry"] * (1 + reach), 2)
        lv.update(t2_uncapped=lv["t2"], t2=cap, t2_note=f"capped at +{reach:.0%}: 3 in 4 40-session windows in this stock's own "
                  "history (last ~10 years, in-sample) gained less than that")
    pack = jsonable(pack)
    journal_log("invest", pack)
    _PACKS[ticker] = (time.time(), pack)
    _trim(_PACKS)
    return pack


def ai_view(pack: dict) -> dict:
    """Compact copy for Claude: the Decision Card first, no chart series, trimmed lists; the older untested levels and odds
    are left out so they can't be mistaken for the call."""
    v = {"decision": pack.get("decision"), **{k: val for k, val in pack.items() if k not in ("series", "levels", "odds", "decision")}}
    bm = dict(v.get("big_money") or {})
    for k, n in (("volume_footprints", 8), ("insider_transactions", 8), ("top_institutions", 10)):
        if isinstance(bm.get(k), list):
            bm[k] = bm[k][:n]
    v["big_money"] = bm
    tech = dict(v.get("technicals") or {})
    flow = dict(tech.get("intraday_flow") or {})
    if isinstance(flow.get("days"), list):
        flow["days"] = flow["days"][-3:]
    tech["intraday_flow"] = flow
    v["technicals"] = tech
    s = pack.get("series", {}).get("1D", [])
    v["recent_daily_bars"] = [{k: b[k] for k in ("t", "o", "h", "l", "c", "v")} for b in s[-15:]]
    return v


def journal_log(kind: str, *args) -> None:
    """Record plans in the local journal (data/journal.db). Off on the public site; never breaks a page."""
    from quantscreen import journal
    if not journal.autolog():
        return
    try:
        from quantscreen.journal import log as jl
        j = journal.Journal()
        if kind == "scan":
            jl.log_scan_cards(j, *args)
        elif kind == "dashboard":
            jl.log_trade_pack(j, *args)
        elif kind == "invest":
            jl.log_invest_levels(j, *args)
    except Exception as e:  # the journal is a side record: report, don't fail the request
        msg = f"journal: couldn't log {kind}: {type(e).__name__}"
        if time.time() - _LOGGED.get(msg, 0) > 600:  # once per 10 minutes per kind, not once per card (1,660 lines on 13 Nov)
            _LOGGED[msg] = time.time()
            print(f"{msg}: {e}")


_LOGGED: dict = {}


_TRADES: dict = {}  # (symbol, broker_price) -> (built_at, pack)
_RECORD: dict = {"t": 0.0, "data": {}, "busy": False}
RECORD_TTL_S = 600


def _load_record() -> None:
    try:
        from quantscreen import journal
        from quantscreen.journal.explain import is_mine
        from quantscreen.journal.stats import report
        plans = [p for p in journal.Journal().plans(limit=100000, light=True) if not is_mine(p)]  # no snapshots: 8 MB+ on a 512 MB host
        settled = [p for p in plans if p.get("status") == "settled"]
        since = min((p["created_utc"] for p in settled), default=None)
        _RECORD["data"] = {g["key"]: {**{k: g[k] for k in ("n", "win_rate", "expectancy", "total_r", "enough")}, "since": since}
                           for g in report(plans, by=("setup_id",))["groups"].get("setup_id", [])}
    except Exception as e:  # a side record: never breaks the dashboard
        print(f"journal: couldn't read the plan record: {type(e).__name__}")
    finally:
        _RECORD["t"], _RECORD["busy"] = time.time(), False


def plan_record() -> dict:
    """{setup_id: forward record} of the system's own plans, settled in the journal from later bars after costs (not your trades).
    Refreshed in the background every 10 minutes, so a dashboard never waits for the database."""
    from quantscreen import journal
    if not journal.enabled():
        return {}
    if time.time() - _RECORD["t"] > RECORD_TTL_S and not _RECORD["busy"]:
        import threading
        _RECORD["busy"] = True
        threading.Thread(target=_load_record, daemon=True).start()
    return _RECORD["data"]


def decision_card(symbol: str, mode: str, as_of=None, fundamentals: dict | None = None) -> dict:
    """The engine's Decision Card (quantscreen/engine). Never breaks a page: an error becomes a WAIT card saying so."""
    try:
        from quantscreen.engine import analyze
        card = jsonable(analyze(symbol, mode, as_of, fundamentals=fundamentals))
        from quantscreen.edge.tracker import card_id as _cid
        card["card_id"] = _cid(card)  # the journal links your trade to this card
        from quantscreen.book.live import tag as _tag
        _tag(card)  # which numbered strategy this is and its historical win rate
        if as_of is None:  # Phase 4: every live card is logged (in the background; never slows the page)
            import threading
            from quantscreen.edge.tracker import log_card
            threading.Thread(target=log_card, args=(card, "site"), daemon=True).start()
        return card
    except Exception as e:
        return {"ticker": symbol, "mode": mode, "action": "WAIT", "error": f"{type(e).__name__}: {e}"[:200],
                "plain_english": "No call: the decision engine couldn't run on this market's data.", "wait_reasons": ["engine error"]}


def trade_window(now: pd.Timestamp | None = None) -> tuple:
    """An intraday trade's window: now until today's US close (16:00 New York), or 8 hours when that has passed."""
    now = now if now is not None else pd.Timestamp.now(tz="UTC")
    close = now.tz_convert("America/New_York").normalize() + pd.Timedelta(hours=16)
    end = close.tz_convert("UTC") if close > now else now + pd.Timedelta(hours=8)
    return now, end


def backdrop(symbol: str, is_stock: bool, window: tuple) -> dict:
    """Market context and the scheduled events inside the trade's window (Phase 1). Never breaks a page."""
    from quantscreen.altdata.calendar import event_window
    from quantscreen.context import market_context
    out = {}
    try:
        out["context"] = jsonable(market_context(symbol if is_stock else None))
    except Exception as e:
        out["context"] = {"error": f"unavailable ({type(e).__name__})", "summary": []}
    try:
        out["events_window"] = jsonable(event_window(symbol, *window))
    except Exception as e:
        out["events_window"] = {"error": f"unavailable ({type(e).__name__})", "events": [], "soon": []}
    return out


def invest_data(ticker: str, daily: pd.DataFrame) -> dict:
    """Freshness, clock, context and the next 14 days' events for the Invest dashboard (daily decisions)."""
    from quantscreen.data.fresh import closed_daily
    from quantscreen.data.sessions import clock
    now = pd.Timestamp.now(tz="UTC")
    d = daily if daily.index.tz is not None else daily.tz_localize("America/New_York")
    dc = closed_daily(d, now)
    last = dc.index[-1] if len(dc) else None
    age_days = (now - last.tz_convert("UTC")).days if last is not None else None
    data = {"source": f"Yahoo daily ({ticker})", "status": "stale" if age_days is None or age_days > 5 else "live",
            "stale": age_days is None or age_days > 5, "last_closed_session": str(last.date()) if last is not None else None,
            "badge": f"Daily bars through {last:%a %d %b} (closed sessions)" if last is not None else "No daily data",
            "fetched_utc": now.isoformat(timespec="seconds")}
    return {"data": data, "clock": clock(now), **backdrop(ticker, True, (now, now + pd.Timedelta(days=14)))}


import os as _os
import threading as _threading

_BUILD_LOCKS: dict = {}  # one build per key at a time: a second visitor waits for the first build instead of starting another
_BUILD_SEM = _threading.BoundedSemaphore(int(_os.environ.get("QS_MAX_BUILDS", "1" if _os.environ.get("RENDER") else "2")))  # Render: 512 MB, slow CPU
_LOCKS_GUARD = _threading.Lock()
BUILD_TIMES: list = []  # (utc, symbol, pack_s, card_s, backdrop_s, total_s, waited_s): /api/latency
STALE_OK_S = 600  # a pack up to 10 minutes old is shown at once while a fresh one builds in the background


def trim_memory() -> None:
    """Hand freed memory back to the system (glibc only; a no-op elsewhere)."""
    try:
        import ctypes
        import gc
        gc.collect()
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except Exception:
        pass


def _lock_for(key) -> "_threading.Lock":
    with _LOCKS_GUARD:
        return _BUILD_LOCKS.setdefault(key, _threading.Lock())


_WAITING = [0]  # visitors waiting for or running a build: background builds (scan, warm-up) don't start meanwhile
_BG_SEM = _threading.BoundedSemaphore(1)
_WAIT_GUARD = _threading.Lock()


from contextlib import contextmanager as _contextmanager


@_contextmanager
def _slot(background: bool = False):
    """A build slot. Background (scan / warm-up): its own slot, and only while no visitor's build is waiting or running.
    A visitor never waits for a background build: at most 1 visitor + 1 background build at once."""
    t0 = time.perf_counter()
    if background:
        while True:
            while _WAITING[0] > 0 and time.perf_counter() - t0 < 300:
                time.sleep(0.25)
            if _BG_SEM.acquire(timeout=0.5):
                break
        sem = _BG_SEM
    else:
        with _WAIT_GUARD:
            _WAITING[0] += 1
        _BUILD_SEM.acquire()
        sem = _BUILD_SEM
    try:
        yield time.perf_counter() - t0
    finally:
        sem.release()
        if not background:
            with _WAIT_GUARD:
                _WAITING[0] -= 1


_QUICK: dict = {}  # key -> (built_at, trade_pack only): the chart-first answer, reused by the full build that follows
QUICK_REUSE_S = 90


def _base_pack(key, query, broker_price, offset) -> dict:
    import copy
    q = _QUICK.get(key)
    if q and time.time() - q[0] < QUICK_REUSE_S:
        return copy.deepcopy(q[1])
    return jsonable(trade_pack(query, broker_price, offset))


def _build_trade_now(query: str, broker_price, offset, background: bool = False) -> dict:
    from concurrent.futures import ThreadPoolExecutor
    key = _key(query, broker_price, offset)
    with _slot(background) as waited:
        t1 = time.perf_counter()
        with ThreadPoolExecutor(max_workers=3) as ex:  # the three parts download different things: build them side by side
            pack = _base_pack(key, query, broker_price, offset)
            t2 = time.perf_counter()
            f_card = ex.submit(lambda: (decision_card(pack["symbol"], "trade"), time.perf_counter()))
            f_back = ex.submit(lambda: (backdrop(pack["symbol"], pack.get("kind") == "stock", trade_window()), time.perf_counter()))
            back, tb = f_back.result()
            card, tc = f_card.result()
            pack.update(back)
            pack["decision"] = card
        subordinate_legacy(pack)
    trim_memory()
    t3 = time.perf_counter()
    BUILD_TIMES.append((int(time.time()), pack.get("symbol"), round(t2 - t1, 2), round(tc - t2, 2), round(tb - t2, 2), round(t3 - t1, 2),
                        round(waited, 2)))
    del BUILD_TIMES[:-100]
    return pack


def _key(query, broker_price, offset) -> tuple:
    return ((query or "").strip().upper(), round(broker_price, 6) if broker_price else None, round(offset or 0, 6))


def build_trade_quick(query: str, offset: float | None = None) -> dict:
    """Chart first (website speed, 30 Nov 2026): a recent full pack if there is one; otherwise only the price, chart series and
    levels (trade_pack, a few seconds), marked `partial`, while the Decision Card, context and events build right after. The page
    then asks for the full pack, which waits for that build."""
    import copy
    import threading
    key = _key(query, None, offset)
    hit = _TRADES.get(key)
    if hit and time.time() - hit[0] < STALE_OK_S:
        return build_trade(query, None, offset, allow_stale=True)
    with _lock_for(("quick",) + key):
        q = _QUICK.get(key)
        if q and time.time() - q[0] < QUICK_REUSE_S:
            base = q[1]
        else:
            with _slot():
                base = jsonable(trade_pack(query, None, offset))
            _QUICK[key] = (time.time(), base)
            _trim(_QUICK, 20)
    threading.Thread(target=lambda: _safe_full(query, offset), daemon=True, name=f"full-{query}").start()
    p = copy.deepcopy(base)
    p["decision"] = None
    subordinate_legacy(p)
    p["why"] = "The Decision Card is still being built: it appears here in a few seconds."
    p["partial"] = True
    return p


def _safe_full(query, offset) -> None:
    try:
        build_trade(query, None, offset)
    except Exception as e:
        print(f"full build {query}: {type(e).__name__}: {str(e)[:80]}")


def _refresh_in_background(key, query, broker_price, offset) -> None:
    lock = _lock_for(key)
    if lock.locked():
        return  # already being rebuilt

    def run():
        if not lock.acquire(blocking=False):
            return
        try:
            _TRADES[key] = (time.time(), _build_trade_now(query, broker_price, offset, background=True))
            _trim(_TRADES)
        except Exception as e:
            print(f"background rebuild {query}: {type(e).__name__}: {str(e)[:80]}")
        finally:
            lock.release()
    _threading.Thread(target=run, daemon=True, name=f"rebuild-{query}").start()


def build_trade(query: str, broker_price: float | None = None, offset: float | None = None, max_age_s: int = 45,
                allow_stale: bool = False, background: bool = False) -> dict:
    """The trade dashboard's pack, cached per (market, broker price, offset).
    allow_stale: a pack under 10 minutes old comes back at once (marked with `cache_age_s`) while a fresh one builds in the
    background, so a refresh never waits 30+ seconds on Render. Builds of the same key are never run twice at once, and at most
    QS_MAX_BUILDS (2) run together, so concurrent visitors can't exhaust the free plan's memory."""
    key = _key(query, broker_price, offset)
    hit = _TRADES.get(key)
    age = time.time() - hit[0] if hit else None
    if hit and age < max_age_s:
        return hit[1]
    if allow_stale and hit and age < STALE_OK_S:
        _refresh_in_background(key, query, broker_price, offset)
        return {**hit[1], "cache_age_s": round(age)}
    with _lock_for(key):
        hit = _TRADES.get(key)  # someone else may have just built it
        if hit and time.time() - hit[0] < max_age_s:
            return hit[1]
        pack = _build_trade_now(query, broker_price, offset, background=background)
        _TRADES[key] = (time.time(), pack)
        _trim(_TRADES)
    return pack


LEGACY_KEYS = ("plan", "alt_plan", "direction", "lean", "why", "odds", "record")


def engine_plan(card: dict, offset: float = 0.0) -> dict | None:
    """The dashboard's plan, taken from the Decision Card (one answer, 20 Nov 2026 review). Levels move by the Trading 212
    offset when you've entered your broker price. None when the card has no levels."""
    if not card or not card.get("entry") or not card.get("stop") or not card.get("targets"):
        return None
    o = offset or 0.0
    t = card["targets"]
    return {"side": card.get("side"), "style": "breakout" if card["entry"].get("type") in ("stop", "market") else "pullback",
            "entry": card["entry"]["price"] + o, "entry_zone": [z + o for z in card["entry"].get("zone") or [card["entry"]["price"]] * 2],
            "stop": card["stop"]["price"] + o, "tp1": t[0]["price"] + o, "tp2": (t[1] if len(t) > 1 else t[0])["price"] + o,
            "rr_tp1": t[0].get("R"), "rr_tp2": (t[1] if len(t) > 1 else t[0]).get("R"), "risk_points": card.get("risk_points"),
            "paper_only": bool(card.get("paper_only")), "setup": card.get("setup"), "source": "decision engine"}


def subordinate_legacy(pack: dict) -> None:
    """The older dashboard plan (direction / plan / alt_plan / odds) contradicted the engine (SHORT vs WAIT on QQQ, 20 Nov
    2026). It is replaced by the Decision Card's answer: one action, one set of levels. The old 'odds' block (an in-sample,
    overlapping, before-cost replay of the old plan's ATR multiples over the last 60 days) had no out-of-sample source and is
    removed."""
    card = pack.get("decision") or {}
    for k in LEGACY_KEYS:
        pack.pop(k, None)
    act = card.get("action") or "WAIT"
    pack["direction"] = act if act in ("LONG", "SHORT") else "WAIT"
    pack["lean"] = card.get("side") or card.get("lean")
    pack["why"] = card.get("plain_english") or "No call."
    pack["plan"] = engine_plan(card, pack.get("broker_offset") or 0.0)
    pack["armed"] = card.get("armed") or []
    collapse_bias(pack.get("bias") or {})


def collapse_bias(b: dict) -> None:
    """The bias grid repeated the same EMA / MACD / RSI checks on every timeframe (one price move counted 7 times). A reading
    that appears on 3+ timeframes is shown once, with the timeframes it holds on; each timeframe keeps what is different."""
    import re
    from collections import defaultdict
    tfs = b.get("timeframes") or []
    norm = lambda r: re.sub(r"RSI [0-9.]+", "RSI", r)  # only the RSI value varies; "8-EMA under 21-EMA" stays distinct
    where = defaultdict(list)
    for t in tfs:
        for r in dict.fromkeys(t.get("reasons") or []):
            where[norm(r)].append(t.get("timeframe") or t.get("tf") or "?")
    common = {k: v for k, v in where.items() if len(v) >= 3}
    if not common:
        return
    for t in tfs:
        rest = [r for r in t.get("reasons") or [] if norm(r) not in common]
        t["reasons"] = rest or ["(only the shared readings above)"]
    b["common"] = [{"reading": k, "timeframes": v} for k, v in common.items()]
    groups = defaultdict(list)
    for k, v in common.items():
        groups[", ".join(v)].append(k)
    b["alignment"] = (b.get("alignment") or "").rstrip(". ") + ". Shared readings (one piece of information, not one per timeframe): " + \
        "; ".join(f"{' / '.join(r)} on {tf}" for tf, r in groups.items())


LEGACY_FOR_AI = ("series", "plan", "alt_plan", "odds", "direction", "lean", "why", "record", "levels_plan")


def trade_ai_view(pack: dict) -> dict:
    """For the AI: the Decision Card first, then the context. The older untested dashboard plan, odds and direction are
    left out so the AI can't present them as the call."""
    v = {"decision": pack.get("decision"), **{k: val for k, val in pack.items() if k not in LEGACY_FOR_AI and k != "decision"}}
    s = pack.get("series", {})
    v["recent_15m_bars"] = [{k: b[k] for k in ("t", "o", "h", "l", "c")} for b in s.get("15m", [])[-16:]]
    v["recent_1h_bars"] = [{k: b[k] for k in ("t", "o", "h", "l", "c")} for b in s.get("1H", [])[-12:]]
    return v


_SCANS: dict = {}  # (mode, horizon, tickers) -> (built_at, cards, failed)


def run_scan(mode: str, horizon: str, tickers: list | None = None, progress=None, max_age_s: int = 180):
    """Score every market / stock and return them best first. progress(done, total, symbol) is called as each finishes."""
    from concurrent.futures import ThreadPoolExecutor, as_completed
    from quantscreen.scan import INVEST_UNIVERSE, TRADE_UNIVERSE, invest_card, rank, trade_card
    trade = mode == "trade"
    universe = tickers or (TRADE_UNIVERSE if trade else INVEST_UNIVERSE)
    key = (mode, horizon, tuple(universe))
    hit = _SCANS.get(key)
    if hit and time.time() - hit[0] < max_age_s:
        return hit[1], hit[2]
    def trade_job(s):
        pack = build_trade(s, max_age_s=min(120, max_age_s), allow_stale=True, background=True)  # a visitor's own market goes first
        card = trade_card(pack, horizon)
        # the price basis the plan is on, so the journal settles it on the same prices
        card["feed"] = {"src": pack["price_source"], "shift": (pack.get("basis") or 0) + (pack.get("broker_offset") or 0)}
        return card

    def invest_job(s):
        t = clean_ticker(s)
        return {**invest_card(t, horizon), "feed": {"src": t, "shift": 0.0}}
    job = trade_job if trade else invest_job
    cards, failed = [], []
    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = {ex.submit(job, s): s for s in universe}
        for i, f in enumerate(as_completed(futs), 1):
            sym = futs[f]
            try:
                cards.append(jsonable(f.result()))
            except Exception as e:
                failed.append({"symbol": sym, "error": str(e)[:120]})
            if progress:
                progress(i, len(universe), sym)
    retry, failed = failed, []
    for f in retry:  # one more try, one at a time: parallel requests are what Yahoo throttles
        try:
            cards.append(jsonable(job(f["symbol"])))
        except Exception:
            failed.append(f)
    cards = rank(cards)
    journal_log("scan", cards, mode, horizon)
    _SCANS[key] = (time.time(), cards, failed)
    _trim(_SCANS, 10)
    return cards, failed


_FLOWS: dict = {}  # (mode, symbol, range, price) -> (built_at, data)


def build_order_flow(symbol: str, mode: str, rng: str, price: float | None, max_age_s: int = 20) -> dict:
    from quantscreen.orderflow import order_flow
    sym = symbol.strip().upper() if mode == "trade" else clean_ticker(symbol)
    key = (mode, sym, rng, round(price, 6) if price else None)
    hit = _FLOWS.get(key)
    if hit and time.time() - hit[0] < max_age_s:
        return hit[1]
    data = jsonable(order_flow(sym, mode, rng, price))
    _FLOWS[key] = (time.time(), data)
    _trim(_FLOWS, 30)
    return data


_LIVE_SPEC: dict = {}  # (mode, symbol, offset) -> (built_at, feeds)


def build_live(symbol: str, mode: str, offset: float | None = None, lite: bool = False) -> dict:
    """Fresh 1-minute price / volume / flow, on the same price basis as the dashboard.
    lite: skip the projected RVOL (an extra daily download), for the scan's many cards."""
    from quantscreen.data.rvol import rvol_now
    from quantscreen.live import live_tick
    from quantscreen.orderflow import _feed
    if mode == "invest":
        t = clean_ticker(symbol)
        out = live_tick(t)
        if lite:
            return jsonable(out)
        try:  # volume so far today vs the same time of day over the last 20 sessions (completed 15m bars)
            b15 = YahooProvider(t).prices("60d", "15m")
            if len(b15) and b15.index[-1] + pd.Timedelta(minutes=15) > pd.Timestamp.now(tz=b15.index.tz):
                b15 = b15.iloc[:-1]  # still forming
            out["rvol_projected"] = rvol_now(b15, "15m")
        except Exception:
            out["rvol_projected"] = None
        return jsonable(out)
    key = (symbol.upper(), round(offset or 0, 6))
    hit = _LIVE_SPEC.get(key)
    if not hit or time.time() - hit[0] > 300:
        pack = build_trade(symbol, None, offset, max_age_s=300)
        hit = (time.time(), {"src": pack["price_source"], "shift": (pack.get("basis") or 0) + (pack.get("broker_offset") or 0),
                             "symbol": pack["symbol"]})
        _LIVE_SPEC[key] = hit
        _trim(_LIVE_SPEC, 60)
    spec = hit[1]
    flow_feed, invert, _ = _feed(spec["symbol"], "trade")
    out = live_tick(spec["src"], spec["shift"], flow_feed, invert)
    out["symbol"] = spec["symbol"]
    return jsonable(out)


def build_live_many(symbols: list, mode: str) -> dict:
    """Live ticks for every card in a scan: price, session range, VWAP, flow and the last few
    1-minute bars. A symbol that fails just reports its error."""
    from concurrent.futures import ThreadPoolExecutor

    def one(sym):
        try:
            d = build_live(sym, mode, lite=True)
            return sym, {k: d.get(k) for k in ("price", "t", "age_s", "has_volume", "session_high", "session_low",
                                               "session_open", "vwap", "flow")} | {"bars": d.get("bars", [])[-30:]}
        except Exception as e:
            return sym, {"error": str(e)[:120]}
    with ThreadPoolExecutor(max_workers=6) as ex:
        return dict(ex.map(one, symbols))


_SETUPS: dict = {}  # "scan" -> (built_at, data)


def build_setups(max_age_s: int = 600) -> dict:
    """Prompt 6 page: 'No trade' unless a setup is Approved, plus near-misses with today's state.
    Locally, near-miss signals are logged to the journal as paper plans (the forward test)."""
    from quantscreen import journal
    from quantscreen.bt.scanner import scan
    hit = _SETUPS.get("scan")
    if hit and time.time() - hit[0] < max_age_s:
        return hit[1]

    def log(item, st, cfg):
        if not journal.autolog():
            return
        try:
            from quantscreen.journal.log import log_plan
            log_plan(journal.Journal(), source="forward", setup_id=f"forward.{item['setup']}", market=st["symbol"],
                     direction="long", entry_type="market", entry=st["entry_ref"], stop=st["stop"], tp1=st["tp1"],
                     tp2=st.get("tp2"), settle_tf="1d", max_hold_bars=cfg["exit"]["max_bars"], trigger_window_bars=1,
                     timeframe="1D", horizon=item["setup"], verdict="Watch (not approved): paper only",
                     snapshot={"needs": st["needs"], "checks": st.get("checks"), "bar": st.get("bar")}, price=st["close"])
        except Exception as e:
            print(f"journal: couldn't log forward plan: {e}")
    data = jsonable(scan(journal_log=log))
    _SETUPS["scan"] = (time.time(), data)
    return data
