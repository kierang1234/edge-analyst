"""Event setups: entries only after the public date, never on the trade date. Synthetic data."""
import numpy as np
import pandas as pd

from quantscreen.altdata.store import AltStore
from quantscreen.bt import events
from quantscreen.bt.run import load_config


def _daily(start="2016-01-01", n=200, seed=1):
    idx = pd.bdate_range(start, periods=n, tz="UTC")
    rng = np.random.default_rng(seed)
    c = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, n)))
    o = np.r_[c[0], c[:-1]]
    return pd.DataFrame({"Open": o, "High": np.maximum(o, c) * 1.005, "Low": np.minimum(o, c) * 0.995, "Close": c,
                         "Volume": 1e6, "Session": "regular"}, index=idx)


CFG = {"id": "t", "entry": {}, "stop": {"atr_mult": 2.0}, "exit": {"max_bars": 5},
       "targets": [{"r": 1, "size": 0.5}, {"r": 3, "size": 0.5}], "costs": ["shares"]}


def test_signal_bar_on_or_before_public_date_and_fill_after():
    df = _daily()
    days = df.index.tz_convert(None).normalize()
    # a weekday, a Saturday (-> Friday's bar), a date before the data, a date after it
    pub = [days[50], days[60] + pd.Timedelta(days=1) if days[60].dayofweek == 4 else days[60], pd.Timestamp("2010-01-01"),
           days[-1] + pd.Timedelta(days=3)]
    sat = days[days.dayofweek == 4][13] + pd.Timedelta(days=1)
    orders = events.orders_from_events(df, pub + [sat], CFG)
    sig = sorted(o["i"] for o in orders)
    for o in orders:
        assert o["valid_until"] == o["i"] + 1 and o["type"] == "market"
    assert 50 in sig and int(days.get_loc(sat - pd.Timedelta(days=1))) in sig
    assert all(i < len(df) - 0 for i in sig) and len(sig) == 3  # before / after the data are dropped
    t = pd.DataFrame(events.run_orders(df, orders, CFG["targets"], "X", "t", ("shares",)))
    pub_by_signal = {50: days[50], int(days.get_loc(sat - pd.Timedelta(days=1))): sat}
    for r in t.itertuples():
        if r.signal_i in pub_by_signal:
            assert r.fill_time.tz_convert(None).normalize() > pub_by_signal[r.signal_i]  # filled strictly after public


def test_duplicate_events_one_order():
    df = _daily()
    d = df.index[30].tz_convert(None).normalize()
    assert len(events.orders_from_events(df, [d, d, d], CFG)) == 1


def test_event_dates_use_filing_date_not_trade_date(tmp_path):
    st = AltStore(tmp_path / "a.db")
    st.upsert("insider", pd.DataFrame([
        {"accession": "a", "trans_sk": "1", "symbol": "MSFT", "filing_date": "2016-02-03", "trans_date": "2016-01-20",
         "relationship": "Director", "code": "P", "value": 200000},
        {"accession": "b", "trans_sk": "2", "symbol": "MSFT", "filing_date": "2016-03-03", "trans_date": "2016-03-01",
         "relationship": "TenPercentOwner", "code": "P", "value": 200000},
        {"accession": "c", "trans_sk": "3", "symbol": "MSFT", "filing_date": "2016-04-03", "trans_date": "2016-04-01",
         "relationship": "Officer", "code": "P", "value": 5000},
        {"accession": "d", "trans_sk": "4", "symbol": "MSFT", "filing_date": "2016-05-03", "trans_date": "2016-05-01",
         "relationship": "Officer", "code": "S", "value": 900000}]))
    cfg = load_config(events.SETUPS / "insider_buy_follow.json")
    ev = events.event_dates(cfg, st)
    assert list(ev["public_date"]) == [pd.Timestamp("2016-02-03")]


def test_congress_lag_and_member_filter(tmp_path):
    st = AltStore(tmp_path / "a.db")
    base = {"state_dst": "CA11", "trans_date": "2016-01-04", "asset_type": "ST", "owner": "SP", "amount_high": 50000}
    st.upsert("congress", pd.DataFrame([
        dict(base, doc_id="1", line=0, member="Nancy Pelosi", filing_date="2016-02-01", ticker="AAPL", type="purchase", amount_low=15001),
        dict(base, doc_id="2", line=0, member="Someone Else", filing_date="2016-02-05", ticker="MSFT", type="purchase", amount_low=1001),
        dict(base, doc_id="3", line=0, member="Nancy Pelosi", filing_date="2016-02-09", ticker="NVDA", type="sale", amount_low=15001)]))
    pel = events.event_dates(load_config(events.SETUPS / "pelosi_follow.json"), st)
    assert list(zip(pel["symbol"], pel["public_date"])) == [("AAPL", pd.Timestamp("2016-02-02"))]  # filing + 1 day
    allc = events.event_dates(load_config(events.SETUPS / "congress_buy_follow.json"), st)
    assert list(allc["symbol"]) == ["AAPL"]  # the $1,001 purchase is under the $15,001 floor


def test_event_setups_are_not_in_the_holdout_validation_list():
    from quantscreen.bt import validate
    ids = {c["id"] for c in validate.setups()}
    assert not ids & {c["id"] for c in events.event_setups()}


def test_forward_counts_only_events_public_after_start(tmp_path):
    import json
    from quantscreen.bt import forward, split

    class Store:
        def load(self, symbol, tf, provider="yahoo", start=None, end=None, sessions=None):
            df = _daily("2026-06-01", 160, seed=len(symbol))
            return df[df.index >= start] if start is not None else df

    pr = json.loads((events.ROOT / "validation" / "forward_events.json").read_text())
    h = next(x for x in pr["hypotheses"] if x["setup"] == "insider_buy_follow")
    start = forward.forward_start(pr)
    alt = AltStore(tmp_path / "a.db")
    rows = [("a", "2026-11-05", "MSFT"), ("b", "2026-11-06", "AAPL"), ("c", "2026-11-09", "MSFT"), ("d", "2026-11-20", "AAPL")]
    alt.upsert("insider", pd.DataFrame([{"accession": a, "trans_sk": "1", "symbol": s, "filing_date": d,
                                         "trans_date": d, "relationship": "Director", "code": "P", "value": 1e6}
                                        for a, d, s in rows]))
    d = tmp_path / "runs" / "insider_buy_follow" / "insider_buy_follow-20260101-000000"
    d.mkdir(parents=True)
    pd.DataFrame({"signal_time": pd.date_range(end=split.holdout_start("1d") - pd.Timedelta(days=1), periods=50,
                                               freq="30D", tz="UTC"), "symbol": "MSFT"}).to_csv(d / "trades.csv", index=False)
    (d / "result.json").write_text(json.dumps({"config_hash": h["config_hash"]}))
    r = forward.evaluate(h, Store(), start, pr, tmp_path / "runs", alt)
    assert r["progress"]["n"] == 2  # 9 Nov and 20 Nov; 5 and 6 Nov are on or before the pre-registration day
    assert r["progress"]["eta"]
