"""Live scanner for the same-day strategies with a positive record (user's request, 22 Nov 2026): X702, S43, S25, S26 with the
settings frozen in validation/forward_book.json, on the 8 CFD proxy ETFs, from Yahoo 15m bars (completed bars only, regular
session). PAPER setups: none of these is proven; the label is TRIAL and the alert says so.

A setup is live when its signal bar is today's and its limit is still valid (not yet expired). Its status is checked on the bars
after the signal: waiting (not filled), filled (price touched the limit), or done (stop or a target hit, or expired). Levels are the
ETF's; the CFD level is the same move scaled by the ratio of the CFD's underlying to the ETF right now (labelled approximate)."""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
MARKETS = {"QQQ": ("US100", "^NDX"), "SPY": ("US500", "^GSPC"), "DIA": ("US30", "^DJI"), "IWM": ("US2000", "^RUT"),
           "GLD": ("Gold", "GC=F"), "SLV": ("Silver", "SI=F"), "USO": ("Oil (WTI)", "CL=F"), "UNG": ("Natural gas", "NG=F")}
IDS = ("X702", "S43", "S25", "S26")
_CACHE: dict = {}


def strategies() -> list:
    pre = json.loads((ROOT / "validation" / "forward_book.json").read_text())
    out = []
    for c in pre["cells"]:
        if c["strategy"] in IDS:
            spec = json.loads((ROOT / c["spec_file"]).read_text())
            out.append({"id": c["strategy"], "name": spec["name"], "variant": c["variant"], "spec": spec,
                        "record": c["record_before"]})
    return out


def bars(sym: str) -> pd.DataFrame:
    from ..data.fresh import closed_intraday
    from ..data.sessions import label_sessions
    from ..providers import YahooProvider
    df = YahooProvider(sym).prices("60d", "15m")[["Open", "High", "Low", "Close", "Volume"]].dropna(subset=["Close"])
    df.index = pd.DatetimeIndex(df.index).tz_convert("UTC")
    df = closed_intraday(df, "15m")
    df = df[(label_sessions(df.index, "15m") == "regular") & (df["High"] > df["Low"])]
    return df


def _ratio(sym: str, etf_close: float) -> float | None:
    from ..providers import YahooProvider
    try:
        u = YahooProvider(MARKETS[sym][1]).prices("5d", "15m")["Close"].dropna()
        return float(u.iloc[-1]) / etf_close if len(u) else None
    except Exception:
        return None


def setups_for(sym: str, df: pd.DataFrame, strat: dict, now: pd.Timestamp) -> list:
    from ..bt.rules import atr, orders_for
    from ..book.walkforward import base_cfg
    cfg = base_cfg(strat["spec"])
    df = df.copy()
    df.attrs.update(symbol=sym, group="cfd_proxies")
    a = atr(df)
    need = [f for f in strat["variant"].split("|")[0].split("+") if f and f != "base"]
    today = now.tz_convert("America/New_York").date()
    out = []
    for od in orders_for(df, cfg):
        i = od["i"]
        if df.index[i].tz_convert("America/New_York").date() != today:
            continue
        if not all((od.get("flags") or {}).get(f) for f in need):
            continue
        sgn, entry = od["side"], od["entry"]
        min_dist = 0.25 * float(a[i]) if not np.isnan(a[i]) else 0.0  # the book's minimum stop distance (S24 on)
        stop = min(od["stop"], entry - min_dist) if sgn > 0 else max(od["stop"], entry + min_dist)
        risk = abs(entry - stop)
        t1, t2 = entry + sgn * risk, entry + sgn * 2 * risk
        after = df.iloc[i + 1:]
        status, last_ok = "waiting for the limit", i + 1 + (od["valid_until"] - i)
        touched = (after["Low"] <= entry) if sgn > 0 else (after["High"] >= entry)
        if touched.any():
            j = int(np.argmax(touched.to_numpy()))
            rest = after.iloc[j:]
            hit_stop = ((rest["Low"] <= stop) if sgn > 0 else (rest["High"] >= stop)).any()
            hit_t2 = ((rest["High"] >= t2) if sgn > 0 else (rest["Low"] <= t2)).any()
            status = "filled · stopped out" if hit_stop else "filled · target 2 hit" if hit_t2 else "filled · open"
        elif len(df) - 1 >= od["valid_until"]:
            status = "expired (no fill)"
        out.append({"strategy": strat["id"], "name": strat["name"], "market": sym, "cfd": MARKETS[sym][0], "side": "LONG" if sgn > 0 else "SHORT",
                    "signal_bar": str(df.index[i].tz_convert("Europe/London"))[:16], "entry": round(entry, 4), "stop": round(stop, 4),
                    "t1": round(t1, 4), "t2": round(t2, 4), "valid_until": str(df.index[min(od["valid_until"], len(df) - 1)].tz_convert("Europe/London"))[:16]
                    if od["valid_until"] < len(df) else f"{od['valid_until'] - (len(df) - 1)} more 15m bars (and by 20:00 UK)",
                    "status": status, "last_close": round(float(df["Close"].iloc[-1]), 4), "variant": strat["variant"],
                    "record": strat["record"], "key": f"{strat['id']}:{sym}:{df.index[i].isoformat()}:{sgn}"})
    return out


def scan(now: pd.Timestamp | None = None, ttl: int = 300) -> dict:
    now = now or pd.Timestamp.now(tz="UTC")
    if _CACHE.get("at") and time.time() - _CACHE["at"] < ttl:
        return _CACHE["out"]
    strats = strategies()
    rows, errors, last = [], [], {}
    for sym in MARKETS:
        try:
            df = bars(sym)
        except Exception as e:
            errors.append(f"{sym}: {type(e).__name__}")
            continue
        if len(df) < 300:
            errors.append(f"{sym}: not enough bars")
            continue
        last[sym] = str(df.index[-1].tz_convert("Europe/London"))[:16]
        found = []
        for st in strats:
            try:
                found += setups_for(sym, df, st, now)
            except Exception as e:
                errors.append(f"{sym} {st['id']}: {type(e).__name__}")
        if found:
            r = _ratio(sym, float(df["Close"].iloc[-1]))
            for f in found:
                f["cfd_levels"] = {k: round(f[k] * r, 2) for k in ("entry", "stop", "t1", "t2")} if r else None
        rows += found
    out = {"built": str(now.tz_convert("Europe/London"))[:16], "label": "TRIAL (paper only)", "setups": rows, "last_bar": last, "errors": errors,
           "note": "Paper setups from strategies that are not proven: log them or use a demo account. Levels are the ETF's; CFD levels are "
                   "scaled by today's ratio and approximate. Yahoo's 15m bars can lag a few minutes."}
    _CACHE.update(at=time.time(), out=out)
    return out


def email(new: list) -> dict:
    import html
    E = html.escape
    rows = []
    for s in new:
        c = s.get("cfd_levels") or {}
        rec = s.get("record") or {}
        cfd = (f"<b>{E(s['cfd'])} CFD (approx.)</b>: limit {c['entry']:,.2f} · stop {c['stop']:,.2f} · T1 {c['t1']:,.2f} · T2 {c['t2']:,.2f}<br>") if c else ""
        rows.append(f"""<div style="border:1px solid #d1d5db;border-radius:8px;padding:10px;margin:8px 0">
<b>{E(s['side'])} {E(s['cfd'])}</b> · <b>{E(s['strategy'])}</b> {E(s['name'])} · <span style="background:#fef3c7;padding:1px 5px;border-radius:4px">TRIAL, paper</span><br>
{cfd}{E(s['market'])} (the ETF the test uses): limit {s['entry']:.2f} · stop {s['stop']:.2f} · T1 (1R, half) {s['t1']:.2f} · T2 (2R, rest) {s['t2']:.2f}<br>
Signal bar {E(s['signal_bar'])} UK · valid until {E(str(s['valid_until']))} · status: {E(s['status'])} · last close {s['last_close']:.2f}<br>
<span style="color:#6b7280">Record before the forward test: {rec.get('trades', '–')} trades, {rec.get('net_r', 0):+.2f}R a trade after costs ({E(str(rec.get('from', '')))} to {E(str(rec.get('to', '')))}), not proven.
Cancel if not filled in time; close by 21:00 UK.</span></div>""")
    return {"subject": f"Paper setup{'s' if len(new) > 1 else ''} (TRIAL): " + ", ".join(f"{s['strategy']} {s['side']} {s['cfd']}" for s in new),
            "html": "<h2>Live setups from the positive-record day-trade strategies</h2><p>Paper only: these strategies are not proven. "
                    "Place them on a demo account or log them in the Journal.</p>" + "".join(rows), "images": []}


def alert(now: pd.Timestamp | None = None, log=print) -> int:
    """Called by the hourly email job: e-mails setups that are still waiting for their limit and haven't been sent."""
    from ..notify import emails
    from ..notify.etf_monthly import mark, was_sent
    now = now or pd.Timestamp.now(tz="UTC")
    if now.dayofweek >= 5 or not (13 <= now.hour <= 20):
        return 0
    out = scan(now=now, ttl=0)
    new = [s for s in out["setups"] if s["status"] == "waiting for the limit" and not was_sent("live:" + s["key"])]
    if not new:
        log(f"live setups: none new ({len(out['setups'])} today)")
        return 0
    emails.send(email(new))
    for s in new:
        mark("live:" + s["key"])
    log(f"live setups: sent {len(new)}")
    return len(new)
