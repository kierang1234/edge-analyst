"""Live feed (stage 1): demo-only and read-only, closed candles only, reconnects, backfills, pauses on stale data. No internet:
a fake REST side and a real WebSocket server on this machine."""
import asyncio
import json
import re
from pathlib import Path

import pandas as pd
import pytest
import websockets

from quantscreen.data.store import BarStore
from quantscreen.livefeed import alpaca as A
from quantscreen.livefeed import capital as C
from quantscreen.livefeed.__main__ import first_day, table
from quantscreen.livefeed.base import FeedError, LoginError, Quote, load_config
from quantscreen.livefeed.service import FeedService

ENV = {"CAPITAL_DEMO_API_KEY": "KEY-SECRET", "CAPITAL_DEMO_LOGIN": "me@example.test", "CAPITAL_DEMO_PASSWORD": "PASS-SECRET"}
CFG = {"timeframes": ["15m", "1h"], "backfill_days": 2, "stale_seconds": 60, "candle_grace_seconds": 90,
       "markets": {"US100": {"epic": "US100", "name": "US Tech 100"}, "GOLD": {"epic": "GOLD", "name": "Gold"}}}


def T(s):
    return pd.Timestamp(s, tz="UTC")


class Reply:
    def __init__(self, status=200, body=None, headers=None):
        self.status_code, self._body, self.headers = status, body or {}, headers or {}

    def json(self):
        return self._body


class Http:
    """Capital.com's REST side: candles for every step from `since`, INCLUDING the one still forming."""
    def __init__(self, since="2020-01-01"):
        self.calls, self.since, self.logins, self.status, self.expire, self.busy = [], T(since), 0, "TRADEABLE", False, 0

    def request(self, method, url, params=None, json=None, headers=None, **kw):
        assert url.startswith("https://demo-api-capital.backend-capital.com/api/v1/") and kw["allow_redirects"] is False
        path = url.split("/api/v1")[1]
        self.calls.append((method, path, params))
        if path == "/session":
            self.logins += 1
            self.expire = False
            return Reply(headers={"CST": f"c{self.logins}", "X-SECURITY-TOKEN": "t"})
        if self.expire:
            return Reply(401)
        if self.busy:
            self.busy -= 1
            return Reply(429)
        if path.startswith("/markets/"):
            return Reply(body={"instrument": {"name": "X"}, "snapshot": {"marketStatus": self.status, "bid": 1, "offer": 2}})
        a, b = T(params["from"]), T(params["to"])
        ts = pd.date_range(a, b, freq={"MINUTE_15": "15min", "HOUR": "1h"}[params["resolution"]])
        ts = ts[ts >= self.since]
        assert len(ts) <= params["max"] <= 1000
        if not len(ts):
            return Reply(404)
        p = {"bid": 10.0, "ask": 10.5}
        return Reply(body={"prices": [{"snapshotTimeUTC": t.strftime("%Y-%m-%dT%H:%M:%S"), "openPrice": p, "highPrice": p, "lowPrice": p,
                                       "closePrice": p, "lastTradedVolume": 7} for t in ts]})


def feed(http=None, **kw):
    return C.CapitalFeed(http=http or Http(), env=kw.pop("env", ENV), sleep=lambda s: None, **kw)


# ---- never trades, never leaks
@pytest.mark.parametrize("method,path", [("POST", "/positions"), ("GET", "/positions"), ("POST", "/workingorders"), ("DELETE", "/positions/1"),
                                         ("PUT", "/session"), ("POST", "/markets"), ("GET", "/markets/../positions"), ("GET", "/accounts"),
                                         ("POST", "/session/x"), ("GET", "/prices/US100/../../positions"), ("GET", "/positions?x=/markets")])
def test_only_market_data_requests_leave(method, path):
    h = Http()
    with pytest.raises(PermissionError):
        feed(h)._call(method, path)
    assert h.calls == []


def test_no_order_address_and_no_live_host_in_the_code():
    for f in Path(C.__file__).parent.glob("*.py"):
        s = f.read_text().lower()
        assert not re.search(r"/positions|workingorders|/orders|/confirms|/accounts", s), f.name
        for host in ("//api-capital.backend", "api.alpaca.markets", "paper-api", "broker-api"):     # hosts that can trade (demo Capital.com aside)
            assert host not in s, f.name
    assert C.HOST.startswith("https://demo-")


def test_secrets_never_reach_an_error():
    class Refuse(Http):
        def request(self, *a, **k):
            return Reply(401)

    class Broken(Http):
        def request(self, *a, **k):
            raise OSError("KEY-SECRET PASS-SECRET")
    for h, kind in ((Refuse(), LoginError), (Broken(), FeedError)):
        with pytest.raises(kind) as e:
            feed(h).login()
        assert "SECRET" not in str(e.value) and e.value.__cause__ is None
    with pytest.raises(LoginError, match="CAPITAL_DEMO_API_KEY"):
        feed(env={}).login()


# ---- candles
def test_forming_candle_is_never_returned_and_long_ranges_are_split():
    h = Http()
    f = feed(h)
    now = pd.Timestamp.now(tz="UTC")
    df = f.candles("US100", "15m", now - pd.Timedelta(days=30), now)
    assert df.index[-1] + pd.Timedelta(minutes=15) <= now < df.index[-1] + pd.Timedelta(minutes=30)
    assert df.index.is_unique and (df.index[1:] - df.index[:-1] == pd.Timedelta(minutes=15)).all()
    assert len([c for c in h.calls if "/prices" in c[1]]) == 3
    assert (df["AskClose"] - df["Close"] == 0.5).all() and (df["Volume"] == 7).all()


def test_expired_session_logs_in_again_and_busy_server_is_retried():
    h = Http()
    f = feed(h)
    f.login()
    h.expire = True
    assert f.market("US100").open and h.logins == 2
    h.busy = 2
    assert f.market("US100").open


def test_first_day_finds_where_history_starts():
    assert first_day(feed(Http(since="2023-05-17")), "US100", "1h", T("2026-12-24")) == T("2023-05-17")


# ---- the running service, on a real local WebSocket server
class Server:
    """Streams a quote every 20 ms. `kill` closes every connection; `mute` keeps them open but silent."""
    def __init__(self):
        self.mute, self.conns, self.subs = False, set(), []

    async def handle(self, ws):
        self.subs.append(json.loads(await ws.recv()))
        self.conns.add(ws)
        try:
            await ws.send(json.dumps({"status": "OK", "destination": "marketData.subscribe", "payload": {}}))
            while True:
                if not self.mute:
                    for e in ("US100", "GOLD"):
                        await ws.send(json.dumps({"status": "OK", "destination": "quote", "payload": {
                            "epic": e, "bid": 100.0, "ofr": 101.0, "timestamp": int(pd.Timestamp.now(tz="UTC").timestamp() * 1000)}}))
                await asyncio.sleep(0.02)
        except websockets.ConnectionClosed:
            pass
        finally:
            self.conns.discard(ws)

    async def kill(self):
        for c in list(self.conns):
            await c.close()


async def until(cond, secs=8):
    for _ in range(int(secs / 0.02)):
        if cond():
            return
        await asyncio.sleep(0.02)
    raise AssertionError("timed out")


def live(tmp_path, script, cfg=CFG, **kw):
    async def go():
        srv, http = Server(), Http()
        async with websockets.serve(srv.handle, "127.0.0.1", 0) as s:
            port = s.sockets[0].getsockname()[1]
            f = feed(http, connect=lambda url, **k: websockets.connect(f"ws://127.0.0.1:{port}", **k))
            svc = FeedService(f, cfg, BarStore(tmp_path / "live.db"), log=lambda *_: None, max_wait=0.2, poll=0.05, status_path=tmp_path / "s.json", **kw)
            task = asyncio.create_task(svc.run())
            try:
                await script(svc, srv, http)
                assert not task.done()
            finally:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
    asyncio.run(go())


def ok(svc):
    return all(svc.health(k)[0] for k in svc.markets)


def test_backfills_goes_live_then_recovers_from_a_dropped_connection(tmp_path):
    quotes = []

    async def script(svc, srv, http):
        assert svc.health("US100") == (False, "reconnecting")
        await until(lambda: ok(svc))
        assert srv.subs[0]["payload"]["epics"] == ["US100", "GOLD"]
        assert len(svc.store.load("US100", "15m", "capital")) > 150 and len(svc.store.load("GOLD", "1h", "capital-ask")) > 40
        await until(lambda: quotes)
        await srv.kill()
        await until(lambda: svc.drops == 1)
        await until(lambda: ok(svc))
        svc.drop()
        await until(lambda: svc.drops == 2)
        await until(lambda: ok(svc))
        assert len(srv.subs) == 3
        assert "alerts ON" in table(svc.snapshot())
    live(tmp_path, script, on_quote=lambda k, q: quotes.append((k, q)))


def test_no_alerts_until_the_gap_is_refilled(tmp_path):
    """After a drop, prices flow again before the backfill has worked: still paused."""
    seen = []

    async def script(svc, srv, http):
        await until(lambda: ok(svc))
        good, svc.feed.candles = svc.feed.candles, lambda *a: (_ for _ in ()).throw(FeedError("no candles"))
        await srv.kill()
        await until(lambda: svc.drops >= 1)
        await until(lambda: len(srv.subs) >= 3)
        seen.clear()
        await asyncio.sleep(0.3)
        assert not ok(svc) and seen == []
        svc.feed.candles = good
        await until(lambda: ok(svc))
        await until(lambda: seen)
    live(tmp_path, script, on_quote=lambda k, q: seen.append(k))


def test_silent_connection_is_stale_and_gets_replaced(tmp_path):
    async def script(svc, srv, http):
        await until(lambda: ok(svc))
        srv.mute = True
        await until(lambda: svc.drops >= 1)
        assert not ok(svc)
        srv.mute = False
        await until(lambda: ok(svc))
    live(tmp_path, script, cfg={**CFG, "stale_seconds": 0.5})


def test_closed_market_pauses_without_reconnecting(tmp_path):
    async def script(svc, srv, http):
        await until(lambda: ok(svc))
        http.status, srv.mute = "CLOSED", True
        await until(lambda: svc.health("US100")[1] == "market closed" and svc.health("GOLD")[1] == "market closed")
        drops = svc.drops
        await asyncio.sleep(1)
        assert svc.drops == drops
        http.status, srv.mute = "TRADEABLE", False
        await until(lambda: ok(svc))
    live(tmp_path, script, cfg={**CFG, "stale_seconds": 0.5})


# ---- health and candle hand-off, on a fixed clock
def fixed(tmp_path, now, **kw):
    svc = FeedService(feed(), CFG, BarStore(tmp_path / "live.db"), log=lambda *_: None, clock=lambda: svc.now, status_path=None, **kw)
    svc.now = T(now)
    svc.connected = True
    for m in svc.markets.values():
        m.ready, m.quote, m.got = True, Quote(m.epic, 1, 2, svc.now), svc.now
        m.last = {"15m": T("2026-12-21 14:45"), "1h": T("2026-12-21 14:00")}
    return svc


def test_missing_candle_and_old_price_pause(tmp_path):
    svc = fixed(tmp_path, "2026-12-21 15:05")
    assert svc.health("US100") == (True, "live")
    svc.now = T("2026-12-21 15:05:59")
    assert svc.health("US100")[0]
    svc.now = T("2026-12-21 15:06:01")
    assert svc.health("US100") == (False, "no fresh price")
    m = svc.markets["US100"]
    svc.now = T("2026-12-21 15:16:00")
    m.quote, m.got = Quote("US100", 1, 2, svc.now), svc.now
    assert svc.health("US100")[0]                                   # inside the 90 seconds a new candle may take
    svc.now = T("2026-12-21 15:16:31")
    m.quote, m.got = Quote("US100", 1, 2, svc.now), svc.now
    assert svc.health("US100") == (False, "15m candle missing")
    m.quote = Quote("US100", 1, 2, svc.now - pd.Timedelta(minutes=5))
    assert svc.health("US100") == (False, "no fresh price")          # arriving now, but stamped five minutes ago


def test_new_closed_candle_is_handed_over_once_and_backfill_never(tmp_path):
    got = []
    svc = fixed(tmp_path, "2026-12-21 15:15:04", on_candle=lambda k, tf, ts, row: got.append((k, tf, ts)))
    m = svc.markets["US100"]
    svc.update(m, "15m")
    svc.update(m, "15m")
    assert got == [("US100", "15m", T("2026-12-21 15:00"))]
    m.ready, m.last["15m"] = False, T("2026-12-21 12:00")
    assert svc.update(m, "15m") == 12 and len(got) == 1


def test_dublin_time_across_the_clock_changes(tmp_path):
    for utc, dub in (("2026-03-28 12:00", "12:00"), ("2026-03-30 12:00", "13:00"), ("2026-10-26 12:00", "12:00")):
        assert fixed(tmp_path, utc).snapshot()["updated"].split()[-1][:5] == dub


def test_config_markets():
    cfg = load_config()
    assert cfg["provider"] == "alpaca" and {k: v["epic"] for k, v in cfg["markets"].items()} == {"US100": "QQQ", "GOLD": "GLD", "OIL": "USO", "US500": "SPY", "SILVER": "SLV", "BRENT": "BNO"}


# ---- Alpaca
AENV = {"APCA_API_KEY_ID": "KEY-SECRET", "APCA_API_SECRET_KEY": "PASS-SECRET"}


class AHttp:
    def __init__(self, status=200, bars=()):
        self.calls, self.status, self.bars = [], status, list(bars)

    def get(self, url, params=None, headers=None, **kw):
        assert url.startswith("https://data.alpaca.markets/v2/stocks/") and kw["allow_redirects"] is False
        self.calls.append(url)
        if not url.endswith("/bars"):
            return Reply(self.status, {"quote": {"bp": 1.0, "ap": 1.1}})
        half = len(self.bars) // 2
        return Reply(self.status, {"bars": self.bars[half:]} if params.get("page_token") else {"bars": self.bars[:half], "next_page_token": "n"})


def afeed(http=None, env=AENV, **kw):
    return A.AlpacaFeed(http=http or AHttp(), env=env, **kw)


@pytest.mark.parametrize("path", ["/v2/orders", "/v2/positions", "/v2/account", "/v2/stocks/QQQ/../orders", "/v2/stocks/QQQ/bars/x", "/v2/stocks/qqq;x/bars"])
def test_alpaca_only_price_requests_leave(path):
    h = AHttp()
    with pytest.raises(PermissionError):
        afeed(h)._get(path, {})
    assert h.calls == []


def test_alpaca_secrets_never_reach_an_error():
    class Broken(AHttp):
        def get(self, *a, **k):
            raise OSError("KEY-SECRET PASS-SECRET")
    for h, kind in ((AHttp(403), LoginError), (Broken(), FeedError)):
        with pytest.raises(kind) as e:
            afeed(h).login()
        assert "SECRET" not in str(e.value) and e.value.__cause__ is None
    with pytest.raises(LoginError, match="APCA_API_KEY_ID"):
        afeed(env={}).login()


def test_alpaca_candles_drop_the_forming_one_and_follow_pages():
    now = pd.Timestamp.now(tz="UTC")
    late = (now - pd.Timedelta(minutes=15, seconds=10)).floor("15min")         # the candle still forming 15 minutes ago
    ts = pd.date_range(end=late, periods=8, freq="15min")
    bars = [{"t": t.isoformat(), "o": 1, "h": 2, "l": 0.5, "c": 1.5, "v": 9} for t in ts]
    df = afeed(AHttp(bars=bars)).candles("QQQ", "15m", ts[0], now)
    assert list(df.index) == list(ts[:-1]) and "AskClose" not in df


def test_alpaca_too_new_is_a_wait_not_a_bad_key():
    class New(AHttp):
        def get(self, *a, **k):
            return Reply(403, {"message": "subscription does not permit querying recent SIP data"})
    with pytest.raises(FeedError) as e:
        afeed(New()).candles("QQQ", "15m", pd.Timestamp.now(tz="UTC") - pd.Timedelta(hours=2), pd.Timestamp.now(tz="UTC"))
    assert not isinstance(e.value, LoginError)


def test_late_candles_count_as_missing_only_after_their_release(tmp_path):
    svc = fixed(tmp_path, "2026-12-21 15:16:31")
    svc.feed.candle_delay = A.AlpacaFeed.candle_delay
    m = svc.markets["US100"]

    def at(t):
        svc.now = T(t)
        m.quote, m.got = Quote("US100", 1, 2, svc.now), svc.now
        return svc.health("US100")
    assert at("2026-12-21 15:16:31") == at("2026-12-21 15:31:39") == (True, "live")      # the 15:00 candle comes out at 15:30:10
    assert at("2026-12-21 15:31:41") == (False, "15m candle missing")
    assert at("2026-12-21 16:31:41")[1] == "15m candle missing"


@pytest.mark.parametrize("utc,is_open", [("2026-12-23 14:29", False), ("2026-12-23 14:30", True), ("2026-12-23 20:59", True), ("2026-12-23 21:00", False),
                                         ("2026-12-24 17:59", True), ("2026-12-24 18:00", False),      # half day
                                         ("2026-12-25 16:00", False), ("2026-12-26 16:00", False),     # Christmas, Saturday
                                         ("2026-03-09 13:30", True), ("2026-03-06 13:30", False)])      # New York's clocks changed on 8 March
def test_alpaca_session(utc, is_open):
    assert A.session(T(utc))[0] is is_open


class AServer:
    """Alpaca's stream: hello, auth, subscription, then quotes (with a one-sided and a far-too-wide one mixed in)."""
    def __init__(self, error=None):
        self.error, self.conns = error, []

    async def handle(self, ws):
        self.conns.append(ws)
        try:
            await ws.send('[{"T":"success","msg":"connected"}]')
            assert json.loads(await ws.recv())["action"] == "auth"
            if self.error:
                await ws.send(json.dumps([{"T": "error", "code": self.error, "msg": "KEY-SECRET"}]))
                return await ws.wait_closed()
            await ws.send('[{"T":"success","msg":"authenticated"}]')
            sub = json.loads(await ws.recv())
            syms, self.trades = sub["quotes"], sub["trades"]
            await ws.send(json.dumps([{"T": "subscription", "quotes": syms}]))
            while True:
                t = pd.Timestamp.now(tz="UTC").isoformat()
                await ws.send(json.dumps([{"T": "q", "S": s, "bp": b, "ap": a, "t": t} for s in syms for b, a in ((0, 101), (90, 110), (100, 100.1), (100, 100.04))]
                                         + ([{"T": "t", "S": "GLD", "p": 99.5, "s": 5, "t": t}] if "GLD" in self.trades else [])))
                await asyncio.sleep(0.02)
        except websockets.ConnectionClosed:
            pass


def alpaca_live(tmp_path, srv, script):
    async def go():
        async with websockets.serve(srv.handle, "127.0.0.1", 0) as s:
            port = s.sockets[0].getsockname()[1]
            end = pd.Timestamp.now(tz="UTC").floor("15min")
            bars = [{"t": t.isoformat(), "o": 1, "h": 2, "l": 0.5, "c": 1.5, "v": 9} for t in pd.date_range(end=end, periods=20, freq="15min")]
            f = afeed(AHttp(bars=bars), connect=lambda url, **k: websockets.connect(f"ws://127.0.0.1:{port}", **k))
            f.status = lambda epic: (True, end - pd.Timedelta(hours=5))
            mk = {"US100": {"epic": "QQQ", "name": "US Tech 100"}, "GOLD": {"epic": "GLD", "name": "Gold"}}
            svc = FeedService(f, {**CFG, "timeframes": ["15m"], "markets": mk}, BarStore(tmp_path / "live.db"), log=lambda *_: None, max_wait=0.2, poll=0.05, status_path=None)
            task = asyncio.create_task(svc.run())
            try:
                await script(svc, task)
            finally:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
    asyncio.run(go())


def test_alpaca_streams_filters_bad_quotes_and_recovers(tmp_path):
    srv = AServer()

    async def script(svc, task):
        await until(lambda: ok(svc))
        q = svc.markets["US100"].quote
        assert (q.bid, q.ask) == (100, 100.04)                        # the wide quotes were dropped
        await until(lambda: svc.markets["GOLD"].quote.bid == svc.markets["GOLD"].quote.ask == 99.5)     # a real trade counts
        await srv.conns[0].close()
        await until(lambda: svc.drops == 1)
        await until(lambda: ok(svc))
    alpaca_live(tmp_path, srv, script)


@pytest.mark.parametrize("code,fatal", [(402, True), (406, False)])
def test_alpaca_bad_key_stops_but_a_second_connection_waits(tmp_path, code, fatal):
    async def script(svc, task):
        if fatal:
            with pytest.raises(LoginError) as e:
                await asyncio.wait_for(asyncio.shield(task), 5)
            assert "SECRET" not in str(e.value)
        else:
            await until(lambda: "another is open" in svc.problem)
            assert not task.done() and not svc.connected
    alpaca_live(tmp_path, AServer(code), script)


def test_the_sessions_last_candle_is_fetched_after_the_close(tmp_path):
    got = []

    async def go():
        svc = fixed(tmp_path, "2026-12-21 21:00:04", on_candle=lambda k, tf, ts, row: got.append((k, tf, ts)))
        svc.poll, svc.feed.local_status = 0.01, True
        svc.feed.status = lambda epic: (False, T("2026-12-21 14:30"))
        for m in svc.markets.values():
            m.last = {"15m": T("2026-12-21 20:30"), "1h": T("2026-12-21 19:00")}
        t = asyncio.create_task(svc._check())
        await until(lambda: len(got) == 4)
        t.cancel()
        assert svc.health("US100") == (False, "market closed")
    asyncio.run(go())
    assert ("US100", "15m", T("2026-12-21 20:45")) in got and ("GOLD", "1h", T("2026-12-21 20:00")) in got
