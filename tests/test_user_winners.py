import importlib.util
from pathlib import Path

import pandas as pd

_s = importlib.util.spec_from_file_location("user_winners", Path(__file__).resolve().parents[1] / "research" / "search" / "user_winners.py")
U = importlib.util.module_from_spec(_s)
_s.loader.exec_module(U)


def test_quick_exit_puts_both_targets_at_k_r_and_caps_the_time_stop():
    at = pd.Timestamp("2022-03-01 15:00", tz="UTC")
    card = {"side": "short", "entry": {"price": 100.0}, "stop": {"price": 102.0}, "targets": [{"price": 98}, {"price": 96}],
            "time_stop_utc": "2022-03-01 20:30:00+00:00"}
    c = U.exit_card(card, at, "quick1_5r_75m")
    assert [x["price"] for x in c["targets"]] == [97.0, 97.0]
    assert pd.Timestamp(c["time_stop_utc"]) == at + pd.Timedelta(minutes=75)
    assert card["targets"][0]["price"] == 98  # the original card is untouched
    assert U.exit_card(card, at, "as_is") is card


def test_window_and_setup_filters():
    assert U.in_window(pd.Timestamp("2022-03-01 14:45", tz="UTC"), "us_open")  # 09:45 New York
    assert not U.in_window(pd.Timestamp("2022-03-01 17:00", tz="UTC"), "us_open")  # 12:00 New York
    assert U.in_setups("range_reversion_reentry", "user2") and not U.in_setups("sweep_reclaim_reentry", "user2")
    assert U.in_setups("sweep_reclaim_reentry", "reentry_all") and not U.in_setups("level_break_retest", "reentry_all")
