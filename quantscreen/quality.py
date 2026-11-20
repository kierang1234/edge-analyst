"""Phase 1: O'Glove earnings-quality cleanse, Greenblatt magic-formula inputs,
and the Graham/Buffett balance-sheet and valuation safety net."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .providers import YahooProvider, secondary_providers


def _pct(a, b):
    if b is None or a is None or np.isnan(a) or np.isnan(b) or b == 0:
        return np.nan
    return (a - b) / abs(b) * 100


def _ttm(q: pd.DataFrame, col: str) -> float:
    s = q[col].dropna()
    return float(s.iloc[-4:].sum()) if len(s) >= 4 else np.nan


def _operating_ebit(annual: pd.DataFrame, quarterly: pd.DataFrame) -> float:
    """TTM operating income (Greenblatt's EBIT, excluding investment gains); falls
    back to reported EBIT, then to the latest annual figure."""
    for col in ("operating_income", "ebit"):
        v = _ttm(quarterly, col)
        if not np.isnan(v):
            return v
    for col in ("operating_income", "ebit"):
        s = annual[col].dropna()
        if len(s):
            return float(s.iloc[-1])
    return np.nan


def oglove(annual: pd.DataFrame, quarterly: pd.DataFrame) -> dict:
    """Earnings-quality checks. Flags are ('SEVERE'|'WARN'|'OK', message)."""
    flags = []
    a = annual.dropna(subset=["net_income"])
    out = {}

    ttm_ni, ttm_fcf, ttm_ocf = (_ttm(quarterly, c) for c in ("net_income", "fcf", "operating_cf"))
    out.update(ttm_net_income=ttm_ni, ttm_fcf=ttm_fcf, ttm_operating_cf=ttm_ocf)
    last3 = a.iloc[-3:]
    # min_count: a missing year makes the 3-year sum unknown (NaN), not a smaller number that can trip a red flag
    cum_ni, cum_fcf, cum_ocf = (float(last3[c].sum(min_count=max(1, len(last3)))) for c in ("net_income", "fcf", "operating_cf"))
    out.update(cum3y_net_income=cum_ni, cum3y_fcf=cum_fcf,
               fcf_to_ni_ttm=ttm_fcf / ttm_ni if ttm_ni and ttm_ni > 0 else np.nan,
               fcf_to_ni_3y=cum_fcf / cum_ni if cum_ni > 0 else np.nan)

    # Normalized earnings: strip after-tax unusual items (securities gains, asset
    # sales, write-downs) so one-offs don't masquerade as an accrual problem.
    ttm_unusual = _ttm(quarterly.fillna({"unusual_items": 0}), "unusual_items")
    cum_unusual = float(last3["unusual_items"].fillna(0).sum())
    core_ttm_ni = ttm_ni - np.nan_to_num(ttm_unusual) * 0.79
    core_cum_ni = cum_ni - cum_unusual * 0.79
    out.update(ttm_unusual_items=ttm_unusual, core_ttm_net_income=core_ttm_ni,
               core_cum3y_net_income=core_cum_ni)
    if ttm_ni > 0 and abs(np.nan_to_num(ttm_unusual)) * 0.79 > 0.05 * ttm_ni:
        flags.append(("WARN", f"Unusual items {ttm_unusual/1e9:+.2f}B pre-tax in TTM "
                              f"({ttm_unusual*0.79/ttm_ni:+.0%} of net income): use core earnings."))
    ttm_opinc = _ttm(quarterly, "operating_income")
    if ttm_ni > 0 and ttm_opinc and ttm_opinc > 0 and ttm_ni > 1.15 * ttm_opinc * 0.79:
        flags.append(("WARN", f"Net income {ttm_ni/1e9:.1f}B exceeds after-tax operating income "
                              f"{ttm_opinc*0.79/1e9:.1f}B by >15%: non-operating items doing the lifting."))

    unknown = []
    if any(np.isnan(x) for x in (ttm_ni, ttm_fcf, cum_ni, cum_fcf, cum_ocf)):
        unknown.append("net income vs free cash flow (statements incomplete)")
    ni_gt_fcf_ttm = ttm_ni > 0 and ttm_fcf < ttm_ni
    ni_gt_fcf_3y = cum_ni > 0 and cum_fcf < cum_ni
    ocf_covers_ni = cum_ocf >= core_cum_ni and (np.isnan(ttm_ocf) or ttm_ocf >= 0.9 * core_ttm_ni)
    out["ocf_to_core_ni_ttm"] = ttm_ocf / core_ttm_ni if core_ttm_ni > 0 else np.nan
    if unknown:
        flags.append(("UNKNOWN", "Net income vs free cash flow: not enough statement data to check (unknown, not a failure)."))
    elif ni_gt_fcf_ttm and ni_gt_fcf_3y:
        if ocf_covers_ni:
            flags.append(("WARN", "Net income > FCF (TTM and 3y), but operating cash flow covers "
                                  "earnings: the gap is capex/investment, not accruals. Verify the "
                                  "capex earns a return."))
        else:
            flags.append(("SEVERE", "Net income > FCF (TTM and 3y) and operating cash flow does not "
                                    "cover core earnings: classic O'Glove accrual red flag."))
    elif ni_gt_fcf_ttm or ni_gt_fcf_3y:
        flags.append(("WARN", f"Net income > FCF over {'TTM' if ni_gt_fcf_ttm else '3y'} only."))
    else:
        flags.append(("OK", "FCF >= net income over TTM and 3 years."))

    # Sloan accruals ratio
    if len(a) >= 2 and a["total_assets"].iloc[-2:].notna().all():
        avg_assets = a["total_assets"].iloc[-2:].mean()
        acc = (a["net_income"].iloc[-1] - a["operating_cf"].iloc[-1]) / avg_assets
        out["accruals_ratio"] = acc
        if acc > 0.10:
            flags.append(("SEVERE", f"Accruals ratio {acc:.1%} (>10%): earnings running well ahead of cash."))
        elif acc > 0.05:
            flags.append(("WARN", f"Accruals ratio {acc:.1%} (>5%)."))

    # Receivables / inventory growing faster than revenue (annual YoY, and latest quarter YoY)
    def growth_check(df, label, lag):
        if len(df) <= lag:
            return
        cur, prev = df.iloc[-1], df.iloc[-1 - lag]
        rev_g = _pct(cur["revenue"], prev["revenue"])
        for item in ("receivables", "inventory"):
            g = _pct(cur[item], prev[item])
            out[f"{item}_growth_{label}"] = g
            out[f"revenue_growth_{label}"] = rev_g
            if not np.isnan(g) and not np.isnan(rev_g) and cur[item] > 0.02 * cur["revenue"]:
                gap = g - rev_g
                outpacing = rev_g <= 0 or g > 1.25 * rev_g  # relative test avoids hypergrowth false alarms
                if gap > 15 and outpacing:
                    flags.append(("SEVERE", f"{item.title()} up {g:.0f}% vs revenue {rev_g:.0f}% ({label})."))
                elif gap > 7:
                    flags.append(("WARN", f"{item.title()} up {g:.0f}% vs revenue {rev_g:.0f}% ({label})."))
    growth_check(a, "annual", 1)
    growth_check(quarterly.dropna(subset=["revenue"]), "qtr_yoy", 4)

    # DSO trend (annual)
    if len(a) >= 2:
        dso = a["receivables"] / a["revenue"] * 365
        out["dso_latest"], out["dso_prior"] = float(dso.iloc[-1]), float(dso.iloc[-2])

    # Normalized earnings: effective tax rate swings inflate EPS
    if len(a) >= 2:
        etr = a["tax"] / a["pretax_income"]
        out["effective_tax_rate"] = float(etr.iloc[-1])
        if etr.iloc[-2] - etr.iloc[-1] > 0.08:
            flags.append(("WARN", f"Effective tax rate fell {etr.iloc[-2]:.0%} -> {etr.iloc[-1]:.0%}; "
                                  "part of EPS growth is tax, not operations."))

    sev = [f for f in flags if f[0] == "SEVERE"]
    checked = [f for f in flags if f[0] != "UNKNOWN"]
    out["verdict"] = "FAIL" if sev else ("CAUTION" if any(f[0] == "WARN" for f in flags) else "PASS" if checked else "UNKNOWN")
    out["unknown"] = unknown
    out["flags"] = flags
    return out


def magic_formula(annual: pd.DataFrame, quarterly: pd.DataFrame, info: dict) -> dict:
    """Greenblatt: earnings yield = EBIT/EV, return on capital = EBIT/(NWC + net fixed assets)."""
    ebit = _operating_ebit(annual, quarterly)
    bs = quarterly.dropna(subset=["current_assets"]).iloc[-1] if quarterly["current_assets"].notna().any() \
        else annual.iloc[-1]
    mcap = info.get("marketCap") or np.nan
    ev = mcap + np.nan_to_num(bs["total_debt"]) - np.nan_to_num(bs["cash"])
    nwc = max(np.nan_to_num(bs["current_assets"]) - np.nan_to_num(bs["cash"])
              - np.nan_to_num(bs["current_liabilities"]), 0.0)
    tangible_capital = nwc + np.nan_to_num(bs["net_ppe"])
    return {
        "ebit_ttm": ebit,
        "enterprise_value": ev,
        "earnings_yield": ebit / ev if ev and ev > 0 else np.nan,
        "return_on_capital": ebit / tangible_capital if tangible_capital > 0 else np.nan,
    }


def safety_net(annual: pd.DataFrame, quarterly: pd.DataFrame, info: dict, trends: dict, price: float | None = None) -> dict:
    """price: last close, used to rebuild market cap and P/E from the statements when the
    company profile (info) is unavailable (Yahoo blocks it on some cloud hosts)."""
    out, flags = {}, []
    a = annual.iloc[-1]
    bs = quarterly.dropna(subset=["current_assets"]).iloc[-1] if quarterly["current_assets"].notna().any() else a
    ebit = _operating_ebit(annual, quarterly)
    tax_rate = np.clip(np.nan_to_num(a["tax"] / a["pretax_income"], nan=0.21), 0, 0.35)
    invested = np.nan_to_num(bs["total_debt"]) + np.nan_to_num(bs["equity"]) - np.nan_to_num(bs["cash"])
    roic = ebit * (1 - tax_rate) / invested if invested > 0 else np.nan
    out["roic"] = roic
    if len(annual) >= 3:
        inv_hist = (annual["total_debt"].fillna(0) + annual["equity"] - annual["cash"].fillna(0))
        roic_hist = annual["operating_income"].fillna(annual["ebit"]) * (1 - tax_rate) / inv_hist
        out["roic_trend"] = [round(x, 3) for x in roic_hist.iloc[-4:].tolist()]
        inflecting = roic_hist.iloc[-1] > roic_hist.iloc[-3]
    else:
        inflecting = False
    if np.isnan(roic):
        flags.append(("WARN", "ROIC not computable (negative invested capital or missing data)."))
    elif roic >= 0.15:
        flags.append(("OK", f"ROIC {roic:.1%} >= 15%."))
    elif inflecting:
        flags.append(("WARN", f"ROIC {roic:.1%} below 15% but rising."))
    else:
        flags.append(("SEVERE", f"ROIC {roic:.1%} below 15% and not inflecting."))

    cr = bs["current_assets"] / bs["current_liabilities"] if bs["current_liabilities"] else np.nan
    ttm_fcf = _ttm(quarterly, "fcf")
    net_debt = np.nan_to_num(bs["total_debt"]) - np.nan_to_num(bs["cash"])
    debt_to_fcf = net_debt / ttm_fcf if ttm_fcf and ttm_fcf > 0 else np.nan
    out.update(current_ratio=cr, net_debt=net_debt, net_debt_to_fcf=debt_to_fcf)
    if net_debt <= 0:
        flags.append(("OK", "Net cash balance sheet."))
    elif not np.isnan(debt_to_fcf) and debt_to_fcf < 3:
        flags.append(("OK", f"Net debt {debt_to_fcf:.1f}x FCF (manageable)."))
    elif not np.isnan(debt_to_fcf) and debt_to_fcf < 6:
        flags.append(("WARN", f"Net debt {debt_to_fcf:.1f}x FCF."))
    else:
        flags.append(("SEVERE", "Net debt with negative FCF or >6x FCF: credit-crunch vulnerable."))
    if not np.isnan(cr) and cr < 1.0:
        flags.append(("WARN", f"Current ratio {cr:.2f} < 1.0."))

    # Valuation: PEG from forward P/E and consensus next-year growth
    fpe = info.get("forwardPE")
    growth = np.nan
    est = (trends or {}).get("earnings_estimate")
    if est is not None and "+1y" in getattr(est, "index", []):
        growth = float(est.loc["+1y", "growth"]) * 100
    peg_calc = fpe / growth if fpe and growth and growth > 0 else np.nan
    peg = info.get("trailingPegRatio") or info.get("pegRatio")
    mcap = info.get("marketCap") or np.nan
    shares = annual["shares"].dropna().iloc[-1] if "shares" in annual and annual["shares"].notna().any() else np.nan
    if (not mcap or np.isnan(mcap)) and price and shares == shares:
        mcap = price * shares
    fcf_yield = ttm_fcf / mcap if mcap and not np.isnan(mcap) and not np.isnan(ttm_fcf) else np.nan
    # Fallback PEG: trailing P/E over the 3-year net income growth rate
    ttm_ni = _ttm(quarterly, "net_income")
    ni = annual["net_income"].dropna()
    peg_trailing = trailing_pe = np.nan
    if mcap and not np.isnan(mcap) and ttm_ni and ttm_ni > 0:
        trailing_pe = mcap / ttm_ni
        if len(ni) >= 3 and ni.iloc[-3] > 0:
            g = ((ttm_ni / ni.iloc[-3]) ** (1 / 2.5) - 1) * 100  # ~2.5 years from 3 annual reports back to TTM
            peg_trailing = trailing_pe / g if g > 0 else np.nan
    out.update(forward_pe=fpe, next_year_eps_growth_pct=growth, peg_forward=peg_calc,
               peg_yahoo=peg, peg_trailing=peg_trailing, trailing_pe=trailing_pe,
               price_to_book=info.get("priceToBook"), fcf_yield=fcf_yield, market_cap=mcap)
    peg_used = peg if peg else peg_calc if peg_calc == peg_calc else peg_trailing
    if (not peg_used or np.isnan(peg_used)) and np.isnan(fcf_yield):
        flags.append(("WARN", "Valuation not checkable: no P/E, growth or market cap data right now."))
    elif peg_used and not np.isnan(peg_used) and peg_used < 1.5:
        flags.append(("OK", f"PEG {peg_used:.2f} < 1.5."))
    elif not np.isnan(fcf_yield) and fcf_yield >= 0.04:
        flags.append(("WARN", f"PEG {peg_used if peg_used else float('nan'):.2f} rich, but FCF yield "
                              f"{fcf_yield:.1%} supports the multiple."))
    else:
        flags.append(("SEVERE", f"PEG {peg_used if peg_used else float('nan'):.2f} and FCF yield "
                                f"{fcf_yield:.1%}: no valuation safety net."))
    out["flags"] = flags
    return out


def cross_check(symbol: str, yahoo_annual: pd.DataFrame) -> list:
    """Compare latest-year NI/OCF/FCF against FMP / Alpha Vantage when keys are set."""
    notes = []
    for p in secondary_providers(symbol):
        try:
            other = p.statements("annual")
        except Exception as e:
            notes.append(f"{p.name}: unavailable ({e})")
            continue
        common = yahoo_annual.index.intersection(other.index)
        if common.empty:
            notes.append(f"{p.name}: no overlapping fiscal years")
            continue
        d = common.max()
        for col in ("net_income", "operating_cf", "fcf"):
            y, o = yahoo_annual.loc[d, col], other.loc[d, col]
            diff = _pct(o, y)
            tag = "MISMATCH" if abs(diff) > 10 else "ok"
            notes.append(f"{p.name} {d.date()} {col}: yahoo {y/1e9:.2f}B vs {o/1e9:.2f}B ({diff:+.1f}%) {tag}")
    return notes


FINANCIAL_SECTORS = {"Financial Services"}


def not_applicable(reason: str) -> dict:
    return {"verdict": "N/A", "flags": [("WARN", reason)], "fcf_to_ni_3y": np.nan}


FIN_REASON = ("Financial company: operating cash flow mixes in loan/deposit flows, so FCF-vs-NI and "
              "receivables tests don't apply. Use book value, credit quality, and ROE instead.")


def phase1(symbol: str, price: float | None = None) -> dict:
    y = YahooProvider(symbol)
    annual, quarterly = y.statements("annual"), y.statements("quarterly")
    try:
        info = y.info() or {}
    except Exception:  # profile blocked on some cloud hosts: statements still work
        info = {}
    try:
        trends = y.estimate_trends() or {}
    except Exception:
        trends = {}
    if price is None:
        price = info.get("currentPrice")
    if price is None:
        try:
            price = float(y.prices("5d")["Close"].iloc[-1])
        except Exception:
            price = None
    is_fin = info.get("sector") in FINANCIAL_SECTORS
    return {
        "oglove": not_applicable(FIN_REASON) if is_fin else oglove(annual, quarterly),
        "magic_formula": magic_formula(annual, quarterly, info),
        "safety_net": safety_net(annual, quarterly, info, trends, price),
        "source_cross_check": cross_check(symbol, annual),
        "info": {k: info.get(k) for k in ("shortName", "sector", "industry", "marketCap",
                                          "currentPrice", "heldPercentInsiders",
                                          "heldPercentInstitutions", "shortPercentOfFloat")},
    }
