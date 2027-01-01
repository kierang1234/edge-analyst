"""The free model on this Mac (Ollama) as a backend for app/desk.py, shaped like the Claude client's replies.

A 14B model on a laptop reads slowly and remembers little, so results reach it in a short form (`render`), agents run one at a time, and
a conversation that outgrows its memory has its oldest results shortened with a note, never cut silently by Ollama."""
from __future__ import annotations

import json
import os
import re
import uuid
from types import SimpleNamespace as NS

import requests

from .. import desk
from ..desk import BackendError, Evidence, Stopped

URL = os.environ.get("AGENTS_OLLAMA_URL", "http://localhost:11434").rstrip("/")
NUM_CTX = int(os.environ.get("EDGE_NUM_CTX", "24576"))  # about 4 GB of memory beside the 9 GB model
CHARS_PER_TOKEN = 2.9  # JSON full of numbers: measured low on purpose, so the estimate errs towards trimming early
RESULT_CHARS = 5200
LOCAL_NOTE = ("You run on a small local model: keep to what the results show, copy figures exactly as written, and keep the answer under 250 "
              "words. An agent takes a minute or more: a narrow question is answered with one or two of your own data tools, a question about "
              "trading one market now with at most three agents. Results are shortened; read only what is there. Each agent and each skill is a tool under "
              "its own name here: call quant with a brief, or trade-check, directly.")


def models() -> list:
    """Installed models that can call tools, as names; [] when Ollama isn't running."""
    try:
        rows = requests.get(URL + "/api/tags", timeout=2).json().get("models", [])
    except (requests.RequestException, ValueError):
        return []
    out = []
    for m in rows:
        try:
            caps = requests.post(URL + "/api/show", json={"model": m["name"]}, timeout=3).json().get("capabilities")
        except (requests.RequestException, ValueError):
            caps = None
        if caps is None or "tools" in caps:
            out.append(m["name"])
    return out


# ------------------------------------------------- results in a short form
def _round(x):
    if isinstance(x, float):
        return round(x, 4)
    if isinstance(x, dict):
        return {k: _round(v) for k, v in x.items() if v not in (None, "", [], {})}
    if isinstance(x, (list, tuple)):
        return [_round(v) for v in x]
    return x


def _pick(d, keys):
    return {k: d[k] for k in keys if isinstance(d, dict) and d.get(k) not in (None, "", [], {})}


def _tf(bias):
    return [_pick(t, ("timeframe", "bias", "score", "rsi", "structure", "support", "resistance", "as_of")) for t in (bias or {}).get("timeframes", [])]


DECISION = ("action", "side", "setup", "entry", "stop", "targets", "risk_reward", "cost_R", "cost_confirmed", "wait_reasons", "edge", "time_stop",
            "market_regime", "thesis", "invalidation", "paper_only")


def short(rec: dict):
    """The parts of a result a question turns on. The whole result stays recorded (calc and /export read it)."""
    p, t = rec["payload"], rec["tool"]
    if not isinstance(p, dict):
        return p
    if t == "decision_card":
        d = _pick(p.get("decision"), DECISION)
        d["edge"] = _pick(d.get("edge"), ("backtest_trades", "win_rate", "avg_R", "ci_low", "ci_high", "live_trades", "live_avg_R", "status", "from", "to"))
        out = {"decision": d, **_pick(p, ("symbol", "price", "atr_daily", "atr_15m", "vwap", "notes", "events_window"))}
        out["data"] = _pick(p.get("data"), ("source", "status", "age_min", "stale", "last_bar_utc"))
        out["bias"] = {**_pick(p.get("bias"), ("htf_bias", "ltf_bias", "alignment")), "timeframes": _tf(p.get("bias"))}
        lv = sorted((x for x in p.get("levels") or [] if isinstance(x, dict)), key=lambda x: abs(x.get("dist_pct") or 99))
        out["nearest_levels"] = [_pick(x, ("name", "price", "side", "dist_pct")) for x in lv[:6]]
        return out
    if t == "stock_analysis":
        f = p.get("fundamentals") or {}
        ct = ("trailing_pe", "forward_pe", "roic", "net_debt", "current_ratio")
        out = {"decision": _pick(p.get("decision"), DECISION + ("valuation_check", "plain_english")), **_pick(p, ("ticker", "name", "sector", "industry", "quote", "events_window"))}
        out["bias"] = {**_pick(p.get("bias"), ("overall_bias", "overall_score", "alignment")), "timeframes": _tf(p.get("bias"))}
        out["earnings_quality"] = _pick(f.get("oglove"), ("verdict", "ttm_net_income", "ttm_fcf", "revenue_growth_annual", "flags"))
        out["valuation"] = {**_pick(f.get("magic_formula"), ("earnings_yield", "return_on_capital")), **_pick(f.get("safety_net"), ct)}
        return out
    if t == "strategy_records":
        rows = [f"{s['id']} {s['name']} | {s.get('verdict')} | {s.get('markets')} | held {s.get('hold')} | " + "; ".join(
            f"{x.get('kind')}: {x.get('grade')} {x.get('avg_r'):+.3f}R over {x.get('trades')}" for x in (s.get("tests") or [])[:3]
            if isinstance(x.get("avg_r"), (int, float))) for s in p.get("strategies", [])]
        return {"how_to_read": "id name | verdict | markets | hold | tests: average R after costs over N past trades", "strategies": rows,
                "live_tracker_note": "live virtual trades closed so far: " + ", ".join(f"{x['id']} {x.get('closed')}" for x in p.get("live_tracker") or []
                                                                                       if isinstance(x, dict) and x.get("closed")),
                "house_rule": p.get("house_rule")}
    if t == "setups_now":
        return {**_pick(p, ("built", "note")), "setups": [{**_pick(s, ("market", "name", "side", "entry", "stop", "tp1", "verdict", "family_label")),
                "failed_checks": [q["check"] for q in s.get("quality") or [] if isinstance(q, dict) and not q.get("ok")]} for s in p.get("setups", [])[:8]]}
    if t == "risk_board":
        ks = ("market", "last_close", "volatility_pct", "var_95_1d_pct", "max_drawdown_pct", "beta_to_us500")
        return {**_pick(p, ("window", "as_of", "trades", "note")), "markets": [_pick(m, ks) for m in p.get("markets", [])]}
    if t == "news":
        return {"items": [_pick(i, ("source", "title", "markets", "tickers", "impact", "reaction", "published_utc")) for i in p.get("items", [])[:8]], "note": p.get("note")}
    return p


def _dumps(x) -> str:
    return x if isinstance(x, str) else json.dumps(_round(x), default=str, separators=(", ", ": "))


# ------------------------------------------------- agents and skills as tools of their own
# qwen3 calls "trade-check" rather than use_skill(name="trade-check"), and Ollama silently drops a call to a name it wasn't given
# (an empty reply, 1 Jan 2027). So each is offered under its own name and turned back into the desk's call.
def agent_tool(name: str) -> str:
    """The tool name an agent is offered under: its own, unless a data tool has it ("news" is both)."""
    return name + "_agent" if name in desk.DATA else name


def offer(tools: list) -> list:
    out = []
    for t in tools:
        if t["name"] == "run_agent":
            props = {"brief": t["input_schema"]["properties"]["brief"]}
            out += [{"name": agent_tool(n), "description": f"Agent, {a['label']}: {a['description']}", "input_schema": desk._schema(props, ["brief"])}
                    for n, a in desk.AGENTS.items()]
        elif t["name"] == "use_skill":
            out += [{"name": n, "description": f"Skill (read its playbook first, then follow it): {k['description']}", "input_schema": desk._schema({}, [])}
                    for n, k in desk.SKILLS.items()]
        elif "input_schema" in t:  # web search is the Claude API's own tool: not available here
            out.append(t)
    return out


def to_desk(name: str, args: dict) -> tuple:
    agent = next((n for n in desk.AGENTS if agent_tool(n) == name), None)
    if agent:
        return "run_agent", {"agent": agent, "brief": str(args.get("brief") or args)}
    return ("use_skill", {"name": name}) if name in desk.SKILLS else (name, args)


def from_desk(name: str, args: dict) -> tuple:
    if name == "run_agent":
        return agent_tool(args.get("agent", name)), {"brief": args.get("brief", "")}
    return (args.get("name", name), {}) if name == "use_skill" else (name, args)


def hidden_calls(raw: str) -> list:
    """Tool calls in the model's own tokens that Ollama dropped."""
    out = []
    for m in re.findall(r"<tool_call>\s*(.*?)\s*(?:</tool_call>|$)", raw, flags=re.S):
        for line in m.splitlines():
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if isinstance(d, dict) and d.get("name"):
                out.append({"function": {"name": str(d["name"]), "arguments": d.get("arguments") or {}}})
    return out


# ------------------------------------------------- messages: the desk's (Claude-shaped) to Ollama's
def _get(b, k, d=None):
    return b.get(k, d) if isinstance(b, dict) else getattr(b, k, d)


def to_ollama(system: str, messages: list) -> list:
    out, names = [{"role": "system", "content": system}], {}
    for m in messages:
        c = m["content"]
        if isinstance(c, str):
            out.append({"role": m["role"], "content": c})
            continue
        if m["role"] == "assistant":
            calls = []
            for b in c:
                if _get(b, "type") == "tool_use":
                    name, args = from_desk(_get(b, "name"), _get(b, "input") or {})
                    names[_get(b, "id")] = name
                    calls.append({"function": {"name": name, "arguments": args}})
            msg = {"role": "assistant", "content": "".join(_get(b, "text", "") for b in c if _get(b, "type") == "text")}
            out.append({**msg, "tool_calls": calls} if calls else msg)
        else:
            for b in c:
                if _get(b, "type") == "tool_result":
                    name, text = names.get(_get(b, "tool_use_id"), ""), str(_get(b, "content"))
                    if name in desk.SKILLS:  # a playbook names agents by title; a small model needs the tools' names, and to be told it isn't data
                        text += ("\n\nThis playbook is a method, not data: nothing has been looked up yet. Call the agents it names now, each with a "
                                 "brief: " + ", ".join(f"{agent_tool(n)} = {a['label']}" for n, a in desk.AGENTS.items()) + ".")
                    out.append({"role": "tool", "tool_name": name, "content": text})
    return out


def fit(msgs: list, tools_chars: int, room_tokens: int) -> list:
    """Shorten the oldest tool results until the conversation fits; raise when even that isn't enough."""
    msgs = [dict(m) for m in msgs]
    size = lambda: (sum(len(m["content"]) + len(json.dumps(m.get("tool_calls", ""))) for m in msgs) + tools_chars) / CHARS_PER_TOKEN
    for m in msgs:
        if size() <= room_tokens:
            return msgs
        if m["role"] == "tool" and len(m["content"]) > 400:
            m["content"] = m["content"][:300] + " ... (shortened to fit; read_results shows it again)"
    if size() > room_tokens:
        raise BackendError("This question and its results are too long for the local model. Start a /new session, or choose Claude with /model.")
    return msgs


class Local:
    parallel = 1  # one model in memory: agents take turns
    web = False

    def __init__(self, model: str):
        self.model = model
        self.tokens = {"in": 0, "out": 0}
        self.writing = 0  # tokens written by the reply in progress (the status row shows it)

    def render(self, rec: dict, ev: Evidence) -> str:
        head = f"[{rec['id']}] {rec['tool']} {rec['label']} ({rec['source']}" + (f", as of {rec['as_of']}" if rec.get("as_of") else "") + ")"
        body = _dumps(short(rec))
        return head + "\n" + (body if len(body) <= RESULT_CHARS else body[:RESULT_CHARS] + " ... (shortened: say so if what you need is missing)")

    def create(self, turn, model, system, messages, tools, effort):
        tools = [{"type": "function", "function": {"name": t["name"], "description": t["description"], "parameters": t["input_schema"]}}
                 for t in offer(tools)]
        predict = 1600
        msgs = fit(to_ollama(system + "\n\n" + LOCAL_NOTE, messages), len(json.dumps(tools)), NUM_CTX - predict - 200)
        body = {"model": self.model, "messages": msgs, "tools": tools, "stream": True, "logprobs": True, "think": False, "keep_alive": "15m",
                "options": {"temperature": 0.2, "num_ctx": NUM_CTX, "num_predict": predict}}
        text, calls, tokens, last = [], [], [], {}
        self.writing = 0
        try:
            with requests.post(URL + "/api/chat", json=body, stream=True, timeout=(5, 600)) as r:
                if r.status_code != 200:
                    raise BackendError(f"The local model {self.model} refused the request ({r.status_code}): {r.text[:160]}")
                for line in r.iter_lines():
                    if turn.cancel.is_set():
                        raise Stopped()
                    if not line:
                        continue
                    last = json.loads(line)
                    if last.get("error"):
                        raise BackendError(f"The local model stopped: {last['error'][:160]}")
                    m = last.get("message") or {}
                    text.append(m.get("content") or "")
                    calls += m.get("tool_calls") or []
                    tokens += [x.get("token", "") for x in last.get("logprobs") or []]
                    self.writing += 1
        except requests.RequestException as e:
            raise BackendError(f"The local model can't be reached ({type(e).__name__}). Open the Ollama app, then ask again.") from None
        self.writing = 0
        usage = NS(input_tokens=last.get("prompt_eval_count") or 0, output_tokens=last.get("eval_count") or 0,
                   cache_creation_input_tokens=0, cache_read_input_tokens=0)
        self.tokens["in"] += usage.input_tokens
        self.tokens["out"] += usage.output_tokens
        turn.spend.append((self.model, usage))
        said = re.sub(r"<think>.*?</think>", "", "".join(text), flags=re.S).strip()
        if not calls and not said:
            calls = hidden_calls("".join(tokens))
        if not calls and not said:
            raise BackendError("The local model gave an empty reply. Ask again in other words, or choose another model with /model.")
        content = [NS(type="text", text=said)] if said else []
        for c in calls:
            f = c.get("function") or {}
            args = f.get("arguments")
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except ValueError:
                    args = {}
            name, args = to_desk(f.get("name", ""), args if isinstance(args, dict) else {})
            content.append(NS(type="tool_use", id="call_" + uuid.uuid4().hex[:8], name=name, input=args))
        if last.get("done_reason") == "length" and not calls:
            content.append(NS(type="text", text="\n\n(The local model reached its length limit here.)"))
        return NS(content=content, stop_reason="tool_use" if calls else "end_turn", model=self.model, usage=usage)
