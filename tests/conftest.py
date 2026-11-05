import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def make_sessions(days: int, start: str = "2026-03-02", tf_min: int = 15, vol_scale=None, seed: int = 0) -> pd.DataFrame:
    """Synthetic regular-session bars (09:30-16:00 New York) on weekdays, U-shaped volume."""
    rng = np.random.default_rng(seed)
    out = []
    d = pd.Timestamp(start)
    made = 0
    while made < days:
        if d.dayofweek < 5:
            idx = pd.date_range(d + pd.Timedelta(hours=9, minutes=30), d + pd.Timedelta(hours=16) - pd.Timedelta(minutes=tf_min),
                                freq=f"{tf_min}min", tz="America/New_York")
            k = np.arange(len(idx))
            u = 1 + 2 * ((k - k.mean()) / k.max()) ** 2  # heavier at the open and close
            scale = vol_scale(made) if vol_scale else 1.0
            px = 100 + rng.normal(0, 0.1, len(idx)).cumsum()
            out.append(pd.DataFrame({"Open": px, "High": px + 0.1, "Low": px - 0.1, "Close": px,
                                     "Volume": 1000 * u * scale}, index=idx.tz_convert("UTC")))
            made += 1
        d += pd.Timedelta(days=1)
    return pd.concat(out)


@pytest.fixture
def sessions():
    return make_sessions
