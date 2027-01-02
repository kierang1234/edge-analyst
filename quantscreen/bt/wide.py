"""Wide-stop strategies for the strategy search (research/search/protocol.json, round 1 written 22 Nov 2026 before any run).

Same-day CFD rules run on completed 15m regular-session bars. Their stops are in DAILY ATRs (the ATR(14) of earlier sessions'
high-low-close, never today's), so the stop is wide next to a CFD spread. Every order is closed by the New York close. Shorts are
the mirror image (prices negated), so "trend up" for a short means the market is below its 20-day average.
- orb_trend: the 09:30-10:00 range; with the prior close above its 20-day average, a buy stop above the range high until 12:00.
- pdh_break: from 10:00 to 14:00, a buy stop above the previous session's high (not gapped above it), with the 20-day trend.
- gap_go: the session opens 0.3+ daily ATR above the prior close, with the trend, and the first 15m bar closes up: buy next bar.
- gap_fade: the session opens 0.5+ daily ATR below the prior close (any trend): buy next bar (a fade back toward the close).
- vwap_trend: the 10:45 bar closes above session VWAP and above the open, with the trend: buy next bar.

Invest rules (daily bars, shares, held for weeks or months; long only):
- tsmom_200: a close crossing above the 200-day average; out at the first close back below it (at most 252 days); 4 ATR stop.
- high52: a close at a 52-week high, above the 200-day average; 3 ATR stop, trailed 4 ATR, out after 126 days.

Round 2 (22 Nov 2026, before any run). Calendar day trades (15m bars, long only): a market order on the last bar of the session
before, so it fills at the trade day's open; stop 1 daily ATR (earlier sessions); out by that day's close. Trade days come from the
exchange calendar, which is known in advance (the next session dates in the data):
- tom_day: the last trading day of a month or one of the first three.
- preholiday_day: the last session before a weekday market holiday.
Round 11 (24 Nov 2026, strategy lab, before any run): down_day_reversal: a session that closed 1+ daily ATR (earlier sessions)
below the session before, and above its 200-session average of closes: buy at the next session's open (market order on the last
bar), 1 daily ATR stop, out by that close.
Invest (daily, shares, long only):
- monthly_trend: checked at each month's last close: above the 210-day (10-month) average and up over 252 days. Buy when it turns
  true; sell at the close after the first month-end where it is false; 5 ATR stop.
Round 19 (5 Dec 2026, strategy lab, before any run): dip_buy_e20 (daily, long only): research E20's frozen live variant
(research/forward_research.json: rsi2_10_2.5_pdh) unchanged on markets it was never tested on. A close above its 200-day average
with RSI(2) (Wilder) under 10: buy at the next open; stop 2.5 ATR(14); sell at the open after the first close above the previous
day's high, else at the close of the 5th bar after the signal (same as the research harness, without its 0.05 ATR stop slippage).
Round 21 (6 Dec 2026, strategy lab, before any run): rotation_b3 (daily, long only): research B3's frozen rule (forward_best.json:
top 3) unchanged on a peer set named in the config. At each month-end (the last date of the month on the peers' combined calendar,
the latest month excluded), rank the peers by 252-day return among those closing above their 210-day average, closes forward-filled
over holidays, only closes up to that month-end; hold the top k. A market entering the top k is bought at its next open (stop 5 ATR);
it is sold at the open after the first month-end where it is out of the top k. A market stopped out is not re-bought until it has
left the top k and come back (as B3).
Round 22 (6 Dec 2026, user's request "test a swing strategy on gold", before any run), daily, long and short (shorts mirrored):
- donchian_swing: a close above the highest high of the previous `channel` sessions (20): buy at the next open; stop `stop_atr` (2)
  ATR(14); trailing stop `trail_atr` (3) ATR from the best price of earlier bars; out at the close of bar `max_days` (63) at the
  latest. Flag `dollar_weak`: the dollar index (DX-Y.NYB) closed lower over the last 20 sessions up to the signal date (for a short:
  higher), from dollar closes dated on or before the signal bar.
- dollar_week: on the last session of each week, gold above its 50-day average, up over 10 sessions, and the dollar index down over
  10 sessions (shorts: the mirror): buy at the next open, stop `stop_atr` (2) ATR(14), out at the close of the 5th bar (one week).
Round 30 (8 Dec 2026, strategy lab, before any run): nfp_day (daily, long only): on the last session before a US payrolls Friday
(BLS rule, `nfp_dates`: the third Friday after the reference week containing the 12th; exceptions not modelled), a market order
fills at the payrolls session's open; stop `stop_datr` (1) ATR(14) up to the signal bar; out at that session's close. A fill
session whose open equals the previous close (a back-filled open, not a price) is skipped. The trade day comes from the exchange
calendar (the next session's date), which is known in advance.
Round 33 (9 Dec 2026, strategy lab, before any run): rebal_monthend (daily, long and short): month-end pension / balanced-fund
rebalancing (Harvey, Mazzoleni and Melone 2025, NBER w33554). At the close `days_before` (4) sessions before a month's last session,
the month-to-date return of the stock proxy minus the bond proxy (`peers`: ^GSPC and TLT, closes dated on or before the signal bar,
measured from each one's last close of the previous month): above +`threshold` (2%) -> sell at the next open (funds sell stocks to
rebalance); below -`threshold` -> buy. Stop `stop_atr` (2) ATR(14) up to the signal bar; out at the close of the month's last session.
Flag `big_spread`: |spread| above `big` (4%). The month's last session comes from the exchange calendar (known in advance); the
newest month in the data (no later session yet) is skipped. A back-filled open (equal to the previous close) is skipped."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .archetypes import _both
from .rules import _hm, atr, day_info, session_vwap

INTRADAY = ("orb_trend", "pdh_break", "gap_go", "gap_fade", "vwap_trend")
CALENDAR = ("tom_day", "preholiday_day", "down_day_reversal")
DAILY = ("tsmom_200", "high52", "monthly_trend", "dip_buy_e20", "rotation_b3", "lowvol_rotation", "nfp_day", "rebal_monthend")
SWING = ("donchian_swing", "dollar_week")


def _sessions(df: pd.DataFrame, d: dict) -> dict:
    """Per session: open/high/low/close, and the prior sessions' daily ATR(14) and 20-day average (known before the open)."""
    o, h, l, c = (df[x].to_numpy(float) for x in ("Open", "High", "Low", "Close"))
    s, e = d["starts"], d["ends"]
    so = o[s]
    sh = np.array([h[a:b + 1].max() for a, b in zip(s, e)])
    sl = np.array([l[a:b + 1].min() for a, b in zip(s, e)])
    sc = c[e]
    prev_c = np.r_[np.nan, sc[:-1]]
    tr = np.nanmax(np.c_[sh - sl, np.abs(sh - prev_c), np.abs(sl - prev_c)], axis=1)
    datr = pd.Series(tr).rolling(14, min_periods=14).mean().shift(1).to_numpy()  # completed sessions only
    sma20 = pd.Series(sc).rolling(20, min_periods=20).mean().shift(1).to_numpy()
    sma200c = pd.Series(sc).rolling(200, min_periods=200).mean().to_numpy()  # through each session's own close (used only after it)
    return {"open": so, "close": sc, "sma200c": sma200c, "pdh": np.r_[np.nan, sh[:-1]], "pdl": np.r_[np.nan, sl[:-1]], "pdc": prev_c, "datr": datr, "sma20": sma20}


def _intraday(df: pd.DataFrame, cfg: dict) -> list:
    rule, e = cfg["entry"]["rule"], cfg["entry"]
    k = e.get("stop_datr", 0.5)
    d = day_info(df)
    S = _sessions(df, d)
    o, h, l, c = (df[x].to_numpy(float) for x in ("Open", "High", "Low", "Close"))
    vw = session_vwap(df, d) if rule == "vwap_trend" else None
    mins = d["mins"]
    out = []
    for j, (s, t) in enumerate(zip(d["starts"], d["ends"])):
        da, pdc, ma = S["datr"][j], S["pdc"][j], S["sma20"][j]
        if np.isnan(da) or np.isnan(pdc) or np.isnan(ma):
            continue
        step = int(round((mins[s + 1] - mins[s]))) if t > s else 15  # bar length in minutes
        until = lambda i, hm: int(i + max(0, (_hm(hm) - mins[i]) // max(step, 1)))  # by the clock, not by later bars
        trend = pdc > ma
        od = None
        if rule == "orb_trend" and trend:
            rng = [i for i in range(s, t + 1) if mins[i] < _hm("10:00")]
            if not rng or mins[rng[-1]] + step < _hm("10:00"):
                continue  # the range isn't complete yet
            hi = h[rng[0]:rng[-1] + 1].max()
            od = {"i": rng[-1], "type": "stop", "entry": float(hi), "stop": float(hi - k * da), "valid_until": until(rng[-1], "12:00")}
        elif rule == "pdh_break" and trend and o[s] < S["pdh"][j]:
            pre = [i for i in range(s, t + 1) if mins[i] < _hm("10:00")]
            if not pre or mins[pre[-1]] + step < _hm("10:00") or (h[s:pre[-1] + 1] > S["pdh"][j]).any():
                continue  # no 09:45 bar yet, or already through the level before 10:00
            lvl = S["pdh"][j]
            od = {"i": pre[-1], "type": "stop", "entry": float(lvl), "stop": float(lvl - k * da), "valid_until": until(pre[-1], "14:00")}
        elif rule == "gap_go" and trend and (o[s] - pdc) >= 0.3 * da and c[s] > o[s]:
            od = {"i": s, "type": "market", "stop_dist": float(k * da), "valid_until": s + 1}
        elif rule == "gap_fade" and (pdc - o[s]) >= 0.5 * da:
            od = {"i": s, "type": "market", "stop_dist": float(k * da), "valid_until": s + 1}
        elif rule == "vwap_trend" and trend:
            i = next((i for i in range(s, t) if mins[i] == _hm("10:45")), None)
            if i is not None and c[i] > vw[i] and c[i] > o[s]:
                od = {"i": i, "type": "market", "stop_dist": float(k * da), "valid_until": i + 1}
        if od is not None:
            od.update(side=1, exit_by=int(t), max_bars=None, atr=float(da))
            out.append(od)
    return out


def _daily(df: pd.DataFrame, cfg: dict) -> list:
    rule = cfg["entry"]["rule"]
    c, h = df["Close"], df["High"]
    a = atr(df)
    sma = c.rolling(200).mean().to_numpy()
    cv = c.to_numpy(float)
    out = []
    if rule == "tsmom_200":
        cross = (cv > sma) & (np.r_[np.nan, cv[:-1]] <= np.r_[np.nan, sma[:-1]])
        for i in np.nonzero(cross[:-1])[0]:
            if np.isnan(a[i]):
                continue
            below = np.nonzero(cv[i + 1:] < sma[i + 1:])[0]
            hold = int(min(below[0] + 1 if len(below) else 252, 252))  # out on the bar after the close back below
            out.append({"i": int(i), "side": 1, "type": "market", "stop_dist": 4 * float(a[i]), "valid_until": int(i) + 1,
                        "exit_by": None, "max_bars": hold + 1, "atr": float(a[i])})
    elif rule == "high52":
        hi = h.shift(1).rolling(252, min_periods=252).max().to_numpy()
        sig = (cv > hi) & (cv > sma)
        for i in np.nonzero(sig[:-1])[0]:
            if np.isnan(a[i]):
                continue
            out.append({"i": int(i), "side": 1, "type": "market", "stop_dist": 3 * float(a[i]), "valid_until": int(i) + 1,
                        "exit_by": None, "max_bars": 126, "trail": 4 * float(a[i]), "atr": float(a[i])})
    return out


def _calendar(df: pd.DataFrame, cfg: dict) -> list:
    rule, k = cfg["entry"]["rule"], cfg["entry"].get("stop_datr", 1.0)
    d = day_info(df)
    S = _sessions(df, d)
    dates = pd.DatetimeIndex(pd.to_datetime(d["date"][d["starts"]]))
    n = len(dates)
    out = []
    for j in range(1, n - 1):
        da = S["datr"][j]
        if np.isnan(da):
            continue
        day, nxt = dates[j], dates[j + 1]
        if rule == "tom_day":
            rank = int(((dates[:j + 1].year == day.year) & (dates[:j + 1].month == day.month)).sum())
            ok = rank <= 3 or nxt.month != day.month
        elif rule == "down_day_reversal":  # round 11: session j-1 closed 1+ daily ATR below session j-2, above its 200-session average
            if j < 2:
                continue
            ok = bool((S["close"][j - 1] - S["close"][j - 2]) <= -cfg["entry"].get("down_datr", 1.0) * da and S["close"][j - 1] > S["sma200c"][j - 1])
            if ok:  # decided on session j-1's last bar, filled at session j's open, out by its close
                i = int(d["ends"][j - 1])
                out.append({"i": i, "side": 1, "type": "market", "stop_dist": float(k * da), "valid_until": i + 1,
                            "exit_by": int(d["ends"][j]), "max_bars": None, "atr": float(da)})
            continue
        else:  # preholiday_day: a weekday with no session between this one and the next
            ok = np.busday_count(day.date(), nxt.date()) > 1
        if ok:
            i = int(d["ends"][j - 1])
            out.append({"i": i, "side": 1, "type": "market", "stop_dist": float(k * da), "valid_until": i + 1,
                        "exit_by": int(d["ends"][j]), "max_bars": None, "atr": float(da)})
    return out


def _monthly_trend(df: pd.DataFrame) -> list:
    c = df["Close"]
    a = atr(df)
    cv = c.to_numpy(float)
    idx = df.index.tz_convert(None) if df.index.tz is not None else df.index
    me = np.r_[idx.month[1:] != idx.month[:-1], False]  # last bar of a month (the next bar is in a new month)
    cond = (cv > c.rolling(210).mean().to_numpy()) & (cv > c.shift(252).to_numpy())
    mes = np.nonzero(me)[0]
    out, prev = [], False
    for p, i in enumerate(mes):
        now = bool(cond[i])
        if now and not prev and not np.isnan(a[i]) and i < len(df) - 1:
            later = [m for m in mes[p + 1:] if not cond[m]]
            k = later[0] if later else min(i + 252, len(df) - 2)
            out.append({"i": int(i), "side": 1, "type": "market", "stop_dist": 5 * float(a[i]), "valid_until": int(i) + 1,
                        "exit_by": None, "max_bars": int(k - i + 1), "atr": float(a[i])})
        prev = now
    return out


def _rsi_wilder(c: np.ndarray, n: int) -> np.ndarray:
    d = np.r_[np.nan, np.diff(c)]
    up = pd.Series(np.where(d > 0, d, 0.0)).ewm(alpha=1 / n, adjust=False).mean()
    dn = pd.Series(np.where(d < 0, -d, 0.0)).ewm(alpha=1 / n, adjust=False).mean()
    return (100 - 100 / (1 + up / dn.replace(0, np.nan))).to_numpy()


def _dip_buy_e20(df: pd.DataFrame, cfg: dict) -> list:
    e = cfg["entry"]
    c, h = df["Close"].to_numpy(float), df["High"].to_numpy(float)
    a = atr(df)
    sma = df["Close"].rolling(200, min_periods=200).mean().to_numpy()
    r2 = _rsi_wilder(c, 2)
    hold = int(e.get("max_days", 5))
    idx = df.index.tz_convert(None) if df.index.tz is not None else df.index
    mon = np.asarray(idx.month)
    out = []
    for i in np.nonzero((c > sma) & (r2 < e.get("rsi2_below", 10)))[0]:
        if np.isnan(a[i]) or i >= len(df) - 1:
            continue
        od = {"i": int(i), "side": 1, "type": "market", "stop_dist": float(e.get("stop_atr", 2.5)) * float(a[i]), "valid_until": int(i) + 1,
              "exit_by": None, "max_bars": hold, "atr": float(a[i]),  # fill bar i+1; time exit at the close of bar i+hold
              # round 55 (2 Jan 2027, before any run): the Halloween season (Bouman and Jacobsen 2002) from the SIGNAL bar's own date,
              # November to April; a flag only (used when a setup lists "winter" as a filter), so earlier users' trades are unchanged
              "flags": {"winter": bool(mon[i] in (11, 12, 1, 2, 3, 4))}}
        for k in range(i + 1, min(i + hold, len(df) - 1) + 1):
            if c[k] > h[k - 1]:  # strength seen on bar k's close: sold at bar k+1's open (if that is before the time exit)
                if k + 1 <= i + hold:
                    od["exit_open"] = k + 1
                break
        out.append(od)
    return out


def nfp_dates(y0: int, y1: int) -> set:
    """US Employment Situation release dates by the BLS rule: the third Friday after the reference week (Sun-Sat) containing the
    12th. Holiday / shutdown exceptions are not modelled (same rule as research/library/common.nfp_dates)."""
    out = set()
    for y in range(y0, y1 + 1):
        for m in range(1, 13):
            d12 = pd.Timestamp(y, m, 12)
            sat = d12 + pd.Timedelta(days=(5 - d12.weekday()) % 7)
            out.add((sat + pd.Timedelta(days=20)).date())
    return out


def _nfp_day(df: pd.DataFrame, cfg: dict) -> list:
    if len(df) < 16:
        return []
    k = float(cfg["entry"].get("stop_datr", 1.0))
    a = atr(df)
    idx = df.index.tz_convert(None) if df.index.tz is not None else df.index
    dates = idx.normalize().date
    nfp = nfp_dates(int(idx[0].year), int(idx[-1].year))
    o, c = df["Open"].to_numpy(float), df["Close"].to_numpy(float)
    out = []
    for i in range(len(df) - 1):
        if dates[i + 1] not in nfp or np.isnan(a[i]):
            continue
        if o[i + 1] == c[i]:  # back-filled open: no real opening price to fill at
            continue
        out.append({"i": int(i), "side": 1, "type": "market", "stop_dist": k * float(a[i]), "valid_until": int(i) + 1,
                    "exit_by": int(i) + 1, "max_bars": 1, "atr": float(a[i])})
    return out


_PEERS: dict = {}


def _dollar_change(df: pd.DataFrame, cfg: dict, n: int) -> np.ndarray:
    """The dollar index's n-session change up to each bar's date (closes dated on or before it), aligned to df's bars."""
    closes = _peer_closes(df, {**cfg, "entry": {**cfg["entry"], "peers": [cfg["entry"].get("dollar", "DX-Y.NYB")]}})
    d = closes.iloc[:, 0].dropna()
    chg = (d / d.shift(n) - 1)
    days = (df.index.tz_convert(None) if df.index.tz is not None else df.index).normalize()
    ci = (chg.index.tz_convert(None) if chg.index.tz is not None else chg.index).normalize()
    s = pd.Series(chg.to_numpy(), index=ci)
    s = s[~s.index.duplicated(keep="last")]
    return s.reindex(s.index.union(days)).ffill().reindex(days).to_numpy(float)


def _swing(df: pd.DataFrame, cfg: dict) -> list:
    """Round 22 gold swing rules, long side (shorts come from _both's mirror; df['_side'] says which)."""
    e = cfg["entry"]
    side = int(df.attrs.get("_side", 1))
    c, h = df["Close"].to_numpy(float), df["High"].to_numpy(float)
    a = atr(df)
    out = []
    if e["rule"] == "donchian_swing":
        n = int(e.get("channel", 20))
        top = pd.Series(h).shift(1).rolling(n, min_periods=n).max().to_numpy()
        dchg = _dollar_change(df, cfg, int(e.get("dollar_days", 20)))
        for i in np.nonzero(c > top)[0]:
            if np.isnan(a[i]) or i >= len(df) - 1:
                continue
            out.append({"i": int(i), "side": 1, "type": "market", "stop_dist": float(e.get("stop_atr", 2)) * float(a[i]),
                        "valid_until": int(i) + 1, "exit_by": None, "max_bars": int(e.get("max_days", 63)),
                        "trail": float(e.get("trail_atr", 3)) * float(a[i]), "atr": float(a[i]),
                        "flags": {"dollar_weak": bool(np.isfinite(dchg[i]) and dchg[i] * side < 0)}})
    elif e["rule"] == "dollar_week":
        k = int(e.get("lookback", 10))
        sma = pd.Series(c).rolling(int(e.get("trend_sma", 50)), min_periods=int(e.get("trend_sma", 50))).mean().to_numpy()
        up = c > np.r_[np.full(k, np.nan), c[:-k]]
        dchg = _dollar_change(df, cfg, k)
        idx = (df.index.tz_convert(None) if df.index.tz is not None else df.index)
        wk = idx.to_period("W-FRI")
        last = np.r_[wk[1:] != wk[:-1], False]  # last session of its week (the next bar is in a new week)
        sig = last & (c > sma) & up & np.isfinite(dchg) & (dchg * side < 0)
        for i in np.nonzero(sig)[0]:
            if np.isnan(a[i]) or i >= len(df) - 1:
                continue
            out.append({"i": int(i), "side": 1, "type": "market", "stop_dist": float(e.get("stop_atr", 2)) * float(a[i]),
                        "valid_until": int(i) + 1, "exit_by": None, "max_bars": int(e.get("hold_days", 5)), "atr": float(a[i])})
    return out


def _swing_both(df: pd.DataFrame, cfg: dict) -> list:
    out = []
    sides = {"long": (1,), "short": (-1,)}.get(cfg.get("direction"), (1, -1))
    from .archetypes import _mirror
    for sgn in sides:
        m = _mirror(df, sgn)
        m.attrs.update(df.attrs, _side=sgn)
        for od in _swing(m, cfg):
            if sgn < 0:
                od["side"] = -1
            out.append(od)
    return sorted(out, key=lambda x: x["i"])


def _peer_closes(df: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """Daily closes of the rule's peers (columns), ending where this market's bars end. Tests pass them as cfg['_peer_closes']."""
    if cfg.get("_peer_closes") is not None:
        fr = cfg["_peer_closes"]
    else:
        from ..book.walkforward import _W, load_bars
        peers = tuple(cfg["entry"]["peers"])
        key = (peers, str(_W.get("end")), df.attrs.get("group"))
        if key not in _PEERS:
            _PEERS[key] = pd.concat({p: load_bars(p, "1d", df.attrs.get("group", ""))["Close"] for p in peers}, axis=1)
        fr = _PEERS[key]
    fr = fr.sort_index().ffill()
    return fr[fr.index <= df.index.max()]


def _rotation_b3(df: pd.DataFrame, cfg: dict) -> list:
    e = cfg["entry"]
    k_top = int(e.get("top", 3))
    sym = df.attrs.get("symbol")
    closes = _peer_closes(df, cfg)
    if sym not in closes.columns:
        return []
    per = closes.index.tz_convert(None).to_period("M") if closes.index.tz is not None else closes.index.to_period("M")
    me = closes.index[np.r_[per[1:] != per[:-1], False]]  # last date of each month on the combined calendar; the latest month left out
    r252 = closes / closes.shift(252) - 1  # each row uses closes up to that date only
    above = closes > closes.rolling(210, min_periods=210).mean()
    a = atr(df)
    idx = df.index
    held, out, pending = False, [], None
    for t in me:
        r = r252.loc[t]
        ok = above.loc[t] & r.notna()
        top = set(r[ok].sort_values(ascending=False).index[:k_top])
        i = int(np.searchsorted(idx.values, t.to_datetime64(), side="right") - 1)
        if i < 0:
            continue
        if sym in top and not held:
            held, pending = True, i
        elif sym not in top and held:
            held = False
            if pending is not None and pending < len(df) - 1 and not np.isnan(a[pending]) and i + 1 < len(df):
                out.append({"i": pending, "side": 1, "type": "market", "stop_dist": 5 * float(a[pending]), "valid_until": pending + 1,
                            "exit_by": None, "max_bars": i - pending + 2, "exit_open": i + 1, "atr": float(a[pending])})
            pending = None
    if held and pending is not None and pending < len(df) - 1 and not np.isnan(a[pending]):  # still held: open at the end of the data
        out.append({"i": pending, "side": 1, "type": "market", "stop_dist": 5 * float(a[pending]), "valid_until": pending + 1,
                    "exit_by": None, "max_bars": None, "atr": float(a[pending])})
    return out


def _lowvol_rotation(df: pd.DataFrame, cfg: dict) -> list:
    """Round 29 (7 Dec 2026, before any run): at each month-end rank the peers by the standard deviation of daily log returns over the
    previous `lookback` sessions (closes up to that date only) and hold the `top` LOWEST. Bought at the next open (stop `stop_atr` ATR),
    sold at the open after the first month-end it is out of the set. No trend filter. Long only. Same mechanics as _rotation_b3."""
    e = cfg["entry"]
    k_top, n = int(e.get("top", 10)), int(e.get("lookback", 252))
    sym = df.attrs.get("symbol")
    closes = _peer_closes(df, cfg)
    if sym not in closes.columns:
        return []
    per = closes.index.tz_convert(None).to_period("M") if closes.index.tz is not None else closes.index.to_period("M")
    me = closes.index[np.r_[per[1:] != per[:-1], False]]  # the latest (running) month left out
    vol = np.log(closes).diff().rolling(n, min_periods=n).std()
    a = atr(df)
    idx = df.index
    held, out, pending = False, [], None
    k_stop = float(e.get("stop_atr", 5))
    for t in me:
        v = vol.loc[t].dropna()
        v = v[v > 0]
        low = set(v.sort_values().index[:k_top]) if len(v) >= k_top else set()
        i = int(np.searchsorted(idx.values, t.to_datetime64(), side="right") - 1)
        if i < 0:
            continue
        if sym in low and not held:
            held, pending = True, i
        elif sym not in low and held:
            held = False
            if pending is not None and pending < len(df) - 1 and not np.isnan(a[pending]) and i + 1 < len(df):
                out.append({"i": pending, "side": 1, "type": "market", "stop_dist": k_stop * float(a[pending]), "valid_until": pending + 1,
                            "exit_by": None, "max_bars": i - pending + 2, "exit_open": i + 1, "atr": float(a[pending])})
            pending = None
    if held and pending is not None and pending < len(df) - 1 and not np.isnan(a[pending]):
        out.append({"i": pending, "side": 1, "type": "market", "stop_dist": k_stop * float(a[pending]), "valid_until": pending + 1,
                    "exit_by": None, "max_bars": None, "atr": float(a[pending])})
    return out


def seasonal_scores(closes: pd.DataFrame, years_max: int = 20, years_min: int = 10) -> pd.DataFrame:
    """Round 34 (10 Dec 2026, before any run). Rows = each month-end date of the combined calendar (the running month left out);
    value = the peer's average return in the COMING calendar month over the most recent `years_max` earlier years whose month is
    complete (NaN under `years_min`). Uses month-end closes dated on or before the row's date only."""
    per = closes.index.tz_convert(None).to_period("M") if closes.index.tz is not None else closes.index.to_period("M")
    me = closes.index[np.r_[per[1:] != per[:-1], False]]
    mc = closes.loc[me]
    mret = mc / mc.shift(1) - 1  # the return of the month ending on that row (from the previous month-end close)
    mper = (me.tz_convert(None) if me.tz is not None else me).to_period("M")
    rows = {}
    for k, t in enumerate(me):
        nxt = mper[k] + 1
        past = mret.iloc[:k + 1][(mper[:k + 1].month == nxt.month) & (mper[:k + 1].year < nxt.year)].tail(years_max)
        n = past.notna().sum()
        rows[t] = past.mean().where(n >= years_min)
    return pd.DataFrame(rows).T.reindex(columns=closes.columns)


def _seasonal_rotation(df: pd.DataFrame, cfg: dict) -> list:
    """Round 34 (10 Dec 2026, before any run): hold the `top` peers with the highest seasonal score (seasonal_scores) at each
    month-end; bought at the next open (stop `stop_atr` ATR), sold at the open after the first month-end out of the set. Flags at the
    entry: trend = close above its `trend_sma`-day average at the signal; positive = its score above 0. Long only."""
    e = cfg["entry"]
    k_top, k_stop = int(e.get("top", 3)), float(e.get("stop_atr", 5))
    sym = df.attrs.get("symbol")
    closes = _peer_closes(df, cfg)
    if sym not in closes.columns:
        return []
    sc = seasonal_scores(closes, int(e.get("years_max", 20)), int(e.get("years_min", 10)))
    above = closes > closes.rolling(int(e.get("trend_sma", 210)), min_periods=int(e.get("trend_sma", 210))).mean()
    a = atr(df)
    idx = df.index
    held, out, pending, flags = False, [], None, None

    def _order(i_entry, fl, exit_i=None):
        od = {"i": i_entry, "side": 1, "type": "market", "stop_dist": k_stop * float(a[i_entry]), "valid_until": i_entry + 1,
              "exit_by": None, "max_bars": None, "atr": float(a[i_entry]), "flags": fl}
        if exit_i is not None:
            od.update(max_bars=exit_i - i_entry + 2, exit_open=exit_i + 1)
        return od

    for t in sc.index:
        s = sc.loc[t].dropna()
        top = set(s.sort_values(ascending=False).index[:k_top]) if len(s) >= k_top else set()
        i = int(np.searchsorted(idx.values, t.to_datetime64(), side="right") - 1)
        if i < 0:
            continue
        if sym in top and not held:
            held, pending = True, i
            flags = {"trend": bool(above.loc[t, sym]), "positive": bool(s[sym] > 0)}
        elif sym not in top and held:
            held = False
            if pending is not None and pending < len(df) - 1 and not np.isnan(a[pending]) and i + 1 < len(df):
                out.append(_order(pending, flags, i))
            pending = None
    if held and pending is not None and pending < len(df) - 1 and not np.isnan(a[pending]):
        out.append(_order(pending, flags))
    return out


def _xs_reversal_week(df: pd.DataFrame, cfg: dict) -> list:
    """Round 37 (11 Dec 2026, before any run): at each week's last session on the peers' combined calendar (the running week left
    out), rank the peers by their `lookback`-session return (closes up to that date only) and hold the `top` WORST (cross-sectional
    short-term reversal). Bought at the next open (stop `stop_atr` ATR), sold at the open after the first week-end it is out of the
    set. Flags at the entry: trend = close above its `trend_sma`-day average; down = its own lookback return below 0. Long only."""
    e = cfg["entry"]
    k_top, n, k_stop = int(e.get("top", 3)), int(e.get("lookback", 5)), float(e.get("stop_atr", 3))
    sym = df.attrs.get("symbol")
    closes = _peer_closes(df, cfg)
    if sym not in closes.columns:
        return []
    ix = closes.index.tz_convert(None) if closes.index.tz is not None else closes.index
    per = ix.to_period("W")
    we = closes.index[np.r_[per[1:] != per[:-1], False]]  # last session of each week; the latest (running) week left out
    ret = closes / closes.shift(n) - 1
    sma = int(e.get("trend_sma", 200))
    above = closes > closes.rolling(sma, min_periods=sma).mean()
    a = atr(df)
    idx = df.index
    held, out, pending, flags = False, [], None, None

    def _order(i_entry, fl, exit_i=None):
        od = {"i": i_entry, "side": 1, "type": "market", "stop_dist": k_stop * float(a[i_entry]), "valid_until": i_entry + 1,
              "exit_by": None, "max_bars": None, "atr": float(a[i_entry]), "flags": fl}
        if exit_i is not None:
            od.update(max_bars=exit_i - i_entry + 2, exit_open=exit_i + 1)
        return od

    for t in we:
        r = ret.loc[t].dropna()
        low = set(r.sort_values().index[:k_top]) if len(r) >= max(k_top * 2, 6) else set()
        i = int(np.searchsorted(idx.values, t.to_datetime64(), side="right") - 1)
        if i < 0:
            continue
        if sym in low and not held:
            if np.isnan(a[i]):
                continue
            held, pending = True, i
            flags = {"trend": bool(above.loc[t, sym]), "down": bool(r[sym] < 0)}
        elif sym not in low and held:
            held = False
            if pending is not None and pending < len(df) - 1 and i + 1 < len(df):
                out.append(_order(pending, flags, i))
            pending = None
    if held and pending is not None and pending < len(df) - 1:
        out.append(_order(pending, flags))
    return out


def lt_reversal_scores(closes: pd.DataFrame, far: int = 60, near: int = 12, min_peers: int = 20) -> tuple:
    """Round 45 (20 Dec 2026, before any run). Rows = each month-end date of the combined calendar (the running month left out).
    score = the peer's return from its month-end close `far` month-ends back to its close `near` month-ends back (the negative of
    Asness, Moskowitz and Pedersen's value proxy); rec = its return over the last `near` month-ends. Month-end closes dated on or
    before the row's date only. Rows with fewer than `min_peers` scores are NaN."""
    per = closes.index.tz_convert(None).to_period("M") if closes.index.tz is not None else closes.index.to_period("M")
    me = closes.index[np.r_[per[1:] != per[:-1], False]]
    mc = closes.loc[me]
    score = mc.shift(near) / mc.shift(far) - 1
    rec = mc / mc.shift(near) - 1
    thin = score.notna().sum(axis=1) < min_peers
    score[thin] = np.nan
    return score, rec


def _lt_reversal(df: pd.DataFrame, cfg: dict) -> list:
    """Round 45 (20 Dec 2026, before any run): long-term reversal / 'value everywhere' across equity ETFs. At each month-end hold
    the `top` peers with the LOWEST lt_reversal_scores (the worst return from 60 to 12 months ago); bought at the next open (stop
    `stop_atr` ATR), sold at the open after the first month-end out of the set. A stopped-out ETF is not re-bought until it has left
    the set and come back. Flags at the entry: trend = close above its `trend_sma`-day average; recovering = its own last-12-month
    return above 0. Long only."""
    e = cfg["entry"]
    k_top, k_stop = int(e.get("top", 10)), float(e.get("stop_atr", 5))
    sym = df.attrs.get("symbol")
    closes = _peer_closes(df, cfg)
    if sym not in closes.columns:
        return []
    sc, rec = lt_reversal_scores(closes, int(e.get("far", 60)), int(e.get("near", 12)), int(e.get("min_peers", 20)))
    sma = int(e.get("trend_sma", 210))
    above = closes > closes.rolling(sma, min_periods=sma).mean()
    a = atr(df)
    idx = df.index
    held, out, pending, flags = False, [], None, None

    def _order(i_entry, fl, exit_i=None):
        od = {"i": i_entry, "side": 1, "type": "market", "stop_dist": k_stop * float(a[i_entry]), "valid_until": i_entry + 1,
              "exit_by": None, "max_bars": None, "atr": float(a[i_entry]), "flags": fl}
        if exit_i is not None:
            od.update(max_bars=exit_i - i_entry + 2, exit_open=exit_i + 1)
        return od

    for t in sc.index:
        s = sc.loc[t].dropna()
        low = set(s.sort_values().index[:k_top]) if len(s) >= k_top else set()
        i = int(np.searchsorted(idx.values, t.to_datetime64(), side="right") - 1)
        if i < 0:
            continue
        if sym in low and not held:
            if np.isnan(a[i]):
                continue
            held, pending = True, i
            flags = {"trend": bool(above.loc[t, sym]), "recovering": bool(rec.loc[t, sym] > 0)}
        elif sym not in low and held:
            held = False
            if pending is not None and pending < len(df) - 1 and i + 1 < len(df):
                out.append(_order(pending, flags, i))
            pending = None
    if held and pending is not None and pending < len(df) - 1:
        out.append(_order(pending, flags))
    return out


_COT: dict = {}
COT_FILE = "data/lib_cache/cot_full.pkl"  # quantscreen.lib.data.cot.history(1995..2026), CFTC legacy futures-only, stamped public_utc


def _cot_table(cfg: dict) -> pd.DataFrame:
    """CFTC COT legacy rows for the rule's markets (tests pass them as cfg['_cot']): code, as_of, comm_long, comm_short, public_utc,
    public_uncertain. Read from the local cache written by quantscreen.lib.data.cot.history (gitignored, rebuildable)."""
    if cfg.get("_cot") is not None:
        return cfg["_cot"]
    if "t" not in _COT:
        from pathlib import Path
        f = Path(__file__).resolve().parents[2] / COT_FILE
        if not f.exists():
            from ..lib.data import cot
            cot.history(list(range(1995, pd.Timestamp.now().year + 1))).to_pickle(f)
        _COT["t"] = pd.read_pickle(f)
    return _COT["t"]


def _cot_pressure(df: pd.DataFrame, cfg: dict) -> list:
    """Round 38 (12 Dec 2026, before any run): commodity hedging pressure (Bessembinder 1992; de Roon, Nijman and Veld 2000;
    Basu and Miffre 2013). Hedgers' short share hp = commercial short / (commercial long + commercial short) from each market's
    latest CFTC legacy release. At each weekly release (public_utc; shutdown weeks `public_uncertain` skipped), rank the markets
    with a usable release in the last 10 days (at least `min_ranked`): hold the `top` highest hp LONG and the `top` lowest hp SHORT.
    The signal bar is this market's last session on or before the release's New York date; the order fills at the NEXT session's
    open, which is always after the release. Out at the open after the first release whose ranking drops it; stop `stop_atr` ATR(14).
    Flags at the entry: long = the trade is the long side; trend = the close vs its `trend_sma`-day average agrees with the side."""
    e = cfg["entry"]
    k_top, k_stop, sma, need = int(e.get("top", 4)), float(e.get("stop_atr", 5)), int(e.get("trend_sma", 200)), int(e.get("min_ranked", 10))
    codes = {str(k): str(v) for k, v in e["cot_codes"].items()}
    sym = df.attrs.get("symbol")
    if sym not in codes or len(df) < 30:
        return []
    t = _cot_table(cfg)
    t = t[t["code"].isin(set(codes.values())) & ~t["public_uncertain"].astype(bool)].copy()
    tot = (t["comm_long"] + t["comm_short"]).astype(float)
    t = t[tot > 0]
    t["hp"] = t["comm_short"].astype(float) / (t["comm_long"] + t["comm_short"]).astype(float)
    t["day"] = pd.to_datetime(t["public_utc"], utc=True).dt.tz_convert("America/New_York").dt.tz_localize(None).dt.normalize()
    sym_of = {v: k for k, v in codes.items()}
    t["sym"] = t["code"].map(sym_of)
    t = t.sort_values("day")
    idx = df.index.tz_convert(None) if df.index.tz is not None else df.index
    days = idx.normalize().values
    last_day = days[-1]
    c = df["Close"].to_numpy(float)
    ma = pd.Series(c).rolling(sma, min_periods=sma).mean().to_numpy()
    a = atr(df)
    held, out, pending, side, flags = False, [], None, 0, None

    def _order(i_entry, sd, fl, exit_i=None):
        od = {"i": i_entry, "side": sd, "type": "market", "stop_dist": k_stop * float(a[i_entry]), "valid_until": i_entry + 1,
              "exit_by": None, "max_bars": None, "atr": float(a[i_entry]), "flags": fl}
        if exit_i is not None:
            od.update(max_bars=exit_i - i_entry + 2, exit_open=exit_i + 1)
        return od

    for d in t["day"].drop_duplicates():
        if d > last_day:
            break
        win = t[(t["day"] <= d) & (t["day"] > d - pd.Timedelta(days=10))].drop_duplicates("sym", keep="last")
        if len(win) < max(need, 2 * k_top):
            continue
        r = win.set_index("sym")["hp"].sort_values()
        longs, shorts = set(r.index[-k_top:]), set(r.index[:k_top])
        want = 1 if sym in longs else (-1 if sym in shorts else 0)
        i = int(np.searchsorted(days, np.datetime64(d), side="right") - 1)
        if i < 0:
            continue
        if held and want != side:
            held = False
            if pending is not None and pending < len(df) - 1 and i + 1 < len(df):
                out.append(_order(pending, side, flags, i))
            pending = None
        if want and not held:
            if np.isnan(a[i]) or i >= len(df) - 1:
                continue
            held, pending, side = True, i, want
            flags = {"long": want == 1, "trend": bool(not np.isnan(ma[i]) and (c[i] - ma[i]) * want > 0)}
    if held and pending is not None and pending < len(df) - 1:
        out.append(_order(pending, side, flags))
    return out


_EARN: dict = {}
EARN_FILE = "data/lib_cache/earnings.pkl"  # quantscreen.lib.data.yahoo_events.earnings per Nasdaq-100 stock, stamped public_utc (gitignored)


def _earn_table(cfg: dict, sym: str) -> pd.DataFrame:
    """Earnings reports for one stock (tests pass a table as cfg['_earn']): public_utc, surprise_pct."""
    if cfg.get("_earn") is not None:
        t = cfg["_earn"]
        return t[t["symbol"] == sym] if "symbol" in t else t
    if "t" not in _EARN:
        from pathlib import Path
        f = Path(__file__).resolve().parents[2] / EARN_FILE
        _EARN["t"] = pd.read_pickle(f) if f.exists() else {}
    return _EARN["t"].get(sym, pd.DataFrame(columns=["public_utc", "surprise_pct"]))


def _pead_hold(df: pd.DataFrame, cfg: dict) -> list:
    """Round 39 (13 Dec 2026, before any run): post-earnings-announcement drift held about a quarter (Ball and Brown 1968;
    Bernard and Thomas 1989; Chan, Jegadeesh and Lakonishok 1996; Brandt, Kishore, Santa-Clara and Venkatachalam 2008, the
    earnings-announcement return). The reaction session is the first daily session whose 16:00 New York close comes AFTER the
    report's public time (before the open or during the day: that session; after the close or unknown time: the next one). If that
    session closed at least `min_move_atr` ATR(14, sessions before it) above the previous close, buy at the NEXT session's open
    (day +2), stop `stop_atr` ATR(14) at the signal, sell at the open `hold` sessions after the fill. One position at a time per stock.
    Flags at the signal: beat = the reported EPS beat the estimate (surprise_pct > 0, public with the report); trend = the close is
    above its `trend_sma`-day average."""
    e = cfg["entry"]
    k_move, k_stop, hold, sma = float(e.get("min_move_atr", 1.0)), float(e.get("stop_atr", 5)), int(e.get("hold", 60)), int(e.get("trend_sma", 200))
    sym = df.attrs.get("symbol")
    if len(df) < 30:
        return []
    t = _earn_table(cfg, sym)
    if t is None or not len(t):
        return []
    t = t.dropna(subset=["public_utc"]).drop_duplicates("public_utc").sort_values("public_utc")
    idx = df.index.tz_convert(None) if df.index.tz is not None else df.index
    closes_utc = (pd.DatetimeIndex(idx.normalize()).tz_localize("America/New_York") + pd.Timedelta(hours=16)).tz_convert("UTC")
    c = df["Close"].to_numpy(float)
    ma = pd.Series(c).rolling(sma, min_periods=sma).mean().to_numpy()
    a = atr(df)  # a[i] uses bars up to i; the move is scaled by a[i - 1] (sessions before the reaction)
    n, out, busy = len(df), [], -1
    for _, ev in t.iterrows():
        p = pd.Timestamp(ev["public_utc"])
        p = p.tz_localize("UTC") if p.tz is None else p.tz_convert("UTC")
        i = int(closes_utc.searchsorted(p, side="right"))  # first session whose close is strictly after the report
        if i < 1 or i >= n - 1 or i <= busy:
            continue
        if np.isnan(a[i - 1]) or a[i - 1] <= 0 or np.isnan(a[i]):
            continue
        if (c[i] - c[i - 1]) / a[i - 1] < k_move:
            continue
        sp = ev.get("surprise_pct")
        flags = {"beat": bool(sp is not None and not pd.isna(sp) and float(sp) > 0), "trend": bool(not np.isnan(ma[i]) and c[i] > ma[i])}
        od = {"i": i, "side": 1, "type": "market", "stop_dist": k_stop * float(a[i]), "valid_until": i + 1, "exit_by": None,
              "max_bars": None, "atr": float(a[i]), "flags": flags}
        if i + 1 + hold < n:
            od.update(max_bars=hold + 2, exit_open=i + 1 + hold)
        out.append(od)
        busy = i + 1 + hold
    return out


def _rebal_monthend(df: pd.DataFrame, cfg: dict) -> list:
    e = cfg["entry"]
    n_before, th, big = int(e.get("days_before", 4)), float(e.get("threshold", 0.02)), float(e.get("big", 0.04))
    k = float(e.get("stop_atr", 2.0))
    if len(df) < 30:
        return []
    a = atr(df)
    idx = df.index.tz_convert(None) if df.index.tz is not None else df.index
    days = idx.normalize()
    per = idx.to_period("M")
    o, c = df["Open"].to_numpy(float), df["Close"].to_numpy(float)
    fr = _peer_closes(df, cfg)
    fi = (fr.index.tz_convert(None) if fr.index.tz is not None else fr.index).normalize()
    fr = pd.DataFrame(fr.to_numpy(float), index=fi, columns=fr.columns)
    fr = fr[~fr.index.duplicated(keep="last")].sort_index().ffill()
    stock, bond = [str(x) for x in e["peers"][:2]]
    pmon = fr.index.to_period("M")
    prev_end = fr.groupby(pmon).last().shift(1)  # each month's base: the last close of the month before (dated in that month)
    ends = np.nonzero(np.r_[per[1:] != per[:-1], False])[0]  # month's last session (the next bar opens a new month)
    out = []
    for t in ends:
        i = int(t - n_before)
        if i < 1 or per[i] != per[t] or np.isnan(a[i]) or o[i + 1] == c[i]:
            continue
        upto = fr[fr.index <= days[i]]
        if upto.empty or per[i] not in prev_end.index:
            continue
        now, base = upto.iloc[-1], prev_end.loc[per[i]]
        if upto.index[-1].to_period("M") != per[i] or base.isna().any() or now.isna().any():
            continue
        spread = (now[stock] / base[stock] - 1) - (now[bond] / base[bond] - 1)
        if abs(spread) <= th:
            continue
        out.append({"i": i, "side": -1 if spread > 0 else 1, "type": "market", "stop_dist": k * float(a[i]), "valid_until": i + 1,
                    "exit_by": int(t), "max_bars": int(t - i), "atr": float(a[i]),
                    "flags": {"big_spread": bool(abs(spread) > big)}, "spread": float(spread)})
    return out


def _us_lead_month(df: pd.DataFrame, cfg: dict) -> list:
    """Round 40 (14 Dec 2026, before any run): the US lead (Rapach, Strauss and Zhou 2013, J Finance 68(4): lagged US returns
    predict other countries' index returns; Hong, Torous and Valkanov 2007: gradual information diffusion). At each month's last
    session on the peers' combined calendar (the running month left out; closes forward-filled, only closes up to that date), the
    lead peer's (`peers[0]`, ^GSPC) return over the month (vs the previous month-end) above 0 -> hold this market: bought at its next
    open after that date (its next session opens after the US close), stop `stop_atr` ATR(14); sold at the open after the first
    month-end where the lead's month return is <= 0. A back-filled entry open (equal to the previous close) is skipped. Flags at the
    entry: lag = this market's own month return below the lead's; trend = its close above its `trend_sma`-day average. Long only."""
    e = cfg["entry"]
    k_stop, sma = float(e.get("stop_atr", 5)), int(e.get("trend_sma", 210))
    sym = df.attrs.get("symbol")
    closes = _peer_closes(df, cfg)
    lead = str(e["peers"][0])
    if sym not in closes.columns or sym == lead:
        return []
    ix = closes.index.tz_convert(None) if closes.index.tz is not None else closes.index
    per = ix.to_period("M")
    me = closes.index[np.r_[per[1:] != per[:-1], False]]
    mret = closes.loc[me] / closes.loc[me].shift(1) - 1
    above = closes > closes.rolling(sma, min_periods=sma).mean()
    a = atr(df)
    o, c = df["Open"].to_numpy(float), df["Close"].to_numpy(float)
    idx = df.index
    held, out, pending, flags = False, [], None, None

    def _order(i_entry, fl, exit_i=None):
        od = {"i": i_entry, "side": 1, "type": "market", "stop_dist": k_stop * float(a[i_entry]), "valid_until": i_entry + 1,
              "exit_by": None, "max_bars": None, "atr": float(a[i_entry]), "flags": fl}
        if exit_i is not None:
            od.update(max_bars=exit_i - i_entry + 2, exit_open=exit_i + 1)
        return od

    for t in me:
        r = mret.loc[t]
        on = bool(pd.notna(r[lead]) and r[lead] > 0)
        i = int(np.searchsorted(idx.values, t.to_datetime64(), side="right") - 1)
        if i < 0:
            continue
        if on and not held:
            if i + 1 >= len(df) or np.isnan(a[i]) or o[i + 1] == c[i] or pd.isna(r[sym]):
                continue
            held, pending = True, i
            flags = {"lag": bool(r[sym] < r[lead]), "trend": bool(above.loc[t, sym])}
        elif not on and held:
            held = False
            if pending is not None and i + 1 < len(df):
                out.append(_order(pending, flags, i))
            pending = None
    if held and pending is not None:
        out.append(_order(pending, flags))
    return out


def _fomc_windows(cal: pd.DatetimeIndex, meetings) -> list:
    """Even weeks of the FOMC cycle (Cieslak, Morse and Vissing-Jorgensen 2019) on the US trading calendar `cal` (UTC dates):
    for each scheduled decision day at position p, windows of US trading days [p-1, p+3] (week 0), [p+10, p+14] (week 2),
    [p+20, p+24] (week 4), [p+30, p+34] (week 6), each cut before the next meeting's week 0. -> [(first_day, last_day, week)].
    Only the scheduled calendar and the existence of trading days are used (both known in advance), never prices."""
    days = pd.DatetimeIndex(cal).normalize()
    md = sorted(pd.Timestamp(m, tz=days.tz) if days.tz is not None and pd.Timestamp(m).tzinfo is None else pd.Timestamp(m) for m in meetings)
    pos = [int(np.searchsorted(days.values, m.to_datetime64())) for m in md]
    pos = [p for p, m in zip(pos, md) if p < len(days) and days[p] == m]  # decision days inside the calendar
    out = []
    for k, p in enumerate(pos):
        nxt = pos[k + 1] - 1 if k + 1 < len(pos) else None  # the next week 0 starts here
        for wk, (a, b) in ((0, (-1, 3)), (2, (10, 14)), (4, (20, 24)), (6, (30, 34))):
            lo, hi = p + a, p + b
            if nxt is not None:
                hi = min(hi, nxt - 1)
            if lo < 0 or hi >= len(days) or hi < lo:
                continue
            out.append((days[lo], days[hi], wk))
    return out


def _fomc_cycle(df: pd.DataFrame, cfg: dict) -> list:
    """Round 41 (15 Dec 2026, before any run): the FOMC-cycle equity premium (Cieslak, Morse and Vissing-Jorgensen 2019, J Finance
    74(5), 'Stock returns over the FOMC cycle': the equity premium is earned in even weeks of the cycle, in the US and abroad).
    Hold this index over each even-week window (on the US trading calendar of `peers[0]`, from scheduled decision days in
    `dates_file`): bought at its first session's open on or after the window's first day (signal = its last session before
    that day), sold at the open of its first session after the window's last day; stop `stop_atr` ATR(14) (stop first).
    A back-filled entry open (equal to the previous close) is skipped. Flags at the signal bar: week0 = the announcement week;
    trend = close above its `trend_sma`-day average. Long only."""
    e = cfg["entry"]
    k_stop, sma = float(e.get("stop_atr", 3)), int(e.get("trend_sma", 200))
    meetings = cfg.get("_fomc_dates")
    if meetings is None:
        from pathlib import Path
        f = Path(__file__).resolve().parents[2] / e["dates_file"]
        meetings = pd.read_csv(f)["decision_date"].tolist()
    closes = _peer_closes(df, cfg)
    lead = str(e["peers"][0])
    cal = closes[lead].dropna().index
    if cal.tz is None:
        cal = cal.tz_localize("UTC")
    a = atr(df)
    o, c = df["Open"].to_numpy(float), df["Close"].to_numpy(float)
    ma = pd.Series(c).rolling(sma, min_periods=sma).mean().to_numpy()
    d = df.index.normalize()
    dv = d.values
    out = []
    for lo, hi, wk in _fomc_windows(cal, meetings):
        ent = int(np.searchsorted(dv, lo.to_datetime64(), side="left"))  # first session on/after the window's first day
        ex = int(np.searchsorted(dv, hi.to_datetime64(), side="right"))  # first session after the window's last day
        i = ent - 1
        if i < 0 or ent >= len(df) or ex >= len(df) or ex <= ent or np.isnan(a[i]) or o[ent] == c[i]:
            continue
        if d[ent] > hi:  # no session of this market inside the window
            continue
        out.append({"i": i, "side": 1, "type": "market", "stop_dist": k_stop * float(a[i]), "valid_until": i + 1,
                    "exit_by": None, "max_bars": ex - i + 1, "exit_open": ex, "atr": float(a[i]),
                    "flags": {"week0": wk == 0, "trend": bool(not np.isnan(ma[i]) and c[i] > ma[i])}})
    return out


def _oil_month(df: pd.DataFrame, cfg: dict) -> list:
    """Round 42 (16 Dec 2026, before any run): 'Striking oil' (Driesprong, Jacobsen and Maat 2008, J Financial Economics 89(2):
    oil price rises predict LOWER stock market returns in the following month across developed markets; investors under-react
    to oil news). At each month's last session on the peers' combined calendar (the running month left out; closes forward-filled,
    only closes up to that date), the oil peer's (`peers[0]`, CL=F) return over the month (vs the previous month-end): below 0 ->
    long this index for the next month, above 0 -> short. Bought / sold at this market's next open after that date (its first
    session after the month-end), stop `stop_atr` ATR(14) at the signal (stop first), closed at the close of this market's
    second-to-last session on or before the NEXT month-end (the engine holds one position per market, so the next month's trade
    can start at the following open). One trade per month (each month is its own signal; the exit is fixed in advance by the
    calendar, never by later prices). A back-filled entry open (equal to the previous close) is skipped.
    Flags at the signal: long = the long side; trend = the index's close on the trade's side of its `trend_sma`-day average."""
    e = cfg["entry"]
    k_stop, sma = float(e.get("stop_atr", 5)), int(e.get("trend_sma", 200))
    sym = df.attrs.get("symbol")
    closes = _peer_closes(df, cfg)
    oil = str(e["peers"][0])
    if oil not in closes.columns or len(df) < 30:
        return []
    ix = closes.index.tz_convert(None) if closes.index.tz is not None else closes.index
    per = ix.to_period("M")
    me = closes.index[np.r_[per[1:] != per[:-1], False]]  # the month's last date; the latest (running) month left out
    px = closes[oil].loc[me]
    mret = (px / px.shift(1) - 1).where((px > 0) & (px.shift(1) > 0))
    a = atr(df)
    o, c = df["Open"].to_numpy(float), df["Close"].to_numpy(float)
    ma = pd.Series(c).rolling(sma, min_periods=sma).mean().to_numpy()
    iv = df.index.values
    sig = [(int(np.searchsorted(iv, t.to_datetime64(), side="right") - 1), mret.loc[t]) for t in me]
    out = []
    for k in range(len(sig) - 1):
        i, r = sig[k]
        j = sig[k + 1][0]  # this market's last session on or before the next month-end; the trade closes at j - 1's close
        if i < 0 or pd.isna(r) or r == 0 or i + 1 >= len(df) or j >= len(df) or j - 1 < i + 2:
            continue
        if np.isnan(a[i]) or o[i + 1] == c[i]:
            continue
        side = 1 if r < 0 else -1
        out.append({"i": i, "side": side, "type": "market", "stop_dist": k_stop * float(a[i]), "valid_until": i + 1,
                    "exit_by": j - 1, "max_bars": None, "atr": float(a[i]),
                    "flags": {"long": side == 1, "trend": bool(not np.isnan(ma[i]) and (c[i] - ma[i]) * side > 0)},
                    "oil_month_r": float(r)})
    return out


def _bond_lead_month(df: pd.DataFrame, cfg: dict) -> list:
    """Round 43 (17 Dec 2026, before any run): cross-asset time-series momentum, bonds leading stocks (Pitkajarvi, Suominen and
    Vaittinen 2020, J Financial Economics 136(1), 'Cross-asset signals and time series momentum': a positive past-12-month
    government bond return predicts higher equity returns, a negative one lower, across markets). At each month's last session on
    the peers' combined calendar (the running month left out; closes forward-filled, only closes up to that date), the bond peer's
    (`peers[0]`, IEF: 7-10 year Treasuries, dividend-adjusted) return over the last `lookback_months` month-ends: above 0 -> long
    this index for the next month, below 0 -> short. Bought / sold at this market's next open after that date, stop `stop_atr`
    ATR(14) at the signal (stop first), closed at the close of this market's second-to-last session on or before the NEXT month-end
    (exit fixed by the calendar). One trade per month. A back-filled entry open (equal to the previous close) is skipped.
    Flags at the signal: long = the long side; own = the index's own return over the last `own_bars` sessions has the trade's sign
    (the paper's own-asset momentum agreeing)."""
    e = cfg["entry"]
    k_stop, look, own_n = float(e.get("stop_atr", 5)), int(e.get("lookback_months", 12)), int(e.get("own_bars", 252))
    closes = _peer_closes(df, cfg)
    bond = str(e["peers"][0])
    if bond not in closes.columns or len(df) < 30:
        return []
    ix = closes.index.tz_convert(None) if closes.index.tz is not None else closes.index
    per = ix.to_period("M")
    me = closes.index[np.r_[per[1:] != per[:-1], False]]  # the month's last date; the latest (running) month left out
    px = closes[bond].loc[me]
    bret = (px / px.shift(look) - 1).where((px > 0) & (px.shift(look) > 0))
    a = atr(df)
    o, c = df["Open"].to_numpy(float), df["Close"].to_numpy(float)
    iv = df.index.values
    sig = [(int(np.searchsorted(iv, t.to_datetime64(), side="right") - 1), bret.loc[t]) for t in me]
    out = []
    for k in range(len(sig) - 1):
        i, r = sig[k]
        j = sig[k + 1][0]
        if i < 0 or pd.isna(r) or r == 0 or i + 1 >= len(df) or j >= len(df) or j - 1 < i + 2:
            continue
        if np.isnan(a[i]) or o[i + 1] == c[i]:
            continue
        side = 1 if r > 0 else -1
        own = bool(i >= own_n and c[i - own_n] > 0 and (c[i] / c[i - own_n] - 1) * side > 0)
        out.append({"i": i, "side": side, "type": "market", "stop_dist": k_stop * float(a[i]), "valid_until": i + 1,
                    "exit_by": j - 1, "max_bars": None, "atr": float(a[i]),
                    "flags": {"long": side == 1, "own": own}, "bond_r": float(r)})
    return out


def _earn_premium(df: pd.DataFrame, cfg: dict) -> list:
    """Round 44 (19 Dec 2026, before any run): the earnings-announcement premium (Beaver 1968; Frazzini and Lamont 2007,
    'The earnings announcement premium and trading volume'; Barber, De George, Lehavy and Trueman 2013, JFE, 'The earnings
    announcement premium around the globe'): stocks earn more in the days around their scheduled reports. The report date is
    PREDICTED from the report about a year earlier (its public date + `lag_days`), never taken from the actual next report.
    Signal = the close `pre` sessions before the first session on or after the predicted date, provided no report has been
    public since `quiet_days` after the reference report (closes up to the signal only). Buy at the next open, stop `stop_atr`
    ATR(14); sell at the open after the reaction session (the first session whose 16:00 New York close is after the next report's
    public time, i.e. once the report is out), or at the close `max_hold` sessions after the fill if no report comes. One position at
    a time. Flag at the signal: beat_last = the latest report public by the signal's close beat its estimate. Long only."""
    e = cfg["entry"]
    pre, max_hold, k_stop = int(e.get("pre", 5)), int(e.get("max_hold", 15)), float(e.get("stop_atr", 5))
    lag, quiet = pd.Timedelta(days=int(e.get("lag_days", 364))), pd.Timedelta(days=int(e.get("quiet_days", 300)))
    sym = df.attrs.get("symbol")
    if len(df) < 30:
        return []
    t = _earn_table(cfg, sym)
    if t is None or not len(t):
        return []
    t = t.dropna(subset=["public_utc"]).copy()
    t["public_utc"] = pd.to_datetime(t["public_utc"], utc=True)
    t = t.drop_duplicates("public_utc").sort_values("public_utc").reset_index(drop=True)
    pub = pd.DatetimeIndex(t["public_utc"])
    surprise = t["surprise_pct"].to_numpy(float) if "surprise_pct" in t else np.full(len(t), np.nan)
    idx = df.index.tz_convert(None) if df.index.tz is not None else df.index
    days = pd.DatetimeIndex(idx.normalize())
    closes_utc = (days.tz_localize("America/New_York") + pd.Timedelta(hours=16)).tz_convert("UTC")
    a = atr(df)
    n, out, busy = len(df), [], -1
    for k in range(len(pub)):
        pred = (pub[k] + lag).tz_convert(None).normalize()
        s = int(days.searchsorted(pred, side="left"))  # first session on or after the predicted date
        i = s - pre  # signal bar; the fill is the next open
        if i < 1 or i + 1 >= n or i <= busy or np.isnan(a[i]) or a[i] <= 0:
            continue
        known = pub <= closes_utc[i]  # reports public by the signal's close
        if ((pub > pub[k] + quiet) & known).any():
            continue  # the next report is already out (an earlier date than predicted): no pre-report window left
        if closes_utc[i] < pub[k]:
            continue  # the reference report itself is not public yet
        last = int(np.flatnonzero(known)[-1])
        beat = bool(not np.isnan(surprise[last]) and surprise[last] > 0)
        od = {"i": i, "side": 1, "type": "market", "stop_dist": k_stop * float(a[i]), "valid_until": i + 1, "exit_by": None,
              "max_bars": max_hold + 1, "atr": float(a[i]), "flags": {"beat_last": beat}}
        nxt = np.flatnonzero(~known)  # the exit waits for the first report published after the signal's close
        end = i + 1 + max_hold
        if len(nxt):
            r = int(closes_utc.searchsorted(pub[nxt[0]], side="right"))  # reaction session
            if r + 1 <= end and r + 1 < n:
                od["exit_open"] = max(r + 1, i + 2)
                end = od["exit_open"]
        out.append(od)
        busy = end
    return out


def _hv_premium(df: pd.DataFrame, cfg: dict) -> list:
    """Round 47 (24 Dec 2026, strategy lab, before any run): the high-volume return premium (Gervais, Kaniel and Mingelgrin 2001,
    'The high-volume return premium', Journal of Finance 56(3); Kaniel, Ozoguz and Starks 2012, JFE, across 41 countries): a stock
    whose trading volume is unusually high on one day tends to earn more over the following month (more visibility, more buyers).
    Signal = a completed session whose volume is above every one of the previous `lookback` - 1 (49) sessions' volumes, all of them
    positive (volumes up to the signal bar only). Buy at the next open, stop `stop_atr` (5) ATR(14) up to the signal bar; out at the
    close `hold` (20) sessions after the fill. One position at a time per stock. Flag at the signal: up_day = the signal session closed
    above the session before. Long only."""
    e = cfg["entry"]
    lb, hold, k_stop = int(e.get("lookback", 50)), int(e.get("hold", 20)), float(e.get("stop_atr", 5))
    if len(df) < lb + 30 or "Volume" not in df:
        return []
    v = df["Volume"].to_numpy(float)
    c = df["Close"].to_numpy(float)
    a = atr(df)
    prev = pd.Series(v).shift(1).rolling(lb - 1, min_periods=lb - 1)
    pmax, pmin = prev.max().to_numpy(), prev.min().to_numpy()
    n, out, busy = len(df), [], -1
    for i in range(lb, n - 1):
        if i <= busy or np.isnan(pmax[i]) or not (pmin[i] > 0) or not (v[i] > pmax[i]):
            continue
        if np.isnan(a[i]) or a[i] <= 0:
            continue
        out.append({"i": i, "side": 1, "type": "market", "stop_dist": k_stop * float(a[i]), "valid_until": i + 1, "exit_by": None,
                    "max_bars": hold + 1, "atr": float(a[i]), "flags": {"up_day": bool(c[i] > c[i - 1])}})
        busy = i + 1 + hold
    return out


def _dip_hold(df: pd.DataFrame, cfg: dict) -> list:
    """Round 48 (26 Dec 2026, strategy lab, before any run): E20's dip entry with a longer hold and a wider stop, for Invest shares.
    Entry as dip_buy_e20: a completed close above its 200-day average with RSI(2) (Wilder) under `rsi2_below` (10): buy at the next
    open. Stop `stop_atr` (4) ATR(14) up to the signal bar. Exit at the open after the first close above the highest high of the
    `exit_high_days` (10) sessions before that close (the dip has recovered), else at the close of bar `max_days` (40) after the signal.
    One position at a time per market (the next signal must come after this trade's exit bar). Long only."""
    e = cfg["entry"]
    c, h = df["Close"].to_numpy(float), df["High"].to_numpy(float)
    a = atr(df)
    sma = df["Close"].rolling(200, min_periods=200).mean().to_numpy()
    r2 = _rsi_wilder(c, 2)
    hold, nh = int(e.get("max_days", 40)), int(e.get("exit_high_days", 10))
    prev_hi = pd.Series(h).shift(1).rolling(nh, min_periods=nh).max().to_numpy()  # highest high of the nh sessions before bar k
    out, busy = [], -1
    for i in np.nonzero((c > sma) & (r2 < e.get("rsi2_below", 10)))[0]:
        if i <= busy or np.isnan(a[i]) or a[i] <= 0 or i >= len(df) - 1:
            continue
        od = {"i": int(i), "side": 1, "type": "market", "stop_dist": float(e.get("stop_atr", 4)) * float(a[i]), "valid_until": int(i) + 1,
              "exit_by": None, "max_bars": hold, "atr": float(a[i])}  # fill bar i+1; time exit at the close of bar i+hold
        end = i + hold
        for k in range(i + 1, min(i + hold, len(df) - 1) + 1):
            if np.isfinite(prev_hi[k]) and c[k] > prev_hi[k]:  # recovery seen on bar k's close: sold at bar k+1's open
                if k + 1 <= i + hold:
                    od["exit_open"] = k + 1
                    end = k + 1
                break
        out.append(od)
        busy = end
    return out


def new_moons(start: str, end: str) -> list:
    """Mean new moons (Meeus, Astronomical Algorithms ch. 49, mean phase: JDE = 2451550.09766 + 29.530588861 k), as UTC dates.
    Astronomical arithmetic only, known centuries in advance; the mean phase is within about 14 hours of the true one."""
    t0, t1 = pd.Timestamp(start, tz="UTC"), pd.Timestamp(end, tz="UTC")
    epoch = pd.Timestamp("2000-01-06 14:20:39", tz="UTC")  # JDE 2451550.09766 (TT, ~1 min from UTC: immaterial for dates)
    syn = 29.530588861
    k0 = int(np.floor((t0 - epoch) / pd.Timedelta(days=syn))) - 1
    k1 = int(np.ceil((t1 - epoch) / pd.Timedelta(days=syn))) + 1
    out = [(epoch + pd.Timedelta(days=syn * k)).normalize() for k in range(k0, k1 + 1)]
    return [d for d in out if t0 <= d <= t1]


def _lunar_cycle(df: pd.DataFrame, cfg: dict) -> list:
    """Round 49 (27 Dec 2026, strategy lab, before any run): the lunar-cycle effect (Yuan, Zheng and Zhu 2006, 'Are investors
    moonstruck? Lunar phases and stock returns', Journal of Empirical Finance 13(1): returns in 48 countries are higher in the
    15 days around new moons than around full moons; Dichev and Janes 2003). For each mean new moon N, hold this index over the
    calendar window [N - half, N + half] (half = 7 days): bought at its first session's open on or after the window's first day
    (signal = its last session before that day), sold at the open of its first session after the window's last day; stop
    `stop_atr` ATR(14) up to the signal bar (stop first). A back-filled entry open (equal to the previous close) is skipped.
    Flag at the signal bar: trend = close above its `trend_sma`-day average. Long only. Uses only the calendar and closes up to
    the signal bar."""
    e = cfg["entry"]
    k_stop, sma, half = float(e.get("stop_atr", 3)), int(e.get("trend_sma", 200)), int(e.get("half_days", 7))
    if len(df) < 2:
        return []
    a = atr(df)
    o, c = df["Open"].to_numpy(float), df["Close"].to_numpy(float)
    ma = pd.Series(c).rolling(sma, min_periods=sma).mean().to_numpy()
    d = df.index.normalize()
    if d.tz is None:
        d = d.tz_localize("UTC")
    dv = d.values
    out = []
    for nm in new_moons(str(d[0].date()), str((d[-1] + pd.Timedelta(days=half + 1)).date())):
        lo, hi = nm - pd.Timedelta(days=half), nm + pd.Timedelta(days=half)
        ent = int(np.searchsorted(dv, lo.to_datetime64(), side="left"))
        ex = int(np.searchsorted(dv, hi.to_datetime64(), side="right"))
        i = ent - 1
        if i < 0 or ent >= len(df) or ex >= len(df) or ex <= ent or np.isnan(a[i]) or o[ent] == c[i]:
            continue
        if d[ent] > hi:
            continue
        out.append({"i": i, "side": 1, "type": "market", "stop_dist": k_stop * float(a[i]), "valid_until": i + 1,
                    "exit_by": None, "max_bars": ex - i + 1, "exit_open": ex, "atr": float(a[i]),
                    "flags": {"trend": bool(not np.isnan(ma[i]) and c[i] > ma[i])}})
    return out


def _us_lead_day(df: pd.DataFrame, cfg: dict) -> list:
    """Round 50 (28 Dec 2026, strategy lab, before any run): the US lead at the daily horizon (Eun and Shim 1989, JFQA 24(2):
    US innovations are transmitted to other markets the next day; Becker, Finnerty and Gupta 1990, J Finance 45(4); Rapach,
    Strauss and Zhou 2013: gradual information diffusion). For this non-US index's session j, take the S&P 500 (`peers[0]`)
    session u = the last US session dated before j's date. It closes after session j-1 (US close 20-21 UTC follows every
    European / Asian close of the same date); if this market traded after u (date(j-1) > date(u)) the news is stale: skip.
    US move z = u's close-to-close return / sd of the 20 US returns up to u. |z| >= `z_min`: trade j open to j close in the
    direction of the US move (market order at j's open, signal bar j-1, stop `stop_atr` ATR(14) up to j-1, out at j's close).
    A back-filled open (equal to the previous close) is skipped. Flags: big = |z| >= `z_big`; trend = j-1's close on the
    trade's side of its `trend_sma`-day average; long = a long trade. Uses only US closes up to u and this market's bars up to j-1."""
    e = cfg["entry"]
    k_stop, sma, zmin, zbig = float(e.get("stop_atr", 1)), int(e.get("trend_sma", 200)), float(e.get("z_min", 1)), float(e.get("z_big", 2))
    sym, lead = df.attrs.get("symbol"), str(e["peers"][0])
    if sym == lead or len(df) < 30:
        return []
    us = _peer_closes(df, cfg)[lead].dropna()
    ud = us.index.tz_convert(None).normalize() if us.index.tz is not None else us.index.normalize()
    us = pd.Series(us.to_numpy(float), index=ud)
    us = us[~us.index.duplicated(keep="last")]
    ret = us.pct_change()
    z = (ret / ret.rolling(20, min_periods=20).std()).to_numpy()
    uv = us.index.values
    a = atr(df)
    o, c = df["Open"].to_numpy(float), df["Close"].to_numpy(float)
    ma = pd.Series(c).rolling(sma, min_periods=sma).mean().to_numpy()
    fd = df.index.tz_convert(None).normalize() if df.index.tz is not None else df.index.normalize()
    fv = fd.values
    out = []
    for j in range(1, len(df)):
        i = j - 1
        k = int(np.searchsorted(uv, fv[j], side="left")) - 1  # last US date strictly before j's date
        if k < 0 or np.isnan(z[k]) or abs(z[k]) < zmin or np.isnan(a[i]) or o[j] == c[i]:
            continue
        if fv[i] > uv[k]:  # this market traded after that US session: stale
            continue
        side = 1 if z[k] > 0 else -1
        out.append({"i": i, "side": side, "type": "market", "stop_dist": k_stop * float(a[i]), "valid_until": i + 1,
                    "exit_by": i + 1, "max_bars": 1, "atr": float(a[i]),
                    "flags": {"big": bool(abs(z[k]) >= zbig), "long": side == 1,
                              "trend": bool(not np.isnan(ma[i]) and (c[i] - ma[i]) * side > 0)}})
    return out


def _near_high_hold(df: pd.DataFrame, cfg: dict) -> list:
    """Round 51 (29 Dec 2026, strategy lab, before any run): C2's frozen 52-week-high rule (registry amendment 7,
    research/batch3.high52; George and Hwang 2004, 'The 52-week high and momentum investing', JF 59(5)) moved to ETFs as Invest shares.
    Signal = the first completed close within `near` (3%) of the highest close of the last `lookback` (252) sessions (that close
    included; closes up to the signal bar only) after a close that was not. Buy at the next open, stop `stop_atr` (5) ATR(14) up to the
    signal bar. Exit at the open after the first later close that is no longer within 3% of its own 252-session high. A trade whose
    exit close is not in the data yet is not counted (as in batch3). One position at a time. Long only."""
    e = cfg["entry"]
    lb, near, k_stop = int(e.get("lookback", 252)), float(e.get("near", 0.03)), float(e.get("stop_atr", 5))
    c = df["Close"].to_numpy(float)
    if len(c) < lb + 2:
        return []
    hi = pd.Series(c).rolling(lb, min_periods=lb).max().to_numpy()
    cond = np.where(np.isnan(hi), False, c >= (1 - near) * hi)
    a = atr(df)
    out, k, n = [], 1, len(c)
    while k < n - 1:
        if cond[k] and not cond[k - 1] and np.isfinite(a[k]) and a[k] > 0:
            ex = next((j for j in range(k + 1, n) if not cond[j]), None)
            if ex is None or ex + 1 >= n:
                break
            out.append({"i": k, "side": 1, "type": "market", "stop_dist": k_stop * float(a[k]), "valid_until": k + 1, "exit_by": None,
                        "max_bars": ex - k + 2, "exit_open": ex + 1, "atr": float(a[k])})
            k = ex + 1
            continue
        k += 1
    return out


def _halloween(df: pd.DataFrame, cfg: dict) -> list:
    """Round 52 (30 Dec 2026, strategy lab, before any run): N4's frozen Halloween rule (registry amendment 5,
    research/strategies/e64_halloween.py; Bouman and Jacobsen 2002, AER 92(5); Jacobsen and Visaltanachoti 2009, 'The Halloween effect
    in US sectors', Financial Review 44(3)) moved to equity ETFs as Invest shares. Signal bar i = the last October session (known from
    the calendar: the next bar is dated November). Buy at the open of the first November session (bar i+1), stop `stop_atr` (5) ATR(14)
    up to the signal bar, out at the close of the last April session. A trade whose last April close is not in the data yet is not
    counted. Flag `trend`: the signal bar's close above its 200-session average. Long only."""
    e = cfg["entry"]
    k_stop = float(e.get("stop_atr", 5))
    idx = df.index.tz_convert(None) if df.index.tz is not None else df.index
    m = np.asarray(idx.month)
    c = df["Close"].to_numpy(float)
    sma = df["Close"].rolling(200, min_periods=200).mean().to_numpy()
    a = atr(df)
    out, n = [], len(df)
    for j in np.flatnonzero(np.r_[False, (m[1:] == 11) & (m[:-1] == 10)]):
        i = int(j - 1)
        may = np.flatnonzero(m[j:] == 5)
        if not len(may):
            break
        last_apr = int(j + may[0] - 1)
        if last_apr <= j or m[last_apr] != 4 or not np.isfinite(a[i]) or a[i] <= 0:
            continue
        out.append({"i": i, "side": 1, "type": "market", "stop_dist": k_stop * float(a[i]), "valid_until": i + 1, "exit_by": None,
                    "max_bars": last_apr - i, "atr": float(a[i]),
                    "flags": {"trend": bool(np.isfinite(sma[i]) and c[i] > sma[i])}})
    return out


def orders(df: pd.DataFrame, cfg: dict) -> list:
    if cfg["entry"]["rule"] == "halloween":
        return _halloween(df, cfg)
    if cfg["entry"]["rule"] == "near_high_hold":
        return _near_high_hold(df, cfg)
    if cfg["entry"]["rule"] == "us_lead_day":
        return _us_lead_day(df, cfg)
    if cfg["entry"]["rule"] == "lunar_cycle":
        return _lunar_cycle(df, cfg)
    if cfg["entry"]["rule"] == "dip_hold":
        return _dip_hold(df, cfg)
    if cfg["entry"]["rule"] == "hv_premium":
        return _hv_premium(df, cfg)
    if cfg["entry"]["rule"] == "lt_reversal":
        return _lt_reversal(df, cfg)
    if cfg["entry"]["rule"] == "earn_premium":
        return _earn_premium(df, cfg)
    if cfg["entry"]["rule"] == "bond_lead_month":
        return _bond_lead_month(df, cfg)
    if cfg["entry"]["rule"] == "oil_month":
        return _oil_month(df, cfg)
    if cfg["entry"]["rule"] == "us_lead_month":
        return _us_lead_month(df, cfg)
    if cfg["entry"]["rule"] == "fomc_cycle":
        return _fomc_cycle(df, cfg)
    if cfg["entry"]["rule"] in SWING:
        return _swing_both(df, cfg)
    if cfg["entry"]["rule"] == "rotation_b3":
        return _rotation_b3(df, cfg)
    if cfg["entry"]["rule"] == "lowvol_rotation":
        return _lowvol_rotation(df, cfg)
    if cfg["entry"]["rule"] == "seasonal_rotation":
        return _seasonal_rotation(df, cfg)
    if cfg["entry"]["rule"] == "xs_reversal_week":
        return _xs_reversal_week(df, cfg)
    if cfg["entry"]["rule"] == "cot_pressure":
        return _cot_pressure(df, cfg)
    if cfg["entry"]["rule"] == "pead_hold":
        return _pead_hold(df, cfg)
    if cfg["entry"]["rule"] == "dip_buy_e20":
        return _dip_buy_e20(df, cfg)
    if cfg["entry"]["rule"] == "nfp_day":
        return _nfp_day(df, cfg)
    if cfg["entry"]["rule"] == "rebal_monthend":
        return _rebal_monthend(df, cfg)
    if cfg["entry"]["rule"] in CALENDAR:
        return _calendar(df, cfg)
    if cfg["entry"]["rule"] == "monthly_trend":
        return _monthly_trend(df)
    if cfg["entry"]["rule"] in DAILY:
        return _daily(df, cfg)
    return _both(df, cfg, _intraday)
