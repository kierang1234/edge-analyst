"""python -m quantscreen.scanner run [--send] [--minutes N] [--until-close] | settle | status
The live scanner. Without --send nothing is e-mailed: alerts are saved and written to data/scanner_outbox/. It never places, changes or cancels an order."""
from __future__ import annotations

import argparse
import asyncio
import base64
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

from ..data.sessions import ET, ny_close, ny_close_min
from ..livefeed.base import FeedError, get_feed, load_config
from ..livefeed.service import FeedService, now_utc
from . import engine as E
from . import choices, mail
from . import patterns as P
from . import status
from .store import AlertStore

ROOT = Path(__file__).resolve().parents[2]
CFG, RECORDS, OUTBOX = ROOT / "research/live_scanner/prereg.json", ROOT / "backtests/research/live_scanner_records.json", ROOT / "data/scanner_outbox"


def costs(cfg: dict, dev: Path = ROOT / "backtests/research/live_scanner_test.json") -> dict:
    """market -> (round trip %, spread %), the backtest's own figures."""
    pct = json.loads(dev.read_text())["cost_pct"]
    return {m: (pct[m], pct[m] - 0.01) for m in cfg["markets"]}


class Runner:
    def __init__(self, svc: FeedService, engine: E.Engine, rules_cfg: dict, records: dict, send=None, copy=None, log=print, ratio=None, settle=None, publish=None):
        self.svc, self.engine, self.cfg, self.records, self.send, self.copy, self.log, self.ratio = svc, engine, rules_cfg, records, send, copy, log, ratio or (lambda m, px: None)
        self.settle, self.publish = settle, publish
        self.scanned: dict = {}
        self.waited: dict = {}
        self.errors: dict = {}
        self.out = ThreadPoolExecutor(1)                      # e-mails go out one at a time, away from the price loop
        by = {v["epic"]: k for k, v in svc.cfg["markets"].items()}
        self.partner = {m: by.get(c["partner"]) for m, c in rules_cfg["markets"].items()}
        engine.emit = self.emit
        svc.on_quote = self.on_quote

    def frame(self, market: str) -> pd.DataFrame:
        d = self.svc.store.load(market, "15m", self.svc.feed.name, now_utc() - pd.Timedelta(days=self.svc.cfg["backfill_days"]))
        return P.regular(d)

    def safe(self, what: str, fn, *a) -> None:
        """One error must not end the day's scanning: it is logged once per kind, and the next candle or price is tried as usual."""
        try:
            fn(*a)
        except Exception as e:  # noqa: BLE001
            k = f"{what}: {type(e).__name__}: {e}"
            self.errors[k] = self.errors.get(k, 0) + 1
            if self.errors[k] == 1:
                self.log(f"{mail.dub(self.svc.clock())} ERROR {k}")

    def on_quote(self, market: str, q) -> None:
        self.safe(f"{market} price", self._price, market, q)

    def _price(self, market: str, q) -> None:
        if market in self.cfg["markets"]:
            mid = (q.bid + q.ask) / 2
            usual = mid * self.engine.costs[market][1] / 200   # the backtest's half spread; a trade has none of its own
            self.engine.price(market, self.svc.clock(), mid, mid, max((q.ask - q.bid) / 2, usual))

    def scan_due(self) -> None:
        for m in self.cfg["markets"]:
            self.safe(f"{m} scan", self._scan, m)

    def _scan(self, m: str) -> None:
        now = self.svc.clock()
        mk, pk = self.svc.markets.get(m), self.svc.markets.get(self.partner[m])
        t = mk and mk.ready and mk.last.get("15m")
        if not t or self.scanned.get(m) == t:
            return
        if m not in self.scanned and now - (t + P.M15) > pd.Timedelta(minutes=20):
            self.scanned[m] = t                           # old candles found on starting are history, not news
            return
        if pk is not None and (pk.last.get("15m") is None or pk.last["15m"] < t):
            if now - self.waited.setdefault((m, t), now) < pd.Timedelta(seconds=self.engine.opts["partner_wait_seconds"]):
                return
        self.scanned[m] = t
        d = self.frame(m)
        if len(d) and d.index[-1] == t:                   # a pre-market candle isn't scanned
            part = self.frame(self.partner[m]) if pk is not None else None
            made = self.engine.candles(m, now, d, part, self.svc.health(m))
            self.log(f"{mail.dub(now)} {m}: scanned the {mail.dub(t)} candle, {len(made)} setup(s)" + "".join(f"\n    {a['state']}: {a['id']} {a['reason']}" for a in made))

    def emit(self, kind: str, a: dict) -> None:
        q = self.svc.markets[a["market"]].quote
        job = json.loads(json.dumps(a))
        self.log(f"{kind}: {a['id']} {a['reason']}")
        self.out.submit(self._deliver, kind, job, (q.bid + q.ask) / 2 if q else None)

    def _deliver(self, kind: str, a: dict, price) -> None:
        try:
            png = None if kind == E.CANCELLED else mail.chart(a, self.frame(a["market"]), price if kind == E.ENTRY else None)
            m = mail.build(kind, a, self.records, png, price, self.ratio(a["market"], price), choices.links(a["id"]))
            if self.send:
                self.send(m)
            else:
                write(m, OUTBOX / f"{pd.Timestamp.now():%Y%m%d-%H%M%S}-{a['market']}-{kind}.html")
        except Exception as e:  # noqa: BLE001  (an unsent e-mail must not stop the scanner; it is logged and the alert is saved)
            self.log(f"{kind} e-mail for {a['id']} failed: {type(e).__name__}: {e}")

    def tell(self, stopped: bool = False) -> None:
        """The website's status, about once a minute. It must never stop the scanner."""
        if self.publish:
            try:
                self.publish(status.snapshot(self.svc, self.scanned, self.cfg["markets"], bool(self.send), self.errors, stopped))
            except Exception as e:  # noqa: BLE001
                self.log(f"Status waits: {type(e).__name__}")

    async def loop(self) -> None:
        n = 0
        while True:
            await asyncio.sleep(2)
            self.scan_due()
            self.safe("expiry check", self.engine.clock, self.svc.clock())
            if self.settle and n % 450 == 5:                 # results: on starting, then every 15 minutes
                try:
                    await asyncio.to_thread(self.settle)
                except Exception as e:  # noqa: BLE001
                    self.log(f"Results wait: {type(e).__name__}")
            n += 1
            if n % 30 == 1:
                await asyncio.to_thread(self.tell)
            if self.copy and n % 30 == 0:
                try:
                    await asyncio.to_thread(self.copy)
                except Exception as e:  # noqa: BLE001
                    self.log(f"Online copy waits: {type(e).__name__}")


def write(m: dict, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    h = m["html"]
    for cid, png in m["images"]:
        h = h.replace(f"cid:{cid}", "data:image/png;base64," + base64.b64encode(png).decode())
    path.write_text(f"<!doctype html><meta charset=utf-8><title>{m['subject']}</title><body style='margin:0;background:#131722'><p style='color:#9aa0ab;font:13px Arial;padding:8px 18px 0'>Subject: {m['subject']}</p>{h}")
    return path


def cfd_ratio(market: str, price):
    """Trading 212's level / the fund's price, from the CFD's underlying on Yahoo (approximate). None if unknown."""
    if not price:
        return None
    from ..book.live_scan import _ratio
    return _ratio({"US100": "QQQ", "GOLD": "GLD", "OIL": "USO"}[market], price)


def settle_now(cfg: dict, live: dict, log=print) -> int:
    """Give finished alerts their result in R. Its own feed and store, so it can run beside the price loop."""
    from . import track
    if not AlertStore().rows("state = 'ENTRY' AND outcome IS NULL"):
        return 0
    feed = get_feed(live["provider"])
    feed.login()
    return track.settle(AlertStore(), lambda m, a, b: feed.candles(live["markets"][m]["epic"], "1m", a, b), cfg, now_utc(), log)


async def go(svc, runner, minutes) -> None:
    async def until(end):                                 # by the clock: a plain timeout stands still while the Mac sleeps
        while now_utc() < end:
            await asyncio.sleep(2)

    jobs = [asyncio.create_task(svc.run()), asyncio.create_task(runner.loop())]
    if minutes:
        jobs.append(asyncio.create_task(until(now_utc() + pd.Timedelta(minutes=minutes))))
    try:
        done, _ = await asyncio.wait(jobs, return_when=asyncio.FIRST_COMPLETED)
        for t in done:
            t.result()
    finally:
        for t in jobs:
            t.cancel()
        await asyncio.gather(*jobs, return_exceptions=True)
        runner.out.shutdown(wait=True)
        runner.tell(stopped=True)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m quantscreen.scanner", description=__doc__)
    ap.add_argument("cmd", choices=("run", "status", "settle"))
    ap.add_argument("--send", action="store_true")
    ap.add_argument("--minutes", type=float)
    ap.add_argument("--until-close", action="store_true")
    a = ap.parse_args(argv)
    store = AlertStore()
    if a.cmd == "status":
        rows = store.rows()
        print(f"{len(rows)} setups saved, {sum(r['sent'] for r in rows)} sent")
        for r in rows[-15:]:
            print(f"  {mail.dub(r['known_utc'], '%d %b %H:%M')} {r['state']:<9} {r['id']}  {r['reason']}")
        return 0
    if a.cmd == "settle":
        try:
            print(settle_now(json.loads(CFG.read_text()), load_config()), "result(s) added,", store.copy_online(), "row(s) copied online")
            return 0
        except Exception as e:  # noqa: BLE001
            print(f"Not finished ({type(e).__name__}); it is tried again on the next run")
            return 1
    now, minutes = now_utc(), a.minutes
    if a.until_close:
        day = now.tz_convert(ET).date()
        if ny_close_min(day) is None:
            print("The US market is shut today")
            return 0
        minutes = (ny_close(day).tz_convert("UTC") + pd.Timedelta(minutes=5) - now).total_seconds() / 60
        if minutes <= 0:
            print("Today's session is over")
            return 0
    cfg, live = json.loads(CFG.read_text()), load_config()
    records = json.loads(RECORDS.read_text())
    try:
        feed = get_feed(live["provider"])
        feed.login()
        svc = FeedService(feed, live)
        eng = E.Engine(cfg, P.load_rules(), E.load_options(), costs(cfg), records["records"], store, E.news_check(cfg))
        send = None
        if a.send:
            from ..notify.emails import send
        log = lambda *x: print(*x, flush=True)  # noqa: E731
        r = Runner(svc, eng, cfg, records, send, store.copy_online, log, cfd_ratio, lambda: settle_now(cfg, live, log), status.publish)
        print(f"Scanner on for {minutes:.0f} minutes" if minutes else "Scanner on", "- e-mails", "on" if a.send else "off", flush=True)
        asyncio.run(go(svc, r, minutes))
    except FeedError as e:
        print(e)
        return 1
    except KeyboardInterrupt:
        print("Stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
