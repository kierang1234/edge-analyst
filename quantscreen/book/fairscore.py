"""The fair score (user's call, 30 Dec 2026): a strategy's live average over FINISHED signals only.

The scoreboard counts closed trades. Stops close within days while trades that run to a target or the time limit take weeks, so a
multi-week strategy's early average is mostly its losers. Here a trade counts only when its signal is old enough that every trade from
that day must have closed: the rule's longest hold plus a margin, in New York sessions. The cut-off depends on the date alone, never
on how a trade went.

Shown beside the score, for information: TESTING / DROPPED / KEPT, their rules and every past decision are unchanged. A dropped strategy
that looks good here is a candidate for its own new pre-registered test, not a trade call."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
MARGIN = 3        # sessions after the signal beyond the longest hold: the fill (up to 2 bars later) and a day the feed may lag
LONG_HOLD = 5     # from this many sessions the closed-trades score is noticeably skewed early on
MIN_TRADES, MIN_DAYS = 30, 20
# Holding limits written in the rule's code rather than its config file (bt/insider_setups.py, bt/forward_confluence.py)
CODED = {"S10": 3, "S11": 3, "S35": 7, "S36": 5, "S37": 3, "S38": 10, "S39": 6}


def max_hold(cell: dict) -> int | None:
    """The longest a trade of this cell can last, in sessions (counting the fill's), or None if the rule sets no limit."""
    files = cell["spec_file"] if isinstance(cell["spec_file"], list) else [cell["spec_file"]]
    out = []
    for f in files:
        s = json.loads((ROOT / f).read_text())
        if s["id"] in CODED:
            out.append(CODED[s["id"]])
        elif s.get("day_trade") or s["base"]["timeframe"] != "1d":
            out.append(1)  # same-day rules: out by the session's close
        else:
            n = (json.loads((ROOT / s["base"]["file"]).read_text()).get("exit") or {}).get("max_bars")
            if not n:
                return None
            out.append(int(n))
    return max(out)


def cutoff(now: pd.Timestamp, hold: int) -> pd.Timestamp:
    """The last signal day whose trades must all have closed: hold + MARGIN completed New York sessions ago."""
    from research.forward import trading_days
    today = pd.Timestamp(now).tz_convert("UTC").tz_localize(None).normalize()
    done = trading_days(today - pd.Timedelta(days=3 * (hold + MARGIN) + 20), today - pd.Timedelta(days=1))  # today's session may still be open
    return done[-(hold + MARGIN + 1)].tz_localize("UTC")


def fair(t: pd.DataFrame, hold: int | None, now: pd.Timestamp) -> dict | None:
    """t: closed forward trades (signal_time, net_r). None when the rule has no time limit (no day is ever surely finished)."""
    if hold is None:
        return None
    end = cutoff(now, hold)
    out = {"max_hold": hold, "through": str(end.date()), "trades": 0, "avg_r": None, "total_r": 0.0, "won": 0, "signal_days": 0, "enough": False}
    if t is None or not len(t):
        return out
    day = pd.to_datetime(t["signal_time"], utc=True).dt.floor("D")
    g = t[(day <= end).to_numpy()]
    if len(g):
        r = g["net_r"].astype(float)
        days = int(day[day <= end].nunique())
        out.update(trades=int(len(r)), avg_r=round(float(r.mean()), 3), total_r=round(float(r.sum()), 2), won=int((r > 0).sum()), signal_days=days,
                   enough=bool(len(r) >= MIN_TRADES and days >= MIN_DAYS))
    return out


def summary(rows: list, top: int = 15) -> dict:
    """The wide test's multi-week variants under both scores: how many were dropped, and the dropped ones that are positive here."""
    long = [r for r in rows if (r.get("fair") or {}).get("max_hold", 0) >= LONG_HOLD]
    drop = [r for r in long if r["status"] == "DROPPED"]
    scored = [r for r in drop if r["fair"]["trades"] >= MIN_TRADES]
    pos = sorted([r for r in scored if r["fair"]["avg_r"] > 0], key=lambda r: -r["fair"]["avg_r"])
    return {"long_hold_variants": len(long), "dropped": len(drop), "dropped_with_30_finished": len(scored), "dropped_but_positive": len(pos),
            "list": pos[:top], "note": "Information only: the drop rules and past decisions are unchanged. With this many variants some look good "
                                       "by luck, so one of these is at most a candidate for its own new test."}
