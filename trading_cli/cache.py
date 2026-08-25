"""Tiny SQLite KV cache — 12h history, 1h quote, stale-while-revalidate pattern."""
from __future__ import annotations
import json, sqlite3, time
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "cache.db"
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

def _conn():
    c = sqlite3.connect(str(DB_PATH), timeout=30, check_same_thread=False)
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT, ts REAL)")
    return c

def get(key: str):
    try:
        c = _conn()
        row = c.execute("SELECT v, ts FROM kv WHERE k=?", (key,)).fetchone()
        c.close()
        if not row: return None
        return json.loads(row[0]), row[1]
    except (sqlite3.Error, json.JSONDecodeError, OSError):
        return None

def get_fresh(key: str, ttl: int):
    r = get(key)
    if not r: return None
    v, ts = r
    if time.time() - ts > ttl: return None
    return v

def set(key: str, value):
    try:
        c = _conn()
        c.execute("INSERT OR REPLACE INTO kv VALUES (?,?,?)", (key, json.dumps(value, default=str), time.time()))
        c.commit(); c.close()
    except (sqlite3.Error, OSError, TypeError, ValueError):
        pass
