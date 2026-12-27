"""Revenue and profit of a mainland company's reports, from the beginning of the year to the end of the period, from 东方财富's table.

``fetch`` gives what the source says today. A row it has not touched since the day of publication is ``untouched``: these are the
numbers that were published. Any other row is ``later``. Every evening's new version is kept by the store.

``match`` joins a figure to its report among the announcements: the full report of the same sort whose formal day is the row's, the
earliest if there are several. Its ``eiTime`` is the publication; the table's own ``EITIME`` is not, and is not read. Without such
an announcement only the day is known and there is no link. A Hong Kong copy never gives a figure.
"""
from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from typing import Dict, Iterable, List, Optional, Tuple

from core.facts.days import day_of, period_of
from core.facts.model import LATER, PROFIT, REPORT_TYPES, REVENUE, SOURCE_FIGURES, UNTOUCHED, Figure, Notice
from core.facts.web import Refused, get_table
from core.market.instruments import parse
from core.provider_errors import ERR_PARSE

PERIODS = 16                             # four years are kept
ASKED = PERIODS + 4                      # and a year more, for the last year's value of the oldest ones
METRICS = ((REVENUE, 'TOTAL_OPERATE_INCOME', 'YSTZ'), (PROFIT, 'PARENT_NETPROFIT', 'SJLTZ'))
REPORT_OF_MONTH = {'03': 'q1', '06': 'h1', '09': 'q3', '12': 'fy'}


def fetch(key: str) -> List[Figure]:
    """The figures of the newest reports, oldest first, none of them joined to its announcement yet. ``Refused`` without an answer."""
    code = parse(key).code
    rows = get_table('RPT_LICO_FN_CPD', f'(SECURITY_CODE="{code}")', newest_by='REPORTDATE', rows=ASKED,
                     columns=('SECURITY_CODE', 'REPORTDATE', 'NOTICE_DATE', 'UPDATE_DATE',
                              *(column for _, value, growth in METRICS for column in (value, growth))))
    by_period: Dict[str, dict] = {}
    for row in rows:
        if row.get('SECURITY_CODE') != code:
            raise Refused(ERR_PARSE)
        by_period.setdefault(period_of(row.get('REPORTDATE')), row)
    found = []
    for period in sorted(by_period)[-PERIODS:]:
        row = by_period[period]
        published, touched = day_of(row.get('NOTICE_DATE')), day_of(row.get('UPDATE_DATE'))
        if published is None or touched is None:
            raise Refused(ERR_PARSE)
        year_ago = by_period.get(f'{int(period[:4]) - 1}{period[4:]}', {})
        for metric, value, growth in METRICS:
            numbers = _number(row.get(value)), _number(year_ago.get(value)), _number(row.get(growth))
            if numbers[0] is not None or numbers[2] is not None:
                found.append(Figure(
                    key=key, metric=metric, period_start=f'{period[:4]}-01-01', period_end=period, value=numbers[0],
                    last_year=numbers[1], growth=numbers[2], unit='CNY', published_at=None, published_on=published,
                    grade=UNTOUCHED if touched == published else LATER, source=SOURCE_FIGURES, source_id=None, touched_on=touched))
    return found


def _number(value) -> Optional[str]:
    """A number of the table as a decimal string, as it was given."""
    if value is None:
        return None
    if type(value) is not int and not (isinstance(value, Decimal) and value.is_finite()):
        raise Refused(ERR_PARSE)
    return format(Decimal(value), 'f')


def report_of(notice: Notice) -> Optional[str]:
    """``fy``, ``h1``, ``q1`` or ``q3`` when the announcement is that full report itself, not a copy, a summary or an opinion on it."""
    if (notice.kind, notice.level) != ('R', 1):
        return None
    return next((REPORT_TYPES[code] for code in notice.codes if code in REPORT_TYPES), None)


def match(figures: Iterable[Figure], notices: Iterable[Notice]) -> List[Figure]:
    """The figures with time and link of the reports they come from, where one is found."""
    reports: Dict[Tuple[Optional[str], Optional[str]], Notice] = {}
    for notice in sorted(notices, key=lambda notice: (notice.published_at or notice.published_on, notice.source_id)):
        report = report_of(notice)
        if report is not None:
            reports.setdefault((report, notice.formal_on), notice)
    joined = []
    for figure in figures:
        notice = reports.get((REPORT_OF_MONTH[figure.period_end[5:7]], figure.published_on))
        joined.append(figure if notice is None else replace(
            figure, published_at=notice.published_at, published_on=notice.published_on, source_id=notice.source_id))
    return joined
