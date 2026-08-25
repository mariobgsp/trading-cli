"""Entry plan — Minervini pivot + Cardinal Sin stop."""
from __future__ import annotations
import math
import pandas as pd  # type: ignore[import-untyped]
from .indicators import atr  # type: ignore[import-untyped]

def _f(v) -> float | None:
    try:
        import math
        f=float(v)  # type: ignore[arg-type]
        return f if math.isfinite(f) else None
    except (TypeError, ValueError, AttributeError, IndexError):
        return None

def plan(df: pd.DataFrame) -> dict:
    if len(df)<20:
        return {"error":"<20 bars"}
    close=_f(df.Close.iloc[-1])  # type: ignore
    high20=_f(df.High.tail(20).max())  # type: ignore
    low20=_f(df.Low.tail(20).min())  # type: ignore
    if close is None or high20 is None or low20 is None:
        return {"error":"bad price data"}
    sma10=None; sma20=None
    try:
        sma10=float(df.Close.rolling(10).mean().iloc[-1])  # type: ignore
        sma20=float(df.Close.rolling(20).mean().iloc[-1])  # type: ignore
    except (TypeError, ValueError, AttributeError, IndexError):
        pass
    try:
        av=float(atr(df,14).iloc[-1])  # type: ignore
    except (TypeError, ValueError, AttributeError, IndexError):
        av=None
    # pivot is 20d high
    pivot=high20
    buy_from=round(pivot*1.005,2)  # Minervini buy pivot +0.5%
    buy_to=round(pivot*1.02,2)
    # stops: recent swing low, 2*ATR, 8% cardinal sin — closest above
    candidates=[]
    if low20: candidates.append(low20)
    if av and close: candidates.append(close - 2*av)
    candidates.append(close*0.92)
    # best stop is max of candidates but below close (tightest)
    stops=[c for c in candidates if c < close]
    stop = round(max(stops),2) if stops else round(close*0.92,2)
    risk=close-stop if stop<close else 0
    if risk<=0: return {"pivot":pivot,"note":"stop above price — no long"}
    t1=round(close+risk,2)
    t2=round(close+2*risk,2)
    t3=round(close+3*risk,2)
    # conform to IDX lot 100
    return {"pivot":round(pivot,2),"buy_zone":[buy_from,buy_to],"stop":stop,"risk_pct":round(risk/close*100,2),"targets":{"T1":t1,"T2":t2,"T3":t3},"atr":round(av,2) if av else None,"close":round(close,2),"note":f"Buy breakout {buy_from}-{buy_to}, stop {stop} ({round(risk/close*100,2)}%), T1 {t1} / T2 {t2} — Minervini max 8% stop."}
