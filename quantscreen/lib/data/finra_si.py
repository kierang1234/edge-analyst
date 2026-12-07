"""FINRA consolidated short interest (exchange-listed and OTC, settlement dates from mid-2021), public API, no key.

FINRA publishes each settlement date's figures after the close on the 7th business day after settlement. `public_utc` =
settlement + 7 US business days, 18:00 New York. Percent of float needs share float history, which isn't free: only today's
float is available (Yahoo), so `pct_float` built from it is labelled as using today's float."""
from __future__ import annotations

import json

import pandas as pd

from .base import check, et_time, roll_business

URL = "https://api.finra.org/data/group/otcMarket/name/consolidatedShortInterest"


def _post(body: dict) -> bytes:
    import requests
    r = requests.post(URL, json=body, headers={"Accept": "application/json", "User-Agent": "EdgeAnalyst personal research script"},
                      timeout=60)
    r.raise_for_status()
    return r.content


def parse(raw: bytes) -> pd.DataFrame:
    rows = json.loads(raw or b"[]")
    df = pd.DataFrame(rows)
    if df.empty:
        return pd.DataFrame(columns=["symbol", "settlement", "short_qty", "avg_daily_volume", "days_to_cover", "public_utc"])
    df = df.rename(columns={"symbolCode": "symbol", "settlementDate": "settlement", "currentShortPositionQuantity": "short_qty",
                            "averageDailyVolumeQuantity": "avg_daily_volume", "daysToCoverQuantity": "days_to_cover"})
    df["settlement"] = pd.to_datetime(df["settlement"])
    df["public_utc"] = et_time(roll_business(df["settlement"], 7), "18:00").array
    keep = ["symbol", "settlement", "short_qty", "avg_daily_volume", "days_to_cover", "public_utc"]
    return check(df[[c for c in keep if c in df.columns]])


def symbol(sym: str, post=None, limit: int = 5000) -> pd.DataFrame:
    body = {"compareFilters": [{"compareType": "EQUAL", "fieldName": "symbolCode", "fieldValue": sym.upper()}], "limit": limit}
    return parse((post or _post)(body))
