"""One past day through the real runner, from candles and prices to finished e-mail files. Nothing is sent or saved to the real store.
python -m research.live_scanner.rehearse MARKET DAY OUTDIR"""
import json
import sys
import warnings
from pathlib import Path

import pandas as pd

warnings.filterwarnings("ignore")
from quantscreen.data.sessions import ET  # noqa: E402
from quantscreen.data.store import BarStore  # noqa: E402
from quantscreen.livefeed.base import Quote, load_config  # noqa: E402
from quantscreen.scanner import __main__ as R  # noqa: E402
from quantscreen.scanner import engine as E  # noqa: E402
from quantscreen.scanner import patterns as P  # noqa: E402
from quantscreen.scanner.store import AlertStore  # noqa: E402


def main(market, day, out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    cfg, live, db = json.loads(R.CFG.read_text()), load_config(), BarStore()
    epic = {k: v["epic"] for k, v in live["markets"].items()}
    o = pd.Timestamp(f"{day} 09:30", tz=ET).tz_convert("UTC")
    bars = {k: db.load(s, "15m", "alpaca", o - pd.Timedelta(days=70), o + pd.Timedelta(hours=7)) for k, s in epic.items()}
    now = [o]

    class Svc:
        cfg = {**live, "backfill_days": 60}
        markets = {k: type("M", (), {"ready": True, "last": {}, "quote": None})() for k in epic}
        feed = type("F", (), {"name": "rehearsal"})()
        clock = staticmethod(lambda: now[0])
        health = staticmethod(lambda m: (True, "live"))

        class store:
            @staticmethod
            def load(m, tf, provider, start):
                d = bars[m]
                return d[d.index + P.M15 + pd.Timedelta(minutes=15, seconds=10) <= now[0]]
    svc = Svc()
    rec = json.loads(R.RECORDS.read_text())
    eng = E.Engine(cfg, P.load_rules(), E.load_options(), R.costs(cfg), rec["records"], AlertStore(out / "rehearsal.db"))
    n = [0]

    def send(m):
        n[0] += 1
        R.write(m, out / f"{n[0]}-{m['subject'].split('] ')[1].split(':')[0]}.html")
    run = R.Runner(svc, eng, cfg, rec, send, None, print)
    m1 = db.load(epic[market], "1m", "alpaca", o, o + pd.Timedelta(hours=6.5))
    for t, a, b, c, d in m1[["Open", "Low", "High", "Close"]].itertuples():
        for sec, px in ((0, a), (15, b), (30, c), (45, d)):
            now[0] = t + pd.Timedelta(seconds=sec)
            q = Quote(epic[market], px, px, now[0])
            svc.markets[market].quote = q
            run.on_quote(market, q)
            for k in epic:
                f = Svc.store.load(k, "15m", "", None)
                svc.markets[k].last["15m"] = f.index[-1] if len(f) else None
            for k in cfg["markets"]:
                if k != market:
                    run.scanned[k] = svc.markets[k].last["15m"]
            run.scan_due()
            eng.clock(now[0])
    run.out.shutdown(wait=True)
    print(n[0], "e-mails written")


if __name__ == "__main__":
    main(*sys.argv[1:4])
