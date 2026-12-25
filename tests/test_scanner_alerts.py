"""Stage 4: WATCH / ENTRY / CANCELLED, the alert rules, limits, restarts and e-mails. No network, nothing is sent."""
import json
import re
from pathlib import Path

import pandas as pd
import pytest

from quantscreen.scanner import __main__ as R
from quantscreen.scanner import engine as E
from quantscreen.scanner import mail
from quantscreen.scanner import patterns as P
from quantscreen.scanner import setups as S
from quantscreen.scanner.store import AlertStore

ROOT = Path(__file__).resolve().parents[1]
CFG, RULES, OPTS = json.loads((ROOT / "research/live_scanner/prereg.json").read_text()), P.load_rules(), E.load_options()
KNOWN = pd.Timestamp("2026-12-01 16:00", tz="UTC")
NOW = KNOWN + pd.Timedelta(minutes=15, seconds=20)
ALL = ("trend", "sweep", "structure and zone", "momentum", "volume", "SMT")
at = lambda m, s=0: KNOWN + pd.Timedelta(minutes=m, seconds=s)


def setup(n=0, side=1, cats=ALL[:3], strategy="sweep", known=KNOWN, tf="15m"):
    e, s, t = (99.0, 98.0, 102.0) if side > 0 else (101.0, 102.0, 98.0)
    iso = [(known - pd.Timedelta(minutes=15 * k)).isoformat() for k in range(1, 9)]
    marks = {"zone": [iso[2], 98.8, 99.2], "bos": [iso[5], 100.2, iso[0]], "sweep": [iso[3], s, 98.4, "previous day low"]}
    return S.Setup(strategy, tf, side, known, 5, e, s, t, "FVG", 1 if "trend" in cats else -1, tuple(cats), f"anchor {n}", 2.9, marks)


def candles():
    idx = pd.date_range(KNOWN - pd.Timedelta(minutes=15 * 6), KNOWN, freq="15min", inclusive="left")
    return pd.DataFrame({"Open": 100.0, "High": 100.5, "Low": 99.5, "Close": 100.0, "Volume": 1.0}, index=idx)


@pytest.fixture
def eng(monkeypatch, tmp_path):
    e = E.Engine(CFG, RULES, OPTS, {m: (0.02, 0.01) for m in CFG["markets"]}, {}, AlertStore(tmp_path / "a.db"))
    e.got, e.found = [], [setup()]
    e.emit = lambda k, a: e.got.append((k, a["id"], a["reason"]))
    monkeypatch.setattr(S, "scan", lambda *a: e.found)
    return e


def quiet(e, market="US100", upto=15, price=100.0):
    for k in range(upto + 1):
        e.price(market, at(k), price, price, .01)


def new(e, *found, now=NOW, healthy=(True, "live"), market="US100"):
    e.found = list(found) or e.found
    return e.candles(market, now, candles(), None, healthy)


def states(e):
    return [k for k, *_ in e.got]


# ---- the three alerts
def test_watch_then_entry_only_when_the_ask_reaches_it(eng):
    quiet(eng)
    a = new(eng)[0]
    assert states(eng) == ["WATCH"] and a["state"] == "WATCH" and a["rule"] == "B"
    eng.price("US100", at(17), 99.005, 99.005, .01)                  # mid is close, but the ask is 99.015
    assert states(eng) == ["WATCH"]
    eng.price("GOLD", at(18), 90, 90, .01)                           # another market's price does nothing
    eng.price("US100", at(18), 98.98, 98.98, .01)
    assert states(eng) == ["WATCH", "ENTRY"] and not eng.watching
    eng.price("US100", at(19), 98.5, 98.5, .01)
    assert states(eng) == ["WATCH", "ENTRY"]                         # once


def test_short_is_the_mirror(eng):
    quiet(eng)
    new(eng, setup(side=-1))
    eng.price("US100", at(17), 101.005, 101.005, .01)
    assert states(eng) == ["WATCH"]
    eng.price("US100", at(18), 101.02, 101.02, .01)
    assert states(eng)[-1] == "ENTRY"


def test_cancelled_when_the_target_goes_first_or_it_expires(eng):
    quiet(eng)
    new(eng)
    eng.price("US100", at(17), 102, 102, .01)
    assert states(eng) == ["WATCH", "CANCELLED"] and "target" in eng.got[-1][2]
    new(eng, setup(1))
    assert eng.clock(at(119)) == [] and eng.clock(at(120))[0]["reason"].startswith("expired")


def test_cancelled_when_prices_were_lost(eng):
    quiet(eng)
    new(eng)
    eng.price("US100", at(16), 100, 100, .01)
    eng.price("US100", at(22, 30), 98.9, 98.9, .01)
    assert states(eng) == ["WATCH", "CANCELLED"] and "lost" in eng.got[-1][2]


# ---- never sent
def test_missed_while_the_candle_was_on_its_way(eng):
    quiet(eng)
    eng.seen["US100"].append((at(15, 10), 98.9, 98.9, .01))
    assert "entry was reached" in new(eng)[0]["reason"] and eng.got == []


def test_prices_not_seen_during_the_wait_means_no_alert(eng):
    assert "weren't seen" in new(eng)[0]["reason"]
    quiet(eng, upto=5)
    assert "weren't seen" in new(eng, setup(1))[0]["reason"] and eng.got == []


def test_news_stale_feed_and_weak_setups_are_held_back(eng):
    quiet(eng)
    assert new(eng, setup(1), healthy=(False, "no fresh price"))[0]["reason"] == "live feed: no fresh price"
    assert new(eng, setup(2, cats=ALL[1:3]))[0]["reason"].startswith("rule: only 2")
    eng.news = lambda t: "FOMC at 19:00"
    assert new(eng, setup(3))[0]["reason"] == "news: FOMC at 19:00"
    assert eng.got == [] and len(eng.store.rows("state = 'NOT SENT'")) == 3


def test_entry_close_to_news_is_cancelled(eng):
    quiet(eng)
    new(eng)
    eng.news = lambda t: "FOMC at 19:00"
    eng.price("US100", at(18), 98.9, 98.9, .01)
    assert states(eng) == ["WATCH", "CANCELLED"] and "FOMC" in eng.got[-1][2]


def test_no_duplicates(eng):
    quiet(eng)
    new(eng)
    assert new(eng) == []                                             # the same setup again
    assert new(eng, setup(9, strategy="smt"))[0]["reason"].startswith("duplicate")
    quiet(eng, "GOLD")
    assert new(eng, setup(9), market="GOLD")[0]["state"] == "WATCH"


def test_five_a_day(eng):
    quiet(eng)
    for k in range(6):
        a = new(eng, setup(k))[0]
        if a["sent"]:
            eng._end(a, "CANCELLED", at(16), "test")
    assert states(eng).count("WATCH") == 5 and a["reason"].startswith("limit")


# ---- the rules
def test_rules_a_b_and_the_block():
    s = setup()
    g, p = E.group_keys("sweep", "index", "15m", 1, KNOWN)
    assert (g, p) == ("sweep|index|15m|with|am", "sweep|index|15m")
    r = lambda n, avg: {"n": n, "avg_r": avg, "win": .4}
    c = lambda rec, x=s: E.classify(x, "index", rec, 3, 100)[0]
    assert c({}) == "B" and c({}, setup(cats=ALL[1:3])) == "none"
    assert c({g: {"all": r(100, .1), "unseen": r(100, .1)}}, setup(cats=ALL[:1] + ALL[2:3])) == "A"
    assert c({g: {"all": r(150, .1), "unseen": r(99, .1)}}) == "B"
    assert c({p: {"all": r(100, -.01), "unseen": r(0, 0)}}) == "blocked"
    assert c({g: {"all": r(100, -.01), "unseen": r(0, 0)}}) == "blocked" and c({p: {"all": r(99, -.5), "unseen": r(0, 0)}}) == "B"


def test_news_window_and_missing_calendar():
    ev = [{"title": "FOMC Statement", "country": "USD", "date": "2026-12-09T14:00:00-05:00", "impact": "High"},
          {"title": "Small thing", "country": "USD", "date": "2026-12-09T10:00:00-05:00", "impact": "Low"}]
    n = E.news_check(CFG, lambda: ev)
    t = lambda x: pd.Timestamp(f"2026-12-09 {x}", tz="America/New_York").tz_convert("UTC")
    assert [bool(n(t(x))) for x in ("13:29", "13:31", "14:14", "14:16", "10:00")] == [False, True, True, False, False]
    assert "19:00" in n(t("14:00")) and "can't be read" in E.news_check(CFG, lambda: None)(t("12:00"))


# ---- saving
def test_restart_keeps_watching(eng, tmp_path):
    quiet(eng)
    new(eng)
    e2 = E.Engine(CFG, RULES, OPTS, eng.costs, {}, AlertStore(tmp_path / "a.db"), emit=lambda k, a: eng.got.append((k, a["id"], "")))
    assert len(e2.watching) == 1
    e2.price("US100", at(18), 98.9, 98.9, .01)
    assert states(eng) == ["WATCH", "ENTRY"] and e2.store.rows()[0]["state"] == "ENTRY"


def test_online_copy_waits_and_retries(eng, tmp_path):
    from quantscreen.journal import Journal
    quiet(eng)
    a = new(eng)[0]

    class Down:
        def conn(self):
            raise OSError("no network")
    with pytest.raises(OSError):
        eng.store.copy_online(Down())
    j = Journal(tmp_path / "j.db")
    assert eng.store.copy_online(j) == 1 and eng.store.copy_online(j) == 0
    eng._end(a, "CANCELLED", at(20), "test")
    assert eng.store.copy_online(j) == 1
    with j.conn() as c:
        assert [dict(r)["state"] for r in c.execute("SELECT state FROM scanner_alerts").fetchall()] == ["CANCELLED"]


# ---- the e-mails
REC = json.loads((ROOT / "backtests/research/live_scanner_records.json").read_text())


@pytest.mark.parametrize("kind", ["WATCH", "ENTRY", "CANCELLED"])
def test_email_says_what_the_brief_asked_for(eng, kind):
    quiet(eng)
    a = new(eng)[0]
    a["entry_utc"] = at(18).isoformat()
    a["reason"] = "expired: price never reached the entry" if kind == "CANCELLED" else ""
    png = mail.chart(a, candles(), 99.0)
    m = mail.build(kind, a, REC, png, 99.0, 40.0)
    assert png[:4] == b"\x89PNG" and m["subject"] == f"[PAPER TEST] {kind}: US Tech 100 BUY idea, 15m"
    text = re.sub("<[^>]+>", " ", m["html"])
    assert "lost money in testing" in text and "Demo only" in text
    if kind == "CANCELLED":
        assert m["push"] is False and not m["images"] and "never reached" in text
        return
    for want in ("99.00", "98.00", "102.00", "3,960.0", "2.9R", "18:00", "Type B", "What lined up", "What argues against it", "Check the price on Trading 212",
                 "Limited data", "on average over", "No SMT divergence", "-0.11R on average over 132 alerts"):
        assert want in text, want
    for never in ("probability", "confidence", "chance of", "guarantee"):
        assert never not in text.lower()


def test_a_failed_email_does_not_stop_the_scanner(eng, tmp_path):
    class Svc:
        cfg = {"markets": {"US100": {"epic": "QQQ"}}, "backfill_days": 60}
        markets = {"US100": type("M", (), {"quote": None})()}

        class store:
            load = staticmethod(lambda *a, **k: candles())
        feed = type("F", (), {"name": "x"})()
    logs = []

    def boom(m):
        raise OSError("mail server down")
    r = R.Runner(Svc(), eng, CFG, REC, send=boom, log=logs.append)
    quiet(eng)
    new(eng)
    r.out.shutdown(wait=True)
    assert any("e-mail" in x and "OSError" in x for x in logs) and len(eng.watching) == 1


def test_runner_scans_each_candle_once_and_waits_for_the_partner(eng):
    clock = [NOW]
    M = lambda t: type("M", (), {"ready": True, "last": {"15m": t}, "quote": None})()
    last = KNOWN - P.M15

    class Svc:
        cfg = {"markets": {"US100": {"epic": "QQQ"}, "US500": {"epic": "SPY"}}, "backfill_days": 60}
        markets = {"US100": M(last), "US500": M(last - P.M15)}

        class store:
            load = staticmethod(lambda *a, **k: candles())
        feed = type("F", (), {"name": "x"})()
        clock = staticmethod(lambda: clock[0])
        health = staticmethod(lambda m: (True, "live"))
    n = []
    eng.candles = lambda *a: n.append(a) or []
    r = R.Runner(Svc(), eng, CFG, REC, log=lambda *a: None)
    r.scan_due()
    assert n == []                                                    # the S&P candle isn't here yet
    Svc.markets["US500"].last["15m"] = last
    r.scan_due(), r.scan_due()
    assert len(n) == 1
    late = R.Runner(Svc(), eng, CFG, REC, log=lambda *a: None)
    clock[0] = NOW + pd.Timedelta(minutes=30)
    late.scan_due()
    assert len(n) == 1                                                # an old candle found on starting isn't news


def test_one_error_does_not_end_the_day(eng):
    from quantscreen.livefeed.base import Quote
    logs, n = [], []
    M = lambda: type("M", (), {"ready": True, "last": {"15m": KNOWN - P.M15}, "quote": None})()

    class Svc:
        cfg = {"markets": {"US100": {"epic": "QQQ"}, "GOLD": {"epic": "GLD"}}, "backfill_days": 60}
        markets = {"US100": M(), "GOLD": M()}

        class store:
            load = staticmethod(lambda *a, **k: candles())
        feed = type("F", (), {"name": "x"})()
        clock = staticmethod(lambda: NOW)
        health = staticmethod(lambda m: (True, "live"))

    def scan(m, *a):
        n.append(m)
        if m == "US100":
            raise ValueError("odd candle")
        return []
    eng.candles = scan
    eng.price = lambda *a: 1 / 0
    r = R.Runner(Svc(), eng, CFG, REC, log=logs.append)
    r.scan_due()
    r.on_quote("US100", Quote("QQQ", 100, 100, NOW)), r.on_quote("US100", Quote("QQQ", 100, 100, NOW))
    assert n == ["US100", "GOLD"] and sum("ERROR" in x for x in logs) == 2       # gold is still scanned; a repeat isn't logged again


def test_a_trade_print_still_pays_the_usual_spread(eng):
    from quantscreen.livefeed.base import Quote
    seen = []
    eng.price = lambda m, t, lo, hi, half: seen.append(half)
    svc = type("Svc", (), {"cfg": {"markets": {"US100": {"epic": "QQQ"}}}, "clock": staticmethod(lambda: NOW)})()
    r = R.Runner(svc, eng, CFG, REC, log=lambda *a: None)
    r.on_quote("US100", Quote("QQQ", 100, 100, NOW))
    r.on_quote("US100", Quote("QQQ", 100, 100.04, NOW))
    assert seen == [pytest.approx(100 * eng.costs["US100"][1] / 200), pytest.approx(.02)]


def test_scanner_code_cannot_order():
    for f in (ROOT / "quantscreen/scanner").glob("*.py"):
        code = f.read_text().lower()
        for word in ("/orders", "/positions", "submit_order", "place_order", "paper-api", "api.alpaca.markets", "requests.post"):
            assert word not in code, (f.name, word)


def test_stops_by_the_clock_even_if_the_mac_slept(monkeypatch):
    import asyncio
    import time
    t = [pd.Timestamp("2026-12-01 20:00", tz="UTC")]
    monkeypatch.setattr(R, "now_utc", lambda: t[0])
    nap = asyncio.sleep

    async def asleep(s):                                   # each short wait turns out to be an hour with the lid shut
        t[0] += pd.Timedelta(hours=1)
        await nap(0)
    ended = []

    class Forever:
        out = type("O", (), {"shutdown": lambda self, wait: None})()

        async def run(self):
            await nap(30)
        loop = run

        def tell(self, stopped=False):
            ended.append(stopped)
    monkeypatch.setattr(R.asyncio, "sleep", asleep)
    t0 = time.time()
    asyncio.run(R.go(Forever(), Forever(), 65))
    assert ended == [True] and time.time() - t0 < 5
