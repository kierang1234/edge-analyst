"""Live scanner for the same-day strategies (user's request, 22 Nov 2026; widened 28 Nov 2026 to every 15m strategy still in the
scoreboard, each with its frozen variant and with every signal, on 18 ETF proxies): X702, S43, S25, S26 with the
settings frozen in validation/forward_book.json, the rest as frozen in validation/forward_all.json, from Yahoo 15m bars (completed bars only, regular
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
# 28 Nov 2026 (user's request: callouts and as many virtual trades as possible): more markets, priced on the same ETF proxies the
# replication used. The ICT models failed there (REPLICATION.md), so their setups are TRIAL like the rest. No CFD level for EWG/EWU:
# their index closes mid New York session, so a ratio would be stale.
MORE_MARKETS = {"EWG": ("Germany 40", None), "EWU": ("UK 100", None), "BNO": ("Oil (Brent)", "BZ=F"), "CPER": ("Copper", "HG=F"),
                "PPLT": ("Platinum", "PL=F"), "PALL": ("Palladium", "PA=F"), "UGA": ("Gasoline", "RB=F"), "CORN": ("Corn", "ZC=F"),
                "WEAT": ("Wheat", "ZW=F"), "SOYB": ("Soybeans", "ZS=F")}
MARKETS = {**MARKETS, **MORE_MARKETS}
IDS = ("X702", "S43", "S25", "S26")  # the forward_book four (their frozen variants)
EVERY_SIGNAL = "base"  # each strategy also scanned with no filters: every signal its rule gives, a separate TRIAL variant
_CACHE: dict = {}


def strategies() -> list:
    """Every same-day 15m strategy still in the scoreboard on the CFD proxies (forward_all.json; the forward_book four with their
    frozen settings), each once with its frozen variant and once with every signal (EVERY_SIGNAL), minus any the scoreboard has
    DROPPED there (its fixed rules: 23 Nov 2026). Widened 28 Nov 2026 at the user's request."""
    try:
        from .live import cached_signals
        from .scoreboard import dropped_ids
        gone = dropped_ids(cached_signals().get("scoreboard"), "cfd_proxies")
    except Exception:
        gone = set()
    cells = {}
    for c in json.loads((ROOT / "validation" / "forward_book.json").read_text())["cells"]:
        if c["strategy"] in IDS:
            cells[c["strategy"]] = (c["spec_file"], c["variant"], c.get("record_before"))
    for c in json.loads((ROOT / "validation" / "forward_all.json").read_text())["cells"]:
        if c["group"] == "cfd_proxies" and c.get("timeframe") == "15m" and c["strategy"] not in cells:
            cells[c["strategy"]] = (c["spec_file"], c["variant"], c.get("development"))
    fx = ROOT / "validation" / "forward_x1603.json"  # the user's sweep + FVG model (strategy search round 16), virtual from 2 Dec 2026
    if fx.exists():
        pre = json.loads(fx.read_text())
        wf = pre["records"]["development_walk_forward"]
        cells["X1603"] = ("setups/search/X1603_v1.json", pre["variant"].split(" ")[0],
                          {"trades": wf["trades"], "net_r": wf["net_r"], "from": wf["from"], "to": wf["to"],
                           "locked_years": pre["records"]["locked_years_one_look"]})
    out = []
    for sid, (f, variant, rec) in cells.items():
        if sid in gone:
            continue
        spec = json.loads((ROOT / f).read_text())
        if spec["base"]["timeframe"] != "15m":
            continue
        for v in ([variant] if sid == "X1603" else dict.fromkeys([variant, EVERY_SIGNAL])):
            out.append({"id": sid, "name": spec["name"], "variant": v, "spec": spec, "record": rec if v == variant else None,
                        "every_signal": v == EVERY_SIGNAL and v != variant})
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
        if not MARKETS[sym][1]:
            return None
        u = YahooProvider(MARKETS[sym][1]).prices("5d", "15m")["Close"].dropna()
        return float(u.iloc[-1]) / etf_close if len(u) else None
    except Exception:
        return None


def _ny_close(ts: pd.Timestamp) -> int:
    """16:00 New York on the bar's day, in UTC seconds (on a half day Yahoo has no bars after 13:00, so the last one counts)."""
    d = ts.tz_convert("America/New_York")
    return int(pd.Timestamp(d.date().isoformat() + " 16:00", tz="America/New_York").timestamp())


def daily_bars(sym: str) -> pd.DataFrame:
    from ..providers import YahooProvider
    d = YahooProvider(sym).prices("1y", "1d")[["Open", "High", "Low", "Close", "Volume"]].dropna(subset=["Close"])
    d.index = pd.DatetimeIndex(d.index)
    return d


def bias_at(df15: pd.DataFrame, daily: pd.DataFrame | None, signal_open: pd.Timestamp) -> dict:
    """Daily and hourly bias at a setup's signal bar (validation/forward_live_bias.json, 28 Nov 2026), completed candles only: daily
    bars dated before the signal's New York day, 1h bars (4 regular-session 15m bars on the half hour) ending by the signal bar's close."""
    from ..bias import score_frame
    out = {}
    day = signal_open.tz_convert("America/New_York").date()
    if daily is not None and len(daily):
        idx = daily.index.tz_convert("America/New_York") if daily.index.tz is not None else daily.index
        dd = daily[[t.date() < day for t in idx]]
        r = score_frame(dd, "1d")
        out["daily"] = {"bias": r.get("bias"), "score": r.get("score"), "as_of": r.get("as_of")} if "error" not in r else None
    upto = df15[df15.index <= signal_open]
    g = upto.resample("60min", origin="start_day", offset="30min")
    h = pd.DataFrame({"Open": g["Open"].first(), "High": g["High"].max(), "Low": g["Low"].min(), "Close": g["Close"].last(),
                      "Volume": g["Volume"].sum(), "n": g["Close"].count()})
    h = h[h["n"] == 4].drop(columns="n")
    r = score_frame(h, "1h")
    out["hourly"] = {"bias": r.get("bias"), "score": r.get("score"), "as_of": r.get("as_of")} if "error" not in r else None
    return out


def bias_agrees(b: dict, side: str) -> bool:
    sc = [x.get("score") for x in (b.get("daily"), b.get("hourly")) if x]
    if len(sc) < 2 or any(v is None for v in sc):
        return False
    return all(v >= 2 for v in sc) if side == "LONG" else all(v <= -2 for v in sc)


def pad_session(df: pd.DataFrame) -> pd.DataFrame:
    """The bars plus flat placeholder 15m bars from the last bar to the end of its New York session (last bar 15:45).
    Fix (5 Dec 2026, strategy lab): the rules cap a limit's fill window at the last bar PRESENT in the session, so a setup
    logged right after its signal bar (the 15-minute job) went into the journal with a 1-bar window instead of the rule's
    (up to 8 bars by the clock). Orders are read from the padded frame only for their window; every price still comes from
    the real bars, and orders on placeholder bars are ignored. The placeholders carry no information (flat, zero volume),
    and the rules use bars up to the signal only, so nothing about a signal changes."""
    if df.empty:
        return df
    t = df.index[-1].tz_convert("America/New_York")
    end = pd.Timestamp(f"{t.date().isoformat()} 15:45", tz="America/New_York")
    if t >= end:
        return df
    idx = pd.date_range(t + pd.Timedelta(minutes=15), end, freq="15min").tz_convert("UTC")
    px = float(df["Close"].iloc[-1])
    pad = pd.DataFrame({"Open": px, "High": px, "Low": px, "Close": px, "Volume": 0.0}, index=idx)
    out = pd.concat([df, pad[[c for c in df.columns if c in pad.columns]]])
    out.attrs.update(df.attrs)
    return out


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
    for od in orders_for(pad_session(df), cfg):
        i = od["i"]
        if i >= len(df):  # a placeholder bar (pad_session)
            continue
        if df.index[i].tz_convert("America/New_York").date() != today:
            continue
        if not all((od.get("flags") or {}).get(f) for f in need):
            continue
        sgn = od["side"]
        market = od.get("type") == "market" or "entry" not in od  # S32/S34 enter at the next bar's open (28 Nov 2026)
        floor = float(strat["spec"].get("min_stop_atr") or 0.25)  # X1603: 0.5 ATR (strategy search round 16)
        min_dist = floor * float(a[i]) if not np.isnan(a[i]) else 0.0  # the book's minimum stop distance (S24 on)
        if market:
            entry = float(df["Open"].iloc[i + 1]) if i + 1 < len(df) else float(df["Close"].iloc[i])  # estimate until that bar opens
            dist = max(float(od.get("stop_dist") or 0.0), min_dist)
            stop = entry - sgn * dist
        else:
            entry = od["entry"]
            stop = min(od["stop"], entry - min_dist) if sgn > 0 else max(od["stop"], entry + min_dist)
        risk = abs(entry - stop)
        if not risk:
            continue
        exit_kind = strat["variant"].split("|")[1] if "|" in strat["variant"] else "base"
        if exit_kind == "quick1r":
            t1, t2 = entry + sgn * risk, None  # all out at 1R
        elif exit_kind == "quick1_5r":
            t1, t2 = entry + sgn * 1.5 * risk, None
        else:
            t1, t2 = entry + sgn * risk, entry + sgn * 2 * risk
        after = df.iloc[i + 1:]
        status = "enter at market now" if market else "waiting for the limit"
        window = after.iloc[:max(1, od["valid_until"] - i)]  # a limit counts only inside its fill window (as the journal settles it)
        touched = pd.Series(True, index=after.index[:1]) if market and len(after) else \
            (window["Low"] <= entry) if sgn > 0 else (window["High"] >= entry)
        if len(touched) and touched.any():
            j = int(np.argmax(touched.to_numpy()))
            rest = after.iloc[j:]
            hit_stop = ((rest["Low"] <= stop) if sgn > 0 else (rest["High"] >= stop)).any()
            tgt = t2 if t2 is not None else t1
            hit_t2 = ((rest["High"] >= tgt) if sgn > 0 else (rest["Low"] <= tgt)).any()
            status = "filled · stopped out" if hit_stop else "filled · target 2 hit" if hit_t2 else "filled · open"
        elif not market and len(df) - 1 >= od["valid_until"]:
            status = "expired (no fill)"
        out.append({"strategy": strat["id"], "name": strat["name"], "market": sym, "cfd": MARKETS[sym][0], "side": "LONG" if sgn > 0 else "SHORT",
                    "signal_bar": str(df.index[i].tz_convert("Europe/London"))[:16], "entry": round(entry, 4), "stop": round(stop, 4),
                    "t1": round(t1, 4), "t2": round(t2, 4) if t2 is not None else None, "valid_until": str(df.index[min(od["valid_until"], len(df) - 1)].tz_convert("Europe/London"))[:16]
                    if od["valid_until"] < len(df) else f"{od['valid_until'] - (len(df) - 1)} more 15m bars (and by 20:00 UK)",
                    "status": status, "last_close": round(float(df["Close"].iloc[-1]), 4), "variant": strat["variant"],
                    "record": strat["record"], "every_signal": bool(strat.get("every_signal")),
                    "key": f"{strat['id']}{':base' if strat.get('every_signal') else ''}:{sym}:{df.index[i].isoformat()}:{sgn}",
                    # for the journal: the signal bar's close, how many bars the limit may fill on, flat by the New York close
                    "signal_utc": int(df.index[i].timestamp()) + 900, "fill_window_bars": int(max(1, od["valid_until"] - i)),
                    "exit_by_utc": _ny_close(df.index[i]), "cost_profile": (strat["spec"]["groups"].get("cfd_proxies") or {}).get("cost"),
                    "entry_type": "market" if market else "limit"})
    return out


def scan(now: pd.Timestamp | None = None, ttl: int = 300) -> dict:
    now = now or pd.Timestamp.now(tz="UTC")
    day = str(now.tz_convert("America/New_York").date())
    if _CACHE.get("at") and _CACHE.get("day") == day and time.time() - _CACHE["at"] < ttl:
        return _CACHE["out"]
    strats = strategies()
    rows, errors, last = [], [], {}

    def get(sym):
        try:
            return sym, bars(sym), None
        except Exception as e:
            return sym, None, f"{sym}: {type(e).__name__}"
    # one at a time (28 Nov 2026: six threads of Yahoo downloads hung on Render; it runs in the background there anyway)
    fetched = [get(sym) for sym in MARKETS]
    for sym, df, err in fetched:
        if err:
            errors.append(err)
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
            try:
                dly = daily_bars(sym)
            except Exception:
                dly = None
                errors.append(f"{sym}: no daily bars for the bias")
            for f in list(found):
                f["bias"] = bias_at(df, dly, pd.Timestamp(f["signal_utc"] - 900, unit="s", tz="UTC"))
                f["with_bias"] = bias_agrees(f["bias"], f["side"])
                if f["with_bias"] and f.get("every_signal"):  # forward_live_bias.json: the same setup, logged again as its own hypothesis
                    found.append({**f, "every_signal": False, "bias_variant": True, "variant": "daily+hourly bias", "record": None,
                                  "key": f["key"].replace(":base:", ":bias:", 1)})
            r = _ratio(sym, float(df["Close"].iloc[-1]))
            for f in found:
                f["cfd_levels"] = {k: (round(f[k] * r, 2) if f.get(k) is not None else None) for k in ("entry", "stop", "t1", "t2")} if r else None
        for f in found:
            f.update(order_words(f), record_text=record_words(f), bias_text=bias_words(f))
        rows += found
    out = {"built": str(now.tz_convert("Europe/London"))[:16], "label": "TRIAL (paper only)", "setups": rows, "last_bar": last, "errors": errors,
           "strategies": sorted({st["id"] for st in strats}, key=lambda x: (x[0], int(x[1:]))), "markets": {k: v[0] for k, v in MARKETS.items()},
           "note": "Paper setups from strategies that are not proven: log them or use a demo account. Levels are the ETF's; CFD levels are "
                   "scaled by today's ratio and approximate. Yahoo's 15m bars can lag a few minutes."}
    _CACHE.update(at=time.time(), out=out, day=day)
    return out


def _db():
    try:
        from ..journal.db import _PgConn, database_url
        url = database_url()
    except Exception:
        return None
    if not url:
        return None
    c = _PgConn(url)
    c.execute("CREATE TABLE IF NOT EXISTS live_scan (id TEXT PRIMARY KEY, built_utc BIGINT, body TEXT)")
    return c


def every_15(now: pd.Timestamp | None = None, log=print) -> dict:
    """The 15-minute job (.github/workflows/scan.yml, user's request 28 Nov 2026): callouts, the saved scan for the site, and every
    setup into the journal as a virtual trade. The previous weekday's catch-up scan runs once an hour (minute < 15)."""
    now = now or pd.Timestamp.now(tz="UTC")
    out = {"alerts": 0}
    try:  # 1 Dec 2026 (user's call): one list of every setup with its history (quantscreen/setuplist.py) replaces the paper-setup email
        from ..setuplist import run as setuplist_run
        if now.dayofweek < 5 and 7 <= now.hour <= 21:
            setuplist_run(log=log)
    except Exception as e:
        log(f"setup list failed: {type(e).__name__}: {str(e)[:80]}")
    try:  # 10 Dec 2026 (user's call): live alerts for the user's ICT model (research/search/user_ict_live.py), NY session only
        from research.search.user_ict_live import run as ict_live
        out["ict"] = ict_live(now=now, log=log)
    except Exception as e:
        log(f"ICT live failed: {type(e).__name__}: {str(e)[:80]}")
    try:  # 11 Dec 2026 (user's go-ahead): shadow log of the rulebook checklists, PASS or FAIL, NY session; settled hourly
        from ..engine.smc import shadow as rb_shadow
        out["rulebook_shadow"] = rb_shadow.run(now=now, log=log)
        if now.minute < 15:
            rb_shadow.settle(log=log)
    except Exception as e:
        log(f"rulebook shadow failed: {type(e).__name__}: {str(e)[:80]}")
    try:
        out["paper"] = paper(now=now, log=log, catch_up=now.minute < 15)
    except Exception as e:
        log(f"paper trades failed: {type(e).__name__}: {str(e)[:80]}")
    try:  # 10 Dec 2026 (user's request): what's working, by strategy and type of trade, once an hour (quantscreen/book/working.py)
        if now.minute < 15:
            from .working import refresh as working_refresh
            working_refresh(log=log)
    except Exception as e:
        log(f"what's working failed: {type(e).__name__}: {str(e)[:80]}")
    try:  # 11 Dec 2026 (user's pick): a frozen chart of every settled virtual trade, hourly, at most 2 minutes a run
        if now.minute < 15:
            from ..journal.snapshots import capture as snap_capture
            snap_capture(log=log, budget_s=120)
    except Exception as e:
        log(f"trade snapshots failed: {type(e).__name__}: {str(e)[:80]}")
    try:  # 14 Dec 2026 (user's request): settle the user's virtual picks from the forward tests' own trades (quantscreen/journal/picks.py)
        if now.minute < 15:
            from ..journal.picks import settle as picks_settle, take_emailed
            take_emailed(log=log)  # 22 Dec 2026: every e-mailed card is taken virtually, no code needed
            out["picks"] = picks_settle(log=log)
    except Exception as e:
        log(f"picks failed: {type(e).__name__}: {str(e)[:80]}")
    try:  # 11 Dec 2026: the journal's storage, hourly; one push a day from 80% of the plan (quantscreen/journal/storage.py)
        if now.minute < 15:
            from ..journal.storage import check as storage_check
            storage_check(log=log)
    except Exception as e:
        log(f"storage check failed: {type(e).__name__}: {str(e)[:80]}")
    return out


def save_scan(out: dict, log=print) -> bool:
    """The hourly GitHub job saves its scan to the online journal so the website shows it without scanning itself (28 Nov 2026:
    18 markets x ~25 strategy variants is too heavy for Render's small server)."""
    try:
        c = _db()
        if c is None:
            return False
        with c:
            c.execute("INSERT INTO live_scan (id, built_utc, body) VALUES (?, ?, ?) ON CONFLICT (id) DO UPDATE SET built_utc = EXCLUDED.built_utc, "
                      "body = EXCLUDED.body", ("latest", int(time.time()), json.dumps(out, default=str)))
        return True
    except Exception as e:
        log(f"live scan not saved: {type(e).__name__}")
        return False


def load_scan() -> dict | None:
    try:
        c = _db()
        if c is None:
            return None
        with c:
            rows = c.execute("SELECT built_utc, body FROM live_scan WHERE id = ?", ("latest",)).fetchall()
        if not rows:
            return None
        r = rows[0]
        built, body = (r["built_utc"], r["body"]) if isinstance(r, dict) else (r[0], r[1])  # Postgres rows are dicts (dict_row)
        out = json.loads(body)
        out["saved_age_min"] = round((time.time() - int(built)) / 60)
        out["source"] = "the hourly scan (GitHub Actions, weekdays 13-21 UTC)"
        return out
    except Exception:
        return None


_SITE_CACHE: dict = {}


def for_site() -> dict:
    """The website's live setups: the hourly job's saved scan when there is an online journal (never a scan on the server), else a
    background scan (the Mac without an online journal)."""
    try:
        from ..journal.db import database_url
        online = bool(database_url())
    except Exception:
        online = False
    if not online:
        return scan_background()
    if _SITE_CACHE.get("d") is not None and time.time() - _SITE_CACHE["t"] < 60:  # one database read a minute, not one per visitor
        return _SITE_CACHE["d"]
    saved = load_scan()
    if saved is not None:
        _SITE_CACHE.update(t=time.time(), d=saved)
        return saved
    return {"setups": [], "label": "TRIAL (paper only)", "built": None,
            "note": "No saved scan yet: the hourly scan (GitHub Actions, weekdays 13:05-20:05 UTC) saves its first one on the next weekday."}


_BG: dict = {"running": False}


def scan_background(ttl: int = 300) -> dict:
    """For the website: the last scan at once, refreshed in a thread when older than ttl (18 markets x ~25 strategy variants is
    too slow for one request on Render)."""
    import threading
    out = _CACHE.get("out")
    fresh = out is not None and time.time() - _CACHE.get("at", 0) < ttl
    if not fresh and not _BG["running"]:
        _BG["running"] = True

        def work():
            t0 = time.time()
            try:
                scan(ttl=0)
                _BG.update(error=None, took_s=round(time.time() - t0))
            except Exception as e:
                import traceback
                where = " < ".join(f"{Path(f.filename).name}:{f.lineno}" for f in traceback.extract_tb(e.__traceback__)[-3:][::-1])
                _BG.update(error=f"{type(e).__name__}: {str(e)[:100]} at {where}")
            finally:
                _BG["running"] = False
        threading.Thread(target=work, daemon=True, name="live-scan").start()
    if out is None:
        return {"setups": [], "building": True, "label": "TRIAL (paper only)", "error": _BG.get("error"),
                "note": "Checking every market now: this takes about a minute. Refresh the page shortly."}
    return {**out, "refreshing": not fresh, "scan_s": _BG.get("took_s"), "error": _BG.get("error")}


def order_words(s: dict) -> dict:
    """The order in plain words (24 Nov 2026: a "SHORT" headline was read as "sell now"; the strategies only enter on a limit).
    order: SELL LIMIT / BUY LIMIT. how: when to enter, and that no fill means no trade."""
    short = s["side"] == "SHORT"
    c = s.get("cfd_levels") or {}
    if s.get("entry_type") == "market":
        px = f"about {c['entry']:,.2f} on the {s['cfd']} CFD ({s['market']} {s['entry']:.2f})" if c else f"about {s['entry']:.2f} ({s['market']})"
        how = (f"{'Sell' if short else 'Buy'} at market now, {px}: this rule enters at the open of the 15m bar after its signal, so it is "
               f"stale once that bar is over. Stop and targets are measured from the entry; flat by 21:00 UK.")
        return {"order": f"{'SELL' if short else 'BUY'} AT MARKET", "how": how}
    px = f"{c['entry']:,.2f} on the {s['cfd']} CFD ({s['market']} {s['entry']:.2f})" if c else f"{s['entry']:.2f} ({s['market']})"
    how = (f"Not a sell now. Place a {'sell' if short else 'buy'} limit at {px}: you're in only if price {'rises' if short else 'falls'} to it "
           f"before {s['valid_until']} UK. If it never gets there, there is no trade: cancel it. The test only counts limit fills.")
    return {"order": f"{'SELL' if short else 'BUY'} LIMIT", "how": how}


def record_words(s: dict) -> str:
    """What the setup's history says, from the pre-registration's record (in-sample development, before the forward test)."""
    rec = s.get("record") or {}
    if s.get("bias_variant"):
        return (f"Every signal of {s['strategy']}'s rule with the daily and hourly bias both agreeing (registered 28 Nov 2026, "
                f"validation/forward_live_bias.json): untested, not proven.")
    if s.get("every_signal"):
        return f"Every signal of {s['strategy']}'s rule, no filters (variant base): untested as a variant of its own, not proven."
    if not rec.get("trades"):
        return f"{s['strategy']} ({s.get('variant')}): no development record: untested, not proven."
    span = f" ({rec['from']} to {rec['to']})" if rec.get("from") else ""
    return (f"Record before the forward test ({s.get('variant')}): {rec['trades']} trades{span}, {rec.get('net_r', 0):+.2f}R a trade after "
            f"estimated costs, in-sample, not proven.")


def bias_words(s: dict) -> str:
    b = s.get("bias") or {}
    def one(k, name):
        x = b.get(k)
        return f"{name} {x['bias']} ({x['score']:+.1f})" if x and x.get("bias") else f"{name} unknown"
    agree = "agrees with" if s.get("with_bias") else "does not agree with"
    return f"Bias from completed candles: {one('daily', 'daily')}, {one('hourly', 'hourly')}; the trade {agree} both." if b else ""


def email(new: list) -> dict:
    import html
    E = html.escape
    rows = []
    for s in new:
        c = s.get("cfd_levels") or {}
        rec = s.get("record") or {}
        cfd = (f"<b>{E(s['cfd'])} CFD (approx.)</b>: limit {c['entry']:,.2f} · stop {c['stop']:,.2f} · T1 {c['t1']:,.2f}" + (f" · T2 {c['t2']:,.2f}" if c.get('t2') is not None else "") + "<br>") if c else ""
        rows.append(f"""<div style="border:1px solid #d1d5db;border-radius:8px;padding:10px;margin:8px 0">
<b>{E(s.get('order') or s['side'])} {E(s['cfd'])}</b> · <b>{E(s['strategy'])}</b> {E(s['name'])} · <span style="background:#fef3c7;padding:1px 5px;border-radius:4px">TRIAL, paper</span><br>
<b>{E(s.get('how') or '')}</b><br>
{cfd}{E(s['market'])} (the ETF the test uses): limit {s['entry']:.2f} · stop {s['stop']:.2f} · T1 {s['t1']:.2f}{f" · T2 {s['t2']:.2f}" if s.get('t2') is not None else " (all out)"}<br>
{E(bias_words(s))}<br>
Signal bar {E(s['signal_bar'])} UK · valid until {E(str(s['valid_until']))} · status: {E(s['status'])} · last close {s['last_close']:.2f}<br>
<span style="color:#6b7280">{E(record_words(s))}
Cancel if not filled in time; close by 21:00 UK.</span></div>""")
    return {"subject": f"Paper setup{'s' if len(new) > 1 else ''} (TRIAL): " + ", ".join(f"{s['strategy']} {s.get('order') or s['side']} {s['cfd']}" for s in new),
            "html": "<h2>Live setups from the day-trade strategies under test</h2><p>Paper only: none of these strategies is proven. "
                    "Place them on a demo account or log them in the Journal.</p>" + "".join(rows), "images": []}


def alert(now: pd.Timestamp | None = None, log=print) -> int:
    """Called by the hourly email job: e-mails setups that are still waiting for their limit and haven't been sent."""
    from ..notify import emails
    from ..notify.etf_monthly import mark, was_sent
    now = now or pd.Timestamp.now(tz="UTC")
    if now.dayofweek >= 5 or not (13 <= now.hour <= 20):
        return 0
    out = scan(now=now, ttl=0)
    save_scan(out, log)
    new = [s for s in out["setups"] if s["status"] in ("waiting for the limit", "enter at market now") and not s.get("bias_variant")
           and not was_sent("live:" + s["key"])]  # the bias copy is the same order: its card shows the bias instead
    new.sort(key=lambda s: not s.get("with_bias"))  # daily and hourly bias agreeing first
    if not new:
        log(f"live setups: none new ({len(out['setups'])} today)")
        return 0
    mail = email(new)
    from ..notify.push import setup_push
    mail["push"] = setup_push(new, "setup (virtual, untested)")
    emails.send(mail)
    for s in new:
        mark("live:" + s["key"])
    log(f"live setups: sent {len(new)}")
    return len(new)


SOURCE = "paper"  # journal source for these automatic virtual trades


def plan_fields(s: dict) -> dict:
    """One live setup as a journal plan: a limit at the entry, valid for its fill window, half off at T1 (1R) and the rest at T2 (2R)
    or the stop, flat by the New York close; cost from the same profile the backtest and forward test use."""
    from ..bt.costs import trade_cost
    from ..data.costs import cost_row
    sgn = 1 if s["side"] == "LONG" else -1
    risk = abs(s["entry"] - s["stop"])
    try:
        cost = float(trade_cost(s["cost_profile"] or "shares", s["market"], s["entry"], 0, sgn, pd.Timestamp(s["signal_utc"], unit="s", tz="UTC")))
    except Exception:
        cost = 0.0
    try:
        confirmed = int(bool(cost_row(s["market"])["confirmed"]))
    except Exception:
        confirmed = 0
    snap = {k: s[k] for k in ("strategy", "name", "cfd", "variant", "signal_bar", "valid_until", "status", "cfd_levels", "record", "bias",
                              "with_bias") if k in s}
    return dict(created_utc=s["signal_utc"], source=SOURCE, setup_id=f"live.{s['strategy']}{'.base' if s.get('every_signal') else '.bias' if s.get('bias_variant') else ''}", market=s["market"], price_feed=s["market"],
                price_shift=0.0, timeframe="15m", horizon="day", settle_tf="15m", direction="long" if sgn > 0 else "short", entry_type=s.get("entry_type", "limit"),
                entry=s["entry"], stop=s["stop"], tp1=s["t1"], tp2=s["t2"], cost_points=round(cost, 6), cost_confirmed=confirmed,
                planned_r=round((1.5 if s.get("t2") is not None else abs(s["t1"] - s["entry"]) / risk) - cost / risk, 3) if risk else None,
                trigger_window_bars=1 if s.get("entry_type") == "market" else s["fill_window_bars"], max_hold_bars=40,
                verdict="TRIAL", snapshot=snap, taken=0, off_system=0, card_id="live:" + s["key"], exit_by_utc=s["exit_by_utc"], scale_half=1 if s.get("t2") is not None else 0,
                planned_entry=s["entry"], planned_stop=s["stop"], planned_tp1=s["t1"],
                notes=f"Virtual paper trade, logged automatically by the live scanner ({s['strategy']} {s['name']}, TRIAL, not proven). "
                      f"{s['market']} is the ETF the test uses for the {s['cfd']} CFD.")


def paper(now: pd.Timestamp | None = None, journal=None, log=print, catch_up: bool = True) -> dict:
    """Called by the hourly email job (user's request, 23 Nov 2026): every setup the scanner finds today or on the previous weekday goes
    into the journal once as a virtual trade, whatever its status (so none is picked for having won), then the open ones are settled."""
    from ..journal.settle import settle_open
    if journal is None:
        from .. import journal as J
        if not J.autolog():
            return {"logged": 0, "settled": 0, "skipped": "journal off"}
        journal = J.Journal()
    now = now or pd.Timestamp.now(tz="UTC")
    logged = 0
    # today's session and the previous weekday's: GitHub's hourly schedule skips runs, so a run missed near the close is caught next time
    prev = (now.normalize() - pd.offsets.BDay(1)) + pd.Timedelta(hours=21)
    for when in ([now] if now.dayofweek < 5 else []) + ([prev] if catch_up else []):
        for s in scan(now=when, ttl=900 if when is now else 0)["setups"]:  # today's: reuse the alert's scan from this run
            f = plan_fields(s)
            if journal.plans("card_id=?", (f["card_id"],), limit=1):
                continue
            journal.insert_plan(**f)
            logged += 1
    r = settle_open(journal, source=SOURCE)
    log(f"paper trades: {logged} logged, {r['settled']} settled, {r['still_open']} open")
    return {"logged": logged, **r}


def forward_fields(t: dict) -> dict | None:
    """One closed forward-test trade (the nightly simulator, validation/forward_all.json: every book strategy with its frozen variant)
    as a settled journal plan. The simulator already applied the strategy's own entry, stop, exits and costs; only its result is
    copied. tp1 is a 1R placeholder (the plans table needs one; the strategy's own targets are in its rule file)."""
    from ..journal.settle import session_name
    try:
        if t.get("stop") is None or t.get("fill") is None:
            return None
        sgn, fill, stop = int(t["side"]), float(t["fill"]), float(t["stop"])
        risk = abs(fill - stop)
        if not risk or not t.get("exit_time"):
            return None
        sig = pd.Timestamp(t["signal_time"])
        filled = pd.Timestamp(t.get("fill_time") or t["signal_time"])
        out = pd.Timestamp(t["exit_time"])
    except (KeyError, TypeError, ValueError):
        return None
    if t.get("net_r") is None:
        return None
    net = float(t["net_r"])
    gross = None if t.get("gross_r") is None else float(t["gross_r"])  # S10/S11 export no gross R (26 Nov 2026): keep the net result
    pre = t.get("prefix") or "fwd"  # 'res': the research forward test (research/forward.py, 29 Nov 2026)
    key = f"{pre}:{t['strategy']}:{t['group']}:{t['symbol']}:{sig.isoformat()}:{sgn}"
    return dict(created_utc=int(sig.timestamp()), source=SOURCE, setup_id=f"{pre}.{t['strategy']}.{t['group']}"[:60], market=str(t["symbol"])[:20],
                price_feed=str(t["symbol"]), price_shift=0.0, timeframe=t.get("timeframe") or "", horizon="forward",
                settle_tf="1d" if t.get("timeframe") in ("1d", "1w") else "15m", direction="long" if sgn > 0 else "short",
                entry_type="simulated", entry=fill, stop=stop, tp1=fill + sgn * risk, tp2=None, cost_points=None if gross is None else round((gross - net) * risk, 6),
                trigger_window_bars=1, max_hold_bars=1, verdict="TRIAL", card_id=key[:120], taken=0, off_system=0,
                snapshot={"strategy": t["strategy"], "name": t.get("name"), "group": t["group"], "exit_reason": t.get("exit_reason")},
                status="settled", triggered=1, trigger_utc=int(filled.timestamp()), fill_price=fill, exit_utc=int(out.timestamp()),
                exit_price=None, exit_reason=str(t.get("exit_reason"))[:40], gross_r=None if gross is None else round(gross, 4), realised_r=round(net, 4),
                session=session_name(filled), settled_utc=int(time.time()),
                notes=f"Virtual trade from the nightly forward test ({t['strategy']} {t.get('name') or ''}, {t['group']}, frozen variant): "
                      "the simulator's fill, exit and cost. TRIAL, not proven.")


def import_forward(journal=None, sb: dict | None = None, log=print) -> int:
    """Copy every closed forward trade of every book strategy (signals.json scoreboard.virtual_trades, built nightly) into the
    journal once (user's request, 25 Nov 2026: as many filled virtual trades as possible, to narrow the strategies down)."""
    if journal is None:
        from .. import journal as J
        if not J.autolog():
            return 0
        journal = J.Journal()
    if sb is None:
        from .live import cached_signals
        sb = cached_signals().get("scoreboard") or {}
    new = 0
    for t in sb.get("virtual_trades") or []:
        try:
            f = forward_fields(t)
        except Exception as e:  # one bad row never stops the rest (26 Nov 2026)
            log(f"forward virtual trade skipped: {type(e).__name__}")
            continue
        if f is None or journal.plans("card_id=?", (f["card_id"],), limit=1):
            continue
        journal.insert_plan(**f)
        new += 1
    log(f"forward virtual trades: {new} new, {len(sb.get('virtual_trades') or [])} in the nightly file")
    return new


def import_research(journal=None, log=print) -> int:
    """The research forward test's closed virtual trades (backtests/research/forward.json, written nightly) into the journal once."""
    import json as _json
    rows = []
    for name in ("forward.json", "my_forward.json", "calendar_forward.json", "best_forward.json", "more_forward.json", "short_forward.json", "user_ict_forward.json"):  # research strategies; the user's rulebook (U17, H1)
        f = Path(__file__).resolve().parents[2] / "backtests" / "research" / name
        if f.exists():
            rows += _json.loads(f.read_text()).get("virtual_trades") or []
    return import_forward(journal, {"virtual_trades": rows}, log=log) if rows else 0


def paper_summary(journal) -> dict:
    """The scanner's virtual trades (journal source 'paper': system plans only, never the user's own trades), per strategy and overall,
    for the website and the Mac's strategy lab (whose network may block the database). Under 30 trades: too few to judge."""
    from ..journal.stats import summarise
    plans = journal.plans("source=?", (SOURCE,), limit=20000)
    keep = ("created_utc", "setup_id", "market", "direction", "entry", "stop", "tp1", "tp2", "status", "triggered", "exit_reason",
            "exit_utc", "realised_r", "gross_r")
    rows = [{k: p.get(k) for k in keep} for p in plans]
    done = sorted([p for p in plans if p.get("status") == "settled" and p.get("triggered") == 1 and p.get("realised_r") is not None],
                  key=lambda p: p.get("exit_utc") or 0)
    by = {}
    for p in done:
        by.setdefault(p["setup_id"], []).append(p["realised_r"])
    return {"logged": len(plans), "open": sum(p.get("status") == "open" for p in plans),
            "not_filled": sum(p.get("exit_reason") == "not_triggered" for p in plans),
            "overall": summarise([p["realised_r"] for p in done]), "by_strategy": {k: summarise(v) for k, v in by.items()},
            "trades": rows[:200], "note": "Virtual trades from the live scanner, settled from later Yahoo bars with Trading 212 cost estimates. "
                                         "Under 30 trades a figure is too few to judge; under 100 it is progress, not evidence."}
