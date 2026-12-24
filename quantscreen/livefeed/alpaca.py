"""Alpaca, free plan, read-only: live prices from the IEX exchange, closed candles from the full US tape (SIP) 15 minutes late.

Prices come from Alpaca's DATA hosts only. Trading lives on a different host that this file never contacts, and `_get` accepts only the two
price requests in ALLOWED. The markets are US-listed funds (QQQ, GLD, USO) standing in for the CFDs, in the regular New York session.
IEX is one exchange, a few % of US volume: patterns found on its own candles are too often not there on the full tape (13-46%, measured 24 Dec
2026, docs/LIVE_SCANNER_PLAN.md), so it only says where the price is now. The free plan may allow one stream connection at a time.
"""
from __future__ import annotations

import asyncio
import json
import os
import re

import pandas as pd

from ..data.sessions import ET, OPEN_MIN, ny_close, ny_close_min
from .base import BID, STEP, FeedError, LiveFeed, LoginError, MarketInfo, Quote

HOST = "https://data.alpaca.markets"
STREAM = "wss://stream.data.alpaca.markets/v2/iex"
ALLOWED = (r"/v2/stocks/[A-Z.]{1,6}/bars", r"/v2/stocks/[A-Z.]{1,6}/quotes/latest")
KEYS = ("APCA_API_KEY_ID", "APCA_API_SECRET_KEY")
TIMEFRAME = {"1m": "1Min", "15m": "15Min", "1h": "1Hour"}
MAX_SPREAD = 0.0005        # a wider quote on this one exchange isn't the market's price (backtests/research/live_feed_price.json)


def session(now: pd.Timestamp) -> tuple:
    """(in the regular session, when today's session opened or None)."""
    day = pd.Timestamp(now.tz_convert(ET).date())
    if ny_close_min(day) is None:
        return False, None
    opened = (day + pd.Timedelta(minutes=OPEN_MIN)).tz_localize(ET).tz_convert("UTC")
    return opened <= now < ny_close(day), opened


class AlpacaFeed(LiveFeed):
    name = "alpaca-sip"
    label = "Alpaca (live price; full-market candles 15 min late)"
    candle_delay = pd.Timedelta(minutes=15, seconds=10)
    local_status = True

    def __init__(self, http=None, connect=None, env=None):
        if http is None:
            import requests
            http = requests
        if connect is None:
            import websockets
            connect = websockets.connect
        if env is None:
            from ..data.alpaca import load_dotenv
            load_dotenv()
            env = os.environ
        self._http, self._connect = http, connect
        self._cred = tuple(env.get(k) or "" for k in KEYS)

    def _get(self, path: str, params: dict) -> dict:
        if not any(re.fullmatch(p, path) for p in ALLOWED):
            raise PermissionError(f"Blocked: {path} is not a price request")
        try:
            r = self._http.get(HOST + path, params=params, timeout=20, allow_redirects=False,
                               headers={"APCA-API-KEY-ID": self._cred[0], "APCA-API-SECRET-KEY": self._cred[1]})
        except Exception as e:
            raise FeedError(f"Alpaca didn't answer ({type(e).__name__})") from None
        if r.status_code == 403 and "subscription" in (r.json().get("message") or ""):
            raise FeedError("Alpaca hasn't released those candles yet")
        if r.status_code in (401, 403):
            raise LoginError(f"Alpaca refused the key (status {r.status_code})")
        if r.status_code != 200:
            raise FeedError(f"Alpaca refused the request (status {r.status_code})")
        return r.json()

    def login(self) -> None:
        missing = [k for k, v in zip(KEYS, self._cred) if not v]
        if missing:
            raise LoginError("Missing from .env: " + ", ".join(missing))
        self._get("/v2/stocks/QQQ/quotes/latest", {"feed": "iex"})

    def status(self, epic: str) -> tuple:
        return session(pd.Timestamp.now(tz="UTC"))

    def market(self, epic: str) -> MarketInfo:
        q = self._get(f"/v2/stocks/{epic}/quotes/latest", {"feed": "iex"}).get("quote") or {}
        return MarketInfo(epic, epic, self.status(epic)[0], q.get("bp") or None, q.get("ap") or None)

    def find(self, text: str) -> list:
        raise FeedError("Alpaca has US-listed stocks and funds only: use the ticker (e.g. SPY, SLV, NVDA) as the market's code")

    def candles(self, epic: str, tf: str, start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
        end = min(end, pd.Timestamp.now(tz="UTC") - self.candle_delay)      # the free plan refuses anything newer
        rows, params = [], {"timeframe": TIMEFRAME[tf], "start": start.isoformat(), "end": end.isoformat(), "feed": "sip", "limit": 10000,
                            "adjustment": "split", "sort": "asc"}     # split only: dividend adjustment would move old levels off the prices traded
        while start < end:
            d = self._get(f"/v2/stocks/{epic}/bars", params)
            rows += d.get("bars") or []
            if not d.get("next_page_token"):
                break
            params["page_token"] = d["next_page_token"]
        df = pd.DataFrame([[b[k] for k in "ohlcv"] for b in rows], columns=BID, index=pd.DatetimeIndex(pd.to_datetime([b["t"] for b in rows], utc=True)), dtype=float)
        df = df[~df.index.duplicated(keep="last")].sort_index()
        return df[(df.index >= start) & (df.index + STEP[tf] <= end)]

    async def quotes(self, epics: list):
        try:
            async with self._connect(STREAM, open_timeout=20, ping_interval=20, ping_timeout=20) as ws:
                await ws.send(json.dumps({"action": "auth", "key": self._cred[0], "secret": self._cred[1]}))
                async for raw in ws:
                    for m in json.loads(raw):
                        t = m.get("T")
                        if t == "success" and m.get("msg") == "authenticated":
                            await ws.send(json.dumps({"action": "subscribe", "quotes": epics, "trades": epics}))
                        elif t == "subscription":
                            yield None
                        elif t == "error":
                            code = m.get("code")
                            if code in (401, 402):
                                raise LoginError(f"Alpaca refused the key on the stream (code {code})")
                            raise FeedError("Alpaca allows one live connection and another is open" if code == 406 else f"Alpaca stream error (code {code})")
                        elif t == "q" and m["bp"] > 0 and 0 <= m["ap"] - m["bp"] <= MAX_SPREAD * m["ap"]:
                            yield Quote(m["S"], float(m["bp"]), float(m["ap"]), pd.Timestamp(m["t"]))
                        elif t == "t" and m["p"] > 0:       # a real trade: bid = ask = its price
                            yield Quote(m["S"], float(m["p"]), float(m["p"]), pd.Timestamp(m["t"]))
        except (FeedError, asyncio.CancelledError, GeneratorExit):
            raise
        except Exception as e:
            raise FeedError(f"Price stream dropped ({type(e).__name__})") from None
        raise FeedError("Price stream closed")
