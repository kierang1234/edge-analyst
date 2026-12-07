"""CFTC Commitments of Traders, legacy futures-only report (no key).

Positions are as of Tuesday; the report is released Friday 15:30 New York (the next business day when Friday is a federal
holiday). Releases were delayed for weeks in the government shutdowns below: reports dated inside those windows (plus the
catch-up weeks after) are flagged `public_uncertain` and must not be used by a backtest."""
from __future__ import annotations

import io
import zipfile

import pandas as pd

from .base import check, et_time, http_get, roll_business

HIST = "https://www.cftc.gov/files/dea/history/deacot1986_2016.zip"
YEAR = "https://www.cftc.gov/files/dea/history/deacot{year}.zip"
# CFTC contract market codes for the library's markets (legacy report).
CODES = {"OIL": "067651", "NATGAS": "023651", "GOLD": "088691", "SILVER": "084691", "COPPER": "085692",
         "CORN": "002602", "WHEAT": "001602", "SOYBEAN": "005602", "US500": "13874A", "US100": "209742",
         "US30": "124603", "US2000": "239742"}
# Shutdowns that delayed COT releases; as-of dates from the start until 8 weeks after the end are flagged.
SHUTDOWNS = [("2013-10-01", "2013-10-17"), ("2018-12-22", "2019-01-25"), ("2025-10-01", "2025-11-12")]
CATCH_UP = pd.Timedelta(weeks=8)

COLS = {"Market and Exchange Names": "market_name", "As of Date in Form YYYY-MM-DD": "as_of",
        "CFTC Contract Market Code": "code", "Open Interest (All)": "open_interest",
        "Noncommercial Positions-Long (All)": "spec_long", "Noncommercial Positions-Short (All)": "spec_short",
        "Commercial Positions-Long (All)": "comm_long", "Commercial Positions-Short (All)": "comm_short"}


def parse(raw: bytes) -> pd.DataFrame:
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        name = next(n for n in z.namelist() if n.lower().endswith(".txt"))
        df = pd.read_csv(z.open(name), low_memory=False)
    df.columns = [c.strip() for c in df.columns]
    df = df[list(COLS)].rename(columns=COLS)
    df["code"] = df["code"].astype(str).str.strip()
    df["as_of"] = pd.to_datetime(df["as_of"])
    rel = roll_business(df["as_of"] + pd.Timedelta(days=3))
    df["public_utc"] = et_time(rel, "15:30").array
    unc = pd.Series(False, index=df.index)
    for a, b in SHUTDOWNS:
        unc |= (df["as_of"] >= pd.Timestamp(a) - pd.Timedelta(days=7)) & (df["as_of"] <= pd.Timestamp(b) + CATCH_UP)
    df["public_uncertain"] = unc.values
    df["spec_net"] = df["spec_long"] - df["spec_short"]
    return check(df)


def history(years: list[int], get=None) -> pd.DataFrame:
    get = get or (lambda u: http_get(u, cache="lib_cot_" + u.rsplit("/", 1)[1]))
    parts = []
    if any(y <= 2016 for y in years):
        parts.append(parse(get(HIST)))
    parts += [parse(get(YEAR.format(year=y))) for y in years if y > 2016]
    df = pd.concat(parts).drop_duplicates(["code", "as_of"])
    return check(df[df["as_of"].dt.year.isin(years)])


def for_market(df: pd.DataFrame, key: str) -> pd.DataFrame:
    return df[df["code"] == CODES[key.upper()]].sort_values("as_of").reset_index(drop=True)


def percentile(df: pd.DataFrame, years: int = 3) -> pd.Series:
    """Speculators' net position as a percentile (0-100) of its own previous `years` years of releases (past only)."""
    d = df.sort_values("as_of")
    out = []
    for i, r in enumerate(d.itertuples()):
        past = d.iloc[:i + 1]
        past = past[past["as_of"] > r.as_of - pd.DateOffset(years=years)]["spec_net"]
        out.append(float((past < r.spec_net).mean() * 100 + (past == r.spec_net).mean() * 50) if len(past) >= 52 * years * 0.8 else float("nan"))
    return pd.Series(out, index=d.index)
