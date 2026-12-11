# Alternative data (2026-12-11 00:24)

Public information only. Nothing here is a trading signal: a pattern becomes one only after a pre-registered setup passes on it (`EVENTS.md`, `VALIDATION.md`). The stock list is today's Nasdaq-100 members (survivorship bias).

| Feed | Rows | Public dates | Notes |
|---|---|---|---|
| events | 2989 | 2001-12-13 to 2027-12-22 | Scheduled releases: a risk filter, not a direction. CPI / jobs / PPI / JOLTS from bls.gov, GDP / PCE from bea.gov, retail sales / durable goods / housing starts from census.gov, FOMC decisions from federalreserve.gov (its calendar page covers the last ~5 years and the next year), earnings dates from Yahoo. |
| insider | 70374 | 2006-01-03 to 2026-09-30 | SEC Form 4, open-market purchases (P) and sales (S) only. Public date = filing date. Mega-cap insiders rarely buy on the open market, so purchases are few. |
| congress | 5323 | 2014-01-07 to 2026-12-08 | House periodic transaction reports, electronic filings only (scanned paper filings skipped; no Senate). Public date = filing date; members have up to 45 days to file. Amounts are ranges. |
| contracts | 16430 | 2007-10-06 to 2026-12-28 | USAspending contract transactions of $10M or more. Public date = action date + 90 days (Defense) or + 5 days (other agencies), a conservative assumption: USAspending has no publication date. |

## Fetches

19293 fetches logged, 3923 failed.

| Feed | Item | Error |
|---|---|---|
| contracts | ROP 2009 | HTTPSConnectionPool(host='api.usaspending.gov', port=443): Read timed out. (read timeout=60) |
| contracts | NOC 2026 | 504 Server Error: Gateway Time-out for url: https://api.usaspending.gov/api/v2/search/spending_by_tr |
| contracts | NUE 2025 | 504 Server Error: Gateway Time-out for url: https://api.usaspending.gov/api/v2/search/spending_by_tr |
| contracts | NUE 2026 | 504 Server Error: Gateway Time-out for url: https://api.usaspending.gov/api/v2/search/spending_by_tr |
| contracts | NVDA 2026 | HTTPSConnectionPool(host='api.usaspending.gov', port=443): Read timed out. (read timeout=60) |
| contracts | AMT 2025 | HTTPSConnectionPool(host='api.usaspending.gov', port=443): Read timed out. (read timeout=60) |
| contracts | T 2025 | HTTPSConnectionPool(host='api.usaspending.gov', port=443): Read timed out. (read timeout=60) |
| contracts | AVGO 2026 | HTTPSConnectionPool(host='api.usaspending.gov', port=443): Read timed out. (read timeout=60) |
| contracts | CNC 2025 | 504 Server Error: Gateway Time-out for url: https://api.usaspending.gov/api/v2/search/spending_by_tr |
| contracts | CL 2025 | 504 Server Error: Gateway Time-out for url: https://api.usaspending.gov/api/v2/search/spending_by_tr |
| contracts | CMCSA 2026 | 504 Server Error: Gateway Time-out for url: https://api.usaspending.gov/api/v2/search/spending_by_tr |
| contracts | CRWD 2025 | 503 Server Error: Service Unavailable for url: https://api.usaspending.gov/api/v2/search/spending_by |
| contracts | KHC 2025 | 504 Server Error: Gateway Time-out for url: https://api.usaspending.gov/api/v2/search/spending_by_tr |
| contracts | LIN 2026 | HTTPSConnectionPool(host='api.usaspending.gov', port=443): Read timed out. (read timeout=60) |
| contracts | LMT 2025 | HTTPSConnectionPool(host='api.usaspending.gov', port=443): Read timed out. (read timeout=60) |

## Insider open-market purchases by stock

AMZN 103, NFLX 95, RSG 86, INTC 85, TSLA 62, PANW 53, ADI 40, TMUS 36, AVGO 33, AMAT 30, MSFT 29, SPG 28, NVDA 24, MRVL 22, AAPL 22, AMD 19, ADBE 18, QCOM 16, TXN 14, CRWD 14, AMGN 10, CSCO 9, GILD 8, MU 7, AON 6, BSX 6, COST 6, SYK 5, BKNG 5, PEP 5, WELL 4, INTU 4, TSCO 4, PFE 3, BX 3, ELV 3, LRCX 3, GOOGL 3, UBER 3, IBKR 3, VST 3, ECL 2, CVNA 2, ISRG 2, ETN 2, VRSN 2, CME 1, CRM 1, TFC 1, HONA 1, KDP 1, MSCI 1, ED 1, DVN 1, MO 1, AMT 1, AME 1, CEG 1, LIN 1, CNP 1, IR 1, ETR 1, FISV 1, FIS 1

## Congress: most active filers in the universe stocks

Josh Gottheimer 754, Kathy Manning 174, Cleo Fields 174, Gilbert Cisneros 169, Harriet Hageman 159, Thomas MacArthur 146, Lisa McClain 122, Marjorie Taylor Greene 110, Rob Bresnahan 106, Jared Moskowitz 100
