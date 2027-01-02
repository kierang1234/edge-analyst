"""The interactive terminal: a prompt that stays at the bottom, the work scrolling above it, TradingAgents' commands and keys."""
from __future__ import annotations

import io
import os
import shutil
import subprocess
import sys
import threading
import time

from prompt_toolkit import PromptSession
from prompt_toolkit.completion import Completer, Completion
from prompt_toolkit.filters import Condition
from prompt_toolkit.formatted_text import FormattedText
from prompt_toolkit.history import FileHistory
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.patch_stdout import patch_stdout
from prompt_toolkit.styles import Style
from rich.console import Console
from rich.markdown import Markdown
from rich.padding import Padding
from rich.table import Table
from rich.text import Text

from .. import desk
from . import VERSION, core, export, store

ACCENT, PLAN = "#14b886", "#c98a1b"
SPIN = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
MARK = ["▄▖", " ▀▙▖", "  ▄▛▘", "▄▛▘  ▗▄▄▄▖"]
COMMANDS = [("help", "commands and keys"), ("status", "the model, data and session"), ("new", "start a new session"),
            ("resume", "resume an earlier session, or delete one"), ("model", "choose the model that answers"),
            ("login", "add your own Anthropic API key (optional, paid)"), ("agents", "the agents the lead analyst can ask"),
            ("skills", "the skills (playbooks) it can follow"), ("export", "save the last answer as a PDF, the session as Markdown, or both"),
            ("copy", "copy the last answer"), ("changelog", "what changed in this version"), ("exit", "leave")]
KEYS = [("Enter", "send (a question sent while one runs waits its turn)"), ("Alt+Enter, Ctrl+J", "a new line"), ("Up, Down", "earlier questions"),
        ("Ctrl+R", "search earlier questions"), ("Shift+Tab", "switch the mode: auto or plan"), ("Esc, Ctrl+C", "stop the running question"),
        ("Ctrl+D", "leave, on an empty line")]
CHANGES = ["1.0.0: the research desk in your terminal, set up like TradingAgents: auto and plan modes, agents at work, numbered sources, "
           "saved sessions, PDF and Markdown export. Runs free on this Mac's own model."]


def duration(s: float) -> str:
    s = int(s)
    return f"{s}s" if s < 60 else f"{s // 60}m {s % 60:02d}s"


def ago(t: float) -> str:
    s = time.time() - t
    return "just now" if s < 60 else f"{int(s // 60)} min ago" if s < 3600 else f"{int(s // 3600)} h ago" if s < 86400 else f"{int(s // 86400)} days ago"


def render(*items) -> str:
    colour = None if os.environ.get("NO_COLOR") else "truecolor" if os.environ.get("COLORTERM") in ("truecolor", "24bit") else "256"
    buf = io.StringIO()
    con = Console(file=buf, force_terminal=True, color_system=colour, width=max(40, min(shutil.get_terminal_size().columns, 110)), highlight=False)
    for x in items:
        con.print(x)
    return buf.getvalue()


class Commands(Completer):
    def get_completions(self, document, event):
        t = document.text_before_cursor
        if t.startswith("/") and " " not in t and "\n" not in t:
            for name, what in COMMANDS:
                if name.startswith(t[1:].lower()):
                    yield Completion("/" + name, start_position=-len(t), display_meta=what)


class App:
    def __init__(self, session: store.Session, model: str | None, notes: list | None = None):
        self.session, self.model, self.notes = session, model, notes or []
        last = session.turns[-1] if session.turns else {}
        self.mode = last.get("mode", "auto")
        self.plan_ready = bool(last.get("plan_ready"))
        self.queue: list = []
        self.run: core.Run | None = None
        self.agents: dict = {}
        self.asking = None  # a question to the user in place of the input: fn(text)
        self.ask_label = ""
        self.secret = False
        self.start_with = None
        self.lock = threading.RLock()
        self.ps: PromptSession | None = None

    # ---------------------------------------------------------- output
    def out(self, *items):
        sys.stdout.write(render(*items))
        sys.stdout.flush()

    def note(self, text: str, style: str = "dim"):
        self.out(Padding(Text(text, style=style), (0, 0, 1, 0)))

    def welcome(self):
        side = ["", f"[bold]Edge Analyst[/]  [dim]{VERSION}[/]", "", f"[dim]{self.model or 'no model yet'} · your own tests, Yahoo, SEC, Fed[/]"]
        for m, s in zip(MARK, side):
            self.out(Text.from_markup(f"[bold {ACCENT}]{m.ljust(13)}[/]{s}"))
        self.out("")
        for n in self.notes:
            self.out(Text(f"✦ {n}", style=PLAN))
        self.out(Text.from_markup(f"[dim]Try: [/][{ACCENT}]Should I trade US500 now? | How risky is gold against the S&P 500? | Which strategies held up?[/]"))
        self.out(Padding(Text("/help commands · shift+tab plan mode · esc stop · paper trading only, no orders", style="dim"), (1, 0)))

    def show_turn(self, t: dict):
        self.out(Padding(Text("❯ " + t["q"], style="bold"), (0, 0, 1, 0)))
        self.show_answer(t)

    def show_answer(self, t: dict):
        self.out(Padding(Markdown(t["text"]), (0, 0, 1, 2)))
        if t.get("unsourced"):
            self.out(Padding(Text("! Not found in the sources: " + ", ".join(t["unsourced"]) + ". Don't rely on these figures.", style=f"bold {PLAN}"), (0, 0, 1, 2)))
        if t.get("uncited"):
            self.out(Padding(Text("! " + core.UNCITED, style=f"bold {PLAN}"), (0, 0, 1, 2)))
        if t.get("events"):
            self.out(Padding(Text(t["events"], style="bold"), (0, 0, 1, 2)))
        if t.get("sources"):
            self.out(Padding(Text(core.sources_md(t["sources"]), style="dim"), (0, 0, 1, 2)))

    # ---------------------------------------------------------- the work
    def submit(self, question: str):
        with self.lock:
            if self.run:
                self.queue.append(question)
                return
            if not self.model:
                self.note("No model can be used now. Open the Ollama app for the free one, or /login to add an Anthropic key.", PLAN)
                return
            self.plan_ready = False
            self.agents = {}
            self.run = run = core.Run(self.session, question, self.model, self.mode)
        self.out(Padding(Text("❯ " + question, style="bold"), (0, 0, 1, 0)))
        threading.Thread(target=self._work, args=(run,), daemon=True).start()

    def _work(self, run: core.Run):
        shown_plan = None
        try:
            for ev in run.events():
                if run.cancel.is_set():
                    return  # stop() already said so
                k = ev["type"]
                if k == "status":
                    self._status(run, ev)
                elif k == "tool":
                    self.out(Text.from_markup(f"[{ACCENT}]✓[/] ") + Text(f"{ev['name']} {ev['label']}", style="dim") if ev["ok"]
                             else Text(f"✗ {ev['name']}: {ev['error']}", style=PLAN))
                elif k == "plan":
                    marks = {"done": "✓", "working": "▸"}
                    text = "\n".join(f"  {marks.get(s.get('state'), '○')} {s['text']}" for s in ev["steps"])
                    if text != shown_plan:
                        shown_plan = text
                        self.out(Text("Plan", style="bold"), Text(text + "\n", style="dim"))
                elif k == "error":
                    self.note("! " + ev["text"], PLAN)
                elif k == "end":
                    t = self.session.turns[-1]
                    self.out("")
                    self.show_answer(t)
                    bits = [f"Worked for {duration(ev['seconds'])}"]
                    if ev["agents"]:
                        bits.append(f"{ev['agents']} agent{'s' if ev['agents'] > 1 else ''}")
                    if ev["tokens"]:
                        bits.append(f"{ev['tokens']['in'] / 1000:.1f}k in, {ev['tokens']['out'] / 1000:.1f}k out · free")
                    elif ev["usd"] is not None:
                        bits.append(f"about ${ev['usd']:.2f}")
                    self.note("  " + " · ".join(bits))
                    self.plan_ready = t["plan_ready"]
        except Exception as e:  # noqa: BLE001  a fault ends the question, not the terminal
            if not run.cancel.is_set():
                self.note(f"! The run stopped unexpectedly: {type(e).__name__}: {str(e)[:200]}", PLAN)
        finally:
            self._finish(run)

    def _status(self, run, ev):
        name = ev.get("agent")
        if not name:
            run.phase = ev["text"].replace("...", "…")
            if ev["text"].startswith(("Following", "Recorded", "That answer")):
                self.out(Text.from_markup(f"[{ACCENT}]✓[/] ") + Text(ev["text"], style="dim"))
            return
        label = ev["text"].split(":")[0]
        a = self.agents.setdefault(name, {"label": label, "tools": 0, "since": time.time(), "now": "starting"})
        if ev.get("done"):
            self.out(Text.from_markup(f"[{ACCENT}]✓[/] ") + Text(label, style="bold") +
                     Text(f"  report written · {a['tools']} tool{'' if a['tools'] == 1 else 's'} · {duration(time.time() - a['since'])}", style="dim"))
            self.agents.pop(name, None)
        elif ev.get("tool"):
            a["tools"] += 1
            a["now"] = ev["tool"]
        elif a["tools"] == 0:
            self.out(Text.from_markup(f"[{ACCENT}]●[/] ") + Text(label, style="bold") + Text("  working", style="dim"))

    def _finish(self, run):
        with self.lock:
            if self.run is run:
                self.run = None
            nxt = self.queue.pop(0) if self.queue and not self.run and not run.cancel.is_set() and not self.plan_ready else None
        if nxt:
            self.submit(nxt)
        if self.ps:
            self.ps.app.invalidate()

    def stop(self):
        with self.lock:
            run = self.run
            if not run:
                return
            run.cancel.set()
            self.run = None
            dropped, self.queue = len(self.queue), []
        self.note("Stopped." + (f" {dropped} waiting question{'s' if dropped > 1 else ''} dropped." if dropped else ""))

    # ---------------------------------------------------------- the prompt
    def message(self):
        out = []
        run = self.run
        if run:
            secs = time.time() - run.started
            doing = ", ".join(f"{a['label']} ({a['now']})" for a in list(self.agents.values())) or run.phase
            wrote = f" | {run.backend.writing} tokens" if run.backend and run.backend.writing else ""
            out += [("class:accent", SPIN[int(time.time() * 8) % len(SPIN)] + " "), ("class:dim", f"{doing} ({duration(secs)}{wrote} | esc to stop)\n")]
            for q in self.queue[:3]:
                out.append(("class:dim", f"  Queued: {' '.join(q.split())[:70]}\n"))
        elif self.asking:
            out.append(("class:plan", self.ask_label + "\n"))
        elif self.plan_ready:
            out.append(("class:plan", "Run this plan? Enter runs it · type changes to revise it · esc leaves it\n"))
        out.append(("class:plan" if self.mode == "plan" else "class:accent", "❯ "))
        return FormattedText(out)

    def footer(self):
        cols = shutil.get_terminal_size().columns
        left, hint, right = f"  {self.mode} mode", " (shift+tab to switch)", f"{self.model or 'no model'} · Edge Analyst {VERSION}"
        if len(left + hint + right) + 2 > cols:
            hint = ""
        gap = " " * max(2, cols - len(left + hint + right) - 1)
        return FormattedText([("class:plan" if self.mode == "plan" else "class:accent", left), ("class:dim", hint + gap + right)])

    def bindings(self):
        kb = KeyBindings()
        running = Condition(lambda: self.run is not None)
        open_question = Condition(lambda: self.run is None and (self.asking is not None or self.plan_ready))

        @kb.add("enter")
        def _(e):
            b = e.current_buffer
            if b.complete_state and b.complete_state.current_completion:
                b.apply_completion(b.complete_state.current_completion)
            if b.text.endswith("\\"):
                b.delete_before_cursor()
                b.insert_text("\n")
            else:
                b.validate_and_handle()

        @kb.add("escape", "enter")
        @kb.add("c-j")
        def _(e):
            e.current_buffer.insert_text("\n")

        @kb.add("s-tab")
        def _(e):
            self.mode = "plan" if self.mode == "auto" else "auto"

        @kb.add("escape", filter=running)
        def _(e):
            self.stop()

        @kb.add("escape", filter=open_question)
        def _(e):
            self.asking, self.plan_ready, self.secret = None, False, False

        @kb.add("c-c")
        def _(e):
            if self.run:
                self.stop()
            elif e.current_buffer.text:
                e.current_buffer.reset()
            else:
                e.app.exit(exception=EOFError)
        return kb

    def loop(self):
        store.HOME.mkdir(parents=True, exist_ok=True, mode=0o700)
        hist = store.HOME / "history"
        hist.touch(mode=0o600)
        self.ps = PromptSession(history=FileHistory(str(hist)), key_bindings=self.bindings(), completer=Commands(), complete_while_typing=True,
                                multiline=True, erase_when_done=True, refresh_interval=0.25, bottom_toolbar=self.footer, reserve_space_for_menu=6,
                                style=Style.from_dict({"bottom-toolbar": "noreverse", "accent": ACCENT, "plan": PLAN, "dim": "#888888"}))
        self.ps.app.ttimeoutlen, self.ps.app.timeoutlen = 0.05, 0.3
        with patch_stdout(raw=True):
            self.welcome()
            for t in self.session.turns:
                self.show_turn(t)
            if self.start_with:
                self.submit(self.start_with)
            while True:
                try:
                    if self.secret:
                        text = PromptSession(erase_when_done=True).prompt(self.ask_label + "\n❯ ", is_password=True)
                    else:
                        text = self.ps.prompt(self.message, placeholder=FormattedText([("class:dim", "Ask about a market, a setup or a strategy")]))
                except (EOFError, KeyboardInterrupt):
                    if self.secret:
                        self.asking, self.secret = None, False
                        continue
                    break
                if self.handle(text.strip()) == "exit":
                    break
            if self.run:
                self.run.cancel.set()
            if self.session.turns:
                self.note(f"Resume this session with: edge --resume {self.session.id}")

    def handle(self, text: str):
        if self.asking and not self.run:
            fn, self.asking, self.secret = self.asking, None, False
            return fn(text)
        if not text:
            if self.plan_ready and not self.run:
                self.mode = "auto"
                self.submit(core.RUN_PLAN)
            return None
        if text.startswith("/"):
            return self.command(text)
        self.submit(text)
        return None

    def ask_user(self, label: str, fn, secret: bool = False):
        self.ask_label, self.asking, self.secret = label, fn, secret

    # ---------------------------------------------------------- commands
    def command(self, text: str):
        name, _, arg = text[1:].partition(" ")
        name, arg = name.lower(), arg.strip()
        fn = {"quit": "exit"}.get(name, name)
        if fn not in dict(COMMANDS):
            self.note(f"/{name} is not a command; /help lists them")
            return None
        if fn == "exit":
            return "exit"
        if self.run and fn in ("new", "resume", "model", "login", "export"):
            self.note(f"/{name} can run after this answer")
            return None
        return getattr(self, "c_" + fn)(arg)

    def table(self, title, rows):
        t = Table.grid(padding=(0, 2))
        t.add_column(style=ACCENT, no_wrap=True)
        t.add_column()
        for a, b in rows:
            t.add_row(Text(a), Text(b))
        self.out(Text(title, style="bold"), Padding(t, (0, 0, 1, 2)))

    def c_help(self, _):
        self.table("Commands", [("/" + a, b) for a, b in COMMANDS])
        self.table("Keys", KEYS)

    def c_changelog(self, _):
        self.note("\n".join(CHANGES))

    def c_status(self, _):
        where = "your Anthropic key pays" if self.model in core.CLAUDE else "free, on this Mac" if self.model else "none"
        self.table("Status", [("Model", f"{self.model or 'none'} ({where})"), ("Mode", self.mode), ("Data", "your results files, Yahoo, SEC, Fed, BLS, Polymarket (free)"),
                              ("Session", f"{self.session.id}, {len(self.session.turns)} questions, {len(self.session.ev.records)} results recorded"),
                              ("Kept in", str(store.HOME) + " (this Mac only)"), ("Orders", "none: research and paper trading only")])

    def c_new(self, _):
        self.session, self.plan_ready = store.Session(), False
        self.note(f"New session {self.session.id}.")

    def c_resume(self, _):
        rows = [s for s in store.sessions() if s["id"] != self.session.id][:15]
        if not rows:
            self.note("There is no other session here yet.")
            return

        def chosen(text):
            drop = text.lower().startswith("d ")
            n = text[2:].strip() if drop else text
            if not (n.isdigit() and 1 <= int(n) <= len(rows)):
                return
            s = rows[int(n) - 1]
            if drop:
                def sure(t):
                    if t.lower() in ("y", "yes"):
                        store.delete(s["id"])
                        self.note("Deleted the session.")
                self.ask_user(f"Delete \"{s['title']}\" for good? y / esc", sure)
                return
            self.session = store.Session.load(s["id"])
            last = self.session.turns[-1]
            self.mode, self.plan_ready = last["mode"], bool(last.get("plan_ready"))
            self.note(f"Resumed session {s['id']}.")
            for t in self.session.turns:
                self.show_turn(t)
        self.table("Sessions", [(str(i + 1), f"{s['title']}  ({ago(s['updated'])}, {s['turns']} question{'s' if s['turns'] > 1 else ''})") for i, s in enumerate(rows)])
        self.ask_user("Resume which session? Type its number (d 2 deletes number 2) · esc", chosen)

    def set_model(self, name):
        self.model = name
        store.save_config(model=name)
        self.note(f"Using {name}.")

    def c_model(self, arg):
        rows = core.choices()
        if not rows:
            self.note("No model can be used now. Open the Ollama app for the free one, or /login to add an Anthropic key.", PLAN)
            return
        if arg:
            m = core.pick_model(arg)
            self.set_model(m) if m else self.note(f"No model called {arg} here; /model lists them")
            return

        def chosen(text):
            if text.isdigit() and 1 <= int(text) <= len(rows):
                self.set_model(rows[int(text) - 1][0])
        self.table("Models", [(str(i + 1), f"{n}  ({note}){'  ← now' if n == self.model else ''}") for i, (n, note) in enumerate(rows)])
        if not core.has_key():
            self.note("  Claude gives stronger answers and is paid: /login adds your own Anthropic key.")
        self.ask_user("Which model? Type its number · esc", chosen)

    def c_login(self, _):
        def chosen(text):
            if not text:
                return
            if not text.startswith("sk-ant-") or len(text) > 300:
                self.note("That doesn't look like an Anthropic API key (it starts with sk-ant-). Nothing was saved.", PLAN)
                return
            store.save_config(anthropic_key=text)
            os.environ["ANTHROPIC_API_KEY"] = text
            self.note("Saved on this Mac only. /model now offers Claude; each question is charged to your key.")
        self.ask_user("Paste your Anthropic API key (it stays hidden), then Enter. Ctrl+C cancels.", chosen, secret=True)

    def catalog(self, kind, items, arg):
        if arg:
            s = items.get(arg)
            self.out(Text(arg, style="bold"), Padding(Markdown(s["description"] + "\n\n" + s["body"]), (0, 0, 1, 2))) if s else self.note(f"No {kind} called {arg}")
            return
        self.table(f"{kind.title()}s", [(n, f"{s['description']}{' (yours)' if s.get('from') == 'yours' else ''}") for n, s in items.items()])
        self.note(f"/{kind}s <name> shows one in full. Add your own in {store.HOME}/{kind}s.")

    def c_agents(self, arg):
        self.catalog("agent", desk.AGENTS, arg)

    def c_skills(self, arg):
        self.catalog("skill", desk.SKILLS, arg)

    def c_export(self, arg):
        if not self.session.turns:
            self.note("No answer to export yet.")
            return

        def go(kinds, where=None):
            for k in kinds:
                try:
                    self.note(f"Saved {export.save(self.session, k, where)}")
                except Exception as e:  # noqa: BLE001
                    self.note(f"Could not save the {k.upper()}: {type(e).__name__}: {str(e)[:120]}", PLAN)
        kind, _, where = arg.partition(" ")
        if kind in ("pdf", "md"):
            go([kind], where.strip() or None)
            return
        self.table("Export what?", [("1", "PDF report: the last answer"), ("2", "Markdown: the whole session"), ("3", "Both")])
        self.ask_user("Type 1, 2 or 3 (saved in Downloads) · esc", lambda t: go({"1": ["pdf"], "2": ["md"], "3": ["pdf", "md"]}.get(t, [])))

    def c_copy(self, _):
        if not self.session.turns:
            self.note("No answer to copy yet.")
            return
        subprocess.run(["pbcopy"], input=export.answer_md(self.session.turns[-1]).encode(), check=False)
        self.note("Copied the last answer.")
