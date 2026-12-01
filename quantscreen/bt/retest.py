"""Key-level break and retest (the user's trades, 1 Dec 2026; strategy search round 15, registered before any run).

Read from the user's journal: their winners came after a key level broke, price came back to it and HELD, then they entered in the break's
direction in the New York morning and took profit at roughly 1-2.5R; their two losers were entering before any retest and a flip with no
setup. Written as a rule (long side; archetypes._both mirrors the bars for shorts, so prior-day LOW breaks become shorts):

- Levels: the prior session's high (and, when `levels` includes "or30", the high of the first 30 minutes once those bars are complete).
  A prior-day-high trade needs the session to open below that high (not gapped through it).
- Break: the first bar of the session that CLOSES above the level, between `window[0]` and `window[1]` (New York time).
- Retest that holds: within the next `retest_bars` bars, a bar trades back down to within `touch_atr` ATR of the level (its low) and
  CLOSES back above the level. That bar is the signal; buy at the next bar's open (market order).
  A bar that closes more than `fail_atr` ATR back below the level before the retest cancels it (failed break). No entry after `entry_until`.
- Stop: below the retest bar's low (or the level, if lower) by `stop_atr_buffer` ATR; never closer than the book's minimum (0.25 ATR).
- Targets: the rule file's (1R half, 2R half); flat by the session close. One trade per level per session.
ATR = 14-bar ATR of the trading timeframe. Completed bars only; the fill is the next bar's open.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .archetypes import _both
from .rules import _hm, atr, day_info


def _long(df: pd.DataFrame, cfg: dict) -> list:
    e = cfg["entry"]
    d = day_info(df)
    o, h, l, c = (df[x].to_numpy(float) for x in ("Open", "High", "Low", "Close"))
    a = atr(df)
    mins = d["mins"]
    w0, w1, until = _hm(e["window"][0]), _hm(e["window"][1]), _hm(e["entry_until"])
    out = []
    prev_high = np.nan
    for s, t in zip(d["starts"], d["ends"]):
        levels = []
        if np.isfinite(prev_high) and o[s] < prev_high:
            levels.append(("pdh", prev_high, s))
        if "or30" in e.get("levels", []):
            orb = [i for i in range(s, t + 1) if mins[i] < _hm("10:00")]
            if orb and mins[orb[-1]] + (mins[s + 1] - mins[s] if t > s else 15) >= _hm("10:00"):
                levels.append(("or30", float(h[orb[0]:orb[-1] + 1].max()), orb[-1] + 1))
        for name, lvl, first in levels:
            brk = None
            for i in range(max(first, s), t + 1):
                if c[i] > lvl:
                    brk = i if w0 <= mins[i] <= w1 else None
                    break  # only the FIRST close above the level counts
            if brk is None or np.isnan(a[brk]):
                continue
            for k in range(brk + 1, min(t, brk + int(e["retest_bars"])) + 1):
                if mins[k] > until or np.isnan(a[k]):
                    break
                if c[k] < lvl - e["fail_atr"] * a[k]:
                    break  # failed break: back below the level
                if l[k] <= lvl + e["touch_atr"] * a[k] and c[k] > lvl:
                    stop = min(l[k], lvl) - e["stop_atr_buffer"] * a[k]
                    out.append({"i": int(k), "type": "market", "stop": float(stop), "valid_until": int(k) + 1, "side": 1,
                                "exit_by": int(t), "max_bars": None, "atr": float(a[k]), "level": name})
                    break
        prev_high = float(h[s:t + 1].max())
    return out


def orders(df: pd.DataFrame, cfg: dict) -> list:
    return _both(df, cfg, _long)
