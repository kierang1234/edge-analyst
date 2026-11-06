"""data/altdata.db (SQLite, gitignored): one table per feed, plus a fetch log for the report."""
from __future__ import annotations

import sqlite3
import time
from pathlib import Path

import pandas as pd

DB_PATH = Path(__file__).resolve().parents[2] / "data" / "altdata.db"

TABLES = {
    # kind: economic | fomc | earnings. ts_utc: scheduled release time (UTC, ISO); date-only sources at 00:00
    "events": ("kind", "name", "ts_utc", "symbol", "source"),
    # one row per Form 4 non-derivative transaction in a universe stock
    "insider": ("accession", "trans_sk", "symbol", "filing_date", "trans_date", "owner", "owner_cik", "relationship",
                "title", "code", "acq_disp", "shares", "price", "value"),
    # one row per stock transaction line in a House periodic transaction report
    "congress": ("doc_id", "line", "member", "state_dst", "filing_date", "trans_date", "ticker", "type",
                 "amount_low", "amount_high", "asset_type", "owner"),
    # one row per federal contract transaction (obligation) >= the size floor, to a mapped universe company
    "contracts": ("txn_id", "symbol", "recipient", "agency", "action_date", "public_date", "amount", "award_id",
                  "description"),
}
KEYS = {"events": ("kind", "name", "ts_utc", "symbol"), "insider": ("accession", "trans_sk"),
        "congress": ("doc_id", "line"), "contracts": ("txn_id",)}


class AltStore:
    def __init__(self, path: Path | None = None):
        self.path = Path(path or DB_PATH)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as c:
            for t, cols in TABLES.items():
                c.execute(f"CREATE TABLE IF NOT EXISTS {t} ({', '.join(cols)}, PRIMARY KEY ({', '.join(KEYS[t])}))")
            c.execute("CREATE TABLE IF NOT EXISTS fetches (feed TEXT, item TEXT, fetched_at INTEGER, rows INTEGER, "
                      "error TEXT)")

    def _conn(self):
        return sqlite3.connect(self.path, timeout=60)

    def upsert(self, table: str, df: pd.DataFrame) -> int:
        if df is None or df.empty:
            return 0
        cols = TABLES[table]
        df = df.reindex(columns=cols)
        rows = [tuple(None if pd.isna(v) else v for v in r) for r in df.itertuples(index=False)]
        with self._conn() as c:
            c.executemany(f"INSERT OR REPLACE INTO {table} VALUES ({', '.join('?' * len(cols))})", rows)
        return len(rows)

    def replace_where(self, table: str, where: str, args: tuple, df: pd.DataFrame) -> int:
        with self._conn() as c:
            c.execute(f"DELETE FROM {table} WHERE {where}", args)
        return self.upsert(table, df)

    def load(self, table: str, where: str = "", args: tuple = ()) -> pd.DataFrame:
        with self._conn() as c:
            return pd.read_sql_query(f"SELECT * FROM {table} {('WHERE ' + where) if where else ''}", c, params=args)

    def log(self, feed: str, item: str, rows: int, error: str | None = None) -> None:
        with self._conn() as c:
            c.execute("INSERT INTO fetches VALUES (?, ?, ?, ?, ?)", (feed, item, int(time.time()), rows, error))

    def fetched(self, feed: str, item: str) -> bool:
        with self._conn() as c:
            r = c.execute("SELECT 1 FROM fetches WHERE feed=? AND item=? AND error IS NULL LIMIT 1", (feed, item)).fetchone()
        return r is not None

    def fetch_log(self) -> pd.DataFrame:
        with self._conn() as c:
            return pd.read_sql_query("SELECT * FROM fetches ORDER BY fetched_at", c)
