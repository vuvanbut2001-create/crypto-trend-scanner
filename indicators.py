import numpy as np
import pandas as pd

def frame(rows):
    return pd.DataFrame(rows).sort_values("open_time").reset_index(drop=True)

def add_indicators(df):
    d = df.copy()
    d["ema34"] = d["close"].ewm(span=34, adjust=False).mean()
    d["ema89"] = d["close"].ewm(span=89, adjust=False).mean()
    prev = d["close"].shift(1)
    tr = pd.concat([(d["high"]-d["low"]).abs(),
                    (d["high"]-prev).abs(),
                    (d["low"]-prev).abs()], axis=1).max(axis=1)
    d["atr14"] = tr.ewm(alpha=1/14, adjust=False).mean()
    return d.dropna().reset_index(drop=True)

def confirmed_pivots(df, left=2, right=2):
    highs, lows = [], []
    h, l = df["high"].to_numpy(), df["low"].to_numpy()
    for i in range(left, len(df)-right):
        if h[i] >= max(h[i-left:i+right+1]):
            highs.append((i, float(h[i])))
        if l[i] <= min(l[i-left:i+right+1]):
            lows.append((i, float(l[i])))
    return highs, lows

def structure_direction(df):
    highs, lows = confirmed_pivots(df.tail(35).reset_index(drop=True))
    if len(highs) < 2 or len(lows) < 2:
        return "UNKNOWN"
    hh = highs[-1][1] > highs[-2][1]
    hl = lows[-1][1] > lows[-2][1]
    lh = highs[-1][1] < highs[-2][1]
    ll = lows[-1][1] < lows[-2][1]
    if hh and hl: return "BUY"
    if lh and ll: return "SELL"
    return "MIXED"
