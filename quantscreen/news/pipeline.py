"""Fetch -> dedupe -> classify -> store (first seen) -> price reaction -> alert. python -m quantscreen.news run [--dry-run]

Storage: table news_items in the online journal (DATABASE_URL, Postgres) when set, else data/news.db (SQLite).
Reaction: the matched market's move from the first-seen price at +5 min, +15 min, +1 h and the session close (Yahoo, completed bars),
filled on later runs. Sentiment is a keyword reading, labelled untested; surprise is unknown without consensus data (not free).
"""
from __future__ import annotations

import json
import re
import sqlite3
import time
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
SQLITE = ROOT / "data" / "news.db"
FEEDS = {
    "SEC EDGAR": "https://www.sec.gov/Archives/edgar/xbrlrss.all.xml",
    "Federal Reserve": "https://www.federalreserve.gov/feeds/press_all.xml",
    "BLS": "https://www.bls.gov/feed/bls_latest.rss",
    "EIA": "https://www.eia.gov/rss/press_rss.xml",
    "PR Newswire": "https://www.prnewswire.com/rss/news-releases-list.rss",
}
SEC_FORMS = {"8-K", "8-K/A", "6-K", "SC 13D", "SC 13D/A", "SC 13G", "10-Q", "10-K"}
INDEX_FOR = {"Federal Reserve": ["US100", "US500", "GOLD", "DE40"], "BLS": ["US100", "US500", "GOLD", "DE40"], "EIA": ["OIL"]}
YAHOO = {"US100": "NQ=F", "US500": "ES=F", "GOLD": "GC=F", "OIL": "CL=F", "DE40": "^GDAXI"}
MEGA = {"AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "GOOG", "META", "AVGO", "TSLA", "COST", "NFLX", "AMD"}  # big enough to move US100
CATEGORIES = [  # (category, impact, words): first match wins
    ("macro", "high", r"\b(fomc|federal open market|interest rate|monetary policy|consumer price index|cpi|employment situation|payroll|"
                      r"gdp|gross domestic|pce|producer price|jolts|unemployment)\b"),
    ("M&A", "high", r"\b(acquire|acquisition|merger|to be acquired|tender offer|takeover|sc 13d)\b"),
    ("earnings", "high", r"\b(results|earnings|quarter(ly)? (results|report)|fiscal (year|quarter)|item 2\.02|10-q|10-k)\b"),
    ("guidance", "high", r"\b(guidance|outlook|forecast|raises|lowers|reaffirms)\b"),
    ("FDA", "high", r"\b(fda|approval|phase (2|3|ii|iii)|clinical)\b"),
    ("contract", "medium", r"\b(contract|award|agreement|partnership|item 1\.01)\b"),
    ("analyst", "medium", r"\b(upgrade|downgrade|price target|initiates coverage)\b"),
    ("legal", "medium", r"\b(lawsuit|settlement|investigation|subpoena|sec charges|doj)\b"),
    ("energy", "medium", r"\b(petroleum|crude|inventor(y|ies)|natural gas|oil)\b"),
]
MACRO_HIGH = (r"\b(fomc statement|federal open market committee statement|minutes of the federal open market|monetary policy report|"
              r"consumer price index|employment situation|gross domestic product|personal income and outlays|producer price index|"
              r"job openings and labor turnover|retail sales|beige book|implementation note)\b")
POS = r"\b(beats?|exceeds?|raises?|record|approval|approved|awarded|wins?|upgrade[sd]?|growth|strong)\b"
NEG = r"\b(miss(es|ed)?|cuts?|lowers?|recall|lawsuit|downgrade[sd]?|delay(s|ed)?|weak|decline[sd]?|investigation|resigns?)\b"


# ---------------------------------------------------------------- storage

class _Fresh:
    """A connection per `with` block: the online database closes connections left idle (e.g. while prices download), so one is never
    reused across steps (the journal's own pattern)."""

    def __init__(self, url: str):
        self.url, self.c = url, None

    def __enter__(self):
        from ..journal.db import _PgConn
        self.c = _PgConn(self.url)
        return self.c.__enter__()

    def __exit__(self, *a):
        try:
            return self.c.__exit__(*a)
        finally:
            self.c = None

    def execute(self, sql, params=()):  # only inside a `with` block (the block's own connection)
        return self.c.execute(sql, params)

    def executemany(self, sql, rows):
        return self.c.executemany(sql, rows)


def _db():
    from ..journal.db import database_url
    url = database_url()
    if url:
        _schema(url)
        return _Fresh(url)
    return _sqlite()


_SCHEMA_DONE: set = set()


def _schema(url: str) -> None:
    if url in _SCHEMA_DONE:
        return
    from ..journal.db import _PgConn
    with _PgConn(url) as c:
        c.execute("CREATE TABLE IF NOT EXISTS news_items (id TEXT PRIMARY KEY, first_seen_utc BIGINT, published_utc BIGINT, source TEXT, "
                  "title TEXT, url TEXT, tickers TEXT, markets TEXT, category TEXT, impact TEXT, sentiment TEXT, form TEXT, price0 DOUBLE PRECISION, "
                  "reaction TEXT, alerted INTEGER)")
    _SCHEMA_DONE.add(url)


def _sqlite():
    SQLITE.parent.mkdir(exist_ok=True)
    c = sqlite3.connect(SQLITE)
    c.execute("CREATE TABLE IF NOT EXISTS news_items (id TEXT PRIMARY KEY, first_seen_utc INTEGER, published_utc INTEGER, source TEXT, "
              "title TEXT, url TEXT, tickers TEXT, markets TEXT, category TEXT, impact TEXT, sentiment TEXT, form TEXT, price0 REAL, "
              "reaction TEXT, alerted INTEGER)")
    return c


def _rows(cur, cols: tuple) -> list:
    """Tuples from either backend (the online journal's wrapper returns dict rows, SQLite returns tuples)."""
    return [tuple(r[c] for c in cols) if isinstance(r, dict) else tuple(r) for r in cur.fetchall()]


# ---------------------------------------------------------------- fetch

def _get(url: str) -> bytes:
    from ..altdata.http import get
    if "sec.gov" in url or "bls.gov" in url:
        return get(url, gap=1.0, timeout=30)  # contact email in the User-Agent, these hosts only
    import requests
    r = requests.get(url, headers={"User-Agent": "EdgeAnalyst/1.0 (news reader)"}, timeout=30)
    r.raise_for_status()
    return r.content


def _ts(s: str | None):
    if not s:
        return None
    try:
        return int(parsedate_to_datetime(s).timestamp())
    except (TypeError, ValueError):
        try:
            return int(pd.Timestamp(s).timestamp())
        except ValueError:
            return None


def parse(source: str, raw: bytes) -> list:
    root = ET.fromstring(raw)
    ns = {"edgar": "https://www.sec.gov/Archives/edgar"}
    out = []
    for it in root.iter("item"):
        g = lambda tag: (it.findtext(tag) or "").strip()
        item = {"source": source, "title": re.sub(r"\s+", " ", g("title")), "url": g("link"), "published_utc": _ts(g("pubDate")),
                "summary": re.sub(r"<[^>]+>", " ", g("description"))[:600], "form": None, "cik": None}
        if source == "SEC EDGAR":
            f = it.find(".//edgar:xbrlFiling", ns)
            if f is not None:
                item["form"] = (f.findtext("edgar:formType", "", ns) or "").strip()
                cik = (f.findtext("edgar:cikNumber", "", ns) or "").strip()
                item["cik"] = int(cik) if cik.isdigit() else None
                item["title"] = f"{(f.findtext('edgar:companyName', '', ns) or '').strip()}: {item['form']}"
                item["accession"] = (f.findtext("edgar:accessionNumber", "", ns) or "").strip()
            if item["form"] not in SEC_FORMS:
                continue
        item["id"] = f"{source}:{item.get('accession') or item['url'] or item['title']}"[:300]
        out.append(item)
    return out


def watchlist() -> dict:
    """Ticker -> market it moves: today's liquid Nasdaq-100 list (stock CFDs, plus US100 for the mega caps)."""
    from ..data.universe import NASDAQ100_LIQUID
    return {t: ["US100"] if t in MEGA else [] for t in NASDAQ100_LIQUID}


_CIK: dict = {}


def cik_map(symbols: set) -> dict:
    if not _CIK:
        from ..altdata.insider_live import issuer_ciks
        _CIK.update(issuer_ciks(symbols))
    return _CIK


def classify(item: dict, wl: dict) -> dict:
    text = f"{item['title']} {item.get('summary', '')} {item.get('form') or ''}".lower()
    cat, impact = "other", "low"
    for c, imp, rx in CATEGORIES:
        if re.search(rx, text):
            cat, impact = c, imp
            break
    tickers = set()
    if item["source"] == "SEC EDGAR" and item.get("cik"):
        t = cik_map(set(wl)).get(item["cik"])
        if t:
            tickers.add(t)
    for m in re.findall(r"\((?:NASDAQ|NYSE|Nasdaq|NasdaqGS|NasdaqGM)\s*:\s*([A-Z.]{1,6})\)", item["title"] + " " + item.get("summary", "")):
        if m in wl:
            tickers.add(m)
    markets = set(INDEX_FOR.get(item["source"], []))
    for t in tickers:
        markets.update(wl.get(t, []))
    if item["source"] in INDEX_FOR:  # official sources: only real market-moving releases count
        if re.search(MACRO_HIGH, text):
            cat, impact = "macro", "high"
        elif item["source"] == "EIA" and re.search(r"\b(weekly petroleum|crude oil inventor|natural gas storage|short-term energy outlook)\b", text):
            cat, impact = "energy", "medium"
        else:
            cat, impact = "other", "low"
    p, n = len(re.findall(POS, text)), len(re.findall(NEG, text))
    sent = "positive" if p > n else "negative" if n > p else "neutral"
    relevant = bool(tickers) or (item["source"] in INDEX_FOR and impact != "low")
    return {**item, "category": cat, "impact": impact if relevant else "low", "tickers": sorted(tickers), "markets": sorted(markets),
            "sentiment": sent, "relevant": relevant}


# ---------------------------------------------------------------- price reaction

def _price_series(symbol: str):
    import yfinance as yf
    df = yf.Ticker(symbol).history(period="5d", interval="5m", prepost=True, auto_adjust=False)
    if df.empty:
        return None
    df.index = df.index.tz_convert("UTC")
    return df[df.index + pd.Timedelta(minutes=5) <= pd.Timestamp.now(tz="UTC")]["Close"]


def reaction(first_seen: int, symbol: str, series=None) -> tuple:
    """(price at first seen, {+5m, +15m, +1h, close: % move}) from completed 5m bars; missing horizons stay out until available."""
    s = series if series is not None else _price_series(symbol)
    if s is None or s.empty:
        return None, {}
    t0 = pd.Timestamp(first_seen, unit="s", tz="UTC")
    before = s[s.index <= t0]
    if before.empty:
        return None, {}
    p0 = float(before.iloc[-1])
    out = {}
    for k, dt in (("5m", 5), ("15m", 15), ("1h", 60)):
        after = s[s.index >= t0 + pd.Timedelta(minutes=dt - 5)]
        if len(after):
            out[k] = round((float(after.iloc[0]) / p0 - 1) * 100, 3)
    ny = t0.tz_convert("America/New_York")
    close_t = ny.normalize() + pd.Timedelta(hours=15, minutes=55)
    cl = s[(s.index.tz_convert("America/New_York") <= close_t) & (s.index >= t0)]
    if len(cl) and pd.Timestamp.now(tz="America/New_York") > close_t + pd.Timedelta(minutes=10):
        out["close"] = round((float(cl.iloc[-1]) / p0 - 1) * 100, 3)
    return p0, out


# ---------------------------------------------------------------- run

def run(dry_run: bool = False, log=print) -> dict:
    wl = watchlist()
    items, errors = [], {}
    for src, url in FEEDS.items():
        try:
            items += parse(src, _get(url))
        except Exception as e:  # noqa: BLE001
            errors[src] = type(e).__name__
    now = int(time.time())
    new, alerts = [], []
    db = None if dry_run else _db()
    seen = set()
    if db is not None:
        ids = [i["id"] for i in items]
        for k in range(0, len(ids), 200):
            chunk = ids[k:k + 200]
            q = ",".join("?" * len(chunk))
            with db:
                seen |= {r[0] for r in _rows(db.execute(f"SELECT id FROM news_items WHERE id IN ({q})", tuple(chunk)), ("id",))}
    for it in items:
        if it["id"] in seen:
            continue
        c = classify(it, wl)
        if not c["relevant"] and c["source"] != "PR Newswire":
            continue
        if not c["relevant"]:
            continue  # PR Newswire: only releases from companies on the watchlist
        c["first_seen_utc"] = now
        new.append(c)
        fresh = c.get("published_utc") is None or now - c["published_utc"] < 7200  # never alert on old items a first run finds
        if c["impact"] == "high" and fresh:
            alerts.append(c)
    if db is not None and new:
        with db:
            db.executemany("INSERT INTO news_items (id, first_seen_utc, published_utc, source, title, url, tickers, markets, category, impact, sentiment, "
                           "form, price0, reaction, alerted) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                           [(c["id"], c["first_seen_utc"], c["published_utc"], c["source"], c["title"][:500], c["url"][:500], ",".join(c["tickers"]),
                             ",".join(c["markets"]), c["category"], c["impact"], c["sentiment"], c.get("form"), None, "{}", 0) for c in new])
    filled = 0 if db is None else update_reactions(db, now, log)
    if db is not None:  # the pre-registered drift test (research/forward_news_drift.json): settle finished sessions
        try:
            from .drift import settle
            settle(db, log)
        except Exception as e:  # noqa: BLE001
            log(f"news drift failed: {type(e).__name__}")
    sent = 0 if (dry_run or not alerts) else send_alerts(db, alerts, log)
    log(f"news: {len(items)} fetched, {len(new)} new ({len(alerts)} high impact), {filled} reactions updated, {sent} alerted"
        + (f"; feeds failed: {errors}" if errors else ""))
    return {"fetched": len(items), "new": new, "alerts": alerts, "errors": errors}


def update_reactions(db, now: int, log=print) -> int:
    with db:
        rows = _rows(db.execute("SELECT id, first_seen_utc, tickers, markets, reaction FROM news_items WHERE first_seen_utc > ?", (now - 86400,)),
                     ("id", "first_seen_utc", "tickers", "markets", "reaction"))
    series, n = {}, 0
    for rid, fs, tick, mk, rx in rows:
        r = json.loads(rx or "{}")
        if "close" in r:
            continue
        sym = (tick.split(",")[0] if tick else None) or YAHOO.get((mk or "").split(",")[0])
        if not sym:
            continue
        if sym not in series:
            try:
                series[sym] = _price_series(sym)
            except Exception:  # noqa: BLE001
                series[sym] = None
        p0, out = reaction(fs, sym, series[sym])
        if out and out != r:
            with db:
                db.execute("UPDATE news_items SET price0 = ?, reaction = ? WHERE id = ?", (p0, json.dumps({**out, "symbol": sym}), rid))
            n += 1
    return n


def armed_on(markets: list) -> list:
    """Setups the live scanner currently has waiting on these markets (from the last saved scan)."""
    try:
        from ..book.live_scan import load_scan
        sc = load_scan() or {}
        return [f"{s.get('strategy')} {s.get('side')} {s.get('market')}" for s in sc.get("setups", []) if s.get("market") in markets][:5]
    except Exception:  # noqa: BLE001
        return []


def send_alerts(db, alerts: list, log=print) -> int:
    from ..notify import emails
    import html as H
    from ..notify.layout import page, section
    secs = []
    for a in alerts[:12]:
        armed = armed_on(a["markets"])
        pub = a.get("published_utc")
        secs.append(section(f"{a['category']} · {', '.join(a['tickers'] or a['markets'])}", [
            f"<b>What</b>: <a href='{H.escape(a['url'])}'>{H.escape(a['title'][:200])}</a>",
            f"<b>Source</b>: {H.escape(a['source'])}" + (f", published {pd.Timestamp(int(pub), unit='s', tz='UTC').tz_convert('Europe/London'):%H:%M} UK"
                                                         if pub else ""),
            f"<b>Markets it can move</b>: {H.escape(', '.join(a['markets']) or 'the stock itself')}",
            f"<b>Impact</b>: {H.escape(a.get('impact', 'high'))}",
            f"<b>Tone of the words</b>: {H.escape(str(a['sentiment']))} (a keyword count, untested: not a direction call)",
            f"<b>Setups waiting on that market</b>: {H.escape('; '.join(armed))}" if armed else "<b>Setups waiting on that market</b>: none"]))
    body = page("High-impact news on your markets",
                [f"{len(alerts)} new high-impact item{'s' if len(alerts) != 1 else ''}, first seen {pd.Timestamp.now(tz='Europe/London'):%H:%M} UK.",
                 "Algorithms trade headlines within milliseconds: use this for the move that can follow, or for staying out.",
                 "The price reaction (+5m, +15m, +1h, close) is recorded on the site's News card."],
                secs, ["news_impact", "reaction", "drift"])
    emails.send({"subject": f"News: {alerts[0]['category']} · {', '.join(alerts[0]['tickers'] or alerts[0]['markets'])}"
                            + (f" (+{len(alerts) - 1} more)" if len(alerts) > 1 else ""), "html": body, "images": [],
                 "push": {"title": f"News: {', '.join(alerts[0]['markets'] or alerts[0]['tickers'])}", "body": alerts[0]["title"],
                          "tag": "news:" + ",".join(str(a["id"]) for a in alerts)[:58]}})
    with db:
        db.executemany("UPDATE news_items SET alerted = 1 WHERE id = ?", [(a["id"],) for a in alerts])
    return len(alerts)


def latest(limit: int = 60, market: str | None = None) -> list:
    db = _db()
    with db:
        cols = ("first_seen_utc", "published_utc", "source", "title", "url", "tickers", "markets", "category", "impact", "sentiment", "reaction")
        rows = _rows(db.execute(f"SELECT {', '.join(cols)} FROM news_items ORDER BY first_seen_utc DESC LIMIT ?", (limit * 3,)), cols)
    out = []
    for r in rows:
        d = dict(zip(cols, r))
        d["reaction"] = json.loads(d["reaction"] or "{}")
        if market and market not in (d["markets"] or "").split(",") and d["source"] not in ("Federal Reserve", "BLS"):
            continue
        out.append(d)
    return out[:limit]
