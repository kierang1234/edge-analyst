import json
from datetime import datetime, timezone
from pathlib import Path

from quantscreen.notify import confluence_v4 as v4


def test_variants_only_use_known_filters():
    pr = json.loads(Path("setups/email/v4_variants.json").read_text())
    assert pr["split"]["date"] == "2025-06-01"
    for filters in pr["variants"].values():
        assert set(filters) <= set(v4.FILTERS)


def _res(side="long", stoch=True, ema=True, kind="FVG"):
    return {"side": side, "preferred": [("Stochastic RSI", stoch, ""), ("EMA 8 / 21 / 50", ema, "")], "overlay": {"zone": {"kind": kind}}}


def _bars(end_utc, n=200):
    t0 = int(end_utc.timestamp()) - 3600 * n
    return [{"t": t0 + i * 3600, "o": 100 + i * 0.1, "h": 101 + i * 0.1, "l": 99 + i * 0.1, "c": 100.5 + i * 0.1, "v": 1} for i in range(n)]


def test_open_windows_and_same_day():
    f = v4.features(_bars(datetime(2026, 11, 10, 10, 0, tzinfo=timezone.utc)), _res())  # last bar ends 10:00 UK
    assert f["opens"] and f["same_day"] and f["no_ob"] and f["stoch_ema"]
    g = v4.features(_bars(datetime(2026, 11, 10, 13, 0, tzinfo=timezone.utc)), _res(kind="Order block", ema=False))  # 13:00 UK: between the opens
    assert not g["opens"] and not g["no_ob"] and not g["stoch_ema"]
    h = v4.features(_bars(datetime(2026, 11, 10, 20, 0, tzinfo=timezone.utc)), _res())  # 20:00 UK: 1h left
    assert not h["same_day"]
