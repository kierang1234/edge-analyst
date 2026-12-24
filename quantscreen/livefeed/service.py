"""Keeps live quotes and closed candles flowing, and says for each market whether alerts may run.

Backfill on start; on a drop, reconnect with growing waits, then backfill the gap BEFORE a market counts as live again. Closed candles are
fetched just after each close. A market is `live` only with a fresh quote and its latest closed candle; anything else pauses alerts.
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pandas as pd

from ..data.store import BarStore
from .base import ASK, BID, STEP, FeedError, LiveFeed, LoginError, Quote

ROOT = Path(__file__).resolve().parents[2]
DB = ROOT / "data" / "live.db"
STATUS = ROOT / "data" / "live_status.json"
DUBLIN = "Europe/Dublin"


def now_utc() -> pd.Timestamp:
    return pd.Timestamp.now(tz="UTC")


class Market:
    def __init__(self, key: str, spec: dict):
        self.key, self.epic, self.spec = key, spec["epic"], spec
        self.quote: Quote | None = None
        self.got: pd.Timestamp | None = None         # when the last quote reached us
        self.last: dict = {}                         # timeframe -> open time of the newest closed candle stored
        self.ready = False                           # backfilled since the last (re)connect
        self.open = True                             # the provider's own market status
        self.opened: pd.Timestamp | None = None      # when this session opened (or was seen reopening)
        self.shut: pd.Timestamp | None = None        # when it was seen closing


class FeedService:
    def __init__(self, feed: LiveFeed, cfg: dict, store: BarStore | None = None, on_quote=None, on_candle=None, log=print,
                 clock=now_utc, max_wait: float = 60, poll: float = 5, status_path: Path | None = STATUS):
        self.feed, self.cfg, self.log, self.clock = feed, cfg, log, clock
        self.store = store or BarStore(DB)
        self.markets = {k: Market(k, v) for k, v in cfg["markets"].items()}
        self.by_epic = {m.epic: m for m in self.markets.values()}
        self.on_quote, self.on_candle = on_quote, on_candle
        self.max_wait, self.poll, self.status_path = max_wait, poll, status_path
        self.connected, self.drops, self.problem = False, 0, ""
        self.started: pd.Timestamp | None = None     # when the current connection attempt began
        self._force: asyncio.Event | None = None     # made in run(): Python 3.9 ties an Event to the loop it is created in

    # ---- candles
    def expected(self, m: Market, tf: str, now: pd.Timestamp) -> pd.Timestamp:
        """The newest candle that should have arrived by now."""
        return (now - self.feed.candle_delay - pd.Timedelta(seconds=self.cfg["candle_grace_seconds"])).floor(STEP[tf]) - STEP[tf]

    def update(self, m: Market, tf: str) -> int:
        """Fetch and store closed candles after the newest one held (or the whole backfill). Returns how many are new."""
        now, step = self.clock(), STEP[tf]
        if tf not in m.last:
            t = self.store.last_ts(self.feed.name, m.key, tf)
            if t is not None:
                m.last[tf] = t
        old = m.last.get(tf)
        first = now - pd.Timedelta(days=self.cfg["backfill_days"])
        df = self.feed.candles(m.epic, tf, max(old, first) if old is not None else first, now)   # re-reads the newest one: late corrections
        df = df[df.index + step <= now]
        if df.empty:
            return 0
        self.store.write(self.feed.name, m.key, tf, df[BID])
        if ASK[0] in df:
            self.store.write(self.feed.name + "-ask", m.key, tf, df[ASK].set_axis(BID[:4], axis=1).assign(Volume=df["Volume"]))
        m.last[tf] = df.index[-1] if old is None else max(old, df.index[-1])
        new = df if old is None else df[df.index > old]
        if self.on_candle and m.ready:               # a backfill isn't live: it never reaches the scanner as news
            for ts, row in new.iterrows():
                self.on_candle(m.key, tf, ts, row)
        return len(new)

    async def backfill(self) -> None:
        for m in self.markets.values():
            for tf in self.cfg["timeframes"]:
                n = await asyncio.to_thread(self.update, m, tf)
                self.log(f"{m.key} {tf}: {n} new closed candles")
            m.ready = True

    # ---- health
    def health(self, key: str) -> tuple:
        """(alerts may run, why)."""
        m, now = self.markets[key], self.clock()
        if not m.open:
            return False, "market closed"
        if not self.connected:
            return False, "reconnecting"
        if not m.ready:
            return False, "filling in missed candles"
        limit = self.cfg["stale_seconds"]
        if m.quote is None or (now - m.got).total_seconds() > limit or (now - m.quote.ts).total_seconds() > limit:
            return False, "no fresh price"
        for tf in self.cfg["timeframes"]:
            want = self.expected(m, tf, now)
            if m.opened is not None and want < m.opened.ceil(STEP[tf]):
                continue                              # just reopened: no full candle is due yet
            if m.last.get(tf) is None or m.last[tf] < want:
                return False, f"{tf} candle missing"
        return True, "live"

    def snapshot(self) -> dict:
        now, rows = self.clock(), []
        for k, m in self.markets.items():
            ok, why = self.health(k)
            q = m.quote
            rows.append({"market": k, "name": m.spec["name"], "state": why, "alerts_ok": ok, "bid": q and q.bid, "ask": q and q.ask,
                         "spread": q and round(q.ask - q.bid, 5), "price_time": q and q.ts.tz_convert(DUBLIN).strftime("%d %b %H:%M:%S"),
                         "candles": {tf: t.tz_convert(DUBLIN).strftime("%d %b %H:%M") for tf, t in m.last.items()}})
        return {"provider": self.feed.label, "updated_utc": now.isoformat(timespec="seconds"), "updated": now.tz_convert(DUBLIN).strftime("%d %b %H:%M:%S"),
                "connected": self.connected, "drops": self.drops, "problem": self.problem, "markets": rows}

    # ---- loops
    def _take(self, q: Quote) -> None:
        m = self.by_epic.get(q.epic)
        if m is None:
            return
        m.quote, m.got = q, self.clock()
        if self.on_quote and self.health(m.key)[0]:
            self.on_quote(m.key, q)

    def drop(self) -> None:
        """Force a disconnect (to show that it recovers)."""
        if self._force:
            self._force.set()

    async def _stream_once(self) -> None:
        gen, fill, nxt, forced = self.feed.quotes([m.epic for m in self.markets.values()]), None, None, None
        self._force.clear()
        self.started = self.clock()
        try:
            while True:
                nxt, forced = nxt or asyncio.ensure_future(gen.__anext__()), asyncio.ensure_future(self._force.wait())
                await asyncio.wait({nxt, forced} | ({fill} if fill else set()), return_when=asyncio.FIRST_COMPLETED)
                forced.cancel()
                if self._force.is_set():
                    self._force.clear()
                    raise FeedError(self.problem or "Disconnected on purpose")
                if fill and fill.done():
                    fill.result()                                   # a failed backfill reconnects instead of passing as live
                    fill, self.problem = None, ""
                if not nxt.done():
                    continue
                q, nxt = nxt.result(), None
                if not self.connected:
                    self.connected = True
                    self.log("Connected to the price stream")
                    fill = asyncio.create_task(self.backfill())     # after subscribing, so nothing falls between the two
                if q is not None:
                    self._take(q)
        except StopAsyncIteration:
            raise FeedError("Price stream closed") from None
        finally:
            self.started = None
            left = [t for t in (nxt, forced, fill) if t]
            for t in left:
                t.cancel()
            await asyncio.gather(*left, return_exceptions=True)     # nothing may still be reading when the stream is closed
            await gen.aclose()

    async def _stream(self) -> None:
        wait = 1.0
        while True:
            try:
                await self._stream_once()
            except LoginError:
                raise
            except FeedError as e:
                if self.connected:
                    wait = 1.0
                    self.drops += 1
                self.connected, self.problem = False, str(e)
                for m in self.markets.values():
                    m.ready = False
                self.log(f"{e}. Alerts paused; trying again in {wait:.0f}s")
            await asyncio.sleep(wait)
            wait = min(wait * 2, self.max_wait)

    async def _check(self) -> None:
        """Every few seconds: fetch candles that are due, ask whether a silent market is closed, reconnect a dead stream."""
        asked: dict = {}
        while True:
            await asyncio.sleep(self.poll)
            now, limit = self.clock(), self.cfg["stale_seconds"]
            for m in self.markets.values():
                try:
                    quiet = m.got is None or (now - m.got).total_seconds() > limit
                    if self.feed.local_status or ((quiet or not m.open) and now >= asked.get(m.key, now)):
                        is_open, since = await asyncio.to_thread(self.feed.status, m.epic)
                        if since is not None or (is_open and not m.open):
                            m.opened = since if since is not None else now
                        if m.open and not is_open:
                            m.shut = now
                        if is_open != m.open:
                            self.log(f"{m.key}: market {'open' if is_open else 'closed'}")
                        m.open = is_open
                        asked[m.key] = now + pd.Timedelta(seconds=limit)
                    if m.ready and (m.open or (m.shut is not None and now - m.shut < self.feed.candle_delay + pd.Timedelta(minutes=5))):     # and the session's last candle
                        for tf in self.cfg["timeframes"]:
                            due = (now - self.feed.candle_delay - pd.Timedelta(seconds=3)).floor(STEP[tf]) - STEP[tf]
                            if m.last.get(tf) is None or m.last[tf] < due:
                                await asyncio.to_thread(self.update, m, tf)
                except LoginError:
                    raise
                except FeedError as e:
                    self.log(f"{m.key}: {e}")
            active = [m for m in self.markets.values() if m.open]
            heard = max([self.started] + [m.got for m in active if m.got is not None]) if self.started is not None else now
            if active and (now - heard).total_seconds() > limit:
                self.problem = "Connected, but no prices are arriving"
                self.drop()

    async def _save(self) -> None:
        while self.status_path:
            tmp = self.status_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.snapshot(), indent=1))
            tmp.replace(self.status_path)
            await asyncio.sleep(5)

    async def run(self) -> None:
        self._force = asyncio.Event()
        tasks = [asyncio.create_task(f()) for f in (self._stream, self._check, self._save) if f != self._save or self.status_path]
        try:
            await asyncio.gather(*tasks)
        finally:
            for t in tasks:
                t.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
