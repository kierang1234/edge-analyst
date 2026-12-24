"""Past candles through the LIVE engine, compared with the backtest setup by setup. python -m research.live_scanner.replay [sessions per market]
Each session: candles arrive 16 minutes after they close, with only the 60 days before them loaded (as live); prices arrive minute by minute.
No results are looked at: only whether both say the same thing (sent, entered and when, missed, expired, held back for news)."""
import json
import sys
import warnings
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
from quantscreen.data.sessions import ET  # noqa: E402
from quantscreen.data.store import BarStore  # noqa: E402
from quantscreen.scanner import engine as E  # noqa: E402
from quantscreen.scanner import patterns as P  # noqa: E402
from quantscreen.scanner import setups as S  # noqa: E402
from quantscreen.scanner import simulate as M  # noqa: E402

from .backtest import CFG, ROOT, cost_pct, market as _market, news_times  # noqa: E402,F401

DELAY = pd.Timedelta(minutes=CFG["candle_delay_min"])


def one(args):
    m, chunk, seed, n = args
    c, st, rules = CFG["markets"][m], BarStore(), P.load_rules()
    d15, q15 = (P.regular(st.load(x, "15m", "alpaca")) for x in (c["symbol"], c["partner"]))
    m1 = st.load(c["symbol"], "1m", "alpaca", d15.index[0])
    m1 = m1[P.label_sessions(m1.index, "1m") == "regular"]
    (rt, spread), mins = cost_pct(m), M.Minutes.of(m1)
    news = news_times(set(d15.index.tz_convert(ET).date))
    block = lambda t: "news" if M.blackout(t.as_unit("ns").value, news, CFG["news_before_min"], CFG["news_after_min"]) else None
    full = {}
    for s in S.scan(d15, q15, rules, CFG, rt):
        full.setdefault(s.known.tz_convert(ET).date(), []).append(s)
    days = sorted(set(d15.index.tz_convert(ET).date))[60:]
    rng = np.random.default_rng(seed)
    withs = [d for d in days if d in full]
    pick = sorted(set(rng.choice(withs, min(n, len(withs)), replace=False)) | set(rng.choice(days, n // 4, replace=False)))[chunk[0]::chunk[1]]
    bad, count = [], {}
    for d in pick:
        o = pd.Timestamp(f"{d} 09:30", tz=ET).tz_convert("UTC")
        a, b = d15.index.searchsorted([o - pd.Timedelta(days=60), o + pd.Timedelta(hours=7)])
        w15, wq = d15.iloc[a:b], q15[(q15.index >= d15.index[a]) & (q15.index < o + pd.Timedelta(hours=7))]
        eng = E.Engine({**CFG}, rules, E.load_options(), {m: (rt, spread)}, {}, news=block, policy=False)
        made = []
        due = [t + P.M15 for t in w15.index if t >= o]
        for t, lo, hi in m1.loc[o:o + pd.Timedelta(hours=7), ["Low", "High"]].itertuples():
            while due and due[0] + DELAY <= t:
                k = due.pop(0)
                made += eng.candles(m, k + DELAY, w15[w15.index < k], wq[wq.index < k])
            # the spread is a share of each setup's entry in the backtest; prices barely differ, so the current one is used
            eng.price(m, t, lo, hi, lo * spread / 200)
        eng.clock(o + pd.Timedelta(hours=7))
        name = lambda s: (s["strategy"], s["tf"], s["side"], s["known"], round(s["entry"], 6), round(s["stop"], 6), round(s["target"], 6))
        live = {name({**x["payload"], "known": pd.Timestamp(x["known_utc"])}): x for x in made}
        back = {}
        for s in full.get(d, []):
            r = M.run(mins, s, CFG, rt, 0, 0, news, spread)
            back[name(dict(strategy=s.strategy, tf=s.tf, side=s.side, known=s.known, entry=s.entry, stop=s.stop, target=s.target))] = r
        for k in set(live) | set(back):
            x, r = live.get(k), back.get(k)
            if x is None or r is None:
                late = r is not None and r["status"] == "expired" and k[3] + DELAY >= o + pd.Timedelta(hours=6.4)
                got, want = ("no setup" if x is None else x["state"]), ("no setup" if r is None else r["status"])
                if late:                                     # the candle closed too late in the session to be sent at all
                    count["too late to send"] = count.get("too late to send", 0) + 1
                    continue
            else:
                why = x["reason"]
                got = "entered" if x["state"] == E.ENTRY else "news" if why.startswith("news") else "missed" if "missed" in why or "target" in why else "expired"
                want = "entered" if r["status"] == "traded" or r.get("touched") else r["status"]
                if got == want == "entered" and pd.Timestamp(x["entry_utc"]) + E.M != r["alert"]:
                    got = "entered at another minute"
            count[want] = count.get(want, 0) + 1
            if got != want:
                bad.append((m, str(k[:4]), "live " + got, "backtest " + want))
    return len(pick), count, bad


def main(n: int = 160, seed: int = 24):
    with ProcessPoolExecutor(6) as ex:
        res = list(ex.map(one, [(m, (i, 2), seed, n) for m in CFG["markets"] for i in range(2)]))
    total, bad = {}, [b for r in res for b in r[2]]
    for r in res:
        for k, v in r[1].items():
            total[k] = total.get(k, 0) + v
    out = {"sessions": sum(r[0] for r in res), "setups": sum(total.values()), "backtest_said": total, "different": len(bad), "examples": bad[:20]}
    (ROOT / "backtests/research/live_scanner_replay.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 160)
