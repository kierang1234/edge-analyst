"""Trade chart snapshots (user's pick, 11 Dec 2026): a frozen chart of every settled, filled SYSTEM virtual trade.

The chart is the journal's own plan_chart (the bars the plan was settled on, EMAs 8/21/50, entry / stop / targets, when it was made,
filled and closed), captured once soon after settlement and stored compressed in table trade_snapshots, so a later revision of the
feed's bars never changes it and the website draws it without downloading prices. The user's own trades are never captured here.
Hourly in book.live_scan.every_15; kept KEEP_DAYS. Pictures of past trades: in-sample by nature, never a reason to pick a strategy."""
from __future__ import annotations

import base64
import gzip
import json
import time

SYSTEM = ("paper", "scan", "dashboard", "alert", "forward")
LOOKBACK_DAYS = 55   # Yahoo keeps ~60 days of 15m bars: older plans can't be drawn
KEEP_DAYS = 120
PER_RUN = 250
TABLE = ("CREATE TABLE IF NOT EXISTS trade_snapshots (plan_id BIGINT PRIMARY KEY, settled_utc BIGINT, setup_id TEXT, market TEXT, "
         "direction TEXT, realised_r REAL, exit_reason TEXT, data TEXT, error TEXT)")


def pack(chart: dict) -> str:
    return base64.b64encode(gzip.compress(json.dumps(chart, separators=(",", ":")).encode(), 6)).decode()


def unpack(s: str) -> dict:
    return json.loads(gzip.decompress(base64.b64decode(s)))


def _ensure(c) -> None:
    c.execute(TABLE)


def due(journal, now: float | None = None, limit: int = PER_RUN) -> list:
    """Settled, filled system trades from the last LOOKBACK_DAYS with no snapshot yet, newest first."""
    now = now or time.time()
    q = ",".join("?" * len(SYSTEM))
    with journal.conn() as c:
        _ensure(c)
        rows = c.execute(
            f"SELECT p.* FROM plans p LEFT JOIN trade_snapshots s ON s.plan_id = p.id WHERE s.plan_id IS NULL AND p.status = 'settled' "
            f"AND p.triggered = 1 AND p.realised_r IS NOT NULL AND COALESCE(p.taken, 0) = 0 AND p.source IN ({q}) "
            f"AND COALESCE(p.settled_utc, p.exit_utc, p.created_utc) >= ? ORDER BY p.id DESC LIMIT ?",
            (*SYSTEM, int(now - LOOKBACK_DAYS * 86400), int(limit))).fetchall()
    return [dict(r) for r in rows]


def capture(journal=None, now: float | None = None, limit: int = PER_RUN, chart=None, log=print, budget_s: float | None = None) -> dict:
    from . import Journal
    from .chart import plan_chart
    j = journal or Journal()
    chart = chart or plan_chart
    todo = due(j, now, limit)
    ok = err = 0
    t0 = time.time()
    for p in todo:
        if budget_s is not None and time.time() - t0 > budget_s:  # the rest waits for the next run
            break
        try:
            ch = chart(p)
        except Exception as e:  # a feed that won't load: record why, don't retry forever
            ch = {"error": f"Couldn't load the price history ({type(e).__name__})."}
        data, error = (None, str(ch["error"])[:200]) if ch.get("error") else (pack(ch), None)
        with j.conn() as c:
            c.execute("INSERT OR IGNORE INTO trade_snapshots (plan_id, settled_utc, setup_id, market, direction, realised_r, exit_reason, "
                      "data, error) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                      (int(p["id"]), int(p.get("exit_utc") or p.get("settled_utc") or p["created_utc"]), p.get("setup_id"), p.get("market"),
                       p.get("direction"), float(p["realised_r"]), p.get("exit_reason"), data, error))
        ok, err = ok + (data is not None), err + (data is None)
    pruned = prune(j, now)
    log(f"trade snapshots: {ok} drawn, {err} couldn't be drawn, {pruned} older than {KEEP_DAYS} days removed")
    return {"drawn": ok, "failed": err, "pruned": pruned}


def prune(journal, now: float | None = None) -> int:
    cut = int((now or time.time()) - KEEP_DAYS * 86400)
    with journal.conn() as c:
        _ensure(c)
        n = int(dict(c.execute("SELECT COUNT(*) AS n FROM trade_snapshots WHERE settled_utc < ?", (cut,)).fetchone())["n"])
        if n:
            c.execute("DELETE FROM trade_snapshots WHERE settled_utc < ?", (cut,))
    return n


def strategy_of(setup_id: str | None) -> str:
    """'live.S43.bias' -> 'S43', 'fwd.X1701.cfd_proxies' -> 'X1701', 'res.E20...' -> 'E20', else the setup id."""
    parts = str(setup_id or "").split(".")
    return parts[1] if len(parts) > 1 and parts[0] in ("live", "fwd", "res", "short", "best", "cal", "rb", "uict", "alert", "lib") else (setup_id or "?")


def gallery(journal=None, strategy: str | None = None, outcome: str | None = None, limit: int = 24, offset: int = 0) -> dict:
    """Snapshots newest first, filtered by strategy (as strategy_of) and outcome ('win' / 'loss'), plus every strategy's counts."""
    from . import Journal
    j = journal or Journal()
    with j.conn() as c:
        _ensure(c)
        meta = [dict(r) for r in c.execute("SELECT plan_id, settled_utc, setup_id, market, direction, realised_r, exit_reason "
                                           "FROM trade_snapshots WHERE data IS NOT NULL ORDER BY settled_utc DESC, plan_id DESC").fetchall()]
    counts: dict = {}
    for m in meta:
        s = counts.setdefault(strategy_of(m["setup_id"]), {"strategy": strategy_of(m["setup_id"]), "trades": 0, "won": 0})
        s["trades"] += 1
        s["won"] += m["realised_r"] > 0
    sel = [m for m in meta if (not strategy or strategy_of(m["setup_id"]) == strategy)
           and (outcome not in ("win", "loss") or (m["realised_r"] > 0) == (outcome == "win"))]
    page = sel[offset: offset + max(1, min(int(limit), 48))]
    if page:
        with j.conn() as c:
            q = ",".join("?" * len(page))
            data = {int(dict(r)["plan_id"]): dict(r)["data"] for r in
                    c.execute(f"SELECT plan_id, data FROM trade_snapshots WHERE plan_id IN ({q})", tuple(m["plan_id"] for m in page)).fetchall()}
        for m in page:
            m["chart"] = unpack(data[int(m["plan_id"])])
            m["strategy"] = strategy_of(m["setup_id"])
    return {"total": len(sel), "offset": offset, "items": page,
            "strategies": sorted(counts.values(), key=lambda s: -s["trades"]),
            "note": ("Every settled, filled virtual trade the system logged (not your own trades), drawn on the bars it was settled on and "
                     f"frozen when captured. Kept {KEEP_DAYS} days. Pictures of past trades show what happened; they are not evidence that a "
                     "strategy works: judge that from the trade counts and intervals in 'What's working'.")}
