"""How full the online journal is (11 Dec 2026: the journal moved to Aiven's free plan, 1 GB, after Neon's free limit stopped it).

`size()` reads the database's size and its biggest tables; `check()` runs hourly from live_scan.every_15 and pushes one warning a day
from 80% of the plan's storage (QS_DB_LIMIT_MB, default 1024), so it never fills up unnoticed."""
from __future__ import annotations

import os

WARN_PCT = 80


def limit_bytes() -> int:
    return int(float(os.environ.get("QS_DB_LIMIT_MB", "1024")) * 1024 * 1024)


def size(journal=None) -> dict | None:
    from . import Journal
    j = journal or Journal()
    if j.kind != "pg":
        return None
    with j.conn() as c:
        total = int(dict(c.execute("SELECT pg_database_size(current_database()) AS b").fetchone())["b"])
        rows = [dict(r) for r in c.execute(
            "SELECT relname AS t, pg_total_relation_size(relid) AS b FROM pg_catalog.pg_statio_user_tables ORDER BY 2 DESC LIMIT 5").fetchall()]
    lim = limit_bytes()
    return {"bytes": total, "mb": round(total / 1048576, 1), "limit_mb": round(lim / 1048576), "pct": round(100 * total / lim, 1),
            "biggest": [{"table": r["t"], "mb": round(int(r["b"]) / 1048576, 1)} for r in rows]}


def line(s: dict | None) -> str:
    if not s:
        return ""
    big = ", ".join(f"{b['table']} {b['mb']} MB" for b in s["biggest"][:3])
    return f"Journal storage: {s['mb']} MB of {s['limit_mb']} MB ({s['pct']}%); biggest: {big}."


def check(log=print, journal=None) -> dict | None:
    s = size(journal)
    if not s:
        return None
    log(line(s))
    if s["pct"] >= WARN_PCT:
        from datetime import datetime, timezone
        from ..notify.push import send_push
        send_push(f"Journal storage {s['pct']:.0f}% full", line(s) + " Prune old scan history or screenshots before it fills.", "/",
                  f"dbsize:{datetime.now(timezone.utc):%Y-%m-%d}")
    return s
