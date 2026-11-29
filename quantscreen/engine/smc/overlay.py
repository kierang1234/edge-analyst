"""The rulebook's building blocks for the chart overlay ("Show building blocks"): run quantscreen.engine.smc on the candles on screen
and return what is live at the last candle, in the shape app/static/smc.js draws. Same code as the backtests."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from . import blocks as S

ROOT = Path(__file__).resolve().parents[3]

DEFS = {  # docs/strategy-rulebook.md Part B, short form
    "Sweep": "Price trades beyond a liquidity level by at least 0.05 ATR, then a candle closes back inside within 3 candles.",
    "BOS": "A candle CLOSES beyond the most recent confirmed swing (2 candles each side); a wick alone does not count.",
    "CHoCH": "The first BOS against the current order flow.",
    "OB": "The last opposite-colour candle before the displacement that caused a BOS (full candle); invalid once a candle closes through it.",
    "FVG": "Candles 1 and 3 don't overlap by at least 0.15 ATR; the CE is its midpoint; filled when price trades right through it.",
    "IFVG": "An FVG a candle CLOSED through the far side of: it now works the opposite way.",
    "BB": "A breaker: an OB that was closed through by a move that also made a BOS; it now works the opposite way.",
    "BPR": "Where a bullish and a bearish FVG overlap.",
    "EQ": "50% of the dealing range (the BOS leg): longs only below it (discount), shorts only above it (premium).",
    "Golden zone": "The 0.618-0.79 retracement of the last leg.",
    "Equal highs/lows": "Two swing highs (lows) within 0.1 ATR of each other: resting stops.",
}
ABL = {"OB": ("entry_ob_edge", "entry_ob_mid"), "FVG": ("entry_fvg_edge", "entry_fvg_ce"), "EQ": ("entry_eq", "+discount"),
       "Sweep": ("source_session", "source_pdhl", "source_htf", "source_equal"), "BOS": ("core",)}


def measured() -> dict:
    """Each block's measured contribution from the ablation (research/results MY_STRATEGIES.md): avg R vs the BOS-close baseline."""
    f = ROOT / "backtests" / "research" / "my_strategies.json"
    if not f.exists():
        return {}
    ab = {a["run"]: a for a in json.loads(f.read_text()).get("ablation", []) if a.get("trades")}
    out = {}
    for blk, runs in ABL.items():
        parts = [f"{ab[r]['what']}: {ab[r]['avg_r']:+.3f}R over {ab[r]['trades']} ({ab[r]['verdict']})" for r in runs if r in ab]
        if parts:
            out[blk] = "; ".join(parts)
    return out


def build(bars: list) -> dict:
    """bars: [{t (unix seconds), o, h, l, c}] oldest first, completed candles."""
    if len(bars) < 40:
        return {"ok": False, "note": "too few candles"}
    t = np.array([b["t"] for b in bars])
    o, h, l, c = (np.array([float(b[k]) for b in bars]) for k in ("o", "h", "l", "c"))
    a = S.atr(h, l, c)
    n, A = len(c), float(np.nanmean(a[-20:]))
    last = n - 1
    px = c[-1]
    ev = S.bos_events(o, h, l, c, a)
    fv = S.fvgs(h, l, c, a)
    iv = S.ifvgs(fv, c)
    obs = [S.order_block(o, h, l, c, e) for e in ev[-40:]]
    obs = [z for z in obs if z]
    bb = S.breaker_blocks(obs, ev, c)
    bp = S.bprs([z for z in fv if z.born >= n - 200])

    def dist(z):
        return px - z.top if px > z.top else (z.bot - px if px < z.bot else 0.0)

    def live(zs, k=2):
        out = []
        for side in (1, -1):
            cand = sorted([z for z in zs if z.side == side and z.alive(last) and dist(z) <= 6 * A], key=dist)[:k]
            out += [{"t": int(t[z.born]), "top": float(z.top), "bot": float(z.bot), "side": "bull" if z.side > 0 else "bear",
                     "mid": float(z.mid)} for z in cand]
        return out
    marks = [{"t": int(t[e.i]), "side": "bull" if e.side > 0 else "bear", "kind": e.kind, "p": e.level} for e in ev[-4:]]
    sw = S.confirmed_swings(h, l)
    for side, lv in ((1, sw["sl_prev"][last]), (-1, sw["sh_prev"][last]), (1, sw["sl"][last]), (-1, sw["sh"][last])):
        if np.isfinite(lv):
            s = S.sweep_after(float(lv), side, h, l, c, a, max(0, n - 60), last)
            if s:
                marks.append({"t": int(t[s["close_back"]]), "side": "bull" if side > 0 else "bear", "kind": "Sweep", "p": float(lv)})
    levels = []
    if ev:
        e = ev[-1]
        lo, hi = float(l[e.leg_start:e.i + 1].min()), float(h[e.leg_start:e.i + 1].max())
        levels.append({"t": int(t[e.leg_start]), "p": (lo + hi) / 2, "label": "EQ", "kind": "EQ"})
        g = S.golden_zone(lo, hi, e.side)
        levels.append({"t": int(t[e.leg_start]), "p": float(max(g)), "label": "0.618", "kind": "Golden zone"})
        levels.append({"t": int(t[e.leg_start]), "p": float(min(g)), "label": "0.79", "kind": "Golden zone"})
    for side, k in ((1, ("sl", "sl_prev")), (-1, ("sh", "sh_prev"))):
        p1, p2 = sw[k[0]][last], sw[k[1]][last]
        if np.isfinite(p1) and np.isfinite(p2) and abs(p1 - p2) <= 0.1 * A:
            levels.append({"t": int(t[sw[k[0] + "_i"][last]]), "p": float(min(p1, p2) if side > 0 else max(p1, p2)),
                           "label": "= lows" if side > 0 else "= highs", "kind": "Equal highs/lows"})
    idx = pd.to_datetime(t, unit="s", utc=True)
    if (idx[1:] - idx[:-1]).min() < pd.Timedelta(hours=2):  # intraday: today's session highs / lows (Asia and London need a 24h market)
        lv = S.session_levels(pd.DataFrame({"High": h, "Low": l}, index=idx)).reset_index()
        day = lv["d"].max() if len(lv) else None
        for _, r in lv[lv["d"] == day].iterrows():
            levels += [{"t": int(r["last_bar"].timestamp()), "p": float(r["high"]), "label": f"{r['s']} high", "kind": "Session"},
                       {"t": int(r["last_bar"].timestamp()), "p": float(r["low"]), "label": f"{r['s']} low", "kind": "Session"}]
    return {"ok": True, "fvg": live(fv), "ob": live(obs), "ifvg": live(iv, 1), "bb": live(bb, 1), "bpr": live(bp, 1),
            "marks": sorted(marks, key=lambda m: m["t"]), "levels": levels, "atr": A,
            "defs": DEFS, "measured": measured(), "source": "docs/strategy-rulebook.md Part B (quantscreen/engine/smc)"}
