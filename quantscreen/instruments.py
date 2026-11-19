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
    "US100": {"name": "Nasdaq 100 (US100 / NAS100)", "cash": "^NDX", "fut": "NQ=F", "tv": "OANDA:NAS100USD", "session": "us", "kind": "index",
              "note": "Analysed on the Nasdaq 100 cash index and its NQ futures (24-hour bars, shifted to the cash level). Your Trading 212 CFD has its own price and spread, and charges overnight funding: enter your Trading 212 price to align the levels."},
    "US500": {"name": "S&P 500 (US500 / SPX500)", "cash": "^GSPC", "fut": "ES=F", "tv": "OANDA:SPX500USD", "session": "us", "kind": "index",
              "note": "Analysed on the S&P 500 cash index and its ES futures (24-hour bars, shifted to the cash level). Your Trading 212 CFD has its own price and spread, and charges overnight funding: enter your Trading 212 price to align the levels."},
    "US30": {"name": "Dow Jones 30 (US30)", "cash": "^DJI", "fut": "YM=F", "tv": "OANDA:US30USD", "session": "us", "kind": "index",
              "note": "Analysed on the Dow Jones cash index and its YM futures (24-hour bars, shifted to the cash level). Your Trading 212 CFD has its own price and spread, and charges overnight funding: enter your Trading 212 price to align the levels."},
    "US2000": {"name": "Russell 2000 (US2000)", "cash": "^RUT", "fut": "RTY=F", "tv": "OANDA:US2000USD", "session": "us", "kind": "index",
              "note": "Analysed on the Russell 2000 cash index and its RTY futures (24-hour bars, shifted to the cash level). Your Trading 212 CFD has its own price and spread, and charges overnight funding: enter your Trading 212 price to align the levels."},
    "DE40": {"name": "DAX 40 (DE40 / GER40)", "cash": "^GDAXI", "fut": None, "tv": "OANDA:DE30EUR", "session": "local", "kind": "index"},
    "UK100": {"name": "FTSE 100 (UK100)", "cash": "^FTSE", "fut": None, "tv": "OANDA:UK100GBP", "session": "local", "kind": "index"},
    "JP225": {"name": "Nikkei 225 (JP225)", "cash": "^N225", "fut": None, "tv": "OANDA:JP225USD", "session": "local", "kind": "index"},
    "GOLD": {"name": "Gold (XAUUSD)", "cash": "GC=F", "fut": None, "tv": "OANDA:XAUUSD", "session": "fx", "kind": "commodity",
             "note": "Uses COMEX gold futures, which sit a few dollars above spot. Enter your Trading 212 price to align levels."},
    "SILVER": {"name": "Silver (XAGUSD)", "cash": "SI=F", "fut": None, "tv": "OANDA:XAGUSD", "session": "fx", "kind": "commodity",
               "note": "Uses COMEX silver futures. Enter your Trading 212 price to align levels."},
    "OIL": {"name": "Crude Oil WTI (OIL / USOIL)", "cash": "CL=F", "fut": None, "tv": "OANDA:WTICOUSD", "session": "fx", "kind": "commodity",
            "note": "Analysed on front-month WTI futures (CL). The Trading 212 oil CFD has its own price, spread, overnight funding and roll dates: enter your Trading 212 price to align levels."},
    "BRENT": {"name": "Brent Crude (UKOIL)", "cash": "BZ=F", "fut": None, "tv": "OANDA:BCOUSD", "session": "fx", "kind": "commodity",
              "note": "Analysed on front-month Brent futures (BZ). The Trading 212 CFD price, spread and funding differ: enter your Trading 212 price to align levels."},
    "NATGAS": {"name": "Natural Gas", "cash": "NG=F", "fut": None, "tv": "OANDA:NATGASUSD", "session": "fx", "kind": "commodity"},
    "BTCUSD": {"name": "Bitcoin (BTCUSD)", "cash": "BTC-USD", "fut": None, "tv": "BITSTAMP:BTCUSD", "session": "crypto", "kind": "crypto"},
    "ETHUSD": {"name": "Ethereum (ETHUSD)", "cash": "ETH-USD", "fut": None, "tv": "BITSTAMP:ETHUSD", "session": "crypto", "kind": "crypto"},
    "NL25": {"name": "Netherlands 25", "cash": "^AEX", "fut": None, "tv": "^AEX", "session": "local", "kind": "index"},
    "EU50": {"name": "EU 50", "cash": "^STOXX50E", "fut": None, "tv": "^STOXX50E", "session": "local", "kind": "index"},
    "USA400": {"name": "USA Mid Cap 400", "cash": "^MID", "fut": None, "tv": "^MID", "session": "local", "kind": "index"},
    "FR40": {"name": "France 40", "cash": "^FCHI", "fut": None, "tv": "^FCHI", "session": "local", "kind": "index"},
    "ITA40": {"name": "Italy 40", "cash": "FTSEMIB.MI", "fut": None, "tv": "FTSEMIB.MI", "session": "local", "kind": "index"},
    "HK50": {"name": "Hong Kong 50", "cash": "^HSI", "fut": None, "tv": "^HSI", "session": "local", "kind": "index"},
    "SPAIN35": {"name": "Spain 35", "cash": "^IBEX", "fut": None, "tv": "^IBEX", "session": "local", "kind": "index"},
    "USDOLLAR": {"name": "Dollar Index", "cash": "DX-Y.NYB", "fut": None, "tv": "DX-Y.NYB", "session": "local", "kind": "index"},
    "COFFEE": {"name": "Coffee", "cash": "KC=F", "fut": None, "tv": "KC=F", "session": "fx", "kind": "commodity", "note": "Uses the front-month future, which can differ from the Trading 212 contract."},
    "COCOA": {"name": "Cocoa", "cash": "CC=F", "fut": None, "tv": "CC=F", "session": "fx", "kind": "commodity", "note": "Uses the front-month future, which can differ from the Trading 212 contract."},
    "COTTON": {"name": "Cotton", "cash": "CT=F", "fut": None, "tv": "CT=F", "session": "fx", "kind": "commodity", "note": "Uses the front-month future, which can differ from the Trading 212 contract."},
    "SUGAR": {"name": "Sugar", "cash": "SB=F", "fut": None, "tv": "SB=F", "session": "fx", "kind": "commodity", "note": "Uses the front-month future, which can differ from the Trading 212 contract."},
    "PLATINUM": {"name": "Platinum", "cash": "PL=F", "fut": None, "tv": "PL=F", "session": "fx", "kind": "commodity", "note": "Uses the front-month future, which can differ from the Trading 212 contract."},
    "CORN": {"name": "Corn", "cash": "ZC=F", "fut": None, "tv": "ZC=F", "session": "fx", "kind": "commodity", "note": "Uses the front-month future, which can differ from the Trading 212 contract."},
    "SOYBEAN": {"name": "Soybean", "cash": "ZS=F", "fut": None, "tv": "ZS=F", "session": "fx", "kind": "commodity", "note": "Uses the front-month future, which can differ from the Trading 212 contract."},
    "SOYOIL": {"name": "Soybean Oil", "cash": "ZL=F", "fut": None, "tv": "ZL=F", "session": "fx", "kind": "commodity", "note": "Uses the front-month future, which can differ from the Trading 212 contract."},
    "SOYMEAL": {"name": "Soybean Meal", "cash": "ZM=F", "fut": None, "tv": "ZM=F", "session": "fx", "kind": "commodity", "note": "Uses the front-month future, which can differ from the Trading 212 contract."},
    "CHWHEAT": {"name": "Chicago SRW Wheat", "cash": "ZW=F", "fut": None, "tv": "ZW=F", "session": "fx", "kind": "commodity", "note": "Uses the front-month future, which can differ from the Trading 212 contract."},
    "FCATTLE": {"name": "Feeder Cattle", "cash": "GF=F", "fut": None, "tv": "GF=F", "session": "fx", "kind": "commodity", "note": "Uses the front-month future, which can differ from the Trading 212 contract."},
    "LCATTLE": {"name": "Live Cattle", "cash": "LE=F", "fut": None, "tv": "LE=F", "session": "fx", "kind": "commodity", "note": "Uses the front-month future, which can differ from the Trading 212 contract."},
    "LEANHOG": {"name": "Lean Hog", "cash": "HE=F", "fut": None, "tv": "HE=F", "session": "fx", "kind": "commodity", "note": "Uses the front-month future, which can differ from the Trading 212 contract."},
    "LUMBER": {"name": "Lumber", "cash": "LBR=F", "fut": None, "tv": "LBR=F", "session": "fx", "kind": "commodity", "note": "Uses the front-month future, which can differ from the Trading 212 contract."},
    "SWISS20": {"name": "Switzerland 20", "cash": "^SSMI", "fut": None, "tv": "^SSMI", "session": "local", "kind": "index"},
    "GASOLINE": {"name": "Gasoline", "cash": "RB=F", "fut": None, "tv": "RB=F", "session": "fx", "kind": "commodity", "note": "Uses the front-month future, which can differ from the Trading 212 contract."},
    "RICE": {"name": "Rough Rice", "cash": "ZR=F", "fut": None, "tv": "ZR=F", "session": "fx", "kind": "commodity", "note": "Uses the front-month future, which can differ from the Trading 212 contract."},
    "UBOND": {"name": "US Treasury Ultra Bond", "cash": "UB=F", "fut": None, "tv": "UB=F", "session": "fx", "kind": "commodity", "note": "Uses the front-month future, which can differ from the Trading 212 contract."},
    "USBOND": {"name": "US Treasury Bond", "cash": "ZB=F", "fut": None, "tv": "ZB=F", "session": "fx", "kind": "commodity", "note": "Uses the front-month future, which can differ from the Trading 212 contract."},
    "US10YR": {"name": "US Treasury Note 10YR", "cash": "ZN=F", "fut": None, "tv": "ZN=F", "session": "fx", "kind": "commodity", "note": "Uses the front-month future, which can differ from the Trading 212 contract."},
    "US5YR": {"name": "US Treasury Note 5YR", "cash": "ZF=F", "fut": None, "tv": "ZF=F", "session": "fx", "kind": "commodity", "note": "Uses the front-month future, which can differ from the Trading 212 contract."},
    "US2YR": {"name": "US Treasury Note 2YR", "cash": "ZT=F", "fut": None, "tv": "ZT=F", "session": "fx", "kind": "commodity", "note": "Uses the front-month future, which can differ from the Trading 212 contract."},
    "VIX": {"name": "Volatility Index (VIX)", "cash": "^VIX", "fut": None, "tv": "TVC:VIX", "session": "local", "kind": "index"},
}

ALIASES = {
    "TECH100": "US100", "USA500": "US500", "USA30": "US30", "USA2000": "US2000", "VOLX": "VIX",  # Trading 212 names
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
    return {"symbol": t, "name": t, "cash": t, "fut": None, "tv": t, "session": "local" if t.endswith(".HK") else "us", "kind": "stock/etf"}


QUICK_MARKETS = ["US100", "US500", "US30", "GOLD", "OIL", "EURUSD", "GBPUSD", "BTCUSD", "DE40", "UK100", "QQQ", "SPY"]


# ---------------------------------------------------------------- screenshot text
# Display names as Trading 212 / TradingView show them (matched longest-first in OCR text)
NAME_PHRASES = {
    "US TECH 100": "US100", "NASDAQ 100": "US100", "NAS100USD": "US100", "NAS100": "US100", "US100": "US100", "USTEC": "US100", "NQ1!": "US100",
    "US 500": "US500", "S&P 500": "US500", "SPX500USD": "US500", "SPX500": "US500", "US500": "US500", "ES1!": "US500",
    "US WALL ST 30": "US30", "WALL STREET 30": "US30", "WALL STREET": "US30", "DOW JONES": "US30", "US30USD": "US30", "US 30": "US30", "US30": "US30", "YM1!": "US30",
    "US SMALL CAP 2000": "US2000", "RUSSELL 2000": "US2000", "US2000USD": "US2000", "US2000": "US2000",
    "GERMANY 40": "DE40", "GERMANY40": "DE40", "GER40": "DE40", "DE40": "DE40", "DE30EUR": "DE40", "DAX": "DE40",
    "UK 100": "UK100", "UK100GBP": "UK100", "UK100": "UK100", "FTSE 100": "UK100",
    "JAPAN 225": "JP225", "JP225USD": "JP225", "JP225": "JP225", "NIKKEI": "JP225",
    "XAUUSD": "GOLD", "GOLD": "GOLD", "XAGUSD": "SILVER", "SILVER": "SILVER",
    "BRENT CRUDE": "BRENT", "UKOIL": "BRENT", "BCOUSD": "BRENT", "BRENT": "BRENT",
    "WTI CRUDE": "OIL", "CRUDE OIL": "OIL", "WTICOUSD": "OIL", "USOIL": "OIL", "OIL": "OIL",
    "NATURAL GAS": "NATGAS", "NATGAS": "NATGAS",
    "BITCOIN": "BTCUSD", "BTCUSD": "BTCUSD", "BTC/USD": "BTCUSD", "ETHEREUM": "ETHUSD", "ETHUSD": "ETHUSD", "ETH/USD": "ETHUSD",
}
_STOP = {"USD", "EUR", "GBP", "OPEN", "HIGH", "LOW", "CLOSE", "VOL", "VOLUME", "BUY", "SELL", "EMA", "SMA", "RSI", "MACD",
         "VWAP", "ATR", "BB", "CFD", "ETF", "ISA", "THE", "AND", "INC", "LTD", "PLC", "CORP", "NYSE", "NASDAQ", "AMEX",
         "LSE", "BATS", "ARCA", "OTC", "TV", "ALL", "MAX", "YTD", "LIVE", "DAY", "WEEK", "PRO", "NEW", "P", "L", "D", "W", "M",
         "H", "AM", "PM", "ET", "UTC", "GMT", "BST", "SL", "TP", "QTY", "AVG", "PNL", "P&L", "LONG", "SHORT", "MARKET", "LIMIT",
         "STOP", "ORDER", "ORDERS", "OK", "CANCEL", "CHART", "NEWS", "ABOUT", "INVEST", "TRADE", "RESULT", "RETURN"}
_NUM_RE = re.compile(r"(?<![\d.])(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+\.\d+|\d{2,7})(?![\d.])")  # "O343.10" counts
_TF_RE = re.compile(r"\b(1|3|5|15|30|45)\s?(m|min)\b|\b(1|2|4)\s?(h|H)\b|\b(1)?\s?(D|W|M)\b(?=\s|$|[·•|,])", re.I)


def screen_text_parts(text: str) -> dict:
    """Pull candidate instruments, tickers, numbers and a timeframe out of OCR text."""
    up = " ".join((text or "").upper().split())
    found = []
    for phrase in sorted(NAME_PHRASES, key=len, reverse=True):
        if re.search(r"(?<![A-Z0-9])" + re.escape(phrase) + r"(?![A-Z0-9])", up):
            sym = NAME_PHRASES[phrase]
            if sym not in found:
                found.append(sym)
    fx = [m.group(1) + m.group(2) for m in re.finditer(r"\b([A-Z]{3})\s?/?\s?([A-Z]{3})\b", up) if FX_RE.match(m.group(1) + m.group(2))]
    tickers = []
    for m in re.finditer(r"(?:\b(?:NASDAQ|NYSE|AMEX|BATS|ARCA|LSE|OTC)\s?:\s?|\$)([A-Z]{1,5}(?:\.[A-Z])?)\b", up):  # NASDAQ:AAPL / $AAPL
        tickers.append(m.group(1))
    for m in re.finditer(r"\b([A-Z]{1,5})\b", up):
        w = m.group(1)
        if w not in _STOP and w not in tickers and len(w) >= 2:
            tickers.append(w)
    nums = []
    for m in _NUM_RE.finditer(text or ""):
        try:
            v = float(re.sub(r"[,\s]", "", m.group(1)))
        except ValueError:
            continue
        if v > 0:
            nums.append(v)
    tf = _TF_RE.search(text or "")
    # TradingView's O/H/L/C legend: the current price is the C value (OCR often blurs the O/H parts)
    quote = None
    c = re.search(r"L\s?\d[\d, .]*\s+C\s?(\d[\d,]*\.\d+)", text or "")
    if c:
        try:
            quote = float(c.group(1).replace(",", ""))
        except ValueError:
            pass
    return {"quote": quote, "instruments": found + [f for f in fx if f not in found], "tickers": tickers[:12], "numbers": nums,
            "timeframe": tf.group(0).strip() if tf else None}


def closest_price(nums: list, ref: float, tol: float = 0.04, quote: float | None = None):
    """The OCR number that is most plausibly the live price: TradingView's C value when present,
    otherwise the on-screen number nearest the (near-live) feed price."""
    if quote and ref and abs(quote / ref - 1) <= tol:
        return quote
    near = [n for n in nums if ref and abs(n / ref - 1) <= tol]
    return min(near, key=lambda n: abs(n - ref)) if near else None
