"""Past results by group and parent, for the alert rules and the "past results" line. python -m research.live_scanner.records
From the saved backtest trades (no new test): all = 2016 to 23 Dec 2026, unseen = 2024 on (partly seen by earlier studies)."""
import json

import pandas as pd

from quantscreen.scanner.engine import group_keys

from .backtest import OUT, ROOT, SPLIT, select

FILE = ROOT / "backtests" / "research" / "live_scanner_records.json"


def main():
    t = pd.concat([select(pd.read_pickle(OUT / f"{p}.pkl"), "all") for p in ("dev", "test")], ignore_index=True)
    ks = [group_keys(x.strategy, x.type, x.tf, x.trend, x.known) for x in t.itertuples()]
    f = lambda g: {"n": len(g), "avg_r": round(float(g["r"].mean()), 3), "win": round(float((g["r"] > 0).mean()), 3)} if len(g) else {"n": 0}
    out = {}
    for col in (0, 1):
        for name, g in t.groupby([k[col] for k in ks]):
            out[name] = {"all": f(g), "unseen": f(g[g["known"] >= SPLIT])}
    a = json.loads((ROOT / "backtests/research/live_scanner_test.json").read_text())["alerts"]["sent"]
    FILE.write_text(json.dumps({"source": "research/live_scanner/RESULTS.md", "first": "2016-01", "last": "2026-12-23",
                                "alerts_test": {"n": a["trades"], "avg_r": a["avg_r"], "win": a["win"], "period": "2024-2026"}, "records": out}, indent=1))
    print(len(out), "groups;", {k: v["all"] for k, v in out.items() if k.count("|") == 2})


if __name__ == "__main__":
    main()
