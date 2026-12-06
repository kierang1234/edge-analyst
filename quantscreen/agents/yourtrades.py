"""Your demo trades -> the strategy behind them (user's request, 6 Dec 2026: "if I start logging demo trades I take with you, can you
figure out strategies that would have gotten those profits").

1. fetch(): your settled trades from the website (owner only, X-Push-Secret; the Mac can't reach the online journal directly).
2. features_1h(): the same readings for every completed hourly bar of a market, from Yahoo bars, with no look-ahead: hourly readings
   use bars closed by then, daily readings only daily bars completed (21:00 UTC) before it.
3. fingerprint(): your trade's readings at its entry (the last hourly bar closed before it), relative to your side ("with the daily
   trend" / "against it").
4. mine(): your trades grouped by each reading: trades, won, average R. Descriptive only.
5. base_rate(): the honest test. Take a winning trade's pattern (side + daily trend + hourly trend + session), find every earlier
   time the same pattern appeared on that market BEFORE your first logged trade, enter at the next bar's open with your stop distance
   (in hourly ATR) and your first target (in R), stop first, out after 24 bars, costs from data/costs.csv. That says whether trading
   the pattern mechanically would have made money, not just whether your few trades did.

Rules: under 30 of your trades is far too few to judge anything; a pattern with a positive base rate is a HYPOTHESIS that still
needs pre-registration (setups/search, the search protocol) and fresh data before it's a strategy. Never pick a rule from your
winners alone (that's hindsight). Your trades stay private: nothing here is committed or published."""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reports" / "yourtrades"
SITE = "https://edge-analyst.onrender.com"
MIN_N = 30
HOLD_BARS = 24
TARGETS = (1.0, 2.0)  # fixed exits for the history test
PATTERN = ("side", "daily_trend", "hourly_trend", "session")
LABELS = {
    "daily_trend": "daily trend (close vs 50-day average)",
    "daily_ema": "daily EMA 21/50 stack",
    "hourly_trend": "hourly EMA 21/50 stack",
    "daily_stoch": "daily Stoch RSI",
    "hourly_stoch": "hourly Stoch RSI",
    "session": "session (UK time)",
    "weekday": "day of week",
    "stop_atr": "stop distance (hourly ATRs)",
    "target_r": "first target (R)",
    "volatility": "daily ATR vs its 100-day median",
}


# ---- data ---------------------------------------------------------------------------------------------------------------------------

def fetch(site: str = SITE, http=None) -> list:
    import os

    import requests
    secret = os.environ.get("PUSH_SECRET")
    if not secret:
        raise RuntimeError("PUSH_SECRET isn't in .env.local (it's the Alerts code)")
    r = (http or requests).get(f"{site}/api/agents/mytrades", headers={"X-Push-Secret": secret}, timeout=120)
    if r.status_code != 200:
        raise RuntimeError(f"the site answered HTTP {r.status_code}")
    return r.json().get("trades") or []


def yahoo_symbols(market: str) -> tuple:
    from ..instruments import resolve
    s = resolve(market)
    return s.get("cash") or market, s.get("fut") or s.get("cash") or market


_BARS: dict = {}


def bars(market: str) -> tuple:
    """(daily 5y, hourly 730d) completed Yahoo bars, UTC; hourly from the 24-hour future when there is one."""
    if market in _BARS:
        return _BARS[market]
    import yfinance as yf
    daily_sym, hourly_sym = yahoo_symbols(market)

    def get(sym, period, interval):
        df = yf.Ticker(sym).history(period=period, interval=interval, auto_adjust=True)
        if df is None or df.empty:
            return None
        df = df[["Open", "High", "Low", "Close", "Volume"]].dropna(subset=["Close"])
        df.index = pd.to_datetime(df.index, utc=True) if df.index.tz is None else df.index.tz_convert("UTC")
        return df

    d = get(daily_sym, "5y", "1d")
    h = get(hourly_sym, "730d", "1h")
    if h is None and hourly_sym != daily_sym:
        h = get(daily_sym, "730d", "1h")
    if h is not None:
        h = h[h.index + pd.Timedelta(hours=1) <= pd.Timestamp.now(tz="UTC")]  # completed bars only
    _BARS[market] = (d, h)
    return d, h


# ---- readings ------------------------------------------------------------------------------------------------------------------------

def _stoch_k(c: pd.Series) -> pd.Series:
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    rsi = 100 - 100 / (1 + up / dn.replace(0, np.nan))
    lo, hi = rsi.rolling(14).min(), rsi.rolling(14).max()
    return ((rsi - lo) / (hi - lo).replace(0, np.nan) * 100).rolling(3).mean()


def _atr(df: pd.DataFrame) -> pd.Series:
    c, h, l = df["Close"], df["High"], df["Low"]
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / 14, adjust=False).mean()


def _stack(c: pd.Series) -> pd.Series:
    e21, e50 = c.ewm(span=21, adjust=False).mean(), c.ewm(span=50, adjust=False).mean()
    return pd.Series(np.where((c > e21) & (e21 > e50), 1, np.where((c < e21) & (e21 < e50), -1, 0)), index=c.index)


def _zone(k):
    return None if pd.isna(k) else "oversold (<20)" if k < 20 else "overbought (>80)" if k > 80 else "middle"


def session_of(t: pd.Timestamp) -> str:
    uk = t.tz_convert("Europe/London")
    m = uk.hour * 60 + uk.minute
    return ("Asia (before 07:00)" if m < 420 else "London (07:00-13:30)" if m < 810 else "New York open (13:30-16:00)" if m < 960
            else "New York afternoon (16:00-21:00)" if m < 1260 else "after hours (21:00+)")


def features_1h(d: pd.DataFrame, h: pd.DataFrame) -> pd.DataFrame:
    """One row per completed hourly bar, keyed by the bar's CLOSE time. Daily readings come from the last daily bar completed by then."""
    c = d["Close"]
    dd = pd.DataFrame({"d_trend50": np.sign(c - c.rolling(50).mean()), "d_ema": _stack(c), "d_stoch": _stoch_k(c),
                       "d_atr_pct": _atr(d) / c})
    dd["d_vol"] = dd["d_atr_pct"] / dd["d_atr_pct"].rolling(100).median()
    dd.index = pd.DatetimeIndex(dd.index.date).tz_localize("UTC") + pd.Timedelta(hours=21)  # usable from 21:00 UTC on its own day
    hh = pd.DataFrame({"close": h["Close"], "h_ema": _stack(h["Close"]), "h_stoch": _stoch_k(h["Close"]), "h_atr": _atr(h)})
    hh.index = h.index + pd.Timedelta(hours=1)  # bar close
    f = pd.merge_asof(hh.sort_index(), dd.sort_index(), left_index=True, right_index=True, direction="backward")
    return f.dropna(subset=["d_trend50", "h_atr"])


def _rel(x, side):
    if pd.isna(x) or x == 0:
        return "mixed"
    return "with" if np.sign(x) == side else "against"


def readings_at(row: pd.Series, side: int, when: pd.Timestamp, stop_dist: float | None = None, r_t1: float | None = None) -> dict:
    out = {"side": "long" if side > 0 else "short", "daily_trend": _rel(row["d_trend50"], side), "daily_ema": _rel(row["d_ema"], side),
           "hourly_trend": _rel(row["h_ema"], side), "daily_stoch": _zone(row["d_stoch"]), "hourly_stoch": _zone(row["h_stoch"]),
           "session": session_of(when), "weekday": when.tz_convert("Europe/London").strftime("%A"),
           "volatility": None if pd.isna(row.get("d_vol")) else "high" if row["d_vol"] > 1.25 else "low" if row["d_vol"] < 0.8 else "normal"}
    if stop_dist and row["h_atr"]:
        s = stop_dist / row["h_atr"]
        out["stop_atr"] = "under 0.5" if s < 0.5 else "0.5-1" if s < 1 else "1-2" if s < 2 else "2+"
        out["_stop_atr"] = round(float(s), 3)
    if r_t1:
        out["target_r"] = "under 1.5R" if r_t1 < 1.5 else "1.5-2.5R" if r_t1 < 2.5 else "2.5R+"
        out["_r_t1"] = round(float(r_t1), 2)
    return out


def entry_time(t: dict) -> pd.Timestamp:
    return pd.Timestamp(int(t.get("trigger_utc") or t["created_utc"]), unit="s", tz="UTC")


def fingerprint(t: dict, feats: pd.DataFrame) -> dict | None:
    """The trade's readings from the last hourly bar closed at or before its entry. None when there is no bar within 6 hours."""
    when = entry_time(t)
    f = feats[feats.index <= when]
    if f.empty or when - f.index[-1] > pd.Timedelta(hours=6):
        return None
    side = 1 if str(t.get("direction")).lower() == "long" else -1
    entry, stop, tp1 = (float(t[k]) if t.get(k) is not None else None for k in ("entry", "stop", "tp1"))
    sd = abs(entry - stop) if entry and stop else None
    r1 = abs(tp1 - entry) / sd if sd and tp1 else None
    return readings_at(f.iloc[-1], side, when, sd, r1)


# ---- your trades by reading ----------------------------------------------------------------------------------------------------------

def mine(trades: list) -> dict:
    ok = [t for t in trades if t.get("fp")]
    out = {"trades": len(trades), "with_readings": len(ok),
           "label": "far too few to judge (under 30 trades): descriptive only" if len(ok) < MIN_N else "descriptive; a hypothesis at most"}
    groups = {}
    for key in LABELS:
        g = {}
        for t in ok:
            v = t["fp"].get(key)
            if v is None:
                continue
            d = g.setdefault(v, {"trades": 0, "won": 0, "total_r": 0.0})
            d["trades"] += 1
            d["won"] += t["realised_r"] > 0
            d["total_r"] += t["realised_r"]
        for d in g.values():
            d["avg_r"] = round(d["total_r"] / d["trades"], 3)
            d["total_r"] = round(d["total_r"], 2)
        if g:
            groups[key] = dict(sorted(g.items(), key=lambda kv: -kv[1]["trades"]))
    out["by_reading"] = groups
    return out


# ---- the base rate of a pattern ------------------------------------------------------------------------------------------------------

def simulate(feats: pd.DataFrame, h: pd.DataFrame, mask: pd.Series, side: int, stop_atr: float, r_t1: float, cost_fn,
             hold: int = HOLD_BARS) -> list:
    """Enter at the next hourly bar's open after each signal bar, stop = stop_atr x hourly ATR, target = r_t1 R; stop first on a bar
    touching both; exit at the close of the last bar if neither. One trade at a time. Returns net R per trade."""
    hb = h.copy()
    hb.index = h.index + pd.Timedelta(hours=1)  # keyed by close, like feats
    o, hi, lo, cl = (hb[k].to_numpy(float) for k in ("Open", "High", "Low", "Close"))
    pos = {t: i for i, t in enumerate(hb.index)}
    out, busy_until = [], -1
    for t in feats.index[mask.reindex(feats.index, fill_value=False).to_numpy()]:
        i = pos.get(t)
        if i is None or i + 1 >= len(o) or i < busy_until:
            continue
        e = o[i + 1]
        sd = stop_atr * feats.at[t, "h_atr"]
        if not sd or not np.isfinite(sd) or sd <= 0:
            continue
        stop, tgt = e - side * sd, e + side * r_t1 * sd
        r, j = None, i + 1
        for j in range(i + 1, min(i + 1 + hold, len(o))):
            if (lo[j] <= stop) if side > 0 else (hi[j] >= stop):
                r = -1.0
                break
            if (hi[j] >= tgt) if side > 0 else (lo[j] <= tgt):
                r = r_t1
                break
        if r is None:
            r = side * (cl[j] - e) / sd
        out.append(r - cost_fn(e) / sd)
        busy_until = j + 1
    return out


def pattern_mask(feats: pd.DataFrame, fp: dict) -> pd.Series:
    side = 1 if fp["side"] == "long" else -1
    m = pd.Series(True, index=feats.index)
    for key, col in (("daily_trend", "d_trend50"), ("hourly_trend", "h_ema")):
        want = fp.get(key)
        s = np.sign(feats[col])
        m &= (s == side) if want == "with" else (s == -side) if want == "against" else (s == 0)
    sess = feats.index.map(session_of)
    m &= pd.Series(sess == fp["session"], index=feats.index)
    return m


def base_rate(t: dict, before: pd.Timestamp, cost_fn=None) -> dict:
    """The trade's pattern traded mechanically on its market before `before` (the first logged trade): trades, win %, average net R."""
    from ..data.costs import round_trip
    d, h = bars(t["market"])
    if d is None or h is None:
        return {"available": False, "why": "no Yahoo bars"}
    feats = features_1h(d, h)
    fp = t["fp"]
    hist = feats[feats.index < before]
    side = 1 if fp["side"] == "long" else -1
    out = {"available": True, "from": str(hist.index[0].date()), "to": str(hist.index[-1].date()), "stop_atr": fp.get("_stop_atr"),
           "label": "history before your first logged trade, your stop distance, fixed 1R and 2R targets (the journal's first targets "
                    "and your manual exits vary too much to replay), costs included"}
    for tgt in TARGETS:
        rs = simulate(hist, h, pattern_mask(hist, fp), side, fp.get("_stop_atr") or 1.0, tgt,
                      cost_fn or (lambda px: round_trip(t["market"], px)))
        a = np.array(rs)
        boot = np.random.default_rng(7).choice(a, (2000, len(a))).mean(axis=1) if len(a) >= 10 else None
        out[f"{tgt:g}R"] = {"trades": int(len(a)), "won_pct": round(float((a > 0).mean() * 100), 1) if len(a) else None,
                            "avg_r": round(float(a.mean()), 3) if len(a) else None,
                            "ci95": None if boot is None else [round(float(np.percentile(boot, 2.5)), 3), round(float(np.percentile(boot, 97.5)), 3)]}
    return out


def describe(fp: dict) -> str:
    return (f"{fp['side']}, {fp['daily_trend']} the daily trend, {fp['hourly_trend']} the hourly trend, {fp['session']}")


# ---- the report ----------------------------------------------------------------------------------------------------------------------

def analyse(trades: list, log=print) -> dict:
    for t in trades:
        try:
            d, h = bars(t["market"])
            t["fp"] = fingerprint(t, features_1h(d, h)) if d is not None and h is not None else None
        except Exception as e:  # noqa: BLE001
            t["fp"] = None
            log(f"{t.get('market')}: no readings ({type(e).__name__})")
    ok = [t for t in trades if t.get("fp")]
    first = min((entry_time(t) for t in ok), default=None)
    pats = {}
    for t in ok:
        key = (t["market"], describe(t["fp"]))
        p = pats.setdefault(key, {"market": t["market"], "pattern": key[1], "your_trades": 0, "your_won": 0, "your_total_r": 0.0, "fp": t["fp"]})
        p["your_trades"] += 1
        p["your_won"] += t["realised_r"] > 0
        p["your_total_r"] = round(p["your_total_r"] + t["realised_r"], 2)
    for p in pats.values():
        if p["your_total_r"] > 0:  # only your profitable patterns get the history test (cheap, and it's what you asked)
            try:
                p["history"] = base_rate({"market": p["market"], "fp": p["fp"]}, first)
            except Exception as e:  # noqa: BLE001
                p["history"] = {"available": False, "why": type(e).__name__}
        p.pop("fp")
    return {"built_utc": time.strftime("%Y-%m-%d %H:%M", time.gmtime()), "mine": mine(trades),
            "patterns": sorted(pats.values(), key=lambda p: -p["your_total_r"]),
            "first_trade": None if first is None else str(first),
            "rules": ("Under 30 of your trades is far too few to judge. A pattern whose history is positive is a hypothesis: it is "
                      "pre-registered and tested on data after today before it becomes a strategy. Never trade a pattern because your "
                      "few trades won.")}


def markdown(rep: dict) -> str:
    m = rep["mine"]
    L = [f"# Your trades: what they have in common ({rep['built_utc']} UTC)", "",
         f"{m['trades']} settled trades of yours, {m['with_readings']} with market readings at entry. **{m['label']}.**", "",
         "Private: built on this Mac from your journal; never committed or published.", ""]
    L += ["## Your patterns, and how each did on earlier history", "",
          "| Market | Pattern | Your trades | Won | Your total R | History, 1R target | History, 2R target |",
          "|---|---|---|---|---|---|---|"]

    def cell(x):
        if not x or not x.get("trades"):
            return "no past trades"
        ci = x.get("ci95")
        return (f"{x['trades']} trades, {x['won_pct']}% won, {x['avg_r']:+.3f}R avg"
                + (f" (95% {ci[0]:+.2f} to {ci[1]:+.2f})" if ci else " (too few for a range)"))
    for p in rep["patterns"]:
        h = p.get("history") or {}
        if not h:
            hist = "not tested (your total R isn't positive) | "
        elif not h.get("available"):
            hist = f"unavailable ({h.get('why')}) | "
        else:
            hist = f"{cell(h.get('1R'))} | {cell(h.get('2R'))}"
        L.append(f"| {p['market']} | {p['pattern']} | {p['your_trades']} | {p['your_won']} | {p['your_total_r']} | {hist} |")
    L += ["", "History = the same pattern traded mechanically on that market before your first logged trade, with your stop distance "
              "(hourly ATRs) and a fixed 1R or 2R target, stop first, out after 24 hourly bars, Trading 212 costs. Positive history with a "
              "95% range above 0 = worth pre-registering as a new strategy; otherwise your result was the trade, not the pattern.", ""]
    L += ["## Your trades by reading at entry", ""]
    for key, g in m["by_reading"].items():
        L.append(f"**{LABELS[key]}:** " + "; ".join(f"{v}: {d['trades']} trades, {d['won']} won, {d['avg_r']:+.2f}R avg" for v, d in g.items()))
        L.append("")
    L += [rep["rules"], ""]
    return "\n".join(L)


def run(log=print, trades: list | None = None) -> Path:
    trades = trades if trades is not None else fetch()
    rep = analyse(trades, log)
    OUT.mkdir(parents=True, exist_ok=True)
    day = time.strftime("%Y-%m-%d")
    (OUT / f"{day}.json").write_text(json.dumps(rep, indent=1, default=str))
    f = OUT / f"{day}.md"
    f.write_text(markdown(rep))
    return f
