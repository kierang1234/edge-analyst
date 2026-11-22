# Replication of the same-day ICT strategies on new markets

Plan `research/replicate_ict.json` (written before any run). Bars to 2026-11-20. Fixed variants, no re-picking. Net R after Trading 212 spreads (estimates where the plan says so). Evidence only: no book label changes.

## S43 (stoch_rsi+volume+order_flow+htf_bias)

| Markets | Trades | Dates | Win % | Gross R | Net R | 95% interval | Break-even cost | Verdict |
|---|---|---|---|---|---|---|---|---|
| indices_new | 27 | 2016-02-09 to 2026-11-02 | 37.0 | +0.070 | -0.126 | -0.484 to +0.235 | 0.011% | fails |
| commodities_new | 71 | 2016-02-09 to 2026-09-11 | 29.6 | -0.052 | -0.253 | -0.478 to -0.013 | -0.015% | fails |
| stocks_nasdaq | 970 | 2016-02-03 to 2026-11-20 | 29.8 | +0.216 | -0.720 | -0.797 to -0.641 | 0.071% | fails |
| original_8 | 117 | 2016-02-03 to 2026-09-17 | 54.7 | +0.426 | +0.307 | +0.109 to +0.499 | 0.094% | replicates (in-sample) |
| new_cfd_pooled | 98 | 2016-02-09 to 2026-11-02 | 31.6 | -0.018 | -0.218 | -0.413 to -0.019 | -0.004% | fails |

## S25 (stoch_rsi+volume+order_flow+discount+htf_bias)

| Markets | Trades | Dates | Win % | Gross R | Net R | 95% interval | Break-even cost | Verdict |
|---|---|---|---|---|---|---|---|---|
| indices_new | 13 | 2016-03-09 to 2026-10-28 | 53.8 | +0.232 | +0.078 | -0.487 to +0.661 | 0.049% | positive, not significant |
| commodities_new | 34 | 2016-02-09 to 2026-09-11 | 38.2 | -0.066 | -0.203 | -0.494 to +0.098 | -0.027% | fails |
| stocks_nasdaq | 399 | 2016-02-02 to 2026-11-20 | 33.8 | +0.110 | -0.583 | -0.694 to -0.476 | 0.049% | fails |
| original_8 | 45 | 2016-02-03 to 2026-07-23 | 71.1 | +0.599 | +0.504 | +0.245 to +0.743 | 0.159% | positive, not significant (in-sample) |
| new_cfd_pooled | 47 | 2016-02-09 to 2026-10-28 | 42.6 | +0.017 | -0.125 | -0.398 to +0.145 | 0.005% | fails |

## S26 (stoch_rsi+volume+order_flow+discount)

| Markets | Trades | Dates | Win % | Gross R | Net R | 95% interval | Break-even cost | Verdict |
|---|---|---|---|---|---|---|---|---|
| indices_new | 14 | 2020-02-28 to 2026-10-28 | 57.1 | +0.220 | +0.023 | -0.437 to +0.484 | 0.041% | positive, not significant |
| commodities_new | 58 | 2017-06-30 to 2026-10-28 | 39.7 | -0.053 | -0.220 | -0.442 to +0.018 | -0.019% | fails |
| stocks_nasdaq | 781 | 2016-02-03 to 2026-11-20 | 33.8 | +0.157 | -0.611 | -0.693 to -0.527 | 0.063% | fails |
| original_8 | 130 | 2016-03-02 to 2026-11-06 | 53.1 | +0.302 | +0.213 | +0.051 to +0.373 | 0.082% | replicates (in-sample) |
| new_cfd_pooled | 72 | 2017-06-30 to 2026-10-28 | 43.1 | -0.000 | -0.173 | -0.383 to +0.038 | -0.000% | fails |
