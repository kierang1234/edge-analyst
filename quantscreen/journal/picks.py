"""Your virtual picks (user's request, 14 Dec 2026: "all the trades you sent me on email I want you to take virtually", by tracking code).

`take(code)` finds the e-mailed card with that tracking code in the saved setup list (setuplist.load: today's cards) and records it in the
journal as source 'pick' (setup_id pick.<strategy>, card_id pick:<card key>): a virtual trade you chose, apart from the system's own
virtual trades and from your real trades. Paper only.

Research daily cards (Turnaround Tuesday and the like: 'buy at the close if ..., sell at the next close') have no levels until the close,
so a pick waits (status 'pending') for the forward test's own trade of the same strategy, market and signal day (source paper, imported
hourly by live_scan.import_research) and copies its fill, exit, R and cost when it settles. If none appears within LINK_DAYS of the card's
day, the card's condition wasn't met: status 'expired', no trade. Cards with their own entry / stop / T1 are recorded 'open' and the
journal's settler settles them like any plan (completed bars, stop first, cost in R).

Since 22 Dec 2026 (user's request: "keep sending set ups and taking those virtual trades") e-mailed cards are taken without a code:
cards with levels by alerts_book.log_alert (source 'alert'), cards without levels here (`take_card` from setuplist.alert, and
`take_emailed` hourly for any that were missed). Every e-mailed card is taken, never a selection.

`settle()` runs hourly in live_scan.every_15. Under 30 picks: far too few to judge.
"""
from __future__ import annotations

import json
import re
import time

SOURCE = "pick"
LINK_DAYS = 4
RELINK_DAYS = 45  # an expired pick still settles if its trade closes later (rules that hold for days report a trade only once it's closed)


def _setup(code: str) -> dict | None:
    from .. import setuplist as SL
    d = SL.load() or {}
    c = code.strip().upper()
    for s in d.get("setups") or []:
        if str((s.get("plan") or {}).get("code") or SL.track_code(s)).upper() == c:
            return s
    return None


def _day(s: dict) -> str | None:
    """The signal day from a research card key, e.g. res:N3:US100:2026-12-14 -> 2026-12-14."""
    k = str(s.get("key") or "")
    tail = k.rsplit(":", 1)[-1]
    return tail if len(tail) == 10 and tail[4] == "-" else None


def take(code: str, journal=None, now: int | None = None, log=print) -> dict | None:
    s = _setup(code)
    if not s:
        log(f"{code}: no card with this code in the saved setup list (today's cards only)")
        return None
    return take_card(s, code, journal, now, log)


def take_emailed(journal=None, now: int | None = None, log=print, sent=None) -> int:
    """Take every e-mailed card without levels that isn't a pick yet (the saved setup list; `sent` = was this card key e-mailed?)."""
    from .. import setuplist as SL
    from . import Journal
    if sent is None:
        from ..notify.etf_monthly import was_sent as sent
    j, n = journal or Journal(), 0
    for s in (SL.load() or {}).get("setups") or []:
        if any(s.get(k) is None for k in ("entry", "stop", "t1")) and s.get("key") and sent(s["key"]) \
                and not j.plans("card_id = ?", (f"pick:{s['key']}",), limit=1, light=True):
            n += bool(take_card(s, journal=j, now=now, log=log))
    return n


def take_card(s: dict, code: str | None = None, journal=None, now: int | None = None, log=print) -> dict | None:
    from . import Journal
    from ..setuplist import track_code
    j = journal or Journal()
    now = now or int(time.time())
    code = str(code or (s.get("plan") or {}).get("code") or track_code(s))
    key = str(s.get("key"))
    card_id = f"pick:{key}"
    old = j.plans("card_id = ?", (card_id,), limit=1)
    if old:
        log(f"{code}: already taken virtually (plan {old[0]['id']}, {old[0]['status']})")
        return old[0]
    side = "long" if str(s.get("side", "")).upper() in ("LONG", "BUY") else "short"
    has_levels = all(s.get(k) is not None for k in ("entry", "stop", "t1"))
    strat = s.get("strategy") or s.get("setup_id") or "card"
    f = dict(created_utc=now, source=SOURCE, setup_id=f"pick.{strat}", market=s.get("market") or "?", card_id=card_id,
             timeframe=s.get("timeframe"), settle_tf="1d" if not has_levels else "15m", direction=side,
             entry_type=str((s.get("plan") or {}).get("type") or "market").lower()[:12],
             entry=float(s["entry"]) if has_levels else 0.0, stop=float(s["stop"]) if has_levels else 0.0,
             tp1=float(s["t1"]) if has_levels else 0.0, tp2=float(s["t2"]) if has_levels and s.get("t2") is not None else None,
             trigger_window_bars=1, max_hold_bars=1, taken=0, status="open" if has_levels else "pending",
             snapshot=json.dumps({"card": {k: s.get(k) for k in CARD_KEYS if s.get(k) is not None},
                                  "code": code.strip().upper()}, default=str),  # compact: the journal cuts long snapshots
             notes=(f"Your virtual pick of card {code.strip().upper()} ({s.get('name') or strat}): "
                    + ("settled by the journal from the card's levels." if has_levels else
                       "no levels until the close; follows the forward test's own trade for this market and day (same fill, exit and cost), "
                       "or expires if the card's condition isn't met.") + " Paper only."))
    if not has_levels:
        f["verdict"] = s.get("order") or s.get("status")
    pid = j.insert_plan(**f)
    log(f"{code}: taken virtually (plan {pid}, {f['status']})")
    return j.get(pid)


CARD_KEYS = ("key", "strategy", "name", "market", "side", "timeframe", "entry", "stop", "t1", "t2", "order", "status")


def _card(p: dict) -> dict:
    """The pick's card from its snapshot. The journal cuts snapshots at db.SNAPSHOT_MAX characters, so picks taken before
    17 Dec 2026 hold broken JSON: read the plain fields the settler needs (key, strategy, ...) from the text instead."""
    raw = p.get("snapshot")
    if not raw:
        return {}
    try:
        return (json.loads(raw) or {}).get("card") or {}
    except (TypeError, ValueError):
        pass
    out = {}
    for k in ("key", "strategy"):  # all the settler needs; nested dicts (plan) come first, so other fields could be the wrong ones
        m = re.search(rf'"{k}":\s*"((?:[^"\\]|\\.)*)"', raw)
        if m:
            out[k] = json.loads(f'"{m.group(1)}"')
    return out


def _linked(j, p: dict) -> dict | None:
    card = _card(p)
    day, strat, mkt = _day(card), card.get("strategy"), p.get("market")
    if not (day and strat and mkt):
        return None
    try:  # the short-term trial stores its trades under the cash index (^STOXX50E for EU50, ...); best.* under the CFD name
        from research.premarket import CASH
    except Exception:
        CASH = {}
    names = {mkt, CASH.get(mkt, mkt)}
    rows = [r for r in j.plans("source = ? AND card_id LIKE ?", ("paper", f"%:{strat}:%"), limit=2000)
            if r.get("market") in names and str(r.get("card_id") or "").endswith(f":{r.get('market')}:{day}T00:00:00+00:00:1")]
    return max(rows, key=lambda r: r["created_utc"]) if rows else None


COPY = ("entry", "stop", "tp1", "tp2", "entry_type", "cost_points", "cost_confirmed", "planned_r", "price_feed", "price_shift",
        "triggered", "trigger_utc", "fill_price", "exit_utc", "exit_price", "exit_reason", "gross_r", "realised_r", "mfe_r", "mae_r",
        "session", "settled_utc")


def settle(journal=None, now: int | None = None, log=print) -> dict:
    """Pending picks: copy the linked forward-test trade once it has settled; expire a pick whose card day passed without one."""
    from . import Journal
    j = journal or Journal()
    now = now or int(time.time())
    out = {"settled": 0, "expired": 0, "waiting": 0}
    from ..news import picks as news_picks  # trades taken from a news e-mail settle by the news-drift rule
    out["settled"] += news_picks.settle(j, log=log)
    todo = j.plans("source = ? AND status = ?", (SOURCE, "pending"), limit=500)
    todo += j.plans("source = ? AND status = ? AND created_utc > ?", (SOURCE, "expired", now - RELINK_DAYS * 86400), limit=500)
    todo = [p for p in todo if p["setup_id"] != news_picks.SETUP]
    for p in todo:
        r = _linked(j, p)
        if r and r.get("status") == "settled":
            j.update_plan(p["id"], status="settled", **{k: r.get(k) for k in COPY},
                          notes=(p.get("notes") or "") + f" Settled from the forward test's trade (plan {r['id']}).")
            out["settled"] += 1
            continue
        if p["status"] == "expired":
            continue
        card = _card(p)
        day = _day(card)
        if not r and day:
            import pandas as pd
            if now > pd.Timestamp(day, tz="UTC").timestamp() + LINK_DAYS * 86400:
                j.update_plan(p["id"], status="expired", triggered=0, realised_r=None, settled_utc=now,
                              exit_reason="not triggered",
                              notes=(p.get("notes") or "") + " The card's condition wasn't met (no forward-test trade that day): no trade.")
                out["expired"] += 1
                continue
        out["waiting"] += 1
    if any(out.values()):
        log(f"picks: {out}")
    return out


def summary(journal=None) -> dict:
    from . import Journal
    j = journal or Journal()
    ps = j.plans("source = ?", (SOURCE,), limit=2000, light=True)
    done = [p for p in ps if p["status"] == "settled" and p.get("triggered") and p.get("realised_r") is not None]
    rs = [float(p["realised_r"]) for p in done]
    return {"picks": len(ps), "pending": sum(p["status"] in ("pending", "open") for p in ps),
            "expired": sum(p["status"] == "expired" for p in ps), "filled": len(done),
            "won": sum(r > 0 for r in rs), "total_r": round(sum(rs), 3) if rs else 0.0,
            "avg_r": round(sum(rs) / len(rs), 3) if rs else None,
            "note": "far too few to judge" if len(rs) < 30 else "progress, not proof",
            "rows": [{k: p.get(k) for k in ("id", "created_utc", "setup_id", "market", "direction", "status", "entry", "exit_price",
                                             "exit_reason", "realised_r", "card_id")} for p in ps[:50]]}


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 2 and sys.argv[1] == "take":
        for c in sys.argv[2:]:
            take(c)
    elif len(sys.argv) > 1 and sys.argv[1] == "settle":
        settle()
    else:
        print(json.dumps(summary(), default=str, indent=1))
