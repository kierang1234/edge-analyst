"""The monthly ETF trend rule for Trading 212 Invest (strategy search X203 / X401; passed its one look at the locked 2024-2026 data as
a logged exception, the user's call, 22 Nov 2026). Label: TRIAL until its live record builds up.

Rule (bt/wide.py `monthly_trend`, unchanged): at a month's last close, an ETF qualifies when its close is above its 210-day average
and above its close 252 trading days earlier. Buy at the next open when it turns from no to yes; sell at the close of the day after
the first month-end where it is no; stop 5 daily ATR below the entry. Real shares, no CFD.

`build()` returns every ETF's state at the last COMPLETED month-end (buy / hold / sell / out), plus what today's close would say if
the month ended today (a preview, not a signal). Written into backtests/book/signals.json by `python -m quantscreen.book signals --save`
(the nightly job), so the site and emails read it without a new file."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
SEARCH = ROOT / "research" / "search"


def markets() -> list:
    a = json.loads((ROOT / "setups" / "search" / "X203_v1.json").read_text())["groups"]["etfs"]["markets"]
    b = (ROOT / "backtests" / "universe" / "etfs_wide.txt").read_text().split()
    return list(dict.fromkeys(a + b))


def record() -> dict:
    """The rule's measured results (development walk-forward and the one look at the locked years), from the search's files."""
    out = {}
    try:
        h = json.loads((SEARCH / "holdout_etf_trend_pooled.json").read_text())
        out["locked_years"] = {"trades": h["trades"], "from": "2024-01-01", "to": "2026-11-20", "net_r": h["net_r"], "won_pct": h["won_pct"],
                               "ci95": h["ci95"], "sample": "out-of-sample: the locked years, one look (a logged exception)"}
    except Exception:
        pass
    dev = []
    for rnd, sid, gid in ((2, "X203", "etfs"), (4, "X401", "etfs_wide")):
        try:
            c = next(c for c in json.loads((SEARCH / f"round{rnd}.json").read_text())["cells"] if c["id"] == sid and c["group"] == gid)
            dev.append(c["record"])
        except Exception:
            pass
    if dev:
        n = sum(d["trades"] for d in dev)
        out["development"] = {"trades": n, "from": min(d["from"] for d in dev), "to": max(d["to"] for d in dev),
                              "net_r": round(sum(d["net_r"] * d["trades"] for d in dev) / n, 4),
                              "won_pct": round(sum(d["won_pct"] * d["trades"] for d in dev) / n, 1),
                              "sample": "walk-forward on development data (each year scored with settings picked from earlier years)"}
    return out


def _qualifies(c: np.ndarray, i: int) -> bool | None:
    if i < 252 or i >= len(c):
        return None
    return bool(c[i] > c[i - 209:i + 1].mean() and c[i] > c[i - 252])


def state(df: pd.DataFrame, today: pd.Timestamp | None = None) -> dict | None:
    """One ETF's state from completed daily bars (index: UTC dates)."""
    df = df.dropna(subset=["Close"])
    if len(df) < 300:
        return None
    today = (today or pd.Timestamp.now(tz="UTC")).tz_convert(None).normalize()
    idx = df.index.tz_convert(None) if df.index.tz is not None else df.index
    c = df["Close"].to_numpy(float)
    # a month-end is complete once a bar of the next month exists, or the month itself is over
    month = idx.to_period("M")
    ends = [i for i in range(len(df)) if (i + 1 < len(df) and month[i + 1] != month[i]) or (i == len(df) - 1 and month[i] < today.to_period("M"))]
    if len(ends) < 2:
        return None
    k, p = ends[-1], ends[-2]
    now, prev = _qualifies(c, k), _qualifies(c, p)
    if now is None or prev is None:
        return None
    action = "BUY" if now and not prev else "HOLD" if now else "SELL" if prev else "OUT"
    h, l = df["High"].to_numpy(float), df["Low"].to_numpy(float)
    tr = np.maximum(h[1:] - l[1:], np.maximum(abs(h[1:] - c[:-1]), abs(l[1:] - c[:-1])))
    atr = float(pd.Series(tr).rolling(14).mean().iloc[-1])
    last = len(df) - 1
    preview = _qualifies(c, last)
    return {"action": action, "month_end": str(idx[k].date()), "close_at_month_end": round(float(c[k]), 4), "last_close": round(float(c[last]), 4),
            "last_bar": str(idx[last].date()), "stop_if_bought_now": round(float(c[last] - 5 * atr), 4), "atr": round(atr, 4),
            "avg_210": round(float(c[last - 209:last + 1].mean()), 4), "year_ago": round(float(c[last - 252]), 4),
            "would_qualify_today": preview}


def build(store=None, refresh: bool = False, log=print) -> dict:
    from ..data.store import BarStore
    store = store or BarStore()
    if refresh:
        import time
        from ..data.yahoo import YahooBars
        y = YahooBars()
        for s in markets():
            try:
                store.update(s, "1d", y)
            except Exception as e:
                log(f"  {s}: {type(e).__name__}: {str(e)[:60]}")
            time.sleep(0.4)
    rows, missing = [], []
    for s in markets():
        try:
            st = state(store.load(s, "1d"))
        except Exception:
            st = None
        if st is None:
            missing.append(s)
            continue
        rows.append({"market": s, **st})
    order = {"BUY": 0, "SELL": 1, "HOLD": 2, "OUT": 3}
    rows.sort(key=lambda r: (order[r["action"]], r["market"]))
    me = max((r["month_end"] for r in rows), default=None)
    return {"id": "ETF-TREND", "name": "Monthly ETF trend (Invest)", "label": "TRIAL",
            "why_label": "passed its one look at the locked 2024-2026 data (a logged exception, the user's call), not the finalist route; "
                         "trade it small until its live record builds up",
            "how": "At each month's last close: own an ETF that is above its 210-day (10-month) average and above its level a year ago. "
                   "Buy at the next open when it turns yes; sell the day after the first month-end it is no. Stop 5 ATR below the entry. "
                   "Real shares in Trading 212 Invest (no nightly CFD fee).",
            "instrument": "Trading 212 Invest: buy the shares (not a CFD)", "month_end": me,
            "counts": {a: sum(r["action"] == a for r in rows) for a in order}, "rows": rows, "missing": missing, "record": record(),
            "note": "Signals are for the last completed month-end; 'would qualify today' is a preview only. Backtest fills were at the next "
                    "open after the month-end: buying later fills at a different price. Today's ETFs only (survivorship)."}
