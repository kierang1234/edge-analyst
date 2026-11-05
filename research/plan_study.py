"""Which trade plans made money after spreads, on data they weren't tuned on?

For every scan market and holding time: entry rule x trend filter x stop (ATR) x target (R),
non-overlapping trades, entry at the next bar's open, spread charged in R. Parameters are picked
on the first 60% of history (in-sample) and judged on the last 40% (out-of-sample).
Compares: the current fixed plan, a per-market optimised plan, and one plan per holding time
chosen across all markets at once (pooled, harder to overfit).
"""
import sys, warnings
warnings.filterwarnings("ignore")
sys.path.insert(0, ".")
import itertools
import numpy as np, pandas as pd

from quantscreen.instruments import resolve
from quantscreen.providers import YahooProvider
from quantscreen.scan import TRADE_UNIVERSE, TRADE_HORIZONS, _HIST_TF
from quantscreen.plans import cost_for, signals, simulate, weekly_score

SPLIT = 0.6
STOPS = (0.75, 1.0, 1.5, 2.0)
RRS = (1.0, 1.5, 2.0, 3.0)


def load(sym, tf):
    spec = resolve(sym)
    feed = spec.get("fut") or spec["cash"]
    period, interval = _HIST_TF[tf]
    df = YahooProvider(feed).prices(period, interval)[["Open", "High", "Low", "Close", "Volume"]].dropna(subset=["Close"])
    df = df[~df.index.duplicated()]
    d = YahooProvider(feed).prices("max")[["Open", "High", "Low", "Close", "Volume"]].dropna(subset=["Close"])
    return df.iloc[-2600:] if tf == "1D" else df, d


rows = []
for hz, cfg in TRADE_HORIZONS.items():
    tf, win = cfg["exec"], cfg["bars"]
    for sym in TRADE_UNIVERSE:
        try:
            df, daily = load(sym, tf)
        except Exception as e:
            print(sym, tf, "ERR", e)
            continue
        wk = weekly_score(df, daily)
        cut = df.index[int(len(df) * SPLIT)]
        for (ent, flt), side in itertools.product(itertools.product(("trend", "pullback", "breakout"), ("none", "weekly")), (1, -1)):
            sig = signals(df, ent, side, wk if flt == "weekly" else None)
            for st, rr in itertools.product(STOPS, RRS):
                res, t = simulate(df, sig, side, st, rr, win, cost_for(sym, float(df["Close"].iloc[-1])))
                if len(res) == 0:
                    continue
                ins = t < cut
                rows.append({"hz": hz, "sym": sym, "entry": ent, "filter": flt, "side": side, "stop": st, "rr": rr,
                             "n_is": int(ins.sum()), "r_is": res[ins].sum(), "n_os": int((~ins).sum()), "r_os": res[~ins].sum()})
        print(hz, sym, "done", flush=True)

R = pd.DataFrame(rows)
R.to_pickle("research/plan_study.pkl")
