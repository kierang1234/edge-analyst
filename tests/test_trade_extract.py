from app.trade_extract import SCHEMA, market_for, normalise


def test_market_names_map_to_symbols():
    assert market_for("US Tech 100") == "US100"
    assert market_for("NAS100") == "US100"
    assert market_for("EUR/USD") == "EURUSD"
    assert market_for("Germany 40") == "DE40"
    assert market_for(None) is None


def test_normalise_numbers_direction_and_missing():
    d = {k: None for k in SCHEMA["properties"]}
    d.update(instrument="US Tech 100", entry_price="25,012.4", stop_loss="24960", take_profit_1=25120, not_visible=[])
    out = normalise(d)
    assert out["market"] == "US100" and out["entry_price"] == 25012.4 and out["direction"] == "long"
    assert out["missing_required"] == [] and out["warnings"] == []
    d2 = {**d, "stop_loss": None}
    assert "stop_loss" in normalise(d2)["missing_required"]


def test_normalise_flags_a_stop_on_the_wrong_side():
    d = {k: None for k in SCHEMA["properties"]}
    d.update(instrument="GOLD", direction="short", entry_price=4000, stop_loss=3990, not_visible=[])
    assert normalise(d)["warnings"]


def test_schema_is_strict():
    assert SCHEMA["additionalProperties"] is False
    assert set(SCHEMA["required"]) == set(SCHEMA["properties"])
