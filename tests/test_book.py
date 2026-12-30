"""Strategy book: walk-forward picks use only earlier closed trades, filters read only data public before the signal, proof and
demotion thresholds, and the registered files pin their base rules. No network."""
import numpy as np
import pytest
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
    assert [s["id"] for s in book] == [f"S{i}" for i in range(1, 12)] + [f"S{i}" for i in range(19, 61)]
    for s in book:
        W.base_cfg(s)  # raises if a base rule changed after registration
        for g in s["groups"].values():
            assert len(W.variants(g, s["exits"])) <= (32 if s["id"] in tuple(f"S{i}" for i in list(range(24, 30)) + list(range(40, 61))) else 16)
    assert P.cells() == sum(len(s["groups"]) for s in book) == 109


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
    own = doc.replace("<issuer>", "<issuer><issuerCik>0000912463</issuerCik>")  # Berkshire-style: listed under the owner, about another company
    assert IL.parse_filing(own, "PLD", "2026-11-19", "x", 1045609) == [] and len(IL.parse_filing(own, "PLD", "2026-11-19", "x", 912463)) == 1


def _intraday(days=60, seed=5):
    rng = np.random.default_rng(seed)
    idx = []
    for d in pd.bdate_range("2024-03-04", periods=days):
        idx += list(pd.date_range(d + pd.Timedelta(hours=14, minutes=30), periods=26, freq="15min", tz="UTC"))  # 09:30-15:45 New York (EST+5 in March: close enough)
    idx = pd.DatetimeIndex(idx)
    c = 100 + np.cumsum(rng.normal(0, 0.3, len(idx)))
    o = np.r_[c[0], c[:-1]]
    h = np.maximum(o, c) + rng.uniform(0, 0.3, len(idx))
    l = np.minimum(o, c) - rng.uniform(0, 0.3, len(idx))
    return pd.DataFrame({"Open": o, "High": h, "Low": l, "Close": c, "Volume": rng.uniform(1e5, 3e5, len(idx))}, index=idx)


def test_ict_orders_use_only_bars_up_to_the_signal():
    from quantscreen.bt.ict import orders
    from quantscreen.bt.run import load_config
    cfg = load_config("setups/intraday/ict_fvg_15m.json")
    df = _intraday()
    full = orders(df, cfg)
    assert full, "the synthetic data should give some setups"
    cut = full[len(full) // 2]["i"] + 1
    part = orders(df.iloc[:cut + 1], cfg)
    key = lambda o: (o["i"], o["side"], round(o["entry"], 9), round(o["stop"], 9), tuple(sorted(o["flags"].items())))
    assert [key(o) for o in full if o["i"] < cut] == [key(o) for o in part if o["i"] < cut]
    for o in full:  # a long's stop is under its entry, a short's above
        assert o["side"] * (o["entry"] - o["stop"]) > 0


def test_trailing_stop_uses_earlier_bars_only():
    from quantscreen.bt.engine import run_orders
    idx = pd.bdate_range("2024-01-01", periods=6, tz="UTC")
    df = pd.DataFrame({"Open": [100, 100, 104, 108, 107, 100.0], "High": [101, 105, 109, 109, 108, 101.0],
                       "Low": [99, 99.5, 103, 106.5, 104, 99.0], "Close": [100, 104, 108, 107, 105, 100.0], "Volume": 1e6}, index=idx)
    od = {"i": 0, "side": 1, "type": "market", "stop": 95.0, "valid_until": 1, "exit_by": None, "max_bars": 10, "trail": 3.0}
    t = run_orders(df, [od], [], "X", "t", ("shares",))[0]
    # best high before bar 4 is 109 -> stop 106; bar 4's low 104 hits it, fill at min(106, open 107) = 106
    assert t["exit_time"] == idx[4] and abs(t["gross_r"] - (106 - 100) / 5) < 1e-9


def test_min_stop_distance_keeps_r_meaningful():
    from quantscreen.bt.engine import run_orders
    idx = pd.bdate_range("2024-01-01", periods=4, tz="UTC")
    df = pd.DataFrame({"Open": [100, 100.01, 100, 100.0], "High": [101, 101, 101, 101.0], "Low": [99, 98, 99, 99.0],
                       "Close": [100, 100, 100, 100.0], "Volume": 1e6}, index=idx)
    od = {"i": 0, "side": 1, "type": "market", "stop": 100.0, "valid_until": 1, "exit_by": None, "max_bars": 2, "min_dist": 0.5}
    t = run_orders(df, [od], [], "X", "t", ("shares",))[0]
    assert abs(t["risk"] - 0.5) < 1e-9 and t["stop"] == pytest.approx(99.51)


def test_new_ict_models_s40_s44_use_only_earlier_bars():
    """Opening-range and OTE models (S42, S43): orders before a cut never change when later bars are removed; OTE entries sit
    at 70.5% of the sweep-to-break leg, between the stop and the break."""
    from quantscreen.bt.ict import orders
    from quantscreen.bt.run import load_config
    df = _intraday()
    for name in ("ict_or_sweep_15m", "ict_ote_15m", "ict_silver_bullet_15m"):
        cfg = load_config(f"setups/intraday/{name}.json")
        full = orders(df, cfg)
        if not full:
            continue
        cut = max(full[len(full) // 2]["i"] + 1, 320)  # the model needs 300+ bars before it trades
        part = orders(df.iloc[:cut + 1], cfg)
        key = lambda o: (o["i"], o["side"], round(o["entry"], 9), round(o["stop"], 9), tuple(sorted(o["flags"].items())))
        assert [key(o) for o in full if o["i"] < cut] == [key(o) for o in part if o["i"] < cut]
        for o in full:
            assert o["side"] * (o["entry"] - o["stop"]) > 0
            assert {"killzone", "draw_2r"} <= set(o["flags"])


def test_four_hour_bars_end_at_the_new_york_close_and_use_only_their_own_hours():
    from quantscreen.book.walkforward import four_hour
    idx = pd.date_range("2024-03-12 08:00", "2024-03-12 23:00", freq="1h", tz="UTC")  # 04:00-19:00 New York (EDT)
    h1 = pd.DataFrame({"Open": np.arange(len(idx)) + 100.0, "High": np.arange(len(idx)) + 101.0, "Low": np.arange(len(idx)) + 99.0,
                       "Close": np.arange(len(idx)) + 100.5, "Volume": 1.0}, index=idx)
    d = four_hour(h1, pd.Timestamp("2025-01-01", tz="UTC"))
    et = d.index.tz_convert("America/New_York")
    assert [t.hour for t in et] == [4, 8, 12]
    assert d["Close"].iloc[-1] == h1["Close"].iloc[11]  # the 15:00-16:00 bar's close: nothing after the close is used
    assert d["Volume"].tolist() == [4.0, 4.0, 4.0]


def test_cards_say_shares_for_overnight_stocks_and_cfds_for_indices():
    from quantscreen.book.live import instrument
    assert "Invest" in instrument("stocks", False) and "shares" in instrument("stocks_filings", False)
    assert "CFD" in instrument("cfd_proxies", True) and "same day" in instrument("cfd_proxies", True)
    assert "spread" in instrument("nasdaq_stocks", True)


def test_stop_floor_default_and_spec_override():
    from quantscreen.book.walkforward import stop_floor
    assert stop_floor({"id": "S10"}, 2.0) is None  # before S24: no floor
    assert stop_floor({"id": "S43"}, 2.0) == 0.5  # 0.25 ATR
    assert stop_floor({"id": "X1401", "min_stop_atr": 1.0}, 2.0) == 2.0
    assert stop_floor({"id": "X1401", "min_stop_atr": 1.0}, None) is None
