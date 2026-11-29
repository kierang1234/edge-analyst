"""One-off data for research/replicate_positive.json: international index dailies (Yahoo) and Alpaca SIP 5m for 2016-2019."""
import sys
import time
import warnings

import pandas as pd

warnings.filterwarnings("ignore")
sys.path.insert(0, ".")
from quantscreen.data.alpaca import AlpacaBars  # noqa: E402
from quantscreen.data.store import BarStore  # noqa: E402
from quantscreen.data.yahoo import YahooBars  # noqa: E402

st = BarStore()
INTL = ["^STOXX50E", "^FCHI", "^AXJO", "^HSI", "^GSPTSE", "^AEX", "^IBEX", "^SSMI", "^KS11", "^BVSP", "^MXX", "^NSEI"]
y = YahooBars()
for s in INTL:
    try:
        print(s, st.update(s, "1d", y), flush=True)
    except Exception as e:  # noqa: BLE001
        print(s, "failed", type(e).__name__, str(e)[:80], flush=True)
    time.sleep(1)
p = AlpacaBars(feed="sip")
for s in ["QQQ", "SPY", "DIA", "IWM"]:
    a = pd.Timestamp("2016-01-01", tz="UTC")
    while a < pd.Timestamp("2020-01-01", tz="UTC"):
        b = a + pd.DateOffset(months=3)
        try:
            print(s, a.date(), st.write("alpaca", s, "5m", p.bars(s, "5m", a, b)), flush=True)
        except Exception as e:  # noqa: BLE001
            print(s, a.date(), "failed", type(e).__name__, flush=True)
        a = b
