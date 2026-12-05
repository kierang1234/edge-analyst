"""What is bringing +R (user's request, 4 Dec 2026: "tell me what is bringing +R"): ONE ranked list of every strategy that is being
virtually traded, from the files and journal that already hold their forward results. Nothing here picks, tunes or trades anything.

Sources (no trade is counted twice):
- the book scoreboard (validation/forward_all.json cells, signals.json "scoreboard" rows);
- X1701 and every strategy-lab forward file (validation/forward_lab_*.json; signals.json scoreboard "x1701" / "lab");
- the research tracker (backtests/research/live_tracker.json: the daily index / calendar strategies);
- the live scanner's virtual trades (journal source 'paper', setup_id live.*; fwd.* rows are copies of the scoreboard and are skipped).

Labels follow the house rules: under 30 closed trades "too few to judge"; 30-99 "progress, not evidence"; a strategy is only
"judged" at its own trigger (100 trades, plus its file's other rules). A positive total is never called proven here."""
from __future__ import annotations

MIN_JUDGE = 30
TRIGGER = 100


MIN_DAYS = 20  # forward_all amendment 2: trades on one day move together; judged only with 20+ signal days


def label(n: int, days: int | None = None) -> str:
    if days is not None and days < MIN_DAYS and n >= MIN_JUDGE:
        return f"only {days} signal day{'s' if days != 1 else ''}: too few to judge"
    if n < MIN_JUDGE:
        return "too few to judge"
    if n < TRIGGER:
        return "progress, not evidence"
    return "at its judging point"


def _row(source, strategy, group, name, trades, total_r, won=None, status=None, note=None, days=None) -> dict:
    n = int(trades or 0)
    tot = None if total_r is None else round(float(total_r), 2)
    return {"source": source, "strategy": strategy, "group": group, "name": name, "trades": n, "total_r": tot,
            "avg_r": round(tot / n, 3) if n and tot is not None else None,
            "won_pct": round(won / n * 100, 1) if n and won is not None else None, "status": status, "signal_days": days, "label": label(n, days), "note": note}


def _forward_cells(res: dict | None, source: str) -> list:
    out = []
    for c in (res or {}).get("cells", []) or []:
        s = c.get("score") or {}
        out.append(_row(source, c.get("strategy"), c.get("group"), c.get("name"), s.get("trades"), s.get("total_r"), s.get("won"),
                        s.get("status"), c.get("error"), c.get("signal_days")))
    return out


def build(signals: dict | None, tracker: dict | None = None, paper: dict | None = None, short: dict | None = None) -> dict:
    rows, built = [], {}
    sb = (signals or {}).get("scoreboard") or {}
    for r in sb.get("rows", []) or []:
        rows.append(_row("book scoreboard", r.get("strategy"), r.get("group"), r.get("name"), r.get("trades"), r.get("total_r"),
                         r.get("won"), r.get("status"), r.get("error"), r.get("signal_days")))
    built["scoreboard"] = sb.get("built")
    rows += _forward_cells(sb.get("x1701"), "search X1701")
    for fid, res in (sb.get("lab") or {}).items():
        rows += _forward_cells(res, f"strategy lab ({fid})")
    if tracker:
        built["research"] = tracker.get("built")
        for t in tracker.get("rows", []) or []:
            n = t.get("closed") or 0
            tot = t.get("total_r")
            if tot is None and t.get("avg_r") is not None:
                tot = t["avg_r"] * n
            won = round(t["win_pct"] / 100 * n) if t.get("win_pct") is not None and n else None
            rows.append(_row("research tracker", t.get("id"), t.get("hold"), t.get("name"), n, tot if n else None, won, t.get("status"), t.get("note")))
    for c in ((short or {}).get("cells") or []):
        rows.append(_row("short-term daily trial", c["id"], f"{c.get('markets')} index markets", c.get("name"), c.get("closed"), c.get("total_r"),
                         round(c["won_pct"] / 100 * c["closed"]) if c.get("won_pct") is not None and c.get("closed") else None, c.get("status"), None, c.get("signal_days")))
    if paper:
        built["live_scanner"] = "journal"
        for sid, s in (paper.get("by_strategy") or {}).items():
            if not str(sid).startswith("live."):
                continue  # fwd.* / res.* / cal.* rows are journal copies of the forward files above
            n = s.get("n") or 0
            won = round(s["win_rate"] / 100 * n) if s.get("win_rate") is not None and n else None
            rows.append(_row("live scanner", sid, "cfd_proxies", None, n, s.get("total_r") if n else None, won, None, None))
    traded = [r for r in rows if r["trades"]]
    traded.sort(key=lambda r: (r["total_r"] or 0), reverse=True)
    plus = [r for r in traded if (r["total_r"] or 0) > 0]
    tot_r = round(sum(r["total_r"] or 0 for r in traded), 2)
    return {"built": built, "strategies": len(rows), "with_trades": len(traded), "plus_r": plus, "minus_r": [r for r in traded if (r["total_r"] or 0) <= 0],
            "waiting": len(rows) - len(traded), "total_r_all": tot_r, "trades_all": sum(r["trades"] for r in traded),
            "note": ("Every strategy being virtually traded, ranked by total R after Trading 212 cost estimates. Under 30 trades is too few to "
                     "judge and under 100 is progress, not evidence: with this many strategies some will be ahead by luck. Nothing here is proven; "
                     "each is judged once at its own trigger.")}
