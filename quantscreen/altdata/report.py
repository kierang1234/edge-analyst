"""ALTDATA.md: what each public feed holds, its date range, when it was fetched, and its gaps."""
from __future__ import annotations

import time

import pandas as pd

from .store import AltStore

NOTES = {
    "events": "Scheduled releases: a risk filter, not a direction. CPI / jobs / PPI / JOLTS from bls.gov, GDP / PCE from "
              "bea.gov, retail sales / durable goods / housing starts from census.gov, FOMC decisions from federalreserve.gov "
              "(its calendar page covers the last ~5 years and the next year), earnings dates from Yahoo.",
    "insider": "SEC Form 4, open-market purchases (P) and sales (S) only. Public date = filing date. Mega-cap insiders "
               "rarely buy on the open market, so purchases are few.",
    "congress": "House periodic transaction reports, electronic filings only (scanned paper filings skipped; no Senate). "
                "Public date = filing date; members have up to 45 days to file. Amounts are ranges.",
    "contracts": "USAspending contract transactions of $10M or more. Public date = action date + 90 days (Defense) or "
                 "+ 5 days (other agencies), a conservative assumption: USAspending has no publication date.",
}
DATE_COL = {"events": "ts_utc", "insider": "filing_date", "congress": "filing_date", "contracts": "public_date"}


def write_report(store: AltStore, path) -> str:
    out = [f"# Alternative data ({time.strftime('%Y-%m-%d %H:%M')})", "",
           "Public information only. Nothing here is a trading signal: a pattern becomes one only after a pre-registered "
           "setup passes on it (`EVENTS.md`, `VALIDATION.md`). The stock list is today's Nasdaq-100 members (survivorship "
           "bias).", "", "| Feed | Rows | Public dates | Notes |", "|---|---|---|---|"]
    for t, note in NOTES.items():
        df = store.load(t)
        rng = "none"
        if len(df):
            d = pd.to_datetime(df[DATE_COL[t]], utc=True, errors="coerce")
            rng = f"{d.min():%Y-%m-%d} to {d.max():%Y-%m-%d}"
        out.append(f"| {t} | {len(df)} | {rng} | {note} |")
    log = store.fetch_log()
    if len(log):
        bad = log[log["error"].notna()]
        out += ["", "## Fetches", "", f"{len(log)} fetches logged, {len(bad)} failed."]
        if len(bad):
            out += ["", "| Feed | Item | Error |", "|---|---|---|"]
            for r in bad.tail(15).itertuples():
                out.append(f"| {r.feed} | {r.item} | {str(r.error)[:100]} |")
    ins = store.load("insider")
    if len(ins):
        p = ins[ins["code"] == "P"]
        out += ["", "## Insider open-market purchases by stock", "",
                ", ".join(f"{k} {v}" for k, v in p["symbol"].value_counts().items()) or "none"]
    cg = store.load("congress")
    if len(cg):
        top = cg["member"].value_counts().head(10)
        out += ["", "## Congress: most active filers in the universe stocks", "",
                ", ".join(f"{k} {v}" for k, v in top.items())]
    path.write_text("\n".join(out) + "\n")
    return "\n".join(out)
