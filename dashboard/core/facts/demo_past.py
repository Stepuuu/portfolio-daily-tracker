"""What the demo's companies have published in the last three years, for 买卖当时 on their pages: invented reports, their growth, and a few
other announcements of a year.

Every company he holds or has traded gets the same calendar with numbers of its own: a mainland company four reports a year with figures,
one of Hong Kong two results announcements, one of New York four results with their filings, of which those nearest to his last trade in it
come out on the evening before: there it matters whether his ledger has New York's days or Beijing's. Half of the mainland ones publish the annual
report and that of the first quarter on one evening; one of them makes a loss this year. The figures of the last four reports are as they
were published, older ones carry the mark of a source that has touched them since (``core.facts.state``), as with a real store that is new.

Nothing of the days the demo's brief looks at is made here (``core.facts.demo`` does), so the brief is the same with or without it.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Dict, List, NamedTuple, Optional, Sequence, Tuple

from core.facts import reports, store
from core.facts.collect import FIRST_DAYS
from core.facts.kind import FUND_NAME
from core.facts.model import LATER, PROFIT, REPORT_TYPES, REVENUE, SOURCE_FIGURES, SOURCE_NOTICES, UNTOUCHED, Figure, Notice
from core.market.calendar import CN, HK, SHANGHAI, US, ZONES, SessionClock
from core.market.instruments import InstrumentError, parse
from core.trade_review import load_records

INDEX_FUNDS = {'SHA:DEMO'}                  # its name does not say that it is one
TYPES = {report: code for code, report in REPORT_TYPES.items()}


class Said(NamedTuple):
    """One announcement of the calendar: its day in the year, the time on the exchange's clock, and ``{year}`` or ``{last}`` (the year
    before) in its titles."""
    day: str
    at: str
    kind: str
    level: int
    title: str
    english: str
    codes: Tuple[str, ...] = ('demo',)
    form: str = ''
    period: str = ''                        # of a report with figures: the end of its period, without the year


ANNUAL = Said('03-27', '20:05', 'R', 1, '{last}年年度报告', 'Annual report {last}', (TYPES['fy'],), '', '12-31')
FIRST = Said('04-27', '20:06', 'R', 1, '{year}年第一季度报告', 'First-quarter report {year}', (TYPES['q1'],), '', '03-31')
CALENDAR: Dict[str, Tuple[Said, ...]] = {
    CN: (Said('02-10', '17:40', 'N', 0, '董事会决议公告', 'Resolutions of the board'),
         ANNUAL, FIRST,
         Said('05-20', '17:55', 'H', 1, '关于持股5%以上股东减持股份计划的公告', 'A holder of more than 5% plans to reduce its stake'),
         Said('06-08', '18:02', 'N', 0, '关于召开年度股东会的通知', 'Notice of the annual general meeting'),
         Said('07-14', '19:10', 'B', 1, '关于回购公司股份方案的公告', 'Plan to buy back shares'),
         Said('08-04', '17:31', 'B', 2, '关于股份回购进展情况的公告', 'Progress of the share buyback'),
         Said('08-28', '20:14', 'R', 1, '{year}年半年度报告', 'Half-year report {year}', (TYPES['h1'],), '', '06-30'),
         Said('09-15', '18:12', 'C', 1, '关于签订重大合同的公告', 'A major contract was signed'),
         Said('10-29', '19:02', 'R', 1, '{year}年第三季度报告', 'Third-quarter report {year}', (TYPES['q3'],), '', '09-30'),
         Said('11-20', '18:30', 'X', 1, '关于财务总监辞职的公告', 'The chief financial officer has resigned')),
    HK: (Said('03-24', '12:19', 'R', 1, '截至{last}年12月31日止年度业绩公告', 'Annual results for the year ended 31 December {last}', ('011001003005',)),
         Said('05-12', '17:20', 'N', 0, '翌日披露报表', 'Next day disclosure return'),
         Said('08-19', '12:19', 'R', 1, '截至{year}年6月30日止六个月中期业绩公告', 'Interim results for the six months ended 30 June {year}',
              ('011001003007',))),
    US: (*(Said(day, at, 'R', 1, title, title, form=form) for day in ('05-20', '08-26', '11-18') for at, title, form in (
            ('16:23', 'Current report, items 2.02 and 9.01', '8-K 2.02'), ('16:37', 'Quarterly report [Sections 13 or 15(d)]', '10-Q'))),
         Said('02-25', '16:23', 'R', 1, 'Current report, items 2.02 and 9.01', 'Current report, items 2.02 and 9.01', form='8-K 2.02'),
         Said('02-25', '16:41', 'R', 1, 'Annual report [Sections 13 and 15(d)]', 'Annual report [Sections 13 and 15(d)]', form='10-K'),
         Said('07-02', '16:24', 'X', 1, 'Current report, item 5.02', 'Current report, item 5.02', form='8-K 5.02')),
}
# Growth of revenue and profit in percent, report by report; a company begins at a place of its own.
GROWTH = (('30.9', '26.0'), ('27.8', '22.4'), ('24.0', '18.9'), ('17.2', '6.3'), ('12.1', '-4.5'), ('9.4', '-11.8'), ('4.6', '-7.2'),
          ('-3.1', '-15.0'), ('1.8', '2.6'), ('6.7', '9.1'), ('13.5', '14.4'), ('20.3', '21.7'), ('25.2', '23.0'))
SHARE = {'03-31': Decimal('0.24'), '06-30': Decimal('0.49'), '09-30': Decimal('0.74'), '12-31': Decimal(1)}      # of a year's revenue
REVENUE_OF_A_YEAR, MARGIN = Decimal('4200000000'), Decimal('0.08')


def seed(today: date, before: date, english: bool) -> List[str]:
    """Store what was published up to the evening of ``before``. The keys of all he holds or has traded up to ``today``, funds too."""
    clock, keys, traded = SessionClock(), {}, {}
    for line in load_records(today.isoformat()).lines:
        try:
            key = parse(line.ticker).quote_key
        except InstrumentError:
            continue
        keys.setdefault(key, (line.ticker, line.name))
        traded.setdefault(key, []).extend(date.fromisoformat(step.day) for step in line.steps if step.trade and step.change.source == 'ledger')
    companies = [key for key, (ticker, name) in keys.items() if ticker not in INDEX_FUNDS and not FUND_NAME.search(name)]
    mainland = [key for key in companies if parse(key).market == CN]
    for place, key in enumerate(companies):
        last = max((day for day in traded[key] if day <= before), default=None) if parse(key).market == US else None
        found = _published(key, clock, before, english, together=key in mainland[::2], last=last)
        store.save_notices(notice for notice, _ in found)
        if key in mainland:
            _save_figures(key, [pair for pair in found if pair[1]], place, loss=key == mainland[1 % len(mainland)] and len(mainland) > 1)
    return list(keys)


def _published(key: str, clock: SessionClock, before: date, english: bool, together: bool, last: Optional[date] = None) -> List[Tuple[Notice, str]]:
    """``(announcement, end of the period when it is a report with figures)``, oldest first. ``last``: the trade the nearest results come before."""
    market, found, first = parse(key).market, [], before - timedelta(days=FIRST_DAYS)
    results = [date.fromisoformat(f'{year}-{said.day}') for year in range(first.year, before.year + 1) for said in CALENDAR[market] if said.kind == 'R']
    moved = min(results, key=lambda day: abs((day - last).days)) if last is not None else None
    for year in range(first.year, before.year + 1):
        for said in CALENDAR[market]:
            day = date.fromisoformat(f'{year}-{FIRST.day if said is ANNUAL and together else said.day}')
            if day == moved:
                day = clock.previous_trading_day(market, last)
            if not clock.is_trading_day(market, day):
                day = clock.previous_trading_day(market, day)
            moment = datetime.combine(day, time.fromisoformat(said.at), tzinfo=ZONES[market]).astimezone(SHANGHAI)
            if first <= moment.date() <= before:
                title = (said.english if english else said.title).format(year=year, last=year - 1)
                period = said.period and f'{year - (said is ANNUAL)}-{said.period}'
                found.append((Notice(key, SOURCE_NOTICES, f'demo-{key}-{moment:%Y%m%d%H%M}', title, said.codes, said.form or None,
                                     moment.isoformat(), moment.date().isoformat(), (moment.date() + timedelta(days=1)).isoformat(), said.kind,
                                     said.level), period))
    return sorted(found, key=lambda pair: pair[0].published_at)


def _save_figures(key: str, published: Sequence[Tuple[Notice, str]], place: int, loss: bool) -> None:
    formal, rows = {period: notice.formal_on for notice, period in published}, []
    for count, (notice, period) in enumerate(published):
        next_year = formal.get(f'{int(period[:4]) + 1}{period[4:]}')
        growth = GROWTH[(count + 3 * place) % len(GROWTH)]
        last_year = REVENUE_OF_A_YEAR * SHARE[period[5:]] * (1 + Decimal(place) / 7)
        for metric, percent, base in ((REVENUE, growth[0], last_year), (PROFIT, growth[1], last_year * MARGIN)):
            value = base * (1 + Decimal(percent) / 100)
            if loss and metric == PROFIT and next_year is None:
                value, percent = -base / 3, '-133.33'
            rows.append(Figure(key, metric, f'{period[:4]}-01-01', period, _cents(value), _cents(base), percent, 'CNY', None, notice.formal_on,
                               UNTOUCHED if next_year is None else LATER, SOURCE_FIGURES, None, next_year or notice.formal_on))
    store.save_figures(reports.match(rows, [notice for notice, _ in published]))


def _cents(value: Decimal) -> str:
    return format(value.quantize(Decimal('0.01'), ROUND_HALF_UP), 'f')
