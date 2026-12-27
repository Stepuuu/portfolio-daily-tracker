"""The last runs with several stocks: the table ``portfolio_runs`` beside the saved runs. The demo keeps them in memory only.

    keep(run_id, created_at, item=..., result=..., request=..., made=...)      a finished run; more than KEPT of them: the oldest go
    items()                what the list shows of each, newest first
    read(run_id)           {created_at, engine_version, item, result, request, made}, or None
    forget(run_id)

``made``: what 现在该拿什么 needs of the run besides its result (now.py): prices, rates and lots of its last evening. Never what somebody holds."""
from __future__ import annotations

import sqlite3
import threading
from collections import OrderedDict
from typing import Any, Dict, List, Mapping, Optional

from backtesting.history.sweeps import _demo, _file, _packed, _unpacked

KEPT = 50
TABLE = """CREATE TABLE IF NOT EXISTS portfolio_runs (
    run_id TEXT PRIMARY KEY, created_at TEXT NOT NULL, engine_version TEXT NOT NULL, item TEXT NOT NULL, result TEXT NOT NULL, request TEXT NOT NULL,
    made TEXT NOT NULL)"""
_COLUMNS = ("item", "result", "request", "made")
_memory: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()
_lock = threading.Lock()


def keep(run_id: str, created_at: str, **parts: Mapping[str, Any]) -> None:
    """Raises when the file cannot be written (storage.why_not_written says why)."""
    from backtesting.engine import ENGINE_VERSION
    if _demo():
        with _lock:
            _memory[run_id] = {"created_at": created_at, "engine_version": ENGINE_VERSION, **{name: parts[name] for name in _COLUMNS}}
            while len(_memory) > KEPT:
                _memory.popitem(last=False)
        return
    with sqlite3.connect(_file(reading=False).db_path) as conn:
        conn.execute(TABLE)
        conn.execute("INSERT OR REPLACE INTO portfolio_runs VALUES (?, ?, ?, ?, ?, ?, ?)",
                     (run_id, created_at, ENGINE_VERSION, *(_packed(parts[name]) for name in _COLUMNS)))
        conn.execute("DELETE FROM portfolio_runs WHERE run_id NOT IN (SELECT run_id FROM portfolio_runs ORDER BY created_at DESC, rowid DESC LIMIT ?)", (KEPT,))


def _rows(sql: str, *values: Any) -> List[tuple]:
    store = _file(reading=True)
    if store is None:
        return []
    with sqlite3.connect(store.db_path) as conn:
        if conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'portfolio_runs'").fetchone() is None:
            return []                            # a file of an earlier version
        return conn.execute(sql, values).fetchall()


def items() -> List[Dict[str, Any]]:
    if _demo():
        with _lock:
            return [dict(kept["item"]) for kept in reversed(_memory.values())]
    return [_unpacked(row[0]) for row in _rows("SELECT item FROM portfolio_runs ORDER BY created_at DESC, rowid DESC")]


def read(run_id: str) -> Optional[Dict[str, Any]]:
    if _demo():
        with _lock:
            kept = _memory.get(run_id)
        return None if kept is None else dict(kept)
    found = _rows(f"SELECT created_at, engine_version, {', '.join(_COLUMNS)} FROM portfolio_runs WHERE run_id = ?", run_id)
    if not found:
        return None
    created, version, *parts = found[0]
    return {"created_at": created, "engine_version": version, **{name: _unpacked(part) for name, part in zip(_COLUMNS, parts)}}


def forget(run_id: str) -> bool:
    if _demo():
        with _lock:
            return _memory.pop(run_id, None) is not None
    if not _rows("SELECT 1 FROM portfolio_runs WHERE run_id = ?", run_id):
        return False
    with sqlite3.connect(_file(reading=False).db_path) as conn:
        return conn.execute("DELETE FROM portfolio_runs WHERE run_id = ?", (run_id,)).rowcount > 0
