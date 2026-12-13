from quantscreen.notify import __main__ as M
from quantscreen.notify import etf_monthly as E


def test_send_report_once(tmp_path, monkeypatch):
    sent, keys = [], set()
    monkeypatch.setattr(E, "was_sent", lambda k: k in keys)
    monkeypatch.setattr(E, "mark", lambda k: keys.add(k))
    monkeypatch.setattr(M.emails, "send", lambda mail: sent.append(mail["subject"]))
    f = tmp_path / "r.txt"
    f.write_text("# Weekly\nnothing proven")
    args = ["send-report", str(f), "--subject", "Edge weekly review", "--once", "brief:weekly:2026-W50"]
    assert M.main(args) == 0
    assert M.main(args) == 0          # a late duplicate run
    assert sent == ["Edge weekly review"]
    M.main(["send-report", str(f), "--subject", "x"])   # no key: always sends
    assert len(sent) == 2
