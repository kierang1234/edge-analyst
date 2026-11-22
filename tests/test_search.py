"""Strategy search (research/search): wide-stop rules use only earlier bars; stops come from earlier sessions' daily ATR."""
import json

import numpy as np
import pandas as pd

from tests.test_book import _intraday


def _key(o):
    return (o["i"], o["side"], o["type"], round(o.get("entry") or 0, 9), round(o.get("stop") or 0, 9), round(o.get("stop_dist") or 0, 9))


def test_wide_intraday_rules_never_use_later_bars():
    from quantscreen.bt.run import load_config
    from quantscreen.bt.wide import INTRADAY, orders
    df = _intraday(days=90, seed=7)
    seen = 0
    for rule in INTRADAY:
        cfg = load_config(f"setups/search/search_{rule}.json")
        full = orders(df, cfg)
        seen += len(full)
        if not full:
            continue
        cut = full[len(full) // 2]["i"] + 1
        part = orders(df.iloc[:cut + 1], cfg)
        assert [_key(o) for o in full if o["i"] < cut] == [_key(o) for o in part if o["i"] < cut], rule
        for o in full:
            assert o["exit_by"] is not None  # same day
            if o.get("stop") is not None:
                assert o["side"] * (o["entry"] - o["stop"]) > 0
    assert seen > 0


def test_daily_atr_comes_from_earlier_sessions_only():
    from quantscreen.bt.rules import day_info
    from quantscreen.bt.wide import _sessions
    df = _intraday(days=40, seed=3)
    a = _sessions(df, day_info(df))["datr"]
    df2 = df.copy()
    last = day_info(df)["starts"][-1]
    df2.iloc[last:, df2.columns.get_loc("High")] += 50  # change only the last session
    b = _sessions(df2, day_info(df2))["datr"]
    assert np.allclose(a, b, equal_nan=True)


def test_tsmom_exits_the_bar_after_the_close_below_the_average():
    from quantscreen.bt.wide import _daily
    n = 400
    c = np.r_[np.full(250, 100.0), np.linspace(100, 80, 30), np.linspace(80, 130, 60), np.linspace(130, 70, 60)]
    idx = pd.bdate_range("2015-01-01", periods=n, tz="UTC")
    df = pd.DataFrame({"Open": c, "High": c + 1, "Low": c - 1, "Close": c, "Volume": 1e6}, index=idx)
    od = _daily(df, {"entry": {"rule": "tsmom_200"}})
    assert od, "a cross above the 200-day average should signal"
    o = od[0]
    sma = df["Close"].rolling(200).mean().to_numpy()
    first_below = next(k for k in range(o["i"] + 1, n) if c[k] < sma[k])
    assert o["i"] + 1 + o["max_bars"] - 1 == first_below + 1


def test_search_specs_are_pinned():
    from quantscreen.book.walkforward import base_cfg
    import glob
    for f in glob.glob("setups/search/X*_v*.json"):
        base_cfg(json.load(open(f)))
