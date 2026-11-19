# Alternative data (2026-11-19 08:34)

Public information only. Nothing here is a trading signal: a pattern becomes one only after a pre-registered setup passes on it (`EVENTS.md`, `VALIDATION.md`). The stock list is today's Nasdaq-100 members (survivorship bias).

| Feed | Rows | Public dates | Notes |
|---|---|---|---|
| events | 2986 | 2002-02-13 to 2027-12-22 | Scheduled releases: a risk filter, not a direction. CPI / jobs / PPI / JOLTS from bls.gov, GDP / PCE from bea.gov, retail sales / durable goods / housing starts from census.gov, FOMC decisions from federalreserve.gov (its calendar page covers the last ~5 years and the next year), earnings dates from Yahoo. |
| insider | 63972 | 2006-01-03 to 2026-09-30 | SEC Form 4, open-market purchases (P) and sales (S) only. Public date = filing date. Mega-cap insiders rarely buy on the open market, so purchases are few. |
| congress | 5069 | 2014-01-07 to 2026-11-16 | House periodic transaction reports, electronic filings only (scanned paper filings skipped; no Senate). Public date = filing date; members have up to 45 days to file. Amounts are ranges. |
| contracts | 101 | 2009-01-28 to 2026-10-12 | USAspending contract transactions of $10M or more. Public date = action date + 90 days (Defense) or + 5 days (other agencies), a conservative assumption: USAspending has no publication date. |

## Fetches

6828 fetches logged, 28 failed.

| Feed | Item | Error |
|---|---|---|
| contracts | GOOGL 2025 | ('Connection aborted.', TimeoutError(60, 'Operation timed out')) |
| contracts | INTC 2026 | HTTPSConnectionPool(host='api.usaspending.gov', port=443): Read timed out. (read timeout=60) |
| contracts | NVDA 2026 | ('Connection aborted.', TimeoutError(60, 'Operation timed out')) |
| contracts | ISRG 2025 | HTTPSConnectionPool(host='api.usaspending.gov', port=443): Read timed out. (read timeout=60) |
| contracts | MU 2026 | ('Connection aborted.', TimeoutError(60, 'Operation timed out')) |
| contracts | AMZN 2026 | ('Connection aborted.', TimeoutError(60, 'Operation timed out')) |
| contracts | GOOGL 2025 | HTTPSConnectionPool(host='api.usaspending.gov', port=443): Read timed out. (read timeout=60) |
| contracts | INTU 2026 | HTTPSConnectionPool(host='api.usaspending.gov', port=443): Read timed out. (read timeout=60) |
| contracts | AVGO 2025 | ('Connection aborted.', OSError(49, "Can't assign requested address")) |
| contracts | AVGO 2026 | HTTPSConnectionPool(host='api.usaspending.gov', port=443): Max retries exceeded with url: /api/v2/se |
| calendar | earnings GOOGL | Failed to perform, curl: (28) Operation timed out after 903695 milliseconds with 0 bytes received. S |
| calendar | earnings QCOM | Failed to perform, curl: (28) Operation timed out after 992143 milliseconds with 0 bytes received. S |
| calendar | earnings INTC | Failed to perform, curl: (28) Operation timed out after 991325 milliseconds with 0 bytes received. S |
| calendar | earnings TXN | Failed to perform, curl: (28) Operation timed out after 931739 milliseconds with 0 bytes received. S |
| calendar | earnings ADI | Failed to perform, curl: (28) Operation timed out after 581674 milliseconds with 0 bytes received. S |

## Insider open-market purchases by stock

AMZN 103, NFLX 95, INTC 85, TSLA 62, PANW 53, ADI 40, TMUS 36, AVGO 33, AMAT 30, MSFT 29, NVDA 24, MRVL 22, AAPL 22, AMD 19, ADBE 18, QCOM 16, CRWD 14, TXN 14, AMGN 10, CSCO 9, GILD 8, MU 7, COST 6, PEP 5, BKNG 5, INTU 4, LRCX 3, GOOGL 3, ISRG 2

## Congress: most active filers in the universe stocks

Josh Gottheimer 754, Kathy Manning 174, Cleo Fields 174, Gilbert Cisneros 169, Thomas MacArthur 146, Lisa McClain 122, Marjorie Taylor Greene 110, Rob Bresnahan 106, Jared Moskowitz 100, Thomas Suozzi 91
