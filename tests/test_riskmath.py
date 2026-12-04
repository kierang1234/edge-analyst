"""Ported TradingAgents maths (riskmath, valuation_dcf, polymarket parsing): no network."""
import math

import numpy as np
import pandas as pd

from quantscreen import riskmath as rm
from quantscreen import valuation_dcf as v
from quantscreen.altdata import polymarket as pm


def _walk(seed, n=300, vol=0.01, start=100.0):
    r = np.random.default_rng(seed).normal(0.0003, vol, n)
    return pd.Series(start * np.cumprod(1 + r), index=pd.bdate_range("2025-01-01", periods=n))


def test_risk_of_basics():
    s = _walk(1)
    r = rm.risk_of(s, "X")
    daily = s.pct_change().dropna()
    assert r["returns"] == len(s) - 1
    assert abs(r["volatility_pct"] - daily.std() * math.sqrt(252) * 100) < 0.01
    assert r["max_drawdown"]["depth_pct"] < 0
    assert r["var_95_1d_pct"] > 0 and r["shortfall_95_1d_pct"] >= r["var_95_1d_pct"]
    assert "error" in rm.risk_of(pd.Series([1.0]), "one")


def test_correlation_and_beta():
    a = _walk(2)
    b = a * 2  # same returns
    c = rm.correlate({"a": a, "b": b})
    assert c["matrix"][0][1] == 1.0
    rel = rm.relative_of(a, a, "a", "a2")
    assert abs(rel["beta"] - 1) < 1e-9


def test_project_capped_sums_and_caps():
    w = rm.project_capped([0.9, 0.5, -0.2, 0.1], 0.4)
    assert abs(w.sum() - 1) < 1e-9 and w.max() <= 0.4 + 1e-12 and w.min() >= 0


def test_min_variance_two_assets_closed_form():
    s1, s2, rho = 0.1, 0.2, 0.3
    sig = np.array([[s1 ** 2, rho * s1 * s2], [rho * s1 * s2, s2 ** 2]])
    w = rm.min_variance(sig)
    w1 = (s2 ** 2 - rho * s1 * s2) / (s1 ** 2 + s2 ** 2 - 2 * rho * s1 * s2)
    assert abs(w[0] - w1) < 1e-6


def test_risk_parity_equal_shares():
    sig = np.diag([0.01, 0.04, 0.09])
    w = rm.risk_parity(sig)
    sh = rm.variance_shares(sig, w)
    assert np.allclose(sh, 1 / 3, atol=1e-8)
    assert w[0] > w[1] > w[2]  # inverse volatility for uncorrelated


def test_allocations_and_ledoit_wolf():
    out = rm.allocations({"a": _walk(3), "b": _walk(4, vol=0.02), "c": _walk(5)}, cap=0.6)
    assert abs(sum(out["min_variance"]["weights"].values()) - 1) < 1e-3
    assert 0 <= out["shrinkage"] <= 1


def test_combined_trade_risk_same_and_hedge():
    a = _walk(6)
    closes = {"US100": a, "US500": a * 0.5}  # perfectly correlated
    same = rm.combined_trade_risk([{"label": "BUY US100", "market": "US100", "side": 1, "risk_eur": 10},
                                   {"label": "BUY US500", "market": "US500", "side": 1, "risk_eur": 10}], closes)
    assert same["total_at_stops_eur"] == 20 and abs(same["adjusted_eur"] - 20) < 1e-6
    assert same["pairs"][0]["acts_as"].startswith("one bigger")
    hedge = rm.combined_trade_risk([{"label": "BUY US100", "market": "US100", "side": 1, "risk_eur": 10},
                                    {"label": "SELL US500", "market": "US500", "side": -1, "risk_eur": 10}], closes)
    assert hedge["adjusted_eur"] < 1e-6 and hedge["pairs"][0]["acts_as"].startswith("a hedge")
    assert rm.combined_trade_risk([], closes) == {"trades": 0}


def test_wacc_and_dcf():
    w = v.wacc_of(4, 1.2, 5, 6, 25, 800, 200)
    assert abs(w["wacc_pct"] - (0.8 * 10 + 0.2 * 4.5)) < 1e-9
    d = v.dcf_of(2, 10, 50, flows=[100, 100, 100], shares=10, market_cap=1000)
    pv = sum(100 / 1.1 ** k for k in (1, 2, 3))
    tv = 100 * 1.02 / 0.08
    assert d["enterprise_value"] == round(pv + tv / 1.1 ** 3)
    assert d["equity_value"] == round(pv + tv / 1.1 ** 3 - 50)
    assert d["terminal_share_pct"] > 75 and d["notes"]
    assert "error" in v.dcf_of(10, 9, 0, flows=[1])  # growth above discount
    assert "error" in v.dcf_of(2, 0.09, 0, flows=[1])  # rates in percent
    grown = v.dcf_of(2, 10, 0, base=100, stages=[{"years": 2, "growth_pct": 10}])
    assert [f["flow"] for f in grown["flows"]] == [110, 121]


def test_polymarket_parse_and_odds():
    now = pd.Timestamp("2026-12-04", tz="UTC")
    body = {"events": [{"slug": "fed-dec", "markets": [
        {"question": "Fed cuts in December?", "outcomes": '["Yes","No"]', "outcomePrices": '["0.72","0.28"]', "volumeNum": 1e6,
         "endDate": "2026-12-17T00:00:00Z", "active": True, "closed": False},
        {"question": "Old", "outcomes": '["Yes","No"]', "outcomePrices": '["1","0"]', "endDate": "2026-11-01T00:00:00Z"},
        {"question": "Bad", "outcomes": '["Yes"]', "outcomePrices": '["0.5","0.5"]', "endDate": "2026-12-30T00:00:00Z"}]}]}
    got = pm.parse(body, now)
    assert len(got["open"]) == 1 and got["dropped"] == 1
    assert got["open"][0]["url"] == "https://polymarket.com/event/fed-dec"
    assert pm.odds_text(0.72) == "72%" and pm.odds_text(0.004) == "0.4%" and pm.odds_text(0.996) == "99.6%"


def test_tracking_warning_lines():
    from quantscreen import riskboard as rb
    a = _walk(7)
    df = pd.DataFrame({"US100": a, "US500": a * 0.5})
    assert "one bigger position" in rb.warning_lines("US100", 1, [{"label": "BUY US500", "market": "US500", "side": 1}], df)[0]
    assert rb.warning_lines("US100", 1, [], df) == []
