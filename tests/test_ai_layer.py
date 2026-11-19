"""Phase 8: the AI explains the engine's card and can't change it (stand-in client, no API calls)."""
import json
from types import SimpleNamespace

import app.ai as ai
from app.pack import ai_view, trade_ai_view

CARD = {"ticker": "QQQ", "mode": "trade", "card_id": "QQQ|trade|2026-11-19T15:00:00+00:00", "action": "WAIT",
        "entry": {"price": 1.0}, "stop": {"price": 0.5}, "targets": [{"price": 2.0}]}


def test_prompts_load_from_one_versioned_file():
    assert ai.PROMPT_VERSION.startswith("Version: 2")
    for k in ("ROLE", "SCREENSHOTS", "TRADE", "INVEST", "EVIDENCE"):
        assert ai.PROMPTS[k]
    assert "AI second opinion" in ai.TRADE_FRAMEWORK and "Strategy Verdict" not in ai.FRAMEWORK
    assert "log_trade_idea" not in json.dumps(ai.TOOLS)


def test_ai_views_lead_with_the_card_and_drop_the_old_plan():
    t = trade_ai_view({"decision": CARD, "plan": {"entry": 9}, "odds": {"p": 1}, "direction": "LONG", "levels": [], "series": {}})
    assert list(t)[0] == "decision" and "plan" not in t and "odds" not in t and "direction" not in t
    i = ai_view({"decision": CARD, "levels": {"entry": 9}, "odds": {}, "series": {}})
    assert list(i)[0] == "decision" and "levels" not in i and "odds" not in i


def test_cost_estimate():
    u = SimpleNamespace(input_tokens=1_000_000, output_tokens=100_000, cache_read_input_tokens=0, cache_creation_input_tokens=0)
    assert ai.cost_usd("claude-opus-5-5", u) == 4.0 + 2.0
    assert ai.cost_usd("unknown-model", u) is None


def test_explain_is_structured_cached_and_leaves_the_card_alone(monkeypatch):
    calls = []
    out = {"summary": "No trade.", "why": ["a"], "risks": [], "what_changes_it": "x", "inconsistencies": [],
           "second_opinion": {"agrees": True, "note": ""}}

    class Fake:
        class beta:
            class messages:
                @staticmethod
                def create(**kw):
                    calls.append(kw)
                    return SimpleNamespace(stop_reason="end_turn", model="claude-opus-5-5",
                                           content=[SimpleNamespace(type="text", text=json.dumps(out))],
                                           usage=SimpleNamespace(input_tokens=1000, output_tokens=100, cache_read_input_tokens=0, cache_creation_input_tokens=0))
    monkeypatch.setattr(ai, "client", lambda key=None: Fake)
    monkeypatch.setattr(ai, "_EXPLAINED", type(ai._EXPLAINED)())
    before = json.dumps(CARD, sort_keys=True)
    r1 = ai.explain_card(CARD, {"ctx": 1})
    r2 = ai.explain_card(CARD, {"ctx": 1})
    assert r1["summary"] == "No trade." and r1["cost_usd"] > 0 and r2["cached"] and len(calls) == 1
    assert calls[0]["output_config"]["format"]["type"] == "json_schema"
    assert json.dumps(CARD, sort_keys=True) == before
