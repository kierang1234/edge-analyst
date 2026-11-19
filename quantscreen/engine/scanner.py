"""Phase 6: the scanner, ranked by measured edge.

Runs the engine on every market, keeps only cards the hard rules let through (LONG/SHORT), ranks them by expected value
= measured out-of-sample expectancy x conviction weight, then cost-adjusted R:R, and returns at most 5. With none, it
says "No trade" and lists the closest paper setups (a setup present, only the missing edge or one rule in the way).
"""
from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor

CONVICTION_WEIGHT = {"A+": 1.0, "A": 0.8, "B": 0.6, "C": 0.4}
UNIVERSE = ["US100", "QQQ", "US500", "OIL", "GOLD", "NVDA", "AAPL", "MSFT", "AMZN", "META", "GOOGL", "TSLA", "AVGO", "AMD", "NFLX", "BE",
            "PLTR", "MU", "CRWD", "MRVL"]
_CACHE: dict = {}
TTL_S = 300


def expected_value(card: dict) -> float:
    e = card.get("edge") or {}
    return float(e.get("avg_R") or 0) * CONVICTION_WEIGHT.get(card.get("conviction"), 0.4)


def scan(symbols: list | None = None, workers: int = 6) -> dict:
    from . import analyze
    syms = [s.upper() for s in (symbols or UNIVERSE)]
    key = ",".join(syms)
    hit = _CACHE.get(key)
    if hit and time.time() - hit[0] < TTL_S:
        return hit[1]

    def one(sym):
        try:
            return analyze(sym, "trade")
        except Exception as e:
            return {"ticker": sym, "action": "ERROR", "error": f"{type(e).__name__}: {e}"[:120]}
    with ThreadPoolExecutor(workers) as ex:
        cards = list(ex.map(one, syms))
    valid = [c for c in cards if c.get("action") in ("LONG", "SHORT")]
    valid.sort(key=lambda c: (-expected_value(c), -(c.get("risk_reward_t1") or 0)))
    near = [c for c in cards if c.get("setup_id") and c.get("action") in ("WAIT", "AVOID")]
    near.sort(key=lambda c: (c.get("action") == "AVOID", len(c.get("wait_reasons") or []), -(c.get("risk_reward_t1") or 0)))
    out = {"built_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "scanned": len(cards), "top": valid[:5], "near": near[:5],
           "errors": [c["ticker"] for c in cards if c.get("action") == "ERROR"],
           "summary": (f"{len(valid)} setup(s) pass every rule with a proven edge; showing the top {min(5, len(valid))}, ranked by measured "
                       "expectancy x conviction, then R:R." if valid else
                       "No trade: no setup passes every hard rule with a proven edge right now. The closest paper setups are listed below.")}
    _CACHE[key] = (time.time(), out)
    return out


def alerts(cards: list) -> list:
    """A/A+ calls only (with a proven edge, every rule passed): what an alert email carries."""
    return [c for c in cards if c.get("action") in ("LONG", "SHORT") and c.get("conviction") in ("A+", "A")]
