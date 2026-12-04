# Ported from TradingAgents 1.0.1 (Tauric Research, https://github.com/TauricResearch/TradingAgents), src/compute/valuation.ts.
# Copyright 2026 Tauric Research; Apache License 2.0 (licenses/TradingAgents-LICENSE.txt). Changes: Python; inputs filled from
# Yahoo's free fundamentals (yfinance) instead of the Tauric API (user's request, 4 Dec 2026: no paid Tauric key).
"""A discounted cash flow valuation and the cost of capital it discounts at. Every assumption is an input (rates in percent a year).

Free data: Yahoo's latest annual free cash flow, shares, debt, cash, beta and market cap via yfinance. Those are TODAY's figures
(no point-in-time history), so this is a what-if calculator, never a backtested signal: untested as a predictor of returns.
"""
from __future__ import annotations

TERMINAL_HEAVY = 75.0


def _r(x, d=2):
    return None if x is None else round(float(x), d)


def wacc_of(risk_free_pct, beta, equity_risk_premium_pct, cost_of_debt_pct, tax_rate_pct, equity_value, debt_value) -> dict:
    if not equity_value > 0 or debt_value < 0:
        return {"error": "the equity value must be positive and the debt value not negative"}
    ke = risk_free_pct + beta * equity_risk_premium_pct
    kd = cost_of_debt_pct * (1 - tax_rate_pct / 100)
    we = equity_value / (equity_value + debt_value)
    return {"cost_of_equity_pct": _r(ke), "after_tax_cost_of_debt_pct": _r(kd), "equity_weight": _r(we, 4), "debt_weight": _r(1 - we, 4),
            "wacc_pct": _r(we * ke + (1 - we) * kd, 4)}


def _rates(discount, growth):
    if discount < 1:
        return f"a discount rate of {discount}% is below 1%: rates are in percent (9 is 9%)"
    if growth >= discount:
        return f"the terminal growth rate ({growth}%) must be below the discount rate ({discount}%)"
    return None


def _projected(flows=None, base=None, stages=None):
    if flows:
        return list(flows)
    if base is None or not stages:
        return {"error": "give the flows, or a base flow and growth stages"}
    if base <= 0:
        return {"error": "a base flow at or below zero cannot be grown; give the flows of each year instead"}
    out, f = [], float(base)
    for st in stages:
        for _ in range(int(st["years"])):
            f *= 1 + st["growth_pct"] / 100
            out.append(f)
    return out


def _value(flows, discount, growth, net_debt, mid_year=False):
    r, g = discount / 100, growth / 100
    rows = []
    for i, f in enumerate(flows):
        fac = 1 / (1 + r) ** (i + 1 - (0.5 if mid_year else 0))
        rows.append({"year": i + 1, "flow": round(f), "discount_factor": round(fac, 6), "present_value": round(f * fac), "exact": f * fac})
    pv = sum(x["exact"] for x in rows)
    tv = flows[-1] * (1 + g) / (r - g)
    ptv = tv / (1 + r) ** len(flows)
    ev = pv + ptv
    return {"flows": [{k: v for k, v in x.items() if k != "exact"} for x in rows], "pv": pv, "tv": tv, "ptv": ptv, "ev": ev, "eq": ev - net_debt}


def dcf_of(terminal_growth_pct, discount_pct, net_debt, flows=None, base=None, stages=None, shares=None, market_cap=None,
           mid_year=False, grid=None) -> dict:
    fl = _projected(flows, base, stages)
    if isinstance(fl, dict):
        return fl
    bad = _rates(discount_pct, terminal_growth_pct)
    if bad:
        return {"error": bad}
    c = _value(fl, discount_pct, terminal_growth_pct, net_debt, mid_year)
    notes = []
    share = c["ptv"] / c["ev"] * 100 if c["ev"] else 0.0
    if share > TERMINAL_HEAVY:
        notes.append(f"the terminal value is {share:.0f}% of the enterprise value: the result rests mostly on the terminal growth and discount rates")
    if c["eq"] <= 0:
        notes.append("the enterprise value does not cover the net debt: the equity value is not positive")
    g = None
    if grid:
        g = {"discount_pcts": grid["discount_pcts"], "growth_pcts": grid["growth_pcts"],
             "equity_values": [[None if _rates(r, gg) else round(_value(fl, r, gg, net_debt, mid_year)["eq"]) for gg in grid["growth_pcts"]]
                               for r in grid["discount_pcts"]]}
    return {"flows": c["flows"], "present_value_of_flows": round(c["pv"]), "terminal_value": round(c["tv"]),
            "present_value_of_terminal": round(c["ptv"]), "enterprise_value": round(c["ev"]), "terminal_share_pct": _r(share, 1),
            "equity_value": round(c["eq"]), "per_share": _r(c["eq"] / shares) if shares and shares > 0 else None,
            "vs_market_cap_pct": _r((c["eq"] / market_cap - 1) * 100, 1) if market_cap and market_cap > 0 else None,
            "grid": g, "notes": notes}


def fundamentals(symbol: str) -> dict:
    """Yahoo's free figures for one stock (latest annual free cash flow, balance sheet, shares, beta, market cap, price)."""
    import yfinance as yf
    t = yf.Ticker(symbol)
    info = t.info or {}
    out = {"symbol": symbol.upper(), "name": info.get("shortName") or info.get("longName"), "currency": info.get("currency"),
           "price": info.get("currentPrice") or info.get("regularMarketPrice"), "market_cap": info.get("marketCap"),
           "shares": info.get("sharesOutstanding"), "beta": info.get("beta"), "debt": info.get("totalDebt"), "cash": info.get("totalCash"),
           "fcf_ttm": info.get("freeCashflow"), "fcf_years": {}}
    try:
        cf = t.cashflow
        if cf is not None and "Free Cash Flow" in cf.index:
            row = cf.loc["Free Cash Flow"].dropna()
            out["fcf_years"] = {str(k.date()): float(v) for k, v in row.items()}
    except Exception:
        pass
    return out


def valuation(symbol: str, growth_pct: float = 8.0, years: int = 5, fade_growth_pct: float | None = None, terminal_growth_pct: float = 2.5,
              risk_free_pct: float = 4.0, equity_risk_premium_pct: float = 5.0, cost_of_debt_pct: float = 5.5, tax_rate_pct: float = 21.0,
              discount_pct: float | None = None) -> dict:
    """A DCF of one stock on Yahoo's figures with the assumptions given (defaults are placeholders, not estimates)."""
    f = fundamentals(symbol)
    years_fcf = list(f["fcf_years"].values())
    base = years_fcf[0] if years_fcf else f.get("fcf_ttm")
    if not base or base <= 0:
        return {"fundamentals": f, "error": "no positive free cash flow from Yahoo to grow: a DCF on this stock needs your own flows"}
    w = None
    if discount_pct is None:
        if f.get("beta") is None or not f.get("market_cap"):
            return {"fundamentals": f, "error": "Yahoo has no beta or market cap for this stock: give a discount rate"}
        w = wacc_of(risk_free_pct, f["beta"], equity_risk_premium_pct, cost_of_debt_pct, tax_rate_pct, f["market_cap"], f.get("debt") or 0)
        if "error" in w:
            return {"fundamentals": f, "error": w["error"]}
        discount_pct = w["wacc_pct"]
    stages = [{"years": years, "growth_pct": growth_pct}] + ([{"years": years, "growth_pct": fade_growth_pct}] if fade_growth_pct is not None else [])
    d = dcf_of(terminal_growth_pct, discount_pct, (f.get("debt") or 0) - (f.get("cash") or 0), base=base, stages=stages, shares=f.get("shares"),
               market_cap=f.get("market_cap"),
               grid={"discount_pcts": [round(discount_pct + x, 2) for x in (-1, 0, 1)], "growth_pcts": [terminal_growth_pct + x for x in (-0.5, 0, 0.5)]})
    return {"fundamentals": f, "assumptions": {"growth_pct": growth_pct, "years": years, "fade_growth_pct": fade_growth_pct,
                                               "terminal_growth_pct": terminal_growth_pct, "discount_pct": discount_pct},
            "wacc": w, "dcf": d,
            "caveat": "A what-if calculator on today's Yahoo figures and YOUR assumptions (defaults are placeholders). Untested as a "
                      "predictor of returns; not a trade call. Ported from TradingAgents (Tauric Research, Apache-2.0)."}
