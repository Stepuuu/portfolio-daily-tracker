"""The last searches with their results: the table ``kept_sweeps`` beside the saved runs. The demo keeps them in memory only.

    keep(sweep_id, ...)       a finished search; more than ``KEPT`` of them: the oldest go
    items()                   what the list shows of each, newest first
    read(sweep_id)            {created_at, engine_version, item, result, request, made}, or None
    forget(sweep_id)
    unseen(sweep_id, ...)     what came out where the search did not look when it chose

``made`` is what tells whether a result still holds, and to which row a run belongs: {"settings": fingerprints of the combinations (of
run_plan.attempt_of), "combos": their parameters, "tickers": {ticker: {"account": fingerprint, "sha256", "start", "end", "warmup", "adjust"}}}."""
from __future__ import annotations

import json
import sqlite3
import threading
from collections import OrderedDict
from typing import Any, Dict, List, Mapping, Optional

from core.texts import msg, texts_of, with_texts


KEPT = 50
TABLE = """CREATE TABLE IF NOT EXISTS kept_sweeps (
    sweep_id TEXT PRIMARY KEY, created_at TEXT NOT NULL, engine_version TEXT NOT NULL, item TEXT NOT NULL, result TEXT NOT NULL, request TEXT NOT NULL,
    made TEXT NOT NULL)"""
_COLUMNS = ("item", "result", "request", "made")
_memory: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()
_lock = threading.Lock()


def _demo() -> bool:
    from backtesting.storage import demo_mode
    return demo_mode()


def _packed(value: Any) -> str:
    """JSON that also says how its texts were made, so that they can be read in another language later."""
    return json.dumps({"value": value, "texts": texts_of(value)}, ensure_ascii=False, default=str)


def _unpacked(text: str) -> Any:
    stored = json.loads(text)
    return with_texts(stored["value"], stored["texts"]) if stored["texts"] else stored["value"]


def _file(reading: bool):
    from backtesting.history import BacktestHistoryStore
    from backtesting.storage import for_reading
    if not reading:
        return BacktestHistoryStore()
    with for_reading():
        store = BacktestHistoryStore()
    return None if store.absent else store


def keep(sweep_id: str, created_at: str, *, item: Mapping[str, Any], result: Mapping[str, Any], request: Mapping[str, Any], made: Mapping[str, Any]) -> None:
    """Write it down. A file that cannot be written raises (storage.why_not_written says why in words): the search is lost at the next start, nothing else."""
    from backtesting.engine import ENGINE_VERSION
    parts = {"item": dict(item), "result": dict(result), "request": dict(request), "made": dict(made)}
    if _demo():
        with _lock:
            _memory[sweep_id] = {"created_at": created_at, "engine_version": ENGINE_VERSION, **parts}
            while len(_memory) > KEPT:
                _memory.popitem(last=False)
        return
    with sqlite3.connect(_file(reading=False).db_path) as conn:
        conn.execute(TABLE)
        conn.execute("INSERT OR REPLACE INTO kept_sweeps VALUES (?, ?, ?, ?, ?, ?, ?)",
                     (sweep_id, created_at, ENGINE_VERSION, *(_packed(parts[name]) for name in _COLUMNS)))
        conn.execute("DELETE FROM kept_sweeps WHERE sweep_id NOT IN (SELECT sweep_id FROM kept_sweeps ORDER BY created_at DESC, rowid DESC LIMIT ?)", (KEPT,))


def _rows(sql: str, *values: Any) -> List[tuple]:
    store = _file(reading=True)
    if store is None:
        return []
    try:
        with sqlite3.connect(store.db_path) as conn:
            return conn.execute(sql, values).fetchall()
    except sqlite3.Error:                        # a file of an earlier version has no such table
        return []


def items() -> List[Dict[str, Any]]:
    if _demo():
        with _lock:
            return [dict(kept["item"]) for kept in reversed(_memory.values())]
    return [_unpacked(row[0]) for row in _rows("SELECT item FROM kept_sweeps ORDER BY created_at DESC, rowid DESC")]


def read(sweep_id: str) -> Optional[Dict[str, Any]]:
    if _demo():
        with _lock:
            kept = _memory.get(sweep_id)
        return None if kept is None else dict(kept)
    found = _rows(f"SELECT created_at, engine_version, {', '.join(_COLUMNS)} FROM kept_sweeps WHERE sweep_id = ?", sweep_id)
    if not found:
        return None
    created, version, *parts = found[0]
    return {"created_at": created, "engine_version": version, **{name: _unpacked(part) for name, part in zip(_COLUMNS, parts)}}


def forget(sweep_id: str) -> bool:
    if _demo():
        with _lock:
            return _memory.pop(sweep_id, None) is not None
    if not _rows("SELECT 1 FROM kept_sweeps WHERE sweep_id = ?", sweep_id):
        return False
    with sqlite3.connect(_file(reading=False).db_path) as conn:
        return conn.execute("DELETE FROM kept_sweeps WHERE sweep_id = ?", (sweep_id,)).rowcount > 0


def unseen(sweep_id: str, ticker: str, setting: str, account: str, start: str, end: str):
    """trust.Unseen for a run that a row of a search is opened as; None when the search is gone, kept no part apart, or did not make this run:
    another method or number (``setting``), other costs or prices (``account``), or a period without the part."""
    kept = read(sweep_id)
    made = kept["made"] if kept is not None else {}
    if ticker not in made.get("tickers", {}) or setting not in made["settings"] or made["tickers"][ticker]["account"] != account:
        return None
    stock = next((row for row in kept["result"]["tickers"] if row["ticker"] == ticker), {})
    asked, test = made["combos"][made["settings"].index(setting)], stock.get("test")
    place = next((at for at, row in enumerate(stock.get("rows") or ()) if row["params"] == asked), None)
    if place is None or not test or test["start"] < start or test["end"] > end:
        return None
    return of_row(stock["rows"][place], test, chosen=place == 0)


def of_row(row: Mapping[str, Any], test: Mapping[str, Any], chosen: bool):
    """trust.Unseen of one setting of a search; ``test``: the part that was not used to choose; the first row is the one that was chosen."""
    from backtesting.analyzer.trust import Unseen
    traded = bool(row["test"]["fills"])
    return Unseen(msg("{start} 到 {end}", start=test["start"], end=test["end"]), row["test"]["total_return"] if traded else None,
                  row["test"]["same_exposure_return"] if traded else None, chosen)
