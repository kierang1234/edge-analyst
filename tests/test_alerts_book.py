"""Reviews of closed trades (quantscreen/alerts_book.py): stopped-then-recovered = stop too tight; left after the exit = exited early."""
import pandas as pd

from quantscreen import alerts_book as A


def _bars(highs_lows, start="2026-12-01 14:30"):
    idx = pd.date_range(start, periods=len(highs_lows), freq="15min", tz="UTC")
    return pd.DataFrame({"Open": [(h + l) / 2 for h, l in highs_lows], "High": [h for h, _ in highs_lows], "Low": [l for _, l in highs_lows],
                         "Close": [(h + l) / 2 for h, l in highs_lows]}, index=idx)


def test_stop_too_tight_found():
    bars = _bars([(100.2, 99.9), (100.0, 98.9), (101.5, 99.5), (102.5, 101.0)])  # long 100, stop 99: hit, then runs to +2.5R
    p = {"id": 1, "status": "settled", "triggered": 1, "direction": "long", "entry": 100.0, "fill_price": 100.0, "stop": 99.0, "tp1": 101.0,
         "tp2": 102.0, "realised_r": -1.0, "exit_reason": "stop", "market": "OIL", "setup_id": "alert.X", "source": "alert",
         "trigger_utc": int(bars.index[0].timestamp()), "exit_utc": int(bars.index[1].timestamp())}
    rv = A.review(p, bars)
    assert any(f.startswith("STOP TOO TIGHT") for f in rv["findings"])


def test_exited_early_found():
    bars = _bars([(100.3, 99.8), (101.2, 100.2), (103.0, 101.0)])  # out at +1R, then +3R
    p = {"id": 2, "status": "settled", "triggered": 1, "direction": "long", "entry": 100.0, "fill_price": 100.0, "stop": 99.0, "tp1": 101.0,
         "tp2": None, "realised_r": 1.0, "exit_reason": "tp1", "market": "OIL", "setup_id": "manual", "source": "manual",
         "trigger_utc": int(bars.index[0].timestamp()), "exit_utc": int(bars.index[1].timestamp())}
    rv = A.review(p, bars)
    assert any(f.startswith("EXITED EARLY") for f in rv["findings"]) and rv["best_exit_r"] >= 2.9
