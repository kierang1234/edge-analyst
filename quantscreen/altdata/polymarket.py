# Ported from TradingAgents 1.0.1 (Tauric Research, https://github.com/TauricResearch/TradingAgents), src/data/polymarket/client.ts
# and src/tools/prediction-markets.ts. Copyright 2026 Tauric Research; Apache License 2.0 (licenses/TradingAgents-LICENSE.txt).
# Changes: Python; fixed macro topics for Edge Analyst's markets; cached.
"""Prediction-market odds from Polymarket's public search (gamma-api.polymarket.com, no key). Live odds of OPEN markets only: the source
keeps no history, so these are today's crowd prices, context only (never a signal; untested as a predictor here). Markets the source
describes incompletely are counted, not guessed at."""
from __future__ import annotations

import json
import time

import pandas as pd

BASE = "https://gamma-api.polymarket.com"
TOPICS = ["Fed rate", "Fed decision", "recession", "CPI inflation", "S&P 500", "Nasdaq", "oil price", "gold price", "tariffs",
          "ECB rate", "Bank of England"]
_CACHE: dict = {}
TTL = 30 * 60


def odds_text(price: float) -> str:
    p = price * 100
    if 0 < p < 1:
        return f"{float(f'{p:.2g}'):g}%"
    if 99 < p < 100:
        return f"{100 - float(f'{100 - p:.2g}'):g}%"
    return f"{round(p)}%"


def _list(v):
    try:
        x = json.loads(v) if isinstance(v, str) else v
        return x if isinstance(x, list) and all(isinstance(i, str) and i.strip() for i in x) else None
    except ValueError:
        return None


def parse(body: dict, now: pd.Timestamp) -> dict:
    open_, dropped = [], 0
    for ev in (body or {}).get("events") or []:
        for m in ev.get("markets") or []:
            outs, prices = _list(m.get("outcomes")), _list(m.get("outcomePrices"))
            try:
                pr = [float(x) for x in prices] if prices else []
                end = pd.Timestamp(m.get("endDate"))
                end = end.tz_localize("UTC") if end.tzinfo is None else end
            except (ValueError, TypeError):
                dropped += 1
                continue
            if not m.get("question") or not outs or len(outs) != len(pr) or any(not 0 <= x <= 1 for x in pr):
                dropped += 1
                continue
            if m.get("closed") or m.get("archived") is True or m.get("active") is False or end <= now:
                continue
            o = sorted(({"name": n, "price": p} for n, p in zip(outs, pr)), key=lambda d: -d["price"]) if len(outs) > 2 else \
                [{"name": n, "price": p} for n, p in zip(outs, pr)]
            open_.append({"question": m["question"], "outcomes": o, "volume": m.get("volumeNum"), "resolves": str(end.date()),
                          "week_change": m.get("oneWeekPriceChange"),
                          "url": f"https://polymarket.com/event/{ev['slug']}" if ev.get("slug") else None})
    return {"open": open_, "dropped": dropped, "more": bool(((body or {}).get("pagination") or {}).get("hasMore"))}


def search(topic: str, now: pd.Timestamp | None = None, limit: int = 6) -> dict:
    import requests
    now = now or pd.Timestamp.now(tz="UTC")
    k = topic.lower()
    hit = _CACHE.get(k)
    if hit and time.time() - hit[0] < TTL:
        return hit[1]
    r = requests.get(f"{BASE}/public-search", params={"q": topic, "limit_per_type": 10}, timeout=15,
                     headers={"User-Agent": "edge-analyst (personal research)"})
    if r.status_code == 429:
        raise RuntimeError("Polymarket is limiting requests")
    r.raise_for_status()
    got = parse(r.json(), now)
    pinned = lambda m: m["outcomes"][0]["price"] <= 0.01 or m["outcomes"][0]["price"] >= 0.99  # noqa: E731
    ms = sorted(got["open"], key=lambda m: (pinned(m), -(m.get("volume") or 0)))[:limit]
    out = {"topic": topic, "as_of": str(now.floor("min")), "markets": ms, "dropped": got["dropped"], "more": got["more"]}
    _CACHE[k] = (time.time(), out)
    return out


def board(topics=None, per_topic: int = 3, min_volume: float = 50_000) -> dict:
    """The macro odds card: the deepest open markets for each topic, de-duplicated."""
    seen, rows, failed = set(), [], []
    for t in topics or TOPICS:
        try:
            res = search(t)
        except Exception as e:
            failed.append(f"{t}: {type(e).__name__}")
            continue
        n = 0
        for m in res["markets"]:
            if m["question"] in seen or (m.get("volume") or 0) < min_volume:
                continue
            seen.add(m["question"])
            rows.append({**m, "topic": t, "lead": f"{m['outcomes'][0]['name']} {odds_text(m['outcomes'][0]['price'])}"})
            n += 1
            if n >= per_topic:
                break
    return {"as_of": str(pd.Timestamp.now(tz="UTC").floor("min")), "markets": rows, "failed": failed,
            "note": "Polymarket crowd odds on open markets (today only; no history). Context, not a signal: untested as a predictor here. "
                    "Ported from TradingAgents (Tauric Research, Apache-2.0)."}
