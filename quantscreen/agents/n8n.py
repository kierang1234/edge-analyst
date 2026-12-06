"""Phase 2: hand each sent alert to the user's n8n workflow (self-hosted on the Mac, reached through a tunnel), which adds headlines
from Yahoo Finance's free RSS feed and sends a push through ntfy (n8n/edge-alerts.json).

This is an EXTRA path. The e-mail and the Web Push are still sent directly from GitHub Actions first, so nothing is lost when the Mac is
asleep and the webhook doesn't answer. One POST per alert e-mail, 6-second timeout, never raises. Off unless N8N_WEBHOOK_URL is set.
Secrets: N8N_WEBHOOK_URL (the tunnel URL + /webhook/edge-alert) and N8N_WEBHOOK_SECRET (sent as the X-Edge-Secret header; n8n's
Header Auth credential checks it). Neither is ever printed."""
from __future__ import annotations

import time

import requests

from . import _env, config

SITE = "https://edge-analyst.onrender.com/?m=trade"
FIELDS = ("market", "symbol", "side", "name", "strategy", "status", "order", "entry", "stop", "t1", "t2", "r_t1", "r_t2", "code",
          "valid_until", "invalidation", "family_label", "verdict", "history_text")


def news_ticker(setup: dict) -> str | None:
    """The Yahoo symbol whose headlines fit the market (US100 -> ^NDX, GOLD -> GC=F, NVDA -> NVDA)."""
    from ..instruments import resolve
    for q in (setup.get("symbol"), setup.get("market")):
        if not q:
            continue
        try:
            s = resolve(str(q))
            return s.get("cash") or s.get("symbol")
        except Exception:
            continue
    return None


def payload(setups: list, cfg: dict | None = None) -> dict:
    cfg = cfg or config()
    show_ai = cfg["enabled"] and not cfg["shadow"]  # shadow mode: reviews stay in the log, never in messages
    rows = []
    for s in setups:
        r = {k: s.get(k) for k in FIELDS}
        r["news_ticker"] = news_ticker(s)
        a = s.get("agent") or {}
        r["ai"] = ({"status": a.get("status"), "score": a.get("score"), "verdict": a.get("verdict"), "summary": a.get("summary"),
                    "red_flags": (a.get("red_flags") or [])[:3], "gate": (a.get("gate") or {}).get("label")} if show_ai and a else None)
        rows.append(r)
    return {"source": "edge-analyst", "sent_utc": int(time.time()), "site": SITE, "setups": rows,
            "note": "Analysis only: Edge Analyst never places trades. Past results are not forecasts."}


def post(setups: list, log=print, http=requests.post) -> bool:
    url = _env("N8N_WEBHOOK_URL", "")
    if not url or not setups:
        return False
    try:
        r = http(url, json=payload(setups), headers={"X-Edge-Secret": _env("N8N_WEBHOOK_SECRET", "")}, timeout=6)
        ok = 200 <= r.status_code < 300
        log(f"n8n: {'delivered' if ok else f'HTTP {r.status_code}'} ({len(setups)} setups)")
        return ok
    except requests.RequestException as e:
        log(f"n8n: not reachable ({type(e).__name__}); e-mail and Web Push already sent")
        return False
