"""Import real trades.

Trading 212: the account history CSV (History > Export). Built from the documented columns
(Action, Time, Ticker, No. of shares, Price / share, Result, ...). NOT yet tested on one of your
files: check the first import against your account. Buys and sells are paired first-in first-out.

Generic: data/journal_template.csv columns, for FX Replay, CFDs or anything else:
date_open, date_close, symbol, side, entry, stop, exit, qty, fees, setup, notes
"""
from __future__ import annotations

import csv
import hashlib
import io
from collections import defaultdict, deque

import pandas as pd

from .db import Journal


def _f(x):
    try:
        return float(str(x).replace(",", "")) if str(x).strip() not in ("", "nan") else None
    except ValueError:
        return None


def _ts(x) -> int | None:
    try:
        return int(pd.Timestamp(x).tz_localize("UTC").timestamp()) if pd.Timestamp(x).tzinfo is None \
            else int(pd.Timestamp(x).timestamp())
    except Exception:
        return None


def _key(*parts) -> str:
    return hashlib.sha1("|".join(map(str, parts)).encode()).hexdigest()


def import_trading212(j: Journal, text: str) -> dict:
    rows = list(csv.DictReader(io.StringIO(text)))
    if not rows or "Action" not in rows[0]:
        raise ValueError("Not a Trading 212 history export (no 'Action' column)")
    lots: dict = defaultdict(deque)  # ticker -> open buys [qty, price, time]
    added = skipped = 0
    rows.sort(key=lambda r: r.get("Time", ""))
    for r in rows:
        act = (r.get("Action") or "").lower()
        tick = (r.get("Ticker") or "").upper()
        qty, px = _f(r.get("No. of shares")), _f(r.get("Price / share"))
        if not tick or not qty or not px:
            continue
        if "buy" in act:
            lots[tick].append([qty, px, r.get("Time")])
        elif "sell" in act:
            left = qty
            while left > 1e-12 and lots[tick]:
                lot = lots[tick][0]
                q = min(left, lot[0])
                tid = j.insert_trade(source="import", broker="Trading 212", symbol=tick, side="long", qty=q,
                                     open_utc=_ts(lot[2]), open_price=lot[1], close_utc=_ts(r.get("Time")), close_price=px,
                                     pnl=round((px - lot[1]) * q, 2), setup_id="t212-import",
                                     import_key=_key("t212", tick, lot[2], r.get("Time"), q, px))
                added += tid is not None
                skipped += tid is None
                lot[0] -= q
                left -= q
                if lot[0] <= 1e-12:
                    lots[tick].popleft()
    return {"added": added, "duplicates": skipped, "still_open": {k: sum(l[0] for l in v) for k, v in lots.items() if v}}


GENERIC_COLS = ["date_open", "date_close", "symbol", "side", "entry", "stop", "exit", "qty", "fees", "setup", "notes"]


def import_generic(j: Journal, text: str, broker: str = "manual") -> dict:
    rows = list(csv.DictReader(io.StringIO(text)))
    missing = [c for c in ("date_open", "symbol", "side", "entry", "exit") if rows and c not in rows[0]]
    if missing:
        raise ValueError(f"Missing columns: {', '.join(missing)}. Use data/journal_template.csv")
    added = dup = 0
    for r in rows:
        side = (r.get("side") or "long").strip().lower()
        side = "short" if side in ("short", "sell", "s") else "long"
        sgn = 1 if side == "long" else -1
        entry, exit_, stop = _f(r.get("entry")), _f(r.get("exit")), _f(r.get("stop"))
        if entry is None or exit_ is None:
            continue
        qty, fees = _f(r.get("qty")) or 1.0, _f(r.get("fees")) or 0.0
        risk = abs(entry - stop) if stop is not None else None
        rr = round((sgn * (exit_ - entry) - fees / qty) / risk, 3) if risk else None
        tid = j.insert_trade(source="import" if broker != "manual" else "manual", broker=broker, symbol=r["symbol"].strip().upper(),
                             side=side, qty=qty, open_utc=_ts(r["date_open"]), open_price=entry, close_utc=_ts(r.get("date_close") or r["date_open"]),
                             close_price=exit_, fees=fees, pnl=round(sgn * (exit_ - entry) * qty - fees, 2), stop=stop, r=rr,
                             setup_id=(r.get("setup") or "manual").strip(), notes=r.get("notes"),
                             import_key=_key(broker, r["date_open"], r["symbol"], side, entry, exit_, qty))
        added += tid is not None
        dup += tid is None
    return {"added": added, "duplicates": dup}
