"""Split-half study of the v4 variants pre-registered in setups/email/v4_variants.json (development data only).

v2 is evaluated on every completed 1h bar with only the bars up to it; each passing bar is a candidate with the v4 filter features.
Each variant keeps the candidates its filters allow and settles them like the forward test (one trade per sweep, no new trade on a
market while one is open). Trades are split by signal date into part A (selection) and part B (check), and the pre-registered
selection rule is applied. Bonds are excluded (not emailed). Costs are unconfirmed estimates.

Output: backtests/email_v4_study.json. Run: .venv/bin/python research/email_v4_study.py   (needs the network for the futures)
"""
from __future__ import annotations

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "research"))

PREREG = json.loads((ROOT / "setups" / "email" / "v4_variants.json").read_text())
OUT = ROOT / "backtests" / "email_v4_study.json"


def candidates(symbol: str) -> dict:
    from email_v2_study import GROUP, WARM_BARS, load
    from quantscreen.bt.forward_confluence import LOOKBACK_V2, _bars
    from quantscreen.bt.split import holdout_start
    from quantscreen.notify import confluence_v2 as v2
    from quantscreen.notify import confluence_v4 as v4
    try:
        df = load(symbol, holdout_start("1h"))
    except Exception as e:
        return {"symbol": symbol, "error": str(e)[:100]}
    if df is None:
        return {"symbol": symbol, "error": "too few bars"}
    bars = _bars(df)
    out = []
    for i in range(WARM_BARS, len(df) - 1):
        win = bars[max(0, i + 1 - LOOKBACK_V2):i + 1]
        res = v2.evaluate(win)
        if res["ok"]:
            f = v4.features(win, res)
            out.append({"i": i, "plan": res["plan"], "key": (res["side"], round(res["overlay"]["sweep"]["p"], 6)), "hold": res["hold"][2], "f": f})
    return {"symbol": symbol, "group": GROUP.get(symbol, "stocks"), "df": df, "cands": out}


def settle_variant(row: dict, filters: list, rules: dict) -> list:
    from quantscreen.bt.forward_confluence import _bars, settle_legs
    df, bars = row["df"], _bars(row["df"])
    trades, seen, free_from = [], set(), 0
    for c in row["cands"]:
        i = c["i"]
        if i < free_from or c["key"] in seen or not all(c["f"][x] for x in filters):
            continue
        seen.add(c["key"])
        plan = c["plan"]
        hold = max(1, int(c["f"]["hours_left"])) if "same_day" in filters else c["hold"]
        kind = "market" if plan["entry"] == bars[i]["c"] else "limit"
        got = settle_legs(row["symbol"], plan, kind, bars[i + 1]["t"], df.iloc[i + 1:], {**rules, "max_hold_bars": hold})
        if got is None:
            break
        if not got["filled"]:
            continue
        trades.append({"t": bars[i]["t"], "r": got["net_r"]})
        free_from = int(df.index.searchsorted(pd.Timestamp(got["exit_utc"], unit="s", tz="UTC"))) + 1
    return trades


def main() -> None:
    from email_v2_study import FUTURES, GROUP, STOCKS, stats
    syms = [s for s in FUTURES if GROUP[s] != "bonds"] + STOCKS
    with ProcessPoolExecutor(4) as ex:
        rows = [r for r in ex.map(candidates, syms)]
    errors = {r["symbol"]: r["error"] for r in rows if "error" in r}
    rows = [r for r in rows if "error" not in r]
    rules = {"fill_window_bars": 4}
    split = int(pd.Timestamp(PREREG["split"]["date"], tz="UTC").timestamp())
    result = {"prereg": "setups/email/v4_variants.json", "split": PREREG["split"]["date"], "variants": {}, "errors": errors}
    for name, filters in PREREG["variants"].items():
        a, b, groups = [], [], {}
        for r in rows:
            for t in settle_variant(r, filters, rules):
                (a if t["t"] < split else b).append(t["r"])
                groups.setdefault(r["group"], []).append(t["r"])
        result["variants"][name] = {"filters": filters, "A": stats(a), "B": stats(b), "groups": {g: stats(x) for g, x in groups.items()}}
    ok_a = {k: v for k, v in result["variants"].items() if v["A"].get("n", 0) >= 50 and v["A"].get("avg_r", -1) > 0}
    choice = max(ok_a, key=lambda k: ok_a[k]["A"]["avg_r"]) if ok_a else None
    passed = bool(choice) and result["variants"][choice]["B"].get("n", 0) >= 30 and result["variants"][choice]["B"].get("avg_r", -1) > 0
    result["choice"], result["accepted"] = choice, passed
    OUT.write_text(json.dumps(result, indent=2) + "\n")
    print("| Variant | Filters | A trades | A won | A avg R | B trades | B won | B avg R |")
    print("|---|---|---|---|---|---|---|---|")
    for k, v in result["variants"].items():
        f = lambda s: f"{s.get('n', 0)} | {s.get('won_pct', '-')}% | {s.get('avg_r', '-')}"
        print(f"| {k} | {', '.join(v['filters'])} | {f(v['A'])} | {f(v['B'])} |")
    print(f"Choice by the pre-registered rule: {choice or 'none'}; accepted: {passed}")
    if errors:
        print("Not loaded:", errors)


if __name__ == "__main__":
    main()
