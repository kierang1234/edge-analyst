# Quality-value-growth screen (from the user's book list, 22 Nov 2026)

A long-term stock screen that combines Greenblatt (magic formula), Graham (margin of safety), Buffett / Hagstrom (business
quality, low debt), Fisher and Lynch (growth at a sensible price), O'Glove (earnings quality), and Richard / Einhorn
(governance and fraud red flags). It is for investing (months to years), not for the same-day trades.

**Status: untested.** No win rate or return is claimed. Fundamentals as of today can't be used to test past years
(look-ahead), so a fair test needs point-in-time data (the SEC's quarterly financial statement data sets, 2009 on, by
filing date). Until that test is done, treat the screen as a shortlist generator, not a signal.

Finviz's robots.txt disallows automated use of its screener, so Edge Analyst never fetches it. Set these filters by hand
in Finviz (Screener, then the Descriptive / Fundamental / Technical tabs). Names are Finviz's labels.

## 1. Universe and liquidity (Graham: defensive; avoid micro-caps)
- Country: USA. Market Cap: +Mid (over $2bn). Average Volume: Over 500K. Price: Over $5.
- Sector: run it once per sector, skipping Financial and Utilities: the magic formula's measures don't fit banks and
  regulated utilities (Greenblatt excludes them).

## 2. Cheap: margin of safety (Greenblatt earnings yield, Graham, Buffett)
- EV/EBITDA: Under 12 (closest Finviz match to Greenblatt's EBIT / enterprise value).
- P/E: Under 20, and Forward P/E: Under 18.
- P/FCF: Under 20 (also forces positive free cash flow: O'Glove).

## 3. Good business (Greenblatt return on capital, Buffett / Hagstrom quality)
- ROI: Over +15% (Finviz's closest to return on invested capital).
- ROE: Over +15%.
- Operating Margin: Over 10%. Gross Margin: Over 30% (pricing power: a moat sign).

## 4. Strong balance sheet (Graham, Hagstrom risk management, Richard on AIG)
- Debt/Equity: Under 0.5. Current Ratio: Over 1.5.

## 5. Growth at a sensible price (Fisher, Lynch)
- EPS growth past 5 years: Over 10%. Sales growth past 5 years: Over 5%.
- EPS growth next year: Positive (>0%).
- PEG: Under 1.5 (Lynch's growth-for-the-price check).

## 6. Insiders on your side (ties in with S21 / S3)
- Insider Transactions: Positive (>0%). Insider Ownership: Over 1% (management with skin in the game: Fisher, Buffett).

## 7. Rank the survivors (Greenblatt's method)
Sort the list by EV/EBITDA (lowest first) and note each stock's ROI rank (highest first). Add the two ranks; the lowest
combined scores are the magic-formula picks. Greenblatt holds 20 to 30 of them, buying a few at a time, and keeps each
about a year.

## 8. Before buying any name: the manual checklist (no screener can do these)
Each must be a clear yes; one no means skip.
1. **Earnings quality (O'Glove):** operating cash flow at or above net income over the last 3 years; receivables and
   inventory not growing much faster than sales; no repeated "one-time" charges; no recent change of auditor or of
   accounting methods.
2. **Normalised earnings:** profit still looks good after removing one-offs (asset sales, tax benefits, restructuring).
3. **Moat (Buffett, Fisher):** a reason competitors can't take the margins: brand, switching costs, network, scale, patents.
4. **Management (Fisher):** a long-term plan they have delivered on; straight talk in shareholder letters about mistakes;
   reasonable pay; insiders buying, not just selling.
5. **Governance (Richard, Einhorn):** an independent board; CEO is not also an unchecked chair with no oversight; no
   opaque off-balance-sheet risk; disclosures you can understand. Too good to be true means dig deeper.
6. **Scuttlebutt (Fisher, Lynch):** you understand the product; customers, staff or suppliers (reviews, news, your own
   use) back up the story.
7. **Contrarian check (Lynch, Graham):** if it's cheap, know why, and why that reason is temporary.

## 9. Holding rules
- Diversify: 15 to 30 names, no more than 10% in one (Graham, Greenblatt); Fisher's concentration only once you've done
  the checklist work on each.
- Review once a quarter when results come out; sell if a checklist item turns into a no, not because the price moved.
- Patience: Greenblatt notes the formula can lag the market for two or three years at a time.
