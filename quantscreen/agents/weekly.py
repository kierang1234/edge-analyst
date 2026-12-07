"""Phase 3: the weekly report's evidence, calculated here in code. Goose + a local Ollama model only writes the words around these
numbers (recipes/weekly_report.yaml, scripts/weekly_report.sh); `check_numbers` then flags any number in its text that isn't in the
evidence, so a made-up figure can't pass unnoticed.

evidence(end) -> dict (JSON-safe):
  week          the Monday-Friday covered (UTC), the last completed one before `today`
  paper         the live scanner's virtual trades (journal source 'paper': system plans only, never the user's own trades): logged, filled,
                not filled and closed this week; this week's closed R overall, by family and best / worst strategies; all-time overall
  agents        the AI critic's reviews this week (verdicts, gate) and quantscreen.agents.report's verdict on whether scores predict R
  tracker       the research tracker's status per promising strategy (backtests/research/live_tracker.json)
  leaders       the +R leaderboard's top 10 (quantscreen/book/plus_r.py)
The Mac can't reach the online journal (port 5432 is blocked there), so the Mac fetches this from the site's /api/agents/weekly."""
from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SITE = "https://edge-analyst.onrender.com"
MIN_N = 30
NOTE = ("Every number here was calculated by code. Virtual trades are paper only, settled from later Yahoo bars with Trading 212 cost "
        "estimates. Under 30 trades a figure is too few to judge; under 100 it is progress, not evidence. Past results are not forecasts.")


def week_of(today: dt.date | None = None) -> tuple[dt.date, dt.date]:
    """The last Monday-Friday that has fully ended before `today` (on a Saturday or Sunday: the week just gone)."""
    today = today or dt.datetime.now(dt.timezone.utc).date()
    wd = today.weekday()
    friday = today - dt.timedelta(days=wd - 4 if wd >= 5 else wd + 3)
    return friday - dt.timedelta(days=4), friday


def _ts(d: dt.date) -> int:
    return int(dt.datetime(d.year, d.month, d.day, tzinfo=dt.timezone.utc).timestamp())


def _family(setup_id: str | None) -> str:
    return (setup_id or "?").split(".")[0]


def paper_week(plans: list, start: dt.date, end: dt.date) -> dict:
    from ..journal.stats import summarise
    lo, hi = _ts(start), _ts(end + dt.timedelta(days=1))
    logged = [p for p in plans if lo <= int(p.get("created_utc") or 0) < hi]
    closed = sorted([p for p in plans if p.get("status") == "settled" and p.get("triggered") == 1 and p.get("realised_r") is not None
                     and lo <= int(p.get("exit_utc") or 0) < hi], key=lambda p: p.get("exit_utc") or 0)
    alltime = sorted([p for p in plans if p.get("status") == "settled" and p.get("triggered") == 1 and p.get("realised_r") is not None],
                     key=lambda p: p.get("exit_utc") or 0)
    by, fam = {}, {}
    for p in closed:
        by.setdefault(p.get("setup_id") or "?", []).append(float(p["realised_r"]))
        fam.setdefault(_family(p.get("setup_id")), []).append(float(p["realised_r"]))
    rows = [{"strategy": k, "trades": len(v), "total_r": round(sum(v), 2), "avg_r": round(sum(v) / len(v), 3),
             "won": sum(x > 0 for x in v)} for k, v in by.items()]
    rows.sort(key=lambda r: r["total_r"], reverse=True)
    names = {"n": "trades", "win_rate": "won_pct", "expectancy": "avg_r", "total_r": "total_r", "max_drawdown": "max_drawdown_r",
             "longest_losing_streak": "longest_losing_streak_trades"}  # units in the names: models misread bare numbers (R as %)
    pick = lambda s: {v: s.get(k) for k, v in names.items() if k in s}  # noqa: E731
    return {"logged_this_week": len(logged),
            "not_filled_this_week": sum(p.get("exit_reason") == "not_triggered" for p in logged),
            "closed_this_week": len(closed),
            "week": pick(summarise([float(p["realised_r"]) for p in closed])),
            "week_by_family": {k: pick(summarise(v)) for k, v in sorted(fam.items())},
            "week_best": rows[:5], "week_worst": [r for r in rows[::-1][:5] if r["total_r"] < 0],
            "all_time": pick(summarise([float(p["realised_r"]) for p in alltime])),
            "families_note": "live = live scanner setups, fwd = forward-test copies, res / short / cal / best / rb = research trials"}


def agents_week(df, start: dt.date, end: dt.date, cfg: dict | None = None) -> dict:
    from . import config
    from .report import summarise
    cfg = cfg or config()
    # The critic runs in GitHub Actions, whose AGENTS_* variables this server can't see: the gate status comes from the logged reviews.
    out = {"min_score": cfg["min_score"], "min_rr": cfg["min_rr"]}
    if df is None or df.empty:
        return {**out, "gate": "NO REVIEWS LOGGED: the critic is off or has no model key", "reviews_this_week": 0,
                "verdict": "No reviews yet: nothing to say about whether the scores predict results."}
    last = df.sort_values("created_utc").iloc[-1]
    out["gate"] = ("SHADOW: reviews are logged, alerts unchanged" if int(last.get("shadow") or 0) == 1
                   else "LIVE: alerts failing the gate are held back")
    lo, hi = _ts(start), _ts(end + dt.timedelta(days=1))
    w = df[(df["created_utc"] >= lo) & (df["created_utc"] < hi)]
    rep = summarise(df, cfg["min_score"], cfg["min_rr"])
    out.update({"reviews_this_week": int(len(w)), "verdicts_this_week": {str(k): int(v) for k, v in w["verdict"].value_counts().items()},
                "gate_would_pass_this_week": int((w["gate_pass"] == 1).sum()),
                "all_time": {k: rep.get(k) for k in ("reviews", "unreviewed", "settled", "filled", "not_filled", "by_verdict",
                                                     "by_score", "gate", "rank_corr", "rank_corr_ci95", "gate_difference_r", "verdict")
                             if k in rep}})  # never your_trades: the user's own results stay off the public site
    return out


def tracker(root: Path = ROOT) -> dict:
    f = root / "backtests" / "research" / "live_tracker.json"
    if not f.exists():
        return {"available": False}
    d = json.loads(f.read_text())
    keep = ("id", "name", "closed", "status", "avg_r", "total_r", "win_pct", "backtest_avg_r", "backtest_trades")
    return {"available": True, "built": d.get("built"), "rows": [{k: r.get(k) for k in keep if r.get(k) is not None} for r in d.get("rows", [])]}


def evidence(today: dt.date | None = None, journal=None, reviews=None, signals=None, leaders: list | None = None,
             root: Path = ROOT) -> dict:
    """Everything the report may say, for the week before `today`. Each part fails on its own: its error is written, never guessed."""
    start, end = week_of(today)
    ev = {"week": {"start": str(start), "end": str(end)}, "built_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M"),
          "note": NOTE}
    plans = None
    try:
        if journal is None:
            from .. import journal as J
            journal = J.Journal() if J.enabled() else None
        if journal is not None:
            from ..book.live_scan import SOURCE
            plans = journal.plans("source=?", (SOURCE,), limit=20000, light=True)
            ev["paper"] = paper_week(plans, start, end)
        else:
            ev["paper"] = {"error": "journal off"}
    except Exception as e:  # noqa: BLE001
        ev["paper"] = {"error": type(e).__name__}
    try:
        if reviews is None:
            from .store import load
            reviews = load()
        ev["agents"] = agents_week(reviews, start, end)
    except Exception as e:  # noqa: BLE001
        ev["agents"] = {"error": type(e).__name__}
    ev["tracker"] = tracker(root)
    keep = ("source", "strategy", "group", "name", "trades", "total_r", "avg_r", "won_pct", "status", "label")
    if leaders is not None:  # the server passes its cached +R leaderboard rather than rebuilding it
        ev["leaders"] = [{k: r.get(k) for k in keep} for r in leaders[:10]]
        return ev
    try:
        from ..book.plus_r import build
        if signals is None:
            from ..book.live import cached_signals
            signals = cached_signals()
        tf = root / "backtests" / "research" / "live_tracker.json"
        sf = root / "backtests" / "research" / "short_forward.json"
        paper = None
        if plans is not None:
            from ..book.live_scan import paper_summary
            paper = paper_summary(journal)
        rows = build(signals, json.loads(tf.read_text()) if tf.exists() else None, paper,
                     json.loads(sf.read_text()) if sf.exists() else None).get("plus_r", [])
        ev["leaders"] = [{k: r.get(k) for k in keep} for r in rows[:10]]
    except Exception as e:  # noqa: BLE001
        ev["leaders"] = {"error": type(e).__name__}
    return ev


# ---- the numbers check -------------------------------------------------------------------------------------------------------------

_MONTHS = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?"
_WORD_DATE = re.compile(rf"\b{_MONTHS}\s+\d{{1,2}}(?:st|nd|rd|th)?\b|\b\d{{1,2}}(?:st|nd|rd|th)?\s+(?:of\s+)?{_MONTHS}\b")
_NUM = re.compile(r"(?<![\w.])[-+−]?\d[\d,]*(?:\.\d+)?")


def _numbers(obj) -> set:
    out = set()

    def walk(x):
        if isinstance(x, bool) or x is None:
            return
        if isinstance(x, (int, float)):
            out.add(round(abs(float(x)), 3))
        elif isinstance(x, str):
            for m in _NUM.findall(x):
                try:
                    out.add(round(abs(float(m.replace(",", "").replace("−", "-"))), 3))
                except ValueError:
                    pass
        elif isinstance(x, dict):
            for k, v in x.items():
                walk(k)
                walk(v)
        elif isinstance(x, (list, tuple)):
            for v in x:
                walk(v)
    walk(obj)
    return out


def check_numbers(text: str, ev: dict) -> list:
    """Numbers in the report that aren't in the evidence (allowing for rounding to fewer decimals). Dates, list numbering and the
    gate's own thresholds are ignored."""
    known = _numbers(ev) | {30.0, 100.0, 0.0, 95.0}
    body = re.sub(r"\d{4}-\d{2}-\d{2}", " ", text)
    body = _WORD_DATE.sub(" ", body)  # "December 7th", "7 Dec": a date, not a figure
    body = re.sub(r"(?m)^\s*\d+[.)]\s", " ", body)
    bad = []
    for m in _NUM.findall(body):
        try:
            v = abs(float(m.replace(",", "").replace("−", "-")))
        except ValueError:
            continue
        ok = any(abs(v - k) <= 0.5 * 10 ** -(len(m.split(".")[1]) if "." in m else 0) + 1e-9 for k in known)
        if not ok:
            bad.append(m)
    return sorted(set(bad))


def _r_values(obj) -> tuple:
    """(values of keys ending in _r, every other number) in the evidence."""
    r, other = set(), set()

    def walk(x, key=""):
        if isinstance(x, dict):
            for k, v in x.items():
                walk(v, str(k))
        elif isinstance(x, (list, tuple)):
            for v in x:
                walk(v, key)
        elif isinstance(x, (int, float)) and not isinstance(x, bool):
            (r if key.endswith("_r") else other).add(round(abs(float(x)), 3))
        elif isinstance(x, str):
            other.update(_numbers(x))
    walk(obj)
    return r, other


def check_units(text: str, ev: dict) -> list:
    """Numbers in the write-up that can only be an R figure (from a key ending in _r) but aren't followed by R."""
    rvals, other = _r_values(ev)
    bad = []
    for m in _NUM.finditer(text):
        tok = m.group()
        try:
            v = abs(float(tok.replace(",", "").replace("−", "-")))
        except ValueError:
            continue
        tol = 0.5 * 10 ** -(len(tok.split(".")[1]) if "." in tok else 0) + 1e-9
        is_r = any(abs(v - k) <= tol for k in rvals)
        is_other = any(abs(v - k) <= tol for k in other)
        if is_r and not is_other and not re.match(r"\s?R\b", text[m.end():m.end() + 3]):
            bad.append(tok)
    return sorted(set(bad))


# ---- writing the report ------------------------------------------------------------------------------------------------------------

RECIPE = ROOT / "recipes" / "weekly_report.yaml"
OUT = ROOT / "reports" / "weekly"


def fetch(site: str = SITE, http=None, tries: int = 2) -> dict:
    """The evidence from the website (the Mac can't reach the online journal). Render's free plan may be asleep: one retry."""
    import time
    import requests
    http = http or requests.get
    err = None
    for i in range(tries):
        try:
            r = http(f"{site}/api/agents/weekly", timeout=180)
            if r.status_code == 200:
                return r.json()
            err = f"HTTP {r.status_code}"
        except requests.RequestException as e:
            err = type(e).__name__
        if i + 1 < tries:
            time.sleep(60)
    raise RuntimeError(f"site evidence unavailable ({err})")


def _drop_empty(x):
    if isinstance(x, dict):
        return {k: _drop_empty(v) for k, v in x.items() if v not in (None, [], {}, "")}
    if isinstance(x, list):
        return [_drop_empty(v) for v in x]
    return x


def compact(ev: dict) -> str:
    return json.dumps(_drop_empty(ev), separators=(",", ":"), default=str)


def tables(ev: dict) -> str:
    """The key figures as tables, written by code (so they're right whatever the model writes)."""
    L = ["## The figures (calculated by code)", ""]
    p = ev.get("paper") or {}
    if p.get("error"):
        L += [f"Virtual trades: unavailable ({p['error']}).", ""]
    else:
        w, a = p.get("week") or {}, p.get("all_time") or {}
        L += ["| Virtual trades | trades | won % | avg R | total R | label |", "|---|---|---|---|---|---|"]
        for name, s in (("this week", w), ("all time", a)):
            n = s.get("trades", 0)
            L.append(f"| {name} | {n} | {s.get('won_pct', '-')} | {s.get('avg_r', '-')} | {s.get('total_r', '-')} | "
                     f"{'too few to judge' if n < MIN_N else 'pooled over many strategies: not one strategy record'} |")
        L += ["", f"Logged this week {p.get('logged_this_week', 0)}, not filled {p.get('not_filled_this_week', 0)}, "
                  f"closed {p.get('closed_this_week', 0)}.", ""]
        if p.get("week_best") or p.get("week_worst"):
            L += ["| This week, by strategy | trades | won | total R | avg R |", "|---|---|---|---|---|"]
            for r in (p.get("week_best") or []) + [r for r in (p.get("week_worst") or []) if r not in (p.get("week_best") or [])]:
                L.append(f"| {r['strategy']} | {r['trades']} | {r['won']} | {r['total_r']} | {r['avg_r']} |")
            L.append("")
    g = ev.get("agents") or {}
    if g.get("error"):
        L += [f"AI critic: unavailable ({g['error']}).", ""]
    else:
        at = g.get("all_time") or {}
        L += [f"AI critic: {g.get('reviews_this_week', 0)} reviews this week. Gate {g.get('gate', '?')}. "
              f"All time: {at.get('reviews', 0)} reviews, {at.get('filled', 0)} filled. {at.get('verdict') or g.get('verdict', '')}", ""]
    ld = ev.get("leaders")
    if isinstance(ld, list) and ld:
        L += ["| +R leaders | source | trades | total R | avg R | label |", "|---|---|---|---|---|---|"]
        L += [f"| {r.get('name') or r.get('strategy')} | {r.get('source')} | {r.get('trades')} | {r.get('total_r')} | {r.get('avg_r')} | "
              f"{r.get('label') or ''} |" for r in ld]
        L.append("")
    L.append(ev.get("note", NOTE))
    return "\n".join(L)


def goose(ev: dict, model: str = "edge-weekly", run=None, timeout: int = 1200) -> str:
    """Ask Goose (local Ollama model, no tools) for the write-up. Raises if Goose or Ollama isn't there."""
    import subprocess
    run = run or subprocess.run
    week = f"{ev['week']['start']} to {ev['week']['end']}"
    cmd = ["goose", "run", "--recipe", str(RECIPE), "--params", f"evidence={compact(ev)}", "--params", f"week={week}",
           "--no-session", "--no-profile", "--quiet", "--provider", "ollama", "--model", model]
    r = run(cmd, capture_output=True, text=True, timeout=timeout)
    text = re.sub(r"(?s)<think>.*?</think>", "", r.stdout or "").strip()
    if r.returncode != 0 or not text:
        raise RuntimeError(f"goose exit {r.returncode}: {(r.stderr or '').strip()[-300:]}")
    return text


def write(ev: dict, model: str = "edge-weekly", out: Path = OUT, writer=None) -> Path:
    """reports/weekly/<friday>.md (+ _evidence.json). The model's text, then the numbers check, then the code's own tables."""
    out.mkdir(parents=True, exist_ok=True)
    end = ev["week"]["end"]
    (out / f"{end}_evidence.json").write_text(json.dumps(ev, indent=1, default=str))
    head = [f"# Edge Analyst weekly report: {ev['week']['start']} to {end}", "",
            f"Built {ev.get('built_utc')} UTC. Paper trading only: nothing here is a trade call, and nothing is proven.", ""]
    try:
        text = (writer or goose)(ev, model)
        bad = check_numbers(text, ev)
        check = (f"**Numbers check:** every number in the write-up is in the evidence." if not bad else
                 f"**Numbers check: {len(bad)} number(s) in the write-up are NOT in the evidence** ({', '.join(bad[:12])}). "
                 "Treat them as the model's mistakes; the tables below are calculated by code.")
        units = check_units(text, ev)
        if units:
            check += (f" **Units check: {len(units)} R figure(s) written without R** ({', '.join(units[:12])}): they are multiples of "
                      "the planned risk, not percentages or points.")
        body = [f"_Write-up by {model} on this Mac (Goose + Ollama). It is an opinion over the figures, not a forecast._", "", text, "",
                check]
    except Exception as e:  # noqa: BLE001
        body = [f"_The AI write-up wasn't available ({str(e)[:200]}). The figures below are complete without it._"]
    f = out / f"{end}.md"
    f.write_text("\n".join(head + body + ["", tables(ev), ""]))
    return f
