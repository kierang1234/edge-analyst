"""The decision engine: one deterministic function from a snapshot to a Decision Card. No AI, no network, no clock:
everything comes from the snapshot (engine/snapshot.py), so the same inputs always give the same card, live or replayed.

decide(snap)            -> Decision Card (trade mode: daily bias, 1h structure, 15m trigger; invest mode: weekly, daily)
manage(snap, position)  -> what to do with a position you already hold (never widens a stop)
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from . import factors as fx
from . import indicators as ind
from . import setups as su

ROOT = Path(__file__).resolve().parents[2]
PARAMS = ROOT / "config" / "engine_params.yaml"
EDGE = ROOT / "config" / "edge.json"
ET, DUBLIN = "America/New_York", "Europe/Dublin"
QUOTE_CCY = {"DE40": "EUR", "EU50": "EUR", "FR40": "EUR", "UK100": "GBP", "JP225": "JPY"}


def load_params(path: Path = PARAMS) -> dict:
    import yaml
    return yaml.safe_load(path.read_text())


def load_edge(path: Path = EDGE, merge_live: bool = True) -> dict:
    """Measured results per setup from the latest backtest run (Phase 3), merged with live results (Phase 4: settled
    Decision Cards). A setup whose last 30 settled cards lost money is marked avoid."""
    try:
        e = json.loads(path.read_text())
    except (OSError, ValueError):
        e = {"setups": {}, "note": "no backtest has been run on this engine yet"}
    if merge_live:
        try:
            from ..edge.tracker import live_edge
            for k, v in live_edge().items():
                row = dict(e["setups"].get(k) or {})
                row.update(live_trades=v["live_trades"], live_avg_r=v["live_avg_r"], live_last_30_r=v["last_30_avg_r"])
                cv = (v.get("by_group") or {}).get("cfd") or {}
                row.update(live_cfd_trades=cv.get("live_trades"), live_cfd_avg_r=cv.get("live_avg_r"), live_cfd_last_30_r=cv.get("last_30_avg_r"))
                if v.get("status") == "avoid":
                    row["status"] = "avoid"
                e["setups"][k] = row
        except Exception:
            pass
    return e


# ---------------------------------------------------------------- levels and targets
def _round_step(px: float) -> float:
    return 100.0 if px >= 5000 else 50.0 if px >= 1000 else 10.0 if px >= 200 else 5.0 if px >= 50 else 1.0 if px >= 10 else 0.1


def levels(snap: dict, prep: dict) -> dict:
    """Key levels known at the snapshot time (closed bars only)."""
    d = snap["bars"].get("1d")
    out, named = {}, []
    if d is not None and len(d) >= 2:
        last = d.iloc[-1]
        out.update(pdh=float(last["High"]), pdl=float(last["Low"]), pdc=float(last["Close"]))
        named += [(out["pdh"], "prior-day high"), (out["pdl"], "prior-day low"), (out["pdc"], "prior-day close")]
        per = d.index.tz_convert(ET).tz_localize(None).to_period("W-FRI")
        cur = snap["as_of"].tz_convert(ET).tz_localize(None).to_period("W-FRI")
        done = per[per < cur]
        if len(done):
            pw = d[per == done[-1]]  # the last complete week before the snapshot's week
            out.update(pwh=float(pw["High"].max()), pwl=float(pw["Low"].min()))
            named += [(out["pwh"], "prior-week high"), (out["pwl"], "prior-week low")]
    t = prep["bars"]
    f = prep.get("first_today")
    if f is not None and prep["us_session"]:
        n_or = 1
        orb = t.iloc[f:f + n_or]
        if len(t) - f >= n_or:
            out.update(orh=float(orb["High"].max()), orl=float(orb["Low"].min()))
            named += [(out["orh"], "opening-range high"), (out["orl"], "opening-range low")]
        today = t.iloc[f:]
        out.update(day_high=float(today["High"].max()), day_low=float(today["Low"].min()))
        named += [(out["day_high"], "today's high"), (out["day_low"], "today's low")]  # v2
    h = snap["bars"].get("1h")
    if h is not None and len(h) > 30:
        hi, lo = ind.swings(h.iloc[-200:], 3)
        named += [(float(x), "1h swing high") for x in hi.iloc[-4:]] + [(float(x), "1h swing low") for x in lo.iloc[-4:]]
    out["vwap"] = float(prep["vwap"].iloc[-1])
    named.append((out["vwap"], "VWAP"))
    px = float(t["Close"].iloc[-1])
    step = _round_step(px)
    base = np.floor(px / step) * step
    named += [(base + k * step, "round number") for k in (-2, -1, 1, 2)]
    out["named"] = named
    return out


def targets(cand: dict, lv: dict, p: dict) -> list:
    """T1: the nearest level beyond the entry (at least 0.5R away); T2: the next one at least 0.5R further.
    With no level in reach (6 ATR), a 2R projection, labelled as such."""
    side, e, r, A = cand["side"], cand["entry"], cand["risk"], cand["atr"]
    if cand.get("target") is not None:
        t1 = (float(cand["target"]), cand["target_reason"])
    else:
        ahead = sorted({(round(x, 6), why) for x, why in lv["named"] if (x - e) * side >= 0.5 * r and abs(x - e) <= 6 * A},
                       key=lambda z: abs(z[0] - e))
        t1 = ahead[0] if ahead else (e + side * 2 * r, "no level within 6 ATR: 2R projection (no structure behind it)")
    rest = sorted({(round(x, 6), why) for x, why in lv["named"] if (x - t1[0]) * side >= 0.5 * r and abs(x - e) <= 10 * A},
                  key=lambda z: abs(z[0] - e))
    t2 = rest[0] if rest else (t1[0] + side * r, "1R beyond target 1 (projection)")
    return [t1, t2]


# ---------------------------------------------------------------- edge and conviction
_CFD_REC: dict = {}


def cfd_record() -> dict:
    """backtests/edge/cfd_record.json: each setup's out-of-sample record on the index / commodity / FX CFDs only (user's call, 1 Dec 2026:
    config/edge.json pools a replay that is 96% single stocks, whose 0.27% spread costs ~0.15R a trade vs ~0.04R on the CFDs)."""
    f = Path(__file__).resolve().parents[2] / "backtests" / "edge" / "cfd_record.json"
    try:
        mt = f.stat().st_mtime
    except OSError:
        return {}
    if _CFD_REC.get("mt") != mt:
        _CFD_REC.update(mt=mt, d=(json.loads(f.read_text()).get("setups") or {}))
    return _CFD_REC["d"]


def edge_for(setup_id: str, edge: dict, cfd: bool = False) -> dict:
    """cfd: the market is an index / commodity / FX CFD: judge the setup on its CFD-only record and CFD-only live cards (same rules:
    AVOID needs 100+ trades with an average at or below zero; proven needs 100+ with the 95% interval above zero)."""
    e = (edge.get("setups") or {}).get(setup_id) or {}
    r = cfd_record().get(setup_id) if cfd else None
    if cfd and r:
        n, avg = r.get("trades") or 0, r.get("avg_r")
        lo, hi = (r.get("ci95") or [None, None])[:2]
        why = ([] if n >= 100 else [f"{n} out-of-sample trades on the CFDs (needs 100)"]) + \
              ([] if (lo is not None and lo > 0) else [f"95% interval on expectancy [{lo}, {hi}] includes zero or less"])
        lt, la = e.get("live_cfd_trades"), e.get("live_cfd_avg_r")
        status = "avoid" if (n >= 100 and (avg or 0) <= 0) or ((lt or 0) >= 30 and (e.get("live_cfd_last_30_r") or 0) < 0) else \
            ("proven" if not why else "untested")
        return {"backtest_trades": n, "win_rate": (r.get("won_pct") or 0) / 100, "avg_R": avg, "profit_factor": None, "ci_low": lo,
                "ci_high": hi, "gross_R": r.get("gross_r"), "cost_R": r.get("cost_r"), "live_trades": lt, "live_avg_R": la,
                "source": "backtests/edge/cfd_record.json (CFD markets only)", "status": status, "r_per_month": None, "trades_per_month": None,
                "from": r.get("from"), "to": r.get("to"), "drawdown_12m_p95_pct": None, "why_not": why or None, "scope": "CFD markets only"}
    return {"backtest_trades": e.get("oos_trades"), "win_rate": e.get("oos_win_rate"), "avg_R": e.get("oos_avg_r"),
            "profit_factor": e.get("oos_profit_factor"), "ci_low": e.get("oos_ci_low"), "live_trades": e.get("live_trades"),
            "live_avg_R": e.get("live_avg_r"), "source": e.get("run_id") or "untested",
            "status": e.get("status") or "untested", "ci_high": e.get("oos_ci_high"), "r_per_month": e.get("oos_r_per_month"),
            "trades_per_month": e.get("oos_trades_per_month"), "from": e.get("oos_from"), "to": e.get("oos_to"),
            "drawdown_12m_p95_pct": e.get("oos_drawdown_12m_p95_pct"), "why_not": e.get("why_not")}


def proven(e: dict) -> bool:
    """Positive out-of-sample expectancy after costs on 100+ trades, and not losing live over 30+."""
    ok = (e.get("backtest_trades") or 0) >= 100 and (e.get("avg_R") or 0) > 0 and (e.get("ci_low") is None or e["ci_low"] > 0) \
        and not e.get("why_not")  # Phase 1: every objective constraint (edge/objective.py), drawdown included
    live_bad = (e.get("live_trades") or 0) >= 30 and (e.get("live_avg_R") or 0) < 0
    return ok and not live_bad


def negative(e: dict) -> bool:
    return ((e.get("backtest_trades") or 0) >= 100 and (e.get("avg_R") or 0) <= 0) or \
           ((e.get("live_trades") or 0) >= 30 and (e.get("live_avg_R") or 0) < 0) or e.get("status") == "avoid"


def conviction(e: dict, n_aligned: int, p: dict) -> str:
    c = p["conviction"]
    n = e.get("backtest_trades") or 0
    if not proven(e):
        return "C"
    if n >= c["a_plus"]["min_trades"] and (e.get("ci_low") or 0) > 0 and n_aligned >= c["a_plus"]["aligned"]:
        return "A+"
    if n >= c["a"]["min_trades"] and n_aligned >= c["a"]["aligned"]:
        return "A"
    if n >= c["b"]["min_trades"] and n_aligned >= c["b"]["aligned"]:
        return "B"
    return "C"


def edge_text(e: dict) -> str:
    """The setup's measured record in words: what replaces the old letter grade on cards (user's call, 29 Nov 2026: the grades did not
    predict results out of sample, so cards show measured edge instead)."""
    n = e.get("backtest_trades") or 0
    if not n:
        return "untested: no measured record for this setup"
    wr = e.get("win_rate")
    lo, hi = e.get("ci_low"), e.get("ci_high")
    s = (f"{n} out-of-sample trades{f', won {wr * 100:.0f}%' if isinstance(wr, (int, float)) else ''}, "
         f"{(e.get('avg_R') or 0):+.3f}R a trade after costs" + (f" (95% interval {lo:+.2f} to {hi:+.2f})" if lo is not None and hi is not None else ""))
    if e.get("live_trades"):
        s += f"; live {e['live_trades']} trades, {(e.get('live_avg_R') or 0):+.3f}R"
    return s + ("" if proven(e) else " — not proven")


def conviction_score(e: dict) -> int | None:
    """0-100 from MEASURED edge only (brief 5d): none when the setup isn't proven. No market reading has been shown to add edge
    (factor audit, big-money and filter tests), so nothing else feeds it. Scale: the interval's lower bound, 0R -> 50, +0.20R or more -> 100."""
    if not proven(e):
        return None
    lo = e.get("ci_low") or 0.0
    return int(round(50 + 50 * max(0.0, min(lo / 0.20, 1.0))))


# ---------------------------------------------------------------- sizing and time
def position_size(snap: dict, risk_points: float, settings: dict | None, p: dict) -> dict:
    s = {**p["risk"], **(settings or {})}
    pct = min(float(s.get("risk_pct") or p["risk"]["risk_pct"]), float(p["risk"]["max_risk_pct"]))
    acct = s.get("account")
    if not acct:
        return {"units": None, "risk_pct": pct, "note": "Set your account size in Settings to see the position size."}
    risk_ccy = float(acct) * pct / 100
    quote = QUOTE_CCY.get(snap["symbol"], "USD")
    rate, note = 1.0, ""
    if s.get("currency", "EUR") == "EUR" and quote == "USD":
        eu = snap["ctx_bars"].get("EURUSD=X")
        rate = float(eu["Close"].iloc[-1]) if eu is not None and len(eu) else None
        note = f"converted at EURUSD {rate:.4f}" if rate else "EURUSD unavailable: shown as if 1 EUR = 1 USD"
        rate = rate or 1.0
    elif s.get("currency", "EUR") != quote:
        note = f"prices are in {quote}; not converted from {s.get('currency')}"
    units = risk_ccy * rate / risk_points if risk_points else None
    return {"units": round(units, 3) if units else None, f"risk_{s.get('currency', 'EUR').lower()}": round(risk_ccy, 2), "risk_pct": pct,
            "note": ("Units of the instrument (P/L per 1.0 price move); check Trading 212's quantity steps and margin. " + note).strip()}


def size_card(card: dict, settings: dict | None, params: dict | None = None) -> dict:
    """Position size for a finished card and the viewer's settings (account, risk_pct, currency)."""
    p = params or load_params()
    r = card.get("risk_points")
    if not r:
        return card
    fake = {"symbol": card["ticker"], "ctx_bars": {"EURUSD=X": pd.DataFrame({"Close": [card["eurusd"]]})} if card.get("eurusd") else {}}
    return {**card, "position_size": position_size(fake, r, settings, p)}


def time_stop(snap: dict, p: dict) -> dict:
    a = snap["as_of"].tz_convert(ET)
    close = a.normalize() + pd.Timedelta(hours=16 if snap["spec"].get("session") == "us" else 17)
    stop = close - pd.Timedelta(minutes=p["rules"]["close_buffer_min"])
    if stop <= a:
        stop += pd.Timedelta(days=1 if a.dayofweek < 4 else 3)
    return {"at_utc": stop.tz_convert("UTC").isoformat(timespec="minutes"),
            "text": f"close by {stop.tz_convert(DUBLIN):%H:%M} Dublin ({stop:%H:%M} ET), {p['rules']['close_buffer_min']} minutes before the "
                    f"{'US close' if snap['spec'].get('session') == 'us' else 'futures daily close'}, if no target or stop is hit"}


def _events(snap: dict, start, end) -> list:
    from ..altdata.calendar import filter_events
    try:
        return filter_events(snap.get("events") or [], snap["symbol"], start, end)
    except Exception:
        return []


# ---------------------------------------------------------------- trade mode
def decide(snap: dict, params: dict | None = None, edge: dict | None = None, settings: dict | None = None,
           assume_edge: bool = False) -> dict:
    """assume_edge: the backtest's mode. It measures the edge, so it can't require one: the edge gate is lifted and the
    grade comes from the aligned factor groups alone. Every other rule applies exactly as live."""
    p = params or load_params()
    edge = edge if edge is not None else load_edge()
    if snap["mode"] == "invest":
        return decide_invest(snap, p, edge, settings)
    b = snap["bars"]
    t, h, d = b.get("15m"), b.get("1h"), b.get("1d")
    base = _card_base(snap, p)
    if t is None or len(t) < 60 or h is None or len(h) < 60 or d is None or len(d) < 30:
        return {**base, "action": "WAIT", "plain_english": "Not enough closed bars to analyse this market.", "wait_reasons": ["not enough data"]}

    prep = su.prepare(t, snap["spec"])
    regs = {"15m": fx.regime(t, p), "1h": fx.regime(h, p), "1d": fx.regime(d, p)}
    mom = fx.momentum_group(t, p)
    vol = fx.volatility_info(t, p)
    lv = levels(snap, prep)
    px = float(t["Close"].iloc[-1])
    groups = {"trend": fx.trend_group(d, h, p), "momentum": mom, "volume": fx.volume_group(t, prep["vwap"], prep.get("rvol")),
              "structure": fx.structure_group(px, lv, h, p),
              "context": fx.context_group(snap["ctx_bars"], snap["ctx_bars"].get(snap["symbol"]), snap["is_stock"])}
    total = fx.combine(groups, p["groups"]["weights"])
    if (snap["data"] or {}).get("volume_repaired_today"):  # bad volume prints today: RVOL unknown, not a wrong number
        prep["rvol"] = None
    cands = su.detect(prep, lv, mom, vol, regs["1h"]["regime"], p)
    _remember(snap, p, t, cands, lv)
    pick = su.choose(cands, regs["1h"]["regime"])
    state = "triggered" if pick else None
    recent = _recent(snap, p, t, regs["1h"]["regime"]) if p["setups"].get("state_bars") else []
    if pick is None:
        inplay = [x["reentry"] for x in recent if x["state"] == "in-play" and x.get("reentry")]
        pick = su.choose(inplay, regs["1h"]["regime"])
        state = "in-play" if pick else None
    plans = []
    for a in su.armed(prep, lv, mom, vol, regs["1h"]["regime"], p):
        tg_a = targets(a, lv, p)
        plans.append({"setup": a["name"], "setup_id": a["id"], "side": "long" if a["side"] > 0 else "short", "if": a["trigger"],
                      "entry": round(a["entry"], 6), "stop": round(a["stop"], 6), "target_1": round(tg_a[0][0], 6), "entry_type": a.get("entry_type", "stop"),
                      "R_t1": round(abs(tg_a[0][0] - a["entry"]) / a["risk"], 2), "note": a.get("note"),
                      "status": "armed: approximate levels until it triggers; paper only until measured"})
    card = {**base, "regime": regs, "groups": {k: {"score": v["score"], "parts": v.get("parts", {})} for k, v in groups.items()},
            "group_total": total, "volatility": vol, "rvol": prep.get("rvol"), "price": round(px, 6),
            "levels": {k: round(v, 6) for k, v in lv.items() if k != "named"},
            "candidates": [{"id": c["id"], "side": "long" if c["side"] > 0 else "short", "allowed": regs["1h"]["regime"] in c["allowed_regimes"]} for c in cands],
            "setup_state": state, "armed": plans,
            "setups_recent": [{"setup": x["name"], "side": "long" if x["side"] > 0 else "short", "signal_bar_et": x["at_et"],
                               "state": x["state"], "why": x["why"]} for x in recent]}
    vix_b = snap["ctx_bars"].get("^VIX")
    vix_now = float(vix_b["Close"].iloc[-1]) if vix_b is not None and len(vix_b) else None
    from ..edge.playbook import regime_of
    card["market_regime"] = regime_of(vix_now, regs["1h"]["regime"], vol.get("bb_width_pct"))  # Phase 5 (validation/playbook.json)
    card["drivers"] = _drivers(groups, total)
    if (snap["data"] or {}).get("volume_repaired_today"):
        card["data"]["volume_note"] = (f"{len(snap['data']['volume_repaired_today'])} of today's bars had impossible volume prints from the "
                                       "feed: RVOL and volume readings are unknown today")

    wait, avoid = [], []
    ts = time_stop(snap, p)
    card["time_stop"] = ts["text"]
    if snap["live"] and not snap.get("market_open", True):
        wait.append(f"market closed ({snap['data'].get('badge')})")
    elif snap["data"].get("status") == "waiting":
        wait.append(f"{snap['data'].get('badge')}: the levels below use the previous session's prices")
    elif snap["data"].get("stale"):
        wait.append(f"data stale ({snap['data'].get('badge')})")
    for tf in ("15m", "1h"):
        if regs[tf]["regime"] == "high-volatility chop":
            wait.append(f"{tf} regime is high-volatility chop")
    dtr, htr = regs["1d"]["regime"], regs["1h"]["regime"]
    conflict = ("up" in dtr and "down" in htr) or ("down" in dtr and "up" in htr)

    if pick is None:
        side = 1 if total > 0 else -1 if total < 0 else 0
        wide = [c for c in cands if c["too_wide"]]
        why_none = (f"{wide[0]['name']} ({'long' if wide[0]['side'] > 0 else 'short'}) found, but its stop would be "
                    f"{wide[0]['risk'] / wide[0]['atr']:.1f} ATR away (max {p['setups']['max_stop_atr']})") if wide else "no named setup on the last closed 15m bar"
        card.update(action="WAIT", setup=None, conviction="C", side=None, wait_reasons=wait + [why_none],
                    flip_condition=_flip_structural(lv, prep, px, side), edge=None)
        card["confluences"], card["against"] = _why(groups, side, snap, card) if side else ([], [])
        card["lean"] = "long" if side > 0 else "short" if side < 0 else None
        card["edge_text"], card["conviction_score"] = "no setup on this bar: nothing to measure", None
        card["plain_english"] = (f"No trade: {why_none}. The factor groups lean "
                                 f"{'bullish' if total > 0.15 else 'bearish' if total < -0.15 else 'neither way'} ({total:+.2f}); wait for a setup.")
        return card

    side = pick["side"]
    sid = pick["id"] + ("_reentry" if pick.get("reentry") else "")
    e = edge_for(sid + ("_ct" if pick["counter_trend"] else ""), edge, cfd=not snap.get("is_stock"))
    if assume_edge:
        e = {**e, "backtest_trades": 1000, "avg_R": 1.0, "ci_low": 1.0, "live_trades": 0, "status": "assumed for the backtest"}
    tg = targets(pick, lv, p)
    from ..data.costs import round_trip
    cost = float(round_trip(snap["symbol"], px))
    r = pick["risk"]
    rr1 = (abs(tg[0][0] - pick["entry"]) - cost) / r
    rr2 = (abs(tg[1][0] - pick["entry"]) - cost) / r
    al = fx.aligned(groups, side, p["groups"]["aligned_min"])
    grade = conviction(e, len(al), p)

    for blk in p.get("blocks") or []:  # narrow filters accepted by the improvement loop (engine_params.yaml, versioned)
        if blk.get("setup") == pick["id"] and (
                ("hours_et" in blk and (snap["as_of"] - pd.Timedelta(minutes=15)).tz_convert(ET).hour in blk["hours_et"]) or
                ("regimes" in blk and regs["1h"]["regime"] in blk["regimes"])):
            wait.append(f"{pick['name']} is filtered out here ({blk.get('why', 'accepted filter')}, params v{p.get('version')})")
    if regs["1h"]["regime"] not in pick["allowed_regimes"]:
        wait.append(f"{pick['name']} isn't allowed in a 1h '{regs['1h']['regime']}' regime")
    if conflict and not pick["counter_trend"]:
        wait.append(f"timeframes conflict: daily {dtr}, 1h {htr}")
    if pick["counter_trend"] and not proven(e):
        wait.append("counter-trend, and not backtested as a counter-trend setup")
    m = prep.get("mins_since_open")
    if m is not None and 0 <= m < p["rules"]["open_quiet_min"] and pick["id"] != "opening_range_breakout":
        wait.append(f"first {p['rules']['open_quiet_min']} minutes after the open")
    soon = _events(snap, snap["as_of"], snap["as_of"] + pd.Timedelta(minutes=p["rules"]["event_quiet_min"]))
    soon = [x for x in soon if x["kind"] in ("economic", "fomc")]
    if soon:
        wait.append(f"high-impact release within {p['rules']['event_quiet_min']} min: {soon[0]['event']} ({soon[0]['when_et']})")
    hold_ev = _events(snap, snap["as_of"], pd.Timestamp(ts["at_utc"]))
    earn = [x for x in hold_ev if x["kind"] == "earnings" and x.get("symbol") == snap["symbol"]]
    if earn and not p["rules"]["trade_earnings"]:
        wait.append(f"earnings inside the hold: {earn[0]['when_et']}")
    room = _room(prep, d, pick["entry"], side)
    if room is not None and p["rules"].get("room_to_target", True):
        need = abs(tg[0][0] - pick["entry"])
        if need > room["left"]:
            wait.append(f"not enough room: target 1 is {need:.2f} away, but the day's remaining expected range is about {room['left']:.2f} "
                        f"(daily ATR {room['atr_d']:.2f}, {room['done']:.2f} already done)")
        elif abs(tg[1][0] - pick["entry"]) > room["left"]:
            edge_px = pick["entry"] + side * room["left"]
            tg = [tg[0], (edge_px, f"end of the day's expected range (daily ATR {room['atr_d']:.2f}); the next level is beyond it")]
            rr2 = (abs(tg[1][0] - pick["entry"]) - cost) / r
    min_rr = p["rules"]["min_rr"] if grade in ("A+", "A") else p["rules"]["min_rr_b"]
    if rr1 < min_rr:
        wait.append(f"cost-adjusted R:R to target 1 is {rr1:.2f}, below {min_rr}")
    if cost > p["rules"]["max_cost_frac"] * r:
        avoid.append(f"spread and costs ({cost:.4g}) are {cost / r:.0%} of the stop distance")
    if snap["is_stock"]:
        sb = snap["ctx_bars"].get(snap["symbol"])
        if sb is not None and len(sb) >= 20:
            dv = float((sb["Close"] * sb["Volume"]).iloc[-20:].mean())
            if dv < p["rules"]["min_dollar_volume"]:
                avoid.append(f"thin liquidity: ${dv / 1e6:.0f}M a day on average")
    if negative(e):
        live_neg = (e.get("live_trades") or 0) >= 30 and (e.get("live_avg_R") or 0) < 0
        bt_neg = (e.get("backtest_trades") or 0) >= 100 and (e.get("avg_R") or 0) <= 0
        where = f" ({e['scope']})" if e.get("scope") else ""
        if live_neg and not bt_neg:
            avoid.append(f"{pick['name']} is losing in live forward testing{where}: {e.get('live_avg_R')}R a trade over {e.get('live_trades')} "
                         f"settled cards (its backtest: {e.get('avg_R')}R over {e.get('backtest_trades')} trades)")
        else:
            avoid.append(f"{pick['name']} has negative measured expectancy{where} ({e.get('avg_R')}R over {e.get('backtest_trades')} backtest trades"
                         + (f", {e.get('live_avg_R')}R over {e.get('live_trades')} live" if e.get("live_trades") else "") + ")")

    if avoid:
        action = "AVOID"
    elif wait:
        action = "WAIT"
    elif not proven(e):
        action = "WAIT"
        wait.append("this setup has no proven out-of-sample edge yet: paper trade only")
    else:
        action = "LONG" if side > 0 else "SHORT"
    valid = snap["as_of"] + pd.Timedelta(minutes=15 * p["setups"]["entry_valid_bars"])
    card.update(
        action=action, side="long" if side > 0 else "short", setup=pick["name"], setup_id=sid, conviction=grade, edge=e,
        room_to_target=room,
        counter_trend=bool(pick["counter_trend"]),
        paper_only=action in ("WAIT", "AVOID"),
        entry={"type": pick["entry_type"], "price": round(pick["entry"], 6), "zone": [round(z, 6) for z in pick["zone"]],
               "valid_until": f"{valid.tz_convert(ET):%H:%M} ET ({valid.tz_convert(DUBLIN):%H:%M} Dublin)"},
        stop={"price": round(pick["stop"], 6), "reason": pick["stop_reason"]},
        targets=[{"price": round(tg[0][0], 6), "R": round(rr1, 2), "reason": tg[0][1], "action": "take 50%, move the stop to breakeven"},
                 {"price": round(tg[1][0], 6), "R": round(rr2, 2), "reason": tg[1][1], "action": "exit the rest"}],
        risk_reward=round(rr2, 2), risk_reward_t1=round(rr1, 2), cost_points=round(cost, 6), cost_R=round(cost / r, 3) if r else None,
        cost_confirmed=bool(snap["cost"].get("confirmed")), risk_points=round(r, 6),
        position_size=position_size(snap, r, settings, p), aligned_groups=al, time_stop_utc=ts["at_utc"],
        wait_reasons=wait, avoid_reasons=avoid, invalidation=pick["invalidation"],
        flip_condition=f"{pick['invalidation']} cancels it; beyond the stop {pick['stop']:.2f} the {('long' if side > 0 else 'short')} idea is wrong "
                       f"and the bias turns neutral",
    )
    card["confluences"], card["against"] = _why(groups, side, snap, card)
    from ..edge.playbook import for_card
    pb = for_card(sid + ("_ct" if pick["counter_trend"] else ""), card["market_regime"], grade, proven(e) and action in ("LONG", "SHORT"))
    card["playbook"] = pb
    ps = card.get("position_size") or {}
    if ps.get("units") is not None:
        ps["units_full"] = ps["units"]
        ps["units"] = round(ps["units"] * pb["size_factor"], 3) if pb["size_factor"] else 0
    ps["size_factor"] = pb["size_factor"]
    ps["size_why"] = pb["why"]
    card["position_size"] = ps
    card["edge_text"] = edge_text(card.get("edge") or {})
    card["conviction_score"] = conviction_score(card.get("edge") or {})
    card["plain_english"] = _plain(card)
    return card


# ---------------------------------------------------------------- setup state, room, flips (engine v2)
from collections import OrderedDict

_TRIG: "OrderedDict" = OrderedDict()  # (feed, bar, close, basis, version) -> (candidates, levels): earlier bars' detections


def _tkey(snap: dict, p: dict, tp: pd.DataFrame) -> tuple:
    return (snap["feed"], str(tp.index[-1]), round(float(tp["Close"].iloc[-1]), 6), round(float(snap.get("basis") or 0), 4), p.get("version"))


def _remember(snap: dict, p: dict, t: pd.DataFrame, cands: list, lv: dict) -> None:
    _TRIG[_tkey(snap, p, t)] = (cands, lv)
    while len(_TRIG) > 50000:
        _TRIG.popitem(last=False)


def _recent(snap: dict, p: dict, t: pd.DataFrame, reg_h: str) -> list:
    """Setups that fired on one of the last `state_bars` closed bars, with their state now (setups.follow)."""
    K = int(p["setups"].get("state_bars") or 0)
    out, px = [], float(t["Close"].iloc[-1])
    A = float(ind.atr(t, p["indicators"]["atr"]).iloc[-1])
    seen = set()
    for j in range(1, min(K, len(t) - 60) + 1):
        tp = t.iloc[:len(t) - j]
        key = _tkey(snap, p, tp)
        hit = _TRIG.get(key)
        if hit is None:
            pp = su.prepare(tp, snap["spec"])
            if (snap["data"] or {}).get("volume_repaired_today"):
                pp["rvol"] = None
            lvp = levels(snap, pp)
            hit = (su.detect(pp, lvp, fx.momentum_group(tp, p), fx.volatility_info(tp, p), reg_h, p), lvp)
            _TRIG[key] = hit
        cands, lvp = hit
        after = t.iloc[len(t) - j:]
        for c in su.choose_all(cands, reg_h):
            if (c["id"], c["side"]) in seen:  # the latest signal of each setup and side only
                continue
            seen.add((c["id"], c["side"]))
            t1 = c.get("target") if c.get("target") is not None else targets(c, lvp, p)[0][0]
            st, why = su.follow(c, after, t1, p["setups"]["entry_valid_bars"])
            row = {"name": c["name"], "id": c["id"], "side": c["side"], "state": st, "why": why,
                   "at_et": f"{tp.index[-1].tz_convert(ET):%H:%M}"}
            if st == "in-play":
                row["reentry"] = su.reentry(c, px, A)
            out.append(row)
    return out


def _room(prep: dict, d: pd.DataFrame, entry: float, side: int) -> dict | None:
    """How far price can still be expected to travel today: the daily ATR less the range already made, measured from the
    session extreme on the far side. None outside a session or without daily bars."""
    f = prep.get("first_today")
    if f is None or d is None or len(d) < 20:
        return None
    today = prep["bars"].iloc[f:]
    if not len(today):
        return None
    A_d = float(ind.atr(d).iloc[-1])
    hi, lo = float(today["High"].max()), float(today["Low"].min())
    left = max(0.0, (lo + A_d) - entry) if side > 0 else max(0.0, entry - (hi - A_d))
    return {"atr_d": round(A_d, 6), "done": round(hi - lo, 6), "left": round(left, 6)}


def _flip_structural(lv: dict, prep: dict, px: float, lean: int) -> str:
    """What would change the call, in structure (never a round number a point away): a reclaim of VWAP / the opening range /
    the last 15m swing, followed by a higher low (or a lower high), at least half a 15m ATR from price."""
    t = prep["bars"]
    A = float(ind.atr(t).iloc[-1]) if len(t) > 20 else 0.0
    hi, lo = ind.swings(t.iloc[-120:], 2)
    above = [(lv["vwap"], "VWAP")] + ([(lv["orl"], "opening-range low")] if lv.get("orl") and px < lv["orl"] else []) \
        + ([(lv["orh"], "opening-range high")] if lv.get("orh") and px < lv["orh"] else []) \
        + ([(float(hi.iloc[-1]), "last 15m swing high")] if len(hi) else [])
    below = [(lv["vwap"], "VWAP")] + ([(lv["orh"], "opening-range high")] if lv.get("orh") and px > lv["orh"] else []) \
        + ([(lv["orl"], "opening-range low")] if lv.get("orl") and px > lv["orl"] else []) \
        + ([(float(lo.iloc[-1]), "last 15m swing low")] if len(lo) else [])
    up = sorted([x for x in above if x[0] - px >= 0.5 * A], key=lambda z: z[0] - px)
    dn = sorted([x for x in below if px - x[0] >= 0.5 * A], key=lambda z: px - z[0])
    bits = []
    if up:
        bits.append(f"longs need a 15m close back above the {up[0][1]} {up[0][0]:.2f}, then a higher low")
    if dn:
        bits.append(f"shorts need a 15m close below the {dn[0][1]} {dn[0][0]:.2f}, then a lower high")
    if lean < 0:
        bits.reverse()
    return "; ".join(bits) or "wait for a setup: no structural level within reach"


GROUP_WORDS = {"trend": "trend (daily and 1h EMAs, slope, ADX)", "momentum": "momentum (RSI, Stochastic RSI, MACD, rate of change)",
               "volume": "volume (VWAP side, OBV, buy/sell estimate, RVOL)", "structure": "structure (levels and swings)",
               "context": "market context (QQQ/SPY, VIX, yields, dollar, sector)"}


def _drivers(groups: dict, total: float) -> list:
    """The three factor groups pulling hardest, signed. Descriptive: the factor audit found none predictive (docs/FACTOR_AUDIT.md)."""
    g = sorted(((k, v["score"]) for k, v in groups.items() if abs(v.get("score") or 0) > 0), key=lambda kv: -abs(kv[1]))[:3]
    return [f"{GROUP_WORDS.get(k, k)} {v:+.2f} ({'bullish' if v > 0 else 'bearish'})" for k, v in g]


def _why(groups: dict, side: int, snap: dict, card: dict) -> tuple:
    """One line per factor group, not per indicator: the readings inside a group are functions of the same prices
    (18 'bearish' confluences on 20 Nov 2026 were about one piece of information). Each line says how many readings agree."""
    pro, con = [], []
    for g, v in groups.items():
        parts = v.get("parts") or {}
        n_bull = sum(1 for x in parts.values() if x > 0)
        n_bear = sum(1 for x in parts.values() if x < 0)
        sc = v.get("score") or 0
        if not parts or abs(sc) < 0.05:
            continue
        word = "bullish" if sc > 0 else "bearish"
        line = f"{GROUP_WORDS.get(g, g)}: {word} {sc:+.2f} ({n_bull} of {len(parts)} readings bullish, {n_bear} bearish; one piece of information)"
        (pro if sc * side > 0 else con).append(line)
    rv = card.get("rvol")
    if rv is not None:
        (pro if rv >= 1.5 else con).append(f"RVOL {rv:.1f} (same time of day)")
    soon = _events(snap, snap["as_of"], snap["as_of"] + pd.Timedelta(days=1))
    con += [f"{x['event']} {x['when_et']}" for x in soon[:3]]
    return pro, con


def _plain(c: dict) -> str:
    if c["action"] in ("LONG", "SHORT"):
        t1 = c["targets"][0]
        return (f"{'Buy' if c['action'] == 'LONG' else 'Sell'} on {c['setup'].lower()}: {c['entry']['type']} entry at {c['entry']['price']}, stop "
                f"{c['stop']['price']}, first target {t1['price']} ({t1['R']}R after costs). Measured: {c.get('edge_text') or 'untested'}; {c['time_stop']}.")
    why = (c.get("avoid_reasons") or c.get("wait_reasons") or ["no setup"])[0]
    return (f"{'Avoid' if c['action'] == 'AVOID' else 'No trade'}: {why}. The {c['setup'].lower() if c.get('setup') else 'setup'} "
            f"({c.get('side')}) levels are shown for paper trading only.")


def _card_base(snap: dict, p: dict) -> dict:
    return {"ticker": snap["symbol"], "name": snap["name"], "mode": snap["mode"], "as_of_utc": snap["as_of"].isoformat(timespec="minutes"),
            "data": {"source": snap["data"].get("source"), "last_bar": snap["data"].get("last_bar_utc"), "delayed": snap["data"].get("status") not in ("live", "replay"),
                     "badge": snap["data"].get("badge"), "stale": bool(snap["data"].get("stale"))},
            "clock": snap.get("clock"), "engine_version": p.get("version"), "feed_note": snap["spec"].get("note"),
            "eurusd": round(float(snap["ctx_bars"]["EURUSD=X"]["Close"].iloc[-1]), 5) if len(snap["ctx_bars"].get("EURUSD=X", [])) else None}


# ---------------------------------------------------------------- invest mode
def decide_invest(snap: dict, p: dict, edge: dict, settings: dict | None = None, fundamentals: dict | None = None) -> dict:
    """Weekly trend, daily timing, plus fundamentals. Setup: weekly uptrend, daily pullback to the 20/50 EMA with momentum turning up."""
    b = snap["bars"]
    d, w = b.get("1d"), b.get("1w")
    base = _card_base(snap, p)
    if d is None or len(d) < 200 or w is None or len(w) < 60:
        return {**base, "action": "WAIT", "plain_english": "Not enough history to analyse this for investing.", "wait_reasons": ["not enough data"]}
    rw, rd = fx.regime(w, p), fx.regime(d, p)
    c = d["Close"]
    e20, e50 = ind.ema(c, 20), ind.ema(c, 50)
    A = float(ind.atr(d).iloc[-1])
    st = ind.stoch_rsi(c)
    turn = st["k"].iloc[-1] > st["d"].iloc[-1] and st["k"].iloc[-2] <= st["d"].iloc[-2] and st["k"].iloc[-3:].min() < 30
    near = float(d["Low"].iloc[-5:].min()) <= max(e20.iloc[-1], e50.iloc[-1]) + 0.5 * A
    px = float(c.iloc[-1])
    hi, lo = ind.swings(d.iloc[-250:], 3)
    swing_lo = float(lo.iloc[-1]) if len(lo) else float(d["Low"].iloc[-20:].min())
    stop = min(swing_lo, float(e50.iloc[-1])) - 0.5 * A
    f = fundamentals or snap.get("fundamentals") or {}
    og = (f.get("oglove") or {}).get("verdict") if isinstance(f.get("oglove"), dict) else None
    sn = f.get("safety_net") or {}
    valuation = (f"PEG {sn.get('peg')}, FCF yield {sn.get('fcf_yield')}" if sn else "valuation unavailable (no statements)")
    thesis = (f"Weekly {rw['regime']}; daily {rd['regime']}" + (f"; earnings quality {og}" if og else ""))
    e = edge_for("weekly_trend_daily_pullback", edge)
    setup = rw["regime"] == "trending up" and near and turn and px > stop
    wait = []
    if not setup:
        wait.append("no weekly-trend daily-pullback setup today")
    if og and str(og).upper().startswith("FAIL"):
        wait.append(f"earnings quality check failed ({og})")
    notes = []
    if not og or str(og).upper() in ("UNKNOWN", "N/A"):
        notes.append("earnings quality unknown (statements missing from the feed): counts as unknown, not a failure, but lowers confidence")
    if setup and not proven(e):
        wait.append("this setup has no proven out-of-sample edge yet: paper only")
    action = "BUY" if setup and not wait else "AVOID" if negative(e) else "WAIT"
    r = px - stop
    t1 = float(hi.iloc[-1]) if len(hi) and hi.iloc[-1] > px + r else px + 2 * r
    t1_reason = "last daily swing high or 2R"
    from ..data.integrity import measured_reach
    reach = measured_reach(d, pct=50)
    if reach and t1 > px * (1 + reach):  # NVDA's target sat 61% above price on 20 Nov 2026: cap at a measured distance
        t1, t1_reason = px * (1 + reach), (f"capped at +{reach:.0%}: half of the 40-session windows in this market's last "
                                           f"{len(d)} sessions gained less (in-sample, descriptive)")
    return {**base, "action": action, "setup": "Weekly trend, daily pullback" if setup else None, "setup_id": "weekly_trend_daily_pullback",
            "side": "long", "conviction": conviction(e, 0, p), "edge": e, "paper_only": action != "BUY", "regime": {"1w": rw, "1d": rd},
            "entry": {"type": "limit", "price": round(px, 4), "zone": [round(px - 0.25 * A, 4), round(px, 4)], "valid_until": "next 5 sessions"},
            "stop": {"price": round(stop, 4), "reason": "below the last daily swing low / 50-day EMA less 0.5 ATR"},
            "targets": [{"price": round(t1, 4), "R": round((t1 - px) / r, 2) if r > 0 else None, "reason": t1_reason}], "notes": notes,
            "position_size": position_size(snap, r, settings, p) if r > 0 else None, "thesis": thesis, "valuation_check": valuation,
            "invalidation": f"a weekly close below the 50-day EMA {e50.iloc[-1]:.2f} or the swing low {swing_lo:.2f}", "wait_reasons": wait,
            "plain_english": (f"{'Buy' if action == 'BUY' else 'No buy'}: {thesis}. " + (wait[0] if wait else f"Stop {stop:.2f}, target {t1:.2f}.")),
            "time_stop": "review weekly"}


# ---------------------------------------------------------------- position management
def manage(snap: dict, position: dict, params: dict | None = None, card: dict | None = None) -> dict:
    """position: side ('long'/'short'), entry, size, entered_utc, stop (optional), t1 (optional).
    Returns HOLD / TRIM / ADD / EXIT / MOVE STOP, with open P&L in R. Never moves a stop further away."""
    p = params or load_params()
    card = card or decide(snap, p)
    t = snap["bars"]["15m"]
    side = 1 if position["side"] == "long" else -1
    entry = float(position["entry"])
    last = t.iloc[-1]
    px = float(last["Close"])
    A = float(ind.atr(t).iloc[-1])
    stop = float(position["stop"]) if position.get("stop") else entry - side * 1.5 * A
    risk = abs(entry - stop) or A
    open_r = side * (px - entry) / risk
    out = {"open_R": round(open_r, 2), "price": px, "current_stop": stop, "actions": []}
    # 1. stop hit or structure broken on a closed bar
    if side * (float(last["Close"]) - stop) <= 0:
        out.update(action="EXIT", why=f"the 15m bar closed beyond your stop {stop:.2f}")
        return out
    ts = pd.Timestamp(time_stop(snap, p)["at_utc"])
    if snap["mode"] == "trade" and snap["as_of"] >= ts:
        out.update(action="EXIT", why="intraday time stop: close before the session ends")
        return out
    soon = _events(snap, snap["as_of"], snap["as_of"] + pd.Timedelta(minutes=p["rules"]["event_quiet_min"]))
    soon = [x for x in soon if x["kind"] in ("economic", "fomc") or (x["kind"] == "earnings" and x.get("symbol") == snap["symbol"])]
    if card.get("side") and card["side"] != position["side"] and card.get("action") in ("LONG", "SHORT"):
        out.update(action="EXIT", why=f"an opposite {card['setup']} signal on the 15m with a measured edge")
        return out
    t1 = position.get("t1") or ((card.get("targets") or [{}])[0].get("price") if card.get("side") == position["side"] else None)
    new_stop = None
    if t1 and side * (px - float(t1)) >= 0:
        out["actions"].append("TRIM: target 1 reached, take 50%")
        new_stop = entry
    if open_r >= 2:
        swing = float(t["Low"].iloc[-6:].min()) if side > 0 else float(t["High"].iloc[-6:].max())
        new_stop = swing if new_stop is None else (max(new_stop, swing) if side > 0 else min(new_stop, swing))
    elif open_r >= 1 and new_stop is None:
        new_stop = entry
    if new_stop is not None and side * (new_stop - stop) > 0:  # tighter only, never wider
        out["actions"].append(f"MOVE STOP TO {new_stop:.2f}")
        out["new_stop"] = round(new_stop, 6)
    if soon:
        out["actions"].append(f"{soon[0]['event']} at {soon[0]['when_et']}: consider TRIM or EXIT before it")
    if card.get("action") in ("LONG", "SHORT") and card.get("side") == position["side"] and open_r >= 1 and card.get("conviction") in ("A+", "A"):
        out["actions"].append("ADD allowed: a new tested same-side setup, with the original stop at breakeven or better")
    out["action"] = "TRIM" if any(a.startswith("TRIM") for a in out["actions"]) else \
        "MOVE STOP" if "new_stop" in out else "HOLD"
    out["why"] = "; ".join(out["actions"]) or "no stop, target, time or opposite-signal condition met"
    return out
