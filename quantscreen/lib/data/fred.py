"""FRED daily series by CSV (no key), e.g. DFII10 = 10-year TIPS real yield.

FRED dates a value by the day it describes; the Fed's H.15 publishes it the next business day around 16:15 New York.
`public_utc` = next US business day 16:30 New York, so a strategy can't use a yield before it was out."""
from __future__ import annotations

import io

import pandas as pd

from .base import check, et_time, http_get, roll_business

URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}"


def parse(raw: bytes, sid: str) -> pd.DataFrame:
    df = pd.read_csv(io.BytesIO(raw))
    date_col = df.columns[0]
    df = df.rename(columns={date_col: "date", sid: "value"})
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    df = df.dropna(subset=["value"])
    df["date"] = pd.to_datetime(df["date"])
    df["public_utc"] = et_time(roll_business(df["date"], 1), "16:30").array
    df["series"] = sid
    return check(df[["series", "date", "value", "public_utc"]])


def series(sid: str = "DFII10", get=None) -> pd.DataFrame:
    get = get or (lambda u: http_get(u))
    return parse(get(URL.format(sid=sid)), sid)
