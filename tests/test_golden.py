"""Phase 9 integration test: a full analysis of a fixed historical dataset gives a fixed, known Decision Card.
If the engine's output changes, this fails. When the change is deliberate (a new params version), re-record with
GOLDEN_RECORD=1 .venv/bin/python -m pytest tests/test_golden.py and commit the new file with the reason."""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from test_engine import P, dc, planted_vwap_reclaim, rth_15m, snap_for  # noqa: E402

GOLDEN = Path(__file__).parent / "golden" / "engine_cards.json"
KEYS = ("action", "setup_id", "side", "conviction", "group_total", "risk_reward_t1", "risk_reward", "wait_reasons", "avoid_reasons", "aligned_groups")


def _round(x):
    if isinstance(x, float):
        return round(x, 4)
    if isinstance(x, dict):
        return {k: _round(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_round(v) for v in x]
    return x


def cards() -> dict:
    out = {}
    t, as_of = planted_vwap_reclaim()
    c = dc.decide(snap_for(t, as_of), P, edge={"setups": {}})
    out["planted_vwap_reclaim"] = c
    t2 = rth_15m(70, 100, -0.02, seed=9)
    out["downtrend_random_walk"] = dc.decide(snap_for(t2, t2.index[-1] + __import__("pandas").Timedelta(minutes=15)), P, edge={"setups": {}})
    pick = lambda c: _round({**{k: c.get(k) for k in KEYS}, "entry": (c.get("entry") or {}).get("price"), "stop": (c.get("stop") or {}).get("price"),
                             "targets": [x["price"] for x in c.get("targets") or []],
                             "regime": {k: v.get("regime") for k, v in (c.get("regime") or {}).items()}})
    return {k: pick(json.loads(json.dumps(v, default=float))) for k, v in out.items()}


def test_engine_output_is_unchanged():
    got = cards()
    if os.environ.get("GOLDEN_RECORD") or not GOLDEN.exists():
        GOLDEN.write_text(json.dumps(got, indent=1, sort_keys=True) + "\n")
    assert got == json.loads(GOLDEN.read_text())
