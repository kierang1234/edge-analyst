# Validation (Prompt 5)

Every setup starts as **Rejected**. The rules for Approved / Watch / Rejected were committed in `validation/criteria.json` before any validation run, and only tightened (after review 1) before the holdout was read. Approved needs all of: ≥100 holdout trades (≥100 weeks for the rotation); the lower end of a 95% bootstrap interval on holdout net expectancy above 0, resampling whole signal days; Deflated Sharpe ≥ 0.95 counting every variant ever tried; PBO < 0.5 over nearby parameters (per market); still positive with costs doubled; for QQQ, still positive with the estimated US Tech 100 CFD costs; and a universe without survivorship bias (today's Nasdaq-100 stocks are capped at Watch). Watch only means the holdout average was above zero: it is not a recommendation. Units: R per trade after share-trading costs; the rotation is % a week above QQQ after costs.

## Bottom line

**Nothing passed. No setup is Approved, so the system's answer is "no trade" for every setup tested.**

Watch, and consistent in development too (but on today's Nasdaq-100 stocks, so survivorship bias flatters them and they can't be Approved): `daily_pullback_uptrend` (stocks): +0.165R over 1426; `tight_base_breakout` (stocks): +0.055R over 366; `weekly_momentum_rotation` (stocks (portfolio)): +0.44%/wk over 428.

Watch on paper only, treat as noise: `daily_pullback_uptrend` (QQQ): negative without its best 5 trades; `orb_15m` (QQQ): only 18 holdout trades; lost money in development (-0.098R); 1 of 5 development time slices positive; negative without its best 5 trades; `orb_1h` (QQQ): 0 of 5 development time slices positive; negative without its best 5 trades; `stochrsi_vol_15m` (QQQ): only 2 holdout trades; lost money in development (-0.155R); 1 of 5 development time slices positive; negative without its best 5 trades; `stochrsi_vol_15m` (stocks): lost money in development (-0.182R); 1 of 5 development time slices positive; `tight_base_breakout` (QQQ): only 6 holdout trades; negative without its best 5 trades.

## Labels

| Setup | Market | Label | Holdout n | Net expectancy | 95% CI | DSR | PBO | Costs ×2 | Without best 5 | Failed |
|---|---|---|---|---|---|---|---|---|---|---|
| `daily_pullback_uptrend` | QQQ | **Watch** | 46 | +0.142R | -0.177R to +0.462R | +0.00 | +0.62 | +0.139R | -0.071R | sample, bootstrap_lower_above_0, deflated_sharpe, pbo |
| `daily_pullback_uptrend` | stocks | **Watch** | 1426 | +0.165R | +0.096R to +0.235R | +0.00 | +0.26 | +0.153R | +0.152R | deflated_sharpe, not_survivorship_biased |
| `edge_breakout_score` | – | Rejected | – | – | – | – | – | – | – | untestable: no 'Primed' signals can be rebuilt from the available history (see BACKTEST.md) |
| `failed_breakout_15m` | QQQ | **Rejected** | 10 | -0.495R | -0.901R to -0.139R | +0.00 | – | -0.509R | -1.019R | sample, bootstrap_lower_above_0, deflated_sharpe, pbo, costs_doubled, cfd_costs |
| `failed_breakout_15m` | stocks | **Rejected** | 306 | -0.254R | -0.386R to -0.128R | +0.00 | – | -0.342R | -0.282R | bootstrap_lower_above_0, deflated_sharpe, pbo, costs_doubled, not_survivorship_biased |
| `failed_breakout_1h` | QQQ | **Rejected** | 97 | -0.102R | -0.238R to +0.033R | +0.00 | +0.79 | -0.112R | -0.188R | sample, bootstrap_lower_above_0, deflated_sharpe, pbo, costs_doubled, cfd_costs |
| `failed_breakout_1h` | stocks | **Rejected** | 3151 | -0.075R | -0.100R to -0.049R | +0.00 | +0.00 | -0.134R | -0.077R | bootstrap_lower_above_0, deflated_sharpe, costs_doubled, not_survivorship_biased |
| `orb_15m` | QQQ | **Watch** | 18 | +0.207R | -0.184R to +0.603R | +0.05 | – | +0.201R | -0.204R | sample, bootstrap_lower_above_0, deflated_sharpe, pbo |
| `orb_15m` | stocks | **Rejected** | 463 | -0.006R | -0.099R to +0.085R | +0.00 | – | -0.042R | -0.022R | bootstrap_lower_above_0, deflated_sharpe, pbo, costs_doubled, not_survivorship_biased |
| `orb_1h` | QQQ | **Watch** | 185 | +0.020R | -0.084R to +0.125R | +0.00 | +0.51 | +0.014R | -0.021R | bootstrap_lower_above_0, deflated_sharpe, pbo |
| `orb_1h` | stocks | **Rejected** | 4427 | -0.021R | -0.048R to +0.006R | +0.00 | +0.87 | -0.054R | -0.023R | bootstrap_lower_above_0, deflated_sharpe, pbo, costs_doubled, not_survivorship_biased |
| `stochrsi_vol_15m` | QQQ | **Watch** | 2 | +0.269R | -1.009R to +1.548R | – | – | +0.262R | – | sample, bootstrap_lower_above_0, deflated_sharpe, pbo |
| `stochrsi_vol_15m` | stocks | **Watch** | 97 | +0.123R | -0.078R to +0.356R | +0.03 | – | +0.053R | +0.022R | sample, bootstrap_lower_above_0, deflated_sharpe, pbo, not_survivorship_biased |
| `stochrsi_vol_1h` | QQQ | **Rejected** | 7 | -0.264R | -0.560R to +0.025R | +0.00 | +0.56 | -0.270R | -0.787R | sample, bootstrap_lower_above_0, deflated_sharpe, pbo, costs_doubled, cfd_costs |
| `stochrsi_vol_1h` | stocks | **Rejected** | 197 | -0.036R | -0.130R to +0.059R | +0.00 | +0.77 | -0.071R | -0.085R | bootstrap_lower_above_0, deflated_sharpe, pbo, costs_doubled, not_survivorship_biased |
| `tight_base_breakout` | QQQ | **Watch** | 6 | +0.599R | -0.451R to +1.677R | +0.31 | +0.22 | +0.596R | -1.004R | sample, bootstrap_lower_above_0, deflated_sharpe |
| `tight_base_breakout` | stocks | **Watch** | 366 | +0.055R | -0.077R to +0.183R | +0.00 | +0.10 | +0.043R | +0.012R | bootstrap_lower_above_0, deflated_sharpe, not_survivorship_biased |
| `vwap_pullback_15m` | QQQ | **Rejected** | 7 | -0.891R | -1.038R to -0.539R | +0.02 | – | -0.924R | -1.047R | sample, bootstrap_lower_above_0, deflated_sharpe, pbo, costs_doubled, cfd_costs |
| `vwap_pullback_15m` | stocks | **Rejected** | 285 | -0.079R | -0.224R to +0.071R | +0.00 | – | -0.274R | -0.106R | bootstrap_lower_above_0, deflated_sharpe, pbo, costs_doubled, not_survivorship_biased |
| `vwap_pullback_1h` | QQQ | **Rejected** | 20 | -0.209R | -0.474R to +0.074R | +0.00 | +0.25 | -0.225R | -0.490R | sample, bootstrap_lower_above_0, deflated_sharpe, costs_doubled, cfd_costs |
| `vwap_pullback_1h` | stocks | **Rejected** | 945 | -0.124R | -0.180R to -0.068R | +0.00 | +0.00 | -0.230R | -0.132R | bootstrap_lower_above_0, deflated_sharpe, costs_doubled, not_survivorship_biased |
| `weekly_momentum_rotation` | stocks (portfolio) | **Watch** | 428 | +0.44%/wk | +0.16%/wk to +0.74%/wk | +0.00 | +0.86 | +0.43%/wk | +0.31%/wk | deflated_sharpe, pbo, not_survivorship_biased |

## Stress and regimes (holdout)

| Setup | Market | Bull | Bear | High volatility | Trade-by-trade CI (for comparison) | CFD est. (QQQ) |
|---|---|---|---|---|---|---|
| `daily_pullback_uptrend` | QQQ | 46 · +0.142R | – | 11 · +0.067R | -0.170R to +0.468R | +0.046R |
| `daily_pullback_uptrend` | stocks | 1306 · +0.184R | 120 · -0.038R | 301 · +0.047R | +0.106R to +0.223R | – |
| `failed_breakout_15m` | QQQ | 10 · -0.495R | – | – | -0.914R to +0.017R | -0.504R |
| `failed_breakout_15m` | stocks | 306 · -0.254R | – | – | -0.349R to -0.157R | – |
| `failed_breakout_1h` | QQQ | 90 · -0.101R | 7 · -0.122R | 21 · -0.311R | -0.235R to +0.027R | -0.109R |
| `failed_breakout_1h` | stocks | 2982 · -0.076R | 169 · -0.050R | 660 · -0.065R | -0.098R to -0.051R | – |
| `orb_15m` | QQQ | 18 · +0.207R | – | – | -0.192R to +0.593R | +0.203R |
| `orb_15m` | stocks | 463 · -0.006R | – | – | -0.070R to +0.060R | – |
| `orb_1h` | QQQ | 174 · +0.024R | 11 · -0.045R | 39 · -0.040R | -0.082R to +0.125R | +0.016R |
| `orb_1h` | stocks | 4176 · -0.020R | 251 · -0.035R | 906 · -0.042R | -0.038R to -0.004R | – |
| `stochrsi_vol_15m` | QQQ | 2 · +0.269R | – | – | -1.009R to +1.548R | +0.264R |
| `stochrsi_vol_15m` | stocks | 97 · +0.123R | – | – | -0.104R to +0.360R | – |
| `stochrsi_vol_1h` | QQQ | 7 · -0.264R | – | – | -0.552R to +0.025R | -0.268R |
| `stochrsi_vol_1h` | stocks | 186 · -0.048R | 11 · +0.169R | 20 · -0.161R | -0.133R to +0.063R | – |
| `tight_base_breakout` | QQQ | 6 · +0.599R | – | 1 · -1.002R | -0.451R to +1.649R | +0.457R |
| `tight_base_breakout` | stocks | 341 · +0.070R | 25 · -0.147R | 37 · -0.184R | -0.071R to +0.186R | – |
| `vwap_pullback_15m` | QQQ | 7 · -0.891R | – | – | -1.040R to -0.609R | -0.912R |
| `vwap_pullback_15m` | stocks | 285 · -0.079R | – | – | -0.202R to +0.046R | – |
| `vwap_pullback_1h` | QQQ | 20 · -0.209R | – | – | -0.475R to +0.068R | -0.219R |
| `vwap_pullback_1h` | stocks | 889 · -0.138R | 56 · +0.093R | 155 · -0.078R | -0.172R to -0.077R | – |
| `weekly_momentum_rotation` | stocks (portfolio) | 340 · +0.44%/wk | 88 · +0.44%/wk | 129 · +0.09%/wk | +0.16%/wk to +0.74%/wk | – |

Deflated Sharpe: trials counted 136 (every distinct variant in `backtests/registry.csv`); variance of trial Sharpes 0.05763 from 265 variant runs across all setups; Sharpe measured on one value per signal day. The 95% CI resamples whole signal days, so trades on the same day count as one piece of evidence. **Read the DSR column with care:** pooling every setup's variants makes the bar (SR0 = 0.63 per signal day, about 10 a year) higher than any real strategy can clear, so it tells setups apart very little (review 2, finding 1). With only within-setup spread the bar would be 0.21, and every group would still fail it. No label depends on the DSR alone. The 15-minute holdout is only about 19 trading days (11 Oct - 5 Nov 2026): its intervals are too narrow and its results are close to meaningless. Regimes are judged at the previous close: bull = QQQ above its 200-day SMA, high volatility = QQQ 20-day volatility in the top third of its development history.

## Development-data checks

Time slices: the development period cut into 5 equal stretches (the parameters are fixed, so nothing is refitted: this checks the result holds across time, not a walk-forward refit).

Entry one bar later: a late fill can land almost on the stop, and with a near-zero risk the cost in R explodes (one trade scored -24,659R), so trades with a stop under 0.1 ATR away are left out of this test and counted.

| Setup | Time slices positive (of 5) | Entry one bar later | Nearby variants positive | PBO by market |
|---|---|---|---|---|
| `daily_pullback_uptrend` | 5 | QQQ +0.112R (was +0.062R); stocks +0.101R (was +0.127R) | 16 of 16 | QQQ +0.62; stocks +0.26 |
| `failed_breakout_15m` | 0 | QQQ -0.422R (was -0.382R); stocks -0.110R (was -0.109R), 4 with a stop under 0.1 ATR left out | 0 of 6 | QQQ –; stocks – |
| `failed_breakout_1h` | 0 | QQQ -0.016R (was -0.096R), 7 with a stop under 0.1 ATR left out; stocks -0.085R (was -0.099R), 86 with a stop under 0.1 ATR left out | 0 of 6 | QQQ +0.79; stocks +0.00 |
| `orb_15m` | 1 | QQQ -0.155R (was -0.098R); stocks -0.077R (was -0.054R) | 0 of 8 | QQQ –; stocks – |
| `orb_1h` | 0 | QQQ +0.012R (was +0.029R); stocks -0.052R (was -0.041R) | 0 of 8 | QQQ +0.51; stocks +0.87 |
| `stochrsi_vol_15m` | 1 | QQQ -0.327R (was -0.155R); stocks -0.189R (was -0.182R) | 0 of 22 | QQQ –; stocks – |
| `stochrsi_vol_1h` | 3 | QQQ -0.014R (was +0.020R); stocks -0.006R (was +0.003R) | 12 of 22 | QQQ +0.56; stocks +0.77 |
| `tight_base_breakout` | 5 | QQQ +0.218R (was +0.193R); stocks +0.164R (was +0.185R), 2 with a stop under 0.1 ATR left out | 16 of 16 | QQQ +0.22; stocks +0.10 |
| `vwap_pullback_15m` | 1 | QQQ +0.026R (was -0.103R), 1 with a stop under 0.1 ATR left out; stocks -0.203R (was -0.147R), 17 with a stop under 0.1 ATR left out | 0 of 8 | QQQ –; stocks – |
| `vwap_pullback_1h` | 0 | QQQ -0.140R (was -0.083R); stocks -0.175R (was -0.175R), 43 with a stop under 0.1 ATR left out | 0 of 8 | QQQ +0.25; stocks +0.00 |
| `weekly_momentum_rotation` | 5 | stocks (portfolio) +0.53%/wk (was +0.53%/wk) | 4 of 4 | stocks (portfolio) +0.86 |

PBO from one set of variants is noisy (on pure noise it ranges 0.05-0.9 around 0.5): read it alongside how many nearby variants stayed positive.

## Sceptical reviews

### Review 1: before the holdout (independent subagent, code and development data only)

The reviewer was given file paths only, not the reasoning behind the setups. It was told not to read holdout data.
Its findings are summarised below; "Effect" says whether the problem made results look better or worse than reality.

| # | Severity | Finding | Effect | Response |
|---|---|---|---|---|
| 1 | Critical | Survivorship. The stock list is today's mega-caps, back to 1980, and the rotation's QQQ benchmark has no such bias, so "Watch" on stocks says almost nothing | Better | **Not fixable with free data.** Stock results stay capped at Watch, and this report says Watch on stocks carries little information. Only QQQ can be Approved. |
| 2 | Major | Costs before decimalisation (2001) were far too low. 37% of daily-pullback and 29% of tight-base trades come from before 2001 | Better (development period) | **Fixed.** Trades before 9 Apr 2001 now pay 0.30% round trip. The holdout (2018 on) is unaffected. |
| 3 | Major | The random-entry baseline kept the earliest k trades, so it covered a different period from the setup | Distorted | **Fixed.** k trades are drawn at random across the whole period. |
| 4 | Major | The Deflated Sharpe's trial variance came from near-copies of one setup, so it barely raised the bar | Better | **Fixed.** Trial variance now pools every variant of every setup. The Sharpe is measured on one value per signal day. |
| 5 | Major | PBO over near-identical neighbours passes losing setups for free | Better | **Partly fixed.** Duplicates are removed and PBO is computed per market. It remains a necessary check, not a sufficient one; losers are rejected by the other rules. |
| 6 | Major | QQQ, the only market that can be Approved, was judged on PBO pooled with stocks and on share costs, not the CFD costs the user pays | Better | **Fixed.** PBO is per market, and QQQ must also be profitable with the estimated CFD costs. |
| 7 | Major | The bootstrap treated trades on the same day as independent, making the interval too narrow; the block bootstrap was built per symbol | Better | **Fixed.** The interval now resamples whole signal days and is the one used for the label. The old trade-by-trade interval is shown only for comparison. |
| 8 | Minor | Stop orders fill exactly at the trigger; slippage is light for breakouts | Better | **Not changed.** The "costs doubled" test covers it. Read results knowing fills are slightly optimistic. |
| 9 | Minor | An ORB bar that triggered both sides was dropped (mostly losers) | Better | **Fixed.** It now counts as a full loss. |
| 10 | Minor | After-hours bars on half-days were labelled regular (bad ticks) | Mostly worse | **Fixed.** Early closes (3 Jul, the day after Thanksgiving, 24 Dec) end the session at 13:00. |
| 11 | Minor | The rotation needs two weeks of forward data to be available, which would skip delistings | Better | **Not changed.** The list has no delistings; this is part of finding 1. |
| 12 | Minor | Regimes on daily trades were a day older than intended | Diagnostic only | **Fixed.** |
| 13 | Minor | The "walk-forward" folds are time slices, not refits | Labelling | **Renamed** to time slices. The parameters are fixed, so nothing is refitted. |

The reviewer checked these and found them correct:
- signals use completed bars and fill from the next bar;
- forming bars and unfinished weeks are dropped;
- the dev / holdout split is strict, and warm-up uses only earlier bars;
- stop-first, gap and partial-target handling;
- rotation turnover cost;
- the Deflated Sharpe formula and the CSCV arithmetic.

The validation criteria were amended after this review and before the holdout was read, and every amendment makes
Approved harder.

### Review 2: after the holdout (a second independent subagent; validation code, logs and outputs; no re-run)

**Verified correct:**
- The criteria were committed at 16:39 and tightened at 16:50.
- All 11 holdout claims were logged at 18:19, one per setup config, with no repeats, and each claim came before any
  holdout bar was read.
- No holdout information reached the development numbers.
- The labels match criteria.json when recomputed by hand.
- The formulas (Deflated Sharpe, day-clustered bootstrap, CSCV) are right.
- No label is decided by the DSR alone.

**Verdict:** "Nothing Approved" stands.

| # | Severity | Finding | Response |
|---|---|---|---|
| 1 | Major | The pooled trial-Sharpe variance (0.058) mostly reflects differences between setups, so SR0 = 0.63 per day, which no real strategy clears. The DSR then carries little information. | **Reported, not changed:** changing a criterion after seeing the holdout is not allowed. VALIDATION.md explains it and gives the within-setup alternative (SR0 = 0.21), which every group still fails. |
| 2 | Major | The Watch list put noise (2 to 18 trades, or setups that lost in development) beside real evidence. | **Fixed in the report:** Watch is split into "consistent in development too" and "on paper only, treat as noise", with the reasons. |
| 3 | Major | The rotation's numbers are weekly fractions shown as if they were R: +0.004 is +0.4% a week, about 20% a year above QQQ. | **Fixed:** shown as %/week. It is still the setup most exposed to survivorship bias. |
| 4 | Minor | The 15-minute holdout is only about 19 trading days. | **Caveat added.** |
| 5 | Minor | PBO is weak: few neighbours, and losers score 0. | **Already noted;** it remains a necessary check, not a sufficient one. |
| 6 | Major (display) | The entry-one-bar-later test showed means below −1R. | **Diagnosed:** not a fill bug. Late fills landing almost on the stop give near-zero risk, and the cost in R explodes. That test now leaves out trades with a stop under 0.1 ATR, and counts them. Only that field of `dev.json` was recomputed (development data). |
| 7 | Minor | The summary of the Approved rules left out the CFD rule and the day-resampling. | **Fixed.** |


## Holdout use log

11 holdout uses recorded in `backtests/holdout.json`; 0 forced repeats.
