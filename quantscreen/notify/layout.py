"""One layout for every email (user's request, 1 Dec 2026: "make the info nice and clear in bullet points and tell me what everything means").

page(title, summary, sections, terms): a title, a short summary as bullet points, a "How to read this email" key with only the terms that
email uses (GLOSSARY), then each section as a heading and bullet points, then the standing note. Every email builder uses it.
"""
from __future__ import annotations

import html

E = html.escape

GLOSSARY = {
    "R": "your risk on a trade: the distance from entry to stop. +2R = you made twice what you risked; -1R = the stop was hit.",
    "after_costs": "Trading 212's spread (and the overnight fee where it applies) is already taken off.",
    "win_rate": "how often past trades of the same rule made money. It describes the past; it is not a forecast.",
    "avg_r": "the average R per trade after costs. Above 0 = the rule made money over time; below 0 = it lost. This matters more than "
             "the win rate.",
    "verdict": "made money (proven: its 95% range is above zero) / made money but not proven / break-even / lost money / too few trades "
               "(under 30 is too few to judge).",
    "status_live": "LIVE NOW = the setup's conditions were met on the last closed 15-minute candle. ARMED / WAIT FOR TRIGGER = NOT a "
                   "trade yet: enter only if the trigger written on the card happens; if it doesn't, there is no trade.",
    "order_types": "stop order = you're in only if price moves through the entry; limit order = only if price comes back to it; "
                   "market = enter now.",
    "targets": "T1 = first target (take half off and move the stop to entry); T2 = second target for the rest.",
    "events": "scheduled releases (jobs, inflation, the Fed, earnings) that can move price fast inside the trade's window.",
    "filings": "insider = company directors buying or selling their own shares (Form 4); Congress = members' disclosed trades (filed up "
               "to 45 days late); contracts = US government awards. All dated by when they became public.",
    "backdrop": "the market around the trade: index trend, VIX (the market's fear gauge; above 20 = nervous), US 10-year yield, dollar.",
    "virtual": "a paper trade the system records automatically, with the same rules and Trading 212 costs: no money is used.",
    "closed": "trades that have finished (hit the stop, a target or the time exit). Open trades aren't counted until they close.",
    "too_few": "under 30 closed trades is too few to judge: a few wins or losses in a row mean little.",
    "testing": "TESTING = still collecting trades; ON TRACK, NOT PROVEN = 30+ trades, positive and in line with its backtest, which can still be luck; "
               "AVOID = the last 30 are below zero and worse than the backtest.",
    "vs_backtest": "whether the live (virtual) average so far is better than, in line with, or worse than the backtest's average.",
    "eur": "what the R total would be in euros at 0.5% risk a trade on a €10,000 account (€50 a trade).",
    "atr_stop": "ATR(14) = the average daily range over 14 days. A 3 × ATR stop sits three average days' moves away: a wide stop for a "
                "multi-day hold.",
    "financing": "a CFD held overnight pays a small fee every night; long holds add up (holding the index ETF as shares avoids it).",
    "unseen": "markets or years the rule was never built or tuned on (one look only): the strongest test short of live trading.",
    "trend_in_out": "IN = the tested rule holds it: a month-end closed above its 210-day average AND above its level a year ago, and the "
                    "stop hasn't been hit. OUT = it failed either test, or was stopped out and is waiting for a new signal.",
    "rotation": "each month-end, hold the 3 indices with the best 1-year return among those above their 210-day average; swap any that "
                "drop out at the next open.",
    "turn_of_month": "indices have tended to rise from the second-last trading day of a month to the third trading day of the next "
                     "(month-end pension and salary flows).",
    "turnaround_tuesday": "after a Monday that closes 1%+ down, indices have tended to bounce on Tuesday: buy at Monday's close, sell at "
                          "Tuesday's close.",
    "etf_trend": "BUY = the ETF closed the month above its 210-day average and above its level 252 days ago; SELL = a holding failed "
                 "that test; HOLD = still passing; OUT = not passing and not held.",
    "watch_only": "WATCH ONLY = shown so you can see it, not sent as a trade: its rule set hasn't made money on average in testing.",
    "checks": "each check is one condition of the rule set (e.g. a liquidity sweep, a break of structure); a full setup passes all of them.",
    "score": "the scan's 0-100 score is untested as a predictor: never read it as a chance of winning.",
    "news_impact": "high impact = a Fed decision, a jobs or inflation release, or an earnings / merger filing from a company that moves the "
                   "market; medium = smaller releases.",
    "reaction": "how far price moved 5 minutes, 15 minutes and 1 hour after the item was first seen.",
    "drift": "the news test: after a high-impact item, trade the direction of the first 15 minutes (drift) or against it (fade) until "
             "the close.",
    "proven": "proven = 100+ out-of-sample trades with the 95% range of the average result above zero after costs. Nothing has passed yet.",
    "interval": "where the true average result probably lies. If it includes zero, the edge isn't proven.",
    "paper": "nothing here is proven yet: use a demo account or log it in the journal. Evidence about strategies, not personal advice.",
}


SAMPLE_NAMES = {"international": "15 international indices (unseen)", "us_early": "US indices 1962-92 (unseen)",
                "international (as shares, no financing)": "15 international indices as shares, no financing (unseen)",
                "us_early (as shares, no financing)": "US indices 1962-92 as shares, no financing (unseen)"}


def sample_name(k: str) -> str:
    return SAMPLE_NAMES.get(k, k)


def ul(items: list) -> str:
    items = [x for x in items if x]
    if not items:
        return ""
    return "<ul style='margin:4px 0 10px 18px;padding:0'>" + "".join(f"<li style='margin:3px 0'>{x}</li>" for x in items) + "</ul>"


def key_html(terms: list) -> str:
    names = {"R": "R", "after_costs": "After costs", "win_rate": "Win rate", "avg_r": "Average result", "verdict": "Verdict",
             "status_live": "Status", "order_types": "Order types", "targets": "Targets", "events": "Events", "filings": "Filings",
             "backdrop": "Backdrop", "virtual": "Virtual trade", "closed": "Closed", "too_few": "Too few", "testing": "Status words",
             "vs_backtest": "vs backtest", "eur": "€ figure", "atr_stop": "ATR stop", "financing": "Financing", "unseen": "Unseen data",
             "trend_in_out": "IN / OUT", "rotation": "Rotation", "turn_of_month": "Turn of the month", "turnaround_tuesday": "Turnaround Tuesday",
             "etf_trend": "BUY / SELL / HOLD / OUT", "watch_only": "Watch only", "checks": "Checks", "score": "Score", "news_impact": "Impact",
             "reaction": "Reaction", "drift": "Drift / fade", "proven": "Proven", "interval": "95% range", "paper": "Paper only"}
    rows = [f"<b>{E(names.get(t, t))}</b>: {E(GLOSSARY[t])}" for t in dict.fromkeys(list(terms) + ["paper"]) if t in GLOSSARY]
    return ("<div style='background:#f3f4f6;border-radius:8px;padding:8px 12px;margin:10px 0'><div style='font-weight:700'>How to read this email</div>"
            + ul(rows) + "</div>")


def section(title: str, items: list, note: str = "") -> str:
    body = ul(items)
    if not body and not note:
        return ""
    return (f"<div style='font-weight:700;font-size:15px;margin:14px 0 2px'>{E(title)}</div>"
            + (f"<div style='font-size:13px;color:#4b5563'>{note}</div>" if note else "") + body)


def page(title: str, summary: list, sections: list, terms: list, foot: str = "") -> str:
    """sections: already-rendered HTML strings (use section()) in order."""
    return ("<div style='font-family:-apple-system,Segoe UI,Arial,sans-serif;max-width:700px;color:#111827'>"
            f"<h2 style='margin:0 0 6px'>{E(title)}</h2>"
            + (f"<div style='font-weight:700;margin-top:4px'>In short</div>{ul(summary)}" if summary else "")
            + key_html(terms) + "".join(sections)
            + (f"<p style='color:#6b7280;font-size:12px'>{foot}</p>" if foot else "")
            + "<p style='color:#6b7280;font-size:12px'>Evidence about strategies from Edge Analyst's tests, not personal financial advice. "
              "You place any real trade yourself.</p></div>")


def md_html(text: str) -> str:
    """The scheduled reports (quantscreen/routine.py) are Markdown text: headings become section titles, lists and table rows become
    bullet points (a table row reads 'header: value · header: value'), other lines become short paragraphs."""
    import re
    out, items, head = [], [], None

    def flush():
        if items:
            out.append(ul(list(items)))
            items.clear()

    def inline(t: str) -> str:
        t = E(t)
        t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
        return re.sub(r"`(.+?)`", r"<code>\1</code>", t)
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line.strip():
            flush()
            continue
        if line.lstrip().startswith("#"):
            flush()
            head = None
            out.append(f"<div style='font-weight:700;font-size:15px;margin:14px 0 2px'>{inline(line.lstrip('#').strip())}</div>")
        elif line.lstrip().startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if all(set(c) <= set("-: ") for c in cells):
                continue
            if head is None:
                head = cells
                continue
            items.append(" · ".join(f"<b>{inline(h)}</b>: {inline(c)}" if h else inline(c) for h, c in zip(head, cells) if c))
        elif re.match(r"^\s*([-*]|\d+\.)\s+", line):
            head = None
            items.append(inline(re.sub(r"^\s*([-*]|\d+\.)\s+", "", line)))
        else:
            flush()
            head = None
            out.append(f"<p style='margin:4px 0'>{inline(line)}</p>")
    flush()
    return "".join(out)
