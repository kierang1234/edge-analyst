"""Password lock for when the app is reachable from the internet (e.g. via a tunnel).

The password comes from QS_PASSWORD, or from the file .access-password in the project
folder. With neither set, the app stays open (fine on localhost only). A successful
login sets a signed, HttpOnly cookie valid for 30 days. Repeated wrong guesses from one
address are locked out for 15 minutes.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import time
from pathlib import Path

from fastapi import Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response

ROOT = Path(__file__).resolve().parent.parent
COOKIE = "edge_auth"
MAX_AGE = 30 * 24 * 3600
OPEN_PATHS = {"/login", "/manifest.webmanifest", "/static/icon-180.png", "/static/icon-192.png", "/static/icon-512.png"}
_failures: dict = {}  # ip -> [timestamps]


def password() -> str | None:
    pw = os.environ.get("QS_PASSWORD")
    if pw is None:
        f = ROOT / ".access-password"
        if f.exists():
            pw = f.read_text().strip()
    return pw or None


def _token(pw: str, issued: int) -> str:
    sig = hmac.new(pw.encode(), f"edge:{issued}".encode(), hashlib.sha256).hexdigest()
    return f"{issued}.{sig}"


def _valid(token: str | None, pw: str) -> bool:
    if not token or "." not in token:
        return False
    issued, _ = token.split(".", 1)
    if not issued.isdigit() or time.time() - int(issued) > MAX_AGE:
        return False
    return hmac.compare_digest(token, _token(pw, int(issued)))


def _client_ip(request: Request) -> str:
    # cloudflared passes the visitor's address; fall back to the socket peer
    return request.headers.get("cf-connecting-ip") or (request.client.host if request.client else "?")


def _locked(ip: str) -> bool:
    recent = [t for t in _failures.get(ip, []) if time.time() - t < 900]
    _failures[ip] = recent
    return len(recent) >= 8


LOGIN_HTML = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><title>Edge Analyst</title>
<meta name="theme-color" content="#0b1220"><link rel="apple-touch-icon" href="/static/icon-180.png">
<link rel="icon" href="/static/icon-192.png"><link rel="manifest" href="/manifest.webmanifest">
<style>
:root{--bg:#f4f6fa;--s:#fff;--b:#dde2ea;--t:#0f172a;--m:#5b6577;--a:#2563eb;--e:#b91c1c;color-scheme:light}
@media (prefers-color-scheme:dark){:root{--bg:#0b1220;--s:#111a2e;--b:#24324f;--t:#e6ebf5;--m:#8e9bb5;--a:#3b82f6;--e:#f87171;color-scheme:dark}}
*{box-sizing:border-box}body{margin:0;min-height:100vh;display:grid;place-items:center;background:var(--bg);color:var(--t);
font:16px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif;padding:16px}
form{width:100%;max-width:340px;background:var(--s);border:1px solid var(--b);border-radius:16px;padding:24px;display:grid;gap:14px}
h1{margin:0;font-size:20px;display:flex;gap:10px;align-items:center}h1 img{border-radius:7px}
p{margin:0;color:var(--m);font-size:14px}
input{font:inherit;padding:12px 14px;border-radius:12px;border:1px solid var(--b);background:var(--bg);color:var(--t);width:100%}
button{font:inherit;font-weight:600;padding:12px;border-radius:12px;border:0;background:var(--a);color:#fff;cursor:pointer}
input:focus-visible,button:focus-visible{outline:2px solid var(--a);outline-offset:2px}.err{color:var(--e);font-size:14px}
</style></head><body><form method="post" action="/login">
<h1><img src="/static/icon-192.png" alt="" width="28" height="28">Edge Analyst</h1>
<p>Enter your access password.</p>
<input type="password" name="password" autocomplete="current-password" aria-label="Password" autofocus required>
__ERR__<input type="hidden" name="next" value="__NEXT__"><button type="submit">Unlock</button></form></body></html>"""


def login_page(err: str = "", next_url: str = "/") -> HTMLResponse:
    safe_next = next_url if next_url.startswith("/") and not next_url.startswith("//") else "/"
    html = LOGIN_HTML.replace("__ERR__", f'<div class="err" role="alert">{err}</div>' if err else "")
    html = html.replace("__NEXT__", safe_next.replace('"', "%22").replace("<", "%3C"))
    return HTMLResponse(html, status_code=401 if err else 200)


async def guard(request: Request, call_next):
    pw = password()
    if not pw or request.url.path in OPEN_PATHS or _valid(request.cookies.get(COOKIE), pw):
        return await call_next(request)
    if request.url.path.startswith("/api/"):
        return JSONResponse({"detail": "Locked: log in again."}, status_code=401)
    nxt = request.url.path + (f"?{request.url.query}" if request.url.query else "")
    return RedirectResponse(f"/login?next={nxt}", status_code=303)


async def do_login(request: Request) -> Response:
    pw = password()
    form = await request.form()
    nxt = str(form.get("next") or "/")
    if not pw:
        return RedirectResponse("/", status_code=303)
    ip = _client_ip(request)
    if _locked(ip):
        return login_page("Too many attempts. Try again in 15 minutes.", nxt)
    if not hmac.compare_digest(str(form.get("password") or "").encode(), pw.encode()):
        _failures.setdefault(ip, []).append(time.time())
        time.sleep(1)  # slow down guessing
        return login_page("Wrong password.", nxt)
    _failures.pop(ip, None)
    safe_next = nxt if nxt.startswith("/") and not nxt.startswith("//") else "/"
    resp = RedirectResponse(safe_next, status_code=303)
    https = request.headers.get("x-forwarded-proto") == "https" or request.url.scheme == "https"
    resp.set_cookie(COOKIE, _token(pw, int(time.time())), max_age=MAX_AGE, httponly=True,
                    secure=https, samesite="lax", path="/")
    return resp


def make_password() -> str:
    """Readable but strong: four random words-ish chunks plus digits (~70 bits)."""
    alphabet = "abcdefghjkmnpqrstuvwxyz"
    chunks = ["".join(secrets.choice(alphabet) for _ in range(5)) for _ in range(3)]
    return "-".join(chunks) + "-" + "".join(secrets.choice("23456789") for _ in range(3))
