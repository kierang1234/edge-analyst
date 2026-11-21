"""Phase 3 (v2 upgrade): the factor audit. Which of the engine's readings carry information about a trade's result?

`python -m quantscreen.edge factors [--run RUN_ID] [--workers N] [--refresh]` takes a saved engine run (reports/<run>/trades.csv;
the entries are the live engine's own and are not changed) and, for every trade, rebuilds the snapshot at its signal bar
(engine.snapshot.build_snapshot with as_of, the same look-ahead guard as the replay) and records each factor reading as it
stood then: the five factor groups and every reading inside them, the regimes, volatility, RVOL, room to target, the trade's
own stop, R:R and cost. Directional readings are signed by the trade's side, so + always means "agrees with the trade".

Data split (config/factor_holdout.json, fixed before any analysis): trades that close before the holdout start are development
data; the last ~6 months are the holdout, read only by `--holdout`, once per release.

Development analysis, all walk-forward by calendar quarter (expanding window, at least 4 training quarters; training trades must
close a day before the test quarter starts: purged and embargoed):
  inventory   every reading, its group, coverage, and the code that makes it
  redundancy  Spearman correlation between readings (pairwise complete), average-linkage clusters at |rho| >= 0.7, and the
              variance inflation factor (VIF) of each well-covered reading
  standalone  the information coefficient (Spearman with net R) overall and per quarter (sign consistency), and an out-of-sample
              split: in each test quarter, trades on the side of the training median that the training IC favours, against all
              trades in that quarter (lift in R a trade, day-blocked bootstrap interval)
  marginal    meta-labelling: an L2 logistic model of P(trade wins after costs) on at most 10 readings (one per cluster, chosen on the
              first training block only), refitted each quarter. Out-of-sample Brier score against the training win rate,
              calibration by decile, AUC, exact linear SHAP values (log-odds), and drop-one refits: how much worse the Brier
              score gets without each reading. Also: trades the model rates above the training win rate vs all trades.
  verdicts    MERGE: in a cluster, not its representative. KEEP: the out-of-sample lift or the drop-one Brier gain has a
              Bonferroni-corrected interval above zero (and, for the lift, the IC has the same sign in 70%+ of quarters).
              DROP: neither. Verdicts are proposals for a new engine version; nothing live changes here.

Overfitting guard: the number of readings tested sets the Bonferroni correction; the holdout is read once per release and only
to confirm what development found; every number on development data is labelled in-sample or walk-forward.
"""
from __future__ import annotations

import json
import math
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from . import data as ed
from . import objective as ob

ROOT = Path(__file__).resolve().parents[2]
REPORTS = ROOT / "reports"
SITE = ROOT / "backtests" / "edge" / "factor_audit.json"
DOC = ROOT / "docs" / "FACTOR_AUDIT.md"
LEDGER = ROOT / "config" / "factor_holdout.json"
ET = "America/New_York"

RHO_MERGE = 0.7
MIN_COVER = 0.8       # readings in the meta-model need a value on 80%+ of trades
MIN_COVER_ANY = 0.5   # under half the trades with a reading: too little data to judge
MAX_FEATURES = 10
MIN_QUARTERS = 4
EMBARGO = pd.Timedelta(days=1)
CONSISTENT = 0.7
L2 = 1.0
BOOT = 2000

SOURCE = {"trend": "engine/factors.py trend_group", "momentum": "engine/factors.py momentum_group", "volume": "engine/factors.py volume_group",
          "structure": "engine/factors.py structure_group", "context": "engine/factors.py context_group", "group": "engine/factors.py combine / aligned",
          "regime": "engine/factors.py regime", "volatility": "engine/factors.py volatility_info", "trade": "engine/decision.py (stop, targets, cost, room)",
          "time": "engine/setups.py prepare", "new": "edge/newfactors.py (Phase 4, validation/phase4_factors.json)"}
DIRECTIONAL_NOTE = "signed by the trade's side: + agrees with the trade"


# ------------------------------------------------------------------------------------------------------- readings
def readings(snap: dict, p: dict, side: str, entry: float, stop: float, t1: float, symbol: str) -> dict:
    """Every factor reading at the signal bar, as the engine computes it. Directional ones are multiplied by the side."""
    from ..data.costs import round_trip
    from ..engine import factors as fx
    from ..engine import indicators as ind
    from ..engine import setups as su
    from ..engine.decision import _room, levels
    s = 1 if side == "long" else -1
    b = snap["bars"]
    t, h, d = b["15m"], b["1h"], b["1d"]
    prep = su.prepare(t, snap["spec"])
    if (snap["data"] or {}).get("volume_repaired_today"):
        prep["rvol"] = None
    regs = {"15m": fx.regime(t, p), "1h": fx.regime(h, p), "1d": fx.regime(d, p)}
    mom = fx.momentum_group(t, p)
    vol = fx.volatility_info(t, p)
    lv = levels(snap, prep)
    px = float(t["Close"].iloc[-1])
    ctx = fx.context_group(snap["ctx_bars"], snap["ctx_bars"].get(snap["symbol"]), snap["is_stock"])
    groups = {"trend": fx.trend_group(d, h, p), "momentum": mom, "volume": fx.volume_group(t, prep["vwap"], prep.get("rvol")),
              "structure": fx.structure_group(px, lv, h, p), "context": ctx}
    f = {}
    for g, v in groups.items():
        f[f"group/{g} score"] = s * v["score"]
        for k, x in (v.get("parts") or {}).items():
            f[f"{g}/{k}"] = s * float(x)
    f["group/total score"] = s * fx.combine(groups, p["groups"]["weights"])
    f["group/groups aligned"] = float(len(fx.aligned(groups, s, p["groups"]["aligned_min"])))
    for tf in ("15m", "1h", "1d"):
        r = regs[tf]
        f[f"regime/ADX {tf}"] = r.get("adx")
        f[f"regime/EMA 20 slope {tf}"] = None if r.get("ema_slope_pct") is None else s * r["ema_slope_pct"]
        f[f"regime/{tf} trending with the trade"] = (1.0 if r["regime"] == ("trending up" if s > 0 else "trending down") else
                                                     -1.0 if r["regime"] == ("trending down" if s > 0 else "trending up") else 0.0)
        if tf != "15m":
            f[f"regime/ATR percentile {tf}"] = r.get("atr_pct")
    f["volatility/ATR percentile 15m"] = vol.get("atr_pct")
    f["volatility/Bollinger width percentile 15m"] = vol.get("bb_width_pct")
    f["volatility/squeeze in the last 5 bars"] = float(vol.get("squeeze", False))
    f["volume/RVOL (time of day)"] = prep.get("rvol")
    f["momentum/RSI distance from 50"] = None if mom.get("rsi") is None else abs(mom["rsi"] - 50)
    f["momentum/Stochastic RSI K"] = None if mom.get("stoch_k") is None else s * (mom["stoch_k"] - 50) / 50
    A = float(vol.get("atr") or 0.0)
    vw = prep["vwap"].iloc[-1]
    f["structure/distance from VWAP (ATRs)"] = s * (px - float(vw)) / A if A and pd.notna(vw) else None
    pdh, pdl = lv.get("pdh"), lv.get("pdl")
    f["structure/place in prior-day range"] = s * float(np.clip(2 * (px - pdl) / (pdh - pdl) - 1, -3, 3)) if pdh and pdl and pdh > pdl else None
    f["context/QQQ 5-day change %"] = None if ctx.get("qqq_5d_pct") is None else s * ctx["qqq_5d_pct"]
    f["context/VIX level"] = ctx.get("vix")
    f["context/relative strength vs QQQ %"] = None if ctx.get("rs_vs_qqq_pct") is None else s * ctx["rs_vs_qqq_pct"]
    risk = abs(entry - stop)
    f["trade/stop distance (ATRs)"] = risk / A if A else None
    cost = float(round_trip(symbol, entry))
    f["trade/cost (R)"] = cost / risk if risk else None
    f["trade/R:R to target 1 after costs"] = (abs(t1 - entry) - cost) / risk if risk else None
    room = _room(prep, d, entry, s)
    f["trade/room left today (daily ATRs)"] = room["left"] / room["atr_d"] if room and room["atr_d"] else None
    f["trade/day's range already done (daily ATRs)"] = room["done"] / room["atr_d"] if room and room["atr_d"] else None
    f["time/minutes since the open"] = prep.get("mins_since_open")
    ahead = [float(x) for k, x in lv.items() if k != "named" and isinstance(x, (int, float)) and np.isfinite(x) and s * (x - entry) > 0]
    f["new/nearest level ahead (ATRs)"] = min(abs(x - entry) for x in ahead) / A if ahead and A else None  # Phase 4
    da = ind.atr(d)
    f["volatility/daily ATR % of price"] = 100 * float(da.iloc[-1]) / px if len(da) and pd.notna(da.iloc[-1]) else None
    return {k: (None if v is None or (isinstance(v, float) and np.isnan(v)) else float(v)) for k, v in f.items()}


def _one(args) -> list:
    sym, rows = args
    from ..engine.decision import load_params
    from ..engine.snapshot import WINDOW, build_snapshot
    from .replay import _window
    from .run import _events
    p = load_params()
    out = []
    try:
        bars, ctx = ed.load(sym), ed.load_ctx(sym)
    except Exception as e:
        return [{"key": r["key"], "error": f"{type(e).__name__}: {e}"[:160]} for r in rows]
    t15, h1, d1 = bars["15m"], bars["1h"], bars["1d"]
    ev = _events()
    for r in rows:
        at = pd.Timestamp(r["as_of"])
        try:
            day0 = at.tz_convert(ET).normalize()
            snapbars = {"15m": _window(t15, at, WINDOW["15m"], 15), "1h": _window(h1, at, WINDOW["1h"], 60),
                        "1d": d1[d1.index < day0].iloc[-WINDOW["1d"] - 2:]}
            ctxb = {k: v[v.index < day0].iloc[-WINDOW["ctx"] - 2:] for k, v in ctx.items()}
            snap = build_snapshot(sym, "trade", as_of=at, bars=snapbars, ctx_bars=ctxb, events=ev, basis=0.0)
            out.append({"key": r["key"], **readings(snap, p, r["side"], r["entry"], r["stop"], r["t1"], sym)})
        except Exception as e:
            out.append({"key": r["key"], "error": f"{type(e).__name__}: {e}"[:160]})
    return out


def build_features(run_id: str, workers: int = 6, refresh: bool = False, log=print) -> pd.DataFrame:
    """trades.csv joined with every reading at the signal bar (cached in reports/<run>/features.csv.gz)."""
    d = REPORTS / run_id
    cache = d / "features.csv.gz"
    tr = pd.read_csv(d / "trades.csv")
    tr["key"] = tr["symbol"] + "|" + tr["as_of"]
    if cache.exists() and not refresh:
        f = pd.read_csv(cache)
    else:
        jobs = [(sym, g[["key", "as_of", "side", "entry", "stop", "t1"]].to_dict("records")) for sym, g in tr.groupby("symbol")]
        rows = []
        with ProcessPoolExecutor(workers) as ex:
            for i, res in enumerate(ex.map(_one, jobs), 1):
                rows += res
                if i % 10 == 0:
                    log(f"  readings: {i} of {len(jobs)} markets")
        f = pd.DataFrame(rows)
        f.to_csv(cache, index=False, compression="gzip")
    out = tr.merge(f, on="key", how="left")
    newc = d / "features_new.csv.gz"  # Phase 4 readings (newfactors.py), cached separately
    if newc.exists() and not refresh:
        nf = pd.read_csv(newc)
    else:
        from .newfactors import trade_readings
        nf = trade_readings(tr, log=log).assign(key=tr["key"].to_numpy())
        nf.to_csv(newc, index=False, compression="gzip")
    return out.merge(nf, on="key", how="left")


# --------------------------------------------------------------------------------------------------------- stats
def _z(alpha2: float) -> float:
    """Two-sided normal quantile: the z with P(|Z| > z) = alpha2 (bisection, no scipy)."""
    lo, hi = 0.0, 10.0
    for _ in range(80):
        mid = (lo + hi) / 2
        if math.erfc(mid / math.sqrt(2)) > alpha2:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def spearman(a, b, min_n: int = 30):
    a, b = np.asarray(a, float), np.asarray(b, float)
    ok = np.isfinite(a) & np.isfinite(b)
    if ok.sum() < min_n:
        return None
    ra, rb = pd.Series(a[ok]).rank().to_numpy(), pd.Series(b[ok]).rank().to_numpy()
    if ra.std() == 0 or rb.std() == 0:
        return None
    return float(np.corrcoef(ra, rb)[0, 1])


def _days(fill_utc: pd.Series) -> list:
    day = pd.to_datetime(fill_utc, utc=True).dt.tz_convert(ET).dt.date.to_numpy()
    _, inv = np.unique(day, return_inverse=True)
    order = np.argsort(inv, kind="stable")
    cuts = np.flatnonzero(np.diff(inv[order])) + 1
    return np.split(order, cuts)


def boot(groups: list, stat, k: int = 1, n: int = BOOT, seed: int = 13) -> dict:
    """Day-blocked bootstrap of stat(idx): estimate, standard error, 95% interval and a Bonferroni interval for k tests."""
    allidx = np.concatenate(groups) if groups else np.array([], int)
    est = stat(allidx)
    if est is None or len(groups) < 20:
        return {"est": est, "se": None, "ci95": [None, None], "ci_bonf": [None, None]}
    rng = np.random.default_rng(seed)
    vals = []
    for _ in range(n):
        pick = rng.integers(0, len(groups), len(groups))
        v = stat(np.concatenate([groups[i] for i in pick]))
        if v is not None and np.isfinite(v):
            vals.append(v)
    vals = np.asarray(vals)
    se = float(vals.std(ddof=1)) if len(vals) > 10 else None
    z = _z(0.05 / max(k, 1))
    r = lambda x: None if x is None else round(float(x), 4)  # noqa: E731
    return {"est": r(est), "se": r(se), "ci95": [r(np.percentile(vals, 2.5)), r(np.percentile(vals, 97.5))] if len(vals) > 10 else [None, None],
            "ci_bonf": [r(est - z * se), r(est + z * se)] if se is not None else [None, None], "z_bonf": round(z, 2)}


def fit_logit(X: np.ndarray, y: np.ndarray, lam: float = L2, iters: int = 60) -> np.ndarray:
    """L2 logistic regression by Newton steps (intercept not penalised). X is already standardised."""
    n, k = X.shape
    Xa = np.hstack([np.ones((n, 1)), X])
    w = np.zeros(k + 1)
    pen = np.r_[0.0, np.full(k, lam)]
    for _ in range(iters):
        pr = 1 / (1 + np.exp(-np.clip(Xa @ w, -30, 30)))
        g = Xa.T @ (pr - y) + pen * w
        H = Xa.T @ (Xa * (pr * (1 - pr))[:, None]) + np.diag(pen + 1e-9)
        step = np.linalg.solve(H, g)
        w -= step
        if np.abs(step).max() < 1e-9:
            break
    return w


def predict(w: np.ndarray, X: np.ndarray) -> np.ndarray:
    return 1 / (1 + np.exp(-np.clip(w[0] + X @ w[1:], -30, 30)))


def auc(p, y):
    p, y = np.asarray(p, float), np.asarray(y, int)
    if y.min() == y.max():
        return None
    r = pd.Series(p).rank().to_numpy()
    n1 = y.sum()
    return float((r[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * (len(y) - n1)))


def _std(train: np.ndarray, test: np.ndarray):
    mu = np.nanmean(train, axis=0)
    sd = np.nanstd(train, axis=0)
    sd[~np.isfinite(sd) | (sd == 0)] = 1.0
    mu[~np.isfinite(mu)] = 0.0
    a = (train - mu) / sd
    b = (test - mu) / sd
    return np.nan_to_num(a), np.nan_to_num(b)  # missing -> the training mean


def clusters(names: list, rho: pd.DataFrame, thr: float = RHO_MERGE) -> list:
    """Average-linkage agglomerative clustering on 1 - |rho|, stopped at |rho| < thr between clusters."""
    cl = [[n] for n in names]
    a = rho.abs().reindex(index=names, columns=names).to_numpy()
    while True:
        best, bi, bj = -1.0, -1, -1
        for i in range(len(cl)):
            ii = [names.index(x) for x in cl[i]]
            for j in range(i + 1, len(cl)):
                jj = [names.index(x) for x in cl[j]]
                v = np.nanmean(a[np.ix_(ii, jj)]) if np.isfinite(a[np.ix_(ii, jj)]).any() else np.nan
                if np.isfinite(v) and v > best:
                    best, bi, bj = v, i, j
        if best < thr or bi < 0:
            return cl
        cl[bi] = cl[bi] + cl[bj]
        del cl[bj]


def vif(df: pd.DataFrame) -> dict:
    X = df.to_numpy(float)
    X = np.where(np.isfinite(X), X, np.nanmedian(X, axis=0))
    sd = X.std(axis=0)
    keep = sd > 0
    out = {c: None for c in df.columns}
    cols = [c for c, k in zip(df.columns, keep) if k]
    Z = (X[:, keep] - X[:, keep].mean(axis=0)) / sd[keep]
    for j, c in enumerate(cols):
        y = Z[:, j]
        A = np.hstack([np.ones((len(Z), 1)), np.delete(Z, j, axis=1)])
        with np.errstate(all="ignore"):  # numpy 2.0 on Apple's BLAS warns spuriously on matmul
            beta, *_ = np.linalg.lstsq(A, y, rcond=None)
            r2 = 1 - ((y - A @ beta) ** 2).sum() / (y ** 2).sum()
        out[c] = round(float(1 / max(1 - r2, 1e-6)), 1)
    return out


# ------------------------------------------------------------------------------------------------------ the audit
def _quarters(df: pd.DataFrame) -> pd.Series:
    return pd.to_datetime(df["fill_utc"], utc=True).dt.tz_convert(ET).dt.tz_localize(None).dt.to_period("Q")


def folds(dev: pd.DataFrame) -> list:
    """(quarter, train index, test index): expanding window, purged and embargoed."""
    q = _quarters(dev)
    qs = sorted(q.unique())
    fill = pd.to_datetime(dev["fill_utc"], utc=True)
    exit_ = pd.to_datetime(dev["exit_utc"], utc=True)
    out = []
    for i, qq in enumerate(qs):
        if i < MIN_QUARTERS:
            continue
        start = pd.Timestamp(qq.start_time).tz_localize(ET).tz_convert("UTC")
        test = np.flatnonzero((q == qq).to_numpy())
        train = np.flatnonzero((exit_ < start - EMBARGO).to_numpy() & (fill < start).to_numpy())
        if len(test) and len(train):
            out.append((str(qq), train, test))
    return out


MECHANICAL = {"trade/cost (R)": "cost is subtracted from every trade's R, so a trade whose cost is a small share of its stop scores better by arithmetic",
              "trade/stop distance (ATRs)": "a wider stop makes the same cost a smaller share of R (Phase 2 found the same)",
              "trade/R:R to target 1 after costs": "built from the stop, target and cost"}
NON_DIRECTIONAL = ("regime/ADX", "regime/ATR percentile", "volatility/", "volume/RVOL", "momentum/RSI distance", "context/VIX level", "trade/", "time/",
                   "new/opening RVOL", "new/P(trend day)", "new/opening range width", "new/gap size", "new/day of week", "new/monthly options",
                   "new/FOMC", "new/VIX", "new/realised minus", "new/nearest level")


def directional(c: str) -> bool:
    """Signed by the trade's side (+ agrees with the trade), or a size / level with no direction."""
    return not c.startswith(NON_DIRECTIONAL)


def feature_names(df: pd.DataFrame) -> list:
    pre = ("group/", "trend/", "momentum/", "volume/", "structure/", "context/", "regime/", "volatility/", "trade/", "time/", "new/")
    return [c for c in df.columns if c.startswith(pre)]


def standalone(dev: pd.DataFrame, feats: list, fl: list, k: int) -> dict:
    r = dev["net_r"].to_numpy(float)
    q = _quarters(dev).to_numpy()
    out = {}
    oos_idx = np.concatenate([te for _, _, te in fl])
    oos = dev.iloc[oos_idx]
    groups = _days(oos["fill_utc"])
    for c in feats:
        x = dev[c].to_numpy(float)
        ic = spearman(x, r)
        per_q = {}
        for qq in sorted(set(q)):
            mk = q == qq
            v = spearman(x[mk], r[mk])
            if v is not None:
                per_q[str(qq)] = round(v, 3)
        same = [np.sign(v) == np.sign(ic) for v in per_q.values()] if ic else []
        fav = np.zeros(len(dev), bool)
        used = 0
        for _, tr, te in fl:
            tic = spearman(x[tr], r[tr])
            if not tic:
                continue
            med = np.nanmedian(x[tr])
            sgn = np.sign(tic)
            xt = x[te]
            pick = np.isfinite(xt) & (sgn * (xt - med) > 0)
            if not pick.any():
                pick = np.isfinite(xt) & (sgn * (xt - med) >= 0)
            fav[te] = pick
            used += 1
        fo, ro = fav[oos_idx], r[oos_idx]

        def lift(idx, fo=fo, ro=ro):
            f_ = fo[idx]
            return float(ro[idx][f_].mean() - ro[idx].mean()) if f_.sum() >= 10 else None
        b = boot(groups, lift, k=k)
        out[c] = {"coverage": round(float(np.isfinite(x).mean()), 3), "ic": None if ic is None else round(ic, 4), "ic_by_quarter": per_q,
                  "ic_same_sign_share": round(float(np.mean(same)), 2) if same else None, "wf_folds": used,
                  "favoured_n": int(fo.sum()), "favoured_r": round(float(ro[fo].mean()), 4) if fo.sum() else None,
                  "lift": b}
    return out


def meta(dev: pd.DataFrame, feats: list, fl: list) -> dict:
    """Walk-forward meta-labelling: P(net R > 0) from the chosen readings; drop-one refits for marginal value."""
    y = (dev["net_r"].to_numpy(float) > 0).astype(float)
    r = dev["net_r"].to_numpy(float)
    X = dev[feats].to_numpy(float)
    oos_idx = np.concatenate([te for _, _, te in fl])
    p_full = np.full(len(dev), np.nan)
    base = np.full(len(dev), np.nan)
    p_drop = {c: np.full(len(dev), np.nan) for c in feats}
    shap = np.full((len(dev), len(feats)), np.nan)
    coefs = []
    for qq, tr, te in fl:
        A, B = _std(X[tr], X[te])
        w = fit_logit(A, y[tr])
        p_full[te] = predict(w, B)
        base[te] = y[tr].mean()
        shap[te] = B * w[1:]
        coefs.append({"quarter": qq, "train_n": int(len(tr)), "test_n": int(len(te)),
                      "coef": {c: round(float(v), 4) for c, v in zip(feats, w[1:])}})
        for j, c in enumerate(feats):
            keep = [i for i in range(len(feats)) if i != j]
            wj = fit_logit(A[:, keep], y[tr])
            p_drop[c][te] = predict(wj, B[:, keep])
    yo, po, bo, ro = y[oos_idx], p_full[oos_idx], base[oos_idx], r[oos_idx]
    oos = dev.iloc[oos_idx]
    groups = _days(oos["fill_utc"])
    se_m, se_b = (po - yo) ** 2, (bo - yo) ** 2
    skill = boot(groups, lambda i: float(se_b[i].mean() - se_m[i].mean()))
    take = po > bo
    lift = boot(groups, lambda i: float(ro[i][take[i]].mean() - ro[i].mean()) if take[i].sum() >= 10 else None)
    dec = pd.qcut(pd.Series(po).rank(method="first"), 10, labels=False)
    calib = [{"decile": int(dd) + 1, "n": int((dec == dd).sum()), "predicted": round(float(po[dec == dd].mean()), 3),
              "actual": round(float(yo[dec == dd].mean()), 3), "avg_r": round(float(ro[dec == dd].mean()), 3)} for dd in range(10)]
    drop = {}
    for j, c in enumerate(feats):
        pd_ = p_drop[c][oos_idx]
        d = (pd_ - yo) ** 2 - se_m  # > 0: the Brier score is worse without this reading, so it helps
        drop[c] = boot(groups, lambda i, d=d: float(d[i].mean()), k=len(feats))
    sh = shap[oos_idx]
    start, end = str(oos["fill_utc"].min())[:10], str(oos["exit_utc"].max())[:10]
    return {"features": feats, "label": "trade wins after costs (net R > 0)", "model": f"L2 logistic regression (lambda {L2}), standardised on each training window",
            "oos_n": int(len(oos_idx)), "oos_from": start, "oos_to": end, "folds": len(fl),
            "brier_model": round(float(se_m.mean()), 4), "brier_base_rate": round(float(se_b.mean()), 4),
            "brier_skill": round(float(1 - se_m.mean() / se_b.mean()), 4), "brier_gain": skill, "auc": None if auc(po, yo) is None else round(auc(po, yo), 3),
            "win_rate_oos": round(float(yo.mean()), 3), "calibration": calib,
            "filter": {"rule": "take only trades the model rates above the training win rate", "taken_n": int(take.sum()),
                       "taken_r": round(float(ro[take].mean()), 4) if take.any() else None, "all_r": round(float(ro.mean()), 4), "lift": lift,
                       "objective_taken": ob.evaluate(oos[take], start, end) if take.any() else None,
                       "objective_all": ob.evaluate(oos, start, end)},
            "drop_one": drop, "shap_mean_abs": {c: round(float(np.nanmean(np.abs(sh[:, j]))), 4) for j, c in enumerate(feats)},
            "shap_direction": {c: (None if spearman(X[oos_idx, j], sh[:, j]) is None else round(spearman(X[oos_idx, j], sh[:, j]), 2)) for j, c in enumerate(feats)},
            "coefficients_by_quarter": coefs}


def _ledger() -> dict:
    return json.loads(LEDGER.read_text())


def split(tr: pd.DataFrame) -> tuple:
    hs = pd.Timestamp(_ledger()["start"]).tz_localize(ET).tz_convert("UTC")
    fill = pd.to_datetime(tr["fill_utc"], utc=True)
    exit_ = pd.to_datetime(tr["exit_utc"], utc=True)
    dev = tr[(exit_ < hs).to_numpy()].sort_values("fill_utc").reset_index(drop=True)
    hold = tr[(fill >= hs).to_numpy()].sort_values("fill_utc").reset_index(drop=True)
    return dev, hold, hs


def audit(run_id: str | None = None, workers: int = 6, refresh: bool = False, log=print) -> dict:
    run_id = run_id or json.loads((ROOT / "config" / "edge.json").read_text())["run_id"]
    allf = build_features(run_id, workers, refresh, log)
    err = int(allf["error"].notna().sum()) if "error" in allf else 0
    feats_all = feature_names(allf)
    dev, hold, hs = split(allf)
    fl = folds(dev)
    if not fl:
        raise SystemExit("not enough quarters of development trades for a walk-forward audit")
    log(f"Run {run_id}: {len(allf)} trades, readings failed on {err}; development {len(dev)} trades "
        f"({str(dev['fill_utc'].min())[:10]} to {str(dev['exit_utc'].max())[:10]}), holdout from {hs.date()} not read.")
    # inventory and redundancy (development data)
    cov = {c: float(dev[c].notna().mean()) for c in feats_all}
    var = {c: float(dev[c].std()) if dev[c].notna().sum() > 30 else 0.0 for c in feats_all}
    feats = [c for c in feats_all if var[c] > 0]
    judged = [c for c in feats if cov[c] >= MIN_COVER_ANY]
    rho = pd.DataFrame(index=judged, columns=judged, dtype=float)
    ranks = dev[judged].rank()
    rho = ranks.corr(min_periods=100)
    cl = clusters(judged, rho)
    well = [c for c in judged if cov[c] >= MIN_COVER]
    v = vif(dev[well])
    k = len(judged)
    log(f"  {len(feats_all)} readings, {len(judged)} with data on half the trades or more, {len(cl)} clusters at |rho| >= {RHO_MERGE}")
    st = standalone(dev, judged, fl, k)
    first_train = fl[0][1]
    r_first = dev["net_r"].to_numpy(float)[first_train]
    first_ic = {c: spearman(dev[c].to_numpy(float)[first_train], r_first) for c in judged}
    reps, member_of = {}, {}
    for grp in cl:
        cands = [c for c in grp if cov[c] >= MIN_COVER] or grp
        rep = max(cands, key=lambda c: (abs(first_ic[c] or 0), cov[c]))
        for c in grp:
            member_of[c] = rep
        reps[rep] = grp
    pool = [c for c in reps if cov[c] >= MIN_COVER]
    chosen = sorted(pool, key=lambda c: -abs(first_ic[c] or 0))[:MAX_FEATURES]
    log(f"  meta-model readings (chosen on the first training block, trades before {fl[0][0]}): {', '.join(chosen)}")
    mt = meta(dev, chosen, fl)
    rows = []
    for c in feats_all:
        g = c.split("/")[0]
        row = {"feature": c, "group": g, "source": SOURCE.get(g, ""), "coverage": round(cov[c], 3),
               "directional": directional(c), "mechanical": c in MECHANICAL, "vif": v.get(c)}
        if c not in judged:
            row.update(verdict="DROP", reason=("never varies" if var.get(c, 0) == 0 else f"a reading on only {cov[c]:.0%} of trades: too little data to judge"))
            rows.append(row)
            continue
        s = st[c]
        rep = member_of[c]
        row.update(cluster=rep, cluster_size=len(reps[rep]), ic=s["ic"], ic_same_sign_share=s["ic_same_sign_share"], favoured_n=s["favoured_n"],
                   favoured_r=s["favoured_r"], lift=s["lift"], in_meta=c in chosen,
                   drop_one=mt["drop_one"].get(c), shap=mt["shap_mean_abs"].get(c))
        lo_l = (s["lift"].get("ci_bonf") or [None])[0]
        st_ok = lo_l is not None and lo_l > 0 and (s["ic_same_sign_share"] or 0) >= CONSISTENT
        lo_d = ((mt["drop_one"].get(c) or {}).get("ci_bonf") or [None])[0]
        mg_ok = lo_d is not None and lo_d > 0
        if rep != c:
            others = rho.loc[c, rep]
            row.update(verdict="MERGE", reason=f"moves with '{rep}' (Spearman {others:+.2f}): one piece of information, keep one")
        elif st_ok or mg_ok:
            why = []
            if st_ok:
                why.append(f"out-of-sample lift {s['lift']['est']:+.3f}R a trade (Bonferroni interval {s['lift']['ci_bonf'][0]:+.3f} to {s['lift']['ci_bonf'][1]:+.3f})")
            if mg_ok:
                why.append("the meta-model's Brier score is worse without it (Bonferroni interval above zero)")
            if c in MECHANICAL:
                why.append("mechanical, not a market signal: " + MECHANICAL[c])
            row.update(verdict="KEEP", reason="; ".join(why))
        else:
            row.update(verdict="DROP", reason=(f"no measured value: out-of-sample lift {s['lift']['est']:+.3f}R (Bonferroni interval "
                                               f"{s['lift']['ci_bonf'][0]} to {s['lift']['ci_bonf'][1]})" if s["lift"].get("est") is not None
                                               else "no measured value: too few favoured trades out of sample")
                       + ("" if c not in chosen else "; removing it from the meta-model doesn't make the Brier score reliably worse"))
        rows.append(row)
    counts = {x: sum(1 for r in rows if r["verdict"] == x) for x in ("KEEP", "MERGE", "DROP")}
    pairs = sorted([(a, b, float(rho.loc[a, b])) for i, a in enumerate(judged) for b in judged[i + 1:] if pd.notna(rho.loc[a, b]) and abs(rho.loc[a, b]) >= 0.5],
                   key=lambda x: -abs(x[2]))
    oos = dev.iloc[np.concatenate([te for _, _, te in fl])]
    led = _ledger()
    out = {"run_id": run_id, "generated": str(pd.Timestamp.now(tz="UTC"))[:16], "trades": int(len(allf)), "readings_failed": err,
           "development": {"n": int(len(dev)), "from": str(dev["fill_utc"].min())[:10], "to": str(dev["exit_utc"].max())[:10],
                           "oos_n": int(len(oos)), "oos_from": str(oos["fill_utc"].min())[:10], "oos_to": str(oos["exit_utc"].max())[:10],
                           "folds": [{"quarter": q, "train_n": int(len(a)), "test_n": int(len(b))} for q, a, b in fl]},
           "holdout": {"start": led["start"], "n": int(len(hold)), "release": led["release"], "uses": led["uses"], "result": None},
           "settings": {"rho_merge": RHO_MERGE, "min_cover": MIN_COVER, "max_features": MAX_FEATURES, "min_quarters": MIN_QUARTERS,
                        "embargo_days": EMBARGO.days, "consistency": CONSISTENT, "tests": k, "z_bonferroni": round(_z(0.05 / k), 2), "bootstrap": BOOT},
           "counts": counts, "features": rows, "clusters": [{"representative": rep, "members": grp} for rep, grp in reps.items() if len(grp) > 1],
           "pairs": [{"a": a, "b": b, "rho": round(x, 2)} for a, b, x in pairs[:40]], "meta": mt,
           "caveats": [ed.SURVIVORSHIP, "Stock 15m bars come from Alpaca's IEX feed (a few % of the tape): volume readings on stocks are IEX volume.",
                       "Index and crude markets use their futures (NQ=F, CL=F).",
                       "Every number here is on development data, walk-forward by quarter; it is not the holdout."]}
    out["summary"] = summary(out)
    prev = json.loads(SITE.read_text()) if SITE.exists() else {}
    if (prev.get("holdout") or {}).get("result") and prev.get("run_id") == run_id:
        out["holdout"]["result"] = prev["holdout"]["result"]
    SITE.write_text(json.dumps(out, indent=1, default=str))
    DOC.write_text(markdown(out))
    for line in out["summary"]:
        log(line)
    return out


def summary(a: dict) -> list:
    mt, d, c = a["meta"], a["development"], a["counts"]
    f = mt["filter"]
    keep = [r["feature"] for r in a["features"] if r["verdict"] == "KEEP" and not r.get("mechanical")]
    mech = [r["feature"] for r in a["features"] if r["verdict"] == "KEEP" and r.get("mechanical")]
    lines = [f"{a['trades']} trades from run {a['run_id']}; development {d['n']} trades {d['from']} to {d['to']}, walk-forward out-of-sample "
             f"{d['oos_n']} trades {d['oos_from']} to {d['oos_to']} ({len(d['folds'])} quarters). Holdout from {a['holdout']['start']} not read.",
             f"{len(a['features'])} readings: {c['KEEP']} KEEP, {c['MERGE']} MERGE (duplicates), {c['DROP']} DROP. "
             f"{a['settings']['tests']} tested, so about {0.05 * a['settings']['tests']:.1f} would pass a plain 95% test by luck: intervals are Bonferroni-corrected (z {a['settings']['z_bonferroni']}).",
             f"Meta-model on {len(mt['features'])} readings: Brier {mt['brier_model']} vs {mt['brier_base_rate']} for the training win rate "
             f"(skill {mt['brier_skill']:+.2%}, interval on the gain {mt['brier_gain']['ci95'][0]} to {mt['brier_gain']['ci95'][1]}), AUC {mt['auc']}.",
             f"Taking only trades it rates above the base rate: {f['taken_n']} of {mt['oos_n']} trades at {f['taken_r']:+.3f}R vs {f['all_r']:+.3f}R for all "
             f"(lift {f['lift']['est']:+.3f}R, 95% interval {f['lift']['ci95'][0]} to {f['lift']['ci95'][1]}); "
             f"{(f['objective_taken'] or {}).get('r_per_month', 0):+.2f}R a month vs {f['objective_all']['r_per_month']:+.2f}R (fewer trades, not a better edge per trade)."]
    if mech:
        lines.append("KEEP, but mechanical (cost arithmetic, not a market signal): " + "; ".join(mech)
                     + ". Trades whose cost is a small share of the stop do better after costs; it repeats Phase 2's finding.")
    if keep:
        lines.append("KEEP: " + "; ".join(keep) + ". A reading that helps is a hypothesis for a new engine version, judged on the holdout once.")
    else:
        lines.append("No market reading passes: none of the trend, momentum, volume, structure, context, regime or volatility readings adds "
                     "measured out-of-sample information about a trade's result after costs.")
    meets = (f["objective_taken"] or {}).get("meets")
    lines.append("Filtered trades meet the objective." if meets else "Nothing meets the objective (100+ trades, interval above zero, drawdown limit): no trade.")
    return lines


def markdown(a: dict) -> str:
    mt = a["meta"]
    L = ["# Factor audit (Phase 3)", "", f"Generated {a['generated']} UTC from engine run `{a['run_id']}` by `python -m quantscreen.edge factors`.", ""]
    L += ["## Summary", ""] + [f"- {x}" for x in a["summary"]] + [""]
    L += ["## Data", "", f"- Trades: {a['trades']} (readings failed on {a['readings_failed']}).",
          f"- Development: {a['development']['n']} trades, {a['development']['from']} to {a['development']['to']}.",
          f"- Walk-forward out-of-sample (development): {a['development']['oos_n']} trades, {a['development']['oos_from']} to {a['development']['oos_to']}; "
          f"expanding window, at least {a['settings']['min_quarters']} training quarters, training trades close {a['settings']['embargo_days']} day before the test quarter.",
          f"- Holdout: trades from {a['holdout']['start']} ({a['holdout']['n']} trades), release {a['holdout']['release']}, uses so far: {len(a['holdout']['uses'])}."]
    L += [f"- {c}" for c in a["caveats"]] + [""]
    if a["holdout"].get("result"):
        L += ["## Holdout (read once)", ""] + [f"- {x}" for x in a["holdout"]["result"]["lines"]] + [""]
    L += ["## Verdicts", "", "| Reading | Group | Coverage | IC | Same sign | OOS lift R (Bonferroni) | Drop-one Brier | VIF | Verdict | Why |", "|---|---|---|---|---|---|---|---|---|---|"]
    order = {"KEEP": 0, "MERGE": 1, "DROP": 2}
    for r in sorted(a["features"], key=lambda r: (order[r["verdict"]], r["feature"])):
        lf = r.get("lift") or {}
        lb = lf.get("ci_bonf") or [None, None]
        do = (r.get("drop_one") or {})
        lift_s = "" if lf.get("est") is None else "%+.3f (%s to %s)" % (lf["est"], lb[0], lb[1])
        drop_s = "" if do.get("est") is None else "%+.5f" % do["est"]
        ic = "" if r.get("ic") is None else r["ic"]
        ss = "" if r.get("ic_same_sign_share") is None else r["ic_same_sign_share"]
        L.append(f"| {r['feature']} | {r['group']} | {r['coverage']:.0%} | {ic} | {ss} | {lift_s} | {drop_s} | {r.get('vif') or ''} | {r['verdict']} | {r['reason']} |")
    L += ["", "## Clusters (|Spearman| >= 0.7, average linkage)", ""]
    for c in a["clusters"]:
        L.append(f"- **{c['representative']}**: " + ", ".join(m for m in c["members"] if m != c["representative"]))
    L += ["", "## Meta-model (walk-forward)", "", f"- Readings: {', '.join(mt['features'])}.", f"- {mt['model']}; label: {mt['label']}.",
          f"- Brier {mt['brier_model']} vs base rate {mt['brier_base_rate']} (skill {mt['brier_skill']:+.2%}); AUC {mt['auc']}; out-of-sample win rate {mt['win_rate_oos']:.0%} (reported, not optimised).",
          "", "| Decile | Trades | Predicted win | Actual win | Avg R |", "|---|---|---|---|---|"]
    L += [f"| {c['decile']} | {c['n']} | {c['predicted']:.1%} | {c['actual']:.1%} | {c['avg_r']:+.3f} |" for c in mt["calibration"]]
    L += ["", "| Reading | Mean abs SHAP (log-odds) | Direction | Drop-one Brier change (Bonferroni) |", "|---|---|---|---|"]
    for c in mt["features"]:
        d = mt["drop_one"][c]
        L.append(f"| {c} | {mt['shap_mean_abs'][c]} | {mt['shap_direction'][c]} | {d['est']:+.5f} ({d['ci_bonf'][0]} to {d['ci_bonf'][1]}) |")
    L += ["", "IC: Spearman correlation of the reading with net R on development trades (in-sample). Same sign: share of quarters whose IC has the "
          "overall sign. OOS lift: in each test quarter, trades on the side of the training median the training IC favours, minus all trades that "
          "quarter. Drop-one Brier change: positive means the model is worse without the reading. Directional readings are signed by the trade's side.", ""]
    return "\n".join(L)


# --------------------------------------------------------------------------------------------------------- holdout
def holdout(run_id: str | None = None, force: bool = False, log=print) -> dict:
    """Read the holdout once for this release: the dev-trained meta-model and every KEEP reading, judged on trades it never saw."""
    a = json.loads(SITE.read_text())
    run_id = run_id or a["run_id"]
    led = _ledger()
    mine = [u for u in led["uses"] if u.get("release") == led["release"]]
    if mine and not force:
        raise SystemExit(f"the factor holdout was already used for {led['release']} on {mine[0]['date']}; a second look needs --force (logged)")
    allf = build_features(run_id, log=log)
    dev, hold, hs = split(allf)
    feats = a["meta"]["features"]
    y = (dev["net_r"].to_numpy(float) > 0).astype(float)
    A, B = _std(dev[feats].to_numpy(float), hold[feats].to_numpy(float))
    w = fit_logit(A, y)
    ph = predict(w, B)
    yh, rh = (hold["net_r"].to_numpy(float) > 0).astype(float), hold["net_r"].to_numpy(float)
    groups = _days(hold["fill_utc"])
    base = y.mean()
    gain = boot(groups, lambda i: float(((base - yh[i]) ** 2).mean() - ((ph[i] - yh[i]) ** 2).mean()))
    take = ph > base
    lift = boot(groups, lambda i: float(rh[i][take[i]].mean() - rh[i].mean()) if take[i].sum() >= 10 else None)
    start, end = str(hold["fill_utc"].min())[:10], str(hold["exit_utc"].max())[:10]
    res = {"n": int(len(hold)), "from": start, "to": end, "brier_gain": gain, "auc": auc(ph, yh), "taken_n": int(take.sum()),
           "taken_r": round(float(rh[take].mean()), 4) if take.any() else None, "all_r": round(float(rh.mean()), 4), "lift": lift,
           "objective_taken": ob.evaluate(hold[take], start, end) if take.any() else None, "objective_all": ob.evaluate(hold, start, end), "keep": {}}
    rd = dev["net_r"].to_numpy(float)
    for r in a["features"]:
        if r["verdict"] != "KEEP":
            continue
        c = r["feature"]
        x = dev[c].to_numpy(float)
        sgn, med = np.sign(spearman(x, rd) or 0), np.nanmedian(x)
        xh = hold[c].to_numpy(float)
        fav = np.isfinite(xh) & (sgn * (xh - med) > 0)
        res["keep"][c] = boot(groups, lambda i, fav=fav: float(rh[i][fav[i]].mean() - rh[i].mean()) if fav[i].sum() >= 10 else None)
    lines = [f"Holdout {start} to {end}: {len(hold)} trades, read once ({led['release']}).",
             f"Meta-model trained on all development trades: Brier gain over the base rate {gain['est']} (95% interval {gain['ci95'][0]} to {gain['ci95'][1]}), AUC {res['auc'] and round(res['auc'], 3)}.",
             f"Trades it rates above the base rate: {res['taken_n']} at {res['taken_r']}R vs {res['all_r']}R for all (lift {lift['est']}, 95% interval {lift['ci95'][0]} to {lift['ci95'][1]})."]
    for c, b in res["keep"].items():
        lines.append(f"KEEP reading '{c}': holdout lift {b['est']}R (95% interval {b['ci95'][0]} to {b['ci95'][1]}).")
    res["lines"] = lines
    led["uses"].append({"date": str(pd.Timestamp.now(tz="UTC"))[:16], "release": led["release"], "run_id": run_id, "forced": bool(force and mine)})
    LEDGER.write_text(json.dumps(led, indent=1))
    a["holdout"].update(result=res, uses=led["uses"])
    SITE.write_text(json.dumps(a, indent=1, default=str))
    DOC.write_text(markdown(a))
    for x in lines:
        log(x)
    return res
