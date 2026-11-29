"""Forward test of post-news drift vs overreaction fade (research/forward_news_drift.json, fixed 29 Nov 2026 before any data).

settle(db): every high-impact news item first seen from the start date, 00:00-15:00 New York on a weekday, becomes one virtual trade once
its session's 15:55 bar has closed: direction = the first 15 minutes' move (no trade under 0.05%), entry at the next 5m open, stop 0.3%
beyond it (1R), exit at the 15:55 close or the stop (stop first), Trading 212 CFD costs. H2 (fade) = the same trades reversed, costs
charged again. Table news_drift. Virtual only.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from .pipeline import YAHOO, _rows

ROOT = Path(__file__).resolve().parents[2]
PRE = json.loads((ROOT / "research" / "forward_news_drift.json").read_text())
START = pd.Timestamp(PRE["start"], tz="America/New_York")
STOP_PCT, MIN_MOVE, WAVE_MIN = 0.003, 0.0005, 30
COST_PROXY = {"US100": "QQQ", "US500": "SPY", "GOLD": "GLD", "OIL": "USO", "DE40": "^GDAXI"}
COLS = ("id", "market", "symbol", "first_seen_utc", "side", "entry", "stop", "entry_utc", "exit_px", "exit_utc", "exit_reason", "gross_r",
        "net_r", "net_r_fade", "status", "note")


def _table(db) -> None:
    with db:
        db.execute("CREATE TABLE IF NOT EXISTS news_drift (id TEXT PRIMARY KEY, market TEXT, symbol TEXT, first_seen_utc BIGINT, side INTEGER, "
                   "entry DOUBLE PRECISION, stop DOUBLE PRECISION, entry_utc BIGINT, exit_px DOUBLE PRECISION, exit_utc BIGINT, exit_reason TEXT, "
                   "gross_r DOUBLE PRECISION, net_r DOUBLE PRECISION, net_r_fade DOUBLE PRECISION, status TEXT, note TEXT)")


def cost_pct(market: str, symbol: str, price: float) -> float:
    """Round-trip CFD spread + slippage as a fraction of price (research/harness/costs.py)."""
    from research.harness import costs as C
    proxy = COST_PROXY.get(market, symbol)
    return C.spread_price(proxy, price) / price


def trade(series: pd.DataFrame, t0: pd.Timestamp, market: str, symbol: str) -> dict:
    """One item -> {status, ...}. series: 5m bars (UTC bar-open index, Open/High/Low/Close), completed only."""
    end = series.index + pd.Timedelta(minutes=5)
    before = series[end <= t0]
    if before.empty:
        return {"status": "skipped", "note": "no price before the news"}
    p0 = float(before["Close"].iloc[-1])
    b15 = series[end >= t0 + pd.Timedelta(minutes=15)]
    if b15.empty:
        return {"status": "pending"}
    move = float(b15["Close"].iloc[0]) / p0 - 1
    if abs(move) < MIN_MOVE:
        return {"status": "skipped", "note": f"first 15 minutes moved {move:+.3%} (under 0.05%)"}
    side = 1 if move > 0 else -1
    after = series[series.index > b15.index[0]]
    ny = t0.tz_convert("America/New_York")
    exit_open = ny.normalize() + pd.Timedelta(hours=15, minutes=50)  # the bar that ends at 15:55 New York
    if after.empty:
        return {"status": "pending"}
    if after.index[0].tz_convert("America/New_York") > exit_open:
        return {"status": "skipped", "note": "the +15 minute mark is after 15:50 New York"}
    last = after[after.index.tz_convert("America/New_York") <= exit_open]
    if last.empty or last.index[-1].tz_convert("America/New_York") < exit_open:
        return {"status": "pending"}  # the session's 15:55 close hasn't happened yet
    entry = float(last["Open"].iloc[0])
    stop = entry * (1 - side * STOP_PCT)
    risk = entry * STOP_PCT
    exit_px, reason, exit_t = float(last["Close"].iloc[-1]), "close", last.index[-1] + pd.Timedelta(minutes=5)
    for k, (ts, r) in enumerate(last.iterrows()):
        adv = r["Low"] if side > 0 else r["High"]
        if (adv <= stop) if side > 0 else (adv >= stop):
            first = r["Open"] if k else entry
            exit_px = min(stop, first) if side > 0 else max(stop, first)
            reason, exit_t = "stop", ts + pd.Timedelta(minutes=5)
            break
    gross = side * (exit_px - entry) / risk
    c = cost_pct(market, symbol, entry) * entry / risk
    return {"status": "settled", "side": side, "entry": entry, "stop": stop, "entry_utc": int(last.index[0].timestamp()), "exit_px": exit_px,
            "exit_utc": int(exit_t.timestamp()), "exit_reason": reason, "gross_r": round(gross, 4), "net_r": round(gross - c, 4),
            "net_r_fade": round(-gross - c, 4), "note": f"first 15 minutes {move:+.3%}"}


def _series(symbol: str, cache: dict):
    if symbol not in cache:
        import yfinance as yf
        df = yf.Ticker(symbol).history(period="5d", interval="5m", prepost=True, auto_adjust=False)
        if not df.empty:
            df.index = df.index.tz_convert("UTC")
            df = df[df.index + pd.Timedelta(minutes=5) <= pd.Timestamp.now(tz="UTC")][["Open", "High", "Low", "Close"]]
        cache[symbol] = df
    return cache[symbol]


def settle(db, log=print, series_for=None) -> int:
    _table(db)
    with db:
        done = {r[0] for r in _rows(db.execute("SELECT id FROM news_drift"), ("id",))}
        items = _rows(db.execute("SELECT id, first_seen_utc, tickers, markets FROM news_items WHERE impact = 'high' AND first_seen_utc >= ? "
                                 "ORDER BY first_seen_utc", (int(START.timestamp()),)), ("id", "first_seen_utc", "tickers", "markets"))
    cache, last_on, n = {}, {}, 0
    for iid, fs, tick, mk in items:
        if iid in done:
            continue
        t0 = pd.Timestamp(int(fs), unit="s", tz="UTC")
        ny = t0.tz_convert("America/New_York")
        market = (tick or "").split(",")[0] or (mk or "").split(",")[0]
        symbol = (tick or "").split(",")[0] or YAHOO.get(market)
        row = {"id": iid, "market": market, "symbol": symbol, "first_seen_utc": int(fs)}
        if ny.weekday() >= 5 or ny.hour >= 15 or not symbol:
            res = {"status": "skipped", "note": "outside 00:00-15:00 New York on a weekday" if symbol else "no market to trade"}
        elif market in last_on and (t0 - last_on[market]) < pd.Timedelta(minutes=WAVE_MIN):
            res = {"status": "skipped", "note": "same news wave as an earlier traded item (within 30 minutes)"}
        else:
            s = series_for(symbol) if series_for else _series(symbol, cache)
            res = {"status": "pending"} if s is None or s.empty else trade(s, t0, market, symbol)
            if res["status"] == "settled":
                last_on[market] = t0
        if res["status"] == "pending":
            continue
        row.update(res)
        with db:
            db.execute(f"INSERT INTO news_drift ({', '.join(COLS)}) VALUES ({', '.join('?' * len(COLS))})", tuple(row.get(c) for c in COLS))
        n += 1
    if n:
        log(f"news drift: {n} items settled or skipped")
    return n


def summary(db) -> dict:
    _table(db)
    with db:
        rows = _rows(db.execute("SELECT first_seen_utc, net_r, net_r_fade, market, exit_reason FROM news_drift WHERE status = 'settled' "
                                "ORDER BY first_seen_utc"), ("first_seen_utc", "net_r", "net_r_fade", "market", "exit_reason"))
        skipped = _rows(db.execute("SELECT COUNT(*) AS n FROM news_drift WHERE status = 'skipped'"), ("n",))[0][0]
    out = {"prereg": "research/forward_news_drift.json", "start": PRE["start"], "settled": len(rows), "skipped": int(skipped or 0)}
    if rows:
        from research.harness.protocol import day_ci
        days = np.array([pd.Timestamp(int(r[0]), unit="s").date() for r in rows])
        for key, k in (("H1_drift", 1), ("H2_fade", 2)):
            r = np.array([x[k] for x in rows], float)
            lo, hi = day_ci(r, days) if len(r) >= 10 else (None, None)
            out[key] = {"trades": int(len(r)), "won_pct": round(float((r > 0).mean() * 100), 1), "avg_r": round(float(r.mean()), 4),
                        "ci95": None if lo is None else [round(lo, 4), round(hi, 4)]}
    out["note"] = ("Under 30 settled trades: too few to judge; each hypothesis is judged once at 100." if len(rows) < 100
                   else "100 reached: judge once against the 95% interval.")
    return out
