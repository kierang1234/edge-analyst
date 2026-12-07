"""EIA weekly inventories from EIA's public history files (no key).

- Crude: WCESTUS1 (US commercial crude stocks excl. SPR, thousand barrels), week ending Friday, released Wednesday 10:30
  New York (Thursday 11:00 when a federal holiday falls in the release week; we stamp the later time whenever the week has
  a holiday, so nothing is used early).
- Natural gas: lower-48 working gas in storage (Bcf), week ending Friday, released Thursday 10:30 New York (holiday weeks:
  stamped a business day later).

`surprise()` is the brief's proxy: this week's change minus the average change for the same ISO week over the previous
5 years, divided by the standard deviation of those changes. True analyst consensus has no free history.
"""
from __future__ import annotations

import io

import numpy as np
import pandas as pd

from pandas.tseries.holiday import USFederalHolidayCalendar

from .base import BDAY, check, et_time, http_get

CRUDE_URL = "https://www.eia.gov/dnav/pet/hist_xls/WCESTUS1w.xls"
GAS_URL = "https://ir.eia.gov/ngs/ngshistory.xls"


def _release(week_end: pd.Series, weekday: int, hhmm: str) -> pd.Series:
    """Nominal release day (weekday after the Friday week end); a federal holiday Mon..release day pushes it a business day."""
    we = pd.to_datetime(week_end).dt.normalize()
    nominal = we + pd.to_timedelta((weekday - we.dt.weekday) % 7, unit="D")
    monday = nominal - pd.to_timedelta(nominal.dt.weekday, unit="D")
    hol = set(USFederalHolidayCalendar().holidays(monday.min() - pd.Timedelta(days=7), nominal.max() + pd.Timedelta(days=7)))
    late = [any((m + pd.Timedelta(days=i)) in hol for i in range((n - m).days + 1)) for m, n in zip(monday, nominal)]
    rel = nominal + pd.to_timedelta(np.where(late, 1, 0), unit="D")
    rel = rel.apply(lambda d: d + 0 * BDAY)
    return et_time(rel, hhmm)


def _sheet(raw: bytes, sheet: str | int, skip: int) -> pd.DataFrame:
    return pd.read_excel(io.BytesIO(raw), sheet_name=sheet, skiprows=skip, engine="xlrd")


def parse_crude(raw: bytes) -> pd.DataFrame:
    df = _sheet(raw, "Data 1", 2)
    df = df.iloc[:, :2].set_axis(["week_end", "value"], axis=1).dropna()
    df["week_end"] = pd.to_datetime(df["week_end"])
    df["series"] = "crude_stocks_kbbl"
    df["public_utc"] = _release(df["week_end"], 2, "10:30").array
    return check(df[["series", "week_end", "value", "public_utc"]])


def parse_gas(raw: bytes) -> pd.DataFrame:
    x = pd.read_excel(io.BytesIO(raw), sheet_name=None, engine="xlrd")
    # The lower-48 total column is the one named like "Lower 48"/"Total"; the first sheet with a date column holds it.
    for _, sh in x.items():
        for skip in range(0, 8):
            hdr = sh.iloc[skip] if skip < len(sh) else None
            if hdr is None:
                continue
            names = [str(v) for v in hdr.values]
            tot = [i for i, n in enumerate(names) if "lower 48" in n.lower() or n.strip().lower() == "total"]
            if tot:
                body = sh.iloc[skip + 1:, [0, tot[0]]].set_axis(["week_end", "value"], axis=1)
                body["week_end"] = pd.to_datetime(body["week_end"], errors="coerce")
                body["value"] = pd.to_numeric(body["value"], errors="coerce")
                body = body.dropna()
                if len(body) > 50:
                    body["series"] = "gas_storage_bcf"
                    body["public_utc"] = _release(body["week_end"], 3, "10:30").array
                    return check(body[["series", "week_end", "value", "public_utc"]])
    raise ValueError("gas storage total column not found")


def crude(get=None) -> pd.DataFrame:
    return parse_crude((get or http_get)(CRUDE_URL))


def gas(get=None) -> pd.DataFrame:
    return parse_gas((get or http_get)(GAS_URL))


def surprise(df: pd.DataFrame, years: int = 5) -> pd.DataFrame:
    """Change vs the same ISO week's changes over the previous `years` years (only earlier weeks: no look-ahead)."""
    d = df.sort_values("week_end").copy()
    d["change"] = d["value"].diff()
    d["iso_week"] = d["week_end"].dt.isocalendar().week.astype(int)
    d["year"] = d["week_end"].dt.year
    z, base = [], []
    for _, r in d.iterrows():
        past = d[(d["iso_week"] == r["iso_week"]) & (d["year"] < r["year"]) & (d["year"] >= r["year"] - years)]["change"].dropna()
        if len(past) < years or pd.isna(r["change"]):
            z.append(np.nan); base.append(np.nan); continue
        sd = past.std(ddof=1)
        base.append(past.mean())
        z.append((r["change"] - past.mean()) / sd if sd > 0 else np.nan)
    d["seasonal_avg_change"], d["surprise_z"] = base, z
    return d.drop(columns=["iso_week", "year"])
