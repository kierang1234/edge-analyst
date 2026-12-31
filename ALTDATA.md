# Alternative data (2026-12-31 15:34)

Public information only. Nothing here is a trading signal: a pattern becomes one only after a pre-registered setup passes on it (`EVENTS.md`, `VALIDATION.md`). The stock list is today's Nasdaq-100 members (survivorship bias).

| Feed | Rows | Public dates | Notes |
|---|---|---|---|
| events | 2994 | 2002-04-15 to 2027-12-22 | Scheduled releases: a risk filter, not a direction. CPI / jobs / PPI / JOLTS from bls.gov, GDP / PCE from bea.gov, retail sales / durable goods / housing starts from census.gov, FOMC decisions from federalreserve.gov (its calendar page covers the last ~5 years and the next year), earnings dates from Yahoo. |
| insider | 75881 | 2006-01-03 to 2026-12-30 | SEC Form 4, open-market purchases (P) and sales (S) only. Public date = filing date. Mega-cap insiders rarely buy on the open market, so purchases are few. |
| congress | 7660 | 2014-01-07 to 2026-12-28 | House periodic transaction reports, electronic filings only (scanned paper filings skipped; no Senate). Public date = filing date; members have up to 45 days to file. Amounts are ranges. |
| contracts | 16599 | 2007-10-06 to 2027-01-03 | USAspending contract transactions of $10M or more. Public date = action date + 90 days (Defense) or + 5 days (other agencies), a conservative assumption: USAspending has no publication date. |

## Fetches

23240 fetches logged, 3925 failed.

| Feed | Item | Error |
|---|---|---|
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
| contracts | GOOGL 2025 | HTTPSConnectionPool(host='api.usaspending.gov', port=443): Read timed out. (read timeout=60) |
| contracts | WM 2026 | HTTPSConnectionPool(host='api.usaspending.gov', port=443): Read timed out. (read timeout=60) |

## Insider open-market purchases by stock

AMZN 103, NFLX 95, INTC 86, RSG 86, TSLA 62, PANW 53, ADI 41, SPG 39, TMUS 36, COHR 36, AVGO 33, AMAT 30, MSFT 29, NVDA 24, AAPL 22, MRVL 22, AMD 19, ADBE 18, AMT 16, QCOM 16, CRWD 14, TXN 14, NBIS 11, AMGN 10, PEP 9, CSCO 9, GILD 8, MU 7, ETN 7, BX 6, AON 6, BSX 6, COST 6, IBKR 6, DAL 6, BKNG 5, SYK 5, WMB 4, VRSN 4, INTU 4, CVNA 4, WELL 4, TSCO 4, ELV 4, FIS 3, LRCX 3, GOOGL 3, HOOD 3, ROK 3, ACN 3, PFE 3, WDC 3, ECL 3, BA 3, CRH 3, VST 3, UBER 3, GEV 3, PLTR 3, ISRG 2, ED 2, MCHP 2, ALNY 2, FICO 2, CAT 2, TFC 2, MELI 2, EME 2, KDP 2, BRK-B 2, DVN 1, CRM 1, CME 1, MO 1, CRL 1, ORCL 1, ETR 1, MSCI 1, LIN 1, CNP 1, HONA 1, FISV 1, AME 1, IR 1, CEG 1, PCG 1, SMCI 1, KMI 1, ECHO 1, XYL 1, CLX 1, BKR 1, CVS 1, AKAM 1, PLD 1, CL 1, TJX 1, URI 1, CPRT 1, CMI 1, CIEN 1

## Congress: most active filers in the universe stocks

Lucia Kay Ms McBath 2183, Josh Gottheimer 763, Gilbert Cisneros 205, Kathy Manning 174, Cleo Fields 174, Harriet Hageman 159, Thomas MacArthur 146, Jared Moskowitz 127, Lisa McClain 122, Kevin Hern 119
