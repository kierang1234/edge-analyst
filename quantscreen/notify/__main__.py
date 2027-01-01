"""python -m quantscreen.notify setup            ask for the Gmail details, save them, send a test, start the schedule
python -m quantscreen.notify setups [--scheduled|--preview FILE]
python -m quantscreen.notify movers [--scheduled|--preview FILE]
python -m quantscreen.notify stop             stop the schedule
Secrets are saved to the gitignored .env.local and are never printed."""
from __future__ import annotations

import argparse
import base64
import getpass
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from . import emails, track

ROOT = Path(__file__).resolve().parents[2]
ENV = ROOT / ".env.local"
LABEL = "com.edgeanalyst.emails"
PLIST = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"


def save_env(values: dict) -> None:
    """Replace only these keys in .env.local; every other line stays as it is. Nothing is echoed."""
    keep = [l for l in (ENV.read_text().splitlines() if ENV.exists() else []) if l.split("=", 1)[0].strip() not in values]
    ENV.write_text("\n".join(keep + [f"{k}={v}" for k, v in values.items()]) + "\n")
    ENV.chmod(0o600)


def looks_like_app_password(pw: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-z]{16}", pw.replace(" ", "")))


def plist_xml() -> str:
    slots = "".join(f"<dict><key>Hour</key><integer>{h}</integer><key>Minute</key><integer>{m}</integer></dict>" for h, m in emails.SETUP_TIMES + [emails.MOVER_TIME])
    py = ROOT / ".venv" / "bin" / "python"
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>{LABEL}</string>
<key>ProgramArguments</key><array><string>/usr/bin/caffeinate</string><string>-i</string><string>{py}</string><string>-W</string><string>ignore</string><string>-m</string><string>quantscreen.notify</string><string>due</string></array>
<key>WorkingDirectory</key><string>{ROOT}</string>
<key>ProcessType</key><string>Interactive</string>
<key>StartCalendarInterval</key><array>{slots}</array>
<key>StandardOutPath</key><string>{ROOT}/data/email.log</string>
<key>StandardErrorPath</key><string>{ROOT}/data/email.log</string>
</dict></plist>
"""


def install() -> None:
    PLIST.parent.mkdir(parents=True, exist_ok=True)
    PLIST.write_text(plist_xml())
    dom = f"gui/{os.getuid()}"
    subprocess.run(["launchctl", "bootout", f"{dom}/{LABEL}"], capture_output=True)
    subprocess.run(["launchctl", "bootstrap", dom, str(PLIST)], check=True)


def setup() -> int:
    print("Email setup. Your details are saved on this Mac only and aren't shown as you paste the password.\n")
    sender = input("Gmail address that sends the emails: ").strip()
    to = input(f"Address to receive them (Enter for {sender}): ").strip() or sender
    pw = getpass.getpass("Gmail app password (paste it, nothing appears, then press Enter): ").replace(" ", "").strip()
    if not (sender and pw):
        print("Nothing saved: both the Gmail address and the app password are needed.")
        return 1
    if not looks_like_app_password(pw):
        print("Nothing saved: that isn't a Gmail app password. It should be 16 letters, created at myaccount.google.com/apppasswords. "
              "Don't use your normal Gmail password.")
        return 1
    values = {"QS_EMAIL_FROM": sender, "QS_EMAIL_TO": to, "QS_EMAIL_APP_PASSWORD": pw}
    contact = input("Optional, keeps insider data current: contact email to give the SEC and BLS (Enter to skip): ").strip()
    if contact:
        values["QS_CONTACT_EMAIL"] = contact
    save_env(values)
    os.environ.update(values)
    print("\nSaved. Sending a test email...")
    try:
        emails.send({"subject": "Edge Analyst: email is working", "html": "<p>Your Edge Analyst emails are set up.</p>", "images": []})
    except Exception as e:
        print(f"The test email failed ({type(e).__name__}). Check the address and that it's a Gmail app password, then run setup again.")
        return 1
    install()
    print("Test email sent and the schedule is on.")
    print("Setups: every hour at 5 past while the London or New York session is open. Big-mover watch: weekdays 15:15.")
    return 0


MAX_BUILD_S = 15 * 60  # a normal build takes about a minute


def deliver(build, preview: str | None) -> int:
    t0 = time.time()
    mail = build()
    took = time.time() - t0
    print(f"{datetime.now():%Y-%m-%d %H:%M} built in {took:.0f}s")
    if not preview and took > MAX_BUILD_S:
        # 16 Nov 2026: with the Mac asleep, builds ran in seconds-long Power Nap wakes over 30-65 minutes; the bars and live
        # prices inside were that old by sending time
        print(f"{datetime.now():%Y-%m-%d %H:%M} not sent: the build took {took / 60:.0f} minutes (Mac asleep or offline), so its prices are out of date")
        return 0
    if preview:
        h = mail["html"]
        for cid, png in mail["images"]:
            h = h.replace(f"cid:{cid}", "data:image/png;base64," + base64.b64encode(png).decode())
        Path(preview).write_text(h)
        print(f"{mail['subject']} | {len(mail['images'])} charts | wrote {preview}")
        return 0
    if not mail.get("has_trade", True):  # user's call, 1 Dec 2026: no e-mail for watch-only / no-trade results (the site still shows them)
        print(f"{datetime.now():%Y-%m-%d %H:%M} nothing worth sending (no trade): {mail['subject']}")
        try:
            track.settle()
        except Exception:
            pass
        return 0
    emails.send(mail)
    print(f"{datetime.now():%Y-%m-%d %H:%M} sent: {mail['subject']}")
    try:
        if mail.get("sent"):
            track.record(mail["sent"])
        track.settle()
    except Exception as e:  # settling is bookkeeping: never stop an email over it
        print(f"tracking failed: {type(e).__name__}")
    return 0


STATE = ROOT / "data" / "email_state.json"


def already_sent(slot: datetime, path: Path = STATE) -> bool:
    """One setup email per scheduled slot, however many times the schedule wakes in its window."""
    try:
        return json.loads(path.read_text()).get("last_setup_slot") == slot.isoformat()
    except (OSError, ValueError):
        return False


def mark_sent(slot: datetime, path: Path = STATE) -> None:
    path.write_text(json.dumps({"last_setup_slot": slot.isoformat()}))


def engine_alert(cards: list) -> dict:
    """The alert email for proven Decision Cards: entry zone, stop, targets, expiry, measured edge and conviction (no letter grade)."""
    import html as _h

    from ..engine.decision import edge_text
    from .layout import page, section
    secs = []
    for c in cards:
        t = c.get("targets") or [{}, {}]
        e = c.get("edge") or {}
        cs = c.get("conviction_score")
        secs.append(section(f"{c['action']} {c['ticker']} · {c.get('setup') or ''}", [
            f"<b>Entry</b>: {_h.escape(str(c['entry']['type']))} order, {c['entry']['zone'][0]}–{c['entry']['zone'][1]}, valid until "
            f"{_h.escape(c['entry']['valid_until'])}",
            f"<b>Stop</b>: {c['stop']['price']} ({_h.escape(c['stop']['reason'])}): if hit, you lose 1R",
            f"<b>Target 1</b>: {t[0].get('price')} ({t[0].get('R')}R after costs): take half, move the stop to entry",
            f"<b>Target 2</b>: {t[1].get('price')}",
            f"<b>Measured edge</b>: {_h.escape(c.get('edge_text') or edge_text(e))}",
            f"<b>Conviction</b>: {cs}/100 (from measured, proven edge only)" if cs is not None else "",
            f"<b>Time stop</b>: {_h.escape(c.get('time_stop') or '')}" if c.get("time_stop") else "",
            f"<b>In plain words</b>: {_h.escape(c.get('plain_english') or '')}"]))
    return {"subject": f"Edge alert: {', '.join(c['action'] + ' ' + c['ticker'] for c in cards)}",
            "html": page("Decision engine: proven setups", [f"{len(cards)} setup{'s' if len(cards) != 1 else ''} with a proven out-of-sample edge.",
                                                            "CFDs are leveraged and most retail CFD accounts lose money."], secs,
                         ["R", "after_costs", "order_types", "targets", "proven", "avg_r", "interval"]),
            "images": []}


def due(only: str | None = None) -> int:
    """Called by the schedule: send whichever email is due; a Mac that woke too late, or a closed market, sends nothing.
    only='setups' or 'movers' (GitHub Actions, where no state survives a run, so each schedule does one kind)."""
    now, utc = datetime.now(), datetime.now(timezone.utc)
    if only != "movers":
        try:  # Phase 4: log the engine's cards for the core markets and settle finished ones, every scheduled run
            from ..edge.tracker import tick
            r = tick("core", log=print, budget_s=420)
            print(f"{now:%Y-%m-%d %H:%M} tracker: {r['logged']} cards logged, {r['settled']} settled, {r['seconds']}s")
            from ..engine.scanner import alerts
            hot = alerts(r["cards"])
            if hot:  # Phase 6: A / A+ calls only, every rule passed with a proven edge
                emails.send(engine_alert(hot))
                print(f"{now:%Y-%m-%d %H:%M} alert sent: {', '.join(c['ticker'] for c in hot)}")
        except Exception as e:
            print(f"tracker failed: {type(e).__name__}")
        # live setups and their virtual trades moved to the 15-minute job (.github/workflows/scan.yml, 28 Nov 2026):
        # `python -m quantscreen.book live`; running them here too could log a setup twice
        try:  # ...and every book strategy's closed forward trades from the nightly file (user's request, 25 Nov 2026)
            from ..book.live_scan import import_forward, import_research
            import_forward()
            import_research()  # the research forward test (research/forward.py), same journal path
        except Exception as e:
            print(f"forward virtual trades failed: {type(e).__name__}")
        try:  # turn-of-month and index-trend callouts (29 Nov 2026): once each, when due
            from .research_mail import due as research_due
            research_due()
        except Exception as e:
            print(f"research callouts failed: {type(e).__name__}")
        try:  # the monthly shortlist (1 Jan 2027): full paper plans from the rules that held up, once per month-end
            from .shortlist import maybe_send as shortlist_send
            shortlist_send()
        except Exception as e:
            print(f"shortlist email failed: {type(e).__name__}")
        try:  # the monthly ETF trend email (Invest, TRIAL): once per new month-end, whatever the market hours
            from .etf_monthly import maybe_send
            maybe_send()
        except Exception as e:
            print(f"etf trend email failed: {type(e).__name__}")
    if not emails.markets_open(utc):
        print(f"{now:%Y-%m-%d %H:%M} markets closed: nothing sent")
        return 0
    if only != "setups" and emails.in_window(now, [emails.MOVER_TIME]) and now.weekday() < 5:
        deliver(emails.run_movers, None)
    if only == "movers":
        return 0
    slot = emails.due_slot(now, emails.SETUP_TIMES)
    if slot and not emails.sessions_open(utc):
        print(f"{now:%Y-%m-%d %H:%M} outside the London and New York sessions: nothing sent")
        return 0
    if slot and not already_sent(slot):
        deliver(emails.run_setups, None)
        mark_sent(slot)
        return 0
    print(f"{now:%Y-%m-%d %H:%M} nothing due")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="quantscreen.notify")
    ap.add_argument("cmd", choices=["setup", "setups", "movers", "due", "stop", "settle", "results", "send-report", "etf-trend", "research-weekly", "turn-of-month", "index-trend", "shortlist"])
    ap.add_argument("file", nargs="?", help="send-report: the report file to email")
    ap.add_argument("--subject", default="Edge Analyst report")
    ap.add_argument("--preview", help="write the email to this HTML file instead of sending it")
    ap.add_argument("--only", choices=["setups", "movers"], help="due: handle only this kind of email")
    ap.add_argument("--force", action="store_true", help="etf-trend: send now even if already sent this month")
    ap.add_argument("--once", help="send-report: send only if nothing was sent under this key (GitHub runs late slots again)")
    a = ap.parse_args(argv)
    if a.cmd == "setup":
        return setup()
    if a.cmd == "due":
        return due(a.only)
    if a.cmd in ("research-weekly", "turn-of-month", "index-trend"):  # --preview FILE to look, --force to send again
        from . import research_mail as RM
        fn = {"research-weekly": RM.weekly, "turn-of-month": RM.turn_of_month, "index-trend": RM.trend}[a.cmd]
        fn(force=a.force, preview=a.preview)
        return
    if a.cmd == "shortlist":
        from .shortlist import maybe_send
        maybe_send(force=a.force, preview=a.preview)
        return 0
    if a.cmd == "etf-trend":  # the monthly ETF trend email: --preview FILE to look, --force to send again
        from .etf_monthly import maybe_send
        maybe_send(force=a.force, preview=a.preview)
        return 0
    if a.cmd == "send-report":  # the scheduled briefs in GitHub Actions email their report (code-computed numbers only)
        import html as _h
        text = Path(a.file).read_text()
        from .layout import md_html, page
        html_ = page(a.subject, ["Numbers computed by code from the journal, the forward tests and the backtests.",
                                 "Paper trading only; nothing here is approved unless it says so."], [md_html(text)],
                     ["R", "after_costs", "win_rate", "avg_r", "virtual", "closed", "too_few", "testing", "events"])
        if a.preview:
            Path(a.preview).write_text("<!doctype html><meta charset=\"utf-8\">" + html_)
            print(f"preview written to {a.preview}")
            return 0
        if a.once:
            from .etf_monthly import was_sent, mark
            if was_sent(a.once):
                print(f"already sent ({a.once}): skipped")
                return 0
        emails.send({"subject": a.subject, "images": [], "html": html_})
        if a.once:
            mark(a.once)
        print(f"sent: {a.subject}")
        return 0
    if a.cmd in ("settle", "results"):
        print(f"settled {track.settle()} card(s)")
        print(track.report())
        return 0
    if a.cmd == "stop":
        subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}/{LABEL}"], capture_output=True)
        print("Emails stopped.")
        return 0
    return deliver(emails.run_setups if a.cmd == "setups" else emails.run_movers, a.preview)


if __name__ == "__main__":
    sys.exit(main())
