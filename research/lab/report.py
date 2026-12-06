"""python -m research.lab.report [results/lab/<run>]

Writes report.html (self-contained, readable on a phone) into the lab run's folder and the site's copy backtests/research/lab.json
(leaderboard + what was carried over from earlier tests). Reads only that run's files."""
from __future__ import annotations

import html
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / "backtests" / "research" / "lab.json"
COL = {"VALIDATED": "#1a7f37", "PROMISING": "#9a6700", "INSUFFICIENT SAMPLE": "#57606a", "REJECTED": "#cf222e"}


def r3(v, sign=True):
    return "" if v is None else (f"{v:+.3f}" if sign else f"{v:.3f}")


def ci(c):
    return "" if not c or c[0] is None else f"{c[0]:+.2f} to {c[1]:+.2f}"


NOT_RUN = {2: [  # PREREG2.md: what batch 2 could not test, and why
    ("69 / 70 / 73", "News shock, headline sentiment, analyst changes", "INSUFFICIENT HISTORY",
     "Alpaca's news history starts 29 Apr 2026: forward-collect only"),
    ("78", "Earnings surprise", "NOT TESTABLE", "no free history of analyst estimates"),
    ("77", "Index inclusion", "NOT RUN", "no free point-in-time announcement dates"),
    ("80", "Short interest", "NOT RUN", "FINRA daily short volume (#68) is the usable daily series"),
    ("81", "13F confluence", "NOT RUN", "quarterly and filed 45 days late: a slow background filter only"),
    ("82", "Valuation filter", "NOT RUN", "no point-in-time market cap and sector set yet"),
    ("91-94", "Options (gamma, put/call, skew, unusual activity)", "COLLECTING",
     "daily snapshots from 7 Dec 2026 (research/lab/options.py); tested after 12 months under a new pre-registration"),
]}


def latest() -> Path:
    runs = sorted(p for p in (ROOT / "results" / "lab").iterdir() if (p / "meta.json").exists())
    return runs[-1]


def curve_svg(t: pd.DataFrame, w=520, h=120) -> str:
    """Cumulative R: in-sample grey, out-of-sample coloured, with a zero line."""
    t = t.sort_values("exit_time")
    y = np.cumsum(t["net_r"].to_numpy(float))
    if len(y) < 2:
        return ""
    lo, hi = min(0.0, y.min()), max(0.0, y.max())
    sx = lambda k: 4 + (w - 8) * k / (len(y) - 1)  # noqa: E731
    sy = lambda v: 4 + (h - 8) * (hi - v) / ((hi - lo) or 1)  # noqa: E731
    oos = (t["sample"] == "oos").to_numpy()
    k0 = int(np.argmax(oos)) if oos.any() else len(y)
    def pts(a, b):  # at most ~400 points a line, ends kept
        ks = np.unique(np.r_[np.linspace(a, b - 1, min(b - a, 400)).astype(int), b - 1]) if b > a else []
        return " ".join(f"{sx(k):.1f},{sy(y[k]):.1f}" for k in ks)
    shade = f'<rect x="{sx(k0):.1f}" y="0" width="{w - sx(k0):.1f}" height="{h}" fill="#0969da" opacity="0.06"/>' if k0 < len(y) else ""
    return (f'<svg viewBox="0 0 {w} {h}" width="100%" role="img" aria-label="cumulative R">{shade}'
            f'<line x1="0" x2="{w}" y1="{sy(0):.1f}" y2="{sy(0):.1f}" stroke="#d0d7de"/>'
            f'<polyline fill="none" stroke="#8c959f" stroke-width="1.5" points="{pts(0, min(k0 + 1, len(y)))}"/>'
            f'<polyline fill="none" stroke="#0969da" stroke-width="1.5" points="{pts(max(k0, 0), len(y))}"/></svg>')


def years_svg(by_year: dict, w=520, h=70) -> str:
    if not by_year:
        return ""
    ks = sorted(by_year, key=int)
    v = np.array([by_year[k] for k in ks], float)
    m = max(abs(v).max(), 0.05)
    bw = (w - 8) / len(v)
    bars = "".join(f'<rect x="{4 + k * bw:.1f}" y="{(h / 2 - max(x, 0) / m * (h / 2 - 4)):.1f}" width="{max(bw - 1, 1):.1f}" '
                   f'height="{abs(x) / m * (h / 2 - 4):.1f}" fill="{"#1a7f37" if x > 0 else "#cf222e"}"><title>{k}: {x:+.3f}R</title></rect>'
                   for k, x in enumerate(v))
    return f'<svg viewBox="0 0 {w} {h}" width="100%" role="img" aria-label="average R by year">{bars}<line x1="0" x2="{w}" y1="{h / 2}" y2="{h / 2}" stroke="#d0d7de"/></svg>'


def main(run: Path | None = None) -> Path:
    run = run or latest()
    meta = json.loads((run / "meta.json").read_text())
    rows = meta["results"]
    trades = pd.read_csv(run / "chosen_trades.csv.gz", parse_dates=["signal_time", "exit_time"]) if (run / "chosen_trades.csv.gz").exists() else pd.DataFrame()
    carried = pd.read_csv(Path(__file__).with_name("carried.csv"))
    counts = meta["counts"]
    batch = int(meta.get("batch", 1))
    prereg = meta.get("prereg", "research/lab/PREREG.md")
    e = html.escape
    lead = (f"Batch {batch}: {meta['strategies']} new strategies, {meta['trials']} variants, judged on the ten fixed criteria "
            f"(research/lab/criteria.json). Validated: {counts.get('VALIDATED', 0)}. Promising: {counts.get('PROMISING', 0)}. "
            f"Too few trades: {counts.get('INSUFFICIENT SAMPLE', 0)}. Rejected: {counts.get('REJECTED', 0)}. "
            + (f"{len(carried)} more ideas from the brief were tested before and are carried over below, not re-run." if batch == 1 else
             f"Corrections count every variant the lab has tried ({meta['trials']}, batches 1-{batch})."))
    tr = []
    for x in rows:
        tr.append(f"<tr><td>{e(x['strategy'])}</td><td>{e(x['name'])}<div class=m>{e(x['tf'])} · {e(x.get('markets', ''))}</div></td>"
                  f"<td style='color:{COL[x['status']]}'><b>{e(x['status'])}</b></td><td>{x.get('oos_trades', '')}</td>"
                  f"<td>{r3(x.get('oos_avg_r'))}</td>"
                  f"<td>{ci(x.get('oos_ci95'))}</td>"
                  f"<td>{x.get('oos_win_pct', '') or ''}</td><td>{x.get('oos_pf', '') or ''}</td></tr>")
    secs = []
    for x in rows:
        if "checks" not in x:
            secs.append(f"<section><h3>{e(x['strategy'])} {e(x['name'])}</h3><p class=m>{e(x.get('why', ''))}</p></section>")
            continue
        t = trades[trades["strategy"] == x["strategy"]] if len(trades) else pd.DataFrame()
        ok = "".join(f"<li class={'y' if v else 'n'}>{e(k.split('_', 1)[1])}</li>" for k, v in x["checks"].items())
        reg = ", ".join(f"{k}: {v['avg_r']:+.3f}R ({v['trades']})" for k, v in (x.get("regime") or {}).items())
        secs.append(
            f"<section><h3>{e(x['strategy'])} {e(x['name'])} <span style='color:{COL[x['status']]}'>{e(x['status'])}</span></h3>"
            f"<p class=m>Variant picked in-sample: <code>{e(x['variant'])}</code> ({x['is_trades']} in-sample trades, {x['is_avg_r']:+.3f}R). "
            f"Out-of-sample from {e(x['oos_from'])}: {x['oos_trades']} trades, {x['oos_avg_r']:+.3f}R after costs "
            f"({x['oos_avg_r_gross']:+.3f}R before), {x['oos_trades_per_month']} a month, median hold {x['oos_hold_hours_median']} h, "
            f"{x['oos_overnight_pct']}% overnight. Costs x2: {x['oos_avg_r_x2']:+.3f}R. Walk-forward: {x['walk_trades']} trades "
            f"{r3(x['walk_avg_r'])}R. Deflated Sharpe {x['dsr']}. Neighbours {e(x['neighbours'])}. "
            f"Years positive {e(x['years_positive'])}.{' Retail delay (one bar later): ' + format(x['oos_delay1_avg_r'], '+.3f') + 'R.' if x.get('oos_delay1_avg_r') is not None else ''}"
            f"{' As Invest shares: ' + format(x['oos_avg_r_shares'], '+.3f') + 'R.' if x.get('oos_avg_r_shares') is not None else ''}</p>"
            f"{curve_svg(t) if len(t) else ''}<div class=m>Cumulative R: grey in-sample, blue out-of-sample.</div>"
            f"{years_svg(x.get('by_year') or {})}<div class=m>Average R by year.</div>"
            f"<ul class=ck>{ok}</ul><p class=m>{e(x.get('why') or 'passes every check')}</p>"
            f"{'<p class=m>Regimes (out-of-sample): ' + e(reg) + '</p>' if reg else ''}</section>")
    car = "".join(f"<tr><td>{e(str(r.catalogue))}</td><td>{e(r['name'])}</td><td>{e(r.verdict)}</td><td>{e(r.result)}<div class=m>{e(r.source)}</div></td></tr>"
                  for _, r in carried.iterrows())
    nr = ""
    if NOT_RUN.get(batch):
        nr = ("<h2>Not run in this batch, and why</h2><div class=wrap><table><tr><th>#</th><th>Idea</th><th>Status</th><th>Why</th></tr>"
              + "".join(f"<tr><td>{e(a)}</td><td>{e(b)}</td><td>{e(c)}</td><td>{e(d)}</td></tr>" for a, b, c, d in NOT_RUN[batch])
              + "</table></div>")
    doc = f"""<!doctype html><html lang=en><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>Backtest lab, batch {batch}</title><style>
body{{font:15px/1.45 -apple-system,system-ui,sans-serif;margin:0 auto;max-width:860px;padding:14px;color:#1f2328}}
table{{border-collapse:collapse;width:100%;font-size:13px}}td,th{{border-bottom:1px solid #d8dee4;padding:5px 4px;text-align:left;vertical-align:top}}
.m{{color:#57606a;font-size:12.5px}}section{{border-top:1px solid #d8dee4;padding:8px 0}}h3{{margin:6px 0;font-size:16px}}
.ck{{display:flex;flex-wrap:wrap;gap:4px;padding:0;list-style:none;font-size:12px}}.ck li{{padding:1px 6px;border-radius:9px}}
.y{{background:#dafbe1}}.n{{background:#ffebe9}}.wrap{{overflow-x:auto}}</style></head><body>
<h1>Backtest lab, batch {batch}</h1><p>{e(lead)}</p>
<p class=m>Run {e(run.name)} (commit {e(meta['commit'])}), written {e(meta['written'])}. Rules fixed before the run in {e(prereg)}.
Costs: Trading 212 CFD spreads + overnight financing (research/harness/costs.py). Intraday markets are ETF proxies (QQQ for US Tech 100,
GLD gold, USO oil...). Stock results use today's Nasdaq-100 members (survivorship-biased, optimistic). Past results are not a forecast;
nothing here is a trade call: the answer stays "no trade" for anything not VALIDATED.</p>
<div class=wrap><table><tr><th>ID</th><th>Strategy</th><th>Status</th><th>OOS trades</th><th>Avg R</th><th>95% interval</th><th>Won %</th><th>PF</th></tr>{''.join(tr)}</table></div>
<h2>Each strategy</h2>{''.join(secs)}
{nr}
<h2>Tested before (carried over, not re-run)</h2><div class=wrap><table><tr><th>#</th><th>Idea</th><th>Verdict</th><th>Result and source</th></tr>{car}</table></div>
</body></html>"""
    (run / "report.html").write_text(doc)
    keep = ("strategy", "catalogue", "name", "tf", "markets", "status", "why", "variant", "oos_from", "oos_trades", "oos_avg_r", "oos_avg_r_gross",
            "oos_ci95", "oos_win_pct", "oos_pf", "oos_avg_r_x2", "oos_avg_r_shares", "walk_avg_r", "dsr", "years_positive", "neighbours",
            "oos_trades_per_month", "oos_hold_hours_median", "oos_overnight_pct", "is_trades", "is_avg_r")
    old = json.loads(SITE.read_text()) if SITE.exists() else {}
    batches = {int(b["batch"]): b for b in old.get("batches", [])}
    if old.get("rows") and not old.get("batches"):  # the batch-1-only layout written before batch 2
        batches[1] = {"batch": 1, "run": old["run"], "commit": old["commit"], "written": old["written"], "trials": old["trials"],
                      "counts": old["counts"], "summary": old["summary"], "rows": old["rows"]}
    batches[batch] = {"batch": batch, "run": run.name, "commit": meta["commit"], "written": meta["written"], "trials": meta["trials"],
                      "counts": counts, "summary": lead, "rows": [{"batch": batch, **{k: x.get(k) for k in keep}} for x in rows],
                      "not_run": [dict(zip(("catalogue", "name", "status", "why"), r)) for r in NOT_RUN.get(batch, [])]}
    bl = [batches[k] for k in sorted(batches)]
    tot = {}
    for b in bl:
        for k, n in b["counts"].items():
            tot[k] = tot.get(k, 0) + n
    order = {"VALIDATED": 0, "PROMISING": 1, "INSUFFICIENT SAMPLE": 2, "REJECTED": 3}
    allrows = sorted([dict(r, batch=r.get("batch", b["batch"])) for b in bl for r in b["rows"]],
                     key=lambda r: (order.get(r["status"], 9), -(r.get("oos_avg_r") or -9)))
    summary = (f"{sum(len(b['rows']) for b in bl)} new strategies in {len(bl)} batches, {bl[-1]['trials']} variants in all. "
               f"Validated: {tot.get('VALIDATED', 0)}. Promising: {tot.get('PROMISING', 0)}. Too few trades: {tot.get('INSUFFICIENT SAMPLE', 0)}. "
               f"Rejected: {tot.get('REJECTED', 0)}.")
    SITE.write_text(json.dumps({"run": " + ".join(b["run"] for b in bl), "commit": meta["commit"], "written": meta["written"],
                                "trials": bl[-1]["trials"], "counts": tot, "summary": summary, "rows": allrows, "batches": bl,
                                "not_run": [r for b in bl for r in b.get("not_run", [])], "carried": carried.to_dict("records"),
                                "note": "In-sample picks judged out-of-sample on ten fixed criteria. Nothing VALIDATED means no trade call. "
                                        "PROMISING strategies are paper-traded only (short-term trial)."}, indent=1, default=str))
    return run / "report.html"


if __name__ == "__main__":
    print(main(Path(sys.argv[1]) if len(sys.argv) > 1 else None))
