"""The one reader of the portfolio's daily records: ``history.csv`` and ``snapshots/*.json``.

Performance (``core/performance.py``) and the trade review (``core/trade_review.py``) both start from these three
functions, so a day, a holding and a trade mean the same thing in both. Nothing here writes, asks the network or
computes a result; numbers are ``Decimal``, read from the files' own text and never through a float. Dates are
``YYYY-MM-DD`` strings.

``load_history(directory=None)`` -> ``History``
    One ``DayRow`` per day, oldest first. ``history.csv`` is read as people and older versions left it: rows in any
    order, the last row of a repeated date wins, the old eight columns or the current eleven, a twelfth field ignored,
    a row without a date or an amount skipped. A row dated on a Saturday or Sunday (a snapshot made after the New York
    close of Friday) stands for that week's Friday: ``date`` is the Friday, ``source_date`` the real day, and it
    replaces the row of the Friday itself. Use ``date`` for an axis and for months only; ``source_date`` finds the
    snapshot, aligns other markets and goes into addresses. ``stored_flow`` is the day's flow as written
    (``capital_change``); it is kept to be compared, not used: a day's flow is the change of ``contributed``. A row that
    replaced a Friday carries both days' stored flows. Without ``history.csv``, or when no line of it can be used, the
    rows are the snapshots' own totals and ``source`` is ``'snapshots'``: that is a shorter history, so say so.
    ``skipped`` counts the lines left out.

``load_snapshots(directory=None)`` -> ``{source_date: Snapshot}``
    Every readable snapshot by its real day, oldest first. Positions are keyed by listing (``identity_key``:
    ``HKG:700`` is ``HKG:00700``), and a listing that was only respelled one day (see below) has its newest key on
    every day, so it stays one row; ``Holding.ticker`` keeps the spelling of the day. Older snapshots lack fields:
    ``AccountDay.cash_values_cny`` is ``None`` and ``cash_balances`` is ``{'CNY': cash}`` with ``by_currency`` false
    where the balances by currency were not recorded (the net cash hides what is borrowed in one of them), and
    ``Snapshot.estimated`` is ``None`` (unknown) where the day does not say whether it
    rests on an estimate. The result is a ``dict`` that also names the days it lacks although they have a file:
    ``damaged`` (the file is not a snapshot) and ``unread`` (the disk failed just now).

``RecordsUnreadable``
    Raised by the readers when ``history.csv`` or the list of snapshots exists and the disk does not give it (each is
    tried twice). Its text can be shown. It is never answered with a shorter history. Nothing read during a disk error is
    kept: the next call reads again. Do not keep what you compute from a result whose ``unread`` is not empty.

``quantity_changes(snapshots, events, account=None)`` -> ``[Change]``
    What changed the number of shares between consecutive snapshots of an account, oldest first. ``events`` are the
    confirmed ledger's (``core.ledger.read_confirmed(...).history()``), ``[]`` without a ledger.

    * From the account's opening date on, the ledger explains the changes: every buy, sale and split is one ``Change``
      with its own price and fee (``source='ledger'``, not estimated). ``date`` is the snapshot that first shows it and
      ``session`` the event's own, exchange-local date. They differ when the snapshot was made before the trade was
      booked: a New York trade, or one entered later, however late.
    * A snapshot was made from the ledger as far as it was booked at that moment. Its cash and its quantities together
      say how far that was, so what is new in it is known and not guessed (``_shown``). Where the cash is not the
      ledger's, the quantities of all listings tell, and where those are not either, the quantity of the one listing. Then
      an entry is taken to be there as soon as it can be, and ``unsure_until`` names the last snapshot that may not have
      it yet: whoever counts from or to a day in between says so (``Change.unsure_in``).
    * A quantity the ledger never had is matched with the events of ``CARRY`` snapshots, and with older ones only where
      nothing else explains it. The events whose session the snapshot could not know yet are left out first, then the
      ones booked last.
    * ``delta`` and ``price`` are the entry's own. A trade from before a split that reaches the snapshots after it still
      has the old shares, so the deltas add up to the snapshots' quantity only when scaled by the splits after them.
    * ``corrected_on`` (with ``reason``) marks a trade that was first booked with another price or fee and put right on
      that day: the cash of the snapshots before it still rests on the wrong amount.
    * Before the opening date only the snapshots speak. The difference is a trade at that day's snapshot price, a full
      exit one at the previous snapshot's price (the day itself no longer has one): ``source='snapshot'``,
      ``estimated``, no fee.
    * ``kind='split'``: a split in the ledger, or a quantity whose change is matched by the inverse move of the cost
      price (``COST_TOLERANCE``) and of the price (``PRICE_TOLERANCE``). ``ratio`` is new shares per old share. The price
      of one of the two snapshots may be the session's before or after (the snapshot was made too early or too late):
      where it does not show the move, the next snapshot's or the one's before may.
    * A listing that disappears on the day another one with the same name, currency, quantity and average cost appears
      was respelled: no change at all. (Without a recorded cost the prices must be close.)
    * ``kind='correction'``: an entry the ledger later reversed had reached a snapshot, and so did its removal. The two
      cancel out. They are not trades, but the snapshots' quantities and cash moved by them: whoever compares the values
      of two snapshots counts ``delta * price`` of a correction as money paid, exactly like a trade's. The price of a
      split taken back is 0.
    * ``kind='unmatched'``: everything else, with ``reason``. An event no snapshot ever showed has ``delta`` 0.
    * An event booked after the last snapshot, or not in it yet, has ``pending=True``: its ``date`` lies after the last
      snapshot, so no interval between snapshots contains it. An event that the account's first snapshot already
      contains has ``prev_date=None``.

    An account's first snapshot is its starting point: what it holds there is not a change.

The files are parsed once and kept until their size or modification time changes. Results are shared between callers:
do not modify them (the lists and the outer dictionaries are the caller's own).
"""
from __future__ import annotations

import csv
import json
import logging
import re
import threading
import time
from collections import OrderedDict
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from itertools import combinations
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple, TypeVar

from core.ledger import portfolio_directory, valid_date
from core.market import quotes
from core.market.calendar import SHANGHAI, SessionClock, snapshot_session
from core.market.instruments import InstrumentError, parse
from core.texts import Msg, msg, recognised, templates_of

logger = logging.getLogger(__name__)

ZERO, ONE = Decimal(0), Decimal(1)
CARRY = 10                               # snapshots an event is still looked for after its own day's
COST_TOLERANCE = Decimal('0.005')        # how closely a split divides the cost price
PRICE_TOLERANCE = Decimal('0.12')        # ... and the price, which also moved that day
MIN_SPLIT = Decimal('0.05')              # a smaller change of the quantity is never taken for a split
QUANTITY_TOLERANCE = Decimal('1e-9')     # snapshots hold quantities as floats
MAX_SUBSETS = 20000                      # combinations of events tried against one change
MAX_LATE = 3                             # forgotten events that may explain one change together,
LATE_KNOWN = 10                          # ... of the ones booked last (an old statement may bring hundreds),
LATE_BESIDE = 6                          # ... beside at most this many events of the usual kind
CASH_TOLERANCE = Decimal('0.01')         # how closely a snapshot's cash is the ledger's; the net in CNY has rounded parts:
NET_TOLERANCE = Decimal('0.05')
MAX_BOOKINGS = 100000                    # entries tried against the snapshots of one account that fit none

# How the engine words an estimate (portfolio_snapshot.calculate_snapshot: the price's reason, then the rate's): the time a
# price or a rate had at the report's cutoff, one taken from an earlier snapshot, a holding without a new price.
RATE_REASON = '汇率 '
SEEN_REASON, OLDER_REASON, UNTRADED_REASON = '行情时间', '沿用快照', '没有新的成交价'
_LISTING = re.compile(r'[A-Z]+:[^\s：]+')
#: The engine's whole sentences: they are stored in Chinese, and ``worded`` finds the text for an English page by them.
ENGINE_REASONS = (
    msg('{latest} 没有新的成交价（可能停牌或数据源未更新），按 {session} 的收盘价记入'), msg('收盘竞价后没有新的成交时间，按当日最后成交价记入'),
    msg('行情时间 {time}（北京时间）'), msg('沿用快照 {time}（北京时间）'), msg('持仓来自旧版持仓文件，尚未迁移到账本'),
    msg('汇率 {currency}/CNY：{reason}'), msg('汇率时间早于最近一个交易时段，按最后取得的汇率换算'))

EXIT_PRICE = msg('账本记账之前清仓：当日快照已没有该股价格，按前一次快照价估算，不含手续费')
DAY_PRICE = msg('账本记账之前的变化：按当日快照价估算，不含手续费')
OPENING_PRICE = msg('账本记账之前的变化：没有快照价格，按期初成本价估算，不含手续费')
SPLIT_GUESS = msg('数量、成本和价格按同一比例变化，按拆股或送转处理')
SPLIT_UNCLEAR = msg('数量和成本的变化像拆股，但价格没有相应变化，待核对')
NO_PRICE = msg('数量有变化，但前后快照都没有该股价格，待核对')
NO_EVENT = msg('快照数量变化了 {delta}，账本没有能对上的买卖记录，待核对')
OTHER_EVENTS = msg('快照数量变化了 {delta}，与账本这段时间的买卖记录对不上，待核对')
NEVER_SHOWN = msg('账本有这笔记录，之后的快照没有相应的数量变化，待核对')
OPENING_DIFFERS = msg('账本期初的数量与最后一次快照不同，待核对')
CORRECTED = msg('账本在 {day} 更正过这笔记录（原价格 {price}）：在那之前的快照，现金仍按更正前的金额')
UNREADABLE = msg('{what}这次没有读出来（磁盘读取失败），请稍后重试')


@lru_cache(maxsize=1)
def _engine_templates() -> Tuple[str, ...]:
    """What the engine words its reasons with: sentences of its own, and those of the judgement of quotes and rates."""
    constants = tuple(text.key for text in (*ENGINE_REASONS, *vars(quotes).values()) if isinstance(text, Msg))
    return constants + templates_of(quotes.assess, quotes.derive_fx_status, quotes.build_fx)


def worded(reason: str) -> str:
    """A reason for an estimate as a snapshot stores it, as the text it was made with (``core.texts.recognised``); one that
    is not known stays as it is. The price's reason comes first, then the rate's, which may hold a ``；`` of its own; in the
    summary the listing stands before it."""
    listing, _, rest = reason.partition('：')
    if rest and _LISTING.fullmatch(listing):
        return msg('{ticker}：{reason}', ticker=listing, reason=worded(rest))
    price, _, rate = reason.partition(f'；{RATE_REASON}')
    parts = [recognised(part, _engine_templates()) for part in ([price, RATE_REASON + rate] if rate else [reason])]
    return msg('；').join(parts) if rate else parts[0]


class RecordsUnreadable(RuntimeError):
    """The daily records exist, but the disk did not give them. Try again later; do not show them as missing."""


# -- what the readers return ---------------------------------------------------------------------

@dataclass(frozen=True)
class DayRow:
    date: str                        # the axis day: a weekend row stands on its Friday
    source_date: str                 # the real day of the record
    value: Decimal                   # net assets, CNY
    contributed: Decimal             # contributed capital, CNY
    stored_flow: Optional[Decimal]   # as written in the file; None when the file has none


@dataclass(frozen=True)
class History:
    rows: List[DayRow]
    moved: List[Dict[str, str]]                # [{'from': real day, 'to': its Friday}]
    last_row_generated_at: Optional[str]       # Shanghai time, from the last row's snapshot; None without one
    source: str = 'history.csv'                # or 'snapshots': there is no usable history.csv
    skipped: int = 0                           # lines of history.csv without a day or an amount


@dataclass(frozen=True)
class Holding:
    ticker: str
    name: str
    currency: str
    quantity: Decimal
    cost_price: Decimal
    price: Optional[Decimal]                   # None when the snapshot has no usable price
    fx_rate: Optional[Decimal]                 # CNY per unit of ``currency``
    market_value_cny: Decimal
    estimated_reason: Optional[str] = None     # why the day's price or rate is an estimate; None also when not recorded

    @property
    def price_estimated(self) -> bool:
        """The price is not known to be that session's close (an earlier one was carried, or it was observed at another
        time): it need not lie in the day's range."""
        return self.estimated_reason is not None and not self.estimated_reason.startswith(RATE_REASON)

    @property
    def estimates(self) -> Tuple[str, ...]:
        """What kind of estimate the day is, without the times and codes of ``estimated_reason``: ``'seen'`` (the price at
        the time the report was confirmed, not checked against the close), ``'carried'`` (an earlier price, nothing newer),
        ``'price'`` (another reason about the price) and ``'rate'``. ``()`` when it is none."""
        found: Dict[str, None] = {}
        for part in (self.estimated_reason or '').split('；'):
            if part.startswith(RATE_REASON):
                return (*found, 'rate')              # the engine puts it last, and its own text may hold a ；
            if part:
                found['seen' if part.startswith(SEEN_REASON) else
                      'carried' if part.startswith(OLDER_REASON) or UNTRADED_REASON in part else 'price'] = None
        return tuple(found)


@dataclass(frozen=True)
class AccountDay:
    total_value: Decimal
    cost_basis: Decimal
    fund: Decimal
    cash_cny: Decimal                                  # all currencies, borrowed cash negative
    cash_balances: Dict[str, Decimal]
    cash_values_cny: Optional[Dict[str, Decimal]]      # None when not recorded by currency
    positions: Dict[str, Holding]                      # by listing
    by_currency: bool = True                           # False: only the net cash is known, ``cash_balances`` is that


@dataclass(frozen=True)
class Snapshot:
    date: str
    generated_at: Optional[str]
    fx: Dict[str, Decimal]
    estimated: Optional[bool]                          # None: the snapshot does not say
    reasons: Tuple[str, ...]
    accounts: Dict[str, AccountDay]
    total_value: Optional[Decimal] = None              # the summary's own totals
    total_cost: Optional[Decimal] = None
    stored_flow: Optional[Decimal] = None


@dataclass(frozen=True)
class Change:
    date: str                        # the snapshot that shows it (after the last one when ``pending``)
    prev_date: Optional[str]         # the snapshot before; None when there is none
    account: str
    identity: str
    ticker: str
    name: str
    currency: str
    delta: Decimal                   # signed number of shares
    price: Optional[Decimal]         # native; None only for ``unmatched``
    fx: Optional[Decimal]            # CNY per unit on ``date``
    fee: Decimal                     # native
    source: str                      # 'ledger' | 'snapshot'
    event_id: Optional[str]
    kind: str                        # 'trade' | 'split' | 'unmatched' | 'correction'
    ratio: Optional[Decimal]         # splits: new shares per old share
    estimated: bool
    reason: Optional[str]
    session: Optional[str] = None    # the exchange's own day whose bar holds ``price``
    pending: bool = False
    corrected_on: Optional[str] = None   # a trade first booked with another price or fee: the day that was put right
    unsure_until: Optional[str] = None   # the last snapshot that may not contain it yet, where nothing in them tells

    def unsure_in(self, first: str, last: str) -> bool:
        """Whether that matters between these two snapshots: one of them may or may not have it, or its rate is a guess."""
        if self.unsure_until is None:
            return False
        # The snapshot before may have it already where only New York's hours speak against it.
        since = self.prev_date if self.prev_date and self.session and self.session <= self.prev_date else self.date
        return since <= last and self.unsure_until >= first and (
            since <= first or self.unsure_until >= last or self.currency != 'CNY')


class Snapshots(Dict[str, Snapshot]):
    """``{source_date: Snapshot}``, oldest first, and the days that are not in it although they have a file."""

    def __init__(self, found: Mapping[str, Snapshot] = (), unread: Iterable[str] = (), damaged: Iterable[str] = ()):
        super().__init__(found)
        self.unread = tuple(unread)      # the disk failed just now: these days may be there on the next call
        self.damaged = tuple(damaged)    # the file is not a snapshot


# -- files -----------------------------------------------------------------------------------------

_READERS = 8                         # files read at a time: they may lie on a network disk
_KEPT = 4                            # portfolio directories whose parsed files are kept
_AGAIN = 0.05                        # seconds before a failed read is tried once more
_lock = threading.Lock()
_first_read = threading.Lock()         # one request reads the files, the others wait for its result
_files: 'OrderedDict[str, dict]' = OrderedDict()       # directory -> {file name: (signature, Snapshot or None)}
_views: 'OrderedDict[str, tuple]' = OrderedDict()      # directory -> (signature of all files, Snapshots)
_histories: 'OrderedDict[str, tuple]' = OrderedDict()  # directory -> (signature, History)


def _directory(directory) -> Path:
    return Path(directory) if directory is not None else portfolio_directory()


_MISSING = (FileNotFoundError, NotADirectoryError)
_Read = TypeVar('_Read')


def _from_disk(read: Callable[[], _Read]) -> _Read:
    """``read()``, and once more after a disk error. A file that does not exist is no disk error."""
    try:
        return read()
    except _MISSING:
        raise
    except OSError:
        time.sleep(_AGAIN)
        return read()


def _unreadable(what: str, exc: OSError) -> RecordsUnreadable:
    logger.warning('%s could not be read: %s', what, type(exc).__name__)
    return RecordsUnreadable(UNREADABLE.format(what=what))


def _signature(path: Path) -> Optional[Tuple[int, int, int]]:
    """``None`` for a file that does not exist; a disk error is raised."""
    try:
        status = _from_disk(path.stat)
    except _MISSING:
        return None
    return status.st_mtime_ns, status.st_size, status.st_ino      # writers replace the file: a new inode


def _keep(cache: OrderedDict, key: str, value) -> None:
    """Store under the lock, forgetting the directories used longest ago."""
    cache[key] = value
    cache.move_to_end(key)
    while len(cache) > _KEPT:
        cache.popitem(last=False)


def _day(text) -> Optional[str]:
    try:
        return valid_date(text.strip() if isinstance(text, str) else text)
    except ValueError:               # LedgerError is one
        return None


def _number(value) -> Optional[Decimal]:
    """A finite ``Decimal`` from a file's text or parsed JSON number; ``None`` for anything else."""
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = value if isinstance(value, Decimal) else Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        return None
    return number if number.is_finite() else None


# -- history.csv -----------------------------------------------------------------------------------

def load_history(directory=None) -> History:
    """The portfolio's daily rows, oldest first (see the module docstring). Raises ``RecordsUnreadable``."""
    root = _directory(directory)
    path, key = root / 'history.csv', str(root.absolute())
    snapshots = _snapshot_files(root)
    try:
        signature = (_signature(path), snapshots)
        with _lock:
            cached = _histories.get(key)
            if cached is not None and cached[0] == signature:
                return _own(cached[1])
        rows, skipped = _csv_rows(path) if signature[0] is not None else ({}, 0)
    except OSError as exc:
        raise _unreadable(msg('每日记录 history.csv '), exc) from exc
    source, whole = 'history.csv', True
    if not rows:
        found = load_snapshots(root)
        if found.unread:                   # a history with a hole nobody would see
            raise RecordsUnreadable(UNREADABLE.format(what=msg('{unread} 等快照', unread=found.unread[0]) if len(found.unread) > 1 else msg('{unread} 的快照', unread=found.unread[0])))
        source, rows = 'snapshots', {
            day: (snapshot.total_value, snapshot.total_cost, snapshot.stored_flow) for day, snapshot in found.items()
            if snapshot.total_value is not None and snapshot.total_cost is not None}
    history = replace(on_the_axis(rows), source=source, skipped=skipped)
    if history.rows:
        try:
            last = _snapshot(root, f'{history.rows[-1].source_date}.json')
        except OSError:
            last, whole = None, False
        history = replace(history, last_row_generated_at=last.generated_at if last is not None else None)
    if whole:
        with _lock:
            _keep(_histories, key, (signature, history))
    return _own(history)


def _own(history: History) -> History:
    return replace(history, rows=list(history.rows), moved=[dict(entry) for entry in history.moved])


def _cells(line: str) -> List[str]:
    """One line on its own, so that a stray quote or a damaged line costs that line only."""
    try:
        return next(csv.reader([line]), [])
    except csv.Error:
        return []


def _csv_rows(path: Path) -> Tuple[Dict[str, tuple], int]:
    """``{day: (value, contributed, stored flow or None)}``, the last row of a day winning, and how many lines had no day
    or no amount."""
    lines = _from_disk(path.read_bytes).decode('utf-8-sig', errors='replace').splitlines()
    header = [name.strip() for name in _cells(lines[0])] if lines else []
    at = {name: header.index(name) if name in header else position
          for position, name in enumerate(('date', 'total_value', 'total_cost'))}
    flow = header.index('capital_change') if 'capital_change' in header else None
    rows: Dict[str, tuple] = {}
    skipped = 0
    for line in lines[1:]:
        if not line.strip():
            continue
        cells = dict(enumerate(_cells(line)))
        day = _day(cells.get(at['date']))
        value, contributed = _number(cells.get(at['total_value'])), _number(cells.get(at['total_cost']))
        if day is None or value is None or contributed is None:
            skipped += 1
            continue
        rows[day] = (value, contributed, _number(cells.get(flow)))
    if skipped:
        logger.warning('history.csv: %d lines without a day or an amount were left out', skipped)
    return rows, skipped


def on_the_axis(rows: Mapping[str, tuple]) -> History:
    """``{source_date: (value, contributed, stored_flow)}`` as rows of a history: a weekend's row stands on its Friday."""
    placed: Dict[str, DayRow] = {}
    moved = []
    for source in sorted(rows):
        value, contributed, flow = rows[source]
        real = date.fromisoformat(source)
        friday = real - timedelta(days=max(real.weekday() - 4, 0))
        axis = friday.isoformat()
        replaced = placed.get(axis)
        if replaced is not None:
            # One row now covers both days, so both days' stored flows belong to it.
            flow = None if flow is None or replaced.stored_flow is None else flow + replaced.stored_flow
            moved = [entry for entry in moved if entry['to'] != axis]
        if friday != real:
            moved.append({'from': source, 'to': axis})
        placed[axis] = DayRow(axis, source, value, contributed, flow)
    return History([placed[day] for day in sorted(placed)], moved, None)


# -- snapshots -------------------------------------------------------------------------------------

def load_snapshots(directory=None) -> Snapshots:
    """Every readable daily snapshot by its real day, oldest first (see the module docstring). Raises
    ``RecordsUnreadable`` when not even their list can be read."""
    root = _directory(directory)
    key, files = str(root.absolute()), _snapshot_files(root)
    signature = tuple(sorted(files.items()))

    def own(found: Snapshots) -> Snapshots:
        return Snapshots(found, found.unread, found.damaged)

    def kept() -> Optional[Snapshots]:
        with _lock:
            cached = _views.get(key)
            return own(cached[1]) if cached is not None and cached[0] == signature else None

    unread: List[str] = []

    def read(name: str) -> Optional[Snapshot]:
        try:
            return _snapshot(root, name)
        except OSError as exc:
            logger.warning('snapshot %s could not be read: %s', name, type(exc).__name__)
            unread.append(Path(name).stem)
            return None
    ready = kept()
    if ready is not None:
        return ready
    with _first_read:
        ready = kept()
        if ready is not None:
            return ready
        with ThreadPoolExecutor(max_workers=_READERS, thread_name_prefix='snapshots') as pool:
            parsed = {Path(name).stem: snapshot for name, snapshot in zip(sorted(files), pool.map(read, sorted(files)))}
        found = Snapshots(_one_spelling({day: snapshot for day, snapshot in parsed.items() if snapshot is not None}), sorted(unread),
                          [day for day, snapshot in parsed.items() if snapshot is None and day not in unread])
        with _lock:
            known = _files.get(key)
            if known is not None:
                for name in set(known) - set(files):
                    del known[name]
            if not unread:
                _keep(_views, key, (signature, found))
        return own(found)


def snapshots_signature(directory=None) -> tuple:
    """Changes whenever a snapshot is written, replaced or removed: a key for what is computed from them."""
    return tuple(sorted(_snapshot_files(_directory(directory)).items()))


def _snapshot_files(root: Path) -> Dict[str, Tuple[int, int, int]]:
    """``{file name: signature}`` of the dated files in ``snapshots/``. Raises ``RecordsUnreadable``."""
    found = {}
    try:
        for path in _from_disk(lambda: list((root / 'snapshots').iterdir())):
            if path.suffix == '.json' and _day(path.stem) is not None:
                signature = _signature(path)
                if signature is not None:
                    found[path.name] = signature
    except _MISSING:
        return {}
    except OSError as exc:
        raise _unreadable(msg('快照目录 snapshots '), exc) from exc
    return found


def _snapshot(root: Path, name: str) -> Optional[Snapshot]:
    """One parsed file; ``None`` when it does not exist or is not a snapshot. A disk error is raised, and not kept."""
    path, key = root / 'snapshots' / name, str(root.absolute())
    signature = _signature(path)
    if signature is None:
        return None
    with _lock:
        cached = _files.get(key, {}).get(name)
    if cached is not None and cached[0] == signature:
        return cached[1]
    data = _from_disk(path.read_bytes)
    try:
        content = json.loads(data.decode('utf-8'), parse_float=Decimal, parse_int=Decimal)
        snapshot = _parsed(path.stem, content)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        logger.warning('%s is not a snapshot: %s', name, type(exc).__name__)
        snapshot = None
    with _lock:
        known = _files.get(key)
        if known is None:
            _keep(_files, key, {})
            known = _files[key]
        else:
            _files.move_to_end(key)
        known[name] = (signature, snapshot)
    return snapshot


def _required(value) -> Decimal:
    number = _number(value)
    if number is None:
        raise ValueError('a figure of the snapshot is missing')
    return number


def _parsed(day: str, content: Mapping) -> Snapshot:
    summary = content.get('summary') or {}
    rates = {str(currency): number for currency, number in
             ((currency, _number(rate)) for currency, rate in (content.get('fx_rates') or {}).items())
             if number is not None and number > 0}
    rates['CNY'] = ONE
    marked = summary.get('estimated')
    return Snapshot(
        date=day, generated_at=_shanghai(content.get('generated_at')), fx=rates,
        estimated=marked if isinstance(marked, bool) else None,
        reasons=tuple(str(reason) for reason in summary.get('estimated_reasons') or []),
        accounts={str(name): _account(group, rates) for name, group in content['groups'].items()},
        total_value=_number(summary.get('total_value')), total_cost=_number(summary.get('total_cost')),
        stored_flow=_number(summary.get('capital_change')))


def _account(group: Mapping, rates: Mapping[str, Decimal]) -> AccountDay:
    positions: Dict[str, Holding] = {}
    for raw in group.get('positions') or []:
        quantity = _required(raw.get('quantity'))
        if quantity == 0:
            continue
        ticker = str(raw['ticker']).strip()
        currency = raw.get('currency') or _currency(ticker)
        price = _number(raw.get('current_price'))
        holding = Holding(
            ticker=ticker, name=str(raw.get('name') or ticker), currency=currency, quantity=quantity,
            cost_price=_number(raw.get('cost_price')) or ZERO, price=price if price is not None and price > 0 else None,
            fx_rate=_number(raw.get('fx_rate')) or rates.get(currency), market_value_cny=_required(raw.get('market_value_cny')),
            estimated_reason=str(raw['estimated_reason']) if raw.get('estimated_reason') else None)
        key = identity_of(ticker)
        positions[key] = _joined(positions[key], holding) if key in positions else holding
    fund, total = _number(group.get('fund')) or ZERO, _required(group.get('total_value'))
    cash = _number(group.get('cash'))
    if cash is None:
        cash = total - fund - sum((holding.market_value_cny for holding in positions.values()), ZERO)
    values = group.get('cash_values_cny')
    balances = group.get('cash_balances')
    return AccountDay(
        total_value=total, cost_basis=_required(group.get('cost_basis')), fund=fund, cash_cny=cash,
        cash_balances=_amounts(balances) if isinstance(balances, dict) else {'CNY': cash},
        cash_values_cny=_amounts(values) if isinstance(values, dict) else None, positions=positions,
        by_currency=isinstance(balances, dict) or isinstance(values, dict))


def _amounts(values: Mapping) -> Dict[str, Decimal]:
    return {str(currency): _required(value) for currency, value in values.items()}


def _joined(first: Holding, second: Holding) -> Holding:
    """One listing held under two spellings in one account: one holding, under the larger one's."""
    larger = first if first.quantity >= second.quantity else second
    quantity = first.quantity + second.quantity
    cost = (first.quantity * first.cost_price + second.quantity * second.cost_price) / quantity
    return replace(larger, quantity=quantity, cost_price=cost, market_value_cny=first.market_value_cny + second.market_value_cny,
                   estimated_reason=larger.estimated_reason or first.estimated_reason or second.estimated_reason)


def _shanghai(text) -> Optional[str]:
    """The snapshot's time in Shanghai; an older one without an offset is this machine's local time, as the engine
    reads it (``portfolio_snapshot.generated_moment``)."""
    try:
        moment = datetime.fromisoformat(text)
    except (TypeError, ValueError):
        return None
    return moment.astimezone(SHANGHAI).isoformat(timespec='seconds')


def identity_of(ticker: str) -> str:
    """The key of a listing in ``AccountDay.positions`` and ``Change.identity``."""
    from core.market.search import identity_key      # imported here: search reads the desk store
    return identity_key(ticker) or ticker


def _currency(ticker: str) -> str:
    try:
        return parse(ticker).currency
    except InstrumentError:
        return 'CNY'


# -- respelled listings ----------------------------------------------------------------------------

def _named(holding: Holding) -> Optional[str]:
    """The holding's name to compare, or ``None`` when it only repeats the code."""
    name = ''.join(holding.name.split()).casefold()
    ticker = holding.ticker.casefold()
    return None if not name or name in (ticker, ticker.partition(':')[2]) else name


def _same_lot(old: Holding, new: Holding) -> bool:
    """A respelling keeps the average cost, a switch into another fund of the same name does not. Without a recorded cost
    the prices must be close."""
    if old.cost_price > 0 and new.cost_price > 0:
        return abs(old.cost_price / new.cost_price - 1) <= COST_TOLERANCE
    return old.price is not None and new.price is not None and abs(old.price / new.price - 1) <= PRICE_TOLERANCE


def _respelled(before: Mapping[str, Holding], after: Mapping[str, Holding]) -> Dict[str, str]:
    """``{old listing: new listing}`` for what was only respelled between two snapshots of one account."""
    gone = [key for key in before if key not in after]
    new = [key for key in after if key not in before]
    found = {}
    for key in gone:
        old, name = before[key], _named(before[key])
        same = [other for other in new if name is not None and _named(after[other]) == name
                and after[other].currency == old.currency and _equal(after[other].quantity, old.quantity)
                and _same_lot(old, after[other])]
        if len(same) == 1 and same[0] not in found.values():
            found[key] = same[0]
    return found


def _under(names: Mapping[str, str], positions: Dict[str, Holding]) -> Dict[str, Holding]:
    """``positions`` with every listing under its newest key."""
    if not any(key in names for key in positions):
        return positions
    out: Dict[str, Holding] = {}
    for key, holding in positions.items():
        key = names.get(key, key)
        out[key] = _joined(out[key], holding) if key in out else holding
    return out


def _one_spelling(snapshots: Mapping[str, Snapshot]) -> Dict[str, Snapshot]:
    """The snapshots with every respelled listing under its newest key on all earlier days too."""
    renamed: Dict[str, Dict[str, str]] = {}                 # account -> {old listing: new listing}
    wrong: Dict[str, Tuple[str, Holding]] = {}              # old listing -> (new listing, a holding under the old one)
    later: Dict[str, Dict[str, Holding]] = {}
    for day in sorted(snapshots, reverse=True):
        for name, account in snapshots[day].accounts.items():
            names = renamed.setdefault(name, {})
            if name in later:
                for old, new in _respelled({key: held for key, held in account.positions.items() if key not in names},
                                           later[name]).items():
                    names[old] = new
                    wrong.setdefault(old, (new, account.positions[old]))
            later[name] = _under(names, account.positions)
    # Another account may have sold the listing before its spelling was put right: it never shows the new one.
    for name, names in renamed.items():
        for old, (new, known) in wrong.items():
            if old in names or new in names or old in names.values():
                continue
            days = [snapshot.accounts[name].positions for snapshot in snapshots.values()
                    if name in snapshot.accounts and old in snapshot.accounts[name].positions]
            if days and all(_named(held[old]) == _named(known) and held[old].currency == known.currency and new not in held
                            for held in days):
                names[old] = new
    out = {}
    for day in sorted(snapshots):
        snapshot = snapshots[day]
        accounts = {name: account if (held := _under(renamed[name], account.positions)) is account.positions
                    else replace(account, positions=held) for name, account in snapshot.accounts.items()}
        out[day] = snapshot if accounts == snapshot.accounts else replace(snapshot, accounts=accounts)
    return out


# -- quantity changes ------------------------------------------------------------------------------

@dataclass(frozen=True)
class _Move:
    """One event of the ledger that changes a quantity. ``void`` marks a reversed event, and its removal."""
    order: Tuple[str, int]
    day: str
    kind: str                        # 'buy' | 'sell' | 'split'
    size: Decimal                    # signed shares, or the split's ratio
    price: Optional[Decimal]
    fee: Decimal
    event_id: Optional[str]
    ticker: str
    name: Optional[str]
    currency: str
    void: bool = False
    undoes: Optional[str] = None     # the removal: the reversed event's id

    def after(self, quantity: Decimal) -> Decimal:
        return quantity * self.size if self.kind == 'split' else quantity + self.size

    def undone(self, day: Optional[str] = None, order: Optional[Tuple[str, int]] = None) -> '_Move':
        """Its removal, booked as ``order`` on ``day``."""
        return replace(self, order=order or self.order, day=day or self.day, size=ONE / self.size if self.kind == 'split' else -self.size,
                       fee=-self.fee, void=True, undoes=self.event_id)


@dataclass(frozen=True)
class _Booking:
    """One entry of the ledger as one account has it, or the removal of one (``undoes``: the reversed event's id)."""
    day: str
    order: tuple                     # the place it counts at (``ledger.day_order``)
    event_id: Optional[str]
    cash: Mapping[str, Decimal]      # by currency
    key: Optional[str] = None        # the listing it changes, by
    move: Optional[_Move] = None
    undoes: Optional[str] = None
    corrects: Optional[str] = None   # the reversed event it was booked for


_Shown = Dict[str, Dict[Optional[str], _Booking]]          # listing -> the trades and splits that count, by event id


@dataclass
class _Account:
    """The ledger's side of one account."""
    opened: Optional[str] = None
    opening: Dict[str, dict] = field(default_factory=dict)
    cash: Dict[str, Decimal] = field(default_factory=dict)           # at the opening
    moves: Dict[str, List[_Move]] = field(default_factory=dict)      # by listing
    bookings: List[_Booking] = field(default_factory=list)           # all of them, as they were booked
    entries: Dict[Optional[str], _Booking] = field(default_factory=dict)       # the trades and splits, by event id

    def quantity(self, key: str, entries: Iterable[_Booking]) -> Decimal:
        quantity = self.opening[key]['quantity'] if key in self.opening else ZERO
        for entry in sorted(entries, key=lambda entry: entry.order):
            quantity = entry.move.after(quantity)
        return quantity


def _equal(left: Decimal, right: Decimal) -> bool:
    return abs(left - right) <= max(abs(left), abs(right), ONE) * QUANTITY_TOLERANCE


def quantity_changes(snapshots: Mapping[str, Snapshot], events: Optional[Sequence[Mapping]],
                     account: Optional[str] = None) -> List[Change]:
    """What changed the number of shares held, oldest first (see the module docstring)."""
    days = [snapshot for _, snapshot in sorted(_one_spelling(snapshots).items())]
    spelled: Dict[str, Dict[str, str]] = {}
    for snapshot in days:
        for name, held in snapshot.accounts.items():
            for key, holding in held.positions.items():
                written = identity_of(holding.ticker)
                if written != key:
                    spelled.setdefault(name, {})[written] = key
    books = _books(events or [], spelled)
    names = list(dict.fromkeys([name for snapshot in days for name in snapshot.accounts] + list(books)))
    clock = SessionClock()
    sessions: Dict[Tuple[str, str], Optional[str]] = {}
    found: List[Tuple[tuple, Change]] = []        # sorted by day, then as the ledger booked them
    for position, name in enumerate(names):
        if account is not None and name != account:
            continue
        kept = [snapshot for snapshot in days if name in snapshot.accounts]
        book = books.get(name, _Account())
        listings = dict.fromkeys([key for snapshot in kept for key in snapshot.accounts[name].positions]
                                 + list(book.opening) + list(book.moves))

        def over(key: str, move: _Move, snapshot: Snapshot) -> bool:
            """The event's session had ended when the snapshot was due. New York's of the same day has not. A removal is
            dated on the day it was entered, so it counts at once."""
            session = None if move.undoes else _session_of(key, snapshot.date, clock, sessions)
            return session is None or move.day <= session
        shown, least = _shown(book, name, kept, over)
        if any(snapshot.date not in shown for snapshot in kept):
            shown, least = _one_by_one(book, name, kept, over, shown, least)
        for index, key in enumerate(listings):
            views, lowest = ({day: view[key] for day, view in part.items() if key in view} for part in (shown, least))
            found += [((change.date, change.session or change.date, position, order, index), change)
                      for order, change in _Walk(name, key, kept, book, views, lowest, over, clock, sessions).changes()]
    return [change for _, change in sorted(found, key=lambda entry: entry[0])]


_results: 'OrderedDict[str, Tuple[tuple, Snapshots, List[Change]]]' = OrderedDict()     # by directory, the last one
_working: Dict[tuple, Future] = {}                                                      # what somebody is working out now


def shared_changes(snapshots: Snapshots, events: Sequence[Mapping], ledger, directory=None) -> List[Change]:
    """``quantity_changes`` of all accounts, worked out once for everybody who asks about the same records: a page asks
    for a range and then for one day after another, the trade review for the same. Who asks while it is worked out waits
    for that result; nobody waits for other records or another directory. ``snapshots`` are ``load_snapshots``' own;
    ``events`` those of ``ledger`` (``read_confirmed``'s, or ``None``), all of them or the ones up to some day."""
    where = str(_directory(directory).absolute())
    # Of one ledger, as many events up to a day are the same events.
    key = (where, tuple((day, id(snapshot)) for day, snapshot in snapshots.items()),
           (ledger.revision, ledger.identity) if ledger is not None else None, len(events))
    with _lock:
        kept = _results.get(where)
        if kept is not None and kept[0] == key:
            return list(kept[2])
        found = _working.get(key)
        mine = found is None
        if mine:
            found = _working[key] = Future()
    if mine:
        try:
            found.set_result(quantity_changes(snapshots, events))
        except BaseException as exc:         # whoever waits gets it too; the next one tries again
            found.set_exception(exc)
        with _lock:
            del _working[key]
            if found.exception() is None and not snapshots.unread:
                _results[where] = (key, snapshots, found.result())      # the snapshots too: their ids stay theirs
                _results.move_to_end(where)
                while len(_results) > _KEPT:
                    _results.popitem(last=False)
    return list(found.result())


def _books(events: Sequence[Mapping], spelled: Mapping[str, Mapping[str, str]]) -> Dict[str, _Account]:
    removed = {event.get('target_id'): event for event in events if event.get('kind') == 'reverse'}
    books: Dict[str, _Account] = {}

    def listing(account: str, ticker: str) -> str:
        key = identity_of(ticker)
        return spelled.get(account, {}).get(key, key)

    booked_in: Dict[Optional[str], List[str]] = {}         # event id -> its accounts
    reversal_before = None                                 # 更正 books the right entry straight after the reversal
    for position, event in enumerate(events):
        kind, account = event.get('kind'), event.get('account')
        booked = event.get('_sequence', position)
        corrects = event.get('corrects') or reversal_before
        reversal_before = event.get('target_id') if kind == 'reverse' else None
        if kind == 'reverse':
            for name in booked_in.get(event.get('target_id'), ()):
                books[name].bookings.append(_Booking(event['date'], (event['date'], booked, booked), None, {}, undoes=event['target_id']))
        elif kind != 'opening' and isinstance(account, str):
            cash = _cash_of(event)
            booked_in[event.get('id')] = list(dict.fromkeys((*cash, account)))
            for name in booked_in[event.get('id')]:
                books.setdefault(name, _Account()).bookings.append(_Booking(
                    event['date'], (event['date'], event.get('place', booked), booked), event.get('id'), cash.get(name, {}),
                    corrects=corrects))
        if kind not in ('opening', 'buy', 'sell', 'split') or not isinstance(account, str):
            continue
        book = books.setdefault(account, _Account())
        reversal = removed.get(event.get('id'))
        if kind == 'opening':
            if reversal is not None:
                continue
            book.opened = event['date']
            book.cash = _amounts(event.get('cash_balances') or {})
            for raw in event.get('positions') or []:
                key = listing(account, raw['ticker'])
                quantity, cost = _required(raw['quantity']), _number(raw.get('cost_price')) or ZERO
                known = book.opening.get(key)
                if known is not None:
                    total = known['quantity'] + quantity
                    cost = (known['quantity'] * known['cost_price'] + quantity * cost) / total
                    quantity = total
                book.opening[key] = {'ticker': raw['ticker'], 'name': raw.get('name') or raw['ticker'],
                                     'quantity': quantity, 'cost_price': cost}
            continue
        ticker = event['ticker']
        size = _required(event['ratio'] if kind == 'split' else event['quantity'])
        move = _Move(
            order=(event['date'], event.get('_sequence', position)), day=event['date'], kind=kind,
            size=-size if kind == 'sell' else size, price=_number(event.get('price')), fee=_number(event.get('fee')) or ZERO,
            event_id=event.get('id'), ticker=ticker, name=event.get('name'),
            currency=event.get('currency') or _currency(ticker), void=reversal is not None)
        moves = book.moves.setdefault(listing(account, ticker), [])
        moves.append(move)
        book.bookings[-1] = book.entries[event.get('id')] = replace(book.bookings[-1], key=listing(account, ticker), move=move)
        if reversal is not None:
            moves.append(move.undone(reversal['date'], (reversal['date'], reversal.get('_sequence', position))))
    for book in books.values():
        for moves in book.moves.values():
            moves.sort(key=lambda move: move.order)
    return books


def _cash_of(event: Mapping) -> Dict[str, Dict[str, Decimal]]:
    """``{account: {currency: amount}}``: what an entry does to the cash, as ``ledger.replay`` books it."""
    kind, name, currency = event['kind'], event['account'], event.get('currency') or 'CNY'
    amount, fee = (_number(event.get(figure)) or ZERO for figure in ('amount', 'fee'))
    if kind in ('buy', 'sell'):
        paid = _required(event['quantity']) * (_number(event.get('price')) or ZERO)
        return {name: {event.get('currency') or _currency(event['ticker']): (paid if kind == 'sell' else -paid) - fee}}
    if kind in ('deposit', 'dividend', 'interest'):
        return {name: {currency: amount}}
    if kind in ('withdrawal', 'fee'):
        return {name: {currency: -amount}}
    if kind == 'transfer':
        return {name: {currency: -amount}, event['to_account']: {currency: amount}}
    if kind == 'fx':
        return {name: {currency: -amount, event['to_currency']: _number(event.get('received_amount')) or ZERO}}
    if kind in ('fund_buy', 'fund_sell'):
        return {name: {'CNY': (amount if kind == 'fund_sell' else -amount) - fee}}
    return {}


# -- what a snapshot was made from -----------------------------------------------------------------

class _View:
    """What an account held on a day by the first ``count`` of its bookings. A snapshot is made from the ledger as far as it
    was booked at that moment (``ledger.replay_as_of``), so it shows one of these."""

    def __init__(self, book: _Account, day: str, corrected: bool = False):
        self.book, self.day = book, day
        self.corrected = corrected                         # removals count whatever their date, see ``replay_as_of``
        self.count = 0
        self.ahead: List[_Booking] = []                    # booked, and dated after ``day``
        self.undone: set = set()
        self.on: Dict[Optional[str], _Booking] = {}        # what counts, by event id
        self.moves: _Shown = dict.fromkeys((*book.opening, *book.moves), {})       # ... of it by listing; a change makes a new one
        self.cash = dict(book.cash)
        self.held = {key: raw['quantity'] for key, raw in book.opening.items()}

    def copy(self) -> '_View':
        other = _View(self.book, self.day, self.corrected)
        other.count, other.ahead, other.undone, other.on = self.count, list(self.ahead), set(self.undone), dict(self.on)
        other.moves, other.cash, other.held = dict(self.moves), dict(self.cash), dict(self.held)
        return other

    def move_to(self, day: str) -> None:
        self.day = day
        due = [entry for entry in self.ahead if entry.day <= day]
        if due:
            self.ahead = [entry for entry in self.ahead if entry.day > day]
            for entry in due:
                self._enter(entry)

    def book_next(self) -> bool:
        """Whether that can have changed anything on ``day``."""
        entry = self.book.bookings[self.count]
        self.count += 1
        if entry.day <= self.day or entry.undoes and self.corrected:
            self._enter(entry)
            return True
        self.ahead.append(entry)
        return False

    def _enter(self, entry: _Booking) -> None:
        sign = 1
        if entry.undoes:
            self.undone.add(entry.undoes)
            entry, sign = self.on.pop(entry.undoes, None), -1
            if entry is None:
                return
        elif entry.event_id in self.undone:
            return
        else:
            self.on[entry.event_id] = entry
        for currency, amount in entry.cash.items():
            self.cash[currency] = self.cash.get(currency, ZERO) + sign * amount
        key = entry.key
        if key is not None:
            moves = dict(self.moves.get(key, {}))
            if sign > 0:
                moves[entry.event_id] = entry
            else:
                del moves[entry.event_id]
            self.moves[key] = moves
            split = any(move.kind == 'split' for move in self.book.moves[key])
            self.held[key] = (self.book.quantity(key, moves.values()) if split else
                              self.held.get(key, ZERO) + sign * entry.move.size)

    def fits(self, snapshot: Snapshot, account: str, cash: bool = True) -> bool:
        """The snapshot has these quantities, all of them, and this ``cash``."""
        held = snapshot.accounts[account]
        if not cash:
            pass
        elif held.by_currency:
            if any(abs(self.cash.get(currency, ZERO) - held.cash_balances.get(currency, ZERO)) > CASH_TOLERANCE
                   for currency in {*self.cash, *held.cash_balances}):
                return False
        else:
            rates = [(amount, snapshot.fx.get(currency)) for currency, amount in self.cash.items() if amount]
            if any(rate is None for _, rate in rates) or abs(
                    sum((amount * rate for amount, rate in rates), ZERO) - held.cash_cny) > NET_TOLERANCE:
                return False
        return all(_equal(self.held.get(key, ZERO), held.positions[key].quantity if key in held.positions else ZERO)
                   for key in {*self.held, *held.positions}) and self.possible()

    def possible(self) -> bool:
        """A wrong entry and the one in its place are never shown together: that is what ``corrected`` is for."""
        removed = {entry.undoes for entry in self.ahead if entry.undoes}
        return not removed or not any(entry.corrects in removed and entry.corrects in self.on for entry in self.on.values())


def _shown(book: _Account, account: str, days: Sequence[Snapshot], over: Callable[[str, _Move, Snapshot], bool],
           alone: Optional[str] = None, known: Mapping[str, _Shown] = {}) -> Tuple[Dict[str, _Shown], Dict[str, _Shown]]:
    """``({day: what its snapshot shows of the ledger}, {day: the least it shows})``. The first has every snapshot whose cash
    and quantities are, all of them, the ledger's after one of its bookings. Where the cash is not the ledger's the
    quantities alone tell: an entry is taken to be there as soon as it can be, and the second has what must be. The
    others are left out: made from something else, or changed since. ``alone``: by the quantity of this listing only,
    with what is ``known`` of some days."""
    found: Dict[str, _Shown] = {}
    least: Dict[str, _Shown] = {}
    if book.opened is None:
        return found, least
    every, latest = len(book.bookings), ['']
    for entry in book.bookings:
        latest.append(max(latest[-1], entry.day))          # nothing is booked before the day of what is booked already
    ahead = ['9'] * (every + 1)                            # the first day of what is still to be booked
    for position in range(every - 1, -1, -1):
        ahead[position] = min(ahead[position + 1], book.bookings[position].day)
    now = low = _View(book, book.opened)
    left = {True: MAX_BOOKINGS, False: MAX_BOOKINGS}
    missed = {True: 0, False: 0}                           # snapshots in a row that fitted nowhere

    def fits(view: _View, snapshot: Snapshot, cash: bool) -> bool:
        if alone is None:
            return view.fits(snapshot, account, cash)
        if snapshot.date in known:
            return view.moves.get(alone, {}).keys() == known[snapshot.date].get(alone, {}).keys()
        held = snapshot.accounts[account].positions.get(alone)
        return not cash and _equal(view.held.get(alone, ZERO), held.quantity if held is not None else ZERO) and view.possible()

    def search(snapshot: Snapshot, since: _View, cash: bool, most: bool) -> Optional[_View]:
        """The first point from ``since`` on that fits, or the last one it can be."""
        if not most and fits(since, snapshot, cash):
            return since
        # Most often something was booked since. Or a wrong entry met the one in its place, dated before the removal; or
        # the snapshot is older than the one before it, which was made again.
        for corrected, first, last in ((False, since.count, every), (True, since.count, every),
                                       (False, 0, since.count), (True, 0, since.count)):
            if (corrected or not first) and missed[cash] & (missed[cash] - 1):
                continue                                   # all of it again: after 1, 2, 4, 8 ... in vain
            view, fitting, changed = since.copy() if first and not corrected else _View(book, snapshot.date, corrected), None, True
            while left[cash] > 0:
                if changed and view.count >= first and fits(view, snapshot, cash):
                    if fitting is None or cash or latest[view.count] <= snapshot.date and all(
                            over(entry.key, entry.move, snapshot) for entry in book.bookings[fitting.count:view.count] if entry.move):
                        fitting = view.copy() if most else view
                    if not most:
                        break
                if view.count == last or not corrected and ahead[view.count] > snapshot.date or (
                        fitting is not None and not cash and latest[view.count] > snapshot.date):
                    break
                changed = view.book_next() or view.count == first
                left[cash] -= changed
            if fitting is not None:
                return fitting
        return None

    for snapshot in days:
        if snapshot.date < book.opened:
            continue
        now.move_to(snapshot.date)
        # What cancels out is in the last snapshot too: only what it cannot contain is still to come.
        fitting = lowest = search(snapshot, now, True, snapshot is days[-1]) if alone is None or snapshot.date in known else None
        missed[True] = missed[True] + 1 if fitting is None else 0
        if fitting is None:
            fitting = search(snapshot, now, False, True)
            missed[False] = missed[False] + 1 if fitting is None else 0
            if fitting is None:
                continue
            low.move_to(snapshot.date)
            lowest = search(snapshot, low, False, False) or fitting
            least[snapshot.date] = dict(lowest.moves)
        found[snapshot.date] = dict(fitting.moves)
        now, low = _onward(now, fitting), _onward(low, lowest)
    return found, least


def _one_by_one(book: _Account, account: str, days: Sequence[Snapshot], over: Callable[[str, _Move, Snapshot], bool],
                shown: Mapping[str, _Shown], least: Mapping[str, _Shown]) -> Tuple[Dict[str, _Shown], Dict[str, _Shown]]:
    """``_shown`` with the days of which only some listings are the ledger's. A listing that is not has no entry there."""
    shown, least, whole = dict(shown), dict(least), shown
    for key, moves in book.moves.items():
        own = [entry for entry in book.bookings if entry.key == key or entry.undoes in book.entries and book.entries[entry.undoes].key == key]
        part = _Account(book.opened, {key: book.opening[key]} if key in book.opening else {}, {}, {key: moves}, own, book.entries)
        for into, found in zip((shown, least), _shown(part, account, days, over, key, whole)):
            for day, view in found.items():
                if day not in whole:
                    into.setdefault(day, {})[key] = view.get(key, {})
    return shown, least


def _onward(view: _View, fitting: _View) -> _View:
    """Where the next snapshot is looked for."""
    if not fitting.corrected:
        return fitting
    while view.count < fitting.count:
        view.book_next()
    return view


class _Walk:
    """One listing of one account through the snapshots, explained by the ledger where there is one: by what each snapshot
    was made from where that is known (``_shown``), else by the events that lead from one quantity to the next."""

    def __init__(self, account: str, key: str, days: Sequence[Snapshot], book: _Account, views: Mapping[str, Mapping],
                 least: Mapping[str, Mapping], over: Callable[[str, _Move, Snapshot], bool], clock: SessionClock,
                 sessions: Dict[Tuple[str, str], Optional[str]]):
        self.account, self.key, self.days, self.book, self.clock, self.sessions = account, key, days, book, clock, sessions
        self.over = over
        self.opened = book.opened
        self.opening = book.opening.get(key)
        self.waiting: List[Tuple[_Move, int]] = []     # events no snapshot has shown yet, and for how many of them
        self.overdue: List[Tuple[_Move, Snapshot, Optional[Snapshot]]] = []    # ... for ``CARRY`` of them, and since when
        self.shown: set = set()                        # reversed events a snapshot did show
        self.replaced: set = set()                     # reversed events whose corrected twin stands in for them
        self.out: List[Tuple[int, Change]] = []
        self.beside: Tuple[Optional[Snapshot], Optional[Snapshot]] = None, None     # before the interval at hand, and after it
        self.moves: List[_Move] = [move for move in book.moves.get(key, []) if self.opened is not None and move.day >= self.opened]
        self.removals = {move.undoes: move for move in self.moves if move.undoes}
        self.views, self.least = views, least
        self.booked_at: Dict[Tuple[Optional[str], int], int] = {}      # (event id, it came or went) -> its place in ``out``
        self.unsure: Dict[int, str] = {}               # that place -> the last snapshot that may not have it yet
        self.on: Dict[Optional[str], _Booking] = {}    # what the last snapshot shows, by event id
        self.stands_in, self.marks = self._stand_ins()
        self.stood: Dict[int, Dict[Optional[str], _Booking]] = {}      # ``_standing`` by the view it is of: most days share one

    def changes(self) -> List[Tuple[int, Change]]:
        moves = self.moves
        previous: Optional[Snapshot] = None
        for position, snapshot in enumerate(self.days):
            self.beside = (self.days[position - 2] if position > 1 else None,
                           self.days[position + 1] if position + 1 < len(self.days) else None)
            start = self._quantity(previous)
            target = self._quantity(snapshot)
            due = [move for move in moves if move.day <= snapshot.date and (previous is None or move.day > previous.date)]
            if self.opened is None or snapshot.date < self.opened:
                if previous is not None:
                    self._by_snapshot(previous, snapshot, start, target, self._held(snapshot))
            else:
                if previous is None or previous.date < self.opened:
                    opened = self.opening['quantity'] if self.opening else ZERO
                    if previous is not None:
                        self._by_snapshot(previous, snapshot, start, opened, self.opening)
                    start = opened
                    due = [move for move in moves if move.day <= snapshot.date]
                if snapshot.date in self.views:
                    self._by_view(previous, snapshot, start, target, due)
                else:
                    self._by_ledger(previous, snapshot, start, target, due)
            previous = snapshot
        self._after(previous, moves)
        # An older snapshot after one that was made again: the trade came, went and came back. It is one trade, the last time.
        last = {change.event_id: position for position, (_, change) in enumerate(self.out) if change.source == 'ledger'
                and change.kind in ('trade', 'split')}
        for position, (order, change) in enumerate(self.out):
            if change.kind in ('trade', 'split') and change.source == 'ledger' and last[change.event_id] != position:
                change = replace(change, kind='correction', price=ZERO if change.kind == 'split' else change.price)
            if position in self.unsure:
                change = replace(change, unsure_until=self.unsure[position])
            self.out[position] = order, change
        return self.out

    # -- by what the snapshots were made from

    def _stand_ins(self) -> Tuple[Dict[Optional[str], _Booking], Dict[Optional[str], Tuple[_Move, str]]]:
        """Where a wrong entry gave way to one of as many shares, the second stands for both from the first's day on: the
        price was wrong, the trade was not. ``({the wrong one: the second}, {the second: (the wrong one, the day it was put
        right)})``, the latter where the snapshots' cash had another price or fee."""
        stands_in, marks = {}, {}
        since: Dict[Optional[str], str] = {}               # the first day that shows it
        first: Dict[Optional[str], _Move] = {}             # an entry may be put right twice
        before: Mapping[Optional[str], _Booking] = {}
        booked = {move.event_id: self.book.entries[move.event_id] for move in self.moves if not move.void}
        mine = [entry for entry in self.book.entries.values() if entry.key == self.key]
        instead = {entry.corrects: entry for entry in mine if entry.corrects}
        splits = [entry.order for entry in mine if entry.move.kind == 'split']
        for day, view in (*self.views.items(), ('', booked)):
            if view is before:
                continue
            come = [entry for name, entry in view.items() if name not in before]
            for name, wrong in before.items():
                if name in view or not wrong.move.void:
                    continue
                new = instead.get(name)
                while new is not None and new not in come:
                    new = instead.get(new.event_id)        # put right again before a snapshot could show it
                if name not in instead:
                    new = next((entry for entry in come if not entry.corrects and entry.day == wrong.day
                                and (entry.move.kind, entry.move.size) == (wrong.move.kind, wrong.move.size)), None)
                if (new is None or (new.move.kind, new.move.size) != (wrong.move.kind, wrong.move.size) or new.day > since[name]
                        # The same number, and a split between the two dates: not the same shares.
                        or any(min(new.order, wrong.order) < split < max(new.order, wrong.order) for split in splits)):
                    continue
                come.remove(new)
                stands_in[name], since[new.event_id] = new, since[name]
                first[new.event_id] = first.get(name, wrong.move)
                if (first[new.event_id].price, first[new.event_id].fee) != (new.move.price, new.move.fee):
                    marks[new.event_id] = first[new.event_id], self.removals[name].day
            since.update((entry.event_id, day) for entry in come)
            before = view
        return stands_in, marks

    def _standing(self, view: Mapping[Optional[str], _Booking]) -> Dict[Optional[str], _Booking]:
        if id(view) in self.stood:
            return self.stood[id(view)]
        standing = self.stood[id(view)] = {}
        for entry in view.values():
            while entry.event_id in self.stands_in:
                entry = self.stands_in[entry.event_id]
            standing[entry.event_id] = entry
        return standing

    def _by_view(self, previous: Optional[Snapshot], snapshot: Snapshot, start: Decimal, target: Decimal,
                 due: Sequence[_Move]) -> None:
        """The changes are what this snapshot shows of the ledger and the one before did not, and the other way round."""
        view = self._standing(self.views[snapshot.date])
        if view is not self.on and view.keys() != self.on.keys() or not _equal(start, target):
            left = target - start - (self.book.quantity(self.key, view.values()) - self.book.quantity(self.key, self.on.values()))
            if not _equal(target, target - left):          # the snapshot before was not made from this ledger
                self._unknown(previous, snapshot, left, NO_EVENT)
            for entries, others, sign in ((self.on, view, -1), (view, self.on, 1)):
                quantity = self.book.quantity(self.key, ())
                for name, entry in sorted(entries.items(), key=lambda item: item[1].order):
                    following = entry.move.after(quantity)
                    if name not in others:
                        self.booked_at[name, sign] = len(self.out)
                        self._book(entry.move if sign > 0 else self.removals.get(name) or entry.move.undone(),
                                   sign * (following - quantity), snapshot, previous, self.marks.get(name) if sign > 0 else None)
                    quantity = following
        least = self._standing(self.least[snapshot.date]) if snapshot.date in self.least else view
        doubtful = [] if least is view else [(name, 1) for name in view if name not in least] + [(name, -1) for name in least if name not in view]
        for name, sign in doubtful:
            if (name, sign) in self.booked_at:
                self.unsure[self.booked_at[name, sign]] = snapshot.date
        if view is not self.on:
            self.on, self.shown = view, {name for name, entry in view.items() if entry.move.void}

        def settled(move: _Move) -> bool:
            """Shown, or removed before any snapshot could show it."""
            if move.undoes:
                return move.undoes not in view
            return move.event_id in view or move.event_id in self.stands_in or (
                move.void and self.removals[move.event_id].day <= snapshot.date)
        if self.overdue or self.waiting or due:
            self.overdue = [entry for entry in self.overdue if not settled(entry[0])]
            self._carry([move for move in self._candidates(due) if not settled(move)], snapshot, previous)

    # -- one interval

    def _candidates(self, due: Sequence[_Move]) -> List[_Move]:
        return sorted([move for move, _ in self.waiting] + list(due), key=lambda move: move.order)

    def _carry(self, moves: Sequence[_Move], snapshot: Snapshot, previous: Optional[Snapshot]) -> None:
        """What this snapshot does not show is looked for in the next ones."""
        tried = {id(move): count for move, count in self.waiting}
        self.waiting = []
        for move in moves:
            count = tried.get(id(move), -1) + 1
            if count < CARRY:
                self.waiting.append((move, count))
            elif not move.void:
                self.overdue.append((move, snapshot, previous))

    def _by_snapshot(self, previous: Snapshot, snapshot: Snapshot, start: Decimal, target: Decimal, now) -> None:
        """Before the ledger: the difference itself, at the day's price."""
        if _equal(start, target):
            return
        before, held = self._held(previous), self._held(snapshot)
        delta = target - start
        price, session = (held.price, snapshot) if held is not None and held.price is not None else (None, snapshot)
        cost = now.cost_price if isinstance(now, Holding) else now['cost_price'] if now else None
        split = self._split(before, target, cost, price)
        if split is not None:
            ratio, reason = split
            self._add(snapshot, previous, delta, price, kind='split' if reason is None else 'unmatched', ratio=ratio,
                      reason=reason or SPLIT_GUESS)
            return
        reason = DAY_PRICE
        if price is None and before is not None and before.price is not None:
            price, session, reason = before.price, previous, EXIT_PRICE if target == 0 else DAY_PRICE
        if price is None and cost:
            price, reason = cost, OPENING_PRICE
        if price is None:
            self._add(snapshot, previous, delta, None, kind='unmatched', reason=NO_PRICE)
        else:
            self._add(snapshot, previous, delta, price, reason=reason, priced=session)

    def _by_ledger(self, previous: Optional[Snapshot], snapshot: Snapshot, start: Decimal, target: Decimal,
                   due: Sequence[_Move]) -> None:
        """The snapshot's cash is not the ledger's: the events that lead from one quantity to the next."""
        candidates = self._candidates(due)
        usable = [move for move in candidates if self._possible(move, snapshot)]
        chosen = self._explain(snapshot, start, target, usable)
        if chosen is None and previous is not None:
            chosen, late = self._explain_late(snapshot, start, target, usable)
            candidates += late
        if chosen is None and previous is None:
            chosen = [move for move in candidates if not move.void]      # the first snapshot is the start, whatever it says
            candidates = chosen
        taken = {id(move) for move in chosen or []}
        quantity, self.on = start, dict(self.on)
        for move in chosen or []:
            following = move.after(quantity)
            self._book(move, following - quantity, snapshot, previous, self._first_booked(move, snapshot))
            quantity = following
            if move.undoes:
                self.on.pop(move.undoes, None)
            else:
                self.on[move.event_id] = self.book.entries[move.event_id]
            if move.void:
                (self.shown.discard if move.undoes else self.shown.add)(move.event_id)
        if chosen is None:
            self._unexplained(previous, snapshot, start, target, any(not move.void for move in candidates))
        self._carry([move for move in candidates if id(move) not in taken], snapshot, previous)

    def _possible(self, move: _Move, snapshot: Snapshot) -> bool:
        """Whether this snapshot can be the first one to show the event. An entry that was removed on an earlier day is in
        none, and neither is its removal. What was traded before a split that is shown already counts other shares than the
        snapshots do since: that is not guessed at."""
        place = self.book.entries[move.event_id].order
        if any(entry.order > place and 'split' in (entry.move.kind, move.kind) for entry in self.on.values()):
            return False
        if move.undoes:
            return move.undoes in self.shown
        return not move.void or self.removals[move.event_id].day >= snapshot.date

    def _explain_late(self, snapshot: Snapshot, start: Decimal, target: Decimal,
                      candidates: List[_Move]) -> Tuple[Optional[List[_Move]], List[_Move]]:
        """``(the events that explain the change, the overdue ones among them)`` with the help of as few overdue events as
        possible, the ones booked last first."""
        if len(candidates) > LATE_BESIDE:
            return None, []
        overdue = sorted((move for move, _, _ in self.overdue if self._possible(move, snapshot)), key=lambda move: -move.order[1])[:LATE_KNOWN]
        for count in range(1, min(len(overdue), MAX_LATE) + 1):
            for late in combinations(overdue, count):
                chosen = self._explain(snapshot, start, target, sorted([*candidates, *late], key=lambda move: move.order))
                if chosen is not None:
                    found = {id(move) for move in late}
                    self.overdue = [entry for entry in self.overdue if id(entry[0]) not in found]
                    return chosen, list(late)
        return None, []

    def _unexplained(self, previous: Snapshot, snapshot: Snapshot, start: Decimal, target: Decimal, events: bool) -> None:
        before, held = self._held(previous), self._held(snapshot)
        price = held.price if held is not None else None
        split = self._split(before, target, held.cost_price if held is not None else None, price)
        delta = target - start
        if split is not None and split[1] is None:
            self._add(snapshot, previous, delta, price, kind='split', ratio=split[0], reason=SPLIT_GUESS)
            return
        self._unknown(previous, snapshot, delta, OTHER_EVENTS if events else NO_EVENT)

    def _unknown(self, previous: Snapshot, snapshot: Snapshot, delta: Decimal, reason: str) -> None:
        before, held = self._held(previous), self._held(snapshot)
        price, priced = held.price if held is not None else None, snapshot
        if price is None and before is not None:
            price, priced = before.price, previous
        self._add(snapshot, previous, delta, price, kind='unmatched', reason=reason.format(delta=_signed(delta)), priced=priced)

    def _after(self, last: Optional[Snapshot], moves: Sequence[_Move]) -> None:
        """Events the last snapshot does not contain yet, and a ledger opened after it."""
        late = [move for move, _, _ in self.overdue]
        if last is None or last.date not in self.views or last.date in self.least:
            for move, snapshot, previous in self.overdue:
                self._never_shown(move, snapshot, previous)
            late = []                                      # else they were booked after it
        if self.opened is None:
            return
        fresh = [move for move in moves if last is None or last.date < self.opened or move.day > last.date]
        if last is not None and last.date < self.opened:
            start, opened = self._quantity(last), self.opening['quantity'] if self.opening else ZERO
            if not _equal(start, opened):
                before = self._held(last)
                self._add(None, last, opened - start, (before.price if before else None) or
                          (self.opening or {}).get('cost_price'), kind='unmatched', reason=OPENING_DIFFERS, day=self.opened)
        quantity = self._quantity(last) if last is not None and last.date >= self.opened else (
            self.opening['quantity'] if self.opening else ZERO)
        for move in sorted([move for move, _ in self.waiting] + late + fresh, key=lambda move: move.order):
            if move.void and not (move.undoes and move.undoes in self.shown):
                continue                               # a reversed entry no snapshot ever showed
            following = move.after(quantity)
            self._book(move, following - quantity, None, last)
            quantity = following

    # -- which events explain a change

    def _explain(self, snapshot: Snapshot, start: Decimal, target: Decimal, moves: Sequence[_Move]) -> Optional[List[_Move]]:
        """The events of ``moves`` that lead from ``start`` to ``target``, in order: as many as possible, leaving out the
        ones booked last first. Events of a session the snapshot cannot know yet are used only when the others do not
        explain it (a trade dated on Shanghai's day, a snapshot made again later), and so are reversed entries and their
        removals."""
        known = [move for move in moves if self.over(self.key, move, snapshot)]
        ids = {id(move) for move in known}
        for usable in ([known, list(moves)] if len(known) < len(moves) else [known]):
            standing = sorted([move for move in usable if not move.void], key=lambda move: (id(move) in ids, -move.order[1]))
            found = _subset(start, target, standing, [])
            if found is None and len(standing) < len(usable):
                found = _subset(start, target, standing, [move for move in usable if move.void], self.shown)
            if found is not None:
                return found
        # Too many events to try them all, and nothing changed: none of them is in this snapshot.
        return [] if _equal(start, target) else None

    def _first_booked(self, move: _Move, snapshot: Snapshot) -> Optional[Tuple[_Move, str]]:
        """``(the reversed entry, the day of its removal)`` when ``snapshot`` was made while ``move`` was still booked with
        another price or fee. The quantities do not show it, the snapshot's cash does."""
        if move.void or move.kind == 'split':
            return None
        for removal in self.moves:
            if not removal.undoes or removal.day <= snapshot.date or removal.order[1] > move.order[1]:
                continue
            if removal.undoes in self.shown or removal.undoes in self.replaced:
                continue
            wrong = next((entry for entry in self.moves if entry.event_id == removal.undoes and not entry.undoes), None)
            if (wrong is not None and wrong.day <= snapshot.date and wrong.kind == move.kind and wrong.size == move.size
                    and (wrong.price, wrong.fee) != (move.price, move.fee)):
                self.replaced.add(wrong.event_id)
                return wrong, removal.day
        return None

    def _split(self, before: Optional[Holding], target: Decimal, cost: Optional[Decimal],
               price: Optional[Decimal]) -> Optional[Tuple[Decimal, Optional[str]]]:
        """``(ratio, None)`` for a split between two snapshots, ``(ratio, reason)`` when only the cost says so."""
        if before is None or before.quantity <= 0 or target <= 0 or not cost or before.cost_price <= 0:
            return None
        ratio = target / before.quantity
        if abs(ratio - 1) < MIN_SPLIT or abs(before.cost_price / cost / ratio - 1) > COST_TOLERANCE:
            return None
        paid = price if price is not None else before.price
        if ratio > 1 and paid is not None:
            # Far below the old cost, a purchase lowers the average cost almost as much as free shares would.
            bought = (before.quantity * before.cost_price + (target - before.quantity) * paid) / target
            if abs(cost - bought) < abs(cost - before.cost_price / ratio):
                return None
        earlier, later = (self._held(snapshot) for snapshot in self.beside)
        # As it was priced, or with the neighbour's price where the snapshot was made before the new close or after the next.
        pairs = [(before.price, price)]
        if later is not None and _equal(later.quantity, target):
            pairs.append((before.price, later.price))
        if earlier is not None and _equal(earlier.quantity, before.quantity):
            pairs.append((earlier.price, price))
        if any(old is not None and new is not None and abs(old / new / ratio - 1) <= PRICE_TOLERANCE for old, new in pairs):
            return ratio, None
        return ratio, SPLIT_UNCLEAR

    # -- one change

    def _book(self, move: _Move, delta: Decimal, snapshot: Optional[Snapshot], previous: Optional[Snapshot],
              first: Optional[Tuple[_Move, str]] = None) -> None:
        kind = 'correction' if move.void else 'split' if move.kind == 'split' else 'trade'
        price = move.price
        reason = CORRECTED.format(day=first[1], price=format(first[0].price, 'f')) if first else None
        if move.kind == 'split':
            held = self._held(snapshot) or self._held(previous)
            price = ZERO if move.void else held.price if held is not None else None      # taken back: nobody paid for the shares
        day = None
        if snapshot is not None and previous is None:
            day = min(move.day, snapshot.date)
        self._add(snapshot, previous, delta, price, kind=kind, fee=move.fee, source='ledger', move=move, day=day,
                  ratio=move.size if move.kind == 'split' else None, reason=reason, corrected_on=first[1] if first else None)

    def _never_shown(self, move: _Move, snapshot: Snapshot, previous: Optional[Snapshot]) -> None:
        self._add(snapshot, previous, ZERO, move.price, kind='unmatched', fee=ZERO, source='ledger', move=move, reason=NEVER_SHOWN)

    def _add(self, snapshot: Optional[Snapshot], previous: Optional[Snapshot], delta: Decimal, price: Optional[Decimal], *,
             kind: str = 'trade', ratio: Optional[Decimal] = None, reason: Optional[str] = None, fee: Decimal = ZERO,
             source: str = 'snapshot', move: Optional[_Move] = None, priced: Optional[Snapshot] = None,
             day: Optional[str] = None, corrected_on: Optional[str] = None) -> None:
        held = self._held(snapshot) or self._held(previous)
        ticker = held.ticker if held is not None else move.ticker if move else self.opening['ticker']
        if identity_of(ticker) != self.key:            # an old, wrong spelling
            ticker = self.key
        name = held.name if held is not None else (move.name if move else self.opening['name']) or ticker
        currency = held.currency if held is not None else move.currency if move else _currency(ticker)
        pending = snapshot is None
        session = move.day if move is not None else self._session(ticker, priced or snapshot)
        if pending:
            first = (date.fromisoformat(previous.date) + timedelta(days=1)).isoformat() if previous is not None else ''
            shown = max(day or move.day, first)
        else:
            shown = day or snapshot.date
        fx = next((rate for rate in ((where.fx.get(currency) if where is not None else None) for where in (snapshot, previous))
                   if rate is not None), held.fx_rate if held is not None else None)
        self.out.append((move.order[1] if move is not None else 0, Change(
            date=shown, prev_date=previous.date if previous is not None else None, account=self.account, identity=self.key,
            ticker=ticker, name=name, currency=currency, delta=delta, price=price, fx=fx, fee=fee, source=source,
            event_id=move.event_id if move is not None else None, kind=kind, ratio=ratio, estimated=source == 'snapshot',
            reason=reason, session=session, pending=pending, corrected_on=corrected_on)))

    def _held(self, snapshot: Optional[Snapshot]) -> Optional[Holding]:
        return snapshot.accounts[self.account].positions.get(self.key) if snapshot is not None else None

    def _quantity(self, snapshot: Optional[Snapshot]) -> Decimal:
        held = self._held(snapshot)
        return held.quantity if held is not None else ZERO

    def _session(self, ticker: str, snapshot: Optional[Snapshot]) -> Optional[str]:
        return _session_of(ticker, snapshot.date, self.clock, self.sessions) if snapshot is not None else None


def _session_of(ticker: str, day: str, clock: SessionClock, sessions: Dict[Tuple[str, str], Optional[str]]) -> Optional[str]:
    """The exchange's day whose close the snapshot of ``day`` booked."""
    try:
        market = parse(ticker).market
    except InstrumentError:
        return None
    if (market, day) not in sessions:
        try:
            sessions[market, day] = snapshot_session(clock, market, day).isoformat()
        except RuntimeError:
            sessions[market, day] = None
    return sessions[market, day]


def _signed(value: Decimal) -> str:
    text = format(value.normalize(), 'f')
    return text if value < 0 else f'+{text}'


def _leads(start: Decimal, target: Decimal, moves: Sequence[_Move]) -> bool:
    """``moves``, in this order, lead from ``start`` to ``target`` and never below nothing. With a removal among them they
    may: it is dated on the day it was entered, and the sale it makes room for before that."""
    quantity, removal = start, any(move.undoes for move in moves)
    for move in moves:
        quantity = move.after(quantity)
        if quantity < 0 and not removal and not _equal(quantity, ZERO):
            return False
    return _equal(quantity, target)


def _subset(start: Decimal, target: Decimal, moves: Sequence[_Move], voids: Sequence[_Move],
            shown: Iterable[str] = ()) -> Optional[List[_Move]]:
    """The events leading from ``start`` to ``target`` with the fewest of ``moves`` left out, the first of them first, and
    the fewest ``voids`` taken in; ``None`` when there are none. A removal needs its reversed entry in ``shown``."""
    shown, tried = set(shown), 0
    for extra in range(1 if voids else 0, len(voids) + 1):
        for used in combinations(voids, extra):
            entered = shown | {move.event_id for move in used if not move.undoes}
            if any(move.undoes and move.undoes not in entered for move in used):
                continue
            for left_out in range(len(moves) + 1):
                for absent in combinations(range(len(moves)), left_out):
                    tried += 1
                    if tried > MAX_SUBSETS:
                        return None
                    out = set(absent)
                    chosen = [move for index, move in enumerate(moves) if index not in out] + list(used)
                    chosen.sort(key=lambda move: move.order)
                    if _leads(start, target, chosen):
                        return chosen
    return None
