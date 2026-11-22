import pytest

from quantscreen.data import costs


@pytest.fixture
def table(tmp_path, monkeypatch):
    p = tmp_path / "costs.csv"
    p.write_text(
        "market,instrument,broker,unit,spread,slippage,estimate_total,overnight_long_pct_yr,overnight_short_pct_yr,commission,confirmed,source,notes\n"
        "US100,US Tech 100 CFD,Trading 212,points,,,2.0,,,0,false,estimate,\n"
        "MINE,Test CFD,Trading 212,points,1.5,0.5,9,7.3,3.65,0,true,my broker,\n"
        "STOCK,US stock,any,pct,0.02,0.04,0.06,0,0,0,false,estimate,\n")
    monkeypatch.setattr(costs, "COSTS_CSV", p)
    costs._load.cache_clear()
    yield
    costs._load.cache_clear()


def test_unfilled_trading212_row_uses_estimate_and_is_unconfirmed(table):
    with pytest.warns(UserWarning, match="US100"):
        r = costs.cost_r("US100", 28000, risk_points=20)
    assert r["cost_points"] == 2.0 and r["cost_r"] == 0.1
    assert r["confirmed"] is False


def test_filled_row_and_overnight(table):
    r = costs.cost_r("MINE", 1000, risk_points=10, nights=2)
    # spread 1.5 + slippage 0.5 = 2.0; overnight 1000 x 7.3% / 365 x 2 = 0.4
    assert r["cost_points"] == pytest.approx(2.4)
    assert r["cost_r"] == pytest.approx(0.24)
    assert r["confirmed"] is True


def test_percent_rows_and_default(table):
    assert costs.round_trip("NVDA", 200) == pytest.approx(0.12)  # 0.06% of 200


def test_missing_overnight_fee_is_flagged(table):
    r = costs.cost_r("US100", 28000, risk_points=20, nights=1)
    assert r["overnight_missing"] is True


def test_real_table_has_trading212_us100_from_its_published_spread():
    costs._load.cache_clear()
    row = costs.load_costs()["US100"]  # filled from trading212.com's CFD page on 22 Nov 2026
    assert row["broker"] == "Trading 212" and row["confirmed"] is True and float(row["spread"]) > 0 and "trading212.com" in row["source"]
