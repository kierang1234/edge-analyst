"""Maps CFD / broker names (Trading 212, TradingView) to free data feeds.

cash: the index or spot series a CFD is quoted against (used for daily+ bars and,
      when fresh, the live price).
fut:  a ~24h futures feed used for intraday bars outside cash hours, shifted by
      the measured cash-futures basis so levels line up with the CFD.
tv:   TradingView symbol for the embedded chart.
session: "us" (09:30-16:00 ET cash session; day starts 18:00 ET), "fx" (24h,
      day starts 17:00 ET), "crypto" (24h, UTC day), "local" (exchange hours only).
"""
from __future__ import annotations

import re

INSTRUMENTS = {
    "US100": {"name": "Nasdaq 100 (US100 / NAS100)", "cash": "^NDX", "fut": "NQ=F", "tv": "OANDA:NAS100USD", "session": "us", "kind": "index"},
    "US500": {"name": "S&P 500 (US500 / SPX500)", "cash": "^GSPC", "fut": "ES=F", "tv": "OANDA:SPX500USD", "session": "us", "kind": "index"},
    "US30": {"name": "Dow Jones 30 (US30)", "cash": "^DJI", "fut": "YM=F", "tv": "OANDA:US30USD", "session": "us", "kind": "index"},
    "US2000": {"name": "Russell 2000 (US2000)", "cash": "^RUT", "fut": "RTY=F", "tv": "OANDA:US2000USD", "session": "us", "kind": "index"},
    "DE40": {"name": "DAX 40 (DE40 / GER40)", "cash": "^GDAXI", "fut": None, "tv": "OANDA:DE30EUR", "session": "local", "kind": "index"},
    "UK100": {"name": "FTSE 100 (UK100)", "cash": "^FTSE", "fut": None, "tv": "OANDA:UK100GBP", "session": "local", "kind": "index"},
    "JP225": {"name": "Nikkei 225 (JP225)", "cash": "^N225", "fut": None, "tv": "OANDA:JP225USD", "session": "local", "kind": "index"},
    "GOLD": {"name": "Gold (XAUUSD)", "cash": "GC=F", "fut": None, "tv": "OANDA:XAUUSD", "session": "fx", "kind": "commodity",
             "note": "Uses COMEX gold futures, which sit a few dollars above spot. Enter your Trading 212 price to align levels."},
    "SILVER": {"name": "Silver (XAGUSD)", "cash": "SI=F", "fut": None, "tv": "OANDA:XAGUSD", "session": "fx", "kind": "commodity",
               "note": "Uses COMEX silver futures. Enter your Trading 212 price to align levels."},
    "OIL": {"name": "Crude Oil WTI (OIL / USOIL)", "cash": "CL=F", "fut": None, "tv": "OANDA:WTICOUSD", "session": "fx", "kind": "commodity",
            "note": "Uses front-month WTI futures. Enter your Trading 212 price to align levels."},
    "BRENT": {"name": "Brent Crude (UKOIL)", "cash": "BZ=F", "fut": None, "tv": "OANDA:BCOUSD", "session": "fx", "kind": "commodity"},
    "NATGAS": {"name": "Natural Gas", "cash": "NG=F", "fut": None, "tv": "OANDA:NATGASUSD", "session": "fx", "kind": "commodity"},
    "BTCUSD": {"name": "Bitcoin (BTCUSD)", "cash": "BTC-USD", "fut": None, "tv": "BITSTAMP:BTCUSD", "session": "crypto", "kind": "crypto"},
    "ETHUSD": {"name": "Ethereum (ETHUSD)", "cash": "ETH-USD", "fut": None, "tv": "BITSTAMP:ETHUSD", "session": "crypto", "kind": "crypto"},
    "VIX": {"name": "Volatility Index (VIX)", "cash": "^VIX", "fut": None, "tv": "TVC:VIX", "session": "local", "kind": "index"},
}

ALIASES = {
    "NASDAQ": "US100", "NASDAQ100": "US100", "NAS100": "US100", "NAS": "US100", "NDX": "US100", "USTEC": "US100", "NQ": "US100", "US100CASH": "US100",
    "SP500": "US500", "S&P500": "US500", "S&P": "US500", "SPX": "US500", "SPX500": "US500", "ES": "US500", "US500CASH": "US500",
    "DOW": "US30", "DOWJONES": "US30", "DJI": "US30", "DJ30": "US30", "WS30": "US30", "YM": "US30",
    "RUSSELL": "US2000", "RUSSELL2000": "US2000", "RUT": "US2000", "US2K": "US2000",
    "DAX": "DE40", "GER40": "DE40", "GER30": "DE40", "DE30": "DE40", "FTSE": "UK100", "FTSE100": "UK100",
    "NIKKEI": "JP225", "JPN225": "JP225", "XAUUSD": "GOLD", "XAU": "GOLD", "XAGUSD": "SILVER", "XAG": "SILVER",
    "USOIL": "OIL", "WTI": "OIL", "CRUDE": "OIL", "CRUDEOIL": "OIL", "UKOIL": "BRENT", "NATURALGAS": "NATGAS", "NG": "NATGAS",
    "BTC": "BTCUSD", "BITCOIN": "BTCUSD", "XBTUSD": "BTCUSD", "ETH": "ETHUSD", "ETHEREUM": "ETHUSD",
}

FX_RE = re.compile(r"^(USD|EUR|GBP|JPY|AUD|NZD|CAD|CHF|SEK|NOK|ZAR|MXN|SGD|HKD|TRY|PLN)(USD|EUR|GBP|JPY|AUD|NZD|CAD|CHF|SEK|NOK|ZAR|MXN|SGD|HKD|TRY|PLN)$")


def resolve(query: str) -> dict:
    """Turn what a trader types ('nasdaq', 'US100', 'gold', 'EURUSD', 'QQQ') into a feed spec."""
    raw = (query or "").strip()
    q = re.sub(r"[\s/_\-.]", "", raw.upper()).lstrip("$")
    if not q or len(q) > 15:
        raise ValueError(f"'{raw}' isn't a market I recognise")
    key = ALIASES.get(q, q)
    if key in INSTRUMENTS:
        return {"symbol": key, **INSTRUMENTS[key]}
    m = FX_RE.match(q)
    if m:
        return {"symbol": q, "name": f"{m.group(1)}/{m.group(2)}", "cash": f"{q}=X", "fut": None,
                "tv": f"FX:{q}", "session": "fx", "kind": "fx"}
    if not re.match(r"^[A-Z0-9][A-Z0-9.=^]{0,11}$", raw.strip().upper()):
        raise ValueError(f"'{raw}' isn't a market I recognise")
    t = raw.strip().upper()
    return {"symbol": t, "name": t, "cash": t, "fut": None, "tv": t, "session": "us", "kind": "stock/etf"}


QUICK_MARKETS = ["US100", "US500", "US30", "GOLD", "OIL", "EURUSD", "GBPUSD", "BTCUSD", "DE40", "UK100", "QQQ", "SPY"]
