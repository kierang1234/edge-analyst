"""The Desk button's free option (1 Jan 2027, user's request): the website leaves the question in the online journal (table desk_jobs),
the worker on the user's Mac (`python -m app.deskfree`, launchd com.edgeanalyst.desk) answers it with the terminal's engine on the free
local model, and the page reads the progress and the answer back. Owner only (the alert code): strangers must not run things on the Mac.
Research and paper trading only, as everywhere. This module is imported by the website: keep it free of the terminal's libraries."""
from __future__ import annotations

import json
import os
import queue
import re
import signal
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TABLES = ("CREATE TABLE IF NOT EXISTS desk_jobs (id TEXT PRIMARY KEY, question TEXT, session TEXT, status TEXT, body TEXT, created_utc BIGINT, updated_utc BIGINT)",
          "CREATE TABLE IF NOT EXISTS desk_worker (id TEXT PRIMARY KEY, at_utc BIGINT, note TEXT)")
JOB = re.compile(r"^[0-9a-f]{32}$")
SESSION = re.compile(r"^[0-9a-f]{8}$")
POLL, BEAT, QUIET = 5, 45, 150   # seconds: look for a question, report alive, and how long without a report means offline
KEEP_WAITING = 12 * 3600         # a question asked while the Mac slept is still answered this long afterwards
LONGEST = 25 * 60
MAX_WAITING, MAX_LEN = 5, 2000
DONE = ("done", "error", "cancelled", "expired")


def _journal():
    from quantscreen.journal import Journal
    return Journal()


_ready: set = set()


def _conn(journal=None):
    j = journal or _journal()
    key = j.url or str(j.path)
    if key not in _ready:
        with j.conn() as c:
            for t in TABLES:
                c.execute(t)
        _ready.add(key)
    return j.conn()


# ---------------------------------------------------------------- the website's side
class Refused(ValueError):
    pass


def ask(question: str, session: str | None = None, market: str | None = None, journal=None, now: float | None = None) -> dict:
    now = int(now or time.time())
    q = " ".join((question or "").split())
    if not q or len(q) > MAX_LEN:
        raise Refused(f"Ask a question of up to {MAX_LEN} characters.")
    from .desk import markets_in
    if market and re.fullmatch(r"[A-Za-z0-9.^=-]{1,12}", market) and not session and not markets_in(q) and market.upper() not in q.upper():
        q += f" (The market on my screen is {market.upper()}.)"
    job = uuid.uuid4().hex
    with _conn(journal) as c:
        n = dict(c.execute("SELECT COUNT(*) AS n FROM desk_jobs WHERE status IN ('queued', 'working') AND created_utc > ?", (now - KEEP_WAITING,)).fetchone())["n"]
        if n >= MAX_WAITING:
            raise Refused(f"{n} questions are already waiting. Let one finish, or stop it.")
        c.execute("INSERT INTO desk_jobs (id, question, session, status, body, created_utc, updated_utc) VALUES (?, ?, ?, 'queued', '{}', ?, ?)",
                  (job, q, session if session and SESSION.match(session) else None, now, now))
    return view(job, journal, now)


def online(c, now: float) -> bool:
    r = c.execute("SELECT at_utc FROM desk_worker WHERE id = 'mac'").fetchone()
    return bool(r) and now - dict(r)["at_utc"] <= QUIET


def view(job: str, journal=None, now: float | None = None) -> dict | None:
    now = now or time.time()
    if not JOB.match(job or ""):
        return None
    with _conn(journal) as c:
        r = c.execute("SELECT * FROM desk_jobs WHERE id = ?", (job,)).fetchone()
        if not r:
            return None
        r, on = dict(r), online(c, now)
        ahead = dict(c.execute("SELECT COUNT(*) AS n FROM desk_jobs WHERE status IN ('queued', 'working') AND created_utc < ? AND created_utc > ?",
                               (r["created_utc"], now - KEEP_WAITING)).fetchone())["n"] if r["status"] == "queued" else 0
    status = "expired" if r["status"] == "queued" and now - r["created_utc"] > KEEP_WAITING else r["status"]
    return {"id": r["id"], "question": r["question"], "session": r["session"], "status": status, "finished": status in DONE, "online": on, "ahead": ahead,
            "asked_utc": r["created_utc"], **json.loads(r["body"] or "{}")}


def stop(job: str, journal=None) -> dict | None:
    if not JOB.match(job or ""):
        return None
    with _conn(journal) as c:
        c.execute("UPDATE desk_jobs SET status = 'cancelled', updated_utc = ? WHERE id = ? AND status IN ('queued', 'working')", (int(time.time()), job))
    return view(job, journal)


# ---------------------------------------------------------------- the Mac's side
def beat(journal=None, now: float | None = None) -> None:
    with _conn(journal) as c:
        c.execute("INSERT INTO desk_worker (id, at_utc, note) VALUES ('mac', ?, '') ON CONFLICT (id) DO UPDATE SET at_utc = excluded.at_utc", (int(now or time.time()),))


def claim(journal=None, now: float | None = None) -> dict | None:
    """The oldest waiting question, marked as being worked on; None when there is nothing to do."""
    now = int(now or time.time())
    with _conn(journal) as c:
        r = c.execute("SELECT id, question, session FROM desk_jobs WHERE status = 'queued' AND created_utc > ? ORDER BY created_utc LIMIT 1", (now - KEEP_WAITING,)).fetchone()
        if not r:
            return None
        c.execute("UPDATE desk_jobs SET status = 'working', updated_utc = ? WHERE id = ? AND status = 'queued'", (now, dict(r)["id"]))
    return dict(r)


def tidy(journal=None) -> None:
    """At start: a question left half-answered by a restart is put back in the queue once."""
    with _conn(journal) as c:
        for r in c.execute("SELECT id, body FROM desk_jobs WHERE status = 'working'").fetchall():
            r = dict(r)
            again = not json.loads(r["body"] or "{}").get("retried")
            c.execute("UPDATE desk_jobs SET status = ?, body = ?, updated_utc = ? WHERE id = ?",
                      ("queued" if again else "error", json.dumps({"retried": True} if again else {"error": "Your Mac restarted while it was answering. Ask again."}), int(time.time()), r["id"]))


def save(job: str, body: dict, status: str | None = None, session: str | None = None, journal=None) -> bool:
    """Write progress or the result. False when the user has stopped it."""
    with _conn(journal) as c:
        r = c.execute("SELECT status FROM desk_jobs WHERE id = ?", (job,)).fetchone()
        if not r or dict(r)["status"] != "working":
            return False
        c.execute("UPDATE desk_jobs SET body = ?, status = ?, session = COALESCE(?, session), updated_utc = ? WHERE id = ?",
                  (json.dumps(body, default=str), status or "working", session, int(time.time()), job))
    return True


def fold(body: dict, ev: dict) -> bool:
    """One event of the engine into what the page shows. True when it is worth sending."""
    k = ev.get("type")
    if k == "status":
        if ev.get("agent"):
            a = body.setdefault("agents", {}).setdefault(ev["agent"], {})
            if ev.get("done"):
                a["done"] = True
            else:
                a["last"] = ev["text"].split(": ", 1)[-1]
        else:
            body["step"] = ev["text"]
    elif k == "text":
        body["text"] = ev["text"]
    elif k == "sources":
        body["sources"] = ev["sources"]
    elif k == "check":
        body["not_found"] = ev["numbers"]
    elif k == "events":
        body["events"] = ev["text"]
    elif k == "uncited":
        body["uncited"] = True
    elif k == "error":
        body["error"] = ev["text"]
    elif k == "end":
        body.update(seconds=round(ev.get("seconds") or 0), used_agents=ev.get("agents", 0), data_calls=ev.get("data_calls", 0))
    else:
        return False
    return True


def command(q: dict) -> list:
    """The terminal's own one-question mode, in a process of its own (always today's code, and its memory goes back afterwards)."""
    from .terminal import store
    known = q["session"] and (store.HOME / "sessions" / f"{q['session']}.json").exists()
    return [sys.executable, "-W", "ignore", "-m", "app.terminal", "--json", "--free"] + (["--resume", q["session"]] if known else []) + [f"--print={q['question']}"]


def answer(q: dict, journal=None, popen=subprocess.Popen, tick: float = 3, push=None) -> dict:
    body, session, started = {"step": "Your Mac is starting..."}, None, time.time()
    save(q["id"], body, journal=journal)
    p = popen(command(q), cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    lines: queue.Queue = queue.Queue()
    threading.Thread(target=lambda: ([lines.put(x) for x in p.stdout], lines.put(None)), daemon=True).start()
    sent, beaten, changed, stopped = 0.0, 0.0, False, False
    while True:
        try:
            line = lines.get(timeout=1)
        except queue.Empty:
            line = ""
        if line is None:
            break
        if line.strip():
            try:
                ev = json.loads(line)
            except ValueError:
                ev = {}
            session = ev.get("session") or session
            changed = fold(body, ev) or changed
        t = time.time()
        late = t - started > LONGEST
        if t - beaten > BEAT:
            beaten = t
            _try(beat, journal)
        if t - sent > tick or late:
            sent, alive = t, _try(save, q["id"], body, journal=journal) is not False  # unreachable isn't "stopped": keep answering
            if late or not alive:
                stopped = not alive
                if late:
                    body["error"] = "This took too long, so it was stopped. Try a narrower question."
                _end(p)
                break
    p.wait()
    if stopped:
        return body
    if not body.get("text") and not body.get("error"):
        body["error"] = "The free model gave no answer. Check the Ollama app is open on your Mac, then ask again."
    ok = not body.get("error")
    if _keep(q["id"], body, "done" if ok else "error", session, journal):
        (push or _push)(q, body, ok)
    return body


def _try(fn, *a, **k):
    """None when the database can't be reached: a dropped connection (2 Jan 2027: the Mac slept mid-answer) must not lose the answer."""
    try:
        return fn(*a, **k)
    except Exception as e:  # noqa: BLE001
        print(time.strftime("%Y-%m-%d %H:%M"), "no database:", type(e).__name__, flush=True)
        return None


def _keep(job, body, status, session, journal, wait: float = 20, tries: int = 540) -> bool:
    """Save the finished answer, trying for about 3 hours awake if the database is out of reach."""
    for n in range(tries):
        got = _try(save, job, body, status, session, journal)
        if got is not None:
            return got
        time.sleep(wait)
    return False


def _end(p) -> None:
    p.send_signal(signal.SIGINT)
    try:
        p.wait(timeout=8)
    except subprocess.TimeoutExpired:
        p.kill()


def _push(q: dict, body: dict, ok: bool) -> None:
    from quantscreen.notify.push import send_push
    text = re.sub(r"\s+", " ", re.sub(r"[*#`>|]|\[[\d,\s]+\]", "", body.get("text") or body.get("error") or "")).strip()
    send_push("Your desk answer is ready" if ok else "The desk couldn't answer", text[:170], url=f"/?m=trade&desk={q['id']}", tag=f"desk:{q['id']}")


def work() -> None:
    from quantscreen.agents import load_env
    load_env()
    print(time.strftime("%Y-%m-%d %H:%M"), "desk worker started", flush=True)
    first, beaten = True, 0.0
    while True:
        try:
            if first:
                tidy()
                first = False
            if time.time() - beaten > BEAT:
                beat()
                beaten = time.time()
            q = claim()
            if q:
                awake = subprocess.Popen(["/usr/bin/caffeinate", "-i", "-w", str(os.getpid())])  # no sleep in the middle of an answer
                try:
                    b = answer(q)
                finally:
                    awake.terminate()
                    awake.wait()
                print(time.strftime("%Y-%m-%d %H:%M"), q["id"][:8], "error" if b.get("error") else "answered", b.get("seconds"), flush=True)  # never the question
                continue
        except Exception as e:  # noqa: BLE001 - no network, database asleep: keep trying
            print(time.strftime("%Y-%m-%d %H:%M"), type(e).__name__, flush=True)
            first = True  # nothing is running now: put a question left half-answered back in the queue
            time.sleep(25)
        time.sleep(POLL)


if __name__ == "__main__":
    work()
