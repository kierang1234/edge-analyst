"""Market data layer: swappable bar providers, a local SQLite bar store with session labels,
time-of-day relative volume, the trading cost table and a data quality report.

    from quantscreen.data import get_provider, BarStore
    store = BarStore()
    store.update("QQQ", "15m", get_provider("yahoo"))
    bars = store.load("QQQ", "15m", "yahoo")
"""
from .base import TIMEFRAMES, BarProvider, check_bars
from .providers import available_providers, get_provider
from .store import BarStore

__all__ = ["TIMEFRAMES", "BarProvider", "check_bars", "get_provider", "available_providers", "BarStore"]
