"""Daily AI desk and your-trades pattern finder: no network, fake model, made-up bars."""
import json

import numpy as np
import pandas as pd

from quantscreen.agents import desk_daily as dd
from quantscreen.agents import llm
from quantscreen.agents import yourtrades as yt


def _bars(n, freq, end="2026-12-04 20:00", seed=1, drift=0.0005):
    rng = np.random.default_rng(seed)
    idx = pd.date_range(end=pd.Timestamp(end, tz="UTC"), periods=n, freq=freq)
    c = 100 * np.exp(np.cumsum(rng.normal(drift, 0.01, n)))
    o = np.r_[c[0], c[:-1]]
    return pd.DataFrame({"Open": o, "High": np.maximum(o, c) * 1.002, "Low": np.minimum(o, c) * 0.998, "Close": c,
                         "Volume": rng.integers(1000, 5000, n).astype(float)}, index=idx)


class _Resp:
    status_code, text = 200, ""

    def __init__(self, body):
        self.b = body

    def json(self):
        return {"choices": [{"message": {"content": json.dumps(self.b)}}]}


def _fake_post(url, headers, model, messages, timeout, provider):
    p = messages[-1]["content"]
    if p.startswith("Judge"):
        return _Resp({"call": "Buy", "conviction": "4", "reasons": "trend up", "risks": ["FOMC"], "what_would_change_my_mind": "a close below"})
    if "researcher" in p:
        return _Resp({"case": "a case", "strongest_points": ["p1"]})
    return _Resp({"lean": "Slightly Bullish", "strength": 9, "points": [{"trend": "up"}, "x", "y", "z", "w", "v"]})


def _ev():
    d = _bars(300, "1D", end="2026-12-04")
    return {"market": "TEST", "daily": dd.daily_extras(d), "timeframes": {"1d": {}}, "macro": {}, "catalysts": {}, "system": {}}


def test_daily_extras_and_levels():
    ev = _ev()
    assert ev["daily"]["available"] and ev["daily"]["atr14"] > 0
    lv = dd.levels(ev, "BUY")
    assert lv["invalidation"] < lv["ref_close"]
    assert dd.levels(ev, "SELL")["invalidation"] > lv["ref_close"]
    assert dd.levels(ev, "HOLD")["invalidation"] is None


def test_run_market_tidies_loose_replies(tmp_path, monkeypatch):
    orig = llm.complete
    monkeypatch.setattr(llm, "complete", lambda m, s, b, post=None, providers=None: orig(m, s, b, post=_fake_post, providers=providers))
    res = dd.run_market(_ev(), providers=[("fake", "", "fake", {})])
    assert res["verdict"]["call"] == "BUY" and res["verdict"]["conviction"] == 4
    assert all(a["lean"] == "bullish" and a["strength"] == 5 and len(a["points"]) == 5 for a in res["analysts"].values())
    row = dd.record("TEST", _ev(), res, path=tmp_path / "d.db")
    assert row["call"] == "BUY" and row["state"] == "open"


def test_settle_and_scoreboard(tmp_path):
    p = tmp_path / "d.db"
    made = pd.Timestamp("2026-11-02 22:00", tz="UTC").timestamp()
    c = dd._conn(p)
    with c:
        for i, (m, call, ts) in enumerate((("A", "BUY", 1), ("B", "SELL", 1), ("C", "HOLD", -1))):
            c.execute("INSERT INTO desk_calls (id, created_utc, market, call, conviction, trend_sign, state) VALUES (?,?,?,?,?,?,?)",
                      (str(i), int(made), m, call, 3, ts, "open"))
    days = pd.bdate_range("2026-11-02", "2026-11-20")
    up = pd.Series(np.linspace(100, 110, len(days)), index=days)
    df = pd.DataFrame({"A": up, "B": up, "C": up})
    assert dd.settle(p, closes_fn=lambda ms: df) == 3
    rs = dd.rows(p)
    a = next(r for r in rs if r["market"] == "A")
    assert a["entry_date"] == "2026-11-03" and a["signed"] > 0  # first close after the call, then 5 sessions
    assert next(r for r in rs if r["market"] == "B")["signed"] < 0
    sb = dd.scoreboard(rs)
    assert sb["settled_buy_sell"] == 2 and sb["right_pct"] == 50.0 and "too few" in sb["label"]


def test_publish_without_secret(monkeypatch):
    monkeypatch.delenv("PUSH_SECRET", raising=False)
    assert dd.publish({"latest": []}).startswith("not published")


def test_features_no_lookahead():
    d = _bars(400, "1D", end="2026-12-04")
    h = _bars(3000, "1h", end="2026-12-04 20:00", seed=2)
    f1 = yt.features_1h(d, h)
    t = f1.index[-200]
    cut_d, cut_h = d[d.index < t - pd.Timedelta(days=2)], h[h.index + pd.Timedelta(hours=1) <= t]
    f2 = yt.features_1h(d.copy(), h[h.index <= h.index[-1]])
    # changing bars after t never changes the readings at t
    d3, h3 = d.copy(), h.copy()
    d3.loc[d3.index > t, ["Close", "High", "Low", "Open"]] *= 3
    h3.loc[h3.index >= t, ["Close", "High", "Low", "Open"]] *= 3
    f3 = yt.features_1h(d3, h3)
    cols = ["d_trend50", "d_ema", "h_ema", "h_atr"]
    pd.testing.assert_series_equal(f1.loc[t, cols], f3.loc[t, cols], check_names=False)
    assert len(cut_d) and len(cut_h) and len(f2)


def test_fingerprint_mine_and_simulate():
    d = _bars(400, "1D", end="2026-12-04")
    h = _bars(3000, "1h", end="2026-12-04 20:00", seed=2)
    f = yt.features_1h(d, h)
    t = f.index[-50]
    tr = {"market": "TEST", "direction": "long", "entry": 100, "stop": 99, "tp1": 102, "realised_r": 1.5, "created_utc": int(t.timestamp())}
    fp = yt.fingerprint(tr, f)
    assert fp["side"] == "long" and fp["_r_t1"] == 2.0 and fp["session"]
    tr["fp"] = fp
    m = yt.mine([tr, {**tr, "realised_r": -1.0}])
    assert m["with_readings"] == 2 and "far too few" in m["label"]
    rs = yt.simulate(f, h, yt.pattern_mask(f, fp), 1, 1.0, 2.0, lambda px: 0.0)
    assert all(r in (-1.0, 2.0) or -1.0 <= r <= 2.0 for r in rs)


def test_site_endpoints(monkeypatch):
    from fastapi.testclient import TestClient

    import app.server as srv
    from quantscreen.notify import push
    monkeypatch.setattr(push, "secret_ok", lambda g: g == "s3cret")
    monkeypatch.setattr(srv, "_aidesk_store", lambda: None)
    srv._AIDESK.clear()
    c = TestClient(srv.app)
    body = {"built_utc": "x", "latest": [{"market": "US100", "call": "HOLD"}], "record": {}}
    assert c.post("/api/agents/desk/ingest", json=body).status_code == 403
    assert c.post("/api/agents/mytrades").status_code in (403, 405)
    assert c.get("/api/agents/mytrades").status_code == 403
    assert c.post("/api/agents/desk/ingest", json={"x": 1}, headers={"X-Push-Secret": "s3cret"}).status_code == 400
    assert c.post("/api/agents/desk/ingest", json=body, headers={"X-Push-Secret": "s3cret"}).json()["saved"] == "memory"
    assert c.get("/api/agents/desk").json()["latest"][0]["call"] == "HOLD"
