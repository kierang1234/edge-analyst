"""The user's break-and-retest rule (quantscreen/bt/retest.py): fires on the first retest that holds, never on a failed break, fills next bar."""
import numpy as np
import pandas as pd

from quantscreen.bt.retest import orders

CFG = {"direction": "both", "entry": {"levels": ["pd"], "window": ["09:45", "12:00"], "entry_until": "12:30", "retest_bars": 6,
                                      "touch_atr": 0.25, "fail_atr": 0.25, "stop_atr_buffer": 0.1}}


def _bars(day2_closes, day2_lows=None):
    """Day 1: 26 flat bars (high 101). Day 2: the closes given, 15m bars from 09:30 New York."""
    rows = []
    t1 = pd.Timestamp("2026-11-30 09:30", tz="America/New_York")
    for k in range(26):
        rows.append((t1 + pd.Timedelta(minutes=15 * k), 100, 101, 99, 100))
    t2 = pd.Timestamp("2026-12-01 09:30", tz="America/New_York")
    lows = day2_lows or [c - 0.5 for c in day2_closes]
    prev = 100.0
    for k, (cl, lo) in enumerate(zip(day2_closes, lows)):
        rows.append((t2 + pd.Timedelta(minutes=15 * k), prev, max(prev, cl) + 0.3, lo, cl))
        prev = cl
    df = pd.DataFrame(rows, columns=["t", "Open", "High", "Low", "Close"]).set_index("t")
    df.index = df.index.tz_convert("UTC")
    df["Volume"] = 1000.0
    return df


def test_break_then_held_retest_is_a_long_at_the_next_bar():
    # 09:30 100.5, 09:45 breaks above 101 (close 101.6), 10:00 comes back to 101.05 and closes 101.3 (held) -> signal at 10:00
    df = _bars([100.5, 101.6, 101.3, 101.8, 102.2, 102.0], day2_lows=[100.2, 100.9, 101.05, 101.2, 101.6, 101.7])
    od = [o for o in orders(df, CFG) if o["side"] == 1]
    assert len(od) == 1 and df.index[od[0]["i"]].tz_convert("America/New_York").strftime("%H:%M") == "10:00"
    assert od[0]["type"] == "market" and od[0]["stop"] < 101.05


def test_failed_break_gives_no_trade():
    # breaks above 101 at 09:45, then closes well back below it before any held retest
    df = _bars([100.5, 101.6, 100.2, 100.0, 99.8, 99.9], day2_lows=[100.2, 101.4, 100.0, 99.7, 99.6, 99.7])
    assert not [o for o in orders(df, CFG) if o["side"] == 1]
