"""trading-cli — run and print today picks, backtest leaderboard, entry."""
from __future__ import annotations
import argparse, json, sys, time
from datetime import datetime, timezone, timedelta
from .scan import scan_universe  # type: ignore[import-untyped]
from .backtest import run as bt_run  # type: ignore[import-untyped]
from .entry import plan as entry_plan  # type: ignore[import-untyped]
from .indicators import to_frame  # type: ignore[import-untyped]
from . import __version__

WIB = timezone(timedelta(hours=7))

def _fmt_pct(v):
    return f"{v:.1f}%" if isinstance(v,(int,float)) else "-"

def _fmt(v, d=2):
    return f"{v:.{d}f}" if isinstance(v,(int,float)) else "-"

def _verdict(tmpl_score, vcp_score, stage):
    if tmpl_score>=7 and vcp_score>=60 and "Stage 2" in stage: return "BUY SETUP"
    if tmpl_score>=6 and vcp_score>=40: return "WATCH"
    if tmpl_score>=5: return "EARLY"
    return "WAIT"

def _run_doctor(as_json: bool):
    import json as _json
    from .cache import DB_PATH as _dbp
    try:
        import yfinance as _yf  # type: ignore[import-untyped]
        yf_ver = getattr(_yf, "__version__", "?")
    except Exception:
        yf_ver = "?"
    probes = ["^JKSE", "BBCA", "BBRI", "TLKM", "ASII", "UNTR"]
    ok=0; fails=[]
    for t in probes:
        try:
            from .data import fetch_history
            h = fetch_history(t, period="1mo", force=True)
            if h and len(h) > 5: ok+=1
            else: fails.append(f"{t}: empty")
        except Exception as e:
            fails.append(f"{t}: {str(e)[:60]}")
    # cache stats
    try:
        sz = _dbp.stat().st_size if _dbp.exists() else 0  # type: ignore[attr-defined]
        mode = "WAL"
    except Exception:
        sz=0; mode="?"
    info={"yfinance":yf_ver,"cache":str(_dbp),"cache_size":sz,"cache_mode":mode,"probe_ok":ok,"probe_total":len(probes),"fails":fails}
    if as_json:
        print(_json.dumps(info, indent=2))
    else:
        print(f"doctor  yfinance {yf_ver}  cache {info['cache']} {sz//1024}KB {mode}")
        print(f"probe {ok}/{len(probes)} ok")
        for f in fails: print(f"  fail {f}")
        if ok < len(probes): print("hint: --clear-cache or lower --workers if 401/429")

def main(argv=None):
    p = argparse.ArgumentParser(prog="trading-cli", description="IDX Minervini CLI — today picks + backtest win-rate + entry")
    p.add_argument("--ticker", help="single ticker deep dive (e.g. BBCA)")
    p.add_argument("--top", type=int, default=10, help="how many interesting to show (default 10)")
    p.add_argument("--workers", type=int, default=8, help="fetch workers (1-16)")
    p.add_argument("--period", default="1y", choices=["1mo","3mo","6mo","1y","2y"], help="history period")
    p.add_argument("--force", action="store_true", help="bypass cache")
    p.add_argument("--scan-only", action="store_true", help="skip backtests (fast)")
    p.add_argument("--json", action="store_true", help="machine JSON output")
    p.add_argument("--limit", type=int, default=0, help="limit universe for quick test (debug)")
    p.add_argument("--validate", action="store_true", help="walk-forward OOS validation (requires 2y)")
    p.add_argument("--universe-file", help="CSV/TXT with tickers (one per line or comma)")
    p.add_argument("--vcp-tight", type=float, default=6.0, help="VCP tight threshold %% (default 6)")
    p.add_argument("--vcp-vol", type=float, default=0.7, help="VCP vol dry-up ratio (default 0.7)")
    p.add_argument("--doctor", action="store_true", help="probe yfinance + cache health")
    p.add_argument("--clear-cache", action="store_true", help="clear cache DB")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    args = p.parse_args(argv)
    if args.clear_cache:
        from .cache import DB_PATH as _dbp
        try:
            _dbp.unlink(missing_ok=True)  # type: ignore[attr-defined]
            print(f"cache cleared {_dbp}")
        except Exception as e:
            print(f"clear failed: {e}")
        return 0
    if args.doctor:
        _run_doctor(args.json)
        return 0
    # clamp
    args.workers = max(1, min(16, args.workers))
    args.top = max(1, min(100, args.top))

    tickers=None
    if args.universe_file:
        from .universe import load_universe_file  # type: ignore[attr-defined]
        tickers=load_universe_file(args.universe_file)  # type: ignore[attr-defined]
        if args.limit: tickers=tickers[:args.limit]
    elif args.ticker:
        tickers=[args.ticker.strip().upper().replace(".JK","")]
    elif args.limit:
        from .universe import IHSG_TICKERS
        tickers=IHSG_TICKERS[:args.limit]

    now = datetime.now(WIB).strftime("%Y-%m-%d %H:%M WIB")
    if not args.json:
        print(f"\nTRADING-CLI — IHSG Minervini  •  {now}  •  universe ~900 IDX")
        print("Scanning Trend Template (8) + VCP + RS vs IHSG …")
        sys.stdout.flush()

    res_counter=[0]
    def _cb(t):
        res_counter[0]+=1
        if res_counter[0]%100==0 and not args.json:
            print(".", end="", flush=True)
    res = scan_universe(tickers=tickers, period=args.period, workers=args.workers, top=args.top, force=args.force, progress_cb=_cb, vcp_tight=args.vcp_tight, vcp_vol=args.vcp_vol)
    # Q2 strict + Q3 footnote: split qualifiers vs near-miss, surface fetch fail rate
    all_results = res.get("results", [])
    qualifiers = [r for r in all_results if (r.get("pass") or r.get("template_score",0)>=6) and r.get("vcp_score",0)>=30]
    qualifiers.sort(key=lambda x: (x.get("combo",0), x.get("template_score",0)), reverse=True)
    if qualifiers:
        interesting = qualifiers[:args.top]
        near_miss = [r for r in all_results if r not in interesting][:max(0, args.top - len(interesting))]
        # if fewer qualifiers than top, fill near_miss to reach 10 but flagged WAIT
        if len(interesting) < args.top:
            near_miss = [r for r in all_results if r not in interesting][:args.top - len(interesting)]
        else:
            near_miss = []
    else:
        interesting = []
        near_miss = sorted(all_results, key=lambda x: x.get("combo",0), reverse=True)[:args.top]
    # fetch fail footnote
    total_universe = len(tickers) if tickers else res.get("scanned", 0)
    fail_cnt = sum(1 for r in all_results if r.get("error"))
    rs_n = len(res.get("universe_rets", []))

    # entry plans always (even scan-only)
    for r in interesting:
        try:
            df=r.get("df")
            if df is not None:
                r["entry"]=entry_plan(df)
        except Exception:
            r["entry"]={}
    ihsg_hist = res.get("ihsg_hist")  # for regime contribution
    # backtests for interesting (unless scan-only) — with regime tagging
    if not args.scan_only and interesting:
        if not args.json:
            print(f"Backtesting {len(interesting)} setups (VCP / Pullback50 / EMA21 / RSI / Stoch + scalps) …")
        for r in interesting:
            h=r.get("history")
            if not h: continue
            r["backtests"]={}
            for strat in ("vcp_breakout","pullback_50","ema21_bounce","rsi_oversold","stoch_green_vol","rsi2_scalp","scalp_rsi2_5","scalp_stoch_5","scalp_gap_5","scalp_vcp_5","scalp_rsi14_5","scalp_ema_5","scalp_vol_5","scalp_drop_5","scalp_hammer_5","scalp_rsi2_3","scalp_ema_3","scalp_drop_3"):
                try:
                    r["backtests"][strat]=bt_run(h, strat=strat, market_history=ihsg_hist)
                except Exception as e:
                    r["backtests"][strat]={"error":str(e)[:80]}
            # best strat by expectancy (then winrate)
            best=None; best_exp=-999; best_wr=-1
            for k,v in r["backtests"].items():
                st=v.get("stats") or {}
                exp=st.get("expectancy"); wr=st.get("winrate")
                exp_v=exp if isinstance(exp,(int,float)) else -999
                if exp_v>best_exp or (exp_v==best_exp and isinstance(wr,(int,float)) and wr>best_wr):
                    best_exp=exp_v; best_wr=wr if isinstance(wr,(int,float)) else best_wr; best=k
            r["best_strat"]=best
            r["best_winrate"]=best_wr
            r["best_expectancy"]=best_exp

    # optional walk-forward OOS (gated on 2y ~500 bars; step 60 needs ~372) — with regime split
    wf_results={}; wf_regime={}
    wf_note=None
    if args.validate and not args.scan_only:
        if args.period != "2y":
            wf_note = "need --period 2y for validation (1y insufficient)"
        elif interesting:
            from .validate import walk_forward
            for r in interesting[:3]:
                h=r.get("history") or []
                if len(h)<312: continue
                wf_results[r["ticker"]]={s: walk_forward(h, strat=s, market_history=ihsg_hist) for s in ("vcp_breakout","pullback_50","ema21_bounce","rsi_oversold","stoch_green_vol","rsi2_scalp","scalp_rsi2_5","scalp_stoch_5","scalp_gap_5","scalp_vcp_5","scalp_rsi14_5","scalp_ema_5","scalp_vol_5","scalp_drop_5","scalp_hammer_5","scalp_rsi2_3","scalp_ema_3","scalp_drop_3")}
            # pooled regime contribution for forward OOS: aggregate best strat per ticker regime
            try:
                from collections import Counter, defaultdict
                reg_tot=defaultdict(lambda: {"wins":0,"total":0,"exp":[]})
                for tk, d in wf_results.items():
                    for s,w in d.items():
                        if w.get("oos_total",0):
                            for rg, st in (w.get("regime_oos") or {}).items():
                                reg_tot[rg]["total"]+=st["total"]
                                reg_tot[rg]["wins"]+=st["wins"]
                wf_regime={k: {"winrate": round(v["wins"]/v["total"]*100,1) if v["total"] else 0, "total":v["total"]} for k,v in reg_tot.items()}
            except Exception:
                wf_regime={}

    # leaderboard across qualifiers — pooled stats ranked by expectancy
    leaderboard={}
    lb_source = interesting if qualifiers else []
    if not args.scan_only and lb_source:
        for strat in ("vcp_breakout","pullback_50","ema21_bounce","rsi_oversold","stoch_green_vol","rsi2_scalp","scalp_rsi2_5","scalp_stoch_5","scalp_gap_5","scalp_vcp_5","scalp_rsi14_5","scalp_ema_5","scalp_vol_5","scalp_drop_5","scalp_hammer_5","scalp_rsi2_3","scalp_ema_3","scalp_drop_3"):
            wrs=[]; exps=[]; pfs=[]; totals=[]; wilson_lows=[]
            for r in lb_source:
                st=(r.get("backtests",{}).get(strat,{}).get("stats") or {})
                wr=st.get("winrate"); exp=st.get("expectancy"); pf=st.get("pf"); tot=st.get("total"); wl=st.get("wilson_low")
                if isinstance(wr,(int,float)): wrs.append(wr)
                if isinstance(exp,(int,float)): exps.append(exp)
                if isinstance(pf,(int,float)): pfs.append(pf)
                if isinstance(tot,int): totals.append(tot)
                if isinstance(wl,(int,float)): wilson_lows.append(wl)
            if wrs:
                leaderboard[strat]={
                    "avg_winrate": round(sum(wrs)/len(wrs),1), "best": round(max(wrs),1), "count": len(wrs),
                    "avg_expectancy": round(sum(exps)/len(exps),2) if exps else 0,
                    "pooled_trades": sum(totals), "wilson_low": round(min(wilson_lows),1) if wilson_lows else 0
                }
        # family: mean_rev = avg of rsi+stoch pooled
        if "rsi_oversold" in leaderboard and "stoch_green_vol" in leaderboard:
            a=leaderboard["rsi_oversold"]; b=leaderboard["stoch_green_vol"]
            leaderboard["mean_rev (family)"]={"avg_winrate": round((a["avg_winrate"]+b["avg_winrate"])/2,1), "best": max(a["best"],b["best"]), "count": a["count"], "avg_expectancy": round((a["avg_expectancy"]+b["avg_expectancy"])/2,2), "pooled_trades": a["pooled_trades"]+b["pooled_trades"], "wilson_low": min(a["wilson_low"],b["wilson_low"])}

    # pooled regime contribution (backtest) across interesting
    regime_pooled={}
    if not args.scan_only and interesting:
        for rg in ("Trending","Choppy","Bear/HighVol"):
            tot=wins=0; exps=[]
            for r in interesting:
                for st_data in (r.get("backtests") or {}).values():
                    rs=(st_data.get("regime_stats") or {}).get(rg)
                    if rs:
                        tot+=rs["total"]; wins+=rs["wins"]
                        if isinstance(rs.get("expectancy"),(int,float)): exps.append(rs["expectancy"])
            if tot:
                regime_pooled[rg]={
                    "total":tot,"wins":wins,"winrate": round(wins/tot*100,1) if tot else 0,
                    "expectancy": round(sum(exps)/len(exps),2) if exps else 0
                }
    if args.json:
        out={"as_of":now,"elapsed":res["elapsed"],"scanned":res["scanned"],"fail":fail_cnt,"rs_n":rs_n,"leaderboard":leaderboard,"wf":wf_results,"wf_regime":wf_regime,"wf_note":wf_note,"regime_pooled":regime_pooled,"picks":[{k:v for k,v in r.items() if k not in ("history","df")} for r in interesting],"near_miss":[{k:v for k,v in r.items() if k not in ("history","df")} for r in near_miss]}
        print(json.dumps(out, indent=2, ensure_ascii=False, default=str))
        return 0

    # ── HUMAN PRINT ──
    print(f"Done in {res['elapsed']}s — scanned {res['scanned']}/{total_universe} (fail {fail_cnt}, RS n={rs_n}, IHSG bars {res['ihsg_bars']})\n")
    if not interesting:
        print("No stock passed strict filter today (Stage 2 + TMPL≥6 + VCP≥30). Market likely Stage 3/4 or choppy.")
        if near_miss:
            print(f"Showing closest {len(near_miss)} NEAR MISS (not buyable — WAIT) — ranked by combo:\n")
            # print near_miss table with forced WAIT
            print(f"{'#':>2} {'TICKER':6} {'PRICE':>7} {'TMPL':>4} {'STAGE':18} {'VCP':>3} {'RS':>5} {'VERDICT':12}")
            print("─"*80)
            for i,r in enumerate(near_miss,1):
                close=r.get("close") or 0
                tmpl=r.get("template_score",0); vcp=r.get("vcp_score",0)
                rs=r.get("rs_pct"); rs_s=f"{rs:.0f}" if isinstance(rs,(int,float)) else "-"
                print(f"{i:2} {r['ticker']:6} {close:7.0f} {tmpl:>2}/8 {(r.get('stage') or '')[:18]:18} {vcp:3.0f} {rs_s:>5} {'WAIT':12}")
            print()
        print("Try --limit 50 or --period 2y for debug.")
        return 0

    # 70% hunt highlight for 5% 2d scalps
    scalp_cands = [(k,s) for k,s in leaderboard.items() if k.startswith("scalp_") and s["avg_winrate"]>=60]
    if scalp_cands and not args.scan_only:
        print("─ 70% HUNT (5% TP/5% SL, 2-day scalps, fees included) ─")
        for k,s in sorted(scalp_cands, key=lambda kv: kv[1]["avg_winrate"], reverse=True):
            flag = " ✅ 70%+" if s["avg_winrate"]>=70 else " ~60%"
            print(f"  {k:15} win {s['avg_winrate']:4.1f}% exp {s.get('avg_expectancy',0):+5.2f}% pooled n={s['pooled_trades']} Wilson≥{s['wilson_low']:.0f}%{flag}")
        print(f"  target 70% win +5%/-5% 1:1 → breakeven 50%, 70% → +2% exp/trade gross\n")
    # regime contribution (backtest)
    if regime_pooled:
        print("─ REGIME CONTRIBUTION (backtest pooled, per-trade regime at entry) ─")
        for rg in ("Trending","Choppy","Bear/HighVol"):
            s=regime_pooled.get(rg)
            if not s or not s["total"]: continue
            print(f"  {rg:13} win {s['winrate']:4.1f}% exp {s['expectancy']:+5.2f}% n={s['total']} wins {s['wins']}")
        print()
    # leaderboard ranked by expectancy (pooled trades + Wilson guard)
    if leaderboard:
        print("─ BACKTEST LEADERBOARD (ranked by expectancy, pooled; 2y fees+slip) ─")
        ranked=sorted(leaderboard.items(), key=lambda kv: (kv[1].get("avg_expectancy",0), kv[1]["avg_winrate"]), reverse=True)
        for strat, s in ranked:
            star = " ★ BEST" if s==ranked[0][1] else ""
            exp=s.get("avg_expectancy",0); pt=s.get("pooled_trades",0); wl=s.get("wilson_low",0)
            print(f"  {strat:15}  exp {exp:+5.2f}%  win {s['avg_winrate']:4.1f}% (Wilson≥{wl:.1f}%)  best {s['best']:4.1f}%  pooled n={pt}{star}")
        print(f"  fees 0.15% buy +0.25% sell +0.10% slip / stop 8% trail 10%  |  next-open entry\n")
    if wf_results:
        print("─ WALK-FORWARD OOS (top 3, train 252 step 60, warmup 100) ─")
        for tk, d in wf_results.items():
            print(f"  {tk}:")
            for s, w in d.items():
                if "error" in w: continue
                rg=w.get("regime_oos") or {}
                rg_s=" ".join(f"{k}:{v['winrate']:.0f}%({v['total']})" for k,v in rg.items() if v["total"])
                print(f"    {s:15} OOS {w['oos_winrate']:4.1f}% ({w['oos_wins']}/{w['oos_total']}) windows {w['windows']} {rg_s}")
        if wf_regime:
            print("  Pooled OOS regime:", " ".join(f"{k} {v['winrate']:.0f}% n={v['total']}" for k,v in wf_regime.items() if v["total"]))
        print()

    # wf note if gated
    if wf_note:
        print(f"─ WALK-FORWARD: {wf_note} ─\n")
    # family note if present
    if "mean_rev (family)" in leaderboard:
        m=leaderboard["mean_rev (family)"]
        print(f"  mean_rev family  avg {m['avg_winrate']:4.1f}%  (rsi+stoch grouped)\n")
    # table header
    print(f"─ TODAY'S INTERESTING ({len(interesting)}) — strict qualifiers ─")
    print(f"{'#':>2} {'TICKER':6} {'PRICE':>7} {'TMPL':>4} {'STAGE':18} {'VCP':>3} {'RS':>5} {'SETUP':12} {'ENTRY':18} {'STOP':>7} {'RISK':>5} {'DIV':>3}")
    print("─"*116)
    for i,r in enumerate(interesting,1):
        close=r.get("close") or 0
        tmpl=r.get("template_score",0)
        stage=(r.get("stage") or "")[:18]
        vcp=r.get("vcp_score",0)
        rs=r.get("rs_pct")
        rs_s=f"{rs:.0f}" if isinstance(rs,(int,float)) else "-"
        verdict=_verdict(tmpl, vcp, r.get("stage",""))
        entry=r.get("entry") or {}
        bz=entry.get("buy_zone")
        if isinstance(bz,(list,tuple)) and len(bz)==2:
            entry_s=f"{bz[0]:.0f}-{bz[1]:.0f}"
        else:
            # pivot fallback
            piv=entry.get("pivot")
            entry_s=f"~{piv:.0f}" if isinstance(piv,(int,float)) else "-"
        stop=entry.get("stop")
        stop_s=f"{stop:.0f}" if isinstance(stop,(int,float)) else "-"
        risk=entry.get("risk_pct")
        risk_s=f"{risk:.1f}%" if isinstance(risk,(int,float)) else "-"
        tmpl_s=f"{tmpl}/8"
        div_s="✓" if r.get("div_bull") else "-"
        print(f"{i:2} {r['ticker']:6} {close:7.0f} {tmpl_s:>4} {stage:18} {vcp:3.0f} {rs_s:>5} {verdict:12} {entry_s:18} {stop_s:>7} {risk_s:>5} {div_s:>3}")
    if near_miss:
        print(f"\n─ NEAR MISS ({len(near_miss)}) — closest not qualifying (WAIT) ─")
        print(f"{'#':>2} {'TICKER':6} {'PRICE':>7} {'TMPL':>4} {'STAGE':18} {'VCP':>3} {'RS':>5} {'VERDICT':12}")
        print("─"*80)
        for i,r in enumerate(near_miss,1):
            close=r.get("close") or 0
            tmpl=r.get("template_score",0); vcp=r.get("vcp_score",0)
            rs=r.get("rs_pct"); rs_s=f"{rs:.0f}" if isinstance(rs,(int,float)) else "-"
            print(f"{i:2} {r['ticker']:6} {close:7.0f} {tmpl:>2}/8 {(r.get('stage') or '')[:18]:18} {vcp:3.0f} {rs_s:>5} {'WAIT':12}")

    print("\n─ HOW TO ENTER (Minervini) ─")
    for i,r in enumerate(interesting[:5],1):
        entry=r.get("entry") or {}
        if "error" in entry:
            continue
        best=r.get("best_strat"); wr=r.get("best_winrate")
        bt_info=""
        if best and isinstance(wr,(int,float)):
            st=(r.get("backtests",{}).get(best,{}).get("stats") or {})
            exp=st.get("expectancy"); wl=st.get("wilson_low")
            exp_s=f" exp {exp:+.1f}%" if isinstance(exp,(int,float)) else ""
            wl_s=f" Wilson≥{wl:.0f}%" if isinstance(wl,(int,float)) else ""
            bt_info=f" | best {best} win {wr:.1f}%{exp_s}{wl_s} (n={st.get('total',0)} pf {st.get('pf')})"
        print(f"\n{i}. {r['ticker']} — {r.get('stage')}  TMPL {r.get('template_score')}/8  VCP {r.get('vcp_score')}/100{bt_info}{'  ✓ BULL DIV' if r.get('div_bull') else ''}")
        # checks
        checks=r.get("checks") or {}
        fails=[k for k,v in checks.items() if v == False]  # noqa: E712
        passes=[k for k,v in checks.items() if v == True]  # noqa: E712
        if fails:
            print(f"   Missing TMPL: {', '.join(fails[:4])}")
        # vcp note
        vcpd=r.get("vcp") or {}
        print(f"   VCP: score {vcpd.get('score')} tight {vcpd.get('tight')} dry {vcpd.get('dryup')} vol {vcpd.get('vol_ratio')} range {vcpd.get('last_range_pct')}%")
        # regime contribution per ticker (best strat)
        try:
            bst=r.get("backtests",{}).get(best,{}) if best else {}
            rs=(bst.get("regime_stats") or {})
            if rs and any(v["total"] for v in rs.values()):
                parts=" ".join(f"{k} {v['winrate']:.0f}% n={v['total']}" for k,v in rs.items() if v["total"])
                print(f"   Regime back: {parts}")
        except Exception:
            pass
        # entry
        piv=entry.get("pivot"); bz=entry.get("buy_zone"); stop=entry.get("stop")
        t1=(entry.get("targets") or {}).get("T1"); t2=(entry.get("targets") or {}).get("T2")
        close=r.get("close")
        if isinstance(piv,(int,float)) and isinstance(bz,(list,tuple)) and len(bz)==2 and isinstance(stop,(int,float)):
            print(f"   Price {close:.0f}  Pivot {piv:.0f}  Buy {bz[0]:.0f}-{bz[1]:.0f}  Stop {stop:.0f} (-{entry.get('risk_pct')}%)")
        else:
            print(f"   {entry.get('note','no entry')}")
        if isinstance(t1,(int,float)):
            print(f"   Targets: T1 {t1:.0f} (+1R)  T2 {t2:.0f} (+2R)  — trail after +1R, never risk >8%")
        # open MTM
        best_bt = r.get("backtests",{}).get(best,{}) if best else {}
        opn = best_bt.get("open")
        if opn:
            print(f"   OPEN {opn['unreal_pct']:+.1f}% since {opn['entry_date']} @ {opn['entry']:.0f} → {opn['last_close']:.0f}")
        if r.get("regime_skip"):
            print(f"   ⚠ regime filter demoted: {r['regime_skip']} (combo -20)")
        # checks detail
        if passes:
            print(f"   ✓ {', '.join(passes[:5])}")

    print("\nNotes: Trend Template 8 = P>150&200, 150>200, 200↑1mo, 50>150&200, P>50, +30% off low, -25% off high, RS≥70. VCP = range tightening + vol dry-up (<0.7×). Stage 2 only. Cardinal Sin stop 8% max.")
    print("Run: trading-cli --ticker BBCA  (deep dive)  |  trading-cli --json > picks.json  |  trading-cli --scan-only (fast)\n")
    return 0

if __name__=="__main__":
    raise SystemExit(main())
