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


TOP_N = 3  # Phase 5: the top 3


def expected_value(card: dict) -> float:
    """Expected R for the setup in the current regime (Phase 5 playbook, shrunk), else the measured expectancy x conviction."""
    pb = card.get("playbook") or {}
    if pb.get("expected_r") is not None:
        return float(pb["expected_r"]) * (pb.get("size_factor") or 0)
    e = card.get("edge") or {}
    return float(e.get("avg_R") or 0) * CONVICTION_WEIGHT.get(card.get("conviction"), 0.4)


def best_elsewhere(symbol: str) -> dict:
    """The best proven trade on another market from the latest engine scan (cached; no new scan is started)."""
    if not _CACHE:
        return {"text": "Not scanned yet: run the engine scan to see the best trade elsewhere.", "card": None}
    built, out = max(_CACHE.values(), key=lambda x: x[0])
    others = [c for c in out["top"] if c.get("ticker") != symbol]
    age = int((time.time() - built) / 60)
    if others:
        c = others[0]
        return {"text": f"{c['ticker']}: {c['action']} {c.get('setup')} (scan {age} min ago)", "card": {k: c.get(k) for k in ("ticker", "action", "setup", "conviction", "entry", "stop", "targets", "playbook")}}
    return {"text": f"None: no proven setup passes every rule on the {out['scanned']} markets scanned {age} min ago.", "card": None}


def scan(symbols: list | None = None, workers: int = 6) -> dict:
    from . import analyze
    syms = [s.upper() for s in (symbols or UNIVERSE)]
    key = ",".join(syms)
    hit = _CACHE.get(key)
    if hit and time.time() - hit[0] < TTL_S:
        return hit[1]

    def one(sym):
        try:
            from ..book.live import tag
            return tag(analyze(sym, "trade"))
        except Exception as e:
            return {"ticker": sym, "action": "ERROR", "error": f"{type(e).__name__}: {e}"[:120]}
    with ThreadPoolExecutor(workers) as ex:
        cards = list(ex.map(one, syms))
    valid = [c for c in cards if c.get("action") in ("LONG", "SHORT")]
    valid.sort(key=lambda c: (-expected_value(c), -(c.get("risk_reward_t1") or 0)))
    near = [c for c in cards if c.get("setup_id") and c.get("action") in ("WAIT", "AVOID")]
    near.sort(key=lambda c: (c.get("action") == "AVOID", len(c.get("wait_reasons") or []), -(c.get("risk_reward_t1") or 0)))
    out = {"built_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "scanned": len(cards), "top": valid[:TOP_N], "near": near[:TOP_N],
           "errors": [c["ticker"] for c in cards if c.get("action") == "ERROR"],
           "summary": (f"{len(valid)} setup(s) pass every rule with a proven edge; showing the top {min(TOP_N, len(valid))}, ranked by expected R "
                       "in the current regime x size by edge, then R:R." if valid else
                       "No trade: no setup passes every hard rule with a proven edge right now. The closest paper setups are listed below.")}
    _CACHE[key] = (time.time(), out)
    return out


def alerts(cards: list) -> list:
    """A/A+ calls only (with a proven edge, every rule passed): what an alert email carries."""
    return [c for c in cards if c.get("action") in ("LONG", "SHORT") and c.get("conviction") in ("A+", "A")]
