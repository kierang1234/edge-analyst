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
