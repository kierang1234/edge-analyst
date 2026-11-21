"""Point-in-time Nasdaq-100 membership (Phase 4 of the v2 upgrade), to measure survivorship bias.

Source: Wikipedia, which allows automated reading through its API: 'List of NASDAQ-100 companies' (today's members) and
'Historical components of the Nasdaq-100' (a dated table of additions and removals, from February 2007). `fetch()` saves both,
with the page revision ids and the fetch date, to backtests/universe/ (committed), so a test can be repeated on the same list.
`members(date)` rebuilds the membership on a date by walking the changes backwards from today's list. Before the first change
in the table, membership is unknown (None). Wikipedia is information, not instructions; a wrong row would show up as a ticker
with no prices or a member count far from 100, both reported.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
DIR = ROOT / "backtests" / "universe"
CHANGES = DIR / "nasdaq100_changes.csv"
CURRENT = DIR / "nasdaq100_current.csv"
META = DIR / "nasdaq100_meta.json"
API = "https://en.wikipedia.org/w/api.php"
UA = {"User-Agent": "edge-analyst-research/1.0 (personal research; python-requests)"}
DATE = re.compile(r"^\|\s*([A-Z][a-z]+ \d{1,2}, \d{4})\s*$")


def _wikitext(title: str) -> tuple:
    import requests
    r = requests.get(API, params={"action": "parse", "page": title, "prop": "wikitext|revid", "format": "json", "formatversion": 2,
                                  "redirects": 1}, headers=UA, timeout=30)
    r.raise_for_status()
    j = r.json()["parse"]
    return j["wikitext"], j.get("revid")


def _clean(cell: str) -> str:
    cell = re.sub(r"<ref[^>]*/>|<ref[^>]*>.*?</ref>", "", cell)
    cell = re.sub(r"\{\{[^}]*\}\}", "", cell)
    cell = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", cell)
    return cell.strip().lstrip("|").strip()


def parse_changes(w: str) -> pd.DataFrame:
    start = w.index('id="changes"')
    end = w.index("|}", start)
    lines = w[start:end].splitlines()
    rows, cur = [], None
    for ln in lines:
        m = DATE.match(ln)
        if m:
            if cur:
                rows.append(cur)
            cur = {"date": pd.to_datetime(m.group(1)), "cells": []}
        elif cur is not None and ln.startswith("|") and not ln.startswith("|-") and not ln.startswith("|}"):
            cur["cells"].append(ln[1:])
    if cur:
        rows.append(cur)
    out = []
    for r in rows:
        c = (r["cells"] + [""] * 5)[:5]
        tick = lambda x: re.sub(r"[^A-Z0-9.\-]", "", _clean(x).upper())  # noqa: E731
        out.append({"date": r["date"].date(), "added": tick(c[0]), "added_name": _clean(c[1]), "removed": tick(c[2]),
                    "removed_name": _clean(c[3]), "reason": _clean(" ".join(r["cells"][4:]))[:200]})
    return pd.DataFrame(out)


def parse_current(w: str) -> list:
    start = w.index('id="constituents"')
    end = w.index("|}", start)
    out = []
    for ln in w[start:end].splitlines():
        if ln.startswith("|") and "||" in ln and not ln.startswith("|-"):
            t = re.sub(r"[^A-Z0-9.\-]", "", _clean(ln.split("||")[0]).upper())
            if t:
                out.append(t)
    return out


def fetch() -> dict:
    DIR.mkdir(parents=True, exist_ok=True)
    wc, rc = _wikitext("Historical components of the Nasdaq-100")
    wl, rl = _wikitext("List of NASDAQ-100 companies")
    ch, cur = parse_changes(wc), parse_current(wl)
    ch.to_csv(CHANGES, index=False)
    pd.DataFrame({"ticker": cur}).to_csv(CURRENT, index=False)
    meta = {"fetched": str(pd.Timestamp.now(tz="UTC"))[:16], "source": {"changes": f"en.wikipedia.org 'Historical components of the Nasdaq-100' revision {rc}",
            "current": f"en.wikipedia.org 'List of NASDAQ-100 companies' revision {rl}"}, "changes": len(ch), "current": len(cur),
            "first_change": str(ch["date"].min()), "last_change": str(ch["date"].max())}
    META.write_text(json.dumps(meta, indent=1))
    members.cache_clear()
    return meta


@lru_cache(maxsize=4096)
def members(date) -> frozenset | None:
    """Members at the close of `date` (changes take effect on their date). None before the table starts."""
    d = pd.Timestamp(date).date()
    ch = pd.read_csv(CHANGES, parse_dates=["date"])
    ch["date"] = ch["date"].dt.date
    if d < ch["date"].min():
        return None
    s = set(pd.read_csv(CURRENT)["ticker"])
    for r in ch.sort_values("date", ascending=False).itertuples():
        if r.date <= d:
            break
        if isinstance(r.added, str) and r.added:
            s.discard(r.added)
        if isinstance(r.removed, str) and r.removed:
            s.add(r.removed)
    return frozenset(s)


def ever_members(start, end) -> list:
    ch = pd.read_csv(CHANGES, parse_dates=["date"])
    days = sorted({pd.Timestamp(start)} | {d for d in ch["date"] if pd.Timestamp(start) <= d <= pd.Timestamp(end)})
    out = set()
    for d in days:
        out |= set(members(d) or ())
    return sorted(out)
