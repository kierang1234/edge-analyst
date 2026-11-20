"""Phase 4: Decision Cards are logged once per bar, settled with the backtest's simulator, and a setup whose last 30
settled cards lost money is downgraded to AVOID (temporary SQLite journal, no network)."""
import json

import pandas as pd
import pytest

from quantscreen.edge import tracker as tk
from quantscreen.journal import Journal


@pytest.fixture
def jr(tmp_path, monkeypatch):
    j = Journal(tmp_path / "j.db")
    with j.conn() as c:
        c.execute(tk.SCHEMA)
    monkeypatch.setattr(tk, "_journal", lambda: j)
    monkeypatch.setattr(tk, "_LIVE", {"t": 0.0, "data": {}})
    return j


def card(at="2026-11-18T15:00:00+00:00", side="long", setup="vwap_reclaim"):
    return {"ticker": "QQQ", "mode": "trade", "as_of_utc": at, "action": "WAIT", "setup_id": setup, "side": side, "conviction": "C",
            "entry": {"type": "market", "price": 100.0, "zone": [100.0, 100.0]}, "stop": {"price": 99.0},
            "targets": [{"price": 102.0}, {"price": 103.0}], "time_stop_utc": "2026-11-18T20:45:00+00:00", "data": {"status": "live"}}


def test_log_is_idempotent_per_bar(jr):
    assert tk.log_card(card())
    tk.log_card(card(at="2026-11-18T15:07:00+00:00"))   # same 15m bar
    tk.log_card(card(at="2026-11-18T15:16:00+00:00"))   # next bar
    with jr.conn() as c:
        assert c.execute("SELECT COUNT(*) n FROM decision_cards").fetchone()["n"] == 2


def test_replay_cards_are_not_logged(jr):
    assert not tk.log_card({**card(), "data": {"status": "replay"}})


def test_settle_uses_the_simulator(jr, monkeypatch):
    tk.log_card(card())
    idx = pd.date_range("2026-11-18 15:00", periods=4, freq="15min", tz="UTC")
    bars = pd.DataFrame({"Open": [100, 100.5, 101.5, 102.5], "High": [100.6, 101.8, 102.6, 103.2], "Low": [99.8, 100.3, 101.2, 102.3],
                         "Close": [100.5, 101.5, 102.5, 103.0], "Volume": 1.0}, index=idx)
    monkeypatch.setattr(tk, "_bars_after", lambda s, since: bars)
    import quantscreen.edge.replay as rp
    monkeypatch.setattr(rp, "round_trip", lambda s, px: 0.0)
    import quantscreen.edge.objective as ob  # this test checks the settlement arithmetic with a perfect fill
    monkeypatch.setattr(ob, "load_objective", lambda: {"fills": {"market_delay_bars": 0, "stop_slippage_atr": 0.0}, "financing": {}})
    assert tk.settle() == 1
    with jr.conn() as c:
        row = c.execute("SELECT status, result FROM decision_cards").fetchone()
    assert row["status"] == "settled" and json.loads(row["result"])["net_r"] == pytest.approx(0.5 * 2 + 0.5 * 3)


def test_thirty_losing_cards_downgrade_the_setup(jr):
    with jr.conn() as c:
        for i in range(30):
            c.execute("INSERT INTO decision_cards (id, created_utc, symbol, mode, action, setup_id, side, conviction, source, card, status, result) "
                      "VALUES (?, ?, 'QQQ', 'trade', 'WAIT', 'vwap_reclaim', 'long', 'C', 'site', '{}', 'settled', ?)",
                      (f"x{i}", 1700000000 + i, json.dumps({"filled": True, "net_r": -0.4})))
    e = tk.live_edge(ttl_s=0)
    assert e["vwap_reclaim"]["status"] == "avoid" and e["vwap_reclaim"]["live_trades"] == 30
    from quantscreen.engine import decision as dc
    merged = dc.load_edge()
    assert dc.negative(dc.edge_for("vwap_reclaim", merged))
    sc = tk.scorecard()
    assert sc["setups"][0]["status"].startswith("downgraded")
