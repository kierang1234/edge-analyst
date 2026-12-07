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


def chart_png(card: dict, bars: list, z: dict, title: str, ov: dict | None = None) -> bytes:
    """bars and z must be the same list the zones were detected on (zone indexes point into it).
    ov is confluence.evaluate's overlay: Stochastic RSI and order-flow panels, IFVG, equilibrium, SMT, the sweep and the draw."""
    first = max(0, len(bars) - SHOW)
    view = bars[first:]
    x_of = lambda i: i - first
    panels = 4 if ov else 2
    axes = plt.subplots(panels, 1, figsize=(9.5, 7.4 if ov else 5.4), dpi=110, sharex=True,
                        gridspec_kw={"height_ratios": [6, 1, 1.3, 1] if ov else [5, 1], "hspace": 0.04})[1]
    fig = axes[0].figure
    ax, vol, bottom = axes[0], axes[1], axes[-1]
    fig.patch.set_facecolor(BG)
    for a in axes:
        a.set_facecolor(BG)
        a.tick_params(colors=FG, labelsize=8)
        a.grid(color=GRID, linewidth=0.5)
        for s in a.spines.values():
            s.set_color(GRID)
    right = len(view) + 13
    plan = card.get("plan") or {}
    levels = [(plan.get("entry"), "#2f7ef5", "Entry"), (plan.get("stop"), DOWN, "Stop"),
              (plan.get("tp1"), "#22c55e", "TP1"), (plan.get("tp2"), "#22c55e", "TP2")]
    live = plan.get("live")
    ys = [b["h"] for b in view] + [b["l"] for b in view] + [p for p, _, _ in levels if p] + ([live] if live is not None else [])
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
        if x < 0 or (ov and m["kind"] == "Sweep"):  # the overlay labels the sweep that matters
            continue
        low = m["side"] == "bull"
        y = view[x]["l"] if low else view[x]["h"]
        color = "#22c55e" if low else "#f87171"
        ax.annotate(m["kind"], (x, y), xytext=(0, -16 if low else 12), textcoords="offset points", color=color, fontsize=7, ha="center", fontweight="bold",
                    arrowprops={"arrowstyle": "-", "color": color, "linewidth": 0.6}, zorder=7)
    e_, s_ = plan.get("entry"), plan.get("stop")
    t_ = plan.get("tp2") or plan.get("tp1")
    if e_ and s_:  # the trade drawn as boxes right of the last candle: red = what you risk (1R), green = what the targets pay
        x0 = len(view) - 0.5
        ax.add_patch(Rectangle((x0, min(e_, s_)), right - x0, abs(e_ - s_), facecolor=DOWN, alpha=0.18, edgecolor="none", zorder=1))
        ax.text(x0 + 0.5, (e_ + s_) / 2, "risk 1R", color=DOWN, fontsize=7, va="center", zorder=6, fontweight="bold")
        if t_:
            ax.add_patch(Rectangle((x0, min(e_, t_)), right - x0, abs(t_ - e_), facecolor="#22c55e", alpha=0.14, edgecolor="none", zorder=1))
            if plan.get("reward_label"):
                ax.text(x0 + 0.5, (e_ + t_) / 2, plan["reward_label"], color="#22c55e", fontsize=7, va="center", zorder=6, fontweight="bold")
    for p, color, name in levels:
        if p:
            ax.axhline(p, color=color, linewidth=1.3, zorder=5)
            ax.text(right, p, f" {name} {p:,.2f}", color=BG, fontsize=7.5, va="center", ha="left", fontweight="bold",
                    bbox={"facecolor": color, "edgecolor": "none", "pad": 1.5}, zorder=8)
    if live is not None:  # the price at sending time, after the last completed bar: shown, never used in the checks
        ax.axhline(live, color="#f8fafc", linewidth=1, linestyle=(0, (4, 3)), zorder=5)
        ax.text(right, live, f" Live {live:,.2f} {plan.get('live_at', '')}", color=BG, fontsize=7.5, va="center", ha="left", fontweight="bold",
                bbox={"facecolor": "#f8fafc", "edgecolor": "none", "pad": 1.5}, zorder=8)
    if ov:
        _overlay(ov, axes, x_of, view, first, right, zone)
    ax.set_xlim(-1, right)
    ax.set_ylim(min(ys) - span * 0.06, max(ys) + span * 0.06)
    ax.yaxis.tick_left()
    ax.legend(loc="upper left", fontsize=7, facecolor=BG, edgecolor=GRID, labelcolor=FG, ncol=4)
    ax.set_title(title, color=FG, fontsize=10.5, loc="left", fontweight="bold")
    vol.set_yticks([])
    step = max(1, len(view) // 7)
    ticks = list(range(0, len(view), step))
    bottom.set_xticks(ticks)
    bottom.set_xticklabels([datetime.fromtimestamp(view[i]["t"], timezone.utc).strftime("%d %b %H:%M") for i in ticks], fontsize=7)
    fig.subplots_adjust(left=0.07, right=0.86, top=0.95 if ov else 0.93, bottom=0.05 if ov else 0.07)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", facecolor=BG)
    plt.close(fig)
    return buf.getvalue()


def _overlay(ov: dict, axes, x_of, view: list, first: int, right: int, zone) -> None:
    ax, vol, st, fl = axes
    for g in ov["ifvg"]:
        if g.get("i", 0) >= first:
            zone(g, "#fb923c", "IFVG")
    z = ov.get("zone")
    if z:
        ax.text(right - 1, (z["top"] + z["bot"]) / 2, f"Entry zone ({z['kind']})", color="#7dd3fc", fontsize=7.5, ha="right", va="center", fontweight="bold", zorder=9)
    ax.axhline(ov["eq"], color="#e5e7eb", linewidth=0.9, linestyle="--", zorder=2)
    ax.text(0, ov["eq"], "Equilibrium", color="#e5e7eb", fontsize=7, va="bottom", zorder=6)
    if ov.get("draw") is not None:
        ax.annotate("Draw on liquidity", (right - 5, ov["draw"]), xytext=(right - 18, ov["draw"]), color="#fbbf24", fontsize=8, fontweight="bold", va="center",
                    arrowprops={"arrowstyle": "->", "color": "#fbbf24"}, zorder=9)
    s = ov.get("sweep")
    if s and x_of(s["i"]) >= 0:
        x = x_of(s["i"])
        ax.plot([max(0, x - 12), x + 1], [s["p"], s["p"]], color="#f472b6", linewidth=1.4, zorder=6)
        ax.annotate("Liquidity sweep", (x, s["p"]), xytext=(0, -24 if s["side"] == "bull" else 22), textcoords="offset points", color="#f472b6", fontsize=8, ha="center", fontweight="bold",
                    arrowprops={"arrowstyle": "->", "color": "#f472b6"}, zorder=9)
        vol.bar(x, view[x].get("v") or 0, width=0.9, color="#f472b6")
        vol.text(x, (view[x].get("v") or 0), "Sweep volume", color="#f472b6", fontsize=6.5, ha="center", va="top")
    m = ov.get("smt")
    if m and x_of(m["i1"]) >= 0:
        ax.plot([x_of(m["i1"]), x_of(m["i2"])], [m["p1"], m["p2"]], color="#a3e635", linewidth=1.4, zorder=7)
        ax.text(x_of(m["i2"]), m["p2"], f" SMT vs {ov.get('partner')}", color="#a3e635", fontsize=8, fontweight="bold", zorder=9)
    xs = range(len(view))
    k, d = (series[first:] for series in ov["stoch"])
    st.plot(xs, [float("nan") if v is None else v for v in k], color="#4aa3ff", linewidth=1)
    st.plot(xs, [float("nan") if v is None else v for v in d], color="#f5a623", linewidth=1)
    st.axhline(80, color=DOWN, linewidth=0.6, linestyle=":")
    st.axhline(20, color=UP, linewidth=0.6, linestyle=":")
    st.set_ylim(-5, 105)
    st.set_yticks([20, 80])
    st.text(0.5, 92, "Stochastic RSI", color=FG, fontsize=7)
    dl = ov["delta"][first:]
    fl.bar(xs, dl, width=0.7, color=[UP if v >= 0 else DOWN for v in dl], alpha=0.8)
    fl.set_yticks([])
    fl.text(0.01, 0.8, "Order flow (estimated from bars)", color=FG, fontsize=7, transform=fl.transAxes)
