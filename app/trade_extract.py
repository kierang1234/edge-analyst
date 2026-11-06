"""Read a trade off a screenshot (Trading 212, FX Replay, TradingView...) so it can be logged in the
journal. The model only reads what's visible; anything it can't see comes back null and the
journal page asks the user for it. Nothing is saved until the user confirms.

Claude runs here (the visitor's own key, or the server's); Gemini and local models run in the
browser with the same instructions and schema, then send their result to `normalise`."""
from __future__ import annotations

import base64
import json
import re

import anthropic

from quantscreen.instruments import resolve, screen_text_parts

# The journal's confluence checklist (same values as the form's checkboxes)
CONFLUENCES = ["VWAP", "Prior-day high/low", "Opening range", "Higher-timeframe trend", "Order block / FVG",
               "Liquidity sweep", "Volume / RVOL", "Key level", "News / catalyst"]
# Fields that can be listed as not visible. A fixed list with a cap stops small local models repeating names
# until they run out of room (seen: 2,400 tokens of "profit_loss", "currency", ... and no closing bracket).
READABLE = ["platform", "instrument", "direction", "quantity", "entry_price", "stop_loss", "take_profit_1", "take_profit_2",
            "exit_price", "status", "opened_at", "closed_at", "profit_loss", "currency", "timeframe"]
NUM = {"type": ["number", "null"]}
STR = {"type": ["string", "null"]}
SCHEMA = {
    "type": "object",
    "properties": {
        "platform": {"type": ["string", "null"], "description": "Trading 212, FX Replay, TradingView, other"},
        "instrument": {**STR, "description": "Instrument name or ticker exactly as shown, e.g. 'US Tech 100', 'NAS100', 'EURUSD'"},
        "direction": {"type": ["string", "null"], "enum": ["long", "short", None]},
        "quantity": NUM,
        "entry_price": NUM,
        "stop_loss": NUM,
        "take_profit_1": NUM,
        "take_profit_2": NUM,
        "exit_price": NUM,
        "status": {"type": ["string", "null"], "enum": ["open", "closed", None]},
        "opened_at": {**STR, "description": "Open date/time as shown, ISO 8601 if possible (YYYY-MM-DDTHH:MM)"},
        "closed_at": {**STR, "description": "Close date/time as shown, ISO 8601 if possible"},
        "profit_loss": NUM,
        "currency": STR,
        "timeframe": {**STR, "description": "Chart timeframe if visible: 1m, 5m, 15m, 1h, 4h, 1D..."},
        "confluences_seen": {"type": "array", "items": {"type": "string", "enum": CONFLUENCES}, "maxItems": len(CONFLUENCES),
                             "description": "Checklist items visibly marked or drawn on the chart (lines, zones, labels, indicators)"},
        "indicators": {"type": "array", "items": {"type": "string"}, "maxItems": 8,
                       "description": "Indicators and drawings visible, e.g. 'VWAP', '9 EMA', 'Stoch RSI', 'FVG box', 'PDH line'"},
        "chart_analysis": {**STR, "description": "2-3 sentences: what is marked on the chart and how the entry relates to it"},
        "not_visible": {"type": "array", "items": {"type": "string", "enum": READABLE}, "maxItems": len(READABLE),
                        "description": "Fields you could not read (each once)"},
        "notes": {**STR, "description": "Anything ambiguous, e.g. two possible entry prices"},
    },
    "required": ["platform", "instrument", "direction", "quantity", "entry_price", "stop_loss", "take_profit_1",
                 "take_profit_2", "exit_price", "status", "opened_at", "closed_at", "profit_loss", "currency",
                 "timeframe", "confluences_seen", "indicators", "chart_analysis", "not_visible", "notes"],
    "additionalProperties": False,
}
def _without(schema, keys=("maxItems",)):
    """A copy of the schema without the given keywords (Claude's structured output gets no list caps)."""
    if isinstance(schema, dict):
        return {k: _without(v, keys) for k, v in schema.items() if k not in keys}
    if isinstance(schema, list):
        return [_without(v, keys) for v in schema]
    return schema


CLAUDE_SCHEMA = _without(SCHEMA)
PROMPT = """This is a screenshot of a trade from a trading platform (Trading 212, FX Replay, TradingView or similar).
Read the trade's details exactly as they appear and fill in the fields.

- Copy numbers exactly as shown (no rounding). Read prices from position/order panels, labels on lines drawn on the
  chart (entry, stop loss / SL, take profit / TP), or the order ticket.
- direction: long for buy, short for sell. A long position has its stop below the entry; a short has it above.
- If a field is not visible, set it to null and list its name in not_visible. Do not guess or calculate missing prices.
- status: closed if an exit/close price or realised result is shown, open if it's a live position.
- Use notes for anything uncertain.
- confluences_seen: only checklist items you can actually see marked or drawn on the chart (a VWAP line, a prior-day
  high/low line, an opening-range box, an order block or FVG zone, a swept high/low, volume bars, a labelled level).
  Don't infer ones that aren't drawn. indicators: what's visible. chart_analysis: describe what's marked and where the
  entry sits relative to it, in plain words; no opinion on whether it was a good trade."""


def extract_with_claude(image: bytes, mime: str, api_key: str | None, model: str) -> dict:
    client = anthropic.Anthropic(api_key=api_key, max_retries=1) if api_key else anthropic.Anthropic(max_retries=1)
    msg = client.beta.messages.create(
        model=model, max_tokens=4000,
        # copying numbers needs little reasoning, so low effort answers faster
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": CLAUDE_SCHEMA}},
        betas=["server-side-fallback-2026-07-01"], fallbacks="default",
        messages=[{"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": mime, "data": base64.b64encode(image).decode()}},
            {"type": "text", "text": PROMPT},
        ]}],
    )
    if msg.stop_reason == "refusal":
        raise ValueError("The model declined to read this image")
    text = next((b.text for b in msg.content if b.type == "text"), "")
    return json.loads(text)


def _num(x):
    try:
        return float(str(x).replace(",", "").strip()) if x not in (None, "") else None
    except ValueError:
        return None


def market_for(instrument: str | None) -> str | None:
    """'US Tech 100' -> US100, 'EUR/USD' -> EURUSD, 'NVDA' -> NVDA."""
    if not instrument:
        return None
    parts = screen_text_parts(instrument)
    for cand in parts.get("instruments", []):
        return cand
    try:
        return resolve(instrument)["symbol"]
    except Exception:
        t = re.sub(r"[^A-Z0-9.]", "", instrument.upper())
        return t or None


def analysis_part(d: dict) -> dict:
    """The chart-reading part of an answer, cleaned: known confluences only, short strings."""
    seen = [c for c in (d.get("confluences_seen") or []) if c in CONFLUENCES]
    ind = [str(x)[:40] for x in (d.get("indicators") or []) if str(x).strip()][:12]
    text = (d.get("chart_analysis") or "")
    return {"confluences_seen": list(dict.fromkeys(seen)), "indicators": ind,
            "chart_analysis": str(text)[:800] if text else None}


def normalise(d: dict) -> dict:
    """Clean the model's answer: numbers, direction sanity, market symbol, and what's still missing."""
    out = {k: d.get(k) for k in SCHEMA["properties"]}
    for k in ("quantity", "entry_price", "stop_loss", "take_profit_1", "take_profit_2", "exit_price", "profit_loss"):
        out[k] = _num(out.get(k))
    out["market"] = market_for(out.get("instrument"))
    e, s = out["entry_price"], out["stop_loss"]
    if out.get("direction") not in ("long", "short"):
        out["direction"] = ("long" if s < e else "short") if e and s else None
    warn = []
    if e and s and out["direction"] and ((s >= e) if out["direction"] == "long" else (s <= e)):
        warn.append("The stop is on the wrong side of the entry for this direction: check both")
    need = [k for k in ("market", "direction", "entry_price", "stop_loss") if not out.get(k)]
    out.update(analysis_part(d))
    out["not_visible"] = list(dict.fromkeys(x for x in (d.get("not_visible") or []) if x in READABLE))
    out["missing_required"] = need
    out["warnings"] = warn
    return out
