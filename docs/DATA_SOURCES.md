# Data sources: what we have, what each gives, what to buy (29 Nov 2026)

A recommendation for you to approve. **Nothing has been paid for.** Live cards still use Yahoo, so every intraday result and card is
labelled "delayed data".

## Checked today

| Source | Cost | Intraday history (measured or published) | Covers | Delay |
|---|---|---|---|---|
| Alpaca SIP (your free paper keys) | free | **1m from 2016** (measured: full sessions for QQQ, SPY and GLD on 1 Mar 2016); 5m from 2020 and 15m/1h from 2016 are already in data/bars.db | US stocks and ETFs (the proxies), no futures / FX / CFDs | SIP: latest 15 min withheld; IEX: real time but ~2-3% of volume |
| Yahoo | free | 1m: ~7-30 days; 15m: 60 days; 1h: ~2 years | futures (NQ=F, ES=F, GC=F, CL=F), FX, indices | futures ~10 min delayed |
| Massive (formerly Polygon.io) | Starter $29/mo (5 y, 15-min delayed), Developer $79/mo (10 y), Advanced $199/mo (all history, real time) | minute aggregates; flat files from Sep 2003 | US stocks / ETFs (indices and options on higher tiers) | as above |
| Databento | historical CME usage-based, from $0.50/GB; live CME plans from ~$32.65/mo | CME NQ / ES / GC / CL, 1m OHLCV, years of history | the actual futures behind US100 / US500 / gold / oil | real time on live plans |

## Recommendation

1. **Today, at no cost:** use Alpaca SIP 1m and 5m for the rulebook's 1m and 5m execution tests on QQQ / SPY / GLD (the US100 / US500
   / gold proxies). That is about 10 years, not a "short sample". The 1m timeframe was added to the Alpaca provider; nothing has been
   downloaded in bulk yet.
2. **For FX (EURUSD / GBPUSD) intraday:** no free source is wired in. Options are Databento CME FX futures (6E / 6B), which are usage-based, or a
   broker feed. Ask before any purchase.
3. **If one paid source:** Databento historical CME 1m for NQ / ES / GC / CL, bought once and usage-based. This is the closest thing to the
   CFDs you trade, and it trades nearly 24 hours, so the London-session and Asian-range rules can be tested properly. Get the cost
   from its portal's estimator before downloading. Approve first.
4. **Real-time cards:** Alpaca's IEX feed is real time for the ETF proxies. A live CME plan would remove the ~10 minute futures delay. Approve first.

Sources: [Databento futures](https://databento.com/futures), [Databento CME live plans](https://roadmap.databento.com/announcements/live-cme-data-is-now-open-to-all-users-starting-at-3265month),
[Massive pricing](https://massive.com/pricing), [Massive minute flat files](https://massive.com/docs/flat-files/stocks/minute-aggregates/2026/08).
