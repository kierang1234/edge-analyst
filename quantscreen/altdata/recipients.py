"""Ticker -> USAspending recipient name for the frozen large-US list (validation/forward_contracts_us_large.json).

USAspending has no tickers, so each company is matched by name: the recipient name must start with the company's normalised
name. Built once from the S&P 500 list's company names (Wikipedia), plus the hand-written map in contracts.RECIPIENTS (which wins),
and frozen in backtests/universe/us_large_recipients.csv with the pre-registration. Known limits, by design:
- subsidiaries that contract under another name are missed (e.g. a parent whose unit bids under its own name);
- an unrelated recipient whose name starts the same way is wrongly counted;
- names too short to match safely (one word under 6 letters) are left out unless hand-mapped;
- the 12 Nasdaq-100 members outside the S&P 500 are left out unless hand-mapped below."""
from __future__ import annotations

import re

import pandas as pd

from ..data.n100_history import DIR, _clean
from ..data.sp500 import SYM, US_LARGE, yahoo_ticker

FILE = DIR / "us_large_recipients.csv"
SUFFIX = re.compile(r"\b(INCORPORATED|INC|CORPORATION|CORP|COMPANY|CO|PLC|LTD|LIMITED|N\.?V|S\.?A|AG|SE|LLC|LP|L\.?P|HOLDINGS?|GROUP|"
                    r"CLASS [A-C]|THE)\b\.?", re.I)
# hand map (wins over the derived name): Nasdaq-100-only members, and S&P names that are too short or are not the name used
# in federal contract records. search = USAspending search text; the recipient's normalised name must start with prefix.
EXTRA = {"RKLB": "ROCKET LAB", "ALNY": "ALNYLAM PHARMACEUTICALS", "RTX": "RAYTHEON", "IBM": "INTERNATIONAL BUSINESS MACHINES",
         "MMM": "3M", "FDX": "FEDERAL EXPRESS", "HPQ": "HP INC", "LLY": "ELI LILLY", "CI": "CIGNA", "SYY": "SYSCO",
         "LIN": "LINDE", "TSLA": "TESLA", "GE": "GENERAL ELECTRIC", "HON": "HONEYWELL", "T": "AT&T", "ETN": "EATON",
         "CSX": "CSX TRANSPORTATION", "IQV": "IQVIA", "KLAC": "KLA", "NUE": "NUCOR"}


def normalise(name: str) -> str:
    n = re.sub(r"\(.*?\)", " ", name.upper()).replace("&", " AND ").replace(".COM", "COM")
    n = SUFFIX.sub(" ", n)
    n = re.sub(r"[^A-Z0-9 \-]", " ", n)
    return re.sub(r"\s+", " ", n).strip()


def sp500_names(w: str) -> dict:
    start = w.index('id="constituents"')
    end = w.index("|}", start)
    out, cur = {}, None
    for ln in w[start:end].splitlines():
        if ln.startswith("|-"):
            cur = "sym"
            continue
        if cur == "sym" and ln.startswith("|"):
            m = SYM.search(ln)
            cur = yahoo_ticker(m.group(1)) if m else None
            continue
        if cur and cur != "sym" and ln.startswith("|"):
            out[cur] = _clean(ln.lstrip("|"))
            cur = None
    return out


def build(w: str) -> pd.DataFrame:
    from .contracts import RECIPIENTS
    names = sp500_names(w)
    rows = []
    for t in pd.read_csv(US_LARGE)["ticker"]:
        if t in RECIPIENTS:
            text, prefixes = RECIPIENTS[t]
            rows.append({"ticker": t, "company": names.get(t, ""), "search": text, "prefixes": "|".join(prefixes), "source": "hand",
                         "match": "raw"})
            continue
        if t in EXTRA:
            rows.append({"ticker": t, "company": names.get(t, EXTRA[t]), "search": EXTRA[t], "prefixes": normalise(EXTRA[t]),
                         "source": "hand", "match": "normalised"})
            continue
        n = normalise(names.get(t, ""))
        if not n or (" " not in n and len(n) < 6):
            rows.append({"ticker": t, "company": names.get(t, ""), "search": "", "prefixes": "", "source": "left out",
                         "match": ""})
            continue
        search = re.sub(r"\s+", " ", SUFFIX.sub(" ", re.sub(r"\(.*?\)", " ", names[t].upper())).replace(",", " ")).strip(" .")
        rows.append({"ticker": t, "company": names[t], "search": search, "prefixes": n, "source": "name", "match": "normalised"})
    return pd.DataFrame(rows)


def matches(recipient: str, prefixes: tuple, mode: str = "normalised") -> bool:
    """raw: the upper-case name starts with a prefix (the original hand map). normalised: the normalised name starts with a
    normalised prefix at a word boundary ("KLA" never matches "KLAUS")."""
    if mode == "raw":
        return recipient.upper().startswith(tuple(p for p in prefixes if p))
    n = normalise(recipient)
    return any(n == p or n.startswith(p + " ") for p in prefixes if p)


def load() -> dict:
    """ticker -> (search text, prefixes, match mode) for every mapped ticker in the frozen file."""
    if not FILE.exists():
        return {}
    df = pd.read_csv(FILE).fillna("")
    df = df[df["search"] != ""]
    return {r.ticker: (r.search, tuple(r.prefixes.split("|")), r.match) for r in df.itertuples()}
