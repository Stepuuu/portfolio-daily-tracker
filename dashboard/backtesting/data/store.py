"""
数据库存储层 - 本地缓存历史行情数据
灵感: vnpy 的 database 模块 (SQLite 适配器)

使用 SQLite 作为轻量级本地存储,避免每次回测都重新下载数据.

From version 3 of the file (``PRAGMA user_version``) on, adjust "" holds the prices as they were traded, and 前复权 / 后复权 are
worked out from them and the table of corporate actions; qfq and hfq rows are only what the owner imported. The bars earlier
versions downloaded are not that: they are renamed to ``old_qfq``, ``old_hfq`` and ``old_raw`` (see ``_migrate``), read by
nobody, listed by ``old_series`` and deleted only when the owner asks for it. An earlier version that is started once more writes
such bars again, and does not touch the number of the file: they are known by the source of their download, whenever they turn up.

What the owner imported is his: ``imported_days`` tells which bars those are, and a download is saved beside them
(``save_daily(over_import=False)``), never over them.
"""
import json
import math
import os
import sqlite3
import logging
from bisect import bisect_right
from contextlib import closing, contextmanager
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from datetime import date, datetime, timedelta
from typing import Any, Callable, Dict, Iterable, Iterator, Mapping, NamedTuple, Optional, Sequence, List, Set, Tuple
import pandas as pd

from backtesting.contracts import CorporateAction
from backtesting.storage import open_for_reading
from core.market.calendar import CLOSE_SETTLE

logger = logging.getLogger(__name__)

# Adjusted series carry an anchor: forward-adjusted (qfq) prices are restated at
# every later dividend or 送转, and a source may restate backward-adjusted (hfq)
# history too. Rows from two downloads with different anchors must never be
# mixed in one series.
ADJUSTED = ("qfq", "hfq")
# Two downloads with the same anchor round to the same cent; anything more than
# half a cent apart on a shared date means the anchor moved (or the source
# corrected history), and the new download wins.
ANCHOR_ABS_TOL = 0.005
ANCHOR_REL_TOL = 1e-6

# When a market's daily bar is final. The day's closing price is final at
# core.market.calendar.SessionClock.close_final: the end of continuous trading
# plus the closing auction, in exchange time, with the early closes of the
# shipped holiday table (Hong Kong half days, New York's 13:00 closes). The bar
# is taken as final PUBLICATION_MARGIN later: STAR/ChiNext after-hours
# fixed-price trading (to 15:30) still adds to the day's volume and amount, and
# the provider publishes the bar after the close. Before that moment a bar dated
# that day is provisional: never simulated, stored or counted as coverage. The
# margin is the live quotes' settle delay (core.market.calendar.CLOSE_SETTLE:
# New York's official closes reach the providers minutes after the bell), one
# constant, so a quote and a bar of a day become final at the same moment.
MARKETS = ("CN", "HK", "US")
PUBLICATION_MARGIN = CLOSE_SETTLE
# The file's version: what its rows mean. 0: any version before 3 (they did not write one).
SCHEMA_VERSION = 3
# What a series of an earlier version is called now. Mainland and Hong Kong 不复权 bars were traded prices already; Yahoo's of a
# US stock were divided by every later split.
OLD_NAMES = {"qfq": "old_qfq", "hfq": "old_hfq", "": "old_raw"}
IMPORT = "import"
#: The names under which this version records US bars as they were traded: what its loader answers (data/loader.py), a loader that does not say whose bars
#: they are, and a file of the owner's. Every other name is an earlier version's, whose US bars are divided by later splits: it wrote "yfinance", and
#: "download" when the list was brought up to date. A new source has to be added here, or its bars are set aside when the store is opened next.
UNNAMED = "loader"
OURS = ("sina.us_daily", "tencent.newfqkline", "yfinance.unsplit", UNNAMED, IMPORT)
BUSY_SECONDS = 15.0             # how long one process waits for another's write
# SQLite's datetime('now','localtime') format of daily_bars.created_at.
_STAMP = "%Y-%m-%d %H:%M:%S"


def _current_time() -> datetime:
    """The store's clock (local, naive): the moment of a save, an import or a coverage
    record that is not given one."""
    return datetime.now()


@lru_cache(maxsize=1)
def _session_clock():
    from core.market.calendar import SessionClock
    try:
        return SessionClock()
    except Exception:  # an unreadable holiday table: weekdays only, no early closes
        logger.warning("[DataStore] 交易日历不可用, 收盘时间按常规交易时段判断", exc_info=True)
        return SessionClock(holidays={})


def bar_final_at(day, market: str) -> datetime:
    """When the daily bar of `day` (an exchange-local date) is final in `market`
    (CN / HK / US), as an aware datetime on the exchange's clock.

    On a day the calendar has the exchange closed (a holiday, a weekend, an
    unscheduled session) a bar dated that day is final no earlier than a regular
    session's bar would be."""
    from core.market.calendar import CLOSING_AUCTION, SESSIONS, ZONES
    day = pd.Timestamp(day).date()
    final = _session_clock().close_final(market, day)
    if final is None:
        final = datetime.combine(day, SESSIONS[market][-1][1], tzinfo=ZONES[market]) + CLOSING_AUCTION[market]
    return (final + PUBLICATION_MARGIN).astimezone(ZONES[market])


def _moment(now) -> datetime:
    """`now` as a datetime: None is the store's clock (_current_time); naive values
    are local time. Plain datetime arithmetic only - no pandas time-zone machinery."""
    if now is None:
        return _current_time()
    if isinstance(now, str):
        try:
            return datetime.fromisoformat(now)
        except ValueError:
            return pd.Timestamp(now).to_pydatetime()
    if isinstance(now, datetime):
        return now.to_pydatetime() if isinstance(now, pd.Timestamp) else now
    if isinstance(now, date):
        return datetime(now.year, now.month, now.day)
    return pd.Timestamp(now).to_pydatetime()


def _aware(now) -> datetime:
    """`now` as an aware datetime (naive local times are this machine's)."""
    moment = _moment(now)
    return moment if moment.tzinfo is not None else moment.astimezone()


def _local_stamp(now) -> str:
    """`now` as this machine's local wall time in daily_bars.created_at's format."""
    return _aware(now).astimezone().strftime(_STAMP)


def _exchange_clock(now, market: str) -> datetime:
    """`now` on the exchange's wall clock (naive local times are this machine's)."""
    from core.market.calendar import ZONES
    return _aware(now).astimezone(ZONES[market])


def stored_while_provisional(day: str, created_at, market: Optional[str]) -> bool:
    """True when a row dated `day` was written (daily_bars.created_at, local time)
    before that day's bar was final: it holds a provisional value. A row whose write
    time cannot be read counts as provisional."""
    try:
        written = datetime.strptime(str(created_at), _STAMP).astimezone()
    except (TypeError, ValueError):
        return True
    if market not in MARKETS:
        # Without a market a day's bar is final from the next local midnight
        # (DataStore.last_complete_day).
        return written < (datetime.strptime(day, "%Y-%m-%d") + timedelta(days=1)).astimezone()
    return written < bar_final_at(day, market)


def market_of(symbol) -> Optional[str]:
    """CN / HK / US of a stored symbol (canonical ticker or legacy key), None if it does not resolve."""
    try:
        from backtesting.data.symbols import resolve
        return resolve(symbol).market
    except (ValueError, ImportError):
        return None


def _day(value) -> str:
    return pd.Timestamp(value).strftime("%Y-%m-%d")


def _split_around(start: pd.Timestamp, end: pd.Timestamp, days) -> List[Tuple[pd.Timestamp, pd.Timestamp]]:
    """[start, end] without the given dates, as the intervals left between them."""
    pieces, lo = [], start
    for day in sorted(pd.Timestamp(d) for d in days):
        if day > lo:
            pieces.append((lo, day - pd.Timedelta(days=1)))
        lo = max(lo, day + pd.Timedelta(days=1))
    if lo <= end:
        pieces.append((lo, end))
    return pieces


def _minus(spans: Iterable[Tuple[str, str]], start: str, end: str) -> List[Tuple[str, str]]:
    """Intervals of days without those of [start, end]."""
    kept = []
    for first, last in spans:
        if last < start or first > end:
            kept.append((first, last))
            continue
        if first < start:
            kept.append((first, _next(start, -1)))
        if last > end:
            kept.append((_next(end), last))
    return kept


def _next(day: str, days: int = 1) -> str:
    return (date.fromisoformat(day) + timedelta(days=days)).isoformat()


def _newest_is(records: Iterable[Tuple[str, str, str]], wanted: Callable[[str], bool]) -> List[Tuple[str, str]]:
    """The days whose newest record of a download or import has a source that is ``wanted``, as intervals in order.
    ``records``: (first day, last day, source) in the order they were written."""
    days: List[Tuple[str, str]] = []
    for start, end, source in records:                  # the newer record takes its days from the older ones
        if start <= end:
            days = _minus(days, start, end) + ([(start, end)] if wanted(source) else [])
    return sorted(days)


def _imported(source: str) -> bool:
    return source == IMPORT


def _shared(start: str, end: str, spans: Iterable[Tuple[str, str]]) -> List[Tuple[str, str]]:
    """The parts of [start, end] that lie in ``spans``."""
    return [(max(start, first), min(end, last)) for first, last in spans if first <= end and last >= start]


def _means_something_else(symbol: str, adjust: str) -> bool:
    """A series of an earlier version whose downloaded bars are not what ``adjust`` means today."""
    if adjust in ADJUSTED:
        return True
    try:
        from backtesting.data.symbols import INDEX, resolve
        found = resolve(symbol)
    except (ValueError, ImportError):
        return False
    return adjust == "" and found.market == "US" and found.kind != INDEX


def _known(value: Any) -> Optional[float]:
    """A number to store; NULL for one that is missing or not a number (an unknown amount is not 0)."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


@dataclass
class SaveReport:
    """What the last save_daily call did (DataStore.last_save)."""
    symbol: str
    adjust: str
    rows: int
    compared: int = 0                     # stored bars on the new frame's dates that were compared
    replaced: bool = False                # the stored adjusted series was dropped for the new one
    max_diff: float = 0.0                 # largest price difference found on a compared date
    first_mismatch: Optional[str] = None  # earliest date beyond the tolerance
    dates: Tuple[str, ...] = ()           # dates of the frame written
    compared_dates: Tuple[str, ...] = ()  # dates in both the stored series and the frame, compared
    provisional: Tuple[str, ...] = ()     # dates left out: not final when the frame was fetched
    imported: Tuple[str, ...] = ()        # dates left out: the owner's own bar is there (over_import=False)
    corrected: Tuple[str, ...] = ()       # of traded prices: dates whose stored close was another one


@dataclass
class CoverageReport:
    """What the last record_coverage call did (DataStore.last_record)."""
    symbol: str
    adjust: str
    requested: Tuple[str, str]
    recorded: List[Tuple[str, str]] = field(default_factory=list)    # intervals written (after merging)
    # Adjusted bars cached inside the requested range that the download just saved
    # does not contain: from an older download, never anchor-checked. The range is
    # recorded around them, so no coverage interval vouches for them.
    unverified: List[str] = field(default_factory=list)
    kept_apart: List[Tuple[str, str]] = field(default_factory=list)  # touching intervals not merged (no comparison)


class DataStore:
    """
    SQLite 本地数据存储

    表结构:
        daily_bars (symbol, date, open, high, low, close, volume, amount,
                    pct_change, turnover, adjust)
        bar_coverage (symbol, adjust, start_date, end_date, fetched_at)
            已完整下载/导入的日期区间, 缓存命中的依据
        bar_downloads (symbol, adjust, start_date, end_date, source, fetched_at)
            每次下载/导入的记录 (来源: 接口名, CSV 导入为 "import"), 只增不改;
            复权数据整段替换时一并清除该标的该复权方式的记录
        corporate_actions (symbol, ex_date, action, fetched_at)
            分红、拆合股、配股 (contracts.CorporateAction 的 JSON)
        action_coverage (symbol, start_date, end_date, fetched_at, answered, silent, notes, rules, whole)
            在哪段日期里问过、谁回答了; 没有这一行就是"没有问过", 不是"没有分红".
            rules: 按哪一版规则读的 (data/actions.py read_by); 空: 更早的版本
            whole: 有来源没有回答时, 其中哪一段是所有来源都回答过的 ([首日, 末日] 的 JSON); 空: 没有这样一段
        data_checks (symbol, id, status, data, checked_at)
            核对的结果 (JSON), 每个标的每项一行
        instrument_facts (symbol, data, fetched_at)

    复权序列 (qfq/hfq) 的锚点保护: 新下载与已存的同标的同复权数据在重叠日期上
    价格不一致 (超过取整误差) 时, 整段替换为新下载, 不逐行合并 (逐行合并会在
    新旧数据交界处留下一个假跳空); 覆盖区间同时重置为本次下载的区间.
    """

    DB_FILE = "data/backtesting.db"

    def __init__(self, db_path: Optional[str] = None):
        if db_path is None:
            # dashboard/data, TRACKER_BACKTEST_DIR, or the demo's own directory (see storage.py)
            from backtesting.storage import bars_db_path
            db_path = bars_db_path()

        self.db_path = db_path
        self.last_save: Optional[SaveReport] = None
        self.last_record: Optional[CoverageReport] = None
        # The latest save per (symbol, adjust), consumed by the record_coverage call
        # that follows it: which bars that download brought and which it compared.
        self._saved: Dict[Tuple[str, str], SaveReport] = {}
        # Constructed for reading (backtesting.storage.for_reading) before the first download: the caller
        # answers empty and the database is not created.
        from backtesting.storage import absent_for_reading, reading
        self.absent = absent_for_reading(db_path)
        # Opened for reading: nothing is created, renamed or written. A file with bars of an earlier version is read as if they
        # had been renamed: ``_shadow`` holds what that takes.
        self.read_only = reading()
        self._shadow: Optional[_Shadow] = None
        if self.absent:
            return
        if self.read_only:
            self._shadow = _shadow_of(self)
            return
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    # ------------------------------------------------------------------ #
    #  公开 API
    # ------------------------------------------------------------------ #

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        """A connection on which every table exists and every row means what this version says: use it for any query of your
        own. Committed when the block ends, rolled back when it raises, and closed; read-only when the store is."""
        if not self.read_only:
            with closing(sqlite3.connect(self.db_path, timeout=BUSY_SECONDS)) as conn, conn:
                yield conn
            return
        with closing(self._open_for_reading()) as conn:
            for statement, rows in self._shadow.statements if self._shadow is not None else ():
                if rows:
                    conn.executemany(statement, rows)
                else:
                    conn.execute(statement)
            yield conn

    def save_daily(
        self,
        symbol: str,
        df: pd.DataFrame,
        adjust: str = "qfq",
        fetched_at=None,
        over_import: bool = True,
        instead_of: Optional[Tuple[str, str]] = None,
    ) -> int:
        """
        保存日 K 线到数据库.
        返回实际写入行数. 本次保存的详情 (是否因锚点变化整段替换) 见 self.last_save.

        over_import=False (a download of traded prices): the days on which the owner's own bar is stored (imported_days) are
        left out and named in SaveReport.imported. True: a file of the owner's, which is written over what is there.

        instead_of=(first day, last day): the downloaded bars of these days go, also those the new ones do not contain.

        fetched_at: when the frame was fetched (default: now; an upload has no other
        time). A row dated after last_complete_day(fetched_at) - today before the
        market's close is final - is provisional and never written
        (SaveReport.provisional). Each row records fetched_at as its write time
        (created_at), so a row an earlier version stored while provisional can be
        recognised (stored_while_provisional).

        qfq/hfq: 先与已存数据在重叠日期上比较开高低收; 有差异超过取整误差
        (ANCHOR_ABS_TOL) 时, 删除该标的该复权方式的全部行和覆盖记录, 再写入
        新数据. 调用方随后记录的下载区间就是新的唯一覆盖区间. A stored row that was
        written while provisional is not an anchor to compare with.
        不复权 (""): 价格没有锚点, 逐行覆盖 (数据源更正).
        """
        moment = _moment(fetched_at)
        provisional: Tuple[str, ...] = ()
        if not df.empty:
            days = pd.DatetimeIndex(df.index if "date" not in df.columns else pd.to_datetime(df["date"])).normalize()
            late = days > self.last_complete_day(moment, market_of(symbol))
            provisional = tuple(sorted({_day(day) for day in days[late]}))
            df = df[~late]
        if df.empty:
            self.last_save = SaveReport(symbol, adjust, 0, provisional=provisional)
            self._saved[(symbol, adjust)] = self.last_save
            return 0

        df = df.copy().reset_index()  # 将 date index 还原为列
        df["symbol"] = symbol
        df["adjust"] = adjust
        written = _local_stamp(moment)

        rows = []
        for _, row in df.iterrows():
            date_str = row["date"].strftime("%Y-%m-%d") if hasattr(row["date"], "strftime") else str(row["date"])
            rows.append((
                symbol,
                date_str,
                float(row.get("open", 0)),
                float(row.get("high", 0)),
                float(row.get("low", 0)),
                float(row.get("close", 0)),
                float(row.get("volume", 0)),
                _known(row.get("amount")),
                _known(row.get("pct_change")),
                _known(row.get("turnover")),
                adjust,
                written,
            ))

        report = SaveReport(symbol, adjust, len(rows), dates=tuple(sorted({row[1] for row in rows})),
                            provisional=provisional)
        with self.connect() as conn:
            # Compare and write under one write lock so a concurrent save cannot interleave.
            conn.execute("BEGIN IMMEDIATE")
            if adjust == "" and rows:
                stood = {day: close for day, close, volume in conn.execute(
                    "SELECT date, close, volume FROM daily_bars WHERE symbol=? AND adjust=? AND date>=? AND date<=?",
                    (symbol, adjust, report.dates[0], report.dates[-1])) if volume}
                report.corrected = tuple(row[1] for row in rows if row[1] in stood and not math.isclose(
                    stood[row[1]], row[5], rel_tol=ANCHOR_REL_TOL, abs_tol=ANCHOR_ABS_TOL))
            his = set(self._imported_days(conn, symbol, adjust)) if not over_import or instead_of else set()
            if instead_of:
                gone = [day for day, in conn.execute("SELECT date FROM daily_bars WHERE symbol=? AND adjust=? AND date>=? AND date<=?",
                                                     (symbol, adjust, *instead_of)) if day not in his]
                conn.executemany("DELETE FROM daily_bars WHERE symbol=? AND adjust=? AND date=?", [(symbol, adjust, day) for day in gone])
            if not over_import:
                rows = [row for row in rows if row[1] not in his]
                report.imported = tuple(day for day in report.dates if day in his)
                report.corrected = tuple(day for day in report.corrected if day not in his)
                report.dates, report.rows = tuple(day for day in report.dates if day not in his), len(rows)
            if adjust in ADJUSTED:
                self._compare_anchor(conn, symbol, adjust, rows, report)
                if report.replaced:
                    for table in ("daily_bars", "bar_coverage", "bar_downloads"):
                        conn.execute(f"DELETE FROM {table} WHERE symbol=? AND adjust=?", (symbol, adjust))
            conn.executemany(
                """
                INSERT OR REPLACE INTO daily_bars
                (symbol, date, open, high, low, close, volume, amount,
                 pct_change, turnover, adjust, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )

        self.last_save = report
        self._saved[(symbol, adjust)] = report
        if report.replaced:
            logger.warning(
                "[DataStore] %s (%s) 复权锚点已变化 (%s 起差 %.4f): 已用新下载整段替换旧数据",
                symbol, adjust, report.first_mismatch, report.max_diff,
            )
        logger.info(f"[DataStore] 保存 {symbol} {len(rows)} 条日 K 线")
        return len(rows)

    # ------------------------------------------------------------------ #
    #  自己导入的 K 线
    # ------------------------------------------------------------------ #

    @staticmethod
    def _imported_spans(conn, symbol: str, adjust: str) -> List[Tuple[str, str]]:
        return _newest_is(conn.execute("SELECT start_date, end_date, source FROM bar_downloads WHERE symbol=? AND adjust=? ORDER BY rowid",
                                       (symbol, adjust)).fetchall(), _imported)

    @classmethod
    def _imported_days(cls, conn, symbol: str, adjust: str) -> List[str]:
        spans, market = cls._imported_spans(conn, symbol, adjust), market_of(symbol)
        rows = [row for first, last in spans for row in conn.execute(
            "SELECT date, created_at FROM daily_bars WHERE symbol=? AND adjust=? AND date>=? AND date<=? ORDER BY date", (symbol, adjust, first, last))]
        # A bar written on its own day before the close is nobody's: a download puts it right.
        return [day for day, created_at in rows if not stored_while_provisional(day, created_at, market)]

    def imported_days(self, symbol: str, adjust: str = "") -> List[str]:
        """The days whose stored bar the owner imported and no later download replaced, in order."""
        with self.connect() as conn:
            return self._imported_days(conn, symbol, adjust)

    def scale_volume(self, symbol: str, adjust: str, days: Sequence[str], factor: float) -> None:
        """The volumes of these days times ``factor``: they were in another unit."""
        with self.connect() as conn:
            conn.executemany("UPDATE daily_bars SET volume = volume * ? WHERE symbol=? AND adjust=? AND date=?", [(factor, symbol, adjust, day) for day in days])

    def delete_imported(self, symbol: str, adjust: str = "") -> int:
        """Delete the owner's bars of a series, only on his request, and what was recorded of them; the downloaded ones stay. The
        number of bars deleted."""
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            series, days = (symbol, adjust), self._imported_days(conn, symbol, adjust)
            spans = self._imported_spans(conn, symbol, adjust)
            conn.executemany("DELETE FROM daily_bars WHERE symbol=? AND adjust=? AND date=?", [(*series, day) for day in days])
            conn.execute("DELETE FROM bar_downloads WHERE symbol=? AND adjust=? AND source=?", (*series, IMPORT))
            held = conn.execute("SELECT start_date, end_date, fetched_at FROM bar_coverage WHERE symbol=? AND adjust=?", series).fetchall()
            conn.execute("DELETE FROM bar_coverage WHERE symbol=? AND adjust=?", series)
            for start, end, fetched in held:
                left = [(start, end)]
                for first, last in spans:
                    left = _minus(left, first, last)
                conn.executemany("INSERT OR REPLACE INTO bar_coverage (symbol, adjust, start_date, end_date, fetched_at) VALUES (?, ?, ?, ?, ?)",
                                 [(*series, first, last, fetched) for first, last in left])
        logger.info("[DataStore] %s: 删除自己导入的 %d 根 K 线", symbol, len(days))
        return len(days)

    def delete_downloaded(self, symbol: str, adjust: str = "") -> int:
        """The other way round: only the owner's bars stay, with the record of his imports. The number of bars deleted."""
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            series, his = (symbol, adjust), set(self._imported_days(conn, symbol, adjust))
            spans = self._imported_spans(conn, symbol, adjust)
            gone = [day for day, in conn.execute("SELECT date FROM daily_bars WHERE symbol=? AND adjust=?", series) if day not in his]
            conn.executemany("DELETE FROM daily_bars WHERE symbol=? AND adjust=? AND date=?", [(*series, day) for day in gone])
            conn.execute("DELETE FROM bar_downloads WHERE symbol=? AND adjust=? AND source<>?", (*series, IMPORT))
            held = conn.execute("SELECT start_date, end_date, fetched_at FROM bar_coverage WHERE symbol=? AND adjust=?", series).fetchall()
            conn.execute("DELETE FROM bar_coverage WHERE symbol=? AND adjust=?", series)
            conn.executemany("INSERT OR REPLACE INTO bar_coverage (symbol, adjust, start_date, end_date, fetched_at) VALUES (?, ?, ?, ?, ?)",
                             [(*series, first, last, fetched) for start, end, fetched in held for first, last in _shared(start, end, spans)])
        logger.info("[DataStore] %s: 只留自己导入的 K 线, 删除下载的 %d 根", symbol, len(gone))
        return len(gone)

    @classmethod
    def _beside_import(cls, conn, symbol: str, adjust: str, start: str, end: str, saved: Tuple[str, ...]) -> List[Tuple[str, str]]:
        """[start, end] of a download as the intervals to record: without the owner's bars, so that their newest record stays the
        import. Days between two of them belong to the download when it brought a bar there."""
        brought = sorted(saved)
        his = [day for day in cls._imported_days(conn, symbol, adjust) if start <= day <= end and day not in set(brought)]
        if not his:
            return [(start, end)]
        pieces = [(start, _next(his[0], -1))] if start < his[0] else []
        for before, after in zip(his, his[1:]):
            at = bisect_right(brought, before)
            if at < len(brought) and brought[at] < after:
                pieces.append((_next(before), _next(after, -1)))
        return pieces + ([(_next(his[-1]), end)] if his[-1] < end else [])

    @staticmethod
    def _compare_anchor(conn, symbol: str, adjust: str, rows: list, report: SaveReport) -> None:
        """Compare the new rows' OHLC with stored bars on the same dates (not with a
        row stored while provisional: its value was never the day's bar)."""
        new = {row[1]: row[2:6] for row in rows}
        stored = conn.execute(
            "SELECT date, open, high, low, close, created_at FROM daily_bars "
            "WHERE symbol=? AND adjust=? AND date>=? AND date<=? ORDER BY date",
            (symbol, adjust, min(new), max(new)),
        ).fetchall()
        market = market_of(symbol)
        compared = []
        for date, *old, created_at in stored:
            if date not in new or stored_while_provisional(date, created_at, market):
                continue
            report.compared += 1
            compared.append(date)
            for before, after in zip(old, new[date]):
                if before is None or after is None:
                    continue
                diff = abs(after - before)
                if diff > ANCHOR_ABS_TOL + ANCHOR_REL_TOL * abs(before):
                    report.replaced = True
                    report.first_mismatch = report.first_mismatch or date
                    report.max_diff = max(report.max_diff, diff)
        report.compared_dates = tuple(compared)

    def load_daily(
        self,
        symbol: str,
        start_date: str,
        end_date: str,
        adjust: str = "qfq",
    ) -> pd.DataFrame:
        """
        从数据库加载日 K 线.
        返回 DataFrame (date 为 DatetimeIndex).
        """
        with self.connect() as conn:
            df = pd.read_sql_query(
                """
                SELECT date, open, high, low, close, volume, amount,
                       pct_change, turnover
                FROM daily_bars
                WHERE symbol = ?
                  AND adjust = ?
                  AND date >= ?
                  AND date <= ?
                ORDER BY date ASC
                """,
                conn,
                params=(symbol, adjust, start_date, end_date),
                parse_dates=["date"],
            )

        if not df.empty:
            df = df.set_index("date").astype(float)

        return df

    def load_dates(self, symbol: str, adjust: str = "") -> List[str]:
        """The days that have a bar, in order."""
        with self.connect() as conn:
            return [row[0] for row in conn.execute("SELECT date FROM daily_bars WHERE symbol=? AND adjust=? ORDER BY date", (symbol, adjust))]

    def stored_symbols(self, candidates) -> List[str]:
        """Stored symbol strings equal to any candidate, ignoring case.

        Ordered by the candidates (then exact case first); a symbol counts as
        stored when it has bars or recorded coverage.
        """
        wanted = [c for c in dict.fromkeys(candidates) if c]
        if not wanted:
            return []
        rank = {u: i for i, u in reversed(list(enumerate(c.upper() for c in wanted)))}
        with self.connect() as conn:
            found = {symbol for symbol in [*self._symbols(conn), *(row[0] for row in conn.execute("SELECT DISTINCT symbol FROM bar_coverage"))]
                     if symbol.upper() in rank}
        exact = set(wanted)
        return sorted(found, key=lambda s: (rank[s.upper()], s not in exact, s))

    def _symbols(self, conn) -> List[str]:
        """Every symbol with bars, old ones too: one step in the index for each, not a walk through a million rows."""
        table = "main.daily_bars" if self.read_only and not self._shadow.lacks_bars else "daily_bars"
        return [symbol for symbol, in _whole(conn, ("symbol",), "FROM each_symbol WHERE symbol IS NOT NULL", before=_EACH_SYMBOL.format(table))]

    def series(self, conn, symbols: Optional[Iterable[str]] = None) -> List[Tuple[str, str]]:
        """(symbol, adjust) of every stored series, those of earlier versions (old_*) too; ``symbols`` limits it to those keys."""
        if self._shadow is not None and self._shadow.spans is not None:
            wanted = None if symbols is None else set(symbols)
            return [key for key in self._shadow.spans if wanted is None or key[0] in wanted]
        if symbols is None:
            return [tuple(key) for key in _whole(conn, ("symbol", "adjust"), "FROM each_series WHERE adjust IS NOT NULL ORDER BY symbol, adjust",
                                                 before=_EACH_SYMBOL.format("daily_bars") + _EACH_SERIES)]
        return [(symbol, row[0]) for symbol in dict.fromkeys(symbols)
                for row in conn.execute("SELECT DISTINCT adjust FROM daily_bars WHERE symbol=? ORDER BY adjust", (symbol,))]

    def span(self, conn, symbol: str, adjust: str) -> Tuple[int, Optional[str], Optional[str]]:
        """(rows, first day, last day) of a stored series."""
        if self._shadow is not None and self._shadow.spans is not None:
            return self._shadow.spans.get((symbol, adjust), (0, None, None))
        return conn.execute("SELECT COUNT(*), MIN(date), MAX(date) FROM daily_bars WHERE symbol=? AND adjust=?", (symbol, adjust)).fetchone()

    @staticmethod
    def days(conn, symbol: str, adjust: str) -> List[str]:
        """The days of a series that have a bar, in order."""
        text = conn.execute("SELECT GROUP_CONCAT(date) FROM (SELECT date FROM daily_bars WHERE symbol=? AND adjust=? ORDER BY date)",
                            (symbol, adjust)).fetchone()[0]
        return text.split(",") if text else []

    def stamps(self, wanted: Mapping[str, Iterable[str]]) -> Dict[str, tuple]:
        """{name: what changes with every download, import and deletion of its bars and with every look at its events}, for names with the
        keys their bars may be stored under; a name without any stored series is left out."""
        out = {}
        with self.connect() as conn:
            for name, keys in wanted.items():
                keys = tuple(keys)
                marks = ",".join("?" * len(keys))
                found = conn.execute(f"SELECT COUNT(*), MAX(rowid), MAX(fetched_at) FROM bar_downloads WHERE symbol IN ({marks}) AND adjust NOT IN {_OLD}", keys).fetchone()
                if found[0]:
                    asked = conn.execute(f"SELECT MAX(fetched_at), MIN(start_date), MAX(end_date) FROM action_coverage WHERE symbol IN ({marks})", keys).fetchone()
                    out[name] = (*found, *asked)
        return out

    def overview(self, conn) -> "Overview":
        """What is written about all series beside their bars, in a few questions."""
        sources: Dict[Tuple[str, str], List[str]] = {}
        stamps: Dict[Tuple[str, str], Tuple[int, int, str]] = {}
        for symbol, adjust, source, count, newest, fetched in _whole(
                conn, ("symbol", "adjust", "source", "COUNT(*)", "MAX(rowid)", "MAX(fetched_at)"),
                "FROM bar_downloads GROUP BY symbol, adjust, source ORDER BY MAX(fetched_at) DESC, source"):
            key = (symbol, adjust)
            sources.setdefault(key, []).append(source)
            before = stamps.get(key, (0, 0, ""))
            stamps[key] = (before[0] + int(count), max(before[1], int(newest)), max(before[2], fetched))
        checks: Dict[str, Dict[str, Tuple[str, str]]] = {}
        for symbol, name, status, checked_at in _whole(conn, ("symbol", "id", "status", "checked_at"), "FROM data_checks"):
            checks.setdefault(symbol, {})[name] = (status, checked_at)
        facts = {symbol: json.loads(data) for symbol, data in _whole(conn, ("symbol", "data"), "FROM instrument_facts")}
        events: Dict[str, List[str]] = {}
        for symbol, day in _whole(conn, ("symbol", "ex_date"), "FROM corporate_actions ORDER BY symbol, ex_date"):
            events.setdefault(symbol, []).append(day)
        rules, asked = {}, {}
        for symbol, start, end, fetched, rule in _whole(conn, ("symbol", "start_date", "end_date", "fetched_at", _later_column(conn, "rules")),
                                                        "FROM action_coverage"):
            rules[symbol], asked[symbol] = rule, (start, end, fetched)
        return Overview(sources, stamps, checks, facts, events, rules, asked)

    def get_sources(self, symbol: str, adjust: str, start_date=None, end_date=None) -> List[str]:
        """Distinct sources of the recorded downloads/imports overlapping the range."""
        lo = _day(start_date) if start_date is not None else "0000-00-00"
        hi = _day(end_date) if end_date is not None else "9999-99-99"
        with self.connect() as conn:
            return [row[0] for row in conn.execute(
                "SELECT source FROM bar_downloads WHERE symbol=? AND adjust=? AND start_date<=? AND end_date>=? "
                "GROUP BY source ORDER BY MAX(fetched_at) DESC, source",
                (symbol, adjust, hi, lo),
            ).fetchall()]

    def days_from(self, symbol: str, adjust: str, house: str) -> List[Tuple[str, str]]:
        """The intervals whose bars are of ``house`` ("tencent"), whichever of its services gave them ("tencent.newfqkline")."""
        with self.connect() as conn:
            return _newest_is(conn.execute("SELECT start_date, end_date, source FROM bar_downloads WHERE symbol=? AND adjust=? ORDER BY rowid",
                                           (symbol, adjust)).fetchall(), lambda source: str(source).split(".")[0] == house)

    ADJUST_ORDER = ("", "qfq", "hfq")

    def list_available(self, symbols=None) -> List[dict]:
        """Per stored symbol, the adjustments that have bars.

        [{"symbol": "600519", "adjustments": [{"adjust": "", "rows": 242,
          "first": "2024-01-02", "last": "2024-12-31",
          "coverage": [["2024-01-01", "2024-12-31"]], "sources": ["import"]}, ...]}, ...]

        Adjustments are ordered "" (不复权), qfq, hfq; sources newest first
        ("import" is a CSV import, "unknown" a cache written before sources
        were logged). `symbols` limits the listing to those exact keys. Series of
        earlier versions (old_*) are not listed: see old_series.
        """
        where, params = f" WHERE adjust NOT IN {_OLD}", []
        if symbols is not None:
            symbols = list(dict.fromkeys(symbols))
            if not symbols:
                return []
            where += f" AND symbol IN ({','.join('?' * len(symbols))})"
            params = symbols
        with self.connect() as conn:
            counts = [(*key, *self.span(conn, *key)) for key in self.series(conn, symbols) if key[1] not in OLD_NAMES.values()]
            coverage = conn.execute(
                "SELECT symbol, adjust, start_date, end_date FROM bar_coverage" + where
                + " ORDER BY start_date", params).fetchall()
            sources = conn.execute(
                "SELECT symbol, adjust, source FROM bar_downloads" + where
                + " GROUP BY symbol, adjust, source ORDER BY MAX(fetched_at) DESC, source", params).fetchall()
        spans, origins = {}, {}
        for symbol, adjust, start, end in coverage:
            spans.setdefault((symbol, adjust), []).append([start, end])
        for symbol, adjust, source in sources:
            origins.setdefault((symbol, adjust), []).append(source)
        rank = {value: i for i, value in enumerate(self.ADJUST_ORDER)}
        listing = {}
        for symbol, adjust, rows, first, last in counts:
            listing.setdefault(symbol, []).append({
                "adjust": adjust, "rows": rows, "first": first, "last": last,
                "coverage": spans.get((symbol, adjust), []),
                "sources": origins.get((symbol, adjust), []) or ["unknown"],
            })
        return [
            {"symbol": symbol, "adjustments": sorted(items, key=lambda i: rank.get(i["adjust"], 9))}
            for symbol, items in sorted(listing.items())
        ]

    def describe(self, symbols=None) -> List[dict]:
        """``list_available`` with what the 数据 tab shows per instrument: where and when it came from and
        whether its bars are complete.

        Each adjustment gains ``fetched_at`` (the latest recorded download or import, None when none was
        recorded) and ``complete`` (True when ``first``..``last`` lies inside one coverage interval, False
        when intervals were recorded but none holds them, None when nothing was recorded: unknown, not
        "complete"). Each instrument gains ``source`` (that of its latest download, None for a cache written
        before sources were logged), ``fetched_at`` (its latest) and ``complete`` (False when one adjustment
        is incomplete, None when one is unknown, else True).
        """
        listing = self.list_available(symbols)
        if not listing:
            return []
        wanted = [entry["symbol"] for entry in listing]
        marks = ",".join("?" * len(wanted))
        with self.connect() as conn:
            latest = conn.execute(
                f"SELECT symbol, adjust, source, fetched_at FROM bar_downloads WHERE symbol IN ({marks}) "
                "ORDER BY fetched_at", wanted).fetchall()
        newest: Dict[Tuple[str, str], Tuple[str, str]] = {}
        for symbol, adjust, source, fetched_at in latest:       # ascending: the last one wins
            newest[(symbol, adjust)] = (source, fetched_at)
        described = []
        for entry in listing:
            adjustments, sources = [], []
            for item in entry["adjustments"]:
                source, fetched_at = newest.get((entry["symbol"], item["adjust"]), (None, None))
                spans = item["coverage"]
                complete = (None if not spans else
                            any(start <= item["first"] and item["last"] <= end for start, end in spans))
                adjustments.append({**item, "fetched_at": fetched_at, "complete": complete})
                if fetched_at is not None:
                    sources.append((fetched_at, source if source and source != "unknown" else None))
            states = [item["complete"] for item in adjustments]
            last = max(sources, key=lambda pair: pair[0]) if sources else (None, None)
            described.append({
                "symbol": entry["symbol"], "adjustments": adjustments,
                "source": last[1], "fetched_at": last[0],
                "complete": False if False in states else (None if None in states else True),
            })
        return described

    def get_available_symbols(self) -> List[str]:
        """查询数据库中已有数据的所有标的"""
        with self.connect() as conn:
            return sorted({symbol for symbol, adjust in self.series(conn) if adjust not in OLD_NAMES.values()})

    def get_date_range(self, symbol: str, adjust: Optional[str] = None):
        """查询某标的在数据库中的日期范围. Without ``adjust``: of the traded prices, or of an imported series when there are none."""
        with self.connect() as conn:
            for name in self.ADJUST_ORDER if adjust is None else (adjust,):
                row = conn.execute("SELECT MIN(date), MAX(date) FROM daily_bars WHERE symbol=? AND adjust=?",
                                   (symbol, name)).fetchone()
                if row[0] is not None:
                    return row[0], row[1]
            return None, None

    # ------------------------------------------------------------------ #
    #  覆盖区间 (cache coverage)
    #
    #  A cache hit needs proof that the range was fetched, not just bars near its
    #  ends: bar dates cannot tell an interior hole or a missing tail from
    #  non-trading days, a late listing or a suspension. Every successful download
    #  (and CSV import) records the date interval it covers in bar_coverage, and a
    #  request is a hit only if its range lies inside one recorded interval.
    #  Overlapping and adjacent intervals are merged, so containment in the union
    #  is containment in one row - for adjusted series only after the anchors were
    #  compared on a bar both downloads hold (record_coverage); otherwise they stay
    #  separate and no single hit spans the seam. Bars cached without a record
    #  (files written before this table existed) are a miss until the next
    #  successful download.
    # ------------------------------------------------------------------ #

    @staticmethod
    def last_complete_day(now=None, market: Optional[str] = None) -> pd.Timestamp:
        """Last date (naive, exchange calendar) whose daily bar is final at `now`.

        market CN / HK / US: today's date in the exchange's time zone once today's
        bar is final (bar_final_at: the session calendar's close plus the
        publication margin), otherwise the day before - a bar dated today fetched
        before then is provisional. A naive `now` is this machine's local time.
        Without a market (a symbol that does not resolve) the day before `now` in
        local time, which is safe only for markets in the local time zone.
        """
        if market not in MARKETS:
            return pd.Timestamp(_moment(now).date()) - pd.Timedelta(days=1)
        there = _exchange_clock(now, market)
        today = pd.Timestamp(there.date())
        return today if there >= bar_final_at(today, market) else today - pd.Timedelta(days=1)

    @staticmethod
    def exchange_day(now=None, market: Optional[str] = None) -> pd.Timestamp:
        """Today's date (naive) in the exchange's time zone; local time without a market."""
        if market not in MARKETS:
            return pd.Timestamp(_moment(now).date())
        return pd.Timestamp(_exchange_clock(now, market).date())

    def provisional_dates(self, symbol: str, adjust: str, start_date, end_date) -> List[str]:
        """Dates in [start_date, end_date] of stored rows that were written while
        provisional (stored_while_provisional): an earlier version, or an import made
        before the day's close was final, kept the day's morning value."""
        market = market_of(symbol)
        with self.connect() as conn:
            # A row written two local days after its date is final in every market.
            rows = conn.execute(
                "SELECT date, created_at FROM daily_bars WHERE symbol=? AND adjust=? AND date>=? AND date<=? "
                "AND (created_at IS NULL OR created_at < date(date, '+2 day')) ORDER BY date",
                (symbol, adjust, _day(start_date), _day(end_date)),
            ).fetchall()
        return [day for day, created_at in rows if stored_while_provisional(day, created_at, market)]

    def discard_provisional(self, symbol: str, adjust: str, start_date, end_date) -> List[str]:
        """Delete the rows provisional_dates finds in the range (after a download of
        that range: the provider's answer replaces them, or the day has no bar)."""
        dates = self.provisional_dates(symbol, adjust, start_date, end_date)
        if dates:
            with self.connect() as conn:
                conn.executemany("DELETE FROM daily_bars WHERE symbol=? AND adjust=? AND date=?",
                                 [(symbol, adjust, day) for day in dates])
                logger.warning("[DataStore] %s (%s) 删除了收盘前存入的临时 K 线 %s", symbol, adjust, ", ".join(dates))
        return dates

    def record_coverage(
        self,
        symbol: str,
        adjust: str,
        start_date: str,
        end_date: str,
        fetched_at: Optional[str] = None,
        source: str = "import",
        earlier: Optional[Tuple[str, str]] = None,
    ) -> Optional[tuple]:
        """Record that [start_date, end_date] is complete in the cache, merging
        it with overlapping or adjacent intervals. Returns the merged interval
        holding end_date (None when nothing was recorded). Details in last_record.

        Adjusted series (qfq/hfq), when save_daily just wrote this symbol and
        adjustment (the normal download/import flow):
          - cached bars inside the range that the saved frame does not contain
            came from an older download and were never compared: the range is
            recorded around them (CoverageReport.unverified), so no interval
            vouches for a row of another anchor;
          - an interval is merged with a recorded one only when the two share a
            bar that was in both the stored series and the new frame, and was
            compared by save_daily (see _joins_without_seam).
        Without such a save (coverage recorded on its own), two intervals that
        both hold bars are never merged: nothing was compared.

        The end is clamped to last_complete_day(fetched_at) (default: now): a day
        whose bar was not final then - today before the market's close, for a CSV
        uploaded in the morning - is never coverage."""
        fetched_at = fetched_at or _current_time().isoformat(timespec="seconds")
        start = pd.Timestamp(start_date).normalize()
        end = min(pd.Timestamp(end_date).normalize(), self.last_complete_day(fetched_at, market_of(symbol)))
        if end < start:
            # Nothing final to record (last_record describes this call, not an earlier one).
            self.last_record = CoverageReport(symbol, adjust, (_day(start), _day(end)))
            return None
        # The save this call records: the latest one for the symbol and adjustment
        # whose bars fall in the range (a save of another range is left for its own call).
        saved = self._saved.get((symbol, adjust))
        if saved is not None and any(_day(start) <= day <= _day(end) for day in saved.dates):
            del self._saved[(symbol, adjust)]
        else:
            saved = None
        report = CoverageReport(symbol, adjust, (_day(start), _day(end)))
        result = None
        with self.connect() as conn:
            # Read-merge-write under the write lock so concurrent runs cannot interleave.
            conn.execute("BEGIN IMMEDIATE")
            pieces = [(start, end)]
            if adjust in ADJUSTED and saved is not None:
                new_dates = set(saved.dates)
                report.unverified = [row[0] for row in conn.execute(
                    "SELECT date FROM daily_bars WHERE symbol=? AND adjust=? AND date>=? AND date<=? ORDER BY date",
                    (symbol, adjust, _day(start), _day(end)),
                ).fetchall() if row[0] not in new_dates]
                pieces = _split_around(start, end, report.unverified)
            for lo, hi in pieces:
                result = self._merge_interval(conn, symbol, adjust, _day(lo), _day(hi), fetched_at, saved, report)
            spans = [(_day(start), _day(end))] if source == IMPORT or adjust in ADJUSTED else \
                self._beside_import(conn, symbol, adjust, _day(start), _day(end), saved.dates if saved is not None else ())
            records = [(first, last, source or "unknown") for first, last in spans]
            if earlier is not None:
                until, whose = earlier
                records += [(first, last, whose) for first, last in _shared(_day(start), until, spans)]
            conn.executemany(
                "INSERT INTO bar_downloads (symbol, adjust, start_date, end_date, source, fetched_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                [(symbol, adjust, *record, fetched_at) for record in records],
            )
        self.last_record = report
        if report.unverified:
            logger.warning(
                "[DataStore] %s (%s) %s~%s: 缓存中 %s 的 K 线来自更早的下载, 本次下载没有这些日期, "
                "无法核对复权锚点, 不计入覆盖区间", symbol, adjust, _day(start), _day(end), ", ".join(report.unverified))
        return result

    def _merge_interval(self, conn, symbol: str, adjust: str, lo: str, hi: str, fetched_at: str,
                        saved: Optional[SaveReport], report: CoverageReport) -> tuple:
        rows = conn.execute(
            """
            SELECT start_date, end_date, fetched_at FROM bar_coverage
            WHERE symbol=? AND adjust=? AND start_date<=? AND end_date>=?
            """,
            (symbol, adjust, _day(pd.Timestamp(hi) + pd.Timedelta(days=1)),
             _day(pd.Timestamp(lo) - pd.Timedelta(days=1))),
        ).fetchall()
        if adjust in ADJUSTED:
            joined = [row for row in rows if self._joins_without_seam(conn, symbol, adjust, lo, hi, row, saved)]
            report.kept_apart += [(row[0], row[1]) for row in rows if row not in joined]
            rows = joined
        merged_start = min([lo] + [row[0] for row in rows])
        merged_end = max([hi] + [row[1] for row in rows])
        merged_fetched = max([fetched_at] + [row[2] for row in rows])
        conn.executemany(
            "DELETE FROM bar_coverage WHERE symbol=? AND adjust=? AND start_date=?",
            [(symbol, adjust, row[0]) for row in rows],
        )
        conn.execute(
            "INSERT OR REPLACE INTO bar_coverage (symbol, adjust, start_date, end_date, fetched_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (symbol, adjust, merged_start, merged_end, merged_fetched),
        )
        report.recorded.append((merged_start, merged_end))
        return merged_start, merged_end

    def record_download(
        self,
        symbol: str,
        adjust: str,
        start_date: str,
        end_date: str,
        fetched_at: Optional[str] = None,
        source: str = "download",
        earlier: Optional[Tuple[str, str]] = None,
    ) -> Optional[tuple]:
        """Record a successful download of the requested range. ``earlier``: (day, source), when the bars up to that day are of
        another source than the rest.

        The whole requested interval is recorded even when the source returned
        fewer bars (listed later, suspended, delisted): it had nothing more, and
        re-downloading every run would not change that. The end is clamped to
        last_complete_day(fetched_at, market of the symbol): a bar dated today
        fetched before the market's close is provisional and never coverage.
        """
        return self.record_coverage(symbol, adjust, start_date, end_date, fetched_at, source=source, earlier=earlier)

    @staticmethod
    def _joins_without_seam(conn, symbol: str, adjust: str, start: str, end: str, interval,
                            saved: Optional[SaveReport] = None) -> bool:
        """Can the new interval [start, end] be merged with a recorded one?

        Only when the anchors were actually compared on a bar the two share: a
        date inside both intervals that was in the stored series and in the frame
        save_daily just wrote (SaveReport.compared_dates). A bar present only in
        the old series proves nothing. Without a comparison the join is still
        safe when one side has no bars of its own (a download that returned
        nothing, or coverage recorded before any bar), since nothing is spliced.
        """
        def bar_dates(lo, hi):
            if lo > hi:
                return []
            return [row[0] for row in conn.execute(
                "SELECT date FROM daily_bars WHERE symbol=? AND adjust=? AND date>=? AND date<=?",
                (symbol, adjust, lo, hi),
            ).fetchall()]

        old_start, old_end = interval[0], interval[1]
        if saved is None:
            # Nothing was compared: only a side without bars can join.
            return not bar_dates(old_start, old_end) or not bar_dates(start, end)
        shared_lo, shared_hi = max(start, old_start), min(end, old_end)
        if any(shared_lo <= day <= shared_hi for day in saved.compared_dates):
            return True
        new = set(saved.dates)
        new_has_bars = any(start <= day <= end for day in new)
        old_has_own_bars = any(day not in new for day in bar_dates(old_start, old_end))
        return not new_has_bars or not old_has_own_bars

    def get_coverage(self, symbol: str, adjust: str = "qfq") -> List[tuple]:
        """Recorded (start_date, end_date, fetched_at) intervals, oldest first."""
        with self.connect() as conn:
            return [tuple(row) for row in conn.execute(
                "SELECT start_date, end_date, fetched_at FROM bar_coverage "
                "WHERE symbol=? AND adjust=? ORDER BY start_date",
                (symbol, adjust),
            ).fetchall()]

    def download_times(self, symbol: str, adjust: str, day: str) -> List[str]:
        """fetched_at of every recorded download or import (bar_downloads) whose interval holds `day`."""
        with self.connect() as conn:
            return [row[0] for row in conn.execute(
                "SELECT fetched_at FROM bar_downloads WHERE symbol=? AND adjust=? AND start_date<=? AND end_date>=? "
                "AND fetched_at IS NOT NULL", (symbol, adjust, _day(day), _day(day)),
            ).fetchall()]

    def is_data_available(
        self,
        symbol: str,
        start_date: str,
        end_date: str,
        adjust: str = "qfq",
        now=None,
    ) -> bool:
        """
        检查本地缓存是否已记录覆盖整个请求区间 (见上方覆盖区间说明).

        结束日期按 last_complete_day(now) 截断, 与记录下载时相同. 截断后为空的
        区间 (从今天开始的请求) 不算命中. A range holding a row that was stored while
        provisional (provisional_dates) is not covered either, whatever interval was
        recorded: that row is the morning value, not the day's bar.
        """
        try:
            start = pd.Timestamp(start_date).normalize()
            end = min(pd.Timestamp(end_date).normalize(), self.last_complete_day(now, market_of(symbol)))
        except (TypeError, ValueError):
            return False
        if end < start:
            return False
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT 1 FROM bar_coverage
                WHERE symbol=? AND adjust=? AND start_date<=? AND end_date>=?
                LIMIT 1
                """,
                (symbol, adjust, _day(start), _day(end)),
            ).fetchone()
        return row is not None and not self.provisional_dates(symbol, adjust, start, end)

    def delete_symbol(self, symbol: str) -> int:
        """删除某标的的所有数据 (及其覆盖记录)"""
        with self.connect() as conn:
            cursor = conn.execute(
                "DELETE FROM daily_bars WHERE symbol=?", (symbol,)
            )
            for table in ("bar_coverage", "bar_downloads", "corporate_actions", "action_coverage", "data_checks", "instrument_facts"):
                conn.execute(f"DELETE FROM {table} WHERE symbol=?", (symbol,))
        logger.info(f"[DataStore] 删除 {symbol} 的 {cursor.rowcount} 条数据")
        return cursor.rowcount

    def get_stats(self) -> dict:
        """获取数据库统计信息"""
        with self.connect() as conn:
            held = {key: self.span(conn, *key) for key in self.series(conn) if key[1] not in OLD_NAMES.values()}

        return {
            "symbols": len({symbol for symbol, _ in held}),
            "total_rows": sum(rows for rows, _, _ in held.values()),
            "earliest_date": min((first for _, first, _ in held.values()), default=None),
            "latest_date": max((last for _, _, last in held.values()), default=None),
            "db_path": self.db_path,
        }

    # ------------------------------------------------------------------ #
    #  分红、拆合股、配股; 核对结果; 标的资料
    # ------------------------------------------------------------------ #

    def save_actions(self, symbol: str, start_date, end_date, actions: Iterable[CorporateAction], *, fetched_at,
                     answered: Iterable[str] = (), silent: Iterable[str] = (), notes: Iterable[Mapping[str, Any]] = (),
                     rules: Optional[str] = None, whole: Optional[Tuple[str, str]] = None) -> None:
        """The corporate actions of [start_date, end_date] as they were fetched, in place of everything stored before for the
        symbol. An empty list is recorded too: the sources answered, and there are none. ``rules``: by which the answers were read.
        ``whole``: with ``silent`` sources, the days for which none was silent (load_actions)."""
        stamp = fetched_at if isinstance(fetched_at, str) else _moment(fetched_at).isoformat(timespec="seconds")
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("DELETE FROM corporate_actions WHERE symbol=?", (symbol,))
            conn.executemany("INSERT INTO corporate_actions (symbol, ex_date, action, fetched_at) VALUES (?, ?, ?, ?)",
                             [(symbol, action.ex_date, json.dumps(action.to_dict(), ensure_ascii=False), stamp) for action in actions])
            conn.execute("INSERT OR REPLACE INTO action_coverage (symbol, start_date, end_date, fetched_at, answered, silent, notes, rules, whole) "
                         "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                         (symbol, _day(start_date), _day(end_date), stamp, json.dumps(list(answered)), json.dumps(list(silent)),
                          json.dumps(list(notes), ensure_ascii=False), rules, None if whole is None else json.dumps([_day(day) for day in whole])))

    def load_actions(self, symbol: str) -> Optional[dict]:
        """{"start", "end", "fetched_at", "answered", "silent", "notes", "rules", "whole", "actions": [CorporateAction]}; None when nobody was
        ever asked for this symbol. ``rules`` is None when they were read before that was kept. ``whole``: (first, last) of the days for which
        every source has answered; None when there are none."""
        with self.connect() as conn:
            row = conn.execute(f"SELECT start_date, end_date, fetched_at, answered, silent, notes, {_later_column(conn, 'rules')}, {_later_column(conn, 'whole')} "
                               "FROM action_coverage WHERE symbol=?", (symbol,)).fetchone()
            if row is None:
                return None
            actions = [CorporateAction.from_dict(json.loads(text)) for text, in conn.execute(
                "SELECT action FROM corporate_actions WHERE symbol=? ORDER BY ex_date", (symbol,))]
        silent = json.loads(row[4])
        whole = (row[0], row[1]) if not silent else tuple(json.loads(row[7])) if row[7] else None
        return {"start": row[0], "end": row[1], "fetched_at": row[2], "answered": json.loads(row[3]), "silent": silent,
                "notes": json.loads(row[5]), "rules": row[6], "whole": whole, "actions": actions}

    def save_check(self, symbol: str, name: str, status: str, data: Mapping[str, Any], checked_at=None) -> None:
        """What a check found for the whole stored series (one row per symbol and check, the latest one)."""
        stamp = checked_at if isinstance(checked_at, str) else _moment(checked_at).isoformat(timespec="seconds")
        with self.connect() as conn:
            conn.execute("INSERT OR REPLACE INTO data_checks (symbol, id, status, data, checked_at) VALUES (?, ?, ?, ?, ?)",
                         (symbol, name, status, json.dumps(data, ensure_ascii=False), stamp))

    def load_checks(self, symbol: Optional[str] = None) -> Dict[str, Dict[str, dict]]:
        """{symbol: {check: {"status", "checked_at", "data"}}}, of one symbol or of all."""
        where, params = ("", ()) if symbol is None else (" WHERE symbol=?", (symbol,))
        found: Dict[str, Dict[str, dict]] = {}
        with self.connect() as conn:
            for key, name, status, data, stamp in conn.execute(
                    f"SELECT symbol, id, status, data, checked_at FROM data_checks{where}", params):
                found.setdefault(key, {})[name] = {"status": status, "checked_at": stamp, "data": json.loads(data)}
        return found

    def drop_checks(self, symbol: str, names: Iterable[str]) -> None:
        """Forget what these checks found: it was about bars that are gone."""
        names = list(names)
        if names:
            with self.connect() as conn:
                conn.executemany("DELETE FROM data_checks WHERE symbol=? AND id=?", [(symbol, name) for name in names])

    def save_facts(self, symbol: str, facts: Mapping[str, Any], fetched_at=None) -> None:
        """Add what is known about the instrument; a value given as None leaves the stored one."""
        stamp = _moment(fetched_at).isoformat(timespec="seconds")
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT data FROM instrument_facts WHERE symbol=?", (symbol,)).fetchone()
            known = {**(json.loads(row[0]) if row else {}), **{name: value for name, value in facts.items() if value is not None}}
            conn.execute("INSERT OR REPLACE INTO instrument_facts (symbol, data, fetched_at) VALUES (?, ?, ?)",
                         (symbol, json.dumps(known, ensure_ascii=False), stamp))

    def load_facts(self, symbol: str) -> Dict[str, Any]:
        with self.connect() as conn:
            row = conn.execute("SELECT data FROM instrument_facts WHERE symbol=?", (symbol,)).fetchone()
        return json.loads(row[0]) if row else {}

    def names(self) -> Dict[str, str]:
        """{ticker: name} of every instrument whose name came with its prices."""
        with self.connect() as conn:
            rows = conn.execute("SELECT symbol, data FROM instrument_facts").fetchall()
        return {symbol: name for symbol, data in rows if isinstance(name := json.loads(data).get("name"), str) and name}

    # ------------------------------------------------------------------ #
    #  旧口径的 K 线
    # ------------------------------------------------------------------ #

    def old_series(self, symbols: Optional[Iterable[str]] = None) -> List[dict]:
        """The bars of earlier versions that nothing reads any more: [{"symbol", "adjust": old_qfq | old_hfq | old_raw, "rows",
        "first", "last"}], of all or of these symbols."""
        with self.connect() as conn:
            return [dict(zip(("symbol", "adjust", "rows", "first", "last"), (*key, *self.span(conn, *key))))
                    for key in self.series(conn, symbols) if key[1] in OLD_NAMES.values()]

    def delete_old_series(self, symbol: Optional[str] = None) -> int:
        """Delete them, of one symbol or all; only on the owner's request. The number of bars deleted."""
        where, params = f"WHERE adjust IN {_OLD}", ()
        if symbol is not None:
            where, params = where + " AND symbol=?", (symbol,)
        with self.connect() as conn:
            deleted = conn.execute(f"DELETE FROM daily_bars {where}", params).rowcount
            for table in ("bar_coverage", "bar_downloads"):
                conn.execute(f"DELETE FROM {table} {where}", params)
        logger.info("[DataStore] 删除旧口径的 %d 根 K 线", deleted)
        return deleted

    # ------------------------------------------------------------------ #
    #  内部方法
    # ------------------------------------------------------------------ #

    def _init_db(self):
        """初始化数据表. A file that has every table and index, the present version and no bars of an earlier one is not written to."""
        with self.connect() as conn:
            present = _present(conn)
            if set(_TABLES) | set(_INDEXES) <= present and _version(conn) >= SCHEMA_VERSION \
                    and all(_later_column(conn, name) == name for name in _LATER_COLUMNS) and not _set_aside(conn, present):
                return
            conn.execute("BEGIN IMMEDIATE")              # a second process waits here and finds the work done
            for name, columns in _TABLES.items():
                conn.execute(f"CREATE TABLE IF NOT EXISTS {name} {columns}")
            for name in _LATER_COLUMNS:                  # a file made while version 3 was being built
                if _later_column(conn, name) != name:
                    conn.execute(f"ALTER TABLE action_coverage ADD COLUMN {name} TEXT")
            conn.execute("DROP INDEX IF EXISTS idx_symbol_date")       # of earlier versions; the primary key begins with the same columns
            self._migrate(conn)
            for name, columns in _INDEXES.items():
                conn.execute(f"CREATE INDEX IF NOT EXISTS {name} ON {columns}")
            if _version(conn) < SCHEMA_VERSION:
                conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        logger.debug(f"[DataStore] 数据库初始化完成: {self.db_path}")

    def _migrate(self, conn) -> None:
        """Rename what an earlier version downloaded under a name that means something else now (_set_aside). Nothing is deleted,
        and what the owner imported keeps its name."""
        newer = _version(conn) >= SCHEMA_VERSION
        for (symbol, adjust), stays in _set_aside(conn, _present(conn)).items():
            old, series = OLD_NAMES[adjust], (symbol, adjust)
            kept = " AND NOT (" + " OR ".join("date BETWEEN ? AND ?" for _ in stays) + ")" if stays else ""
            renamed = conn.execute(f"UPDATE OR REPLACE daily_bars SET adjust=? WHERE symbol=? AND adjust=?{kept}",
                                   (old, *series, *(day for span in stays for day in span))).rowcount
            spans = conn.execute("SELECT start_date, end_date, fetched_at FROM bar_coverage WHERE symbol=? AND adjust=?", series).fetchall()
            conn.execute("DELETE FROM bar_coverage WHERE symbol=? AND adjust=?", series)
            conn.executemany("INSERT OR REPLACE INTO bar_coverage (symbol, adjust, start_date, end_date, fetched_at) VALUES (?, ?, ?, ?, ?)",
                             _split_coverage(symbol, adjust, spans, stays))
            conn.execute(f"UPDATE bar_downloads SET adjust=? WHERE symbol=? AND adjust=? AND NOT ({_stays_named(newer)})", (old, *series))
            if renamed:
                logger.info("[DataStore] %s: %d 根旧口径的 K 线改名为 %s, 不再使用", symbol, renamed, old)

    def _open_for_reading(self) -> sqlite3.Connection:
        return open_for_reading(self.db_path, BUSY_SECONDS)

    def _as_migrated(self) -> "_Shadow":
        """What makes a read-only connection show the file as ``_init_db`` would leave it: temporary tables and a view, in front of
        the file's own. Nothing is needed for a file in which nothing has to be renamed."""
        with closing(self._open_for_reading()) as conn:
            present = _present(conn)
            out: List[Tuple[str, List[tuple]]] = [(f"CREATE TEMP TABLE {name} {columns}", [])
                                                  for name, columns in _TABLES.items() if name not in present]
            stays = _set_aside(conn, present)
            if not stays:
                return _Shadow(out, None, "daily_bars" not in present)
            insert = "INSERT INTO temp.{} VALUES ({})".format
            out += [("CREATE TEMP TABLE renamed_series (symbol, adjust, old, PRIMARY KEY (symbol, adjust))", []),
                    ("CREATE TEMP TABLE kept_days (symbol, adjust, first, last)", []),
                    (insert("renamed_series", "?, ?, ?"), [(*key, OLD_NAMES[key[1]]) for key in stays])]
            kept = [(*key, *span) for key, spans in stays.items() for span in spans]
            if kept:
                out.append((insert("kept_days", "?, ?, ?, ?"), kept))
            if "daily_bars" in present:
                out.append(("""
                    CREATE TEMP VIEW daily_bars AS
                    SELECT b.symbol, b.date, b.open, b.high, b.low, b.close, b.volume, b.amount, b.pct_change, b.turnover,
                           CASE WHEN r.old IS NULL OR EXISTS (SELECT 1 FROM temp.kept_days k WHERE k.symbol = b.symbol
                                     AND k.adjust = b.adjust AND b.date BETWEEN k.first AND k.last)
                                THEN b.adjust ELSE r.old END AS adjust, b.created_at
                    FROM main.daily_bars b LEFT JOIN temp.renamed_series r ON r.symbol = b.symbol AND r.adjust = b.adjust""", []))
            if "bar_downloads" in present:
                out.append((f"""
                    CREATE TEMP VIEW bar_downloads AS
                    SELECT d.symbol, CASE WHEN r.old IS NULL OR ({_stays_named(_version(conn) >= SCHEMA_VERSION, 'd.')}) THEN d.adjust ELSE r.old END AS adjust,
                           d.start_date, d.end_date, d.source, d.fetched_at, d.rowid AS rowid
                    FROM main.bar_downloads d LEFT JOIN temp.renamed_series r ON r.symbol = d.symbol AND r.adjust = d.adjust""", []))
            if "bar_coverage" in present:
                spans: Dict[Tuple[str, str], list] = {}
                for symbol, adjust, *span in conn.execute("SELECT symbol, adjust, start_date, end_date, fetched_at FROM bar_coverage"):
                    spans.setdefault((symbol, adjust), []).append(tuple(span))
                rows = _longest(row for key, held in spans.items()
                                for row in (_split_coverage(*key, held, stays[key]) if key in stays else [(*key, *span) for span in held]))
                out.append((f"CREATE TEMP TABLE bar_coverage {_TABLES['bar_coverage']}", []))
                if rows:
                    out.append((insert("bar_coverage", "?, ?, ?, ?, ?"), rows))
            return _Shadow(out, _spans_renamed(conn, stays) if "daily_bars" in present else {}, "daily_bars" not in present)


_OLD, _OURS, _NOT_US = ("('" + "', '".join(names) + "')" for names in (OLD_NAMES.values(), OURS, ("SHA:", "SHE:", "BJS:", "HKG:", "IDX:", "ETF:")))


@dataclass(frozen=True)
class Overview:
    """What is written about all stored series beside their bars (DataStore.overview)."""
    sources: Dict[Tuple[str, str], List[str]]                      # (symbol, adjust) -> of its downloads and imports, the newest first
    stamps: Dict[Tuple[str, str], Tuple[int, int, str]]            # changes with every download or import; the last part is its time
    checks: Dict[str, Dict[str, Tuple[str, str]]]                  # symbol -> {check: (status, checked_at)}
    facts: Dict[str, Dict[str, Any]]
    events: Dict[str, List[str]]                                   # the days of its dividends, splits and rights
    rules: Dict[str, str]                                          # by which they were read; "": before that was kept
    asked: Dict[str, Tuple[str, str, str]]                         # the days for which somebody was asked for them, and when; none: nobody ever was


# ------------------------------------------------------------------ #
#  Bars of an earlier version
# ------------------------------------------------------------------ #

class _Shadow(NamedTuple):
    """How a file that is only read is shown as if its old bars had been renamed."""
    statements: List[Tuple[str, List[tuple]]]                      # temporary tables and views of each connection
    spans: Optional[Dict[Tuple[str, str], Tuple[int, str, str]]]   # the series under their new names; None: the file's own are right
    lacks_bars: bool                                               # the file has no table of bars


_shadows: Dict[str, Tuple[tuple, _Shadow]] = {}                    # path -> (what the file looked like, its shadow)


def _shadow_of(store: "DataStore") -> _Shadow:
    """Worked out again only when the file has changed: every request of a page opens the store anew."""
    path = str(Path(store.db_path).resolve())
    found = os.stat(path)
    look = (found.st_mtime_ns, found.st_size, found.st_ino)
    kept = _shadows.get(path)
    if kept is None or kept[0] != look:
        kept = (look, store._as_migrated())
        if len(_shadows) > 8:
            _shadows.clear()
        _shadows[path] = kept
    return kept[1]


def _present(conn) -> Set[str]:
    """The tables and indexes of the file."""
    return {row[0] for row in conn.execute("SELECT name FROM main.sqlite_master WHERE type IN ('table', 'index')")}


def _stays_named(newer: bool, table: str = "") -> str:
    """The condition of a record in bar_downloads that keeps its adjust although its series is renamed: an import; in a file of this
    version also a US download of this version."""
    own = f"{table}source = '{IMPORT}'"
    return f"{own} OR {table}adjust = '' AND {table}source IN {_OURS}" if newer else own


def _set_aside(conn, present: Set[str]) -> Dict[Tuple[str, str], List[Tuple[str, str]]]:
    """{(symbol, adjust): the days that stay, as intervals} of every series in which bars of an earlier version have to be renamed.

    In a file such a version made: every adjusted series and every US one, without the days whose newest record is an import. In a
    file of this version: the series into which an earlier version has downloaded since, without the days that were imported or, of a
    US stock, downloaded by this version later on (OURS): an earlier one writes "yfinance", or "download" when its list was brought up to
    date, and both are prices divided by later splits."""
    newer = _version(conn) >= SCHEMA_VERSION
    recorded = "bar_downloads" in present
    if newer:
        found = set(conn.execute("SELECT DISTINCT symbol, adjust FROM bar_downloads WHERE adjust IN ('qfq', 'hfq') AND source <> ? "
                                 f"OR adjust = '' AND source NOT IN {_OURS} AND symbol NOT GLOB '[0-9]*' AND substr(symbol, 1, 4) NOT IN {_NOT_US}",
                                 (IMPORT,))) if recorded else set()
    else:
        found = {row for table in ("daily_bars", "bar_coverage", "bar_downloads") if table in present
                 for row in conn.execute(f"SELECT DISTINCT symbol, adjust FROM {table} WHERE adjust IN ('qfq', 'hfq', '')")}
    out = {}
    for symbol, adjust in sorted(found):
        if _means_something_else(symbol, adjust):
            records = conn.execute("SELECT start_date, end_date, source FROM bar_downloads WHERE symbol=? AND adjust=? ORDER BY rowid",
                                   (symbol, adjust)).fetchall() if recorded else []
            out[(symbol, adjust)] = _newest_is(records, (lambda source: source in OURS) if newer and adjust == "" else _imported)
    return out


def _spans_renamed(conn, stays: Mapping[Tuple[str, str], List[Tuple[str, str]]]) -> Dict[Tuple[str, str], Tuple[int, str, str]]:
    """{(symbol, adjust under its new name): (rows, first day, last day)}."""
    found: Dict[Tuple[str, str], Tuple[int, str, str]] = {}

    def add(key: Tuple[str, str], rows: int, first: Optional[str], last: Optional[str]) -> None:
        if rows:
            before = found.get(key, (0, first, last))
            found[key] = (before[0] + rows, min(before[1], first), max(before[2], last))

    count = "SELECT COUNT(*), MIN(date), MAX(date) FROM main.daily_bars b WHERE symbol=? AND adjust=?"
    listed = conn.execute("SELECT symbol, adjust, COUNT(*), MIN(date), MAX(date) FROM main.daily_bars GROUP BY symbol, adjust").fetchall()
    held = {(symbol, adjust) for symbol, adjust, *_ in listed}
    for symbol, adjust, *span in listed:
        spans = stays.get((symbol, adjust))
        if spans is None:
            add((symbol, adjust), *span)
            continue
        old = OLD_NAMES[adjust]
        within = " OR ".join("date BETWEEN ? AND ?" for _ in spans) or "0"
        days = [day for pair in spans for day in pair]
        if spans:
            add((symbol, adjust), *conn.execute(f"{count} AND ({within})", (symbol, adjust, *days)).fetchone())
            span = conn.execute(f"{count} AND NOT ({within})", (symbol, adjust, *days)).fetchone()
        if (symbol, old) in held:                # set aside once before: a day that is there twice is one afterwards
            both = conn.execute(f"{count} AND NOT ({within}) AND EXISTS (SELECT 1 FROM main.daily_bars o WHERE o.symbol=b.symbol AND o.date=b.date AND o.adjust=?)",
                                (symbol, adjust, *days, old)).fetchone()[0]
            span = (span[0] - both, *span[1:])
        add((symbol, old), *span)
    return dict(sorted(found.items()))


_TABLES = {
    "daily_bars": """(
        symbol      TEXT NOT NULL,
        date        TEXT NOT NULL,
        open        REAL,
        high        REAL,
        low         REAL,
        close       REAL,
        volume      REAL,
        amount      REAL,
        pct_change  REAL,
        turnover    REAL,
        adjust      TEXT DEFAULT 'qfq',
        created_at  TEXT DEFAULT (datetime('now','localtime')),
        PRIMARY KEY (symbol, date, adjust)
    )""",
    "bar_coverage": """(
        symbol      TEXT NOT NULL,
        adjust      TEXT NOT NULL,
        start_date  TEXT NOT NULL,
        end_date    TEXT NOT NULL,
        fetched_at  TEXT NOT NULL,
        PRIMARY KEY (symbol, adjust, start_date)
    )""",
    "bar_downloads": """(
        symbol      TEXT NOT NULL,
        adjust      TEXT NOT NULL,
        start_date  TEXT NOT NULL,
        end_date    TEXT NOT NULL,
        source      TEXT NOT NULL,
        fetched_at  TEXT NOT NULL
    )""",
    "corporate_actions": """(
        symbol      TEXT NOT NULL,
        ex_date     TEXT NOT NULL,
        action      TEXT NOT NULL,
        fetched_at  TEXT NOT NULL,
        PRIMARY KEY (symbol, ex_date)
    )""",
    "action_coverage": """(
        symbol      TEXT PRIMARY KEY,
        start_date  TEXT NOT NULL,
        end_date    TEXT NOT NULL,
        fetched_at  TEXT NOT NULL,
        answered    TEXT NOT NULL,
        silent      TEXT NOT NULL,
        notes       TEXT NOT NULL,
        rules       TEXT,
        whole       TEXT
    )""",
    "data_checks": """(
        symbol      TEXT NOT NULL,
        id          TEXT NOT NULL,
        status      TEXT NOT NULL,
        data        TEXT NOT NULL,
        checked_at  TEXT NOT NULL,
        PRIMARY KEY (symbol, id)
    )""",
    "instrument_facts": """(
        symbol      TEXT PRIMARY KEY,
        data        TEXT NOT NULL,
        fetched_at  TEXT NOT NULL
    )""",
}
_INDEXES = {"idx_bar_series": "daily_bars(symbol, adjust, date)", "idx_bar_downloads": "bar_downloads(symbol, adjust)"}


def _version(conn) -> int:
    return conn.execute("PRAGMA user_version").fetchone()[0]


#: Columns of action_coverage that the first files of version 3 do not have.
_LATER_COLUMNS = ("rules", "whole")


def _later_column(conn, name: str) -> str:
    """This one of _LATER_COLUMNS as a column to select: NULL in a file that has none and is only read."""
    return name if any(row[1] == name for row in conn.execute("PRAGMA table_info(action_coverage)")) else "NULL"


def _split_coverage(symbol: str, adjust: str, spans: Iterable[Tuple[str, str, str]], stays: List[Tuple[str, str]]) -> List[tuple]:
    """Rows of bar_coverage for a renamed series: the parts of each interval that stay keep their name, the rest is old."""
    rows = []
    for start, end, fetched in spans:
        mine = _shared(start, end, stays)
        rows += [(symbol, adjust, first, last, fetched) for first, last in mine]
        lo = pd.Timestamp(start)
        for first, last in [*mine, (None, None)]:
            hi = pd.Timestamp(end) if first is None else pd.Timestamp(first) - pd.Timedelta(days=1)
            if lo <= hi:
                rows.append((symbol, OLD_NAMES[adjust], _day(lo), _day(hi), fetched))
            if last is not None:
                lo = pd.Timestamp(last) + pd.Timedelta(days=1)
    return _longest(rows)


#: One step in the index for each symbol, and for each series of it.
_EACH_SYMBOL = """
    WITH RECURSIVE each_symbol(symbol) AS (
        SELECT MIN(symbol) FROM {0} UNION ALL
        SELECT (SELECT MIN(symbol) FROM {0} WHERE symbol > each_symbol.symbol) FROM each_symbol WHERE symbol IS NOT NULL)"""
_EACH_SERIES = """, each_series(symbol, adjust) AS (
        SELECT symbol, (SELECT MIN(adjust) FROM daily_bars b WHERE b.symbol = each_symbol.symbol) FROM each_symbol WHERE symbol IS NOT NULL UNION ALL
        SELECT symbol, (SELECT MIN(adjust) FROM daily_bars b WHERE b.symbol = each_series.symbol AND b.adjust > each_series.adjust)
        FROM each_series WHERE adjust IS NOT NULL)"""


def _whole(conn, columns: Iterable[str], rest: str, before: str = "") -> List[List[str]]:
    """The rows of a question, all in one piece and as text (nothing: ""). Between two rows Python lets the other threads in: with three runs
    going on, a list of some thousand rows waited seconds for its turns."""
    row = " || char(31) || ".join(f"IFNULL({column}, '')" for column in columns)
    text = conn.execute(f"{before} SELECT GROUP_CONCAT(line, char(30)) FROM (SELECT {row} AS line {rest})").fetchone()[0]
    return [line.split("\x1f") for line in text.split("\x1e")] if text is not None else []


def _longest(rows: Iterable[tuple]) -> List[tuple]:
    """Of rows of bar_coverage that begin on the same day the one that ends last: the table has one for each."""
    kept: Dict[tuple, tuple] = {}
    for row in rows:
        if row[:3] not in kept or row[3] > kept[row[:3]][3]:
            kept[row[:3]] = row
    return list(kept.values())
