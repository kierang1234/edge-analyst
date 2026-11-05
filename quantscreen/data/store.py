"""Local SQLite store for bars: UTC timestamps (bar open, epoch seconds), session labels, and a
log of each fetch so the quality report can show what was dropped and when data was pulled."""
from __future__ import annotations

import sqlite3
import time
from pathlib import Path
from typing import Optional

import pandas as pd

from .base import BarProvider, weekly_from_daily
from .sessions import label_sessions

DB_PATH = Path(__file__).resolve().parents[2] / "data" / "bars.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS bars (
    provider TEXT NOT NULL, symbol TEXT NOT NULL, tf TEXT NOT NULL, ts_utc INTEGER NOT NULL,
    open REAL, high REAL, low REAL, close REAL, volume REAL, session TEXT,
    PRIMARY KEY (provider, symbol, tf, ts_utc)
);
CREATE TABLE IF NOT EXISTS fetches (
    provider TEXT, symbol TEXT, tf TEXT, fetched_at INTEGER, n_bars INTEGER,
    dropped_duplicates INTEGER, dropped_missing_close INTEGER, error TEXT
);
"""


class BarStore:
    def __init__(self, path: Path | str = DB_PATH):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as c:
            c.executescript(SCHEMA)

    def _conn(self):
        return sqlite3.connect(self.path)

    def write(self, provider: str, symbol: str, tf: str, df: pd.DataFrame) -> int:
        """Insert or replace bars (a re-fetched bar replaces the stored one, e.g. a bar that was
        still forming last time)."""
        if df.empty:
            return 0
        sess = label_sessions(df.index, tf)
        rows = [(provider, symbol.upper(), tf, int(ts.timestamp()), float(r.Open), float(r.High), float(r.Low),
                 float(r.Close), float(r.Volume), s) for ts, r, s in zip(df.index, df.itertuples(), sess)]
        with self._conn() as c:
            c.executemany("INSERT OR REPLACE INTO bars VALUES (?,?,?,?,?,?,?,?,?,?)", rows)
        return len(rows)

    def last_ts(self, provider: str, symbol: str, tf: str) -> Optional[pd.Timestamp]:
        with self._conn() as c:
            (v,) = c.execute("SELECT MAX(ts_utc) FROM bars WHERE provider=? AND symbol=? AND tf=?",
                             (provider, symbol.upper(), tf)).fetchone()
        return pd.Timestamp(v, unit="s", tz="UTC") if v is not None else None

    def load(self, symbol: str, tf: str, provider: str = "yahoo", start: Optional[pd.Timestamp] = None,
             end: Optional[pd.Timestamp] = None, sessions: Optional[tuple] = None) -> pd.DataFrame:
        q = "SELECT ts_utc, open, high, low, close, volume, session FROM bars WHERE provider=? AND symbol=? AND tf=?"
        args: list = [provider, symbol.upper(), tf]
        if start is not None:
            q += " AND ts_utc >= ?"
            args.append(int(start.timestamp()))
        if end is not None:
            q += " AND ts_utc <= ?"
            args.append(int(end.timestamp()))
        with self._conn() as c:
            df = pd.read_sql_query(q + " ORDER BY ts_utc", c, params=args)
        df.index = pd.DatetimeIndex(pd.to_datetime(df.pop("ts_utc"), unit="s", utc=True))
        df = df.rename(columns={"open": "Open", "high": "High", "low": "Low", "close": "Close", "volume": "Volume",
                                "session": "Session"})
        df["Session"] = label_sessions(df.index, tf)  # recomputed: labels improve without re-downloading
        if sessions:
            df = df[df["Session"].isin(sessions)]
        return df

    def update(self, symbol: str, tf: str, provider: BarProvider) -> int:
        """Fetch what's missing and store it. Weekly bars are rebuilt from the stored daily bars."""
        if tf == "1w":
            daily = self.load(symbol, "1d", provider.name)
            weekly = weekly_from_daily(daily)
            now = pd.Timestamp.now(tz="America/New_York")
            week_done = now.dayofweek >= 5 or (now.dayofweek == 4 and now.hour >= 17)
            if len(weekly) and not week_done and \
                    weekly.index[-1].tz_convert(None).to_period("W-FRI") == now.tz_localize(None).to_period("W-FRI"):
                weekly = weekly.iloc[:-1]  # this week isn't finished
            with self._conn() as c:  # weekly bars are fully rebuilt each time
                c.execute("DELETE FROM bars WHERE provider=? AND symbol=? AND tf='1w'", (provider.name, symbol.upper()))
            return self.write(provider.name, symbol, "1w", weekly)
        last = self.last_ts(provider.name, symbol, tf)
        start = last - pd.Timedelta(days=3) if last is not None else None  # overlap re-fetches unfinished bars
        try:
            df = provider.bars(symbol, tf, start=start)
        except Exception as e:
            self._log(provider.name, symbol, tf, 0, {}, f"{type(e).__name__}: {str(e)[:150]}")
            raise
        n = self.write(provider.name, symbol, tf, df)
        self._log(provider.name, symbol, tf, n, df.attrs, None)
        return n

    def _log(self, provider, symbol, tf, n, attrs, error):
        with self._conn() as c:
            c.execute("INSERT INTO fetches VALUES (?,?,?,?,?,?,?,?)",
                      (provider, symbol.upper(), tf, int(time.time()), n, attrs.get("dropped_duplicates", 0),
                       attrs.get("dropped_missing_close", 0), error))

    def fetch_log(self, provider: str, symbol: str, tf: str) -> dict:
        with self._conn() as c:
            row = c.execute("SELECT fetched_at, n_bars, dropped_duplicates, dropped_missing_close, error FROM fetches "
                            "WHERE provider=? AND symbol=? AND tf=? ORDER BY fetched_at DESC LIMIT 1",
                            (provider, symbol.upper(), tf)).fetchone()
        keys = ("fetched_at", "n_bars", "dropped_duplicates", "dropped_missing_close", "error")
        return dict(zip(keys, row)) if row else {}

    def inventory(self) -> pd.DataFrame:
        with self._conn() as c:
            return pd.read_sql_query("SELECT provider, symbol, tf, COUNT(*) n, MIN(ts_utc) first, MAX(ts_utc) last "
                                     "FROM bars GROUP BY provider, symbol, tf", c)
