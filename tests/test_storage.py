from quantscreen.journal import storage as S


def test_line_and_warning(monkeypatch):
    s = {"bytes": 900 * 1048576, "mb": 900.0, "limit_mb": 1024, "pct": 87.9,
         "biggest": [{"table": "screenshots", "mb": 600.0}, {"table": "live_scan", "mb": 200.0}]}
    assert S.line(s).startswith("Journal storage: 900.0 MB of 1024 MB (87.9%)")
    sent = []
    monkeypatch.setattr(S, "size", lambda journal=None: s)
    import quantscreen.notify.push as P
    monkeypatch.setattr(P, "send_push", lambda *a, **k: sent.append(a))
    S.check(log=lambda *_: None)
    assert sent and "88% full" in sent[0][0] and sent[0][3].startswith("dbsize:")
    sent.clear()
    monkeypatch.setattr(S, "size", lambda journal=None: {**s, "pct": 40.0})
    S.check(log=lambda *_: None)
    assert not sent
    assert S.line(None) == ""
