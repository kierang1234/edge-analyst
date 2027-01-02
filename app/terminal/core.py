"""One question from start to finish, shared by the interactive terminal and `edge -p`: which model answers, the desk's events, the
figure check, and what is saved."""
from __future__ import annotations

import os
import re
import threading
import time

from .. import desk
from . import local, store

CLAUDE = {  # name shown -> (lead model, agents' model): TradingAgents runs its agents on a quicker tier too
    "Claude Opus 5.5": ("claude-opus-5-5", "claude-sonnet-5-5"),
    "Claude Sonnet 5.5": ("claude-sonnet-5-5", "claude-sonnet-5-5"),
}
RUN_PLAN = "Carry out the plan."


def has_key() -> bool:
    from ..ai import ai_available
    return ai_available()


def load_keys() -> None:
    """.env / .env.local, and the key saved with /login (kept in ~/.edge-analyst, never shown)."""
    from quantscreen.agents import load_env
    load_env()
    if not has_key() and store.config().get("anthropic_key"):
        os.environ["ANTHROPIC_API_KEY"] = store.config()["anthropic_key"]


def choices() -> list:
    """(name, note) of every model that can answer now: local ones first (free), then Claude when a key is set."""
    return [(m, "free, on this Mac") for m in local.models()] + ([(c, "your Anthropic key pays") for c in CLAUDE] if has_key() else [])


def pick_model(wanted: str | None = None) -> str | None:
    names = [n for n, _ in choices()]
    if wanted:
        return next((n for n in names if n.lower() == wanted.lower()), None) or next((n for n in names if wanted.lower() in n.lower()), None)
    saved = store.config().get("model")
    if saved in names:
        return saved
    return next((n for n in names if n.startswith("edge-weekly")), names[0] if names else None)


NUM = re.compile(r"(?<![\w.])[-+−]?\d[\d,]*(?:\.\d+)?")


def _known(obj, out: set) -> set:
    """Every number in a result, at full precision (keys and text included)."""
    if isinstance(obj, bool) or obj is None:
        return out
    if isinstance(obj, (int, float)):
        out.add(abs(float(obj)))
    elif isinstance(obj, str):
        for m in NUM.findall(obj):
            try:
                out.add(abs(float(m.replace(",", "").replace("−", "-"))))
            except ValueError:
                pass
    elif isinstance(obj, dict):
        for k, v in obj.items():
            _known(k, out)
            _known(v, out)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            _known(v, out)
    return out


def figure_check(text: str, ev: desk.Evidence, question: str) -> list:
    """Numbers in an answer that no recorded result shows, allowing for rounding (a small model can misread one or make one up). The
    agents' own reports don't count as sources: a figure an agent invented must not vouch for itself."""
    from quantscreen.agents.weekly import _WORD_DATE
    known = _known(question, {0.0, 100.0})
    for r in ev.records:
        _known(r["label"], known)
        if r["tool"] != "run_agent":
            _known(r["payload"], known)
    known |= {k * 100 for k in known if 0 < k < 1}  # a win rate kept as 0.42 and written as 42%
    body = re.sub(r"\[[\d,\s]+\]", " ", text)  # source numbers
    body = _WORD_DATE.sub(" ", re.sub(r"\d{4}-\d{2}-\d{2}|\b\d{1,2}:\d{2}\b", " ", body))
    body = re.sub(r"(?m)^\s*\d+[.)]\s", " ", body)
    bad = []
    for m in NUM.findall(body):
        digits = m.replace(",", "").replace("−", "-")
        v = abs(float(digits))
        if "." not in digits and v <= 12:
            continue  # "3 agents", "5 sessions"
        places = len(digits.split(".")[1]) if "." in digits else 0
        if not any(abs(v - k) <= 0.5 * 10 ** -places + 1e-9 for k in known) and m not in bad:
            bad.append(m)
    return bad


def event_risk(markets: list, days: int = 7) -> str:
    """The scheduled events ahead for the markets an answer is about, written by code: the local model left the US jobs report out of a
    gold trade check (1 Jan 2027), and the house rules want event risk with every trade idea. A gap is said, never filled."""
    import datetime as dt
    from zoneinfo import ZoneInfo
    dublin, seen, notes = ZoneInfo("Europe/Dublin"), {}, []
    for m in markets:
        try:
            d = desk.t_events(m, days)[0]
            for e in d.get("events") or []:
                at = dt.datetime.fromisoformat(str(e["when_utc"]).replace("Z", "+00:00")).astimezone(dublin)
                seen[(at, e["event"], e.get("symbol") or "")] = f"{at:%a} {at.day} {at:%b %H:%M} {e['event']}" + (f" ({e['symbol']})" if e.get("symbol") else "")
        except Exception:
            notes.append(f"the calendar for {m} could not be read, so check it yourself")
            continue
        if d.get("stale") and not any("old" in n for n in notes):
            notes.append(f"the calendar is {d.get('age_days')} days old, so check it yourself")
    body = "; ".join(seen[k] for k in sorted(seen)) or ("" if notes else "nothing listed")
    return (f"Event risk, next {days} days ({', '.join(markets)}; Dublin time): " + ". ".join(x for x in [body] + [n[0].upper() + n[1:] for n in notes] if x)
            + ". Covers US data, the Fed and listed earnings only.")


class Run:
    def __init__(self, session: store.Session, question: str, model: str, mode: str):
        self.session, self.question, self.model, self.mode = session, question, model, mode
        self.cancel = threading.Event()
        self.started = time.time()
        self.phase = "Thinking…"
        self.backend = None if model in CLAUDE else local.Local(model)
        self.answer = ""

    def _markets(self, before: int) -> list:
        """What the answer is about: the markets named, the cards read for it, else (a follow-up) the last answer's markets."""
        found = list(desk.markets_in(self.question).values())
        found += [str(r["label"]) for r in self.session.ev.records[before:] if r["tool"] in ("decision_card", "stock_analysis")]
        if not found and self.session.turns:
            found = self.session.turns[-1].get("markets") or []
        return list(dict.fromkeys(found))[:4]

    def events(self):
        """The desk's events, then {"type": "end", ...}; an answered question is saved before "end"."""
        raw, sources, cost = "", [], {}
        sess = self.session.context()
        before = len(self.session.ev.records)
        for ev in desk.ask(None, self.question, None, can_record=os.environ.get("EDGE_NO_RECORD") != "1", backend=self.backend, mode=self.mode,
                           models=CLAUDE.get(self.model), cancel=self.cancel, session=sess):
            if self.cancel.is_set():
                yield {"type": "stopped"}
                return
            if ev["type"] == "raw":
                raw = ev["text"]
                continue
            if ev["type"] == "text":
                self.answer = ev["text"]
            elif ev["type"] == "sources":
                sources = ev["sources"]
            elif ev["type"] == "cost":
                cost = ev
                continue
            yield ev
            if ev["type"] in ("error", "stopped"):
                return
        unsourced = figure_check(self.answer, self.session.ev, self.question) if self.mode == "auto" and self.answer else []
        if unsourced:
            yield {"type": "check", "numbers": unsourced}
        uncited = self.mode == "auto" and not sources
        if uncited:
            yield {"type": "uncited"}
        markets = self._markets(before) if self.mode == "auto" and self.answer else []
        risk = event_risk(markets) if markets else ""
        if risk:
            yield {"type": "events", "text": risk}
        secs = time.time() - self.started
        self.session.turns.append({"q": self.question, "raw": raw, "text": self.answer, "sources": sources, "unsourced": unsourced, "uncited": uncited, "markets": markets, "events": risk,
                                   "model": self.model, "mode": self.mode, "at": time.time(), "seconds": round(secs, 1),
                                   "plan_ready": self.mode == "plan" and bool(raw)})
        self.session.save()
        yield {"type": "end", "session": self.session.id, "seconds": secs, "usd": cost.get("usd"), "agents": cost.get("agents", 0), "data_calls": cost.get("data_calls", 0),
               "tokens": self.backend.tokens if self.backend else None}


UNCITED = "This answer cites no data: treat it as the model talking, not research."


def sources_md(sources: list) -> str:
    return "Sources:\n" + "\n".join(f"[{s['n']}] {s['text']}" for s in sources) if sources else ""
