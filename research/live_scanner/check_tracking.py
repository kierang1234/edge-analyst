"""The live tracker's result against the backtest's, on past trades with candles fetched the live way. GOLD and OIL (no dividends to adjust for).
python -m research.live_scanner.check_tracking"""
import warnings
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

warnings.filterwarnings("ignore")
from quantscreen.livefeed.base import get_feed, load_config  # noqa: E402
from quantscreen.scanner import track  # noqa: E402

from .backtest import CFG, OUT, cost_pct  # noqa: E402


def main():
    t = pd.read_pickle(OUT / "test.pkl")
    t = t[(t["status"] == "traded") & t["market"].isin(["GOLD", "OIL"])].sort_values("known").tail(60)
    live = load_config()
    feed = get_feed(live["provider"])
    feed.login()

    def one(x):
        a = {"market": x.market, "side": x.side, "tf": x.tf, "entry_utc": x.alert.isoformat(), "payload": {"entry": x.entry, "stop": x.stop, "target": x.target, "cost_pct": cost_pct(x.market)[0]}}
        end = x.alert + pd.Timedelta(days=11)
        r = track.follow(a, feed.candles(live["markets"][x.market]["epic"], "1m", x.alert.floor("D"), end), CFG, min(end, pd.Timestamp.now(tz="UTC")))
        return x.id_, x.r, (r or {}).get("r"), x.why, (r or {}).get("result")
    t["id_"] = t["market"] + " " + t["tf"] + " " + t["known"].astype(str)
    with ThreadPoolExecutor(6) as ex:
        got = list(ex.map(one, t.itertuples()))
    bad = [g for g in got if g[2] is None or abs(g[1] - g[2]) > .01]
    print(len(got), "trades,", len(bad), "different by over 0.01R")
    for g in bad:
        print("  ", *g)


if __name__ == "__main__":
    main()
