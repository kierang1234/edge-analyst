"""Live virtual test of the user's ICT model: Ctx filled from given frames (no network), signals only from the start date, closed trades
frozen once, statuses by the registered rules."""
import numpy as np
import pandas as pd

from research.search import user_ict_forward as F
from tests.test_user_ict import _walk


def _frames(seed):
    m5 = _walk(seed, days=90)
    ny = m5.index.tz_convert("America/New_York")
    b = (ny.hour * 60 + ny.minute - 570) // 60
    g = m5.groupby([pd.to_datetime(ny.date), b])
    h1 = pd.DataFrame({"Open": g["Open"].first(), "High": g["High"].max(), "Low": g["Low"].min(), "Close": g["Close"].last(),
                       "Volume": g["Volume"].sum(), "ts": g["Close"].apply(lambda x: x.index[0])}).reset_index(drop=True).set_index("ts")
    d = m5.groupby(pd.to_datetime(ny.date)).agg({"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"})
    return m5, h1, d


def test_fill_ctx_uses_only_earlier_data():
    from research.rulebook.ctx import Ctx
    m5, h1, d = _frames(1)
    ctx = Ctx("T", "5m", df=m5)
    F.fill_ctx(ctx, h1, d)
    s0 = ctx.day_start[10]
    day = pd.Timestamp(ctx.date[s0])
    prevd = d[d.index < day].iloc[-1]
    assert ctx.days[s0]["PDH"] == prevd["High"] and ctx.days[s0]["PDL"] == prevd["Low"]
    # 4H values at the session's first bar come from 4H bars that closed before it
    four = F.four_hour(h1)
    done = four[four.index < ctx.idx[s0] - pd.Timedelta(hours=2)]
    assert len(done) and np.isfinite(ctx.htf["4h"]["trend"][s0])
    # cutting the 5m bars after a bar leaves that bar's bias and 4H readings unchanged
    k = ctx.day_start[20] + 7
    c2 = Ctx("T", "5m", df=m5.iloc[:k + 1])
    F.fill_ctx(c2, h1[h1.index <= m5.index[k]], d[d.index < pd.Timestamp(ctx.date[k])])
    assert c2.bias[k] == ctx.bias[k] and np.allclose(c2.htf["4h"]["trend"][k], ctx.htf["4h"]["trend"][k], equal_nan=True)


def test_run_freezes_and_counts_from_start(tmp_path, monkeypatch):
    monkeypatch.setattr(F, "OUT", tmp_path / "out.json")
    monkeypatch.setattr(F, "FROZEN", tmp_path / "frozen.csv.gz")
    monkeypatch.setattr(F, "START", pd.Timestamp("2021-02-15"))
    frames = {s: _frames(i) for i, s in enumerate(("QQQ", "SPY"))}
    out = F.run(frames, log=lambda *a: None)
    n1 = sum(c["closed"] for c in out["cells"])
    for t in out["virtual_trades"]:
        assert pd.Timestamp(t["signal_time"]) >= pd.Timestamp("2021-02-15", tz="UTC") and t["prefix"] == "uict"
    out2 = F.run(frames, log=lambda *a: None)
    assert sum(c["closed"] for c in out2["cells"]) == n1  # a re-run adds nothing twice
    assert all(c["status"] in ("TESTING", "DROPPED", "KEPT") for c in out2["cells"])


def test_status_rules():
    days = np.array([f"2027-01-{i % 28 + 1:02d}" for i in range(40)])
    assert F.status(np.full(10, 1.0), days[:10], False)["status"] == "TESTING"
    assert F.status(np.full(30, -0.1), days[:30], False)["status"] == "DROPPED"
    assert F.status(np.full(5, 1.0), days[:5], True)["status"] == "DROPPED"  # sticky
