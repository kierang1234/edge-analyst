"""Capital.com DEMO market data (https://open-api.capital.com/).

The host is a constant, not a setting, and `_call` accepts only the market-data requests in ALLOWED: Capital.com has no read-only keys,
so this file is what keeps the scanner from ever trading. Keys come from the environment (.env) and never appear in an error or a log.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import threading
import time

import pandas as pd

from .base import ASK, BID, STEP, FeedError, LiveFeed, LoginError, MarketInfo, Quote

HOST = "https://demo-api-capital.backend-capital.com"
STREAM = "wss://api-streaming-capital.backend-capital.com/connect"
ALLOWED = (("POST", r"/session"), ("GET", r"/ping"), ("GET", r"/markets"), ("GET", r"/markets/[A-Za-z0-9_.\-]+"), ("GET", r"/prices/[A-Za-z0-9_.\-]+"))
KEYS = ("CAPITAL_DEMO_API_KEY", "CAPITAL_DEMO_LOGIN", "CAPITAL_DEMO_PASSWORD")
RESOLUTION = {"15m": "MINUTE_15", "1h": "HOUR"}
MAX_BARS = 1000
PING_S = 120              # the server drops a silent stream after 5 minutes and a session after 10
GAP_S = 0.12              # under its 10 requests a second


class CapitalFeed(LiveFeed):
    name = "capital"
    label = "Capital.com (demo)"

    def __init__(self, http=None, connect=None, env=None, sleep=time.sleep):
        if http is None:
            import requests
            http = requests.Session()
        if connect is None:
            import websockets
            connect = websockets.connect
        if env is None:
            from ..data.alpaca import load_dotenv
            load_dotenv()
            env = os.environ
        self._http, self._connect, self._sleep = http, connect, sleep
        self._cred = tuple(env.get(k) or "" for k in KEYS)
        self._tokens: dict = {}
        self._last = 0.0
        self._lock = threading.RLock()

    # ---- requests
    def _call(self, method: str, path: str, params: dict | None = None, body: dict | None = None, retry: bool = True):
        if not any(method == m and re.fullmatch(p, path) for m, p in ALLOWED):
            raise PermissionError(f"Blocked: {method} {path} is not a market-data request")
        with self._lock:
            for attempt in range(4):
                wait = self._last + GAP_S - time.monotonic()
                if wait > 0:
                    self._sleep(wait)
                headers = {"X-CAP-API-KEY": self._cred[0]} if path == "/session" else dict(self._tokens)
                try:
                    r = self._http.request(method, f"{HOST}/api/v1{path}", params=params, json=body, headers=headers, timeout=20, allow_redirects=False)
                except Exception as e:
                    raise FeedError(f"Capital.com didn't answer ({type(e).__name__})") from None
                finally:
                    self._last = time.monotonic()
                if r.status_code != 429:
                    break
                self._sleep(2 ** attempt)
            if r.status_code == 401 and path != "/session" and retry:   # the 10-minute session ran out
                self.login()
                return self._call(method, path, params, body, retry=False)
            return r

    def _get(self, path: str, params: dict | None = None, empty_404: bool = False):
        r = self._call("GET", path, params)
        if r.status_code == 404 and empty_404:
            return None
        if r.status_code != 200:
            raise FeedError(f"Capital.com refused {path} (status {r.status_code})")
        return r.json()

    def login(self) -> None:
        missing = [k for k, v in zip(KEYS, self._cred) if not v]
        if missing:
            raise LoginError("Missing from .env: " + ", ".join(missing))
        r = self._call("POST", "/session", body={"identifier": self._cred[1], "password": self._cred[2], "encryptedPassword": False})
        if r.status_code != 200:
            kind = LoginError if r.status_code in (400, 401, 403) else FeedError
            raise kind(f"Capital.com refused the demo login (status {r.status_code})")
        cst, tok = r.headers.get("CST"), r.headers.get("X-SECURITY-TOKEN")
        if not cst or not tok:
            raise FeedError("Capital.com's login reply had no session tokens")
        self._tokens = {"CST": cst, "X-SECURITY-TOKEN": tok}

    # ---- markets and candles
    @staticmethod
    def _info(epic: str, name: str, snap: dict) -> MarketInfo:
        return MarketInfo(epic, name, snap.get("marketStatus") == "TRADEABLE", snap.get("bid"), snap.get("offer"))

    def market(self, epic: str) -> MarketInfo:
        d = self._get(f"/markets/{epic}", empty_404=True)
        if d is None:
            raise FeedError(f"Capital.com has no market called {epic}")
        return self._info(epic, d["instrument"].get("name", epic), d["snapshot"])

    def find(self, text: str) -> list:
        return [self._info(m["epic"], m.get("instrumentName", ""), m) for m in self._get("/markets", {"searchTerm": text}).get("markets", [])]

    def candles(self, epic: str, tf: str, start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
        step, parts = STEP[tf], []
        end = min(end, pd.Timestamp.now(tz="UTC"))
        a, fmt = start.floor(step), "%Y-%m-%dT%H:%M:%S"
        while a < end:
            b = min(a + step * (MAX_BARS - 1), end)
            d = self._get(f"/prices/{epic}", {"resolution": RESOLUTION[tf], "max": MAX_BARS, "from": a.strftime(fmt), "to": b.strftime(fmt)}, empty_404=True)
            parts += (d or {}).get("prices", [])      # 404 = no prices in this window (a weekend, or before its history starts)
            a = b + step if b < end else end
        rows = {}
        for p in parts:
            o = [p[k] for k in ("openPrice", "highPrice", "lowPrice", "closePrice")]
            if any(x is None or x.get("bid") is None or x.get("ask") is None for x in o):
                continue
            rows[pd.Timestamp(p["snapshotTimeUTC"], tz="UTC")] = [x["bid"] for x in o] + [p.get("lastTradedVolume") or 0] + [x["ask"] for x in o]
        if not rows:
            return pd.DataFrame(columns=BID + ASK, index=pd.DatetimeIndex([], tz="UTC"), dtype=float)
        df = pd.DataFrame.from_dict(rows, orient="index", columns=BID + ASK).astype(float).sort_index()
        return df[(df.index >= start) & (df.index + step <= end)]     # the forming candle never gets through

    # ---- stream
    def _msg(self, dest: str, payload: dict | None = None) -> str:
        m = {"destination": dest, "correlationId": "1", "cst": self._tokens["CST"], "securityToken": self._tokens["X-SECURITY-TOKEN"]}
        return json.dumps({**m, "payload": payload} if payload else m)

    async def quotes(self, epics: list):
        if len(epics) > 40:
            raise ValueError("Capital.com streams at most 40 markets on one connection")
        if not self._tokens:
            await asyncio.to_thread(self.login)
        ping = None
        try:
            async with self._connect(STREAM, open_timeout=20) as ws:
                await ws.send(self._msg("marketData.subscribe", {"epics": epics}))

                async def keep_alive():
                    while True:
                        await asyncio.sleep(PING_S)
                        await ws.send(self._msg("ping"))
                ping = asyncio.create_task(keep_alive())
                async for raw in ws:
                    d = json.loads(raw)
                    if d.get("status") not in (None, "OK"):
                        self._tokens = {}         # a refused message is nearly always an expired session: log in again on the next try
                        raise FeedError("Capital.com refused the price stream")
                    if d.get("destination") == "marketData.subscribe":
                        yield None
                    if d.get("destination") == "quote":
                        p = d["payload"]
                        if p.get("bid") is not None and p.get("ofr") is not None:
                            yield Quote(p["epic"], float(p["bid"]), float(p["ofr"]), pd.Timestamp(int(p["timestamp"]), unit="ms", tz="UTC"))
        except (FeedError, asyncio.CancelledError, GeneratorExit):
            raise
        except Exception as e:
            if getattr(getattr(e, "rcvd", None), "code", None) == 1008:
                self._tokens = {}                 # "session revoked"
            raise FeedError(f"Price stream dropped ({type(e).__name__})") from None
        finally:
            if ping:
                ping.cancel()
        raise FeedError("Price stream closed")
