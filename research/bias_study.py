"""Does the bias score predict what price does next? Vectorised version of bias.score_frame
evaluated on every bar, compared with forward returns (in ATR units)."""
import sys, warnings
warnings.filterwarnings("ignore")
sys.path.insert(0, ".")
import numpy as np, pandas as pd
from quantscreen.providers import YahooProvider
from quantscreen.bias import _resample

def rsi(c, n=14):
    d = c.diff(); up = d.clip(lower=0).ewm(alpha=1/n, adjust=False).mean(); dn = (-d.clip(upper=0)).ewm(alpha=1/n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))

def scores(df, k=3):
    c, h, l = df["Close"], df["High"], df["Low"]
    e8, e21, e50 = (c.ewm(span=s, adjust=False).mean() for s in (8, 21, 50))
    macd = c.ewm(span=12, adjust=False).mean() - c.ewm(span=26, adjust=False).mean(); hist = macd - macd.ewm(span=9, adjust=False).mean()
    r = rsi(c); slope = e21 / e21.shift(5) - 1
    sgn = lambda up, dn: up.astype(int) - dn.astype(int)
    pts = [sgn(c > e21, c < e21), sgn(e8 > e21, e8 < e21), sgn(e21 > e50, e21 < e50), sgn(slope > .002, slope < -.002),
           sgn(hist > 0, hist < 0), sgn(r > 55, r < 45)]
    ph = h[h == h.rolling(2*k+1, center=True).max()]; pl = l[l == l.rolling(2*k+1, center=True).min()]
    # a pivot at i is only known at i+k
    def last2(p):
        p = p.copy(); p.index = [df.index[df.index.get_loc(i) + k] if df.index.get_loc(i) + k < len(df) else None for i in p.index]
        p = p[p.index.notnull()]
        last = p.reindex(df.index).ffill(); prev = p.shift(1).reindex(df.index).ffill()
        return last, prev
    lh, ph2 = last2(ph); ll, pl2 = last2(pl)
    hh, hl = lh > ph2, ll > pl2
    pts.append(sgn(hh & hl, (~hh) & (~hl) & lh.notna() & ph2.notna()))
    return sum(pts) / len(pts) * 7

def atr(df, n=14):
    c = df["Close"]; tr = pd.concat([df["High"]-df["Low"], (df["High"]-c.shift()).abs(), (df["Low"]-c.shift()).abs()], axis=1).max(axis=1)
    return tr.rolling(n).mean()

def study(df, fwd, label):
    s = scores(df); a = atr(df)
    f = (df["Close"].shift(-fwd) - df["Close"]) / a
    d = pd.DataFrame({"s": s, "f": f}).dropna()
    d["b"] = pd.cut(d["s"], [-8, -4, -2, 2, 4, 8], labels=["StrBear", "Bear", "Neutral", "Bull", "StrBull"])
    g = d.groupby("b").agg(n=("f", "size"), mean_atr=("f", "mean"), up=("f", lambda x: (x > 0).mean()))
    return g

def run(feeds, period, interval, fwds, resample=None):
    out = {}
    for f in feeds:
        try:
            df = YahooProvider(f).prices(period, interval)
            df = df[["Open","High","Low","Close","Volume"]].dropna()
            if resample: df = _resample(df.tz_localize(None) if df.index.tz is not None else df, resample)
        except Exception as e:
            print(f, "ERR", e); continue
        for fw in fwds:
            out.setdefault(fw, []).append(study(df, fw, f))
    for fw, gs in out.items():
        g = pd.concat(gs).groupby(level=0).apply(lambda x: pd.Series({"n": x["n"].sum(), "mean_atr": np.average(x["mean_atr"], weights=x["n"]), "up%": np.average(x["up"], weights=x["n"])*100}))
        print(f"  fwd {fw} bars\n", g.round(3).to_string())

FUT = ["NQ=F", "ES=F", "YM=F", "RTY=F", "GC=F", "CL=F", "EURUSD=X", "GBPUSD=X", "BTC-USD", "ETH-USD", "SI=F", "^GDAXI"]
STK = ["AAPL","MSFT","NVDA","AMZN","GOOGL","META","TSLA","AMD","JPM","XOM","COST","LLY","V","MA","NFLX","AVGO","ORCL","CRM","UBER","MU"]
which = sys.argv[1] if __name__ == "__main__" else ""
if which == "15m": print("15m bars (60d):"); run(FUT, "60d", "15m", [4, 16])
if which == "1h": print("1H bars (730d):"); run(FUT, "730d", "1h", [4, 24])
if which == "4h": print("4H bars (from 1H, 730d):"); run(FUT, "730d", "1h", [6, 30], resample="4h")
if which == "d_fut": print("Daily, markets:"); run(FUT, "max", "1d", [5, 20])
if which == "d_stk": print("Daily, stocks:"); run(STK, "max", "1d", [5, 20])
if which == "w": print("Weekly, markets+stocks:"); run(FUT + STK, "max", "1d", [4, 13], resample="W-FRI")
