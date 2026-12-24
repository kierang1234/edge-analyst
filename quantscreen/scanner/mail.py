"""The scanner's emails: WATCH, ENTRY and CANCELLED, with a marked chart. Paper test only; past results always shown, never a probability."""
from __future__ import annotations

import io
from html import escape

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

from ..notify.draw import BG, DOWN, FG, GRID, UP  # noqa: E402
from . import patterns as P  # noqa: E402
from .setups import CATEGORIES  # noqa: E402

DUB = "Europe/Dublin"
NAMES = {"US100": ("US Tech 100", "QQQ fund"), "GOLD": ("Gold", "GLD fund"), "OIL": ("Crude oil", "USO fund")}
STRATEGY = {"sweep": "Liquidity sweep, then break of structure", "smt": "SMT divergence, then break of structure", "power_of_3": "Power of 3"}
PARTNER = {"US100": "US 500", "GOLD": "silver", "OIL": "Brent oil"}
BLUE, ORANGE, GREEN = "#4aa3ff", "#fbbf24", "#22c55e"


def dub(t, fmt="%H:%M") -> str:
    return pd.Timestamp(t).tz_convert(DUB).strftime(fmt)


def agree_text(a: dict) -> tuple:
    """(what lined up, what argues against), in plain words."""
    p, up = a["payload"], a["side"] > 0
    w = "up" if up else "down"
    tf_up = "1h" if a["tf"] == "15m" else "4h"
    yes = {"trend": f"The {tf_up} trend points {w}", "sweep": f"A {'low' if up else 'high'} was swept, then price closed back inside",
           "structure and zone": f"Structure broke {w} with a strong move, leaving {'an FVG' if p['zone'] == 'FVG' else 'an order block'}",
           "momentum": f"RSI is {'above' if up else 'below'} 50 and {'rising' if up else 'falling'}", "volume": "Volume on the break was at least 1.5x normal for that time of day",
           "SMT": f"SMT divergence with {PARTNER.get(a['market'], 'its partner')}"}
    no = {"trend": f"The {tf_up} trend points the other way" if p["trend"] < 0 else f"No clear {tf_up} trend yet", "sweep": "No liquidity sweep before it",
          "momentum": "RSI doesn't agree", "volume": "Volume on the break was not unusual", "SMT": f"No SMT divergence with {PARTNER.get(a['market'], 'its partner')}"}
    return [yes[c] for c in CATEGORIES if c in p["categories"]], [no[c] for c in CATEGORIES if c not in p["categories"]]


def past_text(a: dict, rec: dict) -> list:
    """Past results lines, always with the sample size."""
    p, rs, t = a["payload"], rec["records"], rec["alerts_test"]
    out = []
    for key, name in ((p["group"], "Closest past setups (same strategy, market type, timeframe, trend and time of day)"), (p["parent"], "Same strategy, market type and timeframe")):
        r = (rs.get(key) or {}).get("all") or {"n": 0}
        few = "" if r["n"] >= 100 else " <b>Limited data.</b>"
        out.append(f"{name}: " + (f"{r['avg_r']:+.2f}R on average over {r['n']} trades, {r['win']:.0%} won.{few}" if r["n"] else f"none.{few}"))
    out.append(f"All alerts these rules would have sent in {t['period']}: <b>{t['avg_r']:+.2f}R on average over {t['n']} alerts, {t['win']:.0%} won.</b> No strategy passed the test.")
    return out


def chart(a: dict, d15: pd.DataFrame, price: float | None = None) -> bytes:
    """The setup's own candles with the sweep, break, zone, entry, stop and target marked. Times are Dublin."""
    p, mk = a["payload"], a["payload"]["marks"]
    d = d15 if a["tf"] == "15m" else P.closed_hourly(d15)
    at = lambda iso: int(d.index.searchsorted(pd.Timestamp(iso)))
    pts = [at(mk["zone"][0]), at(mk["bos"][0])] + [at(mk[k][0]) for k in ("sweep", "smt", "range") if k in mk]
    first = max(0, min(min(pts) - 6, len(d) - 40))
    first = max(first, len(d) - 110)
    v = d.iloc[first:]
    n, x = len(v), lambda iso: max(at(iso) - first, 0)
    right = n + max(9, n // 5)
    fig, ax = plt.subplots(figsize=(9.5, 5.4), dpi=110)
    fig.patch.set_facecolor(BG)
    ax.set_facecolor(BG)
    for i, (o, h, l, c) in enumerate(zip(v["Open"], v["High"], v["Low"], v["Close"])):
        col = UP if c >= o else DOWN
        ax.plot([i, i], [l, h], color=col, lw=.9, zorder=3)
        ax.add_patch(Rectangle((i - .32, min(o, c)), .64, max(abs(c - o), (h - l) * .02), color=col, zorder=4))
    side, note = a["side"], {"fontsize": 8.5, "color": FG, "zorder": 9, "bbox": {"facecolor": BG, "edgecolor": "none", "alpha": .75, "pad": 1}}

    def say(text, i, y, up):
        ax.annotate(text, (i, y), xytext=(0, 20 if up else -20), textcoords="offset points", ha="center", va="bottom" if up else "top",
                    arrowprops={"arrowstyle": "-", "color": FG, "lw": .8}, **note)
    zx = x(mk["zone"][0])
    ax.add_patch(Rectangle((zx - .5, mk["zone"][1]), right - zx, mk["zone"][2] - mk["zone"][1], facecolor=BLUE, alpha=.2, edgecolor=BLUE, lw=.8, zorder=1))
    ax.text(n + .3, mk["zone"][2], p["zone"], va="bottom", ha="left", **note)
    b0, b1 = x(mk["bos"][0]), x(mk["bos"][2])
    ax.plot([b0, b1], [mk["bos"][1]] * 2, color=ORANGE, lw=1.6, zorder=5)
    say("BOS", b1, v["High"].iloc[b1] if side > 0 else v["Low"].iloc[b1], side > 0)
    if "range" in mk:
        r0, r1 = x(mk["range"][0]), x(mk["range"][1])
        ax.add_patch(Rectangle((r0 - .5, mk["range"][2]), r1 - r0 + 1, mk["range"][3] - mk["range"][2], facecolor=FG, alpha=.12, edgecolor=FG, lw=.8, zorder=1))
        say("range", (r0 + r1) / 2, mk["range"][3] if side > 0 else mk["range"][2], side > 0)
    if "sweep" in mk:
        i, ext, lv, name = x(mk["sweep"][0]), *mk["sweep"][1:]
        if lv is not None:
            ax.plot([max(i - 14, 0), i + 1], [lv, lv], color=ORANGE, lw=1.6, ls=(0, (4, 2)), zorder=5)
        say("false break" if lv is None else f"sweep of {name}", min(max(i, n * .12), right), ext, side < 0)
    if "smt" in mk:
        i, j = x(mk["smt"][0]), x(mk["smt"][2])
        ax.plot([i, j], [mk["smt"][1], mk["smt"][3]], color=ORANGE, lw=1.6, marker="o", ms=6, zorder=6)
        say(f"SMT: {PARTNER.get(a['market'])} didn't follow", j, mk["smt"][3], side < 0)
    e, s, t = p["entry"], p["stop"], p["target"]
    ax.add_patch(Rectangle((n - .5, min(e, s)), right - n, abs(e - s), facecolor=DOWN, alpha=.2, edgecolor="none", zorder=1))
    ax.add_patch(Rectangle((n - .5, min(e, t)), right - n, abs(t - e), facecolor=GREEN, alpha=.15, edgecolor="none", zorder=1))
    rows = [(e, BLUE, "Entry"), (s, DOWN, "Stop"), (t, GREEN, "Target")] + ([(price, "#f8fafc", "Price now")] if price else [])
    lo, hi = min(v["Low"].min(), *(r[0] for r in rows)), max(v["High"].max(), *(r[0] for r in rows))
    pad = (hi - lo) * .12
    ax.set_ylim(lo - pad, hi + pad)
    ys, gap = {}, (hi - lo) * .055                                # keep the right-hand labels apart
    prev = None
    for y, _, name in sorted(rows):
        ys[name] = y if prev is None else max(y, prev + gap)
        prev = ys[name]
    for y, col, name in rows:
        ax.axhline(y, color=col, lw=1.2, ls="-" if name != "Price now" else (0, (4, 3)), zorder=2)
        ax.annotate(f" {name} {y:,.2f}", (right, y), xytext=(right + .2, ys[name]), textcoords="data", color=BG, fontsize=8.5, va="center", ha="left", fontweight="bold",
                    bbox={"facecolor": col, "edgecolor": "none", "pad": 1.6}, zorder=10, annotation_clip=False)
    ax.set_xlim(-1, right)
    step = max(1, n // 6)
    ax.set_xticks(list(range(0, n, step)), [v.index[i].tz_convert(DUB).strftime("%d %b\n%H:%M") for i in range(0, n, step)])
    ax.tick_params(colors=FG, labelsize=8, length=0)
    ax.grid(color=GRID, lw=.5)
    for sp in ax.spines.values():
        sp.set_visible(False)
    name, fund = NAMES.get(a["market"], (a["market"], ""))
    ax.set_title(f"{name} ({fund}), {a['tf']} candles, Dublin time", color=FG, fontsize=10.5, loc="left", fontweight="bold")
    fig.subplots_adjust(left=.07, right=.85, top=.93, bottom=.1)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", facecolor=BG)
    plt.close(fig)
    return buf.getvalue()


def _buttons(links: dict | None) -> str:
    if not links:
        return ""
    b = "display:inline-block;padding:12px 26px;margin:0 10px 6px 0;border:1px solid #d1d4dc;color:#d1d4dc;text-decoration:none;font-weight:bold"
    return (f"<p style='margin:14px 0 4px'><a href='{escape(links['take'], quote=True)}' style='{b}'>Take</a><a href='{escape(links['skip'], quote=True)}' style='{b}'>Skip</a></p>"
            "<p style='margin:0 0 14px;font-size:13px;color:#9aa0ab'>These only record your choice, with a reason if you like. They never place a trade. The result is tracked either way.</p>")


def build(kind: str, a: dict, rec: dict, png: bytes | None = None, price: float | None = None, ratio: float | None = None, links: dict | None = None) -> dict:
    """An email for notify.emails.send. ratio: Trading 212 level / fund price, approximate.
    links: the Take / Skip pages (choices.links)."""
    p, long = a["payload"], a["side"] > 0
    name, fund = NAMES.get(a["market"], (a["market"], "fund"))
    way = "BUY idea" if long else "SELL idea"
    pct = lambda x: f"{abs(x - p['entry']) / p['entry']:.2%}"
    head = {"WATCH": f"A setup is forming. Nothing to do unless price comes {'down' if long else 'up'} to the entry before {dub(p['expires_utc'])}.",
            "ENTRY": f"Price reached the entry at {dub(a['entry_utc'] or a['watch_utc'])}." + (f" It's now {price:,.2f}." if price else ""),
            "CANCELLED": f"This setup is off: {a['reason']}. Ignore the earlier WATCH email."}[kind]
    label = "PAPER TEST"
    td = "padding:6px 10px;border-bottom:1px solid #2a2e39;text-align:left"
    rows = ""
    for t, y, extra in (("Entry", p["entry"], "limit price"), ("Stop", p["stop"], f"{pct(p['stop'])} {'below' if long else 'above'} the entry"),
                        ("Target", p["target"], f"{pct(p['target'])} {'above' if long else 'below'} the entry")):
        t212 = f"<td style='{td}'>about {y * ratio:,.1f}</td>" if ratio else ""
        rows += f"<tr><td style='{td}'><b>{t}</b></td><td style='{td}'>{y:,.2f}</td>{t212}<td style='{td}'>{extra}</td></tr>"
    ul = lambda xs: "<ul style='margin:4px 0 12px;padding-left:20px'>" + "".join(f"<li>{x}</li>" for x in xs) + "</ul>"
    yes, no = agree_text(a)
    html = [f"<div style='background:#131722;color:#d1d4dc;font:15px/1.5 -apple-system,Segoe UI,Arial,sans-serif;padding:18px;max-width:760px'>",
            f"<div style='background:#fbbf24;color:#131722;padding:8px 12px;font-weight:bold'>{label}: these alert rules lost money in testing. Not a trade call. Demo only.</div>",
            f"<h2 style='margin:14px 0 4px'>{kind}: {escape(name)}, {way}</h2><p style='margin:0 0 10px'>{escape(head)}</p>"]
    if kind != "CANCELLED":
        r = p["r_after_cost"]
        t212_head = f"<th style='{td}'>Trading 212</th>" if ratio else ""
        html += [f"<table style='border-collapse:collapse;width:100%'><tr><th style='{td}'></th><th style='{td}'>{escape(fund)}</th>{t212_head}<th style='{td}'></th></tr>{rows}</table>",
                 f"<p><b>Reward: {r:.1f}R after spread</b>, if filled at the entry. Expires {dub(p['expires_utc'])} Dublin time. "
                 + ("Closed by the end of the New York session." if a["tf"] == "15m" else "Held up to 5 sessions.") + "</p>",
                 f"<p style='border-left:3px solid #fbbf24;padding-left:10px'><b>Check the price on Trading 212 first.</b> These levels come from the {escape(fund)}, "
                 "so Trading 212's price will differ. " + ("Its levels above are approximate: use" if ratio else "Use") + " the % distances from its own price.</p>",
                 _buttons(links),
                 "<img src='cid:setup' style='width:100%;max-width:740px' alt='Chart of the setup'>" if png else "",
                 f"<h3 style='margin:14px 0 2px'>Type {a['rule']}: {'past data' if a['rule'] == 'A' else 'confluence'}</h3><p style='margin:0'>{escape(STRATEGY[a['strategy']])}, {a['tf']} candles. {escape(p['why'])}.</p>",
                 "<h3 style='margin:14px 0 2px'>What lined up</h3>", ul(yes), "<h3 style='margin:0 0 2px'>What argues against it</h3>",
                 ul(["Taken together, these alert rules lost money in testing, and no strategy passed (below)"] + no), "<h3 style='margin:0 0 2px'>Past results, after costs</h3>", ul(past_text(a, rec)),
                 "<p style='font-size:13px;color:#9aa0ab'>R = profit or loss divided by the amount risked at the stop. Past results come from the 2016 to 2026 backtest of the same rules, "
                 "with a 2-minute delay after the entry alert. Candles arrive 15 minutes after they close. Volume is the US fund's, not Trading 212's.</p>"]
    html.append("</div>")
    subject = f"[{label}] {kind}: {name} {way}, {a['tf']}"
    push = False if kind == "CANCELLED" else {"title": f"{label} · {kind}: {name} {way}", "tag": f"scan:{kind}:{a['id']}"[:64],
                                             "body": f"Entry {p['entry']:,.2f}, stop {p['stop']:,.2f}, target {p['target']:,.2f} ({fund}). These rules lost money in testing: demo only."}
    return {"subject": subject, "html": "".join(html), "images": [("setup", png)] if png and kind != "CANCELLED" else [], "push": push}
