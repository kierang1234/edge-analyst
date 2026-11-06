"""Explain one journal plan in plain words: what the system (or you) saw when it was made, and why it
won, lost or never triggered. Every sentence is built from stored numbers (levels, settlement fields,
the snapshot taken at the time); nothing is guessed. One trade's outcome says little about whether the
reasoning was right, so the explanation says that too."""
from __future__ import annotations

import json
import re

MINE_SOURCES = ("manual", "import")


def feed_for(market: str) -> str:
    """The price feed a market's bars come from: 'US100' -> '^NDX' (the cash index), 'GOLD' -> 'GC=F'.
    A name Yahoo doesn't know (as hand entries used to store) can't be settled or charted."""
    from ..instruments import resolve
    try:
        return resolve(market).get("cash") or market
    except ValueError:
        return market


def feed_and_shift(market: str) -> tuple:
    """Where a hand-entered trade's bars come from: the ~24h futures feed shifted to the cash level (as the trade
    dashboard does), so a US100 trade taken before the US open still has bars; otherwise the cash feed."""
    from ..daytrade import _basis, _prices
    from ..instruments import resolve
    try:
        spec = resolve(market)
    except ValueError:
        return market, 0.0
    cash, fut = spec.get("cash") or market, spec.get("fut")
    if fut:
        try:
            c5, f5 = _prices(cash, "5d", "5m"), _prices(fut, "5d", "5m")
            if not f5.empty and not c5.empty:
                return fut, round(_basis(c5, f5), 4)
        except Exception:
            pass
    return cash, 0.0


def is_mine(p: dict) -> bool:
    """Your trades: entered by hand / from a screenshot / imported, or a system plan you marked as taken."""
    return p.get("source") in MINE_SOURCES or bool(p.get("taken")) or bool(p.get("off_system"))


def _snapshot(raw) -> dict:
    """The stored snapshot. Long ones were cut at 4000 characters, so a broken JSON is mined for the
    fields we show instead of discarded."""
    if not raw:
        return {}
    if isinstance(raw, dict):
        return raw
    try:
        return json.loads(raw)
    except (TypeError, ValueError):
        pass
    out: dict = {}
    for k in ("verdict", "trend_label", "rule", "entry_note", "needs", "direction", "grade"):
        m = re.search(rf'"{k}":\s*"((?:[^"\\]|\\.)*)"', raw)
        if m:
            out[k] = json.loads(f'"{m.group(1)}"')
    for k in ("pros", "cons"):
        m = re.search(rf'"{k}":\s*\[((?:\s*"(?:[^"\\]|\\.)*"\s*,?)*)', raw)
        if m:
            out[k] = [json.loads(f'"{x}"') for x in re.findall(r'"((?:[^"\\]|\\.)*)"', m.group(1))]
    out["_truncated"] = True
    return out


def context(p: dict) -> dict:
    """What was known when the plan was made, in display-ready pieces."""
    s = _snapshot(p.get("snapshot"))
    plan = s.get("plan") if isinstance(s.get("plan"), dict) else {}
    ctx = {
        "verdict": p.get("verdict") or s.get("verdict"),
        "trend": s.get("trend_label"),
        "rule": plan.get("rule") or s.get("rule"),
        "entry_note": plan.get("entry_note") or s.get("entry_note") or s.get("needs"),
        "pros": [str(x) for x in (s.get("pros") or [])][:8],
        "cons": [str(x) for x in (s.get("cons") or [])][:8],
        "checks": [c.get("text") for c in (s.get("checks") or []) if isinstance(c, dict) and c.get("text")][:8],
        "timeframes": [],
        "analysis": s.get("analysis") if isinstance(s.get("analysis"), dict) else None,
        "confluences": [c.strip() for c in (p.get("confluences") or "").split(",") if c.strip()],
        "truncated": bool(s.get("_truncated")),
    }
    bias = s.get("bias") if isinstance(s.get("bias"), dict) else {}
    for tf in (bias.get("timeframes") or [])[:5]:
        if isinstance(tf, dict) and tf.get("timeframe"):
            ctx["timeframes"].append({"tf": tf["timeframe"], "bias": tf.get("bias"), "rsi": tf.get("rsi"),
                                      "structure": tf.get("structure"), "reasons": (tf.get("reasons") or [])[:5]})
    for k in ("vwap", "atr_15m", "atr_daily"):
        if s.get(k) is not None:
            ctx[k] = s[k]
    return ctx


def _px(x) -> str:
    """A price with the decimals its size needs, without trailing zeros."""
    if x is None:
        return "?"
    d = 2 if abs(x) >= 100 else 3 if abs(x) >= 10 else 5
    return f"{x:,.{d}f}".rstrip("0").rstrip(".")


def _bars_text(n: int, tf: str) -> str:
    if tf == "1d":
        return f"{n} trading day{'s' if n != 1 else ''}"
    mins = n * 15
    return f"{mins} minutes" if mins < 120 else f"{mins / 60:.1f} hours"


def outcome(p: dict) -> str:
    if p.get("status") == "open":
        return "open"
    if p.get("exit_reason") == "not_triggered":
        return "not triggered"
    if p.get("exit_reason") == "no_data":
        return "no data"
    r = p.get("realised_r")
    if r is None:
        return "unknown"
    return "win" if r > 0 else "loss" if r < 0 else "breakeven"  # same rule as the win rate


def explain(p: dict, path: dict | None = None) -> list:
    """Sentences on why it ended as it did. path: optional {'bars_held', 'closest_r'} measured from bars."""
    out: list = []
    entry, stop, tp1 = p.get("entry"), p.get("stop"), p.get("tp1")
    risk = abs(entry - stop) if entry is not None and stop is not None else None
    rr = abs(tp1 - entry) / risk if risk and tp1 is not None else None
    tf = p.get("settle_tf") or "15m"
    reason, r, mfe, mae = p.get("exit_reason"), p.get("realised_r"), p.get("mfe_r"), p.get("mae_r")
    side = "long" if p.get("direction") == "long" else "short"
    if rr:
        out.append(f"The plan risked {_px(risk)} points ({side}, stop {_px(stop)}) to make {rr:.1f}R at target 1 ({_px(tp1)}).")
    if p.get("status") == "open":
        out.append("Still open: it settles from later completed bars (stop first if a bar touches both).")
        return out
    if reason == "no_data":
        out.append("Price history for this market doesn't reach back to when the plan was made, so it couldn't be settled.")
        return out
    if reason == "not_triggered":
        msg = f"Price never reached the entry ({_px(entry)}) within {p.get('trigger_window_bars')} bars, so no trade happened."
        if path and path.get("closest_r") is not None:
            msg += f" The closest it came was {path['closest_r']:.2f}R away."
        out.append(msg)
        out.append("A plan that doesn't trigger costs nothing; it still counts in 'never triggered', not in the win rate.")
        return out
    held = path.get("bars_held") if path else None
    when = f" after {_bars_text(held, tf)}" if held else ""
    if reason == "stop":
        out.append(f"Stopped out{when} at {_px(p.get('exit_price'))}.")
        if mfe is not None and rr:
            if mfe < 0.25:
                out.append(f"It went against the plan almost straight away (best move in its favour: +{mfe:.2f}R).")
            elif mfe >= 0.75 * rr:
                out.append(f"It got to +{mfe:.2f}R, close to the {rr:.1f}R target, then reversed to the stop.")
            else:
                out.append(f"It moved up to +{mfe:.2f}R in its favour, short of the {rr:.1f}R target, then reversed.")
        if stop is not None and p.get("exit_price") is not None and abs(p["exit_price"] - stop) > 1e-9:
            out.append(f"Price gapped through the stop, so the fill ({_px(p['exit_price'])}) was worse than the stop level.")
    elif reason == "tp1":
        out.append(f"Hit target 1{when} at {_px(p.get('exit_price'))}.")
        if mae is not None:
            out.append("It barely went against the plan on the way." if mae < 0.25 else
                       f"On the way it went {mae:.2f}R against the plan before turning (the stop held).")
    elif reason == "time":
        out.append(f"Neither the stop nor the target was hit within the {_bars_text(p.get('max_hold_bars') or 0, tf)} "
                   f"maximum hold, so it closed at the last bar ({_px(p.get('exit_price'))}).")
        if mfe is not None:
            out.append(f"Best move in its favour: +{mfe:.2f}R; worst against: -{(mae or 0):.2f}R.")
    elif reason == "manual":
        out.append(f"You closed it at {_px(p.get('exit_price'))}.")
        if path and path.get("no_bars"):
            out.append("The chart's feed has no bars for when this trade was open, so its path can't be measured.")
        mfe = path.get("mfe_r") if path else mfe
        mae = path.get("mae_r") if path else mae
        if mfe is not None:
            out.append(f"While it was open, the chart's price went up to +{mfe:.2f}R in its favour and "
                       f"-{(mae or 0):.2f}R against (measured on the chart's price feed).")
    gross, cost = p.get("gross_r"), (p.get("gross_r") or 0) - (r or 0)
    if r is not None:
        out.append(f"Result: {r:+.2f}R after costs" + (f" ({gross:+.2f}R before; costs took {cost:.2f}R)." if gross is not None and cost > 0.005 else "."))
    out.append("One trade can't show whether the reasoning was right: the same setup has to be judged over 30+ trades.")
    return out
