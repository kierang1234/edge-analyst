"""Strategy parameters and status (config/strategies.yaml).

Status is the user's decision only (TESTING / APPROVED / RETIRED). This module reads it and never writes it, and
`advisable()` is the one gate: only APPROVED strategies may ever be shown as a trade; everything else is "no trade".
"""
from __future__ import annotations

import string
from functools import lru_cache
from pathlib import Path

import yaml

CONFIG = Path(__file__).resolve().parents[2] / "config" / "strategies.yaml"
STATUSES = ("TESTING", "APPROVED", "RETIRED")
IDS = tuple(string.ascii_uppercase[: string.ascii_uppercase.index("S") + 1])  # A..S


class ConfigError(ValueError):
    pass


@lru_cache(maxsize=4)
def load(path: str | None = None) -> dict:
    cfg = yaml.safe_load(Path(path or CONFIG).read_text())
    validate(cfg)
    return cfg


def validate(cfg: dict) -> None:
    strategies = cfg.get("strategies") or {}
    missing = [i for i in IDS if i not in strategies]
    if missing:
        raise ConfigError(f"strategies missing: {missing}")
    for sid, s in strategies.items():
        if s.get("status") not in STATUSES:
            raise ConfigError(f"{sid}: status must be one of {STATUSES}, got {s.get('status')!r}")
        if not isinstance(s.get("params"), dict):
            raise ConfigError(f"{sid}: params missing")


def strategy(sid: str) -> dict:
    """Defaults merged under the strategy's own settings (its params win)."""
    cfg = load()
    s = cfg["strategies"][sid.upper()]
    return {**cfg.get("defaults", {}), **s, "id": sid.upper()}


def status(sid: str) -> str:
    return load()["strategies"][sid.upper()]["status"]


def advisable(sid: str) -> bool:
    return status(sid) == "APPROVED"
