"""Phase 7: how you trade the system's calls, and the weekly review.

Execution: for your trades linked to a Decision Card, your realised R next to what the card itself made when settled by
the tracker (same rules as the backtest). The gap is execution: early entries, moved stops, exits. Mistake tags you add
(early entry, moved stop, no stop, overtrading, revenge trade, ignored WAIT) are totalled with their R.
Weekly: best and worst setups, rule breaks, and the one thing that cost you most.
"""
from __future__ import annotations

import json
import time

import pandas as pd

MISTAKES = ["early entry", "moved stop", "no stop", "overtrading", "revenge trade", "ignored WAIT", "late exit", "early exit"]


def _cards(j, ids: list) -> dict:
    if not ids:
        return {}
    out = {}
    try:
        with j.conn() as c:
            for i in ids:
                r = c.execute("SELECT id, action, setup_id, status, result FROM decision_cards WHERE id=?", (i,)).fetchone()
                if r:
                    out[i] = {"action": r["action"], "setup_id": r["setup_id"], "status": r["status"],
                              "net_r": (json.loads(r["result"]) or {}).get("net_r") if r["result"] else None}
    except Exception:
        pass
    return out


def review(j, days: int = 7) -> dict:
    plans = pd.DataFrame(j.plans(limit=100000))
    if plans.empty:
        return {"execution": {"n": 0}, "mistakes": [], "weekly": {}, "note": "No trades in the journal yet."}
    for col in ("card_id", "mistakes", "idea", "taken", "realised_r", "setup_id"):
        if col not in plans:
            plans[col] = None
    mine = plans[(plans["taken"] == 1) | (plans["source"].isin(["manual", "import"]))].copy()
    settled = mine[mine["realised_r"].notna()]
    linked = settled[settled["card_id"].notna()]
    cards = _cards(j, linked["card_id"].dropna().unique().tolist())
    rows = []
    for _, t in linked.iterrows():
        c = cards.get(t["card_id"]) or {}
        rows.append({"market": t["market"], "setup": c.get("setup_id") or t["setup_id"], "card_action": c.get("action"),
                     "your_r": round(float(t["realised_r"]), 3), "card_r": c.get("net_r"),
                     "gap_r": round(float(t["realised_r"]) - c["net_r"], 3) if c.get("net_r") is not None else None})
    gaps = [r["gap_r"] for r in rows if r["gap_r"] is not None]
    ignored = [r for r in rows if r["card_action"] in ("WAIT", "AVOID")]
    tags = []
    for m in MISTAKES:
        hit = settled[settled["mistakes"].fillna("").str.contains(m, regex=False)]
        if len(hit):
            tags.append({"mistake": m, "n": int(len(hit)), "total_r": round(float(hit["realised_r"].sum()), 2),
                         "avg_r": round(float(hit["realised_r"].mean()), 3)})
    if ignored:
        tags.append({"mistake": "traded a WAIT / AVOID card", "n": len(ignored), "total_r": round(sum(r["your_r"] for r in ignored), 2),
                     "avg_r": round(sum(r["your_r"] for r in ignored) / len(ignored), 3)})
    tags.sort(key=lambda x: x["total_r"])
    own = settled[settled["card_id"].isna()]
    execution = {"linked_trades": len(rows), "your_avg_r": round(float(linked["realised_r"].mean()), 3) if len(linked) else None,
                 "cards_avg_r": round(sum(r["card_r"] for r in rows if r["card_r"] is not None) / max(1, sum(r["card_r"] is not None for r in rows)), 3) if rows else None,
                 "avg_gap_r": round(sum(gaps) / len(gaps), 3) if gaps else None, "own_ideas": int(len(own)),
                 "own_avg_r": round(float(own["realised_r"].mean()), 3) if len(own) else None, "trades": rows[-30:]}
    since = time.time() - days * 86400
    wk = settled[settled["created_utc"] >= since]
    by = [{"setup": k, "n": int(len(g)), "total_r": round(float(g["realised_r"].sum()), 2), "avg_r": round(float(g["realised_r"].mean()), 3)}
          for k, g in wk.groupby("setup_id")] if len(wk) else []
    by.sort(key=lambda x: -x["total_r"])
    week_tags = []
    for m in MISTAKES:
        hit = wk[wk["mistakes"].fillna("").str.contains(m, regex=False)]
        if len(hit):
            week_tags.append({"mistake": m, "n": int(len(hit)), "total_r": round(float(hit["realised_r"].sum()), 2)})
    week_tags.sort(key=lambda x: x["total_r"])
    fix = (f"Stop '{week_tags[0]['mistake']}': it cost {week_tags[0]['total_r']:+.2f}R over {week_tags[0]['n']} trades this week." if week_tags and week_tags[0]["total_r"] < 0
           else f"Drop or rethink '{by[-1]['setup']}': {by[-1]['total_r']:+.2f}R over {by[-1]['n']} trades this week." if by and by[-1]["total_r"] < 0
           else "Nothing lost money this week by tag or setup: keep following the rules." if len(wk) else "No settled trades this week.")
    weekly = {"days": days, "trades": int(len(wk)), "total_r": round(float(wk["realised_r"].sum()), 2) if len(wk) else 0,
              "best": by[:2], "worst": [x for x in by[::-1][:2] if x["total_r"] < 0], "rule_breaks": week_tags, "one_thing_to_fix": fix}
    return {"execution": execution, "mistakes": tags, "weekly": weekly, "mistake_tags": MISTAKES,
            "note": "Under 30 trades is too few to judge a setup or a habit; these totals are a record, not evidence yet."}
