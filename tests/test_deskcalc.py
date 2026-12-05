"""The desk's calculator: exact arithmetic over recorded results, and nothing else can run."""
import pytest

from app.deskcalc import CalcError, evaluate, lookup, resolve


def test_arithmetic_functions_and_series():
    xs = [1.0, 2.0, 3.0, 4.0]
    assert evaluate("(b - a) / a * 100", {"a": 50, "b": 55}) == pytest.approx(10.0)
    assert evaluate("mean(x[-2:])", {"x": xs}) == 3.5
    assert evaluate("pct(x[0], x[-1])", {"x": xs}) == pytest.approx(300.0)
    assert evaluate("round(std(x), 3)", {"x": xs}) == 1.291
    assert evaluate("[max(x), min(x), len(x)]", {"x": xs}) == [4.0, 1.0, 4]
    assert evaluate("-2 ** 2", {}) == -4


@pytest.mark.parametrize("bad", ["__import__('os').system('ls')", "open('x')", "x.real", "lambda: 1", "[i for i in x]",
                                 "2 ** 1000", "1 / 0", "y + 1", "x + 1", "x[99]"])
def test_refuses_anything_else(bad):
    with pytest.raises(CalcError):
        evaluate(bad, {"x": [1.0, 2.0]})


def test_references_read_fields_indexes_and_columns():
    payload = {"m": {"US100": {"w": [{"r": 1.5}, {"r": -2.0}]}}, "bars": [{"c": 1}, {"c": 2}, {"c": 3}]}
    assert lookup(payload, "m.US100.w[1].r") == -2.0
    assert lookup(payload, "bars.c") == [1, 2, 3]
    names, used = resolve({"a": "e1:bars.c", "b": 2}, lambda i: {"payload": payload} if i == "e1" else None)
    assert names == {"a": [1, 2, 3], "b": 2} and used == ["e1"]
    with pytest.raises(CalcError):
        resolve({"a": "e9:x"}, lambda i: None)
    with pytest.raises(CalcError):
        resolve({"a": "e1:m"}, lambda i: {"payload": payload})  # a dict is not a number
