"""Monthly shortlist (1 Jan 2027, user's call "Keep both": added beside the other e-mails, which are unchanged).

One e-mail in the first week of a month with a full paper plan for each NEW position of the rules that held up on unseen data and are
re-ranked at the month-end: the ETF trend (Invest shares) and the index rotation B3 (CFDs). Also what those rules drop, and the month's
other dated ideas. Every level, record and event comes from committed files; anything missing is said, not filled in. Nothing here is
proven: paper only, never an order. Sent once per month-end by the hourly e-mail job.
"""
from __future__ import annotations

import html

import pandas as pd

from .etf_monthly import was_sent
from .layout import page, section
from .research_mail import _deliver, _load

E = html.escape
MAX_PLANS = 10
ACCOUNT_NOTE = ("Account-level check, 2008 to November 2026 (data already seen): the ETF trend rule grew {g}% a year with a worst fall of {d}%; "
                "holding the S&P 500 grew {sg}% with {sd}%. Safer, not richer.")


def _record(r: dict, sample: str) -> str:
    ci = r.get("ci95") or [None, None]
    won = r.get("won_pct", r.get("win_pct"))
    n = r.get("net_r", r.get("avg_r"))
    rng = f", 95% range {ci[0]:+.2f} to {ci[1]:+.2f}" if ci[0] is not None else ""
    return f"{r['trades']:,} trades {str(r.get('from'))[:10]} to {str(r.get('to'))[:10]} ({sample}), won {won:.0f}%, {n:+.2f}R a trade after costs{rng}"


def events_text(symbol: str, now: pd.Timestamp, days: int = 14) -> str:
    from ..altdata.calendar import event_window
    w = event_window(symbol, now, now + pd.Timedelta(days=days), now=now)
    if w.get("source") == "none":
        return "calendar unavailable: check it yourself"
    ev = list(dict.fromkeys(f"{x['event']} ({pd.Timestamp(x['when_utc']).tz_convert('Europe/London'):%a %d %b %H:%M} UK)" for x in w["events"]))
    txt = "; ".join(ev[:6]) + (f"; and {len(ev) - 6} more" if len(ev) > 6 else "") if ev else f"none listed in the next {days} days"
    return txt + (" (calendar over a week old)" if w.get("stale") else "")


def etf_plans(et: dict, cost_pct: float) -> list:
    rows = [r for r in et["rows"] if r["action"] == "BUY"]
    for r in rows:
        r["gain"] = (r["last_close"] / r["year_ago"] - 1) * 100 if r.get("year_ago") else 0.0
    out = []
    for r in sorted(rows, key=lambda r: -r["gain"])[:MAX_PLANS]:
        dist = r["last_close"] - r["stop_if_bought_now"]
        out.append({"id": "ETF-TREND", "market": r["market"], "how": "Trading 212 Invest, real shares (not a CFD)", "close": r["last_close"], "stop": r["stop_if_bought_now"],
                    "dist": dist, "cost_r": r["last_close"] * cost_pct / 100 / dist, "cost_note": "estimate", "gain": r["gain"],
                    "trigger": f"closed {et['month_end']} above its 210-day average and above its level a year ago, for the first time since it last failed",
                    "exit": "sell at the close of the session after the first month-end that fails either test",
                    "cancel": "a fall to the stop, or a month-end below the 210-day average or below the level a year earlier"})
    return out


def rotation_changes(best: dict) -> tuple:
    """(new plans, dropped markets, kept markets) after the last month-end."""
    rot = best.get("rotation") or {}
    hold, me = rot.get("hold_cfd") or [], str(rot.get("month_end"))
    before = {x["market"] for x in best.get("open", []) if x["strategy"] == "B3" and x["fill_time"] <= me}
    return [m for m in hold if m not in before], sorted(before - set(hold)), [m for m in hold if m in before]


def rotation_plans(best: dict, markets: list) -> list:
    from ..data.costs import cost_row
    lv, out = (best.get("rotation") or {}).get("levels") or {}, []
    for m in markets:
        p = lv.get(m)
        if not p:
            continue
        c, dist = cost_row(m), p["close"] - p["stop"]
        rt = c["round_trip"] * (p["close"] / 100 if c["unit"] == "pct" else 1)
        out.append({"id": "B3", "market": m, "how": "index CFD (levels are the cash index: set the stop by distance from your fill)", "close": p["close"], "stop": p["stop"],
                    "dist": dist, "cost_r": rt / dist, "cost_note": ("published spread" if c["confirmed"] else "estimate") + ", plus the nightly CFD fee",
                    "gain": p["gain_1y"], "trigger": f"top 3 of 8 indices by 1-year return after the {best['rotation']['month_end']} close, and above its 210-day average",
                    "exit": "sell at the next open after the first month-end it drops out of the top 3",
                    "cancel": "a fall to the stop, or dropping out of the top 3 or below its 210-day average at a month-end"})
    return out


def _plan_html(p: dict, record: str, events: str, live: str) -> str:
    px = lambda v: f"{v:,.2f}"  # noqa: E731
    return section(f"{p['market']} · BUY · {p['id']} · PAPER ONLY", [
        f"<b>How</b>: {E(p['how'])}; daily bars, checked monthly, held for months",
        f"<b>Trigger</b>: {E(p['trigger'])}",
        f"<b>Entry</b>: the next market open (last close {px(p['close'])}). A later fill is not the tested trade",
        f"<b>Stop</b>: {px(p['stop'])}, which is {px(p['dist'])} ({p['dist'] / p['close'] * 100:.1f}%) below the last close. Keep that distance from your actual fill",
        f"<b>Target 1 and 2</b>: none. The rule has no targets: {E(p['exit'])}",
        f"<b>Reward to risk after costs</b>: not fixed, as there is no target. Cost is about {p['cost_r']:.2f}R a trade ({E(p['cost_note'])})",
        f"<b>Past record</b>: {E(record)}",
        f"<b>Live virtual trades</b>: {E(live)}",
        f"<b>What ends it</b>: {E(p['cancel'])}",
        f"<b>Events in the next 14 days</b>: {E(events)}"])


def build(signals: dict, best: dict, now: pd.Timestamp, account: dict | None = None, rep: dict | None = None, dated: list | None = None, events=events_text) -> dict:
    from ..data.costs import load_costs
    et = signals["etf_trend"]
    cost = load_costs()["STOCK_INVEST"]["round_trip"]
    new, dropped, kept = rotation_changes(best)
    etf, rot = etf_plans(et, cost), rotation_plans(best, new)
    n_buy, sells = sum(r["action"] == "BUY" for r in et["rows"]), [r["market"] for r in et["rows"] if r["action"] == "SELL"]
    live_b3 = next((c for c in best.get("cells", []) if c["id"] == "B3"), {})
    cell = next((c for c in (signals.get("forward") or {}).get("cells", []) if c.get("strategy") == "ETF-TREND"), {})
    n_et = int((cell.get("score") or {}).get("trades") or 0)
    few = lambda n: f"{n} closed{' (too few to judge)' if n < 30 else ''}"  # noqa: E731
    lk = (et.get("record") or {}).get("locked_years")
    recs = {"ETF-TREND": _record(lk, "out-of-sample, one look; today's ETFs only, so closed ones are missing") if lk else "untested",
            "B3": "untested"}
    b = next((v for k, v in (((rep or {}).get("results") or {}).get("B3_top3") or {}).items() if "shares" not in k), None)
    if b:
        recs["B3"] = _record(b, "11 unseen indices, one look") + ". One Mexican trade is 36% of that total, and since 2010 the 95% range includes zero"
    live = {"ETF-TREND": few(n_et), "B3": few(int(live_b3.get("closed") or 0))}
    secs = [_plan_html(p, recs[p["id"]], events("SPY" if p["id"] == "ETF-TREND" else p["market"], now), live[p["id"]]) for p in rot + etf]
    if n_buy > MAX_PLANS:
        secs.append(section("More ETF buys", [f"{n_buy - MAX_PLANS} more qualified. Shown above: the {MAX_PLANS} with the biggest 12-month gain; whether the strongest do better is untested."]))
    missing = [m for m in new if m not in {p["market"] for p in rot}]
    if missing:
        secs.append(section("No plan shown", [f"{E(', '.join(missing))}: the index rotation picked it, but its levels are missing from tonight's data."]))
    secs.append(section("What the same rules sell", [f"<b>Index rotation</b>: {E(', '.join(dropped) or 'nothing')}", f"<b>ETF trend</b>: {E(', '.join(sells) or 'nothing')}"],
                        "Only matters for paper positions you already hold."))
    secs.append(section("Still held", [f"<b>Index rotation</b>: {E(', '.join(kept) or 'none')}",
                                       f"<b>ETF trend</b>: {sum(r['action'] == 'HOLD' for r in et['rows'])} ETFs (the full list is in the monthly ETF e-mail)"]))
    if dated:
        secs.append(section("Other dated ideas from rules that held up", [
            f"<b>{E(x['strategy'])}</b> ({E(x['market'])}): in at {E(x['entry'])}, out at {E(x['exit'])}, stop {E(x['stop'])}" for x in dated]))
    summ = [f"<b>{len(rot) + len(etf)}</b> new paper plans: {E(', '.join(p['market'] for p in rot + etf) or 'none this month, which is a valid answer')}.",
            "These rules held up on data they weren't built on. None is proven, and none is ready for real money."]
    if account:
        a, s = account["rules"]["ETF-TREND"]["eras"]["all"], account["results"]["SPY"]["all"]
        summ.append(ACCOUNT_NOTE.format(g=a["growth_pct_yr"], d=abs(a["max_drawdown_pct"]), sg=s["growth_pct_yr"], sd=abs(s["max_drawdown_pct"])))
    me = pd.Timestamp(et["month_end"])
    body = page(f"Monthly shortlist after the {me:%d %B} close", summ, secs, ["R", "after_costs", "win_rate", "avg_r", "atr_stop", "interval", "too_few", "financing", "events"])
    return {"subject": f"Monthly shortlist: {len(rot) + len(etf)} new paper plans after {me:%b %Y}", "html": body, "images": []}


def maybe_send(now: pd.Timestamp | None = None, force: bool = False, preview: str | None = None, log=print) -> bool:
    from ..book.live import cached_signals
    now = now or pd.Timestamp.now(tz="Europe/London")
    signals, best = cached_signals(), _load("best_forward.json")
    et, rot = signals.get("etf_trend") or {}, best.get("rotation") or {}
    if not et.get("rows") or not rot.get("hold_cfd"):
        log("shortlist: signals missing, nothing sent")
        return False
    me = pd.Timestamp(et["month_end"])
    key = f"shortlist:{me:%Y-%m}"
    last = (now.tz_localize(None).normalize().replace(day=1) - pd.Timedelta(days=1))
    fresh = f"{me:%Y-%m}" == f"{last:%Y-%m}" == str(rot["month_end"])[:7] and rot.get("levels") and not signals.get("stale")
    if not (force or preview) and (now.day > 7 or not fresh or was_sent(key)):
        log(f"shortlist: nothing due (ETF month-end {me.date()}, rotation {rot['month_end']}{'' if rot.get('levels') else ', levels not built yet'})")
        return False
    from ..book.trading_report import positions
    dated = [x for x in positions(signals, now.tz_localize(None).normalize())[1] if "re-ranked" not in x["entry"]]
    mail = build(signals, best, now, _load("account_level.json"), _load("replicate_b3.json"), dated)
    return _deliver(mail, key, preview, log)
