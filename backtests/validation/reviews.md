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
