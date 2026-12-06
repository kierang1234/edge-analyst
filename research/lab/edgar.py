"""SEC EDGAR events and point-in-time fundamentals for the backtest lab (batch 2), from data.sec.gov with the contact User-Agent
(quantscreen.altdata.http; the email is sent only to sec.gov and never printed).

- events(): every 8-K (items, acceptance time UTC) and SC 13D / SCHEDULE 13D (subject company) for the lab's stocks, 2001 on.
- quality(): per company, each 10-K's gross profit / total assets and operating cash flow - capex, with the date it was FILED.

python -m research.lab.edgar  -> data/lab_edgar_events.csv.gz and data/lab_xbrl_quality.csv.gz (gitignored; rebuildable)."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from quantscreen.altdata.http import get

ROOT = Path(__file__).resolve().parents[2]
EV = ROOT / "data" / "lab_edgar_events.csv.gz"
QF = ROOT / "data" / "lab_xbrl_quality.csv.gz"
GAP = 0.13  # SEC asks for 10 requests a second at most
FORMS = {"8-K", "SC 13D", "SCHEDULE 13D"}


def universe() -> list:
    from research.harness import data as D
    from research.lab import batch2
    return sorted(set(D.us_large()) | set(D.stocks()) | set(batch2.stocks15()))


def ciks(symbols) -> dict:
    d = json.loads(get("https://www.sec.gov/files/company_tickers.json", gap=GAP))
    m = {v["ticker"].upper().replace(".", "-"): int(v["cik_str"]) for v in d.values()}
    return {s: m[s.upper()] for s in symbols if s.upper() in m}


def _rows(block: dict, sym: str, cik: int) -> list:
    out = []
    for k, f in enumerate(block.get("form", [])):
        if f in FORMS:
            out.append({"symbol": sym, "cik": cik, "form": f, "accepted": block["acceptanceDateTime"][k], "filed": block["filingDate"][k],
                        "items": block.get("items", [""] * len(block["form"]))[k] or "", "accession": block["accessionNumber"][k]})
    return out


def events(refresh: bool = False) -> pd.DataFrame:
    if EV.exists() and not refresh:
        return pd.read_csv(EV, parse_dates=["accepted"])
    rows = []
    cm = ciks(universe())
    for n, (sym, cik) in enumerate(sorted(cm.items()), 1):
        try:
            d = json.loads(get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json", gap=GAP))
        except Exception as e:  # noqa: BLE001
            print(f"  {sym}: {type(e).__name__}")
            continue
        rows += _rows(d["filings"]["recent"], sym, cik)
        for f in d["filings"].get("files", []):
            try:
                rows += _rows(json.loads(get("https://data.sec.gov/submissions/" + f["name"], gap=GAP)), sym, cik)
            except Exception as e:  # noqa: BLE001
                print(f"  {sym} {f['name']}: {type(e).__name__}")
        if n % 50 == 0:
            print(f"  {n}/{len(cm)} companies", flush=True)
    df = pd.DataFrame(rows).drop_duplicates(["symbol", "accession"])
    df["accepted"] = pd.to_datetime(df["accepted"], utc=True)
    df.to_csv(EV, index=False)
    return df


CONCEPTS = {
    "gp": ["GrossProfit"],
    "rev": ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet"],
    "cogs": ["CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfGoodsSold"],
    "assets": ["Assets"],
    "ocf": ["NetCashProvidedByUsedInOperatingActivities"],
    "capex": ["PaymentsToAcquirePropertyPlantAndEquipment"],
}


def _annual(cik: int, concept: str) -> pd.DataFrame:
    """10-K values of one us-gaap concept: (fiscal period end, value, filed date); duration facts must span about a year."""
    try:
        d = json.loads(get(f"https://data.sec.gov/api/xbrl/companyconcept/CIK{cik:010d}/us-gaap/{concept}.json", gap=GAP))
    except Exception:  # noqa: BLE001  (404: the company never used this concept)
        return pd.DataFrame()
    rows = []
    for unit, facts in d.get("units", {}).items():
        if unit != "USD":
            continue
        for f in facts:
            if f.get("form") != "10-K":
                continue
            if f.get("start"):
                days = (pd.Timestamp(f["end"]) - pd.Timestamp(f["start"])).days
                if not 330 <= days <= 400:
                    continue
            rows.append({"end": f["end"], "val": f["val"], "filed": f["filed"]})
    return pd.DataFrame(rows)


def quality(refresh: bool = False) -> pd.DataFrame:
    """One row per company and 10-K: filed date, gross profit / assets, OCF - capex. Each 10-K's own figures (the earliest filing
    of each fiscal year-end, so later restatements never leak backwards)."""
    if QF.exists() and not refresh:
        return pd.read_csv(QF, parse_dates=["filed"])
    from research.harness import data as D
    cm = ciks(sorted(set(D.us_large()) | set(D.stocks())))
    out = []
    for n, (sym, cik) in enumerate(sorted(cm.items()), 1):
        got = {}
        for key, names in CONCEPTS.items():
            for c in names:
                a = _annual(cik, c)
                if len(a):
                    got[key] = a.sort_values("filed").drop_duplicates("end", keep="first").set_index("end")
                    break
        if "assets" not in got:
            continue
        ends = sorted(set(got["assets"].index))
        for e in ends:
            def val(k):
                return got[k]["val"].get(e) if k in got and e in got[k].index else None
            filed = got["assets"].loc[e, "filed"]
            gp = val("gp")
            if gp is None and val("rev") is not None and val("cogs") is not None:
                gp = val("rev") - val("cogs")
            assets, ocf, capex = val("assets"), val("ocf"), val("capex")
            out.append({"symbol": sym, "end": e, "filed": filed,
                        "gp_assets": None if gp is None or not assets else gp / assets,
                        "fcf": None if ocf is None else ocf - (capex or 0.0)})
        if n % 50 == 0:
            print(f"  quality {n}/{len(cm)}", flush=True)
    df = pd.DataFrame(out)
    df["filed"] = pd.to_datetime(df["filed"])
    df.to_csv(QF, index=False)
    return df


if __name__ == "__main__":
    e = events(refresh=True)
    print(len(e), "events;", e["form"].value_counts().to_dict(), e["accepted"].min(), e["accepted"].max())
    q = quality(refresh=True)
    print(len(q), "10-K rows for", q["symbol"].nunique(), "companies; gp/assets known", int(q["gp_assets"].notna().sum()))
