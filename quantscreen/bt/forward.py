"""Part B forward test: the pre-registered hypotheses in validation/forward.json, run unchanged on
bars that did not exist when they were designed or validated.

Rules (from the pre-registration):
- only signals whose signal bar opens on or after the forward start (strictly after 2026-11-05 UTC)
  are counted, and only closed trades (a trade still open at the end of the data waits);
- earlier bars are loaded for indicator warm-up only; nothing before the start is evaluated, and the
  holdout is never claimed or read for results;
- progress is reported against the re-validation trigger (100 trades / 100 weeks). Before the trigger
  it is progress, not evidence.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from ..data.store import BarStore
from .registry import config_hash
from .rotation import rotation_weeks
from .run import load_config, universe
from .split import holdout_start
from .validate import trades_for

ROOT = Path(__file__).resolve().parents[2]
PREREG = ROOT / "validation" / "forward.json"
PREREG_EVENTS = ROOT / "validation" / "forward_events.json"
PREREG_CONFLUENCE = ROOT / "validation" / "forward_confluence.json"
PREREG_CONFLUENCE_V2 = ROOT / "validation" / "forward_confluence_v2.json"
PREREG_CONFLUENCE_V3 = ROOT / "validation" / "forward_confluence_v3.json"
PREREG_CONFLUENCE_V4 = ROOT / "validation" / "forward_confluence_v4.json"
PREREG_FUTURES = ROOT / "validation" / "forward_futures.json"
PREREG_FUTURES_5OF6 = ROOT / "validation" / "forward_futures_5of6.json"
# Every pre-registration beyond validation/forward.json. The CLI and the scheduled routines both pass this, so FORWARD.md is
# always the full report (16 Nov 2026: the post-close routine ran the base five only and overwrote the full file)
PREREG_PULLBACK_WIDE = ROOT / "validation" / "forward_pullback_wide.json"  # Phase 4: every current Nasdaq-100 member
PREREG_PULLBACK_US = ROOT / "validation" / "forward_pullback_us_large.json"  # pooled: S&P 500 + Nasdaq-100, liquid, frozen
PREREG_CONGRESS_US = ROOT / "validation" / "forward_congress_us_large.json"  # congress buys and sells on the same frozen list
PREREG_INSIDER_US = ROOT / "validation" / "forward_insider_us_large.json"  # insider buys and sells on the same frozen list
PREREG_CONTRACTS_US = ROOT / "validation" / "forward_contracts_us_large.json"  # government contracts on the same frozen list
PREREG_INDICES = ROOT / "validation" / "forward_indices.json"  # every price setup on SPY, DIA and IWM
PREREG_MORE_US = ROOT / "validation" / "forward_more_us_large.json"  # tight-base breakout and Pelosi buys on the same frozen list
RATE_DIR = ROOT / "backtests" / "universe"
EXTRA_PREREGS = [PREREG_PULLBACK_WIDE, PREREG_PULLBACK_US, PREREG_CONGRESS_US, PREREG_INSIDER_US, PREREG_CONTRACTS_US, PREREG_MORE_US, PREREG_INDICES, PREREG_EVENTS, PREREG_CONFLUENCE, PREREG_CONFLUENCE_V2, PREREG_CONFLUENCE_V3, PREREG_CONFLUENCE_V4, PREREG_FUTURES, PREREG_FUTURES_5OF6]
RUNS = ROOT / "backtests" / "runs"
OUT_MD = ROOT / "FORWARD.md"
# calendar days of bars loaded before the start, for indicator warm-up only (200-SMA, ATR, 26-week momentum)
WARM_UP_DAYS = {"1d": 450, "1h": 30, "15m": 15, "1w": 400}
RATE_WINDOW_DAYS = 5 * 365


def load_prereg(path: Path | None = None) -> dict:
    return json.loads((path or PREREG).read_text())


def forward_start(prereg: dict) -> pd.Timestamp:
    return pd.Timestamp(prereg["evaluation_data"]["start_utc"])


# ---------------------------------------------------------------- forward trades
def _in_group(symbol: str, group: str) -> bool:
    return symbol == "QQQ" if group == "QQQ" else symbol != "QQQ"


def refresh_wide(store=None, log=print) -> int:
    """Bring daily bars up to date for every current Nasdaq-100 member and the frozen large-US list (the wide forward tests), and
    daily and hourly bars for the index ETFs (validation/forward_indices.json). Slow and polite: Yahoo
    throttles bursts. Failures are logged and skipped (that member just has no new bars this run)."""
    import time
    from ..data.yahoo import YahooBars
    store, y, n = store or BarStore(), YahooBars(), 0
    names = list(universe("nasdaq100_current"))
    if (RATE_DIR / "us_large_frozen.csv").exists():
        names = list(dict.fromkeys(names + universe("us_large_frozen")))
    jobs = [(s, "1d") for s in names] + [(s, tf) for s in universe("us_index_etfs") for tf in ("1d", "1h")]
    for s, tf in jobs:
        try:
            n += store.update(s, tf, y) or 0
        except Exception as e:
            log(f"  {s} {tf}: {type(e).__name__}: {str(e)[:80]}")
            if "Too Many" in str(e):
                time.sleep(20)
        time.sleep(0.5)
    return n


def forward_data(cfg: dict, group: str, store, start: pd.Timestamp, uni: str | None = None) -> dict:
    """Bars from (start - warm-up) on, for the hypothesis's symbols only. uni: the hypothesis's own universe (pre-registered)."""
    tf = cfg["timeframe"]
    since = start - pd.Timedelta(days=WARM_UP_DAYS[tf])
    out = {}
    for s in universe(uni or cfg["universe"]):
        if not _in_group(s, group):
            continue
        df = store.load(s, tf, start=since)
        if tf in ("15m", "1h"):
            df = df[df["Session"] == "regular"]
        if len(df) > 60:
            out[s] = df
    return out


def closed_forward_trades(cfg: dict, data: dict, start: pd.Timestamp) -> pd.DataFrame:
    """Trades signalled on or after `start`, closed by the end of the data."""
    t = trades_for(cfg, data, since=start)
    if t.empty:
        return t
    t = t[pd.to_datetime(t["signal_time"], utc=True) >= start]  # belt and braces: since= already does this
    return t[~t["exit_reason"].astype(str).str.contains("end_of_data")].reset_index(drop=True)


def forward_rotation(cfg: dict, store, start: pd.Timestamp) -> pd.DataFrame:
    """Completed rotation weeks ranked on a week that opens on or after `start`."""
    since = start - pd.Timedelta(days=WARM_UP_DAYS["1w"])
    frames = {s: store.load(s, "1w", start=since) for s in universe(cfg["universe"])}
    t, _, _ = rotation_weeks(cfg, frames, store.load("QQQ", "1w", start=since))
    if t.empty:
        return t
    t = t[pd.to_datetime(t["week"], utc=True) >= start]
    return t.assign(excess=t["net"] - t["qqq"]).reset_index(drop=True)


# ---------------------------------------------------------------- progress maths
def dev_rate(times, holdout: pd.Timestamp, window_days: int = RATE_WINDOW_DAYS) -> dict:
    """Trades per calendar day over the last `window_days` of development data before `holdout`
    (all of it when the development data is shorter)."""
    ts = pd.to_datetime(pd.Series(times), utc=True)
    ts = ts[ts < holdout]
    if ts.empty:
        return {"n": 0, "days": 0, "per_day": None, "from": None, "to": str(holdout.date())}
    frm = max(ts.min(), holdout - pd.Timedelta(days=window_days))
    days = (holdout - frm).total_seconds() / 86400
    n = int((ts >= frm).sum())
    return {"n": n, "days": round(days, 1), "per_day": n / days if days > 0 else None,
            "from": str(frm.date()), "to": str(holdout.date())}


def progress(n: int, trigger: int, per_day: float | None, as_of: pd.Timestamp) -> dict:
    remaining = max(trigger - n, 0)
    if remaining == 0:
        return {"n": n, "trigger": trigger, "remaining": 0, "pct": 100.0, "days_left": 0, "eta": str(as_of.date())}
    if not per_day:
        return {"n": n, "trigger": trigger, "remaining": remaining, "pct": round(n / trigger * 100, 1),
                "days_left": None, "eta": None}
    days = remaining / per_day
    return {"n": n, "trigger": trigger, "remaining": remaining, "pct": round(n / trigger * 100, 1),
            "days_left": round(days, 1), "eta": str((as_of + pd.Timedelta(days=days)).date())}


RATE_CACHE = Path(__file__).resolve().parents[2] / "backtests" / "forward_rates"


def latest_dev_trades(setup_id: str, cfg_hash: str, runs: Path | None = None) -> pd.DataFrame:
    """The newest development run of this config (result.json config_hash; the rotation run has none)."""
    runs = runs or RUNS
    dirs = sorted((runs / setup_id).glob(f"{setup_id}-*"), reverse=True)
    for d in dirs:
        res = d / "result.json"
        if not (d / "trades.csv").exists() or not res.exists():
            continue
        h = json.loads(res.read_text()).get("config_hash")
        if h in (None, cfg_hash):
            return pd.read_csv(d / "trades.csv")
    raise FileNotFoundError(f"No development run of {setup_id} ({cfg_hash}) in {runs}: run python -m quantscreen.bt run")


def rate_file(hid: str) -> Path:
    return RATE_DIR / f"dev_rate_{hid}.json"


def universe_dev_rate(h: dict, store=None, since: str | None = None) -> dict:
    """Development trade rate of a hypothesis on its own (pre-registered) universe, for the estimated date only.
    Counts trades; computes no R, so nothing about the result can steer the registration."""
    from .split import load_dev
    store = store or BarStore()
    cfg = load_config(ROOT / h["config"])
    tf = cfg["timeframe"]
    data = {}
    for s in universe(h["universe"]):
        if not _in_group(s, h["group"]):
            continue
        df = load_dev(s, tf, store)
        if tf in ("15m", "1h"):  # same bars as forward_data: regular session only
            df = df[df["Session"] == "regular"]
        if len(df) > 60:
            data[s] = df
    if cfg["entry"]["rule"] == "event":
        from ..altdata.store import AltStore
        from .events import event_dates, event_trades
        t = event_trades(cfg, data, event_dates(cfg, AltStore()))
    else:
        t = trades_for(cfg, data)
    ts = pd.to_datetime(t["signal_time"], utc=True) if len(t) else pd.Series([], dtype="datetime64[ns, UTC]")
    if since:  # e.g. the first year whose data covers the whole universe
        ts = ts[ts >= pd.Timestamp(since, tz="UTC")]
    rate = dev_rate(ts, holdout_start(tf, store))
    out = {"id": h["id"], "universe": h["universe"], "symbols_with_dev_bars": len(data), "rate": rate, "since": since,
           "written": str(pd.Timestamp.now(tz="UTC"))[:16], "note": "trade counts only, development data, no R computed"}
    rate_file(h["id"]).write_text(json.dumps(out, indent=1))
    return out


# ---------------------------------------------------------------- driver
def evaluate(h: dict, store, start: pd.Timestamp, prereg: dict, runs: Path | None = None, alt=None) -> dict:
    cfg = load_config(ROOT / h["config"])
    got = config_hash(cfg)
    if got != h["config_hash"]:
        raise RuntimeError(f"{h['config']} changed after pre-registration ({got} != {h['config_hash']}): "
                           "a changed setup is a new hypothesis and needs its own pre-registration")
    rot = cfg["entry"]["rule"] == "rotation"
    tf = cfg["timeframe"]
    trig = prereg["revalidation_trigger"]["weeks_portfolio" if rot else "trades"]
    if cfg["entry"]["rule"] == "event":
        from ..altdata.store import AltStore
        from .events import event_dates, event_trades
        data = forward_data(cfg, h["group"], store, start, h.get("universe"))
        ev = event_dates(cfg, alt or AltStore())
        ev = ev[ev["public_date"] >= start.tz_convert(None).normalize()]  # pre-start events can't open (or block) trades
        t = event_trades(cfg, data, ev)
        if len(t):
            t = t[(pd.to_datetime(t["signal_time"], utc=True) >= start) & ~t["exit_reason"].astype(str).str.contains("end_of_data")]
        last_bar = max((df.index.max() for df in data.values()), default=pd.NaT)
        r = t["net_r_shares"].to_numpy(float) if len(t) else np.array([])
    elif rot:
        t = forward_rotation(cfg, store, start)
        last_bar = store.load("QQQ", "1w", start=start - pd.Timedelta(days=14)).index.max()
        r = t["excess"].to_numpy(float) * 100 if len(t) else np.array([])
    else:
        data = forward_data(cfg, h["group"], store, start, h.get("universe"))
        t = closed_forward_trades(cfg, data, start)
        last_bar = max((df.index.max() for df in data.values()), default=pd.NaT)
        r = t["net_r_shares"].to_numpy(float) if len(t) else np.array([])
    rf = rate_file(h["id"])
    if h.get("universe") and rf.exists():  # the rate measured on the hypothesis's own universe (counts only)
        rate = json.loads(rf.read_text())["rate"]
    else:
        cache = RATE_CACHE / f"{h['id']}.json"  # committed: the GitHub runner has no development trades.csv (gitignored)
        try:
            dev = latest_dev_trades(cfg["id"], h["config_hash"], runs)
            if not rot:
                dev = dev[[_in_group(s, h["group"]) for s in dev["symbol"]]]
            rate = dev_rate(dev["week" if rot else "signal_time"], holdout_start(tf))
            if runs is None:
                cache.parent.mkdir(parents=True, exist_ok=True)
                cache.write_text(json.dumps({"config_hash": h["config_hash"], "rate": rate}, default=str, indent=1))
        except FileNotFoundError:
            if not cache.exists() or json.loads(cache.read_text()).get("config_hash") != h["config_hash"]:
                raise
            rate = json.loads(cache.read_text())["rate"]
    as_of = start if pd.isna(last_bar) or last_bar < start else last_bar.normalize()
    return {"id": h["id"], "setup": cfg["id"], "start": str(start.date()), "group": h["group"], "timeframe": tf, "unit": h["unit"],
            "config_hash": got, "caveat": h.get("caveat"), "universe": h.get("universe"),
            "trades": None if rot or not len(t) else t.assign(net_r=t["net_r_shares"])[["symbol", "signal_time", "exit_time", "net_r", "gross_r"]],
            "unit_expectancy": "% a week vs QQQ" if rot else "R (shares costs)",
            "expectancy_so_far": float(r.mean()) if len(r) else None,
            "data_through": None if pd.isna(last_bar) else str(last_bar),
            "dev_rate": rate, "progress": progress(int(len(r)), trig, rate["per_day"], as_of)}


def run_forward(store=None, prereg_path: Path | None = None, runs: Path | None = None,
                out_md: Path | None = None, extra: list | None = None, alt=None) -> list:
    """extra: further pre-registration files (the CLI passes validation/forward_events.json)."""
    store = store or BarStore()
    prereg = load_prereg(prereg_path)
    rows = []
    for pr in [prereg] + [load_prereg(p) for p in (extra or []) if Path(p).exists()]:
        if pr.get("runner") == "confluence":
            from .forward_confluence import rows as confluence_rows
            rows += confluence_rows(pr, store)
            continue
        start = forward_start(pr)
        rows += [evaluate(h, store, start, pr, runs, alt) for h in pr["hypotheses"]]
    from .judge import JUDGED, apply
    apply(rows, out_md.with_name("forward_judged.json") if out_md else JUDGED)
    (out_md or OUT_MD).write_text(render(rows, prereg))
    return rows


def _fmt_e(row) -> str:
    e = row["expectancy_so_far"]
    if e is None:
        return "none yet"
    return f"{e:+.2f}%/wk" if row["unit"] == "weeks" else f"{e:+.3f}R"


def render(rows: list, prereg: dict) -> str:
    start = prereg["evaluation_data"]["start_utc"][:10]
    out = ["# Forward test (Part B)", "",
           f"Run {time.strftime('%Y-%m-%d %H:%M')}. Pre-registration: `validation/forward.json` (written 2026-11-05, before "
           f"this code) and, for the event setups, `validation/forward_events.json`. Criteria: `validation/criteria.json`. "
           f"Counted: closed trades signalled on or after each row's start date (UTC) only.",
           "", "**It is too early to judge any of these" + (" except the ones under Judged" if any(r.get("judged") for r in rows) else "") + ". Each hypothesis is judged once, when it reaches its trigger "
           "(100 trades, or 100 weeks for the rotation); until then the numbers below are progress, not evidence, "
           "and the answer for every setup stays \"no trade\" (see VALIDATION.md).**", "",
           "| Hypothesis | Market | TF | From | So far | Net expectancy so far (progress only) | Data through | "
           "Dev rate (window) | Est. date to trigger |",
           "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        p, d = r["progress"], r["dev_rate"]
        rate = (f"{d['per_day'] * 30:.1f} {r['unit']}/30 days ({d['n']} in {d['from']} to {d['to']})"
                if d["per_day"] else "no development trades")
        out.append(f"| {r['id'] if r.get('universe') else r['setup']} | {r['group']} | {r['timeframe']} | {r.get('start', start)} | {p['n']} of {p['trigger']} {r['unit']} | {_fmt_e(r)} | "
                   f"{(r['data_through'] or 'no bars')[:16]} | {rate} | {p['eta'] or 'unknown'} |")
    judged = [r for r in rows if r.get("judged")]
    if judged:
        out += ["", "## Judged", "", "Each was judged once, on the first 100 trades to close, and the result is frozen (`backtests/forward_judged.json`). "
                "Rejected = lost money after costs. Watch = made money, but it could be luck. Neither may be traded.", "",
                "| Hypothesis | Verdict | Trades | Signal days | Dates | Won | Average after costs | 95% range | Costs doubled |", "|---|---|---|---|---|---|---|---|---|"]
        f = lambda x: "n/a" if x is None else f"{x:+.3f}R"
        for r in judged:
            j = r["judged"]
            out.append(f"| {r['id']} | **{j['verdict']}** | {j['trades']} | {j['signal_days']} | {j['from']} to {j['to']} | {j['won_pct']}% | {f(j['avg_r'])} | "
                       f"{f(j['ci95'][0])} to {f(j['ci95'][1])} | {f(j['avg_r_costs_doubled'])} |")
        out += ["", "Stops close sooner than winners, so the first 100 trades to close lean towards losers; the rule was fixed before the data and is kept."]
    out += ["", "## Notes", "",
            "- Net expectancy uses the shares cost profile in `data/costs.csv`; every row there is `confirmed=false`, "
            "so costs are estimates.",
            "- Estimated dates divide the trades still needed by the setup's trades per calendar day over the last "
            "5 years of development data (all of it for orb_1h, which has about 2 years). They are planning estimates, "
            "not forecasts, and the stock rate depends on how often the market is in the setup's regime.",
            "- QQQ is a labelled proxy for the Trading 212 US Tech 100 CFD. Stock results use today's Nasdaq-100 list "
            "(survivorship bias) and are capped at Watch by the criteria.",
            "- Bars before the start (including the Prompt 5 holdout window) are loaded only to warm up indicators. "
            "The holdout is not claimed and no result from it is used.",
            "- futures_v2 / v3 / v4c / v4g run the same rules on index futures, GER40, metals, energy and agricultural futures (`validation/forward_futures.json`), with Yahoo 1h bars fetched at run time: run it with a network connection.",
            "- email_v4c and email_v4g test two v4 variants (`validation/forward_confluence_v4.json`) that the in-sample split-half study did not accept; they are not emailed.",
            "- email_v3 tests the email check used from 10 Nov 2026 (`validation/forward_confluence_v3.json`): liquidity, 4H bias, structure, IFVG/FVG/OB, same-day target, direction signals; without the Edge Analyst scan filter the emails add. QQQ and stocks only.",
            "- email_ordered_v2 tests the ordered check the emails use from 10 Nov 2026 (`validation/forward_confluence_v2.json`): volume, 4H sweep, structure + zone, targets, confirmations. It covers QQQ and the stocks in the bar store only, not the indices and commodities the emails also send.",
            "- email_confluence rows test the emails' six checks at 6 of 6 and at 4 of 6 (`validation/forward_confluence.json`), on both sides, without the scan's bias filter. Pooled with stocks, so capped at Watch.",
            "- Re-run: `python -m quantscreen.data update` then `python -m quantscreen.bt forward`.", ""]
    return "\n".join(out)
