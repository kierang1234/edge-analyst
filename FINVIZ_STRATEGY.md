# The Combined Playbook: Finviz screening built from 11 investing books

Not personalized financial advice. These are general screening rules. Position sizing and fit are your call.

## The idea in one paragraph

The books split into three jobs. **Greenblatt, Graham, Buffett, Hagstrom** say *what to buy*: high return on capital at a high earnings yield, with a margin of safety. **Fisher and Lynch** say *what kind of growth is worth paying for*: growth that's understandable, under-owned and fairly priced (PEG). **O'Glove, Richard, Einhorn** say *what to throw out*: earnings that aren't backed by cash, opaque balance sheets, and governance that concentrates power. Finviz does the first two jobs well. It can't do the third, so the Python tool (`quantscreen`) does it. Then the volume-breakout layer times the entry.

```
Finviz screen (1-5)  ──►  quantscreen screen --file   ──►  Phase 2 qualitative   ──►  Entry timing
 cheap + high-quality        Magic-formula rank             (Fisher / Richard /        (Screen 5 / V8
 universe                    O'Glove cleanse                 Einhorn checklist)          trigger)
                             safety net + flow
```

---

## Screen 1: "Magic Formula Compounders" (Greenblatt + Buffett + Graham)
**For:** long-term core holdings (1+ year). **Returned 28 names on 2026-10-26.**

| Filter | Setting | Why (book) |
|---|---|---|
| Market Cap | +Mid (over $2B) | Greenblatt excludes small, illiquid names |
| Country | USA | Cleaner financial statements |
| P/E | Profitable (>0) | No earnings, no earnings yield |
| Return on Invested Capital | Over +15% | Greenblatt's "good business"; your Phase 1 rule |
| Return on Equity | Over +15% | Buffett's consistent high returns |
| EV/EBITDA | Under 15 | Earnings yield ≥ ~6.7%: Greenblatt's "cheap" |
| Price/Free Cash Flow | Under 25 | Cash-backed valuation (O'Glove, Buffett) |
| Current Ratio | Over 1.5 | Graham's defensive liquidity |
| Debt/Equity | Under 0.5 | Hagstrom/Buffett: low debt, resilient balance sheet |
| Short Float | Under 10% | Einhorn: heavy short interest = someone found a problem |

[Open Screen 1](https://finviz.com/screener.ashx?v=111&f=cap_midover,geo_usa,fa_pe_profitable,fa_roi_o15,fa_roe_o15,fa_evebitda_u15,fa_pfcf_u25,fa_curratio_o1.5,fa_debteq_u0.5,sh_short_u10)

Then rank. Finviz can't compute Greenblatt's rank, so run the list through `quantscreen screen` and sort by **Magic rank**. That's the earnings-yield rank plus the return-on-capital rank, with Financials and Utilities excluded per Greenblatt.

## Screen 2: "GARP Growth" (Lynch + Fisher)
**For:** medium to long-term growth (3 months to years). **Returned 43 names.**

| Filter | Setting | Why (book) |
|---|---|---|
| Market Cap | +Small (over $300M) | Lynch's fast growers are often smaller companies |
| PEG | Under 2 (enforce < 1.5 in Python) | Lynch's core valuation rule |
| EPS Growth Next 5 Years | Over 15% | Fisher: long runway of growth |
| Sales Growth Qtr/Qtr | Over 10% | Real demand, not just buybacks |
| EPS Growth Qtr/Qtr | Over 15% | Earnings acceleration |
| Return on Equity | Over +15% | Growth that earns its keep |
| Gross Margin | Over 40% | Fisher: above-average margins = pricing power / moat |
| Debt/Equity | Under 0.5 | Lynch avoids debt-funded growth |
| Price | Over $10 · Avg Volume over 300K | Tradeable |

[Open Screen 2](https://finviz.com/screener.ashx?v=111&f=cap_smallover,geo_usa,fa_peg_u2,fa_estltgrowth_o15,fa_salesqoq_o10,fa_epsqoq_o15,fa_roe_o15,fa_grossmargin_o40,fa_debteq_u0.5,sh_price_o10,sh_avgvol_o300)

Lynch add-on: sort by **Institutional Ownership**, lowest first. The under-owned names are where his "before Wall Street catches on" edge lives.

## Screen 3: "Contrarian Value" (Graham + Lynch's *Beating the Street*)
**For:** out-of-favour quality, with a long holding period. **Returned 8 names.**

| Filter | Setting | Why (book) |
|---|---|---|
| P/E | Under 15 | Graham's defensive-investor ceiling |
| P/B | Under 2 | Asset-backed safety floor |
| Price/FCF | Under 15 | Cash confirms the cheapness |
| Current Ratio | Over 1.5 · Debt/Eq under 0.5 | Survives the setback |
| ROE | Over +10% | Still a real business, not a melting ice cube |
| 52-Week High/Low | 20% or more below High | Lynch: sentiment overly negative |

[Open Screen 3](https://finviz.com/screener.ashx?v=111&f=cap_smallover,geo_usa,fa_pe_u15,fa_pb_u2,fa_pfcf_u15,fa_curratio_o1.5,fa_debteq_u0.5,fa_roe_o10,ta_highlow52w_b20h)

This is the screen most exposed to value traps, so the O'Glove cleanse matters most here.

## Screen 4: "Breakout Trigger": the backtested V8 rule
**For:** short-term entries (1–8 weeks), and timing entries into names from Screens 1–3. **Run after 3:30pm ET or after the close.** Before then, Finviz's Relative Volume compares a partial day against a full one and misses breakouts.

| Filter | Setting | Why |
|---|---|---|
| Relative Volume | Over 2 (the backtest used 3) | Institutional volume surge |
| 50-Day High/Low | New High | Price confirms: a breakout, not just noise |
| Earnings & Revenue Surprise | Positive (>0%) | The revision proxy that **worked** in the backtest |
| 200-Day SMA | Price above | Never buy breakouts inside a primary downtrend |
| Market Cap +Small · Price > $10 · Avg Volume > 500K | | Liquidity |

[Open Screen 4](https://finviz.com/screener.ashx?v=111&f=cap_smallover,sh_avgvol_o500,sh_price_o10,sh_relvol_o2,ta_highlow50d_nh,fa_epsrev_ep,ta_sma200_pa)

The strongest setup is when a name from Screens 1–3 appears in Screen 4. That's a quality business getting an institutional bid.

---

## What the backtest says (2015–2026, 66 liquid US stocks, results/backtest_summary.csv)

60-trading-day hold, entry at next day's open:

| Signal | Trades | Win rate | Mean return | Beat SPY |
|---|---|---|---|---|
| **Buy any day (baseline)** | 35,260 | 62.4% | +6.5% | 54.1% |
| RVOL ≥ 3 | 1,674 | 62.0% | +6.6% | 53.1% |
| RVOL ≥ 3 + up day + analyst upgrades/PT raises | 532 | 62.8% | +5.2% | 53.8% |
| ...+ above 8 & 20 EMA (your full original rule) | 488 | 62.5% | +4.9% | 53.3% |
| RVOL ≥ 3 + up day + **new 50-day closing high** | 559 | 63.5% | +7.2% | 56.0% |
| **...+ positive earnings surprise (V8)** | **465** | **65.8%** | **+6.7%** | **58.1%** |

What this changes in the strategy:
1. **RVOL alone isn't an edge.** Volume without a price breakout behaves like a random day. Require a new 50-day closing high.
2. **Earnings beats beat analyst upgrades** as the "positive revisions" filter. Upgrades often arrive *after* the move.
3. **The edge is modest and inconsistent:** V8 won under 50% of the time in 2021, 2022, 2025 and 2026. Treat it as timing on top of fundamentals, not as a standalone system.
4. **Stops are insurance, not an edge.** No stop rule raised the return or the win rate. What they buy is protection from big losses. V8 with a 60-day hold, fixed stops set at the signal close (results/stops/):

   | Stop | Win rate | Mean return | Return ÷ volatility | Trades losing > 15% | Worst 5% of trades |
   |---|---|---|---|---|---|
   | None (time exit) | 65.8% | +6.7% | 0.30 | 11.6% | −24.6% |
   | **Below min(20-EMA, 10-day swing low), max 12%** | 56.8% | +5.5% | 0.27 | **1.1%** | **−12.0%** |
   | Below 50-day SMA | 58.7% | +5.9% | 0.27 | 9.7% | −19.2% |
   | 3× ATR(14) below entry | 53.6% | +5.6% | 0.26 | 5.6% | −15.7% |
   | 2× ATR(14) below entry | 41.1% | +4.3% | 0.22 | 1.1% | −11.3% |

   - **Wider is not better.** The 50-day-SMA stop costs almost as much return as the 20-EMA stop but keeps most of the large losses. After a breakout the 50-day average is often 15–30% below the price.
   - **Best trade-off: the original stop.** Below the 20-EMA or swing low, capped at 12% risk, it cuts trades losing more than 15% from about 1 in 9 to about 1 in 90, at a cost of about 1.1 points of return per trade.
   - **The 2× ATR stop is too tight.** Most trades get stopped out (57%) before the move plays out.
   - **The alternative to a stop** is a smaller position with no stop, accepting that about 1 in 9 trades loses more than 15%.
   - **Trailing stops did worse than any fixed stop** (results/trailing/). V8, 60-day hold:

     | Stop | Win rate | Mean return | Trades stopped out | Average time in trade |
     |---|---|---|---|---|
     | None | 65.8% | +6.7% | 0% | ~88 calendar days |
     | Fixed: 20-EMA / swing low, 12% cap | 56.8% | +5.5% | 34% | ~70 days |
     | Trailing: exit after a close below the 20-EMA | 50.3% | +2.6% | 97% | ~35 days |
     | Trailing: chandelier, 3× ATR below the highest high | 45.0% | +1.5% | 98% | ~29 days |

     Almost every trade gets shaken out within about a month, at a small gain or a scratch. These breakouts make their money by holding through the normal pullbacks that a trailing stop sells into. So the 30–60 day window and a trailing stop work against each other. If you trail, you're really running a 3–5 week trade. **For this signal: use the fixed initial stop, and don't trail it.**
5. **Caveat: survivorship bias.** The universe is today's surviving large caps, so every row, including the baseline, is flattered. The *differences between rows* are the useful part.

---

## Red-flag elimination (O'Glove + Richard + Einhorn), run on every candidate

`quantscreen` does these automatically (the `O'Glove` column):
- **Net income vs free cash flow**, TTM and 3-year cumulative, after stripping one-off gains (normalized earnings). If net income exceeds FCF *and* operating cash flow doesn't cover core earnings, the stock fails.
- **Sloan accruals ratio** (net income minus operating cash flow, over assets): over 10% fails.
- **Receivables or inventory outgrowing revenue**: over 15 points and over 1.25× revenue growth fails.
- **Tax-rate-driven EPS:** an effective tax rate dropping more than 8 points gets a warning.
- **Non-operating income doing the lifting:** net income more than 15% above after-tax operating income.

These you check yourself (Phase 2), straight from the books:

**Fisher's scuttlebutt (pick the 6 that matter most):**
1. Is there a market large enough for years of sales growth?
2. Is R&D or reinvestment producing new products, or just maintenance?
3. Are margins above the industry's, and holding?
4. Is there management depth beyond one star CEO?
5. Does management talk candidly when things go wrong?
6. Would customers or suppliers you could talk to say this company is getting stronger?

**Richard / Einhorn governance tripwires (any one means dig deeper; two means pass):**
- CEO who is also chair, with a weak or long-tenured board (AIG's Greenberg)
- Revenue or profit from complex instruments, related parties or off-balance-sheet entities you can't explain in two sentences
- Growing gap between GAAP and "adjusted" earnings, or a new adjusted metric each year
- Auditor change, restatement, late filing, or a CFO departure near reporting dates
- Management attacking short-sellers instead of answering their numbers (Allied Capital)
- Fair-value or "mark-to-model" assets that are large relative to equity

## Portfolio rules (where the books disagree, and the compromise)

| Topic | Greenblatt / Graham | Fisher / Buffett | This playbook |
|---|---|---|---|
| Positions | 20–30, diversified | Concentrated, under 10–12 | **Core: 15–20 names** from Screens 1–3 that pass Phase 2. **Tactical: up to 5** from Screen 4 |
| Holding | ~1 year, then re-rank | Indefinitely while thesis holds | Core: review yearly, **sell on thesis break or O'Glove FAIL**, not on price. Tactical: 1–8 weeks |
| Rebalance | Annual | Rarely | Core yearly. Tactical uses exits from the trade plan |
| Entry | Any time | When the price is right | Prefer core buys on a Screen 4 trigger or a structural-support test |

Emotional discipline (Graham, Lynch, Buffett): write the thesis in two sentences before buying. Sell only when *those sentences* stop being true.

## Weekly workflow (about 30 minutes)

1. **Monday:** run Screens 1–3 and copy the tickers into `watchlist.txt`. Finviz Elite users can export the CSV.
2. `python -m quantscreen screen --file watchlist.txt --out ranked.csv`: Magic rank, O'Glove, safety net, trend and levels.
3. Drop anything marked **FAIL**. Take the top 5–10 by Magic rank, or by PEG for Screen 2 names, into Phase 2. Paste a ticker to Claude for the full two-phase verdict.
4. **Daily after 3:30pm ET:** run Screen 4. Any overlap with your Phase 2-approved list is an entry candidate. Run `python -m quantscreen analyze TICKER` for order flow, options positioning and exact levels.
