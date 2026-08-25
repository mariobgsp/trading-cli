"""trading-cli — run and print today picks, backtest leaderboard, entry."""
from __future__ import annotations
import argparse, json, sys, time
from datetime import datetime, timezone, timedelta
from .scan import scan_universe  # type: ignore[import-untyped]
from .backtest import run as bt_run  # type: ignore[import-untyped]
from .entry import plan as entry_plan  # type: ignore[import-untyped]
from .indicators import to_frame  # type: ignore[import-untyped]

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

def main(argv=None):
    p = argparse.ArgumentParser(prog="trading-cli", description="IDX Minervini CLI — today picks + backtest win-rate + entry")
    p.add_argument("--ticker", help="single ticker deep dive (e.g. BBCA)")
    p.add_argument("--top", type=int, default=10, help="how many interesting to show (default 10)")
    p.add_argument("--workers", type=int, default=8, help="fetch workers")
    p.add_argument("--period", default="1y", help="history period 1y/2y/6mo")
    p.add_argument("--force", action="store_true", help="bypass cache")
    p.add_argument("--scan-only", action="store_true", help="skip backtests (fast)")
    p.add_argument("--json", action="store_true", help="machine JSON output")
    p.add_argument("--limit", type=int, default=0, help="limit universe for quick test (debug)")
    args = p.parse_args(argv)

    tickers=None
    if args.ticker:
        tickers=[args.ticker.strip().upper().replace(".JK","")]
    elif args.limit:
        from .universe import IHSG_TICKERS
        tickers=IHSG_TICKERS[:args.limit]

    now = datetime.now(WIB).strftime("%Y-%m-%d %H:%M WIB")
    if not args.json:
        print(f"\nTRADING-CLI — IHSG Minervini  •  {now}  •  universe ~900 IDX")
        print("Scanning Trend Template (8) + VCP + RS vs IHSG …")
        sys.stdout.flush()

    res = scan_universe(tickers=tickers, period=args.period, workers=args.workers, top=args.top, force=args.force)
    interesting = res["interesting"]

    # entry plans always (even scan-only)
    for r in interesting:
        try:
            df=r.get("df")
            if df is not None:
                r["entry"]=entry_plan(df)
        except Exception:
            r["entry"]={}
    # backtests for interesting (unless scan-only)
    if not args.scan_only and interesting:
        if not args.json:
            print(f"Backtesting {len(interesting)} setups (VCP / Pullback50 / EMA21) …")
        for r in interesting:
            h=r.get("history")
            if not h: continue
            r["backtests"]={}
            for strat in ("vcp_breakout","pullback_50","ema21_bounce"):
                try:
                    r["backtests"][strat]=bt_run(h, strat=strat)
                except Exception as e:
                    r["backtests"][strat]={"error":str(e)[:80]}
            # best strat by winrate
            best=None; best_wr=-1
            for k,v in r["backtests"].items():
                wr=(v.get("stats") or {}).get("winrate")
                if isinstance(wr,(int,float)) and wr>best_wr:
                    best_wr=wr; best=k
            r["best_strat"]=best
            r["best_winrate"]=best_wr

    # leaderboard across all interesting: avg winrate per strat
    leaderboard={}
    if not args.scan_only and interesting:
        for strat in ("vcp_breakout","pullback_50","ema21_bounce"):
            wrs=[]
            for r in interesting:
                wr=(r.get("backtests",{}).get(strat,{}).get("stats") or {}).get("winrate")
                if isinstance(wr,(int,float)): wrs.append(wr)
            if wrs:
                leaderboard[strat]= {"avg_winrate": round(sum(wrs)/len(wrs),1), "best": round(max(wrs),1), "count": len(wrs)}

    if args.json:
        out={"as_of":now,"elapsed":res["elapsed"],"scanned":res["scanned"],"leaderboard":leaderboard,"picks":[{k:v for k,v in r.items() if k not in ("history","df")} for r in interesting]}
        print(json.dumps(out, indent=2, ensure_ascii=False, default=str))
        return 0

    # ── HUMAN PRINT ──
    print(f"Done in {res['elapsed']}s — scanned {res['scanned']} (IHSG bars {res['ihsg_bars']})\n")
    if not interesting:
        print("No stock passed filters today. Market likely in Stage 3/4 or choppy.")
        print("Try --limit 50 or --period 2y for debug.")
        return 0

    # leaderboard
    if leaderboard:
        print("─ BACKTEST LEADERBOARD (avg win-rate among today picks, 2y history, fees+slip) ─")
        # rank by avg winrate
        ranked=sorted(leaderboard.items(), key=lambda kv: kv[1]["avg_winrate"], reverse=True)
        for strat, s in ranked:
            star = " ★ BEST" if s==ranked[0][1] else ""
            print(f"  {strat:15}  avg {s['avg_winrate']:4.1f}%  best {s['best']:4.1f}%  (n={s['count']}){star}")
        print(f"  fees 0.15% buy +0.25% sell +0.10% slip / stop 8% cardinal sin\n")

    # table header
    print(f"─ TODAY'S INTERESTING ({len(interesting)}) — ranked by Trend↗VCP↗RS ─")
    print(f"{'#':>2} {'TICKER':6} {'PRICE':>7} {'TMPL':>4} {'STAGE':18} {'VCP':>3} {'RS':>5} {'SETUP':12} {'ENTRY':18} {'STOP':>7} {'RISK':>5}")
    print("─"*110)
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
        print(f"{i:2} {r['ticker']:6} {close:7.0f} {tmpl_s:>4} {stage:18} {vcp:3.0f} {rs_s:>5} {verdict:12} {entry_s:18} {stop_s:>7} {risk_s:>5}")

    print("\n─ HOW TO ENTER (Minervini) ─")
    for i,r in enumerate(interesting[:5],1):
        entry=r.get("entry") or {}
        if "error" in entry:
            continue
        best=r.get("best_strat"); wr=r.get("best_winrate")
        bt_info=""
        if best and isinstance(wr,(int,float)):
            st=(r.get("backtests",{}).get(best,{}).get("stats") or {})
            bt_info=f" | best backtest {best} win {wr:.1f}% (n={st.get('total',0)} pf {st.get('pf')})"
        print(f"\n{i}. {r['ticker']} — {r.get('stage')}  TMPL {r.get('template_score')}/8  VCP {r.get('vcp_score')}/100{bt_info}")
        # checks
        checks=r.get("checks") or {}
        fails=[k for k,v in checks.items() if v == False]  # noqa: E712
        passes=[k for k,v in checks.items() if v == True]  # noqa: E712
        if fails:
            print(f"   Missing TMPL: {', '.join(fails[:4])}")
        # vcp note
        vcpd=r.get("vcp") or {}
        print(f"   VCP: score {vcpd.get('score')} tight {vcpd.get('tight')} dry {vcpd.get('dryup')} vol {vcpd.get('vol_ratio')} range {vcpd.get('last_range_pct')}%")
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
        # checks detail
        if passes:
            print(f"   ✓ {', '.join(passes[:5])}")

    print("\nNotes: Trend Template 8 = P>150&200, 150>200, 200↑1mo, 50>150&200, P>50, +30% off low, -25% off high, RS≥70. VCP = range tightening + vol dry-up (<0.7×). Stage 2 only. Cardinal Sin stop 8% max.")
    print("Run: trading-cli --ticker BBCA  (deep dive)  |  trading-cli --json > picks.json  |  trading-cli --scan-only (fast)\n")
    return 0

if __name__=="__main__":
    raise SystemExit(main())
