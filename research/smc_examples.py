"""Annotated example charts: 20 random real examples per building block (QQQ 5m, Alpaca SIP, regular session) into
research/smc_examples/<block>/NN.png, for comparing with how the user marks them by hand.

python -m research.smc_examples [--n 20]
"""
from __future__ import annotations

import argparse
import warnings
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from quantscreen.engine import smc as S  # noqa: E402

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "research" / "smc_examples"
COL = {1: "#1a9850", -1: "#d73027"}


def frame(symbol="QQQ", tf="5m", start="2024-01-01", regular=True):
    from research.harness import data as D
    df = D.store().load(symbol, tf, "alpaca")
    df = df[df.index >= pd.Timestamp(start, tz="UTC")]
    if regular:
        df = df[df["Session"] == "regular"]
    return df


def candles(ax, d, x0):
    for k, (o, h, l, c) in enumerate(d[["Open", "High", "Low", "Close"]].to_numpy()):
        x = x0 + k
        col = COL[1] if c >= o else COL[-1]
        ax.plot([x, x], [l, h], color=col, lw=0.7)
        ax.add_patch(plt.Rectangle((x - 0.35, min(o, c)), 0.7, max(abs(c - o), 1e-6), color=col, lw=0))


def plot(df, a, b, title, draw, path):
    a, b = max(a, 0), min(b, len(df))
    d = df.iloc[a:b]
    fig, ax = plt.subplots(figsize=(8, 4), dpi=80)
    candles(ax, d, a)
    draw(ax)
    ny = d.index.tz_convert("America/New_York")
    ax.set_title(f"{title}\n{ny[0]:%Y-%m-%d %H:%M} to {ny[-1]:%H:%M} ET (QQQ 5m)", fontsize=8)
    ax.set_xlim(a - 1, b)
    ax.tick_params(labelsize=7)
    ax.set_xticks([])
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path)
    plt.close(fig)


def zone(ax, z, end, label):
    ax.add_patch(plt.Rectangle((z.born, z.bot), max(end - z.born, 1), z.top - z.bot, color=COL[z.side], alpha=0.18, lw=0))
    ax.text(z.born, z.top, f" {label}", fontsize=7, va="bottom", color=COL[z.side])


def main(n=20, seed=7):
    df = frame()
    o, h, l, c = (df[k].to_numpy(float) for k in ("Open", "High", "Low", "Close"))
    a = S.atr(h, l, c)
    rng = np.random.default_rng(seed)
    ev = S.bos_events(o, h, l, c, a)
    obs = [z for z in (S.order_block(o, h, l, c, e) for e in ev) if z]
    fv = S.fvgs(h, l, c, a)
    iv = S.ifvgs(fv, c)
    bb = S.breaker_blocks(obs, ev, c)
    bp = S.bprs(fv)
    sw = S.confirmed_swings(h, l)
    sh, sl = S.swing_points(h, l)
    pick = lambda xs: [xs[k] for k in sorted(rng.choice(len(xs), min(n, len(xs)), replace=False))] if len(xs) else []
    made = {}

    for k, e in enumerate(pick(ev)):
        def dr(ax, e=e):
            ax.axhline(e.level, color="grey", lw=0.8, ls="--")
            ax.annotate(f"{e.kind} {'up' if e.side > 0 else 'down'}{' (displacement)' if e.displacement else ''}", (e.i, c[e.i]),
                        fontsize=7, color=COL[e.side], xytext=(5, -15 * e.side), textcoords="offset points", arrowprops={"arrowstyle": "->"})
            ax.plot(e.swing_i, e.level, "o", color="black", ms=4)
        plot(df, e.swing_i - 10, e.i + 15, "Break of structure: a CLOSE beyond the last confirmed swing (dot)", dr, OUT / "bos" / f"{k:02d}.png")
    made["bos"] = min(n, len(ev))

    idx = np.flatnonzero(sh | sl)
    for k, p in enumerate(pick(list(idx))):
        def dr(ax, p=p):
            if sh[p]:
                ax.plot(p, h[p], "v", color=COL[-1])
            if sl[p]:
                ax.plot(p, l[p], "^", color=COL[1])
            ax.axvspan(p + 2 - 0.5, p + 2 + 0.5, color="gold", alpha=0.3)
            ax.text(p + 2, ax.get_ylim()[0], " confirmed here", fontsize=7)
        plot(df, p - 15, p + 15, "Swing point: higher/lower than 2 candles each side (known 2 candles later, yellow)", dr, OUT / "swings" / f"{k:02d}.png")
    made["swings"] = min(n, len(idx))

    for name, zs, title in (("order_block", obs, "Order block: last opposite candle before the displacement that broke structure"),
                            ("fvg", fv, "Fair value gap (>= 0.15 ATR), CE dashed; shaded while alive"),
                            ("ifvg", iv, "Inverse FVG: an FVG closed through, now working the other way"),
                            ("breaker", bb, "Breaker block: a failed OB (closed through + BOS), now the other way"),
                            ("bpr", bp, "Balanced price range: overlap of a bullish and a bearish FVG")):
        for k, z in enumerate(pick(zs)):
            end = z.dead if z.dead >= 0 else z.born + 30
            def dr(ax, z=z, end=end, name=name):
                zone(ax, z, end, f"{z.kind} {'bull' if z.side > 0 else 'bear'}")
                if name == "fvg":
                    ax.hlines(z.mid, z.born, end, colors="grey", linestyles="--", lw=0.7)
            plot(df, (z.src if z.src >= 0 else z.born) - 15, end + 10, title, dr, OUT / name / f"{k:02d}.png")
        made[name] = min(n, len(zs))

    # sweeps of the previous confirmed swing low / high
    sweeps = []
    for i in range(50, len(c) - 5, 37):
        for side, lev in ((1, sw["sl"][i]), (-1, sw["sh"][i])):
            if np.isfinite(lev):
                s = S.sweep_after(lev, side, h, l, c, a, i, i + 30)
                if s:
                    sweeps.append(s)
    for k, s in enumerate(pick(sweeps)):
        def dr(ax, s=s):
            ax.axhline(s["level"], color="grey", ls="--", lw=0.8)
            ax.annotate("sweep: beyond by 0.05 ATR+, close back inside within 3", (s["close_back"], c[s["close_back"]]), fontsize=7,
                        color=COL[s["side"]], xytext=(5, 20 * s["side"]), textcoords="offset points", arrowprops={"arrowstyle": "->"})
        plot(df, s["pierce"] - 25, s["close_back"] + 15, "Liquidity sweep of a swing level", dr, OUT / "sweep" / f"{k:02d}.png")
    made["sweep"] = min(n, len(sweeps))

    pc = np.flatnonzero(S.pressure_candle(o, h, l, c, 1) | S.pressure_candle(o, h, l, c, -1))
    for k, p in enumerate(pick(list(pc))):
        plot(df, p - 10, p + 10, "Pressure candle: close in the top/bottom 30%, body >= 50% of range",
             lambda ax, p=p: ax.axvspan(p - 0.5, p + 0.5, color="gold", alpha=0.3), OUT / "pressure" / f"{k:02d}.png")
    made["pressure"] = min(n, len(pc))

    for k, e in enumerate(pick(ev)):
        lo, hi = (l[e.leg_start], max(h[e.leg_start:e.i + 1])) if e.side > 0 else (min(l[e.leg_start:e.i + 1]), h[e.leg_start])
        gz = S.golden_zone(lo, hi, e.side)
        def dr(ax, lo=lo, hi=hi, gz=gz, e=e):
            ax.axhline(S.equilibrium(lo, hi), color="black", lw=0.8)
            ax.text(e.leg_start, S.equilibrium(lo, hi), " EQ (50%)", fontsize=7)
            ax.axhspan(min(gz), max(gz), color="orange", alpha=0.2)
            ax.text(e.leg_start, max(gz), " golden zone 0.618-0.79", fontsize=7)
        plot(df, e.leg_start - 10, e.i + 30, "Dealing range of the BOS leg: EQ, discount/premium, Fib golden zone", dr, OUT / "eq_fib" / f"{k:02d}.png")
    made["eq_fib"] = min(n, len(ev))

    # session levels on all-session data
    full = frame(regular=False)
    lv = S.session_levels(full).reset_index()
    days = lv["d"].unique()
    for k, d in enumerate(sorted(rng.choice(days, min(n, len(days)), replace=False))):
        sub = full[(S.trading_day(full.index) == np.datetime64(d))]
        if len(sub) < 50:
            continue
        sl_ = lv[lv["d"] == d]
        def dr(ax, sl_=sl_, x0=0):
            for _, r in sl_.iterrows():
                for v in (r["high"], r["low"]):
                    ax.axhline(v, lw=0.7, ls=":", color={"asia": "purple", "london": "blue", "ny_am": "green", "ny_pm": "orange"}[r["s"]])
                ax.text(0, r["high"], f" {r['s']} high", fontsize=6)
        fig_df = sub.reset_index(drop=False).set_index(sub.index)
        plot(fig_df, 0, len(fig_df), "Session highs/lows (Asia 20-24, London 02-05, NY AM, NY PM; ET). ETF proxy: no Asia/London trading", dr,
             OUT / "session_levels" / f"{k:02d}.png")
    made["session_levels"] = n
    (OUT / "README.md").write_text("# Building-block examples\n\n20 random real examples per block (QQQ 5m, Alpaca SIP, 2024 on), drawn by "
                                   "`python -m research.smc_examples` with `quantscreen/engine/smc`. Compare with how you'd mark them by hand.\n\n"
                                   + "\n".join(f"- `{k}/`: {v} charts" for k, v in made.items()) +
                                   "\n\nAsia and London levels need a market that trades then: the ETF proxy (QQQ) only has pre-market from 04:00 ET, "
                                   "so the backtests take Asia/London levels from Yahoo NQ=F / ES=F 1h bars (mid-2024 on), scaled to the proxy.\n")
    print(made)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=20)
    main(ap.parse_args().n)
