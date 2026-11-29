# Building-block examples

20 random real examples per block (QQQ 5m, Alpaca SIP, 2024 on), drawn by `python -m research.smc_examples` with `quantscreen/engine/smc`. Compare with how you'd mark them by hand.

- `bos/`: 20 charts
- `swings/`: 20 charts
- `order_block/`: 20 charts
- `fvg/`: 20 charts
- `ifvg/`: 20 charts
- `breaker/`: 20 charts
- `bpr/`: 20 charts
- `sweep/`: 20 charts
- `pressure/`: 20 charts
- `eq_fib/`: 20 charts
- `session_levels/`: 20 charts

Asia and London levels need a market that trades then: the ETF proxy (QQQ) only has pre-market from 04:00 ET, so the backtests take Asia/London levels from Yahoo NQ=F / ES=F 1h bars (mid-2024 on), scaled to the proxy.
