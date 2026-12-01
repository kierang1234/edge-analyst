"""Strategy search round 17 (1 Dec 2026): big-move rules (bt/bigmove.py) and the cut / trail exits in bt/engine.py."""
import numpy as np
import pandas as pd

from quantscreen.bt.bigmove import orders
from quantscreen.bt.engine import run_orders

CFG = {"direction": "both", "entry": {"rule": "bigmove", "kind": "opening_drive", "or_end": "10:00", "window": ["10:00", "13:00"],
                                      "min_stop_datr": 0.3, "trail_datr": 0.5}}


def _days(n=30, drift=0.5, last=None):
    """n sessions of 15m bars (09:30-15:45 New York); a steady trend of `drift` a day, flat inside each day except `last`."""
    rows, px = [], 100.0
    for d in pd.bdate_range("2023-03-01", periods=n):
        times = pd.date_range(d + pd.Timedelta(hours=9, minutes=30), periods=26, freq="15min", tz="America/New_York")
        path = last if (last is not None and d == pd.bdate_range("2023-03-01", periods=n)[-1]) else [0.0] * 26
        for k, t in enumerate(times):
            c = px + path[k]
            rows.append((t.tz_convert("UTC"), c - 0.05, c + 0.3, c - 0.3, c, 1000.0))
        px += drift
    return pd.DataFrame(rows, columns=["t", "Open", "High", "Low", "Close", "Volume"]).set_index("t")


def _drive(sign=1):
    # opening range 09:30-10:00 flat, then the 10:15 bar (index 3) closes 1.0 beyond it and the day runs on
    return [0, 0, 0, sign * 1.0] + [sign * (1.0 + 0.2 * k) for k in range(1, 23)]


def test_opening_drive_long_in_up_trend_with_wide_stop():
    df = _days(last=_drive(1))
    od = [o for o in orders(df, CFG) if o["side"] == 1][-1]
    i = od["i"]
    et = df.index[i].tz_convert("America/New_York")
    assert (et.hour, et.minute) == (10, 15) and od["type"] == "market"
    assert df["Close"].iloc[i] - od["stop"] >= 0.3 * 0.6 - 1e-9  # >= 0.3 daily ATR (daily range 0.6 + 0.5 drift)
    assert set(od["flags"]) == {"rvol_open", "compression", "wide_or"} and od["trail_px"] > 0


def test_no_long_in_down_trend_and_mirror_gives_short():
    df = _days(drift=-0.5, last=_drive(-1))
    os_ = orders(df, CFG)
    assert not [o for o in os_ if o["side"] == 1 and o["i"] >= len(df) - 26]
    sh = [o for o in os_ if o["side"] == -1][-1]
    assert sh["stop"] > df["Close"].iloc[sh["i"]]


def test_no_lookahead_later_bars_do_not_change_the_signal():
    df = _days(last=_drive(1))
    a = [o for o in orders(df, CFG) if o["side"] == 1][-1]
    df2 = df.copy()
    df2.iloc[a["i"] + 1:, df2.columns.get_loc("Close")] -= 5.0
    b = [o for o in orders(df2, CFG) if o["side"] == 1 and o["i"] == a["i"]]
    assert b and b[0]["stop"] == a["stop"]


def _bars(closes):
    idx = pd.date_range("2023-03-01 14:30", periods=len(closes), freq="15min", tz="UTC")
    c = np.array(closes, float)
    return pd.DataFrame({"Open": c, "High": c + 0.1, "Low": c - 0.1, "Close": c, "Volume": 1.0}, index=idx)


def test_cut_exits_at_second_bar_close_when_not_in_profit():
    df = _bars([100, 100, 99.8, 99.7, 99.5, 99.5])
    od = {"i": 0, "type": "market", "valid_until": 1, "side": 1, "stop": 98.0, "exit_by": 5, "max_bars": None, "cut_bars": 2}
    t = run_orders(df, [od], [{"r": 1, "size": 1.0}])[0]
    assert t["exit_reason"] == "cut" and t["exit_i"] == 2 and abs(t["gross_r"] - (99.8 - 100) / 2.0) < 1e-9


def test_cut_does_not_fire_when_in_profit():
    df = _bars([100, 100, 100.5, 100.8, 102.5, 102.5])
    od = {"i": 0, "type": "market", "valid_until": 1, "side": 1, "stop": 98.0, "exit_by": 5, "max_bars": None, "cut_bars": 2}
    t = run_orders(df, [od], [{"r": 1, "size": 1.0}])[0]
    assert t["exit_reason"] == "tp1" and t["gross_r"] >= 1.0  # gapped through the target: filled at the open


def test_trail_locks_in_the_move():
    df = _bars([100, 100, 101, 102, 103, 102.2, 101, 101])
    od = {"i": 0, "type": "market", "valid_until": 1, "side": 1, "stop": 99.0, "exit_by": 7, "max_bars": None, "trail": 0.5}
    t = run_orders(df, [od], [])[0]
    assert t["exit_reason"] == "stop" and t["gross_r"] > 2.0  # stopped near 103.1 - 0.5, not at the original 99
