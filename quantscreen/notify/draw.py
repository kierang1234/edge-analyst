"""Draw a setup as a PNG: candles, EMAs, VWAP, volume, order blocks, FVGs, liquidity, sweeps, entry, stop, targets."""
from __future__ import annotations

import io
from datetime import datetime, timezone

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

SHOW = 90
BG, FG, GRID = "#131722", "#d1d4dc", "#2a2e39"
UP, DOWN = "#26a69a", "#ef5350"


def chart_png(card: dict, bars: list, z: dict, title: str) -> bytes:
    """bars and z must be the same list the zones were detected on (zone indexes point into it)."""
    first = max(0, len(bars) - SHOW)
    view = bars[first:]
    x_of = lambda i: i - first
    fig, (ax, vol) = plt.subplots(2, 1, figsize=(9.5, 5.4), dpi=110, sharex=True, gridspec_kw={"height_ratios": [5, 1], "hspace": 0.03})
    fig.patch.set_facecolor(BG)
    for a in (ax, vol):
        a.set_facecolor(BG)
        a.tick_params(colors=FG, labelsize=8)
        a.grid(color=GRID, linewidth=0.5)
        for s in a.spines.values():
            s.set_color(GRID)
    right = len(view) + 13
    plan = card.get("plan") or {}
    levels = [(plan.get("entry"), "#2f7ef5", "Entry"), (plan.get("stop"), DOWN, "Stop"),
              (plan.get("tp1"), "#22c55e", "TP1"), (plan.get("tp2"), "#22c55e", "TP2")]
    ys = [b["h"] for b in view] + [b["l"] for b in view] + [p for p, _, _ in levels if p]
    span = max(ys) - min(ys) or 1

    def zone(g, color, label):
        x0 = max(0, x_of(g["i"]))
        ax.add_patch(Rectangle((x0, g["bot"]), right - x0, g["top"] - g["bot"], facecolor=color, alpha=0.2, edgecolor=color, linewidth=0.6, zorder=1))
        ax.text(x0 + 0.3, g["top"], label, color=color, fontsize=7, va="bottom", zorder=6)
    for g in z["ob"]:
        zone(g, "#2962ff" if g["side"] == "bull" else "#f23645", "Bullish OB" if g["side"] == "bull" else "Bearish OB")
    for g in z["fvg"]:
        zone(g, "#14b8a6" if g["side"] == "bull" else "#c084fc", "FVG")
    for x, b in enumerate(view):
        c = UP if b["c"] >= b["o"] else DOWN
        ax.plot([x, x], [b["l"], b["h"]], color=c, linewidth=0.8, zorder=3)
        ax.add_patch(Rectangle((x - 0.32, min(b["o"], b["c"])), 0.64, max(abs(b["c"] - b["o"]), span * 0.0008), color=c, zorder=4))
        if b.get("v"):
            vol.bar(x, b["v"], width=0.7, color=c, alpha=0.6)
    xs = range(len(view))
    for key, color, name in (("e8", "#f5d76e", "EMA 8"), ("e21", "#4aa3ff", "EMA 21"), ("e50", "#c58cff", "EMA 50")):
        if view[0].get(key) is not None:
            ax.plot(xs, [b[key] for b in view], color=color, linewidth=1, label=name, zorder=5)
    if card.get("vwap"):
        ax.axhline(card["vwap"], color="#f5a623", linewidth=1, linestyle=":", label="VWAP", zorder=2)
    for l in z["liq"]:
        ax.plot([len(view) - 22, right], [l["p"], l["p"]], color="#fbbf24", linewidth=0.8, linestyle=(0, (1, 2)), zorder=2)
        ax.text(len(view) - 22, l["p"], ("Equal " if l["equal"] else "") + ("highs" if l["side"] == "buy" else "lows"), color="#fbbf24", fontsize=7, va="bottom")
    for m in z["marks"]:
        x = x_of(m["i"])
        if x < 0:
            continue
        low = m["side"] == "bull"
        y = view[x]["l"] if low else view[x]["h"]
        color = "#22c55e" if low else "#f87171"
        ax.annotate(m["kind"], (x, y), xytext=(0, -16 if low else 12), textcoords="offset points", color=color, fontsize=7, ha="center", fontweight="bold",
                    arrowprops={"arrowstyle": "-", "color": color, "linewidth": 0.6}, zorder=7)
    for p, color, name in levels:
        if p:
            ax.axhline(p, color=color, linewidth=1.3, zorder=5)
            ax.text(right, p, f" {name} {p:,.2f}", color=BG, fontsize=7.5, va="center", ha="left", fontweight="bold",
                    bbox={"facecolor": color, "edgecolor": "none", "pad": 1.5}, zorder=8)
    ax.set_xlim(-1, right)
    ax.set_ylim(min(ys) - span * 0.06, max(ys) + span * 0.06)
    ax.yaxis.tick_left()
    ax.legend(loc="upper left", fontsize=7, facecolor=BG, edgecolor=GRID, labelcolor=FG, ncol=4)
    ax.set_title(title, color=FG, fontsize=10.5, loc="left", fontweight="bold")
    vol.set_yticks([])
    step = max(1, len(view) // 7)
    ticks = list(range(0, len(view), step))
    vol.set_xticks(ticks)
    vol.set_xticklabels([datetime.fromtimestamp(view[i]["t"], timezone.utc).strftime("%d %b %H:%M") for i in ticks], fontsize=7)
    fig.subplots_adjust(left=0.07, right=0.86, top=0.93, bottom=0.07)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", facecolor=BG)
    plt.close(fig)
    return buf.getvalue()
