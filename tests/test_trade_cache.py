"""build_trade: one build per key at a time, stale pack served at once while a fresh one builds (website speed, 30 Nov 2026)."""
import threading
import time

from app import pack as P


def test_single_flight_and_stale(monkeypatch):
    calls = []

    def fake(query, bp, off, background=False):
        calls.append(query)
        time.sleep(0.2)
        return {"symbol": query, "n": len(calls)}
    monkeypatch.setattr(P, "_build_trade_now", fake)
    P._TRADES.clear()
    out = []
    ts = [threading.Thread(target=lambda: out.append(P.build_trade("ZZZ"))) for _ in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert len(calls) == 1 and all(o["n"] == 1 for o in out)  # four visitors, one build

    key = next(iter(P._TRADES))
    P._TRADES[key] = (time.time() - 120, P._TRADES[key][1])  # 2 minutes old
    s = P.build_trade("ZZZ", allow_stale=True)
    assert s["cache_age_s"] >= 119 and s["n"] == 1  # old copy at once
    time.sleep(0.5)
    assert len(calls) == 2 and P.build_trade("ZZZ")["n"] == 2  # rebuilt in the background
    P._TRADES[key] = (time.time() - 3600, P._TRADES[key][1])  # too old to show: build now
    assert "cache_age_s" not in P.build_trade("ZZZ", allow_stale=True)
    P._TRADES.clear()
