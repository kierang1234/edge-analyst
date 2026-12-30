"""Server job watchdog: same rules as the Mac script; no network."""
from datetime import datetime, timezone

from app import dispatch


def _fake(last):
    calls = []

    def req(method, path, token, body=None):
        calls.append((method, path, body))
        if method == "GET":
            wf = path.split("/workflows/")[1].split("/")[0]
            c, st = last.get(wf, (None, None))
            return {"workflow_runs": [{"created_at": c, "status": st}]} if c else {"workflow_runs": []}
        return {}
    return req, calls


def test_starts_only_overdue_jobs():
    now = datetime(2026, 12, 4, 16, 0, tzinfo=timezone.utc)  # Friday
    req, calls = _fake({"news.yml": ("2026-12-04T15:55:00Z", "completed"), "scan.yml": ("2026-12-04T15:30:00Z", "completed"),
                        "emails.yml": ("2026-12-04T15:00:00Z", "in_progress")})
    done = dispatch.tick(now, token="t", repo="o/r", req=req)
    posts = [c for c in calls if c[0] == "POST"]
    assert done == ["started scan.yml (last run 30 min ago)"]
    assert posts == [("POST", "/repos/o/r/actions/workflows/scan.yml/dispatches", {"ref": "main"})]


def test_emails_get_mode_due_and_windows():
    req, calls = _fake({})
    dispatch.tick(datetime(2026, 12, 4, 6, 30, tzinfo=timezone.utc), token="t", repo="o/r", req=req)
    posts = {c[1].split("/workflows/")[1].split("/")[0]: c[2] for c in calls if c[0] == "POST"}
    assert posts["emails.yml"] == {"ref": "main", "inputs": {"mode": "due"}}
    assert "scan.yml" not in posts  # scan starts at 07:00 UTC
    assert "book.yml" in posts  # Tue-Fri mornings
    assert posts["insider.yml"] == {"ref": "main"}  # insider filings, before the US open


def test_off_without_token_weekends_and_monday_book():
    req, calls = _fake({})
    assert dispatch.tick(datetime(2026, 12, 4, 16, 0, tzinfo=timezone.utc), token="", req=req) == []
    assert dispatch.tick(datetime(2026, 12, 5, 16, 0, tzinfo=timezone.utc), token="t", req=req) == []
    dispatch.tick(datetime(2026, 12, 7, 8, 0, tzinfo=timezone.utc), token="t", repo="o/r", req=req)
    assert not any("book.yml/dispatches" in c[1] for c in calls)


def test_github_errors_never_raise():
    def boom(*a, **k):
        raise OSError("down")
    out = dispatch.tick(datetime(2026, 12, 4, 16, 0, tzinfo=timezone.utc), token="t", repo="o/r", req=boom)
    assert all(x.endswith("OSError") for x in out) and len(out) == 3
