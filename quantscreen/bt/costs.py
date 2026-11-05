"""Cost profiles for backtests. Costs are per trade, in price units, and charged in R."""
from __future__ import annotations

from ..data.costs import cost_row, round_trip

# Assumption until the user fills in their Trading 212 overnight funding (data/costs.csv)
CFD_OVERNIGHT_ASSUMED = {"long": 7.0, "short": 2.0}  # % a year of position value
PROFILE_NOTES = {
    "shares": "QQQ / stock share-trading costs from data/costs.csv (estimates, unconfirmed). No overnight fee.",
    "us100_cfd_est": ("US Tech 100 CFD: the US100 spread estimate from data/costs.csv scaled to QQQ's price, plus "
                      "overnight funding of 7%/yr long, 2%/yr short. ASSUMPTION: replace with your Trading 212 figures."),
}
US100_PER_QQQ = 40.6  # US100 price / QQQ price (Nov 2026); only used to scale the CFD spread


def trade_cost(profile: str, symbol: str, price: float, nights: int, side: int) -> float:
    if profile == "shares":
        return round_trip(symbol, price)
    if profile == "us100_cfd_est":
        row = cost_row("US100")
        spread = (row["round_trip"] or 0.0) / US100_PER_QQQ if symbol == "QQQ" else round_trip(symbol, price)
        pct = row["overnight_long"] if side > 0 else row["overnight_short"]
        pct = pct if pct is not None else CFD_OVERNIGHT_ASSUMED["long" if side > 0 else "short"]
        return spread + price * pct / 100 / 365 * max(nights, 0)
    raise ValueError(f"Unknown cost profile {profile}")
