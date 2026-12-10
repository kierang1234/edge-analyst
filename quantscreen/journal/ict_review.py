"""Your ICT trades, step by step (user's call, 10 Dec 2026: "Log my trades").

Trades logged with setup "ict" carry the model's checklist as confluences prefixed "ICT ". This groups your settled ICT trades by
each step ticked or not, by entry type, killzone and the liquidity swept, and splits them into "all core steps ticked" (the rules as
written, research/search X3201) and "a core step skipped". Descriptive only: under 30 trades a group is far too few to judge, and a
group that did well is a hypothesis for the search protocol, never a rule because your trades won."""
from __future__ import annotations

PREFIX = "ICT "
# value stored (after PREFIX) -> plain label. The core steps are the model's required parts (X3201_v1.json).
CORE = {
    "daily bias": "Daily bias agreed",
    "4H bias": "4H bias agreed",
    "discount/premium": "Long in discount / short in premium (4H)",
    "sweep": "Liquidity swept against the bias",
    "MSS displacement": "MSS: 5m body close with displacement",
    "FVG/IFVG": "FVG or IFVG in the move",
    "killzone": "Inside a killzone",
}
EXTRA = {
    "support agreed": "Volume / Stoch RSI / order flow agreed",
    "stop beyond sweep": "Stop beyond the sweep",
    "TP1 2R": "TP1 at 2R or internal liquidity",
}
CHOICES = {
    "entry": ["limit FVG edge", "limit CE", "market on break", "1m confirmation"],
    "zone": ["London", "NY open", "AM Silver Bullet", "PM Silver Bullet", "outside"],
    "swept": ["PDH/PDL", "Asia", "London", "equal highs/lows", "1H swing", "PWH/PWL"],
}
MIN_JUDGE = 30


def is_ict(p: dict) -> bool:
    return str(p.get("setup_id") or "").lower().startswith("ict")


def ticks(p: dict) -> set:
    return {c.strip()[len(PREFIX):] for c in str(p.get("confluences") or "").split(",") if c.strip().startswith(PREFIX)}


def _group(rows: list) -> dict:
    r = [float(p["realised_r"]) for p in rows]
    if not r:
        return {"trades": 0}
    return {"trades": len(r), "won": sum(x > 0 for x in r), "won_pct": round(100 * sum(x > 0 for x in r) / len(r), 1),
            "avg_r": round(sum(r) / len(r), 3), "total_r": round(sum(r), 2),
            "label": "far too few to judge" if len(r) < MIN_JUDGE else "enough to start judging (not proof)"}


def review(plans: list) -> dict:
    """plans: journal rows (dicts). Uses only your settled ICT trades."""
    from .explain import is_mine
    rows = [p for p in plans if is_mine(p) and is_ict(p) and p.get("status") == "settled" and p.get("realised_r") is not None]
    out = {"all": _group(rows), "by_step": [], "by_choice": {}, "rules_as_written": {}, "note": (
        "Your ICT trades only (setup 'ict'), after costs. Under 30 trades a group is far too few to judge; a good group is a hypothesis "
        "to test on data, never a rule because it won. Backtest of the rules as written (X3201, 2016-2023): 8 trades, too rare to judge.")}
    for key, label in {**CORE, **EXTRA}.items():
        yes = [p for p in rows if key in ticks(p)]
        no = [p for p in rows if key not in ticks(p)]
        out["by_step"].append({"step": label, "core": key in CORE, "ticked": _group(yes), "not_ticked": _group(no)})
    for kind, opts in CHOICES.items():
        out["by_choice"][kind] = [{"choice": o, **_group([p for p in rows if f"{kind}: {o}" in ticks(p)])} for o in opts]
    full = [p for p in rows if all(k in ticks(p) for k in CORE)]
    out["rules_as_written"] = {"all_core_steps": _group(full), "a_core_step_skipped": _group([p for p in rows if p not in full])}
    return out
