"""Take / Skip for a live-scanner alert (quantscreen/scanner/choices.py). Opening the link shows the alert; only pressing a button records a choice. No orders."""
from __future__ import annotations

from html import escape

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse

router = APIRouter()
CSS = """body{margin:0;background:#0b0f14;color:#d1d4dc;font:16px/1.5 ui-monospace,Menlo,Consolas,monospace}main{max-width:560px;margin:0 auto;padding:20px 16px 40px}
h1{font-size:20px;margin:14px 0 4px}.warn{background:#fbbf24;color:#131722;padding:8px 12px;font-weight:700}table{border-collapse:collapse;width:100%;margin:12px 0}
td{padding:7px 4px;border-bottom:1px solid #2a2e39}td:last-child{text-align:right}label{display:block;margin:16px 0 6px}textarea{box-sizing:border-box;width:100%;min-height:76px;
background:#131722;color:inherit;border:1px solid #3a4150;padding:10px;font:16px/1.4 inherit}.b{display:flex;gap:12px;margin-top:14px}button{flex:1;min-height:52px;font:700 17px ui-monospace,Menlo,monospace;
background:#131722;color:#d1d4dc;border:1px solid #d1d4dc;cursor:pointer}button.on{background:#d1d4dc;color:#0b0f14}button:focus-visible,textarea:focus-visible{outline:3px solid #4aa3ff;outline-offset:2px}
.ok{border-left:4px solid #22c55e;padding:6px 12px;margin:14px 0}.no{border-left:4px solid #fbbf24;padding:6px 12px;margin:14px 0}small,.m{color:#9aa0ab}a{color:#8cc4ff}"""


def page(body: str, status: int = 200) -> HTMLResponse:
    return HTMLResponse(f"<!doctype html><html lang=en><head><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'><meta name=robots content=noindex>"
                        f"<title>Scanner alert: Take or Skip</title><style>{CSS}</style></head><body><main>{body}</main></body></html>", status,
                        headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})


def view(a, ch, picked: str = "", note: str = "", bad: bool = False) -> str:
    from quantscreen.scanner.names import NAMES, dub
    h = ["<div class=warn>PAPER TEST. These alert rules lost money in testing. Not a trade call.</div>"]
    if note:
        h.append(f"<p class='{'no' if bad else 'ok'}' role=status>{escape(note)}</p>")
    if a:
        p, name = a["payload"], NAMES.get(a["market"], (a["market"], "fund"))
        h.append(f"<h1>{escape(name[0])}, {'BUY' if a['side'] > 0 else 'SELL'} idea</h1><div class=m>{a['tf']} candles, found {dub(a['known_utc'], '%d %b %H:%M')} Dublin time</div><table>")
        h += [f"<tr><td>{k}</td><td>{escape(v)}</td></tr>" for k, v in (("Status", a["state"]), ("Entry", f"{p['entry']:,.2f}"), ("Stop", f"{p['stop']:,.2f}"),
              ("Target", f"{p['target']:,.2f}"), ("Prices from", name[1]))]
        h.append("</table>")
        if a["outcome"]:
            r = f", {a['r']:+.2f}R after costs" if a["r"] is not None else ""
            h.append(f"<p class=no><b>Finished: {escape(a['outcome'])}{r}</b> ({escape((a['result'] or {}).get('why', ''))})</p>")
    else:
        h.append("<h1>Scanner alert</h1><p class=m>Its details haven't reached the website yet. You can still answer now.</p>")
    if ch:
        h.append(f"<p>Your choice: <b>{escape(ch['choice'].upper())}</b>{' - ' + escape(ch['reason']) if ch['reason'] else ''}</p>")
    if not (a and a["outcome"]):
        on = picked or (ch or {}).get("choice", "")
        h.append(f"<form method=post><label for=r>Reason (optional)</label><textarea id=r name=reason maxlength=300>{escape((ch or {}).get('reason') or '')}</textarea><div class=b>"
                 + "".join(f"<button name=choice value={c}{' class=on' if on == c else ''}>{c.capitalize()}</button>" for c in ("take", "skip"))
                 + "</div></form><p><small>This only records your choice, so your Takes can be compared with your Skips. It never places, changes or closes a trade. "
                   "You can change it until the result is known.</small></p>")
    return "".join(h)


def _show(code, sig, picked="", note="", bad=False):
    from quantscreen.scanner import choices
    if not choices.valid(code, sig):
        return page("<h1>This link isn't valid</h1><p>Open it again from the alert e-mail.</p>", 403)
    try:
        a, ch = choices.get(code)
    except Exception:  # noqa: BLE001
        return page("<h1>The journal can't be reached</h1><p>Your choice was not saved. Try again in a minute.</p>", 503)
    return page(view(a, ch, picked, note, bad))


@router.get("/scanner/{code}/{sig}")
def alert_page(code: str, sig: str, c: str = ""):
    return _show(code, sig, c if c in ("take", "skip") else "")


def _record(code, sig, choice, reason):
    from quantscreen.scanner import choices
    if not choices.valid(code, sig):
        return _show(code, sig)
    try:
        r = choices.record(code, choice, reason)
    except Exception:  # noqa: BLE001
        return page("<h1>The journal can't be reached</h1><p>Your choice was not saved. Try again in a minute.</p>", 503)
    return _show(code, sig, note=f"Saved: {choice.upper()}. No order was placed." if r == "saved" else r, bad=r != "saved")


@router.post("/scanner/{code}/{sig}")
async def alert_choice(code: str, sig: str, request: Request):
    f = await request.form()
    return await run_in_threadpool(_record, code, sig, str(f.get("choice") or ""), str(f.get("reason") or ""))
