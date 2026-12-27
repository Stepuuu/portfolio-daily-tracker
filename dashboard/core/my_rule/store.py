"""我的规则: what is stored. Versions and answers are only ever added to (triggers refuse a change); what the evenings said is written by the
evening run alone. Whether a request is open, and whether it is said, is worked out at every reading and never stored.

    versions()                       every version, the oldest first; a version without a rule is 停用
    add_version(...)                 a new one, inside the caller's transaction when there is one
    told()                           what the evenings said, by subject
    put_told(db, rows)               the rows of one evening, inside the transaction that records the run
    answers(subjects=None)           {subject: his answers, the oldest first}, also those he took back
    add_answer(subject, kind, code, about)

Reading creates nothing (``core.desk_store``)."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Collection, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from core import desk_store

ORIGINS = ('own', 'ready', 'assistant', 'stop')
KINDS = ('ask', 'sale', 'buy')
#: Why an entry of ``my_rule_told`` came to its end. "again": a stock that is quoted, or can be judged, again.
ENDS = ('sold', 'back', 'corrected', 'out', 'again')

SCHEMA = 'my_rule'
_ONLY_ADDED = [f"""CREATE TRIGGER {table}_no_{what} BEFORE {what.upper()} ON {table}
        BEGIN SELECT RAISE(ABORT, '{table} is only added to'); END"""
               for table in ('my_rule_versions', 'my_rule_answers') for what in ('update', 'delete')]
MIGRATIONS = [[
    """CREATE TABLE my_rule_versions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        confirmed_at TEXT NOT NULL,
        name TEXT,
        rule TEXT,
        origin TEXT NOT NULL CHECK (origin IN ('own', 'ready', 'assistant', 'stop')),
        source TEXT,
        source_sha256 TEXT,
        starts TEXT NOT NULL,
        left_out TEXT NOT NULL,
        warnings TEXT NOT NULL)""",
    """CREATE TABLE my_rule_told (
        subject TEXT PRIMARY KEY,
        account TEXT NOT NULL,
        ticker TEXT NOT NULL,
        version_id INTEGER,
        decided TEXT NOT NULL,
        first_on TEXT NOT NULL,
        last_on TEXT NOT NULL,
        last_said TEXT NOT NULL,
        rested_on TEXT,
        ended TEXT CHECK (ended IS NULL OR ended IN ('sold', 'back', 'corrected', 'out', 'again')),
        ended_on TEXT)""",
    "CREATE INDEX my_rule_told_open ON my_rule_told(account, ticker, ended)",
    """CREATE TABLE my_rule_answers (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        subject TEXT NOT NULL,
        kind TEXT NOT NULL CHECK (kind IN ('ask', 'sale', 'buy')),
        code TEXT,
        said_at TEXT NOT NULL,
        about TEXT NOT NULL)""",
    "CREATE INDEX my_rule_answers_subject ON my_rule_answers(subject, id)",
    *_ONLY_ADDED,
]]
desk_store.register_schema(SCHEMA, MIGRATIONS)


@dataclass(frozen=True)
class Version:
    """The rule as he confirmed it. It is a copy: what happens to the file it came from changes nothing here."""
    id: int
    confirmed_at: str                        # with its zone
    name: Optional[str]
    rule: Optional[Mapping[str, Any]]        # normalised; None: from here on there is no rule
    origin: str
    source: Optional[str]                    # custom:…, template:…, ready:…
    source_sha256: Optional[str]
    starts: Mapping[str, str]                # its first session: {a_share, hk, us}
    accounts_out: Tuple[str, ...] = ()       # accounts and listings the rule leaves alone
    tickers_out: Tuple[str, ...] = ()
    warnings: Tuple[Mapping[str, str], ...] = ()       # {code, text} as he saw them

    @property
    def stopped(self) -> bool:
        return self.rule is None


@dataclass(frozen=True)
class Told:
    """One thing the evenings spoke of: a request, a sale, a purchase, or a stock nobody can say anything about."""
    subject: str                             # ask:…, sale:…, buy:…, stock:…
    account: str
    ticker: str
    decided: str                             # a request: the day of the decision; a trade: its day; a stock: the first session without a price or a verdict
    first_on: str                            # evenings
    last_on: str
    version_id: Optional[int] = None
    last_said: Mapping[str, Any] = field(default_factory=dict)       # a request as it was shown; a stock: {reason}
    rested_on: Optional[str] = None          # the evening that said 先不提醒了; None again when the request is said again
    ended: Optional[str] = None
    ended_on: Optional[str] = None

    @property
    def kind(self) -> str:
        return self.subject.partition(':')[0]


@dataclass(frozen=True)
class Answer:
    subject: str
    kind: str
    code: Optional[str]                      # None: taken back, or 继续提醒
    said_at: str
    about: Mapping[str, Any]                 # {ticker, account, day, shares, to, close}: what he was looking at


def _stored() -> bool:
    return desk_store.ready(SCHEMA, MIGRATIONS)


# -- the versions ----------------------------------------------------------------------------------------

def versions() -> List[Version]:
    if not _stored():
        return []
    with desk_store.connect() as db:
        rows = db.execute('SELECT * FROM my_rule_versions ORDER BY id').fetchall()
    return [_version(row) for row in rows]


def _version(row) -> Version:
    out = json.loads(row['left_out'])
    return Version(id=row['id'], confirmed_at=row['confirmed_at'], name=row['name'], rule=json.loads(row['rule']) if row['rule'] else None,
                   origin=row['origin'], source=row['source'], source_sha256=row['source_sha256'], starts=json.loads(row['starts']),
                   accounts_out=tuple(out['accounts']), tickers_out=tuple(out['tickers']), warnings=tuple(json.loads(row['warnings'])))


def add_version(*, confirmed_at: datetime, starts: Mapping[str, str], origin: str, name: Optional[str] = None, rule: Optional[Mapping[str, Any]] = None,
                source: Optional[str] = None, source_sha256: Optional[str] = None, accounts_out: Iterable[str] = (), tickers_out: Iterable[str] = (),
                warnings: Sequence[Mapping[str, str]] = (), after: Optional[int] = None) -> int:
    """Its id. ``after``: the newest version the new one was made against; another one since is ``Changed``. ``rule`` None: 停用."""
    if (rule is None) != (origin == 'stop'):
        raise ValueError('a version has a rule, or it is a stop')
    if confirmed_at.tzinfo is None:
        raise ValueError('the moment needs its zone')
    desk_store.ensure_schema(SCHEMA, MIGRATIONS)
    with desk_store.transaction() as db:
        newest = db.execute('SELECT MAX(id) FROM my_rule_versions').fetchone()[0] or 0
        if after is not None and newest != after:
            raise Changed()
        return db.execute(
            'INSERT INTO my_rule_versions(confirmed_at, name, rule, origin, source, source_sha256, starts, left_out, warnings) VALUES (?,?,?,?,?,?,?,?,?)',
            (confirmed_at.isoformat(timespec='seconds'), None if name is None else str(name), None if rule is None else desk_store.encode(rule), origin,
             source, source_sha256, desk_store.encode(dict(starts)),
             desk_store.encode({'accounts': sorted(set(accounts_out)), 'tickers': sorted(set(tickers_out))}),
             desk_store.encode([{'code': item['code'], 'text': str(item['text'])} for item in warnings]))).lastrowid


class Changed(RuntimeError):
    """Another version was confirmed in the meantime."""


# -- what the evenings said ------------------------------------------------------------------------------

_TOLD = ('subject', 'account', 'ticker', 'version_id', 'decided', 'first_on', 'last_on', 'last_said', 'rested_on', 'ended', 'ended_on')


def told() -> Dict[str, Told]:
    if not _stored():
        return {}
    with desk_store.connect() as db:
        rows = db.execute('SELECT * FROM my_rule_told ORDER BY first_on, subject').fetchall()
    return {row['subject']: Told(**{**{name: row[name] for name in _TOLD}, 'last_said': json.loads(row['last_said'])}) for row in rows}


def put_told(db, rows: Iterable[Told]) -> None:
    """Writes the rows of ``look.to_tell`` over those with the same subject. ``db``: the open ``desk_store.transaction()`` of the run."""
    desk_store.ensure_schema(SCHEMA, MIGRATIONS)
    slots = ', '.join(f'{name}=excluded.{name}' for name in _TOLD[1:])
    db.executemany(f"INSERT INTO my_rule_told({', '.join(_TOLD)}) VALUES ({', '.join('?' * len(_TOLD))}) ON CONFLICT(subject) DO UPDATE SET {slots}",
                   [tuple(desk_store.encode(dict(row.last_said)) if name == 'last_said' else getattr(row, name) for name in _TOLD) for row in rows])


# -- his answers -----------------------------------------------------------------------------------------

def answers(subjects: Optional[Collection[str]] = None) -> Dict[str, List[Answer]]:
    if not _stored():
        return {}
    with desk_store.connect() as db:
        rows = db.execute('SELECT * FROM my_rule_answers ORDER BY id').fetchall()
    out: Dict[str, List[Answer]] = {}
    for row in rows:
        if subjects is None or row['subject'] in subjects:
            out.setdefault(row['subject'], []).append(Answer(row['subject'], row['kind'], row['code'], row['said_at'], json.loads(row['about'])))
    return out


def add_answer(subject: str, kind: str, code: Optional[str], about: Mapping[str, Any], said_at: Optional[datetime] = None) -> None:
    if kind not in KINDS or not subject.startswith(kind + ':'):
        raise ValueError('an answer is about a request, a sale or a purchase')
    desk_store.ensure_schema(SCHEMA, MIGRATIONS)
    with desk_store.transaction() as db:
        db.execute('INSERT INTO my_rule_answers(subject, kind, code, said_at, about) VALUES (?,?,?,?,?)',
                   (subject, kind, code, desk_store.now() if said_at is None else said_at.isoformat(timespec='seconds'), desk_store.encode(dict(about))))
