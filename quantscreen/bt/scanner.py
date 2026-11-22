"""Prompt 6 scanner: only Approved setups may produce a trade. When nothing is Approved the answer
is "No trade", shown with the closest near-misses (Watch setups that held up in development too),
what each still needs to trigger, and the risk checks: earnings in the holding window, liquidity,
stretch from trend, picks that are really one bet, and a weekly trend against the trade.

Labels come only from backtests/validation/holdout.json. Nothing here (and no AI review) can raise one.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from ..data.universe import NASDAQ100_LIQUID
from ..providers import YahooProvider
from .rules import atr
from .run import load_config
from .validation_report import _strength

ROOT = Path(__file__).resolve().parents[2]
VAL = ROOT / "backtests" / "validation"
RANK = {"Rejected": 0, "Watch": 1, "Approved": 2}


def downgrade_only(system_label: str, review_label: str | None) -> str:
    """A reviewer (Claude or anyone) may lower a label or veto it, never raise it."""
    if review_label not in RANK:
        return system_label
    return min(system_label, review_label, key=lambda x: RANK[x])


def labels() -> dict:
    """{setup: {group: holdout row}} plus validation metadata."""
    ho = json.loads((VAL / "holdout.json").read_text())
    dev = json.loads((VAL / "dev.json").read_text()) if (VAL / "dev.json").exists() else {}
    meta = ho.pop("_meta", {})
    # the date the holdout was last used, from its ledger (a file's modified time changes on every fresh checkout)
    ledger = VAL.parent / "holdout.json"
    # Prompt 5's own uses only: later logged reads (forced repeats, the 22 Nov 2026 cross-market study's event setups) aren't that validation
    used = [u.get("at", "") for tf in (json.loads(ledger.read_text()).values() if ledger.exists() else [])
            if isinstance(tf, dict) for u in tf.get("used", []) if not u.get("forced_repeat") and u.get("setup") in ho]
    validated_at = max(used)[:10] if used else None
    return {"groups": ho, "dev": dev, "meta": meta, "validated_at": validated_at}


def _daily(sym: str) -> pd.DataFrame:
    """Completed daily bars (today's unfinished session is left out)."""
    df = YahooProvider(sym).prices("2y")[["Open", "High", "Low", "Close", "Volume"]].dropna(subset=["Close"])
    now = pd.Timestamp.now(tz="America/New_York")
    last = pd.Timestamp(df.index[-1])
    last_day = last.tz_convert("America/New_York").date() if last.tzinfo else last.date()
    if last_day >= now.date() and now.hour < 17:
        df = df.iloc[:-1]
    return df


def _next_earnings(sym: str):
    try:
        e = YahooProvider(sym).earnings_history()
        idx = pd.DatetimeIndex(e.index)
        idx = idx.tz_convert(None) if idx.tz is not None else idx
        fut = idx[idx >= pd.Timestamp.now().normalize()]
        return fut.min().date() if len(fut) else None
    except Exception:
        return None


def pullback_state(df: pd.DataFrame, cfg: dict) -> dict:
    """daily_pullback_uptrend on the last completed bar, and what it still needs."""
    e = cfg["entry"]
    c, l = df["Close"], df["Low"]
    sl, sm = c.rolling(e["sma_long"]).mean(), c.rolling(e["sma_mid"]).mean()
    ema = c.ewm(span=e["ema"], adjust=False).mean()
    a = atr(df)[-1]
    up = c.iloc[-1] > sl.iloc[-1] and sm.iloc[-1] > sm.iloc[-1 - e["slope_days"]]
    touch, held = l.iloc[-1] <= ema.iloc[-1], c.iloc[-1] > ema.iloc[-1]
    gap = (l.iloc[-1] - ema.iloc[-1]) / a
    if up and touch and held:
        stop = c.iloc[-1] - cfg["stop"]["atr_mult"] * a
        risk = c.iloc[-1] - stop
        return {"signal": True, "needs": "Signal on the last close: buy at the next open",
                "entry_ref": float(c.iloc[-1]), "stop": float(stop),
                "tp1": float(c.iloc[-1] + cfg["targets"][0]["r"] * risk), "tp2": float(c.iloc[-1] + cfg["targets"][1]["r"] * risk),
                "distance_atr": 0.0, "atr": float(a)}
    if not up:
        why = "below its 200-day average" if c.iloc[-1] <= sl.iloc[-1] else "50-day average not rising"
        return {"signal": False, "needs": f"Not in an uptrend ({why})", "distance_atr": None, "atr": float(a)}
    return {"signal": False, "needs": f"A dip to the 21-EMA ({ema.iloc[-1]:.2f}): the low is {gap:.1f} ATR above it"
            if gap > 0 else "Closed below the 21-EMA: needs a close back above it",
            "distance_atr": float(max(gap, 0)), "atr": float(a)}


def base_state(df: pd.DataFrame, cfg: dict) -> dict:
    """tight_base_breakout on the last completed bar."""
    e = cfg["entry"]
    h, l, c, v = df["High"], df["Low"], df["Close"], df["Volume"]
    n = e["base_days"]
    bh, bl = h.iloc[-1 - n:-1].max(), l.iloc[-1 - n:-1].min()
    rng = (bh - bl) / c.iloc[-2] * 100
    vol_ok = v.iloc[-1] >= e["vol_mult"] * v.iloc[-51:-1].mean()
    trend = c.iloc[-1] > c.rolling(e["sma"]).mean().iloc[-1]
    a = atr(df)[-1]
    if rng <= e["max_range_pct"] and c.iloc[-1] > bh and vol_ok and trend:
        stop = max(bl, c.iloc[-1] - cfg["stop"]["max_atr"] * a)
        risk = c.iloc[-1] - stop
        return {"signal": True, "needs": "Signal on the last close: buy at the next open", "entry_ref": float(c.iloc[-1]),
                "stop": float(stop), "tp1": float(c.iloc[-1] + 2 * risk), "tp2": float(c.iloc[-1] + 4 * risk), "distance_atr": 0.0, "atr": float(a)}
    if rng > e["max_range_pct"]:
        return {"signal": False, "needs": f"No tight base: the last {n} days span {rng:.0f}% (needs ≤ {e['max_range_pct']}%)", "distance_atr": None, "atr": float(a)}
    need = [f"a close above {bh:.2f} ({(bh - c.iloc[-1]) / a:.1f} ATR away)"] if c.iloc[-1] <= bh else []
    if not vol_ok:
        need.append(f"volume ≥ {e['vol_mult']}× normal")
    if not trend:
        need.append(f"price above its {e['sma']}-day average")
    return {"signal": False, "needs": "Tight base; needs " + " and ".join(need), "distance_atr": float(max(bh - c.iloc[-1], 0) / a), "atr": float(a)}


def rotation_state(frames: dict, cfg: dict) -> dict:
    e = cfg["entry"]
    wk = {s: f["Close"].resample("W-FRI").last().dropna() for s, f in frames.items()}
    C = pd.DataFrame(wk).iloc[:-1] if pd.Timestamp.now().dayofweek < 4 else pd.DataFrame(wk)  # completed weeks
    mom = (C.shift(e["skip_weeks"]) / C.shift(e["skip_weeks"] + e["lookback_weeks"]) - 1).iloc[-1].dropna()
    top = list(mom.sort_values(ascending=False).index[: e["top"]])
    return {"basket": top, "momentum": {s: round(float(mom[s]) * 100, 1) for s in top}, "as_of": str(C.index[-1].date())}


def _checks(sym: str, df: pd.DataFrame, hold_days: int) -> list:
    out = []
    ne = _next_earnings(sym)
    if ne and (pd.Timestamp(ne) - pd.Timestamp.now().normalize()).days <= hold_days * 1.5:
        out.append({"level": "bad", "text": f"Earnings {ne}: inside the holding window (gap risk)"})
    dv = float((df["Close"] * df["Volume"]).iloc[-20:].mean())
    if dv < 20e6:
        out.append({"level": "bad", "text": f"Thin: ${dv / 1e6:.0f}M a day traded"})
    a = atr(df)[-1]
    stretch = (df["Close"].iloc[-1] - df["Close"].rolling(50).mean().iloc[-1]) / a
    if stretch > 4:
        out.append({"level": "bad", "text": f"Stretched {stretch:.1f} ATR above its 50-day average"})
    w = df["Close"].resample("W-FRI").last().dropna()
    if len(w) > 11 and w.iloc[-1] < w.rolling(10).mean().iloc[-1]:
        out.append({"level": "bad", "text": "Weekly trend is down (below its 10-week average): timeframes conflict"})
    return out


def _clusters(rets: pd.DataFrame, names: list, thr: float = 0.8) -> list:
    """Groups of picks whose last 60 daily returns correlate above thr: really one bet."""
    if len(names) < 2:
        return []
    cm = rets[names].iloc[-60:].corr()
    groups, seen = [], set()
    for a in names:
        if a in seen:
            continue
        g = [b for b in names if b not in seen and (b == a or cm.loc[a, b] > thr)]
        seen.update(g)
        if len(g) > 1:
            groups.append(g)
    return groups


def scan(journal_log=None) -> dict:
    """The page's data: the verdict, approved setups (none today) and near-misses with today's state."""
    lab = labels()
    approved, near = [], []
    for s, r in lab["groups"].items():
        for g, v in (r.get("groups") or {}).items():
            item = {"setup": s, "market": g, "label": v["label"], "n": v["n"], "expectancy": v.get("expectancy"),
                    "ci": v.get("ci"), "failed": [k for k, c in v["checks"].items() if not c["pass"]]}
            if v["label"] == "Approved":
                approved.append(item)
            elif v["label"] == "Watch" and not _strength(s, g, v, lab["dev"]):
                near.append(item)
    out = {"verdict": "Trade candidates available" if approved else "No trade", "approved": approved,
           "validated_at": lab["validated_at"], "near_misses": [], "generated_at": time.strftime("%Y-%m-%d %H:%M"),
           "note": "Near-misses are not approved. They are shown so you can see how close they are and follow them as paper "
                   "trades (the forward test). Labels come only from the validation results; no review can raise them."}
    frames, fetched = {}, {}
    for sym in NASDAQ100_LIQUID:
        try:
            frames[sym] = _daily(sym)
            fetched[sym] = str(frames[sym].index[-1])[:10]
        except Exception:
            pass
    rets = pd.DataFrame({s: f["Close"].pct_change() for s, f in frames.items()})
    for item in near:
        cfg = load_config(ROOT / "setups" / f"{item['setup']}.json")
        if item["setup"] == "weekly_momentum_rotation":
            item["state"] = rotation_state(frames, cfg) if frames else None  # no data (e.g. the feed is down)
            item["clusters"] = _clusters(rets, item["state"]["basket"]) if item["state"] else []
            out["near_misses"].append(item)
            continue
        fn = pullback_state if item["setup"] == "daily_pullback_uptrend" else base_state
        rows = []
        for sym, df in frames.items():
            try:
                st = fn(df, cfg)
            except Exception:
                continue
            st.update({"symbol": sym, "close": float(df["Close"].iloc[-1]), "bar": fetched[sym]})
            rows.append(st)
        rows.sort(key=lambda x: (not x["signal"], x["distance_atr"] if x["distance_atr"] is not None else 99))
        for st in rows[:8]:
            st["checks"] = _checks(st["symbol"], frames[st["symbol"]], cfg["exit"]["max_bars"]) if st["signal"] or (st["distance_atr"] or 99) < 1.5 else []
        item["candidates"] = rows[:8]
        item["signals"] = [x["symbol"] for x in rows if x["signal"]]
        item["clusters"] = _clusters(rets, item["signals"])
        if journal_log:
            for st in rows:
                if st["signal"]:
                    journal_log(item, st, cfg)
        out["near_misses"].append(item)
    out["data_as_of"] = max(fetched.values()) if fetched else None
    return out
