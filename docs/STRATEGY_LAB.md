# Strategy lab

Nightly notes from the strategy lab: a headless Claude Code run on the Mac (`scripts/strategy_lab.sh`) after the US close. Each entry
covers that day's virtual (paper) trades from the live scanner, the scoreboard (`validation/forward_all.json`: every book strategy
traded virtually from 23 Nov 2026 and kept or dropped by fixed rules), and any refinement round run under the strategy search
protocol (`research/search/`). Paper trading only. Forward figures under 100 trades are progress, not evidence; under 30 they are too
few to judge. Nothing here is a trade call: unless a strategy passes the walk-forward proof or its 100-trade forward judgement, the
answer is "no trade".

## 2026-11-23 (Mon), run at 11:00 UTC

- **Data problem: the journal could not be reached.** Settling the virtual trades (`live_scan.paper()`) failed twice with
  "Can't reach the online journal database from this network" (port 5432 blocked or the database is down). The virtual trades were
  not settled and not read; none are reported here. Nothing is lost: they are stored online and will be settled on the next run that
  can reach the database.
- **Virtual trades today:** not available (see above). The forward test starts today (2026-11-23) and this run is before the US open,
  so there would be none yet anyway.
- **Scoreboard** (built 2026-11-23 09:47, fresh): 109 cells, all TESTING, 0 trades counted. KEPT 0, STILL IN 0, DROPPED 0. No status
  changes.
- **Forward test of the positive strategies** (`forward_book`, built 2026-11-22 22:29): every cell at 0 trades of 100; daily paper
  log empty. Progress only, not evidence.
- **Refinement round:** due (no round on record), but not run: the rules say to stop when a step fails, and the virtual trades could
  not be settled. It runs on the next run that can reach the journal.
- **What the lab is working on:** waiting for forward data. Nothing is proven; the answer for every strategy remains "no trade".

## 2026-11-23 (Mon), second run at 11:15 UTC

- **Virtual trades today:** none. The website summary (`/api/book/paper`, read because this Mac can't reach the journal) shows 0
  logged, 0 open, 0 settled. The run is before the US open on the first forward day, so none were expected.
- **Scoreboard** (built 2026-11-23 09:47, fresh): 109 cells, all TESTING, 0 trades. KEPT 0, STILL IN 0, DROPPED 0. No status changes.
- **Forward test** (`forward_book`, built 2026-11-22 22:29): every cell at 0 of 100 trades. Progress only, not evidence.
- **Refinement round (search round 10)**, run because this file had no round on record. Rounds 1-9 were run on 22 Nov, before this
  file existed: see `research/search/SEARCH.md`. Forward results were not used: there are none.
  - Idea (1 of max 3): **X1001**, X702's rule (sweep + break, limit at the 79% retracement, half at 1R and half at 2R, flat by the New
    York close) but skipping any setup whose stop is under 1 ATR (15m) from the entry. Why: Trading 212's spread is a fixed amount of
    price, so on small stops it takes a large share of R. Rounds 8-9 found the deep entry was positive before costs but negative after
    costs on new markets and on 5m. Registered and committed before the run (eaa2fc4). Two cells: the 8 CFD proxies and the 11
    round-8 markets.
  - Results (development data, bars before 2024-01-01, walk-forward, Trading 212 costs; in-sample development): **CFD proxies: 18
    trades, 2021-07 to 2023-11, -0.29R net** (gross -0.15R), 95% interval -0.77 to +0.43, beat only 22% of random entries.
    **11 new markets: 0 walk-forward trades** (no variant was positive on earlier data; over all development years the base
    rule made 76 trades at -0.06R net and +0.15R gross).
  - Verdict: **no finalist**, so the locked years were not used. The filter removes most setups (60 base trades over all development
    years on the proxies) and doesn't turn the new markets positive after costs. So the cost share of R isn't the only problem.
    The search now has 57 cells, and the strict bar is 99.912%.
  - Nothing joined the forward test.
- **What the lab is working on:** waiting for forward trades. The deep-entry (OTE) family has now had 15 search cells, so the
  next round should try a different idea rather than refine it again. Nothing is proven. For every strategy the answer is still
  "no trade".

## 2026-11-24 (Tue), run 01:30-07:20 UTC, covering the session of Mon 23 Nov

- **Data problem: this Mac's network kept dropping.** `git pull` first failed (DNS for github.com timed out), then worked.
  GitHub was unreachable for a while, and the website (`/api/book/paper`) never answered in four tries (up to 17 minutes). The
  journal isn't reachable from here either, so **the virtual trades' R results were not read**. The plumbing check below uses the
  scanner rebuild and the hourly job logs.
- **Virtual trades (23 Nov):** the scanner found 4 setups, all SHORT, and **all 4 expired without a fill** (price never came back to
  the limit), so there was no trade and 0R:
  - SLV (silver), S43, signal 17:30 UTC, limit 39.43, stop 39.62. Expired 19:30.
  - SLV (silver), S25, signal 17:30 UTC, limit 39.345, stop 39.62. Expired 19:30.
  - USO (oil), S43, signal 20:00 UTC, limit 134.33, stop 135.00. Expired 20:15.
  - USO (oil), S25, signal 20:00 UTC, limit 134.59, stop 135.00. Expired 20:15.
  Filled virtual trades so far: 0. Too few to judge.
- **Plumbing check:** the hourly job logged each setup once: the 2 SLV setups at 17:57 and the 2 USO setups at 20:51 UTC. It had
  settled 2 by 20:51 and 0 were open after 21:50. Every US-session hour ran (13-21 UTC), with no errors in the logs. The levels and
  settlement couldn't be compared line by line because the website and journal were unreachable. Two problems found:
  - Two plans settled while four had no fill, so the logs don't account for the other two. Next run: confirm on
    `/api/book/paper` that all four show as no fill.
  - The run prompt's date formula for "the previous session" picks a future time (24 Nov 21:00 UTC) when the lab runs after
    00:00 UTC but before New York midnight. The scanner then returns nothing. This run used 23 Nov 21:00 UTC by hand.
  No code was changed.
- **Scoreboard** (built 2026-11-24 00:36, fresh): 109 cells. KEPT 0, STILL IN 0, TESTING 109, DROPPED 0. 33 forward trades
  across 12 cells: the most are S6 etfs_1h (6 trades) and S24 / S26 nasdaq_stocks (5 each). Every cell is under 30 trades:
  progress, not evidence. No status changes.
- **Forward test** (`forward_book`, built 2026-11-24 00:35): all 9 cells at 0 of 100 trades.
- **Refinement round (search round 11)**, using development data only (bars before 2024-01-01). No forward result was used.
  - Idea (1): **X1101, down-day reversal day trade**, a family not tried before. It triggers after a session that closed at
    least 1 daily ATR below the previous close, with that close above its 200-session average. It buys the next open, with a stop
    1 daily ATR away, half off at 1R and half at 2R, and is flat by the close. One group: the 8 CFD proxies. The rule and its
    look-ahead test were committed before the run (5da092d).
  - Results (in-sample development, 2016-2023, Trading 212 costs): **0 walk-forward trades**, because no variant was ever
    positive on earlier data. Over all development years the base rule made **607 trades at +0.008R gross and -0.011R net**.
    The best filter (VIX below 25, close-only exit) made 505 trades at +0.004R net. So there is no edge even before costs.
  - Verdict: **no finalist**, so the locked years were not touched. Nothing joined the forward test. The search now has 58 cells;
    strict bar 99.914%.
- **What the lab is working on:** waiting for forward trades. The deep-entry (OTE) family and the open-to-close day trades
  (round 2 calendar days, round 11 reversal days) have both failed several times. The next round needs a different mechanism.
  Nothing is proven. For every strategy the answer is still "no trade".

## 2026-11-25 (Wed), covering the session of Tue 24 Nov

- **Virtual trades (24 Nov): none.** The live scanner found 0 setups (rebuilt tonight at 24 Nov 21:00 UTC: 0 setups, last bars
  20:45 UTC on all 8 markets, no errors). The hourly job agrees: "live setups: none new (0 today)" and "0 logged, 0 settled, 0 open"
  in every US-session run (13:11 to 21:55 UTC, no errors in that part of the log). GitHub ran some hours late (14:56, 18:56) but
  skipped no US hour.
- **Yesterday's open question is answered:** the website (`/api/book/paper`) answered tonight. It lists 6 virtual trades, all
  "not triggered": the 4 from 23 Nov (SLV S43 and S25, USO S43 and S25) with the right levels, plus 2 DIA shorts from 20 Nov.
  **Filled virtual trades so far: 0.** Too few to judge.
- **Bug fixed: the nightly scoreboard crashed** (signals.json `scoreboard` = `TypeError: round(None)`, built 2026-11-25 00:34).
  The cause: a cell reached 100 forward trades with signals on fewer than 2 days, probably a wide stock list on one busy day. Its
  day-blocked interval can't be computed (`None`), and `forward.judge` tried to round it. The fix (`quantscreen/book/forward.py`,
  with a test) only stops the crash. The coded rule stays the same: an interval that can't be computed is not "above 0", so that
  cell fails its one judgement and is DROPPED. **For the user:** this means a cell can be judged on 100 trades from 1-2 days. That
  follows the rule exactly as registered, but it says little. It shows up on tomorrow night's board. No rule was changed.
- **Scoreboard:** not readable tonight because of the crash above. It rebuilds at the next nightly job (weekdays 23:15 UTC).
  Last good board (built 2026-11-24 00:36): 109 cells, all TESTING, 33 trades. Progress, not evidence.
- **Forward test** (`forward_book`, built 2026-11-25 00:33): S43, S25 and S26 on the CFD proxies are each at 0 of 100 trades.
- **Other error in the hourly log:** the decision-card tracker can't settle two NVDA invest cards from 20 Nov
  (`IndexError: list index out of range`). It isn't part of the virtual trades. I couldn't diagnose it because the journal isn't
  reachable from this Mac. Left for a run that can reach it.
- **Refinement round (search round 12): the user's queued idea (a)**, "market entry, FVG equilibrium target". Development data
  only (bars before 2024-01-01). No forward result was used. Registered and committed before the run (39f85f6).
  - **X1201** (S43) and **X1202** (S25), 8 CFD proxies. They use the same signals as the frozen forward cells, with the frozen
    confluences required. Entry is at the open of the bar after the signal bar, the stop is unchanged, and the position is flat by
    the New York close. There are two exits, picked per fold: the strategy's own half at 1R and half at 2R, or the whole position at
    the 50% level of the nearest unfilled opposite FVG ahead of the price.
  - **How I read the idea:** the gap the setup itself is built on (S25's IFVG, or the 50% of S43's leg) is *behind* a market
    entry, so it can't be a profit target. I registered the nearest gap ahead instead and wrote that down in the setup files.
  - **Results** (in-sample development, 2016-2023, T212 spread estimates, whole history, not walk-forward):
    - X1201 (S43 at market): 1R/2R exit **538 trades, +0.007R net** (+0.05R gross). FVG target 171 trades, -0.025R net.
    - X1202 (S25 at market): 1R/2R exit **215 trades, +0.071R net** (+0.11R gross). FVG target 47 trades, +0.014R net.
    - For comparison, the **same signals with their normal limit entry** on the same data: S43 **90 trades, +0.32R net**; S25
      **35 trades, +0.48R net** (also in-sample).
    - The walk-forward never found a variant with a positive lower bound on earlier data, so both cells sat out (0 record trades).
  - **Verdict: no finalist.** The locked years were not touched and nothing joined the forward test. The search now has 60 cells;
    strict bar 99.917%.
  - **What it suggests (in-sample only):** taking the callouts at market keeps almost none of the edge after costs. Whatever edge
    S43 and S25 show on development data comes from waiting for the retrace to the limit. One winning SLV trade doesn't change that.
- **What the lab is working on:** waiting for forward trades. The user's queue is now empty. The OTE family, the open-to-close day
  trades, and now market entries have each failed. The next round needs a different mechanism. Nothing is proven. For every
  strategy the answer is still **"no trade"**.
