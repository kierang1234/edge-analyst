"""Claude layer: explains the decision engine's call, reads chart screenshots into the same engine, and answers follow-ups.
The AI never makes or changes a call (Phase 8): prompts in app/prompts/system.md (versioned).

Each chat session keeps its full message history server-side (assistant turns
are appended exactly as returned, thinking blocks included). Claude can call
two local data tools and web search for news and catalysts.
"""
from __future__ import annotations

import json
import os
import re
import uuid
from collections import OrderedDict
from pathlib import Path

import anthropic

from .pack import ai_view, build_pack, build_trade, clean_ticker, trade_ai_view

MODEL = os.environ.get("QS_MODEL", "claude-opus-5-5")
EFFORT = os.environ.get("QS_EFFORT", "medium")

PROMPT_FILE = Path(__file__).with_name("prompts") / "system.md"


def _load_prompts(path: Path = PROMPT_FILE) -> dict:
    """The system prompt lives in one versioned file (app/prompts/system.md), split into "=== NAME ===" sections."""
    text = path.read_text()
    parts = re.split(r"^=== ([A-Z]+) ===$", text, flags=re.M)
    out = {"VERSION": parts[0].strip().splitlines()[0]}
    for name, body in zip(parts[1::2], parts[2::2]):
        out[name] = body.strip()
    return out


PROMPTS = _load_prompts()
FRAMEWORK = "\n\n".join(PROMPTS[k] for k in ("ROLE", "SCREENSHOTS", "INVEST"))
TRADE_FRAMEWORK = "\n\n".join(PROMPTS[k] for k in ("ROLE", "SCREENSHOTS", "TRADE"))
EVIDENCE = PROMPTS["EVIDENCE"]
PROMPT_VERSION = PROMPTS["VERSION"]

# Anthropic list prices per 1M tokens (Nov 2026), for the cost shown with each answer. Cache writes cost 1.25x input.
PRICES = {"claude-opus-5-5": (4.00, 20.00, 0.20), "claude-opus-5": (5.00, 25.00, 0.50), "claude-opus-4-8": (5.00, 25.00, 0.50),
          "claude-sonnet-5-5": (2.00, 10.00, 0.10), "claude-sonnet-5": (2.00, 10.00, 0.20), "claude-haiku-5-5": (0.10, 0.50, 0.01)}


def cost_usd(model: str, usage) -> float | None:
    """Estimated cost of one response from its usage, or None for a model not in the table."""
    p = PRICES.get(model)
    if not p or usage is None:
        return None
    g = lambda k: getattr(usage, k, 0) or 0
    return (g("input_tokens") * p[0] + g("cache_creation_input_tokens") * p[0] * 1.25 + g("cache_read_input_tokens") * p[2]
            + g("output_tokens") * p[1]) / 1e6


TOOLS = [
    {
        "name": "get_stock_analysis",
        "description": "Pull the live data pack for a US-listed ticker: quote, multi-timeframe bias (1H/daily/weekly/"
                       "monthly), fundamentals and O'Glove earnings quality, Greenblatt inputs, RVOL/EMA technicals, "
                       "estimated order flow, options positioning, big-money tracking (accumulation/distribution, "
                       "institutional volume days, 13F holder changes, insider trades) and mechanical trade levels.",
        "input_schema": {"type": "object", "properties": {
            "ticker": {"type": "string", "description": "Ticker symbol, e.g. NVDA, BRK-B, SPY"}},
            "required": ["ticker"]},
        "eager_input_streaming": True,
    },
    {
        "name": "get_price_history",
        "description": "Recent OHLCV bars with 8/21/50 EMAs for one ticker and timeframe, for questions about "
                       "specific candles, levels or moves.",
        "input_schema": {"type": "object", "properties": {
            "ticker": {"type": "string"},
            "timeframe": {"type": "string", "enum": ["1H", "1D", "1W", "1M"]},
            "bars": {"type": "integer", "description": "How many recent bars, 5-200"}},
            "required": ["ticker", "timeframe"]},
        "eager_input_streaming": True,
    },
    {
        "name": "get_trade_setup",
        "description": "Live day-trading data for an index, commodity, FX pair, crypto or ETF: price, 7-timeframe bias "
                       "(5m to monthly), VWAP, prior-day / overnight / opening-range / pivot / weekly levels, ATR, and a "
                       "mechanical long/short plan with entry, stop and two take-profits. Accepts broker names like "
                       "US100, NAS100, US500, US30, DE40, UK100, GOLD, OIL, EURUSD, BTCUSD, or ETF tickers like QQQ.",
        "input_schema": {"type": "object", "properties": {
            "symbol": {"type": "string", "description": "Instrument, e.g. US100, GOLD, EURUSD, QQQ"},
            "broker_price": {"type": "number", "description": "The user's live Trading 212 price, if known (from a "
                                                              "screenshot or message). Shifts all levels to match."}},
            "required": ["symbol"]},
        "eager_input_streaming": True,
    },
    {
        "name": "check_position",
        "description": "The engine's verdict on a position the user already holds: HOLD / TRIM / EXIT / MOVE STOP, with open P&L "
                       "in R. It never widens a stop.",
        "input_schema": {"type": "object", "properties": {
            "symbol": {"type": "string"}, "side": {"type": "string", "enum": ["long", "short"]},
            "entry": {"type": "number"}, "stop": {"type": "number"}},
            "required": ["symbol", "side", "entry"]},
    },
    {
        "name": "log_decision_card",
        "description": "Record the decision engine's current card for a market in the journal, so it is settled from later bars. "
                       "It records the engine's levels only and places no order.",
        "input_schema": {"type": "object", "properties": {"symbol": {"type": "string"}}, "required": ["symbol"]},
    },
    {"type": "web_search_20260209", "name": "web_search", "max_uses": 5},
]

SESSIONS: "OrderedDict[str, dict]" = OrderedDict()
MAX_SESSIONS = int(os.environ.get("QS_MAX_SESSIONS", "300"))  # oldest chats are dropped beyond this


def ai_available() -> bool:
    """True when the server itself has a key. On the public site it doesn't; visitors bring their own."""
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))


_client = None


def client(api_key: str | None = None) -> anthropic.Anthropic:
    """A visitor's key gets its own short-lived client (never stored); otherwise the server's key."""
    if api_key:
        return anthropic.Anthropic(api_key=api_key, max_retries=1)
    global _client
    if _client is None:
        _client = anthropic.Anthropic()
    return _client


def new_session(ticker: str | None = None, mode: str = "invest", offset: float | None = None) -> str:
    sid = uuid.uuid4().hex
    SESSIONS[sid] = {"ticker": ticker, "messages": [], "mode": "trade" if mode == "trade" else "invest",
                     "offset": offset}
    while len(SESSIONS) > MAX_SESSIONS:
        SESSIONS.popitem(last=False)
    return sid


def update_session(sid: str, ticker: str | None = None, offset: float | None = None) -> bool:
    s = SESSIONS.get(sid)
    if not s:
        return False
    if ticker:
        s["ticker"] = ticker
    s["offset"] = offset
    return True


def _run_tool(name: str, args: dict):
    """Returns (result_text, is_error, ticker_touched)."""
    if not isinstance(args, dict):
        return "Tool input was not valid JSON; call again with a ticker.", True, None
    if name == "log_decision_card":
        try:
            from .pack import decision_card
            from quantscreen.edge.tracker import log_card
            card = decision_card(str(args.get("symbol", "")), "trade")
            ok = log_card(card, "ai")
            return (f"Logged the engine's {card.get('action')} card for {card.get('ticker')}." if ok else
                    "Not logged: the journal database couldn't be reached, or this bar's card is already logged."), False, None
        except Exception as e:
            return f"Not logged: {e}", True, None
    if name == "check_position":
        try:
            from quantscreen.engine.decision import decide, load_edge, load_params, manage
            from quantscreen.engine.snapshot import build_snapshot
            snap = build_snapshot(str(args["symbol"]), "trade")
            p = load_params()
            card = decide(snap, p, load_edge())
            pos = {"side": args["side"], "entry": float(args["entry"]), "stop": float(args["stop"]) if args.get("stop") else None}
            return json.dumps({"position": manage(snap, pos, p, card), "card_action": card.get("action")}, default=str), False, None
        except Exception as e:
            return f"Position check failed: {e}", True, None
    if name == "get_trade_setup":
        try:
            bp = args.get("broker_price")
            bp = float(bp) if bp not in (None, "") else None
            pack = build_trade(str(args.get("symbol", "")), bp if bp and bp > 0 else None)
        except (TypeError, ValueError) as e:
            return f"Could not load that instrument: {e}", True, None
        except Exception as e:
            return f"Data error: {e}", True, None
        return json.dumps(trade_ai_view(pack)), False, pack["symbol"]
    try:
        t = clean_ticker(str(args.get("ticker", "")))
    except ValueError as e:
        return str(e), True, None
    try:
        pack = build_pack(t)
    except Exception as e:
        return f"Could not load {t}: {e}", True, None
    if name == "get_stock_analysis":
        return json.dumps(ai_view(pack)), False, t
    if name == "get_price_history":
        tf = args.get("timeframe") if args.get("timeframe") in ("1H", "1D", "1W", "1M") else "1D"
        try:
            n = max(5, min(200, int(args.get("bars") or 40)))
        except (TypeError, ValueError):
            n = 40
        return json.dumps({"ticker": t, "timeframe": tf, "bars": pack["series"][tf][-n:],
                           "note": "t = unix seconds (UTC)"}), False, t
    return f"Unknown tool {name}", True, None


def _system(session: dict) -> list:
    trade = session.get("mode") == "trade"
    blocks = [{"type": "text", "text": (TRADE_FRAMEWORK if trade else FRAMEWORK) + "\n\n" + EVIDENCE,
               "cache_control": {"type": "ephemeral"}}]
    if trade and session.get("ticker"):
        try:
            pack = build_trade(session["ticker"], None, session.get("offset"))
            blocks.append({"type": "text", "text": f"DECISION CARD for {pack['symbol']} (the engine's call; explain it, never change it):\n"
                           + json.dumps(pack.get("decision"), default=str) + f"\n\nContext it was built from (built {pack['built_at']}):\n"
                           + json.dumps(trade_ai_view(pack), default=str), "cache_control": {"type": "ephemeral"}})
        except Exception:
            pass
        return blocks
    if session.get("ticker"):
        try:
            pack = build_pack(session["ticker"])
            blocks.append({"type": "text", "text": f"DECISION CARD for {session['ticker']} (the engine's call; explain it, never change it):\n"
                           + json.dumps(pack.get("decision"), default=str) + f"\n\nResearch data pack (built {pack['built_at']} local time):\n"
                           + json.dumps(ai_view(pack), default=str),
                           "cache_control": {"type": "ephemeral"}})
        except Exception:
            pass
    return blocks


def chat_stream(sid: str, text: str, image: tuple | None = None, api_key: str | None = None):
    """Yields SSE-ready dicts: text deltas, status lines, ticker hints, errors."""
    if not (api_key or ai_available()):
        yield {"type": "error", "text": "AI is off. Add your own Anthropic API key in Settings (the AI button at "
                                        "the top) to turn on analysis, chart reading and chat. Data and charts "
                                        "work without it."}
        return
    if sid not in SESSIONS:  # expired or unknown id: start it fresh
        SESSIONS[sid] = {"ticker": None, "messages": [], "mode": "invest", "offset": None}
    session = SESSIONS[sid]
    SESSIONS.move_to_end(sid)
    content = []
    if image:
        media_type, b64 = image
        content.append({"type": "image", "source": {"type": "base64", "media_type": media_type, "data": b64}})
    content.append({"type": "text", "text": text or "Analyze this chart."})
    msgs = session["messages"]
    turn_start = len(msgs)  # on an API error, roll the whole turn back so history stays valid
    msgs.append({"role": "user", "content": content})

    spend = []  # (model, usage) of every response in this turn, for the cost shown with the answer

    def cost_event():
        vals = [cost_usd(m, u) for m, u in spend]
        known = [v for v in vals if v is not None]
        return {"type": "cost", "usd": round(sum(known), 4) if known else None, "partial": len(known) < len(vals),
                "prompt_version": PROMPT_VERSION}

    for _ in range(12):  # tool / pause_turn rounds
        try:
            with client(api_key).beta.messages.stream(
                model=MODEL, max_tokens=32000, system=_system(session), messages=msgs, tools=TOOLS,
                thinking={"type": "adaptive"}, output_config={"effort": EFFORT},
                betas=["server-side-fallback-2026-07-01"], fallbacks="default",
            ) as stream:
                for event in stream:
                    if event.type == "content_block_start":
                        b = event.content_block
                        if b.type == "server_tool_use":
                            yield {"type": "status", "text": "Searching the web..."}
                        elif b.type == "tool_use":
                            yield {"type": "status", "text": "Pulling live market data..."}
                    elif event.type == "content_block_delta" and event.delta.type == "text_delta":
                        yield {"type": "text", "text": event.delta.text}
                final = stream.get_final_message()
        except anthropic.AuthenticationError:
            del msgs[turn_start:]
            yield {"type": "error", "text": "Your Anthropic API key was rejected. Check it in Settings."}
            return
        except anthropic.RateLimitError:
            del msgs[turn_start:]
            yield {"type": "error", "text": "Rate limited by the API. Wait a minute and try again."}
            return
        except anthropic.APIStatusError as e:
            del msgs[turn_start:]
            yield {"type": "error", "text": f"API error {e.status_code}: {e.message}"}
            return
        except anthropic.APIConnectionError:
            del msgs[turn_start:]
            yield {"type": "error", "text": "Couldn't reach the Anthropic API. Check your connection."}
            return

        msgs.append({"role": "assistant", "content": final.content})
        spend.append((final.model, final.usage))
        if final.stop_reason != "tool_use" and final.stop_reason != "pause_turn":
            yield cost_event()
        if final.stop_reason == "refusal":
            yield {"type": "error", "text": "Claude declined this request."}
            return
        if final.stop_reason == "pause_turn":
            continue
        if final.stop_reason == "max_tokens":
            yield {"type": "text", "text": "\n\n_(Response hit the length limit.)_"}
            return
        if final.stop_reason != "tool_use":
            return
        results = []
        for b in final.content:
            if b.type != "tool_use":
                continue
            inp = b.input if isinstance(b.input, dict) else {}
            label = inp.get("ticker") or inp.get("symbol") or ""
            yield {"type": "status", "text": f"Analyzing {str(label).upper()}..."}
            out, err, t = _run_tool(b.name, b.input)
            if t and b.name == "get_stock_analysis":
                if not session.get("ticker"):
                    session["ticker"] = t
                yield {"type": "ticker", "ticker": t}
            if t and b.name == "get_trade_setup":
                bp = (b.input or {}).get("broker_price") if isinstance(b.input, dict) else None
                try:
                    off = json.loads(out).get("broker_offset") if bp else None
                except ValueError:
                    off = None
                if not session.get("ticker"):
                    session["ticker"], session["offset"] = t, off
                yield {"type": "trade", "symbol": t, "broker_price": bp}
            results.append({"type": "tool_result", "tool_use_id": b.id, "content": out, "is_error": err})
        msgs.append({"role": "user", "content": results})
        yield {"type": "text", "text": "\n\n"}
    yield {"type": "error", "text": "Stopped after too many tool rounds."}


# ---------------------------------------------------------------- structured explanation of a card (Phase 8)
EXPLAIN_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string", "description": "Two or three plain sentences: the call and the main reason."},
        "why": {"type": "array", "items": {"type": "string"}, "description": "The card's reasons in plain words."},
        "risks": {"type": "array", "items": {"type": "string"}, "description": "What is against it, events, data freshness."},
        "what_changes_it": {"type": "string"},
        "inconsistencies": {"type": "array", "items": {"type": "string"}, "description": "Anything in the data that looks wrong. Empty if none."},
        "second_opinion": {"type": "object", "properties": {"agrees": {"type": "boolean"}, "note": {"type": "string"}},
                           "required": ["agrees", "note"], "additionalProperties": False},
    },
    "required": ["summary", "why", "risks", "what_changes_it", "inconsistencies", "second_opinion"],
    "additionalProperties": False,
}
_EXPLAINED: "OrderedDict[tuple, dict]" = OrderedDict()


def explain_card(card: dict, context: dict, api_key: str | None = None) -> dict:
    """Claude explains one Decision Card as JSON (structured output). Cached per card (market, mode, 15-minute bar) and
    prompt version, so a refresh in the same bar costs nothing. The card itself is never changed."""
    key = (card.get("card_id") or card.get("ticker"), PROMPT_VERSION)
    if key in _EXPLAINED:
        return {**_EXPLAINED[key], "cached": True}
    trade = card.get("mode") == "trade"
    system = [{"type": "text", "text": (TRADE_FRAMEWORK if trade else FRAMEWORK) + "\n\n" + EVIDENCE, "cache_control": {"type": "ephemeral"}}]
    user = ("Explain this Decision Card for the user. Fill every field. Put any disagreement only in second_opinion; "
            "never give different levels.\n\nDECISION CARD:\n" + json.dumps(card, default=str)[:30000]
            + "\n\nCONTEXT:\n" + json.dumps(context, default=str)[:30000])
    resp = client(api_key).beta.messages.create(
        model=MODEL, max_tokens=16000, system=system, messages=[{"role": "user", "content": user}],
        thinking={"type": "adaptive"}, output_config={"effort": "low", "format": {"type": "json_schema", "schema": EXPLAIN_SCHEMA}},
        betas=["server-side-fallback-2026-07-01"], fallbacks="default")
    if resp.stop_reason == "refusal":
        raise ValueError("Claude declined to explain this card")
    text = next((b.text for b in resp.content if b.type == "text"), "")
    out = {**json.loads(text), "model": resp.model, "cost_usd": cost_usd(resp.model, resp.usage), "prompt_version": PROMPT_VERSION}
    _EXPLAINED[key] = out
    while len(_EXPLAINED) > 500:
        _EXPLAINED.popitem(last=False)
    return out
