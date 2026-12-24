"""The weekly review of the live scanner: results by strategy and market, type A against B, the user's Takes against Skips, and rule changes worth re-testing.
Suggestions are text for the user. Nothing here changes a rule: that needs a new test on unseen data and the user's yes."""
from __future__ import annotations

from collections import Counter
from html import escape
from statistics import NormalDist

import numpy as np
import pandas as pd

from ..book.working import stats
from .names import NAMES, STRATEGY
from .setups import CATEGORIES

MIN_SUGGEST = 30
PROVEN_N = 100
TESTED = "In the 2024-2026 test these alert rules lost 0.11R an alert over 132 alerts."
CHOICE = {"take": "You took", "skip": "You skipped", "late": "Answered after it was over (not counted)", None: "No answer"}


def choice_of(a: dict, choices: dict):
    """take, skip, None, or late: a choice made once the result was known on the chart isn't a decision."""
    c = choices.get(a["code"])
    if not c:
        return None
    return "late" if a.get("exit_utc") and pd.Timestamp(c["chosen_utc"]) >= pd.Timestamp(a["exit_utc"]) else c["choice"]


def _groups(done: list, choices: dict) -> dict:
    keys = {"strategy": lambda a: f"{STRATEGY[a['strategy']]} ({a['tf']})", "market": lambda a: NAMES.get(a["market"], (a["market"],))[0],
            "type": lambda a: "A: past data" if a["rule"] == "A" else "B: confluence", "side": lambda a: "Buy" if a["side"] > 0 else "Sell",
            "choice": lambda a: CHOICE[choice_of(a, choices)]}
    out = {k: {} for k in keys}
    for a in done:
        for k, f in keys.items():
            out[k].setdefault(f(a), []).append(a)
    out["missing"] = {f"without {c}": g for c in CATEGORIES if (g := [a for a in done if c not in a["payload"]["categories"]])}
    return out


def build(rows: list, choices: dict, now: pd.Timestamp) -> dict:
    """rows: every saved alert. The week is Monday to now (on a Saturday: the week just ended)."""
    start = (now.tz_convert("Europe/Dublin").normalize() - pd.Timedelta(days=now.tz_convert("Europe/Dublin").weekday())).tz_convert("UTC")
    wk = [a for a in rows if pd.Timestamp(a["known_utc"]) >= start]
    done = [a for a in rows if a["r"] is not None]
    groups = _groups(done, choices)
    big = sum(len(g) >= MIN_SUGGEST for k in ("strategy", "market", "side", "missing") for g in groups[k].values())
    z = NormalDist().inv_cdf(1 - 0.025 / max(big, 1))
    st = lambda g: stats(np.array([a["r"] for a in g]), np.array([a["day"] for a in g]), z)
    table = {k: {name: st(g) for name, g in sorted(v.items())} for k, v in groups.items()}
    held = Counter(a["reason"].split(":")[0] for a in wk if not a["sent"])
    ideas = []
    for k in ("strategy", "market", "side", "missing"):
        for name, s in table[k].items():
            if s["n"] < MIN_SUGGEST:
                continue
            txt = f"{name}: {s['avg_r']:+.2f}R on average over {s['n']} live paper results"
            if s["ci95"][1] < 0 and s["avg_r"] + z * (s["avg_r"] - s["ci95"][0]) / 1.96 < 0:
                ideas.append(f"Re-test the rules without this group. {txt}.")
            elif s["strict_lo"] > 0:
                ideas.append(f"Re-test this group on its own. {txt}.")
    return {"week_start": start.isoformat(), "week": {"found": len(wk), "sent": sum(a["sent"] for a in wk), "entries": sum(a["state"] == "ENTRY" for a in wk),
            "cancelled": sum(a["state"] == "CANCELLED" for a in wk), "held": dict(held), "results": st([a for a in done if pd.Timestamp(a["exit_utc"]) >= start])},
            "total": st(done), "waiting": sum(a["state"] == "ENTRY" and a["outcome"] is None for a in rows), "groups": table, "ideas": ideas,
            "status": {name: "over 100 live results, positive" if s["n"] >= PROVEN_N and s["avg_r"] > 0 else "Experimental" for name, s in table["strategy"].items()}}


def line(s: dict) -> str:
    if not s["n"]:
        return "no results yet"
    few = "too few to judge" if s["n"] < MIN_SUGGEST else f"95% range {s['ci95'][0]:+.2f} to {s['ci95'][1]:+.2f}R"
    return f"{s['n']} result{'s' * (s['n'] != 1)}, {s['won_pct']:.0f}% won, {s['avg_r']:+.2f}R on average, {s['total_r']:+.1f}R in total ({few})"


def sections(d: dict, section) -> tuple:
    """(summary lines, sections) for the Saturday e-mail; section is notify.layout.section. Lines are plain text, items are HTML."""
    w = d["week"]
    held = ", ".join(f"{n} {k}" for k, n in w["held"].items())
    summ = [f"Live scanner (paper test) this week: {w['found']} setups found, {w['sent']} sent, {w['entries']} reached their entry, {w['cancelled']} cancelled. Results: {line(w['results'])}."]
    items = [f"<b>All results so far</b>: {escape(line(d['total']))}" + (f"; {d['waiting']} still open" if d["waiting"] else "") + f". {TESTED}"]
    if held:
        items.append(f"<b>Found but not sent this week</b>: {escape(held)}")
    for k, name in (("strategy", "Strategy"), ("market", "Market"), ("type", "Type"), ("choice", "Your choice")):
        items += [f"<b>{name}: {escape(g)}</b>{' (' + d['status'][g] + ')' if k == 'strategy' else ''}: {escape(line(s))}" for g, s in d["groups"][k].items()]
    ideas = [escape(x) for x in d["ideas"]] or [f"None yet. A suggestion needs at least {MIN_SUGGEST} results in a group and a clear difference."]
    return summ, [section("Live scanner: paper-test results", items, "Every alert that reached its entry is tracked, taken or not, after costs. If a minute touches both stop and target it counts as a loss."),
                  section("Live scanner: rule changes worth re-testing", ideas, "Suggestions only. Nothing changes until it has been re-tested on unseen data and you approve it.")]
