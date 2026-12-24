"""Every alert the scanner makes, sent or not. The Mac's own file is written first; the online journal gets a copy, retried until it arrives."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

import pandas as pd

DB = Path(__file__).resolve().parents[2] / "data" / "scanner.db"
COLS = ("id", "day", "market", "side", "strategy", "tf", "rule", "state", "reason", "sent", "known_utc", "watch_utc", "entry_utc", "end_utc", "payload", "updated_utc", "code", "outcome", "r", "exit_utc", "result")
TABLE = ("CREATE TABLE IF NOT EXISTS scanner_alerts (id TEXT PRIMARY KEY, day TEXT, market TEXT, side INTEGER, strategy TEXT, tf TEXT, rule TEXT, state TEXT, "
         "reason TEXT, sent INTEGER, known_utc TEXT, watch_utc TEXT, entry_utc TEXT, end_utc TEXT, payload TEXT, updated_utc TEXT, code TEXT, outcome TEXT, r REAL, exit_utc TEXT, result TEXT)")
ADDED = {"code": "TEXT", "outcome": "TEXT", "r": "REAL", "exit_utc": "TEXT", "result": "TEXT"}      # stage 5 (24 Dec 2026)
UPSERT = (f"INSERT INTO scanner_alerts ({', '.join(COLS)}) VALUES ({', '.join('?' * len(COLS))}) ON CONFLICT (id) DO UPDATE SET "
          + ", ".join(f"{c} = excluded.{c}" for c in COLS[1:]))


def code(alert_id: str) -> str:
    """The short name an alert has in its links."""
    return hashlib.sha256(alert_id.encode()).hexdigest()[:12]


def parse(row) -> dict:
    d = dict(row)
    return {**d, "payload": json.loads(d["payload"] or "{}"), "result": json.loads(d.get("result") or "null")}


def ensure_online(journal) -> None:
    """The online table, with stage 5's columns added if it was made before them."""
    with journal.conn() as c:
        c.execute(TABLE)
    try:
        with journal.conn() as c:
            c.execute(f"SELECT {', '.join(ADDED)} FROM scanner_alerts LIMIT 1").fetchall()
    except Exception:  # noqa: BLE001  (each database has its own error for a missing column)
        for k, t in ADDED.items():
            with journal.conn() as c:
                c.execute(f"ALTER TABLE scanner_alerts ADD COLUMN {k} {t}")


class AlertStore:
    def __init__(self, path=DB):
        self.db = sqlite3.connect(str(path), check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute(TABLE)
        have = {r[1] for r in self.db.execute("PRAGMA table_info(scanner_alerts)")}
        for k, t in ADDED.items():
            if k not in have:
                self.db.execute(f"ALTER TABLE scanner_alerts ADD COLUMN {k} {t}")
        self.db.execute("CREATE TABLE IF NOT EXISTS uncopied (id TEXT PRIMARY KEY)")
        self.db.commit()

    def save(self, a: dict) -> None:
        row = {**a, "sent": int(bool(a.get("sent"))), "payload": json.dumps(a.get("payload") or {}), "code": code(a["id"]),
               "result": json.dumps(a["result"]) if a.get("result") else None, "updated_utc": pd.Timestamp.now(tz="UTC").isoformat()}
        with self.db:
            self.db.execute(UPSERT, [row.get(c) for c in COLS])
            self.db.execute("INSERT OR IGNORE INTO uncopied VALUES (?)", (a["id"],))

    def rows(self, where: str = "1 = 1", args=()) -> list:
        return [parse(r) for r in self.db.execute(f"SELECT * FROM scanner_alerts WHERE {where} ORDER BY known_utc", args)]

    def copy_online(self, journal=None) -> int:
        """Copy what the online journal doesn't have yet. Raises if it can't be reached; the rows stay queued."""
        ids = [r[0] for r in self.db.execute("SELECT id FROM uncopied")]
        if not ids:
            return 0
        if journal is None:
            from ..journal import Journal
            journal = Journal()
        rows = [r for i in ids for r in self.db.execute("SELECT * FROM scanner_alerts WHERE id = ?", (i,))]
        ensure_online(journal)
        with journal.conn() as c:
            for r in rows:
                c.execute(UPSERT, tuple(r[k] for k in COLS))
        with self.db:
            for r in rows:                                   # changed again meanwhile: stays queued
                self.db.execute("DELETE FROM uncopied WHERE id = ? AND (SELECT updated_utc FROM scanner_alerts WHERE id = ?) = ?", (r["id"], r["id"], r["updated_utc"]))
        return len(rows)
