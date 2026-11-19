"""Scheduled event risk: FOMC decisions (federalreserve.gov), BLS releases (CPI, jobs, PPI, JOLTS),
BEA releases (GDP, PCE), Census releases (retail sales, durable goods), and company earnings dates (Yahoo).

These are known in advance. They are a risk filter for every trade idea ("upcoming event risk"), not a
prediction of direction."""
from __future__ import annotations

import json
import re

import pandas as pd
from bs4 import BeautifulSoup

from . import http
from .store import AltStore

ET = "America/New_York"
FOMC_URL = "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"
BLS_URL = "https://www.bls.gov/schedule/news_release/bls.ics"
BEA_URL = "https://apps.bea.gov/API/signup/release_dates.json"
CENSUS_URL = "https://www.census.gov/economic-indicators/calendar-listview.html"

# release name (as the agency writes it, matched by prefix) -> short label. Only market-moving ones are kept.
BLS_KEEP = {"Consumer Price Index": "CPI", "Employment Situation": "Jobs report (NFP)", "Producer Price Index": "PPI",
            "Job Openings and Labor Turnover Survey": "JOLTS", "Employment Cost Index": "Employment cost index"}
BEA_KEEP = {"GDP": "GDP", "Gross Domestic Product": "GDP", "Personal Income and Outlays": "PCE / personal income"}
CENSUS_KEEP = {"Advance Monthly Sales for Retail": "Retail sales", "Advance Report on Durable Goods": "Durable goods",
               "New Residential Construction": "Housing starts"}
MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def _label(name: str, keep: dict):
    for k, v in keep.items():
        if name.strip().startswith(k):
            return v
    return None


def _utc(local: pd.Timestamp) -> str:
    return local.tz_localize(ET).tz_convert("UTC").isoformat()


# ---------------------------------------------------------------- parsers (pure, tested)
def parse_fomc(html: str) -> pd.DataFrame:
    """Policy decisions: the last day of each meeting, 14:00 ET (the statement time since 2013)."""
    soup = BeautifulSoup(html, "lxml")
    rows = []
    for head in soup.find_all("h4"):
        m = re.match(r"\s*(\d{4}) FOMC Meetings", head.get_text())
        if not m:
            continue
        year = int(m.group(1))
        panel = head.find_parent("div", class_="panel") or head.parent.parent
        for mt in panel.find_all("div", class_="fomc-meeting"):
            mon = mt.find("div", class_="fomc-meeting__month")
            day = mt.find("div", class_="fomc-meeting__date")
            if not mon or not day:
                continue
            mon_t, day_t = mon.get_text(" ", strip=True), day.get_text(" ", strip=True)
            if "notation" in (mon_t + day_t).lower():
                continue
            months = [MONTHS[x[:3].lower()] for x in re.findall(r"[A-Za-z]+", mon_t) if x[:3].lower() in MONTHS]
            days = [int(x) for x in re.findall(r"\d+", day_t)]
            if not months or not days:
                continue
            ts = pd.Timestamp(year=year, month=months[-1], day=days[-1], hour=14)
            label = "FOMC decision" + (" (unscheduled)" if "unscheduled" in day_t.lower() else "")
            label += " + projections" if "*" in day_t else ""
            rows.append({"kind": "fomc", "name": label, "ts_utc": _utc(ts), "symbol": "", "source": "federalreserve.gov"})
    return pd.DataFrame(rows).drop_duplicates() if rows else pd.DataFrame(columns=["kind", "name", "ts_utc", "symbol", "source"])


def parse_bls_ics(text: str) -> pd.DataFrame:
    rows = []
    for ev in text.split("BEGIN:VEVENT")[1:]:
        s = re.search(r"^SUMMARY:(.+)$", ev, re.M)
        d = re.search(r"^DTSTART(?:;TZID=[^:]+)?:(\d{8}T\d{6})", ev, re.M)
        if not s or not d:
            continue
        label = _label(s.group(1), BLS_KEEP)
        if label:
            rows.append({"kind": "economic", "name": label, "ts_utc": _utc(pd.Timestamp(d.group(1))), "symbol": "",
                         "source": "bls.gov"})
    return pd.DataFrame(rows)


def parse_bea_json(text: str) -> pd.DataFrame:
    rows = []
    for name, v in json.loads(text).items():
        label = _label(name, BEA_KEEP)
        if not label:
            continue
        for t in v.get("release_dates", []):
            rows.append({"kind": "economic", "name": label, "ts_utc": pd.Timestamp(t).tz_convert("UTC").isoformat(),
                         "symbol": "", "source": "bea.gov"})
    return pd.DataFrame(rows).drop_duplicates() if rows else pd.DataFrame()


def parse_census(html: str) -> pd.DataFrame:
    rows = []
    for tr in BeautifulSoup(html, "lxml").find_all("tr"):
        c = [x.get_text(" ", strip=True) for x in tr.find_all("td")]
        if len(c) < 3:
            continue
        label = _label(re.sub(r"\s+", " ", c[0]), CENSUS_KEEP)
        if not label:
            continue
        try:
            ts = pd.Timestamp(f"{c[1]} {c[2]}")
        except (ValueError, TypeError):
            continue
        rows.append({"kind": "economic", "name": label, "ts_utc": _utc(ts), "symbol": "", "source": "census.gov"})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- fetch
def update(store: AltStore | None = None, symbols: list | None = None) -> dict:
    store = store or AltStore()
    out = {}
    feeds = [("fomc", FOMC_URL, parse_fomc), ("bls", BLS_URL, parse_bls_ics), ("bea", BEA_URL, parse_bea_json),
             ("census", CENSUS_URL, parse_census)]
    for name, url, parse in feeds:
        try:
            df = parse(http.get(url).decode("utf-8", "replace"))
            src = df["source"].iloc[0] if len(df) else None
            n = store.replace_where("events", "source=?", (src,), df) if src else 0
            store.log("calendar", name, n)
            out[name] = n
        except Exception as e:  # report the gap; never fill it
            store.log("calendar", name, 0, str(e)[:200])
            out[name] = f"FAILED: {str(e)[:120]}"
    from ..data.universe import NASDAQ100_LIQUID
    from ..providers import YahooProvider
    n_e = 0
    for s in symbols or NASDAQ100_LIQUID:
        try:
            e = YahooProvider(s).earnings_history()
            idx = pd.DatetimeIndex(e.index)
            idx = idx.tz_localize(ET) if idx.tz is None else idx
            df = pd.DataFrame({"kind": "earnings", "name": f"{s} earnings", "ts_utc": [t.tz_convert("UTC").isoformat() for t in idx],
                               "symbol": s, "source": "yahoo"})
            n_e += store.replace_where("events", "kind='earnings' AND symbol=?", (s,), df)
        except Exception as ex:
            store.log("calendar", f"earnings {s}", 0, str(ex)[:200])
    store.log("calendar", "earnings", n_e)
    out["earnings"] = n_e
    return out


BIG_QQQ = ("AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "AVGO", "TSLA")


def filter_events(events: list, symbol: str | None, start, end) -> list:
    """events: dicts with ts_utc, kind, name, symbol, source. Every economic / FOMC event in [start, end], plus the
    symbol's earnings. QQQ (the US Tech 100 proxy) gets the earnings of its largest members too."""
    start, end = pd.Timestamp(start), pd.Timestamp(end)
    start = start.tz_localize("UTC") if start.tz is None else start
    end = end.tz_localize("UTC") if end.tz is None else end
    sym = (symbol or "").upper()
    syms = set(BIG_QQQ) if sym in ("QQQ", "US100", "NDX", "NQ=F", "^NDX") else {sym}
    out = []
    for e in events:
        ts = pd.Timestamp(e["ts_utc"])
        if not (start <= ts <= end) or (e["kind"] == "earnings" and e.get("symbol") not in syms):
            continue
        out.append({"when_utc": e["ts_utc"], "when_et": ts.tz_convert(ET).strftime("%a %d %b %H:%M ET"), "kind": e["kind"],
                    "event": e["name"], "symbol": e.get("symbol") or "", "source": e["source"]})
    return sorted(out, key=lambda x: x["when_utc"])


def event_risk(symbol: str | None, start, end, store: AltStore | None = None) -> list:
    """Scheduled events between start and end (UTC) for a symbol, from data/altdata.db."""
    ev = (store or AltStore()).load("events")
    return filter_events(ev.to_dict("records"), symbol, start, end) if len(ev) else []


def event_window(symbol: str | None, start, end, now=None, soon_min: int = 30) -> dict:
    """Phase 1: scheduled events that fall inside a trade's window (start-end, UTC), from the local database or the
    committed snapshot (the website), plus Forex Factory high-impact events for the market's currencies. 'soon' lists
    the ones within soon_min minutes of now. The engine (Phase 2) decides what to do with them; this only finds them."""
    from .snapshot import load_for_site
    now = pd.Timestamp(now) if now is not None else pd.Timestamp.now(tz="UTC")
    now = now.tz_localize("UTC") if now.tz is None else now
    d = load_for_site() or {}
    rows = filter_events(d.get("events", []), symbol, start, end)
    for r in rows:
        r["impact"] = "High"
    try:
        from . import forexfactory as ff
        feed = ff.fetch()
        if feed:
            s, e = pd.Timestamp(start), pd.Timestamp(end)
            s, e = (s.tz_localize("UTC") if s.tz is None else s), (e.tz_localize("UTC") if e.tz is None else e)
            for when, cur, impact, title, *_ in ff.events_for(symbol or "US100", s.to_pydatetime(), e.to_pydatetime(), feed, impacts=("High",)):
                ts = pd.Timestamp(when)
                if not any(abs((pd.Timestamp(r["when_utc"]) - ts).total_seconds()) < 3600 and title.split()[0].lower() in r["event"].lower() for r in rows):
                    rows.append({"when_utc": ts.isoformat(), "when_et": ts.tz_convert(ET).strftime("%a %d %b %H:%M ET"), "kind": "economic",
                                 "event": f"{title} ({cur})", "symbol": "", "source": "Forex Factory", "impact": impact})
    except Exception:
        pass
    rows.sort(key=lambda r: r["when_utc"])
    soon = [r for r in rows if now <= pd.Timestamp(r["when_utc"]) <= now + pd.Timedelta(minutes=soon_min)]
    gen = d.get("generated_at")
    age = (now - pd.Timestamp(gen)).total_seconds() / 86400 if gen else None
    return {"events": rows, "in_window": bool(rows), "soon": soon, "soon_min": soon_min, "source": d.get("source") or "none",
            "as_of": gen, "stale": age is None or age > 7}
