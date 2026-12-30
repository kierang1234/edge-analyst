"""The wide forward test (validation/forward_wide.json, user's request 27 Nov 2026): every variant on each book strategy's menu, on
every market group, virtually traded from 2026-11-30 and kept or dropped by fixed rules. With thousands of variants some will look good
by luck, so the one judgement (100 trades and 20 signal days) needs the interval above 0 at 1 - 0.05/n_tests. Run nightly inside
`book signals --save` (signals.json key "wide"); only a compact summary is stored, never the trades."""
from __future__ import annotations

import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from statistics import NormalDist

from .scoreboard import MIN_JUDGE, ORDER, score

ROOT = Path(__file__).resolve().parents[2]
WIDE = ROOT / "validation" / "forward_wide.json"
TRIGGER, MIN_DAYS = 100, 20


def strict_ci(r: np.ndarray, days: np.ndarray, n_tests: int, reps: int = 2000, seed: int = 11) -> tuple:
    """Day-blocked interval at 1 - 0.05/n_tests: the bootstrap gives the standard error of the mean (days resampled whole), the
    normal quantile gives the width (a bootstrap can't resolve tails that far out). None with under 2 signal days."""
    g = pd.DataFrame({"r": r, "d": days}).groupby("d")["r"].agg(["sum", "count"])
    if len(g) < 2:
        return None, None
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(g), size=(reps, len(g)))
    m = g["sum"].to_numpy()[idx].sum(1) / g["count"].to_numpy()[idx].sum(1)
    mean, se = float(np.mean(r)), float(np.std(m, ddof=1))
    z = NormalDist().inv_cdf(1 - 0.05 / n_tests / 2)
    return mean - z * se, mean + z * se


def judge(t: pd.DataFrame, n_tests: int) -> dict:
    from ..edge.objective import drawdown_p95, load_objective
    obj = load_objective()
    r = t["net_r"].to_numpy(float)
    days = pd.to_datetime(t["signal_time"], utc=True).dt.floor("D").to_numpy()
    lo, hi = strict_ci(r, days, n_tests)
    span_m = max((pd.to_datetime(t["signal_time"], utc=True).max() - pd.to_datetime(t["signal_time"], utc=True).min()).days / 30.4, 1.0)
    dd = drawdown_p95(r, len(r) / span_m, obj["risk_pct"])
    ok = lo is not None and lo > 0 and (dd is None or dd * obj["risk_pct"] <= obj["constraints"]["max_drawdown_pct"])
    return {"trades": int(len(r)), "net_r": round(float(r.mean()), 4), "won_pct": round(float((r > 0).mean() * 100), 1),
            "strict_ci": [None if lo is None else round(lo, 4), None if hi is None else round(hi, 4)], "drawdown_12m_p95_r": dd, "pass": bool(ok)}


def due_slice(t: pd.DataFrame) -> pd.DataFrame:
    """The trades up to the moment the judgement became due (in exit order: the first point with 100 trades and 20 signal days), so a
    cell is judged once and later trades never change its verdict."""
    t = t.sort_values("exit_time")
    d = pd.to_datetime(t["signal_time"], utc=True).dt.floor("D")
    seen, k = set(), None
    for i, day in enumerate(d):
        seen.add(day)
        if i + 1 >= TRIGGER and len(seen) >= MIN_DAYS:
            k = i + 1
            break
    return t.iloc[:k] if k else t


def variant_rows(cell: dict, t: pd.DataFrame, n_tests: int, now: pd.Timestamp | None = None) -> list:
    """One row per variant on the cell's menu (variants with no trade yet are TESTING with 0)."""
    from .fairscore import fair, max_hold
    try:
        hold = max_hold(cell) if now is not None else None
    except Exception:  # information only: never let it break the test
        hold = None
    out = []
    for v in cell["variants"]:
        tv = t[t["variant"] == v] if len(t) else t
        n = int(len(tv))
        days = int(pd.to_datetime(tv["signal_time"], utc=True).dt.floor("D").nunique()) if n else 0
        if n >= TRIGGER and days >= MIN_DAYS:
            sc = score(tv, judge(due_slice(tv), n_tests))
        else:
            sc = score(tv, None)
        out.append({"strategy": cell["strategy"], "name": cell.get("name"), "group": cell["group"], "timeframe": cell.get("timeframe"),
                    "variant": v, "signal_days": days, "fair": fair(tv, hold, now) if hold else None, **sc})
    return out


def run(now: pd.Timestamp | None = None, workers: int = 2, log=print, prereg: Path = WIDE, top: int = 30) -> dict:
    from . import walkforward as W
    from .forward import cell_trades, freeze, frozen_path, write_frozen
    pre = json.loads(Path(prereg).read_text())
    start = pd.Timestamp(pre["forward_start"], tz="UTC")
    now = now or pd.Timestamp.now(tz="UTC")
    n_tests = int(pre["n_tests"])
    rows, errors = [], []
    if now >= start:
        fpath, fstore = frozen_path(pre), {}
        with ProcessPoolExecutor(workers, initializer=W._init, initargs=(now.isoformat(),)) as ex:
            for cell in pre["cells"]:
                try:
                    t = freeze(cell_trades({**cell, "variant": None}, start, now, ex), cell, fpath, now, fstore)
                except Exception as e:
                    errors.append(f"{cell['strategy']} {cell['group']}: {type(e).__name__}: {str(e)[:60]}")
                    t = freeze(pd.DataFrame(), cell, fpath, now, fstore)  # a failed night keeps the frozen trades, adds none
                rows += variant_rows(cell, t, n_tests, now)
        write_frozen(fstore)
    else:
        rows = [r for c in pre["cells"] for r in variant_rows(c, pd.DataFrame(), n_tests)]
    from .fairscore import summary
    counts = {k: sum(r["status"] == k for r in rows) for k in ORDER}
    traded = [r for r in rows if r["trades"]]
    best = sorted([r for r in traded if r["status"] != "DROPPED"], key=lambda r: (-(r["trades"] >= MIN_JUDGE), -(r["avg_r_so_far"] or 0)))[:top]
    log(f"wide forward test: {len(rows)} variants, {len(traded)} with trades, {counts}")
    return {"id": pre["id"], "built": str(now)[:16], "forward_start": pre["forward_start"], "n_tests": n_tests,
            "bar": f"1 - 0.05/{n_tests}", "counts": counts, "variants_with_trades": len(traded),
            "trades": int(sum(r["trades"] for r in rows)), "kept": [r for r in rows if r["status"] == "KEPT"],
            "still_in": [r for r in rows if r["status"] == "STILL IN"][:100], "best_so_far": best, "errors": errors[:20], "fair": summary(rows),
            "rules": pre["rules"], "note": "Virtual trades only. Before 30 trades a figure is too few to judge; before the 100-trade judgement "
                                           "it is progress, not evidence. A KEPT variant is a candidate for the user to review, not a trade call."}
