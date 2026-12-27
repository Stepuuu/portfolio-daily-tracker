"""Where the backtest databases live.

    backtesting.db         bar cache (DataStore)
    backtest_history.db    saved runs (BacktestHistoryStore)
    strategy_library.db    versions of the user's own strategies

All are resolved on every call, so tests and the demo can point them elsewhere
without restarting:

* ``TRACKER_DEMO_MODE=1``: ``<PORTFOLIO_DIR>/backtest_demo``, always. The demo
  must never show or change the user's own runs, including when
  ``TRACKER_BACKTEST_DIR`` is inherited from the normal launch environment.
* ``TRACKER_BACKTEST_DIR``: that directory.
* otherwise ``dashboard/data`` (unchanged from earlier versions).

Two things all of them share are here too: a write that was cut off is undone before anybody reads (``open_for_reading``,
``undo_unfinished_writes``), and a write that did not work is told apart from everything else (``why_not_written``).
"""
from __future__ import annotations

import errno
import logging
import os
import sqlite3
from contextlib import closing, contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Iterator, List, Optional

from core.texts import msg

logger = logging.getLogger(__name__)

DEFAULT_DIR = Path(__file__).resolve().parent.parent / "data"
BARS_FILE = "backtesting.db"
HISTORY_FILE = "backtest_history.db"
LIBRARY_FILE = "strategy_library.db"
DEMO_SUBDIR = "backtest_demo"


def demo_mode() -> bool:
    return os.environ.get("TRACKER_DEMO_MODE") == "1"


def demo_dir() -> Path:
    from core.ledger import portfolio_directory
    return Path(portfolio_directory()) / DEMO_SUBDIR


def backtest_dir() -> Path:
    if demo_mode():
        return demo_dir()
    configured = os.environ.get("TRACKER_BACKTEST_DIR", "").strip()
    return Path(configured) if configured else DEFAULT_DIR


def bars_db_path() -> str:
    return str(backtest_dir() / BARS_FILE)


def history_db_path() -> str:
    return str(backtest_dir() / HISTORY_FILE)


def library_db_path() -> str:
    """The versions of the user's own strategies. The demo has none: ask ``demo_mode()`` before opening it."""
    return str(backtest_dir() / LIBRARY_FILE)


# Inside ``for_reading()`` a store whose database does not exist yet is opened absent: its reads answer
# empty and nothing is created (a GET before the first download or the first saved run).
_reading: ContextVar[bool] = ContextVar("backtest_store_reading", default=False)


@contextmanager
def for_reading() -> Iterator[None]:
    """Stores constructed inside the block only read: a missing database is not created."""
    token = _reading.set(True)
    try:
        yield
    finally:
        _reading.reset(token)


def reading() -> bool:
    """True inside ``for_reading()``: a store constructed now only reads (it neither creates nor migrates)."""
    return _reading.get()


def absent_for_reading(db_path) -> bool:
    """True inside ``for_reading()`` when ``db_path`` does not exist: the store must not create it."""
    return _reading.get() and not Path(db_path).is_file()


# ------------------------------------------------------------------ #
#  A write that was cut off
# ------------------------------------------------------------------ #

def left_behind(path) -> bool:
    """A program that ended in the middle of a write leaves its journal beside the file, with what the write had replaced. Beside the file
    itself: a path that is a link has none beside it."""
    try:
        return os.stat(f"{Path(path).resolve()}-journal").st_size > 0
    except OSError:
        return False


def undo_unfinished(path, timeout: float = 15.0) -> None:
    """Let SQLite take back the unfinished write of a file, if there is one. It does so for the first reader that may write, and
    for nobody while another process is still writing."""
    with closing(sqlite3.connect(str(path), timeout=timeout)) as conn:
        conn.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()


def open_for_reading(path, timeout: float = 15.0) -> sqlite3.Connection:
    """A connection that cannot write; the caller closes it. An unfinished write of a program that is gone is undone first: until
    then SQLite gives such a connection nothing but an error."""
    address = Path(path).resolve().as_uri() + "?mode=ro"
    for undone in (False, True):
        conn = sqlite3.connect(address, uri=True, timeout=timeout)
        try:
            conn.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()
            return conn
        except sqlite3.OperationalError:
            conn.close()
            if undone or not left_behind(path):
                raise
        logger.warning("[Backtest] %s: a write was cut off, it is undone", Path(path).name)
        undo_unfinished(path, timeout)
    raise AssertionError("unreachable")


def undo_unfinished_writes() -> List[str]:
    """At the start of the application: every database of the backtester that was being written when the program ended. The names
    of those that were put right. A file that cannot be opened is left to whoever needs it, who then says so."""
    if demo_mode():
        paths = [bars_db_path()]
    else:
        paths = [bars_db_path(), history_db_path(), library_db_path()]
    done = []
    for path in paths:
        if Path(path).is_file() and left_behind(path):
            try:
                undo_unfinished(path, timeout=5.0)
                done.append(Path(path).name)
            except sqlite3.Error:
                logger.warning("[Backtest] the unfinished write in %s could not be undone", Path(path).name, exc_info=True)
    if done:
        logger.warning("[Backtest] unfinished writes were undone in %s", ", ".join(done))
    return done


# ------------------------------------------------------------------ #
#  A write that did not work
# ------------------------------------------------------------------ #

_FULL = tuple(getattr(errno, name) for name in ("ENOSPC", "EDQUOT", "EFBIG") if hasattr(errno, name))


def why_not_written(exc: Optional[BaseException]) -> Optional[str]:
    """Why something could not be stored, a short text; None when ``exc`` is about something else (a source of prices, a mistake of
    ours). Looks at what the exception was raised from as well."""
    seen = set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        if isinstance(exc, sqlite3.OperationalError):
            said = str(exc).lower()
            if "full" in said or "disk i/o" in said:             # a file that may not grow is told as an I/O error
                return msg("磁盘可能满了")
            if "readonly" in said or "unable to open" in said:
                return msg("数据文件夹不能写入")
            if "locked" in said or "busy" in said:
                return msg("数据文件正被另一个程序占用")
        elif isinstance(exc, sqlite3.DatabaseError):
            if "malformed" in str(exc).lower() or "not a database" in str(exc).lower():
                return msg("数据文件损坏了")
        elif isinstance(exc, OSError) and exc.errno in _FULL:
            return msg("磁盘可能满了")
        elif isinstance(exc, PermissionError) or isinstance(exc, OSError) and exc.errno in (errno.EROFS, errno.EACCES):
            return msg("数据文件夹不能写入")
        exc = exc.__cause__ or (None if exc.__suppress_context__ else exc.__context__)
    return None
