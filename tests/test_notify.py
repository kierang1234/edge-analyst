from datetime import datetime, timezone

from quantscreen.notify import confluence as cf, emails, smc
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
    assert not emails.in_window(datetime(2026, 11, 9, 9, 0), emails.SETUP_TIMES)  # 08:05 slot is 55 minutes old
    assert emails.due_slot(datetime(2026, 11, 10, 8, 30), emails.SETUP_TIMES) == datetime(2026, 11, 10, 8, 5)
    assert emails.due_slot(datetime(2026, 11, 10, 3, 5), emails.SETUP_TIMES) is None  # no overnight slots
    assert not emails.markets_open(datetime(2026, 11, 7, 12, tzinfo=timezone.utc))  # Saturday
    assert emails.markets_open(datetime(2026, 11, 8, 23, tzinfo=timezone.utc))  # Sunday night


def test_mover_score_direction_and_filings():
    none = {"insider_buyers": 0, "insider_sellers": 0, "insider_buy_value": 0.0, "congress_buys": 0, "congress_sells": 0}
    s0, d, _ = emails.mover_score(2.0, 0.4, none, True)
    s1, _, why = emails.mover_score(2.0, 0.4, {**none, "insider_buyers": 2, "insider_buy_value": 5e5}, True)
    assert d == "rise" and s1 == s0 + 15 and any("insider" in w for w in why)
    assert emails.mover_score(2.0, -0.4, none, False)[1] == "fall"


def test_setup_rejects_a_normal_password():
    from quantscreen.notify.__main__ import looks_like_app_password as ok
    assert ok("abcd efgh ijkl mnop") and not ok("Hunter2@2007") and not ok("")


def sweep_bars(n=90):
    """Falling market that sweeps a low on heavy volume, reclaims it, and leaves a bullish gap with equal highs above."""
    b = []
    for i in range(n):
        p = 130 - i * 0.2 + (2 if i % 8 < 4 else 0)
        b.append({"t": 1_700_000_000 + i * 3600, "o": p, "h": p + 1, "l": p - 1, "c": p, "v": 1000})
    return b


def test_stoch_rsi_is_causal_and_bounded():
    c = [100 + (i % 9) - (i % 4) * 1.5 + i * .1 for i in range(120)]
    k, d = cf.stoch_rsi(c)
    k60, d60 = cf.stoch_rsi(c[:60])
    assert k[:60] == k60 and d[:60] == d60
    assert all(0 <= v <= 100 for v in k if v is not None)


def test_stoch_turn_needs_the_extreme_and_the_cross():
    assert cf.stoch_turn([40, 15, 10, 18, 30], [50, 25, 15, 14, 20], True)
    assert not cf.stoch_turn([40, 45, 42, 50, 60], [50, 40, 40, 45, 50], True)  # never oversold
    assert not cf.stoch_turn([40, 15, 10, 12, 13], [50, 25, 18, 16, 15], True)  # no cross
    assert cf.stoch_turn([60, 85, 90, 82, 70], [50, 75, 85, 86, 80], False)


def test_delta_signs_by_close_location():
    assert cf.delta([{"h": 10, "l": 0, "c": 10, "v": 100}, {"h": 10, "l": 0, "c": 0, "v": 100}, {"h": 5, "l": 5, "c": 5, "v": 9}]) == [100, -100, 0]


def _gap_bars():
    b = [{"t": i, "o": 100, "h": 101, "l": 99, "c": 100, "v": 1} for i in range(30)]
    b[20].update(h=101)
    b[22].update(l=105, h=107, o=105.5, c=106.5)
    return b


def test_ifvg_appears_only_after_a_close_through():
    b = _gap_bars()
    b[21].update(h=106, c=105)
    for x in b[23:]:
        x.update(o=106, h=107, l=105.5, c=106)
    assert cf.inversions(b) == []
    b[25].update(l=99, c=100)
    for x in b[26:]:
        x.update(o=100, h=100.5, l=99, c=100)
    got = cf.inversions(b)
    assert len(got) == 1 and got[0]["side"] == "bear" and got[0]["i"] == 25 and (got[0]["bot"], got[0]["top"]) == (101, 105)


def _swing(lows):
    """Bars with one swing low every 8 bars at the given prices."""
    b = []
    for i in range(48):
        l = 100.0
        if i % 8 == 4 and i // 8 < len(lows):
            l = lows[i // 8]
        b.append({"t": i, "o": 101, "h": 102, "l": l, "c": 101, "v": 1})
    return b


def test_smt_needs_one_new_low_and_one_held_low():
    a = _swing([95, 95, 95, 95, 95, 90])
    assert cf.smt(a, _swing([95, 95, 95, 95, 95, 97]), True)["held"] == "the partner"
    assert cf.smt(a, _swing([95, 95, 95, 95, 95, 90]), True) is None
    assert cf.smt(a, None, True) is None


def test_targets_draw_is_two_r_and_t1_one_r():
    assert cf._targets(100, 10, True, [105, 125, 140], 112) == (112, 125)  # equilibrium is T1, 105 is too near
    assert cf._targets(100, 10, True, [125], 90) == (125, None)
    assert cf._targets(100, 10, True, [115], 112) == (None, None)  # nothing 2R away: no trade
    assert cf._targets(100, 10, False, [75, 95], 88) == (88, 75)


def test_failing_card_is_not_ok_and_keeps_reasons():
    res = cf.evaluate(card(), sweep_bars())
    assert res["ok"] is False and [r[0] for r in res["required"]][0] == "Stochastic RSI"
    assert cf.evaluate({"plan": {}}, sweep_bars())["ok"] is False


def test_forming_bar_is_dropped():
    b = [{"t": 0, "c": 1}, {"t": 3600, "c": 2}]
    assert emails.completed(b, "1H", now=3700) == [b[0]]
    assert emails.completed(b, "1H", now=7200) == b


def test_stock_waits_for_new_york_and_market_uses_next_bar():
    sat_bar = int(datetime(2026, 11, 6, 20, 30, tzinfo=timezone.utc).timestamp())  # Friday's last hour
    a, z = emails.entry_window("NVDA", [{"t": sat_bar}], "1H")
    assert a == datetime(2026, 11, 9, 14, 30, tzinfo=timezone.utc) and z == datetime(2026, 11, 9, 18, 30, tzinfo=timezone.utc)
    a, z = emails.entry_window("US100", [{"t": sat_bar}], "1H")
    assert a == datetime(2026, 11, 6, 21, 30, tzinfo=timezone.utc)


def test_no_pass_sends_no_trade_and_no_trade_cards():
    c = {**card("US100"), "series": sweep_bars()}
    mail = emails.build_setups([c], [], "London open")
    assert "no trade" in mail["subject"] and "Entry</td>" not in mail["html"] and "not high-probability" not in mail["html"]
    assert "does not make a trade high-probability" in mail["html"]


def test_watchlist_is_the_five_closest_by_steps_met():
    def row(sym, steps, dirs=0):
        return {"symbol": sym, "check": _v3([True] * steps + [False] * (6 - steps), [True] * dirs + [False] * (7 - dirs), plan=False)}
    rows = [row("A", 4), row("B", 2), row("GOLD", 4), row("C", 3, 2), row("D", 3), row("E", 1), row("F", 0), row("A", 1)]
    assert [c["symbol"] for c in emails.watchlist(rows)] == ["GOLD", "A", "C", "D", "B"]


def test_old_insider_data_is_not_read_as_zero():
    today = datetime(2026, 11, 9)
    assert not emails.filings_current("2026-09-30", today) and emails.filings_current("2026-11-01", today)
    assert not emails.filings_current("unknown", today)


def _res(flags, plan=True):
    return {"required": [("c", f, "") for f in flags], "preferred": [], "plan": {"side": "long"} if plan else None, "ok": all(flags)}


def test_sendable_needs_ok_and_a_plan():
    assert emails.sendable({**_res([True] * 4), "ok": True})
    assert not emails.sendable({**_res([True] * 3 + [False]), "ok": False})
    assert not emails.sendable({**_res([True] * 4, plan=False), "ok": True})


def test_analyst_verdict_never_claims_high_probability():
    c = {"score": 70, "verdict": "GO", "scan_side": "long", "scan_odds": {"n": 80, "exp_r": 0.1, "has_edge": True}, "plan": {"side": "long"}}
    assert emails.analyst_verdict(c)[0] == 3
    assert "Not proven" in emails._verdict_html(c)
    assert emails.analyst_verdict({**c, "score": 10, "scan_side": "short", "scan_odds": {}})[0] == 0


def test_universe_adds_the_users_list_without_duplicates(tmp_path, monkeypatch):
    p = tmp_path / "t.txt"
    p.write_text("# my CFDs\nSHEL.L  # Shell\n\nNVDA\n")
    assert emails.t212_list(p) == ["SHEL.L", "NVDA"]
    monkeypatch.setattr(emails, "T212_LIST", p)
    monkeypatch.setattr(emails.t212_list, "__defaults__", (p,))
    u = emails.scan_universe()
    assert "SHEL.L" in u and u.count("NVDA") == 1 and "BRENT" in u and "VIX" in u and "COFFEE" in u and "GBPJPY" in u


def test_is_stock_uses_the_instrument_kind():
    assert emails.is_stock("NVDA") and not emails.is_stock("BRENT") and not emails.is_stock("COFFEE") and not emails.is_stock("TECH100") and not emails.is_stock("GBPJPY") and not emails.is_stock("US100")


def test_total_data_failure_is_not_called_no_trade():
    m = emails.build_setups([], [{"symbol": "US100", "error": "x"}], "London open")
    assert "no data" in m["subject"] and "no trade" not in m["subject"]


def test_hong_kong_stock_uses_hong_kong_hours():
    bar = int(datetime(2026, 11, 9, 8, 30, tzinfo=timezone.utc).timestamp())  # 16:30 in Hong Kong, after the close
    a, _ = emails.entry_window("0005.HK", [{"t": bar}], "1H")
    assert a == datetime(2026, 11, 10, 1, 30, tzinfo=timezone.utc)  # 09:30 next day in Hong Kong


def test_only_liquid_tradable_markets_are_emailed():
    day = 1_762_000_000
    rich = [{"t": day + i * 3600, "c": 100.0, "v": 1e6} for i in range(14)]  # $700M a day
    thin = [{"t": day + i * 3600, "c": 1.0, "v": 1e4} for i in range(14)]
    assert emails.tradable({"symbol": "NVDA", "series": rich}) and not emails.tradable({"symbol": "AIIO", "series": thin})
    assert not emails.tradable({"symbol": "0087.HK", "series": rich}) and not emails.tradable({"symbol": "LUMBER", "series": rich})
    assert emails.tradable({"symbol": "GOLD", "series": []}) and not emails.tradable({"symbol": "BTCUSD", "series": []})
    assert emails.t212_label({"symbol": "US100"}) == "TECH100" and emails.t212_label({"symbol": "NVDA"}) == "NVDA"
    assert not any(s.endswith(".HK") for s in emails.scan_universe())
    assert not {"US10YR", "USBOND", "US5YR", "US2YR", "UBOND"} & set(emails.scan_universe())


def test_emas_are_causal():
    b = [{"t": i, "c": float(i % 7)} for i in range(80)]
    assert emails.with_emas(b)[:40] == emails.with_emas(b[:40])


def test_hourly_and_one_email_per_slot(tmp_path):
    from quantscreen.notify.__main__ import already_sent, mark_sent
    assert emails.SETUP_TIMES[0] == (7, 5) and emails.SETUP_TIMES[-1] == (21, 5)
    p = tmp_path / "s.json"
    slot = emails.due_slot(datetime(2026, 11, 10, 15, 15), emails.SETUP_TIMES)  # the 15:15 mover wake-up sits in the 15:05 window
    assert slot == datetime(2026, 11, 10, 15, 5) and not already_sent(slot, p)
    mark_sent(slot, p)
    assert already_sent(slot, p) and not already_sent(datetime(2026, 11, 10, 16, 5), p)


def test_only_london_and_new_york_sessions():
    u = lambda *a: datetime(*a, tzinfo=timezone.utc)
    assert not emails.sessions_open(u(2026, 11, 10, 7, 5))   # 07:05 London, before the open
    assert emails.sessions_open(u(2026, 11, 10, 8, 5))       # London
    assert emails.sessions_open(u(2026, 11, 10, 20, 5))      # New York (15:05 there)
    assert not emails.sessions_open(u(2026, 11, 10, 21, 5))  # New York has closed
    assert not emails.sessions_open(u(2026, 11, 10, 3, 5))   # Asia only
    assert not emails.sessions_open(u(2026, 11, 14, 12, 5))  # Saturday
    assert emails.sessions_open(u(2026, 3, 16, 13, 35))      # New York already open while the US is on summer time and the UK isn't


def _v3(steps, prefs, plan=True, top=False):
    names = list(emails.MEANING)
    res = {"required": [(names[i], ok, "") for i, ok in enumerate(steps)], "preferred": [(names[6 + i], ok, "") for i, ok in enumerate(prefs)],
           "plan": {"side": "long"} if plan else None}
    res["ok"] = all(steps) and sum(prefs[:3]) >= 2
    res["top"] = res["ok"] and top
    return res


def test_only_full_setups_send_no_close_ones():
    assert emails.sendable(_v3([True] * 6, [True, True, False, False, False, False, False]))
    assert emails.sendable(_v3([True] * 5 + [False], [True] * 7))  # 5 of 6: the scan disagrees
    assert emails.near(_v3([True, True, False, True, True, True], [True, True, False, False, False, False, False]))  # 5 of 6: no BOS
    assert not emails.sendable(_v3([True, True, False, True, True, False], [True] * 7))  # 4 of 6
    weak = _v3([True] * 5 + [False], [True, False, False, True, True, True, True])  # 5 of 6, 1 direction signal: sent with a warning
    assert emails.sendable(weak) and "Warning: fewer than 2 direction signals" in emails.summary(weak)
    six_weak = _v3([True] * 6, [True, False, False, True, True, True, True])  # all 6 steps, 1 of 3 direction signals: sent, not full
    assert emails.sendable(six_weak) and not emails.full(six_weak) and emails.summary(six_weak).startswith("All 6 steps passed, but too few")
    assert not emails.sendable(_v3([True] * 4 + [False, True], [True] + [False] * 6, plan=False))  # 5 of 6, no levels, 1 direction signal


def test_summary_explains_every_failed_check():
    s = emails.summary(_v3([True] * 6, [True, False, True, False, True, False, True]))
    assert "All 6 steps passed, 2 of 3 direction signals" in s
    for name in ("Volume", "Order flow (estimated)", "Equilibrium"):
        assert emails.MEANING[name][1] in s
    assert emails.summary(_v3([True] * 6, [True] * 7, top=True)).startswith("TOP PICK")


def test_every_check_has_a_meaning():
    from quantscreen.notify import confluence_v3 as v3
    import inspect
    from quantscreen.notify import confluence_v2 as v2
    src = inspect.getsource(v3) + inspect.getsource(v2) + inspect.getsource(emails.scan_step)
    for name in emails.MEANING:
        assert ('"' + name + '"') in src or name in v3.REQUIRED or name in [n for n, _ in []]


def test_scan_must_agree_with_medium_confidence():
    card = {"plan": {"side": "long"}, "score": 45, "trend_label": "bullish"}
    assert emails.scan_step(card, "long")[1]
    assert not emails.scan_step(card, "short")[1]
    assert not emails.scan_step({**card, "score": 20}, "long")[1]
    assert not emails.scan_step(card, None)[1]


STUDY = {"symbols": {"US500": {"group": "index futures", "all": {"n": 116, "won_pct": 43.1, "avg_r": 0.16}},
                     "GOLD": {"group": "metals and energy", "all": {"n": 10}}},
         "groups": {"index futures": {"from": "2024-07-02", "to": "2025-12-19", "full": {"n": 87, "won_pct": 50.6, "avg_r": 0.026, "se_r": 0.12}},
                    "metals and energy": {"from": "2024-07-02", "to": "2025-12-19", "full": {"n": 300, "won_pct": 35.0, "avg_r": -0.4, "se_r": 0.05}},
                    "stocks": {"from": "2024-01-22", "to": "2025-12-19", "full": {"n": 12, "won_pct": 50.0, "avg_r": 0.3, "se_r": 0.2}}}}


def test_likelihood_comes_from_the_study_with_sample_size():
    res = _v3([True] * 6, [True, True, False, False, False, False, False])
    head, why = emails.likelihood_text(emails.measured("US500", res, STUDY))
    assert "87 trades" in head and "51% won" in head and "not out-of-sample" in head and "116 trades" in head
    assert "break-even" in why
    assert "lost money" in emails.likelihood_text(emails.measured("GOLD", res, STUDY))[1]
    assert "too few" in emails.likelihood_text(emails.measured("SKHY", res, STUDY))[1]
    assert emails.likelihood_text(emails.measured("EURUSD", res, STUDY))[0] == "Untested"


def test_top_picks_first_then_favourites():
    top = _v3([True] * 6, [True] * 7, top=True)
    full = _v3([True] * 6, [True, True, False, False, False, False, False])
    cs = [{"symbol": "NVDA", "check": full}, {"symbol": "TSLA", "check": top}, {"symbol": "OIL", "check": full}, {"symbol": "OIL", "check": full}]
    assert [c["symbol"] for c in emails.rank_picks(cs)] == ["TSLA", "OIL", "NVDA"]
    assert emails.top_pick(top) and not emails.top_pick(full)


def test_v2_cards_are_labelled_and_use_v2_figures():
    r = {"rules": "v2", "required": [("1. Volume", True, "")] * 5, "preferred": [("Stochastic RSI", True, "")] * 4 + [("4H draw", False, "")],
         "plan": {"side": "long"}, "ok": True, "hold": ("1-2 days", "one to two days", 14)}
    assert emails.top_pick(r) and emails.summary(r).startswith("TOP PICK: v2")
    study = {"symbols": {"OIL": {"group": "metals and energy", "full": {"n": 40, "won_pct": 50.0, "avg_r": 0.4}}},
             "groups": {"metals and energy": {"from": "a", "to": "b", "full": {"n": 94, "won_pct": 46.8, "avg_r": -0.01, "se_r": 0.1}}}}
    m = emails.measured("OIL", r, study)
    assert m["stats"]["n"] == 94 and m["own"]["n"] == 40


def test_five_of_six_is_labelled_and_ranked_after_full():
    near = _v3([True] * 5 + [False], [True, True, False, False, False, False, False])
    full = _v3([True] * 6, [True, True, False, False, False, False, False])
    assert emails.summary(near).startswith("5 of 6 steps: missing")
    cs = [{"symbol": "US100", "check": near}, {"symbol": "NVDA", "check": full}]
    assert [c["symbol"] for c in emails.rank_picks(cs)] == ["NVDA", "US100"]


def test_potential_is_five_of_six_with_two_direction_signals_levels_or_not():
    no_levels = _v3([True] * 4 + [False, True], [True, True, False, False, False, False, False], plan=False)  # missing the same-day target
    assert emails.potential(no_levels) and emails.sendable(no_levels) and not emails.near(no_levels)
    weak = _v3([True] * 4 + [False, True], [True, False, False, False, False, False, False], plan=False)
    assert not emails.potential(weak) and not emails.sendable(weak)
    with_levels = _v3([True] * 5 + [False], [True, True, False, False, False, False, False])
    assert emails.potential(with_levels) and emails.near(with_levels)
    cs = [{"symbol": "US100", "check": no_levels}, {"symbol": "NVDA", "check": with_levels}, {"symbol": "TSLA", "check": _v3([True] * 6, [True] * 3 + [False] * 4)}]
    assert [c["symbol"] for c in emails.rank_picks(cs)] == ["TSLA", "NVDA", "US100"]


def test_potential_without_a_same_day_target_gets_full_levels():
    res = {"side": "long", "z": {"atr": 2.0, "liq": [{"side": "buy", "p": 140.0}]},
           "overlay": {"zone": {"top": 101.0, "bot": 99.0, "kind": "FVG"}, "sweep": {"p": 97.0}, "eq": 103.0}}
    b = [{"t": 1_700_006_400 + i * 3600, "o": 100, "h": 101, "l": 99, "c": 100.0, "v": 1} for i in range(200)]
    p = emails.fallback_plan(b, res)
    assert p["side"] == "long" and p["entry"] == 100.0 and p["stop"] == 97.0 - 0.5  # past the swept level, 0.25 ATR pad
    assert p["tp1"] > p["entry"] > p["stop"] and p["rr_tp1"] >= 1.0
    assert emails.fallback_plan(b, {**res, "overlay": {}}) is None


def test_success_badge_cites_sample_size_or_untested(monkeypatch):
    monkeypatch.setattr(emails, "measured", lambda s, r: {"stats": {"n": 114, "won_pct": 34.2}})
    import quantscreen.book.live as bl
    monkeypatch.setattr(bl, "email_label", lambda rules, sym: {"id": "S11", "name": "Email check v3", "trades": 0})
    assert emails.success_badge({"symbol": "GOLD", "check": {}}) == "Strategy S11 Email check v3. Past success rate: 34% of 114 trades (past data, in-sample)"
    monkeypatch.setattr(emails, "measured", lambda s, r: None)
    assert emails.success_badge({"symbol": "EURUSD", "check": {}}) == "Strategy S11 Email check v3. Past success rate: untested"
    # with an out-of-sample book record, that comes first (strategy number and historical win rate)
    monkeypatch.setattr(bl, "email_label", lambda rules, sym: {"id": "S11", "name": "Email check v3", "trades": 150, "won_pct": 51.0,
                                                               "from": "2025-01-02", "to": "2026-11-20", "net_r": 0.04})
    assert emails.success_badge({"symbol": "GOLD", "check": {}}).startswith("Strategy S11 Email check v3: won 51% of 150 past out-of-sample trades")


def test_chart_draws_with_overlays():
    b = bars(90)
    k, d = cf.stoch_rsi([x["c"] for x in b])
    ov = {"stoch": (k, d), "delta": cf.delta(b), "ifvg": [{"side": "bear", "top": 150, "bot": 148, "i": 80}], "eq": 140,
          "smt": {"i1": 60, "p1": 120, "i2": 75, "p2": 118}, "partner": "US500", "sweep": {"i": 78, "p": 130, "side": "bull"},
          "zone": {"top": 150, "bot": 148, "kind": "FVG"}, "draw": 170}
    assert chart_png(card(), b, smc.detect(b), "t", ov)[:4] == b"\x89PNG"
