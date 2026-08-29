"""Minervini backtests — 3 setups, IDX fees, win-rate."""
from __future__ import annotations
import math
import pandas as pd  # type: ignore[import-untyped]
from .indicators import sma, ema, rsi, atr, to_frame, stochastic  # type: ignore[import-untyped]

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

def _sig_rsi_oversold(df: pd.DataFrame) -> pd.Series:
    """RSI oversold snap-back: buy RSI<=30, sell when price stalls (no new 5d high + down close)."""
    close = df.Close; high = df.High; low = df.Low  # type: ignore[attr-defined]
    sig = pd.Series(0, index=df.index)  # type: ignore[arg-type]
    try:
        rs = rsi(close, 14)  # type: ignore[arg-type]
        # entry: first bar RSI <=30 (avoid consecutive triggers -> only when prev >30)
        prev_rs = rs.shift(1)  # type: ignore[attr-defined]
        entry = (rs <= 30) & ((prev_rs > 30) | prev_rs.isna())  # type: ignore[operator]
        # fallback: if never crosses, allow any RSI<=30 when not already oversold last bar
        # keep entry as pure RSI<=30 filtered to first bar of oversold run
        sig[entry.fillna(False)] = 1  # type: ignore[index]
        # exit: price stops moving up = 3 bars without new 5d high + close below SMA5 or 2 down closes
        sma5 = sma(close, 5)  # type: ignore[arg-type]
        hh5 = high.rolling(5).max()  # type: ignore[attr-defined]
        hh5_prev = hh5.shift(1)  # type: ignore[attr-defined]
        no_new_high = (hh5 == hh5_prev).fillna(False)  # type: ignore[attr-defined]
        # count 3 consecutive no_new_high
        stall_3 = (no_new_high & no_new_high.shift(1).fillna(False) & no_new_high.shift(2).fillna(False)).fillna(False)  # type: ignore
        down_close = (close < close.shift(1)).fillna(False)  # type: ignore
        two_down = (down_close & down_close.shift(1).fillna(False)).fillna(False)  # type: ignore
        stall = (stall_3 & (close < sma5).fillna(False)) | two_down  # type: ignore
        # also exit when RSI mean-reverted >55 and price red
        mean_rev = (rs > 55) & down_close  # type: ignore
        sig[(stall | mean_rev.fillna(False))] = -1  # type: ignore[operator]
        # entry takes precedence where both fire
        sig[entry.fillna(False)] = 1  # type: ignore[index]
    except (TypeError, ValueError, AttributeError):
        pass
    return sig  # type: ignore[return-value]

def _sig_stoch_green_vol(df: pd.DataFrame) -> pd.Series:
    """Stoch(10,5,5) oversold + green candle + volume spike; sell on reversal."""
    close = df.Close; low = df.Low  # type: ignore[attr-defined]
    sig = pd.Series(0, index=df.index)  # type: ignore[arg-type]
    try:
        k, d = stochastic(df, k=10, k_smooth=5, d=5)  # type: ignore[arg-type]
        vol_ma = df.Volume.rolling(20).mean()  # type: ignore[attr-defined]
        # open column may be Open after to_frame; fallback to close if missing
        try:
            opens = df.Open  # type: ignore[attr-defined]
        except AttributeError:
            opens = close  # type: ignore
        green = (close > opens).fillna(False)  # type: ignore[attr-defined]
        red = (close < opens).fillna(False)  # type: ignore[attr-defined]
        vol_spike = (df.Volume > vol_ma).fillna(False)  # type: ignore[attr-defined]
        oversold = (k < 20) & (d < 20)  # type: ignore[operator]
        # k crossing up d while oversold adds confirmation but not required
        k_cross_up = (k > d) & (k.shift(1) <= d.shift(1))  # type: ignore[attr-defined,operator]
        entry = oversold.fillna(False) & green & vol_spike  # type: ignore[operator]
        # require either cross or just oversold+green+vol; keep broad
        sig[entry] = 1  # type: ignore[index]
        # exit: reversal = red candle + (k cross below d OR k>50 heading down OR close < prior low)
        k_cross_dn = (k < d) & (k.shift(1) >= d.shift(1))  # type: ignore
        bearish = red & (k_cross_dn.fillna(False) | (k > 50).fillna(False))  # type: ignore
        # also breakdown below 5d low after entry run
        ll5 = low.rolling(5).min().shift(1)  # type: ignore[attr-defined]
        breakdown = (close < ll5).fillna(False)  # type: ignore
        sig[(bearish | breakdown)] = -1  # type: ignore[operator]
        sig[entry] = 1  # type: ignore[index]
    except (TypeError, ValueError, AttributeError):
        pass
    return sig  # type: ignore[return-value]

def _sig_rsi2_scalp(df: pd.DataFrame) -> pd.Series:
    """RSI(2)<10 + Close>SMA200, 3-bar/RSI>60 scalp (isolated sleeve, strict WFA)."""
    close=df.Close  # type: ignore[attr-defined]
    sig=pd.Series(0, index=df.index)  # type: ignore[arg-type]
    try:
        rs2=rsi(close,2)  # type: ignore[arg-type]
        s200=sma(close,200)  # type: ignore[arg-type]
        entry=(rs2<10) & (close > s200)  # type: ignore[operator]
        entry=entry.fillna(False)  # type: ignore[attr-defined]
        sig[entry]=1  # type: ignore[index]
        exit_3=entry.shift(3).fillna(False)  # type: ignore[attr-defined]
        exit_rsi=(rs2>60).fillna(False)  # type: ignore[attr-defined]
        sig[(exit_3 | exit_rsi).fillna(False)]=-1  # type: ignore[operator]
        sig[entry]=1
    except (TypeError, ValueError, AttributeError):
        pass
    return sig  # type: ignore[return-value]

def _sig_scalp_rsi2_5(df: pd.DataFrame) -> pd.Series:
    """70% hunt: RSI2<10 + SMA200 + green 5% TP 2d."""
    c=df.Close  # type: ignore[attr-defined]
    sig=pd.Series(0, index=df.index)  # type: ignore[arg-type]
    try:
        rs2=rsi(c,2)  # type: ignore[arg-type]
        s200=sma(c,200)  # type: ignore[arg-type]
        try: o=df.Open  # type: ignore[attr-defined]
        except AttributeError: o=c  # type: ignore
        green=(c>o).fillna(False)  # type: ignore[attr-defined]
        entry=(rs2<10) & (c>s200) & green  # type: ignore[operator]
        sig[entry.fillna(False)]=1  # type: ignore[index]
        sig[(rs2>60).fillna(False)]=-1  # type: ignore[operator]
        sig[entry.fillna(False)]=1
    except (TypeError, ValueError, AttributeError):
        pass
    return sig  # type: ignore[return-value]

def _sig_scalp_stoch_5(df: pd.DataFrame) -> pd.Series:
    """70% hunt: Stoch K10<15 D<15 green vol>1.5x 5% 2d."""
    c=df.Close  # type: ignore[attr-defined]
    sig=pd.Series(0, index=df.index)  # type: ignore[arg-type]
    try:
        k,d=stochastic(df,10,5,5)  # type: ignore[arg-type]
        vol_ma=df.Volume.rolling(20).mean()  # type: ignore[attr-defined]
        try: o=df.Open  # type: ignore[attr-defined]
        except AttributeError: o=c  # type: ignore
        green=(c>o).fillna(False)  # type: ignore[attr-defined]
        entry=(k<15) & (d<15) & green & (df.Volume > vol_ma*1.5).fillna(False)  # type: ignore[operator]
        sig[entry.fillna(False)]=1  # type: ignore[index]
        red=(c<o).fillna(False)  # type: ignore[attr-defined]
        k_cross=(k<d) & (k.shift(1)>=d.shift(1))  # type: ignore[operator]
        sig[(red & (k_cross.fillna(False) | (k>50).fillna(False))).fillna(False)]=-1  # type: ignore[operator]
        sig[entry.fillna(False)]=1
    except (TypeError, ValueError, AttributeError):
        pass
    return sig  # type: ignore[return-value]

def _sig_scalp_gap_5(df: pd.DataFrame) -> pd.Series:
    """70% hunt: gap down >2% + hammer reversal 5% 2d."""
    c=df.Close; lo=df.Low; hi=df.High  # type: ignore[attr-defined]
    sig=pd.Series(0, index=df.index)  # type: ignore[arg-type]
    try:
        try: o=df.Open  # type: ignore[attr-defined]
        except AttributeError: o=c  # type: ignore
        prev_c=c.shift(1)  # type: ignore[attr-defined]
        gap=(o - prev_c)/prev_c < -0.02  # type: ignore[operator]
        hammer=((c>o) & ((o-lo)/(hi-lo+1e-9) >0.6)).fillna(False)  # type: ignore[attr-defined]
        vol_ma=df.Volume.rolling(20).mean()  # type: ignore[attr-defined]
        entry=gap.fillna(False) & hammer & (df.Volume > vol_ma).fillna(False)  # type: ignore[operator]
        sig[entry]=1  # type: ignore[index]
        red=(c<o).fillna(False)  # type: ignore[attr-defined]
        sig[red.fillna(False) & (c < c.shift(1)).fillna(False)]=-1  # type: ignore[operator]
        sig[entry]=1
    except (TypeError, ValueError, AttributeError):
        pass
    return sig  # type: ignore[return-value]

def _sig_scalp_vcp_5(df: pd.DataFrame) -> pd.Series:
    """70% hunt: tight VCP (<4%) + vol1.8x breakout 5% 2d."""
    c=df.Close; h=df.High  # type: ignore[attr-defined]
    sig=pd.Series(0, index=df.index)  # type: ignore[arg-type]
    try:
        hh=h.rolling(20).max().shift(1)  # type: ignore[attr-defined]
        vol_ma=df.Volume.rolling(20).mean()  # type: ignore[attr-defined]
        tight=((h.rolling(5).max()-h.rolling(5).min())/c*100 <4).fillna(False)  # type: ignore[operator]
        sig[(c>hh) & (df.Volume > vol_ma*1.8) & tight]=1  # type: ignore[operator]
        ll=df.Low.rolling(10).min().shift(1)  # type: ignore[attr-defined]
        sig[c < ll]=-1  # type: ignore[operator]
        sig[(c>hh) & (df.Volume > vol_ma*1.8) & tight]=1
    except (TypeError, ValueError, AttributeError):
        pass
    return sig  # type: ignore[return-value]

def _sig_scalp_rsi14_5(df: pd.DataFrame) -> pd.Series:
    """70% hunt: RSI14<25 + green + SMA200 5% 2d (looser)."""
    c=df.Close  # type: ignore[attr-defined]
    sig=pd.Series(0, index=df.index)  # type: ignore[arg-type]
    try:
        rs=rsi(c,14)  # type: ignore[arg-type]
        s200=sma(c,200)  # type: ignore[arg-type]
        try: o=df.Open  # type: ignore[attr-defined]
        except AttributeError: o=c  # type: ignore
        green=(c>o).fillna(False)  # type: ignore[attr-defined]
        entry=(rs<25) & (c>s200) & green  # type: ignore[operator]
        sig[entry.fillna(False)]=1  # type: ignore[index]
        sig[(rs>60).fillna(False)]=-1  # type: ignore[operator]
        sig[entry.fillna(False)]=1
    except (TypeError, ValueError, AttributeError):
        pass
    return sig  # type: ignore[return-value]

def _sig_scalp_ema_5(df: pd.DataFrame) -> pd.Series:
    """70% hunt: EMA10 bounce in uptrend 5% 2d."""
    c=df.Close  # type: ignore[attr-defined]
    sig=pd.Series(0, index=df.index)  # type: ignore[arg-type]
    try:
        e10=ema(c,10); s50=sma(c,50)  # type: ignore[arg-type]
        uptrend=(c>s50).fillna(False)  # type: ignore[attr-defined]
        cross=(c>e10) & (c.shift(1)<=e10.shift(1))  # type: ignore[operator]
        entry=uptrend & cross.fillna(False)  # type: ignore[operator]
        sig[entry]=1  # type: ignore[index]
        sig[(c<e10).fillna(False)]=-1  # type: ignore[operator]
        sig[entry]=1
    except (TypeError, ValueError, AttributeError):
        pass
    return sig  # type: ignore[return-value]

def _sig_scalp_vol_5(df: pd.DataFrame) -> pd.Series:
    """70% hunt: volume 2.5x spike + green 5% 2d."""
    c=df.Close  # type: ignore[attr-defined]
    sig=pd.Series(0, index=df.index)  # type: ignore[arg-type]
    try:
        vol_ma=df.Volume.rolling(20).mean()  # type: ignore[attr-defined]
        try: o=df.Open  # type: ignore[attr-defined]
        except AttributeError: o=c  # type: ignore
        green=(c>o).fillna(False)  # type: ignore[attr-defined]
        entry=green & (df.Volume > vol_ma*2.5).fillna(False)  # type: ignore[operator]
        entry=entry & (c > sma(c,50)).fillna(False)  # type: ignore[operator]
        sig[entry]=1  # type: ignore[index]
        sig[(c< sma(c,20)).fillna(False)]=-1  # type: ignore[operator]
        sig[entry]=1
    except (TypeError, ValueError, AttributeError):
        pass
    return sig  # type: ignore[return-value]

def _sig_scalp_drop_5(df: pd.DataFrame) -> pd.Series:
    """70% hunt: 3-day drop >10% + RSI2<10 5% 2d (deep oversold bounce)."""
    c=df.Close  # type: ignore[attr-defined]
    sig=pd.Series(0, index=df.index)  # type: ignore[arg-type]
    try:
        rs2=rsi(c,2)  # type: ignore[arg-type]
        drop=(c / c.shift(3) -1) < -0.10  # type: ignore[operator]
        try: o=df.Open  # type: ignore[attr-defined]
        except AttributeError: o=c  # type: ignore
        green=(c>o).fillna(False)  # type: ignore[attr-defined]
        entry=drop.fillna(False) & (rs2<15).fillna(False) & green  # type: ignore[operator]
        sig[entry]=1  # type: ignore[index]
        sig[(rs2>60).fillna(False)]=-1  # type: ignore[operator]
        sig[entry]=1
    except (TypeError, ValueError, AttributeError):
        pass
    return sig  # type: ignore[return-value]

def _sig_scalp_hammer_5(df: pd.DataFrame) -> pd.Series:
    """70% hunt: hammer (lower wick >60% range) + RSI14<30 5% 2d."""
    c=df.Close; lo=df.Low; hi=df.High  # type: ignore[attr-defined]
    sig=pd.Series(0, index=df.index)  # type: ignore[arg-type]
    try:
        try: o=df.Open  # type: ignore[attr-defined]
        except AttributeError: o=c  # type: ignore
        rs=rsi(c,14)  # type: ignore[arg-type]
        rng=hi-lo+1e-9; wick=o-lo; body=abs(c-o)  # type: ignore[operator]
        hammer=((wick/rng>0.6) & (body/rng<0.3) & (c>o)).fillna(False)  # type: ignore[attr-defined]
        entry=hammer & (rs<30).fillna(False)  # type: ignore[operator]
        sig[entry]=1  # type: ignore[index]
        sig[(c<o).fillna(False) & (rs>50).fillna(False)]=-1  # type: ignore[operator]
        sig[entry]=1
    except (TypeError, ValueError, AttributeError):
        pass
    return sig  # type: ignore[return-value]

def _sig_scalp_rsi2_3_loose(df: pd.DataFrame) -> pd.Series:
    """70% hunt B: RSI2<15 + SMA200 green 3% 2d (looser)."""
    c=df.Close  # type: ignore[attr-defined]
    sig=pd.Series(0, index=df.index)  # type: ignore[arg-type]
    try:
        rs2=rsi(c,2)  # type: ignore[arg-type]
        s200=sma(c,200)  # type: ignore[arg-type]
        try: o=df.Open  # type: ignore[attr-defined]
        except AttributeError: o=c  # type: ignore
        green=(c>o).fillna(False)  # type: ignore[attr-defined]
        entry=(rs2<15) & (c>s200) & green  # type: ignore[operator]
        sig[entry.fillna(False)]=1  # type: ignore[index]
        sig[(rs2>60).fillna(False)]=-1  # type: ignore[operator]
        sig[entry.fillna(False)]=1
    except (TypeError, ValueError, AttributeError):
        pass
    return sig  # type: ignore[return-value]


# ponytail: 3 higher-R methods (hr_orb/hr_pdl/hr_rev2d) tested and removed. Both gates FAILED:
#   2y pooled n=200 qualifiers (in-sample):
#     hr_orb    32.9% win exp +0.69 n=33  wilson 0.0
#     hr_pdl    50.8% win exp +1.09 n=111 wilson 4.6
#     hr_rev2d  24.2% win exp -0.40 n=44  wilson 0.0
#   2y walk-forward OOS across 20 LQ45 tickers (out-of-sample):
#     all 3 methods: 12.5% win (2/16 trades)  -- worse than baseline scalp_ema_5 (33-60% OOS)
# Removed from STRATS. Re-add only with OOS win >= 50% across >= 50 pooled trades.
# ponytail: div_bull (Setup C, RSI bullish divergence + vol>1.2x, TP5/SL3/Time3 R1.67) tested:
#   2y pooled n=200: 0.0% win exp -0.76 n=4 wilson 0.0
#   2y WF OOS 20 LQ45: 0% (0/0 trades) — too rare to measure, no edge
# Removed. Scanner (scan.py div_bull field) stays — strat too rare.
# ponytail: vcp_cmf (Setup A, VCP+CMF rising 3d, TP5/SL3/Time3 R1.67) tested:
#   2y pooled n=200: 20.0% win n=6 wilson 0.0 exp +0.45 (tight 6% + c>s50, still n=6 too rare)
#   even relaxed (tight 4%->6%, stage2 c>s50>s200->c>s50, removed adtv gate) — CMF slope not lifting vcp_breakout (25% n=14)
#   2y WF OOS 20 LQ45: 25.0% (3/12) — no edge persists
# Removed. Price-only + CMF level not enough; need broker concentration or foreign flow for 70%.

STRATS = {"vcp_breakout": _sig_vcp_breakout, "pullback_50": _sig_pullback_50, "ema21_bounce": _sig_ema21_bounce, "rsi_oversold": _sig_rsi_oversold, "stoch_green_vol": _sig_stoch_green_vol, "rsi2_scalp": _sig_rsi2_scalp, "scalp_rsi2_5": _sig_scalp_rsi2_5, "scalp_stoch_5": _sig_scalp_stoch_5, "scalp_gap_5": _sig_scalp_gap_5, "scalp_vcp_5": _sig_scalp_vcp_5, "scalp_rsi14_5": _sig_scalp_rsi14_5, "scalp_ema_5": _sig_scalp_ema_5, "scalp_vol_5": _sig_scalp_vol_5, "scalp_drop_5": _sig_scalp_drop_5, "scalp_hammer_5": _sig_scalp_hammer_5, "scalp_rsi2_3": _sig_scalp_rsi2_3_loose, "scalp_ema_3": _sig_scalp_ema_5, "scalp_drop_3": _sig_scalp_drop_5}

def run(history: list[dict], strat: str = "vcp_breakout", cap: float = 10_000_000, market_history: list[dict] | None = None) -> dict:
    df = to_frame(history)
    if len(df) < 60:
        return {"error":"<60 bars","trades":[],"stats":{}}
    fn = STRATS.get(strat, _sig_vcp_breakout)
    try:
        sig = fn(df)  # type: ignore
    except Exception as e:
        return {"error":str(e)[:120],"trades":[],"stats":{}}
    # next-open entry: shift buy signal 1d to avoid same-bar close lookahead
    try:
        entry_sig = (sig==1).shift(1).fillna(False)  # type: ignore[attr-defined]
    except Exception:
        entry_sig = (sig==1)  # type: ignore
    trades=[]; cash=cap; holding=False; entry=0; entry_date=None; shares=0; hi=0; entry_idx=None
    for i, (date,row) in enumerate(df.iterrows()):  # type: ignore
        try:
            close=float(row["Close"])  # type: ignore
            low=float(row["Low"]); high=float(row["High"])  # type: ignore
            open_p=float(row["Open"]) if "Open" in row else close  # type: ignore
            d=str(date.date()) if hasattr(date,"date") else str(date)  # type: ignore
        except (TypeError, ValueError, AttributeError):
            continue
        if not holding:
            try:
                if entry_sig.loc[date]:  # type: ignore
                    # fill at open with slip
                    fill = open_p*(1+SLIP)
                    holding=True; entry=fill; entry_date=d; entry_idx=i
                    shares=int(cash // max(entry*(1+FEE_BUY),1))
                    cash-=shares*entry*(1+FEE_BUY); hi=entry
            except (KeyError, TypeError, ValueError, AttributeError):
                pass
        else:
            hi=max(hi, high)
            sell=None; reason=None
            is_scalp = strat.startswith("scalp_")  # type: ignore[operator]
            is_3pct = strat.endswith("_3")  # type: ignore[operator]
            if is_scalp:
                tp = 1.03 if is_3pct else 1.05
                tp_label = "TP 3%" if is_3pct else "TP 5%"
                if low <= entry*0.95:
                    sell=entry*0.95*(1-SLIP); reason="SL 5%"
                elif high >= entry*tp:
                    sell=entry*tp*(1-SLIP); reason=tp_label
                elif entry_idx is not None and (i - entry_idx) >= 2:
                    sell=close*(1-SLIP); reason="Time 2"
                else:
                    try:
                        if sig.loc[date]==-1:  # type: ignore
                            sell=close*(1-SLIP); reason="Exit"
                    except (KeyError, TypeError):
                        pass
            else:
                if entry_idx is not None and (i - entry_idx) >= 20:
                    sell=close*(1-SLIP); reason="Time 20"
                elif low <= entry*0.92:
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
                # regime tag at entry
                regime="?"
                try:
                    from .regime import regime_of, tag_ihsg_stage, tag_atr_regime  # type: ignore
                    ihsg_map = tag_ihsg_stage(market_history) if market_history else {}
                    atr_map = tag_atr_regime(df)  # type: ignore[arg-type]
                    regime = regime_of(entry_date, ihsg_map, atr_map)  # type: ignore[arg-type]
                except Exception:
                    regime="?"
                trades.append({"entry_date":entry_date,"exit_date":d,"entry":round(entry,2),"exit":round(sell,2),"pct":round(pct,2),"reason":reason,"regime":regime})
                holding=False; shares=0; hi=0; entry_idx=None
    # MTM open position (B): track but don't count in win-rate
    open_trade=None
    if holding and entry and shares:
        try:
            last_close=float(df.Close.iloc[-1])  # type: ignore[attr-defined]
            last_date=str(df.index[-1].date()) if hasattr(df.index[-1],"date") else str(df.index[-1])  # type: ignore
            unreal=(last_close-entry)/entry*100
            open_trade={"entry_date":entry_date,"entry":round(entry,2),"last_close":round(last_close,2),"unreal_pct":round(unreal,2),"bars_held":len(df)-len(trades)}
        except Exception:
            open_trade=None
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
    # expectancy + Wilson CI (95%)
    try:
        p=wins/tot if tot else 0
        expectancy=round(p*avg_win + (1-p)*avg_loss,2) if tot else 0
        z=1.96; n=tot
        if n:
            denom=1+z*z/n; centre=(p+z*z/(2*n))/denom
            half=z*math.sqrt(p*(1-p)/n + z*z/(4*n*n))/denom
            wilson_low=round(max(0,(centre-half)*100),1); wilson_high=round(min(100,(centre+half)*100),1)
        else:
            wilson_low=wilson_high=0.0
    except Exception:
        expectancy=0; wilson_low=wilson_high=0.0
    # regime contribution with Wilson per regime (gated n>=10)
    regime_stats={}
    try:
        for rg in ("Trending","Choppy","Bear/HighVol"):
            rs=[t for t in trades if t.get("regime")==rg]
            tot_r=len(rs); wins_r=len([t for t in rs if t.get("pct",0)>0])
            wr=round(wins_r/tot_r*100,1) if tot_r else 0
            avg_w=round(sum(t["pct"] for t in rs if t["pct"]>0)/wins_r,2) if wins_r else 0
            avg_l=round(sum(t["pct"] for t in rs if t["pct"]<=0)/(tot_r-wins_r),2) if tot_r>wins_r else 0
            exp_r=round(wins_r/tot_r*avg_w + (1-wins_r/tot_r)*avg_l,2) if tot_r else 0
            # Wilson per regime
            try:
                p_r=wins_r/tot_r if tot_r else 0; z=1.96; n=tot_r
                if n>=10:
                    denom=1+z*z/n; centre=(p_r+z*z/(2*n))/denom; half=z*math.sqrt(p_r*(1-p_r)/n + z*z/(4*n*n))/denom
                    wl=round(max(0,(centre-half)*100),1); wh=round(min(100,(centre+half)*100),1)
                else:
                    wl=wh=0.0
            except Exception:
                wl=wh=0.0
            regime_stats[rg]={
                "total":tot_r,"wins":wins_r,"winrate":wr,"avg_win":avg_w,"avg_loss":avg_l,"expectancy":exp_r,"wilson_low":wl,"wilson_high":wh
            }
    except Exception:
        regime_stats={}
    return {"strategy":strat,"trades":trades[-5:][::-1],"open":open_trade,"stats":{"total":tot,"wins":wins,"winrate":winrate,"avg_win":avg_win,"avg_loss":avg_loss,"pf":pf,"expectancy":expectancy,"wilson_low":wilson_low,"wilson_high":wilson_high,"bars":len(df)},"regime_stats":regime_stats}
