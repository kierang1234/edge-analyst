"""Trade journal: every plan the system or you create (taken or not), settled automatically from
later bars, with win rate, expectancy, drawdown and streaks by setup, timeframe and session.

Lives in data/journal.db on your Mac (gitignored), or in an online Postgres database shared by the
Mac and the website when DATABASE_URL is set."""
import os

from .db import Journal


def enabled() -> bool:
    """On locally. On the website only with an online database (DATABASE_URL): Render's own disk is
    wiped on every redeploy and sleep. QS_JOURNAL=0/1 overrides."""
    flag = os.environ.get("QS_JOURNAL")
    if flag is not None:
        return flag == "1"
    if "RENDER" not in os.environ:
        return True
    from .db import database_url
    return bool(database_url())


def autolog() -> bool:
    """Should plans be logged automatically (scans, dashboards, near-miss signals, AI ideas)? Only on the
    Mac: on the public website any visitor's scan would otherwise land in your journal."""
    return enabled() and "RENDER" not in os.environ


__all__ = ["Journal", "enabled", "autolog"]
