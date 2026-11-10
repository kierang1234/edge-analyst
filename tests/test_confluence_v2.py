from quantscreen.notify import confluence_v2 as v2


def h1_bars(n=300, v=1000):
    out = []
    for i in range(n):
        p = 100 + (i % 10) * 0.5
        out.append({"t": 1_700_006_400 + i * 3600, "o": p, "h": p + 1, "l": p - 1, "c": p + 0.2, "v": v})
    return out


def test_4h_bars_group_by_utc_and_drop_the_unfinished_bucket():
    b = h1_bars(10)  # starts on a 4H boundary
    h4 = v2.to_4h(b)
    assert len(h4) == 2 and h4[0]["t"] == b[0]["t"] and h4[0]["v"] == 4000
    assert h4[0]["h"] == max(x["h"] for x in b[:4]) and h4[0]["c"] == b[3]["c"]


def test_4h_bars_are_causal():
    b = h1_bars(40)
    early = v2.to_4h(b[:21])
    assert early == v2.to_4h(b)[:len(early)]


def test_volume_is_checked_first_and_no_sweep_stops_it():
    res = v2.evaluate(h1_bars(300))
    names = [r[0] for r in res["required"]]
    assert names[0] == "1. Volume" and len(names) == 4
    assert res["required"][0][1] is False  # flat volume: no spike
    assert res["ok"] is False and res["plan"] is None


def test_no_volume_feed_fails_step_one():
    assert "no volume" in v2.evaluate(h1_bars(300, v=0))["required"][0][2]


def test_too_few_bars():
    assert v2.evaluate(h1_bars(40))["ok"] is False


def test_hold_time_from_distance():
    assert v2.hold_for(3)[0] == "intraday" and v2.hold_for(20)[0] == "1-2 days" and v2.hold_for(80)[0] == "swing"


def test_ema_stack():
    up = [float(i) for i in range(100)]
    assert v2.ema_stack(up, True) and not v2.ema_stack(up, False)
