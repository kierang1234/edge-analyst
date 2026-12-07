"""Web push: storage, fan-out to several devices, 404/410 clean-up, dedupe, lock-screen text, endpoints. No network."""
import base64
import json

import pytest

from quantscreen.notify import push


@pytest.fixture
def local(tmp_path, monkeypatch):
    monkeypatch.setattr(push, "STATE", tmp_path / "push_state.json")
    monkeypatch.setattr(push, "_db", lambda: None)
    pub, priv = push.new_keys()
    for k, v in {"VAPID_PUBLIC_KEY": pub, "VAPID_PRIVATE_KEY": priv, "VAPID_SUBJECT": "https://example.invalid", "PUSH_SECRET": "s3cret"}.items():
        monkeypatch.setenv(k, v)
    return pub


def _client_sub(n):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    k = ec.generate_private_key(ec.SECP256R1())
    raw = k.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    b = lambda x: base64.urlsafe_b64encode(x).rstrip(b"=").decode()  # noqa: E731
    return {"endpoint": f"https://push.example.invalid/{n}", "keys": {"p256dh": b(raw), "auth": b(b"0123456789abcdef")}}


def test_fan_out_and_gone_devices(local):
    push.add(_client_sub("iphone"), "iPhone")
    push.add(_client_sub("mac"), "Mac")
    push.add(_client_sub("old"), "Old")
    calls = []

    class R:
        def __init__(self, c):
            self.status_code = c

    def fake(subscription_info, data, **kw):
        calls.append((subscription_info["endpoint"], json.loads(data)))
        return R(410 if subscription_info["endpoint"].endswith("old") else 201)
    r = push.send_push("US500 LONG setup", "Entry 6,850 · SL 6,830", tag="t1", webpush=fake)
    assert r == {"sent": 2, "failed": 0, "removed": 1, "skipped": None}
    assert {c[1]["title"] for c in calls} == {"US500 LONG setup"} and calls[0][1]["tag"] == "t1"
    assert sorted(d["label"] for d in push.devices()) == ["Mac", "iPhone"]
    # the same tag again: not pushed twice (overlapping jobs)
    assert push.send_push("US500 LONG setup", "again", tag="t1", webpush=fake)["skipped"] == "already pushed"


def test_failure_never_raises(local):
    push.add(_client_sub("a"), "iPhone")

    def boom(**kw):
        raise RuntimeError("network down")
    r = push.send_push("x", "y", tag="t2", webpush=lambda **kw: boom(**kw))
    assert r["failed"] == 1 and r["sent"] == 0


def test_real_encryption_and_vapid(local, monkeypatch):
    """pywebpush really encrypts and signs with our key format; the HTTP call is captured."""
    import pywebpush
    push.add(_client_sub("real"), "Mac")
    seen = {}

    class R:
        status_code = 201
        text = ""

    def post(url, data=None, headers=None, timeout=None, **kw):
        seen.update(url=url, headers=headers, n=len(data))
        return R()
    monkeypatch.setattr(pywebpush.requests, "post", post)
    r = push.send_push("Edge Analyst test", "hello", tag="t3")
    assert r["sent"] == 1, r
    assert seen["url"].endswith("/real") and seen["headers"]["content-encoding"] == "aes128gcm"
    assert seen["headers"]["Authorization"].startswith("vapid t=") or seen["headers"]["Authorization"].startswith("WebPush")


def test_no_keys_or_devices(local, monkeypatch):
    assert push.send_push("a", "b")["skipped"] == "no devices"
    monkeypatch.setenv("VAPID_PRIVATE_KEY", "")
    monkeypatch.setattr(push, "_env", lambda: {"VAPID_PUBLIC_KEY": "", "VAPID_PRIVATE_KEY": "", "VAPID_SUBJECT": "", "PUSH_SECRET": ""})
    assert push.send_push("a", "b")["skipped"] == "push keys not set"


def test_setup_push_text():
    p = push.setup_push([{"market": "US500", "side": "LONG", "code": "US500-K7QM", "key": "k1", "r_t2": 2.04,
                          "plan": {"entry": 6850.25, "stop": 6830, "t1": 6870, "t2": 6890}}, {"key": "k2"}])
    assert p["title"] == "US500 LONG setup"
    assert p["body"] == "Entry 6,850 · SL 6,830 · TP 6,890 · +2.0R · untested · US500-K7QM (+1 more)"
    b = push.setup_push([{"market": "US500", "side": "LONG", "key": "k1", "r_t2": 2.04, "history": {"won_pct": 54.2, "trades": 320},
                          "plan": {"entry": 6850, "stop": 6830, "t2": 6890},
                          "brief": {"go": "PAPER TRADE", "direction": "BUY", "technical_summary": "3 of 4 technical readings agree with the BUY"}}])
    assert b["title"] == "US500 BUY · PAPER TRADE"  # the call, never "go ahead" (nothing is proven)
    assert "won 54% of 320 past" in b["body"] and "3 of 4 technicals agree" in b["body"]
    q = push.payload("x" * 100, "y" * 400, url="https://evil.example/")
    assert len(q["title"]) <= push.TITLE_MAX and len(q["body"]) <= push.BODY_MAX and q["url"] == "/?m=trade"


def test_endpoints_need_the_secret(local):
    from fastapi.testclient import TestClient
    from app.server import app
    c = TestClient(app)
    assert c.get("/api/push/key").json()["key"] == local
    assert c.post("/subscribe", json={"subscription": _client_sub("x"), "label": "iPhone"}).status_code == 403
    assert c.post("/subscribe", json={"subscription": _client_sub("x"), "label": "iPhone"}, headers={"X-Push-Secret": "nope"}).status_code == 403
    r = c.post("/subscribe", json={"subscription": _client_sub("x"), "label": "iPhone"}, headers={"X-Push-Secret": "s3cret"})
    assert r.status_code == 200
    assert [d["label"] for d in c.get("/api/push/devices", headers={"X-Push-Secret": "s3cret"}).json()["devices"]] == ["iPhone"]
    assert c.post("/subscribe", json={"subscription": {"endpoint": "http://x"}}, headers={"X-Push-Secret": "s3cret"}).status_code == 400
    assert c.post("/unsubscribe", json={"id": r.json()["id"]}, headers={"X-Push-Secret": "s3cret"}).json()["ok"]
    sw = c.get("/sw.js")
    assert sw.headers["content-type"].startswith("application/javascript") and sw.headers["service-worker-allowed"] == "/"
    m = c.get("/static/manifest.json").json()
    assert m["id"] == "/" and m["start_url"] == "/?m=trade" and any(i.get("purpose") == "maskable" for i in m["icons"])


def test_email_send_pushes_after_mail(monkeypatch):
    from quantscreen.notify import emails
    sent = []

    class S:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def login(self, *a): pass
        def send_message(self, m): sent.append("mail")
    monkeypatch.setattr(emails, "creds", lambda: ("a@x.invalid", "b@x.invalid", "pw"))
    monkeypatch.setattr(emails.smtplib, "SMTP_SSL", S)
    monkeypatch.setattr(push, "for_mail", lambda mail, log=print: sent.append(("push", mail["push"]["title"])))
    emails.send({"subject": "s", "html": "<p>x</p>", "images": [], "push": {"title": "US100 SHORT setup"}})
    assert sent == ["mail", ("push", "US100 SHORT setup")]
    monkeypatch.setattr(push, "for_mail", lambda mail, log=print: 1 / 0)
    emails.send({"subject": "s", "html": "<p>x</p>", "images": []})  # a push error never breaks the email
