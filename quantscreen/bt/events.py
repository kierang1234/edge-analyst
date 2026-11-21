"""Event setups (setups/events/*.json): enter after a public filing or award, never before it.

- An event's public date comes from the feed (Form 4 / PTR filing date, contract public date) plus the
  setup's lag_days. The signal bar is the last daily bar dated on or before that date; the market order
  fills at the NEXT bar's open, which is always after the item was public.
- The trade date of an insider or congress trade is never used (it is up to 2 / 45 days before anyone
  could know about it).
- Development data only (split.load_dev); events dated after the last development bar are dropped.
- Same engine, costs, random-entry baseline and registry as the price setups.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from ..altdata.store import AltStore
from ..data.store import BarStore
from .baselines import buy_and_hold, percentile, random_entries
from .engine import run_orders
from .rules import atr
from .run import dev_data, load_config, save, summarise_trades

ROOT = Path(__file__).resolve().parents[2]
SETUPS = ROOT / "setups" / "events"
OUT_MD = ROOT / "EVENTS.md"


# ---------------------------------------------------------------- events
def event_dates(cfg: dict, alt: AltStore) -> pd.DataFrame:
    """symbol, public_date (Timestamp, date) for the setup's filtered events, one row per symbol and date."""
    e = cfg["entry"]
    f = e.get("filter", {})
    src = e["source"]
    df = alt.load(src)
    if df.empty:
        return pd.DataFrame(columns=["symbol", "public_date"])
    if src == "insider":
        df = df[df["code"] == f.get("code", "P")]
        if f.get("relationship_any"):
            rel = df["relationship"].fillna("")
            df = df[np.logical_or.reduce([rel.str.contains(x) for x in f["relationship_any"]])]
        if f.get("min_value"):
            df = df[pd.to_numeric(df["value"], errors="coerce") >= f["min_value"]]
    elif src == "congress":
        df = df.rename(columns={"ticker": "symbol"})
        df = df[df["type"].isin(f.get("type", ["purchase"]))]
        if "asset_type_any" in f:
            df = df[df["asset_type"].fillna("").isin(f["asset_type_any"])]
        if f.get("member_contains"):
            df = df[df["member"].str.contains(f["member_contains"], case=False, na=False)]
        if f.get("min_amount_low"):
            df = df[pd.to_numeric(df["amount_low"], errors="coerce") >= f["min_amount_low"]]
    elif src == "contracts":
        df = df[pd.to_numeric(df["amount"], errors="coerce") >= f.get("min_amount", 0)]
    else:
        raise ValueError(f"unknown event source {src}")
    d = pd.to_datetime(df[e["public_date"]], errors="coerce") + pd.Timedelta(days=e.get("lag_days", 0))
    out = pd.DataFrame({"symbol": df["symbol"].to_numpy(), "public_date": d.dt.normalize().to_numpy()}).dropna()
    return out.drop_duplicates().sort_values(["public_date", "symbol"]).reset_index(drop=True)


def orders_from_events(df: pd.DataFrame, dates, cfg: dict) -> list:
    """Market orders signalled on the last bar dated on or before each public date (fill: next open)."""
    if df.empty:
        return []
    bar_days = pd.DatetimeIndex(df.index.tz_convert(None) if df.index.tz is not None else df.index).normalize()
    a = atr(df)
    seen, out = set(), []
    side = -1 if cfg.get("direction") == "short" else 1  # every setup before congress_sell_follow is long
    for d in pd.DatetimeIndex(pd.to_datetime(list(dates))).normalize():
        if d > bar_days[-1] or d < bar_days[0]:
            continue  # after the data (or the development cut), or before it
        i = int(bar_days.searchsorted(d, side="right")) - 1
        if i < 0 or i in seen or np.isnan(a[i]):
            continue
        assert bar_days[i] <= d  # the signal bar never comes after the event became public... and the fill is i + 1
        seen.add(i)
        out.append({"i": i, "side": side, "type": "market", "stop_dist": cfg["stop"]["atr_mult"] * a[i], "valid_until": i + 1,
                    "exit_by": None, "max_bars": cfg["exit"]["max_bars"], "atr": float(a[i])})
    return out


def event_trades(cfg: dict, data: dict, ev: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for sym, df in data.items():
        dates = ev.loc[ev["symbol"] == sym, "public_date"]
        if len(dates):
            rows += run_orders(df, orders_from_events(df, dates, cfg), cfg["targets"], sym, cfg["id"], tuple(cfg["costs"]))
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- run
def run_event_setup(cfg: dict, store: BarStore | None = None, alt: AltStore | None = None, reps: int = 200) -> dict:
    store, alt = store or BarStore(), alt or AltStore()
    ev = event_dates(cfg, alt)
    data = dev_data(cfg, store)
    t = event_trades(cfg, data, ev)
    res = summarise_trades(cfg, t, data, store)
    last_dev = max((df.index[-1] for df in data.values()), default=None)
    in_dev = ev[ev["public_date"] <= (last_dev.tz_convert(None) if last_dev is not None else pd.Timestamp.min)]
    res["events"] = {"stored": int(len(ev)), "in_development": int(len(in_dev)),
                     "first": str(in_dev["public_date"].min().date()) if len(in_dev) else None,
                     "last": str(in_dev["public_date"].max().date()) if len(in_dev) else None}
    if not t.empty:
        # the baseline uses the same years as the events (from 60 days before the first one), not all history
        first = pd.Timestamp(res["events"]["first"], tz="UTC") - pd.Timedelta(days=60)
        span = {s: df[df.index >= first] for s, df in data.items() if (df.index >= first).sum() > 60}
        rnd = random_entries(span, cfg, t, reps)
        res["random"] = {k: v for k, v in rnd.items() if not k.endswith("_dist")}
        res["random"]["pctl_net_shares"] = percentile(t["net_r_shares"].mean(), rnd.get("net_shares_dist", []))
        hold = int(max(1, (t["exit_i"] - t["fill_i"] + 1).median()))
        bh = buy_and_hold(span, hold)
        res["buy_hold"] = {k: v for k, v in bh.items() if k != "per_symbol"}
        res["buy_hold"]["hold_bars"] = hold
    return save(cfg, res, t)


def event_setups() -> list:
    return [load_config(p) for p in sorted(SETUPS.glob("*.json"))]


def _f(x, nd=3):
    return "n/a" if x is None else f"{x:+.{nd}f}"


def render(results: list) -> str:
    out = ["# Event studies (development data, in-sample)", "",
           f"Run {time.strftime('%Y-%m-%d %H:%M')}. Setups: `setups/events/` (written and committed before this run). "
           "Data: `data/altdata.db` (see `ALTDATA.md`) and the development bars (before the holdout start in "
           "`backtests/holdout.json`). Entry at the next open after the item was public; stop 2 ATR, targets 1R / 3R, "
           "out after 20 days. Net = shares costs from `data/costs.csv` (`confirmed=false`: estimates).", "",
           "**In-sample (development) only, on today's Nasdaq-100 stocks (survivorship bias). Nothing here is Approved "
           "or a reason to trade: the answer stays \"no trade\". A setup that looks good here needs the forward test.**", "",
           "| Setup | Events in dev | Event dates | Trades | Win rate | Net expectancy | Random entries, same years | "
           "Percentile vs random | Buy and hold, same hold |", "|---|---|---|---|---|---|---|---|---|"]
    for r in results:
        ev = r.get("events", {})
        ns = r.get("net_shares") or {}
        rnd = r.get("random") or {}
        bh = r.get("buy_hold") or {}
        bh_txt = (f"{bh['median_avg_hold_pct']:+.2f}% median stock, any {bh.get('hold_bars')}-bar hold"
                  if bh.get("median_avg_hold_pct") is not None else "n/a")
        out.append(f"| {r['setup']} | {ev.get('in_development', 0)} | {ev.get('first') or '-'} to {ev.get('last') or '-'} | "
                   f"{r.get('trades', 0)} | {ns.get('win_rate', 'n/a')}{'%' if ns.get('win_rate') is not None else ''} | "
                   f"{_f(ns.get('expectancy'))}R | {_f(rnd.get('net_shares_mean'))}R | {rnd.get('pctl_net_shares', 'n/a')} | {bh_txt} |")
    out += ["", "## How to read it", "",
            "- Under 30 trades is too few to judge anything; under 100 fails the Approved sample rule in "
            "`validation/criteria.json` regardless of the result.",
            "- \"Percentile vs random\" is where the setup's mean net R falls among random entries on the same stocks and "
            "years with the same exits. Mega-cap stocks rose a lot in these years, so random long entries are a high bar "
            "to clear and also a reminder that a positive number alone means little.",
            "- Congress data starts in 2013 (electronic House filings) and the development data ends in July 2018, so the "
            "congress and Pelosi samples are short. Insider purchases by mega-cap executives are rare.",
            "- Contract public dates are an assumption (action date + 90 days for Defense, + 5 otherwise): "
            "USAspending does not say when each action was published.",
            "- Every run is logged in `backtests/registry.csv` and counts as a trial for the Deflated Sharpe. The first run "
            "(2026-11-06 21:20) used a House-PDF parser that missed most 2014-2018 congress lines (scrambled capitals in "
            "those PDFs); the parser was fixed and the data re-parsed, with no change to any setup, before this run.",
            "- Re-run: `python -m quantscreen.altdata update`, then `python -m quantscreen.bt events`.", ""]
    return "\n".join(out)


def run_all(store=None, alt=None, out_md: Path | None = None, reps: int = 200) -> list:
    res = [run_event_setup(cfg, store, alt, reps) for cfg in event_setups()]
    (out_md or OUT_MD).write_text(render(res))
    return res
