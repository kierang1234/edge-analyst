"""Scanner patterns (stage 2): each definition on hand-made candles, and that cutting the future off changes nothing already known."""
import numpy as np
import pandas as pd
import pytest

from quantscreen.engine.smc import blocks as B
from quantscreen.scanner import patterns as P

R = P.load_rules()


def ts(day="2026-12-01", n=26, days=1):
    out = []
    for d in pd.bdate_range(day, periods=days):
        t = pd.Timestamp(f"{d.date()} 09:30", tz="America/New_York")
        out += [t + k * P.M15 for k in range(n)]
    return pd.DatetimeIndex(out).tz_convert("UTC")


def frame(rows, idx=None):
    df = pd.DataFrame(rows, columns=["Open", "High", "Low", "Close"], dtype=float)
    df["Volume"] = 100.0
    df.index = idx if idx is not None else ts(n=len(rows))
    return df


def flat(n, base=100.0):
    """Quiet candles one point tall: ATR = 1. No swing, gap or break."""
    return [[base, base + .5, base - .5, base]] * n


def pats(rows, idx=None, **kw):
    return P.analyse(frame(rows, idx), kw.pop("tf", "15m"), kw.pop("rules", R), **kw)


def walk(seed, days=30):
    idx = ts("2026-06-01", 26, days)
    g = np.random.default_rng(seed)
    c = 100 + np.cumsum(g.normal(0, .3, len(idx)) + (np.arange(len(idx)) % 26 == 0) * g.normal(0, 1, len(idx)))
    o = np.r_[100, c[:-1]] + g.normal(0, .03, len(idx))
    return frame(np.c_[o, np.maximum(o, c) + g.exponential(.12, len(idx)), np.minimum(o, c) - g.exponential(.12, len(idx)), c], idx)


# ---- FVG
def test_fvg_moves_from_open_to_partly_filled_to_filled():
    rows = flat(20) + [[100, 103, 100, 103], [103, 104.4, 102.5, 104], [104, 104.6, 103.5, 104.5], [104.5, 104.6, 102, 104], [104, 104.2, 100.4, 102]]
    p = pats(rows)
    z = next(z for z in p.fvgs if z.born == 21)
    assert (z.side, z.top, z.bot) == (1, 102.5, 100.5)
    assert [P.fvg_state(z, i, p.h, p.l) for i in (21, 22, 23, 24)] == ["open", "open", "partly filled", "filled"]


def test_fvg_is_invalidated_by_a_close_beyond_it():
    rows = flat(20) + [[100, 103, 100, 103], [103, 104, 102.5, 103.5], [103.5, 103.6, 99.9, 100]]
    p = pats(rows)
    z = next(z for z in p.fvgs if z.born == 21)
    assert P.fvg_state(z, 21, p.h, p.l) == "open" and P.fvg_state(z, 22, p.h, p.l) == "invalidated"


@pytest.mark.parametrize("low3,found", [(100.6, False), (100.9, True)])       # ATR about 1.1: the gap must be at least 0.15 of it
def test_fvg_minimum_size(low3, found):
    p = pats(flat(20) + [[100, 101.5, 100, 101.4], [101.4, 101.8, low3, 101.5]])
    assert any(z.born == 21 for z in p.fvgs) is found


def test_an_overnight_gap_is_not_an_fvg():
    rows = flat(26) + [[105, 105.5, 104.5, 105]] * 26
    assert pats(rows, ts(days=2)).fvgs == []
    loose = {**R, "fvg": {**R["fvg"], "consecutive": False}}
    assert pats(rows, ts(days=2), rules=loose).fvgs


# ---- structure
SWING = [[100, 100.6, 99.6, 100.4], [100.4, 101.5, 100.3, 101], [101, 101.1, 100.2, 100.5], [100.5, 100.8, 99.9, 100]]     # swing high 101.5


def test_bos_needs_a_close_and_displacement():
    wick = pats(flat(20) + SWING + [[100, 102, 99.9, 101.4]])
    assert wick.bos == []
    weak = pats(flat(20) + SWING + [[101.2, 101.7, 101.1, 101.6]])
    assert weak.bos == []
    p = pats(flat(20) + SWING + [[100, 102.2, 99.9, 102]])
    assert [(e.i, e.side, e.level) for e in p.bos] == [(24, 1, 101.5)]


def test_order_block_is_the_last_down_candle_with_wicks_and_dies_on_a_close_through():
    p = pats(flat(20) + SWING + [[100, 102.2, 99.9, 102], [102, 102.1, 99, 99.2]])
    z = p.order_blocks[0]
    assert (z.side, z.top, z.bot, z.born, z.src) == (1, 100.8, 99.9, 24, 23) and z.dead == 25


# ---- liquidity
def two_days(second):
    first = flat(10) + [[100, 100.5, 98, 100]] + flat(15)
    return pats(first + second, ts(days=2)[:26 + len(second)])


def test_previous_day_low_swept_then_closed_back_inside():
    p = two_days(flat(3) + [[100, 100, 97.7, 97.9], [97.9, 99, 97.5, 98.6]])
    s = [x for x in p.sweeps if "previous day low" in x.names]
    assert [(x.side, x.pierce, x.known, x.extreme, x.price) for x in s] == [(1, 29, 30, 97.5, 98)]


def test_a_run_through_the_level_or_a_mere_touch_is_not_a_sweep():
    run = two_days(flat(3) + [[100, 100, 97, 97.2], [97.2, 97.5, 96, 96.5], [96.5, 97, 96, 96.8], [96.8, 99, 96.8, 98.9]])
    touch = two_days(flat(3) + [[100, 100.2, 97.99, 100]])
    for p in (run, touch):
        assert not [x for x in p.sweeps if "previous day low" in x.names]


def test_previous_day_level_lasts_one_day():
    p = pats(flat(10) + [[100, 100.5, 98, 100]] + flat(15 + 26) + [[100, 100, 97.5, 99]], ts(days=3)[:53])
    assert not [x for x in p.sweeps if "previous day low" in x.names and x.price == 98]


def test_hourly_swing_is_usable_only_after_its_confirming_candle_closed():
    d = frame(flat(26 * 3), ts(days=3))
    d.iloc[9, 1] = 103                                                   # in the 11:30-12:30 candle, confirmed when 13:30-14:30 closes
    p = P.analyse(d, "15m", R)
    lv = [x for x in p.levels if x.name == "1h swing high" and x.price == 103]
    assert len(lv) == 1 and p.idx[lv[0].start].tz_convert("America/New_York").strftime("%H:%M") == "14:30"


def test_equal_lows_need_two_close_swings_with_nothing_lower_between():
    dip = [[100, 100.5, 98.0, 100]]
    p = pats(flat(16) + dip + flat(4) + [[100, 100.5, 98.05, 100]] + flat(4))
    assert [(x.price, x.start) for x in p.levels if x.name == "equal lows"] == [(98.0, 24)]
    apart = pats(flat(16) + dip + flat(4) + [[100, 100.5, 98.6, 100]] + flat(4))
    assert not [x for x in apart.levels if x.name == "equal lows"]


@pytest.mark.parametrize("day,asia_utc,open_utc", [("2026-03-05", 1, "14:30"), ("2026-03-12", 0, "13:30"), ("2026-10-28", 0, "13:30"), ("2026-11-05", 1, "14:30")])
def test_asia_and_london_levels_across_the_clock_changes(day, asia_utc, open_utc):
    t = pd.date_range(f"{day} 00:00", f"{day} 21:00", freq="15min", tz="UTC", inclusive="left")
    full = frame(flat(len(t)), t)
    full.loc[pd.Timestamp(f"{day} 0{asia_utc}:15", tz="UTC"), "High"] = 110            # 20:15 New York
    full.loc[pd.Timestamp(f"{day} 0{asia_utc + 6}:00", tz="UTC"), "Low"] = 90          # 02:00 New York: the first London candle
    full.loc[pd.Timestamp(f"{day} {asia_utc + 9:02d}:00", tz="UTC"), "Low"] = 80       # 05:00 New York: London is over
    p = P.analyse(P.regular(full), "15m", R, all_hours=full)
    lv = {x.name: x for x in p.levels}
    assert lv["Asia high"].price == 110 and lv["London low"].price == 90
    assert p.idx[lv["Asia high"].start].strftime("%H:%M") == open_utc


# ---- SMT and Power of 3
def low_pair(second, at=22):
    rows = flat(16) + [[100, 100.5, 98, 100]] + flat(5) + [[100, 100.5, second, 100]] + flat(3)
    return rows if at == 22 else rows[:16] + rows[16:17] + flat(at - 17) + rows[22:23] + flat(25 - at)


def test_smt_when_one_makes_a_lower_low_and_the_partner_a_higher_low():
    p = pats(low_pair(97.5), partner15=frame(low_pair(98.4)))
    assert [(x.side, x.prev, x.last, x.known) for x in p.smt] == [(1, 16, 22, 24)]
    assert pats(low_pair(97.5), partner15=frame(low_pair(97.6))).smt == []            # both lower: no divergence


def test_smt_needs_the_swings_within_three_candles():
    assert pats(low_pair(97.5, 19), partner15=frame(low_pair(98.4, 23))).smt == []


def po3(rally):
    big = [[100, 101.5, 98.5, 100.2], [100.2, 101.6, 98.6, 100]] * 8            # ATR 3
    quiet = [[100, 100.5, 99.5, 100]] * 3 + [[100, 100.8, 99.6, 100]] + [[100, 100.5, 99.5, 100]] * 3
    return pats(big + quiet + [[100, 100.2, 97.5, 99.8]] + rally)


def test_power_of_3_range_false_break_then_a_break_the_other_way():
    p = po3([[99.8, 104, 99.7, 103.9]])
    assert [(x.side, x.sweep, x.known, x.extreme) for x in p.power_of_3] == [(1, 23, 24, 97.5)]
    assert po3([[99.8, 100.2, 99.5, 100]]).power_of_3 == []


def test_power_of_3_must_hold_drops_a_false_break_that_was_not_false():
    beyond, held = [[99.8, 99.9, 97.2, 99.7], [99.7, 104, 99.6, 103.9]], [[99.8, 99.9, 97.6, 99.7], [99.7, 104, 99.6, 103.9]]
    assert len(po3(beyond).power_of_3) == 1
    strict = {**R, "power_of_3": {**R["power_of_3"], "must_hold": True}}
    out = []
    for rally in (beyond, held):
        big = [[100, 101.5, 98.5, 100.2], [100.2, 101.6, 98.6, 100]] * 8
        quiet = [[100, 100.5, 99.5, 100]] * 3 + [[100, 100.8, 99.6, 100]] + [[100, 100.5, 99.5, 100]] * 3
        out.append(len(pats(big + quiet + [[100, 100.2, 97.5, 99.8]] + rally, rules=strict).power_of_3))
    assert out == [0, 1]


def test_order_block_right_before_the_displacement():
    rows = flat(20) + SWING + [[100, 100.2, 99.0, 99.5], [99.5, 100.3, 99.4, 100.2], [100.2, 100.3, 99.8, 99.9], [99.9, 102.4, 99.8, 102.2]]
    near = {**R, "order_block": {**R["order_block"], "before": "displacement"}}
    assert pats(rows).order_blocks[0].src == 24 and pats(rows, rules=near).order_blocks[0].src == 26


# ---- 1h candles
def test_hourly_candles_start_at_half_past_and_exclude_the_forming_one():
    d = walk(1, 2)
    h = P.closed_hourly(d)
    assert [t.tz_convert("America/New_York").strftime("%H:%M") for t in h.index[:7]] == ["09:30", "10:30", "11:30", "12:30", "13:30", "14:30", "15:30"]
    assert len(h) == 14 and len(P.closed_hourly(d.iloc[:-1])) == 13 and len(P.closed_hourly(d.iloc[:6])) == 1
    assert h["High"].iloc[0] == d["High"].iloc[:4].max() and h["Volume"].iloc[6] == 200


def test_hourly_last_candle_on_a_half_day():
    t = pd.date_range("2026-12-24 09:30", "2026-12-24 13:00", freq="15min", tz="America/New_York", inclusive="left").tz_convert("UTC")
    assert len(P.closed_hourly(frame(flat(len(t)), t))) == 4


# ---- nothing sees the future
def known(p, upto, close_time):
    """Everything known by `close_time`, in terms that don't depend on how much data follows."""
    i = int(p.close_time.searchsorted(close_time, "right")) - 1
    z = lambda x: (x.side, x.top, x.bot, x.born, x.src)
    return {"bos": [(e.i, e.side, e.level) for e in p.bos if e.i <= i],
            "fvg": [z(x) + (P.fvg_state(x, i, p.h, p.l),) for x in p.fvgs if x.born <= i],
            "ob": [z(x) + (x.alive(i),) for x in p.order_blocks if x.born <= i],
            "sweep": [s for s in p.sweeps if s.known <= i], "smt": [s for s in p.smt if s.known <= i],
            "po3": [s for s in p.power_of_3 if s.known <= i],
            "levels": sorted((x.name, x.side, x.price, x.start) for x in p.levels if x.start <= i)}


@pytest.mark.parametrize("tf", ["15m", "1h"])
@pytest.mark.parametrize("seed", [1, 2])
def test_cutting_the_future_changes_nothing_already_known(tf, seed):
    d, q = walk(seed), walk(seed + 10)
    q[P.OHLC] = d[P.OHLC] * .5 + q[P.OHLC] * .5
    rules = R if seed == 1 else {**R, "order_block": {**R["order_block"], "before": "displacement"}, "power_of_3": {**R["power_of_3"], "must_hold": True}}
    full, seen = P.analyse(d, tf, rules, q), set()
    for cut in range(120, len(d), 23):
        part = P.analyse(d.iloc[:cut], tf, rules, q.iloc[:cut])
        t = d.index[cut - 1] + P.M15
        a, b = known(full, cut, t), known(part, cut, t)
        assert a == b, cut
        seen |= {k for k, v in a.items() if v}
    assert seen >= {"bos", "fvg", "ob", "sweep", "levels", "smt"}


def test_rules_file_has_the_approved_numbers():
    assert (R["atr"], R["swing_candles"], R["fvg"]["min_atr"], R["sweep"]["min_atr"], R["sweep"]["within"], R["bos"]["body_atr"]) == (14, 2, .15, .05, 3, 1.2)
    assert R["smt"]["match_candles"] == 3 and R["power_of_3"]["bos_within"] == 12
    assert B.SESSIONS_ET["asia"] == ((20, 0), (24, 0)) and B.SESSIONS_ET["london"] == ((2, 0), (5, 0))
