"""Search round 18 (X1801): stable entry and wider-stop helpers. No network, no bar store."""
import importlib.util
from pathlib import Path

import pandas as pd

_s = importlib.util.spec_from_file_location("stable_entry", Path(__file__).resolve().parents[1] / "research" / "search" / "stable_entry.py")
SE = importlib.util.module_from_spec(_s)
_s.loader.exec_module(SE)


def _bars(rows):
    idx = pd.date_range("2020-01-02 15:00", periods=len(rows), freq="15min", tz="UTC")
    return pd.DataFrame(rows, columns=["Open", "High", "Low", "Close"], index=idx)


CARD = {"side": "long", "entry": {"type": "stop", "price": 100.0}, "stop": {"price": 99.0},
        "targets": [{"price": 101.0}, {"price": 102.0}], "volatility": {"atr": 2.0}}


def test_wider_stop_and_targets():
    c = SE.variant_card(CARD, "atr1_5")
    assert c["stop"]["price"] == 97.0 and [t["price"] for t in c["targets"]] == [103.0, 106.0]
    assert CARD["stop"]["price"] == 99.0  # the original card is untouched
    assert SE.variant_card(CARD, "as_is") is CARD
    short = {**CARD, "side": "short", "stop": {"price": 104.0}}  # structural stop already further than 1 ATR: kept
    c = SE.variant_card(short, "atr1")
    assert c["stop"]["price"] == 104.0 and [t["price"] for t in c["targets"]] == [96.0, 92.0]


def test_stable_entry_needs_a_confirmed_close_then_a_retest():
    # bar 0 closes 0.2R above the level (confirmed), bar 2 trades back to it: fills on bar 2
    assert SE.stable_fill_bar(CARD, _bars([[99.9, 100.3, 99.8, 100.2], [100.2, 100.4, 100.1, 100.15], [100.1, 100.2, 99.95, 100.0]])) == 2
    # no close beyond the level: no trade
    assert SE.stable_fill_bar(CARD, _bars([[99.5, 100.3, 99.4, 99.9], [99.9, 100.0, 99.0, 99.5]])) is None
    # closed beyond but already more than 0.25R past: no trade
    assert SE.stable_fill_bar(CARD, _bars([[99.9, 100.6, 99.8, 100.5], [100.5, 100.6, 99.9, 100.0]])) is None
    # ran away (close 0.3R past) before any retest: cancelled
    assert SE.stable_fill_bar(CARD, _bars([[99.9, 100.3, 99.8, 100.2], [100.2, 100.4, 100.1, 100.3], [100.3, 100.3, 99.0, 99.5]])) is None
    # not retested within 4 bars: no trade
    rows = [[99.9, 100.3, 99.8, 100.2]] + [[100.2, 100.24, 100.1, 100.2]] * 5 + [[100.2, 100.2, 99.0, 99.5]]
    assert SE.stable_fill_bar(CARD, _bars(rows)) is None
