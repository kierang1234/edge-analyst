"""X2501 (breakout long hold, variant base) on the 180 ETFs by asset class and era. Descriptive only, in-sample: never pick a class from it.

    .venv/bin/python -m research.x2501_breakdown  -> research/results/2026-12-06-x2501/BREAKDOWN.md, backtests/research/x2501_breakdown.json
The rule is frozen (setups/search/X2501_v1.json); this re-uses the same simulator over every ETF's stored history to 2026-11-20 and only
groups the trades. Asset classes are fixed below by what each ETF holds (written before the numbers were seen)."""
from __future__ import annotations

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "backtests" / "research" / "x2501_breakdown.json"
MD = ROOT / "research" / "results" / "2026-12-06-x2501" / "BREAKDOWN.md"
END = "2026-11-21"
CLASS = {
    "cash and short bonds": "BIL SHV SHY VCSH",
    "bonds": "IEI TLH TLT IEF AGG BND TIP MUB EMB JNK HYG LQD BKLN VCIT MBB BNDX GOVT SPTL",
    "US stocks: broad, style, factor": "SPY QQQ IWM DIA MDY IJH IJR VTI VTV VUG IWD IWF IWN IWO RSP SPLV USMV MTUM QUAL VLUE SCHD VIG DVY SDY VYM OEF IWB IWR IWS IWP",
    "US sectors and industries": ("XLK XLF XLE XLV XLI XLY XLP XLU XLB XLRE XLC SMH XBI KRE XHB ITB XOP OIH TAN VGT VFH VDE VHT VIS VCR VDC VPU VAW VOX "
                                  "IYT XRT XME XSD KBE IGV SOXX ITA PPH XPH IHI KIE FDN SKYY HACK ICLN PBW LIT JETS XTN IYZ IYW IYF IYH"),
    "international stocks": ("EFA EEM EWJ EWG EWU EWZ FXI INDA EWA EWC EWH EWS EWT EWY EWW EWP EWQ EWI EWL EWN EWD EZA ECH EPU TUR THD EIDO EPHE VEA "
                             "VWO IEFA IEMG VGK EZU AAXJ ACWI ACWX SCZ MCHI KWEB ASHR EWM"),
    "commodities and miners": "GLD SLV USO UNG DBA GDX GDXJ DBC GSG PDBC DBB DBE DBO DBP SLX URA COPX SIL REMX WOOD MOO",
    "currencies": "UUP FXE FXY FXF FXB FXA FXC",
    "property and income": "IYR VNQ REM MORT ICF RWR PFF AMLP",
}
CLASS_OF = {s: k for k, v in CLASS.items() for s in v.split()}


def _one(a):
    from quantscreen.book.walkforward import simulate
    return simulate(a)


def rec(t: pd.DataFrame) -> dict:
    from quantscreen.book.proof import day_ci
    if not len(t):
        return {"trades": 0}
    r = t["net_r"].to_numpy(float)
    lo, hi = day_ci(r, pd.to_datetime(t["signal_time"], utc=True).dt.floor("D").to_numpy(), 0.95)
    return {"trades": int(len(t)), "net_r": round(float(r.mean()), 3), "ci95": [None if lo is None else round(lo, 3), None if hi is None else round(hi, 3)]}


def main():
    from quantscreen.book import walkforward as W
    spec = json.loads((ROOT / "setups" / "search" / "X2501_v1.json").read_text())
    jobs = []
    for gid, g in spec["groups"].items():
        sp = {**spec, "only_variant": "base"}
        jobs += [(sp, gid, s) for s in W.markets(g)]
    with ProcessPoolExecutor(8, initializer=W._init, initargs=(pd.Timestamp(END, tz="UTC").isoformat(),)) as ex:
        t = pd.DataFrame([r for rs in ex.map(_one, jobs, chunksize=4) for r in rs])
    t = t[(t["variant"] == "base") & (pd.to_datetime(t["exit_time"], utc=True) < pd.Timestamp(END, tz="UTC"))]
    t = t.drop_duplicates(["symbol", "signal_time"])
    y = pd.to_datetime(t["signal_time"], utc=True).dt.year
    t = t.assign(cls=t["symbol"].map(CLASS_OF).fillna("unclassified"),
                 era=pd.cut(y, [0, 2009, 2016, 2023, 2100], labels=["before 2010", "2010-2016", "2017-2023", "2024-2026"]).astype(str))
    eras = ["before 2010", "2010-2016", "2017-2023", "2024-2026"]
    out = {"note": "in-sample, descriptive; variant base; shares 0.31%", "classes": {}}
    for c, g in [("ALL", t), ("ALL without cash and short bonds", t[t.cls != "cash and short bonds"])] + sorted(t.groupby("cls")):
        out["classes"][c] = {"all": rec(g), **{e: rec(g[g.era == e]) for e in eras}, "markets": int(g.symbol.nunique())}
    from quantscreen.book.proof import random_pctl  # random entries, same markets, counts and holding lengths, per class, 2010 on
    t10 = t[t.era != "before 2010"]
    with ProcessPoolExecutor(8, initializer=W._init, initargs=(pd.Timestamp(END, tz="UTC").isoformat(),)) as ex:
        for c, g in sorted(t10.groupby("cls")):
            gid = "etfs_wide" if g.symbol.isin(spec["groups"]["etfs_wide"]["markets"]).mean() > 0.5 else "etfs"
            sp = {**spec, "groups": {"cls": {"markets": sorted(g.symbol.unique()), "cost": "shares", "filters": []}}, "random_match_holds": True}
            out["classes"][c]["random_pctl_2010_on"] = random_pctl(sp, "cls", g, ex)
    OUT.write_text(json.dumps(out, indent=1))
    f = lambda x: "-" if not x.get("trades") else f"{x['net_r']:+.3f} ({x['trades']})"
    L = ["# X2501 on the 180 ETFs by asset class and era (in-sample, descriptive)", "", out["note"] + ". Never pick a class from this: it is "
         "the whole history with hindsight, and a class chosen from it would need fresh data.", "",
         "| Asset class | ETFs | All | Before 2010 | 2010-2016 | 2017-2023 | 2024-2026 | Random pct, 2010 on |", "|---|---|---|---|---|---|---|---|"]
    for c, x in out["classes"].items():
        L.append(f"| {c} | {x['markets']} | {f(x['all'])} | " + " | ".join(f(x[e]) for e in eras) + f" | {x.get('random_pctl_2010_on', '-')} |")
    L += ["", "Random pct: where the class's 2010-2026 average sits among random entries on the same ETFs with the same counts and holding "
          "lengths (50 = no better than holding at random times)."]
    MD.write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
