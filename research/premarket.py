"""Pre-market list (user's request, 1 Dec 2026: "even before the New York session find a setup I can take, mainly US100, gold").

python -m research.premarket -> backtests/research/premarket.json (nightly in book.yml, after the forward runs; read by /api/premarket,
the Scan page's "Before the open" card and the pre-market email). Nothing here is a new rule: it states, for the next session, what
would trigger the FROZEN rules already in the virtual trader (research/forward_research.json, forward_best.json, forward_calendar.json),
worked out from completed daily closes:

- E20 index dip-buy (frozen rsi2_10_2.5_pdh on QQQ / SPY / DIA / IWM): the close that would make RSI(2) < 10 while staying above the
  200-day average. Levels are on the ETF; the CFD level is scaled by today's index / ETF ratio (approximate).
- N3 Turnaround Tuesday (frozen down_1pct_mon_close on the cash indices): on Mondays, the close 1% below Friday's.
- B3 rotation holdings, the monthly index trend in/out, and the next turn-of-month dates.
Every item is PROMISING, not proven: virtual (paper) only, with its evidence. Markets with no tested edge (gold, oil) say so.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from research.harness import data as D
from research.harness.data import rsi

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "backtests" / "research"
OUT = RES / "premarket.json"

# CFD -> (cash index, ETF proxy used by the frozen E20 cell)
US = {"US100": ("^NDX", "QQQ"), "US500": ("^GSPC", "SPY"), "US30": ("^DJI", "DIA"), "US2000": ("^RUT", "IWM")}
CASH = {"US500": "^GSPC", "US100": "^NDX", "US30": "^DJI", "US2000": "^RUT", "DE40": "^GDAXI", "UK100": "^FTSE", "JP225": "^N225",
        "EU50": "^STOXX50E"}
EXIT_WORDS = {"E20": "sell at the next open after a close above the previous day's high; 5 days at most",
              "E22": "out at the next open after a close beyond the 5-day extreme; 5 days at most",
              "E21a": "out after 5 days", "E24": "out at the close of trading day 3", "E48": "out at the month's last close"}
ORDER = ["US100", "US500", "GOLD", "OIL", "DE40", "US30", "US2000", "UK100", "JP225", "EU50"]  # the user's favourites first
NO_EDGE = {
    "GOLD": "No tested strategy has an edge on gold. The dip-buy on commodity futures was break-even (93 trades, 0.00R a trade, "
            "research/results/weekly/leaderboard.csv); trend on commodity CFDs lost after financing (B4); the ICT models failed on new "
            "markets (REPLICATION.md). The Decision Card's live read is shown, but nothing measured backs a gold trade.",
    "OIL": "No tested strategy has an edge on oil: the same commodity results as gold (dip-buy break-even, trend lost after financing "
           "and roll gaps, ICT models failed on new markets).",
}


def evidence() -> dict:
    """id -> evidence line, from the tracker's table (research/tracker.py TRACKED)."""
    from research.tracker import TRACKED
    return {sid: {"name": name, "tier": tier, "hold": hold, "backtest_avg_r": bt, "backtest_trades": n, "evidence": ev}
            for sid, name, tier, hold, _src, _k, bt, n, ev in TRACKED}


def _rsi_last(c: np.ndarray, x: float) -> float:
    return float(rsi(np.r_[c, x], 2)[-1])


def dip_trigger(df: pd.DataFrame) -> dict | None:
    """E20 frozen rule on the next close: fires if RSI(2) < 10 AND the close is above the 200-day average (both including that close).
    -> {fires_below, must_stay_above, last_close, rsi2_now, atr} or None without enough data."""
    c = df["Close"].to_numpy(float)
    if len(c) < 260:
        return None
    floor = float(c[-199:].sum() / 199)  # X > sma200 including X  <=>  X > mean of the last 199 closes
    lo, hi = c[-1] * 0.6, c[-1] * 1.2
    if _rsi_last(c, lo) >= 10:
        return None
    if _rsi_last(c, hi) < 10:
        top = hi
    else:
        for _ in range(60):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if _rsi_last(c, mid) < 10 else (lo, mid)
        top = lo
    return {"fires_below": round(top, 2), "must_stay_above": round(floor, 2), "last_close": round(float(c[-1]), 2),
            "rsi2_now": round(float(df["rsi2"].iloc[-1]), 1), "atr": round(float(df["atr"].iloc[-1]), 2),
            "possible": bool(top > floor)}


def next_session(last: pd.Timestamp) -> pd.Timestamp:
    from research.forward import NYSE_HOLIDAYS
    d = pd.bdate_range(last + pd.Timedelta(days=1), periods=10)
    return d[~d.isin(NYSE_HOLIDAYS)][0]


def build(log=print) -> dict:
    ev = evidence()
    fwd = json.loads((RES / "forward.json").read_text()) if (RES / "forward.json").exists() else {}
    best = json.loads((RES / "best_forward.json").read_text()) if (RES / "best_forward.json").exists() else {}
    cal = json.loads((RES / "calendar_forward.json").read_text()) if (RES / "calendar_forward.json").exists() else {}
    rot = best.get("rotation") or {}
    held = set(rot.get("hold_cfd") or [])
    trend = {k: (v.get("trend") or {}).get("position") for k, v in (cal.get("markets") or {}).items()}
    open_pos = fwd.get("open") or []
    spx = D.daily("^GSPC")
    last = spx.index[-1] if len(spx) else pd.Timestamp.now().normalize()
    nxt = next_session(last)
    markets = []
    for cfd in ORDER:
        row = {"market": cfd, "setups": [], "positions": [], "watch": []}
        if cfd in NO_EDGE:
            row["no_edge"] = NO_EDGE[cfd]
        if cfd in US:  # E20 dip-buy, frozen on the ETF proxy
            cash, etf = US[cfd]
            de, dc = D.daily(etf), D.daily(cash)
            t = dip_trigger(de) if len(de) else None
            if t:
                ratio = float(dc["Close"].iloc[-1]) / float(de["Close"].iloc[-1]) if len(dc) else None
                cfd_lvl = lambda x: round(x * ratio, 1) if ratio else None  # noqa: E731
                e = ev["E20"]
                item = {"id": "E20", "name": e["name"], "tier": 1, "timeframe": "daily (signal on the close, in at the next open)",
                        "side": "long", "etf": etf, "data_to": str(de.index[-1].date()),
                        "trigger": (f"{etf} closes below {t['fires_below']:.2f} (US{cfd[2:]} about {cfd_lvl(t['fires_below']):,}) "
                                    f"and above its 200-day line {t['must_stay_above']:.2f} (about {cfd_lvl(t['must_stay_above']):,})")
                        if t["possible"] else (f"off: {etf} ({t['last_close']:.2f}) is below its 200-day line ({t['must_stay_above']:.2f}), "
                                               "so there is no uptrend to buy a dip in" if t["last_close"] <= t["must_stay_above"] else
                                               f"can't fire next session: a close low enough for RSI(2) under 10 ({t['fires_below']:.2f}) "
                                               f"would also break the 200-day line ({t['must_stay_above']:.2f})"),
                        "possible": t["possible"], "fires_below_etf": t["fires_below"], "above_etf": t["must_stay_above"],
                        "stop_cfd_points": round(2.5 * t["atr"] * ratio, 1) if ratio else None, "exit_rule": "pdh5",
                        "fires_below_cfd": cfd_lvl(t["fires_below"]), "above_cfd": cfd_lvl(t["must_stay_above"]),
                        "entry": "buy at the next session's open after that close", "stop": f"2.5 ATR(14) below the fill (ATR {t['atr']:.2f} on {etf})",
                        "targets": "no fixed target: sell at the next open after a close above the previous day's high; out after 5 days at most",
                        "invalidation": "the close is not below the trigger, or it falls below the 200-day line (no uptrend)",
                        "rsi2_now": t["rsi2_now"], "last_close": t["last_close"],
                        "evidence": f"walk-forward {e['backtest_avg_r']:+.3f}R a trade over {e['backtest_trades']} trades after costs; "
                                    "unseen international data +0.030R over 3,757 trades (won 64%); failed on US 1962-92. Not proven."}
                (row["setups"] if t["possible"] else row["watch"]).append(item)
        if cfd in CASH and nxt.dayofweek == 0:  # N3 on a Monday: the close 1% below Friday's
            dc = D.daily(CASH[cfd])
            if len(dc) and dc.index[-1].dayofweek == 4:
                fri = float(dc["Close"].iloc[-1])
                e = ev["N3"]
                row["setups"].append({
                    "trigger_cfd": round(fri * 0.99, 1), "stop_cfd_points": round(3 * float(dc["atr"].iloc[-1]), 1), "exit_rule": "tuesday_close",
                    "id": "N3", "name": e["name"], "tier": 1, "timeframe": "daily (Monday close to Tuesday close)", "side": "long",
                    "data_to": str(dc.index[-1].date()),
                    "trigger": f"{cfd} ({CASH[cfd]}) closes Monday at or below {fri * 0.99:,.1f} (1% under Friday's {fri:,.1f})",
                    "entry": "buy AT Monday's close (a manual order near the close)", "stop": f"3 ATR(14) below (ATR {float(dc['atr'].iloc[-1]):,.1f})",
                    "targets": "no fixed target: sell at Tuesday's close", "invalidation": "Monday closes less than 1% down",
                    "evidence": f"walk-forward {e['backtest_avg_r']:+.3f}R over {e['backtest_trades']} trades; unseen international data "
                                "+0.025R over 4,049 trades (won 58%, 93% of markets positive); failed on US 1962-92. Not proven."})
        if cfd in held:
            e = ev["B3"]
            row["positions"].append({"id": "B3", "name": e["name"], "tier": 1, "side": "long",
                                     "status": f"held after the {rot.get('month_end')} month-end (top 3 by 1-year return, above the 210-day line)",
                                     "exit": "out at the next open after a month-end it drops out of the top 3; 5 ATR stop",
                                     "evidence": "unseen data +0.36R a trade (CFD) over 286 trades, interval +0.14 to +0.62, positive every decade. Not proven."})
        if trend.get(cfd) in ("buy", "hold"):  # what the tested rule holds; not a market it was stopped out of
            e = ev["TREND"]
            row["positions"].append({"id": "TREND", "name": e["name"], "tier": 2, "side": "long",
                                     "status": "in: above its 210-day average and its level a year ago at the last month-end",
                                     "exit": "out after the first month-end that fails either test; 5 ATR stop",
                                     "evidence": "unseen international data +0.93R over 407 trades; most of it before 2010 (-0.20R 2010-19). Not proven."})
        for p in open_pos:  # research forward cells' open virtual trades (forward.json "open")
            if US.get(cfd, (None, None))[1] == p.get("symbol"):
                sid = p.get("strategy")
                row["positions"].append({"id": sid, "name": (ev.get(sid) or {}).get("name", sid), "side": p.get("side"),
                                         "status": f"open since {str(p.get('fill_time'))[:10]} at {p.get('fill')} on {p.get('symbol')} "
                                                   f"(stop {p.get('stop')}, now {p.get('mark_r'):+.2f}R)",
                                         "exit": EXIT_WORDS.get(sid, "per its frozen rule"), "evidence": (ev.get(sid) or {}).get("evidence", "")})
        markets.append(row)
    sched = [s for s in (fwd.get("scheduled") or []) if s.get("strategy") == "E24"][:1]
    out = {"built": str(pd.Timestamp.now(tz="UTC"))[:16], "data_to": str(last.date()), "for_session": str(nxt.date()), "markets": markets,
           "upcoming": sched, "rotation": rot,
           "label": "PROMISING, not proven: virtual (paper) trades in the forward test. Levels come from completed daily closes; "
                    "CFD levels are scaled from the ETF (approximate). Evidence, not advice.",
           "intraday_note": "No intraday or same-day strategy passed after Trading 212 costs (every ICT model, U1-U19, opening range, "
                            "VWAP, gap fades). The Decision Card below each market is the engine's live read: WAIT/AVOID unless proven."}
    OUT.write_text(json.dumps(out, indent=1, default=str))
    n = sum(len(m["setups"]) for m in markets)
    log(f"premarket: {n} possible triggers for {nxt.date()}, {sum(len(m['positions']) for m in markets)} positions")
    return out


if __name__ == "__main__":
    build()
