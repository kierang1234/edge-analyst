"""Hand-kept event tables (no free feed): data/manual/opec_decisions.csv.

Columns: public_utc (ISO time in UTC when the decision was announced, e.g. 2023-04-02T14:00:00Z), meeting, decision
(cut / hike / hold / extend), change_kbd (thousand barrels a day, negative = cut), source_url, notes. The file ships empty:
the user fills it from OPEC press releases. Rows without a time can't be used (a date alone would allow look-ahead)."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from .base import check

OPEC = Path(__file__).resolve().parents[3] / "data" / "manual" / "opec_decisions.csv"
DECISIONS = {"cut", "hike", "hold", "extend"}


def opec(path: Path | str = OPEC) -> pd.DataFrame:
    df = pd.read_csv(path)
    if df.empty:
        df["public_utc"] = pd.to_datetime(df["public_utc"], utc=True)
        return df
    bad = df[~df["decision"].str.lower().isin(DECISIONS)]
    if len(bad):
        raise ValueError(f"unknown decision in rows {list(bad.index)}")
    if df["public_utc"].astype(str).str.len().lt(16).any():
        raise ValueError("public_utc needs a time, not just a date")
    df["public_utc"] = pd.to_datetime(df["public_utc"], utc=True)
    return check(df)
