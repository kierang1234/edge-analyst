"""Independent re-computation of every traded setup: a plain loop over raw minute rows, sharing no simulator code. python -m research.live_scanner.recheck dev|test"""
import sys
import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
from quantscreen.data.sessions import label_sessions  # noqa: E402
from quantscreen.data.store import BarStore  # noqa: E402

NY = "America/New_York"
part = sys.argv[1]
t = pd.read_pickle(f"results/live_scanner/{part}.pkl")
t = t[t.status == "traded"]
split = pd.Timestamp("2024-01-01", tz="UTC")
bad = 0
for m, s in (("US100", "QQQ"), ("GOLD", "GLD"), ("OIL", "USO")):
    d = BarStore().load(s, "1m", "alpaca", None if part == "dev" else split, split if part == "dev" else None)
    d = d[label_sessions(d.index, "1m") == "regular"]
    dates = np.array(d.index.tz_convert(NY).date)
    days = sorted(set(dates))
    pos = {k: i for i, k in enumerate(days)}
    for x in t[t.market == m].itertuples():
        d0 = x.alert.tz_convert(NY).date()
        last = days[min(pos[d0] + (0 if x.tf == "15m" else 4), len(days) - 1)]
        a, b = np.searchsorted(dates, d0), np.searchsorted(dates, last, "right")
        w = d.iloc[a:b]
        w = w[w.index >= x.alert - pd.Timedelta(minutes=1)]
        go = x.alert + pd.Timedelta(minutes=2)
        long, out = x.side > 0, None
        wait, r = w[w.index < go], w[w.index >= go]
        fill = r["Open"].iloc[0]
        if ((wait["Low"] <= x.stop) if long else (wait["High"] >= x.stop)).any() or x.side * (fill - x.stop) <= 0:
            fill, out = x.entry, x.stop
        else:
            for o, h, l in zip(r["Open"], r["High"], r["Low"]):
                if (l <= x.stop) if long else (h >= x.stop):
                    out = min(o, x.stop) if long else max(o, x.stop)
                    break
                if (h >= x.target) if long else (l <= x.target):
                    out = max(o, x.target) if long else min(o, x.target)
                    break
            else:
                out = r["Close"].iloc[-1]
        g = x.side * (out - fill) / abs(x.entry - x.stop)
        if abs(g - x.r_gross) > 1e-6:
            bad += 1
            print("DIFFERENT", m, x.known, x.tf, round(g, 3), round(x.r_gross, 3), x.why)
print("trades rechecked", len(t), "different", bad)
h = t[(t.tf == "1h") & (t.strategy == "sweep")]
print("1h sweeps, losses capped at -1R before costs:", round((h.r_gross.clip(lower=-1) - h.cost_r).mean(), 3), "over", len(h))
