"""Regime tags — IHSG Stage + ATR vol regime for per-trade contribution."""
from __future__ import annotations
import pandas as pd  # type: ignore[import-untyped]
from .indicators import to_frame, atr  # type: ignore
from .minervini import trend_template  # type: ignore

def tag_ihsg_stage(ihsg_hist: list[dict]) -> dict[str, str]:
    """Map date->Stage string for IHSG history."""
    if not ihsg_hist: return {}
    df = to_frame(ihsg_hist)
    out={}
    # rolling stage per bar: compute TMPL stage on window ending at each bar
    for i in range(200, len(df)):
        sub = df.iloc[:i+1]
        try:
            s = trend_template(sub).get("stage","?")
            d = str(sub.index[-1].date())
            out[d]=s
        except Exception:
            pass
    return out

def tag_atr_regime(df: pd.DataFrame) -> dict[str, str]:
    """Map date-> ATR regime HighVol if ATR/close>5% else Normal."""
    try:
        av = atr(df,14)  # type: ignore
        out={}
        for idx, v in av.items():  # type: ignore
            try:
                c=float(df.loc[idx,"Close"])  # type: ignore
                pct=v/c if c else 0
                d=str(idx.date()) if hasattr(idx,"date") else str(idx)  # type: ignore[attr-defined]
                out[d] = "HighVol" if pct>0.05 else "Normal"
            except Exception:
                pass
        return out
    except Exception:
        return {}

def regime_of(entry_date: str, ihsg_map: dict[str,str], atr_map: dict[str,str]) -> str:
    s = ihsg_map.get(entry_date,"?")
    a = atr_map.get(entry_date,"Normal")
    # bucket: Stage2+Normal = Trending, Stage4 or HighVol = Choppy/Bear
    if "Stage 2" in s and a=="Normal": return "Trending"
    if "Stage 4" in s or a=="HighVol": return "Bear/HighVol"
    return "Choppy"
