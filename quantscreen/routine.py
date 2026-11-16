"""The trading routine (Prompts 7 and 9): plain scripts that give the same answer every run.
Scheduled Claude sessions only run these and explain the output; they never change rules or numbers.

  python -m quantscreen.routine post_close   update data, settle the journal, forward progress, today's summary
  python -m quantscreen.routine premarket    'no trade' status, near-misses close to triggering, earnings risk
  python -m quantscreen.routine weekly       the numbers for the weekly review (Prompt 9)

Reports go to reports/ (gitignored: they're personal)."""
from __future__ import annotations

import json
import sys
import time
import warnings
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
MIN_JUDGE = 30  # below this a group is too small to call Keep / Reduce / Pause on its numbers


def _ny() -> pd.Timestamp:
    return pd.Timestamp.now(tz="America/New_York")


def _write(name: str, text: str) -> Path:
    REPORTS.mkdir(exist_ok=True)
    p = REPORTS / name
    p.write_text(text)
    return p


def _forward_lines() -> list:
    from .bt.forward import EXTRA_PREREGS, run_forward
    rows = run_forward(extra=EXTRA_PREREGS)
    out = ["| Hypothesis | So far | Expectancy so far (progress only) | Est. trigger |", "|---|---|---|---|"]
    for r in rows:
        p = r["progress"]
        e, unit = r["expectancy_so_far"], r["unit_expectancy"]
        so_far = "none yet" if e is None else f"{e:+.3f} {unit}"
        out.append(f"| {r['setup']} ({r['group']}) | {p.get('n', 0)} of {p.get('trigger')} | {so_far} | {p.get('eta') or '–'} |")
    return out


def post_close() -> Path:
    from .data.__main__ import main as data_main
    from .journal import Journal
    from .journal.settle import settle_open
    from .bt.scanner import scan
    t0 = _ny()
    L = [f"# Post-close run, {t0:%a %d %b %Y %H:%M} New York", ""]
    try:
        rc = data_main(["update", "--provider", "yahoo"])
        L.append(f"- Data update: {'ok' if rc == 0 else 'finished with some symbols failing (see DATA_QUALITY.md)'}.")
    except Exception as e:
        L.append(f"- Data update FAILED: {e}. Results below may be stale.")
    j = Journal()
    s = settle_open(j)
    since = int(time.time()) - 26 * 3600
    done = j.plans(f"status='settled' AND settled_utc>={since}", limit=500)
    L += [f"- Journal: settled {s['settled']} plans, {s['still_open']} still open, {s['failed']} couldn't be checked.", ""]
    trig = [p for p in done if p.get("triggered") == 1]
    if trig:
        L += ["## Settled today", "", "| Market | Setup | Side | Exit | Realised R | You |", "|---|---|---|---|---|---|"]
        for p in trig:
            you = "off-system" if p["off_system"] else "took it" if p["taken"] else "skipped"
            L.append(f"| {p['market']} | {p['setup_id']} | {p['direction']} | {p['exit_reason']} | {p['realised_r']:+.2f} | {you} |")
        L.append("")
    nt = len([p for p in done if p.get("exit_reason") == "not_triggered"])
    if nt:
        L += [f"{nt} plans expired without triggering.", ""]
    try:
        sc = scan(journal_log=_log_forward)
        L += [f"## Setups: {sc['verdict']}", ""]
        for n in sc["near_misses"]:
            sig = n.get("signals") or []
            L.append(f"- {n['setup']} ({n['market']}, Watch, not approved): "
                     + (f"signals on today's close: {', '.join(sig)} (logged as paper plans)" if sig else "no signal today"))
        L.append("")
    except Exception as e:
        L += [f"Setups scan failed: {e}", ""]
    L += ["## Forward test", ""] + _forward_lines() + ["", "Progress only, not evidence, until each hypothesis reaches its trigger."]
    return _write(f"post_close_{t0:%Y-%m-%d}.md", "\n".join(L) + "\n")


def _log_forward(item, st, cfg):
    from quantscreen import journal
    from quantscreen.journal.log import log_plan
    log_plan(journal.Journal(), source="forward", setup_id=f"forward.{item['setup']}", market=st["symbol"],
             direction="long", entry_type="market", entry=st["entry_ref"], stop=st["stop"], tp1=st["tp1"],
             tp2=st.get("tp2"), settle_tf="1d", max_hold_bars=cfg["exit"]["max_bars"], trigger_window_bars=1,
             timeframe="1D", horizon=item["setup"], verdict="Watch (not approved): paper only",
             snapshot={"needs": st["needs"], "checks": st.get("checks"), "bar": st.get("bar")}, price=st["close"])


def premarket() -> Path:
    from .bt.scanner import scan
    t0 = _ny()
    sc = scan()
    L = [f"# Pre-market brief, {t0:%a %d %b %Y %H:%M} New York", "",
         f"**{sc['verdict']}.** No setup has passed validation ({sc['validated_at']}), so the system's answer is no trade. "
         "Anything below is a near-miss to watch or paper-trade, not a recommendation.", "",
         f"Data: completed daily bars to {sc.get('data_as_of')}.", ""]
    for n in sc["near_misses"]:
        L.append(f"## {n['setup']} ({n['market']}): Watch, not approved")
        if n.get("state"):
            L.append(f"This week's basket: {', '.join(n['state']['basket'])}." +
                     (f" Really one bet: {'; '.join(' + '.join(g) for g in n['clusters'])}." if n.get("clusters") else ""))
        for c in (n.get("candidates") or [])[:5]:
            chk = "; ".join(x["text"] for x in c.get("checks") or [])
            L.append(f"- **{c['symbol']}**: {c['needs']}" + (f" (stop {c['stop']:.2f}, T1 {c['tp1']:.2f})" if c["signal"] else "")
                     + (f". Risk: {chk}" if chk else ""))
        L.append("")
    L += ["## No-trade conditions today", "",
          "- Every setup: not approved, so no real-money trade.",
          "- Any name with earnings inside its holding window, or flagged as really one bet with another pick, is skipped even on paper.",
          "- Major US releases (CPI, jobs report, FOMC) and the first 15 minutes after the open: no new intraday entries."]
    return _write(f"premarket_{t0:%Y-%m-%d}.md", "\n".join(L) + "\n")


def _verdict(n: int, e, ci) -> str:
    """Keep / Reduce / Pause from the numbers only. Never changes a rule."""
    if n < MIN_JUDGE or e is None:
        return f"Keep watching (too few: {n} < {MIN_JUDGE})"
    if ci and e < ci[0]:
        return "Pause: below its validated range"
    if ci and e < (ci[0] + ci[1]) / 2:
        return "Reduce: in the lower half of its validated range"
    return "Keep: inside its validated range"


def weekly() -> Path:
    from .bt.forward import EXTRA_PREREGS, run_forward
    from .journal import Journal
    from .journal.stats import report, summarise, trade_report
    t0 = _ny()
    ho = json.loads((ROOT / "backtests" / "validation" / "holdout.json").read_text())
    rows = run_forward(extra=EXTRA_PREREGS)
    j = Journal()
    plans = j.plans(limit=100000)
    week_ago = int(time.time()) - 7 * 86400
    rep, rep_week = report(plans), report([p for p in plans if (p.get("exit_utc") or 0) >= week_ago])
    tr = trade_report(j.trades(100000))
    L = [f"# Weekly review data, week to {t0:%a %d %b %Y}", "",
         "Numbers computed by code from the journal and the forward test. The review may explain them and recommend Keep / "
         "Reduce / Pause; it may not change any rule or parameter (a change is a new hypothesis for Prompts 4 and 5).", "",
         "## Forward hypotheses vs their validated range", "",
         "| Hypothesis | So far | Expectancy so far | Validated holdout 95% range | Recommendation |", "|---|---|---|---|---|"]
    for r in rows:
        g = (ho.get(r["setup"], {}).get("groups") or {}).get(r["group"], {})
        ci = g.get("ci")
        e = r["expectancy_so_far"]
        scale = 100 if r["setup"] == "weekly_momentum_rotation" else 1
        ci_s = f"{ci[0] * scale:+.3f} to {ci[1] * scale:+.3f}" if ci else "–"
        rec = _verdict(r["progress"].get("n", 0), e, [x * scale for x in ci] if ci else None)
        L.append(f"| {r['setup']} ({r['group']}) | {r['progress'].get('n', 0)} | {'–' if e is None else f'{e:+.3f}'} {r['unit_expectancy']} | {ci_s} | {rec} |")
    o, ow = rep.get("overall", {}), rep_week.get("overall", {})
    L += ["", "## Journal", "",
          f"- This week: {ow.get('n', 0)} settled trades" + (f", expectancy {ow['expectancy']:+.3f}R, win rate {ow['win_rate']:.0f}%" if ow.get("n") else "") + ".",
          f"- All time: {o.get('n', 0)} settled" + (f", expectancy {o['expectancy']:+.3f}R (95% not computed under {MIN_JUDGE})" if o.get("n") else "") + f"; counts {rep.get('counts')}."]
    tk = {x["key"]: x for x in (rep.get("groups") or {}).get("taken", [])}
    for k in ("taken", "skipped", "off-system"):
        if k in tk:
            L.append(f"- {k}: {tk[k]['n']} trades, expectancy {tk[k]['expectancy']:+.3f}R, longest losing run {tk[k]['longest_losing_streak']}.")
    off = [p for p in plans if p.get("off_system")]
    L.append(f"- Rule breaks: {len(off)} off-system trades logged" + (" (they're kept apart from the setups' numbers)." if off else "."))
    if tr.get("n"):
        ws = tr.get("with_stop") or {}
        L.append(f"- Real trades (imported / by hand): {tr['n']}, P&L {tr['pnl']}" + (f", {ws['n']} with a stop: {ws['expectancy']:+.3f}R" if ws.get("n") else "") + ".")
    else:
        L.append("- Real trades: none recorded yet, so slippage against the cost assumptions can't be measured.")
    return _write(f"weekly_{t0:%Y-%m-%d}.md", "\n".join(L) + "\n")


def main(argv=None) -> int:
    warnings.simplefilter("ignore")
    sys.path.insert(0, str(ROOT))
    step = (argv or sys.argv[1:] or [""])[0]
    fn = {"post_close": post_close, "premarket": premarket, "weekly": weekly}.get(step)
    if not fn:
        print(__doc__)
        return 2
    p = fn()
    print(p.read_text())
    print(f"(saved to {p})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
