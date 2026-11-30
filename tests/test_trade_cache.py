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


def test_visitor_goes_before_background(monkeypatch):
    """A background build (scan, warm-up) waiting for the slot lets a visitor who arrives later go first."""
    order = []
    monkeypatch.setattr(P, "trade_pack", lambda q, b, o: (order.append(q), time.sleep(0.3), {"symbol": q})[2])
    monkeypatch.setattr(P, "decision_card", lambda s, m: {})
    monkeypatch.setattr(P, "backdrop", lambda *a: {})
    monkeypatch.setattr(P, "subordinate_legacy", lambda p: None)
    monkeypatch.setattr(P, "_BUILD_SEM", threading.BoundedSemaphore(1))
    ts = [threading.Thread(target=P._build_trade_now, args=("FIRST", None, None)),
          threading.Thread(target=P._build_trade_now, args=("BG", None, None), kwargs={"background": True}),
          threading.Thread(target=P._build_trade_now, args=("VISITOR", None, None))]
    ts[0].start(); time.sleep(0.05); ts[1].start(); time.sleep(0.1); ts[2].start()
    [t.join() for t in ts]
    assert order == ["FIRST", "VISITOR", "BG"]


def test_quick_then_full(monkeypatch):
    """Chart first: the quick answer has no Decision Card and is marked partial; the full build that follows reuses its
    trade_pack (no second download) and adds the card."""
    calls = []
    monkeypatch.setattr(P, "trade_pack", lambda q, b, o: (calls.append(q), {"symbol": q, "kind": "index", "price": 1.0})[1])
    monkeypatch.setattr(P, "decision_card", lambda s, m: {"action": "WAIT", "plain_english": "card"})
    monkeypatch.setattr(P, "backdrop", lambda *a: {"context": {}})
    P._TRADES.clear(); P._QUICK.clear()
    q = P.build_trade_quick("QQQ1")
    assert q["partial"] and q["decision"] is None
    time.sleep(0.5)
    full = P.build_trade("QQQ1")
    assert full["decision"]["plain_english"] == "card" and "partial" not in full
    assert calls == ["QQQ1"]  # trade_pack ran once
    P._TRADES.clear(); P._QUICK.clear()
