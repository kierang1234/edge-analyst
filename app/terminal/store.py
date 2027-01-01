"""Sessions, settings and the user's own agents and skills, in ~/.edge-analyst (readable by this user only, never in the repository)."""
from __future__ import annotations

import json
import os
import re
import time
import uuid
from pathlib import Path

from .. import desk

HOME = Path(os.environ.get("EDGE_HOME", str(Path.home() / ".edge-analyst")))
SID = re.compile(r"^[0-9a-f]{8}$")
TURNS_KEPT = 6  # earlier questions and answers the model sees again


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(text)
    os.replace(tmp, path)


def config() -> dict:
    try:
        return json.loads((HOME / "config.json").read_text())
    except (OSError, ValueError):
        return {}


def save_config(**kw) -> None:
    _write(HOME / "config.json", json.dumps({**config(), **kw}, indent=1))


class Session:
    """One conversation: its questions and answers, and every recorded result (so [n] sources and calc still work after a resume)."""

    def __init__(self, sid: str | None = None):
        self.id = sid or uuid.uuid4().hex[:8]
        self.created = self.updated = time.time()
        self.turns: list = []  # {q, raw, text, sources, model, mode, at, seconds, plan_ready}
        self.ev = desk.Evidence()

    @property
    def path(self) -> Path:
        return HOME / "sessions" / f"{self.id}.json"

    def context(self) -> dict:
        """What the desk continues from: past questions and answers as text (so the model can be changed mid-session) and the ids of what
        was already fetched."""
        msgs = []
        old = self.turns[-TURNS_KEPT:]
        for i, t in enumerate(old):
            q = t["q"]
            if i == len(old) - 1 and self.ev.records:
                q = "(Results already recorded in this session, read again with read_results: " + "; ".join(
                    f"{r['id']} {r['tool']} {r['label']}" for r in self.ev.records[-25:])[:1800] + ")\n\n" + q
            msgs += [{"role": "user", "content": q}, {"role": "assistant", "content": t["raw"] or "(No answer was written.)"}]
        return {"messages": msgs, "ev": self.ev}

    def save(self) -> None:
        self.updated = time.time()
        _write(self.path, json.dumps({"id": self.id, "created": self.created, "updated": self.updated, "turns": self.turns,
                                      "records": self.ev.records}, default=str))

    @classmethod
    def load(cls, sid: str) -> "Session":
        if not SID.match(sid or ""):
            raise FileNotFoundError(sid)
        d = json.loads((HOME / "sessions" / f"{sid}.json").read_text())
        s = cls(d["id"])
        s.created, s.updated, s.turns = d["created"], d["updated"], d["turns"]
        s.ev.records = d["records"]
        return s


def sessions() -> list:
    """Saved sessions, newest first: {id, updated, turns, title}."""
    out = []
    for f in (HOME / "sessions").glob("*.json"):
        try:
            d = json.loads(f.read_text())
            if d["turns"]:
                out.append({"id": d["id"], "updated": d["updated"], "turns": len(d["turns"]), "title": " ".join(d["turns"][0]["q"].split())[:70]})
        except (OSError, ValueError, KeyError):
            continue
    return sorted(out, key=lambda x: -x["updated"])


def delete(sid: str) -> bool:
    p = HOME / "sessions" / f"{sid}.json"
    if not SID.match(sid or "") or not p.exists():
        return False
    p.unlink()
    return True


def load_own() -> list:
    """Add the user's agents (~/.edge-analyst/agents/<name>.md) and skills (~/.edge-analyst/skills/<name>/SKILL.md or <name>.md) to the
    desk's; one with a built-in's name replaces it. Returns notes about files that could not be used."""
    notes = []
    for s in list(desk.AGENTS.values()) + list(desk.SKILLS.values()):
        s.setdefault("from", "built-in")
    for f in sorted((HOME / "agents").glob("*.md")):
        meta, body = desk.parse_spec(f.read_text())
        tools = meta.get("tools") or []
        tools = [tools] if isinstance(tools, str) else tools
        bad = [t for t in tools if t not in desk.DATA and t not in ("calc", "your_record", "web_search")]
        if not (meta.get("name") and meta.get("description") and body) or bad:
            notes.append(f"Agent {f.name} not used: " + (f"unknown tools {', '.join(bad)}" if bad else "it needs a name, a description and instructions"))
            continue
        desk.AGENTS[meta["name"]] = {"label": meta["name"], "steps": 8, **meta, "tools": tools, "body": body, "from": "yours"}
    for f in sorted((HOME / "skills").glob("*/SKILL.md")) + sorted((HOME / "skills").glob("*.md")):
        meta, body = desk.parse_spec(f.read_text())
        if not (meta.get("name") and meta.get("description") and body):
            notes.append(f"Skill {f.name} not used: it needs a name, a description and a method")
            continue
        desk.SKILLS[meta["name"]] = {**meta, "body": body, "from": "yours"}
    for t in desk.MAIN_TOOLS:
        props = t["input_schema"]["properties"]
        if t["name"] == "run_agent":
            props["agent"]["enum"] = list(desk.AGENTS)
        elif t["name"] == "use_skill":
            props["name"]["enum"] = list(desk.SKILLS)
    return notes
