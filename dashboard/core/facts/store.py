"""The dated facts of the listings he holds or has traded, in ``desk.sqlite3`` (schema ``facts``).

Announcements, the figures of reports, results days, texts read once, how far each list is complete, and what he said about the days
of his US trades. The shapes are those of ``core.facts.model``; who asks the sources is ``core.facts.collect``.

* What a source said is kept as it was said. The triggers refuse to delete a row and to change a column that came from a source, so a
  value that changes later stands beside the first one. Only the kind and level of an announcement may be worked out anew (``relabel``).
* ``key`` is ``Instrument.quote_key`` (a macro series has a key of its own); another spelling of a listing is refused, for nobody
  would find it again.
* Days are ``YYYY-MM-DD``. Moments are given with their zone, in any zone; an announcement's time is kept in Beijing's, and the moment
  a row was first seen in UTC (``desk_store.now``), so within a column the order of the texts is the order of the moments.
* A writer returns after the commit. A reader never creates the file: while nothing is stored it returns its empty answer.
"""
from __future__ import annotations

import json
import zlib
from dataclasses import fields, replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from typing import Callable, Dict, Iterable, List, Optional, Tuple, Union
from zoneinfo import ZoneInfo

from core import desk_store
from core.facts.model import BOARD_NOTICE_TYPE, NEW_YORK, REPORT_TYPES, SHANGHAI_DAYS, Cover, Figure, Notice, ResultsDay
from core.market.instruments import parse, quote_key

SCHEMA = 'facts'
_TABLES = [
    """CREATE TABLE facts_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        key TEXT NOT NULL, source TEXT NOT NULL, source_id TEXT NOT NULL,
        title TEXT NOT NULL, codes TEXT NOT NULL, form TEXT,
        published_at TEXT, published_on TEXT NOT NULL,
        formal_on TEXT, seen_at TEXT NOT NULL,
        kind TEXT NOT NULL, level INTEGER NOT NULL, rules INTEGER NOT NULL,
        UNIQUE (source, source_id, key))""",
    'CREATE INDEX facts_events_key ON facts_events(key, published_on)',
    'CREATE INDEX facts_events_seen ON facts_events(seen_at)',
    # One row for every version of a value. ``grade`` is what it was when it was stored.
    """CREATE TABLE facts_figures (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        key TEXT NOT NULL, metric TEXT NOT NULL,
        period_start TEXT, period_end TEXT NOT NULL,
        value TEXT, last_year TEXT, growth TEXT, unit TEXT NOT NULL,
        published_at TEXT, published_on TEXT NOT NULL, seen_at TEXT NOT NULL,
        grade TEXT NOT NULL CHECK (grade IN ('text', 'untouched', 'later')),
        source TEXT NOT NULL, source_id TEXT, touched_on TEXT NOT NULL, reader INTEGER,
        CHECK (value IS NOT NULL OR growth IS NOT NULL))""",
    """CREATE UNIQUE INDEX facts_figures_version
        ON facts_figures(key, metric, period_end, grade, COALESCE(value, ''), COALESCE(growth, ''))""",
    # Results days, every version.
    """CREATE TABLE facts_days (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        key TEXT NOT NULL, period_end TEXT, day TEXT NOT NULL,
        sure TEXT NOT NULL CHECK (sure IN ('booked', 'announced', 'published')),
        source TEXT NOT NULL, source_id TEXT NOT NULL DEFAULT '', seen_at TEXT NOT NULL)""",
    "CREATE UNIQUE INDEX facts_days_version ON facts_days(key, COALESCE(period_end, ''), day, sure, source_id)",
    # Texts read once, so that nothing is asked for twice (zlib).
    """CREATE TABLE facts_pages (
        source_id TEXT NOT NULL, page INTEGER NOT NULL, pages INTEGER, seen_at TEXT NOT NULL, body BLOB NOT NULL,
        PRIMARY KEY (source_id, page))""",
    # Brought up to date in place.
    """CREATE TABLE facts_cover (
        key TEXT NOT NULL, source TEXT NOT NULL, first_day TEXT, last_day TEXT,
        checked_at TEXT NOT NULL, last_ok TEXT, problem TEXT, waiting INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (key, source))""",
    # His answers; the last row counts.
    """CREATE TABLE facts_said (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        account TEXT NOT NULL, us_days TEXT NOT NULL CHECK (us_days IN ('new_york', 'shanghai')), said_at TEXT NOT NULL)""",
]


def _kept(table: str, columns: str = '') -> List[str]:
    """The triggers of one table: no row is deleted, and none of ``columns`` (all, when not given) is changed."""
    return [f"CREATE TRIGGER {table}_kept BEFORE DELETE ON {table} BEGIN SELECT RAISE(ABORT, '{table}: a row is never deleted'); END",
            f"CREATE TRIGGER {table}_unchanged BEFORE UPDATE{' OF ' + columns if columns else ''} ON {table} "
            f"BEGIN SELECT RAISE(ABORT, '{table}: what a source said is never changed'); END"]


MIGRATIONS = [[
    *_TABLES,
    *_kept('facts_events', 'id, key, source, source_id, title, codes, form, published_at, published_on, formal_on, seen_at'),
    *_kept('facts_figures'), *_kept('facts_days'), *_kept('facts_pages'), *_kept('facts_cover', 'key, source'), *_kept('facts_said'),
]]
desk_store.register_schema(SCHEMA, MIGRATIONS)

BEIJING = ZoneInfo('Asia/Shanghai')
BOARD_DAYS = 120                    # so long a board meeting notice without a known day counts, when no results came (measured: 10 to 93)
BEFORE_BOOKED_DAYS = 10             # a report comes out on the evening before its booked day, or some free days earlier
REPORT_OF_MONTH = {'03': 'q1', '06': 'h1', '09': 'q3', '12': 'fy'}          # of a mainland company, by the end of its period
LEVELS = {1: (1,), 2: (2,), 0: (0, 3)}                                      # what ``page_of`` lists for a level it is asked for
_COLUMNS = {shape: ', '.join(field.name for field in fields(shape)) for shape in (Notice, Figure, ResultsDay, Cover)}
_WHEN = 'COALESCE(published_at, published_on)'                              # only the day is known: before all that has a time of that day


# -- what comes in and goes out ---------------------------------------------------------------------------------------------------

def _day(value: Union[str, date]) -> str:
    """``YYYY-MM-DD`` of a day given as text or date; ``ValueError`` for anything else."""
    text = value.isoformat() if isinstance(value, date) and not isinstance(value, datetime) else value
    if not isinstance(text, str) or len(text) != 10:
        raise ValueError(f'a day is written YYYY-MM-DD: {value!r}')
    return date.fromisoformat(text).isoformat()


def _moment(value: Union[str, datetime], zone) -> str:
    """The same moment in ``zone``, to the second; ``ValueError`` without a zone, for then it is not known which moment is meant."""
    moment = datetime.fromisoformat(value) if isinstance(value, str) else value
    if not isinstance(moment, datetime) or moment.tzinfo is None:
        raise ValueError(f'a moment needs its zone: {value!r}')
    return moment.astimezone(zone).isoformat(timespec='seconds')


def _shifted(day: str, days: int) -> str:
    return (date.fromisoformat(day) + timedelta(days=days)).isoformat()


def _number(text: Optional[str]) -> Optional[Decimal]:
    if text is None:
        return None
    try:
        number = Decimal(text) if isinstance(text, str) else None
    except InvalidOperation:
        number = None
    if number is None or not number.is_finite():
        raise ValueError(f'a number is written as a decimal string: {text!r}')
    return number


def _key(key: str) -> str:
    if not isinstance(key, str) or ':' not in key or quote_key(key) != key:
        raise ValueError(f'not the quote key of a listing: {key!r}')
    return key


def _notice(row) -> Notice:
    return Notice(**{**dict(row), 'codes': tuple(json.loads(row['codes']))})


def _checked(row: Union[Notice, Figure]):
    """The row as it is stored: its key is a quote key, its days are days and its time is Beijing's."""
    formal = {'formal_on': _day(row.formal_on) if row.formal_on else None} if isinstance(row, Notice) else {}
    return replace(row, key=_key(row.key), published_at=_moment(row.published_at, BEIJING) if row.published_at else None,
                   published_on=_day(row.published_on), **formal)


def _read(sql: str, values: Iterable = ()) -> list:
    """The rows of one question, or none while nothing is stored."""
    if not desk_store.ready(SCHEMA, MIGRATIONS):
        return []
    with desk_store.connect() as db:
        return db.execute(sql, tuple(values)).fetchall()


def _marks(values: Iterable) -> str:
    return ', '.join('?' for _ in values)


# -- announcements ----------------------------------------------------------------------------------------------------------------

def save_notices(rows: Iterable[Notice]) -> List[Notice]:
    """Store the announcements that are not there yet and return these, with ``id`` and ``seen_at``, in the order given.

    One that is known (same source, id and listing) changes nothing, whatever its title or kind says now.
    """
    rows = [_checked(row) for row in rows]
    for row in rows:
        parse(row.key)                                                      # the market is needed to work out kind and level again
    if not rows:
        return []
    desk_store.ensure_schema(SCHEMA, MIGRATIONS)
    new = []
    with desk_store.transaction() as db:
        seen, rules = desk_store.now(), _rules(db)
        for row in rows:
            added = db.execute(
                'INSERT INTO facts_events(key, source, source_id, title, codes, form, published_at, published_on, formal_on, seen_at, '
                'kind, level, rules) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT DO NOTHING',
                (row.key, row.source, row.source_id, row.title, desk_store.encode(list(row.codes)), row.form, row.published_at,
                 row.published_on, row.formal_on, seen, row.kind, row.level, rules))
            if added.rowcount == 1:
                new.append(replace(row, codes=tuple(row.codes), id=added.lastrowid, seen_at=seen))
    return new


def _rules(db) -> int:
    """The version of the title rules that the newest stored row carries; a new row carries it too. When the program's rules are newer
    already, the next ``relabel`` finds the row and writes the same kind and level once more."""
    row = db.execute('SELECT rules FROM facts_events ORDER BY id DESC LIMIT 1').fetchone()
    return row['rules'] if row else 1


def relabel(classify: Callable, version: int) -> int:
    """Work out kind and level anew for every row labelled by other rules than ``version``; how many got another kind or level.

    ``classify(title, codes, market, form=None)`` is ``core.facts.titles.classify``. A title it would no longer store cannot be
    taken out again: it is counted as an ordinary one (``N``, level 0).
    """
    old = _read('SELECT id, key, title, codes, form, kind, level FROM facts_events WHERE rules <> ? ORDER BY id', (version,))
    if not old:
        return 0
    labels = [(classify(row['title'], tuple(json.loads(row['codes'])), parse(row['key']).market, form=row['form']) or ('N', 0))
              for row in old]
    with desk_store.transaction() as db:
        db.executemany('UPDATE facts_events SET kind=?, level=?, rules=? WHERE id=?',
                       [(kind, level, version, row['id']) for row, (kind, level) in zip(old, labels)])
    return sum((row['kind'], row['level']) != tuple(label) for row, label in zip(old, labels))


def notices(key: str, since: Union[str, date, None] = None, level: Optional[int] = None) -> List[Notice]:
    """The announcements of a listing, oldest first; ``since`` a day (published on it or later), ``level`` one level or None for all."""
    where, values = ['key=?'], [key]
    if since is not None:
        where.append('published_on >= ?')
        values.append(_day(since))
    if level is not None:
        where.append('level=?')
        values.append(level)
    return [_notice(row) for row in _read(
        f"SELECT {_COLUMNS[Notice]} FROM facts_events WHERE {' AND '.join(where)} ORDER BY {_WHEN}, id", values)]


def page_of(key: str, level: int, after: Optional[int], limit: int) -> Tuple[List[Notice], int, bool]:
    """``(rows, how many there are of this level, whether older ones follow)``, newest first, by time and then id.

    ``level`` 0 lists levels 0 and 3. ``after`` is the id of the last row of the page before; ``ValueError`` when it is no
    announcement of this listing, or ``level`` or ``limit`` cannot be.
    """
    if level not in LEVELS or limit < 1:
        raise ValueError(f'no such page: level {level!r}, limit {limit!r}')
    if not desk_store.ready(SCHEMA, MIGRATIONS):
        if after is not None:
            raise ValueError(f'announcement {after!r} is not one of {key}')
        return [], 0, False
    levels = LEVELS[level]
    where, values = f'key=? AND level IN ({_marks(levels)})', [key, *levels]
    with desk_store.connect() as db:
        total = db.execute(f'SELECT COUNT(*) FROM facts_events WHERE {where}', values).fetchone()[0]
        if after is not None:
            last = db.execute(f'SELECT {_WHEN}, id FROM facts_events WHERE id=? AND key=?', (after, key)).fetchone()
            if last is None:
                raise ValueError(f'announcement {after!r} is not one of {key}')
            where, values = f'{where} AND ({_WHEN}, id) < (?, ?)', [*values, *last]
        rows = db.execute(f'SELECT {_COLUMNS[Notice]} FROM facts_events WHERE {where} ORDER BY {_WHEN} DESC, id DESC LIMIT ?',
                          [*values, limit + 1]).fetchall()
    return [_notice(row) for row in rows[:limit]], total, len(rows) > limit


def seen_after(moment: Union[str, datetime], keys: Iterable[str]) -> List[Notice]:
    """What was seen for the first time later than ``moment`` (to the second, with its zone), oldest publication first."""
    keys = list(dict.fromkeys(keys))
    since = _moment(moment, timezone.utc)
    if not keys:
        return []
    return [_notice(row) for row in _read(
        f'SELECT {_COLUMNS[Notice]} FROM facts_events WHERE seen_at > ? AND key IN ({_marks(keys)}) ORDER BY {_WHEN}, id',
        [since, *keys])]


def first_seen(keys: Iterable[str]) -> Dict[str, str]:
    """``key -> when anything of this listing was seen for the first time``: what the first reading brought has this very moment."""
    keys = list(dict.fromkeys(keys))
    return {row['key']: row['seen'] for row in _read(
        f'SELECT key, MIN(seen_at) AS seen FROM facts_events WHERE key IN ({_marks(keys)}) GROUP BY key', keys)} if keys else {}


# -- figures ----------------------------------------------------------------------------------------------------------------------

def save_figures(rows: Iterable[Figure]) -> int:
    """Store what is a new version and return how many were: another value or growth, or the same ones with another grade.

    Numbers are compared as numbers (``5.10`` is ``5.1``) and stored as they were given.
    """
    rows = [_checked(row) for row in rows]
    numbers = [(_number(row.value), _number(row.growth), _number(row.last_year)) for row in rows]
    days = [(row.period_start and _day(row.period_start), _day(row.period_end), _day(row.touched_on)) for row in rows]
    if not rows:
        return 0
    desk_store.ensure_schema(SCHEMA, MIGRATIONS)
    new = 0
    with desk_store.transaction() as db:
        seen = desk_store.now()
        for row, (value, growth, _), (start, end, touched) in zip(rows, numbers, days):
            known = db.execute('SELECT value, growth FROM facts_figures WHERE key=? AND metric=? AND period_end=? AND grade=?',
                               (row.key, row.metric, end, row.grade)).fetchall()
            if any((_number(old['value']), _number(old['growth'])) == (value, growth) for old in known):
                continue
            db.execute('INSERT INTO facts_figures(key, metric, period_start, period_end, value, last_year, growth, unit, published_at, '
                       'published_on, seen_at, grade, source, source_id, touched_on, reader) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                       (row.key, row.metric, start, end, row.value, row.last_year, row.growth, row.unit, row.published_at,
                        row.published_on, seen, row.grade, row.source, row.source_id, touched, row.reader))
            new += 1
    return new


def figures(key: str) -> List[Figure]:
    """Every version of every figure of a listing, in the order they were stored."""
    return [Figure(**dict(row)) for row in _read(f'SELECT {_COLUMNS[Figure]} FROM facts_figures WHERE key=? ORDER BY id', (key,))]


# -- results days -----------------------------------------------------------------------------------------------------------------

def save_day(row: ResultsDay) -> bool:
    """Store a results day; False when this version (period, day, how sure, id at the source) is there already."""
    key, period, day = _key(row.key), row.period_end and _day(row.period_end), _day(row.day)
    desk_store.ensure_schema(SCHEMA, MIGRATIONS)
    with desk_store.transaction() as db:
        return db.execute('INSERT INTO facts_days(key, period_end, day, sure, source, source_id, seen_at) VALUES (?,?,?,?,?,?,?) '
                          'ON CONFLICT DO NOTHING',
                          (key, period, day, row.sure, row.source, row.source_id or '', desk_store.now())).rowcount == 1


def next_day(key: str, today: Union[str, date]) -> Tuple[Optional[ResultsDay], Optional[str], Optional[Notice]]:
    """``(the next results day from today on, the day it was before, the board meeting notice whose day is not known)``.

    A booked day counts until the report is out: until the source says so, or its announcement is stored (it comes on the evening
    before the booked day). The day before is the first one booked, when the booking was changed.

    Of the board meeting notices the newest counts, until results are out. While its day is not known it is the third part of the
    answer, and there is no day from an older notice: the new one may have moved it.
    """
    today = _day(today)
    if not desk_store.ready(SCHEMA, MIGRATIONS):
        return None, None, None
    with desk_store.connect() as db:
        days = [ResultsDay(**dict(row)) for row in
                db.execute(f'SELECT {_COLUMNS[ResultsDay]} FROM facts_days WHERE key=? ORDER BY id', (key,))]
        said = [_notice(row) for row in db.execute(
            f"SELECT {_COLUMNS[Notice]} FROM facts_events WHERE key=? AND (kind='R' AND level=1 OR codes LIKE ?) ORDER BY {_WHEN}, id",
            (key, f'%"{BOARD_NOTICE_TYPE}"%'))]
    boards = [notice for notice in said if BOARD_NOTICE_TYPE in notice.codes]
    results = [notice for notice in said if BOARD_NOTICE_TYPE not in notice.codes]
    board, unread = _announced(days, boards, results, today)
    pairs = [pair for pair in (_booked(days, results, today), board) if pair[0]]
    day, before = min(pairs, key=lambda pair: pair[0].day, default=(None, None))
    return day, before, unread


def _booked(days: List[ResultsDay], results: List[Notice], today: str) -> Tuple[Optional[ResultsDay], Optional[str]]:
    """The nearest booked day whose report is not out, and the day first booked for it when that was another one."""
    published = {row.period_end for row in days if row.sure == 'published'}
    versions: Dict[Optional[str], List[ResultsDay]] = {}
    for row in days:
        if row.sure == 'booked' and row.period_end not in published:
            versions.setdefault(row.period_end, []).append(row)
    ahead = [(rows[-1], rows[0].day if rows[0].day != rows[-1].day else None) for rows in versions.values()
             if rows[-1].day >= today and not _is_out(rows[-1], results)]
    return min(ahead, key=lambda pair: pair[0].day, default=(None, None))


def _is_out(booked: ResultsDay, results: List[Notice]) -> bool:
    """Whether the report booked for this day is among the announcements: the full report of its sort, in the days before."""
    report = REPORT_OF_MONTH.get((booked.period_end or '')[5:7])
    since = max(_shifted(booked.day, -BEFORE_BOOKED_DAYS), booked.period_end or '')
    return report is not None and any(notice.published_on >= since and report in {REPORT_TYPES.get(code) for code in notice.codes}
                                      for notice in results)


def _announced(days: List[ResultsDay], boards: List[Notice], results: List[Notice], today: str
               ) -> Tuple[Tuple[Optional[ResultsDay], Optional[str]], Optional[Notice]]:
    """``((day of the newest board meeting notice, the day it was before when it was moved), that notice while its day is unknown)``.

    In the lists tried (67 notices of 8 companies) the first results after a notice were those it had announced, 10 to 93 days later,
    but for two notices of a company that had put its results off: ten months.
    """
    read = {row.source_id: row for row in days if row.sure == 'announced'}
    stored = {notice.source_id for notice in boards}
    told = [(notice.published_on, notice, read.get(notice.source_id)) for notice in boards]
    told += [(_moment(row.seen_at, BEIJING)[:10], None, row) for source_id, row in read.items() if source_id not in stored]
    if not told:
        return (None, None), None
    told.sort(key=lambda item: item[0])
    on, notice, row = told[-1]
    if row is None:
        answered = any((result.published_at or result.published_on) > (notice.published_at or notice.published_on) for result in results)
        return (None, None), None if answered or notice.published_on < _shifted(today, -BOARD_DAYS) else notice
    if row.day < today or any(result.published_on >= row.day for result in results):
        return (None, None), None
    moved = [old.day for _, _, old in told[:-1] if old is not None and old.day > on and old.day != row.day]
    return (row, moved[-1] if moved else None), None


# -- texts ------------------------------------------------------------------------------------------------------------------------

def save_page(source_id: str, page: int, pages: Optional[int], text: str) -> None:
    """Keep page ``page`` (of ``pages``) of an announcement's text; one that is kept already stays."""
    desk_store.ensure_schema(SCHEMA, MIGRATIONS)
    with desk_store.transaction() as db:
        db.execute('INSERT INTO facts_pages(source_id, page, pages, seen_at, body) VALUES (?,?,?,?,?) ON CONFLICT DO NOTHING',
                   (source_id, page, pages, desk_store.now(), zlib.compress(text.encode('utf8'))))


def page(source_id: str, n: int) -> Optional[str]:
    """The text of page ``n``, or None when it was not read yet."""
    rows = _read('SELECT body FROM facts_pages WHERE source_id=? AND page=?', (source_id, n))
    return zlib.decompress(rows[0]['body']).decode('utf8') if rows else None


# -- how far the lists are complete -----------------------------------------------------------------------------------------------

def save_cover(key: str, source: str, *, first: Union[str, date, None] = None, last: Union[str, date, None] = None, ok: bool,
               problem: Optional[str] = None, waiting: int = 0) -> None:
    """Write down one attempt to read a list. ``ok``: the answer was complete from ``first`` to ``last``.

    Only then the days move: ``last_day`` forward, ``first_day`` back. After a pause so long that days are missing between what was
    complete and ``first``, the list begins anew at ``first``: it is never called complete over a hole. ``last`` without ``first``
    says that it is complete from ``first_day`` on.
    """
    _key(key)
    first, last = first and _day(first), last and _day(last)
    if first and last and first > last:
        raise ValueError(f'a list cannot be complete from {first} to {last}')
    desk_store.ensure_schema(SCHEMA, MIGRATIONS)
    with desk_store.transaction() as db:
        now = desk_store.now()
        old = db.execute('SELECT * FROM facts_cover WHERE key=? AND source=?', (key, source)).fetchone()
        days = (old['first_day'], old['last_day']) if old else (None, None)
        if ok:
            days = _joined(days, (first, last))
        db.execute('INSERT INTO facts_cover(key, source, first_day, last_day, checked_at, last_ok, problem, waiting) '
                   'VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(key, source) DO UPDATE SET first_day=excluded.first_day, '
                   'last_day=excluded.last_day, checked_at=excluded.checked_at, last_ok=excluded.last_ok, problem=excluded.problem, '
                   'waiting=excluded.waiting',
                   (key, source, *days, now, now if ok else old and old['last_ok'], problem, waiting))


def _joined(old: Tuple[Optional[str], Optional[str]], new: Tuple[Optional[str], Optional[str]]
            ) -> Tuple[Optional[str], Optional[str]]:
    """The days that are complete after an answer that was complete over ``new``; both are ``(first, last)``."""
    (begins, ends), (first, last) = old, new
    if last is None:
        return begins or first, ends
    if begins and begins > _shifted(last, 1):
        return old                                                          # older days with a hole behind them: they do not count yet
    if begins and (first is None or ends is None or first <= _shifted(ends, 1)):
        first = min(first or begins, begins)
    return first, max(last, ends or last)


def covers(keys: Optional[Iterable[str]] = None) -> Dict[Tuple[str, str], Cover]:
    """``(key, source) -> Cover``, for these listings or for all. A list that was never asked for is not there."""
    keys = None if keys is None else list(dict.fromkeys(keys))
    if keys == []:
        return {}
    where = '' if keys is None else f' WHERE key IN ({_marks(keys)})'
    return {(row['key'], row['source']): Cover(**dict(row))
            for row in _read(f'SELECT {_COLUMNS[Cover]} FROM facts_cover{where} ORDER BY key, source', keys or ())}


# -- his answer about the days of his US trades -----------------------------------------------------------------------------------

def say_us_days(account: str, days: str) -> None:
    """Keep his answer: the US trades of this account carry New York's days (``new_york``) or Beijing's (``shanghai``)."""
    if days not in (NEW_YORK, SHANGHAI_DAYS):
        raise ValueError(f'not a kind of days: {days!r}')
    desk_store.ensure_schema(SCHEMA, MIGRATIONS)
    with desk_store.transaction() as db:
        db.execute('INSERT INTO facts_said(account, us_days, said_at) VALUES (?,?,?)', (account, days, desk_store.now()))


def us_days() -> Dict[str, str]:
    """``account -> 'new_york' | 'shanghai'``: his last answer for each account he was asked about."""
    return {row['account']: row['us_days'] for row in _read('SELECT account, us_days FROM facts_said ORDER BY id')}
