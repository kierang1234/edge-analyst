"""Live ICT alerts: today's setups from the live-test cells, one alert per signal, fresh only, nothing from bars after the signal."""
import pandas as pd

from research.search import user_ict_live as L
from tests.test_user_ict_forward import _frames


def _find():
    for seed in range(6):
        fr = _frames(seed)
        days = sorted({d for d in pd.to_datetime(fr[0].index.tz_convert("America/New_York").date)})
        for day in days[30:]:
            s = L.market_setups("QQQ", fr, day)
            if s:
                return fr, day, s
    raise AssertionError("no setup in the synthetic data")


def test_setups_alerts_and_no_lookahead():
    fr, day, s = _find()
    assert all(pd.Timestamp(x["signal_utc"], unit="s", tz="UTC").tz_convert("America/New_York").normalize().tz_localize(None) == day for x in s)
    a = s[0]
    out = {"setups": [{**x, "cfd": "US100"} for x in s]}
    t = pd.Timestamp(a["signal_utc"], unit="s", tz="UTC")
    msgs = L.alerts(out, t + pd.Timedelta(minutes=5))
    same = {(x["market"], x["side"], x["signal_utc"]) for x in s if x["signal_utc"] == a["signal_utc"]}
    assert len([m for m in msgs if m["tag"].endswith(str(a["signal_utc"]))]) == len(same) and "not proven" in msgs[0]["title"]
    assert not [m for m in L.alerts(out, t + pd.Timedelta(minutes=L.FRESH_MIN + 1)) if m["tag"].endswith(str(a["signal_utc"]))]
    # cut every bar after the signal bar: the same setup (side, stop, targets) is found
    m5, h1, d = fr
    cut = m5[m5.index < t]
    s2 = L.market_setups("QQQ", (cut, h1[h1.index + pd.Timedelta(hours=1) <= t], d[d.index < day]), day)
    k = [(x["cell"], x["side"], x["stop"], x["t1"]) for x in s2 if x["signal_utc"] == a["signal_utc"]]
    assert (a["cell"], a["side"], a["stop"], a["t1"]) in k


def test_session_window():
    assert L.in_session(pd.Timestamp("2026-12-11 15:00", tz="UTC"))
    assert not L.in_session(pd.Timestamp("2026-12-11 13:00", tz="UTC"))
    assert not L.in_session(pd.Timestamp("2026-12-12 15:00", tz="UTC"))  # Saturday
