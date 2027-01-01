"""Per-visitor rate limits, so one client can't exhaust the server or the free data feed.

Sliding one-minute window per IP (the real visitor IP behind Render's / Cloudflare's proxy).
"""
from __future__ import annotations

import os
import time
from collections import defaultdict, deque

from fastapi import Request
from fastapi.responses import JSONResponse

LIMITS = {  # path prefix -> requests per minute
    "/api/chat": int(os.environ.get("QS_CHAT_PER_MIN", "8")),
    "/api/live": int(os.environ.get("QS_LIVE_PER_MIN", "40")),  # its own bucket: the dashboards poll it
    "/api/desk/free": int(os.environ.get("QS_DESK_PER_MIN", "40")),  # its own bucket: the page follows an answer for minutes
    "/api/": int(os.environ.get("QS_API_PER_MIN", "60")),
}
_hits: dict = defaultdict(deque)


# Forwarded headers are only trustworthy behind a proxy that sets them (Render). Anywhere else a
# client could send its own and dodge the limits, so they're ignored unless QS_TRUST_PROXY=1.
TRUST_PROXY = os.environ.get("QS_TRUST_PROXY", "") == "1"


def client_ip(request: Request) -> str:
    if TRUST_PROXY:
        # Render sits behind Cloudflare, which overwrites CF-Connecting-IP with the real address.
        # Failing that, the proxy appends the address it saw as the LAST x-forwarded-for entry;
        # earlier entries can be anything the client sent
        v = request.headers.get("cf-connecting-ip")
        if v:
            return v.strip()
        v = request.headers.get("x-forwarded-for")
        if v:
            return v.split(",")[-1].strip()
    return request.client.host if request.client else "?"


async def rate_limit(request: Request, call_next):
    path = request.url.path
    if path == "/api/status":  # cheap, called on every page load
        return await call_next(request)
    rule = next((p for p in LIMITS if path.startswith(p)), None)
    if rule is None:
        return await call_next(request)
    key = (client_ip(request), rule)
    q, now = _hits[key], time.time()
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= LIMITS[rule]:
        return JSONResponse({"detail": "Too many requests. Wait a minute and try again."}, status_code=429,
                            headers={"Retry-After": "30"})
    q.append(now)
    if len(_hits) > 5000:  # forget idle visitors
        for k in [k for k, v in _hits.items() if not v or now - v[-1] > 120]:
            _hits.pop(k, None)
    return await call_next(request)
