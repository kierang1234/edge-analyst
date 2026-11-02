"""Consistency audit of everything the dashboards show."""
import sys, warnings, time
warnings.filterwarnings("ignore")
sys.path.insert(0, ".")
import pandas as pd
from app.pack import build_trade, build_pack
from quantscreen.instruments import INSTRUMENTS

problems = []
def bad(sym, msg): problems.append((sym, msg)); print(f"  !! {sym}: {msg}")

def check_plan(sym, pl, price, atr, label):
    if not pl: bad(sym, f"{label}: no plan"); return
    sgn = 1 if pl["side"] == "long" else -1
    if (pl["entry"] - pl["stop"]) * sgn <= 0: bad(sym, f"{label}: stop {pl['stop']} on wrong side of entry {pl['entry']}")
    if (pl["tp1"] - pl["entry"]) * sgn <= 0: bad(sym, f"{label}: TP1 {pl['tp1']} not beyond entry {pl['entry']}")
    if (pl["tp2"] - pl["tp1"]) * sgn <= 0: bad(sym, f"{label}: TP2 {pl['tp2']} not beyond TP1 {pl['tp1']}")
    r = abs(pl["entry"] - pl["stop"])
    if atr and (r < 0.5 * atr or r > 4 * atr): bad(sym, f"{label}: risk {r:.4g} = {r/atr:.1f} ATR15 (outside 0.5-4)")
    if pl.get("entry_zone"):
        lo, hi = pl["entry_zone"]
        if lo > hi: bad(sym, f"{label}: entry zone inverted")
    if abs(pl["entry"] - price) > 4 * atr: bad(sym, f"{label}: entry {pl['entry']} is {abs(pl['entry']-price)/atr:.1f} ATR from price {price}")
    rr1 = abs(pl["tp1"] - pl["entry"]) / r if r else 0
    if abs(rr1 - pl["rr_tp1"]) > 0.05: bad(sym, f"{label}: rr_tp1 says {pl['rr_tp1']} but levels give {rr1:.2f}")

for sym in list(INSTRUMENTS) + ["EURUSD", "GBPUSD", "USDJPY", "QQQ", "SPY"]:
    try:
        p = build_trade(sym, max_age_s=0)
    except Exception as e:
        bad(sym, f"build failed: {e}"); continue
    print(sym, p["price"], p["direction"], p["lean"], "htf", p["bias"]["htf_score"], "ltf", p["bias"]["ltf_score"], "age", p["data_age_min"], p.get("chart_feed"))
    price, atr = p["price"], p["atr_15m"]
    s15 = p["series"]["15m"]
    if abs(s15[-1]["c"] - price) > 1.5 * atr: bad(sym, f"15m chart last close {s15[-1]['c']} vs price {price} ({abs(s15[-1]['c']-price)/atr:.1f} ATR apart)")
    lv = {l["name"]: l["price"] for l in p["levels"]}
    th, tl = lv.get("Today high"), lv.get("Today low")
    if th is not None and th < price - 1e-9: bad(sym, f"today high {th} below price")
    if tl is not None and tl > price + 1e-9: bad(sym, f"today low {tl} above price")
    v = p["vwap"]
    if th and tl and not (tl - 0.5 * atr <= v <= th + 0.5 * atr): bad(sym, f"VWAP {v} outside today's range {tl}-{th}")
    pdh, pdl, pdc = lv.get("Prior day high (PDH)"), lv.get("Prior day low (PDL)"), lv.get("Prior day close (PDC)")
    if pdh and pdl and not (pdl <= pdc <= pdh): bad(sym, f"PDC {pdc} outside PDH/PDL {pdl}-{pdh}")
    if p["atr_daily"] and atr and not (1.5 < p["atr_daily"] / atr < 40): bad(sym, f"ATR daily/15m ratio {p['atr_daily']/atr:.1f}")
    for f in p["bias"]["timeframes"]:
        if "error" in f: bad(sym, f"bias {f['timeframe']}: {f['error']}")
    check_plan(sym, p["plan"], price, atr, "plan")
    if p.get("alt_plan"): check_plan(sym, p["alt_plan"], price, atr, "alt")
    d = p["direction"]; pl = p["plan"]
    if d == "LONG" and pl["side"] != "long" or d == "SHORT" and pl["side"] != "short": bad(sym, f"direction {d} but plan side {pl['side']}")
    if d == "LONG" and price < v: bad(sym, "LONG while below VWAP")
    if d == "SHORT" and price > v: bad(sym, "SHORT while above VWAP")
    if p["data_age_min"] > 20: bad(sym, f"data {p['data_age_min']} min old")

for t in ["AAPL", "NVDA", "MSFT", "TSLA", "JPM", "XOM", "COST", "PLTR"]:
    try:
        p = build_pack(t, max_age_s=0)
    except Exception as e:
        bad(t, f"build failed: {e}"); continue
    lv, q = p["levels"] or {}, p["quote"]
    d1 = p["series"]["1D"][-1]["c"]
    print(t, q["price"], lv, p["bias"].get("overall_bias"), p["bias"].get("overall_score"))
    if lv and not (lv["stop"] < lv["entry"] < lv["t1"] < lv["t2"]): bad(t, f"levels out of order {lv}")
    if abs(q["price"] - d1) / d1 > 0.02: bad(t, f"quote {q['price']} vs chart {d1}")
    for f in p["bias"].get("timeframes", []):
        if "error" in f: bad(t, f"bias {f['timeframe']}: {f['error']}")
    tech = (p.get("technicals") or {}).get("daily") or {}
    if tech.get("above_ema8") and lv and lv["entry"] < tech.get("ema8", 0): bad(t, "says above 8-EMA but entry below it")

print("\nPROBLEMS:", len(problems))
for s, m in problems: print(s, "|", m)
