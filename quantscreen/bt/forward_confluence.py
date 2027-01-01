"""Forward test of the email confluence rules, as pre-registered in validation/forward_confluence.json.
Replays quantscreen.notify.confluence on completed regular-session 1h bars opening on or after the start.
Before the 100-trade trigger every number is progress, not evidence."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from ..journal.settle import settle_plan
from ..notify import confluence, confluence_v2, confluence_v3, confluence_v4
from .costs import trade_cost
from .forward import progress
from .split import holdout_start

ROOT = Path(__file__).resolve().parents[2]
RATE = ROOT / "backtests" / "forward_confluence_rate.json"
WARM_DAYS, LOOKBACK = 30, 300
LOOKBACK_V2 = 500  # 1h bars handed to confluence_v2 (it builds 4H bars from them)
RATE_DAYS = 90


def code_hash(paths: list) -> str:
    return hashlib.sha256(b"".join((ROOT / p).read_bytes() for p in paths)).hexdigest()[:12]


def _bars(df: pd.DataFrame) -> list:
    return [{"t": int(t.timestamp()), "o": float(o), "h": float(h), "l": float(l), "c": float(c), "v": float(v)}
            for t, o, h, l, c, v in zip(df.index, df["Open"], df["High"], df["Low"], df["Close"], df["Volume"])]


def signal(bars: list, side: str, min_checks: int) -> dict | None:
    res = confluence.evaluate({"plan": {"side": side}}, bars[-LOOKBACK:])
    return res if res.get("plan") is not None and confluence.passed(res) >= min_checks else None


def signals_at(bars: list, i: int, h: dict) -> list:
    """[(res, duplicate key, max hold bars)] for the bar at i, under hypothesis h. Uses bars up to i only."""
    if h.get("version") == 4:
        res = confluence_v4.evaluate(bars[max(0, i + 1 - LOOKBACK_V2):i + 1], h["filters"])
        if not res["ok"]:
            return []
        return [(res, (res["side"], round(res["overlay"]["sweep"]["p"], 6)), res["hold"][2])]
    if h.get("version") == 3:
        res = confluence_v3.evaluate(bars[max(0, i + 1 - LOOKBACK_V2):i + 1])
        near = h.get("min_core_steps") and res.get("plan") is not None and confluence.passed(res) >= h["min_core_steps"] and res.get("direction", 0) >= h.get("min_direction", confluence_v3.MIN_DIRECTION)
        if not (res["ok"] or near):
            return []
        return [(res, (res["side"], round(res["overlay"]["sweep"]["p"], 6)), res["hold"][2])]
    if h.get("version") == 2:
        res = confluence_v2.evaluate(bars[max(0, i + 1 - LOOKBACK_V2):i + 1])
        close = h.get("min_total") and res.get("plan") is not None and confluence.passed(res) + confluence.bonus(res) >= h["min_total"]
        if not (res["ok"] or close):
            return []
        return [(res, (res["side"], round(res["overlay"]["sweep"]["p"], 6)), res["hold"][2])]
    out = []
    for side in ("long", "short"):
        res = signal(bars[:i + 1], side, h["min_checks"])
        if res:
            out.append((res, (side, bars[max(0, i + 1 - LOOKBACK) + res["overlay"]["sweep"]["i"]]["t"]), None))
    return out


def cancelled_first(after: pd.DataFrame, entry: float, t1: float, long_: bool, window: int) -> bool:
    """A limit whose first target is reached before price touches the entry is cancelled."""
    for _, b in after.iloc[:window].iterrows():
        if (b["Low"] <= entry) if long_ else (b["High"] >= entry):
            return False
        if (b["High"] >= t1) if long_ else (b["Low"] <= t1):
            return True
    return False


def settle_legs(symbol: str, plan: dict, entry_type: str, created: int, after: pd.DataFrame, rules: dict) -> dict | None:
    """Half at T1, half at T2. None while running; {'filled': False} if no fill; else net R."""
    window, long_ = rules["fill_window_bars"], plan["side"] == "long"
    if entry_type == "limit" and cancelled_first(after, plan["entry"], plan["tp1"], long_, window) and len(after):
        return {"filled": False}
    base = {"created_utc": created, "settle_tf": "1h", "direction": plan["side"], "entry": plan["entry"], "stop": plan["stop"], "trigger_window_bars": window,
            "entry_type": entry_type, "max_hold_bars": rules["max_hold_bars"], "cost_points": 0}
    a = settle_plan({**base, "tp1": plan["tp1"]}, after)
    b = settle_plan({**base, "tp1": plan.get("tp2") or plan["tp1"]}, after)
    if a is None or b is None:
        return None
    if not a.get("triggered"):
        return {"filled": False}
    cost = trade_cost("shares", symbol, plan["entry"], 0, 1 if long_ else -1) / plan["risk_points"]
    return {"filled": True, "net_r": (a["gross_r"] + b["gross_r"]) / 2 - cost, "gross_r": (a["gross_r"] + b["gross_r"]) / 2, "exit_utc": max(a["exit_utc"], b["exit_utc"])}


def trades(symbol: str, df: pd.DataFrame, start: pd.Timestamp, h: dict, rules: dict, log: list | None = None) -> tuple:
    """(net R of closed trades, unfilled count). One trade per sweep; no new signal until the last trade has closed."""
    bars, seen, out, unfilled = _bars(df), set(), [], 0
    i = int(df.index.searchsorted(start))
    while i < len(df) - 1:  # the entry needs a later bar
        step = i + 1
        for res, key, hold in signals_at(bars, i, h):
            if key in seen:
                continue
            seen.add(key)
            plan = res["plan"]
            entry_type = "market" if plan["entry"] == bars[i]["c"] else "limit"
            got = settle_legs(symbol, plan, entry_type, bars[i + 1]["t"], df.iloc[i + 1:], {**rules, "max_hold_bars": hold or rules["max_hold_bars"]})
            if got is None:
                return out, unfilled  # still running: nothing later can count yet
            if not got["filled"]:
                unfilled += 1
                continue
            out.append(got["net_r"])
            if log is not None:
                log.append({"symbol": symbol, "signal_time": df.index[i], "exit_time": pd.Timestamp(got["exit_utc"], unit="s", tz="UTC"), "net_r": got["net_r"], "gross_r": got["gross_r"]})
            step = int(df.index.searchsorted(pd.Timestamp(got["exit_utc"], unit="s", tz="UTC"))) + 1
            break
        i = step
    return out, unfilled


FUTURES_FEEDS = {"US100": "NQ=F", "US500": "ES=F", "US30": "YM=F", "US2000": "RTY=F", "DE40": "^GDAXI",
                 "GOLD": "GC=F", "SILVER": "SI=F", "PLATINUM": "PL=F", "OIL": "CL=F", "BRENT": "BZ=F", "NATGAS": "NG=F", "GASOLINE": "RB=F",
                 "CORN": "ZC=F", "SOYBEAN": "ZS=F", "CHWHEAT": "ZW=F", "COFFEE": "KC=F", "SUGAR": "SB=F", "COCOA": "CC=F"}
VOLUME_PROXY = {"DE40": "EXS1.DE"}


def _yahoo_1h(symbol: str, since: pd.Timestamp) -> pd.DataFrame:
    """Yahoo 1h bars (all hours) for a futures hypothesis, completed bars only; GER40 takes its volume from the DAX ETF."""
    from ..providers import YahooProvider
    df = YahooProvider(FUTURES_FEEDS[symbol]).prices("730d", "1h").copy()
    df.index = df.index.tz_convert("UTC")
    if symbol in VOLUME_PROXY:
        pv = YahooProvider(VOLUME_PROXY[symbol]).prices("730d", "1h")["Volume"]
        pv.index = pv.index.tz_convert("UTC")
        df["Volume"] = pv.reindex(df.index).fillna(0).to_numpy()
    df = df[["Open", "High", "Low", "Close", "Volume"]].dropna()
    df = df[df.index + pd.Timedelta(hours=1) <= pd.Timestamp.now(tz="UTC")]
    return df[df.index >= since]


def _load(store, symbol: str, since: pd.Timestamp, h: dict | None = None) -> pd.DataFrame:
    if h and h.get("source") == "yahoo_futures":
        return _yahoo_1h(symbol, since)
    df = store.load(symbol, "1h", start=since)
    return df[df["Session"] == "regular"]


def rows(pr: dict, store) -> list:
    start = pd.Timestamp(pr["evaluation_data"]["start_utc"])
    rates = json.loads(RATE.read_text()) if RATE.exists() else {}
    out = []
    for h in pr["hypotheses"]:
        got = code_hash(h["code"])
        if got != h["code_hash"]:
            raise RuntimeError(f"{h['id']}: the rule code changed after pre-registration ({got} != {h['code_hash']}): that is a new hypothesis")
        rs, unfilled, last, log = [], 0, pd.NaT, []
        for s in h["symbols"]:
            df = _load(store, s, start - pd.Timedelta(days=WARM_DAYS), h)
            if len(df) < 60:
                continue
            last = max(last, df.index.max()) if not pd.isna(last) else df.index.max()
            r, u = trades(s, df, start, h, pr["rules"], log)
            rs += r
            unfilled += u
        a = np.array(rs, float)
        rate = rates.get(h["id"]) or {"n": 0, "per_day": None, "from": None, "to": None}
        as_of = start if pd.isna(last) or last < start else last.normalize()
        out.append({"id": h["id"], "setup": h["setup"], "start": str(start.date()), "group": h["group"], "timeframe": h["timeframe"], "unit": h["unit"], "config_hash": got,
                    "caveat": h["caveat"], "trades": pd.DataFrame(log), "unit_expectancy": "R (shares costs)", "expectancy_so_far": float(a.mean()) if len(a) else None, "unfilled": unfilled,
                    "data_through": None if pd.isna(last) else str(last), "dev_rate": rate, "progress": progress(len(a), pr["revalidation_trigger"]["trades"], rate["per_day"], as_of)})
    return out


def measure_rate(store, pr: dict, only_missing: bool = True) -> dict:
    """Signals per calendar day over the last RATE_DAYS of development data. Counts only: no outcome is calculated, and bars from
    the holdout on are cut off. Merges into the rate file; hypotheses already measured are skipped unless only_missing is False."""
    end = holdout_start("1h")
    frm = end - pd.Timedelta(days=RATE_DAYS)
    out = json.loads(RATE.read_text()) if RATE.exists() else {}
    for h in pr["hypotheses"]:
        if only_missing and h["id"] in out:
            continue
        n = 0
        for s in h["symbols"]:
            df = _load(store, s, frm - pd.Timedelta(days=WARM_DAYS), h)
            df = df[df.index < end]
            bars, seen = _bars(df), set()
            for i in range(int(df.index.searchsorted(frm)), len(df)):
                for _, key, _ in signals_at(bars, i, h):
                    n += key not in seen
                    seen.add(key)
        out[h["id"]] = {"n": n, "days": RATE_DAYS, "per_day": n / RATE_DAYS, "from": str(frm.date()), "to": str(end.date())}
    RATE.write_text(json.dumps(out, indent=2) + "\n")
    return out
