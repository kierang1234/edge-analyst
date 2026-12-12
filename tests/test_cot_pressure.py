"""Strategy search round 38: cot_pressure. Ranks use only COT releases public by the signal day; fills come the session after."""
import numpy as np
import pandas as pd

from quantscreen.bt.wide import _cot_pressure

SYMS = [f"S{i}" for i in range(12)]
CODES = {s: f"{i:06d}" for i, s in enumerate(SYMS)}
CFG = {"entry": {"rule": "cot_pressure", "top": 3, "stop_atr": 5, "trend_sma": 50, "min_ranked": 10, "cot_codes": CODES}}


def _cot(n_weeks=200, seed=5):
    rng = np.random.default_rng(seed)
    rows = []
    tues = pd.date_range("2012-01-03", periods=n_weeks, freq="7D")
    for s, c in CODES.items():
        hp = np.clip(0.5 + np.cumsum(rng.normal(0, 0.03, n_weeks)), 0.05, 0.95)
        for d, h in zip(tues, hp):
            rel = pd.Timestamp(d + pd.Timedelta(days=3)).tz_localize("America/New_York") + pd.Timedelta(hours=15, minutes=30)
            rows.append({"code": c, "as_of": d, "comm_long": 1000 * (1 - h), "comm_short": 1000 * h,
                         "public_utc": rel.tz_convert("UTC"), "public_uncertain": False})
    return pd.DataFrame(rows)


def _df(sym, n=1100, seed=1):
    rng = np.random.default_rng(seed + int(sym[1:]))
    idx = pd.bdate_range("2011-06-01", periods=n, tz="UTC")
    c = pd.Series(100 * np.exp(np.cumsum(rng.normal(0, 0.01, n))), index=idx)
    df = pd.DataFrame({"Open": c.shift(1).fillna(c.iloc[0]), "High": c * 1.01, "Low": c * 0.99, "Close": c}, index=idx)
    df.attrs.update(symbol=sym)
    return df


def _hp_on(cot, day):
    t = cot.copy()
    t["day"] = pd.to_datetime(t["public_utc"], utc=True).dt.tz_convert("America/New_York").dt.tz_localize(None).dt.normalize()
    t = t[(t["day"] <= day) & (t["day"] > day - pd.Timedelta(days=10))].sort_values("day").drop_duplicates("code", keep="last")
    return (t["comm_short"] / (t["comm_long"] + t["comm_short"])).set_axis(t["code"].map({v: k for k, v in CODES.items()})).sort_values()


def test_sides_follow_the_ranking_and_fill_after_the_release():
    cot = _cot()
    n = 0
    for sym in SYMS:
        df = _df(sym)
        for o in _cot_pressure(df, {**CFG, "_cot": cot}):
            d = df.index[o["i"]].tz_convert(None).normalize()
            assert d.weekday() == 4  # Friday release, Friday bar is the signal, Monday's open the fill
            assert df.index[o["i"] + 1].tz_convert(None).normalize() > d
            r = _hp_on(cot, d)
            assert sym in (set(r.index[-3:]) if o["side"] == 1 else set(r.index[:3]))
            assert o["flags"]["long"] == (o["side"] == 1)
            n += 1
    assert n > 20


def test_no_look_ahead():
    cot = _cot()
    cut = pd.Timestamp("2013-06-01")
    for sym in SYMS:
        df = _df(sym)
        full = _cot_pressure(df, {**CFG, "_cot": cot})
        late = cot.copy()
        late.loc[pd.to_datetime(late["public_utc"], utc=True).dt.tz_convert(None) >= cut, ["comm_long", "comm_short"]] = [1.0, 999.0]
        part = _cot_pressure(df, {**CFG, "_cot": late})
        keep = lambda os: [(o["i"], o["side"]) for o in os if df.index[o["i"] + 1].tz_convert(None) < cut - pd.Timedelta(days=1)]
        assert keep(full) == keep(part)


def test_shutdown_weeks_are_skipped():
    cot = _cot()
    cot["public_uncertain"] = True
    assert _cot_pressure(_df("S0"), {**CFG, "_cot": cot}) == []
