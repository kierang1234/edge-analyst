"""Phase 7: the journal review compares your R with the card's own R and finds the costliest habit."""
import json
import time

from quantscreen.edge import tracker as tk
from quantscreen.journal import Journal
from quantscreen.journal.review import review


def test_review_execution_gap_and_mistakes(tmp_path):
    j = Journal(tmp_path / "j.db")
    with j.conn() as c:
        c.execute(tk.SCHEMA)
        c.execute("INSERT INTO decision_cards (id, created_utc, symbol, mode, action, setup_id, side, conviction, source, card, status, result) "
                  "VALUES ('QQQ|trade|x', 1, 'QQQ', 'trade', 'WAIT', 'vwap_reclaim', 'long', 'C', 'site', '{}', 'settled', ?)",
                  (json.dumps({"net_r": 1.0}),))
    now = int(time.time())
    for i, (r, card, mistakes) in enumerate([(-0.5, "QQQ|trade|x", "early entry"), (-1.0, None, "revenge trade,moved stop"), (0.8, None, None)]):
        pid = j.insert_plan(source="manual", setup_id="vwap_reclaim" if card else "own", market="QQQ", direction="long", entry_type="market",
                            entry=100.0, stop=99.0, tp1=102.0, settle_tf="15m", max_hold_bars=16, trigger_window_bars=1, timeframe="15m", horizon="manual",
                            taken=1, created_utc=now - 3600 * (i + 1), status="settled")
        j.update_plan(pid, realised_r=r, card_id=card, mistakes=mistakes, idea="card" if card else "own")
    out = review(j)
    x = out["execution"]
    assert x["linked_trades"] == 1 and x["your_avg_r"] == -0.5 and x["cards_avg_r"] == 1.0 and x["avg_gap_r"] == -1.5
    names = [m["mistake"] for m in out["mistakes"]]
    assert "revenge trade" in names and "traded a WAIT / AVOID card" in names
    assert "revenge trade" in out["weekly"]["one_thing_to_fix"] or "moved stop" in out["weekly"]["one_thing_to_fix"]
