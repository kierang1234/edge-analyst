"""python -m quantscreen.livefeed check | find TEXT | history | run [--minutes N] [--drop-after SECONDS] | status

Read-only prices. Nothing here can place, change or cancel an order.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys

import pandas as pd

from .base import STEP, FeedError, get_feed, load_config
from .service import DUBLIN, ROOT, STATUS, FeedService, now_utc


def table(snap: dict) -> str:
    out = [f"{snap['provider']}  {'connected' if snap['connected'] else 'NOT CONNECTED'}  updated {snap['updated']} Dublin  drops {snap['drops']}"]
    for m in snap["markets"]:
        price = f"{m['bid']:>10,.2f} / {m['ask']:<10,.2f} spread {m['spread']:<7g}" if m["bid"] is not None else f"{'no price yet':<38}"
        out.append(f"  {m['market']:<7}{price} alerts {'ON ' if m['alerts_ok'] else 'OFF'} ({m['state']})  last closed: "
                   + ", ".join(f"{k} {v}" for k, v in m["candles"].items()))
    return "\n".join(out)


def first_day(feed, epic: str, tf: str, now: pd.Timestamp, oldest: int = 2005):
    """Earliest month with candles, by asking for one week in each month. Assumes history has no hole longer than a month."""
    def has(month):
        return len(feed.candles(epic, tf, month, month + pd.Timedelta(days=7))) > 0
    months = list(pd.date_range(pd.Timestamp(f"{oldest}-01-01", tz="UTC"), now - pd.Timedelta(days=8), freq="MS"))
    if not months or not has(months[-1]):
        return None
    lo, hi = -1, len(months) - 1          # hi has candles; lo doesn't (or is before the range)
    while hi - lo > 1:
        mid = (lo + hi) // 2
        lo, hi = (lo, mid) if has(months[mid]) else (mid, hi)
    df = feed.candles(epic, tf, max(months[hi] - pd.Timedelta(days=31), months[0]), months[hi] + pd.Timedelta(days=7))
    return df.index[0]


async def run(svc: FeedService, minutes: float | None, drop_after: float | None) -> None:
    async def show():
        while True:
            await asyncio.sleep(10)
            print(table(svc.snapshot()), flush=True)

    async def force():
        await asyncio.sleep(drop_after)
        print("Forcing a disconnect now", flush=True)
        svc.drop()
    jobs = [asyncio.create_task(svc.run()), asyncio.create_task(show())] + ([asyncio.create_task(force())] if drop_after else [])
    try:
        done, _ = await asyncio.wait(jobs[:2], timeout=minutes * 60 if minutes else None, return_when=asyncio.FIRST_COMPLETED)
        for t in done:
            t.result()
    finally:
        for t in jobs:
            t.cancel()
        await asyncio.gather(*jobs, return_exceptions=True)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m quantscreen.livefeed", description=__doc__)
    ap.add_argument("cmd", choices=("check", "find", "history", "run", "status"))
    ap.add_argument("text", nargs="?", default="")
    ap.add_argument("--minutes", type=float)
    ap.add_argument("--drop-after", type=float)
    a = ap.parse_args(argv)
    if a.cmd == "status":
        print(table(json.loads(STATUS.read_text())) if STATUS.exists() else "The live feed hasn't run yet")
        return 0
    cfg = load_config()
    feed = get_feed(cfg["provider"])
    try:
        feed.login()
        if a.cmd == "find":
            for m in feed.find(a.text)[:25]:
                print(f"{m.epic:<22}{m.name:<40}{'open' if m.open else 'closed'}")
        elif a.cmd == "check":
            print(f"{feed.label}: key accepted")
            for k, s in cfg["markets"].items():
                m = feed.market(s["epic"])
                print(f"{k:<7}{m.name:<28}{'open' if m.open else 'closed':<8}bid {m.bid}  ask {m.ask}")
        elif a.cmd == "history":
            now, out = now_utc(), {}
            for k, s in cfg["markets"].items():
                for tf in STEP:
                    t = first_day(feed, s["epic"], tf, now)
                    out[f"{k} {tf}"] = t and t.isoformat()
                    print(f"{k:<7}{tf:<5}starts {t.tz_convert(DUBLIN).strftime('%d %b %Y') if t is not None else 'no candles'}", flush=True)
            (ROOT / "data" / "live_history.json").write_text(json.dumps({"checked_utc": now.isoformat(), "first_candle": out}, indent=1))
        else:
            asyncio.run(run(FeedService(feed, cfg), a.minutes, a.drop_after))
    except FeedError as e:
        print(e)
        return 1
    except KeyboardInterrupt:
        print("Stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
