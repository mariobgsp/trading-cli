"""Minervini backtests — 3 setups, IDX fees, win-rate."""
from __future__ import annotations
import math
import pandas as pd  # type: ignore[import-untyped]
from .indicators import sma, ema, rsi, atr, to_frame  # type: ignore[import-untyped]

FEE_BUY=0.0015; FEE_SELL=0.0025; SLIP=0.001

def _sig_vcp_breakout(df: pd.DataFrame) -> pd.Series:
    """VCP breakout: close > 20d high + vol >1.5x avg, tight base before."""
    close=df.Close; high=df.High
    hh = high.rolling(20).max().shift(1)  # type: ignore[attr-defined]
    vol_ma = df.Volume.rolling(20).mean()  # type: ignore[attr-defined]
    # tight = last 10d range <6%
    sig=pd.Series(0, index=df.index)  # type: ignore[arg-type]
    try:
        tight = ((high.rolling(5).max() - high.rolling(5).min())/close*100 <6).fillna(False)  # type: ignore
        sig[(close > hh) & (df.Volume > vol_ma*1.5) & tight] = 1  # type: ignore
        # exit on breakdown below 10d low
        ll = df.Low.rolling(10).min().shift(1)  # type: ignore[attr-defined]
        sig[close < ll] = -1  # type: ignore
    except (TypeError, ValueError, AttributeError):
        pass
    return sig  # type: ignore[return-value]

def _sig_pullback_50(df: pd.DataFrame) -> pd.Series:
    """Trend pullback to 50SMA: price >50 & 150 & 200, pullback to 50 then bounce."""
    close=df.Close; c=df.Close
    s50=sma(c,50); s150=sma(c,150); s200=sma(c,200)
    sig=pd.Series(0, index=df.index)  # type: ignore
    try:
        uptrend = (c > s50) & (s50 > s150) & (s150 > s200)  # type: ignore
        # fill uptrend NaNs as False
        uptrend = uptrend.fillna(False)  # type: ignore
        # pullback: low touched 50 within 2%, then close reclaimed
        near50 = (abs(c - s50)/s50 <0.02)  # type: ignore
        bounce = (c > s50) & (c.shift(1) <= s50.shift(1))  # type: ignore
        sig[uptrend & near50 & bounce] = 1  # type: ignore
        # exit: close <50 or rsi>70
        rs = rsi(c,14)
        sig[(c < s50) | (rs>70)] = -1  # type: ignore
    except (TypeError, ValueError, AttributeError):
        pass
    return sig  # type: ignore

def _sig_ema21_bounce(df: pd.DataFrame) -> pd.Series:
    """EMA21 bounce in uptrend."""
    close=df.Close; c=df.Close
    e21=ema(c,21); s50=sma(c,50)
    sig=pd.Series(0, index=df.index)  # type: ignore
    try:
        uptrend = (c > s50) & (s50 > sma(c,200))  # type: ignore
        uptrend = uptrend.fillna(False)  # type: ignore
        cross_up = (c > e21) & (c.shift(1) <= e21.shift(1))  # type: ignore
        sig[uptrend & cross_up] = 1  # type: ignore
        sig[c < e21] = -1  # type: ignore
    except (TypeError, ValueError, AttributeError):
        pass
    return sig

STRATS = {"vcp_breakout": _sig_vcp_breakout, "pullback_50": _sig_pullback_50, "ema21_bounce": _sig_ema21_bounce}

def run(history: list[dict], strat: str = "vcp_breakout", cap: float = 10_000_000) -> dict:
    df = to_frame(history)
    if len(df) < 60:
        return {"error":"<60 bars","trades":[],"stats":{}}
    fn = STRATS.get(strat, _sig_vcp_breakout)
    try:
        sig = fn(df)  # type: ignore
    except Exception as e:
        return {"error":str(e)[:120],"trades":[],"stats":{}}
    trades=[]; cash=cap; holding=False; entry=0; entry_date=None; shares=0; hi=0
    for i, (date,row) in enumerate(df.iterrows()):  # type: ignore
        try:
            close=float(row["Close"])  # type: ignore
            low=float(row["Low"]); high=float(row["High"])  # type: ignore
            d=str(date.date()) if hasattr(date,"date") else str(date)  # type: ignore
        except (TypeError, ValueError, AttributeError):
            continue
        if not holding:
            try:
                if sig.loc[date]==1:  # type: ignore
                    holding=True; entry=close*(1+SLIP); entry_date=d
                    shares=int(cash // max(entry*(1+FEE_BUY),1))
                    cash-=shares*entry*(1+FEE_BUY); hi=entry
            except (KeyError, TypeError, ValueError, AttributeError):
                pass
        else:
            hi=max(hi, high)
            sell=None; reason=None
            # 8% stop (Minervini cardinal sin)
            if low <= entry*0.92:
                sell=entry*0.92*(1-SLIP); reason="Stop 8%"
            elif low <= hi*0.9 and hi>entry:
                sell=hi*0.9*(1-SLIP); reason="Trail"
            else:
                try:
                    if sig.loc[date]==-1:  # type: ignore
                        sell=close*(1-SLIP); reason="Exit"
                except (KeyError, TypeError):
                    pass
            if sell is not None:
                proceeds=shares*sell; fee=proceeds*FEE_SELL; cash+=proceeds-fee
                pct=(sell-entry)/entry*100
                trades.append({"entry_date":entry_date,"exit_date":d,"entry":round(entry,2),"exit":round(sell,2),"pct":round(pct,2),"reason":reason})
                holding=False; shares=0; hi=0
    # no MTM open — for win-rate we only count closed trades
    wins=len([t for t in trades if t["pct"]>0])
    tot=len(trades)
    winrate=round(wins/tot*100,1) if tot else 0.0
    avg_win=round(sum(t["pct"] for t in trades if t["pct"]>0)/wins,2) if wins else 0
    avg_loss=round(sum(t["pct"] for t in trades if t["pct"]<=0)/(tot-wins),2) if tot>wins else 0
    pf=None
    try:
        gw=sum(t["pct"] for t in trades if t["pct"]>0); gl=abs(sum(t["pct"] for t in trades if t["pct"]<=0))
        pf=round(gw/gl,2) if gl else None
    except (TypeError, ValueError, ZeroDivisionError):
        pf=None
    return {"strategy":strat,"trades":trades[-5:][::-1],"stats":{"total":tot,"wins":wins,"winrate":winrate,"avg_win":avg_win,"avg_loss":avg_loss,"pf":pf,"bars":len(df)}}
