import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_b3_replication_uses_only_unseen_markets():
    pre = json.loads((ROOT / "research" / "replicate_b3.json").read_text())
    from research import batch2
    seen = set(batch2.ROT)
    assert len(pre["markets"]) == 11 and not seen & set(pre["markets"])


def test_b3_rotation_reads_month_ends_before_entry():
    # the rotation ranks on closes up to the month-end and enters at the next bar's open (batch2.rotation: i = month-end bar, fill i+1)
    src = (ROOT / "research" / "batch2.py").read_text()
    assert 'closes.groupby(closes.index.to_period("M")).tail(1).index[:-1]' in src
    assert '"exit_open_at": o' in src
