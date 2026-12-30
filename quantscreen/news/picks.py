"""Virtual trades from a high-impact news e-mail (user's request, 30 Dec 2026: "set up the virtual trades with the email that just sent").

`python -m quantscreen.news.picks take URL|ID` records one virtual trade per market named in the e-mail, using the registered news-drift
rule unchanged (research/forward_news_drift.json, drift.trade): direction of the first 15 minutes, entry at the next 5m open, stop 0.3%
(1R), out at 15:55 New York, stop first, CFD spread charged. The registered test itself trades only each item's FIRST market and stays
as it is: these picks (source 'pick', setup_id pick.news_drift) are extra, never counted in it.

Prices come from US-listed ETFs (QQQ / SPY / GLD / USO), because the rule works in percentages and Yahoo's futures feed can stall. DE40 has
no price here once Frankfurt has closed, so it is skipped. `settle` runs with the other picks (journal/picks.py). Paper only; far too few to judge.
"""
from __future__ import annotations

import json
import time

import pandas as pd

from . import drift

SETUP = "pick.news_drift"
FEED = {"US100": "QQQ", "US500": "SPY", "GOLD": "GLD", "OIL": "USO"}


def levels(series: pd.DataFrame, t0: pd.Timestamp) -> dict:
    """drift.trade's direction, entry and stop, as soon as they are known (completed 5m bars, plus the entry bar's open)."""
    end = series.index + pd.Timedelta(minutes=5)
    before, b15 = series[end <= t0], series[end >= t0 + pd.Timedelta(minutes=15)]
    if before.empty:
        return {"status": "skipped", "note": "no price before the news"}
    after = series[series.index > b15.index[0]] if len(b15) else b15
    if after.empty:
        return {"status": "waiting", "note": "the first 15 minutes aren't over in the data yet"}
    move = float(b15["Close"].iloc[0]) / float(before["Close"].iloc[-1]) - 1
    if abs(move) < drift.MIN_MOVE:
        return {"status": "skipped", "note": f"first 15 minutes moved {move:+.3%} (under 0.05%): no trade"}
    if after.index[0].tz_convert("America/New_York") > t0.tz_convert("America/New_York").normalize() + pd.Timedelta(hours=15, minutes=50):
        return {"status": "skipped", "note": "the +15 minute mark is after 15:50 New York"}
    side, entry = (1 if move > 0 else -1), float(after["Open"].iloc[0])
    return {"status": "ready", "side": side, "entry": entry, "stop": entry * (1 - side * drift.STOP_PCT), "move": move,
            "entry_utc": int(after.index[0].timestamp())}


def _item(db, ref: str):
    with db:
        rows = drift._rows(db.execute("SELECT id, first_seen_utc, title, tickers, markets FROM news_items WHERE id = ? OR url = ?", (ref, ref)),
                           ("id", "first_seen_utc", "title", "tickers", "markets"))
    return rows[0] if rows else None


def take(ref: str, journal=None, series_for=None, log=print) -> list[dict]:
    from ..journal import Journal
    j = journal or Journal()
    it = _item(j.conn(), ref)
    if not it:
        log("no news item with this link")
        return []
    iid, fs, title, tick, mk = it
    t0, cache, out = pd.Timestamp(int(fs), unit="s", tz="UTC"), {}, []
    for m in [x for x in (tick or mk or "").split(",") if x]:
        feed = FEED.get(m) or (m if tick else None)
        if not feed:
            log(f"{m}: no price feed for it at this hour, skipped")
            continue
        card = f"pick:news:{m}:{iid}"
        old = j.plans("card_id = ?", (card,), limit=1)
        if old:
            log(f"{m}: already taken (plan {old[0]['id']}, {old[0]['status']})")
            out.append(old[0])
            continue
        s = series_for(feed) if series_for else drift._series(feed, cache)
        x = levels(s, t0) if s is not None and len(s) else {"status": "waiting", "note": "no prices"}
        if x["status"] != "ready":
            log(f"{m}: {x['status']}: {x['note']}")
            continue
        risk = abs(x["entry"] - x["stop"])
        close = t0.tz_convert("America/New_York").normalize() + pd.Timedelta(hours=15, minutes=55)
        pid = j.insert_plan(
            created_utc=int(time.time()), source="pick", setup_id=SETUP, market=m, price_feed=feed, price_shift=0.0, timeframe="5m",
            settle_tf="15m", direction="long" if x["side"] > 0 else "short", entry_type="market", entry=x["entry"], stop=x["stop"],
            tp1=x["entry"] + x["side"] * risk, tp2=None, cost_points=drift.cost_pct(m, feed, x["entry"]) * x["entry"],
            trigger_window_bars=1, max_hold_bars=1, taken=0, status="pending", card_id=card, exit_by_utc=int(close.timestamp()),
            snapshot=json.dumps({"news": {"id": iid, "first_seen_utc": int(fs), "title": title, "feed": feed}}),
            notes=(f"Virtual trade from the news e-mail: {title}. News-drift rule: first 15 minutes {x['move']:+.3%} on {feed}, entry at the next "
                   "5m open, 0.3% stop, no target (tp1 is a 1R placeholder), out at 15:55 New York. Paper only, not proven."))
        log(f"{m}: {'BUY' if x['side'] > 0 else 'SELL'} {feed} at {x['entry']:.2f}, stop {x['stop']:.2f}, first 15 min {x['move']:+.3%} (plan {pid})")
        out.append(j.get(pid))
    return out


def settle(journal, series_for=None, log=print) -> int:
    n, cache = 0, {}
    for p in journal.plans("setup_id = ? AND status = ?", (SETUP, "pending"), limit=200):
        d = json.loads(p["snapshot"])["news"]
        s = series_for(d["feed"]) if series_for else drift._series(d["feed"], cache)
        if s is None or s.empty:
            continue
        r = drift.trade(s, pd.Timestamp(d["first_seen_utc"], unit="s", tz="UTC"), p["market"], d["feed"])
        if r["status"] == "settled":
            journal.update_plan(p["id"], status="settled", triggered=1, direction="long" if r["side"] > 0 else "short", entry=r["entry"],
                                stop=r["stop"], fill_price=r["entry"], trigger_utc=r["entry_utc"], exit_price=r["exit_px"],
                                exit_utc=r["exit_utc"], exit_reason="time" if r["exit_reason"] == "close" else "stop", gross_r=r["gross_r"],
                                realised_r=r["net_r"], settled_utc=int(time.time()),
                                notes=p["notes"] + f" The opposite (fade) trade: {r['net_r_fade']:+.2f}R.")
        elif r["status"] == "skipped":
            journal.update_plan(p["id"], status="expired", triggered=0, exit_reason="not triggered", settled_utc=int(time.time()),
                                notes=p["notes"] + f" {r['note']}.")
        else:
            continue
        n += 1
    if n:
        log(f"news picks: {n} settled")
    return n


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 2 and sys.argv[1] == "take":
        take(sys.argv[2])
    elif len(sys.argv) > 1 and sys.argv[1] == "settle":
        from ..journal import Journal
        settle(Journal())
    else:
        print(__doc__)
