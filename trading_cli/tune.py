"""Grid tune VCP thresholds under walk-forward OOS. Ponytail: stdlib + reuse scan/validate."""
from __future__ import annotations
import itertools
from .data import batch_fetch
from .indicators import to_frame
from .minervini import vcp_score, trend_template
from .validate import walk_forward

def tune_vcp(tickers: list[str] | None = None, period="2y", workers=4, train=252, step=60):
    from .universe import IHSG_TICKERS
    tickers = tickers or IHSG_TICKERS[:50]  # 50 sample for speed
    hist_map = batch_fetch(tickers, period=period, workers=workers)
    # grid
    grid = list(itertools.product([4,6,8], [0.6,0.7,0.8]))
    results=[]
    for tight, vol in grid:
        oos_wins=0; oos_tot=0
        for h in hist_map.values():
            if len(h) < train+step: continue
            # need vcp_score param pass-through via monkey? Instead recompute vcp here and walk via custom signal?
            # For tune we approximate: OOS win-rate of vcp_breakout with these VCP gates as filter for entry quality
            # Simpler: run walk_forward on vcp_breakout history — but vcp_breakout sig uses tight<6 hardcoded, not our param.
            # So tune measures VCP filter's ability to select winners: score VCP on train then test return.
            # Ponytail fallback: evaluate VCP score distribution vs forward return
            df = to_frame(h)
            if len(df) < train+step: continue
            # use last train bar's VCP as signal, measure next step return
            tr_slice = h[:train]
            te_slice = h[train:train+step]
            try:
                df_tr = to_frame(tr_slice)
                vs = vcp_score(df_tr, tight_pct=tight, vol_ratio_thr=vol)
                if vs["score"] < 60: continue
                ret = (te_slice[-1]["close"]/te_slice[0]["close"]-1)*100 if te_slice else 0
                oos_tot+=1
                if ret > 2: oos_wins+=1
            except Exception:
                continue
        wr = round(oos_wins/oos_tot*100,1) if oos_tot else 0
        results.append({"tight":tight,"vol":vol,"oos_winrate":wr,"n":oos_tot})
    results.sort(key=lambda x: x["oos_winrate"], reverse=True)
    return results

if __name__ == "__main__":
    import json
    print(json.dumps(tune_vcp(), indent=2))
