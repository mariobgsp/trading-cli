"""Indicator math — stdlib + pandas, Minervini-ready."""
from __future__ import annotations
import math
import pandas as pd  # type: ignore[import-untyped]
import numpy as np  # type: ignore[import-untyped]

def sma(s: pd.Series, n: int) -> pd.Series:  # type: ignore[no-redef]
    return s.rolling(n, min_periods=n).mean()  # type: ignore[return-value]

def ema(s: pd.Series, n: int) -> pd.Series:  # type: ignore[no-redef]
    return s.ewm(span=n, adjust=False).mean()  # type: ignore[return-value]

def rsi(s: pd.Series, n=14) -> pd.Series:
    d = s.diff()
    g = d.where(d>0,0).ewm(alpha=1/n, min_periods=n, adjust=False).mean()
    l = (-d.where(d<0,0)).ewm(alpha=1/n, min_periods=n, adjust=False).mean()
    rs = g / l.replace(0, np.nan)  # type: ignore[attr-defined]
    return 100 - (100/(1+rs))  # type: ignore[return-value,operator]

def atr(df: pd.DataFrame, n=14) -> pd.Series:  # type: ignore[no-redef]
    tr = pd.concat([(df.High-df.Low), (df.High-df.Close.shift(1)).abs(), (df.Low-df.Close.shift(1)).abs()], axis=1).max(axis=1)  # type: ignore[attr-defined,operator]
    return tr.rolling(n, min_periods=n).mean()  # type: ignore[return-value]

def to_frame(history: list[dict]) -> pd.DataFrame:
    if not history: return pd.DataFrame()
    df = pd.DataFrame(history)
    df["date"] = pd.to_datetime(df["date"])
    rename={"open":"Open","high":"High","low":"Low","close":"Close","volume":"Volume"}
    df=df.rename(columns=rename)
    for c in ("Open","High","Low","Close","Volume"):
        df[c]=pd.to_numeric(df[c], errors="coerce")
    return df.set_index("date").sort_index()

def rs_percentile(ticker_ret: float, universe_rets: list[float]) -> float:
    if not universe_rets: return 50
    below = sum(1 for r in universe_rets if r <= ticker_ret)
    return below/len(universe_rets)*100

def adtv(df: pd.DataFrame, n=20) -> float:
    if len(df)<n: return 0
    try:
        return float((df.Close*df.Volume).tail(n).mean())  # type: ignore[attr-defined]
    except (TypeError, ValueError, AttributeError):
        return 0.0
