"""QQQ's full trade tape (Alpaca SIP trades) reduced to 1-minute features: tick-rule buy / sell volume and $1M+ prints, regular session.

python -m research.lab.tape [--from 2024-01-02] [--to 2026-11-30] [--threads 3]
Stores data/tape.db (gitignored), one checkpoint per session, so it resumes. Rate: under 190 requests a minute (the free limit is 200).
Keys come from .env and are never printed."""
from __future__ import annotations

import argparse
import os
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from quantscreen.data.alpaca import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
DB = ROOT / "data" / "tape.db"
URL = "https://data.alpaca.markets/v2/stocks/{sym}/trades"
LARGE_USD = 1_000_000
_lock = threading.Lock()
_last = [0.0]
GAP = 60 / 185


def _wait():
    with _lock:
        d = _last[0] + GAP - time.time()
        if d > 0:
            time.sleep(d)
        _last[0] = time.time()


def schema(con):
    con.execute("""create table if not exists tape_min (sym text, minute text, buy real, sell real, large_buy real, large_sell real,
                   n integer, primary key (sym, minute))""")
    con.execute("create table if not exists tape_done (sym text, day text, trades integer, primary key (sym, day))")


def fetch_day(sym: str, day: pd.Timestamp, headers: dict) -> pd.DataFrame:
    ny = pd.Timestamp(day.date()).tz_localize("America/New_York")
    start, end = (ny + pd.Timedelta(minutes=570)).tz_convert("UTC"), (ny + pd.Timedelta(minutes=960)).tz_convert("UTC")
    rows, tok = [], None
    while True:
        p = {"start": start.strftime("%Y-%m-%dT%H:%M:%SZ"), "end": end.strftime("%Y-%m-%dT%H:%M:%SZ"), "limit": 10000, "feed": "sip"}
        if tok:
            p["page_token"] = tok
        for attempt in range(5):
            _wait()
            try:
                r = requests.get(URL.format(sym=sym), params=p, headers=headers, timeout=60)
            except requests.RequestException:
                time.sleep(5 * (attempt + 1))
                continue
            if r.status_code == 429:
                time.sleep(30)
                continue
            if r.status_code >= 500:
                time.sleep(10 * (attempt + 1))
                continue
            r.raise_for_status()
            break
        else:
            raise RuntimeError(f"{sym} {day.date()}: gave up")
        d = r.json()
        rows += [(t["t"], t["p"], t["s"]) for t in (d.get("trades") or [])]
        tok = d.get("next_page_token")
        if not tok:
            break
    return pd.DataFrame(rows, columns=["t", "p", "s"])


def features(tr: pd.DataFrame) -> pd.DataFrame:
    """Tick rule: up from the last different price = buy, down = sell, unchanged = the previous sign."""
    if tr.empty:
        return pd.DataFrame()
    tr = tr.sort_values("t", kind="stable")
    p = tr["p"].to_numpy(float)
    d = np.sign(np.diff(p, prepend=p[0]))
    sgn = pd.Series(np.where(d == 0, np.nan, d)).ffill().fillna(0).to_numpy()
    v = tr["s"].to_numpy(float)
    big = p * v >= LARGE_USD
    m = pd.to_datetime(tr["t"], utc=True, format="ISO8601").dt.floor("min").dt.strftime("%Y-%m-%dT%H:%M")
    f = pd.DataFrame({"minute": m.to_numpy(), "buy": np.where(sgn > 0, v, 0), "sell": np.where(sgn < 0, v, 0),
                      "large_buy": np.where(big & (sgn > 0), v, 0), "large_sell": np.where(big & (sgn < 0), v, 0), "n": 1})
    return f.groupby("minute", as_index=False).sum()


def load(sym: str = "QQQ") -> pd.DataFrame:
    con = sqlite3.connect(DB)
    df = pd.read_sql("select * from tape_min where sym = ?", con, params=(sym,))
    df["minute"] = pd.to_datetime(df["minute"], utc=True)
    return df.set_index("minute").sort_index()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sym", default="QQQ")
    ap.add_argument("--from", dest="start", default="2024-01-02")
    ap.add_argument("--to", dest="end", default="2026-11-30")
    ap.add_argument("--threads", type=int, default=3)
    a = ap.parse_args()
    load_dotenv()
    headers = {"APCA-API-KEY-ID": os.environ["APCA_API_KEY_ID"], "APCA-API-SECRET-KEY": os.environ["APCA_API_SECRET_KEY"]}
    from research.harness import data as D
    days = sorted(D.intraday(a.sym, "15m", "alpaca")["date"].unique())
    days = [pd.Timestamp(d) for d in days if pd.Timestamp(a.start) <= pd.Timestamp(d) <= pd.Timestamp(a.end)]
    con = sqlite3.connect(DB, check_same_thread=False)
    schema(con)
    done = {r[0] for r in con.execute("select day from tape_done where sym = ?", (a.sym,))}
    todo = [d for d in days if str(d.date()) not in done]
    print(f"{a.sym}: {len(days)} sessions, {len(todo)} to fetch", flush=True)
    wl = threading.Lock()

    def job(day):
        try:
            tr = fetch_day(a.sym, day, headers)
        except Exception as e:  # noqa: BLE001  (skipped; a later run retries the days not in tape_done)
            print(f"  {day.date()}: skipped ({type(e).__name__})", flush=True)
            return day, -1
        f = features(tr)
        with wl:
            if len(f):
                con.executemany("insert or replace into tape_min values (?,?,?,?,?,?,?)",
                                [(a.sym, r.minute, r.buy, r.sell, r.large_buy, r.large_sell, int(r.n)) for r in f.itertuples()])
            con.execute("insert or replace into tape_done values (?,?,?)", (a.sym, str(day.date()), len(tr)))
            con.commit()
        return day, len(tr)

    t0 = time.time()
    with ThreadPoolExecutor(a.threads) as ex:
        for k, (day, n) in enumerate(ex.map(job, todo), 1):
            if k % 10 == 0 or k == len(todo):
                print(f"{k}/{len(todo)} {day.date()} {n} trades, {(time.time() - t0) / 60:.0f} min", flush=True)


if __name__ == "__main__":
    main()
