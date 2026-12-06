"""Glue for the 15-minute setup job (setuplist.run): review new setups, attach each review to its setup, settle old reviews.

review_setups(out) reviews setups not reviewed before (alert candidates first), at most AGENTS_MAX_PER_RUN a run and within
AGENTS_RUN_SECONDS, so the 15-minute job is never held up. Every review is logged; the gate is applied in setuplist.alert only when
AGENTS_SHADOW is off. Any failure here is logged and ignored: the existing e-mails never depend on it."""
from __future__ import annotations

import time

from . import config, evidence, gate, graph, llm, store


def review_one(setup: dict, cfg: dict, snap: dict | None = None, save: bool = True) -> dict:
    ev = evidence.build(setup, snap)
    rv = graph.review(ev, cfg["max_calls"], cfg["timeout"])
    g = gate.decide(rv, ev.get("rr_after_costs"), cfg["min_score"], cfg["min_rr"])
    if save:
        store.save(setup, ev, rv, g, cfg)
    final = rv.get("final") or {}
    return {"status": rv["status"], "score": final.get("score"), "verdict": final.get("verdict"),
            "summary": final.get("one_line_summary"), "red_flags": final.get("red_flags"), "gate": g,
            "models": rv.get("models"), "calls": rv.get("calls"), "errors": rv.get("errors")}


def review_setups(out: dict, log=print) -> int:
    cfg = config()
    if not cfg["enabled"]:
        return 0
    llm.reset()
    t0, n = time.time(), 0
    try:
        done = store.reviewed_keys()
    except Exception as e:  # noqa: BLE001
        log(f"agents: review log unavailable ({type(e).__name__}); not reviewing")
        return 0
    try:  # earlier runs' reviews travel with their setups, so the gate holds on every 15-minute run
        old = store.gates([s["key"] for s in out.get("setups", []) if s.get("key") in done])
        for s in out.get("setups", []):
            if s.get("key") in old:
                s["agent"] = old[s["key"]]
    except Exception as e:  # noqa: BLE001
        log(f"agents: earlier reviews not loaded ({type(e).__name__})")
    todo = [s for s in out.get("setups", []) if s.get("key") and s["key"] not in done and s.get("entry") is not None]
    todo.sort(key=lambda s: (not s.get("alert"), s.get("verdict_rank", 9)))
    for s in todo[:cfg["max_per_run"]]:
        if time.time() - t0 > cfg["run_seconds"]:
            break
        try:
            s["agent"] = review_one(s, cfg)
            n += 1
        except Exception as e:  # noqa: BLE001
            log(f"agents: {s.get('market')} not reviewed: {type(e).__name__}: {str(e)[:80]}")
    if n:
        log(f"agents: reviewed {n} setups ({'shadow' if cfg['shadow'] else 'gating'}), {time.time() - t0:.0f}s")
    return n


def settle_reviews(log=print) -> int:
    if not config()["enabled"]:
        return 0
    try:
        k = store.settle(log=log)
        if k:
            log(f"agents: settled {k} reviews")
        return k
    except Exception as e:  # noqa: BLE001
        log(f"agents: settling failed: {type(e).__name__}")
        return 0
