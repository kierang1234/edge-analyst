"""Phase 5: your risk limits, enforced on the Decision Card (server-side).

Defaults follow the user's rulebook Part A (29 Nov 2026): 0.5% a trade (max 1%), max 2 trades a day, -2R daily stop, -5R weekly stop.
settings: account, currency (EUR), risk_pct (default 0.5, capped at 1), max_daily_loss_r (2), max_weekly_loss_r (5), max_trades (2), max_open (2),
          max_correlated (2 same-direction Nasdaq-tech positions), leverage (Trading 212's for the market).
state:    today's realised R, this week's realised R (week_r), trades taken today, and open positions [{symbol, side}], from your device's day ledger.
A lockout (daily or weekly loss, or trade count reached) turns any LONG/SHORT into WAIT until the next session.
"""
from __future__ import annotations

from .decision import load_params, size_card

DEFAULTS = {"currency": "EUR", "risk_pct": 0.5, "max_daily_loss_r": 2.0, "max_weekly_loss_r": 5.0, "max_trades": 2, "max_open": 2, "max_correlated": 2}
# Trading 212 retail CFD leverage limits (ESMA): major indices 20:1, gold 20:1, other commodities 10:1, shares 5:1, FX majors 30:1
LEVERAGE = {"index": 20, "commodity": 10, "fx": 30, "crypto": 2, "stock": 5}
TECH = {"US100", "QQQ", "AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "GOOG", "META", "AVGO", "TSLA", "AMD", "NFLX", "ADBE", "QCOM", "INTC",
        "TXN", "AMAT", "MU", "LRCX", "PANW", "ADI", "MRVL", "CRWD", "INTU", "CSCO", "ASML", "SNPS", "CDNS", "KLAC", "FTNT", "WDAY", "PLTR", "ARM"}


def settings_from(raw: dict | None) -> dict:
    s = {**DEFAULTS, **{k: v for k, v in (raw or {}).items() if v not in (None, "")}}
    for k in ("risk_pct", "max_daily_loss_r", "max_weekly_loss_r", "account", "leverage"):
        if s.get(k) is not None:
            s[k] = float(s[k])
    for k in ("max_trades", "max_open", "max_correlated"):
        s[k] = int(s[k])
    s["risk_pct"] = min(max(s["risk_pct"], 0.05), float(load_params()["risk"]["max_risk_pct"]))
    return s


def apply_risk(card: dict, settings: dict | None, state: dict | None, kind: str = "stock") -> dict:
    s = settings_from(settings)
    st = state or {}
    out = size_card(card, s) if s.get("account") else dict(card)
    reasons = []
    day_r, n = float(st.get("day_r") or 0), int(st.get("day_trades") or 0)
    opens = st.get("open") or []
    if day_r <= -s["max_daily_loss_r"]:
        reasons.append(f"daily loss limit reached ({day_r:+.1f}R of -{s['max_daily_loss_r']}R): no new trades until the next session")
    week_r = float(st.get("week_r") or 0)
    if week_r <= -s["max_weekly_loss_r"]:
        reasons.append(f"weekly loss limit reached ({week_r:+.1f}R of -{s['max_weekly_loss_r']}R): no new trades until next week")
    wins = int(st.get("day_wins") or 0)
    bonus = n == s["max_trades"] == 2 and wins >= 2  # rulebook Part A: a third trade only if the first two both won
    if n >= s["max_trades"] and not bonus:
        reasons.append(f"{n} trades taken today (limit {s['max_trades']}): no new trades until the next session")
    lock = bool(reasons)
    if len(opens) >= s["max_open"]:
        reasons.append(f"{len(opens)} positions already open (limit {s['max_open']})")
    side = card.get("side")
    if card.get("ticker") in TECH and side:
        same = [o for o in opens if o.get("symbol") in TECH and o.get("side") == side]
        if len(same) >= s["max_correlated"]:
            reasons.append(f"already {len(same)} Nasdaq-tech {side}s open (limit {s['max_correlated']}): they move together")
    out["risk"] = {"settings": s, "lockout": lock, "reasons": reasons, "day_r": day_r, "week_r": week_r, "day_trades": n, "open": opens}
    if reasons and out.get("action") in ("LONG", "SHORT", "BUY", "ADD"):
        out["action"] = "WAIT"
        out["wait_reasons"] = reasons + list(out.get("wait_reasons") or [])
        out["paper_only"] = True
        out["plain_english"] = f"No trade: {reasons[0]}."
    ps = out.get("position_size") or {}
    lev = s.get("leverage") or LEVERAGE.get(kind, 5)
    if ps.get("units") and out.get("price") and s.get("account"):
        value = ps["units"] * out["price"]
        margin = value / lev
        ps["margin_estimate"] = round(margin, 2)
        ps["leverage"] = lev
        if margin > 0.5 * s["account"]:
            ps["margin_warning"] = (f"Margin about {margin:,.0f} at {lev}:1 is over half your account: the position is too big for "
                                    f"the account even if the stop is respected (and price is in the market's currency).")
        out["position_size"] = ps
    return out
