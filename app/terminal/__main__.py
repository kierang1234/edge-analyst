"""edge [question] | edge -p "question" [--json] | edge --continue | edge --resume ID | edge sessions [delete ID]"""
from __future__ import annotations

import argparse
import json
import logging
import sys
import threading
import warnings

warnings.filterwarnings("ignore")
for noisy in ("yfinance", "peewee", "urllib3"):
    logging.getLogger(noisy).setLevel(logging.CRITICAL)  # "possibly delisted" lines would land in the middle of the screen


def one_question(run, as_json: bool) -> int:
    err = lambda *a: print(*a, file=sys.stderr, flush=True)
    code = 1
    try:
        for ev in run.events():
            if as_json:
                print(json.dumps(ev, default=str), flush=True)
            k = ev["type"]
            if k == "error":
                err(ev["text"])
            elif k == "end":
                code = 0 if run.session.turns[-1]["raw"] else 1
            elif as_json:
                continue
            elif k == "status":
                err(ev["text"])
            elif k == "tool" and not ev["ok"]:
                err(f"{ev['name']} failed: {ev['error']}")
            elif k == "text":
                print(ev["text"])
            elif k == "sources" and ev["sources"]:
                from .core import sources_md
                print("\n" + sources_md(ev["sources"]))
            elif k == "uncited":
                from .core import UNCITED
                print("\n! " + UNCITED)
            elif k == "events":
                print("\n" + ev["text"])
            elif k == "check":
                print("\n! Not found in the sources: " + ", ".join(ev["numbers"]) + ". Don't rely on these figures.")
    except KeyboardInterrupt:
        run.cancel.set()
        err("Stopped.")
        return 130
    return code


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    from . import VERSION, core, store
    if argv[:1] == ["sessions"]:
        if argv[1:2] == ["delete"] and len(argv) > 2:
            sure = "--yes" in argv or (sys.stdin.isatty() and input(f"Delete session {argv[2]} for good? y/n ").strip().lower() in ("y", "yes"))
            print("Deleted the session." if sure and store.delete(argv[2]) else "Nothing was deleted.")
            return 0
        for s in store.sessions():
            print(f"{s['id']}  {s['turns']:>2} questions  {s['title']}")
        return 0
    ap = argparse.ArgumentParser(prog="edge", description="Edge Analyst's research desk in your terminal. Research and paper trading only.")
    ap.add_argument("question", nargs="*", help="a question to start with")
    ap.add_argument("-p", "--print", metavar="QUESTION", dest="ask", help="answer one question and leave")
    ap.add_argument("--json", action="store_true", help="with -p: every event as a JSON line")
    ap.add_argument("-c", "--continue", action="store_true", dest="cont", help="take up the latest session")
    ap.add_argument("--resume", metavar="ID", help="take up a session")
    ap.add_argument("--model", help="the model for this run")
    ap.add_argument("--free", action="store_true", help="only a free model on this Mac, never a paid one")
    ap.add_argument("--plan", action="store_true", help="start in plan mode")
    ap.add_argument("--version", action="version", version=f"Edge Analyst {VERSION}")
    a = ap.parse_args(argv)
    core.load_keys()
    notes = store.load_own()
    try:
        latest = store.sessions()[:1] if a.cont else []
        session = store.Session.load(a.resume or latest[0]["id"]) if a.resume or latest else store.Session()
    except (OSError, ValueError, KeyError):
        print(f"There is no session {a.resume}. `edge sessions` lists them.", file=sys.stderr)
        return 2
    model = core.pick_model(a.model)
    if a.free and model in core.CLAUDE:
        model = next(iter(sorted(core.local.models(), key=lambda m: not m.startswith("edge-weekly"))), None)
    if a.model and not model:
        print(f"No model called {a.model} can be used now.", file=sys.stderr)
        return 2
    if a.ask is not None:
        if not model:
            print("No model can be used now: open the Ollama app for the free one.", file=sys.stderr)
            return 2
        return one_question(core.Run(session, a.ask, model, "plan" if a.plan else "auto"), a.json)
    if not sys.stdin.isatty():
        print("edge needs a terminal; use edge -p \"question\" here.", file=sys.stderr)
        return 2
    from .ui import App
    if not model:
        notes.append("No model can be used now. Open the Ollama app for the free one, or /login to add an Anthropic key.")
    threading.Thread(target=lambda: __import__("app.server"), daemon=True).start()  # the data tools' slow import, while the user types
    app = App(session, model, notes)
    if a.plan:
        app.mode = "plan"
    if a.question:
        app.start_with = " ".join(a.question)
    app.loop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
