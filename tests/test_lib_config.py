"""Strategy library config: instruments (sessions in UTC across daylight saving, cost rows) and strategy status."""
import copy
import datetime as dt
import warnings

import pytest
import yaml

from quantscreen.lib import instruments as I
from quantscreen.lib import strategy_config as S

warnings.filterwarnings("ignore")


def test_every_instrument_valid_and_grouped():
    cfg = I.load()
    assert len(I.keys()) == len(set(I.keys())) >= 17
    for k in I.keys():
        assert I.instrument(k)["group"] in cfg["groups"]
        assert I.costs(k)["round_trip"] is not None


def test_ny_session_follows_us_daylight_saving():
    # Summer (EDT): 13:30-20:00 UTC; winter (EST): 14:30-21:00 UTC.
    assert I.session_utc("ny", dt.date(2026, 7, 1))[0].hour == 13
    assert I.session_utc("ny", dt.date(2026, 12, 1)) == (
        dt.datetime(2026, 12, 1, 14, 30, tzinfo=dt.timezone.utc), dt.datetime(2026, 12, 1, 21, 0, tzinfo=dt.timezone.utc))


def test_london_and_ny_change_on_different_weekends():
    # 2026-03-10: US already on summer time (8 Mar), UK not yet (29 Mar): the gap between opens is 5.5 h, not the usual 6.5 h.
    d = dt.date(2026, 3, 10)
    gap = I.session_utc("ny", d)[0] - I.session_utc("london", d)[0]
    assert gap == dt.timedelta(hours=5, minutes=30)
    assert I.session_utc("ny", dt.date(2026, 1, 6))[0] - I.session_utc("london", dt.date(2026, 1, 6))[0] == dt.timedelta(hours=6, minutes=30)
    assert I.session_utc("asia", d)[0].hour == 0  # Tokyo has no daylight saving


def test_stock_template_costs_and_subgroup():
    s = I.stock("NVDA")
    assert s["subgroup"] == "mega_cap_tech" and s["sector_etf"] == "XLK" and s["group"] == "us_stocks"
    assert I.costs(s)["market"] == "STOCK"
    inv = I.costs(s, invest=True)
    assert inv["market"] == "STOCK_INVEST" and inv["round_trip"] == pytest.approx(0.34) and not inv["confirmed"]
    assert I.stock("XYZ")["subgroup"] is None
    with pytest.raises(KeyError):
        I.stock("XYZ", subgroup="nope")


def test_pessimistic_cost():
    assert I.pessimistic(0.2) == pytest.approx(0.3)


def _bad(mutate):
    cfg = copy.deepcopy(yaml.safe_load(I.CONFIG.read_text()))
    mutate(cfg)
    with pytest.raises(I.ConfigError):
        I.validate(cfg)


def test_validation_catches_bad_rows():
    _bad(lambda c: c["instruments"][0].update(cost_row="NO_SUCH_ROW"))
    _bad(lambda c: c["instruments"][0].update(group="nowhere"))
    _bad(lambda c: c["instruments"][0].update(sessions=["mars"]))
    _bad(lambda c: c["instruments"].append(dict(c["instruments"][0])))
    _bad(lambda c: c.update(pessimistic_cost_multiplier=0.9))


def test_strategies_all_present_and_testing():
    cfg = S.load()
    assert set(cfg["strategies"]) == set(S.IDS) and len(S.IDS) == 19
    assert all(s["status"] == "TESTING" for s in cfg["strategies"].values())
    assert not any(S.advisable(i) for i in S.IDS)


def test_strategy_status_values_enforced():
    cfg = copy.deepcopy(yaml.safe_load(S.CONFIG.read_text()))
    cfg["strategies"]["A"]["status"] = "LIVE"
    with pytest.raises(S.ConfigError):
        S.validate(cfg)
    del cfg["strategies"]["A"]
    with pytest.raises(S.ConfigError):
        S.validate(cfg)


def test_strategy_params_override_defaults():
    assert S.strategy("C")["params"]["targets_r"] == [1.5, 2.5]
    assert S.strategy("C")["targets_r"] == [2.0, 3.0]  # default kept at top level; strategy code reads params first
    assert S.strategy("a")["id"] == "A"


def test_no_order_code_in_lib():
    import pathlib
    root = pathlib.Path(I.__file__).parent
    text = "\n".join(p.read_text() for p in root.rglob("*.py")).lower()
    for word in ("place_order", "submit_order", "cancel_order", "/equity/orders", "orders/market", "orders/limit"):
        assert word not in text
