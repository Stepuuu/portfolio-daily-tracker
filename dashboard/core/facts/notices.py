"""The announcements of one listing, from 东方财富's list: the mainland, Hong Kong and New York from one address.

``fetch(key, first, last)`` reads the list from the day ``first`` to now, a hundred rows at a time. It is complete when at least as
many different rows came as the last answer says there are. A list that grows at its top while it is read gives a row twice and
keeps one back; then the first page is read once more.

The time of publication is ``eiTime``, Beijing's time in all three markets. ``notice_date`` is the formal day, mostly the day after,
in New York often the day before; the list is asked for by it, and it joins a figure to its report. It never says when something
was known.

A title is third-party text and is kept as it came. A row whose title or day cannot be read is left out. One without a readable time
or type is kept. In both cases the list does not count as complete.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from typing import Dict, List, Mapping, NamedTuple, Optional, Tuple

from core.facts.model import MANY_ROWS, MANY_ROWS_DAYS, SOURCE_NOTICES, Notice
from core.facts.titles import classify, form_of
from core.facts.web import Refused, get_json
from core.market.calendar import SHANGHAI
from core.market.instruments import CN, HK, US, Instrument, parse
from core.provider_errors import ERR_PARSE

URL = 'https://np-anotice-stock.eastmoney.com/api/security/ann'
SORTS = {CN: 'A', HK: 'H', US: 'U'}
PAGE_ROWS = 100                          # more are not given at once
FORMAL_AFTER = 7                         # days the formal day may lie after the publication; mostly it is one
FORMAL_BEFORE = {US: 1}                  # New York's day of a filing that Beijing sees the next morning
MAX_TITLE = 1000


class Answer(NamedTuple):
    rows: List[Notice]                   # what is stored of it, oldest first
    received: int                        # how many different rows came, with those that are not stored
    complete: bool
    first: str                           # the day it is complete from, when it is
    problem: Optional[str] = None        # a text of core.provider_errors
    too_many: bool = False               # left alone: more rows than ``long=False`` allows


def fetch(key: str, first: str, last: str, *, long: bool = True) -> Answer:
    """What the listing published from ``first`` to ``last`` (days in Beijing). Never raises for what the source does.

    A US listing with more than ``MANY_ROWS`` rows (a bank files a hundred note prospectuses a day) is read for the last
    ``MANY_ROWS_DAYS`` days only: ``first`` of the answer is that day. With ``long=False`` it is not read at all.
    """
    instrument = parse(key)
    found: Dict[str, Optional[Notice]] = {}
    clean, stated, page, once_more = True, 0, 1, False
    try:
        while True:
            rows, stated = _page(instrument, first, last, page)
            if page == 1 and instrument.market == US and stated > MANY_ROWS and first < _shifted(last, -MANY_ROWS_DAYS):
                if not long:
                    return Answer([], 0, False, first, too_many=True)
                first = _shifted(last, -MANY_ROWS_DAYS)
                continue
            before = len(found)
            for row in rows:
                source_id, notice, readable = _row(instrument, row)
                clean = clean and readable
                if source_id is not None:
                    found.setdefault(source_id, notice)
            if len(found) >= stated or once_more:
                break
            if len(rows) == PAGE_ROWS and len(found) > before:
                page += 1
            elif page > 1:
                page, once_more = 1, True                    # it grew while it was read: what came last stands at the top
            else:
                break
    except Refused as exc:
        return _answer(found, False, first, exc.kind)
    complete = clean and len(found) >= stated
    return _answer(found, complete, first, None if complete else ERR_PARSE)


def _answer(found: Mapping[str, Optional[Notice]], complete: bool, first: str, problem: Optional[str]) -> Answer:
    rows = sorted((row for row in found.values() if row is not None),
                  key=lambda row: (row.published_at or row.published_on, row.source_id))
    return Answer(rows, len(found), complete, first, problem)


def _shifted(day: str, days: int) -> str:
    return (date.fromisoformat(day) + timedelta(days=days)).isoformat()


def _symbol(instrument: Instrument) -> str:
    """The code as the source writes it: a class of US shares with an underscore, as in its quotes."""
    if instrument.market == HK:
        return instrument.quote_key.split(':', 1)[1]
    return re.sub(r'[.\-]', '_', instrument.code)


def _page(instrument: Instrument, first: str, last: str, page: int) -> Tuple[list, int]:
    answer = get_json(URL, dict(
        sr=-1, page_size=PAGE_ROWS, page_index=page, ann_type=SORTS[instrument.market], client_source='web',
        stock_list=_symbol(instrument), begin_time=_shifted(first, -FORMAL_BEFORE.get(instrument.market, 0)),
        end_time=_shifted(last, FORMAL_AFTER), f_node=0, s_node=0))
    data = answer.get('data')
    rows, stated = (data.get('list'), data.get('total_hits')) if isinstance(data, dict) else (None, None)
    if not isinstance(rows, list) or type(stated) is not int or stated < 0:
        raise Refused(ERR_PARSE)
    return rows, stated


def _row(instrument: Instrument, row) -> Tuple[Optional[str], Optional[Notice], bool]:
    """``(id, what is stored of it or None, whether everything in it could be read)``."""
    if not isinstance(row, dict):
        return None, None, False
    source_id, title = row.get('art_code'), row.get('title')
    if not isinstance(source_id, str) or not re.fullmatch(r'AN\d{6,30}', source_id) or not _is_of(instrument, row.get('codes')):
        return None, None, False
    published, formal = _moment(row.get('eiTime')), _day(row.get('notice_date'))
    day = published[:10] if published else formal
    if not _is_text(title) or not title.strip() or len(title) > MAX_TITLE or day is None:
        return source_id, None, False
    codes, names = _types(row.get('columns'))
    form = form_of(names, title) if instrument.market == US and names else None
    label = classify(title, codes, instrument.market, form)
    readable = published is not None and formal is not None and bool(codes)
    if label is None:
        return source_id, None, readable
    return source_id, Notice(
        key=instrument.quote_key, source=SOURCE_NOTICES, source_id=source_id, title=title, codes=codes, form=form,
        published_at=published, published_on=day, formal_on=formal, kind=label[0], level=label[1]), readable


def _is_of(instrument: Instrument, listings) -> bool:
    """Whether the row names the listing asked for. Without it a source that stopped reading ``stock_list`` would hand over the
    announcements of every company as this one's."""
    wanted = _symbol(instrument)
    return isinstance(listings, list) and any(
        isinstance(item, dict) and re.sub(r'[.\-]', '_', str(item.get('stock_code'))).upper() == wanted for item in listings)


def _types(columns) -> Tuple[Tuple[str, ...], Tuple[str, ...]]:
    """The codes of the types and their names (``8-K``, ``8-K 2.02``); empty when they cannot be read."""
    pairs = [(item.get('column_code'), item.get('column_name')) for item in columns if isinstance(item, dict)] \
        if isinstance(columns, list) else []
    good = [(code, name) for code, name in pairs if _is_text(code) and code and _is_text(name)]
    return tuple(code for code, _ in good), tuple(name for _, name in good if name)


def _is_text(value) -> bool:
    """A string that can be stored: half a character (\\ud83d alone) cannot."""
    try:
        return isinstance(value, str) and value.encode('utf8') is not None
    except UnicodeEncodeError:
        return False


def _moment(text) -> Optional[str]:
    """``2026-12-22 18:06:13:000`` as ``2026-12-22T18:06:13+08:00``."""
    try:
        return datetime.strptime(str(text)[:19], '%Y-%m-%d %H:%M:%S').replace(tzinfo=SHANGHAI).isoformat()
    except ValueError:
        return None


def _day(text) -> Optional[str]:
    try:
        return datetime.strptime(str(text)[:10], '%Y-%m-%d').date().isoformat()
    except ValueError:
        return None
