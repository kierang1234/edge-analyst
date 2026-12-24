"""Sample e-mails from past setups picked at random (fixed seed), one of each kind, without showing how they turned out.
python -m research.live_scanner.sample_alerts -> docs/scanner_examples/alert_*.html and .png"""
import json
import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
from quantscreen.data.sessions import ET  # noqa: E402
from quantscreen.data.store import BarStore  # noqa: E402
from quantscreen.scanner import engine as E  # noqa: E402
from quantscreen.scanner import mail  # noqa: E402
from quantscreen.scanner import patterns as P  # noqa: E402
from quantscreen.scanner.__main__ import RECORDS, write  # noqa: E402

from .backtest import CFG, ROOT, cost_pct  # noqa: E402

OUT = ROOT / "docs" / "scanner_examples"


def main(seed: int = 7):
    st, rng, rec, want = BarStore(), np.random.default_rng(seed), json.loads(RECORDS.read_text()), {"WATCH": "OIL", "ENTRY": "US100", "CANCELLED": "GOLD"}
    for kind, m in want.items():
        c = CFG["markets"][m]
        a0 = pd.Timestamp("2024-01-01", tz="UTC")
        d, q = (P.regular(st.load(x, "15m", "alpaca", a0)) for x in (c["symbol"], c["partner"]))
        m1 = st.load(c["symbol"], "1m", "alpaca", a0)
        m1 = m1[P.label_sessions(m1.index, "1m") == "regular"]
        days = sorted(set(d.index.tz_convert(ET).date))[60:]
        for day in rng.permutation(days):
            o = pd.Timestamp(f"{day} 09:30", tz=ET).tz_convert("UTC")
            got = []
            eng = E.Engine(CFG, P.load_rules(), E.load_options(), {m: (cost_pct(m)[0], cost_pct(m)[1])}, rec["records"], emit=lambda k, a: got.append((k, json.loads(json.dumps(a)))))
            due = [t for t in d.index if o <= t < o + pd.Timedelta(hours=7)]
            for t, lo, hi in m1.loc[o:o + pd.Timedelta(hours=7), ["Low", "High"]].itertuples():
                while due and due[0] + P.M15 + pd.Timedelta(minutes=16) <= t:
                    k = due.pop(0) + P.M15
                    eng.candles(m, k + pd.Timedelta(minutes=16), d[(d.index < k) & (d.index >= o - pd.Timedelta(days=60))], q[(q.index < k) & (q.index >= o - pd.Timedelta(days=60))])
                eng.price(m, t, lo, hi, lo * .00005)
                if any(k == kind for k, _ in got):
                    break
            hit = next((a for k, a in got if k == kind), None)
            if hit:
                now = pd.Timestamp(hit["entry_utc"] or hit["end_utc"] or hit["watch_utc"])
                seen = d[d.index + P.M15 + pd.Timedelta(minutes=15) <= now]
                price = hit["payload"].get("price_at_entry")
                png = None if kind == "CANCELLED" else mail.chart(hit, seen, price if kind == "ENTRY" else None)
                write(mail.build(kind, hit, rec, png, price), OUT / f"alert_{kind.lower()}.html")
                if png:
                    (OUT / f"alert_{kind.lower()}.png").write_bytes(png)
                print(kind, hit["id"], hit["reason"])
                break


if __name__ == "__main__":
    main()
