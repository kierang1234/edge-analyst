# Regime playbook (Phase 5)

Generated 2026-11-21 11:21 UTC from engine run `20261121-0216` by `python -m quantscreen.edge playbook`. Rules: `validation/playbook.json` (written before the run).

## Summary

- 7260 development trades from run 20261121-0216, 2023-12-20 to 2026-05-19 (holdout from 2026-05-20 not read). Regimes: range 2967, trend up 1698, trend down 1533, high volatility 608, quiet / squeeze 454.
- Walk-forward playbook (cells that made money in earlier quarters only): 401 trades 2024-04-01 to 2026-05-19, -0.291R a trade after costs (95% interval -0.403 to -0.175), -4.57R a month; every trade in the same quarters: -0.171R over 6601. Meets the objective: no.
- No setup x regime cell has a 95% interval above zero, even in-sample.
- So the playbook for every regime is currently: no tested intraday trade. The live card says which regime it is, the expected R for the setup there (shrunk, descriptive) and a size of 0 until a setup is proven.

## Setup x regime (development, in-sample description)

Each cell: trades, average net R after costs, 95% day-blocked interval. Win rate is reported, never optimised.

| Setup | All | high volatility | chop | trend up | trend down | quiet / squeeze | range |
|---|---|---|---|---|---|---|---|
| level_break_retest | 1901 · -0.122R · 41% | 136 · -0.101R · 40% (-0.3076 to 0.1293) | – | 417 · -0.042R · 43% (-0.169 to 0.0884) | 454 · -0.110R · 42% (-0.2343 to 0.012) | 185 · -0.174R · 36% (-0.3336 to -0.0123) | 709 · -0.168R · 40% (-0.258 to -0.0754) |
| range_reversion | 847 · -0.124R · 39% | 102 · -0.064R · 39% (-0.3855 to 0.3436) | – | – | – | 19 · -0.302R · 26% | 726 · -0.128R · 40% (-0.2412 to -0.019) |
| sweep_reclaim_ct | 720 · -0.163R · 36% | 40 · -0.037R · 40% | – | 402 · -0.196R · 35% (-0.3225 to -0.058) | 278 · -0.134R · 37% (-0.3227 to 0.0671) | – | – |
| range_reversion_reentry | 609 · -0.377R · 37% | 70 · -0.184R · 41% (-0.4565 to 0.1223) | – | – | – | 34 · -0.120R · 38% (-0.5233 to 0.3685) | 505 · -0.420R · 37% (-0.5966 to -0.2671) |
| sweep_reclaim | 534 · -0.209R · 37% | 50 · +0.161R · 52% (-0.27 to 0.4676) | – | 50 · -0.200R · 40% (-0.5461 to 0.1974) | 52 · -0.400R · 29% (-0.7276 to -0.0222) | 18 · -0.461R · 33% | 364 · -0.222R · 35% (-0.3484 to -0.0901) |
| sweep_reclaim_reentry | 416 · -0.241R · 36% | 33 · -0.575R · 30% (-0.9444 to -0.1878) | – | 73 · -0.293R · 37% (-0.5627 to -0.03) | 42 · -0.002R · 36% (-0.6828 to 0.9984) | 36 · +0.003R · 31% (-0.6297 to 1.0958) | 232 · -0.258R · 38% (-0.4842 to -0.032) |
| trend_pullback | 414 · -0.227R · 35% | 36 · -0.345R · 33% | – | 194 · -0.246R · 34% (-0.365 to -0.1209) | 184 · -0.183R · 36% (-0.3122 to -0.0419) | – | – |
| sweep_reclaim_reentry_ct | 352 · -0.077R · 38% | 17 · -0.665R · 18% | – | 183 · -0.076R · 38% (-0.2756 to 0.1445) | 150 · -0.030R · 38% (-0.3625 to 0.2872) | 1 · +0.885R · 100% | 1 · +1.751R · 100% |
| level_break_retest_reentry | 346 · -0.232R · 40% | 22 · -0.603R · 27% | – | 77 · -0.191R · 42% (-0.4499 to 0.0892) | 54 · -0.363R · 37% (-0.6472 to -0.0633) | 36 · +0.053R · 50% (-0.3827 to 0.6062) | 157 · -0.220R · 39% (-0.4355 to 0.0322) |
| trend_pullback_reentry | 318 · -0.175R · 42% | 30 · -0.568R · 33% | – | 154 · -0.116R · 42% (-0.2604 to 0.0286) | 134 · -0.154R · 43% (-0.4595 to 0.2067) | – | – |
| vwap_reclaim | 250 · -0.070R · 41% | 16 · -0.122R · 38% | – | 38 · -0.181R · 37% (-0.4999 to 0.1745) | 43 · -0.066R · 42% (-0.4343 to 0.351) | 56 · -0.207R · 36% (-0.4699 to 0.0861) | 97 · +0.059R · 46% (-0.182 to 0.3112) |
| vwap_reclaim_reentry | 213 · -0.317R · 38% | 19 · +0.093R · 58% | – | 33 · -0.285R · 46% (-0.5527 to -0.0019) | 37 · -0.632R · 40% (-1.823 to 0.2375) | 32 · -0.238R · 31% (-0.6309 to 0.1786) | 92 · -0.314R · 33% (-0.645 to 0.166) |
| opening_range_breakout | 159 · -0.164R · 41% | 19 · -0.244R · 32% | – | 33 · +0.233R · 52% (-0.3338 to 0.9587) | 51 · -0.099R · 43% (-0.4303 to 0.2627) | 7 · +0.284R · 57% | 49 · -0.532R · 33% (-0.9069 to -0.0867) |
| opening_range_breakout_reentry | 86 · -0.366R · 35% | 12 · +0.194R · 50% | – | 19 · -0.493R · 26% | 36 · -0.591R · 33% (-0.9929 to -0.1912) | 1 · -0.125R · 0% | 18 · -0.169R · 39% |
| squeeze_breakout_reentry | 47 · +0.042R · 38% | 3 · +0.007R · 33% | – | 16 · -0.404R · 31% | 9 · +0.307R · 33% | 11 · +0.078R · 36% | 8 · +0.600R · 62% |
| squeeze_breakout | 42 · -0.150R · 40% | 3 · +0.017R · 33% | – | 9 · +0.180R · 67% | 9 · -0.229R · 33% | 18 · -0.249R · 33% | 3 · -0.473R · 33% |
| vwap_reclaim_reentry_ct | 6 · -0.509R · 17% | – | – | – | – | – | 6 · -0.509R · 17% |

## Walk-forward selection

| Quarter | Cells in the playbook | Playbook trades | All trades |
|---|---|---|---|
| 2024Q2 | none | 0 | 700 |
| 2024Q3 | sweep_reclaim_ct in trend down, sweep_reclaim_reentry_ct in trend up | 73 | 804 |
| 2024Q4 | level_break_retest in trend up | 29 | 747 |
| 2025Q1 | level_break_retest in trend up, vwap_reclaim in range, vwap_reclaim_reentry in range | 55 | 783 |
| 2025Q2 | level_break_retest in trend up, level_break_retest_reentry in trend up, trend_pullback_reentry in trend up | 84 | 787 |
| 2025Q3 | range_reversion in high volatility, sweep_reclaim in high volatility, sweep_reclaim_reentry_ct in trend up, vwap_reclaim in range | 33 | 665 |
| 2025Q4 | range_reversion in high volatility, sweep_reclaim in high volatility, sweep_reclaim_reentry_ct in trend up, vwap_reclaim in range, vwap_reclaim in trend down | 44 | 787 |
| 2026Q1 | level_break_retest_reentry in quiet / squeeze, range_reversion in high volatility, sweep_reclaim in high volatility, sweep_reclaim_reentry in quiet / squeeze, vwap_reclaim in range, vwap_reclaim in trend down | 59 | 819 |
| 2026Q2 | level_break_retest_reentry in quiet / squeeze, sweep_reclaim in high volatility, sweep_reclaim_ct in high volatility, sweep_reclaim_reentry in quiet / squeeze, sweep_reclaim_reentry in trend down, sweep_reclaim_reentry_ct in trend down, vwap_reclaim in range | 24 | 509 |

## What each regime gets

- Trend up / trend down, range, quiet / squeeze, high volatility, chop: only setups whose cell is positive out of sample. None is yet; the card shows the regime, the armed if/then plans and the best trade elsewhere (none while nothing is proven).
- High volatility: setups whose result holds there, at a smaller size; none qualifies.
- Chop / no edge anywhere: say so. The swing setup `daily_pullback_uptrend` is in its forward test (validation/forward_pullback_wide.json).

Size by edge: factor 0 when expected R <= 0 or the setup isn't proven; proven A+ 1.0, A 0.75, B 0.5 of the base risk.
