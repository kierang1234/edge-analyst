"""Which live price is closest to the real market: the IEX quote's midpoint, IEX trades, or trades plus tight quotes? Checked against the full tape's 1m candles
(unadjusted: live prices are).
python -m research.live_scanner.feed_price -> backtests/research/live_feed_price.json. Data addresses only."""
import json
import os
import warnings
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd
import requests

warnings.filterwarnings("ignore")
from quantscreen.data.alpaca import load_dotenv  # noqa: E402

load_dotenv()
H = {"APCA-API-KEY-ID": os.environ["APCA_API_KEY_ID"], "APCA-API-SECRET-KEY": os.environ["APCA_API_SECRET_KEY"]}
DAYS = ("2026-12-16", "2026-12-18", "2026-12-22", "2026-12-23")
SLOTS = (("09:35", "09:45"), ("12:00", "12:10"), ("15:00", "15:10"))
TIGHT = (0.03, 0.05, 0.08)                                   # % of price


def pull(kind, sym, a, b):
    out, tok = [], None
    for _ in range(40):
        r = requests.get(f"https://data.alpaca.markets/v2/stocks/{sym}/{kind}", headers=H, timeout=30,
                         params={"start": a.isoformat(), "end": b.isoformat(), "feed": "iex", "limit": 10000, **({"page_token": tok} if tok else {})})
        r.raise_for_status()
        j = r.json()
        out += j.get(kind) or []
        tok = j.get("next_page_token")
        if not tok:
            return out
    return out


def job(x):
    sym, d, (s, e) = x
    a, b = (pd.Timestamp(f"{d} {t}", tz="America/New_York").tz_convert("UTC") for t in (s, e))
    j = requests.get(f"https://data.alpaca.markets/v2/stocks/{sym}/bars", headers=H, timeout=30, params={"timeframe": "1Min", "start": a.isoformat(), "end": b.isoformat(),
                     "feed": "sip", "adjustment": "raw", "limit": 1000}).json()["bars"]
    bars = pd.DataFrame({"Low": [k["l"] for k in j], "High": [k["h"] for k in j]}, index=pd.to_datetime([k["t"] for k in j], utc=True))
    qs = [(k["t"], (k["bp"] + k["ap"]) / 2, (k["ap"] - k["bp"]) / k["ap"] * 100) for k in pull("quotes", sym, a, b) if 0 < k["bp"] < k["ap"]]
    q = [k[:2] for k in qs if k[2] <= .3]
    t = [(k["t"], k["p"]) for k in pull("trades", sym, a, b) if k.get("s", 0) >= 1]
    res = {}
    mix = [(f"trades + quotes within {w}%", sorted(t + [k[:2] for k in qs if k[2] <= w])) for w in TIGHT]
    for name, rows in [("midpoint", q), ("trade", t)] + mix:
        f = pd.DataFrame(rows, columns=["t", "p"])
        if not len(f):
            res[name] = ([], (b.value - a.value) / 1e9)
            continue
        f["t"] = pd.to_datetime(f["t"], utc=True, format="ISO8601")
        f = f.groupby(f["t"].dt.floor("s")).last().reset_index(names="sec")
        k = bars.reindex(f["sec"].dt.floor("min"))
        lo, hi = k["Low"].to_numpy(), k["High"].to_numpy()
        off = np.maximum(np.maximum(lo - f["p"], f["p"] - hi), 0) / f["p"] * 100
        gaps = np.diff(np.r_[a.value, f["sec"].dt.as_unit("ns").astype("int64"), b.value]) / 1e9
        res[name] = (off[~np.isnan(off)].tolist(), float(gaps.max()))
    return sym, res


def main():
    jobs = [(s, d, t) for s in ("QQQ", "GLD", "USO") for d in DAYS for t in SLOTS]
    with ThreadPoolExecutor(8) as ex:
        got = list(ex.map(job, jobs))
    out = {"days": DAYS, "slots_new_york": SLOTS, "markets": {}}
    for s in ("QQQ", "GLD", "USO"):
        for n in got[0][1]:
            x = np.array(sum((r[n][0] for k, r in got if k == s), []))
            g = [r[n][1] for k, r in got if k == s]
            out["markets"].setdefault(s, {})[n] = {"seconds_with_a_price": len(x), "outside_the_real_range": round(float((x > .005).mean()), 4) if len(x) else None,
                                                   "outside_by_over_0.05pct": round(float((x > .05).mean()), 4) if len(x) else None, "worst_pct": round(float(x.max()), 3) if len(x) else None, "longest_wait_s": [round(float(np.median(g))), round(max(g))]}
            print(s, n, out["markets"][s][n])
    json.dump(out, open("backtests/research/live_feed_price.json", "w"), indent=1)


if __name__ == "__main__":
    main()
