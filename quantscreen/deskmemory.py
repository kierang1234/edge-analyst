"""Research desk memory (TradingAgents' decision memory, Apache-2.0 design, rewritten): every view the desk takes on a market is
recorded, then settled from completed daily closes 5 sessions later against US500, so the desk's opinions get a measured record
and the desk sees it next time.

Settlement (as TradingAgents' engine/settlement.ts): entry = the first session close after the view was recorded, exit = the close
5 sessions later, final closes only. A long lean scores the market's return, a short lean its negative, a neutral lean nothing
(it is counted, not scored). 5 sessions say little about a longer thesis; it is an observation, not a verdict. Under 30 settled
views is too few to judge any skill. These are the AI's opinions, never the engine's call and never a trade.

Storage: table desk_views in the online journal when DATABASE_URL is set, else data/desk_views.db (SQLite).
"""
from __future__ import annotations

import sqlite3
import time
import uuid
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / "data" / "desk_views.db"
SESSIONS = 5
BENCH = "US500"
LEANS = ("long", "short", "neutral")
SIGN = {"long": 1, "short": -1, "neutral": 0}
CLOSE_UTC_HOUR = 21  # a US session's close is final by 21:00 UTC (22:00 in US winter time is covered by "completed only" closes)
SCHEMA = ("CREATE TABLE IF NOT EXISTS desk_views (id TEXT PRIMARY KEY, created_utc BIGINT, market TEXT, lean TEXT, horizon TEXT, "
          "thesis TEXT, state TEXT, entry_date TEXT, exit_date TEXT, ret DOUBLE PRECISION, bench_ret DOUBLE PRECISION, "
          "signed DOUBLE PRECISION, note TEXT)")


def _conn(path: Path | None = None):
    if path is None:
        try:
            from .journal.db import _PgConn, database_url
            url = database_url()
        except Exception:
            url = None
        if url:
            c = _PgConn(url)
            c.execute(SCHEMA)
            return c
        path = LOCAL
    path.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(path)
    c.row_factory = sqlite3.Row
    c.execute(SCHEMA.replace("DOUBLE PRECISION", "REAL"))
    return c


def record(market: str, lean: str, horizon: str, thesis: str, now: float | None = None, path: Path | None = None) -> dict:
    lean = str(lean).lower().replace("lean ", "").strip()
    if lean not in LEANS:
        raise ValueError(f"lean must be one of {LEANS}")
    row = {"id": uuid.uuid4().hex[:12], "created_utc": int(now or time.time()), "market": str(market).upper()[:20], "lean": lean,
           "horizon": str(horizon)[:40], "thesis": str(thesis)[:600], "state": "open"}
    c = _conn(path)
    with c:
        c.execute("INSERT INTO desk_views (id, created_utc, market, lean, horizon, thesis, state) VALUES (?, ?, ?, ?, ?, ?, ?)",
                  tuple(row[k] for k in ("id", "created_utc", "market", "lean", "horizon", "thesis", "state")))
    return row


def rows(path: Path | None = None, limit: int = 500) -> list:
    c = _conn(path)
    with c:
        return [dict(r) for r in c.execute("SELECT * FROM desk_views ORDER BY created_utc DESC LIMIT ?", (limit,)).fetchall()]


def settle_one(view: dict, closes: pd.Series, bench: pd.Series) -> dict:
    """{state: settled | open, ...} from completed daily closes (index = session dates, naive)."""
    made = pd.Timestamp(view["created_utc"], unit="s")
    dates = [d for d in closes.dropna().index if d + pd.Timedelta(hours=CLOSE_UTC_HOUR) > made]
    if len(dates) < SESSIONS + 1:
        return {"state": "open"}
    d0, d1 = dates[0], dates[SESSIONS]
    if d0 not in bench.index or d1 not in bench.index or pd.isna(bench[d0]) or pd.isna(bench[d1]):
        return {"state": "open", "note": "benchmark gap"}
    ret = float(closes[d1] / closes[d0] - 1)
    bret = float(bench[d1] / bench[d0] - 1)
    return {"state": "settled", "entry_date": str(d0.date()), "exit_date": str(d1.date()), "ret": round(ret, 5),
            "bench_ret": round(bret, 5), "signed": round(ret * SIGN[view["lean"]], 5)}


def settle(path: Path | None = None, closes_fn=None) -> int:
    """Settle every open view old enough. closes_fn(dict name->yahoo) -> DataFrame of completed closes (default riskboard.closes)."""
    from .riskboard import MARKETS, closes
    closes_fn = closes_fn or (lambda syms: closes(syms, "6mo"))
    open_ = [v for v in rows(path) if v["state"] == "open" and time.time() - v["created_utc"] > SESSIONS * 86400]
    if not open_:
        return 0
    syms = {v["market"]: MARKETS.get(v["market"], v["market"]) for v in open_}
    syms[BENCH] = MARKETS[BENCH]
    df = closes_fn(syms)
    n = 0
    c = _conn(path)
    for v in open_:
        if v["market"] not in df:
            continue
        out = settle_one(v, df[v["market"]], df[BENCH])
        if out["state"] != "settled":
            continue
        with c:
            c.execute("UPDATE desk_views SET state = ?, entry_date = ?, exit_date = ?, ret = ?, bench_ret = ?, signed = ? WHERE id = ?",
                      ("settled", out["entry_date"], out["exit_date"], out["ret"], out["bench_ret"], out["signed"], v["id"]))
        n += 1
    return n


def summary(views: list) -> dict:
    s = [v for v in views if v["state"] == "settled" and v["lean"] != "neutral"]
    right = sum(1 for v in s if (v["signed"] or 0) > 0)
    out = {"recorded": len(views), "open": sum(1 for v in views if v["state"] == "open"), "settled_directional": len(s),
           "neutral": sum(1 for v in views if v["lean"] == "neutral")}
    if s:
        out.update(right_pct=round(right / len(s) * 100, 1), avg_signed_return_pct=round(sum(v["signed"] for v in s) / len(s) * 100, 3))
    out["label"] = ("too few to judge (under 30 settled directional views)" if len(s) < 30 else
                    "a 5-session observation of the desk's opinions; not a trading record")
    return out


def lesson(v: dict) -> str:
    """A plain line per settled view (no AI call): what was said and what followed."""
    if v["state"] != "settled":
        return f"{v['market']} lean {v['lean']} ({time.strftime('%d %b %Y', time.gmtime(v['created_utc']))}): not settled yet."
    pct = lambda x: f"{x * 100:+.2f}%"
    verdict = "neutral, not scored" if v["lean"] == "neutral" else ("went its way" if v["signed"] > 0 else "went against it")
    return (f"{v['market']} lean {v['lean']} ({v['entry_date']} to {v['exit_date']}, {SESSIONS} sessions): {v['market']} {pct(v['ret'])}, "
            f"{BENCH} {pct(v['bench_ret'])}: {verdict}. Thesis was: {v['thesis'][:200]}")


def memory(market: str | None = None, path: Path | None = None, settle_first: bool = True) -> dict:
    """What the desk remembers: its past views (newest first, one market or all) with outcomes, and the overall record."""
    if settle_first:
        try:
            settle(path)
        except Exception:  # noqa: BLE001 - a price download failure leaves views open
            pass
    vs = rows(path)
    mine = [v for v in vs if not market or v["market"] == str(market).upper()]
    return {"summary": summary(vs), "views": [{**{k: v[k] for k in ("market", "lean", "horizon", "state")},
                                               "recorded": time.strftime("%Y-%m-%d", time.gmtime(v["created_utc"])), "lesson": lesson(v)}
                                              for v in mine[:15]],
            "note": "The desk's own past opinions, settled 5 sessions later against US500. An observation, not evidence of skill until 30+ "
                    "settled directional views; never a reason to trade."}
