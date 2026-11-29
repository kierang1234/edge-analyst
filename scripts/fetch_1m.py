"""One-off: Alpaca SIP 1m bars for the rulebook tests (QQQ / SPY / GLD), fetched a quarter at a time into data/bars.db (provider alpaca).
python scripts/fetch_1m.py [SYMBOL ...]. Keys come from .env via the provider; never printed."""
import sys
import warnings

import pandas as pd

warnings.filterwarnings("ignore")
sys.path.insert(0, ".")
from quantscreen.data.alpaca import AlpacaBars  # noqa: E402
from quantscreen.data.store import BarStore  # noqa: E402

syms = sys.argv[1:] or ["QQQ", "SPY", "GLD"]
st, p = BarStore(), AlpacaBars(feed="sip")
for s in syms:
    last = st.last_ts("alpaca", s, "1m")
    a = (last - pd.Timedelta(days=1)) if last is not None else pd.Timestamp("2016-01-01", tz="UTC")
    end = pd.Timestamp.now(tz="UTC")
    while a < end:
        b = min(a + pd.DateOffset(months=3), end)
        for k in range(3):
            try:
                df = p.bars(s, "1m", a, b)
                n = st.write("alpaca", s, "1m", df)
                print(s, a.date(), b.date(), n, flush=True)
                break
            except Exception as e:  # noqa: BLE001
                print(s, a.date(), "retry", type(e).__name__, str(e)[:80], flush=True)
        a = b
