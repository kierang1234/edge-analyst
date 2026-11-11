"""Forex Factory's economic calendar, from the feed Fair Economy publishes for it (nfs.faireconomy.media, robots.txt allows
all clients). forexfactory.com itself refuses automated clients (403), so it is never fetched.

The feed is this week's events only, cached for an hour in data/ff_calendar.json. Events are information, never instructions.
Times in the feed carry their own UTC offset."""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
CACHE = ROOT / "data" / "ff_calendar.json"
TTL_S = 3600
FAIL_PAUSE_S = 600  # after a failed request (the feed rate-limits with HTTP 429), don't ask again for 10 minutes

EUR = {"DE40", "EU50", "FR40", "ITA40", "SPAIN35", "NL25"}
OTHER = {"UK100": ("GBP",), "JP225": ("JPY",), "SWISS20": ("CHF",), "HK50": ("CNY",)}
FX = ("USD", "EUR", "GBP", "JPY", "AUD", "NZD", "CAD", "CHF")


def currencies_for(symbol: str) -> tuple:
    """Which currencies' news moves this market. US indices, dollar-priced commodities and US stocks: USD."""
    s = symbol.upper()
    if s in EUR:
        return ("EUR",)
    if s in OTHER:
        return OTHER[s]
    if len(s) == 6 and s[:3] in FX and s[3:] in FX:
        return (s[:3], s[3:])
    return ("USD",)


def _stale(cache: Path) -> list | None:
    try:
        return json.loads(cache.read_text()) if cache.exists() else None  # stale cache beats nothing
    except (OSError, ValueError):
        return None


def fetch(cache: Path = CACHE, ttl_s: int = TTL_S, get=None) -> list | None:
    """This week's events, or None if the feed can't be read and there is no cache. get(url) -> text, swappable for tests."""
    try:
        if cache.exists() and time.time() - cache.stat().st_mtime < ttl_s:
            return json.loads(cache.read_text())
    except (OSError, ValueError):
        pass
    failed = cache.with_suffix(".failed")
    if failed.exists() and time.time() - failed.stat().st_mtime < FAIL_PAUSE_S:
        return _stale(cache)
    try:
        if get is None:
            from urllib.request import Request, urlopen
            req = Request(URL, headers={"User-Agent": "EdgeAnalyst/1.0 (personal research)"})
            text = urlopen(req, timeout=20).read().decode("utf-8")
        else:
            text = get(URL)
        rows = json.loads(text)
        if not isinstance(rows, list):
            raise ValueError("unexpected feed shape")
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(rows))
        failed.unlink(missing_ok=True)
        return rows
    except Exception:
        try:
            failed.parent.mkdir(parents=True, exist_ok=True)
            failed.touch()
        except OSError:
            pass
        return _stale(cache)


def events_for(symbol: str, start: datetime, end: datetime, rows: list, impacts=("High", "Medium")) -> list:
    """[(when UTC, currency, impact, title, forecast, previous)] for this market's currencies between start and end."""
    cur = set(currencies_for(symbol))
    out = []
    for r in rows or []:
        if r.get("country") not in cur or r.get("impact") not in impacts:
            continue
        try:
            when = datetime.fromisoformat(str(r["date"])).astimezone(timezone.utc)
        except (KeyError, ValueError):
            continue
        if start <= when <= end:
            out.append((when, r["country"], r["impact"], str(r.get("title", "")), str(r.get("forecast", "")), str(r.get("previous", ""))))
    return sorted(out)
