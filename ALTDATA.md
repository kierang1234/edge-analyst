# Alternative data (2026-11-22 02:49)

Public information only. Nothing here is a trading signal: a pattern becomes one only after a pre-registered setup passes on it (`EVENTS.md`, `VALIDATION.md`). The stock list is today's Nasdaq-100 members (survivorship bias).

| Feed | Rows | Public dates | Notes |
|---|---|---|---|
| events | 2986 | 2002-02-13 to 2027-12-22 | Scheduled releases: a risk filter, not a direction. CPI / jobs / PPI / JOLTS from bls.gov, GDP / PCE from bea.gov, retail sales / durable goods / housing starts from census.gov, FOMC decisions from federalreserve.gov (its calendar page covers the last ~5 years and the next year), earnings dates from Yahoo. |
| insider | 553735 | 2006-01-03 to 2026-09-30 | SEC Form 4, open-market purchases (P) and sales (S) only. Public date = filing date. Mega-cap insiders rarely buy on the open market, so purchases are few. |
| congress | 20286 | 2014-01-07 to 2026-11-19 | House periodic transaction reports, electronic filings only (scanned paper filings skipped; no Senate). Public date = filing date; members have up to 45 days to file. Amounts are ranges. |
| contracts | 13710 | 2007-10-06 to 2026-11-24 | USAspending contract transactions of $10M or more. Public date = action date + 90 days (Defense) or + 5 days (other agencies), a conservative assumption: USAspending has no publication date. |

## Fetches

19886 fetches logged, 1691 failed.

| Feed | Item | Error |
|---|---|---|
| contracts | ADP 2011 | ('Connection aborted.', RemoteDisconnected('Remote end closed connection without response')) |
| contracts | AME 2022 | ('Connection aborted.', RemoteDisconnected('Remote end closed connection without response')) |
| contracts | APP 2008 | ('Connection aborted.', RemoteDisconnected('Remote end closed connection without response')) |
| contracts | ADP 2012 | ('Connection aborted.', RemoteDisconnected('Remote end closed connection without response')) |
| contracts | AME 2023 | ('Connection aborted.', RemoteDisconnected('Remote end closed connection without response')) |
| contracts | APP 2009 | ('Connection aborted.', RemoteDisconnected('Remote end closed connection without response')) |
| contracts | ADP 2019 | ('Connection aborted.', RemoteDisconnected('Remote end closed connection without response')) |
| contracts | AME 2024 | ('Connection aborted.', RemoteDisconnected('Remote end closed connection without response')) |
| contracts | ADP 2020 | ('Connection aborted.', RemoteDisconnected('Remote end closed connection without response')) |
| contracts | APP 2010 | ('Connection aborted.', RemoteDisconnected('Remote end closed connection without response')) |
| contracts | APO 2007 | ('Connection aborted.', RemoteDisconnected('Remote end closed connection without response')) |
| contracts | ADP 2021 | ('Connection aborted.', RemoteDisconnected('Remote end closed connection without response')) |
| contracts | APP 2011 | ('Connection aborted.', RemoteDisconnected('Remote end closed connection without response')) |
| contracts | APO 2008 | ('Connection aborted.', RemoteDisconnected('Remote end closed connection without response')) |
| contracts | CNC 2017 | ('Connection aborted.', RemoteDisconnected('Remote end closed connection without response')) |

## Insider open-market purchases by stock

ED 1983, BLK 614, REGN 551, TDG 505, ABT 383, SPG 329, RSG 324, AKAM 298, AZO 278, GE 249, CCI 226, EQT 220, FAST 220, DXCM 218, KMI 205, OXY 203, APO 176, KDP 172, MDT 154, CPRT 154, BAC 151, RCL 138, D 137, T 136, VST 133, PSX 129, MS 124, COIN 121, TYL 118, PSA 117, FCX 116, HCA 107, CHTR 105, JPM 105, TEL 104, AMZN 103, PM 102, AXP 101, CME 100, ECHO 98, NRG 97, ECL 95, NFLX 95, DAL 94, APP 91, PNC 90, USB 89, WFC 86, INTC 85, BSX 84, DELL 83, LYV 83, DLTR 80, CAT 78, WMT 78, FIX 77, BX 76, SLB 75, C 73, CRM 71, F 71, FDX 69, MLM 68, FITB 68, CVNA 66, VRSN 64, SNDK 63, GWW 63, WMB 62, TSLA 62, IBKR 59, MSCI 58, UAL 57, COR 55, PH 55, PANW 53, MELI 53, V 53, NDAQ 52, TTWO 51, HD 51, SCHW 50, FISV 49, VRTX 48, MSTR 48, DASH 48, AWK 47, BMY 47, GM 46, EQIX 46, PCG 46, EMR 45, CVS 45, CDNS 44, AXON 43, AON 42, IBM 42, APD 42, SYK 41, NEE 41, XOM 41, AMP 40, ADI 40, FIS 40, CAH 40, KKR 38, EME 37, EOG 37, KO 36, ALNY 36, NSC 36, TMUS 36, LLY 36, CNP 35, TFC 34, ODFL 34, YUM 34, STX 34, SYY 34, AVGO 33, ILMN 33, DLR 32, ORLY 32, NKE 32, SBUX 31, NCLH 31, DVN 31, KMB 31, UPS 31, COP 31, DDOG 31, DUK 31, ORCL 31, CNC 30, ABBV 30, AMAT 30, DHR 30, PWR 30, CMG 30, XEL 29, GS 29, URI 29, MSFT 29, ETN 29, MNST 28, CCL 28, EL 27, MPC 27, GD 27, UNH 27, ITW 27, WDAY 27, BA 27, HPQ 27, MET 26, GLW 26, PFE 25, VZ 25, JNJ 25, HUM 25, FSLR 25, COF 25, ZTS 25, EBAY 24, NVDA 24, LULU 24, CSX 24, IDXX 24, DIS 24, JCI 24, TJX 23, MA 23, ROK 23, SO 23, UBER 22, VMC 22, LMT 22, BNY 22, AAPL 22, MRVL 22, PAYX 22, MCD 22, CVX 22, A 21, SRE 21, AJG 21, GPN 21, CB 20, LOW 20, O 20, SYF 20, HAL 19, MRK 19, AMD 19, PYPL 18, HUBB 18, ADBE 18, ROP 17, HSY 17, PLD 17, MRNA 17, LIN 17, CI 16, ALL 16, MDLZ 16, TGT 16, TMO 16, QCOM 16, SHW 16, WEC 16, LHX 15, TRV 15, HON 15, FICO 15, APH 15, CMI 14, EXPE 14, MAR 14, CRWD 14, NUE 14, TXN 14, WSM 14, FANG 14, CEG 14, NOC 13, PCAR 13, IR 13, OTIS 13, PTC 13, PG 13, NEM 12, UNP 12, WM 12, MMM 12, ON 12, EW 12, MO 12, KR 12, BE 12, CRL 11, AMT 11, ALAB 11, KHC 11, SPGI 11, RTX 11, FTNT 11, FLEX 11, SMCI 11, NTAP 11, TSCO 11, WELL 10, GEHC 10, BDX 10, VLO 10, AMGN 10, KEYS 10, CLX 10, P 9, CTAS 9, EXC 9, STZ 9, WST 9, CSCO 9, PGR 9, RDDT 9, TWLO 9, XYL 9, ETR 8, HLT 8, GILD 8, VRT 8, ADSK 8, NOW 8, ELV 8, MU 7, BKR 7, AEP 7, NXPI 7, SNPS 7, TER 7, CL 7, CTSH 7, COST 6, IQV 6, MCHP 6, VTR 6, COHR 6, CMCSA 6, TRGP 6, BKNG 5, KLAC 5, HOOD 5, WAT 5, CRWV 5, TPR 5, SWKS 5, PEP 5, DE 5, DHI 5, MCK 4, INTU 4, AME 4, ARM 4, FFIV 4, CRH 3, FERG 3, MCO 3, LRCX 3, CARR 3, GOOGL 3, EXPD 3, MSI 3, CIEN 3, PPL 3, OKTA 2, ICE 2, RMD 2, TT 2, ISRG 2, ROST 1, ACN 1, GOOG 1, PLTR 1, HPE 1, ADP 1, WDC 1, HONA 1

## Congress: most active filers in the universe stocks

Josh Gottheimer 1818, Gilbert Cisneros 985, Thomas MacArthur 728, Kathy Manning 581, Lisa McClain 566, Kevin Hern 541, Lois Frankel 487, Alan S. Lowenthal 446, Julie Johnson 436, Rob Bresnahan 423
