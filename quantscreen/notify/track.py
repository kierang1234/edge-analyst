"""Every trade card an email sends, recorded and settled from later prices, so the emails can say how their own cards did.

data/sent_cards.jsonl (gitignored), one card per line, written right after an email is sent. Settlement (python -m quantscreen.notify
settle, also run after each email) uses Yahoo 15m bars from the same feed and price offset as the card, starting with the first bar that
opens after the email went out: limit entries must fill within 4 hours, stop first on a bar touching both, gaps fill at the open, half
off at Target 1 and half at Target 2, estimated costs subtracted (the forward test's rules). Same-day cards close at 21:00 UK.

This measures the cards, not your fills: Trading 212's prices differ from these feeds (indices are read from their futures, shifted).
Under 30 settled cards is too few to judge. Recording started 13 Nov 2026; earlier emails weren't stored."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
FILE = ROOT / "data" / "sent_cards.jsonl"
FILL_WINDOW_BARS = 16      # 4 hours of 15m bars
MAX_HOLD_BARS = 5 * 24 * 4  # overnight cards: 5 days at most
MIN_JUDGE = 30


def row(c: dict, now: float) -> dict:
    """What gets stored for one sent card."""
    from . import confluence_v3, emails
    p, res = c["plan"], c["check"]
    src, shift = emails.SOURCE.get(c["symbol"], (c["symbol"], 0.0))
    same_day = res.get("rules") == "v3" and res.get("levels_from") != "fallback"
    hold_h = confluence_v3.hours_left(int(now) - 3600)[0] if same_day else (res.get("hold") or (None, None, 24))[2]
    kind = "full" if emails.full(res) else "potential" if emails.potential(res) else "5of6"
    return {"id": f"{int(now)}-{c['symbol']}", "sent_utc": int(now), "symbol": c["symbol"], "name": emails.t212_label(c), "side": p["side"],
            "entry": p["entry"], "stop": p["stop"], "tp1": p.get("tp1"), "tp2": p.get("tp2"), "risk_points": abs(p["entry"] - p["stop"]),
            "entry_type": "market" if (p.get("entry_note") or "").startswith("Now") else "limit", "rules": res.get("rules"), "kind": kind,
            "levels_from": res.get("levels_from") or "rules", "same_day": same_day, "hold_bars": max(1, int(hold_h * 4)) if same_day else min(MAX_HOLD_BARS, int(hold_h) * 4 or MAX_HOLD_BARS),
            "src": src, "shift": shift}


def _pg_url(path: Path) -> str | None:
    """The online journal database, when it's configured and the default file is in use. The emails run in GitHub Actions,
    where nothing on disk survives a run, so the record lives in table sent_cards there (and on the Mac too, so both agree)."""
    if path != FILE:
        return None
    from ..journal.db import database_url
    return database_url()


def _pg(url: str):
    from ..journal.db import _PgConn
    c = _PgConn(url)
    c.execute("CREATE TABLE IF NOT EXISTS sent_cards (id TEXT PRIMARY KEY, sent_utc BIGINT, data TEXT)")
    return c


def load(path: Path = FILE) -> list:
    url = _pg_url(path)
    if url:
        with _pg(url) as c:
            return [json.loads(r["data"]) for r in c.execute("SELECT data FROM sent_cards ORDER BY sent_utc, id").fetchall()]
    try:
        return [json.loads(x) for x in path.read_text().splitlines() if x.strip()]
    except (OSError, ValueError):
        return []


def save(rows: list, path: Path = FILE) -> None:
    url = _pg_url(path)
    if url:
        with _pg(url) as c:
            for r in rows:
                c.execute("INSERT INTO sent_cards (id, sent_utc, data) VALUES (?, ?, ?) ON CONFLICT (id) DO UPDATE SET data = excluded.data",
                          (r["id"], int(r["sent_utc"]), json.dumps(r)))
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))


def record(new: list, path: Path = FILE) -> None:
    if new:
        rows = load(path)
        have = {r["id"] for r in rows}
        save(rows + [r for r in new if r["id"] not in have], path)


def _bars(src: str, shift: float) -> pd.DataFrame | None:
    from ..providers import YahooProvider
    try:
        df = YahooProvider(src).prices("60d", "15m")[["Open", "High", "Low", "Close", "Volume"]].dropna().copy()
    except Exception:
        return None
    df.index = df.index.tz_convert("UTC")
    df = df[df.index + pd.Timedelta(minutes=15) <= pd.Timestamp.now(tz="UTC")]  # completed bars only
    for k in ("Open", "High", "Low", "Close"):
        df[k] = df[k] + shift
    return df


def settle_one(r: dict, df: pd.DataFrame) -> dict | None:
    """{'filled': False} or {'filled': True, 'net_r', 'exit_utc'}; None while still running."""
    from ..bt.forward_confluence import settle_legs
    after = df[df.index >= pd.Timestamp(r["sent_utc"], unit="s", tz="UTC")]
    plan = {k: r[k] for k in ("side", "entry", "stop", "tp1", "tp2", "risk_points")}
    if not plan["tp1"] or not plan["risk_points"]:
        return {"filled": False}
    return settle_legs(r["symbol"], plan, r["entry_type"], r["sent_utc"], after, {"fill_window_bars": FILL_WINDOW_BARS, "max_hold_bars": r["hold_bars"]})


def settle(path: Path = FILE, bars=_bars) -> int:
    """Settle every open card that can be settled; returns how many changed."""
    rows, cache, changed = load(path), {}, 0
    for r in rows:
        if "result" in r:
            continue
        key = (r["src"], r["shift"])
        if key not in cache:
            cache[key] = bars(*key)
        df = cache[key]
        if df is None or df.empty:
            continue
        got = settle_one(r, df)
        if got is not None:
            r["result"] = got
            changed += 1
    if changed:
        save(rows, path)
    return changed


def stats(rows: list) -> dict:
    done = [r for r in rows if r.get("result", {}).get("filled")]
    rs = [r["result"]["net_r"] for r in done]
    return {"sent": len(rows), "open": sum(1 for r in rows if "result" not in r), "unfilled": sum(1 for r in rows if r.get("result") and not r["result"]["filled"]),
            "n": len(rs), "won_pct": round(100 * sum(1 for x in rs if x > 0) / len(rs)) if rs else None, "avg_r": round(sum(rs) / len(rs), 2) if rs else None,
            "total_r": round(sum(rs), 2) if rs else None, "since": min((r["sent_utc"] for r in rows), default=None)}


def record_line(path: Path = FILE) -> str:
    """One sentence for the email footer, from stored results only."""
    try:
        s = stats(load(path))
    except Exception:
        return "How these emails' cards have done: unavailable right now (the results database couldn't be reached)."
    if not s["sent"]:
        return "How these emails' cards have done: nothing recorded yet (recording started 13 Nov 2026)."
    since = datetime.fromtimestamp(s["since"], timezone.utc).strftime("%d %b %Y")
    if not s["n"]:
        return f"How these emails' cards have done since {since}: {s['sent']} sent, none settled yet."
    judge = " Too few to judge (under 30)." if s["n"] < MIN_JUDGE else ""
    return (f"How these emails' cards have done since {since}: {s['n']} settled, {s['won_pct']}% made money, {s['avg_r']:+.2f}R on average "
            f"({s['total_r']:+.2f}R in all) after estimated costs; {s['unfilled']} never filled, {s['open']} still open. Measured on the "
            f"cards' price feeds, not your Trading 212 fills.{judge}")


def report(path: Path = FILE) -> str:
    rows = load(path)
    out = [record_line(path), "", "| Sent (UK) | Market | Side | Kind | Entry | Stop | T1 | Result |", "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        t = datetime.fromtimestamp(r["sent_utc"], timezone.utc).astimezone(__import__("zoneinfo").ZoneInfo("Europe/London"))
        res = r.get("result")
        txt = "open" if res is None else "not filled" if not res["filled"] else f"{res['net_r']:+.2f}R"
        out.append(f"| {t:%d %b %H:%M} | {r['name']} | {r['side']} | {r['kind']} ({r['rules']}, levels: {r['levels_from']}) | {r['entry']:,.2f} | {r['stop']:,.2f} | "
                   f"{(r['tp1'] or 0):,.2f} | {txt} |")
    return "\n".join(out)
