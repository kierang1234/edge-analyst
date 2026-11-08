from datetime import datetime, timezone

from quantscreen.notify import emails, smc
from quantscreen.notify.draw import chart_png


def bars(n=80):
    out = []
    p = 100.0
    for i in range(n):
        o, p = p, p + (1 if i % 7 < 4 else -0.8)
        out.append({"t": 1_700_000_000 + i * 3600, "o": o, "h": max(o, p) + 0.3, "l": min(o, p) - 0.3, "c": p, "v": 1000 + i,
                    "e8": p - 0.5, "e21": p - 1, "e50": p - 2})
    return out


def card(sym="US100", score=60, odds=None):
    return {"symbol": sym, "name": sym, "score": score, "side": "long", "price": 130, "tf": "1H", "vwap": 128, "verdict": "WAIT", "odds": odds or {},
            "plan": {"side": "long", "entry": 131.0, "stop": 128.0, "tp1": 137.0, "tp2": 140.0, "rr_tp1": 2.0, "rr_tp2": 3.0}}


def test_smc_uses_only_the_bars_given_and_finds_fvg():
    b = bars()
    a = smc.detect(b[:60])
    assert smc.detect(list(b[:60]))["atr"] == a["atr"]
    gap = bars(40)
    gap[37].update(l=gap[35]["h"] + 2, h=gap[35]["h"] + 3, c=gap[35]["h"] + 2.8, o=gap[35]["h"] + 2.2)
    for x in gap[38:]:
        x.update(l=gap[35]["h"] + 2.5, h=gap[35]["h"] + 4, c=gap[35]["h"] + 3, o=gap[35]["h"] + 3)
    assert any(g["side"] == "bull" for g in smc.detect(gap)["fvg"])


def test_chart_png_is_an_image():
    b = bars()
    assert chart_png(card(), b, smc.detect(b), "t")[:4] == b"\x89PNG"


def test_confidence_is_labelled_but_never_a_probability():
    assert emails.tier(50) == "High" and emails.tier(30) == "Medium" and emails.tier(29) == "Low"
    assert "not a chance of winning" in emails.CONF_NOTE
    assert emails.evidence_line(card()) == "Measured history: untested for this market and plan."
    line = emails.evidence_line(card(odds={"n": 73, "p_profit": 56.2, "exp_r": 0.029}))
    assert "73 past trades" in line and "56% profitable" in line


def test_us100_first_and_duplicates_dropped():
    cs = [card("GOLD", 90), card("QQQ", 95), card("US100", 5), card("NVDA", 70)]
    assert [c["symbol"] for c in emails.pick_setups(cs)] == ["US100", "GOLD", "NVDA"]


def test_cost_adjusted_rr():
    assert emails.cost_adjusted_rr({"rr_tp1": 2.0}, 0.1) == round(1.9 / 1.1, 2)


def test_schedule_window_and_weekend():
    assert emails.in_window(datetime(2026, 11, 9, 7, 45), emails.SETUP_TIMES)
    assert not emails.in_window(datetime(2026, 11, 9, 9, 0), emails.SETUP_TIMES)
    assert emails.in_window(datetime(2026, 11, 10, 0, 5), emails.SETUP_TIMES)  # 23:30 the night before
    assert not emails.markets_open(datetime(2026, 11, 7, 12, tzinfo=timezone.utc))  # Saturday
    assert emails.markets_open(datetime(2026, 11, 8, 23, tzinfo=timezone.utc))  # Sunday night


def test_mover_score_direction_and_filings():
    none = {"insider_buyers": 0, "insider_sellers": 0, "insider_buy_value": 0.0, "congress_buys": 0, "congress_sells": 0}
    s0, d, _ = emails.mover_score(2.0, 0.4, none, True)
    s1, _, why = emails.mover_score(2.0, 0.4, {**none, "insider_buyers": 2, "insider_buy_value": 5e5}, True)
    assert d == "rise" and s1 == s0 + 15 and any("insider" in w for w in why)
    assert emails.mover_score(2.0, -0.4, none, False)[1] == "fall"


def test_mover_plan_follows_the_surge():
    up = emails.mover_plan({"dir": "rise", "day_high": 100.0, "day_low": 90.0}, 2.0)
    assert (up["side"], up["entry"], up["stop"], up["tp1"], up["tp2"]) == ("long", 100.0, 98.0, 103.0, 106.0)
    dn = emails.mover_plan({"dir": "fall", "day_high": 100.0, "day_low": 90.0}, 2.0)
    assert (dn["side"], dn["entry"], dn["stop"], dn["tp1"]) == ("short", 90.0, 92.0, 87.0)


def test_setup_rejects_a_normal_password():
    from quantscreen.notify.__main__ import looks_like_app_password as ok
    assert ok("abcd efgh ijkl mnop") and not ok("Hunter2@2007") and not ok("")
