"""FINRA daily short-sale volume (consolidated CNMS files, cdn.finra.org, public): one file a trading day from 2018. Keeps the lab's
stocks only. python -m research.lab.finra -> data/lab_finra_shvol.csv.gz (gitignored; resumes from what it has)."""
from __future__ import annotations

import io
import time
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "lab_finra_shvol.csv.gz"
URL = "https://cdn.finra.org/equity/regsho/daily/CNMSshvol{d}.txt"


def symbols() -> set:
    from research.harness import data as D
    return set(D.stocks()) | set(D.us_large())


def load() -> pd.DataFrame:
    df = pd.read_csv(OUT, parse_dates=["date"])
    return df


def main(start="2018-01-01", end="2026-11-30"):
    have = load() if OUT.exists() else pd.DataFrame(columns=["date", "symbol", "short", "total"])
    done = set(pd.to_datetime(have["date"]).dt.date) if len(have) else set()
    keep = symbols()
    rows, miss = [], 0
    for d in pd.bdate_range(start, end):
        if d.date() in done:
            continue
        time.sleep(0.25)
        try:
            r = requests.get(URL.format(d=d.strftime("%Y%m%d")), timeout=30, headers={"User-Agent": "EdgeAnalyst personal research script"})
        except requests.RequestException:
            miss += 1
            continue
        if r.status_code != 200:
            miss += 1  # holidays, and days before the files start
            continue
        t = pd.read_csv(io.StringIO(r.text), sep="|", dtype={"Symbol": str})
        t = t[t["Symbol"].isin(keep)]
        rows.append(pd.DataFrame({"date": d.date(), "symbol": t["Symbol"], "short": t["ShortVolume"], "total": t["TotalVolume"]}))
        if len(rows) % 100 == 0:
            print(f"  {d.date()}: {len(rows)} days fetched", flush=True)
            _save(have, rows)
    _save(have, rows)
    print(f"done; {miss} days without a file")


def _save(have, rows):
    if not rows:
        return
    df = pd.concat([have] + rows, ignore_index=True)
    df["date"] = pd.to_datetime(df["date"])
    df.drop_duplicates(["date", "symbol"]).sort_values(["date", "symbol"]).to_csv(OUT, index=False)


if __name__ == "__main__":
    main()
