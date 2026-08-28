"""Tiny SQLite KV cache — 12h history, 1h quote, stale-while-revalidate pattern."""
from __future__ import annotations
import json, sqlite3, time
from pathlib import Path

def _xdg_path() -> Path:
    import os
    base = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
    return base / "trading-cli" / "cache.db"

_OLD_PATH = Path(__file__).resolve().parent.parent / "data" / "cache.db"
_XDG_PATH = _xdg_path()

def _resolve_db() -> Path:
    # one-time migrate: copy old -> XDG if XDG missing and old exists
    try:
        if _OLD_PATH.exists() and not _XDG_PATH.exists():
            _XDG_PATH.parent.mkdir(parents=True, exist_ok=True)
            import shutil
            shutil.copy2(_OLD_PATH, _XDG_PATH)
    except Exception:
        pass
    # prefer XDG if writable, else fallback to old (keeps existing installs working)
    try:
        _XDG_PATH.parent.mkdir(parents=True, exist_ok=True)
        # probe writability
        with open(_XDG_PATH, "a"):
            pass
        return _XDG_PATH
    except Exception:
        _OLD_PATH.parent.mkdir(parents=True, exist_ok=True)
        return _OLD_PATH

DB_PATH = _resolve_db()

def _conn():
    c = sqlite3.connect(str(DB_PATH), timeout=30, check_same_thread=False)
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT, ts REAL)")
    return c

def get(key: str):
    c = None
    try:
        c = _conn()
        row = c.execute("SELECT v, ts FROM kv WHERE k=?", (key,)).fetchone()
        if not row: return None
        return json.loads(row[0]), row[1]
    except (sqlite3.Error, json.JSONDecodeError, OSError):
        return None
    finally:
        try:
            if c: c.close()
        except Exception:
            pass

def get_fresh(key: str, ttl: int):
    r = get(key)
    if not r: return None
    v, ts = r
    if time.time() - ts > ttl: return None
    return v

def set(key: str, value):
    c = None
    try:
        c = _conn()
        c.execute("INSERT OR REPLACE INTO kv VALUES (?,?,?)", (key, json.dumps(value, default=str), time.time()))
        c.commit()
    except (sqlite3.Error, OSError, TypeError, ValueError):
        pass
    finally:
        try:
            if c: c.close()
        except Exception:
            pass
