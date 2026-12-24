"""Stage 5: results in R, Take / Skip, the weekly report. No network; the journal is a file in tmp_path."""
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from quantscreen.data.sessions import ET
from quantscreen.journal import Journal
from quantscreen.scanner import choices as C
from quantscreen.scanner import report as REP
from quantscreen.scanner import track as T
from quantscreen.scanner.store import AlertStore, code

ROOT = Path(__file__).resolve().parents[1]
CFG = json.loads((ROOT / "research/live_scanner/prereg.json").read_text())

DAY = pd.Timestamp("2026-12-01", tz=ET)
ENTRY = pd.Timestamp("2026-12-01 11:00:20", tz=ET).tz_convert("UTC")
LATER = pd.Timestamp("2026-12-01 18:00", tz=ET).tz_convert("UTC")


def alert(n=0, side=1, tf="15m", **k):
    e, s, t = (99.0, 98.0, 102.0) if side > 0 else (101.0, 102.0, 98.0)
    return {"id": f"US100|{side}|{n}", "day": "2026-12-01", "market": "US100", "side": side, "strategy": "sweep", "tf": tf, "rule": "B", "state": "ENTRY", "reason": "", "sent": True,
            "known_utc": "2026-12-01T15:30:00+00:00", "watch_utc": "2026-12-01T15:45:00+00:00", "entry_utc": ENTRY.isoformat(), "end_utc": None,
            "payload": {"entry": e, "stop": s, "target": t, "cost_pct": 0.0, "categories": ["sweep", "structure and zone", "momentum"]}, **k}


def minutes(moves: dict, days=1, upto=None, base=99.0):
    """1m candles at `base`; moves: 'HH:MM' (or 'day HH:MM') -> (low, high)."""
    idx = pd.DatetimeIndex(np.concatenate([pd.date_range(d + pd.Timedelta(hours=9, minutes=30), periods=390, freq="1min").tz_convert("UTC").values
                                           for d in pd.bdate_range(DAY, periods=days)])).tz_localize("UTC")
    d = pd.DataFrame({"Open": base, "High": base + .01, "Low": base - .01, "Close": base, "Volume": 1.0}, index=idx)
    for t, (lo, hi) in moves.items():
        k = pd.Timestamp(f"2026-12-0{t}" if " " in t else f"2026-12-01 {t}", tz=ET).tz_convert("UTC")
        d.loc[k, ["Low", "High"]] = lo, hi
    return d if upto is None else d[d.index < pd.Timestamp(f"2026-12-01 {upto}", tz=ET)]


def go(a, d, now=LATER):
    return T.follow(a, d, CFG, now)


# ---- results
def test_target_stop_and_time():
    x = go(alert(), minutes({"12:00": (99, 102.1)}))
    assert x["outcome"] == "won" and x["r"] == pytest.approx(3) and x["result"]["fill_utc"].startswith("2026-12-01T16:03")
    x = go(alert(), minutes({"12:00": (97.9, 99)}))
    assert x["outcome"] == "lost" and x["r"] == pytest.approx(-1) and x["result"]["why"] == "stopped out"
    x = go(alert(), minutes({}))
    assert x["r"] == pytest.approx(0) and "time" in x["result"]["why"]


def test_a_minute_touching_both_is_a_loss():
    assert go(alert(), minutes({"12:00": (97.5, 102.5)}))["r"] == pytest.approx(-1)
    assert go(alert(side=-1), minutes({"12:00": (97.5, 102.5)}, base=101.0))["r"] == pytest.approx(-1)


def test_the_two_minutes_after_the_alert():
    x = go(alert(), minutes({"11:01": (97.9, 99)}))
    assert x["r"] == pytest.approx(-1) and "before" in x["result"]["why"]           # stopped before it could be filled still counts
    x = go(alert(), minutes({"11:01": (99, 102.1)}))
    assert x["outcome"] == "no trade" and x["r"] is None


def test_costs_come_off():
    a = alert()
    a["payload"]["cost_pct"] = 0.1
    assert go(a, minutes({"12:00": (99, 102.1)}))["r"] == pytest.approx(3 - .099, abs=1e-3)


def test_an_open_one_waits():
    early = pd.Timestamp("2026-12-01 12:16", tz=ET).tz_convert("UTC")
    assert go(alert(), minutes({}, upto="11:00"), early) is None
    assert go(alert(), minutes({}, upto="11:02"), early) is None
    assert go(alert(), minutes({}, upto="12:00"), early) is None
    assert go(alert(), minutes({"11:30": (97, 99)}, upto="12:00"), early)["outcome"] == "lost"
    assert go(alert(), minutes({}), pd.Timestamp("2026-12-01 16:10", tz=ET).tz_convert("UTC")) is None      # last candles still on their way


def test_a_1h_setup_is_held_up_to_five_sessions():
    a = alert(tf="1h")
    assert go(a, minutes({}, days=3), pd.Timestamp("2026-12-03 18:00", tz=ET).tz_convert("UTC")) is None
    x = go(a, minutes({"4 10:00": (99, 102.5)}, days=5), pd.Timestamp("2026-12-07 18:00", tz=ET).tz_convert("UTC"))
    assert x["outcome"] == "won" and 2.5 < x["r"] < 3                                # three nights' fees
    x = go(a, minutes({}, days=5), pd.Timestamp("2026-12-07 18:00", tz=ET).tz_convert("UTC"))
    assert "time" in x["result"]["why"] and x["exit_utc"].startswith("2026-12-07")


def test_settle_saves_once_and_retries_after_an_error(tmp_path):
    s = AlertStore(tmp_path / "a.db")
    s.save(alert()), s.save({**alert(1), "state": "CANCELLED", "entry_utc": None})

    def down(*a):
        raise OSError
    logs = []
    assert T.settle(s, down, CFG, LATER, logs.append) == 0 and "waits" in logs[0]
    f = lambda m, a, b: minutes({"12:00": (99, 102.1)})
    assert T.settle(s, f, CFG, LATER, logs.append) == 1 and T.settle(s, f, CFG, LATER) == 0
    r = s.rows("outcome IS NOT NULL")
    assert len(r) == 1 and r[0]["r"] == 3 and r[0]["result"]["why"] == "target reached"


def test_old_stores_gain_the_new_columns(tmp_path):
    import sqlite3
    old = ("CREATE TABLE scanner_alerts (id TEXT PRIMARY KEY, day TEXT, market TEXT, side INTEGER, strategy TEXT, tf TEXT, rule TEXT, state TEXT, reason TEXT, sent INTEGER, "
           "known_utc TEXT, watch_utc TEXT, entry_utc TEXT, end_utc TEXT, payload TEXT, updated_utc TEXT)")
    for f in ("a.db", "j.db"):
        with sqlite3.connect(tmp_path / f) as c:
            c.execute(old)
    s = AlertStore(tmp_path / "a.db")
    s.save(alert())
    assert s.copy_online(Journal(tmp_path / "j.db")) == 1 and C.get(code(alert()["id"]), Journal(tmp_path / "j.db"))[0]["r"] is None


# ---- Take / Skip
@pytest.fixture
def site(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.scanner_page import router
    monkeypatch.setattr(C, "_secret", lambda: b"test-only")
    j = Journal(tmp_path / "j.db")
    monkeypatch.setattr(C, "_journal", lambda x=None: j)
    s = AlertStore(tmp_path / "a.db")
    s.save(alert())
    s.copy_online(j)
    app = FastAPI()
    app.include_router(router)
    url = C.links(alert()["id"])["take"].replace(C.SITE, "")
    return TestClient(app), url, s, j


def test_opening_a_link_records_nothing_and_pressing_does(site):
    web, url, _, j = site
    c = code(alert()["id"])
    r = web.get(url)
    assert r.status_code == 200 and "US Tech 100, BUY idea" in r.text and "never places" in r.text and C.get(c, j)[1] is None
    r = web.post(url.split("?")[0], data={"choice": "skip", "reason": "<script>x</script> too late"})
    assert "Saved: SKIP. No order was placed." in r.text and "<script>" not in r.text
    web.post(url.split("?")[0], data={"choice": "take"})
    assert C.get(c, j)[1]["choice"] == "take"
    assert "Choose Take or Skip" in web.post(url.split("?")[0], data={"choice": "buy"}).text and C.get(c, j)[1]["choice"] == "take"


def test_the_page_works_where_the_chart_library_is_missing():
    """The website installs requirements.txt only, which has no matplotlib (it broke the first deploy)."""
    import subprocess
    import sys
    src = ("import sys\nclass B:\n def find_spec(self, n, p=None, t=None):\n  if n.split('.')[0] == 'matplotlib': raise ImportError(n)\nsys.meta_path.insert(0, B())\n"
           "import json\nimport app.scanner_page as P\nfrom quantscreen.scanner import choices, report\nassert 'reached the website' in P.view(None, None)\n"
           f"assert 'US Tech 100' in P.view(json.loads({json.dumps(json.dumps({**alert(), 'outcome': None, 'r': None, 'result': None}))}), None)")
    r = subprocess.run([sys.executable, "-c", src], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-600:]


def test_an_alert_not_online_yet_can_still_be_answered(site):
    web, _, _, j = site
    path = C.links("not copied yet")["skip"].replace(C.SITE, "").split("?")[0]
    assert "reached the website yet" in web.get(path).text and "Saved: TAKE" in web.post(path, data={"choice": "take"}).text


def test_a_wrong_link_is_refused(site):
    web, url, _, j = site
    path = url.split("?")[0]
    for bad in (path[:-1] + ("0" if path[-1] != "0" else "1"), path.replace(code(alert()["id"]), code("other"))):
        assert web.get(bad).status_code == 403 and web.post(bad, data={"choice": "take"}).status_code == 403
    assert C.get(code(alert()["id"]), j)[1] is None


def test_no_secret_means_no_links_and_no_access(monkeypatch):
    monkeypatch.setattr(C, "_secret", lambda: b"")
    assert C.links("x") is None and not C.valid(code("x"), "") and not C.valid(code("x"), "None")


def test_no_choice_after_the_result(site):
    web, url, s, j = site
    T.settle(s, lambda *a: minutes({"12:00": (99, 102.1)}), CFG, LATER, lambda *a: None)
    s.copy_online(j)
    r = web.get(url)
    assert "Finished: won, +3.00R" in r.text and "<button" not in r.text
    assert "already finished" in web.post(url.split("?")[0], data={"choice": "take"}).text and C.get(code(alert()["id"]), j)[1] is None


def test_email_buttons(site):
    from quantscreen.scanner import mail
    rec = json.loads((ROOT / "backtests/research/live_scanner_records.json").read_text())
    a = alert()
    a["payload"].update(zone="FVG", trend=-1, group="g", parent="p", r_after_cost=2.9, expires_utc=LATER.isoformat(), why="3 of 6 categories agree")
    m = mail.build("WATCH", a, rec, links=C.links(a["id"]))
    assert len(re.findall(r"href='https://edge-analyst.onrender.com/scanner/[0-9a-f]{12}/[0-9a-f]{32}\?c=(take|skip)'", m["html"])) == 2 and "never place a trade" in m["html"]
    assert "scanner/" not in json.dumps(m["push"]) and "href" not in mail.build("CANCELLED", a, rec, links=C.links(a["id"]))["html"]


# ---- the report
def done(n, r, day=1, **k):
    a = alert(n, **k)
    return {**a, "code": code(a["id"]), "day": f"2026-10-{day:02d}", "r": r, "outcome": "won" if r > 0 else "lost", "exit_utc": "2026-10-20T20:00:00+00:00", "result": {}}


NOW = pd.Timestamp("2026-12-05 11:00", tz="UTC")


def test_takes_skips_and_late_answers():
    rows = [done(0, 2.0), done(1, -1.0), done(2, 3.0), done(3, -1.0)]
    at = {"take": "2026-10-20T15:00:00+00:00", "late": "2026-10-21T15:00:00+00:00"}
    ch = {rows[0]["code"]: {"choice": "take", "chosen_utc": at["take"]}, rows[1]["code"]: {"choice": "skip", "chosen_utc": at["take"]}, rows[2]["code"]: {"choice": "take", "chosen_utc": at["late"]}}
    g = REP.build(rows, ch, NOW)["groups"]["choice"]
    assert g["You took"]["total_r"] == 2 and g["You skipped"]["total_r"] == -1 and g["No answer"]["n"] == 1 and g[REP.CHOICE["late"]]["n"] == 1


def test_no_suggestion_without_enough_or_clear_results():
    assert REP.build([done(k, -1.0, k + 1) for k in range(29)], {}, NOW)["ideas"] == []
    assert REP.build([done(k, (-1) ** k, k % 28 + 1) for k in range(60)], {}, NOW)["ideas"] == []
    ideas = REP.build([done(k, -1.0 + (k % 5) * .1, k % 28 + 1) for k in range(60)], {}, NOW)["ideas"]
    assert ideas and all(x.startswith("Re-test") for x in ideas)


def test_experimental_until_100_positive():
    s = lambda n, r: list(REP.build([done(k, r + (k % 3) * .1, k % 28 + 1) for k in range(n)], {}, NOW)["status"].values())[0]
    assert s(99, .5) == "Experimental" and s(120, -.5) == "Experimental" and s(100, .5) != "Experimental"


def test_weekly_section_reads_plainly():
    from quantscreen.notify.layout import section
    rows = [{**done(0, 2.0), "known_utc": "2026-12-02T15:00:00+00:00", "exit_utc": "2026-12-02T17:00:00+00:00"},
            {**alert(5), "state": "NOT SENT", "sent": 0, "reason": "news: FOMC", "known_utc": "2026-12-03T15:00:00+00:00", "code": "x", "r": None, "outcome": None, "exit_utc": None}]
    summ, sec = REP.sections(REP.build(rows, {}, NOW), section)
    text = summ[0] + re.sub("<[^>]+>", "", "".join(sec))
    for want in ("2 setups found, 1 sent", "1 result, 100% won, +2.00R on average", "too few to judge", "1 news", "Experimental", "B: confluence", "No answer", "None yet", "lost 0.11R an alert"):
        assert want in text, want
    assert REP.build([], {}, NOW)["total"] == {"n": 0}
