"""Trade journal: every plan the system or you create (taken or not), settled automatically from
later bars, with win rate, expectancy, drawdown and streaks by setup, timeframe and session.

Lives in data/journal.db on your Mac (gitignored). The public site doesn't journal."""
import os

from .db import Journal


def enabled() -> bool:
    """On locally; off on Render (ephemeral disk) unless QS_JOURNAL=1."""
    flag = os.environ.get("QS_JOURNAL")
    if flag is not None:
        return flag == "1"
    return "RENDER" not in os.environ


__all__ = ["Journal", "enabled"]
