"""What the data layer covers, with the caveats attached."""
from __future__ import annotations

QQQ_PROXY = {
    "symbol": "QQQ",
    "proxy_for": "Trading 212 US Tech 100 CFD",
    "note": ("QQQ is an ETF that tracks the Nasdaq-100. Your US Tech 100 CFD tracks the same index but "
             "its price is about 40x QQQ's, it trades nearly 24 hours, and it carries Trading 212's spread "
             "and overnight funding. Use QQQ for direction and timing tests, not for exact levels."),
}

# Large, liquid Nasdaq-100 members, picked from today's index. Not point-in-time.
NASDAQ100_LIQUID = [
    "AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "AVGO", "TSLA", "COST", "NFLX",
    "AMD", "PEP", "ADBE", "CSCO", "TMUS", "QCOM", "INTC", "TXN", "AMGN", "INTU",
    "AMAT", "MU", "ISRG", "BKNG", "LRCX", "PANW", "ADI", "GILD", "MRVL", "CRWD",
]

SURVIVORSHIP = ("Survivorship bias: this list is today's Nasdaq-100 members only. Stocks that were "
                "removed, went bankrupt or were taken over are missing, so back-tests on it are biased "
                "upward. Treat stock results as optimistic until tested on point-in-time membership.")


def universe() -> dict:
    return {"proxy": QQQ_PROXY, "symbols": [QQQ_PROXY["symbol"]] + NASDAQ100_LIQUID, "survivorship": SURVIVORSHIP}
