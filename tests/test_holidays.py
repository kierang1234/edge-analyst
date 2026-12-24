from datetime import datetime, timezone

import pandas as pd

from quantscreen import setuplist as SL
from quantscreen.book.live_scan import _ny_close
from quantscreen.data import sessions as S
from quantscreen.notify import emails

T = lambda x: pd.Timestamp(x, tz="UTC")  # noqa: E731
U = lambda *a: datetime(*a, tzinfo=timezone.utc)  # noqa: E731


def test_close_times():
    assert S.ny_close_min("2026-12-23") == 960 and S.ny_close_min("2026-12-24") == 780
    assert S.ny_close_min("2026-12-25") is None and S.ny_close_min("2027-01-01") is None and S.ny_close_min("2026-12-26") is None
    assert S.special_days(T("2026-12-24 12:00"), 7) == {"2026-12-24": 780, "2026-12-25": 0, "2027-01-01": 0}


def test_tickets_and_virtual_trades_close_with_new_york():
    assert SL.close_time_uk(T("2026-12-24 15:00")) == "18:00" and SL.close_time_uk(T("2026-12-23 15:00")) == "21:00"
    assert _ny_close(T("2026-12-24 15:00")) == int(T("2026-12-24 18:00").timestamp())
    assert SL.session_over("2026-12-24", T("2026-12-24 18:01")) and not SL.session_over("2026-12-23", T("2026-12-23 18:01"))


def test_nothing_is_open_on_christmas_day():
    assert S.us_phase(T("2026-12-25 15:00")) == "closed" and not S.market_open(T("2026-12-25 15:00"), "us", "index")
    assert not emails.sessions_open(U(2026, 12, 25, 15, 5)) and emails.sessions_open(U(2026, 12, 24, 17, 5))
    assert not emails.sessions_open(U(2026, 12, 24, 18, 5)) and emails.sessions_open(U(2026, 12, 23, 18, 5))
