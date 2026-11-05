"""Development / holdout split. The holdout start per timeframe is 70% of the way through QQQ's
stored history, fixed the first time it's computed (backtests/holdout.json) and never moved."""
from __future__ import annotations

import json
import time
from pathlib import Path

import pandas as pd

from ..data.store import BarStore

ROOT = Path(__file__).resolve().parents[2]
HOLDOUT_FILE = ROOT / "backtests" / "holdout.json"
DEV_SHARE = 0.70


class HoldoutError(RuntimeError):
    pass


def holdout_start(tf: str, store: BarStore | None = None, path: Path | None = None) -> pd.Timestamp:
    path = path or HOLDOUT_FILE
    data = json.loads(path.read_text()) if path.exists() else {}
    if tf not in data:
        q = (store or BarStore()).load("QQQ", tf)
        if q.empty:
            raise HoldoutError(f"No QQQ {tf} data to set the holdout from: run python -m quantscreen.data update")
        first, last = q.index[0], q.index[-1]
        cut = first + (last - first) * DEV_SHARE
        cut = cut.normalize() if tf in ("1d", "1w") else cut.floor("D")  # start the holdout on a day boundary
        data[tf] = {"holdout_start": cut.isoformat(), "set_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                    "qqq_span": [first.isoformat(), last.isoformat()], "used": []}
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2) + "\n")
    return pd.Timestamp(data[tf]["holdout_start"])


def load_dev(symbol: str, tf: str, store: BarStore | None = None, provider: str = "yahoo",
             end: pd.Timestamp | None = None) -> pd.DataFrame:
    """Bars strictly before the holdout start. Asking for anything later raises."""
    store = store or BarStore()
    cut = holdout_start(tf, store)
    if end is not None and end >= cut:
        raise HoldoutError(f"{tf} data from {cut.date()} on is held out for validation (Prompt 5)")
    df = store.load(symbol, tf, provider, end=cut - pd.Timedelta(seconds=1))
    assert df.empty or df.index[-1] < cut
    return df


def claim_holdout(setup_id: str, cfg_hash: str, tf: str, force: bool = False, path: Path | None = None) -> None:
    """Record that this setup config is about to see the holdout. A second claim for the same config
    raises unless force=True (which is recorded too, and reported)."""
    path = path or HOLDOUT_FILE
    data = json.loads(path.read_text())
    if tf not in data:
        raise HoldoutError(f"No holdout set for {tf}")
    used = data[tf].setdefault("used", [])
    prior = [u for u in used if u["setup"] == setup_id and u["config_hash"] == cfg_hash]
    if prior and not force:
        raise HoldoutError(f"{setup_id} ({cfg_hash}) already used the {tf} holdout on {prior[0]['at']}: "
                           "any re-run is a new hypothesis and needs fresh data")
    used.append({"setup": setup_id, "config_hash": cfg_hash, "at": time.strftime("%Y-%m-%d %H:%M:%S"),
                 "forced_repeat": bool(prior)})
    path.write_text(json.dumps(data, indent=2) + "\n")


def load_full(symbol: str, tf: str, store: BarStore | None = None, provider: str = "yahoo") -> pd.DataFrame:
    """Development + holdout bars. Only for a run that has claimed the holdout (indicators need the
    earlier bars to warm up; trades are kept only if signalled on or after the holdout start)."""
    return (store or BarStore()).load(symbol, tf, provider)
