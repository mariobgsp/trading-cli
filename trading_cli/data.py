"""Cached yfinance fetch for IDX .JK tickers."""
from __future__ import annotations
import threading, time
from typing import Any
import yfinance as yf  # type: ignore[import-untyped]
from . import cache  # type: ignore[import-untyped]

HIST_TTL = 12*3600
QUOTE_TTL = 3600
MIN_INTERVAL = 0.18
_lock = threading.Lock()
_last = 0.0
_bg_exec = None  # lazy ThreadPoolExecutor(4) for stale refresh

def _bg():
    global _bg_exec
    if _bg_exec is None:
        import concurrent.futures
        _bg_exec = concurrent.futures.ThreadPoolExecutor(max_workers=4, thread_name_prefix="cache-refresh")
    return _bg_exec

def _is_rate_limited(msg: str) -> bool:
    m = msg.lower()
    return any(k in m for k in ("401","429","invalid crumb","too many requests","rate limit","unauthorized"))

def _throttle():
    global _last
    with _lock:
        now = time.time()
        wait = MIN_INTERVAL - (now - _last)
        if wait > 0:
            _last = now + wait
        else:
            _last = now
    if wait > 0:
        time.sleep(wait)

def _norm(t: str) -> str:
    t=t.strip().upper()
    if not t or t.startswith("^") or "." in t or "=" in t or "-" in t: return t
    if len(t)<=4: return f"{t}.JK"
    return f"{t}.JK" if len(t)<=5 else t

def fetch_history(ticker: str, period="2y", interval="1d", force=False):
    key = f"hist:{ticker}:{period}:{interval}"
    if not force:
        v = cache.get_fresh(key, HIST_TTL)
        if v is not None: return v
        stale = cache.get(key)
        if stale and stale[0] is not None:
            try:
                _bg().submit(_fetch_hist, _norm(ticker), period, interval, key)
            except Exception:
                pass
            return stale[0]
    return _fetch_hist(_norm(ticker), period, interval, key)

def _fetch_hist(norm: str, period, interval, key):
    for attempt in range(3):
        _throttle()
        try:
            df = yf.download(norm, period=period, interval=interval, progress=False, auto_adjust=False, threads=False)  # type: ignore[operator]
            if df is None or df.empty:  # type: ignore[attr-defined]
                return []
            if isinstance(df.columns, type(df.columns)) and hasattr(df.columns, "levels"):  # type: ignore[attr-defined,reportOptionalMemberAccess]
                try:
                    if isinstance(df.columns, object) and df.columns.nlevels>1:  # type: ignore
                        df.columns = df.columns.get_level_values(0)  # type: ignore[attr-defined]
                except Exception:
                    pass
            out=[]
            for idx,row in df.iterrows():  # type: ignore[attr-defined,reportOptionalMemberAccess]
                try:
                    out.append({"date": str(idx.date()), "open": float(row["Open"]), "high": float(row["High"]), "low": float(row["Low"]), "close": float(row["Close"]), "volume": float(row["Volume"])})  # type: ignore[index,attr-defined,reportOptionalMemberAccess,reportArgumentType]
                except Exception:
                    continue
            cache.set(key, out)
            return out
        except Exception as e:
            msg = str(e)
            if _is_rate_limited(msg) and attempt < 2:
                time.sleep((2 ** attempt) + (hash(norm) % 100) / 1000)  # 1s,2s + jitter
                continue
            stale = cache.get(key)
            if stale:
                return stale[0]
            return []
    return []

def fetch_ihsg_history(period="1y"):
    return fetch_history("^JKSE", period=period)

def batch_fetch(tickers: list[str], period="2y", workers=8, force=False, progress_cb=None):
    """Fetch many tickers concurrently, returns dict ticker->history."""
    import concurrent.futures
    res={}
    def _one(t):
        h = fetch_history(t, period=period, force=force)
        if progress_cb: progress_cb(t)
        return t, h
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(_one, t): t for t in tickers}
        for f in concurrent.futures.as_completed(futs):
            t,h = f.result()
            res[t]=h
    return res
