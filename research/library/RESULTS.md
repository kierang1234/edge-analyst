# Strategy library A-S: Phase 2 results (2026-12-07 18:47)

Pre-registration: `research/library/PREREG.md`. Criteria: `research/library/criteria.json`. Run: `research/library/results/20261207-1827_8b31e65` (commit 8b31e65).

**128 variants** were run (menus plus ablations) over 27 strategy x market cells. The bar for "meets the criteria" uses that N.

Every number below is the stitched **out-of-sample walk-forward** record after costs. Each fold's variant was picked from earlier trades only. In-sample numbers are not shown, because they are not evidence.

**Status counts:** NOT SUPPORTED 2, TOO FEW 25.

Status is not approval. Approval is your decision in `config/strategies.yaml`. Every strategy stays TESTING, and the answer for each is "no trade" unless you change it.

## Stocks

| ID | Strategy | Markets | Status | OOS trades | Dates | Win % | Avg R net | Gross | x1.5 costs | Invest longs | PF | Max DD R | Strict lower | DSR | Random pctl |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A | Earnings gap continuation | N100 | **TOO FEW** | 0 | – | – | – | – | – | – | – | – | – | – | – |
| B | Insider cluster + trigger | N100 | **TOO FEW** | 29 | 2021-02 → 2023-08 | 27.6 | -0.611 | -0.233 | -0.800 | -0.528 | 0.438 | 21.6 | -1.566 | 0.0 | 8.4 |
| C | News catalyst momentum | N100 | **TOO FEW** | 0 | – | – | – | – | – | – | – | – | – | – | – |
| D | Failed-news fade | N100 | **TOO FEW** | 0 | – | – | – | – | – | – | – | – | – | – | – |
| E | Post-earnings drift | N100 | **TOO FEW** | 88 | 2018-02 → 2023-10 | 38.6 | -0.152 | +0.123 | -0.290 | -0.083 | 0.786 | 20.19 | -0.692 | 0.0002 | 64.4 |
| F | Sympathy laggard | mega-cap pairs | **TOO FEW** | 0 | – | – | – | – | – | – | – | – | – | – | – |
| G | Short squeeze | N100 | **TOO FEW** | 0 | – | – | – | – | – | – | – | – | – | – | – |
| H | Analyst upgrade + RS | N100 | **NOT SUPPORTED** | 124 | 2022-01 → 2023-09 | 38.7 | -0.144 | +0.120 | -0.276 | -0.086 | 0.773 | 24.48 | -0.621 | – | 55.0 |
| I | Growth quality breakout | N100 | **TOO FEW** | 0 | – | – | – | – | – | – | – | – | – | – | – |
| K | No-news gap fade | N100 | **TOO FEW** | 0 | – | – | – | – | – | – | – | – | – | – | – |
| L | Insider selling + failed breakout | N100 | **TOO FEW** | 0 | – | – | – | – | – | – | – | – | – | – | – |

## Indices

| ID | Strategy | Markets | Status | OOS trades | Dates | Win % | Avg R net | Gross | x1.5 costs | Invest longs | PF | Max DD R | Strict lower | DSR | Random pctl |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| K | No-news gap fade | US index ETFs | **TOO FEW** | 18 | 2018-01 → 2018-03 | 27.8 | -0.370 | -0.306 | -0.402 | – | 0.532 | 6.66 | -1.331 | – | – |
| N | Cross-index SMT | QQQ-SPY | **TOO FEW** | 0 | – | – | – | – | – | – | – | – | – | – | – |
| N | Cross-index SMT | QQQ-DIA | **TOO FEW** | 0 | – | – | – | – | – | – | – | – | – | – | – |
| N | Cross-index SMT | SPY-DIA | **TOO FEW** | 0 | – | – | – | – | – | – | – | – | – | – | – |
| P | COT extreme + reversal | US index ETFs | **TOO FEW** | 3 | 2025-05 → 2025-08 | 0.0 | -2.226 | -2.176 | -2.251 | – | – | 6.68 | – | – | – |
| Q | Mega-cap earnings to index | QQQ | **TOO FEW** | 61 | 2021-10 → 2026-10 | 52.5 | +0.160 | +0.187 | +0.147 | – | 1.389 | 7.23 | -0.324 | 0.0561 | 76.4 |
| R | Breadth divergence | QQQ | **TOO FEW** | 0 | – | – | – | – | – | – | – | – | – | – | – |

## Commodities

| ID | Strategy | Markets | Status | OOS trades | Dates | Win % | Avg R net | Gross | x1.5 costs | Invest longs | PF | Max DD R | Strict lower | DSR | Random pctl |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| F | Sympathy laggard | commodity -> equity pairs | **TOO FEW** | 0 | – | – | – | – | – | – | – | – | – | – | – |
| M | Inventory reaction | crude (USO) | **TOO FEW** | 36 | 2021-07 → 2025-06 | 44.4 | -0.219 | -0.141 | -0.257 | – | 0.558 | 9.49 | -0.722 | 0.0 | 17.4 |
| M | Inventory reaction | gas (UNG) | **TOO FEW** | 10 | 2026-04 → 2026-11 | 60.0 | +0.211 | +0.255 | +0.189 | – | 2.346 | 1.32 | -0.546 | – | – |
| O | Gold / silver vs dollar and real yields | GLD SLV | **TOO FEW** | 0 | – | – | – | – | – | – | – | – | – | – | – |
| P | COT extreme + reversal | GLD SLV USO UNG CPER | **TOO FEW** | 11 | 2024-07 → 2026-11 | 18.2 | -0.878 | -0.839 | -0.897 | – | 0.11 | 10.12 | -1.701 | 0.0 | – |
| S | Seasonality + trigger | GLD SLV USO UNG CPER | **TOO FEW** | 9 | 2022-04 → 2023-11 | 55.6 | -0.385 | -0.317 | -0.419 | – | 0.45 | 5.78 | – | – | – |

## Cross-asset

| ID | Strategy | Markets | Status | OOS trades | Dates | Win % | Avg R net | Gross | x1.5 costs | Invest longs | PF | Max DD R | Strict lower | DSR | Random pctl |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| J | Macro event reaction | FOMC | **TOO FEW** | 51 | 2019-05 → 2026-10 | 37.3 | -0.229 | -0.178 | -0.254 | – | 0.558 | 15.97 | -0.836 | 0.0 | 1.6 |
| J | Macro event reaction | ISM | **NOT SUPPORTED** | 109 | 2018-10 → 2026-09 | 39.4 | -0.142 | -0.077 | -0.175 | – | 0.692 | 15.68 | -0.456 | 0.0 | 17.6 |
| J | Macro event reaction | NFP | **TOO FEW** | 0 | – | – | – | – | – | – | – | – | – | – | – |

## Why each cell got its status, ablations and flags

- **A Earnings gap continuation (stocks: N100)**: TOO FEW.
  - Why: no out-of-sample trades (the walk-forward sat out every fold or nothing triggered).
  - Walk-forward: sat out 24 of 24 folds (training average 0 or below, or under 30 training trades). In-sample best variant (for reference only, not evidence): 155 trades, -0.235R net, +0.052R gross.
  - Ablation (filter forced off, out-of-sample): index: 0 trades –R vs with filters 0 trades –R.
  - Data flags: survivorship (today's N100); guidance not tested.
- **B Insider cluster + trigger (stocks: N100)**: TOO FEW.
  - Why: 100+ out-of-sample trades; strict interval above 0 (1-0.05/128); deflated Sharpe > 0.95; positive at 1.5x costs; no year / market / regime over 50% of profit; beats 90% of random entries.
  - Walk-forward: sat out 4 of 6 folds (training average 0 or below, or under 30 training trades). In-sample best variant (for reference only, not evidence): 11 trades, +0.246R net, +0.609R gross.
  - Ablation (filter forced off, out-of-sample): mcap: 29 trades -0.611R; trend: 27 trades -0.691R vs with filters 29 trades -0.611R.
  - Data flags: survivorship; market cap uses today's shares.
- **C News catalyst momentum (stocks: N100)**: TOO FEW.
  - Why: no out-of-sample trades (the walk-forward sat out every fold or nothing triggered).
  - Walk-forward: sat out 24 of 24 folds (training average 0 or below, or under 30 training trades). In-sample best variant (for reference only, not evidence): 1 trades, +0.487R net, +0.664R gross.
  - Data flags: survivorship; news = 8-K only (GDELT refused).
- **D Failed-news fade (stocks: N100)**: TOO FEW.
  - Why: no out-of-sample trades (the walk-forward sat out every fold or nothing triggered).
  - Walk-forward: sat out 24 of 24 folds (training average 0 or below, or under 30 training trades). In-sample best variant (for reference only, not evidence): 403 trades, -0.288R net, -0.020R gross.
  - Data flags: survivorship; news = 8-K only; no sentiment.
- **E Post-earnings drift (stocks: N100)**: TOO FEW.
  - Why: 100+ out-of-sample trades; strict interval above 0 (1-0.05/128); deflated Sharpe > 0.95; positive at 1.5x costs; no year / market / regime over 50% of profit; beats 90% of random entries.
  - Walk-forward: sat out 3 of 9 folds (training average 0 or below, or under 30 training trades). In-sample best variant (for reference only, not evidence): 135 trades, -0.110R net, +0.202R gross.
  - Data flags: survivorship; revisions and guidance not tested.
- **F Sympathy laggard (stocks: mega-cap pairs)**: TOO FEW.
  - Why: no out-of-sample trades (the walk-forward sat out every fold or nothing triggered).
  - Walk-forward: sat out 24 of 24 folds (training average 0 or below, or under 30 training trades). In-sample best variant (for reference only, not evidence): 9 trades, -0.448R net, +0.374R gross.
  - Ablation (filter forced off, out-of-sample): catalyst: 0 trades –R vs with filters 0 trades –R.
  - Data flags: survivorship; commodity leaders have no catalyst data.
- **G Short squeeze (stocks: N100)**: TOO FEW.
  - Why: no out-of-sample trades (the walk-forward sat out every fold or nothing triggered).
  - Walk-forward: sat out 24 of 24 folds (training average 0 or below, or under 30 training trades). In-sample best variant (for reference only, not evidence): 111 trades, -0.252R net, +0.007R gross.
  - Ablation (filter forced off, out-of-sample): catalyst: 0 trades –R vs with filters 0 trades –R.
  - Data flags: survivorship; % of float uses today's float.
- **H Analyst upgrade + RS (stocks: N100)**: NOT SUPPORTED.
  - Why: strict interval above 0 (1-0.05/128); deflated Sharpe > 0.95; positive at 1.5x costs; no year / market / regime over 50% of profit; beats 90% of random entries.
  - Walk-forward: sat out 18 of 24 folds (training average 0 or below, or under 30 training trades). In-sample best variant (for reference only, not evidence): 370 trades, -0.070R net, +0.190R gross.
  - Ablation (filter forced off, out-of-sample): firm: 152 trades -0.215R vs with filters 124 trades -0.144R.
  - Data flags: survivorship; date-only rating times.
- **I Growth quality breakout (stocks: N100)**: TOO FEW.
  - Why: no out-of-sample trades (the walk-forward sat out every fold or nothing triggered).
  - Walk-forward: sat out 6 of 6 folds (training average 0 or below, or under 30 training trades). In-sample best variant (for reference only, not evidence): 190 trades, -0.226R net, +0.009R gross.
  - Ablation (filter forced off, out-of-sample): growth: 0 trades –R vs with filters 0 trades –R.
  - Data flags: survivorship; debt / equity dropped.
- **K No-news gap fade (stocks: N100)**: TOO FEW.
  - Why: no out-of-sample trades (the walk-forward sat out every fold or nothing triggered).
  - Walk-forward: sat out 12 of 12 folds (training average 0 or below, or under 30 training trades). In-sample best variant (for reference only, not evidence): 1014 trades, -0.202R net, -0.043R gross.
  - Ablation (filter forced off, out-of-sample): nonews: 0 trades –R vs with filters 0 trades –R.
  - Data flags: survivorship (stocks); news = 8-K only.
- **L Insider selling + failed breakout (stocks: N100)**: TOO FEW.
  - Why: no out-of-sample trades (the walk-forward sat out every fold or nothing triggered).
  - Walk-forward: sat out 9 of 9 folds (training average 0 or below, or under 30 training trades). In-sample best variant (for reference only, not evidence): 3823 trades, -0.529R net, -0.160R gross.
  - Ablation (filter forced off, out-of-sample): insider: 0 trades –R vs with filters 0 trades –R.
  - Data flags: survivorship; 10b5-1 sales not excluded.
- **K No-news gap fade (indices: US index ETFs)**: TOO FEW.
  - Why: 100+ out-of-sample trades; strict interval above 0 (1-0.05/128); deflated Sharpe > 0.95; positive at 1.5x costs; no year / market / regime over 50% of profit; beats 90% of random entries.
  - Walk-forward: sat out 27 of 28 folds (training average 0 or below, or under 30 training trades). In-sample best variant (for reference only, not evidence): 545 trades, -0.214R net, -0.149R gross.
  - Ablation (filter forced off, out-of-sample): nonews: 18 trades -0.370R vs with filters 18 trades -0.370R.
  - Data flags: survivorship (stocks); news = 8-K only.
- **N Cross-index SMT (indices: QQQ-SPY)**: TOO FEW.
  - Why: no out-of-sample trades (the walk-forward sat out every fold or nothing triggered).
  - Walk-forward: sat out 28 of 28 folds (training average 0 or below, or under 30 training trades). In-sample best variant (for reference only, not evidence): 560 trades, -0.116R net, -0.047R gross.
  - Ablation (filter forced off, out-of-sample): blackout: 0 trades –R vs with filters 0 trades –R.
  - Data flags: ETF proxies; DE40 / EU50 not tested.
- **N Cross-index SMT (indices: QQQ-DIA)**: TOO FEW.
  - Why: no out-of-sample trades (the walk-forward sat out every fold or nothing triggered).
  - Walk-forward: sat out 28 of 28 folds (training average 0 or below, or under 30 training trades). In-sample best variant (for reference only, not evidence): 792 trades, -0.066R net, -0.017R gross.
  - Ablation (filter forced off, out-of-sample): blackout: 0 trades –R vs with filters 0 trades –R.
  - Data flags: ETF proxies; DE40 / EU50 not tested.
- **N Cross-index SMT (indices: SPY-DIA)**: TOO FEW.
  - Why: no out-of-sample trades (the walk-forward sat out every fold or nothing triggered).
  - Walk-forward: sat out 28 of 28 folds (training average 0 or below, or under 30 training trades). In-sample best variant (for reference only, not evidence): 571 trades, -0.082R net, -0.016R gross.
  - Ablation (filter forced off, out-of-sample): blackout: 0 trades –R vs with filters 0 trades –R.
  - Data flags: ETF proxies; DE40 / EU50 not tested.
- **P COT extreme + reversal (indices: US index ETFs)**: TOO FEW.
  - Why: 100+ out-of-sample trades; strict interval above 0 (1-0.05/128); deflated Sharpe > 0.95; positive at 1.5x costs; no year / market / regime over 50% of profit; beats 90% of random entries.
  - Walk-forward: sat out 8 of 9 folds (training average 0 or below, or under 30 training trades). In-sample best variant (for reference only, not evidence): 30 trades, +0.052R net, +0.161R gross.
  - Data flags: ETF proxies; COT shutdown weeks skipped.
- **Q Mega-cap earnings to index (indices: QQQ)**: TOO FEW.
  - Why: 100+ out-of-sample trades; strict interval above 0 (1-0.05/128); deflated Sharpe > 0.95; no year / market / regime over 50% of profit; beats 90% of random entries.
  - Walk-forward: sat out 20 of 40 folds (training average 0 or below, or under 30 training trades). In-sample best variant (for reference only, not evidence): 149 trades, +0.085R net, +0.131R gross.
  - Data flags: today's index weights.
- **R Breadth divergence (indices: QQQ)**: TOO FEW.
  - Why: no out-of-sample trades (the walk-forward sat out every fold or nothing triggered).
  - Walk-forward: sat out 10 of 10 folds (training average 0 or below, or under 30 training trades). In-sample best variant (for reference only, not evidence): 22 trades, -0.099R net, -0.045R gross.
  - Data flags: breadth from today's N100 (survivorship).
- **F Sympathy laggard (commodities: commodity -> equity pairs)**: TOO FEW.
  - Why: no out-of-sample trades (the walk-forward sat out every fold or nothing triggered).
  - Walk-forward: sat out 0 of 0 folds (training average 0 or below, or under 30 training trades). In-sample best variant (for reference only, not evidence): none.
  - Data flags: survivorship; commodity leaders have no catalyst data.
- **M Inventory reaction (commodities: crude (USO))**: TOO FEW.
  - Why: 100+ out-of-sample trades; strict interval above 0 (1-0.05/128); deflated Sharpe > 0.95; positive at 1.5x costs; no year / market / regime over 50% of profit; beats 90% of random entries.
  - Walk-forward: sat out 15 of 24 folds (training average 0 or below, or under 30 training trades). In-sample best variant (for reference only, not evidence): 107 trades, -0.072R net, +0.003R gross.
  - Ablation (filter forced off, out-of-sample): skip: 5 trades -0.297R vs with filters 36 trades -0.219R.
  - Data flags: proxy surprise (seasonal change); ETF proxies and their volume.
- **M Inventory reaction (commodities: gas (UNG))**: TOO FEW.
  - Why: 100+ out-of-sample trades; strict interval above 0 (1-0.05/128); deflated Sharpe > 0.95; no year / market / regime over 50% of profit; beats 90% of random entries.
  - Walk-forward: sat out 21 of 24 folds (training average 0 or below, or under 30 training trades). In-sample best variant (for reference only, not evidence): 133 trades, +0.022R net, +0.054R gross.
  - Ablation (filter forced off, out-of-sample): skip: 10 trades +0.211R vs with filters 10 trades +0.211R.
  - Data flags: proxy surprise (seasonal change); ETF proxies and their volume.
- **O Gold / silver vs dollar and real yields (commodities: GLD SLV)**: TOO FEW.
  - Why: no out-of-sample trades (the walk-forward sat out every fold or nothing triggered).
  - Walk-forward: sat out 10 of 10 folds (training average 0 or below, or under 30 training trades). In-sample best variant (for reference only, not evidence): 396 trades, -0.436R net, -0.235R gross.
  - Ablation (filter forced off, out-of-sample): yields: 0 trades –R; dxy: 0 trades –R vs with filters 0 trades –R.
  - Data flags: ETF proxies (GLD, SLV, UUP).
- **P COT extreme + reversal (commodities: GLD SLV USO UNG CPER)**: TOO FEW.
  - Why: 100+ out-of-sample trades; strict interval above 0 (1-0.05/128); deflated Sharpe > 0.95; positive at 1.5x costs; no year / market / regime over 50% of profit; beats 90% of random entries.
  - Walk-forward: sat out 7 of 9 folds (training average 0 or below, or under 30 training trades). In-sample best variant (for reference only, not evidence): 56 trades, -0.065R net, +0.022R gross.
  - Data flags: ETF proxies; COT shutdown weeks skipped.
- **S Seasonality + trigger (commodities: GLD SLV USO UNG CPER)**: TOO FEW.
  - Why: 100+ out-of-sample trades; strict interval above 0 (1-0.05/128); deflated Sharpe > 0.95; positive at 1.5x costs; no year / market / regime over 50% of profit; beats 90% of random entries.
  - Walk-forward: sat out 4 of 6 folds (training average 0 or below, or under 30 training trades). In-sample best variant (for reference only, not evidence): 40 trades, +0.002R net, +0.081R gross.
  - Data flags: ETF proxies; seasonality from futures.
- **J Macro event reaction (cross-asset: FOMC)**: TOO FEW.
  - Why: 100+ out-of-sample trades; strict interval above 0 (1-0.05/128); deflated Sharpe > 0.95; positive at 1.5x costs; no year / market / regime over 50% of profit; beats 90% of random entries.
  - Walk-forward: sat out 26 of 40 folds (training average 0 or below, or under 30 training trades). In-sample best variant (for reference only, not evidence): 160 trades, -0.018R net, +0.037R gross.
  - Ablation (filter forced off, out-of-sample): skip: 47 trades -0.174R vs with filters 51 trades -0.229R.
  - Data flags: proxy surprise (first 5m move); CPI and central banks other than the Fed not tested; ETF proxies.
- **J Macro event reaction (cross-asset: ISM)**: NOT SUPPORTED.
  - Why: strict interval above 0 (1-0.05/128); deflated Sharpe > 0.95; positive at 1.5x costs; no year / market / regime over 50% of profit; beats 90% of random entries.
  - Walk-forward: sat out 8 of 40 folds (training average 0 or below, or under 30 training trades). In-sample best variant (for reference only, not evidence): 119 trades, -0.001R net, +0.067R gross.
  - Ablation (filter forced off, out-of-sample): skip: 103 trades -0.239R vs with filters 109 trades -0.142R.
  - Data flags: proxy surprise (first 5m move); CPI and central banks other than the Fed not tested; ETF proxies.
- **J Macro event reaction (cross-asset: NFP)**: TOO FEW.
  - Why: no out-of-sample trades (the walk-forward sat out every fold or nothing triggered).
  - Walk-forward: sat out 40 of 40 folds (training average 0 or below, or under 30 training trades). In-sample best variant (for reference only, not evidence): 81 trades, -0.168R net, -0.075R gross.
  - Ablation (filter forced off, out-of-sample): skip: 0 trades –R vs with filters 0 trades –R.
  - Data flags: proxy surprise (first 5m move); CPI and central banks other than the Fed not tested; ETF proxies.

## What can't be tested with free data
- guidance, estimate revisions
- real-time news beyond SEC 8-Ks (GDELT refused this network)
- historical index weights
- macro consensus
- European indices intraday
- CPI and central-bank releases other than the Fed
- point-in-time float
- same-day pre-market analyst actions
