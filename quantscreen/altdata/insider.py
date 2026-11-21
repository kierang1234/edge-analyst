"""SEC Form 4 insider transactions from the SEC's quarterly "Insider Transactions Data Sets" (2006 on).

Kept: non-derivative transactions in universe stocks with code P (open-market purchase) or S (open-market
sale). The public date is the FILING_DATE (Form 4 is due within 2 business days of the trade); the trade
date is kept too but must never be used as the entry date (look-ahead)."""
from __future__ import annotations

import io
import re
import zipfile

import pandas as pd

from . import http
from .store import AltStore

INDEX_URL = "https://www.sec.gov/data-research/sec-markets-data/insider-transactions-data-sets"
CODES = ("P", "S")


def quarter_links(html: str) -> dict:
    """{'2016q1': absolute url, ...}"""
    out = {}
    for href in re.findall(r'href="([^"]*?(\d{4}q[1-4])_form345\.zip)"', html):
        url = href[0] if href[0].startswith("http") else "https://www.sec.gov" + href[0]
        out[href[1]] = url
    return out


def _tsv(z: zipfile.ZipFile, name: str, cols: list) -> pd.DataFrame:
    member = next(n for n in z.namelist() if n.upper().endswith(name))
    with z.open(member) as fh:
        return pd.read_csv(fh, sep="\t", usecols=lambda c: c in cols, dtype=str, quoting=3, on_bad_lines="skip")


def parse_quarter(raw: bytes, symbols: set) -> pd.DataFrame:
    z = zipfile.ZipFile(io.BytesIO(raw))
    sub = _tsv(z, "SUBMISSION.TSV", ["ACCESSION_NUMBER", "FILING_DATE", "DOCUMENT_TYPE", "ISSUERTRADINGSYMBOL"])
    sub["symbol"] = sub["ISSUERTRADINGSYMBOL"].fillna("").str.strip().str.upper()
    sub = sub[sub["symbol"].isin(symbols) & sub["DOCUMENT_TYPE"].isin(["4", "4/A"])]
    if sub.empty:
        return pd.DataFrame()
    tr = _tsv(z, "NONDERIV_TRANS.TSV", ["ACCESSION_NUMBER", "NONDERIV_TRANS_SK", "TRANS_DATE", "TRANS_CODE",
                                         "TRANS_SHARES", "TRANS_PRICEPERSHARE", "TRANS_ACQUIRED_DISP_CD"])
    tr = tr[tr["ACCESSION_NUMBER"].isin(sub["ACCESSION_NUMBER"]) & tr["TRANS_CODE"].isin(CODES)]
    own = _tsv(z, "REPORTINGOWNER.TSV", ["ACCESSION_NUMBER", "RPTOWNERCIK", "RPTOWNERNAME", "RPTOWNER_RELATIONSHIP",
                                          "RPTOWNER_TITLE"])
    own = own.drop_duplicates("ACCESSION_NUMBER")  # joint filers: the first named owner
    df = tr.merge(sub, on="ACCESSION_NUMBER").merge(own, on="ACCESSION_NUMBER", how="left")
    if df.empty:
        return pd.DataFrame()
    shares = pd.to_numeric(df["TRANS_SHARES"], errors="coerce")
    price = pd.to_numeric(df["TRANS_PRICEPERSHARE"], errors="coerce")
    return pd.DataFrame({
        "accession": df["ACCESSION_NUMBER"], "trans_sk": df["NONDERIV_TRANS_SK"], "symbol": df["symbol"],
        "filing_date": pd.to_datetime(df["FILING_DATE"], format="%d-%b-%Y", errors="coerce").dt.strftime("%Y-%m-%d"),
        "trans_date": pd.to_datetime(df["TRANS_DATE"], format="%d-%b-%Y", errors="coerce").dt.strftime("%Y-%m-%d"),
        "owner": df["RPTOWNERNAME"], "owner_cik": df["RPTOWNERCIK"], "relationship": df["RPTOWNER_RELATIONSHIP"],
        "title": df["RPTOWNER_TITLE"], "code": df["TRANS_CODE"], "acq_disp": df["TRANS_ACQUIRED_DISP_CD"],
        "shares": shares, "price": price, "value": shares * price})


def default_symbols() -> set:
    """The 30 Nasdaq-100 stocks plus, from 21 Nov 2026, the frozen large-US list of the pooled forward tests."""
    from ..data.sp500 import US_LARGE
    from ..data.universe import NASDAQ100_LIQUID
    syms = set(NASDAQ100_LIQUID)
    if US_LARGE.exists():
        syms |= set(pd.read_csv(US_LARGE)["ticker"])
    return syms


def update(store: AltStore | None = None, since: str = "2006q1", symbols: list | None = None, refresh_last: int = 1,
           reread: bool = False) -> dict:
    """Download each quarter once (the newest `refresh_last` quarters are re-read, as SEC updates them).
    reread: read every quarter again once (logged as "wide <quarter>") for a wider symbol list; rows are keyed, so no duplicates."""
    store = store or AltStore()
    syms = set(symbols) if symbols else default_symbols()
    links = {q: u for q, u in quarter_links(http.get(INDEX_URL).decode("utf-8", "replace")).items() if q >= since}
    newest = sorted(links)[-refresh_last:] if refresh_last else []
    out = {}
    for q in sorted(links):
        tag = f"wide {q}"
        if reread:
            if store.fetched("insider", tag):
                continue
        elif (store.fetched("insider", q) or store.fetched("insider", tag)) and q not in newest:
            continue
        try:
            raw = http.get(links[q], gap=0.5, timeout=300)
            df = parse_quarter(raw, syms)
            n = store.upsert("insider", df)
            store.log("insider", tag if reread else q, n)
            out[q] = n
            print(f"insider {q}: {n} rows", flush=True)
        except Exception as e:
            store.log("insider", q, 0, str(e)[:200])
            out[q] = f"FAILED: {str(e)[:120]}"
            print(f"insider {q}: FAILED {str(e)[:120]}", flush=True)
    return out
