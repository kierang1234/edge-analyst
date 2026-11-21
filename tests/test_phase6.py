"""Phase 6: armed plans become settle-able paper cards; demotion at the backtest's 5th percentile. No network."""
import json

import pandas as pd

from quantscreen.edge import tracker as tk


def test_armed_card_is_settleable_and_rejects_nonsense():
    card = {"ticker": "QQQ", "as_of_utc": "2026-11-20T15:00:00+00:00", "volatility": {"atr": 1.0}}
    a = {"setup_id": "opening_range_breakout", "side": "long", "entry": 101.0, "stop": 99.0, "target_1": 105.0, "entry_type": "stop"}
    c = tk.armed_card(card, a)
    assert c["entry"]["type"] == "stop" and c["stop"]["price"] == 99.0 and c["targets"][0]["price"] == 105.0
    assert tk.armed_card(card, {**a, "target_1": 98.0}) is None  # target on the wrong side
    assert tk.armed_card(card, {**a, "stop": 101.0}) is None      # zero risk


def test_armed_card_settles_with_the_replay_simulator():
    from quantscreen.edge.replay import simulate
    idx = pd.date_range("2026-11-20 15:15", periods=6, freq="15min", tz="UTC")
    after = pd.DataFrame({"Open": [100, 100.5, 101.5, 103, 104.5, 105], "High": [100.6, 101.6, 103.2, 104.8, 105.5, 105.2],
                          "Low": [99.8, 100.3, 101.2, 102.8, 104.2, 104.8], "Close": [100.5, 101.5, 103, 104.5, 105, 105]}, index=idx)
    card = tk.armed_card({"ticker": "QQQ", "as_of_utc": str(idx[0]), "volatility": {"atr": 0.0}},
                         {"setup_id": "x", "side": "long", "entry": 101.0, "stop": 99.0, "target_1": 105.0})
    card["time_stop_utc"] = "2026-11-20T20:45:00+00:00"
    res = simulate(card, after, "QQQ", __import__("quantscreen.engine.decision", fromlist=["load_params"]).load_params(),
                   fills={"market_delay_bars": 1, "stop_slippage_atr": 0.0})
    assert res["filled"] and res["exit_reason"] == "target 2" and res["gross_r"] > 1.9


def test_demotion_below_the_backtest_5th_percentile(tmp_path, monkeypatch):
    f = tmp_path / "demote.json"
    f.write_text(json.dumps({"setups": {"orb": {"p5_30": -0.2}}}))
    monkeypatch.setattr(tk, "THRESHOLDS", f)
    rows = [{"id": str(i), "created_utc": i, "symbol": "QQQ", "action": "WAIT", "setup_id": "orb", "side": "long", "conviction": "C",
             "source": "s", "net_r": -0.1 if i % 2 else -0.35, "paper": True} for i in range(30)]
    monkeypatch.setattr(tk, "_settled", lambda: pd.DataFrame(rows))
    tk._LIVE.update(t=0.0, data={})
    e = tk.live_edge(ttl_s=0)["orb"]
    assert e["status"] == "avoid" and "5th percentile" in e["why"] and e["demote_below"] == -0.2
