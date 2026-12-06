"""The gate, in code: a setup passes when the final score >= AGENTS_MIN_SCORE (7) AND its R:R after costs >= AGENTS_MIN_RR (2).

An unreviewed setup (no model answered) isn't judged: in gating mode it goes out marked 'unreviewed' (user's brief); in shadow mode
nothing is blocked either way. The agent gate only ever ADDS a condition on top of the setup list's own alert rules."""
from __future__ import annotations


def decide(review: dict, rr: float | None, min_score: float = 7.0, min_rr: float = 2.0) -> dict:
    final = (review or {}).get("final")
    if not final:
        return {"pass": None, "label": "unreviewed", "why": ["no model answered: sent unreviewed"]}
    why = []
    score = float(final.get("score", 0))
    if score < min_score:
        why.append(f"score {score:g} under {min_score:g}")
    if rr is None:
        why.append("no R:R")
    elif rr < min_rr:
        why.append(f"R:R {rr:g} under {min_rr:g}")
    ok = not why
    return {"pass": ok, "label": "passed" if ok else "held back", "why": why or [f"score {score:g}, R:R {rr:g}"]}


def filter_alerts(setups: list, cfg: dict) -> tuple:
    """(to send, held back) for setup dicts carrying s['agent'] = {'gate': decide(...)}; shadow mode sends everything."""
    if not cfg.get("enabled") or cfg.get("shadow"):
        return list(setups), []
    send, held = [], []
    for s in setups:
        g = (s.get("agent") or {}).get("gate") or {"pass": None}
        (held if g.get("pass") is False else send).append(s)
    return send, held
