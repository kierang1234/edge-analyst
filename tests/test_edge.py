"""Phase 3: the backtester itself. A planted pattern gives exactly the expected trade and P&L; costs change results by
the expected amount; shuffled returns show about zero expectancy; metrics compute what they say (no network)."""
import numpy as np
import pandas as pd
import pytest

from quantscreen.edge import metrics as m
from quantscreen.edge.replay import simulate
from quantscreen.engine.decision import load_params

P = load_params()
ET = "America/New_York"


def bars(rows, start="2026-11-02 14:30"):
    idx = pd.date_range(pd.Timestamp(start, tz="UTC"), periods=len(rows), freq="15min")
    return pd.DataFrame(rows, columns=["Open", "High", "Low", "Close"], index=idx).assign(Volume=1000.0)


def card(side="long", etype="stop", entry=101.0, stop=99.0, t1=104.0, t2=107.0, ts="2026-11-02 20:45"):
    return {"side": side, "entry": {"type": etype, "price": entry, "zone": [entry, entry]}, "stop": {"price": stop},
            "targets": [{"price": t1}, {"price": t2}], "time_stop_utc": pd.Timestamp(ts, tz="UTC").isoformat()}


def no_cost(monkeypatch):
    import quantscreen.edge.replay as rp
    monkeypatch.setattr(rp, "round_trip", lambda s, px: 0.0)


def test_planted_breakout_gives_the_exact_trade(monkeypatch):
    no_cost(monkeypatch)
    after = bars([(100, 100.5, 99.8, 100.2),      # no fill
                  (100.2, 101.5, 100.1, 101.4),   # stop entry at 101
                  (101.4, 104.5, 101.2, 104.2),   # T1 104: half off (+1.5R), stop to breakeven
                  (104.2, 107.5, 104.0, 107.1)])  # T2 107: rest off (+3R)
    r = simulate(card(), after, "QQQ", P)
    assert r["filled"] and r["fill"] == 101.0
    assert r["gross_r"] == pytest.approx(0.5 * 1.5 + 0.5 * 3.0)
    assert r["net_r"] == pytest.approx(r["gross_r"]) and r["hold_bars"] == 3


def test_stop_first_when_a_bar_touches_both(monkeypatch):
    no_cost(monkeypatch)
    after = bars([(101.2, 101.5, 101.0, 101.3), (101.3, 104.5, 98.5, 102.0)])
    r = simulate(card(etype="market", entry=101.2, stop=99.0), after, "QQQ", P)
    assert r["gross_r"] == pytest.approx(-1.0)


def test_gap_through_the_stop_fills_at_the_open(monkeypatch):
    no_cost(monkeypatch)
    after = bars([(101.0, 101.2, 100.8, 101.0), (97.0, 97.5, 96.5, 97.2)])
    r = simulate(card(etype="market", entry=101.0, stop=99.0), after, "QQQ", P)
    assert r["gross_r"] == pytest.approx((97.0 - 101.0) / 2.0)


def test_unfilled_stop_entry_expires():
    after = bars([(100, 100.5, 99.8, 100.2)] * 4)
    assert simulate(card(), after, "QQQ", P) == {"filled": False}


def test_time_stop_exits_at_the_next_bars_open(monkeypatch):
    no_cost(monkeypatch)
    after = bars([(101.0, 101.5, 100.9, 101.2), (101.2, 101.6, 101.0, 101.5), (101.8, 102.0, 101.7, 101.9)])
    r = simulate(card(etype="market", entry=101.0, stop=99.0, ts="2026-11-02 15:00"), after, "QQQ", P)
    assert r["gross_r"] == pytest.approx((101.8 - 101.0) / 2.0)


def test_costs_change_r_by_cost_over_risk(monkeypatch):
    import quantscreen.edge.replay as rp
    after = bars([(101.0, 101.2, 100.9, 101.0), (101.0, 104.5, 100.9, 104.2), (104.2, 107.5, 104.0, 107.1)])
    monkeypatch.setattr(rp, "round_trip", lambda s, px: 0.0)
    free = simulate(card(etype="market", entry=101.0), after, "QQQ", P)
    monkeypatch.setattr(rp, "round_trip", lambda s, px: 0.5)
    paid = simulate(card(etype="market", entry=101.0), after, "QQQ", P)
    assert free["net_r"] - paid["net_r"] == pytest.approx(0.5 / 2.0)


def test_shuffled_returns_have_about_zero_expectancy(monkeypatch):
    """Random-walk prices with symmetric stops and targets: the simulator mustn't manufacture an edge."""
    no_cost(monkeypatch)
    rng = np.random.default_rng(0)
    rs = []
    for k in range(400):
        steps = rng.permutation(np.r_[np.full(40, 0.25), np.full(40, -0.25)])
        c = 100 + np.cumsum(steps)
        o = np.r_[100, c[:-1]]
        after = bars(np.c_[o, np.maximum(o, c), np.minimum(o, c), c])
        side = "long" if k % 2 else "short"
        sg = 1 if side == "long" else -1
        r = simulate(card(side=side, etype="market", entry=100, stop=100 - sg * 1.0, t1=100 + sg * 1.0, t2=100 + sg * 1.0,
                          ts="2026-11-03 20:45"), after, "QQQ", P)
        rs.append(r["net_r"])
    assert abs(np.mean(rs)) < 0.12


def test_stats_bootstrap_and_monte_carlo():
    s = m.stats([1, -1, 2, -1, -1, 3])
    assert s["n"] == 6 and s["expectancy_r"] == pytest.approx(0.5) and s["longest_losing_streak"] == 2
    assert s["profit_factor"] == pytest.approx(2.0) and s["max_drawdown_r"] == pytest.approx(2.0)
    t = pd.DataFrame({"net_r": np.r_[np.full(50, 1.0), np.full(50, -0.5)],
                      "fill_utc": pd.date_range("2026-01-01", periods=100, freq="D", tz="UTC").astype(str)})
    lo, hi = m.bootstrap_ci(t)
    assert lo < 0.25 < hi
    mc = m.monte_carlo(t["net_r"], 0.5, runs=500)
    assert mc["max_drawdown_r"]["p5"] <= mc["max_drawdown_r"]["p95"]


def test_calibration_flags_grades_that_dont_separate():
    t = pd.DataFrame({"conviction": ["A"] * 40 + ["B"] * 40, "net_r": [-0.5] * 40 + [1.0] * 40,
                      "fill_utc": pd.date_range("2026-01-01", periods=80, freq="D", tz="UTC").astype(str)})
    c = m.calibration(t)
    assert c["monotonic"] is False   # B beat A: the grading doesn't separate outcomes


def test_edge_table_statuses():
    good = pd.DataFrame({"setup_id": "x", "counter_trend": False, "net_r": np.r_[np.full(80, 1.0), np.full(70, -0.5)],
                         "fill_utc": pd.date_range("2026-01-01", periods=150, freq="D", tz="UTC").astype(str)})
    assert m.edge_table(good, "r1")["x"]["status"] == "proven"
    bad = good.assign(net_r=-good["net_r"])
    assert m.edge_table(bad, "r1")["x"]["status"] == "avoid"
    few = good.iloc[:20]
    assert m.edge_table(few, "r1")["x"]["status"] == "too few trades"
