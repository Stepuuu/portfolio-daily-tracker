"""The shapes that STORE, FETCH and BRIEF share, and the constants of the design (sections 3 and 9.1). No clock, no network, no database.

Days are ``YYYY-MM-DD``, times ISO with zone, numbers decimal strings. ``key`` is ``Instrument.quote_key``.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import time
from typing import Optional, Tuple

from core.market.instruments import CN, HK, US
from core.texts import msg

BEFORE, DURING = 'before', 'during'
KNOWN, SAME_DAY, LATER_SIDE = 'known', 'same_day', 'later'
TEXT, UNTOUCHED, LATER = 'text', 'untouched', 'later'                       # grades of a figure
OK, PARTLY, NONE = 'ok', 'partly', 'none'                                   # states of a cover
GAP, WAITING, NOT_CONNECTED, NOT_APPLICABLE = 'gap', 'waiting', 'not_connected', 'not_applicable'
REVENUE, PROFIT = 'revenue', 'profit'
NEW_YORK, SHANGHAI_DAYS = 'new_york', 'shanghai'
STOCK, FUND, MAYBE_FUND = 'stock', 'fund', 'maybe_fund'

READ_BY = {CN: time(9, 0), HK: time(9, 0), US: time(4, 0)}                  # published up to and including: known before the day's trading
DAY_ENDS = {CN: time(15, 30), HK: time(16, 15), US: time(20, 0)}            # from here on it belongs to the next trading day
SHORT_DAY_ENDS = {HK: time(12, 15), US: time(17, 0)}                        # the same on a day with an early close

WINDOW_DAYS = 60                                                            # of the card, calendar days, the 60th counts
BRIEF_DAYS = 14                                                             # how old a publication in the brief may be; results days ahead
FRESH_DAYS = 15                                                             # until then an untouched figure may still be corrected
FRESH_HOURS = 36                                                            # a cover older than this is no longer 'ok'
MANY_ROWS, MANY_ROWS_DAYS = 1000, 60                                        # a US listing with more rows is read for so many days
FUND_DAYS = 400                                                             # without a results announcement for so long: perhaps a fund
TEXTS_A_RUN = 20

SOURCE_NOTICES, SOURCE_FIGURES, SOURCE_DAYS = 'eastmoney.ann', 'eastmoney.cpd', 'eastmoney.appoint'
REPORT_TYPES = {'001001001001001': 'fy', '001001001002001': 'h1', '001001001003001': 'q1', '001001001004001': 'q3'}
FORECAST_TYPES = frozenset({'001002004001'})
BOARD_NOTICE_TYPE = '011001003002'                                          # Hong Kong: date of a board meeting

URGENT = 'FKRSGEAW'                                                         # kinds that may send the evening notice, at level 1
LABELS = {
    'F': msg('业绩预告'), 'K': msg('业绩快报'), 'R': msg('定期报告'), 'D': msg('分红'), 'B': msg('回购'), 'H': msg('增减持'),
    'I': msg('发股、可转债'), 'U': msg('限售股解禁'), 'G': msg('监管、问询'), 'L': msg('诉讼仲裁'), 'C': msg('重大合同'), 'A': msg('换审计师'),
    'X': msg('高管变动'), 'S': msg('停复牌、退市风险'), 'M': msg('并购、出售、要约'), 'E': msg('减值、差错、非标意见'), 'P': msg('质押冻结'),
    'W': msg('债务、兑付'), 'O': msg('经营数据'), 'Q': msg('其他'), 'N': msg('其他'),
}
HK_RESULTS, US_RESULTS, FOREIGN_REPORT = msg('业绩公告'), msg('业绩公布'), msg('外国公司报告，标题看不出内容')      # R in Hong Kong; 8-K 2.02 and results in a 6-K; other 6-K


@dataclass(frozen=True)
class Place:
    """Where a publication stands: the first trading day whose decisions it can be part of, and whether all of that day is."""
    session: str
    part: str                                                               # BEFORE | DURING


@dataclass(frozen=True)
class Notice:
    """One announcement as the source gave it; ``kind`` and ``level`` are worked out from type and title when it is stored."""
    key: str
    source: str
    source_id: str                                                          # AN…
    title: str                                                              # unchanged, a third party's text
    codes: Tuple[str, ...]
    form: Optional[str]                                                     # US: '8-K 2.02'
    published_at: Optional[str]                                             # None: only the day is known
    published_on: str
    formal_on: Optional[str]
    kind: str = 'N'
    level: int = 0
    seen_at: Optional[str] = None                                           # set by the store
    id: Optional[int] = None


@dataclass(frozen=True)
class Figure:
    """One version of one number of one report. ``grade`` is what it was when it was stored; ``state.evidence`` says what counts."""
    key: str
    metric: str
    period_start: Optional[str]
    period_end: str
    value: Optional[str]
    last_year: Optional[str]
    growth: Optional[str]                                                   # as printed or given, not rounded
    unit: str
    published_at: Optional[str]                                             # eiTime of the announcement, never the row's own stamp
    published_on: str                                                       # the row's formal day when no announcement matches
    grade: str
    source: str
    source_id: Optional[str]                                                # the announcement it belongs to
    touched_on: str
    reader: Optional[int] = None
    seen_at: Optional[str] = None
    id: Optional[int] = None


@dataclass(frozen=True)
class ResultsDay:
    key: str
    period_end: Optional[str]
    day: str
    sure: str                                                               # booked | announced | published
    source: str
    source_id: str = ''
    seen_at: Optional[str] = None


@dataclass(frozen=True)
class Cover:
    """From which day to which day a list is complete. ``last_day`` moves only after a complete answer."""
    key: str
    source: str
    first_day: Optional[str]
    last_day: Optional[str]
    checked_at: str
    last_ok: Optional[str]
    problem: Optional[str] = None                                           # a finished text of core.provider_errors
    waiting: int = 0


@dataclass(frozen=True)
class Result:
    """What one run of ``collect.run`` did."""
    read: Tuple[str, ...]
    unread: Tuple[str, ...]
    new: int
    problem: Optional[str] = None
