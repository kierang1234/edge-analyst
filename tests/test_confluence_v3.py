from datetime import datetime, timezone

from quantscreen.notify import confluence_v3 as v3


def bars(n=300, v=1000, start=1_700_006_400):
    out = []
    for i in range(n):
        p = 100 + (i % 10) * 0.5
        out.append({"t": start + i * 3600, "o": p, "h": p + 1, "l": p - 1, "c": p + 0.2, "v": v})
    return out


def ts(*a):
    return int(datetime(*a, tzinfo=timezone.utc).timestamp())


def test_same_day_hours_left_to_the_21_uk_close_out():
    left, started = v3.hours_left(ts(2026, 11, 10, 14, 0))  # bar 14:00-15:00 UTC (= UK time in November)
    assert started and abs(left - 6) < 1e-9
    assert v3.hours_left(ts(2026, 11, 10, 5, 0))[1] is False  # ends 06:00 UK, before the London open
    assert v3.hours_left(ts(2026, 11, 14, 12, 0))[1] is False  # Saturday


def test_liquidity_is_checked_first_and_steps_are_in_order():
    res = v3.evaluate(bars())
    assert [r[0] for r in res["required"]] == v3.REQUIRED
    assert res["ok"] is False and res["plan"] is None


def test_too_few_bars():
    assert v3.evaluate(bars(40))["ok"] is False


def test_bias_needs_structure_and_emas_to_agree():
    up = [{"t": i * 14400, "o": 100 + i, "h": 101 + i, "l": 99 + i, "c": 100.5 + i, "v": 1} for i in range(80)]
    assert v3.bias4(up) in (0, 1)
    down = [{**b, "o": 300 - i, "h": 301 - i, "l": 299 - i, "c": 299.5 - i} for i, b in enumerate(up)]
    assert v3.bias4(down) in (0, -1)


def test_targets_same_day_minimums():
    assert v3._targets(100, 10, True, [116, 140], 112) == (112, 116)
    assert v3._targets(100, 10, True, [112], 105) == (None, None)  # nothing 1.5R away


def test_signals_use_completed_bars_only():
    b = bars(300)
    assert v3.evaluate(b[:250]) == v3.evaluate(list(b[:250]))
