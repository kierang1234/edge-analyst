"""House of Representatives periodic transaction reports (STOCK Act), from the House Clerk.

The yearly index (financial-pdfs/<year>FD.zip) lists every filing; type P is a periodic transaction report.
Electronic PTRs (2013 on, DocID starting 2) are text PDFs and are parsed here; scanned paper filings are
counted but skipped (no OCR). Members have up to 45 days to report, so the PUBLIC date is the filing date,
never the trade date. Senate reports (efdsearch.senate.gov) need a terms-of-use click-through and are not
fetched."""
from __future__ import annotations

import io
import re
import zipfile
import xml.etree.ElementTree as ET

import pandas as pd

from . import http
from .store import AltStore

INDEX = "https://disclosures-clerk.house.gov/public_disc/financial-pdfs/{year}FD.zip"
PDF = "https://disclosures-clerk.house.gov/public_disc/ptr-pdfs/{year}/{doc}.pdf"
TYPES = {"P": "purchase", "S": "sale", "S (partial)": "sale (partial)", "E": "exchange"}
# "...Company (TICK) [ST] P 01/04/2016 01/15/2016 $15,001 - $50,000"; owner codes SP / JT / DC may come first
# older PDFs extract with scrambled capitals ("Apple Inc. (aaPl)"), so tickers / codes match in any case
LINE = re.compile(r"\((?P<tick>[A-Za-z][A-Za-z0-9.\-]{0,6})\)\s*(?:\[(?P<asset>[A-Za-z]{2})\]\s*)?"
                  r"(?P<type>S \(partial\)|P|S|E)\s+(?P<tdate>\d{1,2}/\d{1,2}/\d{4})\s*(?P<ndate>\d{1,2}/\d{1,2}/\d{4})\s*"
                  r"\$(?P<lo>[\d,]+)(?:\s*-\s*\$(?P<hi>[\d,]+)|\s*\+|)")


def parse_index(raw: bytes) -> pd.DataFrame:
    z = zipfile.ZipFile(io.BytesIO(raw))
    xml = z.read(next(n for n in z.namelist() if n.lower().endswith(".xml")))
    rows = []
    for m in ET.fromstring(xml.decode("utf-8-sig").encode()).iter("Member"):
        g = {c.tag: (c.text or "").strip() for c in m}
        if g.get("FilingType") != "P":
            continue
        rows.append({"doc_id": g.get("DocID"), "member": f"{g.get('First', '')} {g.get('Last', '')}".strip(),
                     "state_dst": g.get("StateDst"), "year": g.get("Year"),
                     "filing_date": pd.to_datetime(g.get("FilingDate"), format="%m/%d/%Y", errors="coerce")})
    # always the same columns, so a year with no reports (or a short index) can't break the caller
    return pd.DataFrame(rows, columns=["doc_id", "member", "state_dst", "year", "filing_date"])


def parse_ptr_text(text: str) -> list:
    t = re.sub(r"\s+", " ", text.replace("\x00", " "))
    out = []
    for k, m in enumerate(LINE.finditer(t)):
        lo = int(m.group("lo").replace(",", ""))
        hi = int(m.group("hi").replace(",", "")) if m.group("hi") else None
        before = t[max(0, m.start() - 120):m.start()]
        codes = re.findall(r"(?:^|[\s.,)])(SP|JT|DC)(?=[A-Z\s])", before, re.I)
        owner = codes[-1].upper() if codes else "self"
        out.append({"line": k, "ticker": m.group("tick").upper().replace(".", "-"), "type": TYPES[m.group("type")],
                    "trans_date": pd.to_datetime(m.group("tdate"), format="%m/%d/%Y", errors="coerce"),
                    "amount_low": lo, "amount_high": hi, "asset_type": (m.group("asset") or "").upper(), "owner": owner})
    return out


def _pdf_text(raw: bytes) -> str:
    from pypdf import PdfReader
    return " ".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(raw)).pages)


def default_symbols() -> set:
    """The 30 Nasdaq-100 stocks plus, from 21 Nov 2026, the frozen large-US list of the pooled forward tests."""
    from ..data.sp500 import US_LARGE
    from ..data.universe import NASDAQ100_LIQUID
    keep = set(["QQQ"] + NASDAQ100_LIQUID) | {"GOOG", "FB"}
    if US_LARGE.exists():
        keep |= set(pd.read_csv(US_LARGE)["ticker"])
    return keep


def update(store: AltStore | None = None, years: list | None = None, symbols: list | None = None, reread: bool = False) -> dict:
    """Fetch each year's index, then every electronic PTR not fetched before. Keeps universe tickers only.
    reread: parse every PTR again (once each, logged as "ptr-wide <doc>"), for a wider ticker list; rows are keyed by
    (doc_id, line), so nothing is duplicated."""
    store = store or AltStore()
    keep = (set(symbols) | {"GOOG", "FB"}) if symbols else default_symbols()
    years = years or list(range(2013, pd.Timestamp.now().year + 1))
    out = {}
    for y in years:
        try:
            idx = parse_index(http.get(INDEX.format(year=y)))  # re-read every time: new filings arrive daily
        except Exception as e:
            store.log("congress", f"index {y}", 0, str(e)[:200])
            out[y] = f"FAILED: {str(e)[:120]}"
            continue
        idx = idx.dropna(subset=["doc_id", "filing_date"])
        elec = idx[idx["doc_id"].astype(str).str.startswith("2")]
        n_rows = n_docs = 0
        for r in elec.itertuples():
            item = f"ptr-wide {r.doc_id}" if reread else f"ptr {r.doc_id}"
            if store.fetched("congress", item) or (not reread and store.fetched("congress", f"ptr-wide {r.doc_id}")):
                continue
            try:
                lines = parse_ptr_text(_pdf_text(http.get(PDF.format(year=r.year or y, doc=r.doc_id), gap=0.3)))
                rows = [dict(l, doc_id=r.doc_id, member=r.member, state_dst=r.state_dst,
                             filing_date=r.filing_date.strftime("%Y-%m-%d"), trans_date=l["trans_date"].strftime("%Y-%m-%d")
                             if pd.notna(l["trans_date"]) else None) for l in lines]
                rows = [x for x in rows if x["ticker"] in keep]
                for x in rows:
                    x["ticker"] = {"GOOG": "GOOGL", "FB": "META"}.get(x["ticker"], x["ticker"])
                n = store.upsert("congress", pd.DataFrame(rows))
                store.log("congress", item, n)
                n_rows += n
                n_docs += 1
            except Exception as e:
                store.log("congress", item, 0, str(e)[:200])
        store.log("congress", f"index {y}", len(idx))
        out[y] = {"ptrs": len(idx), "electronic": len(elec), "scanned_skipped": len(idx) - len(elec),
                  "new_parsed": n_docs, "universe_rows": n_rows}
        print(f"congress {y}: {out[y]}", flush=True)
    return out
