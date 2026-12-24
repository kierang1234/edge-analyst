"""How often does the free live feed (IEX, one exchange) show different 15m patterns from the full US tape (SIP)? Same rules, same regular-session
candles, last 12 months. Counts patterns only, no trades or results, so it uses up no unseen data. python -m research.live_scanner.feed_patterns"""
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

from quantscreen.data.sessions import label_sessions
from quantscreen.engine.smc import blocks as B

START, END = "2025-12-01T00:00:00Z", "2026-12-23T23:00:00Z"
OUT = Path(__file__).resolve().parents[2] / "backtests" / "research" / "live_feed_patterns.json"


def bars(symbol, source):
    from quantscreen.livefeed.alpaca import AlpacaFeed
    f, rows, p = AlpacaFeed(), [], {"timeframe": "15Min", "start": START, "end": END, "feed": source, "adjustment": "split", "limit": 10000}
    while True:
        d = f._get(f"/v2/stocks/{symbol}/bars", p)
        rows += d.get("bars") or []
        if not d.get("next_page_token"):
            break
        p["page_token"] = d["next_page_token"]
    df = pd.DataFrame(rows)
    df.index = pd.DatetimeIndex(pd.to_datetime(df["t"], utc=True), name=None)
    return df[label_sessions(df.index, "15m") == "regular"][list("ohlc")]


def patterns(d):
    """{pattern: {(time it was complete, side)}}. Sweeps are of the latest confirmed swing, looked for over the next 26 candles (a session)."""
    o, h, l, c = (d[k].to_numpy(float) for k in "ohlc")
    a, t, sweeps, seen = B.atr(h, l, c), d.index, set(), set()
    s = B.confirmed_swings(h, l)
    for i in range(1, len(c)):
        for k, side in (("sl", 1), ("sh", -1)):
            j = s[k + "_i"][i]
            if j < 0 or (k, j) in seen:
                continue
            seen.add((k, j))
            r = B.sweep_after(float(s[k][i]), side, h, l, c, a, i + 1, i + 26)
            if r:
                sweeps.add((t[r["close_back"]], side))
    return {"FVG": {(t[z.born], z.side) for z in B.fvgs(h, l, c, a)},
            "BOS": {(t[e.i], e.side) for e in B.bos_events(o, h, l, c, a) if e.displacement}, "Sweep": sweeps}


def compare(symbol):
    live, full = patterns(bars(symbol, "iex")), patterns(bars(symbol, "sip"))
    out = {}
    for k in live:
        both = len(live[k] & full[k])
        out[k] = {"live": len(live[k]), "full": len(full[k]), "both": both, "false_pct": round(100 * (1 - both / len(live[k]))),
                  "missed_pct": round(100 * (1 - both / len(full[k])))}
    return symbol, out


if __name__ == "__main__":
    with ThreadPoolExecutor(3) as ex:
        res = dict(ex.map(compare, ("QQQ", "GLD", "USO")))
    OUT.write_text(json.dumps({"from": START, "to": END, "timeframe": "15m, regular session", "markets": res}, indent=1))
    for s, r in res.items():
        for k, v in r.items():
            print(f"{s} {k:<6} live {v['live']:>4}  full {v['full']:>4}  both {v['both']:>4}  false {v['false_pct']:>3}%  missed {v['missed_pct']:>3}%")
