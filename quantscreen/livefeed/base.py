"""The live feed interface. A new provider implements LiveFeed and is added to `get_feed`; nothing else changes."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import AsyncIterator, Optional

import pandas as pd
import yaml

CONFIG = Path(__file__).resolve().parents[2] / "config" / "live_markets.yaml"
STEP = {"1m": pd.Timedelta(minutes=1), "15m": pd.Timedelta(minutes=15), "1h": pd.Timedelta(hours=1)}
BID = ["Open", "High", "Low", "Close", "Volume"]
ASK = ["AskOpen", "AskHigh", "AskLow", "AskClose"]


class FeedError(Exception):
    """A feed problem, in words that are safe to log (never a key, token or password)."""


class LoginError(FeedError):
    """The provider refused the login: retrying quickly won't help."""


@dataclass(frozen=True)
class Quote:
    epic: str
    bid: float
    ask: float
    ts: pd.Timestamp      # the provider's own time, UTC


@dataclass(frozen=True)
class MarketInfo:
    epic: str
    name: str
    open: bool
    bid: Optional[float]
    ask: Optional[float]


class LiveFeed:
    name = "base"            # also the name its candles are stored under
    label = "base"
    candle_delay = pd.Timedelta(0)     # how long after a candle closes the provider releases it
    local_status = False     # True: status() needs no request, so it can be asked every few seconds

    def login(self) -> None:
        raise NotImplementedError

    def market(self, epic: str) -> MarketInfo:
        raise NotImplementedError

    def status(self, epic: str) -> tuple:
        """(open now, when this session opened, or None if the provider doesn't say)."""
        return self.market(epic).open, None

    def find(self, text: str) -> list:
        """[MarketInfo] matching a search."""
        raise NotImplementedError

    def candles(self, epic: str, tf: str, start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
        """CLOSED candles opening in [start, end): UTC open times, BID columns (bid, or trade prices) + Volume, and ASK columns if the provider has them."""
        raise NotImplementedError

    def quotes(self, epics: list) -> AsyncIterator[Optional[Quote]]:
        """None once subscribed, then live quotes until the connection drops (then it raises FeedError)."""
        raise NotImplementedError


def load_config(path: Path = CONFIG) -> dict:
    cfg = yaml.safe_load(Path(path).read_text())
    p = cfg["provider"]
    cfg["markets"] = {k: {**v, "epic": v.get(p)} for k, v in cfg["markets"].items() if v.get("enabled")}
    none = [k for k, v in cfg["markets"].items() if not v["epic"]]
    if none:
        raise ValueError(f"live_markets.yaml: no {p} code for {', '.join(none)}")
    bad = [t for t in cfg["timeframes"] if t not in STEP]
    if bad or not cfg["markets"]:
        raise ValueError(f"live_markets.yaml: unknown timeframes {bad}" if bad else "live_markets.yaml: no market is enabled")
    return cfg


def get_feed(name: str) -> LiveFeed:
    if name == "capital":
        from .capital import CapitalFeed
        return CapitalFeed()
    if name == "alpaca":
        from .alpaca import AlpacaFeed
        return AlpacaFeed()
    raise ValueError(f"Unknown live feed '{name}'")
