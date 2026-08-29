"""Orchestrator — fetch universe, RS, template, VCP, rank."""
from __future__ import annotations
import concurrent.futures, time
from typing import Any
import pandas as pd  # type: ignore[import-untyped]
from .data import fetch_history, fetch_ihsg_history, batch_fetch  # type: ignore
from .indicators import to_frame, rs_percentile, adtv, atr, cmf, sma, rsi  # type: ignore
from .minervini import trend_template, vcp_score  # type: ignore
from . import universe as uni

def scan_universe(tickers: list[str] | None = None, period="1y", workers=8, top=20, force=False, progress=False, progress_cb=None, vcp_tight: float = 6.0, vcp_vol: float = 0.7) -> dict:
    tickers = tickers or uni.IHSG_TICKERS
    # fetch IHSG first for RS + regime
    ihsg_hist = fetch_ihsg_history(period=period)
    ihsg_frame = to_frame(ihsg_hist) if ihsg_hist else None
    ihsg_stage = None
    try:
        if ihsg_frame is not None and len(ihsg_frame) >= 200:
            ihsg_stage = trend_template(ihsg_frame).get("stage")  # type: ignore
    except Exception:
        ihsg_stage = None
    # compute universe 126d returns for RS percentile (need all histories)
    # batch fetch
    start=time.time()
    hist_map=batch_fetch(tickers, period=period, workers=workers, force=force, progress_cb=progress_cb)
    # build 126d returns list for percentile calc
    rets=[]
    for t,h in hist_map.items():
        try:
            if len(h)>=126:
                r=(h[-1]["close"]/h[-126]["close"]-1)*100
                rets.append(r)
        except (TypeError, ValueError, ZeroDivisionError, KeyError, IndexError):
            pass
    # sort ticker returns for percentile? use rets list as universe
    results=[]
    for t,h in hist_map.items():
        if len(h)<200:
            results.append({"ticker":t,"error":"<200 bars","score":0})
            continue
        df=to_frame(h)
        if df.empty or len(df)<200:
            results.append({"ticker":t,"error":"bad df","score":0}); continue
        # RS
        rs_spread=None; rs_pct=None
        try:
            if len(h)>=126:
                tr=(h[-1]["close"]/h[-126]["close"]-1)*100
                # we need IHSG return
                if ihsg_hist and len(ihsg_hist)>=126:
                    ir=(ihsg_hist[-1]["close"]/ihsg_hist[-126]["close"]-1)*100
                    spread=tr-ir
                    # percentile among rets
                    rs_pct=rs_percentile(tr, [r for r in rets])  # type: ignore
                    rs_spread=spread
        except (TypeError, ValueError, ZeroDivisionError, KeyError):
            rs_pct=None
        tmpl=trend_template(df, rs_pct=rs_pct)
        vcp=vcp_score(df, tight_pct=vcp_tight, vol_ratio_thr=vcp_vol)
        # regime gates: IHSG bear, liquidity, ATR, CMF accumulation (ADTV>5B gated)
        regime_skip=None
        try:
            if ihsg_stage and "Stage 4" in ihsg_stage:
                regime_skip="IHSG Stage4"
            elif adtv(df,20) < 1_000_000_000:  # type: ignore
                regime_skip="low ADTV<1B"
            else:
                av = atr(df,14)  # type: ignore
                atr_pct = float(av.iloc[-1] / df.Close.iloc[-1]) if av is not None and len(av) else 0  # type: ignore
                if atr_pct > 0.05:
                    regime_skip="ATR>5%"
                elif adtv(df,20) > 5_000_000_000:  # only liquid names for CMF filter
                    try:
                        cval=float(cmf(df,20).iloc[-1])  # type: ignore[attr-defined]
                        if cval < 0:
                            regime_skip=regime_skip or "CMF distribution"
                    except Exception:
                        pass
        except Exception:
            regime_skip=None
        # combined score: template*12 + vcp*0.6 + RS bonus
        combo = tmpl["score"]*12 + vcp["score"]*0.6
        if rs_pct and rs_pct>=80: combo+=15
        elif rs_pct and rs_pct>=70: combo+=10
        if vcp.get("score",0)>=60: combo+=10
        if regime_skip:
            combo -= 20  # demote, not hide — keeps near_miss visibility
        # bull divergence (scanner-only, no backtest): today Low < min(Low[t-5..t-20]) AND today RSI > min(RSI[t-5..t-20]) in Stage 2
        div_bull=False
        try:
            s50=sma(df.Close,50); s200=sma(df.Close,200)  # type: ignore
            stage2_now=bool(df.Close.iloc[-1] > s50.iloc[-1] > s200.iloc[-1])  # type: ignore
            if stage2_now and len(df) >= 25:
                rs=rsi(df.Close,14)  # type: ignore
                today_low=df.Low.iloc[-1]  # type: ignore
                prior_low_5_20=df.Low.iloc[-25:-5].min()  # type: ignore
                today_rsi=rs.iloc[-1]  # type: ignore
                prior_rsi_5_20=rs.iloc[-25:-5].min()  # type: ignore
                if today_low < prior_low_5_20 and today_rsi > prior_rsi_5_20:
                    div_bull=True
        except Exception:
            div_bull=False
        results.append({"ticker":t,"close":tmpl.get("close"),"template_score":tmpl["score"],"checks":tmpl.get("checks"),"stage":tmpl.get("stage"),"vcp_score":vcp["score"],"vcp":vcp,"rs_pct":round(rs_pct,1) if isinstance(rs_pct,(int,float)) else None,"rs_spread":round(rs_spread,1) if isinstance(rs_spread,(int,float)) else None,"combo":round(combo,1),"pass":tmpl.get("pass") and not regime_skip,"history":h,"df":df,"regime_skip":regime_skip,"div_bull":div_bull})
    # sort by combo desc, then template desc
    results.sort(key=lambda x: (x.get("combo",0), x.get("template_score",0), x.get("vcp_score",0)), reverse=True)
    # filter to interesting: pass or score>=6 + vcp>=40 or stage 2
    interesting=[r for r in results if (r.get("pass") or r.get("template_score",0)>=6) and r.get("vcp_score",0)>=30][:top]
    if not interesting:
        # fallback top by combo regardless
        interesting=results[:top]
    # remove heavy objects for non-interesting to save mem
    for r in results:
        if r not in interesting:
            r.pop("history",None); r.pop("df",None)
    elapsed=round(time.time()-start,1)
    return {"elapsed":elapsed,"ihsg_bars":len(ihsg_hist) if ihsg_hist else 0,"ihsg_hist":ihsg_hist,"scanned":len(results),"results":results,"interesting":interesting,"universe_rets":rets}
