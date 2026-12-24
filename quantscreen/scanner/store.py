"""Every alert the scanner makes, sent or not. The Mac's own file is written first; the online journal gets a copy, retried until it arrives."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pandas as pd

DB = Path(__file__).resolve().parents[2] / "data" / "scanner.db"
COLS = ("id", "day", "market", "side", "strategy", "tf", "rule", "state", "reason", "sent", "known_utc", "watch_utc", "entry_utc", "end_utc", "payload", "updated_utc")
TABLE = ("CREATE TABLE IF NOT EXISTS scanner_alerts (id TEXT PRIMARY KEY, day TEXT, market TEXT, side INTEGER, strategy TEXT, tf TEXT, rule TEXT, state TEXT, "
         "reason TEXT, sent INTEGER, known_utc TEXT, watch_utc TEXT, entry_utc TEXT, end_utc TEXT, payload TEXT, updated_utc TEXT)")
UPSERT = (f"INSERT INTO scanner_alerts ({', '.join(COLS)}) VALUES ({', '.join('?' * len(COLS))}) ON CONFLICT (id) DO UPDATE SET "
          + ", ".join(f"{c} = excluded.{c}" for c in COLS[1:]))


class AlertStore:
    def __init__(self, path=DB):
        self.db = sqlite3.connect(str(path), check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute(TABLE)
        self.db.execute("CREATE TABLE IF NOT EXISTS uncopied (id TEXT PRIMARY KEY)")
        self.db.commit()

    def save(self, a: dict) -> None:
        row = {**a, "sent": int(bool(a.get("sent"))), "payload": json.dumps(a.get("payload") or {}), "updated_utc": pd.Timestamp.now(tz="UTC").isoformat()}
        with self.db:
            self.db.execute(UPSERT, [row.get(c) for c in COLS])
            self.db.execute("INSERT OR IGNORE INTO uncopied VALUES (?)", (a["id"],))

    def rows(self, where: str = "1 = 1", args=()) -> list:
        return [{**dict(r), "payload": json.loads(r["payload"])} for r in self.db.execute(f"SELECT * FROM scanner_alerts WHERE {where} ORDER BY known_utc", args)]

    def copy_online(self, journal=None) -> int:
        """Copy what the online journal doesn't have yet. Raises if it can't be reached; the rows stay queued."""
        ids = [r[0] for r in self.db.execute("SELECT id FROM uncopied")]
        if not ids:
            return 0
        if journal is None:
            from ..journal import Journal
            journal = Journal()
        rows = [r for i in ids for r in self.db.execute("SELECT * FROM scanner_alerts WHERE id = ?", (i,))]
        with journal.conn() as c:
            c.execute(TABLE)
            for r in rows:
                c.execute(UPSERT, tuple(r[k] for k in COLS))
        with self.db:
            for r in rows:                                   # changed again meanwhile: stays queued
                self.db.execute("DELETE FROM uncopied WHERE id = ? AND (SELECT updated_utc FROM scanner_alerts WHERE id = ?) = ?", (r["id"], r["id"], r["updated_utc"]))
        return len(rows)
