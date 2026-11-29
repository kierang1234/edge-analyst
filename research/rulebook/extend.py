"""Registry amendment 4: every U as written and H1-H4 on unseen data (QQQ/SPY 2016-2019, DIA/IWM 2016-2026). One look.
python -m research.rulebook.extend -> research/results/2026-11-29/RULEBOOK_EXTENDED.md, my_strategies.json["extended"]"""
from __future__ import annotations

import json
import warnings
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

warnings.filterwarnings("ignore")

import research.rulebook.ctx as X  # noqa: E402
from research.harness import protocol as P  # noqa: E402
from research.rulebook import core as K  # noqa: E402
from research.rulebook.report import status  # noqa: E402
from research.rulebook.run import DEFAULT_EXIT, contexts, simulate  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "research" / "results" / "2026-11-29"
WINDOW = {"QQQ": ("2016-01-01", "2020-01-01"), "SPY": ("2016-01-01", "2020-01-01"), "DIA": ("2016-01-01", "2100-01-01"), "IWM": ("2016-01-01", "2100-01-01")}
ONLY = {"U6": ("SPY",), "U7": ("SPY",), "U10": ("QQQ", "SPY"), "U18": ("QQQ", "SPY"), "H1": ("QQQ", "SPY")}


def job(symbol):
    X.START = pd.Timestamp("2016-01-01", tz="UTC")
    cx = contexts(symbol, need_1m=True)
    if "partner" in cx:
        p15 = X.Ctx(cx["partner"].symbol, "15m")
        p15.df["atr_bar"] = p15.a
        cx["partner15"] = p15
    a, b = (pd.Timestamp(x, tz="UTC") for x in WINDOW[symbol])
    rows, funnel = [], {}
    for sid, fn in {**K.STRATEGIES, **K.HYBRIDS}.items():
        if symbol not in ONLY.get(sid, ("QQQ", "SPY", "DIA", "IWM")):
            continue
        base = {"exit": DEFAULT_EXIT.get(sid, "mine"), "stop": "rule"} if sid.startswith("U") else {"exit": "r2", "stop": "rule"}
        for tag, v in (("as_written", base), ("setups_2r", {**base, "exit": "r2"})):  # setups_2r: the same setups without the liquidity-target 2R check
            try:
                t = simulate(cx, fn(cx, v), symbol)
            except Exception as e:  # noqa: BLE001
                print(symbol, sid, tag, type(e).__name__, e, flush=True)
                continue
            if len(t):
                st = pd.to_datetime(t["signal_time"], utc=True)
                t = t[(st >= a) & (st < b)]
            funnel[(sid, tag)] = int(len(t))
            if tag == "as_written" and len(t):
                rows.append(t.assign(strategy=sid, market=symbol))
    print(symbol, "done", flush=True)
    return symbol, (pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()), funnel


def main():
    with ProcessPoolExecutor(4) as ex:
        res = list(ex.map(job, ["QQQ", "SPY", "DIA", "IWM"]))
    new = pd.concat([t for _, t, _ in res if len(t)], ignore_index=True)
    funnel = {}
    for _, _, f in res:
        for k, n in f.items():
            funnel[k] = funnel.get(k, 0) + n
    new.drop(columns=[c for c in new.columns if c.endswith("_i") or c == "meta"], errors="ignore").to_csv(OUT / "rulebook" / "extended_trades.csv.gz", index=False)
    old = pd.concat([pd.read_csv(f) for f in sorted((OUT / "rulebook").glob("trades_*.csv.gz"))], ignore_index=True)
    old = old[old["run"] == "as_written"]
    p3 = OUT / "rulebook" / "phase3_trades.csv.gz"
    if p3.exists():
        h = pd.read_csv(p3)
        h = h[h["variant"].isin(["r2_opposite", "r2_rule"])]
        old = pd.concat([old, h], ignore_index=True)
    for k in ("signal_time", "fill_time", "exit_time"):
        new[k] = pd.to_datetime(new[k], utc=True)
        old[k] = pd.to_datetime(old[k], utc=True)
    trials = json.loads((ROOT / "backtests" / "research" / "my_strategies.json").read_text()).get("trials", 346) + 23
    out = []
    for sid in list(K.STRATEGIES) + list(K.HYBRIDS):
        n_new = new[new["strategy"] == sid]
        both = pd.concat([old[old["strategy"] == sid], n_new], ignore_index=True)
        s_new = P.stats(n_new) if len(n_new) else {"trades": 0}
        s_all = P.stats(both) if len(both) else {"trades": 0}
        if len(both):
            s_all["dsr"] = P.deflated_sharpe(P.monthly(both), trials)
        st, why = status(s_all)
        reason = ""
        if s_all.get("trades", 0) < 30:
            n2, nw = funnel.get((sid, "setups_2r"), 0), funnel.get((sid, "as_written"), 0)
            reason = ("the full combination of its rules never occurred on the new data" if n2 == 0 else
                      f"its setups appeared {n2} times on the new data, but only {nw} met every rule (the 2R minimum to the opposite liquidity)")
        out.append({"id": sid, "name": K.NAMES[sid], "new": {k: s_new.get(k) for k in ("trades", "win_pct", "avg_r", "ci95")},
                    "all": {k: s_all.get(k) for k in ("trades", "win_pct", "avg_r", "avg_r_stress", "ci95", "profit_factor", "max_losing_run", "from", "to")},
                    "dsr": s_all.get("dsr"), "status": st, "why_not": why, "markets": sorted(both["market"].unique().tolist()) if len(both) else [],
                    "under_30_reason": reason})
    j = ROOT / "backtests" / "research" / "my_strategies.json"
    d = json.loads(j.read_text())
    d["extended"] = {"built": str(pd.Timestamp.now(tz="UTC"))[:16], "rows": out, "registry": "research/registry.md amendment 4"}
    j.write_text(json.dumps(d, indent=1, default=str))
    f = lambda x: "–" if x is None else f"{x:+.3f}"
    L = ["# Your strategies with more backtest trades (registry amendment 4)", "",
         "Each U as written (and H1-H4 as registered), rules unchanged, on data none of them had seen: US100 / US500 2016-2019, US30 (DIA) and "
         "US2000 (IWM) 2016-2026. 'All data' adds the Phase 2 trades (2020-2026). After Trading 212 costs.", "",
         "| Strategy | New-data trades | New avg R | All-data trades | Won | Avg R | At 1.5x costs | 95% interval | Longest losing run | Status |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    for r in out:
        a, n = r["all"], r["new"]
        ci = a.get("ci95") or [None, None]
        L.append(f"| {r['id']} {r['name']} | {n.get('trades') or 0} | {f(n.get('avg_r'))} | {a.get('trades') or 0} | "
                 f"{'–' if a.get('win_pct') is None else str(a['win_pct']) + '%'} | {f(a.get('avg_r'))} | {f(a.get('avg_r_stress'))} | "
                 f"{f(ci[0])} to {f(ci[1])} | {a.get('max_losing_run', '–')} | **{r['status']}** |")
    low = [r for r in out if (r["all"].get("trades") or 0) < 30]
    if low:
        L += ["", "## Still under 30 trades, and why", ""] + [f"- {r['id']}: {r['all'].get('trades') or 0} trades in all; {r['under_30_reason']}." for r in low]
        L += ["", "Loosening a rule to get more trades would be a new version (e.g. U18 v2): your call."]
    (OUT / "RULEBOOK_EXTENDED.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
