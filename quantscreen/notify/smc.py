"""Smart-money concepts on completed bars: the same mechanical rules as app/static/smc.js, so the email's
drawings match the website's chart. Order blocks, fair value gaps, liquidity pools, sweeps, BOS / CHoCH.
bars: [{t, o, h, l, c, ...}] oldest first. Only the bars passed in are used."""
from __future__ import annotations


def _atr(b: list, n: int = 14) -> list:
    out, tr = [], []
    for i, x in enumerate(b):
        tr.append(max(x["h"] - x["l"], abs(x["h"] - b[i - 1]["c"]), abs(x["l"] - b[i - 1]["c"])) if i else x["h"] - x["l"])
        w = tr[max(0, i - n + 1):i + 1]
        out.append(sum(w) / len(w))
    return out


def detect(bars: list, max_fvg: int = 2, max_ob: int = 2, k: int = 3) -> dict:
    n = len(bars)
    if n < 30:
        return {"fvg": [], "ob": [], "liq": [], "marks": [], "sweeps": [], "atr": 0, "trend": 0}
    atr = _atr(bars)
    A = atr[-1]
    fvg, ob, marks = [], [], []
    for i in range(2, n):
        a, c = bars[i - 2], bars[i]
        if c["l"] > a["h"] and c["l"] - a["h"] >= 0.15 * atr[i]:
            fvg.append({"side": "bull", "top": c["l"], "bot": a["h"], "i": i})
        if c["h"] < a["l"] and a["l"] - c["h"] >= 0.15 * atr[i]:
            fvg.append({"side": "bear", "top": a["l"], "bot": c["h"], "i": i})
    open_fvg = []
    for g in fvg:
        alive = True
        for j in range(g["i"] + 1, n):
            b = bars[j]
            if g["side"] == "bull":
                if b["l"] <= g["bot"]:
                    alive = False
                    break
                g["top"] = min(g["top"], b["l"])
            else:
                if b["h"] >= g["top"]:
                    alive = False
                    break
                g["bot"] = max(g["bot"], b["h"])
        if alive and g["top"] - g["bot"] > 0.05 * A:
            open_fvg.append(g)

    highs, lows = [], []
    for i in range(k, n - k):
        w = bars[i - k:i + k + 1]
        if all(x["h"] <= bars[i]["h"] for x in w):
            highs.append({"i": i, "p": bars[i]["h"]})
        if all(x["l"] >= bars[i]["l"] for x in w):
            lows.append({"i": i, "p": bars[i]["l"]})

    trend, broken_h, broken_l = 0, set(), set()
    for i in range(k + 1, n):
        sh = next((s for s in reversed(highs) if s["i"] + k <= i), None)
        sl = next((s for s in reversed(lows) if s["i"] + k <= i), None)
        b = bars[i]
        if sh and sh["i"] not in broken_h and b["c"] > sh["p"]:
            broken_h.add(sh["i"])
            marks.append({"i": i, "side": "bull", "kind": "BOS" if trend >= 0 else "CHoCH", "p": sh["p"]})
            trend = 1
            for j in range(i, max(sh["i"] - 2, i - 12) - 1, -1):
                if bars[j]["c"] < bars[j]["o"]:
                    ob.append({"side": "bull", "top": bars[j]["h"], "bot": bars[j]["l"], "i": j})
                    break
        if sl and sl["i"] not in broken_l and b["c"] < sl["p"]:
            broken_l.add(sl["i"])
            marks.append({"i": i, "side": "bear", "kind": "BOS" if trend <= 0 else "CHoCH", "p": sl["p"]})
            trend = -1
            for j in range(i, max(sl["i"] - 2, i - 12) - 1, -1):
                if bars[j]["c"] > bars[j]["o"]:
                    ob.append({"side": "bear", "top": bars[j]["h"], "bot": bars[j]["l"], "i": j})
                    break
    live_ob = []
    for z in ob:
        alive = True
        for j in range(z["i"] + 2, n):
            if (bars[j]["c"] < z["bot"]) if z["side"] == "bull" else (bars[j]["c"] > z["top"]):
                alive = False
                break
        if alive:
            live_ob.append(z)

    def untaken(s, is_high):
        return not any((bars[j]["h"] > s["p"]) if is_high else (bars[j]["l"] < s["p"]) for j in range(s["i"] + 1, n))

    liq: list = []

    def pools(sw, is_high):
        recent = sw[-12:]
        for a in range(len(recent) - 1, -1, -1):
            for b in range(a - 1, -1, -1):
                if abs(recent[a]["p"] - recent[b]["p"]) <= 0.15 * A:
                    lvl = (max if is_high else min)(recent[a]["p"], recent[b]["p"])
                    s = {"i": recent[a]["i"], "p": lvl}
                    if untaken(s, is_high) and not any(abs(x["p"] - lvl) < 0.1 * A for x in liq):
                        liq.append({"side": "buy" if is_high else "sell", "p": lvl, "equal": True})
        last = next((s for s in reversed(sw) if untaken(s, is_high)), None)
        if last and not any(abs(x["p"] - last["p"]) < 0.1 * A for x in liq):
            liq.append({"side": "buy" if is_high else "sell", "p": last["p"], "equal": False})
    pools(highs, True)
    pools(lows, False)

    sweeps = []
    for s in highs[-8:]:
        for j in range(max(s["i"] + 1, n - 40), n):
            if bars[j]["h"] > s["p"] and bars[j]["c"] < s["p"]:
                sweeps.append({"i": j, "side": "bear", "kind": "Sweep", "p": s["p"]})
                break
    for s in lows[-8:]:
        for j in range(max(s["i"] + 1, n - 40), n):
            if bars[j]["l"] < s["p"] and bars[j]["c"] > s["p"]:
                sweeps.append({"i": j, "side": "bull", "kind": "Sweep", "p": s["p"]})
                break

    px = bars[-1]["c"]
    dist = lambda z: px - z["top"] if px > z["top"] else z["bot"] - px if px < z["bot"] else 0

    def pick(arr, side, m):
        return sorted([z for z in arr if z["side"] == side and dist(z) <= 6 * A], key=dist)[:m]
    near = [x for x in liq if abs(x["p"] - px) <= 8 * A]
    structure = sorted(marks, key=lambda m: m["i"])[-4:]
    last_sweeps = sorted(sweeps, key=lambda m: m["i"])[-2:]
    return {"fvg": pick(open_fvg, "bull", max_fvg) + pick(open_fvg, "bear", max_fvg),
            "ob": pick(live_ob, "bull", max_ob) + pick(live_ob, "bear", max_ob),
            "liq": sorted([x for x in near if x["side"] == "buy"], key=lambda x: x["p"])[:2] +
                   sorted([x for x in near if x["side"] == "sell"], key=lambda x: -x["p"])[:2],
            "marks": sorted(structure + last_sweeps, key=lambda m: m["i"]), "sweeps": sweeps, "atr": A, "trend": trend}


def confluences(card: dict, bars: list, z: dict) -> tuple:
    """(present, missing) for this plan's side, read from completed bars and the zones found on them."""
    long_ = (card.get("plan") or {}).get("side", card.get("side")) == "long"
    side = "bull" if long_ else "bear"
    b = bars[-1]
    A = z.get("atr") or 0
    have, lack = [], []

    def add(ok, label):
        (have if ok else lack).append(label)
    vw = card.get("vwap")
    if vw:
        add(b["c"] > vw if long_ else b["c"] < vw, "Price on the trade's side of VWAP")
    if b.get("e50") is not None:
        add((b["e8"] > b["e21"] > b["e50"]) if long_ else (b["e8"] < b["e21"] < b["e50"]), "EMA stack (8/21/50)")
    px = b["c"]
    within = lambda g: (px - g["top"] if px > g["top"] else g["bot"] - px if px < g["bot"] else 0) <= 1.5 * A
    add(any(g["side"] == side and within(g) for g in z["ob"]), "Order block nearby")
    add(any(g["side"] == side and within(g) for g in z["fvg"]), "Fair value gap nearby")
    n = len(bars)
    add(any(m["kind"] == "Sweep" and m["side"] == side and m["i"] >= n - 12 for m in z["marks"]), "Recent liquidity sweep")
    add(any(m["kind"] != "Sweep" and m["side"] == side and m["i"] >= n - 20 for m in z["marks"]), "Recent break of structure")
    return have, lack
