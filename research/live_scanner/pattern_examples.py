"""Real past examples of each scanner pattern, chosen at random (fixed seed, not hand-picked), for checking by eye.
python -m research.live_scanner.pattern_examples -> docs/scanner_examples/*.png. 15m regular-session candles; times are Dublin."""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from quantscreen.data.store import BarStore  # noqa: E402
from quantscreen.scanner import patterns as P  # noqa: E402

OUT = Path(__file__).resolve().parents[2] / "docs" / "scanner_examples"
INK, INK2, GREY, BLUE, ORANGE = "#191919", "#666666", "#b5b5b5", "#257de0", "#f47230"
MARKETS = {"US Tech 100 (QQQ)": ("QQQ", "SPY"), "Gold (GLD)": ("GLD", "SLV"), "Crude oil (USO)": ("USO", "BNO")}
WHITE = {"facecolor": "white", "edgecolor": "none", "alpha": .85, "pad": 1}


def candles(ax, p, a, b):
    for x in range(a, b):
        up = p.c[x] >= p.o[x]
        ax.plot([x, x], [p.l[x], p.h[x]], color=INK2, lw=.8, zorder=2)
        ax.add_patch(plt.Rectangle((x - .32, min(p.o[x], p.c[x])), .64, max(abs(p.c[x] - p.o[x]), (p.h[x] - p.l[x]) * .02), facecolor="white" if up else INK2,
                                   edgecolor=INK2, lw=.8, zorder=3))
    ax.set_xlim(a - 1, b)
    lo, hi = p.l[a:b].min(), p.h[a:b].max()
    ax.set_ylim(lo - (hi - lo) * .2, hi + (hi - lo) * .2)
    t = p.idx.tz_convert("Europe/Dublin")
    ny = p.idx.tz_convert("America/New_York").normalize()
    for x in range(a + 1, b):
        if ny[x] != ny[x - 1]:
            ax.axvline(x - .5, color=GREY, lw=.8, ls=":", zorder=1)
    ticks = list(range(a, b, max((b - a) // 4, 1)))
    ax.set_xticks(ticks, [t[x].strftime("%d %b\n%H:%M") for x in ticks])
    ax.tick_params(colors=INK2, labelsize=8, length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.grid(axis="y", color="#efefef", lw=.8, zorder=0)


def say(ax, text, x, y, up):
    """A label joined to its point, kept off the candles."""
    ax.annotate(text, (x, y), xytext=(0, 20 if up else -20), textcoords="offset points", ha="center", va="bottom" if up else "top", fontsize=8.5, color=INK,
                bbox=WHITE, zorder=6, arrowprops={"arrowstyle": "-", "color": INK2, "lw": .8})


def zone(ax, z, end, text, color=BLUE):
    ax.add_patch(plt.Rectangle((z.src - .5, z.bot), end - z.src + .5, z.top - z.bot, facecolor=color, alpha=.22, edgecolor=color, lw=1, zorder=1))
    ax.text(end + .2, (z.top + z.bot) / 2, text, fontsize=8.5, color=INK, va="center", ha="left", bbox=WHITE, zorder=6, clip_on=False)


def line(ax, a, b, y, text):
    ax.plot([a, b], [y, y], color=ORANGE, lw=2, zorder=4)
    ax.annotate(text, (a, y), xytext=(0, 4), textcoords="offset points", fontsize=8.5, color=INK, bbox=WHITE, zorder=6)


def sheet(name, title, sub, panels):
    fig, axes = plt.subplots(2, 2, figsize=(12.5, 8.6), dpi=110)
    for ax, (label, draw) in zip(axes.flat, panels):
        draw(ax)
        ax.set_title(label, fontsize=10, color=INK, loc="left")
    for ax in axes.flat[len(panels):]:
        ax.axis("off")
    fig.suptitle(title, x=.012, y=.985, ha="left", fontsize=14, color=INK, weight="bold")
    fig.text(.012, .945, sub, fontsize=9.5, color=INK2, va="top")
    fig.tight_layout(rect=(0, 0, .985, .92), h_pad=2, w_pad=3)
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / f"{name}.png", facecolor="white")
    plt.close(fig)


def main(seed=24):
    rules, st, rng = P.load_rules(), BarStore(), np.random.default_rng(seed)
    data, q = {}, {}
    for m, (s, other) in MARKETS.items():
        d, e = (P.regular(st.load(x, "15m", "alpaca")) for x in (s, other))
        data[m] = P.analyse(d, "15m", rules, e)
        q[m] = P._frame(e, "15m", rules)
    ms = list(data)

    def pick(kind, ok=lambda p, x: True, known=lambda x: x.known, k=4):
        out = []
        for n in range(k):
            m = ms[n % 3]
            p = data[m]
            xs = [x for x in getattr(p, kind) if 40 < known(x) < len(p.c) - 40 and ok(p, x)]
            out.append((m, p, xs[int(rng.integers(len(xs)))]))
        return out
    when = lambda p, i: p.idx[i].tz_convert("Europe/Dublin").strftime("%d %b %Y")

    # FVG: one of each state, as it stood 12 candles after it formed
    panels = []
    for n, state in enumerate(("open", "partly filled", "filled", "invalidated")):
        m = ms[n % 3]
        p = data[m]
        xs = [z for z in p.fvgs if 40 < z.born < len(p.c) - 40 and P.fvg_state(z, z.born + 12, p.h, p.l) == state]
        z = xs[int(rng.integers(len(xs)))]

        def draw(ax, p=p, z=z):
            candles(ax, p, z.src - 8, z.born + 13)
            zone(ax, z, z.born + 12, "FVG")
        panels.append((f"{state.capitalize()}: {'bullish' if z.side > 0 else 'bearish'}, {m}, {when(p, z.born)}", draw))
    sheet("fvg", "Fair value gap (FVG)", "The gap between candle 1 and candle 3, at least 0.15 ATR. Each state is shown 12 candles after the gap formed.", panels)

    panels = []
    for m, p, s in pick("sweeps"):
        def draw(ax, p=p, s=s):
            a = max(s.pierce - 22, 0)
            candles(ax, p, a, s.known + 9)
            line(ax, a, s.known, s.price, " + ".join(s.names))
            x = s.pierce + int(np.argmin(p.l[s.pierce:s.known + 1]) if s.side > 0 else np.argmax(p.h[s.pierce:s.known + 1]))
            say(ax, "sweep", x, s.extreme, s.side < 0)
        panels.append((f"{'Low swept (bullish)' if s.side > 0 else 'High swept (bearish)'}, {m}, {when(p, s.known)}", draw))
    sheet("sweep", "Liquidity sweep", "Price goes at least 0.05 ATR beyond the level (orange), then closes back inside within 3 candles.", panels)

    panels = []
    for m, p, e in pick("bos", lambda p, x: x.i - x.swing_i < 25 and any(z.born == x.i for z in p.order_blocks), lambda x: x.i):
        z = next(z for z in p.order_blocks if z.born == e.i)

        def draw(ax, p=p, e=e, z=z):
            a = min(e.swing_i, z.src) - 8
            candles(ax, p, a, e.i + 10)
            line(ax, e.swing_i, e.i, e.level, "swing " + ("high" if e.side > 0 else "low"))
            say(ax, "BOS", e.i, p.h[e.i] if e.side > 0 else p.l[e.i], e.side > 0)
            zone(ax, z, e.i + 9, "order\nblock")
        panels.append((f"{'Bullish' if e.side > 0 else 'Bearish'}, {m}, {when(p, e.i)}", draw))
    sheet("bos_order_block", "Break of structure (BOS) and order block", "A candle closes beyond the last swing (orange) with displacement. The order block (blue) is the last "
          "opposite candle right before the strong part of that move, wicks included.", panels)

    panels = []
    for m, p, s in pick("smt", k=2):
        o = q[m]
        for r, name in ((p, m), (o, {"QQQ": "US 500 (SPY)", "GLD": "Silver (SLV)", "USO": "Brent (BNO)"}[MARKETS[m][0]])):
            def draw(ax, r=r, p=p, s=s):
                a, b = r.idx.get_indexer([p.idx[s.prev - 8], p.idx[s.known + 6]], method="nearest")
                candles(ax, r, a, b)
                arr = r.l if s.side > 0 else r.h
                pts = []
                for i in (s.prev, s.last):
                    j = r.idx.get_indexer([p.idx[i]], method="nearest")[0]
                    w = range(max(j - 3, 0), j + 4)
                    sw = [x for x in w if all((arr[x] < arr[y] if s.side > 0 else arr[x] > arr[y]) for y in (x - 2, x - 1, x + 1, x + 2))]
                    pts.append(min(sw, key=lambda x: abs(x - j)))
                ax.plot(pts, arr[pts], color=ORANGE, lw=2, marker="o", ms=8, mec="white", mew=2, zorder=5)
                up = arr[pts[1]] > arr[pts[0]]
                say(ax, ("higher " if up else "lower ") + ("low" if s.side > 0 else "high"), pts[1], arr[pts[1]], s.side < 0)
            panels.append((f"{'Bullish' if s.side > 0 else 'Bearish'}, {name}, {when(p, s.known)}", draw))
    sheet("smt", "SMT divergence", "Left and right are the same moment on two linked markets: one makes a new extreme and the other doesn't.", panels)

    panels = []
    for m, p, s in pick("power_of_3"):
        def draw(ax, p=p, s=s):
            candles(ax, p, s.start - 8, s.known + 8)
            ax.add_patch(plt.Rectangle((s.start - .5, s.bot), s.end - s.start + 1, s.top - s.bot, facecolor=BLUE, alpha=.22, edgecolor=BLUE, lw=1, zorder=1))
            say(ax, "1 range", (s.start + s.end) / 2, s.top if s.side > 0 else s.bot, s.side > 0)
            say(ax, "2 false break", s.sweep, s.extreme, s.side < 0)
            say(ax, "3 BOS", s.known, p.h[s.known] if s.side > 0 else p.l[s.known], s.side > 0)
        panels.append((f"{'Bullish' if s.side > 0 else 'Bearish'}, {m}, {when(p, s.known)}", draw))
    sheet("power_of_3", "Power of 3", "A tight range (blue) of 6+ candles, a false break of one side, then a BOS the other way within 12 candles. Price never goes beyond the false break first.", panels)


if __name__ == "__main__":
    main()
