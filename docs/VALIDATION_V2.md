# Final validation (Phase 6)

Generated 2026-11-21 11:46 UTC. Rules: `validation/phase6.json` (written before the holdout was read). Run `20261121-0216`.

## Verdict

- Holdout 2026-05-20 to 2026-11-20, read once for engine_params v2.
- Whole engine on the holdout: -0.171R over 2071 (95% interval -0.24 to -0.099), -58.58R a month (-29.29% a month at 0.5% risk); 12-month Monte Carlo max drawdown at 0.5% risk: median 355.5%, 95th percentile 422.6%.
- Clean items: meta-model filter -0.090R over 999 (95% interval -0.177 to 0.005) vs all -0.171R over 2071 (95% interval -0.24 to -0.099); playbook (5 cells chosen on development) -0.180R over 41 (95% interval -0.446 to 0.102); noise_boundary_momentum on QQQ +0.412R over 82 (95% interval -0.606 to 1.653).
- Exits picked on development (stop 3x, trail2, time stop): -0.070R over 2071 (95% interval -0.1 to -0.037) vs current exits -0.171R over 2071 (95% interval -0.24 to -0.099) (this period was seen in Phase 2).
- Setups with a holdout interval above zero (30+ trades): none.
- Nothing passes. Verdict: no setup is +R after costs out of sample; the answer stays no trade. The forward tests continue.

## Per setup: before (Phase 1) vs development vs holdout

| Setup | Before (Phase 1, all periods) | Development | Holdout | Meets objective | Label |
|---|---|---|---|---|---|
| level_break_retest | -0.134R (2397) | -0.122R (1901) | -0.174R over 477 (95% interval -0.294 to -0.052) | no | already seen (Phase 1 report): forward test decides |
| range_reversion | -0.106R (1151) | -0.124R (847) | -0.018R over 296 (95% interval -0.191 to 0.16) | no | already seen (Phase 1 report): forward test decides |
| sweep_reclaim_ct | -0.154R (958) | -0.163R (720) | -0.173R over 221 (95% interval -0.357 to 0.024) | no | already seen (Phase 1 report): forward test decides |
| range_reversion_reentry | -0.291R (826) | -0.377R (609) | -0.344R over 161 (95% interval -0.602 to -0.053) | no | already seen (Phase 1 report): forward test decides |
| sweep_reclaim | -0.156R (702) | -0.209R (534) | -0.005R over 156 (95% interval -0.2 to 0.187) | no | already seen (Phase 1 report): forward test decides |
| sweep_reclaim_reentry | -0.287R (557) | -0.241R (416) | -0.392R over 128 (95% interval -0.709 to -0.098) | no | already seen (Phase 1 report): forward test decides |
| trend_pullback | -0.172R (544) | -0.227R (414) | -0.128R over 127 (95% interval -0.314 to 0.068) | no | already seen (Phase 1 report): forward test decides |
| sweep_reclaim_reentry_ct | -0.182R (482) | -0.077R (352) | -0.620R over 114 (95% interval -0.859 to -0.384) | no | already seen (Phase 1 report): forward test decides |
| level_break_retest_reentry | -0.212R (460) | -0.232R (346) | -0.104R over 106 (95% interval -0.348 to 0.163) | no | already seen (Phase 1 report): forward test decides |
| trend_pullback_reentry | -0.191R (431) | -0.175R (318) | -0.153R over 89 (95% interval -0.358 to 0.053) | no | already seen (Phase 1 report): forward test decides |
| vwap_reclaim_reentry | -0.264R (295) | -0.317R (213) | +0.001R over 69 (95% interval -0.292 to 0.29) | no | already seen (Phase 1 report): forward test decides |
| vwap_reclaim | -0.085R (314) | -0.070R (250) | -0.185R over 60 (95% interval -0.397 to 0.036) | no | already seen (Phase 1 report): forward test decides |
| opening_range_breakout | -0.070R (187) | -0.164R (159) | +0.466R over 28 (95% interval -0.178 to 1.201) | no | already seen (Phase 1 report): forward test decides |
| opening_range_breakout_reentry | -0.370R (103) | -0.366R (86) | -0.386R over 17 (95% interval -1.0 to 0.381) | no | already seen (Phase 1 report): forward test decides |
| squeeze_breakout_reentry | -0.042R (64) | +0.042R (47) | -0.326R over 13 (95% interval -0.73 to 0.04) | no | already seen (Phase 1 report): forward test decides |
| squeeze_breakout | -0.125R (67) | -0.150R (42) | -0.040R over 8 (95% interval None to None) | no | already seen (Phase 1 report): forward test decides |
| vwap_reclaim_reentry_ct | -0.599R (7) | -0.509R (6) | -1.143R over 1 (95% interval None to None) | no | already seen (Phase 1 report): forward test decides |

## By regime (holdout)

| Group | Trades | Avg R | 95% interval |
|---|---|---|---|
| range | 925 | -0.085 | -0.185 to 0.015 |
| trend down | 509 | -0.235 | -0.352 to -0.12 |
| trend up | 483 | -0.199 | -0.312 to -0.088 |
| quiet / squeeze | 104 | -0.277 | -0.565 to -0.013 |
| high volatility | 50 | -0.633 | -0.785 to -0.455 |

## By hour (ET) (holdout)

| Group | Trades | Avg R | 95% interval |
|---|---|---|---|
| 13 | 416 | -0.167 | -0.313 to -0.014 |
| 12 | 390 | -0.122 | -0.261 to 0.013 |
| 11 | 366 | -0.120 | -0.262 to 0.029 |
| 14 | 352 | -0.276 | -0.414 to -0.141 |
| 10 | 315 | -0.123 | -0.263 to 0.022 |
| 15 | 148 | -0.334 | -0.522 to -0.171 |
| 9 | 84 | -0.101 | -0.396 to 0.236 |

## By ticker group (holdout)

| Group | Trades | Avg R | 95% interval |
|---|---|---|---|
| stocks | 1975 | -0.175 | -0.244 to -0.105 |
| index (QQQ / US100) | 65 | -0.323 | -0.563 to -0.064 |
| crude (OIL) | 31 | +0.393 | -0.217 to 1.272 |

Before = the Phase 1 run as published (commit 225423d), which still had the overnight-hold bug fixed in Phase 2 and covered the whole period.
