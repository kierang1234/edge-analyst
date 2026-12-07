"""Instrument config loader (config/instruments.yaml).

Session windows are stored in each venue's local time and converted to UTC per date, so daylight saving is handled
per venue (London and New York change on different weekends). Costs are not stored here: every instrument names a row
of data/costs.csv (the single cost table), and `costs()` reads that row.
"""
from __future__ import annotations

import datetime as dt
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

from ..data.costs import load_costs

CONFIG = Path(__file__).resolve().parents[2] / "config" / "instruments.yaml"
REQUIRED = ("key", "name", "asset_class", "group", "feed", "currency", "point_value", "cost_row", "hours", "sessions")
ASSET_CLASSES = {"index", "commodity", "stock"}


class ConfigError(ValueError):
    pass


@lru_cache(maxsize=4)
def load(path: str | None = None) -> dict:
    cfg = yaml.safe_load(Path(path or CONFIG).read_text())
    validate(cfg)
    return cfg


def validate(cfg: dict) -> None:
    """Raise ConfigError on anything a strategy could silently misread."""
    sessions, groups = cfg.get("sessions") or {}, set(cfg.get("groups") or [])
    for name, s in sessions.items():
        ZoneInfo(s["tz"])
        if _hm(s["start"]) >= _hm(s["end"]):
            raise ConfigError(f"session {name}: start must be before end")
    costs = load_costs()
    seen = set()
    for ins in cfg.get("instruments") or []:
        missing = [k for k in REQUIRED if k not in ins]
        if missing:
            raise ConfigError(f"{ins.get('key')}: missing {missing}")
        k = ins["key"]
        if k in seen:
            raise ConfigError(f"duplicate instrument {k}")
        seen.add(k)
        if ins["asset_class"] not in ASSET_CLASSES:
            raise ConfigError(f"{k}: asset_class {ins['asset_class']}")
        if ins["group"] not in groups:
            raise ConfigError(f"{k}: group {ins['group']} not in groups")
        if ins["hours"] not in sessions or any(s not in sessions for s in ins["sessions"]):
            raise ConfigError(f"{k}: unknown session")
        if str(ins["cost_row"]).upper() not in costs:
            raise ConfigError(f"{k}: cost_row {ins['cost_row']} not in data/costs.csv")
    for region, t in (cfg.get("stock_template") or {}).items():
        for row in (t["cost_row"], t.get("cost_row_invest")):
            if row and row.upper() not in costs:
                raise ConfigError(f"stock_template {region}: cost_row {row} not in data/costs.csv")
        if t["group"] not in groups:
            raise ConfigError(f"stock_template {region}: group {t['group']}")
    if float(cfg.get("pessimistic_cost_multiplier", 0)) < 1:
        raise ConfigError("pessimistic_cost_multiplier must be >= 1")


def _hm(s: str) -> dt.time:
    h, m = str(s).split(":")
    return dt.time(int(h), int(m))


def keys() -> list[str]:
    return [i["key"] for i in load()["instruments"]]


def instrument(key: str) -> dict:
    for i in load()["instruments"]:
        if i["key"] == key.upper():
            return dict(i)
    raise KeyError(key)


def in_group(group: str) -> list[str]:
    return [i["key"] for i in load()["instruments"] if i["group"] == group]


def stock(symbol: str, region: str = "us", subgroup: str | None = None) -> dict:
    """A stock's config from the template; `subgroup` from stock_subgroups (mega-cap members are found automatically)."""
    cfg = load()
    t = dict(cfg["stock_template"][region])
    subs = cfg.get("stock_subgroups") or {}
    if subgroup is None:
        subgroup = next((n for n, s in subs.items() if symbol.upper() in (s.get("members") or [])), None)
    if subgroup is not None and subgroup not in subs:
        raise KeyError(f"unknown stock sub-group {subgroup}")
    return {**t, "key": symbol.upper(), "name": symbol.upper(), "feed": symbol.upper(), "subgroup": subgroup,
            "sector_etf": subs[subgroup]["etf"] if subgroup else None}


def session_utc(name: str, day: dt.date) -> tuple[dt.datetime, dt.datetime]:
    """A session's [start, end) in UTC on a venue-local calendar date."""
    s = load()["sessions"][name]
    tz = ZoneInfo(s["tz"])
    a = dt.datetime.combine(day, _hm(s["start"]), tz)
    b = dt.datetime.combine(day, _hm(s["end"]), tz)
    return a.astimezone(dt.timezone.utc), b.astimezone(dt.timezone.utc)


def sessions_utc(key: str, day: dt.date) -> dict[str, tuple[dt.datetime, dt.datetime]]:
    ins = instrument(key) if key.upper() in keys() else None
    names = ins["sessions"] if ins else []
    return {n: session_utc(n, day) for n in names}


def costs(ins: dict | str, invest: bool = False) -> dict:
    """The instrument's cost row from data/costs.csv (Invest-shares row for stocks when invest=True)."""
    if isinstance(ins, str):
        ins = instrument(ins)
    row = ins.get("cost_row_invest") if invest else ins["cost_row"]
    if not row:
        raise KeyError(f"{ins['key']}: no {'Invest' if invest else 'CFD'} cost row")
    return load_costs()[row.upper()]


def pessimistic(cost: float) -> float:
    """Cost under the pessimistic case (x pessimistic_cost_multiplier, 1.5 by default)."""
    return cost * float(load()["pessimistic_cost_multiplier"])
