"""Trading cost table (data/costs.csv): spread, slippage and overnight fees per market.

Costs are round trip, in price units (unit=points) or % of price (unit=pct). Until you fill in
`spread`, the row's `estimate_total` (spread + slippage) is used and the result is flagged
unconfirmed. Overnight fees are % a year of the position's value, charged per night held.
"""
from __future__ import annotations

import csv
import warnings
from functools import lru_cache
from pathlib import Path

COSTS_CSV = Path(__file__).resolve().parents[2] / "data" / "costs.csv"


def _f(x):
    try:
        return float(x) if str(x).strip() != "" else None
    except ValueError:
        return None


def load_costs(path: str | None = None) -> dict:
    return _load(str(path or COSTS_CSV))


@lru_cache(maxsize=4)
def _load(path: str) -> dict:
    out = {}
    with open(path, newline="") as fh:
        for row in csv.DictReader(fh):
            spread, slip, est = _f(row["spread"]), _f(row["slippage"]), _f(row["estimate_total"])
            filled = spread is not None
            out[row["market"].upper()] = {
                **row, "unit": row["unit"].strip(),
                "round_trip": (spread + (slip or 0)) if filled else est,
                "overnight_long": _f(row["overnight_long_pct_yr"]), "overnight_short": _f(row["overnight_short_pct_yr"]),
                "commission": _f(row["commission"]) or 0.0,
                "confirmed": row["confirmed"].strip().lower() == "true" and filled,
            }
    unconfirmed = sorted(k for k, v in out.items() if not v["confirmed"])
    if unconfirmed:
        warnings.warn(f"Unconfirmed trading costs (estimates in use): {', '.join(unconfirmed)}", stacklevel=2)
    return out


_KIND_ROW = {"index": "INDEX_DEFAULT", "fx": "FX_DEFAULT", "commodity": "COMMODITY_DEFAULT"}


@lru_cache(maxsize=512)
def _kind(market: str) -> str | None:
    try:
        from ..instruments import resolve
        return resolve(market).get("kind")
    except Exception:
        return None


def cost_row(market: str) -> dict:
    """The market's own row; else its asset class's default (index / FX / commodity, estimates); else the stock CFD row.
    Fix 4 Dec 2026: every market without a row used to get the STOCK row (0.31%), so FX pairs, smaller indices and soft
    commodities were charged 6-30x their real spread (USDCAD 1.4R, Dollar Index 2.2R on one trade)."""
    t = load_costs()
    m = market.upper()
    if m in t:
        return t[m]
    row = _KIND_ROW.get(_kind(m) or "")
    return t.get(row) if row and row in t else t["STOCK"]


def round_trip(market: str, price: float) -> float:
    """Spread + slippage + commission for one round trip, in price units."""
    r = cost_row(market)
    base = r["round_trip"] or 0.0
    if r["unit"] == "pct":
        base = base / 100 * price
    return base + r["commission"]


def overnight(market: str, price: float, nights: int, side: str = "long") -> float | None:
    """Funding for holding `nights` nights, in price units. None if the fee isn't filled in."""
    r = cost_row(market)
    pct = r["overnight_long"] if side == "long" else r["overnight_short"]
    if pct is None:
        return None
    return price * pct / 100 / 365 * nights


def cost_r(market: str, price: float, risk_points: float, nights: int = 0, side: str = "long") -> dict:
    """Total cost of a trade in R (multiples of the risk), with what's estimated or missing."""
    rt = round_trip(market, price)
    on = overnight(market, price, nights, side) if nights else 0.0
    r = cost_row(market)
    return {"cost_points": rt + (on or 0.0), "cost_r": (rt + (on or 0.0)) / risk_points if risk_points else None,
            "confirmed": r["confirmed"], "overnight_missing": nights > 0 and on is None,
            "market_row": r["market"]}
