"""Scheduled FOMC decision dates 2016 on, from federalreserve.gov: the historical pages (2016-2020) and the calendar already stored by
quantscreen.altdata (2021 on, scheduled meetings only). `python -m research.lab.fomc` writes research/lab/fomc_dates.csv (committed)."""
from __future__ import annotations

import re
import sqlite3
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).with_name("fomc_dates.csv")
MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"


def historical(year: int) -> list:
    html = requests.get(f"https://www.federalreserve.gov/monetarypolicy/fomchistorical{year}.htm", timeout=30,
                        headers={"User-Agent": "edge-analyst-research"}).text
    out = []
    # "March 15-16 Meeting - 2016" or "January 31-February 1 Meeting - 2017": the decision is the meeting's last day
    for mon, d1, mon2, d2 in re.findall(rf"({MONTHS}) ([0-9]{{1,2}})(?:-(?:({MONTHS}) )?([0-9]{{1,2}}))? Meeting - {year}", html):
        out.append(pd.Timestamp(f"{mon2 or mon} {d2 or d1} {year}").date())
    for _m1, m2, _d1, d2 in re.findall(rf"([A-Z][a-z]{{2}})/([A-Z][a-z]{{2}}) ([0-9]{{1,2}})-([0-9]{{1,2}}) Meeting - {year}", html):
        out.append(pd.Timestamp(f"{m2} {d2} {year}").date())  # "Jan/Feb 31-1 Meeting - 2017"
    return sorted(set(out))


def recent() -> list:
    con = sqlite3.connect(ROOT / "data" / "altdata.db")
    rows = con.execute("select ts_utc, name from events where kind='fomc' and name not like '%unscheduled%'").fetchall()
    return sorted({pd.Timestamp(ts).tz_convert("America/New_York").date() for ts, _ in rows})


def build() -> pd.DataFrame:
    days = [d for y in range(2016, 2021) for d in historical(y)] + [d for d in recent() if d.year >= 2021]
    return pd.DataFrame({"decision_date": sorted(set(days))})


def load() -> list:
    return [pd.Timestamp(d).date() for d in pd.read_csv(OUT)["decision_date"]]


if __name__ == "__main__":
    df = build()
    df.to_csv(OUT, index=False)
    print(len(df), "decisions", df["decision_date"].min(), "to", df["decision_date"].max())
