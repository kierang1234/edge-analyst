"""Pooled large-US pullback forward test: S&P 500 parsing, the frozen liquidity list (bars before the freeze only) and the
pre-registration. No network."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from quantscreen.data import sp500 as sp

ROOT = Path(__file__).resolve().parents[1]


def test_parse_sp500_table():
    w = '''x
{| class="wikitable sortable" id="constituents"
|-
![[Ticker symbol|Symbol]]
! Security !! Sector
|-
|| {{NyseSymbol|MMM}}
|| [[3M]]
|| Industrials
|-
|| {{NyseSymbol|BRK.B}}
|| [[Berkshire Hathaway]]
|| Financials
|-
|| {{NasdaqSymbol|ADBE}}
|| [[Adobe Inc.]]
|| Information Technology
|}'''
    assert sp.parse_sp500(w) == ["MMM", "BRK-B", "ADBE"]


def _bars(dv_per_day, days=40, end="2026-11-21"):
    idx = pd.bdate_range(end=end, periods=days, tz="UTC")
    return pd.DataFrame({"Close": 100.0, "Volume": dv_per_day / 100.0}, index=idx)


def test_dollar_volume_uses_only_bars_before_the_cut():
    df = _bars(1e9)
    cut = df.index[30]
    later = df.copy()
    later.loc[later.index >= cut, "Volume"] = 0  # changing bars from the cut on must not move the reading
    assert sp.dollar_volume(df, cut) == sp.dollar_volume(later, cut) == pytest.approx(1e9)
    assert sp.dollar_volume(df.head(10), cut) is None  # under 20 sessions: unknown


def test_freeze_keeps_liquid_names_and_refuses_a_second_freeze(tmp_path, monkeypatch):
    monkeypatch.setattr(sp, "SP500", tmp_path / "sp.csv")
    monkeypatch.setattr(sp, "US_LARGE", tmp_path / "frozen.csv")
    monkeypatch.setattr(sp, "US_LARGE_META", tmp_path / "meta.json")
    pd.DataFrame({"ticker": ["BIG", "THIN", "NEW"]}).to_csv(sp.SP500, index=False)
    bars = {"BIG": _bars(5e8), "THIN": _bars(1e8), "NEW": _bars(5e8).head(5), "NDQ": _bars(9e8)}

    class S:
        def load(self, t, tf):
            return bars.get(t, pd.DataFrame(columns=["Close", "Volume"]))

    m = sp.freeze(S(), pd.Timestamp("2026-11-22", tz="UTC"), ["NDQ", "BIG"])
    assert list(pd.read_csv(sp.US_LARGE)["ticker"]) == ["BIG", "NDQ"]
    assert m["below_liquidity"] == ["THIN"] and m["no_bars"] == ["NEW"]
    with pytest.raises(SystemExit, match="frozen"):
        sp.freeze(S(), pd.Timestamp("2026-11-22", tz="UTC"), [])


def test_preregistration_pins_the_unchanged_setup():
    f = ROOT / "validation" / "forward_pullback_us_large.json"
    if not f.exists():
        pytest.skip("not registered yet")
    from quantscreen.bt.registry import config_hash
    from quantscreen.bt.run import load_config
    pr = json.loads(f.read_text())
    h = pr["hypotheses"][0]
    assert h["universe"] == "us_large_frozen" and pr["revalidation_trigger"]["trades"] == 100
    assert config_hash(load_config(ROOT / h["config"])) == h["config_hash"]
    assert pd.Timestamp(pr["evaluation_data"]["start_utc"]) > pd.Timestamp(json.loads(
        (ROOT / "backtests" / "universe" / "us_large_meta.json").read_text())["bars_before"], tz="UTC")


def test_short_event_setup_opens_short_and_long_setups_stay_long():
    from quantscreen.bt.events import orders_from_events
    from quantscreen.bt.run import load_config
    idx = pd.bdate_range("2025-01-01", periods=80, tz="UTC")
    px = 100 + np.cumsum(np.random.default_rng(3).normal(0, 1, 80))
    df = pd.DataFrame({"Open": px, "High": px + 1, "Low": px - 1, "Close": px, "Volume": 1e6}, index=idx)
    d = [idx[60].tz_convert(None).normalize()]
    sell = load_config(ROOT / "setups" / "events" / "congress_sell_follow.json")
    buy = load_config(ROOT / "setups" / "events" / "congress_buy_follow.json")
    assert [o["side"] for o in orders_from_events(df, d, sell)] == [-1]
    assert [o["side"] for o in orders_from_events(df, d, buy)] == [1]


def test_congress_feed_keeps_the_frozen_list():
    from quantscreen.altdata.congress import default_symbols
    if not sp.US_LARGE.exists():
        pytest.skip("no frozen list")
    k = default_symbols()
    assert set(pd.read_csv(sp.US_LARGE)["ticker"]) <= k and "AAPL" in k


def test_congress_preregistration_pins_both_setups():
    from quantscreen.bt.registry import config_hash
    from quantscreen.bt.run import load_config
    pr = json.loads((ROOT / "validation" / "forward_congress_us_large.json").read_text())
    ids = {h["setup"]: h for h in pr["hypotheses"]}
    assert set(ids) == {"congress_buy_follow", "congress_sell_follow"}
    for h in ids.values():
        assert h["universe"] == "us_large_frozen"
        assert config_hash(load_config(ROOT / h["config"])) == h["config_hash"]


def test_insider_preregistration_pins_both_setups_and_the_feed_keeps_the_list():
    from quantscreen.altdata.insider import default_symbols
    from quantscreen.bt.registry import config_hash
    from quantscreen.bt.run import load_config
    pr = json.loads((ROOT / "validation" / "forward_insider_us_large.json").read_text())
    ids = {h["setup"]: h for h in pr["hypotheses"]}
    assert set(ids) == {"insider_buy_follow", "insider_sell_follow"}
    for h in ids.values():
        assert h["universe"] == "us_large_frozen" and config_hash(load_config(ROOT / h["config"])) == h["config_hash"]
    assert load_config(ROOT / ids["insider_sell_follow"]["config"])["direction"] == "short"
    if sp.US_LARGE.exists():
        assert set(pd.read_csv(sp.US_LARGE)["ticker"]) <= default_symbols()


def test_recipient_matching_and_contracts_preregistration():
    from quantscreen.altdata import recipients as rc
    from quantscreen.bt.registry import config_hash
    from quantscreen.bt.run import load_config
    assert rc.matches("AT&T CORP.", ("AT AND T",)) and rc.matches("LOCKHEED MARTIN CORPORATION", ("LOCKHEED MARTIN",))
    assert not rc.matches("KLAUS SYSTEMS INC", ("KLA",))  # word boundary
    assert rc.matches("APPLE INC.", ("APPLE INC",), "raw") and not rc.matches("APPLE HOSPITALITY", ("APPLE INC",), "raw")
    pr = json.loads((ROOT / "validation" / "forward_contracts_us_large.json").read_text())
    h = pr["hypotheses"][0]
    assert h["universe"] == "us_large_frozen" and config_hash(load_config(ROOT / h["config"])) == h["config_hash"]
    m = rc.load()
    assert len(m) >= 300 and m["LMT"][1] == ("LOCKHEED MARTIN",)


def test_more_us_large_preregistration_pins_both_setups():
    from quantscreen.bt.forward import EXTRA_PREREGS, PREREG_MORE_US
    from quantscreen.bt.registry import config_hash
    from quantscreen.bt.run import load_config
    pr = json.loads(PREREG_MORE_US.read_text())
    assert PREREG_MORE_US in EXTRA_PREREGS and pr["evaluation_data"]["start_utc"].startswith("2026-11-23")
    ids = {h["setup"]: h for h in pr["hypotheses"]}
    assert set(ids) == {"tight_base_breakout", "pelosi_follow"}
    for h in ids.values():
        assert h["universe"] == "us_large_frozen" and config_hash(load_config(ROOT / h["config"])) == h["config_hash"]


def test_index_forward_preregistration_pins_every_setup():
    from quantscreen.bt.forward import EXTRA_PREREGS, PREREG_INDICES
    from quantscreen.bt.registry import config_hash
    from quantscreen.bt.run import load_config, universe
    pr = json.loads(PREREG_INDICES.read_text())
    assert PREREG_INDICES in EXTRA_PREREGS and universe("us_index_etfs") == ["SPY", "DIA", "IWM"]
    for h in pr["hypotheses"]:
        assert h["universe"] == "us_index_etfs" and config_hash(load_config(ROOT / h["config"])) == h["config_hash"]


def test_universe_dev_rate_uses_regular_session_hourly_bars(monkeypatch, tmp_path):
    from quantscreen.bt import forward as fw
    seen = {}
    idx = pd.date_range("2024-01-02 09:00", periods=200, freq="h", tz="UTC")
    df = pd.DataFrame({"Open": 1.0, "High": 1.0, "Low": 1.0, "Close": 1.0, "Volume": 1.0,
                       "Session": ["pre", "regular"] * 100}, index=idx)
    monkeypatch.setattr("quantscreen.bt.split.load_dev", lambda s, tf, store=None: df)
    monkeypatch.setattr(fw, "trades_for", lambda cfg, data: seen.update(data) or pd.DataFrame())
    monkeypatch.setattr(fw, "holdout_start", lambda tf, store=None: pd.Timestamp("2025-12-21", tz="UTC"))
    monkeypatch.setattr(fw, "RATE_DIR", tmp_path)
    fw.universe_dev_rate({"id": "x", "config": "setups/orb_1h.json", "universe": "us_index_etfs", "group": "indices"}, store=object())
    assert seen and all((d["Session"] == "regular").all() for d in seen.values())
