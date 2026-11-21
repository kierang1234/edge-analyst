# Factor audit (Phase 3)

Generated 2026-11-21 10:27 UTC from engine run `20261121-0216` by `python -m quantscreen.edge factors`.

## Summary

- 9331 trades from run 20261121-0216; development 7260 trades 2023-12-20 to 2026-05-19, walk-forward out-of-sample 5097 trades 2024-10-01 to 2026-05-19 (7 quarters). Holdout from 2026-05-20 not read.
- 80 readings: 1 KEEP, 28 MERGE (duplicates), 51 DROP. 80 tested, so about 4.0 would pass a plain 95% test by luck: intervals are Bonferroni-corrected (z 3.42).
- Meta-model on 10 readings: Brier 0.2396 vs 0.2385 for the training win rate (skill -0.47%, interval on the gain -0.0027 to 0.0003), AUC 0.505.
- Taking only trades it rates above the base rate: 2552 of 5097 trades at -0.164R vs -0.171R for all (lift +0.007R, 95% interval -0.0345 to 0.0484); -21.41R a month vs -44.59R (fewer trades, not a better edge per trade).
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
| trade/cost (R) | trade | 100% | -0.1639 | 1.0 | +0.076 (0.0148 to 0.1368) | +0.00010 | 2.1 | KEEP | out-of-sample lift +0.076R a trade (Bonferroni interval +0.015 to +0.137); mechanical, not a market signal: cost is subtracted from every trade's R, so a trade whose cost is a small share of its stop scores better by arithmetic |
| context/VIX level | context | 100% | 0.0054 | 0.45 | -0.008 (-0.0366 to 0.0207) |  | 3.9 | MERGE | moves with 'new/VIX term structure' (Spearman +0.73): one piece of information, keep one |
| context/relative strength vs QQQ % | context | 100% | 0.0221 | 0.64 | +0.029 (-0.0376 to 0.0947) |  | 5.0 | MERGE | moves with 'context/relative strength vs QQQ (20 sessions)' (Spearman +0.87): one piece of information, keep one |
| group/groups aligned | group | 100% | 0.0623 | 0.82 | +0.011 (-0.0706 to 0.0922) |  | 13.6 | MERGE | moves with 'group/momentum score' (Spearman +0.74): one piece of information, keep one |
| group/structure score | group | 100% | 0.0386 | 0.82 | +0.002 (-0.0776 to 0.0819) |  | 1000000.0 | MERGE | moves with 'group/momentum score' (Spearman +0.71): one piece of information, keep one |
| group/total score | group | 100% | 0.0586 | 0.82 | +0.019 (-0.0598 to 0.0988) |  | 1000000.0 | MERGE | moves with 'group/momentum score' (Spearman +0.80): one piece of information, keep one |
| group/trend score | group | 100% | 0.0382 | 0.73 | -0.001 (-0.0799 to 0.0775) |  | 1000000.0 | MERGE | moves with 'regime/EMA 20 slope 1h' (Spearman +0.71): one piece of information, keep one |
| momentum/RSI | momentum | 100% | 0.0658 | 0.82 | +0.006 (-0.075 to 0.0863) |  | 582016.2 | MERGE | moves with 'group/momentum score' (Spearman +0.83): one piece of information, keep one |
| momentum/Stochastic RSI K | momentum | 100% | 0.0529 | 0.82 | +0.036 (-0.0339 to 0.1052) |  | 3.6 | MERGE | moves with 'momentum/MACD histogram' (Spearman +0.71): one piece of information, keep one |
| momentum/rate of change | momentum | 100% | 0.05 | 0.91 | +0.017 (-0.0689 to 0.103) |  | 1000000.0 | MERGE | moves with 'group/momentum score' (Spearman +0.85): one piece of information, keep one |
| new/P(trend day) | new | 99% | -0.0202 | 0.73 | +0.018 (-0.0482 to 0.0848) |  | 26.4 | MERGE | moves with 'new/opening range width (daily ATRs)' (Spearman +0.91): one piece of information, keep one |
| new/RS vs sector since the open | new | 95% | 0.0195 | 0.6 | +0.004 (-0.0649 to 0.0737) |  | 11.4 | MERGE | moves with 'new/RS vs QQQ since the open' (Spearman +0.93): one piece of information, keep one |
| new/breadth vs opening range | new | 94% | 0.0184 | 0.7 | +0.001 (-0.0816 to 0.0835) |  | 5.9 | MERGE | moves with 'new/breadth above VWAP' (Spearman +0.90): one piece of information, keep one |
| new/gap (daily ATRs) | new | 100% | 0.0177 | 0.73 | -0.024 (-0.0932 to 0.0455) |  | 5.4 | MERGE | moves with 'new/open vs prior-day range' (Spearman +0.78): one piece of information, keep one |
| new/noise band position | new | 99% | 0.0426 | 0.73 | +0.018 (-0.055 to 0.0919) |  | 9.2 | MERGE | moves with 'group/momentum score' (Spearman +0.70): one piece of information, keep one |
| new/opening RVOL 15m | new | 100% | -0.0015 | 0.55 | -0.021 (-0.084 to 0.0429) |  | 3.3 | MERGE | moves with 'new/opening RVOL rank' (Spearman +0.90): one piece of information, keep one |
| new/outside noise band with VWAP | new | 99% | 0.0395 | 0.91 | +0.029 (-0.2411 to 0.2993) |  | 3.4 | MERGE | moves with 'group/momentum score' (Spearman +0.64): one piece of information, keep one |
| regime/15m trending with the trade | regime | 100% | 0.0485 | 0.82 | +0.026 (-0.0781 to 0.13) |  | 6.7 | MERGE | moves with 'group/momentum score' (Spearman +0.67): one piece of information, keep one |
| regime/1h trending with the trade | regime | 100% | 0.036 | 0.82 | -0.003 (-0.1068 to 0.1005) |  | 5.8 | MERGE | moves with 'regime/EMA 20 slope 1h' (Spearman +0.80): one piece of information, keep one |
| regime/EMA 20 slope 15m | regime | 100% | 0.0426 | 0.73 | +0.002 (-0.0789 to 0.0822) |  | 8.0 | MERGE | moves with 'group/momentum score' (Spearman +0.77): one piece of information, keep one |
| regime/EMA 20 slope 1d | regime | 100% | 0.0034 | 0.45 | -0.032 (-0.1029 to 0.038) |  | 5.6 | MERGE | moves with 'regime/1d trending with the trade' (Spearman +0.74): one piece of information, keep one |
| structure/1h swing break | structure | 100% | 0.027 | 0.64 | +0.012 (-0.0869 to 0.1116) |  | 1000000.0 | MERGE | moves with 'group/momentum score' (Spearman +0.55): one piece of information, keep one |
| structure/distance from VWAP (ATRs) | structure | 100% | 0.05 | 0.73 | +0.039 (-0.0344 to 0.1122) |  | 9.1 | MERGE | moves with 'trade/room left today (daily ATRs)' (Spearman -0.77): one piece of information, keep one |
| structure/place in prior-day range | structure | 100% | 0.0485 | 0.82 | +0.003 (-0.078 to 0.0837) |  | 26.4 | MERGE | moves with 'group/momentum score' (Spearman +0.73): one piece of information, keep one |
| structure/prior-day range | structure | 100% | 0.0411 | 0.73 | +0.003 (-0.078 to 0.0837) |  | 1000000.0 | MERGE | moves with 'group/momentum score' (Spearman +0.75): one piece of information, keep one |
| trend/1h ADX direction | trend | 100% | 0.0385 | 0.82 | +0.005 (-0.0847 to 0.0939) |  | 305951.7 | MERGE | moves with 'regime/EMA 20 slope 1h' (Spearman +0.77): one piece of information, keep one |
| trend/1h EMA 20 slope | trend | 100% | 0.0349 | 0.73 | -0.012 (-0.0807 to 0.057) |  | 423009.2 | MERGE | moves with 'regime/EMA 20 slope 1h' (Spearman +0.86): one piece of information, keep one |
| volume/OBV slope (8 bars) | volume | 100% | 0.045 | 0.82 | +0.030 (-0.0452 to 0.106) |  | 1000000.0 | MERGE | moves with 'group/volume score' (Spearman +0.82): one piece of information, keep one |
| volume/price vs VWAP | volume | 100% | 0.067 | 0.82 | +0.062 (-0.0266 to 0.1497) |  | 1000000.0 | MERGE | moves with 'trade/room left today (daily ATRs)' (Spearman -0.69): one piece of information, keep one |
| context/QQQ 5-day change % | context | 100% | 0.011 | 0.55 | -0.015 (-0.102 to 0.0712) |  | 1.6 | DROP | no measured value: out-of-sample lift -0.015R (Bonferroni interval -0.102 to 0.0712) |
| context/QQQ trend (EMA 20 vs 50) | context | 100% | -0.0054 | 0.45 | +0.008 (-0.0793 to 0.0958) |  | 1000000.0 | DROP | no measured value: out-of-sample lift +0.008R (Bonferroni interval -0.0793 to 0.0958) |
| context/VIX change | context | 100% | -0.0114 | 0.73 | -0.004 (-0.1812 to 0.1738) |  | 898682.7 | DROP | no measured value: out-of-sample lift -0.004R (Bonferroni interval -0.1812 to 0.1738) |
| context/relative strength vs QQQ (20 sessions) | context | 100% | 0.016 | 0.82 | +0.005 (-0.052 to 0.0623) |  | 1000000.0 | DROP | no measured value: out-of-sample lift +0.005R (Bonferroni interval -0.052 to 0.0623) |
| group/context score | group | 100% | 0.0037 | 0.64 | -0.040 (-0.1513 to 0.0705) |  | 1000000.0 | DROP | no measured value: out-of-sample lift -0.040R (Bonferroni interval -0.1513 to 0.0705) |
| group/momentum score | group | 100% | 0.068 | 0.82 | +0.016 (-0.06 to 0.0913) | +0.00000 | 1000000.0 | DROP | no measured value: out-of-sample lift +0.016R (Bonferroni interval -0.06 to 0.0913); removing it from the meta-model doesn't make the Brier score reliably worse |
| group/volume score | group | 100% | 0.0635 | 0.82 | +0.050 (-0.0291 to 0.1287) |  | 1000000.0 | DROP | no measured value: out-of-sample lift +0.050R (Bonferroni interval -0.0291 to 0.1287) |
| momentum/MACD histogram | momentum | 100% | 0.0359 | 0.73 | +0.026 (-0.0674 to 0.12) | -0.00010 | 962948.6 | DROP | no measured value: out-of-sample lift +0.026R (Bonferroni interval -0.0674 to 0.12); removing it from the meta-model doesn't make the Brier score reliably worse |
| momentum/RSI distance from 50 | momentum | 100% | -0.0016 | 0.73 | -0.030 (-0.1004 to 0.0402) |  | 3.0 | DROP | no measured value: out-of-sample lift -0.030R (Bonferroni interval -0.1004 to 0.0402) |
| momentum/Stochastic RSI | momentum | 100% | 0.0268 | 1.0 | +0.029 (-0.0872 to 0.146) |  | 379610.3 | DROP | no measured value: out-of-sample lift +0.029R (Bonferroni interval -0.0872 to 0.146) |
| new/FOMC or CPI day | new | 100% | -0.012 | 0.6 | -0.007 (-0.0462 to 0.0321) |  | 1.0 | DROP | no measured value: out-of-sample lift -0.007R (Bonferroni interval -0.0462 to 0.0321) |
| new/RS vs QQQ last hour | new | 81% | 0.0329 | 0.6 | -0.016 (-0.0965 to 0.0638) |  | 1.7 | DROP | no measured value: out-of-sample lift -0.016R (Bonferroni interval -0.0965 to 0.0638) |
| new/RS vs QQQ since the open | new | 96% | 0.0272 | 0.8 | +0.009 (-0.0607 to 0.0795) |  | 19.7 | DROP | no measured value: out-of-sample lift +0.009R (Bonferroni interval -0.0607 to 0.0795) |
| new/VIX change (5 days) | new | 100% | -0.0043 | 0.45 | -0.019 (-0.096 to 0.0578) |  | 2.0 | DROP | no measured value: out-of-sample lift -0.019R (Bonferroni interval -0.096 to 0.0578) |
| new/VIX term structure | new | 100% | 0.0015 | 0.27 | -0.005 (-0.0742 to 0.0647) |  | 4.1 | DROP | no measured value: out-of-sample lift -0.005R (Bonferroni interval -0.0742 to 0.0647) |
| new/breadth above VWAP | new | 100% | 0.0307 | 0.82 | -0.004 (-0.0792 to 0.071) |  | 5.7 | DROP | no measured value: out-of-sample lift -0.004R (Bonferroni interval -0.0792 to 0.071) |
| new/day of week | new | 100% | 0.0118 | 0.45 | +0.001 (-0.0858 to 0.0869) |  | 1.2 | DROP | no measured value: out-of-sample lift +0.001R (Bonferroni interval -0.0858 to 0.0869) |
| new/dollar 5-day direction | new | 100% | -0.0052 | 0.55 | +0.006 (-0.0863 to 0.0992) |  | 1.2 | DROP | no measured value: out-of-sample lift +0.006R (Bonferroni interval -0.0863 to 0.0992) |
| new/first half-hour return (QQQ) | new | 100% | 0.0301 | 0.82 | -0.004 (-0.0942 to 0.0861) | -0.00030 | 1.6 | DROP | no measured value: out-of-sample lift -0.004R (Bonferroni interval -0.0942 to 0.0861); removing it from the meta-model doesn't make the Brier score reliably worse |
| new/first half-hour return (own) | new | 100% | 0.0368 | 0.82 | +0.033 (-0.0402 to 0.1068) | -0.00010 | 6.8 | DROP | no measured value: out-of-sample lift +0.033R (Bonferroni interval -0.0402 to 0.1068); removing it from the meta-model doesn't make the Brier score reliably worse |
| new/gap size (daily ATRs) | new | 100% | -0.0041 | 0.73 | -0.003 (-0.0631 to 0.0569) |  | 1.7 | DROP | no measured value: out-of-sample lift -0.003R (Bonferroni interval -0.0631 to 0.0569) |
| new/monthly options expiry | new | 100% | 0.0126 | 0.5 | +0.006 (-0.2312 to 0.244) |  | 1.2 | DROP | no measured value: out-of-sample lift +0.006R (Bonferroni interval -0.2312 to 0.244) |
| new/nearest level ahead (ATRs) | new | 96% | -0.0183 | 0.73 | +0.027 (-0.0418 to 0.0954) |  | 1.2 | DROP | no measured value: out-of-sample lift +0.027R (Bonferroni interval -0.0418 to 0.0954) |
| new/open vs prior-day range | new | 100% | 0.0296 | 0.73 | -0.011 (-0.0866 to 0.0643) | -0.00010 | 7.7 | DROP | no measured value: out-of-sample lift -0.011R (Bonferroni interval -0.0866 to 0.0643); removing it from the meta-model doesn't make the Brier score reliably worse |
| new/opening RVOL rank | new | 96% | 0.0003 | 0.4 | -0.018 (-0.0762 to 0.0403) |  | 2.1 | DROP | no measured value: out-of-sample lift -0.018R (Bonferroni interval -0.0762 to 0.0403) |
| new/opening range width (daily ATRs) | new | 99% | -0.0334 | 0.73 | +0.031 (-0.04 to 0.1017) |  | 21.1 | DROP | no measured value: out-of-sample lift +0.031R (Bonferroni interval -0.04 to 0.1017) |
| new/realised minus implied vol | new | 100% | 0.0084 | 0.64 | -0.022 (-0.1207 to 0.0758) |  | 1.6 | DROP | no measured value: out-of-sample lift -0.022R (Bonferroni interval -0.1207 to 0.0758) |
| new/up/down volume ratio | new | 100% | 0.0176 | 0.64 | -0.004 (-0.0807 to 0.0729) |  | 2.0 | DROP | no measured value: out-of-sample lift -0.004R (Bonferroni interval -0.0807 to 0.0729) |
| new/yields 5-day direction | new | 100% | 0.0049 | 0.64 | -0.044 (-0.1234 to 0.0353) |  | 1.1 | DROP | no measured value: out-of-sample lift -0.044R (Bonferroni interval -0.1234 to 0.0353) |
| regime/1d trending with the trade | regime | 100% | -0.0042 | 0.45 | -0.038 (-0.1544 to 0.0778) |  | 3.0 | DROP | no measured value: out-of-sample lift -0.038R (Bonferroni interval -0.1544 to 0.0778) |
| regime/ADX 15m | regime | 100% | 0.0083 | 0.64 | -0.012 (-0.0741 to 0.0505) |  | 2.2 | DROP | no measured value: out-of-sample lift -0.012R (Bonferroni interval -0.0741 to 0.0505) |
| regime/ADX 1d | regime | 100% | -0.0148 | 0.64 | -0.000 (-0.064 to 0.0632) |  | 1.1 | DROP | no measured value: out-of-sample lift -0.000R (Bonferroni interval -0.064 to 0.0632) |
| regime/ADX 1h | regime | 100% | 0.0195 | 0.73 | +0.006 (-0.0562 to 0.0692) |  | 1.5 | DROP | no measured value: out-of-sample lift +0.006R (Bonferroni interval -0.0562 to 0.0692) |
| regime/ATR percentile 1d | regime | 100% | 0.0262 | 0.73 | +0.029 (-0.036 to 0.0931) |  | 1.3 | DROP | no measured value: out-of-sample lift +0.029R (Bonferroni interval -0.036 to 0.0931) |
| regime/ATR percentile 1h | regime | 100% | -0.0011 | 0.36 | -0.012 (-0.0874 to 0.0638) |  | 1.8 | DROP | no measured value: out-of-sample lift -0.012R (Bonferroni interval -0.0874 to 0.0638) |
| regime/EMA 20 slope 1h | regime | 100% | 0.0415 | 0.91 | +0.004 (-0.0736 to 0.0816) |  | 5.3 | DROP | no measured value: out-of-sample lift +0.004R (Bonferroni interval -0.0736 to 0.0816) |
| time/minutes since the open | time | 100% | 0.0129 | 0.45 | -0.011 (-0.0805 to 0.0583) |  | 2.9 | DROP | no measured value: out-of-sample lift -0.011R (Bonferroni interval -0.0805 to 0.0583) |
| trade/R:R to target 1 after costs | trade | 100% | -0.0561 | 0.91 | +0.005 (-0.0663 to 0.0757) | -0.00000 | 1.5 | DROP | no measured value: out-of-sample lift +0.005R (Bonferroni interval -0.0663 to 0.0757); removing it from the meta-model doesn't make the Brier score reliably worse |
| trade/day's range already done (daily ATRs) | trade | 100% | -0.028 | 0.82 | +0.029 (-0.0433 to 0.1023) |  | 10.2 | DROP | no measured value: out-of-sample lift +0.029R (Bonferroni interval -0.0433 to 0.1023) |
| trade/room left today (daily ATRs) | trade | 100% | -0.0778 | 0.91 | +0.016 (-0.0563 to 0.0886) | -0.00030 | 6.6 | DROP | no measured value: out-of-sample lift +0.016R (Bonferroni interval -0.0563 to 0.0886); removing it from the meta-model doesn't make the Brier score reliably worse |
| trade/stop distance (ATRs) | trade | 100% | 0.1354 | 0.91 | +0.058 (-0.0105 to 0.1274) | -0.00000 | 2.5 | DROP | no measured value: out-of-sample lift +0.058R (Bonferroni interval -0.0105 to 0.1274); removing it from the meta-model doesn't make the Brier score reliably worse |
| trend/1h EMA 20 vs 50 | trend | 100% | 0.0183 | 0.64 | -0.005 (-0.0587 to 0.0482) |  | 407746.4 | DROP | no measured value: out-of-sample lift -0.005R (Bonferroni interval -0.0587 to 0.0482) |
| trend/1h structure | trend | 100% | 0.0296 | 0.73 | +0.012 (-0.069 to 0.093) |  | 257587.8 | DROP | no measured value: out-of-sample lift +0.012R (Bonferroni interval -0.069 to 0.093) |
| trend/daily EMA 20 vs 50 | trend | 100% | 0.0141 | 0.64 | -0.023 (-0.0913 to 0.0445) |  | 423975.0 | DROP | no measured value: out-of-sample lift -0.023R (Bonferroni interval -0.0913 to 0.0445) |
| trend/daily close vs EMA 200 | trend | 100% | 0.0037 | 0.64 | -0.029 (-0.1022 to 0.0436) |  | 423326.5 | DROP | no measured value: out-of-sample lift -0.029R (Bonferroni interval -0.1022 to 0.0436) |
| volatility/ATR percentile 15m | volatility | 100% | -0.0258 | 0.73 | +0.002 (-0.0651 to 0.0695) |  | 2.4 | DROP | no measured value: out-of-sample lift +0.002R (Bonferroni interval -0.0651 to 0.0695) |
| volatility/Bollinger width percentile 15m | volatility | 100% | -0.0481 | 0.82 | +0.004 (-0.0627 to 0.071) | -0.00000 | 2.8 | DROP | no measured value: out-of-sample lift +0.004R (Bonferroni interval -0.0627 to 0.071); removing it from the meta-model doesn't make the Brier score reliably worse |
| volatility/daily ATR % of price | volatility | 100% | 0.0397 | 0.82 | +0.026 (-0.0308 to 0.082) |  | 1.9 | DROP | no measured value: out-of-sample lift +0.026R (Bonferroni interval -0.0308 to 0.082) |
| volatility/squeeze in the last 5 bars | volatility | 100% | 0.0255 | 0.64 | +0.006 (-0.1309 to 0.1431) |  | 1.6 | DROP | no measured value: out-of-sample lift +0.006R (Bonferroni interval -0.1309 to 0.1431) |
| volume/RVOL (time of day) | volume | 100% | 0.0016 | 0.45 | +0.008 (-0.0539 to 0.0699) |  | 2.6 | DROP | no measured value: out-of-sample lift +0.008R (Bonferroni interval -0.0539 to 0.0699) |
| volume/estimated buy/sell volume (8 bars) | volume | 100% | 0.0418 | 0.82 | +0.039 (-0.0353 to 0.1128) |  | 1000000.0 | DROP | no measured value: out-of-sample lift +0.039R (Bonferroni interval -0.0353 to 0.1128) |

## Clusters (|Spearman| >= 0.7, average linkage)

- **regime/EMA 20 slope 1h**: group/trend score, regime/1h trending with the trade, trend/1h EMA 20 slope, trend/1h ADX direction
- **group/momentum score**: momentum/rate of change, momentum/RSI, regime/EMA 20 slope 15m, structure/prior-day range, structure/place in prior-day range, regime/15m trending with the trade, group/total score, group/groups aligned, group/structure score, structure/1h swing break, new/noise band position, new/outside noise band with VWAP
- **momentum/MACD histogram**: momentum/Stochastic RSI K
- **group/volume score**: volume/OBV slope (8 bars)
- **trade/room left today (daily ATRs)**: volume/price vs VWAP, structure/distance from VWAP (ATRs)
- **context/relative strength vs QQQ (20 sessions)**: context/relative strength vs QQQ %
- **regime/1d trending with the trade**: regime/EMA 20 slope 1d
- **new/VIX term structure**: context/VIX level
- **new/opening RVOL rank**: new/opening RVOL 15m
- **new/opening range width (daily ATRs)**: new/P(trend day)
- **new/open vs prior-day range**: new/gap (daily ATRs)
- **new/RS vs QQQ since the open**: new/RS vs sector since the open
- **new/breadth above VWAP**: new/breadth vs opening range

## Meta-model (walk-forward)

- Readings: trade/cost (R), trade/stop distance (ATRs), group/momentum score, trade/room left today (daily ATRs), new/first half-hour return (QQQ), new/first half-hour return (own), new/open vs prior-day range, volatility/Bollinger width percentile 15m, trade/R:R to target 1 after costs, momentum/MACD histogram.
- L2 logistic regression (lambda 1.0), standardised on each training window; label: trade wins after costs (net R > 0).
- Brier 0.2396 vs base rate 0.2385 (skill -0.47%); AUC 0.505; out-of-sample win rate 39% (reported, not optimised).

| Decile | Trades | Predicted win | Actual win | Avg R |
|---|---|---|---|---|
| 1 | 510 | 31.3% | 38.8% | -0.111 |
| 2 | 510 | 35.2% | 39.6% | -0.188 |
| 3 | 509 | 36.6% | 38.5% | -0.141 |
| 4 | 510 | 37.5% | 39.4% | -0.184 |
| 5 | 510 | 38.3% | 38.4% | -0.220 |
| 6 | 509 | 39.0% | 37.9% | -0.173 |
| 7 | 510 | 39.8% | 38.6% | -0.261 |
| 8 | 509 | 40.7% | 39.3% | -0.129 |
| 9 | 510 | 42.0% | 44.3% | -0.066 |
| 10 | 510 | 45.8% | 37.1% | -0.236 |

| Reading | Mean abs SHAP (log-odds) | Direction | Drop-one Brier change (Bonferroni) |
|---|---|---|---|
| trade/cost (R) | 0.0251 | -0.62 | +0.00010 (-0.0002 to 0.0004) |
| trade/stop distance (ATRs) | 0.0095 | -0.08 | -0.00000 (-0.0001 to 0.0001) |
| group/momentum score | 0.053 | 0.94 | +0.00000 (-0.0002 to 0.0002) |
| trade/room left today (daily ATRs) | 0.0673 | 0.94 | -0.00030 (-0.001 to 0.0003) |
| new/first half-hour return (QQQ) | 0.0478 | 0.96 | -0.00030 (-0.0013 to 0.0006) |
| new/first half-hour return (own) | 0.0397 | 0.98 | -0.00010 (-0.0006 to 0.0003) |
| new/open vs prior-day range | 0.0238 | -0.49 | -0.00010 (-0.0003 to 0.0002) |
| volatility/Bollinger width percentile 15m | 0.0217 | 0.96 | -0.00000 (-0.0003 to 0.0002) |
| trade/R:R to target 1 after costs | 0.0479 | -0.97 | -0.00000 (-0.0006 to 0.0005) |
| momentum/MACD histogram | 0.0208 | 0.51 | -0.00010 (-0.0003 to 0.0001) |

IC: Spearman correlation of the reading with net R on development trades (in-sample). Same sign: share of quarters whose IC has the overall sign. OOS lift: in each test quarter, trades on the side of the training median the training IC favours, minus all trades that quarter. Drop-one Brier change: positive means the model is worse without the reading. Directional readings are signed by the trade's side.
