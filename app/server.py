"""Local web server: python -m app  (then open http://localhost:8000)."""
from __future__ import annotations

import anthropic
import base64

import pandas as pd
import json
import os
import re
import warnings
from pathlib import Path
from typing import Optional

warnings.filterwarnings("ignore")


def _malloc_limits() -> None:
    """Linux/glibc (Render): every thread otherwise gets its own memory arena and the process can grow past the free plan's
    512 MB and be killed. Two arenas, and memory handed back after each heavy build (app.pack calls trim_memory)."""
    try:
        import ctypes
        ctypes.CDLL("libc.so.6").mallopt(-8, 2)  # M_ARENA_MAX = 2
    except Exception:
        pass


_malloc_limits()

from pydantic import BaseModel
from fastapi import FastAPI, File, Form, Header, HTTPException, Request, UploadFile  # noqa: E402
from fastapi.responses import FileResponse, Response, StreamingResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402

from .auth import do_login, guard, login_page  # noqa: E402
from .limits import rate_limit  # noqa: E402
from .ai import MODEL, ai_available, chat_stream, new_session, update_session  # noqa: E402
from .pack import build_live, build_live_many, build_order_flow, build_setups, build_pack, build_trade, clean_ticker, jsonable, run_scan  # noqa: E402
from quantscreen.instruments import QUICK_MARKETS  # noqa: E402

STATIC = Path(__file__).parent / "static"
IMAGE_TYPES = {"image/png", "image/jpeg", "image/webp", "image/gif"}

app = FastAPI(title="Edge Analyst")


@app.on_event("startup")
def _journal_settler():
    """Local only: settle open journal plans every 10 minutes while the server runs."""
    import threading
    import time as _t
    from quantscreen import journal
    if not journal.enabled():
        return

    on_render = bool(os.environ.get("RENDER"))

    def loop():
        from quantscreen.journal.settle import settle_open
        if on_render:  # let the first visitors and the warm-up go first; GitHub Actions settles the virtual trades anyway
            _t.sleep(600)
        while True:
            try:
                settle_open(journal.Journal())
            except Exception as e:
                print(f"journal settle failed: {e}")
            try:
                from app.pack import trim_memory
                trim_memory()
            except Exception:
                pass
            _t.sleep(1800 if on_render else 600)
    threading.Thread(target=loop, daemon=True, name="journal-settle").start()


WARM = ("US100", "QQQ", "US500", "GOLD", "OIL", "DE40")  # your favourites plus QQQ: kept warm so the first view is fast
SELF_URL = os.environ.get("RENDER_EXTERNAL_URL", "https://edge-analyst.onrender.com")


_HEART = Path("/tmp/qs_heartbeat.json")
_PREVIOUS: dict = {}


@app.on_event("startup")
def _heartbeat():
    """Every 2 s write this process's memory and what it is doing to /tmp, so after an unexpected restart /api/latency can
    show how the previous process ended (memory at the end, builds in progress). Also caps the request thread pool."""
    import threading
    import time as _t
    try:
        from anyio import to_thread
        to_thread.current_default_thread_limiter().total_tokens = int(os.environ.get("QS_THREADS", "16"))
    except Exception:
        pass
    try:
        _PREVIOUS.update(json.loads(_HEART.read_text()))
    except Exception:
        pass

    def loop():
        from app import pack as _pack
        while True:
            try:
                mem = {}
                for line in open("/proc/self/status"):
                    if line.startswith(("VmRSS", "VmHWM", "Threads")):
                        k, v = line.split(":")
                        mem[k] = int(v.split()[0]) // (1 if k == "Threads" else 1024)
                _HEART.write_text(json.dumps({"utc": int(_t.time()), "pid": os.getpid(), "uptime_s": round(_t.time() - _STARTED), **mem,
                                              "building": sorted(str(k[0]) for k, l in list(_pack._BUILD_LOCKS.items()) if l.locked()),
                                              "recent_api": [x[:3] for x in _LATENCY[-8:]]}))
            except Exception:
                return  # not Linux: nothing to record
            _t.sleep(2)
    threading.Thread(target=loop, daemon=True, name="heartbeat").start()


@app.on_event("startup")
def _keep_warm():
    """Warm response < 3s (20 Nov 2026 review: /api/trade took 37s). During market hours (weekdays 07:00-21:15 UTC):
    every 4 minutes rebuild the favourites' trade packs in the background so a visitor hits a filled cache, and on Render
    ping our own public URL so the free instance doesn't sleep after 15 idle minutes. Never breaks the server."""
    import threading
    import urllib.request

    def due(now):
        return now.weekday() < 5 and (7 * 60) <= now.hour * 60 + now.minute <= (21 * 60 + 15)

    def loop():
        import time as _t
        from datetime import datetime, timezone
        from app import pack as _pack
        _t.sleep(5)
        last_ping = 0.0
        first = True  # after a restart warm once whatever the time, so the first visitor isn't the one who waits
        while True:
            now = datetime.now(timezone.utc)
            if (first or due(now)) and os.environ.get("QS_WARM", "1") != "0":
                first = False
                for sym in WARM:
                    try:
                        _pack.build_trade(sym, max_age_s=200, background=True)
                    except Exception as e:  # one market failing must not stop the rest
                        print(f"warm {sym}: {type(e).__name__}: {str(e)[:80]}")
                if os.environ.get("RENDER") and _t.time() - last_ping > 600:
                    try:
                        urllib.request.urlopen(f"{SELF_URL}/healthz", timeout=20).read()
                        last_ping = _t.time()
                    except Exception:
                        pass
            _t.sleep(240)
    threading.Thread(target=loop, daemon=True, name="keep-warm").start()
    try:  # job watchdog: start overdue GitHub jobs while the Mac is asleep (4 Dec 2026; needs GH_DISPATCH_TOKEN)
        from app import dispatch
        dispatch.start()
    except Exception:
        pass


@app.get("/api/watchdog")
def watchdog_view():
    """Is the server's job watchdog on, and what has it started lately (no token shown)."""
    from app import dispatch
    return {"on": bool(os.environ.get("GH_DISPATCH_TOKEN")), "recent": dispatch.LOG[-20:]}


app.middleware("http")(rate_limit)
app.middleware("http")(guard)  # password lock when .access-password / QS_PASSWORD is set
app.mount("/static", StaticFiles(directory=STATIC), name="static")
from app.scanner_page import router as _scanner_router  # noqa: E402  (Take / Skip links in the live scanner's e-mails)
app.include_router(_scanner_router)


@app.middleware("http")
async def revalidate_static(request: Request, call_next):
    """Without Cache-Control, browsers reuse old JS/CSS after a deploy. no-cache = always check the ETag (cheap 304s)."""
    resp = await call_next(request)
    path = request.url.path
    if path.startswith("/static/") and resp.status_code == 200 and ("v" in request.query_params or path.startswith("/static/vendor/")):
        # the URL changes whenever the file does (?v=<content hash>, or a version in the vendor file name): never re-check it
        resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    elif path == "/" or path.startswith("/static/") or path == "/sw.js":
        resp.headers["Cache-Control"] = "no-cache"
    return resp


@app.get("/login")
def login_form(next: str = "/"):
    return login_page(next_url=next)


@app.post("/login")
async def login(request: Request):
    return await do_login(request)


def _versioned_index() -> str:
    """index.html with ?v=<content hash> on our JS/CSS, so a deploy can't leave browsers on old files."""
    import hashlib
    import re
    html = (STATIC / "index.html").read_text()

    def tag(m):
        f = STATIC / m.group(1)
        v = hashlib.md5(f.read_bytes()).hexdigest()[:10] if f.exists() else "0"
        return f'/static/{m.group(1)}?v={v}"'
    return re.sub(r'/static/([\w.-]+\.(?:js|css))"', tag, html)


def _bundled(html: str) -> tuple[str, bytes]:
    """First-visit speed (7 Dec 2026): our own body scripts joined, in page order, into one /bundle.js (one request, not ~27).
    Every file is "use strict" classic script sharing one global scope either way; a top-level name defined twice would be a
    SyntaxError for the whole bundle, so tests/test_bundle.py checks there are none. QS_BUNDLE=0 serves the separate files."""
    import hashlib
    import os
    import re
    if os.environ.get("QS_BUNDLE", "1") == "0":
        return html, b""
    tags = re.findall(r'<script src="/static/([a-z0-9_-]+\.js)\?v=[0-9a-f]+"></script>\n', html)
    if not tags:
        return html, b""
    parts = [f"/* ---- {name} ---- */\n".encode() + (STATIC / name).read_bytes() + b"\n;\n" for name in tags]
    body = b"".join(parts)
    v = hashlib.md5(body).hexdigest()[:10]
    first = True

    def one(m):
        nonlocal first
        if first:
            first = False
            return f'<script src="/bundle.js?v={v}"></script>\n'
        return ""
    return re.sub(r'<script src="/static/[a-z0-9_-]+\.js\?v=[0-9a-f]+"></script>\n', one, html), body


_INDEX, _BUNDLE = _bundled(_versioned_index())


@app.get("/bundle.js")
def bundle_js():
    if not _BUNDLE:
        raise HTTPException(404, "Bundling is off (QS_BUNDLE=0).")
    return Response(_BUNDLE, media_type="application/javascript", headers={"Cache-Control": "public, max-age=31536000, immutable"})


@app.get("/")
def index():
    from fastapi.responses import HTMLResponse
    return HTMLResponse(_INDEX, headers={"Cache-Control": "no-cache"})


@app.get("/manifest.webmanifest")
def manifest():
    return FileResponse(STATIC / "manifest.json", media_type="application/manifest+json")


@app.get("/sw.js")
def sw():
    return FileResponse(STATIC / "sw.js", media_type="application/javascript", headers={"Service-Worker-Allowed": "/", "Cache-Control": "no-cache"})


# ---------------------------------------------------------------- push notifications (installed app on iPhone + Mac, 4 Dec 2026)
def _push_auth(request: Request):
    from quantscreen.notify import push
    if not push.secret_ok(request.headers.get("x-push-secret")):
        raise HTTPException(403, "Wrong or missing alert code (Alerts).")  # 403, not 401: a 401 sends the page to the site login
    return push


@app.get("/api/push/key")
def push_key():
    from quantscreen.notify import push
    return {"key": push.public_key(), "configured": push.configured()}


@app.post("/subscribe")
async def push_subscribe(request: Request):
    push = _push_auth(request)
    b = await request.json()
    try:
        i = push.add(b.get("subscription") or {}, str(b.get("label") or "Device"))
    except ValueError:
        raise HTTPException(400, "That isn't a push subscription.")
    return {"ok": True, "id": i}


@app.post("/unsubscribe")
async def push_unsubscribe(request: Request):
    push = _push_auth(request)
    b = await request.json()
    i = b.get("id") or (push.sub_id(b["endpoint"]) if b.get("endpoint") else None)
    return {"ok": bool(i) and push.remove(str(i))}


@app.post("/test-push")
def push_test(request: Request):
    push = _push_auth(request)
    import time as _t
    r = push.send_push("Edge Analyst test", f"Alerts are working on this device ({_t.strftime('%H:%M:%S', _t.gmtime())} UTC).",
                       "/?m=trade", tag=f"test:{int(_t.time())}", dedupe=False)
    return {"ok": r["sent"] > 0, **r}


@app.get("/api/push/devices")
def push_devices(request: Request):
    push = _push_auth(request)
    return {"devices": push.devices()}


# Content-Security-Policy (Phase 9): your AI key lives in this browser's storage, so only these sources may run code or
# receive data. Libraries are self-hosted (with SRI); the PDF maker and screenshot reader load on demand from cdnjs /
# jsDelivr with SRI; TradingView's widget script can't be pinned (it has no versioned URL), so only its host is allowed.
CSP = "; ".join([
    "default-src 'self'",
    "script-src 'self' https://cdnjs.cloudflare.com https://cdn.jsdelivr.net https://s3.tradingview.com 'wasm-unsafe-eval' blob:",
    "worker-src 'self' blob: https://cdn.jsdelivr.net",
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
    "font-src 'self' https://fonts.gstatic.com data:",
    "img-src 'self' data: blob: https:",
    "connect-src 'self' data: https://generativelanguage.googleapis.com http://localhost:11434 http://127.0.0.1:11434 "
    "https://cdn.jsdelivr.net https://cdnjs.cloudflare.com https://tessdata.projectnaptha.com",
    "frame-src https://*.tradingview.com https://www.tradingview-widget.com",
    "object-src 'none'", "base-uri 'self'", "form-action 'self'", "frame-ancestors 'self'",
])
_STARTED = __import__("time").time()
INFLIGHT: dict = {}  # requests being answered now: /api/latency and each download's 'during'
_LATENCY: list = []  # (path, ms, status) of recent API calls: /api/latency


@app.middleware("http")
async def _timing(request: Request, call_next):
    import time as _t
    t0 = _t.perf_counter()
    rid = id(request)
    if request.url.path.startswith("/api/"):
        INFLIGHT[rid] = (request.url.path + ("?" + str(request.url.query)[:60] if request.url.query else ""), _t.time())
    try:
        resp = await call_next(request)
    finally:
        INFLIGHT.pop(rid, None)
    resp.headers.setdefault("Content-Security-Policy", CSP)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if request.url.path.startswith("/api/"):
        _LATENCY.append((request.url.path, round((_t.perf_counter() - t0) * 1000), resp.status_code, int(_t.time())))
        del _LATENCY[:-500]
    return resp


@app.get("/healthz")
async def healthz():  # async: answered on the event loop even when every worker thread is busy building
    return {"ok": True}


@app.get("/api/latency")
def latency():
    """Recent API timings per endpoint (median and slowest, ms), from this server process."""
    import statistics as _st
    by: dict = {}
    for path, ms, code, _ in _LATENCY:
        by.setdefault(path, []).append(ms)
    from app.pack import BUILD_TIMES
    builds = [{"utc": t, "symbol": sym, "trade_pack_s": a, "decision_s": b, "backdrop_s": c, "total_s": d, "queued_s": w}
              for t, sym, a, b, c, d, w in BUILD_TIMES[-20:]]
    mem = {}
    try:  # Linux (Render): current and peak memory of this process
        for line in open("/proc/self/status"):
            if line.startswith(("VmRSS", "VmHWM")):
                mem[line.split(":")[0]] = round(int(line.split()[1]) / 1024)
    except OSError:
        pass
    return {"endpoints": {k: {"n": len(v), "median_ms": _st.median(v), "max_ms": max(v)} for k, v in sorted(by.items())}, "builds": builds,
            "in_flight": [{"path": v[0], "age_s": round(__import__("time").time() - v[1])} for v in list(INFLIGHT.values())],
            "downloads": [{"utc": a, "key": b, "s": c, "rows": d, "during": e} for a, b, c, d, e in __import__("quantscreen.providers", fromlist=["x"]).DL_TIMES[-40:]],
            "yahoo_throttled": __import__("quantscreen.providers", fromlist=["x"]).RETRIES[-20:],
            "memory_mb": {"now": mem.get("VmRSS"), "peak": mem.get("VmHWM")}, "previous_process_last_heartbeat": _PREVIOUS or None, "uptime_s": round(__import__("time").time() - _STARTED),
            "note": "Since this server process started (a Render free-tier restart clears it)."}


@app.get("/api/status")
async def status():  # Render's health check: async so a busy server still answers it (a missed check restarts the server)
    # ai: the server has its own key. byok: visitors may supply theirs (always allowed).
    import os
    # commit: which version is live (Render sets RENDER_GIT_COMMIT), so a deploy can be confirmed
    return {"ai": ai_available(), "byok": True, "model": MODEL, "commit": os.environ.get("RENDER_GIT_COMMIT", "")[:7] or None}


def _market_hint(q: str) -> Optional[str]:
    from quantscreen.instruments import ALIASES, FX_RE, INSTRUMENTS
    k = "".join(ch for ch in (q or "").upper() if ch.isalnum() or ch == "&")
    k = ALIASES.get(k, k)
    if k in INSTRUMENTS or FX_RE.match(k):
        etf = {"US100": "QQQ", "US500": "SPY", "US30": "DIA", "US2000": "IWM", "GOLD": "GLD", "SILVER": "SLV", "OIL": "USO"}.get(k)
        return (f"{q.upper()} is a market, not a stock. Switch to Trade mode to analyse {k}"
                + (f", or look up the {etf} ETF here." if etf else "."))
    return None


def _replay(symbols: list, mode: str, as_of: str) -> dict:
    """Phase 3B replay: the engine's Decision Cards as they would have been at as_of (UTC), through the live code path.
    The other dashboard panels are live-only; the Decision Card is the call."""
    from quantscreen.engine import analyze as _an
    try:
        t = pd.Timestamp(as_of)
        t = t.tz_localize("UTC") if t.tz is None else t
    except Exception:
        raise HTTPException(400, "as_of must be a UTC time such as 2026-11-18T15:00Z")
    if t > pd.Timestamp.now(tz="UTC"):
        raise HTTPException(400, "as_of is in the future")
    cards = []
    for sym in symbols:
        try:
            cards.append(jsonable(_an(sym, mode, t)))
        except Exception as e:
            cards.append({"ticker": sym, "action": "ERROR", "error": f"{type(e).__name__}: {e}"[:160]})
    return {"replay": True, "as_of_utc": t.isoformat(), "mode": mode, "cards": cards,
            "note": "Replay: data cut off at as_of (closed bars only; look-ahead guarded). Events use their published calendar dates; "
                    "fundamentals are not point-in-time, so invest replays use the technical rules only."}


@app.get("/api/analyze")
def analyze(ticker: str, as_of: Optional[str] = None):
    if as_of:
        return _replay([ticker], "invest", as_of)
    hint = _market_hint(ticker)
    try:
        t = clean_ticker(ticker)
        pack = build_pack(t)
    except ValueError as e:
        raise HTTPException(400, hint or str(e))
    except Exception as e:
        raise HTTPException(502, f"Data source error for {ticker}: {e}")
    return {"session_id": new_session(t), "pack": pack}


@app.get("/api/trade")
def trade(symbol: str, price: Optional[float] = None, offset: Optional[float] = None, session_id: Optional[str] = None,
          account: Optional[float] = None, risk_pct: Optional[float] = None, currency: str = "EUR", as_of: Optional[str] = None,
          risk: Optional[str] = None, quick: int = 0):
    """price: the user's live broker price (sets the offset). offset: keep an earlier alignment on refresh.
    session_id: refresh inside an existing chat session instead of starting a new one. as_of: replay (Decision Card only)."""
    if as_of:
        return _replay([symbol], "trade", as_of)
    try:
        bp = price if price and price > 0 else None
        if quick and bp is None:  # chart first: price, chart and levels now, the Decision Card a few seconds later
            from .pack import build_trade_quick
            pack = build_trade_quick(symbol, offset)
        else:
            pack = build_trade(symbol, bp, offset, allow_stale=bp is None)  # a refresh shows the last pack at once, fresh one in the background
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(502, f"Data source error for {symbol}: {e}")
    if pack.get("decision") and (risk or account):  # this viewer's size and risk limits (the cached pack stays as it was)
        pack = {**pack, "decision": jsonable(_risked(pack["decision"], risk, account, risk_pct, currency, pack.get("kind")))}
    off = pack.get("broker_offset") or None
    if session_id and update_session(session_id, pack["symbol"], off):
        return {"session_id": session_id, "pack": pack}
    return {"session_id": new_session(pack["symbol"], "trade", off), "pack": pack}


@app.post("/api/screen-text")
async def screen_text(request: Request):
    """Match on-device OCR text from a screenshot to a market and its live price (no AI)."""
    from quantscreen.instruments import closest_price, screen_text_parts
    from quantscreen.providers import YahooProvider
    body = await request.json()
    text, mode = str(body.get("text", ""))[:20000], body.get("mode", "trade")
    parts = screen_text_parts(text)
    if mode == "trade" or parts["instruments"]:
        for sym in parts["instruments"][:3]:
            try:
                pack = build_trade(sym)
            except Exception:
                continue
            feed = pack.get("price")
            return {"mode": "trade", "symbol": pack["symbol"], "name": pack["name"], "feed_price": feed,
                    "price": closest_price(parts["numbers"], feed, quote=parts["quote"]), "timeframe": parts["timeframe"]}
    # Stocks: try the ticker-looking words, keep the first one Yahoo knows; prefer one whose price appears on screen
    best = None
    for t in parts["tickers"][:6]:
        try:
            df = YahooProvider(t).prices("5d", "1d")
            last = float(df["Close"].iloc[-1])
        except Exception:
            continue
        px = closest_price(parts["numbers"], last, 0.05, parts["quote"])
        cand = {"mode": "invest", "symbol": t, "feed_price": round(last, 4), "price": px, "timeframe": parts["timeframe"]}
        if px:
            return cand
        best = best or cand
    if best:
        return best
    raise HTTPException(404, "Couldn't find a market or ticker in that screenshot. Type it in the search box instead.")


@app.get("/api/scan")
def scan(mode: str = "trade", horizon: str = "", tickers: str = "", fresh: int = 0, as_of: Optional[str] = None):
    """Rank markets (trade) or stocks (invest) by today's setup score. Streams NDJSON:
    progress lines while it works, then one result line. fresh=1: the scan view's automatic
    re-rank, which rebuilds anything older than a minute. as_of: replay of the engine's cards (JSON, not streamed)."""
    if as_of:
        from quantscreen.edge.data import UNIVERSES
        syms = [t.strip().upper() for t in tickers.split(",") if t.strip()] or UNIVERSES["core"]
        return _replay(syms[:30], "invest" if mode == "invest" else "trade", as_of)
    import queue
    import threading
    from quantscreen.scan import DEFAULT_HORIZON, HORIZONS
    mode = "trade" if mode == "trade" else "invest"
    if horizon not in HORIZONS[mode]:
        horizon = DEFAULT_HORIZON[mode]
    syms = []
    for raw in tickers.replace(" ", ",").split(","):
        if raw.strip():
            try:
                syms.append(raw.strip().upper() if mode == "trade" else clean_ticker(raw))
            except ValueError:
                raise HTTPException(400, f"'{raw.strip()}' doesn't look like a ticker symbol")
    if len(syms) > 40:
        raise HTTPException(400, "Scan up to 40 symbols at a time.")
    q: queue.Queue = queue.Queue()

    def work():
        try:
            cards, failed = run_scan(mode, horizon, list(dict.fromkeys(syms)) or None,
                                     lambda i, n, sym: q.put({"type": "progress", "done": i, "total": n, "symbol": sym}),
                                     max_age_s=60 if fresh else 180)
            q.put({"type": "result", "mode": mode, "horizon": horizon, "label": HORIZONS[mode][horizon]["label"],
                   "cards": cards, "failed": failed})
        except Exception as e:
            q.put({"type": "error", "text": f"Scan failed: {e}"})
        q.put(None)

    threading.Thread(target=work, daemon=True).start()

    def lines():
        while (ev := q.get()) is not None:
            yield json.dumps(ev) + "\n"

    return StreamingResponse(lines(), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/api/live")
def live(symbol: str, mode: str = "invest", offset: Optional[float] = None):
    """Latest 1-minute bars, price and buy/sell flow; the dashboards poll this every 10-20 s."""
    try:
        return build_live(symbol, "trade" if mode == "trade" else "invest", offset)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(502, f"Live data unavailable for {symbol}: {e}")


@app.get("/api/livescan")
def livescan(symbols: str, mode: str = "trade"):
    """Live ticks for every card in a scan (up to 40 symbols); the scan view polls this."""
    syms = [s.strip().upper() for s in symbols.split(",") if s.strip()][:40]
    if not syms:
        raise HTTPException(400, "No symbols")
    return build_live_many(syms, "trade" if mode == "trade" else "invest")


@app.get("/api/setups")
def setups_view(as_of: Optional[str] = None):
    if as_of:
        from quantscreen.edge.data import UNIVERSES
        return _replay(UNIVERSES["core"], "trade", as_of)
    """Prompt 6: approved setups only ('No trade' when none), with near-misses and today's state."""
    try:
        return build_setups()
    except Exception as e:
        raise HTTPException(502, f"Setups unavailable: {e}")


# ---------------------------------------------------------------- journal (Mac, or the online database)
from quantscreen.journal.db import DatabaseUnreachable  # noqa: E402


@app.exception_handler(DatabaseUnreachable)
def _db_unreachable(request: Request, exc: DatabaseUnreachable):
    from fastapi.responses import JSONResponse
    return JSONResponse({"detail": str(exc)}, status_code=503)


def _journal(request: Request):
    from quantscreen import journal
    from .journal_auth import check
    if not journal.enabled():
        raise HTTPException(404, "The journal isn't set up on this site: use the Mac version (localhost:8000), or add an "
                                 "online database (DATABASE_URL) in Render's environment.")
    check(request)
    return journal.Journal()


def _image(data_url: str) -> tuple:
    """'data:image/jpeg;base64,...' -> (bytes, mime)."""
    try:
        head, b64 = data_url.split(",", 1)
        mime = head.split(":")[1].split(";")[0]
        return base64.b64decode(b64, validate=True), mime
    except Exception:
        raise HTTPException(400, "That screenshot couldn't be read")


_LIB: dict = {}


def _library() -> dict:
    """The backtest library files (built by `python -m quantscreen.bt library`, committed, so Render has them)."""
    if not _LIB:
        import json as _json
        from quantscreen.bt.library import OUT, SYMBOL
        f = OUT / f"trades_{SYMBOL}.json"
        if not f.exists():
            raise HTTPException(404, "The backtest library hasn't been built: run python -m quantscreen.bt library")
        lib = _json.loads(f.read_text())
        _LIB.update(lib, study=_json.loads((OUT / f"study_{SYMBOL}.json").read_text()), by_id={t["id"]: t for t in lib["trades"]},
                    bars={}, dir=OUT, symbol=SYMBOL)
    return _LIB


@app.get("/api/library")
def library_list():
    """Every development trade (compact), the setups' rules and the confluence study. Research data, no journal."""
    lib = _library()
    keep = ("id", "setup", "tf", "side", "signal_time", "entry", "stop", "net_r", "win", "n_conf", "conf", "exit_reason")
    return {"meta": lib["meta"], "study": lib["study"], "trades": [{k: t[k] for k in keep} for t in lib["trades"]]}


@app.get("/api/library/trade")
def library_trade(id: str):
    """One trade with the bars around it (EMAs, VWAP, volume) for the chart."""
    import json as _json
    lib = _library()
    t = lib["by_id"].get(id)
    if not t:
        raise HTTPException(404, "No such trade in the library")
    tf = t["tf"]
    if tf not in lib["bars"]:
        b = _json.loads((lib["dir"] / f"bars_{lib['symbol']}_{tf}.json").read_text())
        lib["bars"][tf] = (b["cols"], b["rows"], [r[0] for r in b["rows"]])
    cols, rows, times = lib["bars"][tf]
    import bisect
    before, after = {"15m": 40, "1h": 30, "1d": 60}.get(tf, 40), {"15m": 12, "1h": 10, "1d": 15}.get(tf, 10)
    a = max(0, bisect.bisect_left(times, t["signal_time"]) - before)
    z = min(len(rows), bisect.bisect_right(times, t["exit_time"]) + after)
    key = {"t": "t", "Open": "o", "High": "h", "Low": "l", "Close": "c", "Volume": "v", "e8": "e8", "e21": "e21", "e50": "e50", "vwap": "vwap"}
    bars = [{key[c]: r[i] for i, c in enumerate(cols)} for r in rows[a:z]]
    return {"trade": t, "setup": lib["meta"]["setups"].get(t["setup"]), "bars": bars, "confluences": lib["meta"]["confluences"],
            "sample": lib["meta"]["sample"], "costs": lib["meta"]["costs"]}


@app.get("/api/journal")
def journal_view(request: Request, settle: int = 0, limit: int = 300):
    from quantscreen.journal.settle import settle_open
    from quantscreen.journal.stats import report, trade_report
    from quantscreen.journal.explain import is_mine, outcome
    j = _journal(request)
    settled = settle_open(j) if settle else None
    plans = j.plans(limit=100000)
    mine = [p for p in plans if is_mine(p)]
    system = [p for p in plans if not is_mine(p)]
    # the newest `limit` plans, plus every one of the user's own (few, and the "Your trades" table needs them all)
    ids = {p["id"] for p in plans[:limit]}
    keep = plans[:limit] + [p for p in mine if p["id"] not in ids]
    out_plans = [{k: v for k, v in p.items() if k != "snapshot"} for p in keep]
    # running R per settled plan, exit order, for the terminal's equity curves (every plan, not only the newest)
    def _curve(rows):
        pts = [(p.get("exit_utc") or p.get("settled_utc") or p.get("created_utc") or 0, p["realised_r"]) for p in rows
               if isinstance(p.get("realised_r"), (int, float)) and p["realised_r"] == p["realised_r"]]
        return [[int(t), round(float(r), 4)] for t, r in sorted(pts)]
    shots = j.screenshots_for([p["id"] for p in out_plans])
    for p in out_plans:
        p["screenshots"] = shots.get(int(p["id"]), [])
        p["mine"] = is_mine(p)
        p["outcome"] = outcome(p)
    return {"report_mine": report(mine, by=("setup_id", "settle_tf", "session")), "report": report(system),
            "trades_report": trade_report(j.trades(100000)), "plans": out_plans,
            "trades": j.trades(limit), "equity": {"mine": _curve(mine), "system": _curve([p for p in system if p.get("triggered")])},
            "settled_now": settled, "storage": {**j.storage_used(), "where": j.describe()}}


@app.get("/api/journal/{pid}/detail")
def journal_detail(request: Request, pid: int):
    """One plan: what was known when it was made, a chart of what price did, and why it ended as it did."""
    from quantscreen.journal.chart import plan_chart
    from quantscreen.journal.explain import context, explain, is_mine, outcome
    j = _journal(request)
    p = j.get(pid)
    if not p:
        raise HTTPException(404, "No such plan")
    try:
        chart = plan_chart(p)
    except Exception as e:  # a feed that won't load: show the rest without the chart
        chart = {"error": f"Couldn't load the price chart ({type(e).__name__})."}
    plan = {k: v for k, v in p.items() if k != "snapshot"}
    plan.update(mine=is_mine(p), outcome=outcome(p))
    return {"plan": plan, "context": context(p), "explain": explain(p, chart.get("path")), "chart": chart,
            "screenshots": j.screenshots_for([pid]).get(pid, [])}


@app.get("/api/journal/{pid}/ict")
def journal_ict_check(request: Request, pid: int):
    """Screenshot checklist: each step of the user's ICT model as ticked on the trade and as the code reads it from the bars that
    closed before the entry (quantscreen/journal/ict_check.py). Descriptive only."""
    from quantscreen.journal.ict_check import check
    p = _journal(request).get(pid)
    if not p:
        raise HTTPException(404, "No such plan")
    return jsonable(check(p))


@app.post("/api/journal/{pid}/analysis")
async def journal_analysis(request: Request, pid: int):
    """Save what the AI read off a trade's screenshot (confluences it saw, indicators, a short read of the chart)."""
    import json as _json
    from app.trade_extract import analysis_part
    j = _journal(request)
    p = j.get(pid)
    if not p:
        raise HTTPException(404, "No such plan")
    b = await request.json()
    a = analysis_part(b.get("analysis") or {})
    try:
        snap = _json.loads(p["snapshot"]) if p.get("snapshot") else {}
    except ValueError:
        snap = {}
    if not isinstance(snap, dict):
        snap = {}
    snap["analysis"] = a
    j.update_plan(pid, snapshot=_json.dumps(snap, separators=(",", ":"))[:4000])
    return {"ok": True, "analysis": a}


@app.post("/api/journal/plan")
async def journal_add(request: Request):
    """Hand entry: a plan (settled automatically) or, with exit price, a finished trade."""
    import time as _t
    from quantscreen.journal.explain import feed_and_shift
    from quantscreen.journal.log import log_plan
    from quantscreen.journal.settle import session_name
    j = _journal(request)
    b = await request.json()
    try:
        f = lambda k: float(b[k]) if b.get(k) not in (None, "") else None
        direction = "short" if str(b.get("direction", "long")).lower() == "short" else "long"
        entry, stop, tp1 = f("entry"), f("stop"), f("tp1")
        note = (b.get("notes") or "")[:500]
        if tp1 is None and f("exit_price") is not None and entry is not None and stop is not None:
            # a closed trade with no target on record: a 1R placeholder keeps the plan valid; realised R uses the exit
            tp1 = entry + (1 if direction == "long" else -1) * abs(entry - stop)
            note = (note + " | target not recorded (1R placeholder)").strip(" |")
        created = int(pd_ts(b["created"]).timestamp()) if b.get("created") else int(_t.time())
        tf = b.get("timeframe") or "15m"
        feed, shift = (b["price_feed"], float(b.get("price_shift") or 0)) if b.get("price_feed") else feed_and_shift(str(b["market"]).upper())
        pid = log_plan(j, source="manual", setup_id=(b.get("setup_id") or "manual").strip()[:60], market=str(b["market"]).upper()[:20],
                       direction=direction, entry_type=b.get("entry_type") or "market", entry=entry, stop=stop, tp1=tp1, tp2=f("tp2"),
                       settle_tf="1d" if tf in ("1d", "1w") else "15m", max_hold_bars=int(b.get("max_hold_bars") or 16),
                       timeframe=tf, horizon=b.get("horizon") or "manual", taken=1 if b.get("taken") else 0,
                       off_system=1 if b.get("off_system") else 0, notes=note, created_utc=created,
                       price_feed=feed, price_shift=shift)
        if pid is not None and isinstance(b.get("analysis"), dict):  # what the AI read off the screenshot, kept with the trade
            import json as _json
            from app.trade_extract import analysis_part
            j.update_plan(pid, snapshot=_json.dumps({"analysis": analysis_part(b["analysis"])}, separators=(",", ":"))[:4000])
        conf = b.get("confluences") or []
        conf = [str(x).strip().replace(",", " ")[:40] for x in (conf if isinstance(conf, list) else [conf]) if str(x).strip()]
    except (KeyError, ValueError, TypeError) as e:
        raise HTTPException(400, f"Check the fields: {e}")
    if pid is None:
        raise HTTPException(400, "Those levels don't make a valid plan (stop must be on the losing side, target on the winning side).")
    if conf:
        j.update_plan(pid, confluences=",".join(conf[:30]))
    link = {"card_id": (b.get("card_id") or "")[:120] or None, "idea": "card" if b.get("card_id") else (b.get("idea") or "own")[:10],
            "mistakes": ",".join(str(x)[:30] for x in (b.get("mistakes") or [])[:10]) or None,
            "planned_entry": f("planned_entry"), "planned_stop": f("planned_stop"), "planned_tp1": f("planned_tp1")}
    j.update_plan(pid, **link)
    if b.get("screenshot"):
        data, mime = _image(b["screenshot"])
        try:
            j.add_screenshot(pid, data, mime, b.get("shot_w"), b.get("shot_h"), b.get("shot_caption"))
        except ValueError as e:
            raise HTTPException(400, str(e))
    exit_px = f("exit_price")
    if exit_px is not None:  # a finished trade: settle it at the price you got
        sgn = 1 if direction == "long" else -1
        risk = abs(entry - stop)
        p = j.get(pid)
        gross = sgn * (exit_px - entry) / risk
        j.update_plan(pid, status="settled", triggered=1, fill_price=entry, exit_price=exit_px, exit_reason="manual",
                      trigger_utc=created, exit_utc=int(pd_ts(b["closed"]).timestamp()) if b.get("closed") else created,
                      gross_r=round(gross, 4), realised_r=round(gross - (p["cost_points"] or 0) / risk, 4),
                      session=session_name(pd_ts(created)), settled_utc=int(_t.time()))
    return {"id": pid}


def pd_ts(x):
    import pandas as pd
    t = pd.Timestamp(x, unit="s", tz="UTC") if isinstance(x, (int, float)) else pd.Timestamp(x)
    return t.tz_localize("Europe/Dublin") if t.tzinfo is None else t


_SCANNER_FILES: dict = {}


@app.get("/api/scanner")
def scanner_view(request: Request):
    """The live scanner's page (quantscreen/scanner/status.py). The user's own Takes and Skips only with the alert code."""
    from quantscreen.notify import push
    from quantscreen.scanner import status
    if not _SCANNER_FILES:
        root = STATIC.parents[1]
        _SCANNER_FILES.update(cfg=json.loads((root / "research/live_scanner/prereg.json").read_text()),
                              tested=json.loads((root / "backtests/research/live_scanner_records.json").read_text())["alerts_test"])
    try:
        return jsonable(status.load(_SCANNER_FILES["cfg"], _SCANNER_FILES["tested"], push.secret_ok(request.headers.get("x-push-secret"))))
    except Exception:  # noqa: BLE001
        raise HTTPException(503, "the online journal can't be reached")


@app.get("/api/book/working")
def book_working():
    """What's working: every settled system virtual trade by strategy and type of trade (saved hourly by the GitHub job)."""
    from quantscreen.book.working import load
    return jsonable(load())


@app.get("/api/book/gallery")
def book_gallery(strategy: str = "", outcome: str = "", limit: int = 12, offset: int = 0):
    """Trade gallery: frozen charts of settled system virtual trades (quantscreen/journal/snapshots.py; never the user's own)."""
    from quantscreen import journal
    if not journal.enabled():
        return {"unavailable": True}
    from quantscreen.journal.snapshots import gallery
    try:
        return jsonable(gallery(strategy=strategy or None, outcome=outcome or None, limit=limit, offset=max(0, offset)))
    except Exception as e:  # database down: the card hides itself
        return {"unavailable": True, "why": type(e).__name__}


@app.get("/api/ict_live")
def ict_live():
    """Today's setups from the user's ICT model (saved by the 15-minute GitHub job; the server never scans)."""
    from research.search.user_ict_live import load
    return jsonable(load())


@app.get("/api/journal/ict")
def journal_ict(request: Request):
    """Your ICT trades (setup 'ict') step by step: each checklist step ticked or not, entry type, killzone, liquidity swept."""
    from quantscreen.journal.ict_review import review
    return jsonable(review(_journal(request).plans(limit=100000, light=True)))


@app.get("/api/journal/review")
def journal_review(request: Request, days: int = 7):
    """Phase 7: your execution vs the system's result on the same calls, mistakes, and the weekly review."""
    from quantscreen.journal.review import review
    return jsonable(review(_journal(request), days=max(1, min(int(days), 90))))


@app.get("/api/journal/extract-spec")
def journal_extract_spec():
    """The instructions and JSON schema, so Gemini / local models in the browser read screenshots the same way."""
    from .trade_extract import CONFLUENCES, PROMPT, SCHEMA
    return {"prompt": PROMPT, "schema": SCHEMA, "confluences": CONFLUENCES}


@app.post("/api/journal/extract")
async def journal_extract(request: Request, x_anthropic_key: Optional[str] = Header(None)):
    """Read a trade off a screenshot. With {"image": dataURL} Claude reads it here (your key, or the
    server's); with {"result": {...}} (Gemini or a local model ran in the browser) it's only cleaned up."""
    from .ai import MODEL, ai_available
    from .trade_extract import extract_with_claude, normalise
    _journal(request)
    b = await request.json()
    if isinstance(b.get("result"), dict):
        return normalise(b["result"])
    key = (x_anthropic_key or "").strip() or None
    if key and (not key.startswith("sk-ant-") or len(key) > 300):
        raise HTTPException(400, "That doesn't look like an Anthropic API key (it should start with sk-ant-).")
    if not key and not ai_available():
        raise HTTPException(400, "No AI set up to read screenshots: add your Claude key, or pick Gemini or Local, in AI settings.")
    data, mime = _image(b.get("image", ""))
    if len(data) > 5_000_000:
        raise HTTPException(400, "Screenshot too large")
    try:
        return normalise(extract_with_claude(data, mime, key, MODEL))
    except anthropic.AuthenticationError:
        raise HTTPException(401, "Your Anthropic API key was rejected. Check it in AI settings.")
    except (ValueError, KeyError) as e:
        raise HTTPException(422, f"Couldn't read a trade from that screenshot: {e}")
    except anthropic.APIError as e:
        raise HTTPException(502, f"Claude couldn't read the screenshot right now ({type(e).__name__}). Try again.")


@app.post("/api/journal/{pid}/screenshot")
async def journal_shot_add(pid: int, request: Request):
    j = _journal(request)
    if not j.get(pid):
        raise HTTPException(404, "No such plan")
    b = await request.json()
    data, mime = _image(b.get("image", ""))
    try:
        sid = j.add_screenshot(pid, data, mime, b.get("w"), b.get("h"), b.get("caption"))
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"id": sid}


@app.get("/api/journal/screenshot/{sid}")
def journal_shot(sid: int, request: Request):
    j = _journal(request)
    s = j.screenshot(sid)
    if not s:
        raise HTTPException(404, "No such screenshot")
    return Response(s["data"], media_type=s["mime"], headers={"Cache-Control": "private, max-age=86400"})


@app.post("/api/journal/{pid}/taken")
async def journal_taken(pid: int, request: Request):
    j = _journal(request)
    b = await request.json()
    state = b.get("state")
    if state not in ("taken", "skipped", "off_system"):
        raise HTTPException(400, "state must be taken, skipped or off_system")
    if not j.get(pid):
        raise HTTPException(404, "No such plan")
    j.update_plan(pid, taken=1 if state in ("taken", "off_system") else 0, off_system=1 if state == "off_system" else 0)
    return {"ok": True}


@app.post("/api/journal/import")
async def journal_import(request: Request, file: UploadFile = File(...), fmt: str = Form("generic"),
                         broker: str = Form("FX Replay")):
    from quantscreen.journal.importers import import_generic, import_trading212
    j = _journal(request)
    raw = await file.read()
    if len(raw) > 5_000_000:
        raise HTTPException(400, "File too large (5 MB max)")
    text = raw.decode("utf-8-sig", errors="replace")
    try:
        return import_trading212(j, text) if fmt == "t212" else import_generic(j, text, broker[:40])
    except ValueError as e:
        raise HTTPException(400, str(e))


# ---------------------------------------------------------------- public alternative data (calendar, filings, contracts)
_ALT: dict = {"t": 0.0, "d": None}


def _altdata() -> dict:
    """The Mac's data/altdata.db when it has data, else the committed snapshot (Render). Cached 10 minutes."""
    import time as _t
    if _ALT["d"] is None or _t.time() - _ALT["t"] > 600:
        from quantscreen.altdata.snapshot import load_for_site
        _ALT.update(d=load_for_site(), t=_t.time())
    if not _ALT["d"]:
        raise HTTPException(404, "No public data yet: run python -m quantscreen.altdata update, then snapshot")
    return _ALT["d"]


@app.get("/api/altdata")
def altdata_view():
    """Upcoming scheduled events, recent insider / congress filings (by public date), contracts, event studies."""
    return _altdata()


@app.get("/api/eventrisk")
def eventrisk_view(symbol: str, days: int = 14):
    """Scheduled events in the next `days` days that matter for this symbol (economic, FOMC, its earnings)."""
    import pandas as _pd
    from quantscreen.altdata.calendar import filter_events
    d = _altdata()
    days = max(1, min(int(days), 60))
    now = _pd.Timestamp.now(tz="UTC")
    gen = _pd.Timestamp(d["generated_at"])
    age_days = (now - gen).total_seconds() / 86400
    return {"symbol": symbol.upper(), "days": days, "as_of": d["generated_at"], "source": d.get("source"),
            "stale": age_days > 7, "age_days": round(age_days, 1),
            "events": filter_events(d.get("events", []), symbol, now, now + _pd.Timedelta(days=days))}


@app.get("/api/orderflow")
def orderflow(symbol: str, mode: str = "invest", range: str = "today", price: Optional[float] = None):
    """Estimated buy/sell flow, cumulative delta and volume profile. price: align the levels to
    the price the dashboard shows (cash index, or the user's broker price)."""
    try:
        return build_order_flow(symbol, "trade" if mode == "trade" else "invest", range, price if price and price > 0 else None)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(502, f"Order flow unavailable for {symbol}: {e}")


def _risked(card: dict, risk: Optional[str], account, risk_pct, currency, kind) -> dict:
    """Phase 5: size the card and enforce your limits. risk = JSON {settings: {...}, state: {day_r, day_trades, open}}."""
    from quantscreen.engine.risk import apply_risk
    try:
        r = json.loads(risk) if risk else {}
    except ValueError:
        raise HTTPException(400, "risk must be JSON")
    st = {**({"account": account, "risk_pct": risk_pct, "currency": currency} if account else {}), **(r.get("settings") or {})}
    k = "index" if kind == "index" else "commodity" if kind == "commodity" else "fx" if kind == "fx" else "crypto" if kind == "crypto" else "stock"
    return apply_risk(card, st, r.get("state"), k)


@app.get("/api/decision")
def decision(symbol: str, mode: str = "trade", as_of: Optional[str] = None, account: Optional[float] = None,
             risk_pct: Optional[float] = None, currency: str = "EUR", risk: Optional[str] = None):
    """The engine's Decision Card. as_of (UTC, e.g. 2026-11-18T15:00Z) replays what it would have said then."""
    from quantscreen.engine import analyze
    try:
        card = analyze(symbol, "invest" if mode == "invest" else "trade", as_of)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(502, f"Decision unavailable for {symbol}: {e}")
    if risk or account:
        from quantscreen.instruments import resolve
        card = _risked(card, risk, account, risk_pct, currency, resolve(symbol)["kind"])
    return jsonable(card)


@app.post("/api/position")
async def position(request: Request):
    """'I'm already in': {symbol, side, entry, stop?, t1?, size?, entered_utc?} -> HOLD / TRIM / ADD / EXIT / MOVE STOP."""
    from quantscreen.engine.decision import decide, load_edge, load_params, manage
    from quantscreen.engine.snapshot import build_snapshot
    b = await request.json()
    try:
        side = str(b["side"]).lower()
        if side not in ("long", "short"):
            raise ValueError("side must be long or short")
        pos = {"side": side, "entry": float(b["entry"]), "stop": float(b["stop"]) if b.get("stop") else None,
               "t1": float(b["t1"]) if b.get("t1") else None, "size": b.get("size"), "entered_utc": b.get("entered_utc")}
        snap = build_snapshot(str(b["symbol"]), "trade")
    except (KeyError, ValueError, TypeError) as e:
        raise HTTPException(400, f"Position not understood: {e}")
    p = load_params()
    card = decide(snap, p, load_edge())
    from quantscreen.book.live import tag as _tag
    return jsonable({"position": manage(snap, pos, p, card), "decision": _tag(card)})


@app.get("/api/enginescan")
def enginescan(tickers: str = "", risk: Optional[str] = None):
    """Phase 6: the engine's scan, ranked by measured edge (top 5 valid cards, else the closest paper setups)."""
    from quantscreen.engine.scanner import scan as _scan
    syms = [t.strip().upper() for t in tickers.split(",") if t.strip()][:30] or None
    out = _scan(syms)
    if risk:
        out = {**out, "top": [_risked(c, risk, None, None, "EUR", None) for c in out["top"]]}
    return jsonable(out)


@app.get("/api/book")
def strategy_book():
    """The strategy book (backtests/book/book.json, committed): python -m quantscreen.book run."""
    import json as _json
    from pathlib import Path as _P
    f = _P(__file__).resolve().parents[1] / "backtests" / "book" / "book.json"
    if not f.exists():
        raise HTTPException(404, "No strategy book yet: run python -m quantscreen.book run on the Mac.")
    out = _json.loads(f.read_text())
    from quantscreen.book.live import ENGINE_IDS, engine_label
    out["engine"] = [engine_label(k) for k in ENGINE_IDS]  # S12-S18: the decision engine's setups, out-of-sample replay
    rep = _P(__file__).resolve().parents[1] / "backtests" / "replication" / "ict.json"
    if rep.exists():  # the replication on new markets (research/replicate_ict.json): shown next to the record it tested
        r = _json.loads(rep.read_text()).get("results", {})
        for c in out["cells"]:
            p = (r.get(c["strategy"]) or {}).get("new_cfd_pooled") if c["group"] == "cfd_proxies" else None
            if p and p.get("all", {}).get("trades"):
                c["replication"] = (f"replication on 11 new index and commodity markets: {p['all']['trades']} trades, "
                                    f"{p['all']['net_r']:+.2f}R a trade ({p['label']})")
    return jsonable(out)


@app.get("/api/book/signals")
def strategy_book_signals():
    """Today's strategy-book signals (backtests/book/signals.json, written by the nightly job): LONG/SHORT only for proven strategies."""
    from quantscreen.book.live import cached_signals
    return jsonable(cached_signals())


@app.get("/api/book/etf_trend")
def strategy_book_etf_trend():
    """The monthly ETF trend rule for Invest (TRIAL): each ETF's state at the last completed month-end, from the nightly signals file."""
    from quantscreen.book.live import cached_signals
    d = cached_signals()
    et = d.get("etf_trend")
    if not et or et.get("error"):
        raise HTTPException(404, (et or {}).get("error") or "No ETF trend signals yet: the nightly job writes them.")
    return jsonable({**et, "built": d.get("built"), "stale": d.get("stale")})


@app.get("/api/book/breakout_hold")
def strategy_book_breakout_hold():
    """X2501, the breakout long hold on the ETFs (TRIAL): today's breakouts, holds and recent exits, from the nightly signals file."""
    from quantscreen.book.live import cached_signals
    d = cached_signals()
    bh = d.get("breakout_hold")
    if not bh or bh.get("error"):
        raise HTTPException(404, (bh or {}).get("error") or "No breakout-hold signals yet: the nightly job writes them.")
    return jsonable({**bh, "built": d.get("built"), "stale": d.get("stale")})


@app.get("/api/book/paper")
def strategy_paper_trades():
    """The live scanner's virtual trades from the online journal (system plans only; the user's own trades are never included)."""
    from quantscreen import journal as J
    from quantscreen.book.live_scan import paper_summary
    if not J.enabled():
        raise HTTPException(404, "The journal is off on this server.")
    try:
        return jsonable(paper_summary(J.Journal()))
    except Exception as e:
        raise HTTPException(503, f"Journal unavailable: {type(e).__name__}")


@app.get("/api/book/lab")
def strategy_lab():
    """The strategy lab's notes (docs/STRATEGY_LAB.md, written nightly by the Mac's lab job): the newest entries first."""
    import re
    f = Path(__file__).resolve().parents[1] / "docs" / "STRATEGY_LAB.md"
    if not f.exists():
        return {"exists": False, "entries": [], "updated": None}
    text = f.read_text()
    parts = re.split(r"(?m)^(?=## )", text)
    head, entries = (parts[0], parts[1:]) if parts and not parts[0].startswith("## ") else ("", parts)
    return {"exists": True, "header": head.strip()[:2000], "entries": [e.strip()[:20000] for e in reversed(entries)][:30],
            "updated": int(f.stat().st_mtime)}


@app.get("/api/research/short")
def research_short_trial():
    """The short-term daily trial (research/forward_short*.json): frozen daily strategies on 19 index markets, judged only at checkpoints."""
    import json as _json
    f = Path(__file__).resolve().parents[1] / "backtests" / "research" / "short_forward.json"
    if not f.exists():
        raise HTTPException(404, "No short-term trial yet: the nightly job builds it.")
    d = _json.loads(f.read_text())
    d.pop("virtual_trades", None)
    return d


@app.get("/api/research/lab")
def research_backtest_lab():
    """Backtest lab (research/lab): the brief's new strategies judged out-of-sample on ten fixed criteria, plus what was tested before."""
    import json as _json
    f = Path(__file__).resolve().parents[1] / "backtests" / "research" / "lab.json"
    if not f.exists():
        raise HTTPException(404, "No backtest lab run yet.")
    return _json.loads(f.read_text())


@app.get("/api/research/library")
def research_library():
    """Strategy library A-S playbook: every strategy (none retired), its backtest status, live virtual test and adjusted versions."""
    from research.library.site import payload
    return payload()


@app.get("/api/book/ladder")
def strategy_ladder():
    """Test ladder: every strategy that showed +R in any test, each independent test it faced, and its verdict (quantscreen/book/ladder.py)."""
    import json as _json
    from quantscreen.book.ladder import build
    from quantscreen.book.live import cached_signals
    tf = Path(__file__).resolve().parents[1] / "backtests" / "research" / "live_tracker.json"
    return jsonable(build(cached_signals(), _json.loads(tf.read_text()) if tf.exists() else None))


_PLUS_R: dict = {}


@app.get("/api/book/plus_r")
def strategy_plus_r():
    """What is bringing +R: every virtually traded strategy ranked by total R (book scoreboard, lab and X1701 forward files, research
    tracker, live scanner). Cached 10 minutes. Progress only: nothing here is proven."""
    import json as _json
    import time as _t
    if _PLUS_R.get("at", 0) > _t.time() - 600:
        return _PLUS_R["out"]
    from quantscreen.book.live import cached_signals
    from quantscreen.book.plus_r import build
    root = Path(__file__).resolve().parents[1]
    tf = root / "backtests" / "research" / "live_tracker.json"
    tracker = _json.loads(tf.read_text()) if tf.exists() else None
    paper = None
    try:
        from quantscreen import journal as J
        if J.enabled():
            from quantscreen.book.live_scan import paper_summary
            paper = paper_summary(J.Journal())
    except Exception:
        paper = None  # the journal is optional here; the forward files still rank
    sf = root / "backtests" / "research" / "short_forward.json"
    out = jsonable(build(cached_signals(), tracker, paper, _json.loads(sf.read_text()) if sf.exists() else None))
    out["journal"] = paper is not None
    _PLUS_R.update(at=_t.time(), out=out)
    return out


_WEEKLY: dict = {}


@app.get("/api/agents/weekly")
def agents_weekly():
    """The weekly report's evidence (quantscreen/agents/weekly.py): last week's virtual trades, the AI critic's reviews and whether its
    scores predict results, the research tracker and the +R leaders. System plans only; never the user's own trades. Cached 10 minutes.
    The Mac's Goose + Ollama report reads it (scripts/weekly_report.sh), because the Mac can't reach the online journal."""
    import time as _t
    if _WEEKLY.get("at", 0) > _t.time() - 600:
        return _WEEKLY["out"]
    from quantscreen.agents.weekly import evidence
    try:
        leaders = (strategy_plus_r() or {}).get("plus_r") or []
    except Exception:
        leaders = []
    out = jsonable(evidence(leaders=leaders))
    _WEEKLY.update(at=_t.time(), out=out)
    return out


_AIDESK: dict = {}
AIDESK_MAX_BYTES = 400_000


def _aidesk_store():
    from quantscreen.book.live_scan import _db
    return _db()


@app.post("/api/agents/desk/ingest")
async def agents_desk_ingest(request: Request):
    """The Mac's daily AI desk (quantscreen/agents/desk_daily.py) posts its latest calls and record here (owner only: X-Push-Secret).
    Kept in the online journal (table live_scan, id 'ai_desk'); the site never runs the desk itself."""
    _push_auth(request)
    raw = await request.body()
    if len(raw) > AIDESK_MAX_BYTES:
        raise HTTPException(413, "Too large.")
    try:
        body = json.loads(raw)
        assert isinstance(body, dict) and isinstance(body.get("latest"), list)
    except Exception:
        raise HTTPException(400, "Expected the desk's JSON payload.")
    import time as _t
    c = _aidesk_store()
    if c is None:
        _AIDESK.update(at=_t.time(), out=body)  # no online journal (the Mac): keep it in memory
        return {"saved": "memory"}
    with c:
        c.execute("INSERT INTO live_scan (id, built_utc, body) VALUES (?, ?, ?) ON CONFLICT (id) DO UPDATE SET built_utc = EXCLUDED.built_utc, "
                  "body = EXCLUDED.body", ("ai_desk", int(_t.time()), json.dumps(body)))
    _AIDESK.clear()
    return {"saved": "journal"}


@app.get("/api/agents/desk")
def agents_desk():
    """The daily AI desk's latest BUY / SELL / HOLD opinions and its settled record (untested AI opinion, never the system's call)."""
    import time as _t
    if _AIDESK.get("at", 0) > _t.time() - 300 and _AIDESK.get("out"):
        return _AIDESK["out"]
    c = _aidesk_store()
    out = None
    if c is not None:
        with c:
            r = c.execute("SELECT built_utc, body FROM live_scan WHERE id = ?", ("ai_desk",)).fetchone()
        if r:
            built, body = (r["built_utc"], r["body"]) if isinstance(r, dict) else (r[0], r[1])  # Postgres rows are dicts
            out = json.loads(body)
            out["received_utc"] = int(built)
    if out is None:
        out = _AIDESK.get("out")
    if out is None:
        raise HTTPException(404, "No AI desk run yet: the Mac runs it on weekday evenings.")
    _AIDESK.update(at=_t.time(), out=out)
    return out


@app.get("/api/agents/mytrades")
def agents_mytrades(request: Request):
    """Owner only (X-Push-Secret): the user's own settled trades, the few fields the Mac's pattern finder needs
    (quantscreen/agents/yourtrades.py). Never public, never cached."""
    _push_auth(request)
    from quantscreen import journal
    from quantscreen.journal.explain import is_mine
    if not journal.enabled():
        raise HTTPException(404, "No journal on this site.")
    keep = ("id", "created_utc", "trigger_utc", "exit_utc", "market", "direction", "entry", "stop", "tp1", "tp2", "fill_price", "exit_price",
            "realised_r", "gross_r", "setup_id", "timeframe", "mistakes", "source", "status", "exit_reason")
    rows = [p for p in journal.Journal().plans(limit=100000, light=True) if is_mine(p) and p.get("status") == "settled"
            and p.get("realised_r") is not None and p.get("source") != "paper"]
    return {"trades": [{k: p.get(k) for k in keep} for p in rows]}


@app.get("/api/book/scoreboard")
def strategy_book_scoreboard():
    """Every strategy virtually traded from 23 Nov 2026 and kept or dropped by fixed rules (validation/forward_all.json)."""
    from quantscreen.book.live import cached_signals
    f = cached_signals().get("scoreboard")
    if not f or f.get("error"):
        raise HTTPException(404, (f or {}).get("error") or "No scoreboard yet: the nightly job builds it.")
    return jsonable(f)


@app.get("/api/book/log")
def strategy_book_log(min_trades: int = 100, limit: int = 50):
    """Every strategy x market group x variant's whole-history backtest (book.json variant_log), best net R first. In-sample: with
    this many variants the top of the list is flattered by luck; the forward tests decide."""
    import json as _json
    f = Path(__file__).resolve().parents[1] / "backtests" / "book" / "book.json"
    b = _json.loads(f.read_text())
    rows = [{"strategy": c["strategy"], "name": c["name"], "group": c["group"], "timeframe": c["timeframe"], "variant": v, **st}
            for c in b["cells"] for v, st in (c.get("variant_log") or {}).items()]
    good = sorted([r for r in rows if r["trades"] >= min_trades], key=lambda r: -r["net_r"])
    return {"built": b.get("built"), "data_end": b.get("data_end"), "variants_logged": len(rows), "with_min_trades": len(good),
            "positive_after_costs": sum(r["net_r"] > 0 for r in good),
            "interval_above_0": sum((r["ci95"][0] or -1) > 0 for r in good), "top": good[:max(1, min(limit, 500))],
            "note": "Whole history, every variant, in-sample (not walk-forward). With thousands of variants about 1 in 40 shows an interval "
                    "above 0 by luck alone; only the forward tests can confirm one. Per-market rows: backtests/book/site_trades/ledger_markets.csv.gz."}


@app.get("/api/book/wide")
def strategy_book_wide():
    """Every menu variant of every book strategy virtually traded from 30 Nov 2026 (validation/forward_wide.json), compact summary."""
    from quantscreen.book.live import cached_signals
    f = cached_signals().get("wide")
    if not f or f.get("error"):
        raise HTTPException(404, (f or {}).get("error") or "No wide test yet: the nightly job builds it.")
    return jsonable(f)


@app.get("/api/research/tracker")
def research_tracker():
    """The live profitability tracker: every promising strategy's virtual record next to its backtest (backtests/research/live_tracker.json)."""
    import json as _json
    from pathlib import Path as _P
    f = _P(__file__).resolve().parents[1] / "backtests" / "research" / "live_tracker.json"
    if not f.exists():
        raise HTTPException(404, "The tracker hasn't run yet (python -m research.tracker).")
    return jsonable(_json.loads(f.read_text()))


@app.get("/api/research/calendar")
def research_calendar():
    """Turn of the month and the monthly index trend: their replication on unseen data and their virtual trades (nightly)."""
    import json as _json
    from pathlib import Path as _P
    d = _P(__file__).resolve().parents[1] / "backtests" / "research"
    out = {}
    for k, name in (("forward", "calendar_forward.json"), ("replication", "replication.json"), ("best", "best_forward.json"),
                    ("portfolio", "portfolio.json")):
        f = d / name
        out[k] = _json.loads(f.read_text()) if f.exists() else None
    for k in ("forward", "best"):
        if out.get(k):
            out[k].pop("virtual_trades", None)
    return jsonable(out)


@app.get("/api/rulebook")
def rulebook_results():
    """The user's rulebook tested (backtests/research/my_strategies.json) and its virtual trades (my_forward.json)."""
    import json as _json
    from pathlib import Path as _P
    d = _P(__file__).resolve().parents[1] / "backtests" / "research"
    out = {}
    for k, name in (("backtest", "my_strategies.json"), ("forward", "my_forward.json"), ("ict", "user_ict_forward.json")):
        f = d / name
        out[k] = _json.loads(f.read_text()) if f.exists() else None
    for k in ("forward", "ict"):  # ict: the user's ICT model traded virtually from 11 Dec 2026 (research/forward_user_ict.json)
        if out[k]:
            out[k].pop("virtual_trades", None)
    return jsonable(out)


@app.get("/api/news")
def news(market: Optional[str] = None, limit: int = 40):
    """Early-news items (quantscreen/news): first-seen time, source, category, keyword sentiment, price reaction."""
    from quantscreen.news.pipeline import latest
    drift = None
    try:
        from quantscreen.news.drift import summary
        from quantscreen.news.pipeline import _db
        drift = summary(_db())
    except Exception:
        pass
    try:
        return jsonable({"ok": True, "items": latest(min(limit, 100), market), "drift": drift, "note": "Public sources, polled every 5 minutes in market "
                         "hours. Sentiment is a keyword reading (untested). Information, not instructions or advice."})
    except Exception as e:
        return {"ok": False, "items": [], "note": f"News store unavailable ({type(e).__name__})."}


@app.get("/api/bigmoney")
def bigmoney():
    """The Big money panel: free daily readings (VIX term structure, credit, dollar, yields, VVIX, SKEW, oil, gold), each with its test label."""
    from quantscreen.bigmoney_panel import panel
    try:
        return jsonable(panel())
    except Exception as e:
        return {"ok": False, "note": f"Big money data unavailable ({type(e).__name__})."}


@app.get("/api/tape")
def tape_view():
    """Ticker tape and watchlist quotes (terminal site): one batched Yahoo daily download, cached 2 minutes, about 15 minutes
    delayed. Descriptive only."""
    from quantscreen.tape import tape
    try:
        return jsonable(tape())
    except Exception as e:
        return {"ok": False, "rows": [], "note": f"Quotes unavailable ({type(e).__name__})."}


@app.get("/api/book/trading_report")
def trading_report_view():
    """Trading report: tested and virtual results, best-supported holdings and dated entries, real-money readiness. Advisory only."""
    from quantscreen.book.live import cached_signals
    from quantscreen.book.trading_report import build
    from quantscreen.book.working import load
    try:
        w = load()
    except Exception:  # journal down: the tested half still shows
        w = None
    return jsonable(build(cached_signals(), w))


@app.get("/api/outlook")
def outlook_view(symbol: str = "US500"):
    """Chance of a higher close and the usual price range by timeframe (direction_v1). Descriptive only: never changes a card or alert."""
    import re
    from quantscreen.outlook import live
    if not re.fullmatch(r"[A-Za-z0-9.^=\-]{1,12}", symbol):
        raise HTTPException(400, "Enter a ticker such as NVDA or US500")
    try:
        return jsonable(live(symbol))
    except Exception as e:
        return {"ok": False, "note": f"No outlook for {symbol.upper()} ({type(e).__name__})."}


@app.get("/api/riskboard")
def riskboard_view():
    """Risk board (TradingAgents' free risk maths, ported): per-market volatility / VaR / drawdown / beta, correlations, in-sample
    weights, and the combined risk of the trades the user said they're in. Descriptive only."""
    from quantscreen.riskboard import board
    try:
        return jsonable(board(with_trades=True))
    except Exception as e:
        return {"ok": False, "note": f"Risk board unavailable ({type(e).__name__})."}


@app.get("/api/predictions")
def predictions_view():
    """Polymarket crowd odds on open macro markets (public gamma API, no key), cached 30 minutes. Context only."""
    from quantscreen.altdata.polymarket import board
    try:
        return jsonable({"ok": True, **board()})
    except Exception as e:
        return {"ok": False, "note": f"Prediction markets unavailable ({type(e).__name__})."}


@app.get("/api/valuation")
def valuation_view(symbol: str, growth: float = 8.0, years: int = 5, fade: Optional[float] = None, terminal: float = 2.5,
                   rf: float = 4.0, erp: float = 5.0, discount: Optional[float] = None):
    """DCF what-if on Yahoo's free figures with the user's assumptions (ported from TradingAgents). Untested; not a trade call."""
    from quantscreen.valuation_dcf import valuation
    sym = symbol.strip().upper()
    if not sym or len(sym) > 12 or not all(ch.isalnum() or ch in ".-^=" for ch in sym):
        raise HTTPException(400, "Give a stock symbol, e.g. AAPL.")
    if not (1 <= years <= 15):
        raise HTTPException(400, "Years must be 1 to 15.")
    try:
        return jsonable(valuation(sym, growth, years, fade, terminal, rf, erp, discount_pct=discount))
    except Exception as e:
        if "RateLimit" in type(e).__name__:
            return {"error": "Yahoo is refusing fundamentals requests from the website's server right now (rate limit). Try later, or run "
                             "it on the Mac's local site (http://localhost:8000), where it works."}
        return {"error": f"Valuation unavailable ({type(e).__name__})."}


@app.post("/api/smc/rulebook")
async def smc_rulebook(request: Request):
    """Chart overlay: the rulebook's building blocks (docs/strategy-rulebook.md Part B) on the candles sent (the ones on screen)."""
    from quantscreen.engine.smc.overlay import build
    b = await request.json()
    bars = b.get("bars") or []
    if not isinstance(bars, list) or len(bars) > 1500:
        raise HTTPException(400, "Send up to 1,500 candles: [{t, o, h, l, c}].")
    try:
        return jsonable(build([{k: float(x[k]) for k in ("t", "o", "h", "l", "c")} for x in bars]))
    except (KeyError, TypeError, ValueError):
        raise HTTPException(400, "Each candle needs t, o, h, l, c.")


@app.get("/api/rulebook/checklist")
def rulebook_checklist(market: str = "US100", strategy: str = "U19"):
    """Checklist mode: the strategy's rules in order on live completed candles (Yahoo futures, delayed), ✓ / ✗ each, plan and story."""
    from quantscreen.engine.smc.checklist import check
    try:
        return jsonable(check(market, strategy))
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get("/api/rulebook/shadow")
def rulebook_shadow():
    """Every plan the rulebook checklists drew live, PASS or FAIL, settled as a would-be trade (quantscreen/engine/smc/shadow.py)."""
    from quantscreen import journal
    if not journal.enabled():
        return {"unavailable": True}
    from quantscreen.engine.smc.shadow import summary
    try:
        return jsonable(summary())
    except Exception as e:  # database down: the section hides itself
        return {"unavailable": True, "why": type(e).__name__}


@app.get("/api/research/forward")
def research_forward():
    """The research forward test (backtests/research/forward.json, nightly): virtual trades of the PROMISING strategies vs their backtest."""
    import json as _json
    from pathlib import Path as _P
    f = _P(__file__).resolve().parents[1] / "backtests" / "research" / "forward.json"
    if not f.exists():
        raise HTTPException(404, "The research forward test hasn't run yet (python -m research.forward run).")
    d = _json.loads(f.read_text())
    d.pop("virtual_trades", None)
    return jsonable(d)


@app.get("/api/book/forward")
def strategy_book_forward():
    """Forward test of the strategies with a positive record (validation/forward_book.json): progress, judged once at 100 trades."""
    from quantscreen.book.live import cached_signals
    f = cached_signals().get("forward")
    if not f or f.get("error"):
        raise HTTPException(404, (f or {}).get("error") or "No forward test results yet: the nightly job writes them weekly.")
    return jsonable(f)


@app.get("/api/setuplist")
def setuplist_view():
    """Every setup found now with its history (win rate, average R, trades, dates): the 15-minute GitHub job's saved list."""
    from quantscreen.setuplist import for_site
    return for_site()


@app.post("/api/setuplist/watch")
async def setuplist_watch(request: Request):
    """'Email me when to take it' on an armed / waiting setup card. Only setups in the current saved list; at most 40 a day."""
    from quantscreen.setuplist import for_site, watch, watched
    body = await request.json()
    key = str(body.get("key") or "")
    d = for_site()
    row = next((x for x in d.get("setups", []) if x.get("key") == key), None)
    if row is None:
        raise HTTPException(404, "That setup isn't in the current list.")
    if len(watched()) >= 40:
        raise HTTPException(429, "Already watching 40 setups today.")
    if not watch(key, row.get("market", ""), f"{row.get('side')} {row.get('market')} {row.get('name')}"):
        raise HTTPException(503, "Can't save the watch right now.")
    return {"ok": True, "watching": f"{row.get('side')} {row.get('market')}: you'll get an e-mail when it triggers (checked every 15 minutes)."}


@app.get("/api/playbook")
def playbook_view():
    """Virtual alert trades and the user's trades, reviewed after they close; findings per strategy (quantscreen/alerts_book.py)."""
    from quantscreen.alerts_book import load_playbook
    return load_playbook() or {"strategies": [], "reviews": [], "note": "No reviews yet: the 15-minute job builds them as trades close."}


@app.get("/api/live_setups")
def live_setups():
    """Today's live paper setups from every same-day 15m strategy under test on 18 markets (TRIAL): the hourly job's saved scan."""
    from quantscreen.book.live_scan import for_site
    return jsonable(for_site())


@app.get("/api/book/export/{sid}/{group}")
def strategy_book_export(sid: str, group: str):
    """One strategy's out-of-sample record trades as CSV, to step through in FX Replay or TradingView."""
    import re as _re
    from pathlib import Path as _P
    from fastapi.responses import Response
    if not _re.fullmatch(r"S\d{1,2}", sid) or not _re.fullmatch(r"[a-z0-9_]{1,30}", group):
        raise HTTPException(400, "bad strategy or group")
    f = _P(__file__).resolve().parents[1] / "backtests" / "book" / "site_trades" / f"{sid}_{group}.csv.gz"  # latest 5,000 per cell
    if not f.exists():
        raise HTTPException(404, "no record trades for that strategy and group")
    import pandas as _pd
    t = _pd.read_csv(f)
    cols = [c for c in ("symbol", "side", "signal_time", "fill_time", "fill", "stop", "risk", "exit_time", "exit_reason", "net_r", "variant") if c in t]
    return Response(t[cols].to_csv(index=False), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{sid}_{group}_trades.csv"'})


@app.get("/api/factorlab")
def factor_lab():
    """The Phase 3 factor audit (backtests/edge/factor_audit.json, committed): python -m quantscreen.edge factors."""
    import json as _json
    from pathlib import Path as _P
    f = _P(__file__).resolve().parents[1] / "backtests" / "edge" / "factor_audit.json"
    if not f.exists():
        raise HTTPException(404, "No factor audit yet: run python -m quantscreen.edge factors on the Mac.")
    out = _json.loads(f.read_text())
    for key, extra in (("papers", f.parent / "papers.json"), ("pit", f.parents[1] / "universe" / "pit_daily_pullback.json"),
                       ("playbook", f.parent / "playbook.json")):
        out[key] = _json.loads(extra.read_text()) if extra.exists() else None  # Phase 4: paper setups, point-in-time universe
    return out


@app.get("/api/edge")
def edge_report():
    """The latest engine backtest (backtests/edge/latest.json, committed) and the live scorecard when the journal has one."""
    import json as _json
    from pathlib import Path as _P
    f = _P(__file__).resolve().parents[1] / "backtests" / "edge" / "latest.json"
    out = {"backtest": _json.loads(f.read_text()) if f.exists() else None}
    fx = f.parent / "exits.json"  # Phase 2 exit study (python -m quantscreen.edge exits)
    out["exits"] = _json.loads(fx.read_text()) if fx.exists() else None
    fv = f.parent / "validation_v2.json"  # Phase 6 final validation (python -m quantscreen.edge validate)
    out["validation"] = _json.loads(fv.read_text()) if fv.exists() else None
    fr = f.parents[1] / "research" / "leaderboard.json"  # edge-brief research harness (python -m research.run_all / research.report)
    out["research"] = _json.loads(fr.read_text()) if fr.exists() else None
    try:
        from quantscreen.edge.tracker import scorecard
        out["scorecard"] = scorecard()
    except Exception as e:
        out["scorecard"] = {"setups": [], "note": f"Live scorecard unavailable ({type(e).__name__})."}
    return jsonable(out)


@app.post("/api/explain")
async def explain(request: Request, x_anthropic_key: Optional[str] = Header(None)):
    """Phase 8: Claude explains the current Decision Card as structured JSON (never changes it). Body: {symbol, mode}."""
    from .ai import ai_available, explain_card
    b = await request.json()
    key = (x_anthropic_key or "").strip() or None
    if key and (not key.startswith("sk-ant-") or len(key) > 300):
        raise HTTPException(400, "That doesn't look like an Anthropic API key (it should start with sk-ant-).")
    if not key and not ai_available():
        raise HTTPException(400, "Add your Claude key in AI settings to get an explanation.")
    sym, mode = str(b.get("symbol", "")), ("invest" if b.get("mode") == "invest" else "trade")
    try:
        if mode == "trade":
            pack = build_trade(sym)
            from .pack import trade_ai_view
            card, ctx = pack.get("decision") or {}, trade_ai_view(pack)
        else:
            pack = build_pack(clean_ticker(sym))
            from .pack import ai_view
            card, ctx = pack.get("decision") or {}, ai_view(pack)
        return jsonable(explain_card(card, ctx, key))
    except anthropic.AuthenticationError:
        raise HTTPException(401, "Your Anthropic API key was rejected. Check it in AI settings.")
    except anthropic.APIError as e:
        raise HTTPException(502, f"Claude couldn't explain it right now ({type(e).__name__}).")
    except ValueError as e:
        raise HTTPException(422, str(e))


@app.get("/api/markets")
def markets():
    return {"quick": QUICK_MARKETS}


@app.post("/api/session")
def session(mode: str = "invest"):
    return {"session_id": new_session(mode=mode)}


@app.get("/api/desk/memory")
def desk_memory(request: Request, market: Optional[str] = None):
    """The research desk's own past views and how each went 5 sessions later (owner only: the alert code, X-Push-Secret)."""
    _push_auth(request)
    from quantscreen.deskmemory import memory
    return jsonable(memory(market))


class DeskQuestion(BaseModel):
    question: str
    session: Optional[str] = None
    market: Optional[str] = None


@app.post("/api/desk/free")
def desk_free_ask(q: DeskQuestion, request: Request):
    """The Desk's free option (app/deskfree.py): the question waits in the online journal until the user's Mac answers it. Owner only."""
    _push_auth(request)
    from . import deskfree
    try:
        return deskfree.ask(q.question, q.session, q.market)
    except deskfree.Refused as e:
        raise HTTPException(400, str(e))


@app.get("/api/desk/free/{job}")
def desk_free_view(job: str, request: Request):
    _push_auth(request)
    from . import deskfree
    d = deskfree.view(job)
    if d is None:
        raise HTTPException(404, "That question isn't here.")
    return d


@app.post("/api/desk/free/{job}/stop")
def desk_free_stop(job: str, request: Request):
    _push_auth(request)
    from . import deskfree
    d = deskfree.stop(job)
    if d is None:
        raise HTTPException(404, "That question isn't here.")
    return d


@app.post("/api/desk")
async def desk_ask(message: str = Form(...), session_id: Optional[str] = Form(None), x_anthropic_key: Optional[str] = Header(None),
                   x_push_secret: Optional[str] = Header(None)):
    """Research desk (app/desk.py, TradingAgents' design): a lead agent briefs specialist agents and answers with numbered sources.
    The visitor's own key pays for it; it is used only for this reply, never logged or stored."""
    from .desk import ask
    key = (x_anthropic_key or "").strip() or None
    if key and (not key.startswith("sk-ant-") or len(key) > 300):
        raise HTTPException(400, "That doesn't look like an Anthropic API key (it should start with sk-ant-).")
    if not message.strip() or len(message) > 4000:
        raise HTTPException(400, "Ask a question of up to 4000 characters.")
    sid = session_id if session_id and re.fullmatch(r"[0-9a-f]{32}", session_id) else None
    from quantscreen.notify.push import secret_ok
    # views are recorded only for the owner (the alert code their devices hold) or on the Mac; never an open site's visitors
    can_record = secret_ok(x_push_secret) or not os.environ.get("RENDER")

    def events():
        for ev in ask(sid, message, key, can_record):
            yield f"data: {json.dumps(ev, default=str)}\n\n"
        yield 'data: {"type": "done"}\n\n'

    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/api/chat")
async def chat(session_id: str = Form(...), message: str = Form(""), image: Optional[UploadFile] = File(None),
               x_anthropic_key: Optional[str] = Header(None)):
    # A visitor's own key arrives per request and is used only to call Claude for this reply: never logged or stored.
    key = (x_anthropic_key or "").strip() or None
    if key and (not key.startswith("sk-ant-") or len(key) > 300):
        raise HTTPException(400, "That doesn't look like an Anthropic API key (it should start with sk-ant-).")
    if len(message) > 8000:
        raise HTTPException(400, "Message is too long.")
    img = None
    if image is not None and image.filename:
        if image.content_type not in IMAGE_TYPES:
            raise HTTPException(400, "Upload a PNG, JPEG, WebP or GIF image")
        data = await image.read()
        if len(data) > 5 * 1024 * 1024:
            raise HTTPException(400, "Image is over 5 MB")
        img = (image.content_type, base64.standard_b64encode(data).decode())

    def events():
        for ev in chat_stream(session_id, message, img, key):
            yield f"data: {json.dumps(ev)}\n\n"
        yield 'data: {"type": "done"}\n\n'

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
