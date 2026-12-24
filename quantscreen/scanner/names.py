"""Names and Dublin time for the scanner's e-mails and pages. No chart library here: the website doesn't have one."""
from __future__ import annotations

import pandas as pd

DUB = "Europe/Dublin"
NAMES = {"US100": ("US Tech 100", "QQQ fund"), "GOLD": ("Gold", "GLD fund"), "OIL": ("Crude oil", "USO fund")}
STRATEGY = {"sweep": "Liquidity sweep, then break of structure", "smt": "SMT divergence, then break of structure", "power_of_3": "Power of 3"}


def dub(t, fmt="%H:%M") -> str:
    return pd.Timestamp(t).tz_convert(DUB).strftime(fmt)
