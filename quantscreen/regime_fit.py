"""Which strategies suit today's market (user's request, 8 Dec 2026: "allow the scan to show all possible strategies and determine which ones
are best suited for the live market environment when I press scan or when you send out an alert").

Market regime = QQQ's last completed close above / below its 200-day average x VIX's last completed close below / at or above 20: the
same split the research and library reports use (research.harness.data.context: a row dated D holds what was known before D's open).

- `python -m quantscreen.regime_fit build` (the Mac: it has the bar store and the trade files) tags every recorded trade of every strategy
  with the regime on its signal day and writes backtests/research/regime_fit.json (committed, so the cloud scan can read it):
  per strategy, trades / won % / average R after costs / 95% range overall and in each of the four regimes.
- `current()` reads today's regime from Yahoo's completed daily bars (works in GitHub Actions and on Render).
- `ranked(now_regime)` lists EVERY strategy in the table with its record in markets like today's and a plain label.
These are past results split by market type: descriptive, mostly in-sample for the split itself (the regime was not chosen in advance per
strategy), and under 30 trades in a regime is too few to judge. A label never changes a card's levels, gate or alert rules."""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "backtests" / "research" / "regime_fit.json"
REGIMES = ["uptrend, calm", "uptrend, stressed", "downtrend, calm", "downtrend, stressed"]
MEANING = {"uptrend": "QQQ above its 200-day average", "downtrend": "QQQ below its 200-day average",
           "calm": "VIX below 20", "stressed": "VIX 20 or higher"}
MIN_N = 30
RESEARCH_IDS = {"e61": "N1", "e62": "N2", "e63": "N3", "e64": "N4", "e65": "N5"}


def regime_of(qqq_up: float | None, vix: float | None) -> str | None:
    if qqq_up is None or vix is None or not np.isfinite(qqq_up) or not np.isfinite(vix):
        return None
    return f"{'uptrend' if qqq_up >= 0.5 else 'downtrend'}, {'calm' if vix < 20 else 'stressed'}"


def _stats(r: np.ndarray) -> dict:
    n = len(r)
    if n == 0:
        return {"trades": 0}
    avg = float(r.mean())
    se = float(r.std(ddof=1) / np.sqrt(n)) if n > 1 else None
    return {"trades": int(n), "won_pct": round(100 * float((r > 0).mean()), 1), "avg_r": round(avg, 4),
            "se": None if se is None else round(se, 5),
            "ci95": None if se is None else [round(avg - 1.96 * se, 3), round(avg + 1.96 * se, 3)]}


def z_bar(n_cells: int) -> float:
    """Bonferroni z over every strategy x regime cell with 30+ trades: with ~200 cells, a few look good at 95% by chance."""
    from statistics import NormalDist
    return NormalDist().inv_cdf(1 - 0.05 / max(n_cells, 1))


# ---------------------------------------------------------------- build (Mac)
def _sources() -> list:
    """[(strategy id, group, label of the record, DataFrame with signal_time and net_r)] from the committed / local trade files."""
    out = []
    for f in sorted((ROOT / "backtests" / "book" / "site_trades").glob("S*_*.csv.gz")):
        sid, grp = f.name.replace(".csv.gz", "").split("_", 1)
        out.append((sid, grp, "strategy book walk-forward (out-of-sample)", pd.read_csv(f)))
    for f in sorted((ROOT / "research" / "results" / "weekly" / "trades").glob("e*_record.csv.gz")):
        stem = f.name.replace("_record.csv.gz", "")
        code = stem.split("_")[0]
        sid = RESEARCH_IDS.get(code, code.upper().replace("E21A", "E21a"))
        out.append((sid, stem.split("_")[-1], "research walk-forward (out-of-sample)", pd.read_csv(f)))
    runs = sorted(p for p in (ROOT / "research" / "library" / "results").glob("*") if (p / "record_trades.csv.gz").exists()
                  and not p.name.endswith("_TEST"))
    if runs:
        lib = pd.read_csv(runs[-1] / "record_trades.csv.gz")
        for (sid, grp), g in lib.groupby(["strategy", "group"]):
            out.append((f"{sid}", grp, "strategy library walk-forward (out-of-sample)", g))
    cfd = ROOT / "reports" / "20261201-2159" / "trades.csv"  # the engine replayed on the CFD proxies (backtests/edge/cfd_run.json)
    if cfd.exists():
        e = pd.read_csv(cfd, usecols=["as_of", "setup_id", "net_r", "filled"])
        e = e[e["filled"].astype(bool)].rename(columns={"as_of": "signal_time"})
        for sid, g in e.groupby("setup_id"):
            out.append((sid, "cfd_proxies", "engine replay on the CFD proxies 2016-2026 (rules fixed before)", g))
    return out


def build(log=print) -> dict:
    from research.harness import data as D
    ctx = D.context().copy()
    ctx.index = ctx.index.tz_localize(None) if ctx.index.tz is not None else ctx.index
    strat: dict = {}
    for sid, grp, label, t in _sources():
        t = t[pd.to_numeric(t["net_r"], errors="coerce").notna()].copy()
        if t.empty:
            continue
        ts = pd.to_datetime(t["signal_time"], utc=True)
        day = ts.dt.tz_convert("America/New_York").dt.normalize().dt.tz_localize(None)
        reg = [regime_of(u, v) for u, v in zip(day.map(ctx["qqq_up"]), day.map(ctx["vix"]))]
        t["regime"] = reg
        t["net_r"] = t["net_r"].astype(float)
        x = strat.setdefault(sid, {"id": sid, "groups": [], "sources": set(), "_r": [], "_reg": []})
        x["groups"].append(grp)
        x["sources"].add(label)
        x["_r"] += list(t["net_r"])
        x["_reg"] += reg
        x.setdefault("from", str(ts.min())[:10])
        x["from"] = min(x["from"], str(ts.min())[:10])
        x["to"] = max(x.get("to", ""), str(ts.max())[:10])
    rows = []
    for sid, x in strat.items():
        r, reg = np.asarray(x.pop("_r"), float), np.asarray(x.pop("_reg"), dtype=object)
        x["sources"] = sorted(x["sources"])
        x["all"] = _stats(r)
        x["by_regime"] = {k: _stats(r[reg == k]) for k in REGIMES}
        x["untagged"] = int(sum(1 for v in reg if v is None))
        rows.append(x)
    n_cells = sum(1 for x in rows for v in x["by_regime"].values() if v.get("trades", 0) >= MIN_N)
    out = {"built": time.strftime("%Y-%m-%d %H:%M"), "regimes": REGIMES, "n_cells": n_cells, "z_bar": round(z_bar(n_cells), 3), "meaning": MEANING, "min_n": MIN_N,
           "strategies": sorted(rows, key=lambda s: s["id"]),
           "note": "Past trades of each strategy split by the market on their signal day (QQQ vs its 200-day average, VIX vs 20, known "
                   "before that day's open). Descriptive: the split was not chosen in advance per strategy, so a good regime figure can be "
                   "luck; under 30 trades in a regime is too few to judge. Not a forecast."}
    OUT.write_text(json.dumps(out, indent=1))
    log(f"{len(rows)} strategies -> {OUT}")
    return out


# ---------------------------------------------------------------- today (cloud or Mac)
_CUR: dict = {}


def current(ttl: int = 1800) -> dict:
    """Today's regime from Yahoo's COMPLETED daily bars (today's bar is dropped until the session is over)."""
    if _CUR.get("at", 0) > time.time() - ttl:
        return _CUR["out"]
    out = {"regime": None, "why": "no data"}
    try:
        import yfinance as yf
        from .data.fresh import closed_daily
        q = closed_daily(yf.Ticker("QQQ").history(period="2y", auto_adjust=True))
        v = closed_daily(yf.Ticker("^VIX").history(period="3mo"))
        if len(q) >= 200 and len(v):
            c, sma = float(q["Close"].iloc[-1]), float(q["Close"].tail(200).mean())
            vix = float(v["Close"].iloc[-1])
            reg = regime_of(1.0 if c > sma else 0.0, vix)
            out = {"regime": reg, "qqq_close": round(c, 2), "qqq_sma200": round(sma, 2), "vix": round(vix, 2),
                   "as_of": str(q.index[-1].date()),
                   "text": f"{reg}: QQQ {c:,.2f} is {'above' if c > sma else 'below'} its 200-day average ({sma:,.2f}); VIX {vix:.1f} "
                           f"({'below' if vix < 20 else 'at or above'} 20). From the last completed daily bars ({q.index[-1].date()})."}
    except Exception as e:  # noqa: BLE001
        out = {"regime": None, "why": f"{type(e).__name__}"}
    _CUR.update(at=time.time(), out=out)
    return out


def table() -> dict:
    return json.loads(OUT.read_text()) if OUT.exists() else {"strategies": []}


def fit_of(row: dict, regime: str | None, z: float = 3.5) -> dict:
    """The plain verdict for one strategy in today's regime. z = the table's multiple-testing bar (z_bar)."""
    a = row.get("all") or {}
    if not regime:
        return {"label": "unknown", "text": "Today's market regime is unknown (no data), so fit can't be judged.", "rank": 3}
    r = (row.get("by_regime") or {}).get(regime) or {"trades": 0}
    n, avg, ci = r.get("trades", 0), r.get("avg_r"), r.get("ci95") or [None, None]
    base = (f"In markets like today's ({regime}) it averaged {avg:+.3f}R a trade over {n} past trades (won {r['won_pct']:.0f}%)"
            if n else f"No past trades in markets like today's ({regime})")
    allx = f"; in all markets {a['avg_r']:+.3f}R over {a['trades']:,}" if a.get("trades") else ""
    if n < MIN_N:
        lab, rank, word = "too few", 3, "too few trades in this kind of market to judge"
    elif avg > 0 and r.get("se") and avg - z * r["se"] > 0:
        lab, rank, word = "suits today", 0, ("SUITS TODAY'S MARKET (positive, and still above 0 after allowing for testing every strategy "
                                             "in every kind of market)")
    elif avg > 0 and ci[0] is not None and ci[0] > 0:
        lab, rank, word = "positive, could be luck", 1, ("positive in this kind of market (95% range above 0), but not after allowing for "
                                                         "how many strategies and markets were checked: could be luck")
    elif avg > 0:
        lab, rank, word = "positive, could be luck", 1, "positive in this kind of market, but the 95% range includes 0 (could be luck)"
    else:
        lab, rank, word = "loses here", 2, "LOSES in this kind of market"
    return {"label": lab, "rank": rank, "regime": regime, "record": r,
            "text": f"{word}. {base}{allx}. Past results split by market type, not a forecast."}


def ranked(regime: str | None = None, live_ids: set | None = None) -> list:
    """EVERY strategy in the table, best suited to today's market first."""
    regime = regime if regime is not None else current().get("regime")
    live_ids = live_ids or set()
    out = []
    tb = table()
    for row in tb.get("strategies", []):
        f = fit_of(row, regime, tb.get("z_bar", 3.5))
        r = f.get("record") or {}
        lo = (r.get("ci95") or [None])[0]
        out.append({"id": row["id"], "groups": row.get("groups"), "sources": row.get("sources"), "all": row.get("all"),
                    "today": r, "fit": f["label"], "fit_rank": f["rank"], "fit_text": f["text"], "live_now": row["id"] in live_ids,
                    "_key": (f["rank"], -(lo if lo is not None else -9), -(r.get("avg_r") or -9))})
    out.sort(key=lambda x: x.pop("_key"))
    return out


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "build":
        build()
    else:
        print(json.dumps(current(), indent=1))
        for x in ranked()[:15]:
            print(x["id"], x["fit"], x["fit_text"])
