"""Backtest library: every development-period trade the pre-registered setups took on QQQ (the labelled
proxy for the Trading 212 US Tech 100 CFD), winners and losers, with the confluences present at the
signal, chart data to draw it, and a study of which confluences separated winners from losers.

Rules this follows (CLAUDE.md):
- Trades come from the saved development runs; nothing new is run and the holdout is never read
  (bars are loaded with load_dev, which refuses anything from the holdout start on).
- Confluences use only bars up to and including the completed signal bar.
- Everything here is in-sample (development) and survivorship-free for QQQ itself; costs use the
  unconfirmed US100 CFD estimate. A confluence that looks good here is a hypothesis for the forward
  test, not evidence.

python -m quantscreen.bt library   -> backtests/library/*.json and LIBRARY.md
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

from .rules import atr, day_info, session_vwap
from .run import load_config
from .show import latest_trades
from .split import load_dev

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "backtests" / "library"
SETUPS = ROOT / "setups"
SYMBOL = "QQQ"
INTRADAY = ("15m", "1h")
LIB_SETUPS = ["orb_15m", "orb_1h", "vwap_pullback_15m", "vwap_pullback_1h", "failed_breakout_15m", "failed_breakout_1h",
              "stochrsi_vol_15m", "stochrsi_vol_1h", "daily_pullback_uptrend", "tight_base_breakout"]

# name -> (label, what it means, applies to intraday / daily)
CONFLUENCES = {
    "vwap": ("VWAP", "Signal bar closed on the trade's side of the session VWAP", True, False),
    "pdhl": ("Prior-day high/low", "Entry within 0.3 ATR of the prior session's high or low", True, True),
    "opening_range": ("Opening range", "Signal bar closed beyond the opening range (first 30 minutes; the first hourly bar on 1h), in the trade's direction", True, False),
    "htf_trend": ("Higher-timeframe trend", "Intraday: last completed daily close on the trade's side of the 20-day EMA. "
                  "Daily: close on the trade's side of the 200-day average", True, True),
    "fvg": ("Order block / FVG", "An unfilled fair-value gap in the trade's direction formed in the last 10 bars", True, True),
    "sweep": ("Liquidity sweep", "In the last 5 bars price took out the prior 20-bar low (long) / high (short) and closed back inside", True, True),
    "rvol": ("Volume / RVOL", "Relative volume 1.5x or more (intraday: vs the same time of day over 20 sessions; daily: vs 20 days)", True, True),
    "key_level": ("Key level", "Entry within 0.15% of a round number ($5 steps on QQQ, about 200 points on US100)", True, True),
    "ema_stack": ("EMA stack", "8 > 21 > 50 EMA on the setup's own timeframe (reversed for shorts)", True, True),
}


def _ema(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(span=n, adjust=False).mean()


def _prep(tf: str) -> pd.DataFrame:
    """Development bars with every indicator the confluences and charts need (each value uses past bars only)."""
    df = load_dev(SYMBOL, tf)
    if tf in INTRADAY:
        df = df[df["Session"] == "regular"].copy()
    df = df[["Open", "High", "Low", "Close", "Volume"]].astype(float)
    c = df["Close"]
    df["e8"], df["e21"], df["e50"] = _ema(c, 8), _ema(c, 21), _ema(c, 50)
    df["atr"] = atr(df)
    if tf in INTRADAY:
        d = day_info(df)
        df["vwap"] = session_vwap(df, d)
        df["date"] = d["date"]
        df["mins"] = d["mins"]
        # opening range: first 30 minutes of each session (known once those bars are complete)
        or_hi, or_lo = np.full(len(df), np.nan), np.full(len(df), np.nan)
        H, L, M = df["High"].to_numpy(), df["Low"].to_numpy(), df["mins"].to_numpy()
        for s, e in zip(d["starts"], d["ends"]):
            k = s
            while k <= e and M[k] < 570 + 30:
                k += 1
            if k > s:  # known once its last bar completes (k - 1), so from that bar on
                or_hi[k - 1:e + 1], or_lo[k - 1:e + 1] = H[s:k].max(), L[s:k].min()
        df["or_hi"], df["or_lo"] = or_hi, or_lo
        # prior session high / low, and a daily series for the higher-timeframe trend
        daily = df.groupby("date").agg(High=("High", "max"), Low=("Low", "min"), Close=("Close", "last"))
        daily["ema20"] = _ema(daily["Close"], 20).where(np.arange(len(daily)) >= 19)
        prev = daily.shift(1)  # the previous completed session
        df["pdh"] = df["date"].map(prev["High"])
        df["pdl"] = df["date"].map(prev["Low"])
        df["htf_close"], df["htf_ema"] = df["date"].map(prev["Close"]), df["date"].map(prev["ema20"])
        from ..data.rvol import rvol_time_of_day
        raw = load_dev(SYMBOL, tf)
        r = rvol_time_of_day(raw, tf)
        df["rvol"] = r["cum_rvol"].reindex(df.index)
    else:
        df["pdh"], df["pdl"] = df["High"].shift(1), df["Low"].shift(1)
        df["htf_close"], df["htf_ema"] = c, c.rolling(200).mean()
        df["rvol"] = df["Volume"] / df["Volume"].rolling(20).mean().shift(1)
    return df


def _fvg(df: pd.DataFrame, i: int, long_: bool, look: int = 10):
    """Most recent unfilled FVG in the trade's direction formed within `look` bars up to i: (top, bottom, k)."""
    H, L = df["High"].to_numpy(), df["Low"].to_numpy()
    for k in range(i, max(1, i - look), -1):
        if long_ and L[k] > H[k - 2]:
            top, bot = L[k], H[k - 2]
            if L[k:i + 1].min() > bot:  # not fully filled since
                return top, bot, k
        if not long_ and H[k] < L[k - 2]:
            top, bot = L[k - 2], H[k]
            if H[k:i + 1].max() < top:
                return top, bot, k
    return None


def _sweep(df: pd.DataFrame, i: int, long_: bool) -> bool:
    H, L, C = df["High"].to_numpy(), df["Low"].to_numpy(), df["Close"].to_numpy()
    for k in range(max(21, i - 4), i + 1):
        if long_:
            lvl = L[k - 20:k].min()
            if L[k] < lvl and C[k] > lvl:
                return True
        else:
            lvl = H[k - 20:k].max()
            if H[k] > lvl and C[k] < lvl:
                return True
    return False


def confluences_at(df: pd.DataFrame, i: int, side: str, entry: float, tf: str) -> dict:
    """True / False / None (not applicable or not enough history) for each confluence at signal bar i."""
    b = df.iloc[i]
    long_ = side == "long"
    sgn = 1 if long_ else -1
    intraday = tf in INTRADAY
    nz = lambda x: x is not None and not (isinstance(x, float) and np.isnan(x))
    out: dict = {}
    out["vwap"] = bool(sgn * (b.Close - b.vwap) > 0) if intraday and nz(b.get("vwap")) else None
    out["pdhl"] = bool(min(abs(entry - b.pdh), abs(entry - b.pdl)) <= 0.3 * b.atr) if nz(b.pdh) and nz(b.atr) else None
    if intraday:
        out["opening_range"] = bool(b.Close > b.or_hi if long_ else b.Close < b.or_lo) if nz(b.or_hi) else None
    else:
        out["opening_range"] = None
    out["htf_trend"] = bool(sgn * (b.htf_close - b.htf_ema) > 0) if nz(b.htf_ema) and nz(b.htf_close) else None
    out["fvg"] = _fvg(df, i, long_) is not None if i >= 12 else None
    out["sweep"] = _sweep(df, i, long_) if i >= 25 else None
    out["rvol"] = bool(b.rvol >= 1.5) if nz(b.rvol) else None
    out["key_level"] = bool(abs(entry - round(entry / 5) * 5) <= entry * 0.0015)
    out["ema_stack"] = bool((b.e8 > b.e21 > b.e50) if long_ else (b.e8 < b.e21 < b.e50)) if i >= 50 else None
    return out


def _legs(s: str) -> list:
    out = []
    for part in str(s or "").split(";"):
        m = re.match(r"([a-z0-9_]+)@([-\d.]+)x([\d.]+)", part)
        if m:
            out.append({"reason": m.group(1), "price": float(m.group(2)), "size": float(m.group(3))})
    return out


def explain(t: dict, cfg: dict) -> list:
    """Why the trade ended as it did, from its recorded numbers."""
    L = []
    r, mfe, mae = t["net_r"], t["mfe_r"], t["mae_r"]
    tps = [x["r"] for x in cfg["targets"]]
    reason = t["exit_reason"]
    legs = t["legs"]
    if any(l["reason"] == "tp1" for l in legs) and len(tps) > 1:
        L.append(f"Target 1 (+{tps[0]}R) was hit, banking {legs[0]['size']:.0%} of the position.")
    if "tp2" in reason or (len(tps) == 1 and "tp1" in reason):
        L.append(f"The final target (+{tps[-1]}R) was hit.")
    if reason.endswith("stop") or reason == "stop":
        if mfe < 0.25:
            L.append(f"It went against the trade almost immediately (best move +{mfe:.2f}R) and hit the stop.")
        else:
            L.append(f"It reached +{mfe:.2f}R in its favour, then reversed to the stop.")
    if "session_close" in reason:
        L.append(f"Neither the stop nor the final target was hit before the session close (best +{mfe:.2f}R, worst -{mae:.2f}R).")
    if reason.endswith("time") and "session" not in reason:
        L.append(f"The maximum hold ran out (best +{mfe:.2f}R, worst -{mae:.2f}R), so it closed at the last bar.")
    if reason == "oco_both_sides":
        L.append("One bar went through both sides of the range, which the engine counts as a loss (it can't know the order).")
    have = [CONFLUENCES[k][0] for k, v in t["conf"].items() if v]
    lack = [CONFLUENCES[k][0] for k, v in t["conf"].items() if v is False]
    if have:
        L.append(f"Present at the signal: {', '.join(have)}.")
    if lack:
        L.append(f"Missing: {', '.join(lack)}.")
    L.append(f"Result {r:+.2f}R after estimated US100 CFD costs ({t['gross_r']:+.2f}R before). "
             "One trade can't show whether a confluence matters: see the study across all trades.")
    return L


def study(trades: list) -> dict:
    """For each setup (and all pooled): win rate and expectancy with vs without each confluence, with a
    bootstrap interval on the difference. In-sample; many comparisons, so some will look good by chance."""
    out = {}
    groups = {"all": trades}
    for t in trades:
        groups.setdefault(t["setup"], []).append(t)
    rng = np.random.default_rng(7)
    for g, ts in groups.items():
        rows = []
        for k in CONFLUENCES:
            yes = np.array([t["net_r"] for t in ts if t["conf"].get(k) is True])
            no = np.array([t["net_r"] for t in ts if t["conf"].get(k) is False])
            if len(yes) < 5 or len(no) < 5:
                continue
            diffs = [rng.choice(yes, len(yes)).mean() - rng.choice(no, len(no)).mean() for _ in range(1000)]
            lo, hi = np.percentile(diffs, [2.5, 97.5])
            rows.append({"key": k, "label": CONFLUENCES[k][0], "n_with": int(len(yes)), "n_without": int(len(no)),
                         "win_with": round(float((yes > 0).mean() * 100), 1), "win_without": round(float((no > 0).mean() * 100), 1),
                         "exp_with": round(float(yes.mean()), 3), "exp_without": round(float(no.mean()), 3),
                         "diff": round(float(yes.mean() - no.mean()), 3), "ci": [round(float(lo), 3), round(float(hi), 3)],
                         "clear": bool(lo > 0 or hi < 0), "enough": bool(min(len(yes), len(no)) >= 30)})
        r = np.array([t["net_r"] for t in ts])
        out[g] = {"n": int(len(ts)), "win_rate": round(float((r > 0).mean() * 100), 1) if len(r) else None,
                  "expectancy": round(float(r.mean()), 3) if len(r) else None, "rows": rows}
    n_tests = sum(len(v["rows"]) for v in out.values())
    out["_note"] = (f"In-sample (development data), {n_tests} comparisons: at a 95% interval about {max(1, round(n_tests * 0.05))} "
                    "would look 'clear' by chance alone. A confluence that helps here must be written into a new pre-registered "
                    "setup and proven on fresh data (the forward test) before it counts.")
    return out


def _r(x, d=4):
    return None if x is None or (isinstance(x, float) and np.isnan(x)) else round(float(x), d)


def build() -> dict:
    OUT.mkdir(parents=True, exist_ok=True)
    frames: dict = {}
    trades: list = []
    for sid in LIB_SETUPS:
        cfg = load_config(SETUPS / f"{sid}.json")
        tf = cfg["timeframe"]
        if tf not in frames:
            frames[tf] = _prep(tf)
        df = frames[tf]
        try:
            tt = latest_trades(sid)
        except SystemExit:
            continue
        q = tt[tt["symbol"] == SYMBOL]
        for _, t in q.iterrows():
            sig = pd.Timestamp(t["signal_time"])
            if sig not in df.index:
                continue
            i = df.index.get_loc(sig)
            side = t["side"]
            sgn = 1 if side == "long" else -1
            entry, risk = float(t["entry_ref"]), float(t["risk"])
            net = t.get("net_r_us100_cfd_est")
            net = float(net) if pd.notna(net) else float(t["net_r_shares"])
            rec = {"id": f"{sid}:{sig.strftime('%Y%m%d%H%M')}:{side}", "setup": sid, "tf": tf, "side": side,
                   "signal_time": int(sig.timestamp()), "fill_time": int(pd.Timestamp(t["fill_time"]).timestamp()),
                   "exit_time": int(pd.Timestamp(t["exit_time"]).timestamp()), "entry": _r(entry), "fill": _r(t["fill"]),
                   "stop": _r(t["stop"]), "risk": _r(risk), "targets": [_r(entry + sgn * x["r"] * risk) for x in cfg["targets"]],
                   "exit_reason": t["exit_reason"], "legs": _legs(t["legs"]), "gross_r": _r(t["gross_r"], 3), "net_r": _r(net, 3),
                   "mfe_r": _r(t["mfe_r"], 3), "mae_r": _r(t["mae_r"], 3)}
            rec["win"] = rec["net_r"] > 0
            rec["conf"] = confluences_at(df, i, side, entry, tf)
            rec["n_conf"] = sum(1 for v in rec["conf"].values() if v)
            b = df.iloc[i]
            lv = {"pdh": _r(b.get("pdh")), "pdl": _r(b.get("pdl")), "vwap": _r(b.get("vwap")) if tf in INTRADAY else None,
                  "or_hi": _r(b.get("or_hi")) if tf in INTRADAY else None, "or_lo": _r(b.get("or_lo")) if tf in INTRADAY else None,
                  "rvol": _r(b.get("rvol"), 2), "atr": _r(b.get("atr"))}
            f = _fvg(df, i, side == "long") if i >= 12 else None
            if f:
                lv["fvg"] = {"top": _r(f[0]), "bottom": _r(f[1]), "time": int(df.index[f[2]].timestamp())}
            rec["levels"] = lv
            rec["explain"] = explain(rec, cfg)
            trades.append(rec)
    for tf, df in frames.items():  # the bars, so charts can be drawn anywhere (Render has no bar store)
        cols = ["Open", "High", "Low", "Close", "Volume", "e8", "e21", "e50"] + (["vwap"] if tf in INTRADAY else [])
        rows = [[int(ts.timestamp())] + [_r(v) for v in r] for ts, r in zip(df.index, df[cols].itertuples(index=False))]
        (OUT / f"bars_{SYMBOL}_{tf}.json").write_text(json.dumps({"cols": ["t"] + cols, "rows": rows}, separators=(",", ":")))
    trades.sort(key=lambda t: t["signal_time"], reverse=True)
    setups = {}
    for sid in LIB_SETUPS:
        cfg = load_config(SETUPS / f"{sid}.json")
        setups[sid] = {"timeframe": cfg["timeframe"], "hypothesis": cfg["hypothesis"], "entry": cfg["entry"], "stop": cfg["stop"],
                       "targets": cfg["targets"], "exit": cfg["exit"], "written": cfg.get("written")}
    meta = {"symbol": SYMBOL, "proxy_for": "Trading 212 US Tech 100 CFD", "sample": "in-sample (development)",
            "dates": {tf: [str(df.index[0].date()), str(df.index[-1].date())] for tf, df in frames.items()},
            "costs": "estimated US100 CFD costs (unconfirmed, data/costs.csv)",
            "confluences": {k: {"label": v[0], "rule": v[1]} for k, v in CONFLUENCES.items()}, "setups": setups,
            "n": len(trades)}
    (OUT / f"trades_{SYMBOL}.json").write_text(json.dumps({"meta": meta, "trades": trades}, separators=(",", ":")))
    st = study(trades)
    (OUT / f"study_{SYMBOL}.json").write_text(json.dumps(st, indent=1))
    _report(meta, trades, st)
    return {"trades": len(trades), "files": sorted(p.name for p in OUT.glob("*.json"))}


def _report(meta: dict, trades: list, st: dict) -> None:
    L = ["# Backtest library (QQQ as the US100 proxy)", "",
         f"{meta['n']} trades from the pre-registered setups' development runs: **{meta['sample']}**, costs: {meta['costs']}. "
         "QQQ is a labelled proxy for the Trading 212 US Tech 100 CFD. Dates: " +
         ", ".join(f"{tf} {a} to {b}" for tf, (a, b) in meta["dates"].items()) + ".", "",
         "Browse every trade with its chart on the site: **Library** button. Rebuild: `python -m quantscreen.bt library`.", "",
         "## Confluence study (pooled, all setups)", "", st["_note"], "",
         "| Confluence | Trades with / without | Win % with / without | Expectancy with / without | Difference (95% interval) |",
         "|---|---|---|---|---|"]
    for r in st["all"]["rows"]:
        L.append(f"| {r['label']} | {r['n_with']} / {r['n_without']} | {r['win_with']} / {r['win_without']} | "
                 f"{r['exp_with']:+.3f} / {r['exp_without']:+.3f} | {r['diff']:+.3f} ({r['ci'][0]:+.3f} to {r['ci'][1]:+.3f})"
                 f"{' clear' if r['clear'] else ''} |")
    L += ["", "## By setup", "", "| Setup | Trades | Win % | Expectancy (R) |", "|---|---|---|---|"]
    for g, v in st.items():
        if g in ("all", "_note"):
            continue
        L.append(f"| {g} | {v['n']} | {v['win_rate']} | {v['expectancy']:+.3f} |")
    (ROOT / "LIBRARY.md").write_text("\n".join(L) + "\n")
