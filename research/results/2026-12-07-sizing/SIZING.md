# Volatility-scaled sizing on the strategies that held up (descriptive)

Pre-registered in `research/sizing_vol.json` (commit 6e3cf3c, before this ran). Same trades and R as PORTFOLIO.md (one-look replications on international indices; B3 on 8 index CFDs; Trading 212 costs). Only the risk per signal changes. The trades were seen before, so this is a sizing study, not new evidence for the strategies. The pre-registration lists both 95% and 97.5%: the decision uses the stricter 97.5% (two rules tried).

- **Flat:** 0.5% per signal date.
- **V1 market vol:** x clip(the market's usual 20-day volatility over the past year / its 20-day volatility now, 0.5, 2): bigger in calm markets, smaller in wild ones.
- **V2 portfolio vol:** x clip(usual / the set's last-24-month volatility, 0.5, 2), per month.

## Steady three (B3 rotation, E20 dip-buy, N3 Turnaround Tuesday): decides

| Era | Sizing | %/yr | Max DD | Return / DD | Sharpe | Avg weight |
|---|---|---|---|---|---|---|
| all | flat | +1.78% | 10.3% | 0.172 | 0.538 | 1.0 |
| all | V1_market_vol | +1.87% | 14.0% | 0.134 | 0.485 | 1.071 |
| all | V2_portfolio_vol | +1.56% | 11.0% | 0.142 | 0.549 | 0.877 |
| early | flat | +1.69% | 10.3% | 0.163 | 0.512 | 1.0 |
| early | V1_market_vol | +1.55% | 14.0% | 0.111 | 0.422 | 1.071 |
| early | V2_portfolio_vol | +1.09% | 11.0% | 0.099 | 0.414 | 0.877 |
| recent | flat | +1.93% | 7.6% | 0.253 | 0.582 | 1.0 |
| recent | V1_market_vol | +2.46% | 10.9% | 0.225 | 0.585 | 1.071 |
| recent | V2_portfolio_vol | +2.40% | 5.4% | 0.446 | 0.753 | 0.877 |

Sharpe difference vs flat, 2010-2026, 97.5% interval: V1 [-0.131, 0.143], V2 [0.044, 0.323]

## All seven (reported only)

| Era | Sizing | %/yr | Max DD | Return / DD | Sharpe | Avg weight |
|---|---|---|---|---|---|---|
| all | flat | +6.85% | 16.3% | 0.419 | 0.822 | 1.0 |
| all | V1_market_vol | +7.70% | 15.5% | 0.498 | 0.774 | 1.065 |
| all | V2_portfolio_vol | +6.82% | 15.4% | 0.442 | 0.751 | 0.919 |
| early | flat | +9.67% | 8.4% | 1.156 | 1.03 | 1.0 |
| early | V1_market_vol | +10.72% | 11.1% | 0.963 | 0.949 | 1.065 |
| early | V2_portfolio_vol | +9.34% | 8.8% | 1.066 | 0.892 | 0.919 |
| recent | flat | +1.84% | 16.3% | 0.113 | 0.321 | 1.0 |
| recent | V1_market_vol | +2.36% | 15.5% | 0.153 | 0.35 | 1.065 |
| recent | V2_portfolio_vol | +2.35% | 15.4% | 0.152 | 0.418 | 0.919 |

Sharpe difference vs flat, 2010-2026, 97.5% interval: V1 [-0.066, 0.156], V2 [-0.113, 0.354]

## Verdict

- V1 market vol: **no help**
- V2 portfolio vol: **no help**

Eras: early 1980-2009, recent 2010-2026. Cash indices stand in for their CFDs. Today's index list. Paper only; any change to live sizing is the user's call. Never re-run (one look).
