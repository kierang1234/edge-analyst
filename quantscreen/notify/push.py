"""Web push to the user's installed app (iPhone + Mac), alongside every alert email (user's request, 4 Dec 2026).

Standard Web Push (VAPID, RFC 8292) through each browser's own push service (Apple's web.push.apple.com for Safari): free, no Apple
Developer account. Keys come from the environment only (VAPID_PUBLIC_KEY, VAPID_PRIVATE_KEY, VAPID_SUBJECT; .env / .env.local on the
Mac, Render env vars, GitHub Actions secrets): never commit or print them. Subscriptions live in the online journal (Neon Postgres,
table push_subs) so Render redeploys and the GitHub Actions alert jobs share them; without DATABASE_URL a local file
(data/push_state.json, gitignored) is used. A failed push never raises: email alerts carry on exactly as before.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STATE = ROOT / "data" / "push_state.json"
DEDUPE_S = 6 * 3600  # the same tag is pushed once per 6 hours (emails have their own once-only records)
TITLE_MAX, BODY_MAX = 60, 180


def _env():
    from ..data.alpaca import load_dotenv
    load_dotenv()
    return {k: os.environ.get(k, "").strip() for k in ("VAPID_PUBLIC_KEY", "VAPID_PRIVATE_KEY", "VAPID_SUBJECT", "PUSH_SECRET")}


def public_key() -> str:
    return _env()["VAPID_PUBLIC_KEY"]


def configured() -> bool:
    e = _env()
    return bool(e["VAPID_PUBLIC_KEY"] and e["VAPID_PRIVATE_KEY"])


def secret_ok(given: str | None) -> bool:
    import hmac
    s = _env()["PUSH_SECRET"]
    return bool(s) and bool(given) and hmac.compare_digest(s, given)


# ---------------------------------------------------------------- storage (Neon when DATABASE_URL is set, else a local file)
def _db():
    try:
        from ..journal.db import _PgConn, database_url
        url = database_url()
    except Exception:
        return None
    if not url:
        return None
    c = _PgConn(url)
    c.execute("CREATE TABLE IF NOT EXISTS push_subs (id TEXT PRIMARY KEY, endpoint TEXT NOT NULL, p256dh TEXT NOT NULL, auth TEXT NOT NULL, "
              "label TEXT, created_utc BIGINT, last_ok_utc BIGINT, last_error TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS push_sent (tag TEXT PRIMARY KEY, sent_utc BIGINT)")
    return c


def _load() -> dict:
    try:
        return json.loads(STATE.read_text())
    except (OSError, ValueError):
        return {"subs": {}, "sent": {}}


def _save(d: dict) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(d))


def sub_id(endpoint: str) -> str:
    return hashlib.sha256(endpoint.encode()).hexdigest()[:16]


def add(sub: dict, label: str) -> str:
    ep, keys = sub.get("endpoint", ""), sub.get("keys") or {}
    if not (ep.startswith("https://") and keys.get("p256dh") and keys.get("auth")):
        raise ValueError("not a push subscription")
    i, label = sub_id(ep), (label or "Device")[:40]
    c = _db()
    if c is not None:
        with c:
            c.execute("INSERT INTO push_subs (id, endpoint, p256dh, auth, label, created_utc) VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT (id) DO UPDATE "
                      "SET p256dh = EXCLUDED.p256dh, auth = EXCLUDED.auth, label = EXCLUDED.label",
                      (i, ep, keys["p256dh"], keys["auth"], label, int(time.time())))
        return i
    d = _load()
    d["subs"][i] = {"id": i, "endpoint": ep, "p256dh": keys["p256dh"], "auth": keys["auth"], "label": label, "created_utc": int(time.time())}
    _save(d)
    return i


def remove(i: str) -> bool:
    c = _db()
    if c is not None:
        with c:
            return c.execute("DELETE FROM push_subs WHERE id = ?", (i,)).rowcount > 0
    d = _load()
    hit = d["subs"].pop(i, None) is not None
    _save(d)
    return hit


def subs() -> list:
    c = _db()
    if c is not None:
        with c:
            return [dict(r) for r in c.execute("SELECT * FROM push_subs ORDER BY created_utc").fetchall()]
    return list(_load()["subs"].values())


def devices() -> list:
    """What the Settings list shows (no endpoints or keys)."""
    return [{"id": s["id"], "label": s.get("label"), "created_utc": s.get("created_utc"), "last_ok_utc": s.get("last_ok_utc"),
             "last_error": s.get("last_error")} for s in subs()]


def _note(i: str, ok: bool, err: str | None = None) -> None:
    try:
        c = _db()
        if c is not None:
            with c:
                if ok:
                    c.execute("UPDATE push_subs SET last_ok_utc = ?, last_error = NULL WHERE id = ?", (int(time.time()), i))
                else:
                    c.execute("UPDATE push_subs SET last_error = ? WHERE id = ?", ((err or "")[:120], i))
            return
        d = _load()
        if i in d["subs"]:
            d["subs"][i].update({"last_ok_utc": int(time.time()), "last_error": None} if ok else {"last_error": (err or "")[:120]})
            _save(d)
    except Exception:
        pass


def claim(tag: str, now: int | None = None) -> bool:
    """True the first time a tag is pushed within DEDUPE_S (atomic in Postgres, so two overlapping jobs can't both send)."""
    now = now or int(time.time())
    c = _db()
    if c is not None:
        with c:
            cur = c.execute("INSERT INTO push_sent (tag, sent_utc) VALUES (?, ?) ON CONFLICT (tag) DO UPDATE SET sent_utc = EXCLUDED.sent_utc "
                            "WHERE push_sent.sent_utc < ?", (tag, now, now - DEDUPE_S))
            return cur.rowcount > 0
    d = _load()
    if now - d["sent"].get(tag, 0) < DEDUPE_S:
        return False
    d["sent"][tag] = now
    d["sent"] = {k: v for k, v in d["sent"].items() if now - v < 7 * 86400}
    _save(d)
    return True


# ---------------------------------------------------------------- sending
def _short(s: str, n: int) -> str:
    s = " ".join(str(s or "").split())
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def payload(title: str, body: str, url: str = "/?m=trade", tag: str | None = None) -> dict:
    return {"title": _short(title, TITLE_MAX), "body": _short(body, BODY_MAX), "url": url if str(url).startswith("/") else "/?m=trade",
            "tag": (tag or _short(title, 60))[:64], "icon": "/static/icon-192.png", "badge": "/static/icon-192.png"}


def _post(sub: dict, data: str, env: dict, webpush=None) -> int | None:
    """Returns the push service's HTTP status (201 ok; 404/410 = subscription gone)."""
    if webpush is None:
        from pywebpush import WebPushException, webpush as wp
    else:
        wp, WebPushException = webpush, Exception
    try:
        r = wp(subscription_info={"endpoint": sub["endpoint"], "keys": {"p256dh": sub["p256dh"], "auth": sub["auth"]}}, data=data,
               vapid_private_key=env["VAPID_PRIVATE_KEY"], vapid_claims={"sub": env["VAPID_SUBJECT"] or "mailto:alerts@example.invalid"},
               ttl=4 * 3600, headers={"Urgency": "high"}, timeout=10)
        return getattr(r, "status_code", 201)
    except WebPushException as e:  # noqa: B014
        resp = getattr(e, "response", None)
        return getattr(resp, "status_code", None) or -1


def send_push(title: str, body: str, url: str = "/?m=trade", tag: str | None = None, dedupe: bool = True, log=print, webpush=None) -> dict:
    """Push to every subscribed device. Never raises. Returns counts."""
    out = {"sent": 0, "failed": 0, "removed": 0, "skipped": None}
    try:
        env = _env()
        if not (env["VAPID_PUBLIC_KEY"] and env["VAPID_PRIVATE_KEY"]):
            out["skipped"] = "push keys not set"
            return out
        p = payload(title, body, url, tag)
        targets = subs()
        if not targets:
            out["skipped"] = "no devices"
            return out
        if dedupe and not claim(p["tag"]):
            out["skipped"] = "already pushed"
            return out
        data = json.dumps(p)
        for s in targets:
            st = _post(s, data, env, webpush)
            if st is not None and 200 <= st < 300:
                out["sent"] += 1
                _note(s["id"], True)
            elif st in (404, 410):
                remove(s["id"])
                out["removed"] += 1
            else:
                out["failed"] += 1
                _note(s["id"], False, f"HTTP {st}")
                log(f"push to {s.get('label')} failed: HTTP {st}")
    except Exception as e:  # never break the alert flow
        out["failed"] += 1
        log(f"push failed: {type(e).__name__}")
    return out


def for_mail(mail: dict, log=print) -> dict:
    """Called by emails.send after each alert email: the mail's own 'push' dict if it has one, else its subject."""
    p = mail.get("push")
    if p is False:
        return {"skipped": "not pushed"}
    p = p or {}
    title = p.get("title") or mail.get("subject") or "Edge Analyst"
    return send_push(title, p.get("body") or "Open Edge Analyst for the details (also in your email).", p.get("url") or "/?m=trade",
                     p.get("tag") or ("mail:" + hashlib.sha1(str(mail.get("subject")).encode()).hexdigest()[:12]), log=log)


def new_keys() -> tuple:
    """(public, private) VAPID keys as base64url strings, for one-time setup."""
    import base64
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    k = ec.generate_private_key(ec.SECP256R1())
    priv = k.private_numbers().private_value.to_bytes(32, "big")
    pub = k.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    b = lambda x: base64.urlsafe_b64encode(x).rstrip(b"=").decode()  # noqa: E731
    return b(pub), b(priv)


def _n(x) -> str:
    try:
        x = float(x)
    except (TypeError, ValueError):
        return "?"
    return f"{x:,.0f}" if abs(x) >= 1000 else f"{x:,.2f}" if abs(x) >= 1 else f"{x:.5f}"


def setup_push(setups: list, lead: str = "setup", url: str = "/?m=trade") -> dict:
    """Lock-screen text for setup cards: title 'US500 LONG setup', body 'Entry 6,850 · SL 6,830 · TP 6,890 · 2.0R · US500-K7QM'."""
    s = setups[0]
    pl = s.get("plan") or {}
    e, st = pl.get("entry", s.get("entry")), pl.get("stop", s.get("stop"))
    tp = pl.get("t2", s.get("t2")) if pl.get("t2", s.get("t2")) is not None else pl.get("t1", s.get("t1"))
    r = s.get("r_t2") if s.get("r_t2") is not None else s.get("r_t1")
    b = s.get("brief") or {}
    h = s.get("history") or {}
    odds = (f"won {h['won_pct']:.0f}% of {h['trades']:,} past" if h.get("won_pct") is not None and h.get("trades") else "untested")
    tech = b.get("technical_summary", "")
    tech = tech.split(" technical")[0] + " technicals agree" if " of " in tech else ""
    body = " · ".join(x for x in [f"Entry {_n(e)}" if e is not None else "", f"SL {_n(st)}" if st is not None else "",
                                  f"TP {_n(tp)}" if tp is not None else "", f"+{float(r):.1f}R" if r is not None else "", odds, tech,
                                  {"suits today": "suits today's market", "loses here": "loses in this market"}.get(
                                      (s.get("fit") or {}).get("label"), ""),
                                  s.get("code") or ""] if x)
    if len(setups) > 1:
        body += f" (+{len(setups) - 1} more)"
        try:
            from ..setuplist import same_bets
            sb = same_bets(setups)
            if sb:
                body += " · SAME BET: " + "; ".join(f"{side} {'/'.join(m)}" for _, side, m in sb) + ": take one"
        except Exception:
            pass
    call = f"{b.get('direction') or s.get('side')} · {b['go']}" if b.get("go") else f"{s.get('side')} {lead}"
    return {"title": f"{s.get('market')} {call}", "body": body or (s.get("name") or ""), "url": url,
            "tag": f"{lead}:" + ",".join(sorted(str(x.get('key') or x.get('code')) for x in setups))[:56]}
