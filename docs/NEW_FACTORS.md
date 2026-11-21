# New factors and setups (Phase 4)

Pre-registered before any run: `validation/phase4_factors.json`, `setups/intraday/*.json`, `validation/phase4_pit.json`.
Every number below is on development data; no holdout was read.

## 1. New readings, judged by the factor audit

Run `20261121-0216`: 7260 development trades, walk-forward out-of-sample 5097 trades 2024-10-01 to 2026-05-19. 80 readings tested in all (Bonferroni z 3.42). New readings: 0 KEEP, 7 MERGE, 19 DROP.

| Reading | Coverage | IC | Same sign | OOS lift R (95%) | Verdict | Why |
|---|---|---|---|---|---|---|
| first half-hour return (own) | 100% | 0.0368 | 0.82 | +0.033 (-0.0095 to 0.0752) | DROP | no measured value: out-of-sample lift +0.033R (Bonferroni interval -0.0402 to 0.1068); removing it from the meta-model doesn't make the Brier score reliably worse |
| opening range width (daily ATRs) | 99% | -0.0334 | 0.73 | +0.031 (-0.0104 to 0.0706) | DROP | no measured value: out-of-sample lift +0.031R (Bonferroni interval -0.04 to 0.1017) |
| outside noise band with VWAP | 99% | 0.0395 | 0.91 | +0.029 (-0.1316 to 0.1781) | MERGE | moves with 'group/momentum score' (Spearman +0.64): one piece of information, keep one |
| nearest level ahead (ATRs) | 96% | -0.0183 | 0.73 | +0.027 (-0.0123 to 0.0656) | DROP | no measured value: out-of-sample lift +0.027R (Bonferroni interval -0.0418 to 0.0954) |
| noise band position | 99% | 0.0426 | 0.73 | +0.018 (-0.0252 to 0.0597) | MERGE | moves with 'group/momentum score' (Spearman +0.70): one piece of information, keep one |
| P(trend day) | 99% | -0.0202 | 0.73 | +0.018 (-0.0197 to 0.0557) | MERGE | moves with 'new/opening range width (daily ATRs)' (Spearman +0.91): one piece of information, keep one |
| RS vs QQQ since the open | 96% | 0.0272 | 0.8 | +0.009 (-0.0311 to 0.0484) | DROP | no measured value: out-of-sample lift +0.009R (Bonferroni interval -0.0607 to 0.0795) |
| monthly options expiry | 100% | 0.0126 | 0.5 | +0.006 (-0.1154 to 0.16) | DROP | no measured value: out-of-sample lift +0.006R (Bonferroni interval -0.2312 to 0.244) |
| dollar 5-day direction | 100% | -0.0052 | 0.55 | +0.006 (-0.0463 to 0.0611) | DROP | no measured value: out-of-sample lift +0.006R (Bonferroni interval -0.0863 to 0.0992) |
| RS vs sector since the open | 95% | 0.0195 | 0.6 | +0.004 (-0.0353 to 0.0434) | MERGE | moves with 'new/RS vs QQQ since the open' (Spearman +0.93): one piece of information, keep one |
| breadth vs opening range | 94% | 0.0184 | 0.7 | +0.001 (-0.0453 to 0.0474) | MERGE | moves with 'new/breadth above VWAP' (Spearman +0.90): one piece of information, keep one |
| day of week | 100% | 0.0118 | 0.45 | +0.001 (-0.0503 to 0.0488) | DROP | no measured value: out-of-sample lift +0.001R (Bonferroni interval -0.0858 to 0.0869) |
| gap size (daily ATRs) | 100% | -0.0041 | 0.73 | -0.003 (-0.038 to 0.0303) | DROP | no measured value: out-of-sample lift -0.003R (Bonferroni interval -0.0631 to 0.0569) |
| up/down volume ratio | 100% | 0.0176 | 0.64 | -0.004 (-0.0495 to 0.0385) | DROP | no measured value: out-of-sample lift -0.004R (Bonferroni interval -0.0807 to 0.0729) |
| first half-hour return (QQQ) | 100% | 0.0301 | 0.82 | -0.004 (-0.0562 to 0.049) | DROP | no measured value: out-of-sample lift -0.004R (Bonferroni interval -0.0942 to 0.0861); removing it from the meta-model doesn't make the Brier score reliably worse |
| breadth above VWAP | 100% | 0.0307 | 0.82 | -0.004 (-0.0477 to 0.039) | DROP | no measured value: out-of-sample lift -0.004R (Bonferroni interval -0.0792 to 0.071) |
| VIX term structure | 100% | 0.0015 | 0.27 | -0.005 (-0.0451 to 0.0343) | DROP | no measured value: out-of-sample lift -0.005R (Bonferroni interval -0.0742 to 0.0647) |
| FOMC or CPI day | 100% | -0.012 | 0.6 | -0.007 (-0.0296 to 0.0149) | DROP | no measured value: out-of-sample lift -0.007R (Bonferroni interval -0.0462 to 0.0321) |
| open vs prior-day range | 100% | 0.0296 | 0.73 | -0.011 (-0.0556 to 0.0303) | DROP | no measured value: out-of-sample lift -0.011R (Bonferroni interval -0.0866 to 0.0643); removing it from the meta-model doesn't make the Brier score reliably worse |
| RS vs QQQ last hour | 81% | 0.0329 | 0.6 | -0.016 (-0.0615 to 0.03) | DROP | no measured value: out-of-sample lift -0.016R (Bonferroni interval -0.0965 to 0.0638) |
| opening RVOL rank | 96% | 0.0003 | 0.4 | -0.018 (-0.0488 to 0.0161) | DROP | no measured value: out-of-sample lift -0.018R (Bonferroni interval -0.0762 to 0.0403) |
| VIX change (5 days) | 100% | -0.0043 | 0.45 | -0.019 (-0.0629 to 0.0251) | DROP | no measured value: out-of-sample lift -0.019R (Bonferroni interval -0.096 to 0.0578) |
| opening RVOL 15m | 100% | -0.0015 | 0.55 | -0.021 (-0.0553 to 0.0174) | MERGE | moves with 'new/opening RVOL rank' (Spearman +0.90): one piece of information, keep one |
| realised minus implied vol | 100% | 0.0084 | 0.64 | -0.022 (-0.0811 to 0.0313) | DROP | no measured value: out-of-sample lift -0.022R (Bonferroni interval -0.1207 to 0.0758) |
| gap (daily ATRs) | 100% | 0.0177 | 0.73 | -0.024 (-0.0606 to 0.018) | MERGE | moves with 'new/open vs prior-day range' (Spearman +0.78): one piece of information, keep one |
| yields 5-day direction | 100% | 0.0049 | 0.64 | -0.044 (-0.0887 to 0.0019) | DROP | no measured value: out-of-sample lift -0.044R (Bonferroni interval -0.1234 to 0.0353) |

Full table, clusters and the meta-model: docs/FACTOR_AUDIT.md.

## 2. Setups from published research (QQQ)

QQQ 15m (Alpaca IEX), regular session, 2022-06-01 to 2026-05-20 (development; holdout from 2026-05-20 not read)

- eod_momentum (all_days): 983 trades 2022-06-01 to 2026-05-20, -0.049R a trade after costs (before costs -0.014R; 95% interval -0.109 to 0.012), -1.01R a month, won 45% (reported); meets the objective: no.
- eod_momentum (high_volume): 235 trades 2022-06-01 to 2026-05-20, -0.055R a trade after costs (before costs -0.024R; 95% interval -0.166 to 0.057), -0.27R a month, won 46% (reported); meets the objective: no.
- eod_momentum (high_volatility): 272 trades 2022-06-01 to 2026-05-20, -0.036R a trade after costs (before costs -0.010R; 95% interval -0.145 to 0.077), -0.21R a month, won 47% (reported); meets the objective: no.
- noise_boundary_momentum (base): 648 trades 2022-06-01 to 2026-05-20, +0.204R a trade after costs (before costs +0.253R; 95% interval -0.039 to 0.468), +2.78R a month, won 40% (reported); meets the objective: no.
- noise_boundary_momentum H1_spy: 675 trades, -0.022R a trade after costs (before costs +0.039R; 95% interval -0.22 to 0.195; without best 5 -0.148R), -0.31R a month; meets the objective: no.
- noise_boundary_momentum H2_stocks_pooled: 18883 trades, -0.258R a trade after costs (before costs +0.005R; 95% interval -0.326 to -0.186; without best 5 -0.273R), -102.34R a month; meets the objective: no.
- eod_momentum with the entry one bar later (15:45): -0.047R over 983.
- Forward test of noise_boundary_momentum (validation/forward_noise_boundary.json): 0 of 100 trades since 2026-11-23; judged once at 100. Until then: paper only, no result quoted.
- Development data, rules fixed before the run (from the papers, nothing fitted); not the holdout. Costs are estimates.

noise_boundary_momentum by year (avg R): 2022: +0.009 (108), 2023: +0.506 (157), 2024: +0.184 (160), 2025: +0.190 (155), 2026: -0.109 (68). Without the best 5 trades: +0.035R. Fails: 95% interval on expectancy [-0.039, 0.468] includes zero or less; 12-month drawdown (95th pct) 27.7% at 0.5% risk is over the 10.0% limit.

## 3. Survivorship: daily_pullback_uptrend on point-in-time Nasdaq-100 members

- Window 2007-02-01 to 2018-07-18 (development). 199 tickers were members; 121 have Yahoo prices; 64% of member-months are covered.
- A, today's 30 large members: 1907 trades, +0.171R a trade after costs (95% interval 0.1132 to 0.2265).
- B, point-in-time members: 4430 trades on 114 tickers, +0.111R (95% interval 0.0672 to 0.1585).
- B split: members today 0.1722R over 2709; removed since 0.015R over 1721.

Development data only (signals before the 1d holdout start); costs: the shares profile. Removed tickers without prices (mostly acquired or delisted) are missing, so some survivorship bias remains in B.
Membership: en.wikipedia.org 'Historical components of the Nasdaq-100' revision 1379454387; en.wikipedia.org 'List of NASDAQ-100 companies' revision 1381716526; fetched 2026-11-21 10:30.

## Not testable with the stored data

- Intraday yields and dollar (no intraday history for ^TNX, DX-Y.NYB).
- First-5-minute volume (15m bars only).
- Estimate revisions (no free point-in-time source).
