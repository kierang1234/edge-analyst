"""Strategy library data adapters: parsing and public_utc stamping, on canned data (no network)."""
import io
import json
import warnings
import zipfile

import numpy as np
import pandas as pd
import pytest

from quantscreen.lib.data import cot, eia, filings, finra_si, fred, gdelt, manual, yahoo_events
from quantscreen.lib.data.base import ET

warnings.filterwarnings("ignore")
T = pd.Timestamp


def test_fred_published_next_business_day():
    raw = b"observation_date,DFII10\n2026-11-25,1.80\n2026-11-26,.\n2026-11-27,1.82\n"
    df = fred.series("DFII10", get=lambda u: raw)
    assert list(df["value"]) == [1.80, 1.82]  # holiday dot dropped
    # Wed 25 Nov -> Fri 27 Nov (Thanksgiving skipped) 16:30 New York = 21:30 UTC
    assert df["public_utc"].iloc[0] == T("2026-11-27 21:30", tz="UTC")
    assert df["public_utc"].iloc[1] == T("2026-11-30 21:30", tz="UTC")  # Fri -> Mon


def test_eia_release_times_and_holiday_weeks():
    we = pd.Series(pd.to_datetime(["2026-12-04", "2026-11-20", "2026-07-03"]))
    crude = eia._release(we, 2, "10:30")
    assert crude.iloc[0] == T("2026-12-09 15:30", tz="UTC")  # Wed, EST
    assert crude.iloc[2] == T("2026-07-08 14:30", tz="UTC")  # Wed, EDT
    gas = eia._release(we, 3, "10:30")
    assert gas.iloc[1] == T("2026-11-27 15:30", tz="UTC")  # Thanksgiving week: stamped a day later (never early)


def test_eia_surprise_uses_only_earlier_years():
    weeks = pd.date_range("2015-01-02", "2026-12-04", freq="W-FRI")
    rng = np.random.default_rng(1)
    df = pd.DataFrame({"week_end": weeks, "value": np.cumsum(rng.normal(0, 1, len(weeks)))})
    a = eia.surprise(df)
    later = df.copy()
    later.loc[later["week_end"] >= "2026-01-01", "value"] += 1000  # change the future only
    b = eia.surprise(later)
    m = a["week_end"] < "2025-12-25"
    pd.testing.assert_series_equal(a.loc[m, "surprise_z"], b.loc[m, "surprise_z"])
    assert a["surprise_z"].iloc[:260].isna().all()  # first 5 years: not enough history


def _cot_zip(rows):
    cols = list(cot.COLS)
    buf = io.StringIO()
    pd.DataFrame(rows, columns=cols).to_csv(buf, index=False)
    z = io.BytesIO()
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("annual.txt", buf.getvalue())
    return z.getvalue()


def test_cot_release_friday_and_shutdown_flag():
    raw = _cot_zip([["GOLD - COMEX", "2026-12-01", "088691", 500000, 200000, 50000, 10, 20],
                    ["GOLD - COMEX", "2025-10-07", "088691", 500000, 200000, 50000, 10, 20],
                    ["GOLD - COMEX", "2023-11-21", "088691", 500000, 200000, 50000, 10, 20]])
    df = cot.parse(raw).set_index("as_of")
    assert df.loc["2026-12-01", "public_utc"] == T("2026-12-04 20:30", tz="UTC")
    assert df.loc["2023-11-21", "public_utc"] == T("2023-11-24 20:30", tz="UTC")  # day after Thanksgiving is a business day
    assert bool(df.loc["2025-10-07", "public_uncertain"]) and not bool(df.loc["2026-12-01", "public_uncertain"])
    assert df.loc["2026-12-01", "spec_net"] == 150000


def test_cot_percentile_past_only():
    as_of = pd.date_range("2018-01-02", periods=300, freq="W-TUE")
    df = pd.DataFrame({"as_of": as_of, "spec_net": np.arange(300.0)})
    p = cot.percentile(df)
    assert p.iloc[:124].isna().all() and p.iloc[-1] > 99  # rising series: always at the top of its own past


def test_finra_public_seven_business_days_after_settlement():
    raw = json.dumps([{"symbolCode": "GME", "settlementDate": "2026-11-14", "currentShortPositionQuantity": 1000,
                       "averageDailyVolumeQuantity": 100, "daysToCoverQuantity": 10.0}]).encode()
    df = finra_si.parse(raw)
    # Sat 14 Nov -> 7 business days with Thanksgiving: Mon 16 .. Wed 25 -> 18:00 New York
    assert df["public_utc"].iloc[0] == T("2026-11-25 23:00", tz="UTC")
    assert finra_si.parse(b"[]").empty


def test_earnings_sessions_and_unknown_time():
    idx = pd.DatetimeIndex([T("2026-10-29 16:30", tz=ET), T("2026-07-30 06:00", tz=ET), T("2026-04-30 00:00", tz=ET)],
                           name="Earnings Date")
    raw = pd.DataFrame({"EPS Estimate": [1.0, 1.0, 1.0], "Reported EPS": [1.2, 0.9, np.nan], "Surprise(%)": [20, -10, np.nan]},
                       index=idx)
    df = yahoo_events.earnings("aapl", fetch=lambda s: raw).set_index("session")
    assert df.loc["AMC", "public_utc"] == T("2026-10-29 20:30", tz="UTC")
    assert df.loc["BMO", "public_utc"] == T("2026-07-30 10:00", tz="UTC")
    assert df.loc["unknown", "public_utc"] == T("2026-04-30 20:05", tz="UTC")  # unknown time: after the close
    assert df.loc["AMC", "surprise_pct"] == 20


def test_ratings_usable_next_business_day_open():
    raw = pd.DataFrame({"Firm": ["X"], "ToGrade": ["Buy"], "FromGrade": ["Hold"], "Action": ["up"],
                        "priceTargetAction": ["Raises"], "currentPriceTarget": [110.0], "priorPriceTarget": [100.0]},
                       index=pd.DatetimeIndex([T("2026-12-04 07:15")], name="GradeDate"))
    df = yahoo_events.ratings("MSFT", fetch=lambda s: raw)
    assert df["public_utc"].iloc[0] == T("2026-12-07 14:30", tz="UTC")  # Fri -> Mon 09:30 New York
    assert df["pt_change_pct"].iloc[0] == pytest.approx(10)
    raw.index = pd.DatetimeIndex([T("2026-11-10")], name="GradeDate")
    raw["priorPriceTarget"] = 0.0
    df = yahoo_events.ratings("MSFT", fetch=lambda s: raw)
    assert df["public_utc"].iloc[0] == T("2026-11-11 14:30", tz="UTC")  # Veterans Day: NYSE open (federal holiday)
    assert np.isnan(df["pt_change_pct"].iloc[0])


def test_nyse_calendar():
    from quantscreen.lib.data.base import NYSECalendar
    h = set(NYSECalendar().holidays("2026-01-01", "2026-12-31").strftime("%m-%d"))
    assert {"01-01", "04-03", "06-19", "07-03", "11-26", "12-25"} <= h and "10-12" not in h and "11-11" not in h


def test_gdelt_seen_time():
    raw = json.dumps({"articles": [{"url": "u", "title": "t", "seendate": "20261204T153000Z", "domain": "d", "language": "English"}]})
    df = gdelt.search("x", "2026-12-01", "2026-12-05", get=lambda u: raw.encode())
    assert df["public_utc"].iloc[0] == T("2026-12-04 15:30", tz="UTC")
    assert gdelt.parse(b"not json").empty
    assert "startdatetime=20261201000000" in gdelt.url("q", T("2026-12-01"), T("2026-12-02"))


def test_eight_k_acceptance_time_and_type():
    sub = {"filings": {"recent": {"form": ["8-K", "10-Q", "8-K"], "acceptanceDateTime": ["2026-11-09T21:30:40.000Z"] * 3,
                                  "items": ["2.02,9.01", "", "9.01"], "accessionNumber": ["a", "b", "c"]}, "files": []}}
    df = filings.eight_k("AAPL", 320193, get=lambda u: json.dumps(sub).encode())
    assert list(df["accession"]) == ["a", "c"]
    assert list(df["type"]) == ["results", "other"]
    assert df["public_utc"].iloc[0] == T("2026-11-09 21:30:40", tz="UTC")


def test_opec_template_and_validation(tmp_path):
    assert manual.opec().empty
    p = tmp_path / "o.csv"
    p.write_text("public_utc,meeting,decision,change_kbd,source_url,notes\n2023-04-02,x,cut,-1160,u,\n")
    with pytest.raises(ValueError):
        manual.opec(p)  # date without a time
    p.write_text("public_utc,meeting,decision,change_kbd,source_url,notes\n2023-04-02T14:00:00Z,x,cut,-1160,u,\n")
    assert manual.opec(p)["public_utc"].iloc[0] == T("2023-04-02 14:00", tz="UTC")
