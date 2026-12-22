import json

from quantscreen import setuplist as SL
from quantscreen.journal import Journal, picks as P

CARD = {"key": "res:N3:US100:2026-12-14", "source": "research (daily)", "strategy": "N3", "name": "Turnaround Tuesday",
        "market": "US100", "side": "LONG", "entry": None, "stop": None, "t1": None, "t2": None,
        "order": "US100 closes Monday 1% down", "plan": {"type": "Market", "code": "US100-K7DH"}}
DAY = 1797206400  # 2026-12-14 00:00 UTC


def _paper(j, market="US100", day="2026-12-14", status="settled", r=0.12):
    return j.insert_plan(created_utc=DAY, source="paper", setup_id="best.N3.best", market=market, settle_tf="1d", direction="long",
                         entry_type="market", entry=100.0, stop=90.0, tp1=110.0, trigger_window_bars=1, max_hold_bars=1,
                         card_id=f"best:N3:best:{market}:{day}T00:00:00+00:00:1", status=status, triggered=1,
                         realised_r=r if status == "settled" else None, exit_reason="time" if status == "settled" else None)


def test_take_link_and_expire(tmp_path, monkeypatch):
    j = Journal(tmp_path / "j.db")
    monkeypatch.setattr(SL, "load", lambda: {"setups": [CARD, {**CARD, "key": "res:N3:EU50:2026-12-14", "market": "EU50",
                                                                "plan": {"code": "EU50-KREY"}}]})
    assert P.take("nope", journal=j, log=lambda *_: None) is None
    p = P.take("us100-k7dh", journal=j, now=DAY + 3600, log=lambda *_: None)
    assert p["status"] == "pending" and p["source"] == "pick" and not p["taken"]
    assert P.take("US100-K7DH", journal=j, log=lambda *_: None)["id"] == p["id"]      # once only
    e = P.take("EU50-KREY", journal=j, now=DAY + 3600, log=lambda *_: None)
    _paper(j, status="open")
    assert P.settle(journal=j, now=DAY + 86400, log=lambda *_: None) == {"settled": 0, "expired": 0, "waiting": 2}
    _paper(j, market="US500")                                                          # another market: never linked
    with j.conn() as c:
        c.execute("UPDATE plans SET status='settled', realised_r=0.12, exit_reason='time' WHERE source='paper' AND market='US100'")
    out = P.settle(journal=j, now=DAY + 5 * 86400, log=lambda *_: None)
    assert out == {"settled": 1, "expired": 1, "waiting": 0}
    assert j.get(p["id"])["realised_r"] == 0.12 and j.get(p["id"])["entry"] == 100.0
    assert j.get(e["id"])["status"] == "expired" and j.get(e["id"])["triggered"] == 0
    s = P.summary(journal=j)
    assert s["filled"] == 1 and s["expired"] == 1 and s["note"] == "far too few to judge"


def test_truncated_snapshot_still_links(tmp_path):
    """Picks taken before 17 Dec 2026 stored the whole card and the journal cut it at SNAPSHOT_MAX characters (broken JSON):
    the settler must still read the card's key and strategy, and new picks store a compact card that fits."""
    from quantscreen.journal.db import SNAPSHOT_MAX
    j = Journal(tmp_path / "j.db")
    big = {"card": {**CARD, "plan": {"type": "Market", "steps": ["x" * 300] * 30}}, "code": "US100-K7DH"}
    raw = json.dumps(big)
    assert len(raw) > SNAPSHOT_MAX
    pid = j.insert_plan(created_utc=DAY, source="pick", setup_id="pick.N3", market="US100", card_id="pick:" + CARD["key"],
                        settle_tf="1d", direction="long", entry_type="market", entry=0.0, stop=0.0, tp1=0.0,
                        trigger_window_bars=1, max_hold_bars=1, status="pending", snapshot=raw)
    p = j.get(pid)
    assert len(p["snapshot"]) <= SNAPSHOT_MAX
    c = P._card(p)
    assert c["key"] == CARD["key"] and c["strategy"] == "N3"
    _paper(j)
    assert P.settle(journal=j, now=DAY + 86400, log=lambda *_: None)["settled"] == 1


def test_take_stores_compact_card(tmp_path, monkeypatch):
    from quantscreen.journal.db import SNAPSHOT_MAX
    j = Journal(tmp_path / "j.db")
    monkeypatch.setattr(SL, "load", lambda: {"setups": [{**CARD, "brief": {"text": "y" * 9000}}]})
    p = P.take("US100-K7DH", journal=j, now=DAY + 3600, log=lambda *_: None)
    assert len(p["snapshot"]) < SNAPSHOT_MAX
    assert json.loads(p["snapshot"])["card"]["key"] == CARD["key"]


def test_links_cash_index_name(tmp_path, monkeypatch):
    """EU50 picks follow the short-term trial's trade stored under ^STOXX50E."""
    j = Journal(tmp_path / "j.db")
    monkeypatch.setattr(SL, "load", lambda: {"setups": [{**CARD, "key": "res:N3:EU50:2026-12-14", "market": "EU50"}]})
    p = P.take("US100-K7DH", journal=j, now=DAY + 3600, log=lambda *_: None)
    j.insert_plan(created_utc=DAY, source="paper", setup_id="short.N3.short", market="^STOXX50E", settle_tf="1d", direction="long",
                  entry_type="market", entry=100.0, stop=90.0, tp1=110.0, trigger_window_bars=1, max_hold_bars=1,
                  card_id="short:N3:short:^STOXX50E:2026-12-14T00:00:00+00:00:1", status="settled", triggered=1, realised_r=0.2,
                  exit_reason="time")
    assert P.settle(journal=j, now=DAY + 86400, log=lambda *_: None)["settled"] == 1
    assert j.get(p["id"])["realised_r"] == 0.2


def test_every_emailed_card_is_taken(tmp_path, monkeypatch):
    """No code needed: e-mailed cards without levels become picks once; unsent cards and cards with levels (alerts_book) don't."""
    j = Journal(tmp_path / "j.db")
    unsent = {**CARD, "key": "res:N3:EU50:2026-12-14", "market": "EU50"}
    levels = {**CARD, "key": "live:S26:UNG:x", "entry": 10.0, "stop": 9.0, "t1": 11.0}
    monkeypatch.setattr(SL, "load", lambda: {"setups": [CARD, unsent, levels]})
    kw = dict(journal=j, now=DAY + 3600, log=lambda *_: None, sent=lambda k: k != unsent["key"])
    assert P.take_emailed(**kw) == 1 and P.take_emailed(**kw) == 0
    assert [p["card_id"] for p in j.plans("source = ?", ("pick",))] == ["pick:" + CARD["key"]]


def test_expired_pick_settles_when_its_trade_closes_later(tmp_path):
    j = Journal(tmp_path / "j.db")
    p = P.take_card(CARD, journal=j, now=DAY + 3600, log=lambda *_: None)
    q = dict(journal=j, log=lambda *_: None)
    assert P.settle(now=DAY + 5 * 86400, **q)["expired"] == 1
    assert P.settle(now=DAY + 6 * 86400, **q) == {"settled": 0, "expired": 0, "waiting": 0}
    _paper(j, r=0.3)
    assert P.settle(now=DAY + 7 * 86400, **q)["settled"] == 1
    assert j.get(p["id"])["status"] == "settled" and j.get(p["id"])["realised_r"] == 0.3
