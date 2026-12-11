"""Journal storage: SQLite on the Mac by default, or Postgres when DATABASE_URL is set (an online
database the Mac and the website share). The connection string comes from the environment or the
gitignored .env file and is never printed or logged.

All SQL is written once in SQLite style ('?' placeholders, INSERT OR IGNORE); the Postgres adapter
translates it."""
from __future__ import annotations

import json
import os
import re
import sqlite3
import threading
import time
from pathlib import Path

DB_PATH = Path(__file__).resolve().parents[2] / "data" / "journal.db"

_PLANS = """
CREATE TABLE IF NOT EXISTS plans (
    id {pk},
    created_utc {int} NOT NULL,
    source TEXT NOT NULL,            -- scan / dashboard / invest / forward / ai / manual / import
    setup_id TEXT NOT NULL,
    market TEXT NOT NULL,
    price_feed TEXT,                 -- feed + shift used to settle on the plan's own price basis
    price_shift {real} DEFAULT 0,
    timeframe TEXT,
    horizon TEXT,
    settle_tf TEXT NOT NULL,         -- 15m or 1d: bars used to settle
    direction TEXT NOT NULL,         -- long / short
    entry_type TEXT NOT NULL,        -- market / stop / limit
    entry {real} NOT NULL, stop {real} NOT NULL, tp1 {real} NOT NULL, tp2 {real},
    cost_points {real} DEFAULT 0, cost_confirmed {int} DEFAULT 0,
    planned_r {real},
    trigger_window_bars {int} NOT NULL, max_hold_bars {int} NOT NULL,
    verdict TEXT,
    snapshot TEXT,
    taken {int} DEFAULT 0, off_system {int} DEFAULT 0, notes TEXT,
    confluences TEXT,                -- comma-separated checklist ticks (hand-entered trades)
    status TEXT DEFAULT 'open',
    triggered {int}, trigger_utc {int}, fill_price {real},
    exit_utc {int}, exit_price {real}, exit_reason TEXT,
    gross_r {real}, realised_r {real}, mfe_r {real}, mae_r {real}, session TEXT, settled_utc {int}
)"""
_TRADES = """
CREATE TABLE IF NOT EXISTS trades (
    id {pk},
    plan_id {int},
    source TEXT, broker TEXT, symbol TEXT, side TEXT, qty {real},
    open_utc {int}, open_price {real}, close_utc {int}, close_price {real},
    fees {real} DEFAULT 0, pnl {real}, stop {real}, r {real}, setup_id TEXT, notes TEXT,
    import_key TEXT UNIQUE
)"""
_SHOTS = """
CREATE TABLE IF NOT EXISTS screenshots (
    id {pk},
    plan_id {int}, created_utc {int}, mime TEXT, size {int}, width {int}, height {int}, caption TEXT,
    data {blob} NOT NULL
)"""
_INDEXES = ["CREATE INDEX IF NOT EXISTS plans_open ON plans(status, created_utc)",
            "CREATE INDEX IF NOT EXISTS shots_plan ON screenshots(plan_id)"]
TYPES = {
    "sqlite": {"pk": "INTEGER PRIMARY KEY AUTOINCREMENT", "int": "INTEGER", "real": "REAL", "blob": "BLOB"},
    "pg": {"pk": "BIGSERIAL PRIMARY KEY", "int": "BIGINT", "real": "DOUBLE PRECISION", "blob": "BYTEA"},
}
SNAPSHOT_MAX = 4000
_READY: set = set()          # databases whose schema this process has already set up
_READY_LOCK = threading.Lock()
SHOT_MAX_BYTES = 1_500_000


def database_url() -> str | None:
    from ..data.alpaca import load_dotenv  # minimal .env reader; values are never echoed
    load_dotenv()
    return os.environ.get("DATABASE_URL") or None


def to_pg(sql: str) -> str:
    """SQLite-style SQL -> Postgres: placeholders and INSERT OR IGNORE."""
    if re.match(r"\s*INSERT OR IGNORE INTO", sql, re.I):
        sql = re.sub(r"INSERT OR IGNORE INTO", "INSERT INTO", sql, count=1, flags=re.I) + " ON CONFLICT DO NOTHING"
    return sql.replace("%", "%%").replace("?", "%s")  # a literal % (LIKE patterns) must be doubled for psycopg


_POOL: dict = {}             # url -> [(connection, last used)]: reused because each new connection costs ~1 s
_POOL_LOCK = threading.Lock()
_POOL_IDLE_S = 120           # older idle connections are dropped (the database may have slept and closed them)
_POOL_MAX = 4


class DatabaseUnreachable(RuntimeError):
    """The online journal database can't be reached from this network right now."""


UNREACHABLE = ("Can't reach the online journal database from this network right now. Some networks (work, school, "
               "public Wi-Fi, some phone hotspots, VPNs) block its port, 5432: try another network. Nothing is lost: "
               "the journal is stored online and the website still has it.")
QUOTA = ("The online journal database has used up its hosting plan's limit and is refusing connections. Nothing is lost: "
         "the data is still stored there. It works again once the plan's limit resets or the journal moves to another host.")
_PG_DOWN: dict = {}          # url -> time before which we don't try again (so pages don't each wait for a timeout)
_PG_COOL_OFF_S = 60


def _pg_connect(url: str):
    import psycopg
    from psycopg.rows import dict_row
    if time.time() < _PG_DOWN.get(url, 0):
        raise DatabaseUnreachable(UNREACHABLE)
    try:
        # keepalives and timeouts: on a network that drops mid-query (seen in data/email.log as "SSL SYSCALL error: Operation
        # timed out"), a query otherwise hangs for minutes and an hourly email went out up to an hour late
        c = psycopg.connect(url, row_factory=dict_row, connect_timeout=6, keepalives=1, keepalives_idle=10, keepalives_interval=5,
                            keepalives_count=3, tcp_user_timeout=20000)  # no statement_timeout: the pooled endpoint rejects it
    except psycopg.OperationalError as e:
        if "password" in str(e).lower() or "authentication" in str(e).lower():
            raise
        _PG_DOWN[url] = time.time() + _PG_COOL_OFF_S
        if "quota" in str(e).lower():  # the host refuses because the plan's monthly limit is used up (Neon, 10 Dec 2026)
            raise DatabaseUnreachable(QUOTA) from None
        raise DatabaseUnreachable(UNREACHABLE) from None  # the driver's message names the host; keep it out of pages
    _PG_DOWN.pop(url, None)
    return c


def _pg_take(url: str):
    now = time.time()
    with _POOL_LOCK:
        idle = _POOL.setdefault(url, [])
        while idle:
            c, used = idle.pop()
            if not c.closed and not c.broken and now - used < _POOL_IDLE_S:
                return c
            try:
                c.close()
            except Exception:
                pass
    return _pg_connect(url)


def _pg_give(url: str, c) -> None:
    if c.closed or c.broken:
        return
    with _POOL_LOCK:
        idle = _POOL.setdefault(url, [])
        if len(idle) < _POOL_MAX:
            idle.append((c, time.time()))
            return
    c.close()


class _PgConn:
    """A psycopg connection that accepts SQLite-style SQL and returns dict rows."""

    def __init__(self, url: str):
        self.url = url
        self.c = _pg_take(url)
        self._used = False

    def execute(self, sql: str, params=()):
        first, self._used = not self._used, True
        try:
            cur = self.c.cursor()
            cur.execute(to_pg(sql), tuple(params))
            return cur
        except Exception as e:
            import psycopg
            if not (first and isinstance(e, psycopg.OperationalError)):
                if isinstance(e, psycopg.OperationalError):
                    _PG_DOWN[self.url] = time.time() + _PG_COOL_OFF_S  # the next callers fail fast instead of each waiting
                raise
            # a pooled connection the server had already closed: reconnect once and retry
            try:
                self.c.close()
            except Exception:
                pass
            self.c = _pg_connect(self.url)
            cur = self.c.cursor()
            cur.execute(to_pg(sql), tuple(params))
            return cur

    def executemany(self, sql: str, rows):
        cur = self.c.cursor()
        cur.executemany(to_pg(sql), rows)
        return cur

    def executescript(self, script: str):
        for stmt in [s for s in script.split(";") if s.strip()]:
            self.c.execute(stmt)

    def __enter__(self):
        return self

    def __exit__(self, et, ev, tb):
        try:
            (self.c.rollback if et else self.c.commit)()
        except Exception:
            self.c.close()
            raise
        _pg_give(self.url, self.c)


class _SqliteConn:
    def __init__(self, path: Path):
        self.c = sqlite3.connect(path, timeout=10)
        self.c.row_factory = sqlite3.Row

    def execute(self, sql, params=()):
        return self.c.execute(sql, params)

    def executemany(self, sql, rows):
        return self.c.executemany(sql, rows)

    def executescript(self, script):
        return self.c.executescript(script)

    def __enter__(self):
        return self

    def __exit__(self, et, ev, tb):
        (self.c.rollback if et else self.c.commit)()
        self.c.close()


class Journal:
    """Journal() uses the online database when DATABASE_URL is set, else data/journal.db.
    Journal(path) always uses that SQLite file (tests, migration source)."""

    def __init__(self, path: Path | str | None = None, url: str | None = None):
        self.url = None if path is not None else (url or database_url())
        self.kind = "pg" if self.url else "sqlite"
        self.path = Path(path) if path is not None else DB_PATH
        if self.kind == "sqlite":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_schema()

    def _ensure_schema(self) -> None:
        """Create tables once per process. Schema changes take table locks in Postgres, so running them on
        every Journal() from parallel threads (a scan) deadlocks."""
        key = self.url or str(self.path)
        with _READY_LOCK:
            if key in _READY:
                return
            t = TYPES[self.kind]
            with self.conn() as c:
                for ddl in (_PLANS, _TRADES, _SHOTS):
                    c.execute(ddl.format(**t))
                for ix in _INDEXES:
                    c.execute(ix)
                self._add_missing_columns(c)
            _READY.add(key)

    # columns added after the first release (Phase 7: link to the Decision Card, planned levels, mistake tags)
    EXTRA_COLUMNS = [("confluences", "TEXT"), ("card_id", "TEXT"), ("idea", "TEXT"), ("mistakes", "TEXT"),
                     ("planned_entry", "DOUBLE PRECISION"), ("planned_stop", "DOUBLE PRECISION"), ("planned_tp1", "DOUBLE PRECISION"),
                     # live paper setups (22-23 Nov 2026): flat by this time (the New York close); half off at tp1, the rest at tp2
                     ("exit_by_utc", "BIGINT"), ("scale_half", "BIGINT")]

    def _add_missing_columns(self, c) -> None:
        """Databases created before a column existed get it added (SQLite has no ADD COLUMN IF NOT EXISTS)."""
        if self.kind == "pg":
            have = {r["column_name"] for r in c.execute(
                "SELECT column_name FROM information_schema.columns WHERE table_name='plans'").fetchall()}
        else:
            have = {r[1] for r in c.execute("PRAGMA table_info(plans)").fetchall()}
        for col, typ in self.EXTRA_COLUMNS:
            if col not in have:
                c.execute(f"ALTER TABLE plans ADD COLUMN {col} {typ if self.kind == 'pg' else typ.replace('DOUBLE PRECISION', 'REAL')}")

    def conn(self):
        return _PgConn(self.url) if self.kind == "pg" else _SqliteConn(self.path)

    def describe(self) -> str:
        return "online database" if self.kind == "pg" else f"this computer ({self.path.name})"

    def _insert(self, table: str, f: dict, ignore: bool = False) -> int | None:
        cols = ", ".join(f)
        sql = f"INSERT {'OR IGNORE ' if ignore else ''}INTO {table} ({cols}) VALUES ({', '.join('?' * len(f))})"
        with self.conn() as c:
            if self.kind == "pg":
                cur = c.c.cursor()
                cur.execute(to_pg(sql) + " RETURNING id", tuple(f.values()))  # ignored conflicts return no row
                row = cur.fetchone()
                return int(row["id"]) if row else None
            cur = c.execute(sql, list(f.values()))
            return int(cur.lastrowid) if cur.rowcount else None

    def insert_plan(self, **f) -> int:
        snap = f.get("snapshot")
        if snap is not None and not isinstance(snap, str):
            snap = json.dumps(snap, default=str, separators=(",", ":"))
        f["snapshot"] = snap[:SNAPSHOT_MAX] if snap else None
        f.setdefault("created_utc", int(time.time()))
        return self._insert("plans", f)

    def update_plan(self, pid: int, **f) -> None:
        with self.conn() as c:
            c.execute(f"UPDATE plans SET {', '.join(k + '=?' for k in f)} WHERE id=?", [*f.values(), pid])

    def plans(self, where: str = "1=1", args: tuple = (), limit: int = 500, light: bool = False) -> list:
        """light: leave out the stored snapshot (most of the table's size), for summaries over thousands of plans."""
        with self.conn() as c:
            cols = "*"
            if light:
                cur = c.execute("SELECT * FROM plans LIMIT 0")
                cols = ", ".join(d[0] for d in cur.description if d[0] != "snapshot")
            return [dict(r) for r in c.execute(f"SELECT {cols} FROM plans WHERE {where} ORDER BY created_utc DESC LIMIT ?",
                                               (*args, limit)).fetchall()]

    def get(self, pid: int) -> dict | None:
        with self.conn() as c:
            r = c.execute("SELECT * FROM plans WHERE id=?", (pid,)).fetchone()
        return dict(r) if r else None

    def insert_trade(self, **f) -> int | None:
        return self._insert("trades", f, ignore=True)

    def trades(self, limit: int = 500) -> list:
        with self.conn() as c:
            return [dict(r) for r in c.execute("SELECT * FROM trades ORDER BY open_utc DESC LIMIT ?", (limit,)).fetchall()]

    # ---------------------------------------------------------------- screenshots
    def add_screenshot(self, plan_id: int, data: bytes, mime: str, width: int | None = None,
                       height: int | None = None, caption: str | None = None) -> int:
        if len(data) > SHOT_MAX_BYTES:
            raise ValueError(f"Screenshot too large ({len(data) // 1000} KB; max {SHOT_MAX_BYTES // 1000} KB)")
        if mime not in ("image/jpeg", "image/png", "image/webp"):
            raise ValueError("Screenshots must be JPEG, PNG or WebP")
        return self._insert("screenshots", {"plan_id": plan_id, "created_utc": int(time.time()), "mime": mime,
                                            "size": len(data), "width": width, "height": height,
                                            "caption": (caption or "")[:300], "data": data})

    def screenshots_for(self, plan_ids: list) -> dict:
        """plan_id -> [screenshot metadata] (no image bytes)."""
        if not plan_ids:
            return {}
        q = ",".join("?" * len(plan_ids))
        with self.conn() as c:
            rows = c.execute(f"SELECT id, plan_id, created_utc, mime, size, width, height, caption FROM screenshots "
                             f"WHERE plan_id IN ({q}) ORDER BY id", list(plan_ids)).fetchall()
        out: dict = {}
        for r in rows:
            out.setdefault(int(dict(r)["plan_id"]), []).append(dict(r))
        return out

    def screenshot(self, sid: int) -> dict | None:
        with self.conn() as c:
            r = c.execute("SELECT * FROM screenshots WHERE id=?", (sid,)).fetchone()
        if not r:
            return None
        r = dict(r)
        r["data"] = bytes(r["data"])
        return r

    def storage_used(self) -> dict:
        with self.conn() as c:
            r = dict(c.execute("SELECT COUNT(*) AS n, COALESCE(SUM(size), 0) AS bytes FROM screenshots").fetchone())
        return {"screenshots": int(r["n"]), "bytes": int(r["bytes"])}
