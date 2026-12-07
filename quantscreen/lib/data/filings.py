"""SEC 8-K filings by acceptance time (data.sec.gov submissions API; needs QS_CONTACT_EMAIL, sent to sec.gov only).

`public_utc` = EDGAR's acceptanceDateTime, which is true UTC (checked 7 Dec 2026 against a filing index page: 21:30:40Z
shown there as 16:30:40 Eastern). Items are the 8-K item numbers (2.02 results, 7.01 Reg FD, 8.01 other events, 1.01
material agreement, 5.02 officer changes ...). Catalyst type is derived from items only; "guidance raised" isn't in them."""
from __future__ import annotations

import json

import pandas as pd

from .base import check, http_get

SUB = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
ITEM_TYPE = {"2.02": "results", "1.01": "agreement", "2.01": "acquisition", "5.02": "officers", "7.01": "reg_fd",
             "8.01": "other_event", "1.03": "bankruptcy", "2.05": "restructuring", "2.06": "impairment", "3.01": "delisting",
             "4.02": "restatement", "5.07": "vote"}


def _rows(block: dict, sym: str, forms) -> list:
    out = []
    n = len(block.get("form", []))
    items = block.get("items") or [""] * n
    for k in range(n):
        if block["form"][k] in forms:
            out.append({"symbol": sym, "form": block["form"][k], "accepted": block["acceptanceDateTime"][k],
                        "items": items[k] or "", "accession": block["accessionNumber"][k]})
    return out


def catalyst_type(items: str) -> str:
    """The most specific item's type; 9.01 (exhibits) alone is 'other'."""
    for code in str(items).split(","):
        t = ITEM_TYPE.get(code.strip())
        if t:
            return t
    return "other"


def eight_k(sym: str, cik: int, get=None, forms=("8-K", "8-K/A"), older: bool = True) -> pd.DataFrame:
    get = get or (lambda u: http_get(u, gap=0.3))
    d = json.loads(get(SUB.format(cik=cik)))
    rows = _rows(d["filings"]["recent"], sym, forms)
    if older:
        for f in d["filings"].get("files", []):
            rows += _rows(json.loads(get("https://data.sec.gov/submissions/" + f["name"])), sym, forms)
    df = pd.DataFrame(rows, columns=["symbol", "form", "accepted", "items", "accession"]).drop_duplicates("accession")
    df["public_utc"] = pd.to_datetime(df["accepted"], utc=True)
    df["type"] = df["items"].map(catalyst_type)
    return check(df.drop(columns=["accepted"]))
