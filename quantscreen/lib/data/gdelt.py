"""GDELT DOC 2.0 article search (no key). `public_utc` = GDELT's first-seen time (`seendate`), not the article's own
date, so a backtest uses an item only once GDELT had seen it. GDELT asks for at most one request every 5 seconds."""
from __future__ import annotations

import json
from urllib.parse import urlencode

import pandas as pd

from .base import check, http_get

URL = "https://api.gdeltproject.org/api/v2/doc/doc"


def url(query: str, start: pd.Timestamp, end: pd.Timestamp, maxrecords: int = 250) -> str:
    f = "%Y%m%d%H%M%S"
    return URL + "?" + urlencode({"query": query, "mode": "artlist", "format": "json", "maxrecords": maxrecords,
                                  "startdatetime": start.strftime(f), "enddatetime": end.strftime(f), "sort": "datedesc"})


def parse(raw: bytes) -> pd.DataFrame:
    try:
        arts = json.loads(raw or b"{}").get("articles", [])
    except json.JSONDecodeError:
        arts = []
    df = pd.DataFrame(arts)
    if df.empty:
        return pd.DataFrame(columns=["title", "url", "domain", "language", "public_utc"])
    df["public_utc"] = pd.to_datetime(df["seendate"], format="%Y%m%dT%H%M%SZ", utc=True)
    keep = ["title", "url", "domain", "language", "sourcecountry", "public_utc"]
    return check(df[[c for c in keep if c in df.columns]])


def search(query: str, start, end, get=None) -> pd.DataFrame:
    get = get or (lambda u: http_get(u, gap=5.5))
    return parse(get(url(query, pd.Timestamp(start), pd.Timestamp(end))))
