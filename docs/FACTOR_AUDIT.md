# Factor audit (Phase 3)

Generated 2026-11-21 10:16 UTC from engine run `20261121-0216` by `python -m quantscreen.edge factors`.

## Summary

- 9331 trades from run 20261121-0216; development 7260 trades 2023-12-20 to 2026-05-19, walk-forward out-of-sample 5097 trades 2024-10-01 to 2026-05-19 (7 quarters). Holdout from 2026-05-20 not read.
- 54 readings: 1 KEEP, 20 MERGE (duplicates), 33 DROP. 54 tested, so about 2.7 would pass a plain 95% test by luck: intervals are Bonferroni-corrected (z 3.31).
- Meta-model on 10 readings: Brier 0.2393 vs 0.2385 for the training win rate (skill -0.33%, interval on the gain -0.0017 to 0.0002), AUC 0.502.
- Taking only trades it rates above the base rate: 2437 of 5097 trades at -0.147R vs -0.171R for all (lift +0.024R, 95% interval -0.0175 to 0.0676); -18.33R a month vs -44.59R (fewer trades, not a better edge per trade).
- KEEP, but mechanical (cost arithmetic, not a market signal): trade/cost (R). Trades whose cost is a small share of the stop do better after costs; it repeats Phase 2's finding.
- No market reading passes: none of the trend, momentum, volume, structure, context, regime or volatility readings adds measured out-of-sample information about a trade's result after costs.
- Nothing meets the objective (100+ trades, interval above zero, drawdown limit): no trade.

## Data

- Trades: 9331 (readings failed on 0).
- Development: 7260 trades, 2023-12-20 to 2026-05-19.
- Walk-forward out-of-sample (development): 5097 trades, 2024-10-01 to 2026-05-19; expanding window, at least 4 training quarters, training trades close 1 day before the test quarter.
- Holdout: trades from 2026-05-20 (2071 trades), release engine_params v2, uses so far: 0.
- Survivorship bias: today's Nasdaq-100 members only; removed or delisted names are missing from the free data, so stock results are biased upward.
- Stock 15m bars come from Alpaca's IEX feed (a few % of the tape): volume readings on stocks are IEX volume.
- Index and crude markets use their futures (NQ=F, CL=F).
- Every number here is on development data, walk-forward by quarter; it is not the holdout.

## Verdicts

| Reading | Group | Coverage | IC | Same sign | OOS lift R (Bonferroni) | Drop-one Brier | VIF | Verdict | Why |
|---|---|---|---|---|---|---|---|---|---|
| trade/cost (R) | trade | 100% | -0.1639 | 1.0 | +0.076 (0.0167 to 0.1349) | +0.00010 | 2.0 | KEEP | out-of-sample lift +0.076R a trade (Bonferroni interval +0.017 to +0.135); mechanical, not a market signal: cost is subtracted from every trade's R, so a trade whose cost is a small share of its stop scores better by arithmetic |
| context/relative strength vs QQQ % | context | 100% | 0.0221 | 0.64 | +0.029 (-0.0356 to 0.0926) |  | 4.8 | MERGE | moves with 'context/relative strength vs QQQ (20 sessions)' (Spearman +0.87): one piece of information, keep one |
| group/groups aligned | group | 100% | 0.0623 | 0.82 | +0.011 (-0.068 to 0.0896) |  | 13.5 | MERGE | moves with 'group/momentum score' (Spearman +0.74): one piece of information, keep one |
| group/structure score | group | 100% | 0.0386 | 0.82 | +0.002 (-0.0751 to 0.0794) |  | 1000000.0 | MERGE | moves with 'group/momentum score' (Spearman +0.71): one piece of information, keep one |
| group/total score | group | 100% | 0.0586 | 0.82 | +0.019 (-0.0573 to 0.0963) |  | 1000000.0 | MERGE | moves with 'group/momentum score' (Spearman +0.80): one piece of information, keep one |
| group/trend score | group | 100% | 0.0382 | 0.73 | -0.001 (-0.0774 to 0.075) |  | 1000000.0 | MERGE | moves with 'regime/EMA 20 slope 1h' (Spearman +0.71): one piece of information, keep one |
| momentum/RSI | momentum | 100% | 0.0658 | 0.82 | +0.006 (-0.0724 to 0.0837) |  | 579163.3 | MERGE | moves with 'group/momentum score' (Spearman +0.83): one piece of information, keep one |
| momentum/Stochastic RSI K | momentum | 100% | 0.0529 | 0.82 | +0.036 (-0.0317 to 0.103) |  | 3.5 | MERGE | moves with 'momentum/MACD histogram' (Spearman +0.71): one piece of information, keep one |
| momentum/rate of change | momentum | 100% | 0.05 | 0.91 | +0.017 (-0.0662 to 0.1003) |  | 1000000.0 | MERGE | moves with 'group/momentum score' (Spearman +0.85): one piece of information, keep one |
| regime/15m trending with the trade | regime | 100% | 0.0485 | 0.82 | +0.026 (-0.0748 to 0.1267) |  | 6.7 | MERGE | moves with 'group/momentum score' (Spearman +0.67): one piece of information, keep one |
| regime/1h trending with the trade | regime | 100% | 0.036 | 0.82 | -0.003 (-0.1035 to 0.0972) |  | 5.8 | MERGE | moves with 'regime/EMA 20 slope 1h' (Spearman +0.80): one piece of information, keep one |
| regime/EMA 20 slope 15m | regime | 100% | 0.0426 | 0.73 | +0.002 (-0.0763 to 0.0797) |  | 5.7 | MERGE | moves with 'group/momentum score' (Spearman +0.77): one piece of information, keep one |
| regime/EMA 20 slope 1d | regime | 100% | 0.0034 | 0.45 | -0.032 (-0.1007 to 0.0358) |  | 5.5 | MERGE | moves with 'regime/1d trending with the trade' (Spearman +0.74): one piece of information, keep one |
| structure/1h swing break | structure | 100% | 0.027 | 0.64 | +0.012 (-0.0837 to 0.1084) |  | 1000000.0 | MERGE | moves with 'group/momentum score' (Spearman +0.55): one piece of information, keep one |
| structure/distance from VWAP (ATRs) | structure | 100% | 0.05 | 0.73 | +0.039 (-0.0321 to 0.1098) |  | 6.7 | MERGE | moves with 'trade/room left today (daily ATRs)' (Spearman -0.77): one piece of information, keep one |
| structure/place in prior-day range | structure | 100% | 0.0485 | 0.82 | +0.003 (-0.0755 to 0.0812) |  | 17.4 | MERGE | moves with 'group/momentum score' (Spearman +0.73): one piece of information, keep one |
| structure/prior-day range | structure | 100% | 0.0411 | 0.73 | +0.003 (-0.0755 to 0.0812) |  | 1000000.0 | MERGE | moves with 'group/momentum score' (Spearman +0.75): one piece of information, keep one |
| trend/1h ADX direction | trend | 100% | 0.0385 | 0.82 | +0.005 (-0.0819 to 0.0911) |  | 304420.5 | MERGE | moves with 'regime/EMA 20 slope 1h' (Spearman +0.77): one piece of information, keep one |
| trend/1h EMA 20 slope | trend | 100% | 0.0349 | 0.73 | -0.012 (-0.0785 to 0.0549) |  | 420898.2 | MERGE | moves with 'regime/EMA 20 slope 1h' (Spearman +0.86): one piece of information, keep one |
| volume/OBV slope (8 bars) | volume | 100% | 0.045 | 0.82 | +0.030 (-0.0428 to 0.1036) |  | 1000000.0 | MERGE | moves with 'group/volume score' (Spearman +0.82): one piece of information, keep one |
| volume/price vs VWAP | volume | 100% | 0.067 | 0.82 | +0.062 (-0.0238 to 0.1469) |  | 1000000.0 | MERGE | moves with 'trade/room left today (daily ATRs)' (Spearman -0.69): one piece of information, keep one |
| context/QQQ 5-day change % | context | 100% | 0.011 | 0.55 | -0.015 (-0.0993 to 0.0684) | -0.00020 | 1.5 | DROP | no measured value: out-of-sample lift -0.015R (Bonferroni interval -0.0993 to 0.0684); removing it from the meta-model doesn't make the Brier score reliably worse |
| context/QQQ trend (EMA 20 vs 50) | context | 100% | -0.0054 | 0.45 | +0.008 (-0.0765 to 0.093) |  | 1000000.0 | DROP | no measured value: out-of-sample lift +0.008R (Bonferroni interval -0.0765 to 0.093) |
| context/VIX change | context | 100% | -0.0114 | 0.73 | -0.004 (-0.1756 to 0.1682) |  | 889084.7 | DROP | no measured value: out-of-sample lift -0.004R (Bonferroni interval -0.1756 to 0.1682) |
| context/VIX level | context | 100% | 0.0054 | 0.45 | -0.008 (-0.0357 to 0.0198) |  | 1.2 | DROP | no measured value: out-of-sample lift -0.008R (Bonferroni interval -0.0357 to 0.0198) |
| context/relative strength vs QQQ (20 sessions) | context | 100% | 0.016 | 0.82 | +0.005 (-0.0502 to 0.0605) |  | 1000000.0 | DROP | no measured value: out-of-sample lift +0.005R (Bonferroni interval -0.0502 to 0.0605) |
| group/context score | group | 100% | 0.0037 | 0.64 | -0.040 (-0.1478 to 0.0669) |  | 1000000.0 | DROP | no measured value: out-of-sample lift -0.040R (Bonferroni interval -0.1478 to 0.0669) |
| group/momentum score | group | 100% | 0.068 | 0.82 | +0.016 (-0.0576 to 0.0889) | -0.00000 | 1000000.0 | DROP | no measured value: out-of-sample lift +0.016R (Bonferroni interval -0.0576 to 0.0889); removing it from the meta-model doesn't make the Brier score reliably worse |
| group/volume score | group | 100% | 0.0635 | 0.82 | +0.050 (-0.0266 to 0.1262) | -0.00010 | 1000000.0 | DROP | no measured value: out-of-sample lift +0.050R (Bonferroni interval -0.0266 to 0.1262); removing it from the meta-model doesn't make the Brier score reliably worse |
| momentum/MACD histogram | momentum | 100% | 0.0359 | 0.73 | +0.026 (-0.0644 to 0.117) | -0.00000 | 958302.7 | DROP | no measured value: out-of-sample lift +0.026R (Bonferroni interval -0.0644 to 0.117); removing it from the meta-model doesn't make the Brier score reliably worse |
| momentum/RSI distance from 50 | momentum | 100% | -0.0016 | 0.73 | -0.030 (-0.0981 to 0.038) |  | 2.8 | DROP | no measured value: out-of-sample lift -0.030R (Bonferroni interval -0.0981 to 0.038) |
| momentum/Stochastic RSI | momentum | 100% | 0.0268 | 1.0 | +0.029 (-0.0835 to 0.1423) |  | 377776.8 | DROP | no measured value: out-of-sample lift +0.029R (Bonferroni interval -0.0835 to 0.1423) |
| regime/1d trending with the trade | regime | 100% | -0.0042 | 0.45 | -0.038 (-0.1507 to 0.0742) |  | 2.9 | DROP | no measured value: out-of-sample lift -0.038R (Bonferroni interval -0.1507 to 0.0742) |
| regime/ADX 15m | regime | 100% | 0.0083 | 0.64 | -0.012 (-0.0722 to 0.0485) |  | 2.2 | DROP | no measured value: out-of-sample lift -0.012R (Bonferroni interval -0.0722 to 0.0485) |
| regime/ADX 1d | regime | 100% | -0.0148 | 0.64 | -0.000 (-0.062 to 0.0612) |  | 1.1 | DROP | no measured value: out-of-sample lift -0.000R (Bonferroni interval -0.062 to 0.0612) |
| regime/ADX 1h | regime | 100% | 0.0195 | 0.73 | +0.006 (-0.0542 to 0.0672) |  | 1.5 | DROP | no measured value: out-of-sample lift +0.006R (Bonferroni interval -0.0542 to 0.0672) |
| regime/ATR percentile 1d | regime | 100% | 0.0262 | 0.73 | +0.029 (-0.0339 to 0.091) |  | 1.2 | DROP | no measured value: out-of-sample lift +0.029R (Bonferroni interval -0.0339 to 0.091) |
| regime/ATR percentile 1h | regime | 100% | -0.0011 | 0.36 | -0.012 (-0.085 to 0.0614) |  | 1.7 | DROP | no measured value: out-of-sample lift -0.012R (Bonferroni interval -0.085 to 0.0614) |
| regime/EMA 20 slope 1h | regime | 100% | 0.0415 | 0.91 | +0.004 (-0.0711 to 0.0792) | -0.00010 | 4.7 | DROP | no measured value: out-of-sample lift +0.004R (Bonferroni interval -0.0711 to 0.0792); removing it from the meta-model doesn't make the Brier score reliably worse |
| time/minutes since the open | time | 100% | 0.0129 | 0.45 | -0.011 (-0.0783 to 0.0561) |  | 2.6 | DROP | no measured value: out-of-sample lift -0.011R (Bonferroni interval -0.0783 to 0.0561) |
| trade/R:R to target 1 after costs | trade | 100% | -0.0561 | 0.91 | +0.005 (-0.0641 to 0.0734) | -0.00000 | 1.5 | DROP | no measured value: out-of-sample lift +0.005R (Bonferroni interval -0.0641 to 0.0734); removing it from the meta-model doesn't make the Brier score reliably worse |
| trade/day's range already done (daily ATRs) | trade | 100% | -0.028 | 0.82 | +0.029 (-0.0409 to 0.1) |  | 4.3 | DROP | no measured value: out-of-sample lift +0.029R (Bonferroni interval -0.0409 to 0.1) |
| trade/room left today (daily ATRs) | trade | 100% | -0.0778 | 0.91 | +0.016 (-0.054 to 0.0863) | -0.00040 | 4.3 | DROP | no measured value: out-of-sample lift +0.016R (Bonferroni interval -0.054 to 0.0863); removing it from the meta-model doesn't make the Brier score reliably worse |
| trade/stop distance (ATRs) | trade | 100% | 0.1354 | 0.91 | +0.058 (-0.0083 to 0.1252) | -0.00000 | 2.4 | DROP | no measured value: out-of-sample lift +0.058R (Bonferroni interval -0.0083 to 0.1252); removing it from the meta-model doesn't make the Brier score reliably worse |
| trend/1h EMA 20 vs 50 | trend | 100% | 0.0183 | 0.64 | -0.005 (-0.057 to 0.0465) |  | 405708.9 | DROP | no measured value: out-of-sample lift -0.005R (Bonferroni interval -0.057 to 0.0465) |
| trend/1h structure | trend | 100% | 0.0296 | 0.73 | +0.012 (-0.0664 to 0.0904) |  | 256300.0 | DROP | no measured value: out-of-sample lift +0.012R (Bonferroni interval -0.0664 to 0.0904) |
| trend/daily EMA 20 vs 50 | trend | 100% | 0.0141 | 0.64 | -0.023 (-0.0892 to 0.0423) |  | 421856.6 | DROP | no measured value: out-of-sample lift -0.023R (Bonferroni interval -0.0892 to 0.0423) |
| trend/daily close vs EMA 200 | trend | 100% | 0.0037 | 0.64 | -0.029 (-0.0998 to 0.0413) |  | 421209.2 | DROP | no measured value: out-of-sample lift -0.029R (Bonferroni interval -0.0998 to 0.0413) |
| volatility/ATR percentile 15m | volatility | 100% | -0.0258 | 0.73 | +0.002 (-0.063 to 0.0674) |  | 2.3 | DROP | no measured value: out-of-sample lift +0.002R (Bonferroni interval -0.063 to 0.0674) |
| volatility/Bollinger width percentile 15m | volatility | 100% | -0.0481 | 0.82 | +0.004 (-0.0605 to 0.0689) | -0.00010 | 2.8 | DROP | no measured value: out-of-sample lift +0.004R (Bonferroni interval -0.0605 to 0.0689); removing it from the meta-model doesn't make the Brier score reliably worse |
| volatility/daily ATR % of price | volatility | 100% | 0.0397 | 0.82 | +0.026 (-0.0291 to 0.0802) |  | 1.7 | DROP | no measured value: out-of-sample lift +0.026R (Bonferroni interval -0.0291 to 0.0802) |
| volatility/squeeze in the last 5 bars | volatility | 100% | 0.0255 | 0.64 | +0.006 (-0.1266 to 0.1388) |  | 1.6 | DROP | no measured value: out-of-sample lift +0.006R (Bonferroni interval -0.1266 to 0.1388) |
| volume/RVOL (time of day) | volume | 100% | 0.0016 | 0.45 | +0.008 (-0.0519 to 0.0679) |  | 1.5 | DROP | no measured value: out-of-sample lift +0.008R (Bonferroni interval -0.0519 to 0.0679) |
| volume/estimated buy/sell volume (8 bars) | volume | 100% | 0.0418 | 0.82 | +0.039 (-0.033 to 0.1105) |  | 1000000.0 | DROP | no measured value: out-of-sample lift +0.039R (Bonferroni interval -0.033 to 0.1105) |

## Clusters (|Spearman| >= 0.7, average linkage)

- **regime/EMA 20 slope 1h**: group/trend score, regime/1h trending with the trade, trend/1h EMA 20 slope, trend/1h ADX direction
- **group/momentum score**: momentum/rate of change, momentum/RSI, regime/EMA 20 slope 15m, structure/prior-day range, structure/place in prior-day range, regime/15m trending with the trade, group/total score, group/groups aligned, group/structure score, structure/1h swing break
- **momentum/MACD histogram**: momentum/Stochastic RSI K
- **group/volume score**: volume/OBV slope (8 bars)
- **trade/room left today (daily ATRs)**: volume/price vs VWAP, structure/distance from VWAP (ATRs)
- **context/relative strength vs QQQ (20 sessions)**: context/relative strength vs QQQ %
- **regime/1d trending with the trade**: regime/EMA 20 slope 1d

## Meta-model (walk-forward)

- Readings: trade/cost (R), trade/stop distance (ATRs), group/momentum score, trade/room left today (daily ATRs), volatility/Bollinger width percentile 15m, trade/R:R to target 1 after costs, momentum/MACD histogram, regime/EMA 20 slope 1h, group/volume score, context/QQQ 5-day change %.
- L2 logistic regression (lambda 1.0), standardised on each training window; label: trade wins after costs (net R > 0).
- Brier 0.2393 vs base rate 0.2385 (skill -0.33%); AUC 0.502; out-of-sample win rate 39% (reported, not optimised).

| Decile | Trades | Predicted win | Actual win | Avg R |
|---|---|---|---|---|
| 1 | 510 | 32.8% | 41.2% | -0.087 |
| 2 | 510 | 35.6% | 35.9% | -0.231 |
| 3 | 509 | 36.7% | 38.5% | -0.165 |
| 4 | 510 | 37.5% | 40.8% | -0.187 |
| 5 | 510 | 38.2% | 38.2% | -0.190 |
| 6 | 509 | 38.8% | 38.3% | -0.164 |
| 7 | 510 | 39.6% | 40.6% | -0.152 |
| 8 | 509 | 40.5% | 42.2% | -0.138 |
| 9 | 510 | 41.7% | 36.9% | -0.185 |
| 10 | 510 | 44.3% | 39.4% | -0.209 |

| Reading | Mean abs SHAP (log-odds) | Direction | Drop-one Brier change (Bonferroni) |
|---|---|---|---|
| trade/cost (R) | 0.0229 | -0.6 | +0.00010 (-0.0002 to 0.0003) |
| trade/stop distance (ATRs) | 0.0063 | -0.69 | -0.00000 (-0.0001 to 0.0001) |
| group/momentum score | 0.0569 | 0.97 | -0.00000 (-0.0003 to 0.0002) |
| trade/room left today (daily ATRs) | 0.0716 | 0.94 | -0.00040 (-0.001 to 0.0003) |
| volatility/Bollinger width percentile 15m | 0.0275 | 0.96 | -0.00010 (-0.0003 to 0.0002) |
| trade/R:R to target 1 after costs | 0.0497 | -0.97 | -0.00000 (-0.0006 to 0.0005) |
| momentum/MACD histogram | 0.0217 | 0.79 | -0.00000 (-0.0002 to 0.0001) |
| regime/EMA 20 slope 1h | 0.0223 | 0.84 | -0.00010 (-0.0005 to 0.0002) |
| group/volume score | 0.0254 | 0.8 | -0.00010 (-0.0003 to 0.0001) |
| context/QQQ 5-day change % | 0.0344 | 0.97 | -0.00020 (-0.0008 to 0.0004) |

IC: Spearman correlation of the reading with net R on development trades (in-sample). Same sign: share of quarters whose IC has the overall sign. OOS lift: in each test quarter, trades on the side of the training median the training IC favours, minus all trades that quarter. Drop-one Brier change: positive means the model is worse without the reading. Directional readings are signed by the trade's side.
