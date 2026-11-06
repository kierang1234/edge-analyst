# Event studies (development data, in-sample)

Run 2026-11-06 21:33. Setups: `setups/events/` (written and committed before this run). Data: `data/altdata.db` (see `ALTDATA.md`) and the development bars (before the holdout start in `backtests/holdout.json`). Entry at the next open after the item was public; stop 2 ATR, targets 1R / 3R, out after 20 days. Net = shares costs from `data/costs.csv` (`confirmed=false`: estimates).

**In-sample (development) only, on today's Nasdaq-100 stocks (survivorship bias). Nothing here is Approved or a reason to trade: the answer stays "no trade". A setup that looks good here needs the forward test.**

| Setup | Events in dev | Event dates | Trades | Win rate | Net expectancy | Random entries, same years | Percentile vs random | Buy and hold, same hold |
|---|---|---|---|---|---|---|---|---|
| congress_buy_follow | 125 | 2014-01-15 to 2018-07-10 | 94 | 60.6% | +0.414R | +0.231R | 96.5 | +2.05% median stock, any 20-bar hold |
| gov_contract_follow | 22 | 2009-01-28 to 2017-12-28 | 17 | 47.1% | -0.036R | +0.246R | 18.5 | +1.77% median stock, any 17-bar hold |
| insider_buy_follow | 85 | 2006-02-21 to 2018-06-15 | 75 | 53.3% | +0.141R | +0.133R | 50.0 | +1.38% median stock, any 20-bar hold |
| pelosi_follow | 5 | 2016-02-18 to 2018-02-27 | 5 | 60.0% | +0.630R | +0.361R | 73.0 | +1.92% median stock, any 17-bar hold |

## How to read it

- Under 30 trades is too few to judge anything; under 100 fails the Approved sample rule in `validation/criteria.json` regardless of the result.
- "Percentile vs random" is where the setup's mean net R falls among random entries on the same stocks and years with the same exits. Mega-cap stocks rose a lot in these years, so random long entries are a high bar to clear and also a reminder that a positive number alone means little.
- Congress data starts in 2013 (electronic House filings) and the development data ends in July 2018, so the congress and Pelosi samples are short. Insider purchases by mega-cap executives are rare.
- Contract public dates are an assumption (action date + 90 days for Defense, + 5 otherwise): USAspending does not say when each action was published.
- Every run is logged in `backtests/registry.csv` and counts as a trial for the Deflated Sharpe. The first run (2026-11-06 21:20) used a House-PDF parser that missed most 2014-2018 congress lines (scrambled capitals in those PDFs); the parser was fixed and the data re-parsed, with no change to any setup, before this run.
- Re-run: `python -m quantscreen.altdata update`, then `python -m quantscreen.bt events`.
