"""Journal schema and storage (SQLite)."""
from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

DB_PATH = Path(__file__).resolve().parents[2] / "data" / "journal.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS plans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_utc INTEGER NOT NULL,
    source TEXT NOT NULL,            -- scan / dashboard / invest / manual / import
    setup_id TEXT NOT NULL,          -- e.g. scan.week.breakout, dash.pullback, invest.levels, manual
    market TEXT NOT NULL,
    price_feed TEXT,                 -- feed + shift used to settle on the plan's own price basis
    price_shift REAL DEFAULT 0,
    timeframe TEXT,                  -- chart the plan came from
    horizon TEXT,
    settle_tf TEXT NOT NULL,         -- 15m or 1d: bars used to settle
    direction TEXT NOT NULL,         -- long / short
    entry_type TEXT NOT NULL,        -- market / stop / limit
    entry REAL NOT NULL, stop REAL NOT NULL, tp1 REAL NOT NULL, tp2 REAL,
    cost_points REAL DEFAULT 0, cost_confirmed INTEGER DEFAULT 0,
    planned_r REAL,                  -- TP1 in R after cost
    trigger_window_bars INTEGER NOT NULL, max_hold_bars INTEGER NOT NULL,
    verdict TEXT,                    -- what the system said at the time (LONG, WAIT, NO EDGE ...)
    snapshot TEXT,                   -- JSON: the data behind the plan
    taken INTEGER DEFAULT 0, off_system INTEGER DEFAULT 0, notes TEXT,
    status TEXT DEFAULT 'open',      -- open / settled
    triggered INTEGER, trigger_utc INTEGER, fill_price REAL,
    exit_utc INTEGER, exit_price REAL, exit_reason TEXT,   -- tp1 / stop / time / not_triggered / no_data / manual
    gross_r REAL, realised_r REAL, mfe_r REAL, mae_r REAL, session TEXT, settled_utc INTEGER
);
CREATE INDEX IF NOT EXISTS plans_open ON plans(status, created_utc);
CREATE TABLE IF NOT EXISTS trades (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    plan_id INTEGER REFERENCES plans(id),
    source TEXT, broker TEXT, symbol TEXT, side TEXT, qty REAL,
    open_utc INTEGER, open_price REAL, close_utc INTEGER, close_price REAL,
    fees REAL DEFAULT 0, pnl REAL, stop REAL, r REAL, setup_id TEXT, notes TEXT,
    import_key TEXT UNIQUE           -- stops the same imported row being added twice
);
"""
SNAPSHOT_MAX = 4000


class Journal:
    def __init__(self, path: Path | str = DB_PATH):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.conn() as c:
            c.executescript(SCHEMA)

    def conn(self):
        c = sqlite3.connect(self.path, timeout=10)
        c.row_factory = sqlite3.Row
        return c

    def insert_plan(self, **f) -> int:
        snap = f.get("snapshot")
        if snap is not None and not isinstance(snap, str):
            snap = json.dumps(snap, default=str, separators=(",", ":"))
        f["snapshot"] = snap[:SNAPSHOT_MAX] if snap else None
        f.setdefault("created_utc", int(time.time()))
        cols = ", ".join(f)
        with self.conn() as c:
            cur = c.execute(f"INSERT INTO plans ({cols}) VALUES ({', '.join('?' * len(f))})", list(f.values()))
            return int(cur.lastrowid)

    def update_plan(self, pid: int, **f) -> None:
        with self.conn() as c:
            c.execute(f"UPDATE plans SET {', '.join(k + '=?' for k in f)} WHERE id=?", [*f.values(), pid])

    def plans(self, where: str = "1=1", args: tuple = (), limit: int = 500) -> list:
        with self.conn() as c:
            return [dict(r) for r in c.execute(f"SELECT * FROM plans WHERE {where} ORDER BY created_utc DESC LIMIT ?",
                                               (*args, limit))]

    def get(self, pid: int) -> dict | None:
        with self.conn() as c:
            r = c.execute("SELECT * FROM plans WHERE id=?", (pid,)).fetchone()
        return dict(r) if r else None

    def insert_trade(self, **f) -> int | None:
        cols = ", ".join(f)
        with self.conn() as c:
            cur = c.execute(f"INSERT OR IGNORE INTO trades ({cols}) VALUES ({', '.join('?' * len(f))})", list(f.values()))
            return int(cur.lastrowid) if cur.rowcount else None

    def trades(self, limit: int = 500) -> list:
        with self.conn() as c:
            return [dict(r) for r in c.execute("SELECT * FROM trades ORDER BY open_utc DESC LIMIT ?", (limit,))]
