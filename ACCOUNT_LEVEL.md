# Account-level check: ETF rules against holding the S&P 500

Built 2027-01-01 19:32 UTC by `python -m research.account_level`; rules fixed first in `research/account_level.json`. Daily, 2008 to November 2026, after estimated Invest costs. Seen data: descriptive, not proof of an edge.

## all

| Account | Growth a year | Volatility | Sharpe | Max drawdown | Worst year |
|---|---|---|---|---|---|
| SPY | 10.9% | 19.76% | 0.62 | -52.3% | 2008: -36.8% |
| same ETFs, always held | 6.96% | 16.82% | 0.48 | -46.3% | 2008: -30.4% |
| ETF-TREND | 3.39% | 6.78% | 0.53 | -13.8% | 2008: -4.7% |
| X2501 | 3.98% | 7.88% | 0.53 | -15.4% | 2022: -7.5% |
| MIX | 3.74% | 6.53% | 0.6 | -10.9% | 2022: -5.8% |

## 2008-2009

| Account | Growth a year | Volatility | Sharpe | Max drawdown | Worst year |
|---|---|---|---|---|---|
| SPY | -10.62% | 34.78% | -0.15 | -52.3% | 2008: -36.8% |
| same ETFs, always held | -3.9% | 30.16% | 0.02 | -46.3% | 2008: -30.4% |
| ETF-TREND | 0.32% | 4.65% | 0.09 | -5.4% | 2008: -4.7% |
| X2501 | 6.36% | 13.14% | 0.54 | -15.4% | 2008: -4.6% |
| MIX | 3.5% | 7.59% | 0.49 | -9.9% | 2008: -4.6% |

## 2010-2023

| Account | Growth a year | Volatility | Sharpe | Max drawdown | Worst year |
|---|---|---|---|---|---|
| SPY | 13.04% | 17.33% | 0.79 | -33.7% | 2022: -18.2% |
| same ETFs, always held | 7.36% | 14.85% | 0.55 | -32.1% | 2022: -10.9% |
| ETF-TREND | 3.02% | 6.86% | 0.47 | -13.8% | 2022: -4.1% |
| X2501 | 3.5% | 7.18% | 0.51 | -13.1% | 2022: -7.5% |
| MIX | 3.3% | 6.37% | 0.54 | -10.9% | 2022: -5.8% |

## 2010 on

| Account | Growth a year | Volatility | Sharpe | Max drawdown | Worst year |
|---|---|---|---|---|---|
| SPY | 13.78% | 17.12% | 0.84 | -33.7% | 2022: -18.2% |
| same ETFs, always held | 8.33% | 14.45% | 0.63 | -32.1% | 2022: -10.9% |
| ETF-TREND | 3.76% | 6.99% | 0.56 | -13.8% | 2022: -4.1% |
| X2501 | 3.7% | 7.0% | 0.55 | -13.1% | 2022: -7.5% |
| MIX | 3.77% | 6.39% | 0.61 | -10.9% | 2022: -5.8% |

## 2024-2026

| Account | Growth a year | Volatility | Sharpe | Max drawdown | Worst year |
|---|---|---|---|---|---|
| SPY | 17.4% | 16.09% | 1.08 | -18.8% | 2026: 8.3% |
| same ETFs, always held | 13.1% | 12.35% | 1.06 | -13.6% | 2026: 7.3% |
| ETF-TREND | 7.39% | 7.6% | 0.98 | -7.0% | 2026: 4.3% |
| X2501 | 4.67% | 6.02% | 0.79 | -5.4% | 2024: -1.2% |
| MIX | 6.05% | 6.48% | 0.94 | -5.5% | 2024: 2.6% |

## Verdicts

- **ETF-TREND: SAFER, NOT RICHER**. Invested 51.1% on average. Sharpe minus SPY's, 97.5% interval: -0.52 to 0.36. SPY at the same average exposure: 5.94% a year, drawdown -29.8%.
- **X2501: SAFER, NOT RICHER**. Invested 57.2% on average. Sharpe minus SPY's, 97.5% interval: -0.5 to 0.3. SPY at the same average exposure: 6.61% a year, drawdown -32.9%.
- **MIX: SAFER, NOT RICHER**. Invested 54.1% on average. Sharpe minus SPY's, 97.5% interval: -0.4 to 0.34. SPY at the same average exposure: 6.28% a year, drawdown -31.4%.

Caveats: today's ETFs only: closed ones are missing; US dollar returns: the EUR account's currency swings are not included; prices are dividend-adjusted; withholding tax is not charged.
