"""Strategy book: walk-forward picks use only earlier closed trades, filters read only data public before the signal, proof and
demotion thresholds, and the registered files pin their base rules. No network."""
import numpy as np
import pandas as pd

from quantscreen.book import filters as F
from quantscreen.book import proof as P
from quantscreen.book import walkforward as W


def _trades(rng, variants=("base", "market_trend"), start="2005-01-03", n=2000):
    days = pd.bdate_range(start, periods=n, tz="UTC")
    rows = []
    for v in variants:
        for d in days[::3]:
            rows.append({"variant": v, "symbol": "X", "side": "long", "signal_time": d, "exit_time": d + pd.Timedelta(days=5),
                         "net_r": rng.normal(0.2 if v == "market_trend" else 0.0, 1.0)})
    return pd.DataFrame(rows)


def test_fold_pick_ignores_trades_that_close_after_the_fold_starts():
    t = _trades(np.random.default_rng(1))
    fl = W.folds(False, t["signal_time"].min(), pd.Timestamp("2012-12-31", tz="UTC"))
    _, picks = W.walk(t, fl)
    later = t.copy()
    cut = fl[2][0]
    later.loc[later["exit_time"] >= cut, "net_r"] = -5.0  # rewrite the future
    _, picks2 = W.walk(later, fl)
    assert picks[:3] == picks2[:3]
    assert picks[0]["variant"] == "market_trend"


def test_a_fold_sits_out_when_no_variant_is_positive():
    rng = np.random.default_rng(2)
    t = _trades(rng)
    t["net_r"] = -abs(t["net_r"])
    rec, picks = W.walk(t, W.folds(False, t["signal_time"].min(), pd.Timestamp("2011-06-01", tz="UTC")))
    assert rec.empty and all(p["variant"] is None for p in picks)


def test_hourly_folds_start_six_months_in():
    fl = W.folds(True, pd.Timestamp("2023-12-26", tz="UTC"), pd.Timestamp("2026-11-21", tz="UTC"))
    assert fl[0][0] == pd.Timestamp("2024-07-01", tz="UTC") and fl[-1][1] == pd.Timestamp("2026-11-21", tz="UTC")


def _daily(days, close):
    idx = pd.DatetimeIndex(days, tz="UTC")
    return pd.DataFrame({"Open": close, "High": np.array(close) + 1, "Low": np.array(close) - 1, "Close": close, "Volume": 1e6}, index=idx)


def test_hourly_filters_use_the_previous_days_close_only():
    days = pd.bdate_range("2020-01-01", periods=260)
    spy = _daily(days, np.linspace(100, 200, 260))
    vix = _daily(days, [20.0] * 259 + [40.0])  # VIX jumps on the last day
    ctx = F.Context(spy, vix)
    last = np.array([pd.Timestamp(days[-1]).normalize().to_datetime64()])
    assert ctx.vix_below_25(last, strict=True)[0]        # hourly signal that day: yesterday's VIX (20)
    assert not ctx.vix_below_25(last, strict=False)[0]   # daily signal at that day's close: today's VIX (40)


def test_insider_filter_needs_a_filing_before_the_signal_day_within_90_days():
    ins = {"X": np.array([np.datetime64("2021-03-10"), np.datetime64("2021-06-01")])}
    idx = pd.DatetimeIndex(["2021-03-10", "2021-03-11", "2021-06-10", "2021-09-15"], tz="UTC")
    df = pd.DataFrame({"Open": 1.0, "High": 2.0, "Low": 0.5, "Close": 1.0, "Volume": 1.0}, index=idx)
    ctx = F.Context(_daily(pd.bdate_range("2020-01-01", periods=5), [1.0] * 5), _daily(pd.bdate_range("2020-01-01", periods=5), [10.0] * 5))
    m = F.masks(df, np.arange(4), ["insider_net_buy"], ctx, False, "X", ins)["insider_net_buy"]
    assert list(m) == [False, True, True, False]  # same-day filing doesn't count; 106 days later is too old


def test_proof_needs_100_trades_and_a_strict_interval_above_zero():
    rng = np.random.default_rng(3)
    days = pd.bdate_range("2015-01-01", periods=600, tz="UTC")
    fl = [(days[0], days[-1])]
    good = pd.DataFrame({"net_r": rng.normal(0.5, 1.0, 600), "signal_time": days, "side": "long"})
    assert P.judge(good, fl)["status"] == "proven"
    assert P.judge(good.head(60), fl)["status"] != "proven"
    flat = good.assign(net_r=rng.normal(0.0, 1.0, 600))
    assert P.judge(flat, fl)["status"] in ("watch", "against")
    c = P.with_random({**P.judge(good, fl), "random_pctl": 50.0})
    assert c["status"] == "watch"


def test_demotion_after_30_losing_live_results():
    assert P.demoted({"p5_r": -1.0}, [0.5] * 29) is None
    assert P.demoted({"p5_r": -1.0}, [-0.2] * 30)
    assert P.demoted({"p5_r": -1.0}, [0.3] * 30) is None


def test_book_files_pin_their_base_rules_and_menus_stay_small():
    book = W.load_book()
    assert [s["id"] for s in book] == [f"S{i}" for i in range(1, 12)] + [f"S{i}" for i in range(19, 24)]
    for s in book:
        W.base_cfg(s)  # raises if a base rule changed after registration
        for g in s["groups"].values():
            assert len(W.variants(g, s["exits"])) <= 16
    assert P.cells() == sum(len(s["groups"]) for s in book) == 34


def test_day_trade_versions_exit_on_the_fill_day():
    from quantscreen.bt.engine import run_orders
    spec = next(s for s in W.load_book() if s["id"] == "S19")
    idx = pd.bdate_range("2024-01-01", periods=5, tz="UTC")
    df = pd.DataFrame({"Open": [100, 101, 102, 103, 104.0], "High": [101, 102, 103.5, 104, 105.0], "Low": [99, 100, 101.5, 102, 103.0],
                       "Close": [100.5, 101.5, 103, 103.5, 104.5], "Volume": 1e6}, index=idx)
    orders = W.day_trade(spec, [{"i": 1, "side": 1, "type": "market", "stop": 90.0, "max_dist": 50.0, "valid_until": 2, "max_bars": 15, "atr": 2.0}])
    assert orders[0]["max_bars"] == 1 and "stop" not in orders[0] and orders[0]["stop_dist"] == 2.0
    t = run_orders(df, orders, spec["day_trade"]["targets"], "X", "S19", ("shares",))
    assert len(t) == 1 and t[0]["fill_time"] == t[0]["exit_time"] == idx[2] and t[0]["nights"] == 0


def test_live_form4_parsing():
    from quantscreen.altdata import insider_live as IL
    idx = """Form Type   Company Name      CIK         Date Filed  File Name
---------------------------------------------------------------------------
4           PROLOGIS INC      1045609     20261119    edgar/data/1045609/0001045609-26-000123.txt
4           SOMEONE JOHN      1999999     20261119    edgar/data/1999999/0001045609-26-000123.txt
8-K         PROLOGIS INC      1045609     20261119    edgar/data/1045609/0001045609-26-000124.txt
"""
    assert IL.parse_index(idx, {1045609: "PLD"}) == [(1045609, "2026-11-19", "edgar/data/1045609/0001045609-26-000123.txt")]
    doc = """<SEC-DOCUMENT><XML><ownershipDocument><issuer><issuerTradingSymbol>PLD</issuerTradingSymbol></issuer>
<reportingOwner><reportingOwnerId><rptOwnerCik>0001</rptOwnerCik><rptOwnerName>Doe Jane</rptOwnerName></reportingOwnerId>
<reportingOwnerRelationship><isDirector>1</isDirector><isOfficer>0</isOfficer></reportingOwnerRelationship></reportingOwner>
<nonDerivativeTable><nonDerivativeTransaction><transactionDate><value>2026-11-18</value></transactionDate>
<transactionCoding><transactionCode>P</transactionCode></transactionCoding><transactionAmounts><transactionShares><value>1000</value></transactionShares>
<transactionPricePerShare><value>120.5</value></transactionPricePerShare><transactionAcquiredDisposedCode><value>A</value></transactionAcquiredDisposedCode>
</transactionAmounts></nonDerivativeTransaction><nonDerivativeTransaction><transactionCoding><transactionCode>M</transactionCode></transactionCoding>
</nonDerivativeTransaction></nonDerivativeTable></ownershipDocument></XML></SEC-DOCUMENT>"""
    rows = IL.parse_filing(doc, "PLD", "2026-11-19", "0001045609-26-000123")
    assert len(rows) == 1 and rows[0]["relationship"] == "Director" and rows[0]["value"] == 120500.0 and rows[0]["filing_date"] == "2026-11-19"
