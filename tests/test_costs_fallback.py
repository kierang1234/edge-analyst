"""Markets without a cost row are charged by asset class, not the stock CFD row (fix 4 Dec 2026)."""
from quantscreen.data.costs import cost_row, round_trip


def test_class_defaults():
    assert cost_row("USDCAD")["market"] == "FX_DEFAULT"
    assert cost_row("FR40")["market"] == "INDEX_DEFAULT"
    assert cost_row("COFFEE")["market"] == "COMMODITY_DEFAULT"
    assert cost_row("NVDA")["market"] == "STOCK" and cost_row("US100")["market"] == "US100"
    assert round_trip("USDCAD", 1.40) < 0.25 * round_trip("NVDA", 1.40)  # FX far cheaper than a stock CFD
