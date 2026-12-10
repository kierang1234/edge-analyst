import numpy as np
import pandas as pd

from quantscreen.book import working as W


def _plans(n, r, source="paper", setup="fwd.S1.stocks", side="long", day0=0):
    t0 = int(pd.Timestamp("2026-12-01 15:00", tz="UTC").timestamp())
    return [{"source": source, "setup_id": setup, "direction": side, "entry_type": "limit", "market": "QQQ", "status": "settled",
             "triggered": 1, "realised_r": r[i], "created_utc": t0 + 86400 * (i + day0), "trigger_utc": t0 + 86400 * (i + day0),
             "exit_utc": t0 + 86400 * (i + day0) + 600, "settled_utc": None} for i in range(n)]


def test_labels_and_your_trades_apart():
    rng = np.random.default_rng(0)
    plans = (_plans(60, list(1.0 + rng.normal(0, 0.1, 60)), setup="fwd.GOOD.x")
             + _plans(60, list(-1.0 + rng.normal(0, 0.1, 60)), setup="live.BAD", side="short")
             + _plans(10, [1.0] * 10, setup="rb.FEW") + _plans(5, [3.0] * 5, source="manual", setup="engine.x"))
    d = W.build(plans, now=pd.Timestamp("2027-03-01", tz="UTC"))
    st = {x["group"]: x for x in d["groups"]["strategy"]}
    assert st["fwd.GOOD.x"]["label"] == "WORKING" and st["live.BAD"]["label"] == "NOT WORKING"
    assert st["rb.FEW"]["label"] == "TOO FEW TO JUDGE"
    assert d["total"]["n"] == 130 and d["your_trades"]["n"] == 5  # the user's own trades are never in the system's figures
    assert any(x["group"] == "fwd.GOOD.x" for x in d["working"])
    assert W.history_row(d)["working"]


def test_open_and_unfilled_trades_are_left_out():
    p = _plans(3, [1.0, 1.0, 1.0])
    p[0]["status"] = "open"
    p[1]["triggered"] = 0
    assert W.build(p)["total"]["n"] == 1


def test_ny_slots():
    assert W.ny_slot(int(pd.Timestamp("2026-12-10 14:45", tz="UTC").timestamp())).startswith("US open")
    assert W.ny_slot(int(pd.Timestamp("2026-12-12 14:45", tz="UTC").timestamp())) == "weekend"
