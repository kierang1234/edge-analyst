"""Proven-only trade calls (user's call, 21 Nov 2026): the app and the emails give a trade call (LONG / SHORT / BUY / SELL) only for a
setup with proven positive R after costs: the engine's standard (engine/decision.proven): 100+ out-of-sample trades, a 95% interval
on expectancy above zero, and every objective constraint met (config/objective.json). Everything else is shown as WAIT / WATCH,
never as a trade. In-sample results, untested scores and heuristics can describe a market but never make a call.
"""
PROVEN_ONLY = True
RULE = ("Trade calls come only from setups with proven positive R after costs (100+ out-of-sample trades, 95% interval above zero, "
        "drawdown within the limit; for the numbered strategy book, a walk-forward record to 20 Nov 2026 counts, the user's call of 22 Nov 2026)")


def held_reason(what: str = "this setup") -> str:
    return f"{what} has no proven positive R after costs yet: watch only. {RULE}."
