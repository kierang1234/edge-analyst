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
PERFECT = {"market_delay_bars": 0, "stop_slippage_atr": 0.0}  # the arithmetic tests below use a perfect fill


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
    r = simulate(card(), after, "QQQ", P, fills=PERFECT)
    assert r["filled"] and r["fill"] == 101.0
    assert r["gross_r"] == pytest.approx(0.5 * 1.5 + 0.5 * 3.0)
    assert r["net_r"] == pytest.approx(r["gross_r"]) and r["hold_bars"] == 3


def test_stop_first_when_a_bar_touches_both(monkeypatch):
    no_cost(monkeypatch)
    after = bars([(101.2, 101.5, 101.0, 101.3), (101.3, 104.5, 98.5, 102.0)])
    r = simulate(card(etype="market", entry=101.2, stop=99.0), after, "QQQ", P, fills=PERFECT)
    assert r["gross_r"] == pytest.approx(-1.0)


def test_gap_through_the_stop_fills_at_the_open(monkeypatch):
    no_cost(monkeypatch)
    after = bars([(101.0, 101.2, 100.8, 101.0), (97.0, 97.5, 96.5, 97.2)])
    r = simulate(card(etype="market", entry=101.0, stop=99.0), after, "QQQ", P, fills=PERFECT)
    assert r["gross_r"] == pytest.approx((97.0 - 101.0) / 2.0)


def test_unfilled_stop_entry_expires():
    after = bars([(100, 100.5, 99.8, 100.2)] * 4)
    assert simulate(card(), after, "QQQ", P, fills=PERFECT) == {"filled": False}


def test_time_stop_exits_at_the_next_bars_open(monkeypatch):
    no_cost(monkeypatch)
    after = bars([(101.0, 101.5, 100.9, 101.2), (101.2, 101.6, 101.0, 101.5), (101.8, 102.0, 101.7, 101.9)])
    r = simulate(card(etype="market", entry=101.0, stop=99.0, ts="2026-11-02 15:00"), after, "QQQ", P, fills=PERFECT)
    assert r["gross_r"] == pytest.approx((101.8 - 101.0) / 2.0)


def test_costs_change_r_by_cost_over_risk(monkeypatch):
    import quantscreen.edge.replay as rp
    after = bars([(101.0, 101.2, 100.9, 101.0), (101.0, 104.5, 100.9, 104.2), (104.2, 107.5, 104.0, 107.1)])
    monkeypatch.setattr(rp, "round_trip", lambda s, px: 0.0)
    free = simulate(card(etype="market", entry=101.0), after, "QQQ", P, fills=PERFECT)
    monkeypatch.setattr(rp, "round_trip", lambda s, px: 0.5)
    paid = simulate(card(etype="market", entry=101.0), after, "QQQ", P, fills=PERFECT)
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


# ---- Phase 1 (v2 upgrade): realistic retail fills and financing
def test_market_entry_fills_one_bar_late(monkeypatch):
    no_cost(monkeypatch)
    after = bars([(101.0, 101.3, 100.9, 101.2), (101.4, 101.6, 101.3, 101.5), (101.5, 104.5, 101.4, 104.2), (104.2, 107.5, 104.0, 107.1)])
    late = simulate(card(etype="market", entry=101.0, stop=99.0), after, "QQQ", P, fills={"market_delay_bars": 1, "stop_slippage_atr": 0.0})
    assert late["fill"] == 101.4 and late["fill_delay_bars"] == 1
    assert late["gross_r"] == pytest.approx(0.5 * (104 - 101.4) / 2.4 + 0.5 * (107 - 101.4) / 2.4)


def test_no_trade_when_price_runs_past_the_stop_while_reacting(monkeypatch):
    no_cost(monkeypatch)
    after = bars([(101.0, 101.1, 98.8, 99.2), (99.2, 99.5, 98.0, 98.5)])
    r = simulate(card(etype="market", entry=101.0, stop=99.0), after, "QQQ", P, fills={"market_delay_bars": 1, "stop_slippage_atr": 0.0})
    assert not r["filled"] and "before a delayed market fill" in r["why"]


def test_stop_orders_slip(monkeypatch):
    no_cost(monkeypatch)
    after = bars([(100.2, 101.5, 100.1, 101.4), (101.4, 101.5, 98.0, 98.5)])
    c = {**card(), "volatility": {"atr": 2.0}}
    r = simulate(c, after, "QQQ", P, fills={"market_delay_bars": 0, "stop_slippage_atr": 0.05})
    assert r["fill"] == pytest.approx(101.1)  # stop entry 101 + 0.1
    assert r["gross_r"] == pytest.approx((98.9 - 101.1) / (101.1 - 99.0))  # stop 99 - 0.1


def test_overnight_financing_estimate_for_cfds(monkeypatch):
    no_cost(monkeypatch)
    import quantscreen.edge.replay as rp
    monkeypatch.setattr(rp, "overnight", lambda *a, **k: None)  # nothing in data/costs.csv
    idx = pd.DatetimeIndex([pd.Timestamp("2026-11-02 15:00", tz="UTC"), pd.Timestamp("2026-11-03 15:00", tz="UTC")])
    after = pd.DataFrame({"Open": [100.0, 100.0], "High": [100.5, 100.5], "Low": [99.5, 99.5], "Close": [100.0, 100.0], "Volume": 1.0}, index=idx)
    c = card(etype="market", entry=100.0, stop=98.0, t1=110, t2=120, ts="2026-11-05 20:00")
    r = simulate(c, after, "US100", P, fills=PERFECT, financing={"benchmark_pct_yr": 4.0, "markup_pct_yr": 2.5})
    assert r["financing_r"] == pytest.approx(100 * 0.065 / 365 / 2.0)  # one night, long pays benchmark + markup


def test_objective_is_r_per_month_with_constraints():
    from quantscreen.edge.objective import evaluate, score
    rng = np.random.default_rng(2)
    days = pd.bdate_range("2025-01-02", periods=240, tz="UTC")
    good = pd.DataFrame({"net_r": rng.choice([2.0, -1.0], 240, p=[0.45, 0.55]), "fill_utc": days.astype(str)})
    ev = evaluate(good, "2025-01-01", "2025-12-31")
    assert ev["n"] == 240 and ev["trades_per_month"] == pytest.approx(240 / ev["months"], rel=1e-2)
    assert ev["r_per_month"] == pytest.approx(ev["expectancy_r"] * ev["trades_per_month"], rel=1e-2)
    assert "win_rate_reported_not_optimised" in ev
    few = evaluate(good.iloc[:50], "2025-01-01", "2025-12-31")
    assert not few["meets"] and score(few) == float("-inf") and any("needs 100" in x for x in few["why_not"])


def test_no_fill_at_the_time_stop(monkeypatch):
    """20 Nov 2026: a 15:30 ET signal plus the one-bar delay filled on the 15:45 time-stop bar and was held to the next open."""
    no_cost(monkeypatch)
    after = bars([(101.0, 101.2, 100.9, 101.1), (101.1, 101.3, 101.0, 101.2), (103.0, 103.5, 102.8, 103.2)], start="2026-11-02 20:15")
    r = simulate(card(etype="market", entry=101.0, stop=99.0, ts="2026-11-02 20:30"), after, "QQQ", P,
                 fills={"market_delay_bars": 1, "stop_slippage_atr": 0.0})
    assert not r["filled"] and "time stop" in r["why"]


# ---- Phase 2: exit re-player
def _path(rows, ts_i=99, side=1, fill=101.0, stop=99.0, t1=104.0, t2=107.0, atr=1.0):
    a = np.array(rows, float)
    return {"side": side, "fill": fill, "stop": stop, "t1": t1, "t2": t2, "risk": abs(fill - stop), "cost_pts": 0.0, "fin_pts": 0.0,
            "atr": atr, "slip": 0.0, "o": a[:, 0], "h": a[:, 1], "l": a[:, 2], "c": a[:, 3], "ts_i": ts_i}


def test_exit_replayer_matches_the_simulator_rules():
    from quantscreen.edge.exits import sim
    x = _path([(101.0, 101.5, 100.8, 101.4), (101.4, 104.5, 101.2, 104.2), (104.2, 107.5, 104.0, 107.1)])
    assert sim(x) == pytest.approx(0.5 * 1.5 + 0.5 * 3.0)            # half at T1, rest at T2
    assert sim(x, manage="t1") == pytest.approx(1.5)
    assert sim(x, manage="t2") == pytest.approx(3.0)
    assert sim(x, stop_k=0.5) == pytest.approx(2 * (0.5 * 1.5 + 0.5 * 3.0))  # same prices, half the risk
    assert sim(x, time_n=1) == pytest.approx((101.4 - 101.0) / 2.0)   # out at the open of the bar after the fill bar
    both = _path([(101.0, 104.5, 98.5, 100.0)])                       # touches stop and T1: stop first
    assert sim(both) == pytest.approx(-1.0)


def test_trailing_stop_is_set_at_the_close_not_inside_the_bar():
    from quantscreen.edge.exits import sim
    # bar 1 reaches +1.5R (high 104) and closes; the trail (1 ATR) is 103 from bar 2 on; bar 2 dips to 102.9: out at 103
    x = _path([(101.0, 101.5, 100.8, 101.4), (101.4, 104.0, 101.3, 103.8), (103.8, 103.9, 102.9, 103.0)], t1=110, t2=120)
    assert sim(x, manage="trail1") == pytest.approx((103.0 - 101.0) / 2.0)


def test_one_target_card_settles(monkeypatch):
    """Invest cards carry a single target (the tracker crashed on two NVDA invest cards from 20 Nov 2026): it settles at that
    target, the same as T1 = T2."""
    no_cost(monkeypatch)
    after = bars([(101.0, 101.2, 100.9, 101.0), (101.0, 104.5, 100.9, 104.2)])
    one = card(etype="market", entry=101.0, stop=99.0)
    one["targets"] = one["targets"][:1]
    r = simulate(one, after, "QQQ", P, fills=PERFECT)
    two = simulate(card(etype="market", entry=101.0, stop=99.0, t2=104.0), after, "QQQ", P, fills=PERFECT)
    assert r["filled"] and r["gross_r"] == pytest.approx(1.5) and r == two
