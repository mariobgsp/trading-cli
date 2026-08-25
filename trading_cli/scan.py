"""Orchestrator — fetch universe, RS, template, VCP, rank."""
from __future__ import annotations
import concurrent.futures, time
from typing import Any
import pandas as pd  # type: ignore[import-untyped]
from .data import fetch_history, fetch_ihsg_history, batch_fetch  # type: ignore
from .indicators import to_frame, rs_percentile  # type: ignore
from .minervini import trend_template, vcp_score  # type: ignore
from . import universe as uni

def scan_universe(tickers: list[str] | None = None, period="1y", workers=8, top=20, force=False, progress=False) -> dict:
    tickers = tickers or uni.IHSG_TICKERS
    # fetch IHSG first for RS
    ihsg_hist = fetch_ihsg_history(period=period)
    ihsg_frame = to_frame(ihsg_hist) if ihsg_hist else None
    # compute universe 126d returns for RS percentile (need all histories)
    # batch fetch
    start=time.time()
    hist_map=batch_fetch(tickers, period=period, workers=workers, force=force)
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
        vcp=vcp_score(df)
        # combined score: template*12 + vcp*0.6 + RS bonus
        combo = tmpl["score"]*12 + vcp["score"]*0.6
        if rs_pct and rs_pct>=70: combo+=10
        elif rs_pct and rs_pct>=80: combo+=15
        # bonus for near breakout
        if vcp.get("score",0)>=60: combo+=10
        results.append({"ticker":t,"close":tmpl.get("close"),"template_score":tmpl["score"],"checks":tmpl.get("checks"),"stage":tmpl.get("stage"),"vcp_score":vcp["score"],"vcp":vcp,"rs_pct":round(rs_pct,1) if isinstance(rs_pct,(int,float)) else None,"rs_spread":round(rs_spread,1) if isinstance(rs_spread,(int,float)) else None,"combo":round(combo,1),"pass":tmpl.get("pass"),"history":h,"df":df})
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
    return {"elapsed":elapsed,"ihsg_bars":len(ihsg_hist) if ihsg_hist else 0,"scanned":len(results),"results":results,"interesting":interesting,"universe_rets":rets}
