"""X2501 state card: replays the frozen rule with the backtest engine; no look-ahead on the last bar."""
import json

import numpy as np
import pandas as pd

from quantscreen.book.breakout_hold import SPEC, state
from quantscreen.book.walkforward import base_cfg


def _bars(close):
    idx = pd.date_range("2024-01-01", periods=len(close), freq="B", tz="UTC")
    c = np.asarray(close, float)
    return pd.DataFrame({"Open": c, "High": c + 0.05, "Low": c - 0.05, "Close": c, "Volume": 1e6}, index=idx)


def _run(close):
    spec = json.loads(SPEC.read_text())
    cfg = base_cfg(spec)
    peers = pd.DataFrame({"DX-Y.NYB": pd.Series(100.0, index=_bars(close).index)})
    return state(_bars(close), spec, cfg, peers)


def test_breakout_on_last_close_is_a_buy_not_a_hold():
    flat = list(100 + np.sin(np.arange(299)) * 0.5)
    st = _run(flat + [110.0])
    assert st["action"] == "BUY" and st["breakout_above"] < 110 and st["stop_if_filled_at_close"] < 110


def test_open_position_is_held_with_a_trailing_stop_that_never_falls():
    up = list(100 + np.arange(300) * 0.2)
    st = _run(up)
    assert st["action"] == "HOLD"
    assert st["stop_next"] >= st["first_stop"]


def test_flat_market_is_out():
    st = _run(list(100 + np.sin(np.arange(300)) * 0.5))
    assert st["action"] in ("OUT", "SOLD")
