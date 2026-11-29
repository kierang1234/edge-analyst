"""Trading 212 CFD costs for the research harness (validation_v3 'costs').

Every market is priced as the CFD it stands for: the spread (+ slippage) from data/costs.csv, scaled to the proxy's price, plus
overnight financing for each night held at the underlying CFD's T212 rate. `mult` scales spread and `fin_mult` financing (stress).
"""
from __future__ import annotations

import json
from pathlib import Path

from quantscreen.data.costs import cost_row

ROOT = Path(__file__).resolve().parents[2]
OBJ = json.loads((ROOT / "config" / "objective.json").read_text())
FALLBACK_LONG = OBJ["financing"]["benchmark_pct_yr"] + OBJ["financing"]["markup_pct_yr"]
FALLBACK_SHORT = max(0.0, OBJ["financing"]["markup_pct_yr"] - OBJ["financing"]["benchmark_pct_yr"])
EXTRA_SLIP_PCT = 0.01  # % of price, where the row has no slippage figure (estimate)

# proxy -> (spread source, price ratio of underlying to proxy or None when the row is already % of price, financing row)
MAP = {
    "QQQ": ("US100", 40.6, "US100"), "SPY": ("US500", 10.0, "US500"),
    "DIA": ("DIA", None, "US500"), "IWM": ("IWM", None, "US500"),
    "GLD": ("GLD", None, "GOLD"), "SLV": ("SLV", None, "SILVER"), "USO": ("USO", None, "BRENT"), "UNG": ("UNG", None, "NATGAS"),
    "GC=F": ("GOLD", 1.0, "GOLD"), "CL=F": ("OIL", 1.0, "BRENT"), "EURUSD=X": ("EURUSD", 1.0, None),
    "HYG": ("STOCK", None, "STOCK"), "TLT": ("STOCK", None, "STOCK"),
}


def describe(symbol: str) -> dict:
    src, ratio, fin = MAP.get(symbol, ("STOCK", None, "STOCK"))
    r, f = cost_row(src), (cost_row(fin) if fin else None)
    return {"spread_row": src, "confirmed": bool(r.get("confirmed")), "financing_row": fin,
            "financing_confirmed": bool(f and f.get("overnight_long") is not None)}


def spread_price(symbol: str, price: float) -> float:
    """Round trip spread + slippage in the proxy's price units."""
    src, ratio, _ = MAP.get(symbol, ("STOCK", None, "STOCK"))
    r = cost_row(src)
    rt = r["round_trip"] or 0.0
    if r["unit"] == "pct":
        return rt / 100 * price
    slip = 0.0 if r.get("slippage") not in (None, "") else EXTRA_SLIP_PCT / 100 * price
    return rt / (ratio or 1.0) + slip


def financing_pct_yr(symbol: str, side: int) -> float:
    _, _, fin = MAP.get(symbol, ("STOCK", None, "STOCK"))
    if fin is None:  # FX: no published figure in the table
        return 2.5
    r = cost_row(fin)
    v = r["overnight_long"] if side > 0 else r["overnight_short"]
    if v is None:
        v = FALLBACK_LONG if side > 0 else FALLBACK_SHORT
    return float(v)


def cost_price(symbol: str, price: float, nights: int, side: int, mult: float = 1.0, fin_mult: float = 1.0) -> float:
    """Whole round-trip cost of one trade, in price units."""
    fin = price * financing_pct_yr(symbol, side) / 100 / 365 * max(int(nights), 0)
    return spread_price(symbol, price) * mult + fin * fin_mult


def financing_price(symbol: str, price: float, nights: int, side: int) -> float:
    return price * financing_pct_yr(symbol, side) / 100 / 365 * max(int(nights), 0)
