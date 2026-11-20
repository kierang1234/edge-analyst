"""The 20 Nov 2026 live review (QQQ 628.94, VIX 28): one answer, setup state, room to target, structural flips,
grouped confluences, missing data as UNKNOWN. No network."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from test_engine import P, dc, planted_vwap_reclaim, rth_15m, snap_for  # noqa: E402

from quantscreen.engine import setups as su  # noqa: E402


def _bars(rows, start="2026-11-20 10:00", tz="America/New_York"):
    idx = pd.date_range(start, periods=len(rows), freq="15min", tz=tz)
    return pd.DataFrame(rows, columns=["Open", "High", "Low", "Close"], index=idx).assign(Volume=1000.0)


def test_follow_states():
    short = {"side": -1, "entry": 100.0, "stop": 102.0, "entry_type": "market"}
    assert su.follow(short, _bars([(100, 100.5, 99, 99.2), (99.2, 99.8, 98.5, 98.8)]), 96.0, 2)[0] == "in-play"
    assert su.follow(short, _bars([(100, 102.1, 99, 101)]), 96.0, 2) == ("expired", "stopped out")
    assert su.follow(short, _bars([(100, 100.5, 95.9, 96.5)]), 96.0, 2) == ("expired", "target 1 already reached")
    stop_long = {"side": 1, "entry": 101.0, "stop": 99.0, "entry_type": "stop"}
    assert su.follow(stop_long, _bars([(100, 100.5, 99.5, 100.2)]), 104.0, 2)[0] == "armed"
    assert su.follow(stop_long, _bars([(100, 100.5, 99.5, 100.2)] * 2), 104.0, 2) == ("expired", "the entry never triggered")
    # a bar touching both the stop and the target counts as stopped (stop first)
    assert su.follow(short, _bars([(100, 102.5, 95, 97)]), 96.0, 2)[1] == "stopped out"


def test_reentry_at_market_near_entry_else_on_a_retest():
    c = {"id": "opening_range_breakout", "name": "Opening range breakout", "side": -1, "entry": 633.0, "stop": 637.6,
         "entry_type": "market", "zone": [632.9, 633.0]}
    near = su.reentry(c, 632.2, 2.0)
    assert near["entry_type"] == "market" and near["reentry"] and abs(near["risk"] - (637.6 - 632.2)) < 1e-9
    far = su.reentry(c, 628.9, 2.0)  # 4 points past the entry: don't chase, wait for the retest
    assert far["entry_type"] == "limit" and far["entry"] == 633.0 and far["name"].endswith("(re-entry)")


def test_room_to_target():
    t = rth_15m(30, 100, 0.0, seed=3)
    prep = su.prepare(t, {"session": "us", "kind": "stock/etf"})
    d = t.resample("1D").agg({"Open": "first", "High": "max", "Low": "min", "Close": "last"}).dropna()
    r = dc._room(prep, d, float(t["Close"].iloc[-1]), 1)
    assert r is not None and r["left"] >= 0 and r["atr_d"] > 0
    today = prep["bars"].iloc[prep["first_today"]:]
    assert abs(r["done"] - (today["High"].max() - today["Low"].min())) < 1e-6


def test_card_states_flip_and_one_line_per_group():
    t, as_of = planted_vwap_reclaim()
    c = dc.decide(snap_for(t, as_of), P, edge={"setups": {}})
    assert c["setup_state"] in ("triggered", "in-play", None)
    assert isinstance(c["armed"], list) and isinstance(c["setups_recent"], list)
    for line in c["confluences"] + c["against"]:
        if "readings" in line:
            assert "one piece of information" in line
    assert len([x for x in c["confluences"] if "readings" in x]) <= 5  # at most one line per factor group
    t2 = rth_15m(70, 100, -0.02, seed=9)
    w = dc.decide(snap_for(t2, t2.index[-1] + pd.Timedelta(minutes=15)), P, edge={"setups": {}})
    if w.get("flip_condition") and w["setup"] is None:
        assert "round number" not in w["flip_condition"]
        assert "higher low" in w["flip_condition"] or "lower high" in w["flip_condition"] or "no structural level" in w["flip_condition"]


def test_flip_is_structural_not_a_round_number_next_to_price():
    t = rth_15m(30, 629, -0.01, seed=4)
    prep = su.prepare(t, {"session": "us", "kind": "stock/etf"})
    px = float(t["Close"].iloc[-1])
    lv = {"vwap": px + 0.3, "orl": px + 5, "orh": px + 9}  # VWAP is too close (< half an ATR) to count as a flip
    A = float(dc.ind.atr(t).iloc[-1])
    txt = dc._flip_structural(lv, prep, px, -1)
    assert "higher low" in txt
    if 0.3 < 0.5 * A:
        assert "VWAP" not in txt.split(";")[-1] or "shorts" in txt.split(";")[-1]


def test_dashboard_has_one_answer():
    from app.pack import subordinate_legacy
    card = {"action": "WAIT", "side": None, "plain_english": "No trade: no named setup.", "armed": [{"if": "x", "side": "long"}]}
    pack = {"plan": {"side": "short", "entry": 631.28}, "direction": "SHORT", "why": "old", "odds": {"n": 637}, "alt_plan": {},
            "decision": card, "broker_offset": 0.0, "bias": {}}
    subordinate_legacy(pack)
    assert pack["direction"] == "WAIT" and pack["plan"] is None and "odds" not in pack and "alt_plan" not in pack
    card2 = {"action": "SHORT", "side": "short", "plain_english": "Sell", "paper_only": False, "risk_points": 5.0, "setup": "ORB",
             "entry": {"type": "market", "price": 630.0, "zone": [629.9, 630.0]}, "stop": {"price": 635.0},
             "targets": [{"price": 620.0, "R": 1.9}, {"price": 615.0, "R": 2.9}]}
    pack2 = {"plan": {"side": "long"}, "direction": "LONG", "decision": card2, "broker_offset": 1.5, "bias": {}}
    subordinate_legacy(pack2)
    assert pack2["direction"] == "SHORT" and pack2["plan"]["side"] == "short" and pack2["plan"]["entry"] == 631.5  # aligned to T212


def test_bias_grid_counts_shared_readings_once():
    from app.pack import collapse_bias
    same = ["Price below 21-EMA", "MACD momentum negative", "RSI 28 (bear regime)"]
    b = {"alignment": "x.", "timeframes": [{"timeframe": tf, "reasons": same[:2] + [f"RSI {20 + i} (bear regime)"]} for i, tf in enumerate(("5m", "15m", "1H", "4H"))]
         + [{"timeframe": "Monthly", "reasons": ["Price above 21-EMA"]}]}
    collapse_bias(b)
    assert len(b["common"]) == 3 and b["timeframes"][-1]["reasons"] == ["Price above 21-EMA"]
    assert "one piece of information" in b["alignment"]


def test_missing_statements_are_unknown_not_fail():
    from quantscreen.quality import oglove
    yrs = pd.to_datetime(["2023-12-31", "2024-12-31", "2025-12-31"])
    cols = ["net_income", "fcf", "operating_cf", "total_assets", "receivables", "inventory", "revenue", "tax", "pretax_income",
            "unusual_items", "operating_income"]
    annual = pd.DataFrame(np.nan, index=yrs, columns=cols).assign(net_income=[10.0, 12.0, 14.0])
    q = pd.DataFrame(np.nan, index=pd.date_range("2025-03-31", periods=4, freq="QE"), columns=cols).assign(net_income=[3.0, 3.5, 3.5, 4.0])
    out = oglove(annual, q)
    assert out["verdict"] == "UNKNOWN" and not any(f[0] == "SEVERE" for f in out["flags"])


def test_measured_reach_caps_far_targets():
    from quantscreen.data.integrity import measured_reach
    rng = np.random.default_rng(1)
    px = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, 1500)))
    d = pd.DataFrame({"Close": px, "High": px * 1.005}, index=pd.date_range("2020-01-01", periods=1500, freq="B"))
    r = measured_reach(d)
    assert 0.02 < r < 0.4  # a 1%-a-day stock rarely gains 78% in 40 sessions
