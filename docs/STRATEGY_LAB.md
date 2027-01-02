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

## 2026-11-26 (Thu), covering the session of Wed 25 Nov

- **Live-scanner virtual trades (25 Nov): none.** The scanner found 0 setups (rebuilt tonight at 25 Nov 21:00 UTC: 0 setups, last
  bars 20:45 UTC on all 8 markets, no errors). The 21:55 UTC hourly run agrees: "paper trades: 0 logged, 0 settled, 0 open". This
  Mac's network was failing tonight, so I couldn't read the other hourly logs or the website's `/api/book/paper` (it timed out twice).
  The earlier hourly runs all show success on GitHub. **Filled live-scanner virtual trades so far: 0.** Too few to judge.
- **Bug 1 fixed: forward virtual trades never reached the journal.** Every hourly run logged "forward virtual trades failed:
  TypeError". The cause: 3 of the 332 nightly forward trades (S10 and S11 on futures_1h) have no gross R, and that one error
  stopped the whole import. The fix (`live_scan.forward_fields` / `import_forward`, with a test) keeps those trades with their net
  R, and a bad row can no longer stop the rest. A local dry run imports all 332. From the next hourly run they appear as
  `fwd.*` virtual trades.
- **Bug 2 fixed: the scoreboard showed S19 stocks as KEPT.** Amendment 2 says S19 stocks keeps its old-rule DROPPED. The code
  re-judged it every night on its growing trade list (now 223 trades from 2 signal days), and it passed. More generally, a judged
  cell was being re-judged nightly when it should be judged once. The fix (`forward.the_verdict`, with a test) gives S19 stocks
  its recorded DROPPED and judges any other cell once, on the trades up to the point the judgement became due. No rule, cell or
  cost changed. **The board on the site still shows S19 as KEPT until tonight's nightly job (23:15 UTC) rebuilds it.**
- **Scoreboard** (built 2026-11-26 00:38, fresh): 109 cells. Read as printed: KEPT 1 (S19 stocks, wrong, see above), STILL IN 0,
  TESTING 108, DROPPED 0. Correct: KEPT 0, TESTING 108, DROPPED 1 (S19 stocks). Forward trades: 332 across 26 cells, 223 of
  them S19 stocks. No other cell has more than 19 (S8 etfs_1h). Everything is under 30 trades: too few to judge.
- **Forward test** (`forward_book`, built 2026-11-26 00:37): S1 stocks 1 trade; every other cell 0 of 100.
- **Refinement round 13: the user's queued idea (b), "ICT on stocks at a lower cost".** Registered before any fetch or run:
  `research/search/study_ict_pit_venues.json` (af4d375) and its script `ict_pit_venues.py`.
  - The study: S43, S25, S26 and X702, frozen, on point-in-time Nasdaq-100 members, 2016-2023. It reports gross R, intervals, the
    break-even cost, and net R at each venue's cost.
  - **Not run tonight.** Only 81 of the 175 stocks that were members in 2016-2023 have 15m bars on this Mac, and Alpaca reset the
    connection on the first download. A survivorship check run on today's survivors would answer nothing. No ledger cells were
    used (still 60; strict bar 99.917%). It runs when the bars are in (`research/search/ict_pit_venues.py`).
  - **For the user:** you haven't named any venues yet. The plan only has Trading 212 CFD (0.27% spread) and Trading 212 Invest
    (0.31% round trip), both far above the 0.071% break-even that REPLICATION.md found for S43. Name the brokers you'd use. Their
    published prices get written into the plan as an amendment before their net R is computed.
- **What the lab is working on:** the round-13 study (waiting for data), and the first filled forward virtual trades in the
  journal. Nothing is proven. For every strategy the answer is still **"no trade"**.
- **Deploy:** started for 25cfc54 and the script exited cleanly, but "live" was never confirmed within 5 minutes (this Mac's network
  was failing tonight). If the Strategy lab card doesn't show these notes, the nightly book job's deploy (about 23:15 UTC) or Manual
  Deploy on Render will bring them in.

## 2026-11-27 (Fri), covering Thu 26 Nov (US Thanksgiving: markets closed)

- **Live-scanner virtual trades (26 Nov): none, as expected.** Markets were closed. When I rebuilt the scanner for 26 Nov 21:00 UTC
  it found 0 setups and no errors, and its last bars were from 25 Nov 20:45 UTC on all 8 markets. All of the session's hourly runs
  succeeded and logged "paper trades: 0 logged, 0 settled, 0 open". **Filled live-scanner virtual trades: still too few to judge.**
- **Last night's fix works:** the forward virtual trades now reach the journal. The hourly runs no longer show the TypeError. They
  log "forward virtual trades: 0 new, 332 in the nightly file", which means all 332 were imported in an earlier run. I read the
  website's `/api/book/paper` once, at about 00:55 UTC: 338 logged, 0 open, 6 not filled, 332 settled. Two later reads timed out
  (this Mac's network was failing again), so I couldn't check the 4 `live.*` rows that the summary lists as settled. That check
  moves to the next run.
  - The summary's pooled figure mixes 26 different cells and is mostly S19 stocks (223 trades, DROPPED under amendment 2). It isn't
    evidence for any one strategy. Every other cell has fewer than 30 trades: too few to judge.
- **Other error in the hourly log:** at 21:52 UTC the decision-card tracker logged "track QQQ: database is locked". It isn't part of
  the virtual trades. I couldn't diagnose it from here.
- **Scoreboard** (built 2026-11-26 00:38, 24 h old, inside the 30 h limit): 109 cells. As printed: KEPT 1, TESTING 108. Corrected
  for the fix: KEPT 0, TESTING 108, DROPPED 1 (S19 stocks, 223 trades). The nightly book job for 26 Nov started at 00:01 UTC on
  27 Nov and was still running at 00:48, so the corrected board (S19 stocks shown as DROPPED) will appear when it finishes. No
  other cell has reached 30 trades (S8 etfs_1h has the most: 19). No status changed today.
- **Forward test** (`forward_book`, built 2026-11-26 00:37): S1 stocks has 1 trade. Every other cell has 0 of 100.
- **Refinement round 13 (the user's queued idea b, ICT on point-in-time Nasdaq-100 stocks at lower venue costs): still not run.**
  The point-in-time members' 15m history is still incomplete on this Mac: last night, 81 of 175 stocks had bars. Tonight's test
  download from Alpaca hung. Running the study on survivors only would answer nothing, so I used no ledger cells (still 60; strict
  bar 99.917%).
  - **To unblock it:** the bars need fetching from a stable connection. The GitHub Actions book job could do it.
  - **Still needed from the user:** the venues to price. Their published costs go into the plan as an amendment before any net R is
    computed.
- **Nothing is proven.** For every strategy the answer is still **"no trade"**.
- **Push and deploy: not done.** This Mac's network failed again tonight. `git pull` timed out ("operation too slow"), and the push
  was rejected because `main` on GitHub has newer commits, probably from the nightly book job. This entry is committed locally only.
  The next lab run (it starts with `git pull --rebase`) will push it. I didn't redeploy, because the site would only show the old
  notes.

## 2026-11-28 (Sat), covering Fri 27 Nov (US half day, closed 13:00 New York)

- **Live-scanner virtual trades (27 Nov): none.** I rebuilt the scanner for 27 Nov 21:00 UTC. It found 0 setups and no errors,
  with bars to 17:45 UTC on all 8 markets. All 16 hourly runs succeeded and logged "live setups: none new" and "paper trades: 0
  logged, 0 settled, 0 open". The live-scanner rows in `/api/book/paper` are still the same 4 from 23 Nov (SLV and USO, S43 and
  S25), all not triggered. **Filled live-scanner virtual trades so far: 0.** Too few to judge.
- **Forward virtual trades in the journal:** 339 logged, 333 settled, 6 not filled, 0 open. Most of the pooled figure is S19
  stocks (DROPPED), and every other cell has under 30 trades, so it isn't evidence for any strategy. The nightly file built at
  00:36 UTC today has 474 trades, against 328 in the file the hourly job last read. The new ones go into the journal at the next
  hourly run on Monday.
- **Plumbing issue found (not fixed; for the user): past forward trades can disappear from the nightly file.** The file is rebuilt
  from the bars every night. Five trades that were in the 26 Nov file are missing from the 27 and 28 Nov files: S8 and S9 XLB
  shorts, S8 DBA short and S7 DBA long (all from 25 Nov, 1h), and an S19 SPGI long from 24 Nov. In the 28 Nov file, the SPGI trade
  has a signal on 25 Nov instead. Each of the five was on the last session in the file at the time it was built. The likely cause
  is that Yahoo revised that day's bars afterwards, but I couldn't confirm that from here, because the Actions bar store isn't on
  this Mac. The journal imports each trade once and keeps it. So the journal holds these 5 trades, while the scoreboard recounts
  without them. Making past forward trades stay fixed would change how the registered scoreboard counts trades, so I left it for
  the user to decide.
- **Other log notes:** at 19:58 UTC the decision-card tracker logged "track QQQ: database is locked" again (the same as 26 Nov; not
  part of the virtual trades). At 13:13 UTC Yahoo reported "NBIS: 1h range must be within the last 730 days". That one is harmless.
- **Scoreboard** (built 2026-11-28 00:36, fresh): 109 cells. KEPT 0, STILL IN 0, TESTING 108, DROPPED 1. The dropped cell is S19
  stocks with 330 trades, as amendment 2 says, and the board now shows that correctly. Next largest: S8 etfs_1h 18, S6
  commodities_1h 17, S6 etfs_1h 15. Nothing else has reached 30. No status changed today. Progress, not evidence.
- **Forward test** (`forward_book`, built 2026-11-28 00:35): S1 stocks has 2 of 100 trades. Every other cell, including S43, S25,
  S26 and X702 on the CFD proxies, has 0.
- **Wide forward test** (built 2026-11-28 00:43): it starts 2026-11-30. 2178 tests, all TESTING, 0 trades, none KEPT.
- **Refinement round 14** (the user's queue is empty; ICT refinements only, per the user's 25 Nov focus). Development data only,
  bars before 2024-01-01. No forward result was used.
  - Idea: **X1401, S43 with a wider stop floor.** It uses S43's limit entry, its 1R/2R targets, its 32-variant confluence menu and
    flat by the New York close, all unchanged. The only change: the stop is at least 1.0 ATR from the entry instead of 0.25 ATR.
    The reason: Trading 212's spread is a fixed price amount, so a wider R makes it a smaller share of each trade.
  - Registered and committed before the run (c90f9ca). The code adds `walkforward.stop_floor`, with a test; no other cell's
    behaviour changed.
  - **Result** (8 CFD proxies, walk-forward record, in-sample development, T212 spread estimates): **187 trades, 2017-10 to
    2023-12, won 47.6%, +0.066R net** (+0.162R gross). 95% interval -0.090 to +0.218; strict interval at 99.918% -0.192 to +0.306.
    Better than 100% of random entries.
  - **Verdict: not a finalist**, because the interval includes zero. The locked years were not touched and nothing joined the
    forward test. The ledger now has 61 cells; strict bar 1 - 0.05/61.
  - **What it suggests (in-sample only):** the wider floor keeps the gross edge positive, but the net edge is too small and too
    noisy to separate from zero.
- **What the lab is working on:** waiting for forward trades (the wide test starts Monday) and the stale-trade question above.
  Nothing is proven. For every strategy the answer is still **"no trade"**.

## 2026-12-01 (Tue), covering Mon 30 Nov

- **This Mac's network failed for most of tonight's run.** The scanner rebuild for 30 Nov 21:00 UTC hung and was stopped after 20
  minutes. `/api/book/paper` and `/api/live_setups` on the website didn't answer, and those calls were stopped after 10 minutes.
  `gh run list` for the live-scan workflow failed with "connection reset by peer". I didn't try the journal database, because this
  Mac's network blocks port 5432. **So tonight there is no check of the live-scanner virtual trades: not checked, not "none".**
  The next run should check 30 Nov and 1 Dec together.
- **Hourly emails job (30 Nov), from the one listing that came back:**
  - Scheduled runs: 07:31, 15:14 and 21:07 UTC.
  - The Mac's watchdog started two more runs, at 10:35 and 11:51.
  - All 5 succeeded. No run started in the 08-09, 12-14 or 16-20 UTC hours, so GitHub skipped scheduled runs again.
  - The watchdog started nothing after 11:51 for emails. Its log also has a gap from 18:32 to 20:40 (news). It looks like the Mac
    was asleep or offline.
  - The live scan has its own 15-minute workflow, but its runs couldn't be listed.
- **Scoreboard** (built 2026-11-30 12:20 UTC, 12 h old, inside the 30 h limit). This was a manual run, so it doesn't include Monday's
  session. Tonight's nightly book job was still running at 00:36 UTC. 109 cells: KEPT 0, STILL IN 1, TESTING 106, DROPPED 2.
  - **Changed since the 28 Nov entry:**
    - **S6 opening-range breakout, commodities_1h: DROPPED.** It reached 30 trades on 27 Nov with an average of -0.31R. It now has
      34 trades averaging -0.295R. All of them come from 1 signal day.
    - **S8 failed breakout, etfs_1h: STILL IN.** 37 trades, average +0.089R, 4 signal days. This is progress, not evidence; it is
      judged once at 100 trades and 20 signal days.
  - S19 stocks stays DROPPED (661 trades). Next largest: S6 etfs_1h 29 (-0.025R so far) and S26 nasdaq_stocks 19. Everything else is
    under 30: too few to judge.
- **Forward test** (`forward_book`, built 2026-11-30 12:19): S1 stocks has 2 of 100 trades. Every other cell has 0.
- **Wide forward test** (built 2026-11-30 12:24, starts 2026-11-30): 2178 tests, all TESTING, 0 trades so far, none KEPT. Its
  first session (Monday) goes in with tonight's nightly build.
- **Refinement round: none tonight (no ledger cell used; the ledger stays at 61, strict bar 1 - 0.05/61).** The user's queue is
  empty, and the focus rule allows only ICT refinements. The S43 family on the CFD proxies already has 16 failed cells in the ledger
  (X700-X704, X801-X804, X901-X904, X1001, X1201, X1401). X702 was the only finalist, and it failed its one locked look (18 trades,
  interval includes 0). The other way to try a new idea would be to copy the X1401 stop floor onto S25 or S26. That would mean
  picking from earlier in-sample results, which is fishing, and every try raises the bar. The rules say not to repeat a family that
  has failed several times, so I held the round.
  - **For the user:** the ICT family looks used up on the CFD proxies. Widening the focus would let rounds resume, for example to
    the daily index calendar and rotation families that held up on unseen data (research/REPLICATION.md, BEST_STRATEGIES.md).
- **Nothing is proven.** For every strategy the answer is still **"no trade"**.

## 2026-12-02 (Wed), covering Mon 30 Nov and Tue 1 Dec

- **Virtual trades (live scanner, journal source `paper`, read straight from the journal tonight; the website's `/api/book/paper` timed
  out twice).** 115 setups logged: 37 on 30 Nov and 78 on 1 Dec. Every one is settled. 87 were never filled (limit not reached) and
  28 filled. There are no duplicate card ids. Every filled trade's stop, entry and T1 are on the right side, and every net R is at or
  below its gross R (cost subtracted).
  - **30 Nov, 10 filled, +1.91R in total:** S34 UGA short +1.44 (T2); S26 PPLT short +1.03; S43.base GLD long +0.43; S25.base WEAT
    short +0.27; S26.base GLD short +0.26; X702.base SLV long +0.07; S25.base GLD long -0.36; S26.base DIA long -0.68; S43.base SLV
    long -0.70; S26.base SLV long -0.85.
  - **1 Dec, 18 filled, -9.24R in total:** X702.base IWM long +1.07 (T2); S34 EWG short +0.14; then 16 losers. Seven were full stops
    of about -1.1R: S25.base IWM long, S25.base SLV short, S26.base GLD long, S26.base SLV short, S43.base GLD long, S44.base GLD
    long, X702.base GLD long. The rest were small losses after T1 or at the time exit.
  - Almost all of these are the `base` (every-signal, untested) variants: 26 of 28 filled. Only 2 were frozen variants (S34 twice).
    No `.bias` copy was logged on either day.
  - Under 30 per strategy, so these are far too few to judge. Progress, not evidence.
- **Plumbing.**
  - **Bug found and fixed:** the website's saved live scan (journal table `live_scan`, row `latest`, written 1 Dec 23:53 UTC) held
    two fake "X702 QQQ LONG 1.0 / stop 0.9" setups. They came from the unit test `test_live_scan_alerts_once_per_setup`. On this Mac,
    .env's DATABASE_URL let that test's `alert()` call `save_scan()` against the online journal.
  - **The fix:** `tests/conftest.py` now blanks DATABASE_URL for every test, so the Mac runs tests the way CI does. The test also
    stubs `save_scan`, and a new test checks that nothing under test can reach the online journal. Full suite: 465 passed, 2 skipped.
  - No strategy, setup, pre-registration or cost changed. The journal's virtual trades were not affected; they use the plans table,
    not `live_scan`. The site keeps showing the fake row until the next 15-minute scan rewrites it (weekdays from 07:00 UTC).
  - I couldn't cross-check the journal against the scanner itself: the rebuild of the 30 Nov / 1 Dec scans hung on this Mac's network
    again and was stopped after about 10 minutes. **Not checked, not "none".**
  - GitHub, 1 Dec:
    - Live scan (scan.yml): about every 20 minutes from 12:08 to 21:25 UTC, all successful. Almost all were started by the Mac's
      watchdog; the scheduled runs fired only at 03:39 and 09:41.
    - Emails (emails.yml): scheduled at 05:49, then watchdog runs about hourly from 11:48 to 21:59, all successful. No run from 06 to
      11 UTC.
    - 30 Nov: as in the last entry.
    - Fetching the run logs (`gh run view --log`) hung and was stopped, so I couldn't grep them for failures.
  - One oddity, not investigated: S32.base BNO long shows a stop exit with gross 0.0R. A gap fill exactly at the stop would give
    that, but it should be checked.
- **Scoreboard** (built 2026-12-01 00:41 UTC, 24 h old, inside the 30 h limit; tonight's nightly book job hadn't committed by 00:50
  UTC, so 1 Dec's session isn't in it). 109 cells: KEPT 0, STILL IN 1, TESTING 106, DROPPED 2.
  - S8 failed breakout etfs_1h: STILL IN, 41 trades, +0.096R so far, 5 signal days.
  - S6 etfs_1h: 29 trades, -0.025R. S26 nasdaq_stocks: 21 trades, -0.251R.
  - S6 commodities_1h stays DROPPED (34 trades) and S19 stocks stays DROPPED (713 trades).
  - No status changed. Progress, not evidence.
- **Forward test** (`forward_book`, built 2026-12-01 00:40): S1 stocks has 2 of 100 trades; every other cell has 0. X1701's virtual
  forward test starts today (2 Dec).
- **Wide forward test** (built 2026-12-01 00:47, first session 30 Nov): 2178 tests, 728 trades over 184 variants. TESTING 2174,
  DROPPED 4. The compact summary doesn't name the 4; a variant is dropped only after 30+ trades averaging below 0. No variant is
  STILL IN and none is KEPT.
- **Refinement round: held again (no ledger cell used; the ledger stays at 68 cells, strict bar 1 - 0.05/68).**
  - Every same-day family tried on the CFD proxies has failed:
    - ICT: 17 cells. X702 and X1603 both failed their one locked look.
    - Big moves (round 17): X1701 failed its replication.
    - Plain day trades: rounds 1, 5, 6 and 11.
  - The root-cause study shows the engine's intraday rules lose before costs. Its own note says not to pick a new rule from it.
  - The daily index families that held up on unseen data (turn of month, dip-buy, rotation, Turnaround Tuesday) are already in the
    research harness, with their own forward tests. Running them again here would be a second look at the same data.
  - A new idea tonight would be fishing, and it would raise the bar for every later idea. The user's queue is empty.
- **Nothing is proven.** For every strategy the answer is still **"no trade"**.
- **Deploy:** `python -m app.deploy` gave no answer within about 5 minutes and was stopped, so the website may not show tonight's notes until the next deploy (or Manual Deploy on Render).

## 2026-12-03 (Thu), covering Wed 2 Dec

- **Network problem on the Mac tonight (01:00 UTC).** The online journal (port 5432) was unreachable, the website's
  `/api/book/paper` gave no answer twice (2 min each, a minute apart), and `gh` couldn't reach api.github.com. So:
  - **Live-scanner virtual trades for 2 Dec: not read.** Not checked, not "none". GitHub Actions still settles them hourly.
  - **Plumbing check (scanner vs journal, emails/scan run logs): not done.** The S32.base BNO 0.0R stop exit from the last entry is still open.
- **Scoreboard** (signals.json built 2026-12-02 18:50 UTC, 6 h old, inside the 30 h limit, but it was built mid-session, so most of
  2 Dec's session isn't in it). 109 cells: KEPT 0, STILL IN 0, TESTING 105, DROPPED 4.
  - **Changed today:** S8 failed breakout etfs_1h DROPPED (dropped at trade 47 on 2 Dec, average -0.022R; 50 trades now, -0.055R).
    It was the only STILL IN cell. S6 etfs_1h DROPPED (30 trades, -0.033R, on 1 Dec).
  - Still dropped: S6 commodities_1h (34), S19 stocks (766; failed its 100-trade judgement on 24 Nov).
  - Largest TESTING cells: S26 nasdaq_stocks 24 trades -0.218R; S20 stocks 20 trades +0.113R; S34 nasdaq_stocks 18 trades -0.718R;
    S19 etfs 17 trades +0.297R. All under 30: too few to judge.
- **Forward closed trades (scoreboard.virtual_trades, every forward_all cell):** 86 closed on 1 Dec (-22.55R in total) and 15 on
  2 Dec (-5.44R). Most were S19 stocks (51, -7.44R), S8 etfs_1h (9, -6.70R) and S30 stocks (6, -7.42R). Progress, not evidence.
- **Forward test** (`forward_book`): S1 stocks 7 of 100, ETF trend 4, X702 cfd_proxies 1, the rest 0. X1701 (from 2 Dec): 0 trades.
- **Wide forward test** (built 2026-12-02 18:54): 2178 tests, 3092 trades over 426 variants. TESTING 2152, DROPPED 26,
  STILL IN 0, KEPT 0. No variant is above 3 trades on the "best so far" list.
- **Refinement round: held (ledger unchanged at 68 cells, strict bar 1 - 0.05/68).** Same reason as 1 and 2 Dec: the user's queue is
  empty, the focus is ICT refinements only, and every ICT cell on the CFD proxies has failed (X702 and X1603 their locked looks;
  replication on new markets failed). A new idea tonight would be fishing and would raise the bar for every later idea.
  - **For the user:** widening the focus (e.g. the daily index families that held up on unseen data) would let rounds resume.
- **Nothing is proven.** For every strategy the answer is still **"no trade"**.
- **Deploy:** `python -m app.deploy` started a deploy of 858e9cb (this entry), but it did not confirm the site was live within about 5 minutes, so I stopped waiting. Not confirmed live. If the Strategy lab card lacks this entry, press Manual Deploy on Render.

## 2026-12-04 (Fri), covering Thu 3 Dec

- **Virtual trades from the live scanner** (journal source `paper`, read from the website's `/api/book/paper`).
  - 38 setups logged on 3 Dec, 9 filled, 29 never reached their limit. Filled total: **-2.31R**.
  - Winners: S44.base QQQ long +0.95 (T1, then time exit); S26.base QQQ long +0.95 (T1, then time exit); S34 QQQ short +0.83 (T1,
    then time exit).
  - Losers: S32.base QQQ long -0.23 (stop); S34 WEAT long -0.28 (T1, then stop); S34 QQQ short -1.01, -1.01, -1.01 (three stops);
    S34 SOYB long -1.50 (stop).
  - S34 (frozen variant) had 6 fills for -3.97R. The `base` (every-signal, untested) variants had 3 fills for +1.67R.
  - No `.bias` copy was logged: none of the 38 setups had the daily and hourly bias agreeing.
  - Since 30 Nov: 45 filled live-scanner trades, -12.09R (-0.27R a trade). No single strategy has 30 yet (most: S26.base, 11).
    Too few to judge; progress, not evidence.
- **Plumbing: clean tonight.**
  - I rebuilt the 3 Dec scan on this Mac: 38 setups. Each appears exactly once in the journal, with the same market, side, entry,
    stop and signal time. None is missing and there are no extras.
  - The 9 settled trades check out:
    - Stops and T1s are on the right side of the entry.
    - Net R is at or below gross R on every trade (cost subtracted).
    - The time exits are the New York close.
  - The S32.base BNO 0.0R stop from 1 Dec is explained, not a bug. In `settle.py` a market entry fills at the next bar's open. If
    that open is at or past the stop, the trade fills and stops on the same bar at the fill price: 0R gross, cost only (-0.10R).
    The other S32 stops under 1R (e.g. QQQ -0.21R on 3 Dec) have the same cause: the open was nearer the stop than the planned
    entry, and R is measured against the planned risk.
  - GitHub, 3 Dec: every run succeeded.
    - emails.yml: 9 runs.
    - scan.yml: 14 runs, with gaps from 13:11 to 16:31 UTC and from 17:49 to 20:04 UTC. Most runs were started by the Mac's
      watchdog; the scheduled runs fired only twice. The gaps cost no virtual trades, because each scan covers the whole session and
      the rebuild matched the journal.
    - book.yml: one nightly run at 22:05.
    - The last scan's log: "paper trades: 0 logged, 0 settled, 4 open", failed 0.
- **Scoreboard** (built 2026-12-03 22:46 UTC, fresh). 109 cells: KEPT 0, STILL IN 0, TESTING 105, DROPPED 4. **No status changed
  today.**
  - Dropped: S19 stocks (897), S8 etfs_1h (57), S6 commodities_1h (34), S6 etfs_1h (32).
  - Largest TESTING cells: S20 stocks 29 trades (+0.099R so far); S26 nasdaq_stocks 27 (-0.223R); S30 stocks 23 (-1.26R);
    S34 nasdaq_stocks 22 (-0.653R).
  - S20 reaches 30 trades with its next close. If its average is below 0 then, it is dropped.
  - Forward closed trades (every forward_all cell), 3 Dec: 129 trades, -27.96R in total. S19 stocks 68 trades +2.14R; S1 stocks 8
    trades -10.79R; S30 stocks 6 trades -9.13R. Progress, not evidence.
- **Forward test** (`forward_book`, built 22:45): S1 stocks 19 of 100 trades; ETF trend 4; X702 cfd_proxies 1; the others 0.
  X1701 (from 2 Dec): 2 trades. All far too few to judge.
- **Wide forward test** (built 22:50): 2178 tests, 5907 trades over 540 variants. TESTING 2136, DROPPED 42 (up from 26), STILL IN 0,
  KEPT 0. No variant has reached 30 trades without being dropped; the "best so far" list tops out at 3 trades.
- **Refinement round: held (ledger unchanged at 68 cells, strict bar 1 - 0.05/68).** The reason is the same as on 1-3 Dec:
  - The user's queue is empty.
  - The focus is still ICT refinements only.
  - Every ICT and same-day cell on the CFD proxies has failed, either its locked look (X702, X1603) or its replication (S43/S25/S26
    on new markets, X1701).
  - A new idea would be fishing, and it would raise the bar for every later idea.
  - **For the user:** widening the focus (for example, to the daily index families that held up on unseen data) would let rounds
    resume.
- **Data:** none stale. The bar data and signals were built tonight.
- **Nothing is proven.** For every strategy the answer is still **"no trade"**.

## 2026-12-05 (Sat), covering Fri 4 Dec

- **Virtual trades from the live scanner** (journal source `paper`, read from the website's `/api/book/paper`):
  - 52 setups logged on 4 Dec; 6 filled; 46 never reached their limit. Filled total: **-3.32R**.
  - Winner: S26.base DIA short +1.44 (T1, then T2).
  - Losers:
    - S34 DIA long: -1.09, -1.08 and -1.07 (three stops).
    - S34 WEAT long: -1.31 (stop).
    - S32.base EWG long: -0.21. The open was at or past the stop, so the trade filled and stopped on the same bar. That is 0R gross, so the loss is the cost only (explained on 4 Dec).
  - 13 `.bias` copies were logged: every-signal setups whose daily and hourly bias agreed (IWM long, BNO short, WEAT short).
  - Since 30 Nov there have been 51 filled live-scanner trades, -15.41R in total (-0.30R a trade). S34 has the most: 13 trades, -5.88R. Every strategy is under 30, so these are too few to judge: progress, not evidence.
- **Plumbing: clean.**
  - I rebuilt the 4 Dec scan on this Mac: 52 setups. Each appears exactly once in the journal, with the same setup id, market, side, entry and stop. None is missing and there are no extras.
  - The settled trades check out:
    - Half comes off at T1 and the rest at T2 (DIA +1.5R gross).
    - The stop is taken first.
    - Net R is below gross R on every trade (cost subtracted).
  - GitHub, 4 Dec: every run succeeded.
    - emails.yml: 10 runs.
    - scan.yml: 16 runs, of which 13 were started by the watchdog and 3 by the schedule. Gaps from 15:38 to 17:17 and from 17:17 to 20:56 UTC cost nothing, because the rebuild matched the journal.
    - The last scan's log: "paper trades: 1 logged, 1 settled, 0 open", failed 0.
- **Scoreboard** (built 2026-12-05 04:56 UTC, fresh). 109 cells: KEPT 0, STILL IN 1, TESTING 104, DROPPED 4.
  - **Changed:** S20 day-trade tight-base breakout (stocks) went from TESTING to **STILL IN**. It has 32 trades, +0.06R a trade so far, over 7 signal days. It is dropped if its average falls below 0. Progress, not evidence.
  - Still dropped: S19 stocks (992), S8 etfs_1h (58), S6 commodities_1h (34), S6 etfs_1h (34).
  - Next to reach 30: S26 nasdaq_stocks (29 trades, -0.26R a trade so far).
  - Forward closed trades (every forward_all cell) on 4 Dec: 122 trades, -32.14R. S19 stocks accounts for 89 of them (-13.35R).
- **Forward test** (`forward_book`): S1 stocks has 20 of its 100 trades; ETF trend 4; X702 1; the others 0. X1701 has 1 trade (+0.47R). All far too few to judge.
- **Wide forward test** (built 05:00): 2178 tests, 7637 trades over 559 variants. TESTING 2130, DROPPED 48 (up from 42), STILL IN 0, KEPT 0. No variant has reached 30 trades without being dropped.
- **+R leaderboard** (website): 52 of 134 strategies have trades. 15 are +R and 37 are -R; the total is -110.45R over 1580 trades.
  - The leader is S19 stocks: +80.39R over 992 trades. It comes from only 8 signal days, and it already failed its 100-trade judgement.
  - Every other leader has under 30 trades: luck until judged.

### Refinement round 19 (backtests resume under the widened focus)

- **Idea (X1901):** research E20's frozen dip-buy rule, unchanged, on 180 US-listed ETFs it was never tested on. These are X203's 40 plus X401's 140, held as Invest shares, long only.
  - E20 is the rule frozen for live use: RSI(2) under 10 above the 200-day average, 2.5 ATR stop, out at the open after a close above the previous high, at most 5 days.
  - Why: E20 held up on unseen international indices. The idea is a cross-market version of a mechanism that held up, chosen on published anomalies (short-term reversal; Connors RSI(2)), not on forward trades.
  - Registered and committed before the run (6e331b8). The menu has 4 variants (SPY trend / VIX under 25 filters).
  - New code: `bt/wide.dip_buy_e20`, plus an engine option to exit at the next open when the rule's exit signal fires, with tests.
- **Result** (development data, in-sample, 1996-2023, every variant over the whole history):
  - +0.057R a trade before costs and **-0.107R after costs** over 22,899 trades. The cost is 0.164R a trade.
  - The filters change nothing: -0.106 to -0.115R net.
  - The walk-forward sat out every fold, because no variant was positive on earlier data. No record, no finalist, nothing joins live virtual trading.
  - The break-even cost is about 0.11% round trip, against Trading 212 Invest's 0.31%.
  - This matches E20's own story: a small real edge before costs that only cheap index CFDs might keep. E20 on the index CFDs is already virtually traded.
- **Ledger:** 70 cells; the strict bar is now 1 - 0.05/70. Don't re-run X1901 or re-pick a variant from it.

### Ranked list (test ladder, rebuilt tonight; BEST_STRATEGIES.md)

- CONSISTENT (core set): ETF-TREND, E24, N4, C2.
- Best: 1. B3 (worst lower 95% +0.137R), 2. N4 (+0.118R), 3. ETF-TREND (+0.098R), 4. B1 (+0.054R), 5. E24 (+0.039R),
  6. C2 (+0.032R), 7. C3 (+0.018R), 8. TREND (-0.173R).
- E24 and C2 are only about +0.002R a trade since 2010, and most of the turn-of-month and trend edge is from before 2010.
- **Data:** none stale. The bars and signals were built tonight.
- **Nothing is proven.** For every strategy the answer is still **"no trade"**.

## 2026-12-07 (Mon, 00:40 UK run), covering the weekend (no new market days)

- **Virtual trades:** no new session since Fri 4 Dec (covered in the 5 Dec entry), so tonight skips the virtual-trade and plumbing checks. The 6 Dec (Sun) run timed out ("Request timed out" in data/strategy_lab.log) and wrote no entry. Rounds 20-25 were run in day sessions on 5-6 Dec; see research/RESULTS.md and CLAUDE.md.
- **Scoreboard** (built 2026-12-05 20:00 UTC by Saturday's weekly job, about 29 hours old; no weekday run since). 109 cells: KEPT 0, STILL IN 1, TESTING 103, DROPPED 5.
  - **Changed:** S26 ICT sweep + BOS + order block (15m, nasdaq_stocks) is now **DROPPED**: 30 trades, -0.258R a trade (-7.73R), 9 signal days.
  - S20 stocks is still STILL IN: 32 trades. Progress, not evidence.
  - Next to reach 30: S30 stocks (25), S19 etfs (24), S34 nasdaq_stocks (24).
- **Wide forward test** (built 2026-12-05 20:04): 2178 tests, 7645 trades over 559 variants. TESTING 2130, DROPPED 48, STILL IN 0, KEPT 0.
- **Short-term daily trial** and **X2501 virtual trading** start today (7 Dec). They have no trades yet.
- **+R leaderboard** (website): 52 of 144 strategies have trades. The total is -110.62R over 1581 trades.
  - The leader is still S19 stocks: +80.39R over 992 trades, from only 8 signal days. It has already been DROPPED.
  - Every other leader has under 30 trades. They are luck until judged.

### Refinement round 26 (X2601)

- **Idea:** cross-sectional momentum across asset classes.
  - It uses research B3's rotation rule: at each month-end, rank by 252-day return among markets above their 210-day average, hold the top names, with a 5 ATR stop.
  - It runs on 176 US-listed ETFs as Trading 212 Invest shares, long only. That is X1901's 180 without the cash-like BIL, SHV, SHY and VCSH, whose tiny stops inflate R.
  - It holds the top 10 rather than B3's top 3, so the walk-forward can reach 300+ trades. That change was fixed before the run.
  - Published basis: Jegadeesh-Titman, Moskowitz-Grinblatt, Faber 2010, and Asness-Moskowitz-Pedersen.
  - Registered and committed before the run (ca3423c).
  - Caveats written before the run:
    - It is not independent of earlier work on these ETFs (X203, X401, X2501).
    - C3 sector rotation is a narrower relative.
    - X2101 (B3 on commodities) failed.
    - The list is today's ETFs (survivorship).
- **Result** (development data, in-sample walk-forward, 2010-01 to 2023-10):
  - **554 trades, +0.095R net** (+0.141R before costs), 45% won.
  - The 95% interval is -0.06 to +0.26R and the strict interval is -0.18 to +0.36R. Both include 0.
  - It is at the 40th percentile of random holds of the same lengths, so it is **not better than random**.
  - **Not a finalist; no locked-years look.** Over the whole development history it made +0.222R over 904 trades, which is in-sample only.
- **Joins virtual trading** under the lab rule (100+ walk-forward trades, positive net R): `validation/forward_lab_r26.json`, from 8 Dec, Invest shares, judged once at 100 trades and 20 signal days. The estimated judging date is 2029-06.
  - The run tonight checked that it works: 0 of 100 trades.
  - Since it does no better than random holds, treat it as a long-ETF exposure more than an edge.
- **Ledger:** 81 cells. The strict bar is now 1 - 0.05/81. Don't re-run X2601 or re-pick from it.

### Ranked list (test ladder, rebuilt tonight; BEST_STRATEGIES.md)

- CONSISTENT: N4, ETF-TREND, E24, C2, B1, X2501.
- Best:
  1. B3 (worst lower 95% +0.137R)
  2. N4 (+0.118R)
  3. ETF-TREND (+0.098R)
  4. E24 (+0.039R)
  5. C2 (+0.032R)
  6. B1 (+0.025R)
  7. X2501 (+0.022R)
  8. C3 (+0.018R)
  9. TREND (-0.173R)
- E24 and C2 are only about +0.002R a trade since 2010.
- X2501's edge relies on 2025 and on T-bill ETFs, and is about +0.03R a trade since 2010 on the replication markets.
- **Data:** the scoreboard and wide test are from Saturday's run, about 29 hours old. That is expected over a weekend: nothing stale for tonight's development-data round.
- **Nothing is proven.** For every strategy the answer is still **"no trade"**.

## 2026-12-08 (Tue, 00:36 UK run), covering Mon 7 Dec

- **Virtual trades from the live scanner:** tonight I couldn't read their R figures.
  - The website's `/api/book/paper` timed out twice (120 s each), and this Mac's network blocks the journal database.
  - What I could check instead:
    - I rebuilt the 7 Dec scan on this Mac: **58 setups**, 13 of them filled by the scanner's own status.
    - Target 2 hit: S25 USO short, S24 PPLT long, X1603 PPLT long.
    - Stopped out: S32 EWG long, S32 EWU long (plus its `.bias` copy), and five SOYB longs (S43, S25, S26, X702, S34).
    - Still open in the rebuild's last bar: S34 GLD short, S26 PPLT long, S34 PPLT short.
  - Every strategy is under 30 trades: too few to judge.
- **Plumbing: partly checked.**
  - The GitHub scan logs show 7 Dec's setups being logged and settled through the day: 50 logged in the runs I could read, 0 failed, 0 open after 21:02 UTC. I can't do the one-to-one match against the journal tonight.
  - emails.yml ran 13 times on 7 Dec, all successful.
  - scan.yml had a gap from 18:58 to 20:37 UTC. The 20:37 run caught up (8 logged, 28 settled).
  - One scan.yml run (47900025002) has been **stuck in "queued" since 19:19 UTC**. The watchdog doesn't start a scan while a run is queued, so it can block tomorrow's scans. I tried to cancel it; this headless job isn't allowed to. **Please cancel it in GitHub Actions.**
  - The nightly book job's 23:15 schedule didn't fire. The watchdog started it at 00:31 UTC and it finished at 01:22 UTC, so tonight's numbers are fresh.
  - Data problem: the book engine's cost lookup charges European cash indices (^GDAXI and the others) the STOCK row (0.31%) instead of the index rows. No current book cell trades them. I didn't change the shared mapping (it would change existing results). Round 30 used a new, separate profile instead.
- **Scoreboard** (built 2026-12-08 01:10 UTC, fresh). 109 cells: KEPT 0, STILL IN 0, TESTING 102, DROPPED 7.
  - **Changed:** S20 day-trade tight-base breakout (stocks) is **DROPPED** at 36 trades (-1.27R, 8 signal days). It was STILL IN.
  - **Changed:** S34 (nasdaq_stocks) is **DROPPED** at 30 trades (-16.61R, 10 signal days).
  - Next to reach 30: S30 stocks (27), S22 stocks_filings (26), S1 stocks (25).
  - Forward closed trades of every forward_all cell dated 7 Dec: 89 trades, -56.72R in total. S19 stocks accounts for 44 of them (-24.18R).
- **Forward test** (`forward_book`): S1 stocks 23 of 100, ETF trend 4, X702 1, the others 0. X1701 has 2 trades. All far too few to judge.
- **Wide forward test** (built 01:14): 8656 trades over 579 variants. TESTING 2127, DROPPED 51 (up from 48), STILL IN 0, KEPT 0. No variant is past 30 trades without being dropped.
- **Short-term daily trial** (from 7 Dec): all 10 cells TESTING, 0 closed trades. The first checkpoint is at 100 trades.
- **Strategy library A-S live test:** starts counting today (8 Dec), 0 trades.
- **+R leaderboard** (built here from signals.json, the tracker and the short trial; without the live scanner's `live.*` trades, because the site's paper summary didn't answer): 45 of 139 strategies have trades. 11 are +R and 34 are -R. The total is -155.39R over 1623 trades.
  - The leader is S19 stocks: +56.21R over 1036 trades, from only 9 signal days. It was DROPPED long ago.
  - Every other leader has under 30 trades: luck until judged.

### Refinement round 30 (X3001)

- **Queue:** the user's queued items a-c are all done or closed, so I picked an idea of my own.
- **Idea:** the announcement-day premium (Savor and Wilson 2013: stock returns are higher on days with scheduled macro news).
  - It hadn't been tested here. L32 covered only the pre-FOMC drift.
  - The rule: on US payrolls Friday (BLS third-Friday rule, approximate), buy 6 European index CFDs at the open, with a 1 ATR stop, and close at the close. The indices are DE40, EU50, FR40, NL25, ES35 and SWI20.
  - The 08:30 New York release lands inside their session, so it's a same-day trade with no overnight fee.
  - ^FTSE was left out before the run because Yahoo has no real open for it.
  - Registered and committed before any code or run (2600907). One variant only.
  - I considered E20's dip-buy on commodities first and dropped it: that family has already failed on the 180 ETFs, on US indices 1963-92, and on gold and oil.
- **Result** (development data, in-sample walk-forward, 2010-02 to 2022-12):
  - **479 trades, -0.065R net** (-0.058R before costs; costs are about 0.01R a trade), 48% won.
  - The 95% interval is -0.18 to +0.05.
  - It sits at the 0th percentile of random entries.
  - **Not a finalist, no locked-years look, and it does not join virtual trading** (net R is negative).
  - Over the whole development history (1988-2023, in-sample) it made +0.070R over 1977 trades. Any premium is from before 2010, like the other calendar effects here.
- **Ledger:** 88 cells. The strict bar is now 1 - 0.05/88. Don't re-run X3001.
- **Library adjustment round:** not due (Saturdays only, and there are no live library trades yet).

### Ranked list (test ladder, rebuilt tonight; BEST_STRATEGIES.md)

- **CONSISTENT:** X2501, ETF-TREND, E24, N4, C2, B1.

| Rank | Strategy | Worst lower 95% bound |
|---|---|---|
| 1 | B3 | +0.137R |
| 2 | N4 | +0.118R |
| 3 | ETF-TREND | +0.098R |
| 4 | E24 | +0.039R |
| 5 | C2 | +0.032R |
| 6 | B1 | +0.025R |
| 7 | X2501 | +0.022R |
| 8 | C3 | +0.018R |
| 9 | TREND | -0.173R |

- E24 and C2 have made only about +0.002R a trade since 2010.
- X2501's result depends on 2025 and on T-bill ETFs. On the replication markets it has made about +0.03R a trade since 2010.
- **Nothing is proven.** For every strategy the answer is still **"no trade"**.

## 2026-12-09 (Wed, 00:30 UK run), covering Tue 8 Dec

- **Virtual trades, 8 Dec** (live scanner, source `paper`):
  - 50 setups were logged and all 50 are settled: 25 filled, 25 not filled. Net result **-25.90R** over the 25 filled.
  - CPER: 10 shorts (S24, S25, S26, S43 and X702, both the base and bias versions) were all stopped out at the same level, -16.81R in total. Each loss is -1.34 to -2.09R: the stop was tight, so the spread cost is large in R.
  - DIA: 8 shorts (S25, S26, S43 and X702, base and bias) were all stopped out, -8.70R.
  - CORN: 3 S32 base shorts. One reached T2 (+1.82R) and two were stopped (-1.07R and -2.57R).
  - Wins: BNO S26 base long +1.09R, GLD S24 base short +0.89R, USO S34 short +0.60R.
  - Loss: PPLT S34 long -1.15R.
  - Every strategy is under 30 trades: **too few to judge**.
  - All the scanner's virtual trades so far: 1226 filled, -0.166R a trade, -204.1R in total. That pools many strategies, including the `fwd.*` copies, so it says nothing about any single one.
- **Plumbing: checked, OK.**
  - I replayed 8 Dec's scanner: 48 setups. Every one is in the journal once, with the same market, side, entry and stop.
  - The journal also has 2 more S32 CORN shorts. These were earlier signals that the replay on Yahoo's revised bars no longer shows; that's the known bar-revision effect, not a bug.
  - Settlements look right. For example, S32's market entries are charged R against the planned risk, so a fill near the stop shows as -0.13R gross.
  - scan.yml ran 28 times from 13:00 to 21:23 UTC with 0 failures. Its logs add up: 50 logged, 50 settled, 0 open at the end.
  - emails.yml ran 16 times, all successful.
  - **Still stuck:** scan.yml run 47900025002 has been "queued" since 7 Dec 19:19 UTC. Scans ran on 8 Dec anyway, but please cancel it in GitHub Actions.
  - The nightly book job for 8 Dec (23:15 UTC) hadn't run yet when this lab started. The numbers below come from the 08:49 UTC rebuild (16 hours old, inside the 30-hour limit).
- **Scoreboard** (built 2026-12-08 08:49 UTC). 109 cells: KEPT 0, STILL IN 0, TESTING 102, DROPPED 7. No status changed since the last entry.
  - Next to reach 30 trades: S30 stocks (27), S22 stocks_filings (26), S1 stocks (25).
- **Forward test:** S1 stocks 23 of 100, ETF trend 4, X702 1. X1701 has 2 trades (+0.95R). The lab files (X2501 from 7 Dec, X2601 from 8 Dec) have 0 trades. All of this is progress, not evidence.
- **Wide forward test** (08:56): 8660 trades over 579 variants. TESTING 2123, DROPPED 55 (up from 51), KEPT 0. No variant has reached 30 trades without being dropped.
- **Short-term daily trial:** all 10 cells TESTING, 0 closed trades. The first checkpoint is at 100.
- **Strategy library A-S live test** (built 00:22): 8 trades over 139 tests, all TESTING.
- **+R leaderboard** (site): 60 of 154 strategies have trades, -197.86R over 1714 trades in total.
  - The leader is still S19 stocks: +56.21R over 1036 trades, from only 9 signal days. It is DROPPED.
  - Every other +R entry has under 30 trades (for example S19 etfs +4.59R over 24): luck until judged.

### Refinement round 33 (X3301)

- **Queue:** the user's items a-c are done or closed. Rounds 31 and 32 (the user's ICT ideas, 8 Dec) failed, as recorded in RESULTS.md. So I picked an idea of my own.
- **Idea:** month-end pension rebalancing (Harvey, Mazzoleni and Melone 2025, NBER w33554). It's a flow, not a price pattern, and it hadn't been tested here.
  - The signal: at the close 4 sessions before month-end, take the S&P 500's month-to-date return minus TLT's. Above +2%, short the US index CFDs at the next open; below -2%, buy.
  - The markets are US 500, US Tech 100, US Wall St 30 and US Small Cap 2000.
  - The stop is 2 ATR, and the trade closes at the month's last close.
  - One menu filter: |spread| above 4%.
  - Registered and committed before any run (70e5bef). The new cost profile `index_cfd` charges US30 and US2000 the US500 overnight fee, because their rows are unconfirmed estimates with no fee listed.
- **Result** (development data, walk-forward with out-of-sample fold scoring, 2010-02 to 2023-07):
  - **260 trades, +0.138R net** (+0.161R before costs), 58% won.
  - The 95% interval is -0.004 to +0.278. The strict interval at 1 - 0.05/98 is -0.10 to +0.38.
  - It sits at the 100th percentile of random entries.
  - Each of the 4 markets is positive (+0.11 to +0.18R), but they trade on the same days, so they aren't independent.
  - **Not a finalist** (the strict interval includes 0), so there's no locked-years look.
  - Over the whole development history (2003-2023, in-sample) it made +0.144R over 671 trades.
- **Joins live virtual trading:** `validation/forward_lab_r33.json`, variant big_spread, from 10 Dec. It gets at most one signal day a month, so its 100-trade judgement is estimated for 2032.
- **Plumbing added:** the nightly bar refresh (`walkforward.refresh_jobs`, with a test) now also updates every lab file's daily markets and rule peers. Without it, the GitHub job wouldn't have refreshed the cash indices before the scoreboard ran.
- **Ledger:** 98 cells. Don't re-run X3301.
- **Library adjustment round:** not due (Saturdays only, and only 8 live trades).

### Ranked list (test ladder, rebuilt tonight; BEST_STRATEGIES.md)

- **CONSISTENT:** X2501, ETF-TREND, E24, N4, C2, B1. Unchanged; X3301 has only its development test so far.

| Rank | Strategy | Worst lower 95% bound |
|---|---|---|
| 1 | B3 | +0.137R |
| 2 | N4 | +0.118R |
| 3 | ETF-TREND | +0.098R |
| 4 | E24 | +0.039R |
| 5 | C2 | +0.032R |
| 6 | B1 | +0.025R |
| 7 | X2501 | +0.022R |
| 8 | C3 | +0.018R |
| 9 | TREND | -0.173R |

- E24 and C2 have made only about +0.002R a trade since 2010.
- X2501's result depends on 2025 and on T-bill ETFs.
- **Nothing is proven.** For every strategy the answer is still **"no trade"**.

## 2026-12-10 (Thu, 00:30 UK run, finished late morning), covering Wed 9 Dec

- **Slow night.** This Mac's network was very slow: the scanner replay took over 20 minutes and the first try timed out. The Mac's library-forward job (started 9 Dec 23:20) was still running at 11:30 UTC after many Alpaca ConnectionErrors and Yahoo TypeErrors in `data/library_forward.log`. So the library numbers below are from 9 Dec 00:22 (35 hours old, past the 30-hour limit).
- **Virtual trades, Wed 9 Dec** (from `/api/book/paper`): 84 setups logged, 33 filled, 51 not filled. The 33 fills made **+0.33R in total** (15 won). This is a pool of different strategies and far too few to judge any of them.
  - By strategy: live.S34 7 trades +3.50R; live.S43.base 6 +1.77R; live.X702.base 5 +1.14R; live.S26.base 6 +0.24R; live.S24.base 2 -0.13R; live.S25.base 5 -1.21R; live.S32.base 2 -4.99R.
  - The S32 CORN long lost -4.74R (-3.86R gross). Its stop was only 0.07% wide (17.2969 under a 17.3093 entry). CORN's next 15m bar opened at 17.26, below the stop, so the gap filled at the open, as the rules say. On thin ETFs, S32's base variant can lose several R on one gap.
  - All the scanner's virtual trades so far: 1363 filled, -0.177R a trade, -241.1R in total. This pools every strategy.
- **Plumbing: checked, OK.**
  - I replayed 9 Dec's scanner: 84 setups. 82 are in the journal once, with the same market, side, entry and stop. S34's market entries are within 0.3%, because Yahoo revised its bars.
  - The other 2 (S32 EWU long, base and bias) aren't in the journal. Instead the journal has an S32 CORN long and an S34 SPY short that today's replay no longer shows. This is the same Yahoo bar-revision effect seen before, not a bug.
  - scan.yml ran 42 times on 9 Dec with 0 failures. Its last run logged 0, settled 0, and left 0 open.
  - emails.yml ran 16 times, all successful. There was no run between 06:24 and 08:32 UTC.
  - **Still stuck:** scan.yml run 47900025002 has been "queued" since 7 Dec. Please cancel it in GitHub Actions.
- **Scoreboard** (built 2026-12-10 04:57 UTC). 109 cells: KEPT 0, STILL IN 0, TESTING 100, DROPPED 9.
  - S1 stocks (42 trades) and S30 stocks (32) were dropped on 8 Dec. Both average below 0 from the 30th trade.
  - Next to reach 30 trades: S25 nasdaq_stocks (29), S22 stocks_filings (27), S7 etfs_1h (27).
- **Forward test:** S1 stocks 40 of 100, ETF trend 4, X702 1. X1701 has 4 trades (+0.28R). The lab files (X2501, X2601, X3301) have 0 trades. All of this is progress, not evidence.
- **Wide forward test** (05:01): 12,201 trades over 697 variants. TESTING 2103, DROPPED 74 (up from 66), KEPT 0.
  - **STILL IN 1:** S25 nasdaq_stocks order_flow+discount reached 30 trades at +0.09R in total (+0.003R a trade, 8 signal days). That's break-even, not a candidate.
- **Short-term daily trial** (05:07): every cell is TESTING. N3 has 3 closed trades, E21a 15 open, E20 1 open. The first checkpoint is at 100.
- **Strategy library A-S** (stale, 9 Dec 00:22): 8 trades over 139 tests, all TESTING.
- **+R leaderboard** (site): 62 of 155 strategies have trades, -238.4R over 1858 trades in total.
  - The leader is still S19 stocks: +40.11R over 1089 trades, from only 10 signal days. It is DROPPED.
  - Every other +R entry has under 30 trades (for example S19 etfs +4.59R over 24): luck until judged.

### Refinement round 34 (X3401)

- **Idea:** return seasonality across markets (Heston and Sadka 2008; Keloharju, Linnainmaa and Nyberg 2016, "Return seasonalities"). An index that did well in a calendar month in past years tends to do well in that month again. This mechanism hadn't been tested here.
  - The rule: at each month-end, hold the 3 of 19 world index CFDs with the best average return in the coming month over the last 10-20 complete years.
  - Long only, 5 ATR stop, sold at the open after the month-end when the market drops out of the top 3.
  - Menu: trend and positive-score flags (4 variants).
  - Registered and committed before any run (d497438).
- **Result** (development data, walk-forward, 2010-01 to 2022-12):
  - **138 trades, -0.130R net** (-0.080R before costs), 48.6% won.
  - The 95% interval is -0.251 to -0.006, below 0.
  - It sits at the **0th percentile of random entries**.
  - Over the whole history (in-sample) it looked positive: +0.07 to +0.10R over 416-684 trades. But random holds of the same indices did better. That gain is the equity premium, not the seasonal ranking.
- **Verdict:** not a finalist. Nothing joins virtual trading. X3401 was cell 105. Don't re-run it.
- **Round 35 (X3203)** was run today by a separate session, not by this lab: no finalist (research/search/x3203_result.json, SEARCH.md). Its 8 cells bring the ledger to 113.
- **Library adjustment round:** not due (Saturdays only, and only 8 live trades).

- **Tests:** the full suite (`pytest tests`) ran over 20 minutes and was stopped before it finished. The tests for the changed code passed: 45 of 45 in the cot / pead / search / seasonal / wideboard / xs_reversal files, including the 5 new no-look-ahead tests for X3901.

### Ranked list (test ladder, rebuilt tonight; BEST_STRATEGIES.md)

- **CONSISTENT:** X2501, ETF-TREND, E24, N4, C2, B1. Unchanged.

| Rank | Strategy | Worst lower 95% bound |
|---|---|---|
| 1 | B3 | +0.137R |
| 2 | N4 | +0.118R |
| 3 | ETF-TREND | +0.098R |
| 4 | E24 | +0.039R |
| 5 | C2 | +0.032R |
| 6 | B1 | +0.025R |
| 7 | X2501 | +0.022R |
| 8 | C3 | +0.018R |
| 9 | TREND | -0.173R |

- E24 and C2 have made only about +0.002R a trade since 2010.
- X2501's result depends on 2025 and on T-bill ETFs.
- **Nothing is proven.** For every strategy the answer is still **"no trade"**.

## 2026-12-11 (Fri, 00:30 UK run), covering Thu 10 Dec

- **Network trouble on this Mac again.** `git pull` timed out (I rebased on the copy of main fetched at 00:30). The website (`/api/book/paper`) didn't answer either of two tries, and Yahoo returned 429. So:
  - **No per-trade list of Thursday's virtual trades tonight.**
  - **No scanner replay** for the plumbing check.
- **Virtual trades, Thu 10 Dec** (from the GitHub job logs):
  - scan.yml ran 44 times on 10 Dec. All 44 succeeded.
  - The 21:10 UTC run settled the last 8 open paper trades, leaving 0 open.
  - The 21:30 and 23:51 runs could not reach the online journal (`DatabaseUnreachable`). In the 21:30 emails run that also stopped the tracker, the forward-trade import and the ETF-trend email check. Settlement wasn't affected, because nothing was left open.
  - The next hourly run should import the missing forward trades.
- **Other plumbing:**
  - emails.yml ran 14 times on 10 Dec, all successful.
  - book.yml's 23:15 UTC run for 10 Dec hadn't started by 03:13 UTC. GitHub skipped or delayed it.
  - scan.yml run 47900025002 is **still "queued" since 7 Dec**. Please cancel it in GitHub Actions.
- **Scoreboard** (built 2026-12-11 09:51 UTC; the 10 Dec book job ran late, at about 09:00 UTC). 109 cells: KEPT 0, STILL IN 0, TESTING 98, DROPPED 11.
  - **Dropped on 10 Dec**, both averaging below 0 at their 30th trade:
    - S19 etfs: 31 trades, -0.09R a trade, 8 signal days. It had been second on the +R leaderboard at 24 trades, which shows how quickly an early lead can be luck.
    - S25 nasdaq_stocks: 30 trades, -0.223R a trade.
  - Next to reach 30 trades: S24 nasdaq_stocks (28, -0.43R a trade), S7 etfs_1h (28, -1.02R), S22 stocks_filings (27, -0.04R).
- **Forward test:**
  - X1701: 4 trades, +0.28R.
  - The lab files (X2501, X2601, X3301): 0 trades.
  - This is progress, not evidence.
- **Wide forward test** (09:55): 13,926 trades. TESTING 2090, STILL IN 1, DROPPED 87 (up from 74), KEPT 0.
  - The one STILL IN is S25 nasdaq_stocks order_flow+discount: 31 trades, +0.043R a trade, far too few to judge. It is not a candidate.
- **Short-term daily trial** (10 Dec 12:03): every cell is TESTING. N3 has 3 closed trades; E21a has 15 open. The first checkpoint is at 100.
- **Strategy library A-S** (10 Dec 23:51): 67 trades. 17 tests are TESTING, 0 DROPPED, 0 KEPT.
- **Your ICT model, live test:** 4 cells, all TESTING, data to 9 Dec.
- **+R leaderboard** (built locally from the scoreboard and lab files only, since the site was down): 45 of 114 strategies have trades, -199.6R over 1865 trades in total.
  - That build used the 10 Dec scoreboard. The leader was S19 stocks: +34.7R over 1181 trades, from only 11 signal days. It is DROPPED.
  - Every other +R entry was under 30 trades: luck until judged. S19 etfs was second then, and has since been dropped.

### Refinement round 37 (X3701)

- **Idea:** weekly cross-sectional reversal across world indices (Jegadeesh 1990; Lehmann 1990; Richards 1997). This mechanism is new here: earlier rules bought a market after its own fall, or ranked markets monthly.
  - The rule: at each week-end, hold the 3 of 19 index CFDs with the worst 5-session return.
  - Long only, 3 ATR stop, sold at the open after the first week-end the market leaves the bottom 3.
  - Menu: trend and down flags (4 variants).
  - Registered and committed before any run (e852a3f).
- **Result** (development data, walk-forward, 2010-01 to 2023-12):
  - **1097 trades, -0.015R net** (+0.007R before costs), 53.1% won.
  - The 95% interval is -0.058 to +0.030, which includes 0.
  - It sits at the **11th percentile of random entries**.
  - Over the whole history (in-sample) it looked slightly positive: +0.045 to +0.049R over 1915-4425 trades. That's no better than holding random indices for the same time, so it's the equity premium.
- **Verdict:** not a finalist. No locked look. Nothing joins virtual trading, because the walk-forward net R is negative. X3701 was cell 116. Don't re-run it.
- **Library adjustment round:** not due (Saturdays only).

- **Tests:** the full suite (`pytest tests`) ran over 20 minutes and was stopped before it finished. The tests for the changed code passed: 45 of 45 in the cot / pead / search / seasonal / wideboard / xs_reversal files, including the 5 new no-look-ahead tests for X3901.

### Ranked list (test ladder, rebuilt tonight; BEST_STRATEGIES.md)

- **CONSISTENT:** X2501, ETF-TREND, E24, N4, C2, B1. Unchanged.

| Rank | Strategy | Worst lower 95% bound |
|---|---|---|
| 1 | B3 | +0.137R |
| 2 | N4 | +0.118R |
| 3 | ETF-TREND | +0.098R |
| 4 | E24 | +0.039R |
| 5 | C2 | +0.032R |
| 6 | B1 | +0.025R |
| 7 | X2501 | +0.022R |
| 8 | C3 | +0.018R |
| 9 | TREND | -0.173R |

- E24 and C2 have made only about +0.002R a trade since 2010.
- X2501's result depends on 2025 and on T-bill ETFs.
- **Nothing is proven.** For every strategy the answer is still **"no trade"**.

## 2026-12-12 (Sat, 00:30 UK run), covering Fri 11 Dec

- **Virtual trades, 11 Dec:**
  - The live scanner logged 64 plans and all 64 are settled. 14 filled, and those 14 made **-3.78R** (3 won). That's one day: far too few to judge.
  - Filled trades (R after costs):
    - S26 DIA short, base and bias versions: +1.35R each (half at T1, the rest at the New York close).
    - S25 GLD long base: +0.27R (closed at the time limit).
    - DIA longs stopped out: S24 base -1.02, S41 base -1.02, S26 base -1.02, S25 base -1.03.
    - S26 IWM long base: -1.04 (stop).
    - S32 market-entry shorts, all stopped: EWU base -0.26 and -0.52, BNO base and bias -0.21 each, USO base and bias -0.21 each.
  - The S32 losses are below 1R because the next open filled close to the stop, and R is measured against the planned risk. That is how the rule is defined.
  - The other 50 plans never reached their limits.
- **Since 23 Nov, all live-scanner virtual trades** (site summary): 1653 trades, 40.7% won, **-0.22R a trade, -364.4R in total**.
- **Plumbing:**
  - Every one of the 62 setups the scanner finds for 11 Dec (re-run tonight) is in the journal once, with the same market, side, entry and stop.
  - 2 more plans were logged during the day (S32 EWU 15:00 and S43 BNO 19:15) but don't show in tonight's re-scan, probably because Yahoo revised the bars. They were logged in real time, so they count.
  - The settled levels check out:
    - Limit fills happened at the entry.
    - DIA S26 short: half at T1 (1R), the rest at 490.18 at the close, gross +1.40R, net +1.35R.
    - Stops were hit at the stop price.
  - scan.yml ran 37 times on 11 Dec. All 37 succeeded with 0 paper failures. Together they logged the 64 plans, and the 21:14 run settled the last 7.
  - emails.yml ran 14 times, all successful.
  - The journal (Aiven) was reachable from this Mac tonight.
- **Data problem:** book.yml's 23:15 UTC run for 11 Dec hadn't started by 00:30 UTC. GitHub delayed it again.
  - So the scoreboard, wide test, short trial and ICT test below are from the late 10-Dec run (built 11 Dec 12:41-12:50 UTC, about 12 hours old).
- **Scoreboard** (109 cells): KEPT 0, STILL IN 0, TESTING 98, DROPPED 11. No status changed since last night.
  - Next to reach 30 trades: S24 nasdaq_stocks (28), S7 etfs_1h (28), S22 stocks_filings (27), S33 stocks (27).
- **Forward test:**
  - X1701: 4 trades, +0.28R.
  - The lab files (X2501 x2, X2601, X3301): 0 trades.
  - This is progress, not evidence.
- **Wide forward test:** 13,930 trades. TESTING 2090, STILL IN 1, DROPPED 87, KEPT 0.
  - The one STILL IN is S25 nasdaq_stocks order_flow+discount: 31 trades, +0.043R a trade. Far too few to judge; not a candidate.
- **Short-term daily trial:** every cell is TESTING, and the first checkpoint is at 100 for each.
  - Closed trades: N3 3, E21a 2 (13 open), E20 0 (1 open), the rest 0.
- **Strategy library A-S** (built 11 Dec 23:48): 85 trades over 139 tests. TESTING 28, DROPPED 0, KEPT 0.
  - The most trades on any one version is 15 (L, N100).
  - Tonight's Saturday library adjustment round was skipped: no version has been dropped or has 30 live trades, so there is nothing to learn from yet.
- **Your ICT model, live test:** 4 cells, all TESTING.
- **+R leaderboard** (site): 149 strategies, 62 with trades, **-405.1R over 2185 trades** in total.
  - Top 10 by total R:

    | # | Strategy | Trades | Total R |
    |---|---|---|---|
    | 1 | S21 stocks_filings | 13 | +4.44R |
    | 2 | S6 indices_1h | 9 | +3.32R |
    | 3 | S44 cfd_proxies | 2 | +2.87R |
    | 4 | live.S26.bias | 3 | +2.77R |
    | 5 | S40 cfd_proxies | 2 | +2.06R |
    | 6 | S28 cfd_proxies | 2 | +1.54R |
    | 7 | live.S44.base | 2 | +1.42R |
    | 8 | live.S44.bias | 2 | +1.42R |
    | 9 | S10 futures_1h | 11 | +1.34R |
    | 10 | S55 cfd_proxies | 3 | +1.28R |

  - Every one is under 30 trades: too few to judge, and luck until judged.

### Refinement round 38 (X3801)

- **Idea:** the commodity hedging-pressure premium (Keynes; Bessembinder 1992; de Roon, Nijman & Veld 2000; Basu & Miffre 2013). The mechanism and the data source are both new here.
  - The rule: each week, rank 17 commodity CFDs by the hedgers' short share in the latest public CFTC Commitments of Traders release. Long the top 4, short the bottom 4.
  - It fills at the open after the release day. Weeks delayed by government shutdowns are skipped.
  - 5 ATR stop. Out at the open after the first release that drops it.
  - Menu: long-only and trend-agreement flags (4 variants).
  - An entry count (no outcomes) showed about 434 entries from 2010 to 2023. "4 a side" was fixed from that count and the papers before any result.
  - Registered and committed before the run (74eab10). Brent was left out because the CFTC report has no ICE Brent series.
- **Result** (development data only, bars before 2024):
  - **The walk-forward sat out every fold: 0 out-of-sample trades.** No variant's earlier record ever had a positive lower bound.
  - In-sample whole history (2000-2023; not usable for picking): all trades 720, **-0.089R net** (+0.022R before costs). Long side 288 trades, +0.184R. Shorts lose.
- **Verdict:** no record, not a finalist, no locked look, not virtual-traded. X3801 is cell 117 in the search (strict level 0.99957). Don't re-run it.
  - The in-sample long side is a hypothesis at most. Picking it now would be choosing after seeing results.
  - Commodities have now failed three mechanisms here: trend (B4), momentum (X2101) and hedging pressure (X3801).

- **Tests:** the full suite (`pytest tests`) ran over 20 minutes and was stopped before it finished. The tests for the changed code passed: 45 of 45 in the cot / pead / search / seasonal / wideboard / xs_reversal files, including the 5 new no-look-ahead tests for X3901.

### Ranked list (test ladder, rebuilt tonight; BEST_STRATEGIES.md)

- **CONSISTENT:** X2501, ETF-TREND, E24, N4, C2, B1. Unchanged.

| Rank | Strategy | Worst lower 95% bound |
|---|---|---|
| 1 | B3 | +0.137R |
| 2 | N4 | +0.118R |
| 3 | ETF-TREND | +0.098R |
| 4 | E24 | +0.039R |
| 5 | C2 | +0.032R |
| 6 | B1 | +0.025R |
| 7 | X2501 | +0.022R |
| 8 | C3 | +0.018R |
| 9 | TREND | -0.173R |

- E24 and C2 have made only about +0.002R a trade since 2010.
- X2501's result depends on 2025 and on T-bill ETFs.
- **Nothing is proven.** For every strategy the answer is still **"no trade"**.

## 2026-12-13 (Sun, 00:30 UK run, finished early morning): weekend, no new market day

- **Virtual trades:** none tonight. Friday 11 Dec was covered in last night's entry, and the markets were shut on Saturday. The plumbing check was skipped because there was no new session to check.
- **Data:** the nightly book job for 11 Dec and Saturday's walk-forward have now run (scoreboard built 13 Dec 03:24 UTC). The website's +R leaderboard still showed 11 Dec numbers, because the site hadn't been redeployed. Tonight's deploy refreshes it.
- **Scoreboard** (109 cells): KEPT 0, STILL IN 0, TESTING 98, DROPPED 11. No status changed.
  - Next to reach 30 trades: S24 nasdaq_stocks (28), S7 etfs_1h (28), S22 stocks_filings (27), S33 stocks (27).
- **Forward test:**
  - X1701: 4 trades, +0.28R.
  - The lab files (X2501 x2, X2601, X3301): 0 trades.
  - This is progress, not evidence.
- **Wide forward test** (built 13 Dec 03:29): 14,800 trades. TESTING 2085, STILL IN 0, DROPPED 93 (6 more than last night), KEPT 0.
  - The one variant that had been STILL IN, S25 nasdaq_stocks order_flow+discount, is no longer STILL IN.
- **Short-term daily trial:** every cell is TESTING, and the first checkpoint is at 100 for each.
  - Closed trades: E21a 15, N3 3, C2 1, the rest 0.
- **Strategy library A-S:** 85 trades. TESTING 28, DROPPED 0, KEPT 0.
  - Tonight's Saturday adjustment round was skipped: no version has been dropped or has 30 live trades.
- **+R leaderboard** (site, data from 11 Dec): -405.1R over 2185 trades. The leaders are unchanged from last night (S21 stocks_filings 13 trades +4.44R, S6 indices_1h 9 trades +3.32R, ...).
  - Every one is under 30 trades: too few to judge, and luck until judged.

### Refinement round 39 (X3901)

- **Idea:** post-earnings-announcement drift, held for about a quarter.
  - Sources: Ball and Brown 1968; Bernard and Thomas 1989; Chan, Jegadeesh and Lakonishok 1996; Brandt et al. 2008 (the earnings-announcement return).
  - It was tested here before only as library strategy E: an intraday trigger with a 5-day hold, which had too few trades (88).
  - The rule:
    - The reaction session is the first close after the report's public time.
    - If that session closed 1+ ATR above the close before, buy at the next open (day +2).
    - 5 ATR stop. Sell at the open 60 sessions after the fill. One position per stock at a time.
    - Long only, as Invest shares, on today's Nasdaq-100 members. Earnings dates and surprises come from Yahoo.
  - Menu: two filters, "beat" (EPS above the estimate) and "market_trend" (SPY above its 200-day average), each on or off: 4 variants.
  - An entry count (no outcomes) showed about 1440 entries from 2010 to 2023. The thresholds were fixed from the papers before any result.
  - Registered and committed before the run (8cbe9f5).
- **Result** (development data only, bars before 2024):
  - Walk-forward, 2010-01 to 2023-09: **1234 trades, +0.268R net** (+0.294R before costs), 61% won.
  - 95% interval +0.20 to +0.34R. The strict interval (+0.14 to +0.39R) is above 0.
  - **But it is only at the 20th percentile of random entries** held for the same lengths in the same stocks. Most random holds of today's Nasdaq-100 members did better.
  - In-sample (whole history, not usable for picking): every variant made about +0.26 to +0.28R. Requiring an EPS beat added almost nothing.
  - So the profit comes from holding stocks that are in today's index (survivorship) through a bull market, not from the earnings signal. That is the same pattern as X2701 (round 27).
- **Verdict:** not a finalist, and no locked look. X3901 is cell 118 in the search (strict level 0.99958). Don't re-run it.
- **Not added to virtual trading.** By the letter of the lab rule (100+ walk-forward trades, positive net R), this cell qualifies. I held it back for two reasons:
  - It is worse than random holds. X2701 was held back for the same reason.
  - The nightly cloud job has no earnings feed, because the earnings cache is local to this Mac. It would log no trades.
  - Flagged for your call: adding it would need a new forward file plus an earnings-data step in book.yml.

- **Tests:** the full suite (`pytest tests`) ran over 20 minutes and was stopped before it finished. The tests for the changed code passed: 45 of 45 in the cot / pead / search / seasonal / wideboard / xs_reversal files, including the 5 new no-look-ahead tests for X3901.

### Ranked list (test ladder, rebuilt tonight; BEST_STRATEGIES.md)

- **CONSISTENT:** X2501, ETF-TREND, E24, N4, C2, B1. Unchanged.

| Rank | Strategy | Worst lower 95% bound |
|---|---|---|
| 1 | B3 | +0.137R |
| 2 | N4 | +0.118R |
| 3 | ETF-TREND | +0.098R |
| 4 | E24 | +0.039R |
| 5 | C2 | +0.032R |
| 6 | B1 | +0.025R |
| 7 | X2501 | +0.022R |
| 8 | C3 | +0.018R |
| 9 | TREND | -0.173R |

- E24 and C2 have made only about +0.002R a trade since 2010.
- X2501's result depends on 2025 and on T-bill ETFs.
- **Nothing is proven.** For every strategy the answer is still **"no trade"**.

## 2026-12-14 (Mon, 00:30 UK run for Sunday 13 Dec): weekend, no new market day

- **Virtual trades:** none tonight. The markets were shut on Saturday and Sunday, so the plumbing check was skipped.
- **Data:** unchanged since last night. The scoreboard was built 13 Dec 03:24 UTC; the nightly book job doesn't run on Sundays.
- **Scoreboard** (109 cells): KEPT 0, STILL IN 0, TESTING 98, DROPPED 11. No status changed.
  - Next to reach 30 trades: S24 nasdaq_stocks (28), S7 etfs_1h (28), S22 stocks_filings (27), S33 stocks (27).
- **Forward test:**
  - X1701: 4 trades, +0.28R.
  - The lab files: 0 trades.
  - This is progress, not evidence.
- **Wide forward test** (built 13 Dec 03:29): 14,800 trades. TESTING 2085, STILL IN 0, DROPPED 93, KEPT 0.
- **Short-term daily trial** (built 13 Dec 03:36): all 10 cells are TESTING, and the first checkpoint is at 100 for each.
- **Strategy library A-S** (built 11 Dec): 85 trades. TESTING 28, DROPPED 0, KEPT 0.
- **+R leaderboard:** not re-read tonight because no new data has arrived since last night's entry. Every leader is under 30 trades: luck until judged.

### Refinement round 40 (X4001)

- **Idea:** the US lead across world markets.
  - Sources: Rapach, Strauss and Zhou 2013 (J Finance: lagged US monthly returns predict other countries' index returns); Hong, Torous and Valkanov 2007 (slow information diffusion).
  - This mechanism is new here. Earlier rules timed or ranked each market on its own past (TREND, X203/X401, B3, X3401, X3701).
  - The rule:
    - At each month-end, if the S&P 500 rose over the month, buy 12 non-US index CFDs at their next open.
    - 5 ATR stop. Sell at the open after the first month with a down S&P 500.
    - Long only.
  - Menu: two flags, "lag" (the index trailed the S&P 500 that month) and "trend" (the index is above its 210-day average), each on or off: 4 variants.
  - Three indices were left out before any result because their Yahoo opens are back-filled previous closes: ^FTSE (all of them), ^AXJO (58%), ^BVSP (23%). A back-filled open would fill at a price set before the US signal.
  - Registered and committed before the run (dd8b3df).
- **Result** (development data only, bars before 2024):
  - **Walk-forward: 48 trades, all in 2010, -0.229R net** (-0.143R before costs), 37.5% won. The 95% interval is -0.47 to +0.09.
  - After 2010 it sat out every year: in no fold did any variant's earlier record have a positive lower bound. It sat out at the end too.
  - It is at the 26th percentile of random entries.
  - In-sample (whole history, not usable for picking): +0.08 to +0.11R net over 287-984 trades per variant. That is the equity premium of holding indices, and it never cleared the walk-forward's bar.
- **Verdict:** no usable record, not a finalist, no locked look, not virtual-traded. X4001 is cell 119 in the search (strict level 0.99958). Don't re-run it.
- **Tests:** 2 new no-look-ahead tests pass (`tests/test_us_lead_month.py`), along with the round 37 tests. Only the new rule was added to the code.

### Ranked list (test ladder, rebuilt tonight; BEST_STRATEGIES.md)

- **CONSISTENT:** X2501, ETF-TREND, E24, N4, C2, B1. Unchanged.

| Rank | Strategy | Worst lower 95% bound |
|---|---|---|
| 1 | B3 | +0.137R |
| 2 | N4 | +0.118R |
| 3 | ETF-TREND | +0.098R |
| 4 | E24 | +0.039R |
| 5 | C2 | +0.032R |
| 6 | B1 | +0.025R |
| 7 | X2501 | +0.022R |
| 8 | C3 | +0.018R |
| 9 | TREND | -0.173R |

- E24 and C2 have made only about +0.002R a trade since 2010.
- X2501's result depends on 2025 and on T-bill ETFs.
- **Nothing is proven.** For every strategy the answer is still **"no trade"**.

## 2026-12-15 (Tue, UK early-morning run for Mon 14 Dec)

- **Virtual trades (Mon 14 Dec, live scanner, source `paper`):** 93 setups were logged and all are settled. 28 filled, 65 didn't fill.
  - The 28 filled trades made **-13.52R** after costs (-9.39R before costs; costs 4.13R). Longs: 21 trades, -17.81R. Shorts: 7 trades, +4.29R.
  - S34 (range mean reversion, every signal) caused most of the loss: 13 longs on GLD, IWM, PALL, PPLT and SPY, -12.31R. Most were stopped out.
  - Other losers: S24.base on BNO and CORN (2 trades) -1.44R; S43.base BNO -1.15R; S25.base BNO -1.09R; S42.base UNG short -1.05R; S40.base and S41.base CORN -0.33R each (time exits); X702.base BNO -0.21R (T1, then the stop).
  - Winners: S32.bias +1.81R (PPLT short to T2, then a PALL stop); S32.base +0.86R over 3 trades; S26.base and S26.bias EWG short +0.86R each (time exit).
  - One day's trades are far too few to judge.
- **Plumbing check:**
  - A re-scan of Monday's session found 90 setups, and every one is in the journal once, with the same side, entry and stop.
  - The journal has 3 more: S32.base CORN, and S32.base and S32.bias PALL. They were logged live, but Yahoo's revised bars no longer show them. That is a known Yahoo revision, not a fault.
  - The settlements match their levels: limit and market fills, gap fills at the open (the S32 CORN long opened below its stop, so it went in and out at the same price, gross 0R), half off at T1, stop first, flat by the close, cost subtracted.
  - The cost is large on cheap ETFs with tight stops: 0.94R on that S32 CORN trade, and 0.15-0.19R on PPLT and PALL.
  - Live scan (scan.yml) ran every ~20 minutes from 10:13 to 21:16 UTC, all successful, with no failures in the paper step. The emails job ran about every 75 minutes, all successful.
- **Data:**
  - Monday's nightly book job started late: it was dispatched at 01:37 UTC and finished about 02:33. The scoreboard was built at 02:16 UTC, so it is current.
  - The library forward test (Mac) is still from 11 Dec. Tonight's job was still refreshing bars when this entry was written, and some Alpaca requests failed with ConnectionError.
  - The Mac reached the online journal tonight. One connection failed and the retry worked.
- **Scoreboard** (109 cells): KEPT 0, STILL IN 0, TESTING 96, DROPPED 13.
  - **Changed today:** S7 etfs_1h was **DROPPED** at its 30th trade (31 trades, -27.65R, 9 signal days). S24 nasdaq_stocks was **DROPPED** at its 30th trade (30 trades, -13.83R, 12 signal days).
  - Next to reach 30 trades: S22 stocks_filings (27), S33 stocks (27), S9 etfs_1h (27).
- **Forward test:**
  - X1701: 5 trades, +1.62R.
  - The lab files (r25, r26, r33): 0 trades.
  - This is progress, not evidence.
- **Wide forward test** (built 15 Dec 02:22): 15,602 trades over 776 variants. TESTING 2078, STILL IN 2, DROPPED 98, KEPT 0.
  - The 2 STILL IN are S6 indices_1h base and base|wide: 32 trades each, about +0.25R so far, over 9 signal days. That is progress, not evidence. Nothing is a candidate.
- **Short-term daily trial** (built 15 Dec 02:30): all 10 cells are TESTING, and every first checkpoint is at 100.
  - Closed trades so far: E21a 15, N3 3, E20 1, C2 1, and the others 0.
- **Strategy library A-S** (built 11 Dec, stale): 85 trades. TESTING 28, DROPPED 0, KEPT 0.
- **+R leaderboard** (built locally from tonight's files; the live-scanner `live.*` source was left out because its summary call failed here):
  - The 140 strategies total -513.13R over 2331 trades.
  - Top by total R: Day-trade insider buy (13 trades, +4.44R); Opening-range breakout (9, +3.32R); ICT order block NY killzone 15m (2, +2.87R); Email check v2 (13, +2.16R); ICT Silver Bullet 15m (2, +2.06R); X1701 (5, +1.62R).
  - Every leader is under 30 trades: too few to judge, and luck until judged.

### Refinement round 41 (X4101)

- **Idea:** the FOMC-cycle equity premium.
  - Source: Cieslak, Morse and Vissing-Jorgensen 2019 (J Finance 74(5)). Since 1994 the US equity premium has been earned in even weeks (0, 2, 4, 6) of the Fed's meeting cycle, and the paper finds the same abroad.
  - This mechanism is new here. Earlier FOMC tests covered only the pre-FOMC day (L32) and the 15-minute statement reaction (M74).
  - The rule:
    - Hold 16 index CFDs (the 4 US cash indices and the 12 international ones with real opens) over each even-week window, counted on the S&P 500's trading days from each scheduled decision.
    - Buy at the open of the first day; sell at the open after the window. 3 ATR stop. Long only.
  - Menu: two flags, "week0" (the announcement week only) and "trend" (above the 200-day average), each on or off: 4 variants.
  - Scheduled decision dates for 1994-2015 were parsed from federalreserve.gov's historical pages (unscheduled meetings and calls left out). They match the existing 2016+ file exactly.
  - Registered and committed before the run (bac7b08).
- **Result** (development data only, bars before 2024):
  - **Walk-forward, 2010-2021: 1080 trades, -0.017R net** (+0.004R before costs), 53% won. The 95% interval is -0.12 to +0.08.
  - **It is only at the 3rd percentile of random entries** held for the same lengths. It sat out from 2022 on, because no variant's earlier record had a positive lower bound.
  - In-sample (whole history, not usable for picking): +0.02 to +0.06R net per trade, over 2101 to 9942 trades per variant. The best was week0+trend at +0.062R over 2101 trades. That is about the size of the equity premium itself, and the timing beat nothing out-of-sample.
- **Verdict:** no edge out-of-sample. Not a finalist, no locked look, and not virtual-traded (it fails the positive-net-R rule). X4101 is cell 120 in the search (strict level 0.99958). Don't re-run it.
- **Tests:** 3 new no-look-ahead tests (`tests/test_fomc_cycle.py`) pass, along with the other search-rule tests (52 in all). The full suite takes over 20 minutes and was not run.

### Ranked list (test ladder, rebuilt tonight; BEST_STRATEGIES.md)

- **CONSISTENT:** X2501, ETF-TREND, E24, N4, C2, B1. Unchanged.

| Rank | Strategy | Worst lower 95% bound |
|---|---|---|
| 1 | B3 | +0.137R |
| 2 | N4 | +0.118R |
| 3 | ETF-TREND | +0.098R |
| 4 | E24 | +0.039R |
| 5 | C2 | +0.032R |
| 6 | B1 | +0.025R |
| 7 | X2501 | +0.022R |
| 8 | C3 | +0.018R |
| 9 | TREND | -0.173R |

- E24 and C2 have made only about +0.002R a trade since 2010.
- X2501's result depends on 2025 and on T-bill ETFs.
- **Nothing is proven.** For every strategy the answer is still **"no trade"**.

## 2026-12-16 (Wed, UK early-morning run for Tue 15 Dec)

- **Virtual trades (Tue 15 Dec, live scanner, source `paper`):** 19 setups were logged and all are settled. 6 filled and 13 didn't fill (most expired before their limit was reached).
  - The 6 filled trades made **+3.23R** after costs (+3.76R before costs; costs 0.53R). Shorts: 4 trades, +5.20R. Longs: 2 trades, -1.97R.
  - Winners: IWM shorts from one signal (18:30 UTC). S26.base and S26.bias made +1.33R each, and S25.base and S25.bias made +1.27R each. Each took half at T1 and closed the rest at the New York close.
  - Losers: S34 USO long -1.21R (stopped out) and S32.base CPER long -0.76R (filled below its limit on a gap, then stopped out).
  - Those 4 IWM trades are one bet: one signal, logged under 4 setup ids. One day's trades are far too few to judge.
- **Plumbing check:**
  - A re-scan of Tuesday's session found 19 setups. Every one is in the journal exactly once (same card key, entry and stop), and the journal has no extras.
  - One small difference: on the S34 USO long, the journal has entry 127.77 and stop 127.29, and the re-scan has 127.80 and 127.32. S34 enters at the next open, so this looks like Yahoo revising its bars. It is not a fault.
  - The settlements match their levels: a market fill and a limit fill, a gap fill better than the limit (CPER), half off at T1, stop first, flat by the close, cost subtracted.
  - The live scan (scan.yml) ran 38 times between 10:47 and 21:16 UTC, all successful. Its paper step logged 19 and settled 19, with no failures. The emails job ran 12 times, all successful.
- **Data:**
  - Tonight's nightly book job had not run yet when this entry was written (the last book.yml run was dispatched at 16:45 UTC on 15 Dec).
  - The scoreboard, the forward test and the wide test were built 15 Dec at 17:25-17:29 UTC, less than 30 hours ago. They don't include Tuesday's session yet.
  - The strategy library forward test was built 15 Dec at 11:25 UTC.
- **Scoreboard** (109 cells): KEPT 0, STILL IN 0, TESTING 94, DROPPED 15.
  - **Changed since the last entry:** S31 stocks was **DROPPED** at its 30th trade (now 36 trades, -32.07R, 11 signal days). S22 stocks_filings was **DROPPED** at its 30th trade (now 32 trades, -2.09R, 9 signal days). Both crossed 30 with Monday's trades.
  - Next to reach 30 trades: S33 stocks (27), S9 etfs_1h (27), S56 nasdaq_stocks (20).
- **Forward test:**
  - X1701: 6 trades, +1.99R.
  - The lab files (r25, r26, r33): still 0 trades.
  - This is progress, not evidence.
- **Wide forward test** (built 15 Dec 17:29): 16,650 trades over 776 variants. TESTING 2073, STILL IN 4, DROPPED 101, KEPT 0.
  - The 4 STILL IN are all S6 indices_1h (opening-range breakout): base and base|wide have 35 trades each (+7.64R and +7.79R). vix_below_25 and vix_below_25|wide have 31 each (+8.22R and +9.26R).
  - All four come from 9-10 signal days and largely overlap. That is progress, not evidence. Nothing is a candidate.
- **Short-term daily trial** (built 15 Dec 17:35): all 10 cells are TESTING, and every first checkpoint is at 100.
  - Closed trades: E21a 15, N3 3, E20 1, C2 1, and the others 0.
- **Strategy library A-S** (built 15 Dec 11:25): 95 trades. TESTING 30, DROPPED 0, KEPT 0.
- **+R leaderboard** (site, from the 15 Dec 17:25 scoreboard plus the journal):
  - The 155 strategies (73 with trades) total -639.55R over 2544 trades.
  - Top by total R:
    - live.S26.bias: 5 trades, +4.97R.
    - Day-trade insider buy S21: 14 trades, +4.59R.
    - Opening-range breakout S6 indices_1h: 9 trades, +3.32R.
    - live.S26.base: 7 trades, +2.90R.
    - ICT order block, NY killzone: 2 trades, +2.87R.
    - U17 + SMT: 19 trades, +2.73R.
    - Email check v2: 13 trades, +2.16R.
    - ICT Silver Bullet: 2 trades, +2.06R.
    - X1701: 6 trades, +1.99R.
    - ICT sweep + BOS + IFVG 1h: 2 trades, +1.54R.
  - Every leader is under 30 trades: too few to judge, and luck until judged.

### Refinement round 42 (X4201)

- **Idea:** "Striking oil".
  - Source: Driesprong, Jacobsen and Maat 2008 (J Financial Economics 89(2)). A rise in the oil price predicts lower stock returns the following month, in the US and most developed markets, because investors under-react to oil news.
  - This mechanism is new here. It is the first rule to use crude as a signal rather than as a traded market.
  - The rule:
    - Use the same 16 index CFDs as round 41.
    - At each month-end: if CL=F fell over the month, go long each index for the next month. If it rose, go short.
    - Entry at the next open. Exit at the close of the second-to-last session before the next month-end. 5 ATR stop.
  - Menu: two flags, "long only" and "trend" (on the trade's side of the 200-day average), each on or off: 4 variants.
  - Registered and committed before the run (6cedcdc), with 3 no-look-ahead tests (`tests/test_oil_month.py`).
- **Result** (development data only, bars before 2024):
  - **No walk-forward record.** It sat out every fold from 2010 to 2023, because no variant's earlier record ever had a positive lower bound.
  - In-sample (whole history, not usable for picking):
    - Both sides: 4089 trades, -0.033R net (+0.014R before costs).
    - Long only: 1800 trades, +0.032R.
    - Long + trend: 1003 trades, +0.039R.
  - The shorts after oil rises lose: about -0.08R net and -0.03R before costs, derived from those totals. So oil's last month did not predict the next month here. What the long side earns is about the size of the equity premium.
- **Verdict:** no edge. Not a finalist, no locked look, and not virtual-traded (it has no walk-forward record). X4201 is cell 121 in the search (strict level 0.99959). Don't re-run it.
- **Not done tonight:** the library adjustment round (it runs on Saturdays only).
- **Tests:** pytest after the change: 807 passed, 3 skipped (5 min 45 s), including the 3 new `tests/test_oil_month.py` tests.

### Ranked list (test ladder, rebuilt tonight; BEST_STRATEGIES.md)

- **CONSISTENT:** X2501, ETF-TREND, E24, N4, C2, B1. Unchanged.

| Rank | Strategy | Worst lower 95% bound |
|---|---|---|
| 1 | B3 | +0.137R |
| 2 | N4 | +0.118R |
| 3 | ETF-TREND | +0.098R |
| 4 | E24 | +0.039R |
| 5 | C2 | +0.032R |
| 6 | B1 | +0.025R |
| 7 | X2501 | +0.022R |
| 8 | C3 | +0.018R |
| 9 | TREND | -0.173R |

- E24 and C2 have made only about +0.002R a trade since 2010.
- X2501's result depends on 2025 and on T-bill ETFs.
- **Nothing is proven.** For every strategy the answer is still **"no trade"**.

## 2026-12-17 (Thu, UK early-morning run for Wed 16 Dec)

- **Virtual trades (Wed 16 Dec, live scanner, source `paper`):** 48 setups were logged and all are settled. 10 filled and 38 didn't fill.
  - The 10 filled trades made **-5.76R** after costs (-4.60R before costs; costs 1.16R). Longs: 6 trades, -3.84R. Shorts: 4 trades, -1.92R.
  - S34 CPER longs (3 signals): +0.77R (half at T1, rest at T2), -1.34R and -1.27R (both stopped out).
  - S42.base and S42.bias UNG long: -1.07R each (stopped out). One signal, logged under 2 setup ids.
  - S26.base and S26.bias CPER short: -0.81R each (flat at the New York close). One signal, 2 setup ids.
  - S34 QQQ shorts: -0.03R and -0.27R (flat at the close). S26.base DIA long: +0.14R (flat at the close).
  - One day's trades are far too few to judge.
- **Plumbing check:**
  - A re-scan of Wednesday's session found 47 setups. All 47 are in the journal exactly once. The journal has one extra: an S26 UNG short (16:30 UTC) that the re-scan no longer finds. This looks like Yahoo revising its bars after the session, not a fault.
  - One S34 CPER long has entry 31.385 in the journal and 31.42 in the re-scan. S34 enters at the next open, and its fill was 31.42, so this is also a bar revision.
  - The settlements match their levels: market and limit fills, half off at T1, stop first, flat by the close, cost subtracted.
  - The live scan (scan.yml) ran 40 times on 16 Dec, all successful. The emails job ran 16 times, all successful.
  - **Fixed tonight:** 4 hourly scan runs logged "picks failed: JSONDecodeError".
    - Cause: the 8 virtual picks taken on 14 Dec (Turnaround Tuesday N3 cards) stored the whole card. The journal cuts stored cards at 4,000 characters, so they no longer parsed, and the settler stopped there every hour.
    - Fix (`quantscreen/journal/picks.py`):
      - It now reads the card's key and strategy from the cut text.
      - New picks store a compact card.
      - EU50 / DE40 / UK100 / JP225 picks now link to the short-term trial's trade, which is stored under the cash index ticker (^STOXX50E and so on). Before, they could never link and would always expire.
    - 3 new tests in `tests/test_picks.py`. No strategy, setup file, pre-registration or cost was changed.
    - The 8 picks are still pending. The forward tests have no N3 trade for 14 Dec, so they will expire on 18 Dec unless one appears ("condition not met, no trade").
- **Data:**
  - The nightly book job last ran at 10:11 UTC on 16 Dec. Its 23:15 UTC run for 16 Dec had not appeared by 00:30 UTC.
  - The scoreboard, forward and wide tests were built 16 Dec 10:52-10:57 UTC, so less than 30 hours old. They include Tuesday but not Wednesday.
  - The short-term trial was built 16 Dec 11:02. The strategy library was built 17 Dec 00:05.
- **Scoreboard** (109 cells): KEPT 0, STILL IN 0, TESTING 94, DROPPED 15. No status changes since the last entry.
  - Next to reach 30 trades: S9 etfs_1h (28 trades, -16.71R), S33 stocks (27), S56 nasdaq_stocks (22).
- **Forward test:** X1701 has 6 trades, +1.99R. The lab files (r25, r26, r33) still have 0 trades. This is progress, not evidence.
- **Wide forward test** (built 16 Dec 10:57): 17,146 trades over 782 variants. TESTING 2070, STILL IN 4, DROPPED 104 (3 more than last time), KEPT 0.
  - The same 4 S6 indices_1h variants are STILL IN: 31-35 trades each, from 9-10 signal days, and they largely overlap. Progress, not evidence. Nothing is a candidate.
- **Short-term daily trial:** all 10 cells are TESTING, and every first checkpoint is at 100. Closed trades: E21a 15, N3 3, E20 1, C2 1, and the others 0.
- **Strategy library A-S** (built 17 Dec 00:05): 186 trades. TESTING 31, DROPPED 1, KEPT 0.
  - **Changed:** K on N100 stocks (variant mult=1.0|nonews=False) was **DROPPED**. It has 33 trades from 6 signal days, -19.99R (-0.61R a trade, and -0.44R before costs).
- **+R leaderboard** (site, from the 16 Dec 10:52 scoreboard plus the journal):
  - The 156 strategies (74 with trades) total -648.43R over 2563 trades.
  - Top by total R:
    - S21 day-trade insider buy: 14 trades, +4.59R.
    - live.S26.bias: 6 trades, +4.16R.
    - S6 opening-range breakout indices_1h: 9 trades, +3.32R.
    - S44 ICT order block, NY killzone: 2 trades, +2.87R.
    - H1 U17 + SMT: 19 trades, +2.73R.
    - live.S26.base: 9 trades, +2.23R.
    - S10 email check v2: 13 trades, +2.16R.
    - S40 ICT Silver Bullet: 2 trades, +2.06R.
    - X1701: 6 trades, +1.99R.
    - S28 ICT sweep + BOS + IFVG 1h: 2 trades, +1.54R.
  - Every leader is under 30 trades: too few to judge, and luck until judged.

### Refinement round 43 (X4301)

- **Idea:** bonds lead stocks.
  - Source: Pitkäjärvi, Suominen and Vaittinen 2020 (J Financial Economics 136(1), "Cross-asset signals and time series momentum"). Past 12-month government bond returns predict next-month equity index returns with a positive sign.
  - This is a new signal here (bond returns as the predictor).
  - The rule:
    - Use the same 16 index CFDs as rounds 41-42.
    - At each month-end: if IEF (7-10 year Treasuries, dividend-adjusted) gained over the last 12 months, go long each index for the next month. If it lost, go short.
    - Entry at the next open. Exit at the close of the second-to-last session before the next month-end. 5 ATR stop.
  - Menu: two flags, "long" (long only) and "own" (the index's own 12-month return agrees with the side), each on or off: 4 variants.
  - Written before the run: this is the third monthly cross-signal on these indices, after X4001 and X4201 failed. If it fails too, the family is closed.
  - Registered and committed before the run (1a75d73), with 3 no-look-ahead tests (`tests/test_bond_lead_month.py`).
- **Result** (development data only, bars before 2024):
  - **Walk-forward:** 248 trades, all in 2010-2011, -0.10R net (-0.07R before costs). 95% interval -0.35 to +0.18. 0th percentile of random entries. From 2012 to 2023 it sat out every fold, because no variant's earlier record had a positive lower bound.
  - In-sample (whole history, not usable for picking):
    - Both sides: 3670 trades, -0.003R net (+0.041R before costs).
    - Long only: 2493 trades, +0.039R.
    - Long + own: 1600 trades, +0.032R.
    - Own: 1867 trades, +0.028R.
  - The shorts lose: about -0.09R net, derived from those totals. As with oil in round 42, what the long side earns is about the size of the equity premium. The bond signal adds nothing.
- **Verdict:** no edge. Not a finalist, no locked look, not virtual-traded. X4301 is cell 122 in the search (strict level 0.99959). Don't re-run it.
  - **The family "monthly cross-asset timing of index CFDs" is now closed** (X4001, X4201, X4301 all failed; X3301 is positive but not a finalist). Future rounds should try something else.
- **Not done tonight:** the library adjustment round (it runs on Saturdays only).
- **Tests:** pytest after tonight's changes: 813 passed, 3 skipped (3 min 4 s), including the 3 new picks tests and the 3 new `tests/test_bond_lead_month.py` tests.

### Ranked list (test ladder, rebuilt tonight; BEST_STRATEGIES.md)

- **CONSISTENT:** X2501, ETF-TREND, E24, N4, C2, B1. Unchanged.

| Rank | Strategy | Worst lower 95% bound |
|---|---|---|
| 1 | B3 | +0.137R |
| 2 | N4 | +0.118R |
| 3 | ETF-TREND | +0.098R |
| 4 | E24 | +0.039R |
| 5 | C2 | +0.032R |
| 6 | B1 | +0.025R |
| 7 | X2501 | +0.022R |
| 8 | C3 | +0.018R |
| 9 | TREND | -0.173R |

- E24 and C2 have made only about +0.002R a trade since 2010.
- X2501's result depends on 2025 and on T-bill ETFs.
- **Nothing is proven.** For every strategy the answer is still **"no trade"**.

## 2026-12-18 (Fri, UK early-morning run for Thu 17 Dec): stopped early, the Mac's network was failing

- **What failed.** The run started at 00:30 UK. Most network calls hung or failed until at least 09:24 UTC:
  - `git pull` / `git fetch`: "Resolving timed out" (DNS) twice. One pull at about 01:00 UTC worked; main had no new commits.
  - Online journal (Aiven): "can't reach" once, and a second query was stopped at its 10-minute limit.
  - Website `/api/book/paper` and `/healthz`: no answer (HTTP 000).
  - Yahoo: HTTP 429 (rate limited).
  - `python -m quantscreen.book ladder` was stopped at its 10-minute limit, so the ranked list was **not rebuilt** tonight. BEST_STRATEGIES.md is unchanged from 17 Dec.
- **Not done tonight (no guessing):**
  - Thursday's virtual trades and the plumbing re-scan. They are in the online journal and get checked in the next run.
  - The refinement round. It would need commits and a push that the network can't deliver.
  - Push and website deploy. This entry is committed locally and goes out with the next working push.
- **What could be read from the committed files** (built 17 Dec 03:49 UTC, about 29 hours old at 09:00 UTC; covers Wednesday, not Thursday):
  - **Scoreboard** (109 cells): KEPT 0, STILL IN 0, TESTING 94, DROPPED 15. No status changes.
    - Next to reach 30 trades: S9 etfs_1h (28 trades, -16.71R), S33 stocks (27, -12.04R), S56 nasdaq_stocks (24, -3.08R).
  - **Forward test:** X1701 has 6 trades, +1.99R. The lab files (r25, r26, r33) still have 0 trades. Progress, not evidence.
  - **Wide forward test:** 19,114 trades over 810 variants. TESTING 2059, STILL IN 4, DROPPED 115 (11 more than last time), KEPT 0.
    - STILL IN: the same 4 overlapping S6 indices_1h variants, with 31-39 trades from 9-11 signal days (base 39 trades, +5.35R; vix_below_25|wide 31 trades, +9.26R).
    - Progress, not evidence. Nothing is a candidate.
  - **Short-term daily trial** (17 Dec 03:58): all 10 cells TESTING, and every first checkpoint is at 100.
    - Closed trades: E21a 15 (-13.34R), N3 7 (-0.74R), E20 3 (-1.95R), E22 1, C2 1. The others have 0.
    - N3 now has trades, so the 8 pending N3 picks from 14 Dec may link to them. Check in the next run.
  - **Strategy library A-S** (17 Dec 00:05): 186 trades. TESTING 31, DROPPED 1, KEPT 0. Unchanged.
  - **GitHub:** the emails job ran 13 times from 17 Dec 10:49 UTC to 18 Dec 06:55 UTC, all successful. The scan job's list didn't load.
- **Ranked list:** not rebuilt (see above). The last build (17 Dec) had CONSISTENT = X2501, ETF-TREND, E24, N4, C2, B1.
- Nothing is proven. The answer stays "no trade".

## 2026-12-19 (Sat, UK early-morning run for Fri 18 Dec)

- **Network:** GitHub and the online journal worked. Yahoo answered 429 (rate limited) at first and recovered later in the run. The website was asleep at 02:00 UTC (no answer), so the paper summary and +R list came from the journal and the committed files.
- **Friday's virtual trades** (live scanner, journal source `paper`): 37 logged, 22 filled, **-3.11R as logged** (see the data problem below: about -13.0R on the revised bars).
  - WEAT longs hit T2: S25 base +1.22R, S43 base +1.18R, X702 base +1.08R. WEAT S34 shorts: +1.37R (T2) and -0.75R (stop).
  - CORN: 12 shorts (S24, S25, S26, S43, X702, X1603 and their base / bias copies) were filled and stopped on the same bar: -0.38 to -0.80R each as logged. CORN longs S24 base +0.13R, S26 base +0.04R, S34 short +0.02R (time exit).
  - DIA S32 base long -0.31R (stop). PPLT S26 base long -0.20R (time exit). The other 15 expired without a fill.
  - Thursday: 14 logged, 2 filled: S32 base long on SPY -0.44R and on QQQ -0.35R.
  - All of this is far too few trades to judge.
- **Plumbing check:**
  - GitHub on Friday: 14 emails runs and 45 scan runs, all successful.
  - The re-scan of Friday's session found 35 setups, and every one matches a logged plan.
    - The journal has 2 more (CORN S24 short without a variant, PPLT X1603). The live scan saw them; the revised bars don't recreate them.
    - A few levels differ slightly (CORN S43 short entry 16.7253 logged vs 16.7224 on the revised bars).
  - **Data problem, fixed:**
    - Yahoo revised CORN's 15m bars after the hourly settlement. The settler had seen a 17:30 UTC bar opening at 16.78, above the shorts' stops (16.7427), so it booked a fill and exit at that open: 0R gross, cost only.
    - The revised bars touch the entries at 17:15 and the stops at 17:30, which is about -1R gross each.
    - Re-settled in memory (journal not changed), Friday's 22 filled trades come to **-13.02R, not -3.11R**.
    - Since 10 Dec, 19 of 312 paper plans change on the revised bars (91 filled: **-15.9R logged vs -24.3R revised**). Almost all of the gap is Friday's CORN; 16 Dec moves +1.3R the other way.
    - **Fix:** live-scanner virtual trades (source `paper`) now settle only 2 hours after the session close, from the finished bars (`settle.PAPER_SETTLE_DELAY_S`, with a test). Other plans, including alerts you take, settle as before. A day's paper trades now settle at the next weekday's first run.
    - **Your call:** the journal still holds the old figures. A one-time re-settle of the paper plans from the last ~55 days (Yahoo keeps 60 days of 15m bars) would correct them. I haven't changed recorded results without your go-ahead.
- **Scoreboard** (built 19 Dec 02:44 UTC, current; 109 cells): KEPT 0, STILL IN 0, TESTING 94, DROPPED 15. No status changes.
  - Next to reach 30 trades: S9 etfs_1h (29 trades, -17.84R), S33 stocks (27, -12.04R), S56 nasdaq_stocks (27, -6.02R).
  - Forward test: X1701 6 trades, +1.99R. The lab files (r25, r26, r33) still have 0 trades. Progress, not evidence.
- **Wide forward test** (19 Dec 02:50): 21,057 trades over 821 variants. TESTING 2047, STILL IN 4, DROPPED 127 (12 more than at the last full read), KEPT 0.
  - STILL IN: the same 4 overlapping S6 indices_1h variants, 39-47 trades from 11-13 signal days (base 47 trades, +10.22R; vix_below_25|wide 39 trades, +14.22R).
  - Progress, not evidence. Nothing is a candidate.
- **Short-term daily trial** (19 Dec 02:59): all 10 cells TESTING, and every first checkpoint is at 100.
  - Closed trades: E21a 21 (-12.38R), B2 19 (+0.93R), E20 9 (-2.40R), N3 7 (-0.74R), E22 3 (-1.99R), C2 1 (-0.45R). The others have 0.
- **+R leaderboard** (journal-free build from the committed files; 2967 trades, -928.5R in all):
  - Leaders: S3 day-trade insider buy stocks_filings 16 trades +5.32R, S6 opening-range breakout indices_1h 9 trades +3.32R, U17 + SMT 23 trades +3.24R, email check v2 futures_1h 15 trades +3.15R.
  - All are under 30 trades: too few to judge, and luck until judged.
- **Strategy library A-S** (18 Dec 10:12): 218 trades. TESTING 30, DROPPED 2, KEPT 0.
  - New DROPPED: K no-news gap fade, stocks N100, mult=1.0|nonews=True: 37 trades, -0.77R a trade (-0.60R before costs).
  - **Saturday adjustment round: not written.** K loses before costs (-0.52 to -0.80R gross on every live variant). It has no development record on N100 (0 trades, RESULTS.md), so the cause isn't costs, and there is nothing in development data to base a tweak on. Tuning it on 7 live signal days would be fitting noise. No other version has 30 live trades.

### Refinement round 44 (X4401)

- **Idea:** the earnings-announcement premium. Stocks earn more in the days around their scheduled reports.
  - Sources: Beaver 1968; Frazzini and Lamont 2007; Barber, De George, Lehavy and Trueman 2013 (JFE).
  - New mechanism here: earlier rules traded the drift after a report (X3901, library E), not the run-up into it.
  - The rule:
    - Predict each report date as the same report a year earlier + 364 days, so the entry never uses the actual date.
    - Buy at the open after the close 5 sessions before the predicted date, if no newer report is out yet.
    - 5 ATR stop. Sell at the open after the reaction session of the actual report, or after 15 sessions.
    - Long only, today's Nasdaq-100 members, as Invest shares.
  - Menu: two flags, "beat_last" (the latest report beat its estimate) and "market_trend", each on or off: 4 variants.
  - Registered and committed before the run (4a16d43), with 3 no-look-ahead tests (`tests/test_earn_premium.py`).
- **Development result** (bars before 2024):
  - **Walk-forward 2010-2023: 4103 trades, +0.068R net** (+0.096R before costs), 55% won. 95% interval +0.046 to +0.089R; the strict interval (+0.031 to +0.104R) is above 0.
  - **100th percentile of random entries** (random holds of the same lengths in the same stocks).
  - **FINALIST.** This is cell 123 in the search (strict level 0.99959). The pick at the end is the base variant.
  - Survivorship check (point-in-time Nasdaq-100 members 2010-2023, base variant): **PASS**, 2743 trades on 79 stocks, +0.067R, 95% interval +0.041 to +0.094R.
    - Caveat: the earnings history covers only today's 101 members, so this check mostly removes trades from before a stock joined. It can't add delisted names (57 members had no Yahoo history).
  - In the year split, 2018 and 2022 were negative.
- **One look at the locked years** (2024-01-01 to 2026-11-20, base variant): **FAIL** by the protocol.
  - 1078 trades, **+0.025R net** (+0.048R before costs), 51% won.
  - 95% interval **-0.020 to +0.068R**: it includes 0.
  - **57th percentile of random entries.** By year: 2024 +0.008R, 2025 +0.034R, 2026 +0.033R.
  - The edge shrank to about a third of its development size, and it no longer beats random holds of the same stocks.
  - The look is logged in `research/search/holdout_used.json`. Never look again.
- **Test ladder:** added X4401 (3 tests, read from the results files, with a test). The ladder's fixed rules grade the locked look POSITIVE (positive, interval includes 0), so its verdict is **PROMISING, NOT CONFIRMED**. It is not in the core set or the ranked list (no unseen PASS).
- **Not added to virtual trading**, for three reasons:
  - It failed its locked look.
  - It is no better than random holds there.
  - The cloud nightly job has no earnings feed: the earnings cache is local to this Mac, as with X3901.
  - Your call if you want it tracked anyway: it would need a forward file plus an earnings step in book.yml.
- Small tooling fixes: `pit_check.py` now takes a group and passes the symbol to the rule. It had silently produced no trades for an earnings rule.
- **Tests:** full suite 817 passed, 3 skipped (13 min), plus the new ladder test.

### Ranked list (test ladder, rebuilt tonight; BEST_STRATEGIES.md)

- **CONSISTENT:** X2501, ETF-TREND, E24, N4, C2, B1. Unchanged.

| Rank | Strategy | Worst lower 95% bound |
|---|---|---|
| 1 | B3 | +0.137R |
| 2 | N4 | +0.118R |
| 3 | ETF-TREND | +0.098R |
| 4 | E24 | +0.039R |
| 5 | C2 | +0.032R |
| 6 | B1 | +0.025R |
| 7 | X2501 | +0.022R |
| 8 | C3 | +0.018R |
| 9 | TREND | -0.173R |

- E24 and C2 have made only about +0.002R a trade since 2010.
- X2501's result depends on 2025 and on T-bill ETFs.
- **Nothing is proven.** For every strategy the answer is still **"no trade"**.

## 2026-12-20 (Sun, UK early-morning run after Saturday: no new market session)

- **No new session since Friday**, so there is no new virtual-trade day. Friday's 18 Dec trades were covered in the last entry.
  - Under the new 2-hour settle delay, Friday's paper plans settle at the next weekday's first hourly run (Monday). The one-time re-settle of the old CORN figures still waits for your go-ahead.
  - The paper summary on the website (`/api/book/paper`) shows 2558 logged, 2337 filled, -743.7R, -0.318R a trade. These are the logged figures, before any re-settle.
  - GitHub: Friday's last emails runs (18:01-21:50 UTC) all succeeded. There were no weekend runs to check.
- **Scoreboard** (built 19 Dec 16:38 UTC by Saturday's weekly book job, current; 109 cells): KEPT 0, TESTING 94, DROPPED 15. No status changes.
  - X1701: 6 trades, +1.99R. The lab files (r25, r26, r33) still have 0 trades.
  - Progress, not evidence.
- **Wide forward test** (19 Dec 16:42): 21,503 trades over 821 variants. TESTING 2045, STILL IN 4, DROPPED 129, KEPT 0.
  - STILL IN: the same 4 S6 indices_1h variants, 39-47 trades from 11-13 signal days (base 47 trades, +10.22R; vix_below_25 39 trades, +13.09R).
  - Progress, not evidence. Nothing is a candidate.
- **Short-term daily trial** (19 Dec 16:47): all 10 cells TESTING, and every first checkpoint is at 100. No change since Friday.
  - E21a 21 trades (-12.38R), B2 19 (+0.93R), E20 9 (-2.40R), N3 7 (-0.74R), E22 3 (-1.99R), C2 1 (-0.45R). The others have 0.
- **+R leaderboard** (website, 3342 trades, -944.4R in all):
  - Leaders: H1 (U17 + SMT) 25 trades +7.19R; S21 stocks_filings 17 trades +6.20R; live.S26.bias 7 trades +3.78R; S6 indices_1h 9 trades +3.32R; S33 etfs 3 trades +2.95R.
  - All are under 30 trades: too few to judge, and luck until judged.
- **Strategy library A-S** (19 Dec 09:54): 218 trades. TESTING 30, DROPPED 2, KEPT 0. No adjustment round: that runs on Saturdays only, and Saturday's run gave its reasons for skipping.

### Refinement round 45 (X4501)

- **Idea:** long-term reversal, or "value everywhere". Markets with the worst returns from 5 years ago to 1 year ago tend to earn more later.
  - Sources: De Bondt and Thaler 1985; Richards 1997 (national indices); Asness, Moskowitz and Pedersen 2013 (minus the 60-to-12-month return as a value measure).
  - New mechanism here: every earlier rotation bought past winners (B3, X2601, C2, C3, X2501), and X3701 was a one-week reversal.
  - Peers: X2901's 120 equity ETFs, held as Invest shares (long only, no nightly fee).
  - Rule: each month-end, hold the 10 ETFs with the lowest 60-to-12-month return. Buy at the next open with a 5 ATR stop. Sell at the open after the first month-end an ETF is out of the 10.
  - Menu: two flags, trend and recovering (last 12 months up), each on or off: 4 variants.
  - Registered and committed before the run (bba6d96), with no-look-ahead tests.
  - Plumbing fix: the first start stopped with a KeyError before any result. The new rule name was missing from `bt/rules.py`'s routing list. Added it, with a test (no rule change).
- **Result** (development data, bars before 2024):
  - **Walk-forward: 0 trades.** It sat out every fold, because no variant was positive with its lower bound above 0 on earlier data.
  - No record, no finalist, no locked look, and it doesn't join virtual trading.
  - Whole history 2010-2023 (in-sample, for reference only, never a pick): base 282 trades, +0.067R net (+0.105R before costs). The flag variants ranged from +0.032R to +0.080R over 161-189 trades.
  - That is small, and the walk-forward could never confirm it fold by fold.
- **Ledger:** 124 cells. The strict level is now 0.9996. Don't re-run X4501 or re-pick a variant from it.
- **Tests:** full suite 822 passed, 3 skipped (8 min).

### Ranked list (test ladder, rebuilt tonight; BEST_STRATEGIES.md)

- **CONSISTENT:** N4, ETF-TREND, E24, C2, B1, X2501. Unchanged.

| Rank | Strategy | Verdict | Worst lower 95% bound |
|---|---|---|---|
| 1 | B3 | PROMISING, NOT CONFIRMED | +0.137R |
| 2 | N4 | CONSISTENT | +0.118R |
| 3 | ETF-TREND | CONSISTENT | +0.098R |
| 4 | E24 | CONSISTENT | +0.039R |
| 5 | C2 | CONSISTENT | +0.032R |
| 6 | B1 | CONSISTENT | +0.025R |
| 7 | X2501 | CONSISTENT | +0.022R |
| 8 | C3 | PROMISING, NOT CONFIRMED | +0.018R |
| 9 | TREND | HELD UP, FADED SINCE 2010 | -0.173R |

- E24 and C2 have made only about +0.002R a trade since 2010.
- X2501's result depends on 2025 and on T-bill ETFs.
- **Data:** nothing stale. The book files were built Saturday 16:38-16:47 UTC, from bars up to Friday's close.
- **Nothing is proven.** For every strategy the answer is still **"no trade"**.

## 2026-12-21 (Mon, UK early-morning run after Sunday: no new market session)

- **No new session since Friday**, so there are no new virtual trades to check. Friday's paper plans settle at Monday's first hourly run.
- **Scoreboard** (built 19 Dec 16:38 UTC by Saturday's weekly book job; 32 hours old, as expected, because the nightly job runs on weekdays only; 109 cells): KEPT 0, TESTING 94, DROPPED 15. No status changes.
- **Wide forward test** (19 Dec 16:42): 21,503 trades over 821 variants. TESTING 2045, STILL IN 4, DROPPED 129, KEPT 0. Unchanged.
- **Short-term daily trial** (19 Dec 16:47) and **strategy library A-S** (19 Dec 09:54; TESTING 30, DROPPED 2, KEPT 0): no change since Friday.
- **+R leaderboard:** the website didn't answer within 5 minutes, so it was skipped. With no new trades it can't have changed since yesterday's entry. Every leader there is under 30 trades: too few to judge.
- Forward numbers are progress, not evidence.

### Refinement round 46: B3 replication on unseen markets (one look)

- **Why:** B3 (index momentum rotation, top 3) was #1 in the ranked list but had only one test (its 8 index CFDs). It needed an independent second test before it could count as CONSISTENT. More independent trades, not a re-run.
- **Test:** B3's frozen rule, unchanged (`research/batch2.py` rotation, top 3), on 11 international indices it never used: CAC 40, ASX 200, Hang Seng, TSX, AEX, IBEX, SMI, KOSPI, Bovespa, IPC Mexico and Nifty 50.
  - It covers all stored history from 1979 to 4 Dec 2026, after Trading 212 CFD costs and financing.
  - Registered and committed before the run (`research/replicate_b3.json`). The script refuses a second run.
- **Result:** **REPLICATES.** 286 trades, 50% won, **+0.678R** a trade (95% interval +0.28 to +1.28; +0.59R at 1.5x costs). Every market with 30+ trades was positive; two smaller ones were negative (ASX 200 -0.19R over 16, CAC 40 -0.12R over 25).
  - **Caveat 1, era:** most of the gain came before 2010 (+1.26R over 132 trades). Since 2010 it is +0.18R over 154 trades, with a 95% interval that includes zero (-0.07 to +0.45).
  - **Caveat 1b, one trade:** a single Mexican trade (IPC, May 2003 to October 2007) made +69R, 36% of the total. The prices are real. Without it the average is +0.44R (95% +0.22 to +0.68, 285 trades), so the verdict holds but +0.68R overstates it. (Checked 22 Dec from the saved trades; not a re-run.)
  - **Caveat 2, markets:** the biggest winners were emerging markets (IPC Mexico +2.2R, KOSPI +1.06R, Bovespa +0.75R). Trading 212 may not offer CFDs on some of them (not checked).
  - **Caveat 3, independence:** national indices move together, so these are new markets but not fully independent returns.
- **Ladder:** this is now B3's second rung (`quantscreen/book/ladder.py`, with a test). **B3 is now CONSISTENT (2 of 2 tests passed)** and joins the core set.
  - B3 is already in live virtual trading (`research/forward_best.json`) with 0 closed trades: too few to judge. It trades a few times a year, so expect years before its 100-trade judgement.
- No search-ledger cell was added: this is a replication of a frozen rule, not a new idea.

### Ranked list (test ladder, rebuilt tonight; BEST_STRATEGIES.md)

- **CONSISTENT (core set):** X2501, ETF-TREND, B3 (new), E24, N4, C2, B1.

| Rank | Strategy | Verdict | Worst lower 95% bound |
|---|---|---|---|
| 1 | B3 | CONSISTENT (new tonight) | +0.137R |
| 2 | N4 | CONSISTENT | +0.118R |
| 3 | ETF-TREND | CONSISTENT | +0.098R |
| 4 | E24 | CONSISTENT | +0.039R |
| 5 | C2 | CONSISTENT | +0.032R |
| 6 | B1 | CONSISTENT | +0.025R |
| 7 | X2501 | CONSISTENT | +0.022R |
| 8 | C3 | PROMISING, NOT CONFIRMED | +0.018R |
| 9 | TREND | HELD UP, FADED SINCE 2010 | -0.173R |

- E24 and C2 have made only about +0.002R a trade since 2010.
- X2501's result depends on 2025 and on T-bill ETFs.
- **Data:** the book files are from Saturday and are current. The index history used tonight runs to 4 Dec 2026.
- **Nothing is proven.** CONSISTENT means a past record that held up on unseen data, not a forecast and not a trade call. For every strategy the answer is still **"no trade"**.

## 2026-12-23 (Wed, UK early-morning run for Tue 22 Dec): daily update only, no refinement round

- **Last night's run (22 Dec) didn't happen:** the lab's Claude login had expired (`data/strategy_lab.log`). It worked again tonight, but this run was very slow: the Mac was heavily loaded and its network was patchy. Yahoo answered 429 (rate limit), and the website didn't answer within 5 minutes.
- **Virtual trades, Tue 22 Dec** (live scanner, read from the online journal):
  - 43 setups were logged and every one is settled. 15 filled, 10 won, **+7.87R in total** (+0.52R a trade). 28 didn't trigger. No duplicates.
  - By strategy:

    | Strategy | Filled | Total R |
    |---|---|---|
    | S34 market entry (PPLT, DIA) | 6 | +5.08 |
    | X702 base | 1 | +1.19 |
    | S43 base | 1 | +0.87 |
    | S25 base | 2 | +0.72 |
    | S24 base | 2 | +0.27 |
    | S26 base | 2 | +0.01 |
    | S41 base | 1 | -0.26 |

  - Markets were PPLT, UNG and DIA. The QQQ, SPY, BNO and USO limits did not fill.
  - **One day of trades is far too few to judge.**
  - Spot checks agree with the settlement rules: market fills at the next open, T2 or the stop, the rest flat by the New York close, cost subtracted. Example: the S34 PPLT short filled at 12.020 against 12.0138 and made +1.47R at T2.
  - **Not checked tonight:** whether the scanner's re-scan of the session matches the log. That needs Yahoo, which was rate-limited from this Mac. The GitHub run list also timed out.
- **Scoreboard** (built 22 Dec 12:06 UTC, 15 hours old; Tuesday's 23:15 UTC nightly job had not run yet by 02:45 UTC, GitHub's schedule is late again; 109 cells): KEPT 0, TESTING 93, DROPPED 16.
  - **New since the last entry: S9 Failed breakout on etfs_1h was DROPPED** at its 30th trade on 21 Dec (-0.62R average).
- **Wide forward test** (22 Dec 12:11): 22,968 trades over 823 variants. TESTING 2033, STILL IN 6, DROPPED 139 (up from 129), KEPT 0.
  - STILL IN: S6 Opening-range breakout on indices_1h (4 variants, 41-49 trades each, +0.18 to +0.31R so far) and S8 Failed breakout on indices_1h (2 variants, 30 trades each).
  - That is progress, not evidence. They are far from their 100-trade judgement and the strict bar of 1 - 0.05/2178.
- **Short-term daily trial** (22 Dec 12:17): all 10 cells TESTING. Closed trades: E21a 21, B2 19, E20 9, N3 7, E22 3, C2 1, and E24, B1, D1 and L10 0. The first checkpoint is at 100.
- **Strategy library A-S** (22 Dec 11:37): TESTING 37, DROPPED 2, KEPT 0. Nothing qualifies for delivery.
- **+R leaderboard:** skipped because the website didn't answer.
- **Refinement round:** none tonight. The run had already taken over six hours on an overloaded Mac (another app was using most of the CPU) with a failing network. A walk-forward started now would not finish reliably, and running half a round would still count in the ledger. No ideas were tried, so no ledger cells were added.
- **Forward numbers are progress, not evidence. Nothing is proven:** for every strategy the answer is still **"no trade"**.

### Ranked list (test ladder, rebuilt tonight; BEST_STRATEGIES.md, unchanged)

- **CONSISTENT (core set):** X2501, ETF-TREND, B3, E24, N4, C2, B1.

| Rank | Strategy | Verdict | Worst lower 95% bound |
|---|---|---|---|
| 1 | B3 | CONSISTENT | +0.137R |
| 2 | N4 | CONSISTENT | +0.118R |
| 3 | ETF-TREND | CONSISTENT | +0.098R |
| 4 | E24 | CONSISTENT | +0.039R |
| 5 | C2 | CONSISTENT | +0.032R |
| 6 | B1 | CONSISTENT | +0.025R |
| 7 | X2501 | CONSISTENT | +0.022R |
| 8 | C3 | PROMISING, NOT CONFIRMED | +0.018R |
| 9 | TREND | HELD UP, FADED SINCE 2010 | -0.173R |

- **Caveats:**
  - E24 and C2 have made only about +0.002R a trade since 2010.
  - X2501's result depends on 2025 and on T-bill ETFs.
  - B3's replication leans on pre-2010 trades and one Mexican trade.
- **Ops note for the user:** the 22 Dec lab run failed on an expired login. If `data/strategy_lab.log` shows that again, run `claude auth login`.

## 2026-12-24 (Thu, UK early-morning run for Wed 23 Dec): daily update + refinement round 47

- **Virtual trades, Wed 23 Dec** (live scanner, read from the online journal):
  - 33 setups were logged and every one is settled. 11 filled, 3 won, **-5.16R in total**. 22 didn't trigger. No duplicates.
  - By strategy:

    | Strategy | Filled | Total R |
    |---|---|---|
    | S34 market entry (UNG, CPER) | 2 | +2.29 |
    | S26 base (USO short) | 1 | +0.20 |
    | S43 base (UNG) | 1 | -0.11 |
    | S24 base, S40, S40 base, S41, S41 base (UNG longs) | 5 | -5.35 |
    | S42 base (USO long) | 1 | -1.06 |
    | X702 base (UNG) | 1 | -1.15 |

  - Most of the loss was one bet: seven UNG longs at the same levels (entry 10.35 or nearby, stop 10.27). They all filled and were all stopped. These count as separate virtual trades but they are one market move.
  - **One day is far too few to judge.**
  - Spot checks agree with the settlement rules: S43 UNG took half at T1 and the rest was stopped (net -0.11R after cost); the S26 USO short took half at T1 and the rest closed at the New York close (+0.20R); the S34 market entries filled at the next open and reached T2.
  - **Tests:** full suite 832 passed, 3 skipped (3 min), after round 47's rule was added.
  - **Plumbing:** re-scanning the session gives the same 33 setups, with the same markets (UNG 12, CPER 6, USO 5, SLV 4, IWM 3, BNO 2, PALL 1) and matching stops. GitHub: 27 scan.yml runs since 13:00 UTC and every emails.yml run on 23 Dec succeeded. The only error in the logs is NBIS (Yahoo has no 1h history for it), which isn't a scanner market.
- **Scoreboard** (built 23 Dec 04:00 UTC, 20 hours old; the 23 Dec nightly book job hadn't started by 00:30 UTC): 109 cells, KEPT 0, TESTING 93, DROPPED 16. No status changes since the last entry.
- **Wide forward test** (23 Dec 04:05): 23,808 trades over 823 variants. TESTING 2030, STILL IN 6, DROPPED 142 (up from 139), KEPT 0.
  - STILL IN: four S6 opening-range-breakout variants on indices_1h (45-53 trades, +0.12 to +0.23R a trade) and two S8 failed-breakout variants (31 trades each).
  - Progress, not evidence: they are far from the 100-trade judgement and the strict bar.
- **Short-term daily trial** (23 Dec 04:12): all 10 cells TESTING. E21a 21, B2 19, E20 9, N3 7, E22 3, C2 1; the rest 0. The first checkpoint for every cell is 100.
- **Strategy library A-S** (23 Dec 17:22): TESTING 36, DROPPED 3, KEPT 0.
  - **Newly DROPPED: K on Nasdaq-100 stocks, mult=1.5|nonews=False**, at 32 trades (-0.69R average; -0.49R before costs). It joins the two other K N100 versions dropped earlier.
  - Nothing qualifies for delivery.
- **+R leaderboard** (website):
  - Leaders: S21 stocks_filings (17 trades, +6.20R), H1 (28, +5.80R), S33 etfs (4, +3.89R), live.S26.bias (7, +3.78R), S6 indices_1h (9, +3.32R).
  - All are under 30 trades: too few to judge, and luck until judged.

### Refinement round 47 (X4701)

- **Idea:** the high-volume return premium. A stock whose volume is unusually high on a day tends to earn more over the next month, because more investors notice it.
  - Sources: Gervais, Kaniel and Mingelgrin 2001 (Journal of Finance); Kaniel, Ozoguz and Starks 2012 (JFE, 41 countries).
  - New mechanism here: earlier volume rules were intraday breakout confirmations, not a volume-led monthly hold.
  - **The rule:**
    - A session whose volume beats each of the previous 49 sessions.
    - Buy at the next open with a 5 ATR stop, and sell at the close 20 sessions after the fill. One position at a time.
    - Today's Nasdaq-100 members, long only, as Invest shares.
  - **Menu:** two flags, up_day and market_trend, each on or off (4 variants).
  - **Registered and committed before the run** (1de6a1c), with 3 no-look-ahead tests (`tests/test_hv_premium.py`).
  - Caution written in advance: many volume highs are earnings days, so this overlaps post-earnings drift.
- **Result** (development data, bars before 2024, in-sample walk-forward):
  - Walk-forward 2010-2023: **2083 trades, +0.065R net** (+0.091R before costs), 54% won.
  - 95% interval +0.029 to +0.101R. The **strict interval (-0.002 to +0.124R) includes 0.**
  - **0th percentile of random entries.** Random holds of the same lengths in the same stocks did better every time.
  - The positive R is the drift of today's Nasdaq-100 survivors through a bull market, not a volume effect.
- **Verdict:** not a finalist, and no locked look.
  - **Not added to virtual trading.** By the letter of the lab rule (100+ walk-forward trades, positive net R) it qualifies. I held it back because it is worse than random holds, the same reason X2701 and X3901 were held back. Your call if you want it tracked.
  - X4701 is cell 125 in the search (strict level 0.9996). Don't re-run it or re-pick a variant from it.
  - On Nasdaq-100 survivors, four rules (X2701 breakout, X3901 drift, X4401 premium, X4701 volume) now look positive in absolute R but don't beat random holds out of sample. Future rounds should avoid single-stock long-only holds on today's members.

### Ranked list (test ladder, rebuilt tonight; BEST_STRATEGIES.md, unchanged)

- **CONSISTENT (core set):** X2501, ETF-TREND, B3, E24, N4, C2, B1.

| Rank | Strategy | Verdict | Worst lower 95% bound |
|---|---|---|---|
| 1 | B3 | CONSISTENT | +0.137R |
| 2 | N4 | CONSISTENT | +0.118R |
| 3 | ETF-TREND | CONSISTENT | +0.098R |
| 4 | E24 | CONSISTENT | +0.039R |
| 5 | C2 | CONSISTENT | +0.032R |
| 6 | B1 | CONSISTENT | +0.025R |
| 7 | X2501 | CONSISTENT | +0.022R |
| 8 | C3 | PROMISING, NOT CONFIRMED | +0.018R |
| 9 | TREND | HELD UP, FADED SINCE 2010 | -0.173R |

- **Caveats:**
  - E24 and C2 have made only about +0.002R a trade since 2010.
  - X2501's result depends on 2025 and on T-bill ETFs.
  - B3's replication leans on pre-2010 trades and one Mexican trade.
- **Forward numbers are progress, not evidence. Nothing is proven:** for every strategy the answer is still **"no trade"**.

## 2026-12-25 (Fri, UK early-morning run for Thu 24 Dec, a US half day): daily update only, no refinement round

- **Network trouble on the Mac tonight.** At 00:38 UTC github.com didn't resolve. After that, the website timed out twice: `/api/book/paper` returned nothing in 120 s, then nothing in about 14 minutes. Re-running the 24 Dec scanner session was stopped after 20 minutes without finishing (Yahoo was answering 429).
  - So the **CFD-proxy virtual trades (`live.*`) and the plumbing check were not done tonight**. Nothing about them is filled in here; check them in the next run.
  - The GitHub emails runs on 24 Dec all succeeded (15 runs from 08:36 to 21:12 UTC, plus 00:01 UTC on 25 Dec). The scan.yml list timed out, so it wasn't checked.
- **Forward trades closed on 24 Dec** (signals.json `scoreboard.virtual_trades`, nightly run at 03:43 UTC on 25 Dec): **112 trades, +2.01R in total (+0.018R a trade)**.
  - S19 stocks 59 trades +3.86R; S1 stocks 7 trades +5.07R; S4 filings 3 trades +4.86R; S31 stocks 8 trades +2.79R; S23 filings 8 trades +0.83R.
  - S6 on commodities (1h) lost: 15 trades, -10.52R. It was a short half-day session, and most of those trades ended at the early close or at the stop.
  - None of them were on the CFD proxies.
  - One day: far too few to judge.
- **Scoreboard** (built 25 Dec 03:43 UTC, fresh): 109 cells, KEPT 0, TESTING 93, DROPPED 16. No status changes.
- **Wide forward test** (25 Dec 03:49): 26,325 trades over 859 variants. TESTING 2027, STILL IN 6, DROPPED 145, KEPT 0.
  - STILL IN: four S6 opening-range-breakout variants on indices_1h (50-58 trades, +0.07 to +0.16R a trade) and two S8 failed-breakout variants (33 trades each, +0.13 / +0.17R).
  - Progress, not evidence: they are far from the 100-trade judgement and the strict bar.
- **Short-term daily trial** (25 Dec 03:57): all 10 cells TESTING. E21a 22, B2 19, E20 9, N3 7, E22 3, C2 1; the rest 0. The first checkpoint for every cell is 100.
- **Strategy library A-S** (24 Dec run): TESTING 37, DROPPED 6, KEPT 0.
  - **Newly DROPPED** (3 since the last entry):
    - two L versions on Nasdaq-100 stocks (insider=False, m=2 and m=3), each at 30 trades, -0.13R average;
    - a fourth K version on Nasdaq-100 stocks.
  - Every K and L version dropped so far is on Nasdaq-100 stocks, which pay the 0.27% stock spread.
  - Nothing qualifies for delivery.
- **+R leaderboard:** not read (the website didn't answer).
- **Refinement round:** none tonight. About four hours of the run went on network timeouts, so I didn't start a new study I couldn't finish cleanly. No ledger cells were added, so the strict bar is unchanged (125 cells). The queue is empty; the next run picks a new mechanism.
- **Deploy failed:** `python -m app.deploy` didn't finish in 20 minutes and was stopped. The website may not show tonight's notes until the next deploy.

### Ranked list (test ladder, rebuilt tonight; BEST_STRATEGIES.md)

- **CONSISTENT (core set):** X2501, ETF-TREND, B3, E24, N4, C2, B1.
- **Ranked by the worst lower 95% bound:**
  1. B3 +0.137R
  2. N4 +0.118R
  3. ETF-TREND +0.098R
  4. E24 +0.039R
  5. C2 +0.032R
  6. B1 +0.025R
  7. X2501 +0.022R
  8. C3 +0.018R (promising, not confirmed)
  9. TREND -0.173R (held up, faded since 2010)
- **Caveats (unchanged):**
  - E24 and C2 have made only about +0.002R a trade since 2010.
  - X2501's result depends on 2025 and on T-bill ETFs.
  - B3's replication leans on pre-2010 trades and one Mexican trade.
- **Forward numbers are progress, not evidence. Nothing is proven:** for every strategy the answer is still **"no trade"**.

## 2026-12-26 (Sat, UK early-morning run after Fri 25 Dec, Christmas: US markets shut, no new session)

- **No new market day.** No virtual trades for 25 Dec. The nightly book job for 25 Dec hadn't run yet at 00:35 UTC, so signals.json is from 25 Dec 03:42 UTC (about 21 hours old, inside the 30-hour limit).
- **Plumbing check for Thu 24 Dec (a half day, close 13:00 New York), done tonight because the network failed last night:**
  - A re-scan of that session found 14 live-scanner setups. All 14 are in the virtual-trade log once, with the same strategy, market, side, entry and stop.
  - Live-scanner virtual trades logged on 24 Dec: 31. Two filled, both BNO long, both closed at the half-day close (17:45 UTC bar):
    - S25 base: -0.40R (-0.25R before costs);
    - S26 base: -0.48R (-0.36R before costs).
  - The other 29 never reached their limit before the close, so they're logged as not filled. That includes 17 USO / BNO shorts the scanner found on the last bar (18:00 UTC), when the session was already over. Settlement matches the rules: flat by the half-day close, cost subtracted.
  - Two days of trades: far too few to judge.
  - All 15 emails runs on 24 Dec succeeded (checked last night). scan.yml: the last 40 runs (25-26 Dec) all succeeded.
- **All virtual trades** (`/api/book/paper`, live scanner plus imported forward trades): 3120 closed, 37.7% won, -0.26R a trade, -810R in total. That's enough trades to say these losses are not small; none of it is a proven result either way.
- **Scoreboard** (25 Dec 03:43): 109 cells: KEPT 0, TESTING 93, DROPPED 16. No status changes.
- **Wide forward test** (25 Dec 03:49): 26,325 trades over 859 variants; nothing KEPT. Unchanged since the last entry.
- **Short-term daily trial** (25 Dec 03:57): all 10 cells TESTING, none near the first checkpoint (100 trades).
- **Strategy library A-S** (25 Dec 15:02): TESTING 37, DROPPED 6, KEPT 0. Nothing qualifies for delivery.
- **+R leaderboard** (top by total R; every one is under 100 trades, so each is luck until it's judged):
  - S21 stocks_filings: 19 trades, +6.54R, 8 signal days (too few to judge).
  - H1 research tracker: 30 trades, +5.97R (progress, not evidence).
  - live.S26.bias: 7 trades, +3.78R (too few to judge).
  - S6 indices_1h: 9 trades, +3.32R (too few to judge).
  - S33 etfs: 6 trades, +3.26R (too few to judge).
  - In all, 22 strategies are positive and 66 negative; -1000R over 3904 trades.

### Refinement round 48 (X4801, development data only, in-sample walk-forward)

- **Idea: attack a measured cost problem.**
  - X1901 (round 19) put E20's dip-buy on 180 ETFs as Invest shares. Over the whole history it was positive before costs (+0.057R over 22,899 trades) and negative after (-0.107R). The 0.31% round trip was about 0.16R per trade against a 2.5 ATR stop and a 1-5 day hold.
  - X4801 keeps the entry: a close above the 200-day average with RSI(2) under 10, buy at the next open. It widens the stop to 4 ATR and holds until the close beats the previous 10-session high, for up to 40 sessions.
  - Basis: Connors and Alvarez 2008; Jegadeesh 1990; Lehmann 1990.
  - Registered and committed before the run (1606fc4), with no-look-ahead tests (`tests/test_dip_hold.py`).
  - Caution written in advance: the idea came from X1901's own results on the same markets and years, so it isn't independent.
- **Result** (bars before 2024):
  - Whole history, in-sample: the gross edge rose to +0.080 to +0.105R a trade, but net was about 0 (-0.026 to +0.000R over 12,291-14,946 trades).
  - The cost moved from about 0.16R to about 0.10R a trade, and that still took the whole edge.
  - Walk-forward: **2137 trades, all in 2010-2012, -0.069R net** (+0.044R gross). 95% interval -0.175 to +0.030. **17th percentile of random holds.**
  - From 2013 the walk-forward sat out every fold: no variant was positive on the earlier data.
- **Verdict:** not a finalist, no locked look, and not added to virtual trading (net R is negative).
  - X4801 is cell 126 in the search (strict level 0.9996). Don't re-run it.
  - The dip-buy on ETFs is now closed as Invest shares at both hold lengths.
  - What tonight shows: on Trading 212, short holds go on CFDs, where nightly fees rule out long holds, and long holds go on Invest, which is long only at 0.31%. Most cheap mechanisms tested so far don't clear either venue.

### Ranked list (test ladder, rebuilt tonight; BEST_STRATEGIES.md, unchanged apart from the build time)

- **CONSISTENT (core set):** X2501, ETF-TREND, B3, E24, N4, C2, B1.
- **Ranked by the worst lower 95% bound:**
  1. B3 +0.137R
  2. N4 +0.118R
  3. ETF-TREND +0.098R
  4. E24 +0.039R
  5. C2 +0.032R
  6. B1 +0.025R
  7. X2501 +0.022R
  8. C3 +0.018R (promising, not confirmed)
  9. TREND -0.173R (held up, faded since 2010)
- **Caveats:**
  - E24 and C2 have made only about +0.002R a trade since 2010.
  - X2501's result depends on 2025 and on T-bill ETFs.
  - B3's replication leans on pre-2010 trades and one Mexican trade.
- **Nothing is proven:** for every strategy the answer is still **"no trade"**.

## 2026-12-27 (Sun, UK early-morning run after Sat 26 Dec: no new US session since Thu 24 Dec)

- **No new market day**, so there are no new virtual trades and no plumbing check tonight. The 24 Dec half day was checked in the last entry: all 14 setups were logged.
- **Status files** (nightly job of 26 Dec, under 30 hours old):
  - Scoreboard (26 Dec 18:02): 109 cells. KEPT 0, TESTING 93, DROPPED 16. No status changes.
  - Wide forward test (26 Dec 18:09): 26,325 trades over 859 variants. KEPT 0, STILL IN 6, TESTING 2027, DROPPED 145. Unchanged.
  - Short-term daily trial (26 Dec 18:18): all 10 cells TESTING.
  - Strategy library A-S (26 Dec 06:00): TESTING 37, DROPPED 6, KEPT 0.
- **Website:** `/api/book/paper` didn't answer within 120 s (the site was probably asleep). With no new session there was nothing new to read, so tonight's virtual-trade and +R figures are the same as in the last entry.

### Refinement round 49 (X4901, development data only, in-sample walk-forward)

- **Idea:** a new calendar mechanism from a published anomaly, the lunar-cycle effect.
  - Yuan, Zheng and Zhu (2006, Journal of Empirical Finance) found returns in 48 countries' indices are higher in the 15 days around new moons than around full moons. Dichev and Janes (2003) found the same.
  - Rule: hold each of 16 index CFDs from the open on or after 7 days before each mean new moon to the open after 7 days past it. 3 ATR stop. Optional filter: close above the 200-day average.
  - The timing is pure astronomy, known in advance, so look-ahead isn't possible.
  - Registered and committed before the run (ee11028), with no-look-ahead tests (`tests/test_lunar_cycle.py`).
  - Caution written in advance: the published effect is small and mostly equity premium, against about 10 nights of fees a trade.
- **Result** (bars before 2024; whole-history figures are in-sample):
  - Whole history: base +0.075R net over 5650 trades; trend +0.099R over 3545.
  - Walk-forward: **1807 trades, 2010-2023, +0.024R net** (+0.063R gross), 54.5% won. 95% interval -0.071 to +0.122.
  - **51st percentile of random holds of the same length:** no better than holding the index at random times.
  - 9 of 16 markets were positive. The US indices and the Nikkei were best; Toronto, Mexico and Switzerland were worst.
  - The fees took about 60% of the gross edge.
- **Verdict:** not a finalist, no locked look.
  - X4901 is cell 127 in the search (strict level 0.9996). Don't re-run it.
  - It has 100+ walk-forward trades and positive net R, so under the lab rule it **joins virtual trading**: `validation/forward_lab_r49.json`, frozen variant trend, from Mon 28 Dec. It is judged once at 100 trades and 20 signal days.
  - Expect it to track the equity premium: it is a virtual test, not a candidate.

### Ranked list (test ladder, rebuilt tonight; BEST_STRATEGIES.md, unchanged apart from the build time)

- **CONSISTENT (core set):** X2501, ETF-TREND, B3, E24, N4, C2, B1.
- **Ranked by the worst lower 95% bound:**
  1. B3 +0.137R
  2. N4 +0.118R
  3. ETF-TREND +0.098R
  4. E24 +0.039R
  5. C2 +0.032R
  6. B1 +0.025R
  7. X2501 +0.022R
  8. C3 +0.018R (promising, not confirmed)
  9. TREND -0.173R (held up, faded since 2010)
- **Caveats:**
  - E24 and C2 have made only about +0.002R a trade since 2010.
  - X2501's result depends on 2025 and on T-bill ETFs.
  - B3's replication leans on pre-2010 trades and one Mexican trade.
- **Nothing is proven:** for every strategy the answer is still **"no trade"**.

## 2026-12-28 (Mon, UK early-morning run after Sun 27 Dec: no new US session since Thu 24 Dec)

- **No new market day**, so there are no new virtual trades and no plumbing check tonight.
- **Status files** are from the nightly job of Sat 26 Dec, about 31 hours old. There has been no weekday run since then, so that is expected; Monday night's job should refresh them.
  - Scoreboard (26 Dec 18:02): 109 cells. KEPT 0, TESTING 93, DROPPED 16. No status changes.
  - Wide forward test (26 Dec 18:09): 26,325 trades. KEPT 0, STILL IN 6, TESTING 2027, DROPPED 145. Unchanged.
  - Short-term daily trial (26 Dec 18:18): all 10 cells TESTING.
  - Strategy library A-S (26 Dec 06:00): TESTING 37, DROPPED 6, KEPT 0.
- **Website:** `/api/book/paper` didn't answer within 120 s (the site was probably asleep). With no new session there was nothing new to read.

### Refinement round 50 (X5001, development data only, in-sample walk-forward)

- **Idea:** a new cross-market mechanism, the daily US lead.
  - Published basis: Eun and Shim 1989 and Becker, Finnerty and Gupta 1990 found US moves are passed on to other markets the next day. Rapach, Strauss and Zhou 2013 explain the US lead as slow spread of information.
  - Rule: after an S&P 500 session moving at least 1 standard deviation of its last 20 daily returns, trade 10 European and Asian index CFDs in the same direction, from their next open to that session's close. 1 ATR stop. Same day, so no overnight fee.
  - Canada and Mexico were left out because they trade at the same time as the US. A session is skipped if the index already traded after that US close.
  - Menu: big move (2+ standard deviations), trend, longs only; 8 variants.
  - Registered and committed before the run (7380955), with no-look-ahead tests (`tests/test_us_lead_day.py`).
  - Caution written in advance: the foreign open already gaps toward the US move, so most of the effect may come before the fill.
- **Result** (bars before 2024; whole-history figures are in-sample):
  - Whole history: base +0.029R net over 16,806 trades; big moves +0.047R over 3444.
  - Walk-forward: **3313 trades, 2010-2023, +0.011R net** (+0.020R gross), 50.3% won. 95% interval -0.028 to +0.052.
  - **98th percentile of random entries.**
  - By market: Europe 50 +0.15R, Switzerland +0.07R, Japan +0.06R, Germany +0.04R. Hong Kong -0.10R and Korea -0.09R. Each has about 330 trades; these are noted, not picked.
- **Verdict:** not a finalist (the strict interval includes 0), so no locked look.
  - X5001 is cell 128 in the search (strict level 0.9996). Don't re-run it.
  - It has 100+ walk-forward trades and positive net R, so under the lab rule it **joins virtual trading**: `validation/forward_lab_r50.json`, frozen variant base, from Tue 29 Dec. It is judged once at 100 trades and 20 signal days.
  - At about +0.01R a trade, 100 forward trades can't tell it from zero. It is a virtual test, not a candidate.

### Ranked list (test ladder, rebuilt tonight; BEST_STRATEGIES.md, unchanged apart from the build time)

- **CONSISTENT (core set):** X2501, ETF-TREND, B3, E24, N4, C2, B1.
- **Ranked by the worst lower 95% bound:**
  1. B3 +0.137R
  2. N4 +0.118R
  3. ETF-TREND +0.098R
  4. E24 +0.039R
  5. C2 +0.032R
  6. B1 +0.025R
  7. X2501 +0.022R
  8. C3 +0.018R (promising, not confirmed)
  9. TREND -0.173R (held up, faded since 2010)
- **Caveats:**
  - E24 and C2 have made only about +0.002R a trade since 2010.
  - X2501's result depends on 2025 and on T-bill ETFs.
  - B3's replication leans on pre-2010 trades and one Mexican trade.
- **Nothing is proven:** for every strategy the answer is still **"no trade"**.

## 2026-12-29 (Tue, UK run after the Mon 28 Dec US session; started 00:45 UTC, finished late morning because the Mac slept)

- **Virtual trades, Mon 28 Dec** (live scanner, journal source `paper`, read straight from the Aiven journal: the website didn't answer in 2 x 120 s):
  - 53 setups logged, all settled. 44 limits weren't filled. 9 filled, **-2.06R in total**:
    - S34 (sell at market): CPER short +0.37R, BNO short +0.15R, PPLT short +0.31R, PPLT short -0.27R.
    - S25.base DIA long -0.08R, S26.base DIA long -0.06R (both flat at the close).
    - S32.base: EWU long -1.11R, CORN short -1.04R, PPLT short -0.32R (all stopped out).
  - One day's trades: too few to judge.
- **Plumbing:**
  - Fills, exits and costs follow the settlement rules: stop checked first on bars touching both, gap fills at the open, R against the planned risk, flat by the close.
    - CORN and PPLT (S32.base) opened past their limit, almost at the stop. That is why their gross R is -0.20R and -0.08R, yet they lose about 1R after costs.
    - S32.base uses its rule's own limit order; the frozen S32 uses market entries, as documented.
  - Not done: re-running Monday's scan to match setups one by one. `live_scan.scan(ttl=0)` didn't finish in 20 minutes on this Mac.
  - Not done: the hourly-job check. `gh run list` hung for over 5 minutes. An earlier listing showed every Emails run on 28 Dec succeeded.
  - Nothing was fixed in code tonight.
- **Status files** (nightly job of Tue 29 Dec, 05:19 UTC; about 6 hours late, so this entry's first reads used the 26 Dec files):
  - Scoreboard: 109 cells, KEPT 0, TESTING 93, DROPPED 16, 3410 forward trades (+104).
    - No status changes.
    - S22 on filings stocks reached 100 trades but was already DROPPED, and stays DROPPED.
  - Wide forward test: 28,100 trades. KEPT 0, STILL IN 6, TESTING 2023, DROPPED 149 (4 new drops; the compact summary doesn't name them).
    - STILL IN: S6 indices_1h (4 variants, 52-60 trades) and S8 indices_1h (2 variants, 35 trades), each with 16-18 signal days.
  - Short-term daily trial: all 10 cells TESTING, none at its first checkpoint (100). E21a has 29 closed trades.
  - Lab virtual cells (r25, r26, r33, r49, r50): no closed trades yet. X5001 started today.
  - Strategy library A-S: file from 26 Dec 06:00, TESTING 37, DROPPED 6, KEPT 0. Tonight's library job hit many connection errors at 04:01.
- **+R leaderboard** (built from local files, so it leaves out the live-scanner paper trades the website adds):
  - Top: S21 stocks_filings 19 trades +6.5R; H1 32 trades +6.5R; S33 etfs 6 trades +3.3R; S44 cfd_proxies 2 trades +2.9R; S6 indices_1h 11 trades +2.2R.
  - All of these are under 100 trades: luck until judged.
  - All sources: 3924 trades, -997R.

### Refinement round 51 (X5101, development data only, in-sample walk-forward)

- **Idea:** a cross-market test of a CONSISTENT mechanism. C2 is 52-week-high momentum (George and Hwang 2004).
  - C2's frozen rule, unchanged, on 176 ETFs (the 180-ETF list minus BIL, SHV, SHY and VCSH, excluded before the run) as Invest shares, long only.
  - Buy at the next open when a close first comes within 3% of its 252-session high. Sell at the open after the first close outside that band. 5 ATR stop.
  - Menu: market_trend and vix_below_25 filters (4 variants).
  - Registered and committed before the run (09721c9), with no-look-ahead tests (`tests/test_near_high_hold.py`).
  - The first launch stopped before simulating anything (the rule name wasn't registered in `bt/rules.py`); nothing was logged.
  - Disclosure: round 1's X107 tried a different 52-week-high rule on 40 ETFs (143 trades, -0.27R).
- **Result** (bars before 2024):
  - Whole history, in-sample: +0.012 to +0.025R net over 12,130-13,791 trades (+0.06 to +0.07R gross).
  - Walk-forward: **7545 trades, 2010-2023, -0.022R net** (+0.027R gross), 26.5% won, 95% interval -0.046 to +0.004.
  - **0th percentile of random holds.**
- **Verdict:** not a finalist, no locked look, and not added to virtual trading (net R is negative).
  - X5101 is cell 129 (strict level 0.9996). Don't re-run it.
  - On ETFs, C2's band entry adds nothing over simply holding them. The Invest cost (about 0.05R a trade) takes the small gross edge.

### Ranked list (test ladder rebuilt; BEST_STRATEGIES.md unchanged apart from the build time)

- CONSISTENT: X2501, ETF-TREND, B3, E24, N4, C2, B1.
- Ranked: 1. B3 +0.137R, 2. N4 +0.118R, 3. ETF-TREND +0.098R, 4. E24 +0.039R, 5. C2 +0.032R, 6. B1 +0.025R, 7. X2501 +0.022R, 8. C3 +0.018R (promising, not confirmed), 9. TREND -0.173R (faded since 2010).
- Caveats: E24 and C2 have made only about +0.002R a trade since 2010; X2501 depends on 2025 and the T-bill ETFs; B3's replication leans on pre-2010 trades and one Mexican trade.
- **Nothing is proven: for every strategy the answer is still "no trade".**

## 2026-12-30 (Wed, UK run after the Tue 29 Dec US session; started 00:56 UTC, finished in the afternoon: the Mac was slow and shared its CPU with the library-forward job)

- **Virtual trades, Tue 29 Dec: not read tonight.**
  - The journal database refused the connection from this Mac's network.
  - The website's `/api/book/paper` didn't answer in 2 tries of 120 s.
  - So tonight there's no per-trade list and no check of setups against the virtual-trade summary.
- **Plumbing:**
  - Emails: all 12 runs on 29 Dec succeeded except one cancelled at 10:36 UTC (20 min). That was before the US session.
  - Scan: the last 40 runs all succeeded.
  - Book: the nightly job succeeded at 02:11 UTC on 30 Dec (dispatched, 59 min), so its files are fresh.
  - Not done: re-running the scan to match setups one by one (the journal and the website were unreachable).
  - No code was fixed.
  - Tests: the full suite was too slow on this loaded Mac tonight. It was stopped after about 150 tests with no failures.
    The 46 tests covering the changed code (search rules, the new `halloween` rule, wide board) all passed.
- **Status files** (built 30 Dec, 02:51-03:08 UTC):
  - **Scoreboard:** 109 cells: KEPT 0, TESTING 93, DROPPED 16. 3429 forward trades (+19 since the last entry). No status changes.
  - **Wide forward test:** 29,200 trades. KEPT 0, STILL IN 8, TESTING 2020, DROPPED 150.
    - 1 variant newly dropped (the compact summary doesn't name it).
    - 2 newly STILL IN: S8 indices_1h vix_below_25 and vix_below_25|wide, 32 trades each over 15 signal days.
    - The S6 indices_1h variants are at 55-63 trades and the S8 base variants at 38.
    - All of this is progress, not evidence.
  - **Short-term daily trial:** all 10 cells TESTING, none at its first checkpoint (100 trades).
    - E21a 35 closed trades; B2 19; D1 14; E20 9; N3 9; B1 4; E22 3; C2 1; E24 0; L10 0.
  - **Lab virtual cells** (r25, r26, r33, r49, r50): X2501 etfs has 1 trade (-1.43R); the rest have none yet.
  - **Strategy library A-S:** file from 29 Dec 11:56. TESTING 37, DROPPED 6, KEPT 0.
- **+R leaderboard** (built from local files, so it leaves out the live-scanner paper trades the website adds):
  - H1 33 trades +7.1R; S21 stocks_filings 19 trades +6.5R; S33 etfs 6 trades +3.3R; X1701 19 trades +3.1R; D1 14 trades +3.0R.
  - Every one is under 100 trades: luck until judged.
  - All sources together: 3960 trades, -1005R.

### Refinement round 52 (X5201, development data only, in-sample walk-forward)

- **Idea:** a cross-market test of a CONSISTENT mechanism.
  - N4 is the Halloween effect (Bouman and Jacobsen 2002). Jacobsen and Visaltanachoti 2009 found it in most US sectors.
  - N4's frozen rule, unchanged, ran on the 120 equity ETFs of rounds 29 and 45 as Invest shares (no nightly fee), long only.
  - Buy at the first November open, sell at the last April close, 5 ATR stop. Menu: N4's own trend filter (2 variants).
  - Registered and committed before the run (0b140ce), with no-look-ahead tests (`tests/test_halloween_etf.py`).
  - The first launch was stopped by a time limit before it logged anything; the rerun is the only logged result.
- **Result** (bars before 2024):
  - Whole history, in-sample: +0.60R net over 2279 trades (trend variant +0.79R over 1371).
  - Walk-forward: **862 trades, but only 12 signal days** (one a year, 2011-2022, every ETF on the same day).
    - **+0.59R net** (+0.65R gross), 55% won.
    - 95% interval -0.22 to +1.42, so it includes zero. 100th percentile of random holds.
- **Verdict:** not a finalist, so no locked look.
  - It is cell 130 (strict level 0.99962).
  - As warned before the run, the 862 trades are really about 12 correlated bets on equities, one each winter.
  - The large average is mostly the equity premium over six-month holds in a bull decade. The timing beats random holds, but one year can swing it.
- **Joins virtual trading** under the lab rule (100+ walk-forward trades, positive net R): `validation/forward_lab_r52.json`, from 31 Dec 2026, frozen variant `trend`.
  - Its first signal is the last session of October 2027, and its first trades close in April 2028.
  - Its 20-signal-day judgement is about 20 years away. Never a trade call before then.

### Ranked list (test ladder rebuilt; BEST_STRATEGIES.md unchanged apart from the build time)

- Ranked: 1. B3 +0.137R, 2. N4 +0.118R, 3. ETF-TREND +0.098R, 4. E24 +0.039R, 5. C2 +0.032R, 6. B1 +0.025R, 7. X2501 +0.022R, 8. C3 +0.018R (promising, not confirmed), 9. TREND -0.173R (faded since 2010).
- Caveats: E24 and C2 have made only about +0.002R a trade since 2010; X2501 depends on 2025 and the T-bill ETFs; B3's replication leans on pre-2010 trades and one Mexican trade.
- **Nothing is proven: for every strategy the answer is still "no trade".**

## 2026-12-31 (Thu, UK run after the Wed 30 Dec US session; started 00:30 UTC)

- **Virtual trades** (website `/api/book/paper`, which answered tonight):
  - **Tue 29 Dec (settled; not readable in the last entry):** 97 logged, 42 filled, 55 not filled.
    - Filled total **-22.7R after costs** (-4.5R before).
    - By source: live scanner 24 trades -10.4R; forward-test copies (`fwd.*`) 15 trades -14.0R; rulebook (`rb.*`) 3 trades +1.7R.
    - Live scanner: S34 13 trades -8.1R (most stopped out); S32.base 2 trades +2.7R (CORN T2, PPLT T1 then time); the rest -0.2 to -1.4R each.
    - One day's trades: too few to judge.
  - **Wed 30 Dec:** 67 scanner setups logged, all still **open** at 00:30 UTC.
    - The morning catch-up run settles the previous weekday, so their results go in the next entry.
    - Markets: SLV, BNO and USO shorts; WEAT and UNG longs; IWM and EWU shorts; S34 longs on DIA, SPY, UNG and PPLT.
  - All virtual trades so far: 3379 settled, -0.249R a trade, -839.9R in total.
- **Plumbing:**
  - Re-ran Wednesday's scan (`scan(now=30 Dec 21:00 UTC, ttl=0)`, about 7 minutes): 67 setups. Each one appears once in the virtual-trade log.
    - Strategy, market, side, entry and stop all match, with one exception: three S34 market-entry setups (DIA, and UNG twice) differ by 0.1-0.25R.
    - That is because Yahoo revised the bars after the session. The journal keeps the levels it first logged (known issue).
  - Settled 29 Dec trades follow the rules. "T1 then stop" exits show 0.0R gross (half +1R, half -1R). The CORN T2 shows +2.07R gross because the limit filled at a better open.
  - Emails: every run on 30 Dec succeeded. There were no runs 11:00-13:30 UTC, before the US session.
  - Scan: the last 40 runs all succeeded.
  - Book: the last nightly job finished 30 Dec 04:17 UTC. Wednesday's job (23:15 UTC) hadn't run yet at 00:30, so the files are about 20 hours old (under the 30-hour limit).
  - No code was fixed.
- **Status files** (built 30 Dec 04:06-04:17 UTC):
  - **Scoreboard:** 109 cells: KEPT 0, TESTING 93, DROPPED 16. 3477 forward trades. No status changes.
  - **Wide forward test:** 29,598 trades: KEPT 0, STILL IN 8, TESTING 2020, DROPPED 150.
    - STILL IN: S6 indices_1h (4 variants, 55-63 trades, +0.06 to +0.14R so far) and S8 indices_1h (4 variants, 32-38 trades, +0.11 to +0.17R).
    - All of this is progress, not evidence.
  - **Short-term daily trial:** all 10 cells TESTING, none at its first checkpoint (100 trades).
    - E21a 35 closed trades; B2 19; D1 14; E20 9; N3 9; B1 4; E22 3; C2 1; E24 0; L10 0.
  - **Lab virtual cells:** X2501 etfs 1 trade (-1.43R); the rest have none yet. r52 (X5201) starts today; its first signal is October 2027.
  - **Strategy library A-S:** file from 30 Dec 16:16. TESTING 37, DROPPED 6, KEPT 0.
- **+R leaderboard** (website; 4178 trades, -1028R over every source):
  - Top: H1 33 trades +7.1R; S21 stocks_filings 19 trades +6.5R; live.S26.bias 7 trades +3.8R; X1701 19 trades +3.1R; S33 etfs 7 trades +3.0R; D1 14 trades +3.0R.
  - Every one is under 100 trades: luck until judged.

### Refinement round 53 (X5301 / X5302, development data only, in-sample walk-forward)

- **Idea:** a cross-market test of a CONSISTENT mechanism, B3, the #1 ranked strategy.
  - B3 is momentum rotation: hold the top 3 by 252-day return among markets above their 210-day average, re-ranked each month-end, 5 ATR stop.
  - Published basis: Richards 1997, Moskowitz and Grinblatt 1999, Asness, Moskowitz and Pedersen 2013.
  - B3 had only been run on index CFDs, plus commodities in round 21 (X2101, failed).
  - Its frozen rule, with code unchanged, ran as Invest shares on two sets: the 120 equity ETFs (X5301) and 176 ETFs across asset classes (X5302).
  - Registered and committed before the run (628e2ba). No new code.
- **Result** (bars before 2024):
  - Walk-forward: **0 record trades for both.** The rule trades a fold only when its earlier record has a positive lower bound, and that never happened, so it sat out every fold.
  - Whole history, in-sample only: X5301 349 trades +0.126R net (+0.159R gross); X5302 355 trades +0.086R net (+0.121R gross).
  - About 25 trades a year can't show a positive lower bound fold by fold.
- **Verdict:** not finalists, no locked look, and not added to virtual trading (no walk-forward record).
  - They are cells 131-132 (strict level 0.99962). Don't re-run them.
  - The positive whole-history figure is in-sample and mostly the equity premium in a bull market. It is not evidence.
- No library round tonight (Saturdays only). No new cell joins the short-term trial.

### Ranked list (test ladder rebuilt; unchanged)

- CONSISTENT: X2501, ETF-TREND, B3, E24, N4, C2, B1.
- Ranked: 1. B3 +0.137R, 2. N4 +0.118R, 3. ETF-TREND +0.098R, 4. E24 +0.039R, 5. C2 +0.032R, 6. B1 +0.025R, 7. X2501 +0.022R, 8. C3 +0.018R (promising, not confirmed), 9. TREND -0.173R (faded since 2010).
- Caveats: E24 and C2 have made only about +0.002R a trade since 2010; X2501 depends on 2025 and the T-bill ETFs; B3's replication leans on pre-2010 trades and one Mexican trade.
- **Nothing is proven: for every strategy the answer is still "no trade".**

## 2027-01-01 (Fri, New Year's Day; UK run after the Thu 31 Dec US session; started 00:31 UTC)

- **Virtual trades** (website `/api/book/paper`: it timed out twice and answered on the third try, about 01:30 UTC):
  - **Wed 30 Dec (settled):** 91 logged, 46 filled. Filled total **+8.2R after costs** (+18.9R before).
    - By source: live scanner 22 trades +9.3R; forward-test copies (`fwd.*`) 22 trades -2.0R; rulebook (`rb.*`) 2 trades +0.9R.
    - Best: fwd.S6 indices_1h, 4 index shorts, +7.7R. S32 IWM short (T2, +1.65R, base and bias copies). S24 / S26 BNO shorts (T2, about +1.4R each).
    - Worst: fwd.S7 etfs_1h (INDA stop -2.6R). live.S34 7 trades -1.4R.
  - **Thu 31 Dec (settled):** only 28 logged, 15 filled, **-8.1R after costs** (-6.6R before).
    - Almost all were BNO shorts from several ICT strategies (S24 / S25 / S26 / S43 / X702 / X1603: stops and T1-then-stop) plus EWU shorts closed on time.
    - These are one bet repeated, not independent trades.
  - Two days' trades: too few to judge.
  - All virtual trades so far: 3541 settled, -0.249R a trade, -882.9R in total.
- **Status change:** **S34 on cfd_proxies DROPPED** at its 30th trade (-0.317R a trade, 30 Dec). The live scanner skips strategies dropped on cfd_proxies, so S34 callouts stop.
- **Plumbing:**
  - The re-run of Thursday's scan (`scan(now=31 Dec 21:00 UTC, ttl=0)`) was stopped at its 20-minute limit. It usually takes about 7 minutes; Yahoo was answering 429 (rate limited) and two other Mac jobs (library forward, AI desk) were running. **The setup-by-setup check was not done tonight.**
  - Emails on 31 Dec: 14 of 16 runs succeeded. Two runs (15:27 and 19:10 UTC) were cancelled at the 20-minute job limit after slow Yahoo downloads. There were no runs 10:00-14:00 UTC.
  - Scan: the last 40 runs all succeeded. Book: the nightly job (dispatched 01:21 UTC) finished; files built 1 Jan 02:00-02:17 UTC.
  - The direct `data/bars.db` query was too slow while another job used it; the store loader worked. No code was fixed.
- **Status files** (built 1 Jan 02:00-02:17 UTC):
  - **Scoreboard:** 109 cells: KEPT 0, TESTING 92, DROPPED 17. 3621 forward trades.
  - **Wide forward test:** 32,274 trades: KEPT 0, STILL IN 8, TESTING 2002, DROPPED 168 (up from 150 two nights ago).
    - STILL IN: S6 indices_1h (4 variants, 63-71 trades, +0.16 to +0.25R so far) and S8 indices_1h (4 variants, 32-38 trades, +0.11 to +0.17R). Progress, not evidence.
  - **Short-term daily trial:** all 10 cells TESTING, none at its first checkpoint (100): E21a 36, B2 19, D1 14, E20 10, N3 9, B1 4, E22 4, C2 1, E24 0, L10 0.
  - **Lab virtual cells:** X2501 etfs 1 trade (-1.43R); the rest have none yet.
  - **Strategy library A-S:** file from 31 Dec 00:47. TESTING 40, DROPPED 6, KEPT 0.
- **+R leaderboard** (built locally; 4380 trades, -1089R over every source):
  - Top: S6 indices_1h 18 trades +10.4R; H1 35 trades +8.1R; S21 stocks_filings 19 trades +6.5R; live.S26.bias 10 trades +4.5R; live.S32.bias 6 trades +3.6R; S33 etfs 7 trades +3.0R; D1 14 trades +3.0R.
  - Every one is under 100 trades: luck until judged.

### Refinement round 54 (X5401, development data only, in-sample walk-forward)

- **Idea:** a cross-market test of E20, the dip-buy that held up on international indices.
  - Its frozen live rule, unchanged: RSI(2) under 10 above the 200-day average, 2.5 ATR stop, out on a close above the previous high, at most 5 days.
  - It ran on the 18 commodity futures as commodity CFDs, where it had never been run. Menu: VIX-below-25 filter on/off.
  - Published basis: Jegadeesh 1990; Lehmann 1990; Connors and Alvarez 2008.
  - Registered and committed before the run (355ffc8). The first launch was stopped by a time limit before it logged anything; the re-run is the only logged result.
- **Result** (bars 2000-2023):
  - Walk-forward: **0 record trades.** No variant was ever positive on earlier data, so it sat out every fold.
  - Whole history, in-sample only: 2213 trades, **+0.032R before costs, -0.036R after** (VIX filter: 1812 trades, +0.030R / -0.039R).
  - The dip-buy edge on commodities is about the size of the CFD cost. As warned before the run, commodities trend more than they revert.
- **Verdict:** not a finalist, no locked look, and not added to virtual trading (no walk-forward record).
  - It is cell 133 (strict level 0.99962). Don't re-run it.
- No library round (Saturdays only). Nothing joins the short-term trial.

### Ranked list (test ladder rebuilt; unchanged)

- CONSISTENT: X2501, ETF-TREND, B3, E24, N4, C2, B1.
- Ranked: 1. B3 +0.137R, 2. N4 +0.118R, 3. ETF-TREND +0.098R, 4. E24 +0.039R, 5. C2 +0.032R, 6. B1 +0.025R, 7. X2501 +0.022R, 8. C3 +0.018R (promising, not confirmed), 9. TREND -0.173R (faded since 2010).
- Caveats: E24 and C2 have made only about +0.002R a trade since 2010; X2501 depends on 2025 and the T-bill ETFs; B3's replication leans on pre-2010 trades and one Mexican trade.
- **Nothing is proven: for every strategy the answer is still "no trade".**
- **Deploy:** `python -m app.deploy` did not confirm the site was live within 20 minutes and was stopped (the network was unreliable tonight). The Strategies page may show last night's notes until the next deploy.

## 2027-01-02 (Sat; UK run after Fri 1 Jan, New Year's Day; started 00:30 UTC)

- **Virtual trades:** none new. US markets were shut on 1 Jan, so there was no session to log or check.
  - Thursday's trades were in the last entry. The setup-by-setup plumbing check was skipped (no new session).
- **Status files** (book job built 1 Jan 21:11-21:17 UTC, about 3 hours old):
  - **Scoreboard:** 109 cells: KEPT 0, TESTING 92, DROPPED 17. 3705 forward trades. No status changes since S34 cfd_proxies (30 Dec).
  - **Wide forward test:** 32,780 trades: KEPT 0, STILL IN 8, TESTING 2000, DROPPED 170 (up from 168).
    - STILL IN are the same as last night: S6 indices_1h (4 variants, 63-71 trades) and S8 indices_1h (4 variants, 32-38 trades). Progress, not evidence.
  - **Short-term daily trial** (built 1 Jan 21:23): all 10 cells TESTING, none at its first checkpoint (100). E21a 36, B2 19, D1 14, E20 10, N3 9, B1 4, E22 4, C2 1, E24 0, L10 0.
  - **Lab virtual cells:** X2501 etfs 1 trade (-1.43R), X2501 etfs_wide 1 trade (-1.09R); the rest have none yet. Too few to judge.
  - **Strategy library A-S** (built 2 Jan 00:26): 48 tests: TESTING 42, DROPPED 6, KEPT 0.
    - Dropped: L (insider selling + failed breakout, 41 trades, -0.04R net / +0.16R gross, two identical variants) and K (no-news gap fade on stocks, 4 variants, 35-66 trades, -0.49 to -0.71R net, negative before costs too).
    - r1's adjusted versions have 1 trade each.
- **+R leaderboard** (built locally; 4301 trades, -1118R over every source):
  - Top: S6 indices_1h 18 trades +10.4R; H1 35 trades +8.1R; S21 stocks_filings 19 trades +6.5R; S33 etfs 9 trades +5.1R; D1 14 trades +3.0R; X1701 20 trades +2.8R.
  - Every one is under 100 trades: luck until judged.

### Library round (Saturday): none written, on purpose

- Both drops lose in development before costs: K -0.043R gross over 1014 in-sample trades, L -0.160R gross over 3823.
  - A wider stop or Invest shares only fixes a cost problem. No tweak in `adjust.KNOWN` attacks a loss before costs.
  - L's live +0.16R gross comes from 41 trades. Building a version on that would be tuning on noise.
  - No r2 this week.

### Refinement round 55 (X5501, development data only, in-sample walk-forward)

- **Idea:** join two mechanisms that each held up on unseen data, with the condition written before looking.
  - E20's frozen dip-buy ran unchanged on X4101's 16 index CFDs, with the Halloween season (signal dated Nov-Apr) as a menu flag.
  - Published basis: Connors and Alvarez 2008; Jegadeesh 1990; Bouman and Jacobsen 2002.
  - Registered and committed before the run (a56b818), with a no-look-ahead test (`tests/test_dip_winter.py`).
  - Adding the flag leaves every earlier user's orders unchanged.
- **Result** (bars 2010-2023):
  - Walk-forward: **855 trades, +0.037R net** (+0.051R gross), 65% won.
    - 95% interval -0.03 to +0.10; the strict interval (0.99963) includes zero. 99th percentile of random holds.
    - Current pick: `winter`.
  - Whole history, in-sample only: all year 4063 trades +0.044R; winter half 1907 trades +0.064R.
  - The season lifts E20 a little. But the edge stays about the size of E20's own (~+0.04R), far below the 0.1R a trade needed to prove anything in a reasonable time.
  - 7 of 16 markets were negative in the record.
- **Verdict:** not a finalist, no locked look. It is cell 134.
  - It joins virtual trading under the lab rule (100+ walk-forward trades, positive net R): `validation/forward_lab_r55.json`, from Mon 4 Jan 2027, frozen variant `winter`.
  - It is silent May-October and overlaps E20's markets. Never a trade call before its 100-trade judgement.
- It is not a `research/strategies` plug-in, so it doesn't join the short-term trial. Don't re-run it.

### Ranked list (test ladder rebuilt; unchanged)

- CONSISTENT: X2501, ETF-TREND, B3, E24, N4, C2, B1.
- Ranked: 1. B3 +0.137R, 2. N4 +0.118R, 3. ETF-TREND +0.098R, 4. E24 +0.039R, 5. C2 +0.032R, 6. B1 +0.025R, 7. X2501 +0.022R, 8. C3 +0.018R (promising, not confirmed), 9. TREND -0.173R (faded since 2010).
- Caveats:
  - E24 and C2 have made only about +0.002R a trade since 2010.
  - X2501 depends on 2025 and the T-bill ETFs.
  - B3's replication leans on pre-2010 trades and one Mexican trade.
  - The account-level check: these rules are safer than holding SPY, not richer.
- **Nothing is proven: for every strategy the answer is still "no trade".**
- Tests: 1044 passed, 3 skipped.
