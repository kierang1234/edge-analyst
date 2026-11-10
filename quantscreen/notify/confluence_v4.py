"""v4: v2's full setups with filters from setups/email/v4_variants.json (pre-registered 10 Nov 2026 before any run).

    bias4h     v3's 4H bias (structure and EMA 21/50 agree) matches the trade's direction
    opens      the signal bar ends in the London open (08:00-11:00 UK) or New York open (14:30-17:30 UK) window
    stoch_ema  Stochastic RSI turn and EMA 8/21/50 stack both agree
    same_day   close out by 21:00 UK on the signal day; needs the London open passed and 2+ hours left
    no_ob      the entry zone is an FVG or IFVG, not an order block only

Completed 1H bars only. UNTESTED until the split-half study (research/email_v4_study.py) and a forward test say otherwise."""
from __future__ import annotations

from datetime import datetime, timezone

from . import confluence_v2 as v2
from . import confluence_v3 as v3

FILTERS = ("bias4h", "opens", "stoch_ema", "same_day", "no_ob")
OPEN_WINDOWS_UK = (((8, 0), (11, 0)), ((14, 30), (17, 30)))


def features(h1: list, res2: dict) -> dict:
    """What each filter needs, from a passing v2 result and the bars it ran on."""
    long_ = res2["side"] == "long"
    end = datetime.fromtimestamp(h1[-1]["t"] + 3600, timezone.utc).astimezone(v3.UK)
    hm = (end.hour, end.minute)
    by = {r[0]: r[1] for r in res2["preferred"]}
    left, started = v3.hours_left(h1[-1]["t"])
    return {"bias4h": v3.bias4(v2.to_4h(h1)) == (1 if long_ else -1),
            "opens": end.weekday() < 5 and any(a <= hm < b for a, b in OPEN_WINDOWS_UK),
            "stoch_ema": bool(by.get("Stochastic RSI")) and bool(by.get("EMA 8 / 21 / 50")),
            "same_day": started and left >= v3.MIN_HOURS_LEFT,
            "no_ob": (res2["overlay"].get("zone") or {}).get("kind") != "Order block",
            "hours_left": left}


def evaluate(h1: list, filters: list) -> dict:
    """v2 evaluation plus the named filters. 'ok' only when v2 passes and every filter holds."""
    res = dict(v2.evaluate(h1), rules="v4")
    if not res["ok"]:
        return res
    f = features(h1, res)
    res["filters"] = [(name, f[name]) for name in filters]
    res["ok"] = all(f[name] for name in filters)
    if "same_day" in filters:
        bars = max(1, int(f["hours_left"]))
        res["hold"] = ("intraday", f"today only: close by 21:00 UK at the latest ({f['hours_left']:.0f}h left)", bars)
    return res
