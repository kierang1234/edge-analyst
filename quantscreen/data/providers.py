"""Pick a bar provider by name."""
from __future__ import annotations

from .alpaca import AlpacaBars
from .base import BarProvider
from .yahoo import YahooBars

_PROVIDERS = {"yahoo": YahooBars, "alpaca": AlpacaBars}


def get_provider(name: str = "yahoo") -> BarProvider:
    if name not in _PROVIDERS:
        raise ValueError(f"Unknown provider '{name}'. Choose from {sorted(_PROVIDERS)}")
    return _PROVIDERS[name]()


def available_providers() -> list:
    return [n for n, cls in _PROVIDERS.items() if cls().available]
