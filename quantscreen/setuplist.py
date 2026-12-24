"""Every setup on now, with its history (user's call, 1 Dec 2026: "don't ignore the ones that aren't always working: give me the
likelihood of profit, how much R, and how many times it worked on historical data", on the Scan page and in the emails).

build() gathers the setups the system finds right now from three places and attaches to each the history its results file holds:
- the decision engine (quantscreen/engine) on the CFD markets: its named setup or armed if/then plan, with the setup's out-of-sample
  replay record (config/edge.json: trades, win rate, average R after costs, dates);
- the live scanner (book/live_scan: ICT models and the other day-trade rules on the ETF proxies): that variant's whole-history record
  on that market and on all 18 markets (backtests/book/site_trades/ledger_markets.csv.gz, in-sample), plus the walk-forward record
  when it is the frozen variant (backtests/book/book.json);
- the research strategies' next-session triggers (research/premarket.py -> backtests/research/premarket.json).
Nothing is filtered out for losing: each card says plainly whether its history made or lost money. A past win rate is a description
of past trades, not a forecast; under 30 past trades is too few to judge. Paper / virtual until a strategy is proven.

Runs in GitHub Actions (.github/workflows/scan.yml, every 15 minutes on weekdays from 07:00 UTC) and is saved to the online journal
(table live_scan, id 'setuplist'); the website only reads it (Render is too small to scan).
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
ENGINE_MARKETS = ["US100", "US500", "GOLD", "OIL", "DE40", "US30", "US2000", "UK100", "SILVER", "EURUSD", "GBPUSD", "USDJPY"]
FAV = ["US100", "US500", "GOLD", "OIL", "DE40"]
CHART_BARS = 90
SAVE_ID = "setuplist"


# ---------------------------------------------------------------- history wording
def verdict(h: dict | None) -> tuple:
    """-> (rank, words): how the setup's history reads. rank sorts the list (lower first)."""
    if not h or not h.get("trades"):
        return 4, "no history: untested"
    n, r = h["trades"], h.get("avg_r")
    if n < 30:
        return 3, f"only {n} past trades: too few to judge"
    if r is None:
        return 4, "no average on file"
    lo = (h.get("ci95") or [None])[0]
    if r > 0 and lo is not None and lo > 0:
        return 0, "made money on average (95% interval above zero)"
    if r > 0.02:
        return 1, "made money on average, but not proven (the interval includes zero)"
    if r >= -0.02:
        return 2, "about break-even after costs"
    return 3, "lost money on average after costs"


def history_line(h: dict | None) -> str:
    if not h or not h.get("trades"):
        return "No past trades on file for this rule: untested."
    span = f" ({h['from']} to {h['to']})" if h.get("from") else ""
    won = f"won {h['won_pct']:.0f}%" if h.get("won_pct") is not None else "win rate not on file"
    tot = f", total {h['total_r']:+.0f}R" if h.get("total_r") is not None else ""
    cst = (f" ({h['gross_r']:+.3f}R before costs, costs {h['cost_r']:.3f}R a trade)" if h.get("gross_r") is not None and h.get("cost_r") is not None
           else "")
    yrs = f"; positive in {h['positive_years']} years" if h.get("positive_years") else ""
    return f"{h['trades']:,} past trades{span}: {won}, {h['avg_r']:+.3f}R a trade after costs{cst}{tot}{yrs} ({h.get('sample', 'backtest')})."


# ---------------------------------------------------------------- engine
_CR: dict = {}


def _cfd_record() -> dict:
    """backtests/edge/cfd_record.json (quantscreen/edge/cfd_record.py): each engine setup's record on the CFD markets only."""
    if "d" not in _CR:
        f = ROOT / "backtests" / "edge" / "cfd_record.json"
        _CR["d"] = (json.loads(f.read_text()).get("setups") or {}) if f.exists() else {}
    return _CR["d"]

def _bars_list(df: pd.DataFrame, n: int = CHART_BARS) -> list:
    d = df.iloc[-n:]
    return [{"t": int(ts.timestamp()), "o": round(float(r.Open), 4), "h": round(float(r.High), 4), "l": round(float(r.Low), 4),
             "c": round(float(r.Close), 4), "v": float(r.Volume) if "Volume" in d and pd.notna(r.Volume) else 0.0} for ts, r in d.iterrows()]


def engine_setups(markets=ENGINE_MARKETS, log=print) -> list:
    from app.pack import jsonable
    from .engine.decision import decide, load_edge, load_params
    from .engine.snapshot import build_snapshot
    p, edge = load_params(), load_edge()
    out = []
    for m in markets:
        try:
            snap = build_snapshot(m, "trade")
            card = jsonable(decide(snap, p, edge, None))
        except Exception as e:  # one market failing must not stop the rest
            log(f"setuplist engine {m}: {type(e).__name__}: {str(e)[:80]}")
            continue
        b15 = snap["bars"].get("15m")
        chart = _bars_list(b15) if b15 is not None and len(b15) else []
        stale = (card.get("data") or {}).get("stale")
        plans = []
        if card.get("setup_id") and card.get("entry") and card.get("stop") and card.get("targets"):
            t = card["targets"]
            plans.append({"setup_id": card["setup_id"], "side": card.get("side"), "entry": card["entry"].get("price"),
                          "entry_type": card["entry"].get("type"), "valid_until": card["entry"].get("valid_until"),
                          "stop": card["stop"].get("price"), "t1": t[0]["price"], "t2": t[-1]["price"] if len(t) > 1 else None,
                          "r_t1": card.get("risk_reward_t1"), "r_t2": card.get("risk_reward"), "status": "now",
                          "action": card.get("action"), "edge": card.get("edge") or {}})
        for a in card.get("armed") or []:  # if/then plans: they trigger only if price does what they say
            try:
                e, st, t1 = float(a["entry"]), float(a["stop"]), float(a["target_1"])
            except (KeyError, TypeError, ValueError):
                continue
            risk = abs(e - st)
            cost = float(card.get("cost_points") or 0.0)
            ed = (edge.get("setups") or {}).get(a.get("setup_id")) or {}
            plans.append({"setup_id": a.get("setup_id"), "side": a.get("side"), "entry": e, "entry_type": a.get("entry_type") or "stop",
                          "valid_until": a.get("valid_until"), "stop": st, "t1": t1, "t2": None,
                          "r_t1": round((abs(t1 - e) - cost) / risk, 2) if risk else None, "r_t2": None, "status": "armed (if/then)",
                          "condition": a.get("if") or a.get("trigger") or a.get("why"),
                          "edge": {"backtest_trades": ed.get("oos_trades"), "win_rate": ed.get("oos_win_rate"), "avg_R": ed.get("oos_avg_r"),
                                   "ci_low": ed.get("oos_ci_low"), "ci_high": ed.get("oos_ci_high"), "from": ed.get("oos_from"), "to": ed.get("oos_to")}})
        for pl in plans:
            e = pl["edge"]
            pooled = {"trades": e.get("backtest_trades"), "won_pct": round(e["win_rate"] * 100, 1) if e.get("win_rate") is not None else None,
                      "avg_r": e.get("avg_R"), "ci95": [e.get("ci_low"), e.get("ci_high")] if e.get("ci_low") is not None else None,
                      "from": e.get("from"), "to": e.get("to"), "sample": "out-of-sample replay, all markets incl. single stocks (96% stocks)"}
            cr = _cfd_record().get(str(pl["setup_id"]))  # 1 Dec 2026: the CFD markets' own record (stocks' 0.27% spread left out)
            hist = ({**cr, "sample": "out-of-sample replay of the live engine on index / commodity / FX CFDs only"} if cr else pooled)
            from .engine.decision import edge_for
            ec = edge_for(str(pl["setup_id"]), edge, cfd=True)  # live forward cards on the CFD markets (edge/tracker.py)
            live_rec = {"trades": ec.get("live_trades"), "avg_r": ec.get("live_avg_R")} if ec.get("live_trades") else None
            name = str(pl["setup_id"]).replace("_", " ")
            out.append({"key": f"eng:{m}:{pl['setup_id']}:{pl['side']}:{pd.Timestamp.now(tz='America/New_York').date()}",
                        "source": "engine", "strategy": pl["setup_id"], "name": name[:1].upper() + name[1:], "market": m, "symbol": card.get("ticker"),
                        "side": (pl["side"] or "").upper(), "timeframe": "15m trigger (1h structure, daily bias)", "status": pl["status"],
                        "condition": pl.get("condition"), "order": f"{(pl['side'] or '').upper()} {pl['entry_type'] or ''} at {pl['entry']:,.2f}".strip(),
                        "entry": pl["entry"], "stop": pl["stop"], "t1": pl["t1"], "t2": pl["t2"], "r_t1": pl["r_t1"], "r_t2": pl["r_t2"],
                        "valid_until": pl.get("valid_until"), "engine_action": pl.get("action"), "history": hist, "history_all": pooled, "live": live_rec,
                        "stale": bool(stale), "chart": {"tf": "15m", "bars": chart}, "invalidation": card.get("invalidation") if pl["status"] == "now" else "the trigger never happens before it expires, or price reaches the stop",
                        "price": card.get("price"), "cost_r": card.get("cost_R") if pl["status"] == "now" else None})
    return out


# ---------------------------------------------------------------- live scanner (ICT and other day-trade rules)
_LEDGER: dict = {}


def _ledger() -> pd.DataFrame:
    if "df" not in _LEDGER:
        f = ROOT / "backtests" / "book" / "site_trades" / "ledger_markets.csv.gz"
        _LEDGER["df"] = pd.read_csv(f) if f.exists() else pd.DataFrame()
    return _LEDGER["df"]


def book_history(strategy: str, variant: str, symbol: str) -> tuple:
    """-> (this market's record, all markets' record) for one variant of a book strategy on the CFD proxies (whole history, in-sample)."""
    d = _ledger()
    if d.empty:
        return None, None
    g = d[(d["strategy"] == strategy) & (d["group"] == "cfd_proxies") & (d["variant"] == variant)]
    if g.empty:
        return None, None

    def rec(x, scope):
        n = int(x["trades"].sum())
        if not n:
            return None
        gross = round(float((x["gross_r"] * x["trades"]).sum() / n), 4)
        avg = round(float(x["total_r"].sum() / n), 4)
        return {"trades": n, "won_pct": round(float((x["won_pct"] * x["trades"]).sum() / n), 1), "avg_r": avg, "gross_r": gross,
                "cost_r": round(gross - avg, 4),
                "total_r": round(float(x["total_r"].sum()), 1), "from": str(x["first"].min())[:10], "to": str(x["last"].max())[:10],
                "sample": f"whole history, {scope}, in-sample"}
    one = g[g["symbol"] == symbol]
    return (rec(one, f"{symbol} only") if len(one) else None), rec(g, f"all {g['symbol'].nunique()} markets")


def _wf_record(strategy: str) -> dict | None:
    f = ROOT / "backtests" / "book" / "book.json"
    if not f.exists():
        return None
    for c in json.loads(f.read_text()).get("cells", []):
        if c.get("strategy") == strategy and c.get("group") == "cfd_proxies":
            r = c.get("record") or {}
            return {"trades": r.get("trades"), "won_pct": r.get("won_pct"), "avg_r": r.get("net_r"), "ci95": r.get("ci95"), "from": r.get("from"),
                    "to": r.get("to"), "sample": "out-of-sample walk-forward"} if r.get("trades") else None
    return None


INDEX_VIA = {"Germany 40": "^GDAXI", "UK 100": "^FTSE"}


def _index_levels(s: dict, index: str) -> dict | None:
    """The ETF's levels as index points, scaled by the live index / ETF ratio, only while the index is trading (its last bar under 40
    minutes old). Approximate: EWG / EWU are priced in dollars, so the currency moves them too."""
    try:
        import yfinance as yf
        g = yf.Ticker(index).history(period="1d", interval="5m")["Close"].dropna()
        if g.empty or (pd.Timestamp.now(tz="UTC") - g.index[-1].tz_convert("UTC")) > pd.Timedelta(minutes=40):
            return None
        r = float(g.iloc[-1]) / float(s.get("last_close") or s["entry"])
        return {k: round(s[k] * r, 1) for k in ("entry", "stop", "t1", "t2")}
    except Exception:
        return None


def live_setups(scan_out: dict | None = None, log=print) -> list:
    from .book import live_scan as L
    out = scan_out or L.scan(ttl=0)
    rows = []
    bars_cache: dict = {}
    for s in out.get("setups", []):
        if s["status"] not in ("waiting for the limit", "enter at market now", "filled · open"):
            continue  # expired, stopped or done: not a setup you can take now
        variant = "base" if s.get("bias_variant") or s.get("every_signal") else s["variant"]
        mine, pooled = book_history(s["strategy"], variant, s["market"])
        wf = _wf_record(s["strategy"]) if not (s.get("every_signal") or s.get("bias_variant")) else None
        hist = wf or pooled
        if s["strategy"] == "X1603":  # the user's sweep + FVG model: its out-of-sample record is the one look at 2024-2026 (failed)
            ly = ((s.get("record") or {}).get("locked_years")) or {}
            hist = {"trades": ly.get("trades"), "won_pct": ly.get("won_pct"), "avg_r": ly.get("net_r"), "ci95": ly.get("ci95"),
                    "from": ly.get("from"), "to": ly.get("to"),
                    "sample": "one look at 2024-2026, never used to build it (failed); development walk-forward 2018-2023 was +0.154R over 148"}
        if s["market"] not in bars_cache:
            try:
                bars_cache[s["market"]] = _bars_list(L.bars(s["market"]))
            except Exception:
                bars_cache[s["market"]] = []
        c = s.get("cfd_levels") or {}
        if not c and s["market"] in INDEX_VIA:  # 1 Dec 2026: EWG / EWU setups had no index level (a stale-price estimate was wrong)
            c = _index_levels(s, INDEX_VIA[s["market"]]) or {}
        risk = abs(s["entry"] - s["stop"])
        cost_r = None
        try:  # the trade is the CFD: its spread as a share of price, applied to the ETF's levels
            from .data.costs import load_costs, round_trip
            key = s["cfd"] if (c and s["cfd"].upper() in load_costs()) else s["market"]
            px = c["entry"] if key == s["cfd"] else s["entry"]
            cost_r = round(round_trip(key, px) / px * s["entry"] / risk, 3) if risk else None
        except Exception:
            pass
        label = s["variant"] if not s.get("bias_variant") else "every signal, daily and hourly bias agreeing"
        rows.append({"key": "live:" + s["key"], "source": "live scanner", "strategy": s["strategy"], "name": f"{s['name']} ({label})",
                     "market": s["cfd"], "symbol": s["market"], "side": s["side"], "timeframe": f"15m, same day (flat by {close_time_uk()} UK)",
                     "status": s["status"], "order": s.get("order"), "how": s.get("how"), "entry": s["entry"], "stop": s["stop"],
                     "t1": s["t1"], "t2": s.get("t2"), "r_t1": round(abs(s["t1"] - s["entry"]) / risk - (cost_r or 0), 2) if risk else None,
                     "r_t2": (round(2 - cost_r, 2) if cost_r is not None else 2.0) if s.get("t2") is not None else None, "cfd_levels": c or None, "valid_until": s.get("valid_until"),
                     "history": hist, "history_market": mine, "history_all": pooled, "with_bias": s.get("with_bias"),
                     "bias_text": s.get("bias_text"), "chart": {"tf": "15m", "bars": bars_cache[s["market"]]},
                     "invalidation": "no fill before it expires, or the stop", "price": s.get("last_close"), "cost_r": cost_r})
    return rows


# ---------------------------------------------------------------- the user's own pattern (X1501)
RETEST_MARKETS = ("QQQ", "SPY", "GLD", "USO", "DIA", "IWM", "SLV")


def retest_setups(bars_cache: dict | None = None, log=print) -> list:
    """X1501, the user's key-level break and retest (quantscreen/bt/retest.py, strategy search round 15), on the ETF proxies' completed
    15m bars: a signal on the last one or two closed bars today. Shown with its tested record (development 2016-2023, every signal),
    which is negative after costs and about break-even before them; never e-mailed unless that changes (alert() needs rank 0-1)."""
    from .book import live_scan as L
    from .bt.retest import orders
    cfg = json.loads((ROOT / "setups" / "intraday" / "user_level_retest_15m.json").read_text())
    f = ROOT / "backtests" / "book" / "x1501_record.json"
    rec = json.loads(f.read_text()) if f.exists() else {}
    now = pd.Timestamp.now(tz="UTC")
    today = now.tz_convert("America/New_York").date()
    out = []
    for sym in RETEST_MARKETS:
        try:
            df = L.bars(sym)
        except Exception as e:
            log(f"retest {sym}: {type(e).__name__}")
            continue
        if len(df) < 60:
            continue
        for od in orders(df, cfg):
            i = od["i"]
            if df.index[i].tz_convert("America/New_York").date() != today or i < len(df) - 2:
                continue
            sgn, a = od["side"], od["atr"]
            entry = float(df["Close"].iloc[-1])
            stop = min(od["stop"], entry - 0.25 * a) if sgn > 0 else max(od["stop"], entry + 0.25 * a)
            risk = abs(entry - stop)
            if not risk:
                continue
            t1, t2 = entry + sgn * risk, entry + 2 * sgn * risk
            r = L._ratio(sym, entry)
            c = {k: round(v * r, 2) for k, v in (("entry", entry), ("stop", stop), ("t1", t1), ("t2", t2))} if r else None
            cost_r = None
            try:
                from .data.costs import round_trip
                cost_r = round(round_trip(sym, entry) / risk, 3)
            except Exception:
                pass
            h = {**((rec.get("by_market") or {}).get(sym) or {}), "sample": f"development 2016-2023 on {sym}, every signal, in-sample"}
            side = "LONG" if sgn > 0 else "SHORT"
            out.append({"key": f"x1501:{sym}:{df.index[i].isoformat()}:{sgn}", "source": "your pattern", "strategy": "X1501",
                        "name": f"Your key-level break and retest ({'prior-day' if od.get('level') == 'pdh' else 'first 30 minutes'} level)",
                        "market": L.MARKETS[sym][0], "symbol": sym, "side": side, "timeframe": f"15m, same day (flat by {close_time_uk()} UK)",
                        "status": "enter at market now" if i == len(df) - 1 else "signalled one bar ago",
                        "order": f"{side} at market, about {entry:.2f} ({sym})", "entry": round(entry, 4), "stop": round(stop, 4),
                        "t1": round(t1, 4), "t2": round(t2, 4), "r_t1": round(1 - cost_r, 2) if cost_r is not None else 1.0,
                        "r_t2": round(2 - cost_r, 2) if cost_r is not None else 2.0, "cfd_levels": c,
                        "how": ("The level broke on a 15m close, price came back to it and closed back on the break side (the retest held). "
                                "Enter at the next bar's open; stop beyond the retest bar; half at 1R, the rest at 2R; flat by the close."),
                        "history": h, "history_all": rec.get("all"), "invalidation": "a 15m close back through the level, or the stop",
                        "chart": {"tf": "15m", "bars": _bars_list(df)}, "price": entry, "cost_r": cost_r})
    return out


# ---------------------------------------------------------------- research daily triggers
def _daily_plan(s: dict, market: str) -> dict | None:
    """The daily strategies' triggers as Trading 212 steps (index CFD levels from the ETF ratio / the cash index; approximate)."""
    cfg = json.loads(PLAN_FILE.read_text()) if PLAN_FILE.exists() else {"risk_eur": 50.0}
    stop_pts = s.get("stop_cfd_points")
    per = _eur_per("USD") if market in ("US100", "US500", "US30", "US2000") else _eur_per("EUR") if market in ("DE40", "EU50") else \
        _eur_per("GBP") if market == "UK100" else None
    units = round(cfg["risk_eur"] / (stop_pts * per), 3) if stop_pts and per else None
    size = (f"Size: {units} units = about EUR {cfg['risk_eur']:.0f} lost at the stop ({stop_pts:,.1f} points away)." if units else
            "Size: choose units so the stop distance costs an amount you accept.")
    if s["id"] == "E20":
        return {"type": "Market", "side": "BUY", "where": f"the {market} index level (approx.; check your live price)", "units": units,
                "steps": [f"Only if {market} CLOSES today below about {s.get('fires_below_cfd'):,} and above its 200-day line (about "
                          f"{s.get('above_cfd'):,}): RSI(2) under 10 in an uptrend.",
                          "Then BUY at the next session's open (a market order just after the open).",
                          f"Stop loss: about {stop_pts:,.1f} points below your fill (2.5 x the daily ATR)." if stop_pts else "Stop: 2.5 daily ATR below the fill.",
                          "Exit: sell at the next open after a daily close above the previous day's high; at most 5 days.", size,
                          "Held overnight: Trading 212's overnight fee applies (small next to a 1-5 day hold).",
                          "No close below the trigger, no trade."]}
    if s["id"] == "N3":
        return {"type": "Market", "side": "BUY", "where": f"the {market} index level (approx.; check your live price)", "units": units,
                "steps": [f"Only if {market} is still 1%+ down near Monday's close (at or below about {s.get('trigger_cfd'):,}).",
                          "Then BUY in the last minutes before the close (a market order).",
                          f"Stop loss: about {stop_pts:,.1f} points below your fill (3 x the daily ATR: a disaster stop)." if stop_pts else "Stop: 3 daily ATR below.",
                          "Exit: sell at Tuesday's close.", size, "One night held: the overnight fee applies.",
                          "If it isn't 1% down at the close, no trade."]}
    return None


def session_over(day: str | None, now: pd.Timestamp | None = None) -> bool:
    """Has this session's New York close passed? Its 'at the next close' triggers are then history, not setups."""
    if not day:
        return False
    now = now or pd.Timestamp.now(tz="UTC")
    from .data.sessions import ny_close
    return now >= ny_close(day)


def research_setups(now: pd.Timestamp | None = None) -> list:
    f = ROOT / "backtests" / "research" / "premarket.json"
    if not f.exists():
        return []
    d = json.loads(f.read_text())
    if session_over(d.get("for_session"), now):  # the nightly rebuild is late or failed: yesterday's triggers are not today's setups
        return []
    fwd = ROOT / "backtests" / "research" / "forward.json"
    bt = {c["id"]: c.get("backtest") or {} for c in (json.loads(fwd.read_text()).get("cells") or [])} if fwd.exists() else {}
    rep = ROOT / "backtests" / "research" / "replication_new.json"
    n3 = ((json.loads(rep.read_text()).get("results") or {}).get("N3") or {}).get("international") if rep.exists() else None
    out = []
    for m in d.get("markets", []):
        for s in m.get("setups", []):
            if s["id"] == "E20":
                b = bt.get("E20") or {}
                hist = {"trades": b.get("trades"), "won_pct": b.get("win_pct"), "avg_r": b.get("avg_r"), "sample": "walk-forward, US index ETFs"}
            elif s["id"] == "N3" and n3:
                hist = {"trades": n3["trades"], "won_pct": n3["win_pct"], "avg_r": n3["avg_r"], "ci95": n3.get("ci95"), "from": n3.get("from"),
                        "to": n3.get("to"), "sample": "unseen data, 15 international indices"}
            else:
                hist = None
            plan = _daily_plan(s, m["market"])
            out.append({"plan": plan, "rule_exit": True,
                        "key": f"res:{s['id']}:{m['market']}:{d.get('for_session')}", "source": "research (daily)", "strategy": s["id"],
                        "name": s["name"], "market": m["market"], "side": "LONG", "timeframe": s["timeframe"], "status": "trigger for the next close",
                        "order": s["trigger"], "how": f"{s['entry']}. Stop {s['stop']}. {s['targets']}.", "entry": None, "stop": None, "t1": None,
                        "t2": None, "r_t1": None, "r_t2": None, "history": hist, "invalidation": s.get("invalidation"),
                        "potential": "no fixed target: the average result per trade is the measure", "chart": None})
    return out




# ---------------------------------------------------------------- strategy library (user's call, 7 Dec 2026: "keep all the strategies in
# the playbook and if it's promising just deliver it in the notifications or the scan"). The Mac's 15-minute job (research/library/
# forward.py --live) commits backtests/research/library_live.json: setups on the last completed bar of the tests that qualify (backtest
# PROMISING / MEETS THE CRITERIA, or a live virtual record of 30+ trades with its 95% range above 0). Not proven, paper only.
def library_setups(now: pd.Timestamp | None = None) -> list:
    f = ROOT / "backtests" / "research" / "library_live.json"
    if not f.exists():
        return []
    d = json.loads(f.read_text())
    now = now or pd.Timestamp.now(tz="UTC")
    out = []
    for x in d.get("setups", []):
        tf = x.get("timeframe") or "5m"
        width = 1440 if tf == "1d" else int(str(tf).rstrip("m") or 5)
        t = pd.Timestamp(x["signal_bar_utc"])
        t = t.tz_localize("UTC") if t.tzinfo is None else t
        # intraday: the entry is the next bar's open, so the setup is fresh for 2 bars after the signal bar closes (+20 min feed delay);
        # daily: until the next session's close
        if now - (t + pd.Timedelta(minutes=width)) > (pd.Timedelta(hours=30) if width >= 1440 else pd.Timedelta(minutes=2 * width + 20)):
            continue
        risk = abs(x["entry"] - x["stop"])
        cost_r = None
        try:
            from .data.costs import round_trip
            cost_r = round(round_trip(x["market"], x["entry"]) / risk, 3) if risk else None
        except Exception:
            pass
        rec = x.get("record") or {}
        hist = {"trades": rec.get("trades"), "won_pct": rec.get("win_pct", rec.get("won_pct")), "avg_r": rec.get("avg_r"),
                "gross_r": rec.get("avg_r_gross"), "ci95": rec.get("ci95"), "from": rec.get("from"), "to": rec.get("to"),
                "sample": x.get("record_kind")}
        if hist["gross_r"] is not None and hist["avg_r"] is not None:
            hist["cost_r"] = round(hist["gross_r"] - hist["avg_r"], 3)
        out.append({"key": f"lib:{x['test']}:{x['group']}:{x['market']}:{x['signal_bar_utc']}", "source": "strategy library",
                    "strategy": x["test"], "name": f"{x['name']} ({x['variant']})", "market": x["market"], "symbol": x["market"],
                    "side": x["side"], "timeframe": tf, "status": "enter at market now" if "market" in x.get("order", "") else "waiting for the limit",
                    "order": x.get("order"), "how": f"Strategy library {x['test']} on {x['group']}: qualifies because its {x['why']}.",
                    "entry": x["entry"], "stop": x["stop"], "t1": x.get("t1"), "t2": x.get("t2"),
                    "r_t1": None if x.get("r_t1") is None else round(x["r_t1"] - (cost_r or 0), 2),
                    "r_t2": None if x.get("r_t2") is None else round(x["r_t2"] - (cost_r or 0), 2), "history": hist,
                    "chart": {"tf": tf, "bars": x.get("bars") or []}, "invalidation": "the stop, or no fill on the next bar",
                    "price": x["entry"], "cost_r": cost_r, "library_why": x.get("why")})
    return out

# ---------------------------------------------------------------- context: events, news, filings, backdrop (user's request, 1 Dec 2026)
INDEX_MEMBERS = {"US100": "nasdaq100", "US500": "large", "US30": "large", "US2000": None}
_ALT: dict = {}


def _alt() -> dict:
    if "d" not in _ALT:
        try:
            from .altdata.snapshot import load_for_site
            _ALT["d"] = load_for_site() or {}
        except Exception:
            _ALT["d"] = {}
    return _ALT["d"]


def _money(x) -> str:
    x = float(x or 0)
    return f"${x / 1e9:.1f}bn" if x >= 1e9 else f"${x / 1e6:.1f}m" if x >= 1e6 else f"${x / 1e3:.0f}k"


def filings_for(symbol: str | None, market: str, today: pd.Timestamp) -> list:
    """Insider (Form 4), Congress and government-contract items by the date each became PUBLIC (never the trade date), from the
    alt-data snapshot. A stock: its own items. An index: its member companies' notable items (context only: untested for index moves)."""
    d = _alt()
    out = []
    since30, since45 = str((today - pd.Timedelta(days=30)).date()), str((today - pd.Timedelta(days=45)).date())
    td = str(today.date())
    idx = INDEX_MEMBERS.get(market, "x")
    if idx is None:
        return ["Insider / Congress / contracts: not tracked for small-cap index members."]
    if idx == "x" and not (symbol and symbol.isalpha() and len(symbol) <= 5 and market not in ("GOLD", "OIL", "SILVER") and not market.endswith("USD")
                           and market not in ("EURUSD", "GBPUSD", "USDJPY", "DE40", "UK100")):
        return []  # gold, oil, FX, European indices: no company filings apply
    if idx == "nasdaq100":
        from .data.universe import NASDAQ100_LIQUID
        members = set(NASDAQ100_LIQUID)
    elif idx == "large":
        members = None  # every stored filing is from the large-US list (us_large_frozen + Nasdaq-100)
    else:
        members = {symbol}
    def mine(sym):
        return members is None or sym in members
    ins = [r for r in d.get("insider", []) if since30 <= str(r.get("filing_date", "")) <= td and mine(r.get("symbol")) and r.get("code") in ("P", "S")]
    buys = [r for r in ins if r["code"] == "P"]
    sells = [r for r in ins if r["code"] == "S"]
    val = lambda r: float(r.get("shares") or 0) * float(r.get("price") or 0)  # noqa: E731
    if ins:
        top = sorted(buys, key=val, reverse=True)[:3]
        out.append(f"Insider Form 4s filed in the last 30 days{' (members)' if members != {symbol} else ''}: {len(buys)} open-market buys "
                   f"({_money(sum(map(val, buys)))}), {len(sells)} sales ({_money(sum(map(val, sells)))})"
                   + (". Largest buys: " + "; ".join(f"{r['symbol']} {r.get('title') or r.get('relationship') or ''} {_money(val(r))} "
                                                       f"(filed {r['filing_date']})" for r in top) if top else ""))
    elif members == {symbol}:
        out.append("Insider Form 4s: no open-market buys or sales filed in the last 30 days.")
    cg = [r for r in d.get("congress", []) if since45 <= str(r.get("filing_date", "")) <= td and mine(r.get("ticker"))]
    if cg:
        b = [r for r in cg if "purchase" in str(r.get("type", "")).lower()]
        sl = [r for r in cg if "sale" in str(r.get("type", "")).lower()]
        ex = "; ".join(f"{r['member']} {r['type']} {r['ticker']} {_money(r.get('amount_low'))}-{_money(r.get('amount_high'))} (filed {r['filing_date']})"
                       for r in cg[:3])
        out.append(f"Congress trades filed in the last 45 days: {len(b)} purchases, {len(sl)} sales. {ex}")
    ct = [r for r in d.get("contracts", []) if since30 <= str(r.get("public_date", "")) <= td and mine(r.get("symbol"))]
    if ct:
        top = sorted(ct, key=lambda r: float(r.get("amount") or 0), reverse=True)[:3]
        out.append(f"Government contracts public in the last 30 days: {len(ct)} ({_money(sum(float(r.get('amount') or 0) for r in ct))}). Largest: "
                   + "; ".join(f"{r['symbol']} {_money(r.get('amount'))} from {r.get('agency')}" for r in top))
    if out:
        out.append("Filings are dated by when they became public. Measured: insider and congress follows were tested on single stocks "
                   "(EVENTS.md, in-sample), not on indices; for an index this is context only.")
    return out


def news_for(market: str, symbol: str | None, hours: int = 24) -> list:
    """High- and medium-impact items from the early-news feed (SEC, Fed, BLS, EIA, PR Newswire) that name this market or stock."""
    try:
        from .news.pipeline import _db, _rows
        db = _db()
        since = int(time.time()) - hours * 3600
        with db:
            rows = _rows(db.execute("SELECT first_seen_utc, source, title, impact, markets, tickers FROM news_items WHERE first_seen_utc >= ? "
                                    "AND impact IN ('high', 'medium') ORDER BY first_seen_utc DESC", (since,)),
                         ("first_seen_utc", "source", "title", "impact", "markets", "tickers"))
    except Exception:
        return []
    out = []
    for t, src, title, imp, mk, tk in rows:
        mks, tks = str(mk or "").split(","), str(tk or "").split(",")
        if market in mks or (symbol and symbol in tks) or (imp == "high" and src in ("Federal Reserve", "BLS") and market in ("US100", "US500", "US30", "US2000", "GOLD", "EURUSD", "GBPUSD", "USDJPY")):
            out.append(f"{pd.Timestamp(int(t), unit='s', tz='UTC').tz_convert('Europe/London'):%a %H:%M} UK · {src} · {imp}: {str(title)[:140]}")
    return out[:4]


def events_for(market: str, now: pd.Timestamp) -> list:
    """Scheduled events inside the trade's window (now until 21:00 UK), incl. Forex Factory high-impact ones."""
    try:
        from .altdata.calendar import event_window
        end = now.tz_convert("Europe/London").normalize() + pd.Timedelta(hours=21)
        end = end.tz_convert("UTC") if end > now else now + pd.Timedelta(hours=8)
        w = event_window(market, now, end, now=now)
    except Exception:
        return []
    out = []
    for e in (w.get("events") or [])[:5]:
        name = e.get("event") or e.get("name") or e.get("title") or e.get("kind")
        when = e.get("when_et") or e.get("when") or e.get("when_utc")
        out.append(f"{name} ({when}){' · SOON' if e in (w.get('soon') or []) else ''}")
    return out


_BACK: dict = {}


def backdrop_line() -> str:
    if "s" not in _BACK:
        try:
            from .context import market_context
            _BACK["s"] = " · ".join(str(x) for x in (market_context(None).get("summary") or [])[:5])
        except Exception:
            _BACK["s"] = ""
    return _BACK["s"]


def context_for(s: dict, now: pd.Timestamp) -> dict:
    sym = s.get("symbol") if s.get("source") != "live scanner" else None
    return {"events": events_for(s["market"], now), "news": news_for(s["market"], sym),
            "filings": filings_for(sym or s.get("symbol"), s["market"], now.tz_convert("America/New_York").normalize().tz_localize(None)),
            "backdrop": backdrop_line()}

# ---------------------------------------------------------------- Trading 212 prices (user's report, 1 Dec 2026: an e-mailed gold setup
# was about 26 points above the platform's gold: the setups run on futures, Trading 212's gold and silver are spot)
OFFSET_FILE = ROOT / "config" / "t212_offsets.json"
PLATFORM_KEY = {"GOLD": "GOLD", "Gold": "GOLD", "SILVER": "SILVER", "Silver": "SILVER", "OIL": "OIL", "Oil (WTI)": "OIL"}


def offsets() -> dict:
    try:
        return {k: v for k, v in json.loads(OFFSET_FILE.read_text()).items() if isinstance(v, dict)}
    except Exception:
        return {}


def add_platform(s: dict, off: dict) -> None:
    """Levels on the user's Trading 212 CFD: the futures-level price (engine setups, or the ETF's level scaled by the futures ratio) plus
    the measured offset. Only for markets with a measured offset."""
    k = PLATFORM_KEY.get(s.get("market"))
    o = off.get(k) if k else None
    if not o or s.get("entry") is None:
        return
    base = s.get("cfd_levels") or ({"entry": s["entry"], "stop": s["stop"], "t1": s["t1"], "t2": s.get("t2")} if s.get("source") == "engine" else None)
    if not base:
        return
    s["platform"] = {kk: (round(v + o["offset"], 2) if v is not None else None) for kk, v in base.items()}
    s["platform_note"] = f"Trading 212 {k.lower()} is about {o['offset']:+g} from the futures (measured from your fills, {o['measured']}); approximate"


def calibrate(log=print) -> dict:
    """Re-measure the offsets from the user's journal fills (1-minute futures bars, last 7 days); keeps older values when there are no fills."""
    import statistics
    import yfinance as yf
    from .journal import Journal
    from .journal.explain import is_mine
    cur = offsets()
    out = dict(cur)
    rows = [p for p in Journal().plans(limit=100000, light=True) if is_mine(p) and p.get("status") == "settled"]
    for k, o in cur.items():
        h = yf.Ticker(o["vs"]).history(period="7d", interval="1m", prepost=True)
        if h.empty:
            continue
        h.index = h.index.tz_convert("UTC")
        diffs, days = [], set()
        for p in rows:
            if p.get("market") != k:
                continue
            for t, px in ((p.get("trigger_utc"), p.get("fill_price")), (p.get("exit_utc"), p.get("exit_price"))):
                if not t or px is None:
                    continue
                ts = pd.Timestamp(int(t), unit="s", tz="UTC").floor("1min")
                if ts in h.index and (h.loc[ts, "High"] - h.loc[ts, "Low"]) <= 0.002 * h.loc[ts, "Close"]:  # quiet bars only
                    diffs.append(float(px) - float((h.loc[ts, "High"] + h.loc[ts, "Low"]) / 2))
                    days.add(str(ts.date()))
        if diffs:
            out[k] = {**o, "offset": round(statistics.median(diffs), 2), "fills": len(diffs), "measured": " / ".join(sorted(days))}
    payload = {"note": json.loads(OFFSET_FILE.read_text()).get("note", "")} if OFFSET_FILE.exists() else {}
    OFFSET_FILE.write_text(json.dumps({**payload, **out}, indent=1))
    log(f"t212 offsets: {({k: v['offset'] for k, v in out.items()})}")
    return out


# ---------------------------------------------------------------- order plans (user's request, 1 Dec 2026: "give me solid plans")
PLAN_FILE = ROOT / "config" / "user_plan.json"
_FX: dict = {}


def _eur_per(ccy: str) -> float | None:
    """EUR value of one unit of the quote currency (Yahoo, cached for the build)."""
    if ccy == "EUR":
        return 1.0
    if ccy not in _FX:
        try:
            import yfinance as yf
            pair = {"USD": "EURUSD=X", "GBP": "EURGBP=X", "JPY": "EURJPY=X"}[ccy]
            _FX[ccy] = 1.0 / float(yf.Ticker(pair).history(period="5d", interval="1d")["Close"].dropna().iloc[-1])
        except Exception:
            _FX[ccy] = None
    return _FX[ccy]


def order_plan(s: dict) -> dict | None:
    """The trade as Trading 212 steps: order type, price on the platform (else the index / futures level, labelled), stop, two take-profits
    (half each), size for the set euro risk, when to place it, when to cancel, when to skip. Never an order by itself: the user places it."""
    if s.get("entry") is None or s.get("stop") is None:
        return None
    cfg = json.loads(PLAN_FILE.read_text()) if PLAN_FILE.exists() else {"risk_eur": 50.0, "currency": {}}
    lv = s.get("platform") or s.get("cfd_levels")
    where = "your Trading 212 platform (approx.)" if s.get("platform") else "the index / futures level (approx.; check your live price)" if lv else \
        f"{s.get('symbol')} (the market the rule runs on; no CFD conversion)"
    lv = lv or {"entry": s["entry"], "stop": s["stop"], "t1": s.get("t1"), "t2": s.get("t2")}
    side = s.get("side")
    buy = side == "LONG"
    status = str(s.get("status") or "")
    et = str(s.get("order") or "").lower()
    if "limit" in et:
        typ = "Limit"
    elif status.startswith("armed") or ("stop" in et and "market" not in et):
        typ = "Stop"
    else:
        typ = "Market"
    risk_pts = abs(lv["entry"] - lv["stop"])
    ccy = (cfg.get("currency") or {}).get(s.get("market"), "USD")
    per = _eur_per(ccy)
    converted = bool(s.get("platform") or s.get("cfd_levels")) or s.get("symbol") in (None, s.get("market")) or s.get("source") == "engine"
    units = round(cfg["risk_eur"] / (risk_pts * per), 4) if per and risk_pts and converted else None
    if not converted and s.get("price"):  # an ETF level with no CFD conversion: distances as % of price, never ETF units as CFD units
        px = float(s["price"])
        pct = lambda v: f"{(v / px - 1) * 100:+.2f}% from the current price"  # noqa: E731
        return {"type": "Limit" if "limit" in str(s.get("order") or "").lower() else "Market", "side": "BUY" if s.get("side") == "LONG" else "SELL",
                "where": f"{s.get('symbol')} only (no {s.get('market')} conversion right now): apply the % moves to your live {s.get('market')} price",
                "entry": lv["entry"], "stop": lv["stop"], "t1": lv.get("t1"), "t2": lv.get("t2"), "units": None, "risk_eur": cfg["risk_eur"],
                "risk_points": round(risk_pts, 4),
                "steps": [f"Entry: {pct(lv['entry'])} (on {s.get('symbol')}: {lv['entry']:,.2f}).", f"Stop: {pct(lv['stop'])}.",
                          f"T1: {pct(lv['t1'])}" + (f", T2: {pct(lv['t2'])}." if lv.get("t2") is not None else "."),
                          f"Size: risk is {abs(lv['entry'] - lv['stop']) / lv['entry'] * 100:.2f}% of the price; units = EUR {cfg['risk_eur']:.0f} / "
                          f"(that % x your {s.get('market')} price x EUR per {ccy}).",
                          f"Cancel it if it hasn't filled by {s['valid_until']}." if s.get("valid_until") else "",
                          "No trade if the price never comes: don't enter early or chase."]}
    act = "BUY" if buy else "SELL"
    return _ticket(s, lv, act, typ, units, cfg["risk_eur"], risk_pts, where, status)


def track_code(s: dict) -> str:
    """A short tracking code for a card (user's request, 3 Dec 2026: 'a tracking code for all the trades you send me so I can just give
    you the code'): market + 4 characters from the card's key, e.g. US500-K7QM. The same card always gets the same code."""
    import hashlib
    alphabet = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # no 0/O, 1/I/L
    h = int(hashlib.sha1(str(s.get("key") or "").encode()).hexdigest(), 16)
    tail = "".join(alphabet[(h >> (5 * i)) % len(alphabet)] for i in range(4))
    m = "".join(ch for ch in str(s.get("market") or "").split("(")[0].upper() if ch.isalnum()) or "X"
    return f"{m}-{tail}"


def close_time_uk(now: pd.Timestamp | None = None) -> str:
    """The same-day close-out (New York's close) in UK time, e.g. '21:00' ('18:00' on a US half day)."""
    from .data.sessions import ny_close
    now = now or pd.Timestamp.now(tz="UTC")
    ny = ny_close(now.tz_convert("America/New_York").date())
    return ny.tz_convert("Europe/London").strftime("%H:%M")


def _ticket(s: dict, lv: dict, act: str, typ: str, units, risk_eur: float, risk_pts: float, where: str, status: str) -> dict:
    """The order ticket (user's request, 3 Dec 2026: 'make the instructions for the trade plan more clear'): numbered steps in the order
    they're done on Trading 212. Two positions of half the size each (one take-profit per position on the platform), the same stop on both,
    distances in points so a different fill keeps the plan, the close-out time in UK time, and what not to do."""
    buy = act == "BUY"
    sd = "below" if buy else "above"
    td = "above" if buy else "below"
    e, st, t1, t2 = lv["entry"], lv["stop"], lv.get("t1"), lv.get("t2")
    f = lambda v: f"{v:,.2f}"  # noqa: E731
    skip = round(0.25 * risk_pts, 2)
    same_day = "same day" in str(s.get("timeframe") or "") or s.get("source") in ("engine", "live scanner", "your pattern")
    close_uk = close_time_uk()
    two = t2 is not None and t1 is not None
    half = round(units / 2, 4) if units else None
    steps = []
    if status.startswith("armed"):
        steps.append(f"WAIT. Do nothing until {s.get('condition')}. Then place a {act} STOP order at {f(e)}. If that never happens, there's no trade.")
    elif typ == "Limit":
        steps.append(f"Place a {act} LIMIT order at {f(e)}. You're in only if price comes to it.")
    else:
        lim = e + skip if buy else e - skip
        steps.append(f"CHECK the price first (entry about {f(e)}): {act} only if {s.get('market')} is at or {'below' if buy else 'above'} {f(lim)}. "
                     f"Past {f(lim)} it's too late: skip it, don't chase.")
    if two:
        steps.append(f"OPEN 2 positions, {act}, {half} units each ({units} units in total)." if half else
                     f"OPEN 2 positions, {act}, half your size each.")
        steps.append(f"STOP LOSS on BOTH positions: {f(st)} ({risk_pts:,.2f} points {sd} the entry).")
        steps.append(f"TAKE PROFIT: position 1 at T1 {f(t1)} ({abs(t1 - e):,.2f} points {td}), position 2 at T2 {f(t2)} "
                     f"({abs(t2 - e):,.2f} points {td}). Set both on the order screen before you confirm.")
    else:
        steps.append(f"OPEN 1 position, {act}, {units} units." if units else f"OPEN 1 position, {act}.")
        steps.append(f"STOP LOSS: {f(st)} ({risk_pts:,.2f} points {sd} the entry).")
        steps.append(f"TAKE PROFIT: T1 {f(t1)} ({abs(t1 - e):,.2f} points {td})." if t1 is not None else "TAKE PROFIT: none fixed; exit by the rule.")
    steps.append(f"If your fill is not {f(e)}, keep the same DISTANCES from your fill: stop {risk_pts:,.2f} points {sd}"
                 + (f", T1 {abs(t1 - e):,.2f} {td}" if t1 is not None else "") + (f", T2 {abs(t2 - e):,.2f} {td}" if two else "") + ".")
    steps.append(f"MAX LOSS: about EUR {risk_eur:.0f} if the stop is hit" + (" (both positions together)." if two else ".")
                 + " Don't size up." if units else "Choose units so a stop-out is an amount you accept; don't size up.")
    steps.append("Then LEAVE IT: don't move the stop further away, don't add, don't close early because it's red.")
    if same_day:
        steps.append(f"CLOSE anything still open by {close_uk} UK today (it's a same-day trade: no overnight holds).")
    if s.get("valid_until") and typ != "Market":
        steps.append(f"Not filled by {s['valid_until']}: CANCEL the order.")
    head = (f"{act} {s.get('market')}" + (f" · 2 x {half} units" if two and half else f" · {units} units" if units else "")
            + f" · stop {f(st)}" + (f" · TP {f(t1)}" if t1 is not None else "") + (f" / {f(t2)}" if two else "")
            + (f" · close by {close_uk} UK" if same_day else ""))
    return {"type": typ, "side": act, "where": where, "entry": e, "stop": st, "t1": t1, "t2": t2, "units": units, "half_units": half,
            "risk_eur": risk_eur, "risk_points": round(risk_pts, 4), "close_uk": close_uk if same_day else None, "headline": head,
            "steps": steps}


# ---------------------------------------------------------------- the user's own record (user's request, 1 Dec 2026)
# "use the setups I send you of winning trades to find good future setups with the same strategy": every trade the user logs from a
# screenshot carries the setup it matched; a setup found again is compared with the user's own results on it.
SAME_AS = {"X1501": "level_break_retest_reentry"}  # the user's break-and-retest rule = buying the held retest
OFF_PLAN = ("entered before the retest", "late entry (chased)", "entered before the limit filled")  # journal tags for entries away from the setup's level
LATE_R = 0.25  # a setup whose price is already this many R past its entry, toward the target, is LATE (user's lesson, 1 Dec 2026)


def lessons(yours: dict) -> list:
    """The user's lessons, recomputed from the journal every run: each mistake tag with 3+ trades and a losing average, plus the on-plan
    record. Working rules from few trades, not proven; they only label and filter alerts, never the strategies' own trades."""
    out = []
    on = yours.get("_on_plan")
    for k, d in sorted(yours.items()):
        if not k.startswith("_tag:") or d["trades"] < 3 or d["avg_r"] >= 0:
            continue
        out.append(f"'{k[5:]}': {d['trades']} trades, won {d['won']}, {d['total_r']:+.2f}R in total")
    if on and out:
        out.append(f"on plan (at the setup's level): {on['trades']} trades, won {on['won']}, {on['total_r']:+.2f}R")
    return out


def mark_late(s: dict, yours: dict) -> None:
    """A setup is LATE when price has already gone more than LATE_R of its risk past the entry toward the target, or a live-scanner
    setup is already filled: the user's late / early entries have all lost so far. Late setups are labelled and never alerted."""
    px, e, st = s.get("price"), s.get("entry"), s.get("stop")
    status = str(s.get("status") or "")
    t1 = s.get("t1")
    if status.startswith("waiting") and px is not None and t1 is not None:  # a limit still waiting while price already reached T1: missed
        sgn = 1 if s.get("side") == "LONG" else -1
        if sgn * (float(px) - float(t1)) >= 0:
            s["late"] = True
            s["late_text"] = ("MISSED: price already reached target 1 without filling the limit, so the move happened without this trade. "
                              "It only fills on a sharp reversal: skip it.")
            return
    if status.startswith("armed") or status.startswith("waiting") or px is None or e is None or st is None or not abs(e - st):
        late = status.startswith("filled")
        dist = None
    else:
        sgn = 1 if s.get("side") == "LONG" else -1
        dist = sgn * (float(px) - float(e)) / abs(float(e) - float(st))
        late = dist > LATE_R or status.startswith("filled")
    if late:
        s["late"] = True
        d = yours.get("_tag:late entry (chased)") or {}
        rec = f" Your late entries: {d['trades']} trades, won {d['won']}, {d['total_r']:+.2f}R." if d.get("trades") else ""
        s["late_text"] = ((f"LATE: price is already {dist:.2f}R past the entry toward the target. Skip it, or wait for a fresh setup."
                           if dist is not None else "LATE: this setup has already filled. Skip it, or wait for a fresh setup.") + rec)
EARLY_TAG = "entered before the retest"
_YOURS: dict = {}


NOT_MISTAKES = ("closed on invalidation", "practice account")  # tags that describe the trade, not a break from the plan


def on_plan(p: dict) -> bool:
    """Taken as the card planned: no mistake tag (late / early entry, oversized, no stop, held overnight, past the skip limit...) and
    the entry not already past Target 1 (4 Dec 2026 audit: two 'winning' oil longs were entered above their own T1)."""
    tags = [x.strip() for x in str(p.get("mistakes") or "").split(",") if x.strip()]
    if any(t not in NOT_MISTAKES for t in tags):
        return False
    try:
        e, t1 = float(p["entry"]), float(p["tp1"])
        if (p.get("direction") == "long" and e >= t1) or (p.get("direction") == "short" and e <= t1):
            return False
    except (KeyError, TypeError, ValueError):
        pass
    return True


def your_record() -> dict:
    """{setup key: {trades, won, avg_r, total_r, markets}} from the user's settled journal trades (sources manual / import), plus
    '_early' for trades tagged 'entered before the retest'. Cached 10 minutes; empty without the online journal."""
    if _YOURS.get("t") and time.time() - _YOURS["t"] < 600:
        return _YOURS["d"]
    out = {}
    try:
        from .journal import Journal
        from .journal.explain import is_mine
        rows = [p for p in Journal().plans(limit=100000, light=True) if is_mine(p) and p.get("status") == "settled" and p.get("realised_r") is not None]
        def add(key, p):
            d = out.setdefault(key, {"trades": 0, "won": 0, "total_r": 0.0, "markets": set()})
            d["trades"] += 1
            d["won"] += int(p["realised_r"] > 0)
            d["total_r"] += float(p["realised_r"])
            d["markets"].add(str(p.get("market")))
        for p in rows:
            key = str(p.get("setup_id") or "").replace("engine.", "").replace("live.", "")
            # on-plan only (user's call, 4 Dec 2026): a setup's record counts trades taken as planned; every trade is kept under '<key>|all'
            add(key + "|all", p)
            if on_plan(p):
                add(key, p)
            if EARLY_TAG in str(p.get("mistakes") or ""):
                add("_early", p)
            tags = [x.strip() for x in str(p.get("mistakes") or "").split(",") if x.strip()]
            for tg in tags:
                add("_tag:" + tg, p)
            if not any(tg in OFF_PLAN for tg in tags) and key != "discretionary":
                add("_on_plan", p)
        for d in out.values():
            d["avg_r"] = round(d["total_r"] / d["trades"], 3)
            d["total_r"] = round(d["total_r"], 2)
            d["markets"] = sorted(d["markets"])
    except Exception:
        out = {}
    _YOURS.update(t=time.time(), d=out)
    return out


def attach_yours(s: dict, yours: dict) -> None:
    key = SAME_AS.get(s.get("strategy"), s.get("strategy"))
    y = yours.get(str(key))
    al = yours.get(str(key) + "|all")
    if y:
        s["yours"] = y
        s["yours_text"] = (f"You've taken this setup as planned {y['trades']} time{'s' if y['trades'] != 1 else ''} ({', '.join(y['markets'])}): won {y['won']}, "
                           f"{y['avg_r']:+.2f}R a trade, {y['total_r']:+.2f}R in total. Far too few to judge (30 needed)."
                           + (f" Counting off-plan trades too: {al['trades']}, {al['avg_r']:+.2f}R a trade." if al and al["trades"] != y["trades"] else ""))
        s["matches_yours"] = y["avg_r"] > 0
    elif al:
        s["yours_text"] = (f"You've traded this setup {al['trades']} time{'s' if al['trades'] != 1 else ''}, none as planned "
                           f"({al['avg_r']:+.2f}R a trade off plan): no on-plan record yet.")
    e = yours.get("_early")
    if e and str(s.get("strategy")) in ("level_break_retest", "X1501", "level_break_retest_reentry"):
        s["yours_caution"] = (f"Your record: entering on the break BEFORE the retest held lost {e['trades'] - e['won']} of {e['trades']} "
                              f"({e['avg_r']:+.2f}R a trade). Wait for the retest to hold.")


# ---------------------------------------------------------------- quality (user's call, 1 Dec 2026: "focus on quality of setups, not quantity")
MAX_COST_R, MIN_TARGET_R = 0.15, 1.5
# The ICT replication (22 Nov 2026, REPLICATION.md, backtests/replication/ict.json): S43 / S25 / S26 with fixed picks FAILED on these markets,
# which the live scanner also covers (MORE_MARKETS). A live-scanner setup here never passes the record check.
REPLICATION_FAILED = {"EWG", "EWU", "EWJ", "BNO", "CPER", "PPLT", "PALL", "UGA", "CORN", "WEAT", "SOYB"}


def quality(s: dict) -> None:
    """Eight checks. alert = checks 4-8 all pass AND (1 and 2: a strong system record, OR the user's own record on this setup is 3+
    trades with 2+ wins, positive, and the setup isn't losing live). Only alerted setups are e-mailed or posted; the rest stay on the site."""
    h, lv, y = s.get("history") or {}, s.get("live") or {}, s.get("yours") or {}
    live_ok = not ((lv.get("trades") or 0) >= 30 and (lv.get("avg_r") or 0) < 0)
    cost = s.get("cost_r")
    if cost is None and s.get("r_t1") is not None and s.get("plan"):
        cost = None
    ev = (s.get("context") or {}).get("events") or []
    sample = str(h.get("sample") or "")
    failed_rep = s.get("source") == "live scanner" and s.get("symbol") in REPLICATION_FAILED
    # the RECORD itself, not the verdict (2 Dec 2026 fix: a +0.11R sample of 51 overlapping live cards had lifted the verdict of a
    # 326-trade -0.25R record to "positive", and this check read the verdict, so a losing setup went green)
    proof_ok = ((h.get("trades") or 0) >= 30 and (h.get("avg_r") or 0) > 0 and "in-sample" not in sample and not failed_rep)
    checks = [
        ("positive OUT-OF-SAMPLE track record (30+ trades), and not failed on this market" + (": its replication on new markets failed here"
         if failed_rep else ": that record is in-sample (the years it was built on)" if "in-sample" in sample and s.get("verdict_rank", 4) <= 1 else ""),
         proof_ok),
        ("not losing in live forward testing", live_ok),
        ("your record on this setup isn't negative", not y or y.get("avg_r", 0) >= 0),
        (f"costs small (spread under {MAX_COST_R}R of the stop)", cost is None or cost <= MAX_COST_R),
        ((f"the final target pays at least {MIN_TARGET_R:g}R after costs" if not s.get("rule_exit") else
          "rule exit (no fixed target): its average result after costs is positive"),
         ((h.get("avg_r") or 0) > 0) if s.get("rule_exit") else
         ((s.get("r_t2") if s.get("r_t2") is not None else s.get("r_t1")) is not None
          and (s.get("r_t2") if s.get("r_t2") is not None else s["r_t1"]) >= MIN_TARGET_R)),
        ("not late or missed", not s.get("late")),
        ("no high-impact release in the next 30 minutes", not any("SOON" in str(x) for x in ev)),
        ("fresh data", not s.get("stale")),
    ]
    s["quality"] = [{"check": c, "ok": bool(ok)} for c, ok in checks]
    s["quality_passed"] = sum(1 for _, ok in checks if ok)
    must = all(ok for _, ok in checks[3:])
    system = checks[0][1] and checks[1][1]
    # user's rule (1 Dec 2026): nothing is promising without more than 30 backtest trades, the personal route included
    personal = (y.get("trades") or 0) >= 3 and (y.get("won") or 0) >= 2 and (y.get("avg_r") or 0) > 0 and live_ok and (h.get("trades") or 0) > 30
    s["alert"] = bool(must and (system or personal))
    s["alert_why"] = ("strong system record" if must and system else "your own record on this setup" if must and personal else
                      "fails: " + "; ".join(c for c, ok in checks if not ok))


# ---------------------------------------------------------------- the plain-English brief (user's request, 7 Dec 2026: "explain the setups,
# the data behind it, the fundamental and technical analysis that says this is a go-ahead to sell or buy, the probability of that occurring
# and the potential R, what each stat means, drawn on the chart, easy to read, in the scanner and the notifications"). Code computes every
# reading from the card's own completed bars and context; the "probability" is always the rule's PAST win rate with its sample, never a
# forecast; the call says paper / watch / skip: nothing is a real-money go-ahead until a rule is proven (CLAUDE.md, proof.py).
def _bars_df(bars: list) -> pd.DataFrame | None:
    if not bars:
        return None
    df = pd.DataFrame(bars)
    df.index = pd.to_datetime(df["t"], unit="s", utc=True)
    df = df.rename(columns={"o": "Open", "h": "High", "l": "Low", "c": "Close", "v": "Volume"})
    return df[[c for c in ("Open", "High", "Low", "Close", "Volume") if c in df]]


def _tech(s: dict) -> list:
    """[(text, agrees)] readings on the card's completed bars; agrees = True / False / None (neutral) for the card's side."""
    from .agents.evidence import tf_summary
    df = _bars_df((s.get("chart") or {}).get("bars") or [])
    if df is None or len(df) < 30:
        return [("No intraday chart: this is a daily rule, triggered by the day's close and calendar, not by chart patterns."
                 if s.get("source") == "research (daily)" else "Not enough completed chart bars to read the technicals.", None)]
    sgn = 1 if s.get("side") in ("LONG", "BUY") else -1
    tf = (s.get("chart") or {}).get("tf") or "15m"
    out = []
    frames = [(tf, df)]
    if tf in ("5m", "15m") and len(df) >= 60:
        h = df.resample("1h").agg({"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}).dropna()
        if len(h) >= 30:
            frames.append(("1h", h))
    for name, f in frames:
        t = tf_summary(f)
        if not t.get("available"):
            continue
        tr = t["trend"]
        out.append((f"{name} trend: {tr} (price vs its 21 and 50-bar averages: above both = up, below both = down)",
                    None if tr == "mixed" else (tr == "up") == (sgn > 0)))
        if name == tf:
            st = t.get("structure")
            if st and st != "none":
                out.append((f"{name} structure: {st} (the last break of a swing high = bullish, of a swing low = bearish)",
                            ("bullish" in st) == (sgn > 0)))
            k = t.get("stoch_rsi_k")
            if k is not None:
                zone = "stretched up (overbought)" if k >= 80 else "stretched down (oversold)" if k <= 20 else "middle"
                ag = None if zone == "middle" else ((k <= 20) == (sgn > 0))
                out.append((f"Momentum (Stochastic RSI): {k:.0f} of 100 = {zone}; buying is better from low readings, selling from high", ag))
            v = t.get("volume_vs_20avg")
            if v is not None:
                out.append((f"Volume: {v:.1f}x its 20-bar average ({'strong interest behind the move' if v >= 1.2 else 'quiet' if v < 0.8 else 'normal'})",
                            True if v >= 1.2 else None))
            hi, lo, c = t.get("high_20"), t.get("low_20"), t.get("close")
            tgt = s.get("t1")
            if hi and lo and tgt is not None:
                beyond = tgt > hi if sgn > 0 else tgt < lo
                out.append((f"Target 1 {'is beyond' if beyond else 'is inside'} the last 20 bars' range ({lo:,.2f} to {hi:,.2f})"
                            + (": price has to break out to reach it" if beyond else ": price has been there recently"), None))
    return out


def brief(s: dict) -> dict:
    """The plain-English call for one setup: what to do, why (technical and fundamental), the odds, the payoff, what each number means."""
    h = s.get("history") or {}
    side = s.get("side") or ""
    word = "BUY" if side in ("LONG", "BUY") else "SELL" if side in ("SHORT", "SELL") else side
    colour = s.get("colour") or "orange"
    if s.get("late"):
        lt = str(s.get("late_text") or "price has already moved past the entry").strip()
        lt = lt[5:].strip() if lt.upper().startswith("LATE:") else lt
        go = ("SKIP", f"Too late: {lt.rstrip('.')}.")
    elif colour == "red":
        go = ("SKIP", f"Don't take it: {s.get('verdict') or 'its record is negative'}.")
    elif s.get("alert"):
        go = ("PAPER TRADE", f"{word} signal that passes all 8 quality checks. Its record is positive but not proven, so take it on demo / "
                             "paper only, not with real money.")
    else:
        why = str(s.get("alert_why") or "").replace("fails: ", "")
        go = ("WATCH ONLY", f"{word} setup, not good enough to take: {why or 'not proven'}.")
    tech = _tech(s)
    scored = [a for _, a in tech if a is not None]
    agree = sum(1 for a in scored if a)
    tech_line = (f"{agree} of {len(scored)} technical readings agree with the {word}" if scored else "No technical reading leans either way")
    c = s.get("context") or {}
    fund = []
    ev = c.get("events") or []
    soon = [e for e in ev if "SOON" in str(e)]
    fund.append(f"Scheduled events in the trade's window: {'; '.join(map(str, ev[:3]))}" + (" (a high-impact release can jump price "
                "past the stop)" if soon else "") if ev else "No scheduled economic release or earnings in the trade's window")
    nw = c.get("news") or []
    fund.append(f"News (last 24 hours): {'; '.join(map(str, nw[:2]))}" if nw else "No news on this market in the last 24 hours")
    for f in (c.get("filings") or [])[:2]:
        fund.append(f"Filing: {f}")
    if c.get("backdrop"):
        fund.append(f"Market backdrop: {c['backdrop']}")
    if s.get("how"):
        fund.append(f"The rule: {s['how']}")
    n, won, avg = h.get("trades"), h.get("won_pct"), h.get("avg_r")
    ci = h.get("ci95") or []
    if n and won is not None:
        odds = (f"Won {won:.0f}% of {n:,} past trades of this rule ({_in_ten(won)})"
                + (f", {h['from']} to {h['to']}" if h.get("from") and h.get("to") else "")
                + (f", {h['sample']}" if h.get("sample") else "") + ". That is the past rate, not a promise"
                + (": under 30 trades is too few to judge" if n < 30 else "") + ".")
    else:
        odds = "Untested: there is no past record for this exact rule, so there is no measured probability."
    r1, r2 = s.get("r_t1"), s.get("r_t2")
    rmax = r2 if r2 is not None else r1
    pay = (f"You risk 1R (entry to stop) to make {r1:+.2f}R at Target 1" + (f" and {r2:+.2f}R at Target 2" if r2 is not None else "")
           + " after costs." if r1 is not None else "No fixed target: the rule exits on its own condition; its average result is the measure.")
    be = None
    if r1 is not None and r1 > 0:
        need = 100 / (1 + r1)
        be = (f"To break even with Target 1 alone you need to win more than {need:.0f}% of the time"
              + (f"; this rule won {won:.0f}%" + (" (above it)" if won > need else " (below it)") if won is not None and n else "") + ".")
    edge = (f"Average result {avg:+.3f}R a trade after costs ({'it made money over time' if avg > 0 else 'it lost money over time'})"
            + (f"; 95% range {ci[0]:+.2f} to {ci[1]:+.2f}R ({'above 0: a measurable edge on that sample' if ci[0] > 0 else 'includes 0: could be luck'})"
               if len(ci) == 2 and ci[0] is not None else "") + "." if avg is not None else None)
    fit = s.get("fit") or {}
    return {"market_fit": fit.get("text"), "market_fit_label": fit.get("label"), "go": go[0], "go_text": go[1], "direction": word, "technical": [{"text": t, "agrees": a} for t, a in tech],
            "technical_summary": tech_line, "fundamental": fund, "odds": odds, "payoff": pay, "breakeven": be, "edge": edge,
            "reward_label": None if rmax is None else f"reward {rmax:+.1f}R",
            "meaning": [("R", "your risk: entry to stop. +2R = twice what you risked; -1R = the stop was hit."),
                        ("Win rate", "how often past trades of this exact rule made money. The past, not a forecast."),
                        ("Average result", "the average R per past trade after costs. Above 0 = it made money over time. It matters more "
                                           "than the win rate."),
                        ("95% range", "where the true average probably lies. Entirely above 0 = probably a real edge; including 0 = "
                                      "could be luck."),
                        ("Break-even win rate", "the win rate needed not to lose at these targets: 1 / (1 + reward in R)."),
                        ("Technical readings", "trend, structure, momentum and volume on the chart's completed bars; ✔ = agrees with "
                                               "the trade, ✘ = against it."),
                        ("Paper trade / watch / skip", "nothing is proven yet: paper = demo only, watch = don't take it, skip = it "
                                                       "failed a check that matters.")]}

# ---------------------------------------------------------------- assemble
# Two families, labelled on every card and e-mail (user's call, 2 Dec 2026: "keep both, label clearly"). Daily strategies that held up on
# unseen data (research/REPLICATION.md, BEST_STRATEGIES.md) vs intraday setups, none of which has passed after costs (10-year replay
# run 20261201-2159, root cause research/rootcause.py). The label changes nothing in the checks, colours or alerts.
HELD_UP = {"N3": "Turnaround Tuesday held up on 15 international indices it was never tuned on (it failed on US 1962-92)",
           "E20": "the dip-buy held up on international indices it was never tuned on (it failed on US 1963-92)"}


def family(s: dict) -> tuple:
    """(family, label, note) for a setup."""
    h = s.get("history") or {}
    if s.get("source") == "strategy library":
        return ("library", "STRATEGY LIBRARY: PROMISING, NOT PROVEN",
                f"Qualifies because its {s.get('library_why') or 'record is promising'}. Not proven: paper / demo only.")
    if s.get("source") == "research (daily)":
        if s.get("strategy") in HELD_UP:
            return ("daily_held_up", "DAILY STRATEGY: HELD UP ON UNSEEN DATA",
                    HELD_UP[s["strategy"]] + ". Small edge, mostly from before 2010, not yet proven in live trading.")
        return ("daily", "DAILY STRATEGY: NOT PROVEN", "A daily rule without an unseen-data record.")
    n, avg = h.get("trades") or 0, h.get("avg_r")
    if n >= 30 and avg is not None and avg < 0:
        return ("intraday_lost", "INTRADAY: LOST MONEY IN TESTING",
                f"{n:,} past trades averaged {avg:+.2f}R after costs. Shown for information and virtual tracking: not a trade.")
    return ("intraday", "INTRADAY: NOT PROVEN",
            "No intraday rule has passed after Trading 212 costs so far (10-year test: every engine setup lost). Virtual tracking only.")


def _rank(s: dict) -> tuple:
    h = s.get("history") or {}
    y = (s.get("yours") or {}).get("avg_r")
    return ({"green": 0, "orange": 1, "red": 2}.get(s.get("colour"), 1), 0 if s.get("alert") else 1, (s.get("fit") or {}).get("rank", 3),
            -(s.get("quality_passed") or 0), 1 if s.get("late") else 0, s.get("verdict_rank", verdict(h)[0]), 0 if s.get("matches_yours") else 1, -(y if y is not None else 0),
            -(h.get("avg_r") or -9), 0 if s.get("market") in FAV else 1)


def build(scan_out: dict | None = None, log=print) -> dict:
    t0 = time.time()
    rows = []
    for name, fn in (("engine", lambda: engine_setups(log=log)), ("live", lambda: live_setups(scan_out, log)),
                     ("your pattern", lambda: retest_setups(log=log)), ("research", research_setups),
                     ("strategy library", library_setups)):
        try:
            rows += fn()
        except Exception as e:
            log(f"setuplist {name} failed: {type(e).__name__}: {str(e)[:100]}")
    for s in rows:
        rank, words = verdict(s.get("history"))
        lv = s.get("live") or {}
        if (lv.get("trades") or 0) >= 30 and lv.get("avg_r") is not None:
            if lv["avg_r"] < -0.02:
                rank, words = 3, f"losing in live forward testing ({lv['trades']} cards, {lv['avg_r']:+.2f}R a trade), whatever its backtest says"
            elif rank <= 1 and lv["avg_r"] <= 0.02:
                rank, words = 2, f"backtest positive, but about break-even live ({lv['trades']} cards, {lv['avg_r']:+.2f}R)"
            elif rank >= 2 and lv["avg_r"] <= 0.02:
                rank, words = 2, f"about break-even in live forward testing ({lv['trades']} cards, {lv['avg_r']:+.2f}R a trade)"
            elif rank >= 2:
                rank, words = 1, f"positive in live forward testing ({lv['trades']} cards, {lv['avg_r']:+.2f}R a trade), not proven"
        s["verdict"], s["verdict_rank"] = words, rank
        s["history_text"] = history_line(s.get("history"))
        h = s.get("history") or {}
        s["likelihood"] = (f"won {h['won_pct']:.0f}% of {h['trades']:,} past trades" if h.get("won_pct") is not None and h.get("trades") else "untested")
        s["potential"] = s.get("potential") or (
            f"T1 {s['r_t1']:+.2f}R, T2 {s['r_t2']:+.2f}R after costs" if s.get("r_t2") is not None and s.get("r_t1") is not None
            else f"T1 {s['r_t1']:+.2f}R after costs" if s.get("r_t1") is not None else "")
        if h.get("avg_r") is not None:
            s["potential"] += f"{'; ' if s['potential'] else ''}average result {h['avg_r']:+.2f}R a trade"
    yours = your_record()
    off = offsets()
    for s in rows:
        add_platform(s, off)
        attach_yours(s, yours)
        mark_late(s, yours)
        s["code"] = track_code(s)
        try:
            pl = order_plan(s)
            if pl or not s.get("plan"):  # keep a daily strategy's own plan (no fixed entry price)
                s["plan"] = pl
            if s.get("plan"):
                s["plan"]["code"] = s["code"]
        except Exception as e:
            log(f"plan {s.get('key')}: {type(e).__name__}")
    now = pd.Timestamp.now(tz="UTC")
    for s in rows:  # what else is going on: events, news, filings, backdrop
        try:
            s["context"] = context_for(s, now)
        except Exception as e:
            s["context"] = {"error": f"{type(e).__name__}"}
    try:  # which strategies suit today's market (user's request, 8 Dec 2026): labels and ordering only, never the gate
        from . import regime_fit as RF
        reg = RF.current()
        tb = RF.table()
        by_id = {x["id"]: x for x in tb.get("strategies", [])}
        for s in rows:
            row = by_id.get(str(s.get("strategy")))
            s["fit"] = (RF.fit_of(row, reg.get("regime"), tb.get("z_bar", 3.5)) if row else
                        {"label": "no record", "rank": 3, "text": "No dated trade record for this strategy, so its fit to today's market "
                                                                   "can't be measured."})
    except Exception as e:
        reg, RF = {"regime": None, "why": type(e).__name__}, None
        log(f"regime fit skipped: {type(e).__name__}")
    for s in rows:
        quality(s)
        h = s.get("history") or {}
        lo = (h.get("ci95") or [None])[0]
        oos = "in-sample" not in str(h.get("sample") or "")
        s["significance"] = ("historically significant (out-of-sample, 30+ trades, 95% range above zero)"
                             if (h.get("trades") or 0) >= 30 and oos and lo is not None and lo > 0 and (h.get("avg_r") or 0) > 0 else
                             "positive, not significant" if (h.get("avg_r") or 0) > 0 and (h.get("trades") or 0) >= 30 else
                             "not significant" if (h.get("trades") or 0) >= 30 else "too few past trades")
        s["significant"] = s["significance"].startswith("historically significant")
        # traffic light (user's request, 1 Dec 2026): green = passes every quality check; red = a losing record, losing live, a losing
        # personal record, or late / missed; orange = everything else (no negative evidence, but not proven or too thin)
        lv = s.get("live") or {}
        losing_live = (lv.get("trades") or 0) >= 30 and (lv.get("avg_r") or 0) < 0
        s["colour"] = ("green" if s.get("alert") else
                       "red" if s.get("late") or s.get("verdict_rank", 4) == 3 and "too few" not in str(s.get("verdict")) or losing_live
                       or (s.get("yours") or {}).get("avg_r", 0) < 0 else "orange")
        y = s.get("yours") or {}
        s["worked_for_you"] = (f"worked for you: won {y['won']} of {y['trades']} ({y['avg_r']:+.2f}R a trade)" if y.get("trades") else "not traded by you yet")
        s["family"], s["family_label"], s["family_note"] = family(s)
        try:
            s["brief"] = brief(s)
        except Exception as e:
            log(f"brief {s.get('key')}: {type(e).__name__}: {str(e)[:80]}")
    rows.sort(key=_rank)
    try:
        fit_list = RF.ranked(reg.get("regime"), {str(s.get("strategy")) for s in rows}) if RF else []
    except Exception as e:
        fit_list = []
        log(f"strategy fit list skipped: {type(e).__name__}")
    have = {s["market"] for s in rows}
    quiet = [m for m in FAV if m not in have]
    out = {"built": str(pd.Timestamp.now(tz="Europe/London"))[:16], "built_utc": int(time.time()), "setups": rows, "took_s": round(time.time() - t0),
           "no_setup": quiet, "lessons": lessons(yours), "regime": reg, "strategy_fit": fit_list,
           "regime_note": "Which strategies suit today's market: each strategy's past trades split by the market on their signal day "
                          "(QQQ vs its 200-day average, VIX vs 20). SUITS = positive even after allowing for checking every strategy in "
                          "every kind of market. Past results, not a forecast; under 30 trades in a market type is too few to judge.",
           "families": {f: sum(1 for s in rows if s.get("family") == f) for f in ("daily_held_up", "daily", "intraday_lost", "intraday", "library")},
           "note": "Every setup found now, with what its history says. A past win rate describes past trades; it is not a forecast. Under 30 "
                   "past trades is too few to judge. Nothing here is proven unless it says so: paper / demo until it is. Evidence, not advice.",
           "intraday_note": "No intraday or same-day rule has passed after Trading 212 costs so far; they're listed so you can see them with their numbers."}
    return out


def save(out: dict, log=print) -> bool:
    from .book.live_scan import _db
    try:
        c = _db()
        if c is None:
            return False
        with c:
            c.execute("INSERT INTO live_scan (id, built_utc, body) VALUES (?, ?, ?) ON CONFLICT (id) DO UPDATE SET built_utc = EXCLUDED.built_utc, "
                      "body = EXCLUDED.body", (SAVE_ID, int(time.time()), json.dumps(out, default=str)))
        return True
    except Exception as e:
        log(f"setuplist not saved: {type(e).__name__}")
        return False


def load() -> dict | None:
    from .book.live_scan import _db
    try:
        c = _db()
        if c is None:
            return None
        with c:
            rows = c.execute("SELECT built_utc, body FROM live_scan WHERE id = ?", (SAVE_ID,)).fetchall()
        if not rows:
            return None
        r = rows[0]
        built, body = (r["built_utc"], r["body"]) if isinstance(r, dict) else (r[0], r[1])
        out = json.loads(body)
        out["saved_age_min"] = round((time.time() - int(built)) / 60)
        return out
    except Exception:
        return None


_SITE: dict = {"t": 0.0, "d": None}


def for_site() -> dict:
    """The website reads the saved list (cached a minute); it never scans."""
    if _SITE["d"] is not None and time.time() - _SITE["t"] < 60:
        return _SITE["d"]
    d = load() or {"setups": [], "note": "No saved list yet: the 15-minute scan (GitHub Actions, weekdays from 07:00 UTC) saves the first one."}
    _SITE.update(t=time.time(), d=d)
    return d


# ---------------------------------------------------------------- email
KEY = [  # "How to read this email" (user's request, 1 Dec 2026: clear bullet points that say what everything means)
    ("R", "your risk on the trade: the distance from entry to stop. +2R = you made twice what you risked; -1R = the stop was hit."),
    ("After costs", "Trading 212's spread (and overnight fee where it applies) is already taken off."),
    ("Past win rate", "how often past trades of this exact rule made money. It describes the past; it is not a forecast."),
    ("Average result", "the average R per past trade after costs. Above 0 = the rule made money over time; below 0 = it lost. "
                       "This matters more than the win rate."),
    ("Verdict", "made money (proven: its 95% range is above zero) / made money but not proven / break-even / lost money / "
                "too few trades (under 30 is too few to judge)."),
    ("Status", "LIVE NOW = the setup's conditions were met on the last closed 15-minute candle. ARMED / WAIT FOR TRIGGER = NOT a trade "
               "yet: enter only if the trigger written on the card happens; if it doesn't, there is no trade."),
    ("Order types", "stop order = you're in only if price moves through the entry; limit order = only if price comes back to it; "
                    "market = enter now."),
    ("Targets", "T1 = first target (the engine takes half off and moves the stop to entry); T2 = second target for the rest."),
    ("Context", "scheduled events and news can move price fast; insider = company directors buying or selling their own shares "
                "(Form 4); Congress = members' disclosed trades (filed up to 45 days late); contracts = US government awards. "
                "All dated by when they became public."),
    ("95% range", "where the rule's true average result probably lies. Entirely above 0 = probably a real edge; including 0 = could be luck."),
    ("Break-even win rate", "the win rate needed not to lose at the card's targets: 1 / (1 + reward in R). Compare it with the past win rate."),
    ("Technical readings", "trend (price vs its 21 and 50-bar averages), structure (the last swing broken), momentum (Stochastic RSI: "
                           "above 80 stretched up, below 20 stretched down) and volume vs its 20-bar average, on completed bars. "
                           "✔ = agrees with the trade, ✘ = against it, • = neutral."),
    ("The call", "PAPER TRADE = passes every quality check, demo only (not proven); WATCH ONLY = don't take it; SKIP = it failed a check "
                 "that matters (late, losing record)."),
    ("Paper only", "nothing here is proven yet: use a demo account or log it in the journal. Evidence, not advice."),
]


def brief_html(s: dict) -> str:
    """The plain-English call at the top of an email card (user's request, 7 Dec 2026)."""
    import html
    E = html.escape
    b = s.get("brief")
    if not b:
        return ""
    col = {"PAPER TRADE": "#16a34a", "WATCH ONLY": "#ca8a04", "SKIP": "#dc2626"}.get(b["go"], "#6b7280")
    mark = lambda a: "&#10004;" if a is True else "&#10008;" if a is False else "&bull;"
    tech = _ul([f"{mark(t['agrees'])} {E(t['text'])}" for t in b["technical"]])
    return (f"<div style='border:2px solid {col};border-radius:8px;padding:8px 12px;margin:8px 0;background:#fafafa'>"
            f"<div style='font-size:16px;font-weight:800;color:{col}'>THE CALL: {E(b['go'])}</div><div>{E(b['go_text'])}</div>"
            f"<div style='font-weight:700;margin-top:6px'>Why: technical analysis ({E(b['technical_summary'])})</div>{tech}"
            f"<div style='font-weight:700'>Why: fundamentals, news and the rule</div>{_ul([E(x) for x in b['fundamental']])}"
            f"<div style='font-weight:700'>The odds (from its past record)</div>{_ul([E(b['odds']), E(b['edge'] or ''), E(b['breakeven'] or '')])}"
            f"<div style='font-weight:700'>What it could make</div>{_ul([E(b['payoff'])])}"
            + (f"<div style='font-weight:700'>Does it suit today's market?</div>{_ul([E(b['market_fit'])])}" if b.get("market_fit") else "")
            + "</div>")


def _in_ten(pct) -> str:
    return f"about {round(pct / 10)} in 10 past trades made money" if pct is not None else ""


def _ul(items: list) -> str:
    items = [x for x in items if x]
    return "<ul style='margin:4px 0 8px 18px;padding:0'>" + "".join(f"<li style='margin:2px 0'>{x}</li>" for x in items) + "</ul>"


def ticket_html(pl: dict) -> str:
    """The order ticket box at the top of each card: a one-line summary, then numbered steps (3 Dec 2026)."""
    import html
    E = html.escape
    steps = "".join(f"<li style='margin:4px 0'>{E(x)}</li>" for x in pl.get("steps") or [] if x)
    return ("<div style='background:#eff6ff;border:2px solid #1d4ed8;border-radius:8px;padding:8px 12px;margin:8px 0'>"
            "<div style='font-weight:800;color:#1d4ed8;font-size:15px'>ORDER TICKET: do these in order"
            + (f" <span style='background:#1d4ed8;color:#fff;border-radius:6px;padding:1px 8px;margin-left:6px'>CODE {E(pl['code'])}</span>" if pl.get("code") else "")
            + "</div>"
            + (f"<div style='font-family:Menlo,Consolas,monospace;font-weight:700;margin:4px 0'>{E(pl['headline'])}</div>" if pl.get("headline") else "")
            + f"<ol style='margin:4px 0 4px 20px;padding:0'>{steps}</ol>"
            + f"<div style='font-size:12px;color:#6b7280'>Prices on {E(str(pl.get('where') or ''))}. Your take-profit and stop orders on Trading 212 "
              "close the trade the moment a level is hit. If you take it, give Claude the code" + (f" ({E(pl['code'])})" if pl.get("code") else "") + ": you'll get follow-up emails (T1, T2, stop, closing time; "
              "up to about 10 minutes after the event, a check, not the trigger).</div></div>")


def _order_words(s: dict) -> str:
    t = str((s.get("order") or "")).lower()
    e = f"{s['entry']:,.2f}" if s.get("entry") is not None else ""
    if "limit" in t:
        return f"limit order at {e}: you're in only if price comes back to it"
    if "market" in t:
        return f"at market, about {e}: enter now"
    if e:
        return f"stop order at {e}: you're in only if price trades through it"
    return ""


def _inval(s: dict) -> str:
    v = s.get("invalidation")
    if isinstance(v, dict):
        v = v.get("text") or v.get("why") or ""
    v = str(v or "").strip()
    if not v and s.get("status", "").startswith("armed"):
        return "the trigger never happens before it expires, or price reaches the stop"
    return v


def ctx_html(s: dict) -> str:
    import html
    E = html.escape
    c = s.get("context") or {}
    ev = "; ".join(c.get("events") or []) or "none in the trade's window"
    nw = "; ".join(c.get("news") or []) or "none in the last 24 hours"
    items = [f"<b>Scheduled events</b> (can move price fast): {E(ev)}", f"<b>News</b>: {E(nw)}"]
    items += [f"<b>Filings</b>: {E(x)}" for x in (c.get("filings") or [])]
    if c.get("backdrop"):
        items.append(f"<b>Market backdrop</b> (trend, fear gauge VIX, yields, dollar): {E(c['backdrop'])}")
    return _ul(items)


def _key_html() -> str:
    import html
    return ("<details open><summary style='font-weight:700;cursor:pointer'>How to read this email</summary>"
            + _ul([f"<b>{html.escape(k)}</b>: {html.escape(v)}" for k, v in KEY]) + "</details>")


# ---------------------------------------------------------------- same bet (4 Dec 2026 audit: 4 index/oil shorts e-mailed within 21 min)
# Markets that move together: daily-return correlation 0.77-0.94 over the last year for the US index CFDs (risk board, 4 Dec 2026),
# 0.82 gold/silver, 0.75 DE40/UK100; Brent and WTI are the same oil. Same side in one group = one bigger position, not separate trades.
SAME_BET = {"US indices": {"US100", "US500", "US30", "US2000", "QQQ", "SPY", "DIA", "IWM"},
            "oil": {"OIL", "BRENT", "OIL (WTI)", "OIL (BRENT)", "USO", "BNO", "UGA"},
            "gold and silver": {"GOLD", "SILVER", "GLD", "SLV"}, "European indices": {"DE40", "UK100", "FR40", "EU50", "EWG", "EWU"}}


def same_bets(setups: list) -> list:
    """[(group, side, [markets])] where 2+ setups take the same side in one group of markets that move together."""
    out = []
    for g, members in SAME_BET.items():
        for side in ("LONG", "SHORT"):
            hit = []
            for x in setups:
                names = {str(x.get("market") or "").upper(), str(x.get("symbol") or "").upper()}
                if x.get("side") == side and names & members and x.get("market") not in hit:
                    hit.append(x.get("market"))
            if len(hit) >= 2:
                out.append((g, side, hit))
    return out


def same_bet_text(setups: list) -> list:
    return [f"SAME BET: {side} {', '.join(m)} ({g} move together): together they are ONE bigger position. Take one, or split your "
            f"normal risk between them." for g, side, m in same_bets(setups)]


def _agent_html(s: dict) -> str:
    """The AI critic's line on an alert card: only when the agent gate is live (AGENTS_ENABLED on, AGENTS_SHADOW off)."""
    a = s.get("agent")
    if not a:
        return ""
    try:
        from .agents import config
        c = config()
        if not c["enabled"] or c["shadow"]:
            return ""
    except Exception:
        return ""
    if a.get("status") != "reviewed":
        return '<div style="margin:6px 0;color:#9a6700"><b>AI review: unreviewed</b> (no free model answered in time)</div>'
    flags = "; ".join((a.get("red_flags") or [])[:3])
    return (f'<div style="margin:6px 0"><b>AI review: {E(str(a.get("verdict")))} {a.get("score")}/10</b> '
            f'{E(str(a.get("summary") or ""))}{" Red flags: " + E(flags) + "." if flags else ""} '
            f'<span style="color:#57606a">(free-model opinion, untested as a predictor)</span></div>')


def email(new: list, inline: bool = False, lessons_now: list | None = None, regime: dict | None = None) -> dict:
    """Bullet points with what each number means (1 Dec 2026). inline: charts as data URIs for a preview file; else attached by cid."""
    import html
    from .notify.draw import chart_png
    E = html.escape
    rows, images = [], []
    tone_of = {0: "#16a34a", 1: "#65a30d", 2: "#ca8a04", 3: "#dc2626", 4: "#6b7280"}
    for i, s in enumerate(new):
        img = ""
        bars = (s.get("chart") or {}).get("bars") or []
        if bars and s.get("entry"):
            try:
                png = chart_png({"plan": {"entry": s["entry"], "stop": s["stop"], "tp1": s["t1"], "tp2": s.get("t2"),
                                          "reward_label": (s.get("brief") or {}).get("reward_label")}}, bars,
                                {"ob": [], "fvg": [], "liq": [], "marks": []},
                                f"{s['market']} {(s.get('chart') or {}).get('tf') or '15m'} · {s['strategy']} {s['side']}")
                cid = f"setup{i}"
                if inline:
                    import base64
                    src = "data:image/png;base64," + base64.b64encode(png).decode()
                else:
                    images.append((cid, png))
                    src = f"cid:{cid}"
                img = (f'<div style="font-size:12px;color:#6b7280">Chart: the last completed candles. Blue line = entry, red = stop, green = targets; the red box is what you risk (1R), the green box what the targets pay.</div>'
                       f'<img src="{src}" style="width:100%;max-width:640px;border-radius:6px;margin-top:4px">')
            except Exception:
                img = ""
        tone = tone_of[s.get("verdict_rank", 4)]
        h = s.get("history") or {}
        c = s.get("cfd_levels") or {}
        armed = str(s.get("status") or "").startswith("armed")
        live = "LIVE NOW" if s.get("status") == "now" else str(s.get("status") or "").upper()
        status_line = (f"<b style='color:#b45309'>Status: ARMED, NOT A TRADE YET.</b> Enter only if: <b>{E(str(s.get('condition') or 'its trigger happens'))}</b>. "
                       "If that doesn't happen, there is no trade: don't enter early." if armed else f"<b>Status</b>: {E(live)}")
        pl = s.get("platform")
        trade = [status_line,
                 (f"<b style='color:#1d4ed8'>On your Trading 212 platform (approx.)</b>: entry {pl['entry']:,.2f}, stop {pl['stop']:,.2f}, "
                  f"T1 {pl['t1']:,.2f}" + (f", T2 {pl['t2']:,.2f}" if pl.get("t2") is not None else "") + f" <span style='color:#6b7280'>({E(s['platform_note'])})</span>")
                 if pl else "",
                 (f"<b>Entry</b> ({E(str(s.get('symbol')))} price the rule runs on): {E(_order_words(s))}" if s.get("source") == "live scanner" and s.get("symbol") != s.get("market")
                  else f"<b>Entry</b>: {E(_order_words(s))}") if s.get("entry") is not None else f"<b>Trigger</b>: {E(str(s.get('order') or ''))}",
                 f"<b>Stop</b>: {s['stop']:,.2f} (if hit, you lose 1R)" if s.get("stop") is not None else "",
                 (f"<b>Target 1</b>: {s['t1']:,.2f}" + (f" (+{s['r_t1']:.2f}R after costs)" if s.get("r_t1") is not None else "")) if s.get("t1") is not None else "",
                 (f"<b>Target 2</b>: {s['t2']:,.2f}" + (f" (+{s['r_t2']:.2f}R after costs)" if s.get("r_t2") is not None else "")) if s.get("t2") is not None else "",
                 (f"<b>At the futures / index level</b> (converted from {E(str(s.get('symbol')))}): entry {c['entry']:,.2f}, stop {c['stop']:,.2f}, "
                  f"T1 {c['t1']:,.2f}, T2 {c['t2']:,.2f}") if c else "",
                 f"<b>Valid until</b>: {E(str(s['valid_until']))}" if s.get("valid_until") else "",
                 f"<b>Cancel if</b>: {E(_inval(s))}" if _inval(s) else "",
                 f"<b>In plain words</b>: {E(str(s['how']))}" if s.get("how") and s.get("source") != "engine" else "",
                 f"<b>Timeframe</b>: {E(s['timeframe'])}"]
        hm = s.get("history_market")
        record = [f"<b>Past win rate</b>: {h['won_pct']:.0f}% of {h['trades']:,} past trades ({_in_ten(h['won_pct'])})" if h.get("won_pct") is not None and h.get("trades") else "<b>Past win rate</b>: untested",
                  f"<b>Average result</b>: {h['avg_r']:+.3f}R a trade after costs ("
                  + ("made money over time" if h["avg_r"] > 0 else "lost money over time") + ")" if h.get("avg_r") is not None else "",
                  (f"<b>Before costs</b>: {h['gross_r']:+.3f}R a trade; <b>cost</b>: {h['cost_r']:.3f}R a trade (Trading 212's spread)"
                   if h.get("gross_r") is not None and h.get("cost_r") is not None else ""),
                  f"<b>Tested on</b>: {E(str(h.get('from')))} to {E(str(h.get('to')))}, {E(str(h.get('sample', '')))}" if h.get("from") else (f"<b>Tested on</b>: {E(str(h.get('sample')))}" if h.get("sample") else ""),
                  (f"<b>All markets incl. single stocks</b>: {s['history_all']['trades']:,} trades, {s['history_all']['avg_r']:+.3f}R a trade "
                   "(stock CFDs cost far more)") if s.get("history_all") and s["history_all"].get("trades") and s.get("source") == "engine"
                  and s["history_all"].get("avg_r") is not None else "",
                  (f"<b>On {E(str(s.get('symbol')))} alone</b>: {hm['trades']} trades, won {hm['won_pct']:.0f}%, {hm['avg_r']:+.3f}R a trade") if hm else "",
                  (f"<b>Live forward record</b> (cards the engine logged and settled since mid-November, CFD markets): {s['live']['trades']} trades, "
                   f"{s['live']['avg_r']:+.3f}R a trade (overlapping cards: one setup can count several times)") if (s.get("live") or {}).get("trades") else "",
                  f"<b>Verdict</b>: <span style='color:{tone};font-weight:700'>{E(s['verdict'])}</span>"]
        rows.append(f"""<div style="border:1px solid #d1d5db;border-left:6px solid {tone};border-radius:8px;padding:10px 12px;margin:12px 0">
<div style="font-size:16px">{'<span style="background:#7c3aed;color:#fff;border-radius:10px;padding:1px 8px;font-size:12px;margin-right:6px">MATCHES YOUR WINNING TRADES</span>' if s.get('matches_yours') else ''}<b>{i + 1}. {('[' + E(s['code']) + '] ') if s.get('code') else ''}{'WAIT FOR TRIGGER: ' if str(s.get('status') or '').startswith('armed') else ''}{E(s['side'])} {E(s['market'])}</b> · {E(s['name'])} <span style="color:#6b7280">({E(s['strategy'])})</span></div>
<div style="margin:4px 0;font-size:12px;font-weight:700;color:{'#166534' if s.get('family') == 'daily_held_up' else '#991b1b' if s.get('family') == 'intraday_lost' else '#92400e'}">{E(s.get('family_label') or '')}<span style="font-weight:400;color:#374151"> · {E(s.get('family_note') or '')}</span></div>
<div style="color:{tone};font-weight:700;margin:2px 0 4px">{E(s['likelihood'])} · {E(s['potential'])}</div>
{('<div style="color:#dc2626;font-weight:700;margin:4px 0">' + E(s['late_text']) + '</div>') if s.get('late') else ''}
{brief_html(s)}{img}
{ticket_html(s['plan']) if s.get('plan') and not s.get('late') else ''}
<div style="font-weight:700;margin-top:6px">The trade</div>{_ul(trade)}
{('<div style="font-weight:700;color:#7c3aed">Your record with this setup</div>' + _ul([E(s['yours_text'])] + ([('<b>' + E(s['yours_caution']) + '</b>')] if s.get('yours_caution') else []))) if s.get('yours_text') or s.get('yours_caution') else ''}
{_agent_html(s)}<div style="font-weight:700">Quality: {s.get('quality_passed', 0)} of 8 checks ({E(str(s.get('alert_why') or ''))})</div>{_ul([('&#10004; ' if q['ok'] else '&#10008; ') + E(q['check']) for q in s.get('quality') or []])}
<div style="font-weight:700">Its track record</div>{_ul(record)}
<div style="font-weight:700">What else is going on</div>{ctx_html(s)}</div>""")
    best = [s for s in new if s.get("verdict_rank", 4) <= 1]
    subj = f"{len(new)} setup{'s' if len(new) != 1 else ''} now" + (f", {len(best)} with a positive history" if best else ", none with a positive history")
    summary = _ul([f"<b>{E(s['side'])} {E(s['market'])}</b> · {E(s['name'])} [{E(s.get('family_label') or '')}]: {E(s['likelihood'])}, "
                   f"<span style='color:{tone_of[s.get('verdict_rank', 4)]}'>{E(s['verdict'])}</span>" for s in new])
    reg_html = (f"<div style='background:#f1f5f9;border-radius:8px;padding:8px 12px;margin:8px 0'><b>Today's market: {E(str(regime['regime']))}"
                f"</b>. {E(str(regime.get('text') or '').split(': ', 1)[-1])} Each card says how its strategy did in past markets like this "
                "(past results, not a forecast).</div>") if regime and regime.get("regime") else ""
    head = (f"<h2 style='margin:0 0 6px'>Setups found now</h2>{reg_html}<div>{len(new)} new setup{'s' if len(new) != 1 else ''}, best track record first. "
            f"<b>{len(best)} with a positive history.</b></div>{summary}"
            + "".join(f"<div style='background:#fff7ed;border-left:6px solid #ea580c;border-radius:8px;padding:8px 12px;margin:8px 0'><b>{E(t)}</b></div>"
                      for t in same_bet_text(new))
            + (("<div style='background:#fef2f2;border-radius:8px;padding:8px 12px;margin:8px 0'><b>Your lessons so far</b> (from your journal; "
                "updated with every trade you log)" + _ul([E(x) for x in lessons_now]) + "</div>") if lessons_now else "")
            )
    return {"subject": subj, "html": head + "".join(rows) + _key_html(), "images": images}


def alert(out: dict, log=print) -> int:
    """E-mail GOOD setups not sent before (weekdays 07:00-20:59 UTC): a positive history on 30+ trades that isn't losing in live forward
    testing (verdict rank 0-1). Everything else is on the Scan page only. Best history first, up to 10 per email."""
    from .notify import emails
    from .notify.etf_monthly import mark, was_sent
    now = pd.Timestamp.now(tz="UTC")
    if now.dayofweek >= 5 or not (7 <= now.hour <= 20):
        return 0
    # only good opportunities (user's call, 1 Dec 2026): a positive history (30+ trades) that isn't losing live; the rest stay on the site
    new = [s for s in out["setups"] if s.get("alert") and not was_sent(s["key"])]  # quality first (8 checks): setuplist.quality
    if not new:
        return 0
    try:  # the AI critic's gate (quantscreen/agents): only when AGENTS_ENABLED and not AGENTS_SHADOW; it never adds an alert
        from .agents import config as agents_config
        from .agents.gate import filter_alerts
        new, held = filter_alerts(new, agents_config())
        for s in held:
            log(f"setuplist: {s.get('market')} held back by the AI gate ({'; '.join((s['agent'].get('gate') or {}).get('why') or [])})")
    except Exception as e:
        log(f"agents gate skipped: {type(e).__name__}")
    if not new:
        return 0
    new = new[:10]
    mail = email(new, lessons_now=out.get("lessons"), regime=out.get("regime"))
    from .notify.push import setup_push
    mail["push"] = setup_push(new, "setup")
    emails.send(mail)
    try:  # phase 2: the user's n8n workflow on the Mac (news + ntfy push); an extra path, off unless N8N_WEBHOOK_URL is set
        from .agents.n8n import post as n8n_post
        n8n_post(new, log)
    except Exception as e:
        log(f"n8n skipped: {type(e).__name__}")
    for s in new:
        mark(s["key"])
        try:  # every quality alert becomes a virtual trade of its own plan (alerts_book.py, user's request 1 Dec 2026)
            from .alerts_book import log_alert
            log_alert(s)
            if s.get("entry") is None or s.get("stop") is None or s.get("t1") is None:  # no levels until the close: a pick follows the
                from .journal.picks import take_card  # forward test's own trade (user's request, 22 Dec 2026)
                take_card(s, log=log)
        except Exception as e:
            log(f"virtual alert trade not logged: {type(e).__name__}")
    log(f"setuplist: e-mailed {len(new)}")
    return len(new)


# ---------------------------------------------------------------- trigger e-mails (user's request, 1 Dec 2026: "when it says armed / don't
# take it yet, e-mail me when to take it")
LIVE_STATES = ("now", "enter at market now", "filled · open")
WAIT_STATES = ("armed", "waiting")


def _watch_db():
    from .book.live_scan import _db as d
    c = d()
    if c is not None:
        with c:
            c.execute("CREATE TABLE IF NOT EXISTS setup_watch (key TEXT PRIMARY KEY, added_utc BIGINT, market TEXT, label TEXT)")
        c = d()
    return c


def watch(key: str, market: str = "", label: str = "") -> bool:
    """The site's 'Email me when to take it' button: follow one armed / waiting setup until it triggers (or the day ends)."""
    c = _watch_db()
    if c is None:
        return False
    with c:
        c.execute("INSERT INTO setup_watch (key, added_utc, market, label) VALUES (?, ?, ?, ?) ON CONFLICT (key) DO NOTHING",
                  (str(key)[:300], int(time.time()), str(market)[:40], str(label)[:200]))
    return True


def watched() -> set:
    c = _watch_db()
    if c is None:
        return set()
    try:
        with c:
            rows = c.execute("SELECT key FROM setup_watch WHERE added_utc > ?", (int(time.time()) - 86400,)).fetchall()
        return {r["key"] if isinstance(r, dict) else r[0] for r in rows}
    except Exception:
        return set()


def trigger_alerts(out: dict, log=print) -> int:
    """For setups the user was sent while armed / waiting (or asked to watch on the site): once the setup is live (triggered, or the limit
    filled), e-mail TAKE IT NOW with the plan, or TRIGGERED BUT LATE: SKIP. Once per setup."""
    from .notify import emails
    from .notify.etf_monthly import mark, was_sent
    now = pd.Timestamp.now(tz="UTC")
    if now.dayofweek >= 5 or not (7 <= now.hour <= 20):
        return 0
    follow = watched()
    fired = []
    for s in out.get("setups", []):
        st = str(s.get("status") or "")
        if not any(st.startswith(x) for x in LIVE_STATES):
            continue
        k = s["key"]
        followed = k in follow or (was_sent(k) and was_sent("armed:" + k))
        if followed and not was_sent("trig:" + k):
            fired.append(s)
    # remember which alerted setups were sent while still waiting, so their trigger is e-mailed later
    for s in out.get("setups", []):
        st = str(s.get("status") or "")
        if any(st.startswith(x) for x in WAIT_STATES) and was_sent(s["key"]) and not was_sent("armed:" + s["key"]):
            mark("armed:" + s["key"])
    if not fired:
        return 0
    import html
    E = html.escape
    rows = []
    for s in fired:
        late = s.get("late")
        head = ("TRIGGERED BUT LATE: SKIP" if late else "TAKE IT NOW")
        steps = (s.get("plan") or {}).get("steps") or []
        rows.append(f"""<div style="border:1px solid #d1d5db;border-left:6px solid {'#dc2626' if late else '#16a34a'};border-radius:8px;padding:10px 12px;margin:12px 0">
<div style="font-size:17px;font-weight:700;color:{'#dc2626' if late else '#16a34a'}">{head}: {E(s['side'])} {E(s['market'])} · {E(s.get('name') or '')}</div>
<div>{E(s.get('late_text') or 'The trigger happened on the last completed 15-minute candle. Check your live price against the entry before placing it.')}</div>
{ticket_html(s['plan']) if steps and not late else ''}
<div style="color:#6b7280;font-size:13px">{E(s.get('likelihood') or '')} · {E(s.get('verdict') or '')}{(' · ' + E(s['yours_text'])) if s.get('yours_text') else ''}</div></div>""")
    take = [s for s in fired if not s.get("late")]
    subj = (f"TAKE IT NOW: {', '.join(s['side'] + ' ' + s['market'] for s in take)}" if take else
            f"Triggered but late, skip: {', '.join(s['side'] + ' ' + s['market'] for s in fired)}")
    from .notify.layout import page
    emails.send({"subject": subj, "html": page("Your armed setup triggered", [
        "A setup you were sent while it was waiting (or asked to watch) has now triggered.",
        "Place it only at the plan's prices; if price is already past the entry, it's late: skip it."], rows, ["R", "order_types", "targets"]),
        "images": [], "push": {**__import__("quantscreen.notify.push", fromlist=["setup_push"]).setup_push(take or fired, "TAKE IT NOW" if take else "late: skip"),
                               "title": subj}})
    for s in fired:
        mark("trig:" + s["key"])
    log(f"trigger e-mails: {len(fired)}")
    return len(fired)


def run(log=print) -> dict:
    """The 15-minute job: build, save for the site, e-mail what's new."""
    from .book import live_scan as L
    scan_out = None
    try:
        scan_out = L.scan(ttl=0)
        L.save_scan(scan_out, log)
    except Exception as e:
        log(f"live scan failed: {type(e).__name__}: {str(e)[:80]}")
    if pd.Timestamp.now(tz="UTC").minute < 15:
        try:
            calibrate(log)
        except Exception as e:
            log(f"t212 offsets not re-measured: {type(e).__name__}")
    out = build(scan_out, log)
    try:  # the free AI critic (quantscreen/agents, off unless AGENTS_ENABLED): review new setups, settle old reviews
        from .agents.run import review_setups, settle_reviews
        review_setups(out, log)
        if pd.Timestamp.now(tz="UTC").hour >= 21:
            settle_reviews(log)
    except Exception as e:
        log(f"agents skipped: {type(e).__name__}: {str(e)[:80]}")
    save(out, log)
    sent = 0
    try:
        sent = alert(out, log)
    except Exception as e:
        log(f"setuplist email failed: {type(e).__name__}: {str(e)[:80]}")
    try:
        trigger_alerts(out, log)
    except Exception as e:
        log(f"trigger e-mails failed: {type(e).__name__}: {str(e)[:80]}")
    try:  # settle the virtual alert trades, review every close (alerts and the user's own), rebuild the playbook; e-mail it after 21:15 UTC
        from .alerts_book import daily
        daily(log)
    except Exception as e:
        log(f"trade review failed: {type(e).__name__}: {str(e)[:80]}")
    try:  # follow-ups for today's e-mailed setups: filled, T1 (close half), T2, stop, closing time, not filled (3 Dec 2026)
        from .notify.reminders import run as reminders_run
        reminders_run(log)
    except Exception as e:
        log(f"trade reminders failed: {type(e).__name__}: {str(e)[:80]}")
    log(f"setuplist: {len(out['setups'])} setups ({sum(1 for s in out['setups'] if s['verdict_rank'] <= 1)} with a positive history), "
        f"{sent} e-mailed, {out['took_s']}s")
    return out


if __name__ == "__main__":
    import sys
    if "calibrate" in sys.argv:
        calibrate()
    elif "--preview" in sys.argv:
        o = build()
        f = sys.argv[sys.argv.index("--preview") + 1]
        m = email([s for s in o["setups"] if s.get("source") != "research (daily)"][:10], inline=True)
        Path(f).write_text('<!doctype html><meta charset="utf-8"><body style="font-family:system-ui,sans-serif;max-width:760px">' + m["html"])
        print(f"{len(o['setups'])} setups; preview {f}")
    else:
        run()
