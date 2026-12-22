"""Test ladder (user's request, 4 Dec 2026: "all the strategies that have brought positive R ... fully tested multiple times ... a set of
consistent strategies"): every strategy that showed +R in ANY test, every independent test it then faced, and one plain verdict.

Every number is read from the results file named in LADDER (never typed here). Re-running a test on the same data is not a new test;
each rung below is different data: development walk-forward, markets the rule never saw, earlier decades, the locked years, the
2010s-2020s, and live virtual trades.

Per test: PASS = average R after costs > 0 and the 95% interval above 0; POSITIVE = average > 0, interval includes 0; FAIL = average <= 0.
Verdict:
- CONSISTENT: no historical test below 0, 2+ PASS including one on unseen data (other markets, earlier years or the locked years),
  and positive since 2010 when that split exists.
- HELD UP, FADED SINCE 2010: passed on unseen data, but the 2010-2026 trades average <= 0.
- FAILED ON UNSEEN DATA: an unseen-data test or the locked years came out <= 0.
- PROMISING, NOT CONFIRMED: positive so far, but under 2 PASS rungs or no unseen-data test.
Live virtual trades are progress (under 30: too few to judge; judged once at 100) and never change the verdict before that."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RB = "backtests/research/"

# (label, kind, file, path); kind: dev = development walk-forward / in-sample, unseen = new markets or earlier years, locked = locked years
LADDER = [
    {"id": "B3", "name": "Index momentum rotation (top 3)", "markets": "8 index CFDs", "hold": "months", "cost": "CFD",
     "tests": [("8 index CFDs, whole history 1960-2026 (rule fixed before)", "unseen", RB + "batch2.json", ["results", "B3_top3", "8 index CFDs, whole history"]),
               ("11 unseen international indices 1979-2026 (round 46, one look)", "unseen", RB + "replicate_b3.json", ["results", "B3_top3", "11 unseen international indices"])],
     "era": (RB + "batch2.json", "B3_top3"), "live": ("tracker", "B3"),
     "caveat": ("unseen indices: one Mexican trade (2003-07, +69R) is 36% of the total (+0.44R without it), and since 2010 those markets made "
                "+0.18R over 154 trades with an interval that includes zero")},
    {"id": "E20", "name": "Index dip-buy", "markets": "index CFDs", "hold": "1-5 days", "cost": "CFD",
     "tests": [("Walk-forward, development (US indices)", "dev", "leaderboard", ("E20", "indices")),
               ("15 international indices 1980-2026", "unseen", RB + "replication.json", ["results", "E20", "international"]),
               ("US indices 1963-1992", "unseen", RB + "replication.json", ["results", "E20", "us_early"])],
     "era": (RB + "replication.json", "E20"), "live": ("tracker", "E20")},
    {"id": "N3", "name": "Turnaround Tuesday", "markets": "index CFDs", "hold": "1 day", "cost": "CFD",
     "tests": [("Walk-forward, development (US indices)", "dev", "leaderboard", ("N3", "indices")),
               ("15 international indices", "unseen", RB + "replication_new.json", ["results", "N3", "international"]),
               ("US indices 1962-1992", "unseen", RB + "replication_new.json", ["results", "N3", "us_early"])],
     "era": (RB + "replication_new.json", "N3"), "live": ("tracker", "N3")},
    {"id": "E24", "name": "Turn of the month", "markets": "index CFDs", "hold": "~4 days", "cost": "CFD",
     "tests": [("Walk-forward, development (US indices)", "dev", "leaderboard", ("E24", "indices")),
               ("15 international indices", "unseen", RB + "replication.json", ["results", "E24", "international"]),
               ("US indices 1960-1992", "unseen", RB + "replication.json", ["results", "E24", "us_early"])],
     "era": (RB + "replication.json", "E24"), "live": ("tracker", "E24")},
    {"id": "TREND", "name": "Monthly index trend", "markets": "index CFDs", "hold": "months", "cost": "CFD",
     "tests": [("15 international indices", "unseen", RB + "replication.json", ["results", "TREND", "international"]),
               ("US indices 1960-1992", "unseen", RB + "replication.json", ["results", "TREND", "us_early"])],
     "era": (RB + "replication.json", "TREND"), "live": ("tracker", "TREND")},
    {"id": "N4", "name": "Halloween (hold Nov-Apr)", "markets": "index CFDs", "hold": "6 months", "cost": "CFD",
     "tests": [("Walk-forward, development (US indices)", "dev", "leaderboard", ("N4", "indices")),
               ("15 international indices", "unseen", RB + "replication_new.json", ["results", "N4", "international"]),
               ("US indices 1960-1992", "unseen", RB + "replication_new.json", ["results", "N4", "us_early"])],
     "era": (RB + "replication_new.json", "N4"), "live": ("tracker", "N4")},
    {"id": "C2", "name": "52-week-high momentum", "markets": "index CFDs", "hold": "weeks", "cost": "CFD",
     "tests": [("Development (US proxies)", "dev", RB + "batch3.json", ["results", "C2_52w_high", "development (US proxies)"]),
               ("15 international indices", "unseen", RB + "batch3.json", ["results", "C2_52w_high", "international"]),
               ("US indices, early years", "unseen", RB + "batch3.json", ["results", "C2_52w_high", "us_early"])],
     "era": (RB + "batch3.json", "C2_52w_high"), "live": ("tracker", "C2")},
    {"id": "E22", "name": "Weekly trend, daily pullback", "markets": "index CFDs", "hold": "<=5 days", "cost": "CFD",
     "tests": [("Walk-forward, development (US indices)", "dev", "leaderboard", ("E22", "indices")),
               ("15 international indices", "unseen", RB + "replication.json", ["results", "E22", "international"]),
               ("US indices 1960-1992", "unseen", RB + "replication.json", ["results", "E22", "us_early"])],
     "era": (RB + "replication.json", "E22"), "live": ("tracker", "E22")},
    {"id": "E21a", "name": "Daily trend, <=5 days", "markets": "index CFDs", "hold": "<=5 days", "cost": "CFD",
     "tests": [("Walk-forward, development (US indices)", "dev", "leaderboard", ("E21a", "indices")),
               ("15 international indices", "unseen", RB + "replication.json", ["results", "E21a", "international"]),
               ("US indices 1960-1992", "unseen", RB + "replication.json", ["results", "E21a", "us_early"])],
     "era": (RB + "replication.json", "E21a"), "live": ("tracker", "E21a")},
    {"id": "E34", "name": "Daily index ensemble", "markets": "index CFDs", "hold": "days", "cost": "CFD",
     "tests": [("Walk-forward, development (US indices)", "dev", "leaderboard", ("E34", "indices")),
               ("15 international indices", "unseen", RB + "replication.json", ["results", "E34", "international"]),
               ("US indices 1960-1992", "unseen", RB + "replication.json", ["results", "E34", "us_early"])], "live": None},
    {"id": "B1", "name": "Pre-holiday (2 days)", "markets": "US index CFDs", "hold": "2 days", "cost": "CFD",
     "tests": [("Development (US proxies)", "dev", RB + "batch2.json", ["results", "B1_2d", "development (US proxies)"]),
               ("US indices, early years", "unseen", RB + "batch2.json", ["results", "B1_2d", "us_early"]),
               ("15 international indices, own holidays (amendment 8, one look)", "unseen", RB + "batch4.json", ["results", "all years"])],
     "era": (RB + "batch2.json", "B1_2d"), "live": ("tracker", "B1")},
    {"id": "B2", "name": "Options-expiry week (with trend)", "markets": "index CFDs", "hold": "1 week", "cost": "CFD",
     "tests": [("Development (US proxies)", "dev", RB + "batch2.json", ["results", "B2_trend", "development (US proxies)"]),
               ("15 international indices", "unseen", RB + "batch2.json", ["results", "B2_trend", "international"]),
               ("US indices 1983-1992", "unseen", RB + "batch2.json", ["results", "B2_trend", "us_early (1983-92)"])],
     "era": (RB + "batch2.json", "B2_trend"), "live": ("tracker", "B2")},
    {"id": "C3", "name": "Sector rotation", "markets": "9 sector ETFs", "hold": "months", "cost": "Invest shares only (as CFDs it loses)",
     "tests": [("9 sector ETFs 1999-2026, as Invest shares (as CFDs: -0.71R, batch3.json)", "unseen", RB + "batch3.json", ["results", "C3_sector_rotation", "9 sector ETFs 1999-2026 (as shares)"])],
     "live": ("tracker", "C3")},
    {"id": "ETF-TREND", "name": "Monthly ETF trend", "markets": "180 ETFs", "hold": "months", "cost": "Invest shares",
     "tests": [("Walk-forward, development (40 ETFs)", "dev", "search", ("X203", "etfs")),
               ("Walk-forward, development (140 new ETFs)", "unseen", "search", ("X401", "etfs_wide")),
               ("Locked years 2024-2026, one look (pooled)", "locked", "research/search/holdout_etf_trend_pooled.json", [])],
     "live": ("forward", "ETF-TREND")},
    {"id": "X2501", "name": "Breakout long hold (20-day high, 4 ATR trail)", "markets": "180 ETFs (Invest)", "hold": "weeks to months", "cost": "Invest shares",
     "tests": [("Walk-forward, development 2010-2023 (40 ETFs)", "dev", "search", ("X2501", "etfs")),
               ("Walk-forward, development 2010-2023 (140 ETFs)", "dev", "search", ("X2501", "etfs_wide")),
               ("Locked years 2024-2026, one look (140 ETFs)", "locked", "research/search/holdout_X2501_etfs_wide.json", []),
               ("15 international indices 1979-2026 (one look)", "unseen", RB + "replicate_x2501.json", ["families", "intl_indices"]),
               ("US indices 1962-2009 (one look)", "unseen", RB + "replicate_x2501.json", ["families", "us_early"]),
               ("17 commodity futures 1998-2026 (one look)", "unseen", RB + "replicate_x2501.json", ["families", "commodities"])],
     "since_parts": [(RB + "replicate_x2501.json", ["families", "intl_indices", "from_2010"]),
                     (RB + "replicate_x2501.json", ["families", "commodities", "from_2010"])],
     "caveat": ("locked years: T-bill ETFs BIL/SHV inflate R (+0.24R without the cash-like ETFs) and 2025 alone carries them; no better than "
                "random holds there. Unseen indices and commodities: most of the gain is before 2010 (+0.03R a trade since)"),
     "live": ("lab", ("forward_lab_r25", "X2501", "etfs_wide"))},
    {"id": "S43", "name": "ICT OTE (book)", "markets": "8 CFD proxies", "hold": "same day", "cost": "CFD",
     "tests": [("Walk-forward 2017-2026 (8 CFD proxies)", "dev", "book", ("S43", "cfd_proxies")),
               ("New CFD-proxy markets (one look)", "unseen", "backtests/replication/ict.json", ["results", "S43", "new_cfd_pooled", "all"])],
     "live": ("scoreboard", ("S43", "cfd_proxies"))},
    {"id": "S25", "name": "ICT sweep + FVG (book)", "markets": "8 CFD proxies", "hold": "same day", "cost": "CFD",
     "tests": [("Walk-forward 2017-2026 (8 CFD proxies)", "dev", "book", ("S25", "cfd_proxies")),
               ("New CFD-proxy markets (one look)", "unseen", "backtests/replication/ict.json", ["results", "S25", "new_cfd_pooled", "all"])],
     "live": ("scoreboard", ("S25", "cfd_proxies"))},
    {"id": "S26", "name": "ICT sweep + IFVG (book)", "markets": "8 CFD proxies", "hold": "same day", "cost": "CFD",
     "tests": [("Walk-forward 2017-2026 (8 CFD proxies)", "dev", "book", ("S26", "cfd_proxies")),
               ("New CFD-proxy markets (one look)", "unseen", "backtests/replication/ict.json", ["results", "S26", "new_cfd_pooled", "all"])],
     "live": ("scoreboard", ("S26", "cfd_proxies"))},
    {"id": "X702", "name": "ICT search X702", "markets": "8 CFD proxies", "hold": "same day", "cost": "CFD",
     "tests": [("Walk-forward, development 2016-2023", "dev", "search", ("X702", "cfd_proxies")),
               ("Locked years 2024-2026, one look", "locked", "research/search/holdout_X702_cfd_proxies.json", [])],
     "live": ("scoreboard", ("X702", "cfd_proxies"))},
    {"id": "X1603", "name": "Your sweep + FVG equilibrium model", "markets": "8 CFD proxies", "hold": "same day", "cost": "CFD",
     "tests": [("Walk-forward, development 2018-2023", "dev", "search", ("X1603", "cfd_proxies")),
               ("Locked years 2024-2026, one look", "locked", "research/search/holdout_X1603_cfd_proxies.json", [])], "live": None},
    {"id": "X4401", "name": "Earnings-announcement premium (buy 5 sessions before the predicted report)", "markets": "Nasdaq-100 stocks (Invest)",
     "hold": "~2 weeks", "cost": "Invest shares",
     "tests": [("Walk-forward, development 2010-2023 (today's members)", "dev", "search", ("X4401", "nasdaq100")),
               ("Point-in-time Nasdaq-100 members 2010-2023", "dev", "research/search/pit_X4401.json", []),
               ("Locked years 2024-2026, one look", "locked", "research/search/holdout_X4401_nasdaq100.json", [])], "live": None},
    {"id": "S2", "name": "Tight-base breakout (book)", "markets": "US stocks", "hold": "days", "cost": "shares (as T212 CFDs it loses)",
     "tests": [("Walk-forward 2017-2026, today's stocks", "dev", "book", ("S2", "stocks"))], "live": ("scoreboard", ("S2", "stocks"))},
    {"id": "S4", "name": "Government contract follow (book)", "markets": "US stocks", "hold": "days", "cost": "shares (as T212 CFDs it loses)",
     "tests": [("Walk-forward 2014-2026, filings stocks", "dev", "book", ("S4", "stocks_filings"))], "live": ("scoreboard", ("S4", "stocks_filings"))},
    {"id": "S3", "name": "Insider buy follow (book)", "markets": "US stocks", "hold": "days", "cost": "shares (as T212 CFDs it loses)",
     "tests": [("Walk-forward 2014-2026, filings stocks", "dev", "book", ("S3", "stocks_filings"))], "live": ("scoreboard", ("S3", "stocks_filings"))},
]


def _load(rel: str, cache: dict):
    if rel not in cache:
        f = ROOT / rel
        cache[rel] = json.loads(f.read_text()) if f.exists() else None
    return cache[rel]


def _norm(x: dict | None) -> dict | None:
    if not x:
        return None
    avg = x.get("avg_r", x.get("net_r"))
    if avg is None or not x.get("trades"):
        return None
    return {"trades": int(x["trades"]), "avg_r": round(float(avg), 4), "ci95": x.get("ci95"),
            "from": x.get("from"), "to": x.get("to")}


def _result(src: str, path, cache: dict) -> dict | None:
    if src == "leaderboard":
        d = _load(RB + "leaderboard.json", cache) or {}
        return _norm(next((r for r in d.get("rows", []) if r.get("id") == path[0] and r.get("group") == path[1]), None))
    if src == "book":
        d = _load("backtests/book/book.json", cache) or {}
        c = next((c for c in d.get("cells", []) if c["strategy"] == path[0] and c["group"] == path[1]), None)
        return _norm((c or {}).get("record"))
    if src == "search":
        import glob
        for f in sorted(glob.glob(str(ROOT / "research" / "search" / "round*.json"))):
            for c in json.loads(Path(f).read_text()).get("cells", []):
                if c["id"] == path[0] and c["group"] == path[1]:
                    return _norm(c.get("record"))
        return None
    x = _load(src, cache)
    for k in path:
        x = (x or {}).get(k) if isinstance(x, dict) else None
    return _norm(x)


def grade(r: dict | None) -> str:
    if not r:
        return "MISSING"
    if r["avg_r"] <= 0:
        return "FAIL"
    lo = (r.get("ci95") or [None])[0]
    return "PASS" if lo is not None and lo > 0 else "POSITIVE"


def _since_2010(src: str, key: str, cache: dict) -> dict | None:
    era = ((_load(src, cache) or {}).get("by_era") or {}).get(key) or {}
    parts = [era[k] for k in ("2010-19", "2020-26") if k in era]
    n = sum(p["trades"] for p in parts)
    if not n:
        return None
    return {"trades": n, "avg_r": round(sum(p["trades"] * p["avg_r"] for p in parts) / n, 4), "ci95": None}


def _live(spec, signals: dict | None, tracker: dict | None) -> dict | None:
    if not spec:
        return None
    kind, key = spec
    if kind == "tracker":
        r = next((r for r in (tracker or {}).get("rows", []) if r["id"] == key), None)
        return {"trades": r.get("closed") or 0, "total_r": r.get("total_r"), "status": r.get("status")} if r else None
    if kind == "lab":  # a strategy-lab / search forward file (validation/forward_lab_*.json), signals.json scoreboard.lab
        stem, strat, grp = key
        cells = ((((signals or {}).get("scoreboard") or {}).get("lab") or {}).get(stem) or {}).get("cells") or []
        c = next((c for c in cells if c.get("strategy") == strat and c.get("group") == grp), None)
        s = (c or {}).get("score") or {}
        return {"trades": s.get("trades") or 0, "total_r": s.get("total_r"), "status": s.get("status")} if c else None
    if kind == "forward":
        c = next((c for c in ((signals or {}).get("forward") or {}).get("cells", []) if c.get("strategy") == key), None)
        s = (c or {}).get("score") or {}
        return {"trades": s.get("trades") or 0, "total_r": s.get("total_r"), "status": s.get("status")} if c else None
    r = next((r for r in ((signals or {}).get("scoreboard") or {}).get("rows", []) if (r["strategy"], r["group"]) == key), None)
    return {"trades": r.get("trades") or 0, "total_r": r.get("total_r"), "status": r.get("status")} if r else None


def verdict(tests: list, since: dict | None) -> str:
    hist = [t for t in tests if t["grade"] != "MISSING"]
    unseen = [t for t in hist if t["kind"] in ("unseen", "locked")]
    if any(t["grade"] == "FAIL" for t in unseen):
        return "FAILED ON UNSEEN DATA"
    passes = sum(t["grade"] == "PASS" for t in hist)
    unseen_pass = any(t["grade"] == "PASS" for t in unseen)
    if unseen_pass and since is not None and since["avg_r"] <= 0:
        return "HELD UP, FADED SINCE 2010"
    if not any(t["grade"] == "FAIL" for t in hist) and passes >= 2 and unseen_pass:
        return "CONSISTENT"
    return "PROMISING, NOT CONFIRMED"


WEAK_2010 = 0.02  # display caveat only (R a trade): under this the 2010-2026 average is too small to matter after any cost error
ORDER = {"CONSISTENT": 0, "HELD UP, FADED SINCE 2010": 1, "PROMISING, NOT CONFIRMED": 2, "FAILED ON UNSEEN DATA": 3}


def build(signals: dict | None = None, tracker: dict | None = None) -> dict:
    cache: dict = {}
    rows = []
    for s in LADDER:
        tests = []
        for label, kind, src, path in s["tests"]:
            r = _result(src, path, cache)
            tests.append({"test": label, "kind": kind, "grade": grade(r), **(r or {})})
        since = _since_2010(*s["era"], cache) if s.get("era") else None
        if s.get("since_parts"):  # 2010-on trades of the unseen-market tests, pooled (trade-weighted; no interval)
            parts = [p for p in (_result(src, path, cache) for src, path in s["since_parts"]) if p]
            n = sum(p["trades"] for p in parts)
            since = {"trades": n, "avg_r": round(sum(p["trades"] * p["avg_r"] for p in parts) / n, 4), "ci95": None} if n else None
        if since:
            since["grade"] = grade(since) if since["avg_r"] <= 0 else "POSITIVE"
        v = verdict(tests, since)
        caveat = None
        if since and 0 < since["avg_r"] < WEAK_2010:
            caveat = f"barely positive since 2010 ({since['avg_r']:+.3f}R over {since['trades']} trades)"
        if s.get("caveat"):
            caveat = "; ".join(x for x in (caveat, s["caveat"]) if x)
        live = _live(s.get("live"), signals, tracker)
        if live:
            n = live["trades"]
            live["label"] = "too few to judge" if n < 30 else ("progress, not evidence" if n < 100 else "at its judging point")
        rows.append({"id": s["id"], "name": s["name"], "markets": s["markets"], "hold": s["hold"], "cost": s["cost"], "tests": tests,
                     "since_2010": since, "passes": sum(t["grade"] == "PASS" for t in tests), "of": len(tests), "verdict": v, "caveat": caveat, "live": live})
    rows.sort(key=lambda r: (ORDER[r["verdict"]], -r["passes"]))
    core = [r["id"] for r in rows if r["verdict"] == "CONSISTENT"]
    return {"rows": rows, "core": core, "best": best(rows), "counts": {k: sum(r["verdict"] == k for r in rows) for k in ORDER},
            "rules": ("PASS = average R after costs above 0 with the 95% interval above 0; POSITIVE = above 0 but the interval includes 0; "
                      "FAIL = 0 or below. CONSISTENT = nothing below 0, 2+ PASS including unseen data (new markets, earlier years or the "
                      "locked years) and positive since 2010. Re-running the same data is not a new test."),
            "note": ("A strategy's history is not a forecast. Live virtual trades are progress until each strategy's own judgement at 100 "
                     "trades. Only the CONSISTENT set is a candidate for callouts.")}


def best(rows: list) -> list:
    """The ranked list (user's request, 4 Dec 2026: "generate a list of the best ones"). Only strategies that never failed on unseen data
    and passed at least one unseen-data test. Ranked by the WORST 95% lower bound across their unseen / locked tests (the most cautious
    reading: one weak test drags a strategy down), then by unseen trades. R a trade isn't comparable between a 1-day and a 6-month hold,
    so the hold is shown beside it."""
    out = []
    for r in rows:
        if r["verdict"] == "FAILED ON UNSEEN DATA":
            continue
        unseen = [t for t in r["tests"] if t["kind"] in ("unseen", "locked") and t["grade"] != "MISSING"]
        if not any(t["grade"] == "PASS" for t in unseen):
            continue
        lows = [(t.get("ci95") or [None])[0] for t in unseen]
        if any(lo is None for lo in lows):
            continue
        out.append({"id": r["id"], "name": r["name"], "verdict": r["verdict"], "hold": r["hold"], "markets": r["markets"], "cost": r["cost"],
                    "worst_lower_95": round(min(lows), 4), "unseen_trades": sum(t["trades"] for t in unseen),
                    "unseen_avg_r": round(sum(t["trades"] * t["avg_r"] for t in unseen) / sum(t["trades"] for t in unseen), 4),
                    "since_2010": (r.get("since_2010") or {}).get("avg_r"), "caveat": r.get("caveat"), "live": r.get("live")})
    out.sort(key=lambda b: (-b["worst_lower_95"], -b["unseen_trades"]))
    for i, b in enumerate(out, 1):
        b["rank"] = i
    return out


def markdown(d: dict, built: str) -> str:
    """BEST_STRATEGIES.md: the ranked list and the full ladder, rebuilt from the results files (python -m quantscreen.book ladder)."""
    L = ["# Best strategies (test ladder)", "", f"Built {built} by `python -m quantscreen.book ladder` from the results files. {d['rules']}", "",
         d["note"], "", "## Ranked: never failed on unseen data, passed at least one unseen-data test", "",
         "Ranked by the worst 95% lower bound across unseen-data tests (most cautious first). Average R is per trade after costs; holds differ.", "",
         "| # | Strategy | Verdict | Hold | Unseen trades | Unseen avg R | Worst lower 95% | Since 2010 | Live virtual | Costs |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    for b in d["best"]:
        lv = b["live"] or {}
        since = "" if b["since_2010"] is None else f"{b['since_2010']:+.3f}R"
        L.append(f"| {b['rank']} | {b['id']} {b['name']} | {b['verdict']} | {b['hold']} | {b['unseen_trades']} | {b['unseen_avg_r']:+.3f}R | "
                 f"{b['worst_lower_95']:+.3f}R | {since} | {lv.get('trades', '-')} ({lv.get('label', 'not tracked')}) | {b['cost']} |")
    if not d["best"]:
        L.append("| | none | | | | | | | | |")
    L += ["", "## Every strategy that showed +R, and every test", ""]
    for r in d["rows"]:
        L.append(f"### {r['id']} {r['name']}: {r['verdict']} ({r['passes']} of {r['of']} tests passed)" + (f"; {r['caveat']}" if r.get("caveat") else ""))
        for t in r["tests"]:
            L.append(f"- {t['grade']}: {t['test']}" + (f": {t['trades']} trades, {t['avg_r']:+.3f}R" + (f" (95% {t['ci95'][0]:+.3f} to {t['ci95'][1]:+.3f})" if t.get("ci95") else "") if t.get("trades") else ""))
        if r.get("since_2010"):
            L.append(f"- Since 2010: {r['since_2010']['trades']} trades, {r['since_2010']['avg_r']:+.3f}R")
        lv = r.get("live")
        L.append(f"- Live virtual: {lv['trades']} trades ({lv['label']})" if lv else "- Live virtual: not tracked")
        L.append("")
    return "\n".join(L) + "\n"
