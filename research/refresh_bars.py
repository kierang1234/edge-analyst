"""Bring the research and rulebook backtests' bars up to date (weekly, on the Mac: the GitHub runner has no Alpaca store or keys).
python -m research.refresh_bars. Polite: one request at a time; failures are logged and skipped. Keys come from .env, never printed."""
from __future__ import annotations

import time
import warnings

warnings.filterwarnings("ignore")

from quantscreen.data.alpaca import AlpacaBars  # noqa: E402
from quantscreen.data.store import BarStore  # noqa: E402
from quantscreen.data.yahoo import YahooBars  # noqa: E402

ALPACA = {"1m": ("QQQ", "SPY", "GLD", "DIA", "IWM"), "5m": ("QQQ", "SPY", "GLD", "DIA", "IWM", "SLV", "USO", "UNG"),
          "15m": ("QQQ", "SPY", "DIA", "IWM", "GLD", "SLV", "USO", "UNG", "HYG", "TLT"),
          "1h": ("QQQ", "SPY", "DIA", "IWM", "GLD", "SLV", "USO", "UNG", "HYG", "TLT")}
YAHOO = {"1d": ("QQQ", "SPY", "DIA", "IWM", "GLD", "SLV", "USO", "UNG", "HYG", "TLT", "GC=F", "CL=F", "EURUSD=X", "^VIX", "^VIX3M",
                "^GSPC", "^NDX", "^DJI", "^RUT", "^GDAXI", "^FTSE", "^N225", "^STOXX50E"),
         "1h": ("NQ=F", "ES=F", "GC=F", "YM=F", "RTY=F")}


def main(log=print) -> int:
    st, n = BarStore(), 0
    a, y = AlpacaBars(feed="sip"), YahooBars()
    for tf, syms in ALPACA.items():
        for s in syms:
            try:
                n += st.update(s, tf, a) or 0
            except Exception as e:  # noqa: BLE001
                log(f"alpaca {s} {tf}: {type(e).__name__}")
    for tf, syms in YAHOO.items():
        for s in syms:
            try:
                n += st.update(s, tf, y) or 0
            except Exception as e:  # noqa: BLE001
                log(f"yahoo {s} {tf}: {type(e).__name__}")
            time.sleep(0.6)
    log(f"{n} new bars")
    return n


if __name__ == "__main__":
    main()
