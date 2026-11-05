"""Journal password: the website is public, the journal isn't.

Every /api/journal* call sends the X-Journal-Key header. When QS_JOURNAL_PASSWORD is set (environment
or the gitignored .env) it must match; on the website (Render) it must be set, or the journal stays off.
On the Mac with no password set, the journal is open (it's only reachable from this computer).
Five wrong tries from one address lock it out for 15 minutes."""
from __future__ import annotations

import hmac
import os
import time

from fastapi import HTTPException, Request

from .limits import client_ip

LOCK_TRIES, LOCK_S = 5, 15 * 60
_fails: dict = {}  # ip -> [timestamps]


def journal_password() -> str | None:
    from quantscreen.data.alpaca import load_dotenv
    load_dotenv()
    return os.environ.get("QS_JOURNAL_PASSWORD") or None


def check(request: Request) -> None:
    pw = journal_password()
    if pw is None:
        if "RENDER" in os.environ:
            raise HTTPException(403, "The online journal needs QS_JOURNAL_PASSWORD set in Render's environment.")
        return
    ip = client_ip(request)
    now = time.time()
    recent = [t for t in _fails.get(ip, []) if now - t < LOCK_S]
    if len(recent) >= LOCK_TRIES:
        raise HTTPException(429, "Too many wrong journal passwords. Try again in 15 minutes.")
    given = request.headers.get("x-journal-key", "")
    if not given:  # no password sent yet (the page asking for it): not a wrong guess
        raise HTTPException(401, "Journal password needed")
    if not hmac.compare_digest(given.encode(), pw.encode()):
        recent.append(now)
        _fails[ip] = recent
        raise HTTPException(401, "Journal password needed")
    _fails.pop(ip, None)
