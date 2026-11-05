"""Copy the Mac's journal (data/journal.db) into the online database, once.

Idempotent: rows already there (same id) are skipped, so running it twice copies nothing new."""
from __future__ import annotations

from pathlib import Path

from .db import DB_PATH, Journal

TABLES = ("plans", "trades", "screenshots")


def migrate(src: Journal | None = None, dst: Journal | None = None) -> dict:
    src = src or Journal(DB_PATH)
    dst = dst or Journal()
    if dst.kind != "pg" and dst.path == src.path:
        raise RuntimeError("No online database set: add DATABASE_URL to .env first")
    out = {}
    for table in TABLES:
        with src.conn() as c:
            rows = [dict(r) for r in c.execute(f"SELECT * FROM {table} ORDER BY id").fetchall()]
        with dst.conn() as c:
            have = {int(dict(r)["id"]) for r in c.execute(f"SELECT id FROM {table}").fetchall()}
        new = [r for r in rows if int(r["id"]) not in have]
        if new:
            cols = list(new[0])
            sql = f"INSERT OR IGNORE INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})"
            with dst.conn() as c:
                c.executemany(sql, [tuple(r[k] for k in cols) for r in new])
                if dst.kind == "pg":  # keep the id sequence ahead of the copied ids
                    c.execute(f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), "
                              f"COALESCE((SELECT MAX(id) FROM {table}), 1))")
        out[table] = {"copied": len(new), "already_there": len(rows) - len(new)}
    return out
