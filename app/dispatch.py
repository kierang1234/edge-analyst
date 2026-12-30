"""Job watchdog on the website's server (user's request, 4 Dec 2026): GitHub's own scheduler rarely fires, and the Mac watchdog
(scripts/dispatch_watchdog.sh) only works while the Mac is awake (scans stopped 15:38-20:56 UK on 4 Dec). The Render server is awake on
weekdays 07:00-21:15 UTC (keep-warm), so every 5 minutes it starts any job that is overdue, with the same rules as the Mac script.

Needs GH_DISPATCH_TOKEN (Render env only): a fine-grained GitHub token for this one repository with "Actions: read and write" and
nothing else. Never printed or logged. Without it this does nothing. Duplicate runs are harmless (alerts and trades are recorded once).
"""
from __future__ import annotations

import json
import os
import urllib.request
from datetime import datetime, timezone

API = "https://api.github.com"
# workflow, max age in minutes, from / to (minutes after 00:00 UTC), inputs, skip on Monday
RULES = [("news.yml", 8, 360, 1320, None, False), ("scan.yml", 17, 420, 1290, None, False),
         ("emails.yml", 70, 360, 1320, {"mode": "due"}, False), ("book.yml", 1200, 30, 600, None, True),
         ("insider.yml", 1080, 375, 840, None, False)]
LOG: list = []  # recent actions for /api/latency-style checks: (utc, text)


def _req(method: str, path: str, token: str, body: dict | None = None):
    r = urllib.request.Request(API + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                               headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                                        "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "edge-analyst-watchdog"})
    with urllib.request.urlopen(r, timeout=20) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else {}


def last_run(repo: str, wf: str, token: str, req=_req) -> tuple:
    """(created_at UTC datetime or None, status) of the workflow's newest run."""
    d = req("GET", f"/repos/{repo}/actions/workflows/{wf}/runs?per_page=1", token)
    runs = d.get("workflow_runs") or []
    if not runs:
        return None, None
    return datetime.strptime(runs[0]["created_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc), runs[0].get("status")


def tick(now: datetime | None = None, token: str | None = None, repo: str | None = None, req=_req) -> list:
    """Start every overdue job. Returns what it did (for tests and the log)."""
    token = token if token is not None else os.environ.get("GH_DISPATCH_TOKEN", "").strip()
    repo = repo or os.environ.get("GH_REPO", "kierang1234/edge-analyst")
    now = now or datetime.now(timezone.utc)
    if not token or now.weekday() >= 5:
        return []
    hm = now.hour * 60 + now.minute
    done = []
    for wf, max_age, frm, to, inputs, not_monday in RULES:
        if not (frm <= hm <= to) or (not_monday and now.weekday() == 0):
            continue
        try:
            created, status = last_run(repo, wf, token, req)
            if status in ("queued", "in_progress", "waiting", "requested", "pending"):
                continue
            age = 9999 if created is None else int((now - created).total_seconds() // 60)
            if age <= max_age:
                continue
            req("POST", f"/repos/{repo}/actions/workflows/{wf}/dispatches", token, {"ref": "main", **({"inputs": inputs} if inputs else {})})
            done.append(f"started {wf} (last run {age} min ago)")
        except Exception as e:  # GitHub down or token wrong: try again next time; never break the server
            done.append(f"{wf}: {type(e).__name__}")
    for x in done:
        LOG.append((now.strftime("%Y-%m-%d %H:%M"), x))
        print(f"watchdog {x}")
    del LOG[:-50]
    return done


def start() -> None:
    """Background thread on the server: every 5 minutes. Only when the token is set."""
    if not os.environ.get("GH_DISPATCH_TOKEN"):
        return
    import threading
    import time

    def loop():
        time.sleep(60)
        while True:
            try:
                tick()
            except Exception:
                pass
            time.sleep(300)
    threading.Thread(target=loop, daemon=True, name="job-watchdog").start()
