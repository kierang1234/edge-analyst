"""Cost profiles for backtests. Costs are per trade, in price units, and charged in R."""
from __future__ import annotations

from ..data.costs import cost_row, round_trip

# Assumption until the user fills in their Trading 212 overnight funding (data/costs.csv)
CFD_OVERNIGHT_ASSUMED = {"long": 7.0, "short": 2.0}  # % a year of position value
PROFILE_NOTES = {
    "shares": ("QQQ / stock share-trading costs from data/costs.csv (estimates, unconfirmed). No overnight fee. "
               "Before 9 Apr 2001 (fractional prices): 0.30% of price round trip."),
    "us100_cfd_est": ("US Tech 100 CFD: the US100 spread estimate from data/costs.csv scaled to QQQ's price, plus "
                      "overnight funding of 7%/yr long, 2%/yr short. ASSUMPTION: replace with your Trading 212 figures."),
    "gold_cfd": ("Trading 212 gold CFD: the GOLD row's spread + slippage (points, T212's published average spread, 22 Nov 2026) on the "
                 "gold future's price, plus the GOLD row's overnight fee for each night held (15%/yr long, 4.05%/yr short)."),
    "stock_cfd": ("Trading 212 US stock CFD: the STOCK row's spread + slippage (T212's published average spreads, 22 Nov 2026) plus "
                  "its overnight fee for each night held (0.0694% a night long, 0.0251% short)."),
    "eu_index_cfd": ("Trading 212 European index CFDs (strategy search round 30, 8 Dec 2026): the research harness's convention "
                     "(research/harness/costs._index_pct: DE40's published spread as a % of the level; UK100's for ^FTSE; DE40's % for "
                     "other indices, an estimate) plus the row's overnight fee per night held. The US pre-decimal stock spread is not "
                     "applied: it never concerned European indices."),
    "index_cfd": ("Trading 212 index CFDs (strategy search round 33, 9 Dec 2026): the same spread convention as eu_index_cfd (the "
                  "index's own row in data/costs.csv as a % of today's level; US30 and US2000 rows are unconfirmed estimates) plus the "
                  "row's overnight fee per night held; a row with no listed fee (US30, US2000) is charged US500's fee, so multi-night "
                  "holds are never free."),
}
US100_PER_QQQ = 40.6  # US100 price / QQQ price (Nov 2026); only used to scale the CFD spread


# US stocks quoted in fractions until 9 April 2001: spreads were far wider than today's
DECIMAL_DATE = "2001-04-09"
PRE_DECIMAL_PCT = 0.30  # round trip % of price before decimalisation (assumption; replaces the modern rate)


def trade_cost(profile: str, symbol: str, price: float, nights: int, side: int, when=None) -> float:
    if profile == "eu_index_cfd":
        from research.harness.costs import INDEX_ROW, _index_pct  # run from the repo root (as research/search/run.py is)
        row = cost_row(INDEX_ROW.get(symbol, "DE40"))
        pct = row["overnight_long"] if side > 0 else row["overnight_short"]
        return price * _index_pct(symbol) + price * (pct or 0) / 100 / 365 * max(nights, 0)
    if profile == "index_cfd":
        from research.harness.costs import INDEX_ROW, _index_pct
        row = cost_row(INDEX_ROW.get(symbol, "DE40"))
        key = "overnight_long" if side > 0 else "overnight_short"
        pct = row[key] if row[key] is not None else cost_row("US500")[key]
        return price * _index_pct(symbol) + price * (pct or 0) / 100 / 365 * max(nights, 0)
    if when is not None and str(when)[:10] < DECIMAL_DATE:
        base = price * PRE_DECIMAL_PCT / 100
        if profile == "us100_cfd_est":
            row = cost_row("US100")
            pct = row["overnight_long"] if side > 0 else row["overnight_short"]
            pct = pct if pct is not None else CFD_OVERNIGHT_ASSUMED["long" if side > 0 else "short"]
            base += price * pct / 100 / 365 * max(nights, 0)
        return base
    if profile == "shares":
        return round_trip(symbol, price)
    if profile == "stock_cfd":
        row = cost_row("STOCK")
        pct = row["overnight_long"] if side > 0 else row["overnight_short"]
        return round_trip("STOCK", price) + price * (pct or 0) / 100 / 365 * max(nights, 0)
    if profile == "gold_cfd":  # strategy search round 22 (6 Dec 2026): gold swing trades held for days to weeks
        row = cost_row("GOLD")
        pct = row["overnight_long"] if side > 0 else row["overnight_short"]
        return round_trip("GOLD", price) + price * (pct or 0) / 100 / 365 * max(nights, 0)
    if profile == "us100_cfd_est":
        row = cost_row("US100")
        spread = (row["round_trip"] or 0.0) / US100_PER_QQQ if symbol == "QQQ" else round_trip(symbol, price)
        pct = row["overnight_long"] if side > 0 else row["overnight_short"]
        pct = pct if pct is not None else CFD_OVERNIGHT_ASSUMED["long" if side > 0 else "short"]
        return spread + price * pct / 100 / 365 * max(nights, 0)
    raise ValueError(f"Unknown cost profile {profile}")
