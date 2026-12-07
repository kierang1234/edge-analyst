"""Strategy library: ADJUSTED versions for live virtual testing (user's request, 7 Dec 2026: "make adjustments and just keep virtually
testing them live to see what can be done to improve them and create a positive R return").

An adjustment never edits a strategy. It is a new, named version: a base strategy x market group x a fixed base variant, plus tweaks
applied to the base rule's orders. Each round is a file research/library/adjust/r<k>.json, written and committed BEFORE its start date
(no data from that day on was seen); its versions are judged only on trades whose signal bar opens on or after that start
(research/library/forward.py). Ideas may come from the development backtest's diagnostics; the live record is the only judge.

Tweaks (all read the signal bar or earlier, so no look-ahead):
  side          "long" | "short"              keep one side only
  hours_ny      [from_hour, to_hour)          signal bar's New York hour inside the window (intraday frames)
  weekdays      [0..4]                        signal bar's New York weekday (Mon = 0)
  trend         "up" | "down"                 QQQ's last completed close above / below its 200-day average (research.harness.data.context,
                                              the same split as the backtest's by_regime)
  vix           "low" | "high"                the last completed VIX close below 20 / at or above 20
  min_stop_atr  k                             widen the stop to at least k x ATR from the signal close
  stop_mult     k                             the stop k times as far from the signal close (limit orders: from the entry); the
                                              cost is a fixed % of price, so a wider stop makes it smaller in R
  targets       [[R, size], ...]              replace the targets (R multiples of the risk)
  breakeven     true | false                  stop to entry after T1
  same_day      true                          exit at the session's last bar if still open
  max_bars      n                             exit after n bars
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).parent
ADJ = HERE / "adjust"
KNOWN = {"stop_mult", "side", "hours_ny", "weekdays", "trend", "vix", "min_stop_atr", "targets", "breakeven", "same_day", "max_bars"}


def rounds() -> list:
    """Every committed round, oldest first."""
    out = []
    for f in sorted(ADJ.glob("r*.json"), key=lambda p: int(p.stem[1:]) if p.stem[1:].isdigit() else 0):
        d = json.loads(f.read_text())
        d["file"] = f.name
        out.append(d)
    return out


def _ctx() -> pd.DataFrame | None:
    try:
        from research.harness import data as D
        c = D.context().copy()
        c.index = c.index.tz_localize(None) if c.index.tz is not None else c.index
        return c
    except Exception:  # noqa: BLE001
        return None


def tweak(frame: pd.DataFrame, orders: list, tw: dict) -> list:
    """The base rule's orders with the tweaks applied (a filtered, modified copy)."""
    bad = set(tw) - KNOWN
    if bad:
        raise ValueError(f"unknown tweak(s): {sorted(bad)}")
    if frame is None or frame.empty or not orders:
        return []
    idx = frame.index
    ny = idx.tz_convert("America/New_York") if idx.tz is not None else idx
    close = frame["Close"].to_numpy(float)
    atr = frame["atr_bar"].to_numpy(float) if "atr_bar" in frame else np.full(len(frame), np.nan)
    ctx = _ctx() if ("trend" in tw or "vix" in tw) else None
    last_of_day = None
    if tw.get("same_day"):
        d = np.asarray(ny.date)
        last_of_day = np.empty(len(d), dtype=int)
        end = len(d) - 1
        for k in range(len(d) - 1, -1, -1):
            if k < len(d) - 1 and d[k] != d[k + 1]:
                end = k
            last_of_day[k] = end
    out = []
    for od in orders:
        i = od["i"]
        if tw.get("side") == "long" and od["side"] < 0 or tw.get("side") == "short" and od["side"] > 0:
            continue
        if "hours_ny" in tw:
            a, b = tw["hours_ny"]
            if not (a <= ny[i].hour < b):
                continue
        if "weekdays" in tw and ny[i].weekday() not in tw["weekdays"]:
            continue
        if ctx is not None:
            day = pd.Timestamp(ny[i].date())
            if day not in ctx.index:  # context rows hold what was known before that day's open
                continue
            up, vx = ctx.at[day, "qqq_up"], ctx.at[day, "vix"]
            if "trend" in tw and (not np.isfinite(up) or (up == 1) != (tw["trend"] == "up")):
                continue
            if "vix" in tw and (not np.isfinite(vx) or (vx < 20) != (tw["vix"] == "low")):
                continue
        o = dict(od)
        if "min_stop_atr" in tw and np.isfinite(atr[i]) and atr[i] > 0 and o.get("stop") is not None and o.get("type", "market") == "market":
            k = float(tw["min_stop_atr"]) * atr[i]
            o["stop"] = min(o["stop"], close[i] - k) if o["side"] > 0 else max(o["stop"], close[i] + k)
        if "stop_mult" in tw and o.get("stop") is not None:
            ref = o["entry"] if o.get("type") == "limit" and o.get("entry") is not None else close[i]
            o["stop"] = ref - float(tw["stop_mult"]) * (ref - o["stop"])
        if "targets" in tw:
            o["targets"] = [tuple(x) for x in tw["targets"]]
            o.pop("target_px", None)
            o.pop("target_prices", None)
        if "breakeven" in tw:
            o["be_after_t1"] = bool(tw["breakeven"])
        if last_of_day is not None:
            o["exit_close_at"] = int(min(last_of_day[i + 1] if i + 1 < len(last_of_day) else last_of_day[i],
                                         o.get("exit_close_at", 10 ** 12)))
        if "max_bars" in tw:
            o["max_bars"] = int(tw["max_bars"])
        out.append(o)
    return out


def cell_for(item: dict, registry: list) -> dict:
    """A forward-test cell for one adjusted version: the base cell with its function wrapped and a single variant."""
    base = next(c for c in registry if c["id"] == item["base"] and item["group"] in c["groups"])
    fn, tw = base["fn"], item["tweaks"]

    def wrapped(key, v):
        fr, od = fn(key, v)
        if isinstance(fr, dict):
            return fr, {s: tweak(fr[s], od.get(s, []), tw) for s in fr}
        return fr, tweak(fr, od, tw)
    return dict(base, id=item["id"], name=f"{base['name']} (adjusted: {item['id']})", fn=wrapped,
                groups={item["group"]: base["groups"][item["group"]]}, menu=[item["variant"]], filters=[], adjusted=item)
