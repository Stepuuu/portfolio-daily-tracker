"""How often a stretch of history was tried on: the table ``run_attempts`` beside the saved runs.

One row for every completed run, every combination of a search and every draft, saved or not; the same strategy with the same
parameters over the same days is one row. Deleting a saved run deletes nothing here: whoever looks at a good result has to know
how many there were to choose from. The demo counts in memory only.

    note_attempts([(ticker, start, end, strategy, params, ratio, days), ...])     after a run or a search; never fails
    tried(ticker, start, end, strategy, params) -> Tried                          what was tried on that stretch, and how far the results lie apart
    attempts(ticker, start, end) -> int                                           only how many
    list_attempt(tickers, start, end, method, params, ratio, days)                the row of a run with several stocks, for note_attempts
    tried_lists(tickers, start, end) -> Tried                                     what was tried on lists that are mostly the same stocks

``strategy`` is whatever tells strategies apart (an id, a rule, the sha256 of a source), ``params`` its parameters: JSON values, of
which only the sha256 is kept. ``ratio``: the daily Sharpe ratio of what the run earned beyond the same exposure, ``days``: from how
many daily returns; None where there is none (nothing was bought).

What is one try, and what is another:
- A try counts for a stretch when the two share at least a fifth of the SHORTER of them. Ten years contain the five on which a setting was
  picked: the picking counts for them. So does a stretch that has only a part of its days from those five: the result there is partly what
  the setting was picked for (DECISIONS 41).
- The same setting over another stretch (less than 95 % in common) is another try: who moves the beginning until it looks good
  has tried as often as he moved it.
- Two texts that did the same on every day are one try, whatever they are called: a preset and its copy as own code, or a text in which
  only a remark was changed. They are known by their equal ratio over the same days.
- Of several stocks in one account the list belongs to the setting: the same one on another list is another try. All settings count that were tried on
  any list that has at least half of the stocks of the smaller of the two in common with this one: adding a stock does not start the count again. What
  is counted for one stock does not know these rows, and they do not know those."""
from __future__ import annotations

import hashlib
import json
import logging
import sqlite3
import statistics
import threading
from datetime import datetime
from typing import Any, Callable, Dict, Iterable, List, NamedTuple, Optional, Sequence, Tuple

logger = logging.getLogger(__name__)

TABLE = """CREATE TABLE IF NOT EXISTS run_attempts (
    ticker TEXT NOT NULL, start TEXT NOT NULL, end TEXT NOT NULL, strategy_sha256 TEXT NOT NULL, params_sha256 TEXT NOT NULL,
    created_at TEXT NOT NULL, ratio REAL, days INTEGER, PRIMARY KEY (ticker, start, end, strategy_sha256, params_sha256)) WITHOUT ROWID"""
#: Columns that the table of an earlier version lacks.
ADDED = (("ratio", "REAL"), ("days", "INTEGER"))
INDEX = "CREATE INDEX IF NOT EXISTS run_attempts_setting ON run_attempts (strategy_sha256, params_sha256)"
INSERT = """INSERT INTO run_attempts (ticker, start, end, strategy_sha256, params_sha256, created_at, ratio, days) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    ON CONFLICT DO UPDATE SET ratio = excluded.ratio, days = excluded.days WHERE ratio IS NULL"""
#: An attempt counts when it covers at least this part of the shorter of the two stretches.
ENOUGH = 0.2
#: Two stretches with at least this much in common are the same one: a run of today and the same one next week.
SAME = 0.95
#: From how many known ratios on their spread is measured.
FEW = 5
#: Demo: what was tried since the server started.
_MOST_KEPT = 5000
_kept: Dict[Tuple[str, ...], Tuple[Optional[float], Optional[int]]] = {}
_lock = threading.Lock()

#: A row of several stocks has this and the sorted tickers in place of the ticker.
LIST = "LIST:"
#: Two lists with at least this part of the smaller one in common are tried on together.
ALIKE = 0.5

Attempt = Sequence[Any]                          # (ticker, start, end, strategy, params) or with (…, ratio, days)
_Row = Tuple[str, str, str, str, Optional[float], Optional[int]]          # start, end, strategy, params, ratio, days


class Tried(NamedTuple):
    """What was tried before on a stock and a stretch, the try in question among it."""
    settings: int = 1                            # different ones on this stock, and other stretches of it
    stocks: int = 0                              # others on which the same setting was tried over about the same time
    #: The variance of the results, counted in that of useless methods (1: they lie as far apart as chance alone puts them). None: too few.
    spread: Optional[float] = None
    #: Different ones on other stretches of this stock, which are not counted: they have too little in common with this one.
    elsewhere: int = 0

    @property
    def count(self) -> int:
        """All of them: among so many the best one was chosen."""
        return self.settings + self.stocks


def fingerprint(value: Any) -> str:
    """The sha256 of a JSON value; 10 and 10.0 are the same."""
    def plain(item):
        if isinstance(item, dict):
            return {str(key): plain(part) for key, part in item.items()}
        if isinstance(item, (list, tuple)):
            return [plain(part) for part in item]
        return int(item) if isinstance(item, float) and item.is_integer() else item
    return hashlib.sha256(json.dumps(plain(value), sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str).encode("utf-8")).hexdigest()


# ------------------------------------------------------------------ #
#  Writing
# ------------------------------------------------------------------ #

def _rows(attempts_made: Iterable[Attempt]) -> List[Tuple[Any, ...]]:
    now, out = datetime.now().isoformat(timespec="seconds"), []
    for ticker, start, end, strategy, params, *result in attempts_made:
        ratio, days = result or (None, None)
        out.append((str(ticker), str(start)[:10], str(end)[:10], fingerprint(strategy), fingerprint(params), now,
                    None if ratio is None else float(ratio), None if days is None else int(days)))
    return out


def _complete(conn: sqlite3.Connection) -> None:
    """The table of an earlier version gets the columns it lacks."""
    there = {row[1] for row in conn.execute("PRAGMA table_info(run_attempts)")}
    for name, kind in ADDED:
        if name not in there:
            try:
                conn.execute(f"ALTER TABLE run_attempts ADD COLUMN {name} {kind}")
            except sqlite3.OperationalError as wrong:
                if "duplicate" not in str(wrong):            # else another process was faster
                    raise
    conn.execute(INDEX)


def note_attempts(made: Iterable[Attempt]) -> None:
    """Write down what was tried. A table that cannot be written only leaves the count too low: logged, never raised."""
    from backtesting.storage import demo_mode, history_db_path
    rows = _rows(made)
    if not rows:
        return
    if demo_mode():
        with _lock:
            for row in rows:
                if len(_kept) < _MOST_KEPT or row[:5] in _kept:
                    if _kept.get(row[:5], (None,))[0] is None:
                        _kept[row[:5]] = row[6:]
        return
    try:
        from backtesting.history import BacktestHistoryStore
        store = BacktestHistoryStore()
        with sqlite3.connect(store.db_path) as conn:
            _complete(conn)
            conn.executemany(INSERT, rows)
    except (OSError, sqlite3.Error):
        logger.warning("[Backtest] the attempts could not be written to %s", history_db_path(), exc_info=True)


def note_attempt(ticker: str, start: str, end: str, strategy: Any, params: Any, ratio: Optional[float] = None, days: Optional[int] = None) -> None:
    note_attempts([(ticker, start, end, strategy, params, ratio, days)])


# ------------------------------------------------------------------ #
#  Counting
# ------------------------------------------------------------------ #

def attempts(ticker: str, start: str, end: str) -> int:
    """The number of different strategies and parameters that were tried on this stretch of the stock. Reads only."""
    return tried(ticker, start, end).settings


def tried(ticker: str, start: str, end: str, strategy: Any = None, params: Any = None) -> Tried:
    """What was tried on [start, end] of this stock, and on how many others the setting ``strategy`` with ``params``. Reads only; at least the
    one try that is asked about."""
    first, last = str(start)[:10], str(end)[:10]
    setting = None if strategy is None else (fingerprint(strategy), fingerprint(params))
    rows, others = _read(ticker, setting)
    ones, there = (_different([row for row in rows if _counts(row[0], row[1], first, last) is here]) for here in (True, False))
    return Tried(max(len(ones), 1), len({other for other, begin, until in others if _counts(begin, until, first, last)}), _spread(ones), len(there))


def list_attempt(tickers: Sequence[str], start: str, end: str, method: Any, params: Any, ratio: Optional[float] = None, days: Optional[int] = None) -> Attempt:
    """A run with several stocks as a row for note_attempts. ``params``: every setting of it; the list is added to them."""
    stocks = sorted(tickers)
    return LIST + ",".join(stocks), start, end, method, {"stocks": stocks, "params": params}, ratio, days


def tried_lists(tickers: Sequence[str], start: str, end: str) -> Tried:
    """What was tried on [start, end] of this list and of those that are mostly the same stocks. Reads only; at least the one try that is asked about."""
    first, last, own, rows = str(start)[:10], str(end)[:10], set(tickers), []
    for name, *row in _read_lists():
        other = set(name[len(LIST):].split(","))
        if len(own & other) >= ALIKE * min(len(own), len(other)):
            rows.append(tuple(row))
    ones, there = (_different([row for row in rows if _counts(row[0], row[1], first, last) is here]) for here in (True, False))
    return Tried(max(len(ones), 1), 0, _spread(ones), len(there))


def _read(ticker: str, setting: Optional[Tuple[str, str]]) -> Tuple[List[_Row], List[Tuple[str, str, str]]]:
    """(rows of the stock, (ticker, start, end) of the setting on other stocks)."""
    here = [row[1:] for row in _select("ticker = ?", (ticker,), lambda row: row[0] == ticker)]
    others = [] if setting is None else _select("strategy_sha256 = ? AND params_sha256 = ? AND ticker <> ?", (*setting, ticker),
                                                lambda row: row[0] != ticker and row[3:5] == setting)
    return here, [row[:3] for row in others]


def _read_lists() -> List[Tuple[Any, ...]]:
    """(LIST:tickers, start, end, strategy, params, ratio, days) of every run with several stocks."""
    return _select("ticker LIKE ?", (LIST + "%",), lambda row: row[0].startswith(LIST))


def _select(where: str, values: Tuple[Any, ...], fits: Callable[[Tuple[Any, ...]], bool]) -> List[Tuple[Any, ...]]:
    """Whole rows without the time they were written: from the history file by ``where``, in the demo from memory by ``fits``."""
    from backtesting.history import BacktestHistoryStore
    from backtesting.storage import demo_mode, for_reading
    if demo_mode():
        with _lock:
            return [row for row in ((*key, *result) for key, result in _kept.items()) if fits(row)]
    with for_reading():
        store = BacktestHistoryStore()
    if store.absent:
        return []
    try:
        with sqlite3.connect(store.db_path) as conn:
            there = {row[1] for row in conn.execute("PRAGMA table_info(run_attempts)")}
            if not there:                        # a file of an earlier version has no such table
                return []
            result = ", ".join(name if name in there else f"NULL AS {name}" for name, _ in ADDED)
            return conn.execute(f"SELECT ticker, start, end, strategy_sha256, params_sha256, {result} FROM run_attempts WHERE {where}", values).fetchall()
    except sqlite3.Error:
        logger.warning("[Backtest] the attempts could not be read", exc_info=True)
        return []


def _different(rows: List[_Row]) -> List[_Row]:
    """One row for each try that is not another one once more, see the head of this file. A stretch is compared with those that were counted, not
    with every one between: many small steps are a long way."""
    found: List[_Row] = []
    by_result: set = set()
    by_setting: Dict[Tuple[str, str], List[_Row]] = {}
    for row in sorted(rows, key=lambda row: (row[4] is None, row[:4])):            # those with a result first: they stand for the others
        result = None if row[4] is None else (row[0], row[1], f"{row[4]:.10g}")
        before = by_setting.setdefault(row[2:4], [])
        again = any(_common(row[0], row[1], other[0], other[1]) >= SAME for other in before) or result in by_result
        if result is not None:
            by_result.add(result)
        if not again:
            before.append(row)
            found.append(row)
    return found


def _spread(rows: Iterable[_Row]) -> Optional[float]:
    """The variance of ratio x sqrt(days - 1), which is 1 for methods without skill, however long each was tried."""
    known = [row[4] * (row[5] - 1) ** 0.5 for row in rows if row[4] is not None and (row[5] or 0) > 1]
    return statistics.variance(known) if len(known) >= FEW else None


def _days(first: str, last: str) -> int:
    return max((datetime.fromisoformat(last) - datetime.fromisoformat(first)).days + 1, 0)


def _counts(begin: str, until: str, first: str, last: str) -> bool:
    return _days(max(begin, first), min(until, last)) >= ENOUGH * min(_days(begin, until), _days(first, last))


def _common(begin: str, until: str, first: str, last: str) -> float:
    """The part of two stretches together that belongs to both."""
    both = _days(max(begin, first), min(until, last))
    return both / max(_days(begin, until) + _days(first, last) - both, 1)
