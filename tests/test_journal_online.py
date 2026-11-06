import base64
import os

import pandas as pd
import pytest
from fastapi import HTTPException

from quantscreen.journal.db import Journal, to_pg
from quantscreen.journal.log import log_plan
from quantscreen.journal.migrate import migrate
from quantscreen.journal.stats import report

PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")


def _plan(j, **kw):
    f = dict(source="manual", setup_id="s", market="QQQ", direction="long", entry_type="market", entry=100, stop=99, tp1=102)
    f.update(kw)
    return log_plan(j, **f)


def test_sql_translation():
    assert to_pg("SELECT * FROM plans WHERE id=? AND x=?") == "SELECT * FROM plans WHERE id=%s AND x=%s"
    assert to_pg("INSERT OR IGNORE INTO trades (a) VALUES (?)") == "INSERT INTO trades (a) VALUES (%s) ON CONFLICT DO NOTHING"


def test_explicit_path_is_always_sqlite(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://not-used.invalid/db")
    j = Journal(tmp_path / "j.db")
    assert j.kind == "sqlite"


def test_screenshots_and_limits(tmp_path):
    j = Journal(tmp_path / "j.db")
    pid = _plan(j)
    sid = j.add_screenshot(pid, PNG, "image/png", 1, 1, "entry")
    assert j.screenshot(sid)["data"] == PNG
    assert j.screenshots_for([pid])[pid][0]["caption"] == "entry"
    assert j.storage_used() == {"screenshots": 1, "bytes": len(PNG)}
    with pytest.raises(ValueError):
        j.add_screenshot(pid, b"x" * 2_000_000, "image/jpeg")
    with pytest.raises(ValueError):
        j.add_screenshot(pid, PNG, "application/pdf")


def test_confluence_stats(tmp_path):
    j = Journal(tmp_path / "j.db")
    for i, (conf, r) in enumerate([("VWAP,Opening range", 2.0), ("VWAP", -1.0), ("Opening range", 1.0), ("", -1.0)]):
        pid = _plan(j, entry=100 + i, stop=99 + i, tp1=102 + i)
        j.update_plan(pid, status="settled", triggered=1, realised_r=r, gross_r=r, exit_utc=i, confluences=conf or None)
    g = report(j.plans())["groups"]
    by = {x["key"]: x for x in g["confluence"]}
    assert by["VWAP"]["n"] == 2 and by["VWAP"]["expectancy"] == 0.5
    assert by["Opening range"]["n"] == 2 and by["Opening range"]["expectancy"] == 1.5
    cnt = {x["key"]: x for x in g["confluence_count"]}
    assert cnt["2 confluences"]["n"] == 1 and cnt["1 confluences"]["n"] == 2


def test_old_database_gets_new_column(tmp_path):
    import sqlite3
    p = tmp_path / "old.db"
    c = sqlite3.connect(p)
    c.execute("CREATE TABLE plans (id INTEGER PRIMARY KEY AUTOINCREMENT, created_utc INTEGER NOT NULL, source TEXT NOT NULL, "
              "setup_id TEXT NOT NULL, market TEXT NOT NULL, settle_tf TEXT NOT NULL, direction TEXT NOT NULL, "
              "entry_type TEXT NOT NULL, entry REAL NOT NULL, stop REAL NOT NULL, tp1 REAL NOT NULL, "
              "trigger_window_bars INTEGER NOT NULL, max_hold_bars INTEGER NOT NULL, status TEXT DEFAULT 'open')")
    c.commit()
    c.close()
    Journal(p)
    cols = {r[1] for r in sqlite3.connect(p).execute("PRAGMA table_info(plans)")}
    assert "confluences" in cols


def test_migration_is_idempotent(tmp_path):
    src, dst = Journal(tmp_path / "a.db"), Journal(tmp_path / "b.db")
    p1 = _plan(src)
    _plan(src, entry=101, stop=100, tp1=103)
    src.add_screenshot(p1, PNG, "image/png")
    src.insert_trade(symbol="QQQ", side="long", qty=1, open_price=1, close_price=2, import_key="k1")
    a = migrate(src, dst)
    assert a["plans"]["copied"] == 2 and a["trades"]["copied"] == 1 and a["screenshots"]["copied"] == 1
    b = migrate(src, dst)
    assert all(v["copied"] == 0 for v in b.values())
    assert len(dst.plans()) == 2 and dst.screenshot(1)["data"] == PNG


def test_journal_password(monkeypatch):
    from starlette.requests import Request
    from app import journal_auth

    def req(key=None, ip="1.2.3.4"):
        headers = [(b"x-journal-key", key.encode())] if key is not None else []
        return Request({"type": "http", "headers": headers, "client": (ip, 1), "path": "/api/journal"})
    monkeypatch.setattr(journal_auth, "journal_password", lambda: "s3cret")
    journal_auth._fails.clear()
    journal_auth.check(req("s3cret"))
    for _ in range(10):  # opening the page without a password isn't a wrong guess
        with pytest.raises(HTTPException) as e:
            journal_auth.check(req(None))
        assert e.value.status_code == 401
    with pytest.raises(HTTPException) as e:
        journal_auth.check(req("nope"))
    assert e.value.status_code == 401
    for _ in range(4):
        with pytest.raises(HTTPException):
            journal_auth.check(req("nope"))
    with pytest.raises(HTTPException) as e:
        journal_auth.check(req("s3cret"))  # locked out even with the right one
    assert e.value.status_code == 429
    monkeypatch.setattr(journal_auth, "journal_password", lambda: None)
    monkeypatch.setenv("RENDER", "1")
    with pytest.raises(HTTPException) as e:
        journal_auth.check(req(ip="5.6.7.8"))
    assert e.value.status_code == 403  # online journal without a password stays shut


@pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="set TEST_DATABASE_URL to test against Postgres")
def test_postgres_backend_round_trip():
    j = Journal(url=os.environ["TEST_DATABASE_URL"])
    assert j.kind == "pg"
    pid = _plan(j, setup_id=f"pgtest-{pd.Timestamp.now().value}")
    sid = j.add_screenshot(pid, PNG, "image/png")
    assert j.get(pid)["market"] == "QQQ" and j.screenshot(sid)["data"] == PNG
    assert j.insert_trade(symbol="QQQ", import_key=f"k-{pid}") is not None
    assert j.insert_trade(symbol="QQQ", import_key=f"k-{pid}") is None
    with j.conn() as c:
        c.execute("DELETE FROM screenshots WHERE plan_id=?", (pid,))
        c.execute("DELETE FROM trades WHERE import_key=?", (f"k-{pid}",))
        c.execute("DELETE FROM plans WHERE id=?", (pid,))


def test_dedupe_query_is_portable_sql():
    import inspect
    from quantscreen.journal import log
    assert "IFNULL" not in inspect.getsource(log)  # Postgres has no IFNULL; COALESCE works on both


@pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="set TEST_DATABASE_URL to test against Postgres")
def test_postgres_parallel_open_and_dedupe():
    from concurrent.futures import ThreadPoolExecutor
    url = os.environ["TEST_DATABASE_URL"]
    with ThreadPoolExecutor(6) as ex:
        list(ex.map(lambda _: Journal(url=url), range(12)))  # no deadlock
    j = Journal(url=url)
    tag = f"pgdedupe-{pd.Timestamp.now().value}"
    a = log_plan(j, source="scan", setup_id=tag, market="QQQ", direction="long", entry_type="market", entry=100, stop=99, tp1=102)
    b = log_plan(j, source="scan", setup_id=tag, market="QQQ", direction="long", entry_type="market", entry=101, stop=100, tp1=103)
    assert a is not None and b is None
    with j.conn() as c:
        c.execute("DELETE FROM plans WHERE setup_id=?", (tag,))


def test_unreachable_database_fails_fast_with_a_clear_message():
    import time as _t
    from quantscreen.journal import db
    url = "postgresql://nobody:nothing@127.0.0.1:1/none"  # nothing listens on port 1
    with pytest.raises(db.DatabaseUnreachable, match="5432"):
        Journal(url=url)
    t = _t.time()
    with pytest.raises(db.DatabaseUnreachable):  # cool-off: no second wait for a timeout
        Journal(url=url)
    assert _t.time() - t < 0.5
    db._PG_DOWN.pop(url, None)
