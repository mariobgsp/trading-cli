"""Walk-forward validation — rolling train/test, OOS win-rate vs in-sample."""
from __future__ import annotations
from .backtest import run

def walk_forward(history: list[dict], strat: str = "vcp_breakout", train: int = 252, step: int = 60, market_history: list[dict] | None = None) -> dict:
    if len(history) < train + step:
        return {"error": f"need {train+step} bars, got {len(history)}"}
    oos_trades = 0; oos_wins = 0
    windows = []
    for start in range(0, len(history) - train - step + 1, step):
        train_slice = history[start : start + train]
        # warmup: last 100 of train + test for indicator continuity
        warm = history[max(0, start + train - 100) : start + train + step]
        test_start_date = history[start + train]["date"]
        is_res = run(train_slice, strat=strat, market_history=market_history)
        warm_res = run(warm, strat=strat, market_history=market_history)
        oos_filtered = [t for t in warm_res.get("trades", []) if t.get("entry_date", "") >= test_start_date]
        oos_total = len(oos_filtered)
        oos_win = sum(1 for t in oos_filtered if t.get("pct", 0) > 0)
        oos_trades += oos_total; oos_wins += oos_win
        # per-regime OOS from filtered trades
        reg_oos = {}
        for rg in ("Trending","Choppy","Bear/HighVol"):
            rs=[t for t in oos_filtered if t.get("regime")==rg]
            tot=len(rs); wins=len([t for t in rs if t.get("pct",0)>0])
            reg_oos[rg]={
                "total":tot,"wins":wins,"winrate": round(wins/tot*100,1) if tot else 0,
                "expectancy": round(sum(t["pct"] for t in rs)/tot,2) if tot else 0
            }
        windows.append({"train_winrate": (is_res.get("stats") or {}).get("winrate"), "oos_trades": oos_total, "oos_wins": oos_win, "regime_oos": reg_oos})
    wr = round(oos_wins / oos_trades * 100, 1) if oos_trades else 0.0
    # aggregate regime across windows
    agg={}
    for rg in ("Trending","Choppy","Bear/HighVol"):
        tot=sum(w["regime_oos"][rg]["total"] for w in windows)
        wins=sum(w["regime_oos"][rg]["wins"] for w in windows)
        agg[rg]={
            "total":tot,"wins":wins,"winrate": round(wins/tot*100,1) if tot else 0
        }
    return {"strategy": strat, "windows": len(windows), "oos_total": oos_trades, "oos_wins": oos_wins, "oos_winrate": wr, "regime_oos": agg, "details": windows}
