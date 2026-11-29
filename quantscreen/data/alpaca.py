"""Alpaca market data (REST v2). Needs paper-account keys in .env (APCA_API_KEY_ID,
APCA_API_SECRET_KEY), which you add yourself. Keys are only sent to Alpaca's data host and
are never printed, logged or put in error messages.

Free (Basic) plan: the IEX exchange feed in real time (a few % of US volume, so volume is far lower than the
consolidated tape: use Yahoo's consolidated volume for RVOL and flow), 200 requests a minute; the consolidated SIP
feed only with the latest 15 minutes withheld.
How far back history goes isn't consistently documented: the quality report measures it.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

import pandas as pd

from .base import BarProvider, check_bars, weekly_from_daily

DATA_URL = "https://data.alpaca.markets/v2/stocks/{symbol}/bars"
_TF = {"1m": "1Min", "5m": "5Min", "15m": "15Min", "1h": "1Hour", "1d": "1Day"}
ROOT = Path(__file__).resolve().parents[2]


def load_dotenv(path: Path | None = None) -> None:
    """Minimal .env reader: KEY=VALUE lines from .env, then .env.local (what `neon link` writes when there's
    no .env). The existing environment and earlier files win. Values are never echoed."""
    paths = [path] if path is not None else [ROOT / ".env", ROOT / ".env.local"]
    for p in paths:
        if p.exists():
            _read_env(p)


def _read_env(path: Path) -> None:
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


class AlpacaBars(BarProvider):
    name = "alpaca"

    def __init__(self, feed: str = "iex"):
        load_dotenv()
        self.feed = feed
        self._key = os.environ.get("APCA_API_KEY_ID")
        self._secret = os.environ.get("APCA_API_SECRET_KEY")
        self.available = bool(self._key and self._secret)

    def bars(self, symbol: str, tf: str, start: Optional[pd.Timestamp] = None,
             end: Optional[pd.Timestamp] = None) -> pd.DataFrame:
        import requests
        if not self.available:
            raise RuntimeError("Alpaca keys not set: add APCA_API_KEY_ID and APCA_API_SECRET_KEY to .env")
        if tf == "1w":
            return weekly_from_daily(self.bars(symbol, "1d", start, end))
        now = pd.Timestamp.now(tz="UTC")
        # free plan: the consolidated SIP feed has no data from the last 15 minutes; the IEX feed is real time
        end = min(end or now, now - pd.Timedelta(minutes=16)) if self.feed == "sip" else min(end or now, now)
        start = start or pd.Timestamp("2015-01-01", tz="UTC")
        params = {"timeframe": _TF[tf], "start": start.isoformat(), "end": end.isoformat(), "limit": 10000,
                  "adjustment": "all", "feed": self.feed, "sort": "asc"}
        headers = {"APCA-API-KEY-ID": self._key, "APCA-API-SECRET-KEY": self._secret}
        rows, token = [], None
        for _ in range(500):
            if token:
                params["page_token"] = token
            r = requests.get(DATA_URL.format(symbol=symbol.upper()), params=params, headers=headers, timeout=30)
            if r.status_code != 200:  # Alpaca's message only; never the request headers
                raise RuntimeError(f"Alpaca {r.status_code}: {r.text[:200]}")
            body = r.json()
            rows += body.get("bars") or []
            token = body.get("next_page_token")
            if not token:
                break
        if not rows:
            return pd.DataFrame(columns=["Open", "High", "Low", "Close", "Volume"],
                                index=pd.DatetimeIndex([], tz="UTC"))
        df = pd.DataFrame(rows).rename(columns={"o": "Open", "h": "High", "l": "Low", "c": "Close", "v": "Volume"})
        df.index = pd.DatetimeIndex(pd.to_datetime(df["t"], utc=True))
        if tf == "1d":  # Alpaca stamps daily bars at 04:00/05:00 UTC: keep the date
            df.index = df.index.normalize()
        return check_bars(df)

    def limits(self) -> dict:
        return {
            "provider": "alpaca", "feed": f"Alpaca {self.feed.upper()} feed",
            "history": {"15m": "measured in the quality report", "1h": "measured", "1d": "measured", "1w": "from daily"},
            "delay": "IEX: real time; SIP: latest 15 minutes withheld on the free plan",
            "adjusted": "splits and dividends (adjustment=all)",
            "extended_hours": "IEX bars include extended hours where IEX traded",
            "fragility": "IEX is one exchange: volume and some prints differ from your broker's chart",
            "keys_present": self.available,
        }
