"""Stage 3: setups and the minute simulator (delays, missed setups, stop first, no look-ahead)."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from quantscreen.scanner import patterns as P
from quantscreen.scanner import setups as S
from quantscreen.scanner import simulate as M
from tests.test_scanner_patterns import walk

R = P.load_rules()
CFG = json.loads((Path(__file__).resolve().parents[1] / "research/live_scanner/prereg.json").read_text())
NONE = np.array([], dtype="int64")


def minutes(paths, day="2026-12-01"):
    """One session per list of (high, low) overrides on a flat 100.0 tape; index = minutes after 09:30."""
    rows, idx = [], []
    for d, over in zip(pd.bdate_range(day, periods=len(paths)), paths):
        t0 = pd.Timestamp(f"{d.date()} 09:30", tz="America/New_York")
        for k in range(390):
            o, h, l, c = over.get(k, (100, 100.05, 99.95, 100))
            rows.append((o, h, l, c)); idx.append(t0 + pd.Timedelta(minutes=k))
    return M.Minutes.of(pd.DataFrame(rows, columns=["Open", "High", "Low", "Close"], index=pd.DatetimeIndex(idx).tz_convert("UTC"), dtype=float))


def setup(side=1, tf="15m", at="10:30", entry=99.0, stop=98.0, target=102.0):
    if side < 0:
        entry, stop, target = 200 - entry, 200 - stop, 200 - target
    return S.Setup("sweep", tf, side, pd.Timestamp(f"2026-12-01 {at}", tz="America/New_York").tz_convert("UTC"), 0, entry, stop, target, "FVG", 1, (), "x", 2.5)


def go(paths, s=None, news=NONE, cost=0.0, **kw):
    return M.run(minutes(paths), s or setup(**kw), CFG, cost, 3.65, 3.65, news, 0.0)


DIP, TOP, LOW = (99.2, 99.3, 98.9, 99.1), (101.5, 102.2, 101.4, 102), (98.5, 98.6, 97.8, 98.2)
flip = lambda b: (200 - b[0], 200 - b[2], 200 - b[1], 200 - b[3])


# the BOS candle closes at 10:30 = minute 60; the scanner sees it from minute 76
@pytest.mark.parametrize("side", [1, -1])
def test_entry_is_the_open_two_minutes_after_the_alert(side):
    day = {90: DIP, 93: (99.4, 99.5, 99.3, 99.4), 120: TOP}
    x = go([{k: (v if side > 0 else flip(v)) for k, v in day.items()}], side=side)
    assert x["status"] == "traded" and x["why"] == "target"
    assert x["fill"] == pytest.approx(99.4 if side > 0 else 100.6)          # touched in minute 90, alert at 91, filled at minute 93's open
    assert x["r"] == pytest.approx(2.6) and x["r_perfect"] == pytest.approx(3.0)


def test_reached_before_the_scanner_could_know_is_missed():
    assert go([{70: DIP, 120: TOP}])["status"] == "missed"
    assert go([{75: DIP}])["status"] == "missed" and go([{76: DIP}])["status"] == "traded"
    assert go([{80: TOP, 90: DIP}])["status"] == "missed"                   # target went first


def test_expiry_after_eight_candles_and_at_the_close():
    assert go([{179: DIP}])["status"] == "traded" and go([{180: DIP}])["status"] == "expired"
    assert go([{}], at="15:50")["status"] == "expired"


def test_stop_while_waiting_is_a_loss_and_target_while_waiting_is_missed():
    x = go([{90: DIP, 91: LOW}])
    assert (x["why"], x["r"]) == ("stop before fill", -1)
    assert go([{90: DIP, 92: TOP}])["status"] == "missed"


def test_a_minute_touching_both_is_a_loss_and_gaps_fill_at_the_open():
    both = go([{90: DIP, 93: (99, 99, 99, 99), 100: (100, 103, 97, 100)}])
    assert (both["why"], both["r"]) == ("stop", -1)
    gap = go([{90: DIP, 93: (99, 99, 99, 99)}, {0: (97, 97.5, 96, 97)}], tf="1h")
    assert (gap["why"], gap["r_gross"]) == ("stop", -2)


def test_15m_is_flat_at_the_close_and_1h_holds_five_sessions_with_the_nightly_fee():
    fill = {90: DIP, 93: (99, 99, 99, 99)}
    a, b = go([fill, {}, {}, {}, {}, {}], cost=0.1), go([fill, {}, {}, {}, {}, {}], tf="1h", cost=0.1)
    assert a["why"] == b["why"] == "time" and (a["exit_time"] - a["entry_time"]) < pd.Timedelta(hours=6)
    assert b["exit_time"].date().isoformat() == "2026-12-07"               # Tuesday to Monday: the fifth session, six nights
    assert a["cost_r"] == pytest.approx(.099) and b["cost_r"] == pytest.approx(.099 + 99 * .01 * 6 / 100)


def test_news_blocks_the_alert_and_the_entry():
    at = lambda k: np.array([(pd.Timestamp("2026-12-01 09:30", tz="America/New_York") + pd.Timedelta(minutes=k)).value])
    assert go([{140: DIP}], news=at(100))["status"] == "news"               # WATCH due 24 minutes before the release
    assert go([{140: DIP}], news=at(160))["status"] == "news" and go([{100: DIP}], news=at(160))["status"] == "traded"


@pytest.fixture(scope="module")
def data():
    d, q = walk(3, 60), walk(13, 60)
    q[P.OHLC] = d[P.OHLC] * .5 + q[P.OHLC] * .5
    return d, q


def test_setups_are_consistent(data):
    xs = S.scan(*data, R, CFG, 0.01)
    assert {x.strategy for x in xs} >= {"sweep", "smt"} and {x.tf for x in xs} == {"15m", "1h"}
    for x in xs:
        assert x.side * (x.target - x.entry) > 0 > x.side * (x.stop - x.entry)
        c = x.entry * .0001
        assert (abs(x.target - x.entry) - c) / (abs(x.entry - x.stop) + c) >= 2 - 1e-9 and "structure and zone" in x.categories
        assert x.strategy != "sweep" or "sweep" in x.categories
        assert ("trend" in x.categories) == (x.trend == 1)


def test_setups_never_use_the_future(data):
    d, q = data
    full = S.scan(d, q, R, CFG, 0.01)
    n = 0
    for cut in range(300, len(d), 97):
        t = d.index[cut - 1] + P.M15
        want = [x for x in full if x.known <= t]
        assert S.scan(d.iloc[:cut], q.iloc[:cut], R, CFG, 0.01) == want, cut
        n += len(want)
    assert n > 50


def test_four_hour_candles_leave_out_the_forming_one():
    d = walk(5, 40)
    ends = lambda x: [t for t, _ in S.four_hour_bos(x, R)]
    full = ends(d)
    assert full
    t = full[-1]
    k = d.index.searchsorted(t)
    assert t in ends(d.iloc[:k]) and t not in ends(d.iloc[:k - 1])
