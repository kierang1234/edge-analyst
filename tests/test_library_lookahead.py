"""Strategy library A-S: no look-ahead.

For each strategy, take up to 4 of its signals from a run on all data. Re-run with EVERYTHING after (signal bar close + one bar)
removed before any feature is computed: raw bars, filings, earnings, ratings, short interest, insider trades, COT, EIA, yields.
- The signal must reappear unchanged (time, side, stop, entry).
- The truncated run must not produce any signal (closing before the cut) that the full run doesn't have.
A rule that peeks at later bars fails one or the other. `test_planted_leak_is_caught` proves the harness catches one.

Uses the local bar store (data/bars.db) and the fetched caches (data/lib_cache/); skipped where they don't exist (e.g. CI)."""
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(not (ROOT / "data" / "bars.db").exists() or not (ROOT / "data" / "lib_cache" / "eightk.pkl").exists(),
                                reason="needs the local bar store and data/lib_cache")
TF_MIN = {"1m": 1, "5m": 5, "15m": 15, "1h": 60}


def _clear(S, C, D):
    for fn in (C.intraday, C.hourly, C.four_hour, D.daily, D.intraday, D.four_hour, C.insider, C.macro_events, D.context):
        if hasattr(fn, "cache_clear"):
            fn.cache_clear()
    for d in (S._COTP, S._BREADTH, S._HIT, S._CU):
        d.clear()


def _cut_obj(x, t):
    if isinstance(x, pd.DataFrame) and "public_utc" in x:
        return x[x["public_utc"] < t]
    if isinstance(x, dict) and x and all(isinstance(v, pd.DataFrame) for v in list(x.values())[:3]):
        return {k: _cut_obj(v, t) for k, v in x.items()}
    return x


def _signals(cell, key, v, cut, monkeypatch) -> dict:
    """{(market, signal bar open): (side, stop, entry, bar minutes)}"""
    from research.harness import data as D
    from research.library import common as C
    from research.library import fetch as F
    from research.library import strategies as S
    _clear(S, C, D)
    if cut is not None:
        store = D.store()
        orig_load = type(store).load

        def load(self, symbol, tf, provider, *a, **k):
            df = orig_load(self, symbol, tf, provider, *a, **k)
            if df is None or df.empty:
                return df
            # only bars COMPLETED by the cut; a daily bar is complete after the 16:00 New York close (21:00 UTC covers both clocks)
            width = pd.Timedelta(hours=21) if tf == "1d" else pd.Timedelta(days=7) if tf == "1w" else pd.Timedelta(minutes=TF_MIN[tf])
            return df[df.index + width <= cut]
        monkeypatch.setattr(type(store), "load", load)
        orig_cache = F.load
        monkeypatch.setattr(C, "cache_load", lambda name: _cut_obj(orig_cache(name), cut))
        orig_ins = C.insider.__wrapped__
        monkeypatch.setattr(C, "insider", lambda: (lambda d: d[d["public_utc"] < cut])(orig_ins()))
    try:
        fr, od = cell["fn"](key, v)
    finally:
        monkeypatch.undo()
    frames = fr if isinstance(fr, dict) else {"_": fr}
    ods = od if isinstance(od, dict) else {"_": od}
    out = {}
    for s, f in frames.items():
        width = int(f.attrs.get("bar_min") or np.median(np.diff(f.index.asi8)) / 6e10)
        for o in ods.get(s, []):
            nxt = f.index[o["i"] + 1] if o["i"] + 1 < len(f) else f.index[o["i"]] + pd.Timedelta(minutes=width)
            out[(s, f.index[o["i"]])] = (o["side"], round(float(o.get("stop") or 0), 6), round(float(o.get("entry") or 0), 6), width, nxt)
    _clear(S, C, D)
    return out


def check(cell, key, v, monkeypatch, n_cuts=4):
    full = _signals(cell, key, v, None, monkeypatch)
    if not full:
        return None
    ks = sorted(full)
    picks = [ks[int(x)] for x in np.linspace(0, len(ks) - 1, min(n_cuts, len(ks)))]
    for k in picks:
        width = pd.Timedelta(minutes=full[k][3])
        cut = full[k][4] + width  # the signal bar and the next (fill) bar are complete; nothing later exists
        part = _signals(cell, key, v, cut, monkeypatch)
        assert part.get(k, (None,))[:4] == full[k][:4], f"signal {k} changed or vanished when later data was removed: {part.get(k)} vs {full[k]}"
        extra = [x for x in part if x[1] < k[1] and x not in full]
        assert not extra, f"truncated data produced signals the full run doesn't have: {extra[:3]}"
    return len(picks)


def _cells():
    from research.library import strategies as S
    seen, out = set(), []
    for c in S.registry():
        tag = (c["id"], list(c["groups"])[0].split(":")[0])
        if tag in seen and c["id"] not in ("J", "M"):
            continue
        seen.add(tag)
        out.append(pytest.param(c, id=f"{c['id']}-{list(c['groups'])[0]}"))
    return out


PREFERRED = ["NVDA", "TSLA", "AMD", "AAPL", "META", "AMZN", "MSFT", "NFLX", "PLTR", "MSTR", "SMCI", "COIN"]


@pytest.mark.parametrize("cell", _cells())
def test_no_lookahead(cell, monkeypatch):
    keys = next(iter(cell["groups"].values()))
    hint = {"C": ["PAYX"], "E": ["ADBE"], "G": ["ALNY"]}.get(cell["id"], [])  # markets known to have signals
    order = hint + [k for k in PREFERRED if k in keys] + [k for k in keys if k not in PREFERRED and k not in hint]
    for v in (cell["menu"][-1], cell["menu"][0], *cell["menu"][1:-1]):
        for key in order[:6]:
            if check(cell, key, v, monkeypatch):
                return
    pytest.skip("no signal found on the first markets / variants tried (nothing to check)")


def test_planted_leak_is_caught(monkeypatch):
    """A K variant that keeps only trades whose day ends lower (a future close) must fail the check."""
    from research.library import common as C
    from research.library import strategies as S
    orig = S.K

    def leaky(sym, v):
        f, od = orig(sym, v)
        c = f["Close"].to_numpy()
        eod = C.last_bar_by(f)
        return f, [o for o in od if c[eod[o["i"]]] * o["side"] > c[o["i"]] * o["side"]]
    cell = dict([c for c in S.registry() if c["id"] == "K"][0], fn=leaky)
    with pytest.raises(AssertionError):
        check(cell, "QQQ", cell["menu"][-1], monkeypatch, n_cuts=8)
