"""The user's Take or Skip for an alert, with an optional reason. It records a choice and nothing else: no order is ever placed.

Each e-mail's link carries a signature made for that alert alone (from PUSH_SECRET, which stays in .env.local and on Render), so nobody else can
answer, and a leaked link opens one alert only. Opening a link never records anything: the page asks for a tap first (mail programs open links by themselves).
"""
from __future__ import annotations

import hashlib
import hmac
import os

import pandas as pd

from .store import code, ensure_online, parse

SITE = "https://edge-analyst.onrender.com"
TABLE = "CREATE TABLE IF NOT EXISTS scanner_choices (code TEXT PRIMARY KEY, choice TEXT, reason TEXT, chosen_utc TEXT)"
CHOICES = ("take", "skip")
MAX_REASON = 300


def _secret() -> bytes:
    from ..data.alpaca import load_dotenv
    load_dotenv()
    return os.environ.get("PUSH_SECRET", "").strip().encode()


def sign(c: str) -> str | None:
    s = _secret()
    return hmac.new(s, b"scanner-choice:" + c.encode(), hashlib.sha256).hexdigest()[:32] if s else None


def valid(c: str, given: str) -> bool:
    s = sign(c)
    return bool(s) and hmac.compare_digest(s.encode(), str(given).encode())


def links(alert_id: str) -> dict | None:
    """{"take": url, "skip": url}, or None without the secret."""
    c = code(alert_id)
    s = sign(c)
    return s and {k: f"{SITE}/scanner/{c}/{s}?c={k}" for k in CHOICES}


def _journal(j):
    from ..journal import Journal
    return j or Journal()


def get(c: str, journal=None) -> tuple:
    """(alert or None, choice or None)."""
    j = _journal(journal)
    ensure_online(j)
    with j.conn() as db:
        db.execute(TABLE)
        a = db.execute("SELECT * FROM scanner_alerts WHERE code = ?", (c,)).fetchall()
        x = db.execute("SELECT * FROM scanner_choices WHERE code = ?", (c,)).fetchall()
    return (parse(a[0]) if a else None), (dict(x[0]) if x else None)


def record(c: str, choice: str, reason: str = "", journal=None, now: pd.Timestamp | None = None) -> str:
    """"saved", or why not. A choice can change until the alert's result is known, never after it."""
    if choice not in CHOICES:
        return "Choose Take or Skip."
    j = _journal(journal)
    a, _ = get(c, j)
    if a and a["outcome"]:
        return "This one is already finished, so the choice can't change now."
    now = now or pd.Timestamp.now(tz="UTC")
    with j.conn() as db:
        db.execute("INSERT INTO scanner_choices (code, choice, reason, chosen_utc) VALUES (?, ?, ?, ?) ON CONFLICT (code) DO UPDATE SET "
                   "choice = excluded.choice, reason = excluded.reason, chosen_utc = excluded.chosen_utc", (c, choice, " ".join(reason.split())[:MAX_REASON], now.isoformat()))
    return "saved"


def everything(journal=None) -> tuple:
    """(all alerts, choices by code) from the online journal."""
    j = _journal(journal)
    ensure_online(j)
    with j.conn() as db:
        db.execute(TABLE)
        rows = [parse(r) for r in db.execute("SELECT * FROM scanner_alerts ORDER BY known_utc").fetchall()]
        ch = {r["code"]: dict(r) for r in db.execute("SELECT * FROM scanner_choices").fetchall()}
    return rows, ch
