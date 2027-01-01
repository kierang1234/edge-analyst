"""Trading report: what made money in the historical tests, what the virtual trades did, what the best-supported strategies hold now, and
how far each is from being ready for real money. Every number is read from a results file or the system's virtual trades (never the user's
own trades). `python -m quantscreen.book trading-report` writes TRADING_REPORT.md; the site reads /api/book/trading_report.

Advisory only: nothing here places, changes or cancels an order, and nothing here changes a gate or an alert.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RES = ROOT / "backtests" / "research"
OUT = ROOT / "TRADING_REPORT.md"
MIN_LIVE, JUDGE = 30, 100
PASSED = {"KEPT", "VALIDATED", "SIGNIFICANT"}  # the forward tests' own words for a passed judgement
READY_RULES = ("history held up on unseen data (test ladder: CONSISTENT)", f"{MIN_LIVE}+ closed virtual trades", "virtual average above 0R after costs",
               f"passed its own pre-registered judgement ({JUDGE} virtual trades, range above 0)")


def _j(name: str) -> dict:
    f = RES / name
    return json.loads(f.read_text()) if f.exists() else {}


def nyse_dates(day: pd.Timestamp) -> list:
    from ..lib.data.base import NYSE_BDAY
    return list(pd.date_range(day, day + pd.Timedelta(days=60), freq=NYSE_BDAY))


def next_pre_holiday(day: pd.Timestamp, sessions: list | None = None) -> dict | None:
    """B1: buy the open of the session before the last session ahead of a weekday market holiday; out at that last session's close."""
    s = sessions if sessions is not None else nyse_dates(day)
    for a, b, c in zip(s, s[1:], s[2:]):
        nxt = pd.bdate_range(b + pd.Timedelta(days=1), periods=1)[0]
        if nxt < c and a > day:
            return {"entry": str(a.date()), "exit": str(b.date())}
    return None


def live_counts(signals: dict) -> dict:
    """Closed virtual trades per best-supported strategy: {id: (closed, total_r, passed its own judgement)}."""
    out, ok = {}, lambda st, n, ci=None: st in PASSED and n >= JUDGE and (st != "VALIDATED" or bool(ci and ci[0] is not None and ci[0] > 0))
    # "VALIDATED" only means positive and in line with the backtest, so the range itself must be above 0 as READY_RULES says
    for f in ("best_forward.json", "calendar_forward.json", "more_forward.json"):
        for c in _j(f).get("cells", []):
            k = int(c.get("closed") or 0)
            out[c["id"]] = (k, round((c.get("avg_r") or 0) * k, 3), ok(c.get("status"), k, c.get("ci95")))
    cells = ((signals.get("scoreboard") or {}).get("lab") or {}).get("forward_lab_r25", {}).get("cells", [])
    n, t = sum(int(c["score"].get("trades") or 0) for c in cells), sum(float(c["score"].get("total_r") or 0) for c in cells)
    out["X2501"] = (n, round(t, 3), bool(cells) and all(ok(c["score"].get("status"), int(c["score"].get("trades") or 0)) for c in cells))
    for c in (signals.get("forward") or {}).get("cells", []):
        if c.get("strategy") == "ETF-TREND":
            s = c.get("score") or {}
            k = int(s.get("trades") or 0)
            out["ETF-TREND"] = (k, round(float(s.get("total_r") or 0), 3), ok(s.get("status"), k))
    return out


def readiness(row: dict, live: tuple | None) -> dict:
    n, total, judged = live or (0, 0.0, False)
    checks = [row["verdict"] == "CONSISTENT", n >= MIN_LIVE, n >= MIN_LIVE and total > 0, judged]
    return {"passed": sum(checks), "of": len(checks), "checks": [{"rule": r, "ok": ok} for r, ok in zip(READY_RULES, checks)], "ready": all(checks)}


def positions(signals: dict, day: pd.Timestamp, sessions: list | None = None) -> tuple:
    """(held now, next dated entries) for the CONSISTENT strategies."""
    held, nxt = [], []
    for x in _j("best_forward.json").get("open", []):
        held.append({"strategy": x["strategy"], "market": x["market"], "since": x["fill_time"], "entry": x["fill"], "stop": x["stop"], "now_r": x["mark_r"],
                     "exit": "re-ranked at each month-end", "kind": "virtual trade"})
    for x in (signals.get("breakout_hold") or {}).get("rows", []):
        if x["action"] == "HOLD":
            held.append({"strategy": "X2501", "market": x["market"], "since": x["entry_date"], "entry": round(x["fill"], 2), "stop": round(x["stop_next"], 2),
                         "now_r": x["open_r"], "exit": "trailing stop", "kind": "rule's current holding"})
    et = signals.get("etf_trend") or {}
    trend = {a: [x["market"] for x in et.get("rows", []) if x["action"] == a] for a in ("BUY", "HOLD")}
    for u in _j("premarket.json").get("upcoming", []):
        if u["entry"][-10:] >= str(day.date()):
            nxt.append({"strategy": u["strategy"], "market": u["symbol"], "entry": u["entry"], "exit": u["exit"], "stop": u["stop"]})
    h = next_pre_holiday(day, sessions)
    if h:
        nxt.append({"strategy": "B1", "market": "US500, US100, US30, US2000", "entry": f"the open of {h['entry']}", "exit": f"the close of {h['exit']}", "stop": "3 ATR(14) from the fill"})
    nxt.append({"strategy": "B3 and ETF-TREND", "market": "8 index CFDs / 180 ETFs", "entry": "re-ranked after the month's last close", "exit": "next month-end", "stop": "set at entry"})
    return held, nxt, {"month_end": et.get("month_end"), **trend}


def build(signals: dict, working: dict | None, day: pd.Timestamp | None = None, sessions: list | None = None) -> dict:
    from .ladder import build as ladder
    day = (day or pd.Timestamp.now(tz="America/New_York").tz_localize(None)).normalize()
    lad, live = ladder(signals, _j("live_tracker.json")), live_counts(signals)
    best = []
    for r in lad["best"]:
        n = live.get(r["id"])
        best.append({**{k: r.get(k) for k in ("id", "name", "verdict", "hold", "cost", "unseen_trades", "unseen_avg_r", "worst_lower_95", "since_2010", "caveat")},
                     "live": None if n is None else {"closed": n[0], "total_r": n[1]}, "ready": readiness(r, n)})
    held, nxt, trend = positions(signals, day, sessions)
    w = working if working and not working.get("unavailable") else None
    virt = None
    if w:
        s = w["groups"].get("strategy", [])
        virt = {"built": w.get("built"), "total": w["total"], "working": w.get("working") or [], "families": w["groups"].get("family", []),
                "positive_30": [x for x in s if x["n"] >= 30 and (x.get("avg_r") or 0) > 0], "losing": [x for x in s if x.get("label") == "NOT WORKING"],
                "positive_thin": sorted([x for x in s if 5 <= x["n"] < 30 and (x.get("avg_r") or 0) > 0], key=lambda x: -x["n"])}
    cfd = json.loads((ROOT / "backtests" / "edge" / "cfd_run.json").read_text()) if (ROOT / "backtests" / "edge" / "cfd_run.json").exists() else {}
    dr = _j("direction.json").get("cells", {})
    return {"built": str(pd.Timestamp.now(tz="UTC"))[:16] + " UTC", "day": str(day.date()), "best": best, "ready": [b["id"] for b in best if b["ready"]["ready"]],
            "virtual": virt, "held": held, "trend": trend, "next": nxt, "ready_rules": list(READY_RULES), 
            "intraday": {k: cfd["overall"][k] for k in ("n", "win_rate", "expectancy_r")} if cfd.get("overall") else None,
            "bias_accuracy": {k: v for k, v in (cfd.get("directional") or {}).items() if isinstance(v, dict) and "accuracy" in v},
            "direction": [{"group": c["group"], "horizon": c["horizon"], "verdict": c["direction"]["verdict"], "range": c["range"]["verdict"],
                           "hit": c["direction"]["development"]["hit_pct"], "always_up": c["direction"]["development"]["always_up_pct"]} for c in dr.values()],
            "note": "Nothing is proven yet, so the system's answer is still \"no trade\" with real money. CONSISTENT means a rule held up on data it wasn't built on; it is not proof."}


def _r(v, d=3):
    return "–" if v is None else f"{v:+.{d}f}R"


def markdown(d: dict) -> str:
    L = ["# Trading report", "", f"Built {d['built']} by `python -m quantscreen.book trading-report`. R = result against the planned risk, after costs.", "", f"**{d['note']}**", "",
         "## 1. What made money on historical data", "",
         "Rules that never failed on data they weren't built on, most cautious first. Average R isn't comparable across different holds.", "",
         "| Strategy | Verdict | Hold | Unseen trades | Average | Worst lower 95% | Since 2010 | Virtual trades closed |", "|---|---|---|---|---|---|---|---|"]
    for b in d["best"]:
        L.append(f"| {b['id']} {b['name']} | {b['verdict']} | {b['hold']} | {b['unseen_trades']} | {_r(b['unseen_avg_r'])} | {_r(b['worst_lower_95'])} | {_r(b['since_2010'])} | {b['live']['closed'] if b['live'] else 'not tracked'} |")
    L += [""] + [f"- **{b['id']}**: {b['caveat']}" for b in d["best"] if b["caveat"]]
    if d["intraday"]:
        i = d["intraday"]
        L += ["", f"**Intraday setups on the CFD markets lose:** {i['n']} replayed trades, 2016-2026, won {100 * i['win_rate']:.1f}%, {_r(i['expectancy_r'])} a trade."]
    L += ["", "## 2. What the virtual trades did", ""]
    v = d["virtual"]
    if v:
        t = v["total"]
        L += [f"{t['n']} settled trades (to {v['built']} UK): won {t['won_pct']}%, {_r(t['avg_r'])} a trade, {t['total_r']:+.1f}R in all, 95% range {_r(t['ci95'][0])} to {_r(t['ci95'][1])}: **{t['label']}**. "
              + ("Flagged WORKING: " + ", ".join(x["group"] for x in v["working"]) if v["working"] else "No strategy is flagged WORKING."), "",
              "| Group | Trades | Won | Average | 95% range | Verdict |", "|---|---|---|---|---|---|"]
        for x in v["families"] + v["positive_30"] + v["losing"]:
            ci = x.get("ci95")
            L.append(f"| {x['group']} | {x['n']} | {x['won_pct']}% | {_r(x['avg_r'])} | {_r(ci[0]) + ' to ' + _r(ci[1]) if ci else '–'} | {x['label']} |")
        L += ["", "Positive but under 30 trades (far too few to judge): " + (", ".join(f"{x['group']} {_r(x['avg_r'])} ({x['n']})" for x in v["positive_thin"]) or "none") + "."]
    else:
        L.append("The virtual-trade summary was unavailable when this was built.")
    L += ["", "## 3. Trades from the best-supported strategies", "", "| Strategy | Market | Since | Entry | Stop | Now | Way out | Kind |", "|---|---|---|---|---|---|---|---|"]
    L += [f"| {x['strategy']} | {x['market']} | {x['since']} | {x['entry']} | {x['stop']} | {_r(x['now_r'], 2)} | {x['exit']} | {x['kind']} |" for x in d["held"]]
    t = d["trend"]
    L += ["", f"**ETF-TREND** after the {t['month_end']} month-end: new buys {', '.join(t['BUY']) or 'none'}; holds {', '.join(t['HOLD']) or 'none'}.", "",
          "**Next dated entries**", "", "| Strategy | Market | In | Out | Stop |", "|---|---|---|---|---|"]
    L += [f"| {x['strategy']} | {x['market']} | {x['entry']} | {x['exit']} | {x['stop']} |" for x in d["next"]]
    L += ["", "N4 Halloween isn't virtually held: this season began on 2 November, before its virtual test started.", "", "## 4. Can direction be predicted?", "",
          "Registered test `research/direction/prereg.json`, daily bars, forecasts 2005-2023 (development). The question: does a model beat simply quoting how often the market rose before?", "",
          "| Group | Horizon | Right side | Always \"up\" | Direction | 80% price range |", "|---|---|---|---|---|---|"]
    L += [f"| {c['group']} | {c['horizon']} | {c['hit']}% | {c['always_up']}% | {c['verdict']} | {c['range']} |" for c in d["direction"]]
    if d["bias_accuracy"]:
        L += ["", "The scanner's intraday direction reading, replayed 2016-2026 on 8 ETF proxies: " + ", ".join(f"{k} ahead right {100 * v['accuracy']:.1f}% of {v['n']:,} readings" for k, v in d["bias_accuracy"].items()) + ". A coin flip is 50%."]
    L += ["", "## 5. Ready for real money?", "", "Each strategy has to pass all four checks:", ""] + [f"{i}. {r}" for i, r in enumerate(d["ready_rules"], 1)]
    L += ["", "| Strategy | " + " | ".join(str(i) for i in range(1, 5)) + " | Ready |", "|---|---|---|---|---|---|"]
    L += [f"| {b['id']} | " + " | ".join("yes" if c["ok"] else "no" for c in b["ready"]["checks"]) + f" | **{'YES' if b['ready']['ready'] else 'NO'}** |" for b in d["best"]]
    L += ["", "The system never places orders. Any real trade is your own decision, placed by you in Trading 212.", ""]
    return "\n".join(L)


def write(log=print) -> str:
    from .live import cached_signals
    from .working import load
    OUT.write_text(markdown(build(cached_signals(), load())))
    log(f"wrote {OUT.name}")
    return str(OUT)
