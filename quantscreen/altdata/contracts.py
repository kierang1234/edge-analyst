"""Federal contract obligations to universe companies, from the USAspending.gov API (2007-10 on).

One row per contract transaction (a new award or a modification) of at least FLOOR dollars. Transaction
amounts are used, never an award's lifetime total (that includes later modifications: look-ahead).
USAspending gives the action date, not when the action became public. Contract data reaches FPDS within
about 3 business days, but Defense Department actions are published with a 90-day delay, so the public
date is set conservatively: action date + 90 days for DoD, + 5 days otherwise. For most of these
companies, federal contracts are a tiny share of revenue."""
from __future__ import annotations

import pandas as pd

from . import http
from .store import AltStore

URL = "https://api.usaspending.gov/api/v2/search/spending_by_transaction/"
FLOOR = 10_000_000
DOD_LAG_DAYS, CIVIL_LAG_DAYS = 90, 5
# ticker -> recipient search text, and the prefixes a returned recipient name must start with
RECIPIENTS = {
    "MSFT": ("MICROSOFT", ("MICROSOFT",)), "AMZN": ("AMAZON", ("AMAZON",)),
    "GOOGL": ("GOOGLE", ("GOOGLE",)), "AAPL": ("APPLE INC", ("APPLE INC",)),
    "CSCO": ("CISCO SYSTEMS", ("CISCO",)), "INTC": ("INTEL CORPORATION", ("INTEL CORP",)),
    "NVDA": ("NVIDIA", ("NVIDIA",)), "AMD": ("ADVANCED MICRO DEVICES", ("ADVANCED MICRO DEVICES",)),
    "QCOM": ("QUALCOMM", ("QUALCOMM",)), "TXN": ("TEXAS INSTRUMENTS", ("TEXAS INSTRUMENTS",)),
    "ADBE": ("ADOBE", ("ADOBE",)), "PANW": ("PALO ALTO NETWORKS", ("PALO ALTO NETWORKS",)),
    "CRWD": ("CROWDSTRIKE", ("CROWDSTRIKE",)), "TMUS": ("T-MOBILE", ("T-MOBILE",)),
    "AMGN": ("AMGEN", ("AMGEN",)), "GILD": ("GILEAD", ("GILEAD",)), "META": ("META PLATFORMS", ("META PLATFORMS", "FACEBOOK")),
    "ISRG": ("INTUITIVE SURGICAL", ("INTUITIVE SURGICAL",)), "INTU": ("INTUIT", ("INTUIT INC",)),
    "MU": ("MICRON TECHNOLOGY", ("MICRON",)), "AVGO": ("BROADCOM", ("BROADCOM",)),
}
FIELDS = ["Award ID", "Recipient Name", "Action Date", "Transaction Amount", "Awarding Agency",
          "Transaction Description", "internal_id", "generated_internal_id"]


def public_date(action_date: str, agency: str) -> str:
    lag = DOD_LAG_DAYS if "defense" in (agency or "").lower() else CIVIL_LAG_DAYS
    return (pd.Timestamp(action_date) + pd.Timedelta(days=lag)).strftime("%Y-%m-%d")


def rows_from(results: list, symbol: str, prefixes: tuple, floor: float = FLOOR, mode: str = "raw") -> list:
    from .recipients import matches
    out = []
    for r in results:
        name = (r.get("Recipient Name") or "").upper()
        amt = r.get("Transaction Amount") or 0
        if amt < floor or not matches(name, prefixes, mode) or not r.get("Action Date"):
            continue
        out.append({"txn_id": str(r.get("internal_id")), "symbol": symbol, "recipient": name,
                    "agency": r.get("Awarding Agency"), "action_date": r["Action Date"],
                    "public_date": public_date(r["Action Date"], r.get("Awarding Agency")), "amount": float(amt),
                    "award_id": r.get("generated_internal_id"), "description": (r.get("Transaction Description") or "")[:200]})
    return out


def mapping() -> dict:
    """ticker -> (search text, prefixes, match mode): the hand map, plus the frozen large-US map (21 Nov 2026) for the rest."""
    from .recipients import load
    m = load()
    m.update({t: (text, pre, "raw") for t, (text, pre) in RECIPIENTS.items()})
    return m


def fetch_year(symbol: str, year: int, floor: float = FLOOR) -> list:
    text, prefixes, mode = mapping()[symbol]
    start = max(pd.Timestamp(f"{year}-01-01"), pd.Timestamp("2007-10-01"))
    out, page = [], 1
    while True:
        body = {"filters": {"award_type_codes": ["A", "B", "C", "D"], "recipient_search_text": [text],
                            "time_period": [{"start_date": start.strftime("%Y-%m-%d"), "end_date": f"{year}-12-31"}]},
                "fields": FIELDS, "sort": "Transaction Amount", "order": "desc", "limit": 100, "page": page}
        res = http.post_json(URL, body).get("results", [])
        out += rows_from(res, symbol, prefixes, floor, mode)
        if len(res) < 100 or (res[-1].get("Transaction Amount") or 0) < floor:  # sorted: the rest are smaller
            return out
        page += 1


def update(store: AltStore | None = None, years: list | None = None, symbols: list | None = None) -> dict:
    store = store or AltStore()
    now = pd.Timestamp.now().year
    out = {}
    for s in symbols or list(mapping()):
        n = 0
        # default: full history for the hand map; the last two years only for the large-US map (its forward test needs no more,
        # and its history was fetched once on the Mac on 21 Nov 2026), so the scheduled refresh stays short
        for y in years or (list(range(2007, now + 1)) if s in RECIPIENTS else [now - 1, now]):
            item = f"{s} {y}"
            if y < now - 1 and store.fetched("contracts", item):  # the last two years keep changing
                continue
            try:
                k = store.upsert("contracts", pd.DataFrame(fetch_year(s, y)))
                store.log("contracts", item, k)
                n += k
            except Exception as e:
                store.log("contracts", item, 0, str(e)[:200])
        out[s] = n
        print(f"contracts {s}: {n} new rows", flush=True)
    return out
