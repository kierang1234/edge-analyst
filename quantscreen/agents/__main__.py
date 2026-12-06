"""python -m quantscreen.agents test [--fake]     run the pipeline on a made-up setup: nothing is sent or saved
                             models               which free models answer with your keys (lists Groq's model ids)
                             settle               settle reviews whose close-out has passed
                             report               do the scores predict results?
                             outcome KEY R        record your real result (R after costs) on a reviewed setup
                             weekly [--local] [--model M] [--no-ai]
                                                  phase 3: last week's report in reports/weekly/ (figures from the site's
                                                  /api/agents/weekly, or --local; write-up by Goose + Ollama; numbers checked)
                             desk [MARKET ...] [--no-publish]
                                                  the daily AI desk: analysts -> bull / bear -> judge, BUY / SELL / HOLD per market
                                                  (Ollama on this Mac); settles old calls, posts the latest to the website
                             desk-report          the desk's settled record next to its baselines
                             yourtrades           your logged trades: readings at entry, your patterns and how each did on history
                                                  before your first trade (reports/yourtrades/, private)"""
from __future__ import annotations

import json
import os
import sys

import numpy as np
import pandas as pd

from . import config, gate, graph, llm, load_env, report, store


def fake_setup() -> dict:
    return {"key": "TEST:US100:sweep_bos:long", "source": "test", "strategy": "sweep_bos_fvg", "name": "TEST: Asia low sweep + BOS + FVG",
            "market": "US100", "symbol": "US100", "side": "LONG", "timeframe": "15m trigger (1h structure, daily bias)", "status": "armed",
            "order": "BUY LIMIT at 21,000.00", "entry": 21000.0, "stop": 20950.0, "t1": 21100.0, "t2": 21150.0, "r_t1": 1.95, "r_t2": 2.93,
            "cost_r": 0.03, "invalidation": "a 15m close below 20,950", "verdict": "not proven (test data)", "verdict_rank": 2,
            "history_text": "TEST: no history (made-up setup)", "price": 21010.0, "alert": True,
            "context": {"backdrop": "TEST backdrop", "events": [], "news": ["TEST headline: nothing real"], "filings": []}}


def fake_snap() -> dict:
    rng = np.random.default_rng(3)
    bars = {}
    for tf, n, step in (("1d", 120, "1D"), ("1h", 200, "1h"), ("15m", 400, "15min")):
        idx = pd.date_range(end=pd.Timestamp("2026-12-04 20:45", tz="UTC"), periods=n, freq=step)
        c = 21000 * np.exp(np.cumsum(rng.normal(0, 0.002, n)))
        o = np.r_[c[0], c[:-1]]
        bars[tf] = pd.DataFrame({"Open": o, "High": np.maximum(o, c) * 1.001, "Low": np.minimum(o, c) * 0.999, "Close": c,
                                 "Volume": rng.integers(1000, 5000, n).astype(float)}, index=idx)
    return {"bars": bars, "feed": "TEST", "data": {"source": "TEST", "status": "test", "stale": False, "badge": "made-up bars"}}


class _FakeResp:
    def __init__(self, body):
        self.status_code, self._b, self.text = 200, body, ""

    def json(self):
        return {"choices": [{"message": {"content": json.dumps(self._b)}}]}


def _fake_post(url, headers, model, messages, timeout, provider):
    if "Argue the strongest" in messages[-1]["content"]:
        return _FakeResp({"case_against": "TEST: made-up bars", "strongest_risks": ["test data"], "fair_score": 3})
    return _FakeResp({"score": 4, "verdict": "WAIT", "confluences_for": ["TEST"], "red_flags": ["made-up setup"],
                      "invalidation": "TEST", "one_line_summary": "TEST review of a made-up setup"})


def main(argv):
    load_env()
    cmd = argv[0] if argv else "test"
    cfg = config()
    if cmd == "test":
        from . import evidence
        ev = evidence.build(fake_setup(), fake_snap())
        if "--fake" in argv:
            orig = llm.complete
            llm.complete = lambda m, s, b, post=None, providers=None: orig(m, s, b, post=_fake_post, providers=[("fake", "", "fake", {})])
        rv = graph.review(ev, cfg["max_calls"], cfg["timeout"])
        g = gate.decide(rv, ev["rr_after_costs"], cfg["min_score"], cfg["min_rr"])
        print(json.dumps({"evidence_keys": list(ev), "rr": ev["rr_after_costs"], "timeframes": {k: v.get("trend") for k, v in ev["timeframes"].items()},
                          "review": rv, "gate": g, "flags": {k: cfg[k] for k in ("enabled", "shadow", "min_score", "min_rr")}},
                         indent=1, default=str))
        print("\nTest mode: nothing was sent or saved.")
    elif cmd == "models":
        import requests
        print("order:", [f"{p}:{m}" for p, _, m, _ in llm.chain()] or "no keys found")
        k = os.environ.get("GROQ_API_KEY")
        if k:
            r = requests.get("https://api.groq.com/openai/v1/models", headers={"Authorization": f"Bearer {k}"}, timeout=20)
            print("Groq models:", sorted(m["id"] for m in r.json().get("data", [])) if r.ok else f"HTTP {r.status_code}")
        k = os.environ.get("OPENROUTER_API_KEY")
        if k:
            r = requests.get("https://openrouter.ai/api/v1/key", headers={"Authorization": f"Bearer {k}"}, timeout=20)
            d = r.json().get("data", {}) if r.ok else {}
            print("OpenRouter free requests today:", {x: d.get(x) for x in ("is_free_tier", "limit_remaining")} if r.ok else f"HTTP {r.status_code}")
    elif cmd == "settle":
        print(store.settle(), "settled")
    elif cmd == "report":
        print(report.text(report.summarise(store.load(), cfg["min_score"], cfg["min_rr"])))
    elif cmd == "weekly":  # phase 3: weekly [--local] [--model M] [--no-ai]
        from . import weekly
        ev = weekly.evidence() if "--local" in argv else weekly.fetch()
        model = argv[argv.index("--model") + 1] if "--model" in argv else os.environ.get("AGENTS_WEEKLY_MODEL", "edge-weekly")
        writer = (lambda e, m: (_ for _ in ()).throw(RuntimeError("--no-ai"))) if "--no-ai" in argv else None
        print(weekly.write(ev, model, writer=writer))
    elif cmd == "desk":
        from . import desk_daily
        mk = [a.upper() for a in argv[1:] if not a.startswith("--")] or None
        desk_daily.run(mk, publish_site="--no-publish" not in argv)
    elif cmd == "desk-report":
        from . import desk_daily
        desk_daily.settle()
        print(json.dumps(desk_daily.scoreboard(desk_daily.rows()), indent=1))
    elif cmd == "yourtrades":
        from . import yourtrades
        print(yourtrades.run())
    elif cmd == "outcome" and len(argv) >= 3:
        print("saved" if store.record_outcome(argv[1], float(argv[2])) else "no review with that key")
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
