"""WATCH, ENTRY and CANCELLED. Advisory only: it writes alerts, never orders. The same engine runs live and in replay (research/live_scanner/replay.py).

candles(): a new closed 15m candle arrived; look for setups that candle completed.   price(): where the market traded; may only trigger or cancel
a setup already being watched. Rules: docs/LIVE_SCANNER_PLAN.md section 3 and research/live_scanner/PREREG.md.
"""
from __future__ import annotations

from collections import deque
from dataclasses import asdict
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from ..data.sessions import ET, ny_close
from . import patterns as P
from . import setups as S

ROOT = Path(__file__).resolve().parents[2]
M = pd.Timedelta(minutes=1)
WATCH, ENTRY, CANCELLED, NOT_SENT = "WATCH", "ENTRY", "CANCELLED", "NOT SENT"


def load_options() -> dict:
    return yaml.safe_load((ROOT / "config" / "scanner_alerts.yaml").read_text())


def group_keys(strategy: str, mtype: str, tf: str, trend: int, known: pd.Timestamp) -> tuple:
    """(group, parent) names: the group also splits by trend and by before / after 12:00 New York."""
    parent = f"{strategy}|{mtype}|{tf}"
    return f"{parent}|{ {1: 'with', -1: 'against'}.get(trend, 'none') }|{'am' if known.tz_convert(ET).hour < 12 else 'pm'}", parent


def classify(s: S.Setup, mtype: str, records: dict, need_cats: int, need_n: int) -> tuple:
    """(rule, why). Rule "A", "B", "blocked" or "none". records: name -> {all: {n, avg_r, win}, unseen: {...}}."""
    g, p = group_keys(s.strategy, mtype, s.tf, s.trend, s.known)
    for name in (g, p):
        r = (records.get(name) or {}).get("all") or {"n": 0}
        if r["n"] >= need_n and r["avg_r"] < 0:
            return "blocked", f"{r['n']} past examples lost {abs(r['avg_r']):.2f}R on average"
    u = (records.get(g) or {}).get("unseen") or {"n": 0}
    if u["n"] >= need_n and u["avg_r"] > 0:
        return "A", f"{u['n']} unseen examples made {u['avg_r']:+.2f}R on average"
    if len(s.categories) >= need_cats:
        return "B", f"{len(s.categories)} of {len(S.CATEGORIES)} categories agree"
    return "none", f"only {len(s.categories)} of {len(S.CATEGORIES)} categories agree"


class Engine:
    def __init__(self, cfg: dict, rules: dict, opts: dict, costs: dict, records: dict, store=None, news=None, emit=lambda kind, alert: None, policy: bool = True):
        """costs: market -> (round trip %, spread %). news(t) -> name of a release that blocks new alerts at t, or None. policy False: no rule,
        duplicate or daily limit (replay only, to compare every setup with the backtest)."""
        self.cfg, self.rules, self.opts, self.costs, self.records = cfg, rules, opts, costs, records
        self.store, self.news, self.emit, self.policy = store, news or (lambda t: None), emit, policy
        self.watching: dict = {}                              # id -> alert
        self.seen: dict = {m: deque(maxlen=400) for m in cfg["markets"]}      # (time, low, high, half spread)
        if store is not None:
            for a in store.rows("state = ?", (WATCH,)):
                self.watching[a["id"]] = a

    # ---- a new candle
    def candles(self, market: str, now: pd.Timestamp, d15: pd.DataFrame, partner15, healthy: tuple = (True, "live")) -> list:
        """d15: closed regular-session 15m candles. Returns the alerts made (also those not sent)."""
        if not len(d15):
            return []
        close, out = d15.index[-1] + P.M15, []
        for s in S.scan(d15, partner15, self.rules, self.cfg, self.costs[market][0]):
            if s.known == close:
                a = self._new(market, s, now, healthy)
                if a:
                    out.append(a)
        return out

    def _expiry(self, s: S.Setup) -> pd.Timestamp:
        step = P.M15 if s.tf == "15m" else P.H1
        return min(s.known + self.cfg["expiry_candles"][s.tf] * step, ny_close(s.known.tz_convert(ET).date()).tz_convert("UTC"))

    def _new(self, market: str, s: S.Setup, now: pd.Timestamp, healthy: tuple) -> dict | None:
        mtype = self.cfg["markets"][market]["type"]
        rule, why = classify(s, mtype, self.records, self.opts["categories_needed"], self.opts["examples_needed"])
        day = str(now.tz_convert(ET).date())
        key = f"{market}|{'long' if s.side > 0 else 'short'}|{s.strategy}|{s.tf}|{s.anchor}"
        if not self.policy:
            key += f"|{s.known.isoformat()}"
        elif key in self.watching or (self.store and self.store.rows("id = ?", (key,))):
            return None                                        # the same setup again
        group, parent = group_keys(s.strategy, mtype, s.tf, s.trend, s.known)
        a = {"id": key, "day": day, "market": market, "side": s.side, "strategy": s.strategy, "tf": s.tf, "rule": rule, "state": NOT_SENT, "reason": "", "sent": False,
             "known_utc": s.known.isoformat(), "watch_utc": now.isoformat(), "entry_utc": None, "end_utc": None,
             "payload": {**{k: (v.isoformat() if isinstance(v, pd.Timestamp) else list(v) if isinstance(v, tuple) else v) for k, v in asdict(s).items()},
                         "why": why, "group": group, "parent": parent, "expires_utc": self._expiry(s).isoformat(), "cost_pct": self.costs[market][0]}}
        stop = self._refuse(a, s, now, healthy, rule, why)
        if stop:
            a["reason"] = stop
        else:
            a.update(state=WATCH, sent=True)
            self.watching[key] = a
        self._save(a)
        if a["sent"]:
            self.emit(WATCH, a)
        return a

    def _refuse(self, a: dict, s: S.Setup, now, healthy, rule, why) -> str:
        if now >= self._expiry(s):
            return "expired before it could be sent"
        hit = self._since(a, s.known, now)
        if hit:
            return hit
        n = self.news(now)
        if n:
            return f"news: {n}"
        if not healthy[0]:
            return f"live feed: {healthy[1]}"
        if self.policy:
            if rule not in ("A", "B"):
                return f"{'blocked' if rule == 'blocked' else 'rule'}: {why}"
            for b in self.watching.values():
                if (b["market"], b["side"]) == (a["market"], a["side"]):
                    return f"duplicate: already watching {b['id']}"
            if self.store and len(self.store.rows("day = ? AND sent = 1", (a["day"],))) >= self.opts["max_a_day"]:
                return f"limit: {self.opts['max_a_day']} setups already sent today"
        return ""

    def _since(self, a: dict, start, now) -> str:
        """Was the entry or target reached while the candle was on its way? Unknown counts as yes: never alert on a guess."""
        rows = [x for x in self.seen[a["market"]] if start <= x[0] < now]
        gap = pd.Timedelta(minutes=self.opts["price_gap_minutes"])
        times = [start] + [x[0] for x in rows] + [now]
        if max(b - x for x, b in zip(times, times[1:])) > gap:
            return "missed: live prices weren't seen while the candle was on its way"
        for _, lo, hi, half in rows:
            if self._touch(a, lo, hi, half):
                return "missed: the entry was reached before the candle arrived"
            if self._target(a, lo, hi):
                return "missed: the target was reached first"
        return ""

    # ---- a price
    @staticmethod
    def _touch(a, lo, hi, half) -> bool:
        return lo + half <= a["payload"]["entry"] if a["side"] > 0 else hi - half >= a["payload"]["entry"]

    @staticmethod
    def _target(a, lo, hi) -> bool:
        return hi >= a["payload"]["target"] if a["side"] > 0 else lo <= a["payload"]["target"]

    def price(self, market: str, t: pd.Timestamp, lo: float, hi: float, half: float) -> list:
        """The market traded between lo and hi (mid prices; equal for a single quote) at t; half = half the spread."""
        last = self.seen[market][-1] if self.seen[market] else None
        if last and lo == hi and t.floor("min") == last[0].floor("min"):
            self.seen[market][-1] = (t, min(lo, last[1]), max(hi, last[2]), min(half, last[3]))
        else:
            self.seen[market].append((t, lo, hi, half))
        out = []
        for a in [x for x in self.watching.values() if x["market"] == market]:
            prev = last[0] if last else pd.Timestamp(a["watch_utc"])
            if t >= pd.Timestamp(a["payload"]["expires_utc"]):
                out.append(self._end(a, CANCELLED, t, "expired: price never reached the entry"))
            elif t - max(prev, pd.Timestamp(a["watch_utc"])) > pd.Timedelta(minutes=self.opts["price_gap_minutes"]):
                out.append(self._end(a, CANCELLED, t, f"live prices were lost for {(t - prev).total_seconds() / 60:.0f} minutes, so the entry may have been missed"))
            elif self._target(a, lo, hi):
                out.append(self._end(a, CANCELLED, t, "price reached the target without reaching the entry"))
            elif self._touch(a, lo, hi, half):
                n = self.news(t + (M if lo != hi else pd.Timedelta(0)))
                if n:
                    out.append(self._end(a, CANCELLED, t, f"news: the entry was reached too close to {n}"))
                else:
                    a["payload"]["price_at_entry"] = (lo + hi) / 2 if lo == hi else a["payload"]["entry"]
                    out.append(self._end(a, ENTRY, t, "price reached the entry"))
        return out

    def clock(self, now: pd.Timestamp) -> list:
        """Expire watched setups even if no price arrives."""
        return [self._end(a, CANCELLED, now, "expired: price never reached the entry") for a in list(self.watching.values()) if now >= pd.Timestamp(a["payload"]["expires_utc"])]

    def _end(self, a: dict, state: str, t: pd.Timestamp, why: str) -> dict:
        a.update(state=state, reason=why, **({"entry_utc": t.isoformat()} if state == ENTRY else {"end_utc": t.isoformat()}))
        self.watching.pop(a["id"], None)
        self._save(a)
        self.emit(state, a)
        return a

    def _save(self, a: dict) -> None:
        if self.store is not None:
            self.store.save(a)


# ---------------------------------------------------------------- news

def news_check(cfg: dict, fetch=None):
    """news(t) from Forex Factory's high-impact dollar events. No calendar: every new alert is held back, because it can't be checked."""
    from ..altdata import forexfactory as ff
    before, after = pd.Timedelta(minutes=cfg["news_before_min"]), pd.Timedelta(minutes=cfg["news_after_min"])

    def news(t: pd.Timestamp):
        rows = (fetch or ff.fetch)()
        if rows is None:
            return "the news calendar can't be read"
        ev = ff.events_for("US100", (t - after).to_pydatetime(), (t + before).to_pydatetime(), rows, ("High",))
        return f"{ev[0][3]} at {pd.Timestamp(ev[0][0]).tz_convert('Europe/Dublin').strftime('%H:%M')}" if ev else None
    return news
