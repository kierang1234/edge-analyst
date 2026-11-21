"""The decision engine (Phase 2): snapshot -> regime -> factor groups -> named setup -> hard rules -> Decision Card.
Deterministic; no AI inside. `analyze(symbol, mode)` is what every page calls."""
from __future__ import annotations


def analyze(symbol: str, mode: str = "trade", as_of=None, settings: dict | None = None, position: dict | None = None,
            fundamentals: dict | None = None) -> dict:
    from .decision import decide, decide_invest, load_edge, load_params, manage
    from .snapshot import build_snapshot
    snap = build_snapshot(symbol, mode, as_of)
    p, edge = load_params(), load_edge()
    if mode == "invest":
        card = decide_invest(snap, p, edge, settings, fundamentals)
    else:
        card = decide(snap, p, edge, settings)
    if mode == "trade":
        from .scanner import best_elsewhere
        card["best_elsewhere"] = best_elsewhere(symbol)  # Phase 5: always say what to do next
    if position and mode == "trade":
        card["position"] = manage(snap, position, p, card)
    return card
