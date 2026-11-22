"""Form 4 filings from EDGAR's daily index, so insider buys are known the day they are filed (the quarterly data sets in
insider.py arrive months later). Strategy S21 (day-trade insider buy) needs this to fire live.

For each business day: read edgar/daily-index/<year>/QTR<q>/form.<yyyymmdd>.idx, keep Form 4 / 4-A rows filed under a covered
issuer's CIK, fetch each filing's text and read its ownershipDocument XML. Rows go into the same `insider` table with the
same columns (trans_sk 'L<n>' marks a live row). The filing date is the date EDGAR lists, used exactly as the quarterly data.
Polite: SEC asks for a contact email in the User-Agent (QS_CONTACT_EMAIL, sec.gov only) and at most 10 requests a second;
this uses about 4."""
from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET

import pandas as pd

from . import http
from .insider import CODES, default_symbols
from .store import AltStore

TICKERS = "https://www.sec.gov/files/company_tickers.json"
INDEX = "https://www.sec.gov/Archives/edgar/daily-index/{y}/QTR{q}/form.{d}.idx"
DOC = "https://www.sec.gov/Archives/{path}"
GAP = 0.25


def issuer_ciks(symbols: set) -> dict:
    """CIK (int) -> ticker for the covered stocks (SEC's public ticker file)."""
    raw = json.loads(http.get(TICKERS, gap=GAP))
    out = {}
    for row in raw.values():
        t = str(row["ticker"]).upper().replace(".", "-")
        if t in symbols:
            out[int(row["cik_str"])] = t
    return out


def parse_index(text: str, ciks: dict) -> list:
    """[(cik, filing date, path)] for Form 4 / 4-A rows filed under a covered issuer."""
    out, body = [], False
    for ln in text.splitlines():
        if ln.startswith("-----"):
            body = True
            continue
        if not body or not ln.strip():
            continue
        parts = re.split(r"\s{2,}", ln.strip())
        if len(parts) < 5 or parts[0] not in ("4", "4/A"):
            continue
        try:
            cik = int(parts[-3])
        except ValueError:
            continue
        if cik in ciks:
            out.append((cik, pd.Timestamp(parts[-2]).strftime("%Y-%m-%d"), parts[-1]))
    return out


def _v(node, path):
    x = node.find(path) if node is not None else None
    return (x.text or "").strip() if x is not None and x.text else ""


def parse_filing(text: str, symbol: str, filing_date: str, accession: str) -> list:
    """Open-market purchase / sale rows (codes in insider.CODES) from one Form 4's ownershipDocument."""
    m = re.search(r"<ownershipDocument>.*?</ownershipDocument>", text, re.S)
    if not m:
        return []
    doc = ET.fromstring(m.group(0))
    own = doc.find("reportingOwner")
    rel = own.find("reportingOwnerRelationship") if own is not None else None
    flags = [k for k, tag in (("Director", "isDirector"), ("Officer", "isOfficer"), ("TenPercentOwner", "isTenPercentOwner"), ("Other", "isOther"))
             if _v(rel, tag).lower() in ("1", "true")]
    rows = []
    for n, tr in enumerate(doc.findall("nonDerivativeTable/nonDerivativeTransaction")):
        code = _v(tr, "transactionCoding/transactionCode")
        if code not in CODES:
            continue
        sh = pd.to_numeric(_v(tr, "transactionAmounts/transactionShares/value"), errors="coerce")
        px = pd.to_numeric(_v(tr, "transactionAmounts/transactionPricePerShare/value"), errors="coerce")
        rows.append({"accession": accession, "trans_sk": f"L{n}", "symbol": symbol, "filing_date": filing_date,
                     "trans_date": _v(tr, "transactionDate/value")[:10], "owner": _v(own, "reportingOwnerId/rptOwnerName"),
                     "owner_cik": _v(own, "reportingOwnerId/rptOwnerCik"), "relationship": ",".join(flags),
                     "title": _v(rel, "officerTitle") or None, "code": code,
                     "acq_disp": _v(tr, "transactionAmounts/transactionAcquiredDisposedCode/value"),
                     "shares": sh, "price": px, "value": sh * px if pd.notna(sh) and pd.notna(px) else None})
    return rows


def update(days: int = 5, store: AltStore | None = None, today: pd.Timestamp | None = None, log=print) -> int:
    """Fetch the last `days` business days of Form 4 filings for the covered stocks. Skips filings already stored."""
    store = store or AltStore()
    ciks = issuer_ciks(default_symbols())
    have = set(store.load("insider", "filing_date >= ?", ((pd.Timestamp.now() - pd.Timedelta(days=days * 3)).strftime("%Y-%m-%d"),))["accession"])
    today = today if today is not None else pd.Timestamp.now(tz="America/New_York")
    today = (today.tz_localize(None) if today.tzinfo else today).normalize()
    n = 0
    for d in pd.bdate_range(end=today, periods=days):
        url = INDEX.format(y=d.year, q=(d.month - 1) // 3 + 1, d=d.strftime("%Y%m%d"))
        try:
            text = http.get(url, gap=GAP).decode("latin-1")
        except Exception as e:  # weekends / holidays / not published yet: 403 or 404
            log(f"  {d.date()} index: {str(e)[:60]}")
            continue
        rows = []
        for cik, fdate, path in parse_index(text, ciks):
            acc = path.rsplit("/", 1)[-1].replace(".txt", "")
            if acc in have:
                continue
            try:
                rows += parse_filing(http.get(DOC.format(path=path), gap=GAP).decode("latin-1"), ciks[cik], fdate, acc)
            except Exception as e:
                store.log("insider_live", acc, 0, str(e)[:200])
            have.add(acc)
        if rows:
            n += store.upsert("insider", pd.DataFrame(rows)) or len(rows)
        store.log("insider_live", str(d.date()), len(rows))
        log(f"  {d.date()}: {len(rows)} purchase/sale rows")
    return n


if __name__ == "__main__":  # python -m quantscreen.altdata.insider_live [days]
    import sys
    print(update(int(sys.argv[1]) if len(sys.argv) > 1 else 5), "rows")
