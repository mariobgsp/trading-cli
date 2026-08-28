"""Minervini Trend Template + Stage + VCP."""
from __future__ import annotations
import math
import pandas as pd  # type: ignore[import-untyped]
from .indicators import sma, ema, rsi, atr, to_frame, adtv  # type: ignore[import-untyped]

def _safe(v) -> float | None:
    try:
        f=float(v)  # type: ignore[arg-type]
        return f if not math.isnan(f) and math.isfinite(f) else None
    except (TypeError, ValueError, AttributeError, IndexError):
        return None

def trend_template(df: pd.DataFrame, rs_pct: float | None = None) -> dict:
    """8-point Minervini Trend Template. Returns {score, checks, pass, stage}."""
    if len(df) < 200:
        return {"score":0,"checks":{},"pass":False,"stage":"unknown","reasons":["<200 bars"]}
    c = df.Close
    s50 = sma(c,50); s150 = sma(c,150); s200 = sma(c,200)
    close = _safe(c.iloc[-1])  # type: ignore[attr-defined]
    v50 = _safe(s50.iloc[-1])  # type: ignore
    v150 = _safe(s150.iloc[-1])
    v200 = _safe(s200.iloc[-1])
    if None in (v50,v150,v200):
        return {"score":0,"checks":{},"pass":False,"stage":"unknown","reasons":["SMA NaN"]}
    # SMA200 rising 1mo (20 bars)
    try:
        s200_prev = float(s200.iloc[-20])  # type: ignore
        s200_rising = v200 > s200_prev  # type: ignore
    except Exception:
        s200_rising=False
    low52 = _safe(c.tail(252).min())  # type: ignore
    high52 = _safe(c.tail(252).max())  # type: ignore
    if close is None or v50 is None or v150 is None or v200 is None or low52 is None or high52 is None:
        return {"score":0,"checks":{},"pass":False,"stage":"unknown","reasons":["SMA/price NaN"]}
    checks={}
    checks["price>150&200"] = bool(close > v150 and close > v200)  # type: ignore
    checks["150>200"] = v150 > v200  # type: ignore
    checks["200 rising 1m"] = bool(s200_rising)
    checks["50>150&200"] = bool(v50 > v150 and v50 > v200)  # type: ignore
    checks["price>50"] = close > v50  # type: ignore
    checks["30% above 52w low"] = close >= low52*1.30 if low52>0 else False
    checks["within 25% of high"] = close >= high52*0.75 if high52>0 else False
    if rs_pct is not None:
        checks["RS>=70"] = rs_pct >=70
    else:
        checks["RS>=70"] = None  # unknown, don't score
    score = sum(1 for k,v in checks.items() if v == True)  # noqa: E712
    # if RS unknown, denominator 8 vs 7; normalize to 8 scale
    try:
        if rs_pct is None:
            score = int(round(score/7*8)) if score else 0
    except (TypeError, ValueError, ZeroDivisionError):
        pass
    # stage
    if close > v150 and close > v200 and v150>v200 and s200_rising:  # type: ignore
        stage="Stage 2 - Uptrend"
    elif abs(close - v200)/v200 <0.08:  # type: ignore
        stage="Stage 1 - Basing"
    elif close < v200 and v50 < v150:  # type: ignore
        stage="Stage 4 - Decline"
    else:
        stage="Stage 3 - Topping"
    return {"score":score,"checks":checks,"pass": score>=7,"stage":stage,"close":close,"sma50":v50,"sma150":v150,"sma200":v200,"low52":low52,"high52":high52}

def vcp_score(df: pd.DataFrame, tight_pct: float = 6.0, vol_ratio_thr: float = 0.7) -> dict:
    """Volatility Contraction Pattern 0-100. tight_pct=r3 threshold, vol_ratio_thr=dry-up."""
    if len(df)<60:
        return {"score":0,"note":"<60 bars"}
    # ranges last 40 bars inside base?
    # compute rolling high-low % range
    close = df.Close
    ranges=[]
    vol_ratio=[]
    for i in range(40,0,-1):
        try:
            h = float(df.High.iloc[-i])  # type: ignore
            l = float(df.Low.iloc[-i])  # type: ignore
            c = float(close.iloc[-i])  # type: ignore
            rng = (h-l)/c*100 if c else 0
            ranges.append(rng)
        except Exception:
            pass
    # last 3 pullbacks tightening?
    # simplify: last 15, 10, 5 bar ranges
    def _avg(a): return sum(a)/len(a) if a else 0
    r1 = _avg(ranges[-15:-10]) if len(ranges)>=15 else 0
    r2 = _avg(ranges[-10:-5]) if len(ranges)>=10 else 0
    r3 = _avg(ranges[-5:]) if len(ranges)>=5 else 0
    tightening = r1>r2>r3 and r3<r1*0.7 if r1 else False
    tight = r3 < tight_pct if r3 else False
    base_score=0
    if tightening: base_score+=40
    elif r1>r3: base_score+=15
    if tight: base_score+=20
    if r3<3: base_score+=10
    # volume dry-up: last 5d avg < 0.7 * 20d avg
    try:
        v5 = float(df.Volume.tail(5).mean())  # type: ignore
        v20 = float(df.Volume.tail(20).mean())  # type: ignore
        dry = (v5 / v20) < vol_ratio_thr if v20>0 else False
        vol_pct = v5/v20 if v20 else 0
    except Exception:
        dry=False; vol_pct=0
    if dry: base_score+=30
    elif vol_pct<0.9: base_score+=10
    # breakout proximity: close near 20d high (within 3%)
    try:
        h20 = float(df.High.tail(20).max())  # type: ignore
        curr = float(close.iloc[-1])  # type: ignore
        near_high = (h20 - curr)/curr <0.05 if curr else False
        near_score = 10 if near_high else 0
    except Exception:
        near_score=0
    total = min(100, base_score+near_score)
    return {"score":total,"tightening":tightening,"tight":tight,"dryup":dry,"vol_ratio":round(vol_pct,2) if vol_pct else None,"last_range_pct":round(r3,2) if r3 else None,"stage_hint":"tight base" if total>=60 else "loose" if total<30 else "forming"}

def rs_vs_ihsg(ticker_history: list[dict], ihsg_history: list[dict]) -> float | None:
    """6-mo relative strength percentile proxy: ticker 126d return vs IHSG."""
    try:
        if len(ticker_history)<126 or len(ihsg_history)<126: return None
        t0 = ticker_history[-126]["close"]; t1 = ticker_history[-1]["close"]
        i0 = ihsg_history[-126]["close"]; i1 = ihsg_history[-1]["close"]
        if not t0 or not i0: return None
        tr = (t1/t0-1)*100; ir = (i1/i0-1)*100
        # rs spread
        spread = tr - ir
        # map spread to 0-100 (rough)
        # higher spread = higher RS
        return spread
    except Exception:
        return None
