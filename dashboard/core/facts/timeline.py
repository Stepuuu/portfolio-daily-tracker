"""买卖当时: his trades in one stock and, for each, what was out on that day, from what ``core.facts.store`` holds. It asks no source.

``timeline``  one stock: his trades, the growth of its reports, its important announcements, and which of them were ``known`` at each trade.
``events``    the announcements of one stock, a page at a time.
``status``    how far the lists of all his stocks were read, and when each publishes results next.

The answers are the shapes of ``dashboard/frontend/tests/fixtures/facts.json``. What was known is decided here, by ``place`` and ``side``;
the page draws it and writes the sentences. It is worked out from the time of publication, never from the end of a report's period.

* Announcements and reports are given with the exchange's own times, trades with the first and the last day on which they can have
  happened. Several trades of one account, day and side are one entry.
* Of a number the version counts that was first published (``state.evidence``); where nobody can tell, it is ``later`` and the page does
  not show it as known.
* A report that was announced and whose numbers are not in the store yet is the newest report all the same: at a trade after it no older
  figure is given as the newest (``known`` is None and ``report`` names it), and the figures' cover ends on the day before it.
* A list says how far it was read: ``ok``, ``partly`` with what is wrong, ``none`` when there is nothing to read or it never was.
  ``checked_at`` is the last look that went well.
"""
from __future__ import annotations

from calendar import monthrange
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, localcontext
from typing import Dict, Iterable, List, NamedTuple, Optional, Sequence, Tuple

from core.facts import reports, store
from core.facts.brief import REPORTS, url_of, word_of
from core.facts.kind import kind_of
from core.facts.model import (FRESH_HOURS, FUND, GAP, KNOWN, LATER, LATER_SIDE, NEW_YORK, NONE, NOT_APPLICABLE, NOT_CONNECTED, OK, PARTLY,
                              PROFIT, REVENUE, SAME_DAY, SHANGHAI_DAYS, SOURCE_DAYS, SOURCE_FIGURES, SOURCE_NOTICES, WAITING, WINDOW_DAYS,
                              Cover, Figure, Notice, Place)
from core.facts.place import days_of, place, side
from core.facts.state import evidence, growth
from core.market.calendar import CN, HK, SHANGHAI, US, ZONES, SessionClock
from core.market.instruments import MARKETS, InstrumentError, parse
from core.market.today import exact
from core.portfolio_days import identity_of
from core.provider_errors import ERROR_KINDS
from core.routines.briefs import demo_mode
from core.texts import msg, recognised
from core.trade_review import DIGITS, Line, Records, Step, UnknownAccount

TABLE_FRESH = timedelta(days=8)             # the table of results is asked for once a week when nothing new was announced
SHORT, LONG, OLD_TRADE = 12, 36, 9          # months: what the picture shows, and what it shows when his first trade is older than that
PERIOD_ENDS = {'q1': '03-31', 'h1': '06-30', 'q3': '09-30', 'fy': '12-31'}
PRICE_PLACES, FUND_PLACES, MOST_PLACES = 2, 3, 6     # decimals of a price: at least, of a mainland fund at least, at most


class UnknownNotice(ValueError):
    """The row to go on from is no announcement of this stock."""


# -- the stock --------------------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class _Stock:
    key: str                                # as the store has it
    ticker: str
    name: str
    market: str
    kind: str
    notices: Tuple[Notice, ...]             # oldest first
    covers: Dict[str, Cover]                # by source


class _Said(NamedTuple):
    """An announcement and where it stands."""
    notice: Notice
    at: Place


class _Report(NamedTuple):
    period: str
    at: Place
    since: str                              # when it was published, in Beijing's time, to compare
    proven: bool                            # at least one of its two numbers is the one first published
    answer: dict


def _lines(records: Records, ticker: str) -> List[Line]:
    key = identity_of(ticker)
    key = records.respelled.get(key, key)
    return [line for line in records.lines if line.key == key]


def _stock(records: Records, ticker: str) -> _Stock:
    """``ticker`` as his records spell and name it; a listing he never had is answered too."""
    lines = _lines(records, ticker)
    lead = next((line for line in lines if line.now), lines[0] if lines else None)
    spelled = [line.ticker for line in (lead, *lines)] if lead is not None else [ticker]
    return _read([parse(text).quote_key for text in dict.fromkeys(spelled)], spelled[0], lead.name if lead is not None else ticker)


def _read(keys: Sequence[str], ticker: str, name: str) -> _Stock:
    """What the store has of it, under the first of these keys that was ever asked for."""
    covers = store.covers(keys)
    key = next((key for key in keys if (key, SOURCE_NOTICES) in covers), keys[0])
    notices = store.notices(key)
    kind = kind_of(ticker, name, notices, covers.get((key, SOURCE_NOTICES)))
    return _Stock(key, ticker, name, parse(ticker).market, kind, tuple(notices),
                  {source: cover for (of, source), cover in covers.items() if of == key})


# -- how far the lists were read --------------------------------------------------------------------------------------------------

def _cover(state: str, reason: Optional[str] = None, *, first: Optional[str] = None, last: Optional[str] = None,
           cover: Optional[Cover] = None) -> dict:
    read = cover.last_ok if cover is not None else None
    return {'state': state, 'from': first, 'to': last, 'checked_at': _beijing(read) if read else None, 'reason': reason,
            'problem': recognised(cover.problem, ERROR_KINDS) if cover is not None and cover.problem else None}


def _beijing(moment: str) -> str:
    return datetime.fromisoformat(moment).astimezone(SHANGHAI).isoformat(timespec='seconds')


def _state(cover: Cover, now: datetime, fresh: timedelta) -> Tuple[str, Optional[str]]:
    """``fresh``: how old the last look may be; in the demo as old as it likes, for there nobody looks again."""
    old = cover.last_ok and now - datetime.fromisoformat(cover.last_ok) > fresh and not demo_mode()
    if cover.problem or not cover.last_ok or old:
        return (PARTLY, WAITING) if cover.waiting and not cover.problem else (PARTLY, GAP)
    return OK, None


def _events_cover(stock: _Stock, now: datetime) -> dict:
    cover = stock.covers.get(SOURCE_NOTICES)
    if stock.kind == FUND:
        return _cover(NONE, NOT_APPLICABLE)
    if cover is None or cover.last_day is None:
        return _cover(NONE, cover=cover)
    return _cover(*_state(cover, now, timedelta(hours=FRESH_HOURS)), first=cover.first_day, last=cover.last_day, cover=cover)


def _company_cover(stock: _Stock, now: datetime, found: Sequence[_Report], missing: Sequence[_Said]) -> dict:
    """The figures of a mainland company. A new report always comes as an announcement, so the figures are complete as far as these were
    read, up to the first report that has none."""
    cover, said = stock.covers.get(SOURCE_FIGURES), stock.covers.get(SOURCE_NOTICES)
    if stock.kind == FUND:
        return _cover(NONE, NOT_APPLICABLE)
    if stock.market != CN:
        return _cover(NONE, NOT_CONNECTED)
    if cover is None or cover.last_day is None:
        return _cover(NONE, cover=cover)
    (state, reason), last = _state(cover, now, TABLE_FRESH), cover.last_day
    newest = max((report.period for report in found), default='')
    missing = [item for item in missing if (_period_of(item.notice) or '') > newest]
    if missing:
        state, reason, last = PARTLY, GAP, _shifted(missing[0].notice.published_on, -1)
    elif state == OK and said is not None and said.last_day is not None:
        last = max(last, said.last_day)
    first = cover.first_day or min((report.answer['published'][:10] for report in found), default=None)
    return _cover(state, reason, first=first, last=last, cover=cover)


def _shifted(day: str, days: int) -> str:
    return (date.fromisoformat(day) + timedelta(days=days)).isoformat()


# -- announcements and reports ----------------------------------------------------------------------------------------------------

def _placed(stock: _Stock, clock: SessionClock, at: Optional[str], on: str) -> Place:
    return place(stock.market, clock, at=datetime.fromisoformat(at) if at else None, on=date.fromisoformat(on))


def _published(stock: _Stock, at: Optional[str], on: str) -> str:
    """The moment on the exchange's clock, or the day when no more is known."""
    return datetime.fromisoformat(at).astimezone(ZONES[stock.market]).isoformat() if at else on


def _since(row) -> str:
    return row.published_at or row.published_on


def _notice_id(notice: Notice) -> str:
    return f'e:{notice.source_id}'


def _event(stock: _Stock, said: _Said) -> dict:
    notice = said.notice
    return {'id': _notice_id(notice), 'kind': notice.kind, 'label': word_of(notice, stock.market), 'level': notice.level,
            'title': notice.title, 'form': notice.form, 'at': _at(said.at),
            'published': _published(stock, notice.published_at, notice.published_on), 'url': url_of(notice)}


def _at(placed: Place) -> dict:
    return {'session': placed.session, 'part': placed.part}


def _company_reports(stock: _Stock, clock: SessionClock) -> List[_Report]:
    """The reports the store has figures of, by their publication."""
    said = {notice.source_id: notice for notice in stock.notices if reports.report_of(notice)}
    stored = store.figures(stock.key)
    joined = iter(reports.match([row for row in stored if row.source_id is None], said.values()))
    periods: Dict[str, List[Figure]] = {}
    for row in stored:                      # one that was stored before its announcement gets time and link now
        periods.setdefault(row.period_end, []).append(row if row.source_id is not None else next(joined))
    today, found = clock.local_date(), []
    for period, rows in periods.items():
        first = min(rows, key=lambda row: (row.source_id is None, _since(row)))
        year_later = periods.get(f'{int(period[:4]) + 1}{period[4:]}')
        numbers = {metric: _growth([row for row in rows if row.metric == metric], metric, today, year_later and _formal(year_later, said))
                   for metric in (REVENUE, PROFIT)}
        at, notice = _placed(stock, clock, first.published_at, first.published_on), said.get(first.source_id)
        report = reports.REPORT_OF_MONTH[period[5:7]]
        found.append(_Report(period, at, _since(first), any(number['grade'] != LATER for number, _ in numbers.values()), {
            'id': f'f:{period}', 'period_end': period, 'report': report,
            'label': msg('{year} {report}', year=period[:4], report=REPORTS[period[5:7]]), 'at': _at(at),
            'published': _published(stock, first.published_at, first.published_on), 'url': url_of(notice) if notice is not None else None,
            'fresh': any(fresh for _, fresh in numbers.values()), REVENUE: numbers[REVENUE][0], PROFIT: numbers[PROFIT][0]}))
    return sorted(found, key=lambda report: (report.since, report.period))


def _formal(rows: Sequence[Figure], said: Dict[str, Notice]) -> str:
    """The day the source gives a report, mostly the one after its publication: the days of its changes are of the same sort."""
    notice = next((said[row.source_id] for row in rows if row.source_id in said), None)
    return notice.formal_on if notice is not None and notice.formal_on else rows[0].published_on


def _growth(rows: Sequence[Figure], metric: str, today: date, next_on: Optional[str]) -> Tuple[dict, bool]:
    """``(the number as it is shown, whether it is so new that it may still be put right)``."""
    if not rows:
        return {'value': None, 'growth': None, 'words': None, 'grade': LATER, 'now': None}, False
    found = evidence(rows, today, next_on)
    shown, words = growth(found.row.value, found.row.last_year, found.row.growth, metric)
    now = None
    if found.now is not None and shown is not None:
        changed = growth(found.now.value, found.now.last_year, found.now.growth, metric)[0]
        now = {'growth': changed, 'seen': _beijing(found.now.seen_at)[:10]} if changed is not None else None
    return {'value': found.row.value, 'growth': shown, 'words': words, 'grade': found.grade, 'now': now}, found.fresh


def _without_figures(stock: _Stock, said: Sequence[_Said], found: Sequence[_Report]) -> List[_Said]:
    """The reports announced without figures, including gaps before a later report, oldest first."""
    if stock.market != CN:
        return []
    periods = {report.period for report in found}
    return [item for item in said if (period := _period_of(item.notice)) and period not in periods]


def _period_of(notice: Notice) -> Optional[str]:
    """The end of the period a full report is about: the last one of its sort that was over when it came out."""
    report, year = reports.report_of(notice), int(notice.published_on[:4])
    if report is None:
        return None
    end = f'{year}-{PERIOD_ENDS[report]}'
    return end if end < notice.published_on else _year_ago(end)


# -- his trades -------------------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class _Trade:
    account: str
    day: str
    side: str
    first: Optional[str]
    last: str
    fills: Tuple[Tuple[Decimal, Decimal], ...]          # shares, price
    estimated: bool


def _trades(stock: _Stock, lines: Iterable[Line], clock: SessionClock, us_days: Dict[str, str]) -> List[_Trade]:
    """One entry for each account, day and side, by day."""
    found: Dict[Tuple[str, str, str], _Trade] = {}
    for line in lines:
        made = {snapshot.date: snapshot.generated_at for snapshot in line.days}
        for step in line.steps:
            if step.trade:
                one = _trade(stock, line, step, clock, us_days.get(line.account), made.get(step.change.date))
                key = (one.day, one.account, one.side)
                found[key] = _together(found[key], one) if key in found else one
    return sorted(found.values(), key=lambda trade: trade.day)


def _trade(stock: _Stock, line: Line, step: Step, clock: SessionClock, us_days: Optional[str], made: Optional[str]) -> _Trade:
    change = step.change
    first, last = days_of(stock.market, clock, step, us_days=us_days, made=datetime.fromisoformat(made) if made else None)
    return _Trade(line.account, step.day, 'buy' if change.delta > 0 else 'sell', first, last, ((abs(change.delta), change.price),),
                  change.estimated)


def _together(one: _Trade, other: _Trade) -> _Trade:
    return replace(one, first=min(one.first, other.first) if one.first and other.first else None, last=max(one.last, other.last),
                   fills=one.fills + other.fills, estimated=one.estimated or other.estimated)


def _price(stock: _Stock, fills: Sequence[Tuple[Decimal, Decimal]]) -> str:
    """The average weighted by shares, with as many decimals as the finest of the prices has, and no fewer than its exchange quotes."""
    least = FUND_PLACES if (stock.market, stock.kind) == (CN, FUND) else PRICE_PLACES
    places = min(MOST_PLACES, max(least, *(-price.as_tuple().exponent for _, price in fills)))
    with localcontext() as context:
        context.prec = DIGITS
        average = sum(shares * price for shares, price in fills) / sum(shares for shares, _ in fills)
        return format(average.quantize(Decimal(1).scaleb(-places), ROUND_HALF_UP), 'f')


def _us_days(records: Records, stock: _Stock, lines: Iterable[Line], clock: SessionClock) -> Dict[str, Optional[str]]:
    """Whose days the ledger's US dates are, for the accounts with one here: what he said, else Beijing's when one of the account's US
    trades is dated on a day without trading in New York, else None: not known."""
    if stock.market != US:
        return {}
    said, found = store.us_days(), {}
    for account in dict.fromkeys(line.account for line in lines if any(_booked(step) for step in line.steps)):
        found[account] = said.get(account) or (SHANGHAI_DAYS if _on_a_closed_day(records, account, clock) else None)
    return found


def _booked(step: Step) -> bool:
    return step.trade and step.change.source == 'ledger'


def _on_a_closed_day(records: Records, account: str, clock: SessionClock) -> bool:
    return any(_booked(step) and not clock.is_trading_day(US, date.fromisoformat(step.day))
               for line in records.lines if line.account == account and _market(line) == US for step in line.steps)


def _market(line: Line) -> Optional[str]:
    try:
        return parse(line.ticker).market
    except InstrumentError:
        return None


def _openings(lines: Iterable[Line]) -> List[dict]:
    """What an account held when its records began: nobody knows since when."""
    found = []
    for line in lines:
        if line.opened is not None:
            day, shares = line.opened, line.opening
        else:
            held = line.holding(line.days[0]) if line.days else None
            day, shares = (line.days[0].date, held.quantity) if held is not None else (None, Decimal(0))
        if shares:
            found.append({'account': line.account, 'day': day, 'shares': exact(shares)})
    return found


# -- what was out at a trade ------------------------------------------------------------------------------------------------------

def _answer_of(stock: _Stock, trade: _Trade, said: Sequence[_Said], found: Sequence[_Report], missing: Sequence[_Said]) -> dict:
    sides = [(item, side(item.at, trade.first, trade.last)) for item in said]
    return {'id': f't:{trade.day}:{trade.side}:{trade.account}', 'day': trade.day, 'first_day': trade.first, 'last_day': trade.last,
            'side': trade.side, 'shares': exact(sum(shares for shares, _ in trade.fills)), 'price': _price(stock, trade.fills),
            'account': trade.account, 'estimated': trade.estimated, 'fills': len(trade.fills),
            'company': _company(trade, sides, found, missing), 'events': _events(trade, sides)}


def _ids(items: Iterable[_Said]) -> List[str]:
    """Newest first."""
    return [_notice_id(item.notice) for item in items][::-1]


def _events(trade: _Trade, sides: Sequence[Tuple[_Said, str]]) -> dict:
    window = _shifted(trade.day, -WINDOW_DAYS)
    known = [item for item, where in sides if where == KNOWN and item.at.session >= window]
    same_day = [item for item, where in sides if where == SAME_DAY]
    after = [item for item, where in sides if where == LATER_SIDE]

    def split(items: Sequence[_Said]) -> Tuple[List[_Said], int]:
        important = [item for item in items if item.notice.level == 1]
        return important, len(items) - len(important)

    (known, known_other), (same_day, same_day_other), (after, after_other) = split(known), split(same_day), split(after)
    return {'known': _ids(known), 'known_other': known_other, 'same_day': _ids(same_day), 'same_day_other': same_day_other,
            'after': len(after), 'after_other': after_other}


def _company(trade: _Trade, sides: Sequence[Tuple[_Said, str]], found: Sequence[_Report], missing: Sequence[_Said]) -> dict:
    """The report in force at the trade and what goes with it; ``report``: its announcement, also where there are no figures."""
    where = {report.period: side(report.at, trade.first, trade.last) for report in found}
    known = {report.period: report for report in found if where[report.period] == KNOWN}
    newest = known[max(known)] if known else None
    if any((not newest or (_period_of(item.notice) or '') > newest.period)
           and side(item.at, trade.first, trade.last) == KNOWN for item in missing):
        newest, known = None, {}
    mates = [report for report in known.values() if newest is not None and report is not newest and report.at == newest.at]
    mate = max(mates, key=lambda report: report.period, default=None)
    important = [item for item, at in sides if at == KNOWN and item.notice.level == 1]
    report = next((item.notice for item in reversed(important) if item.notice.kind == 'R'), None)
    since = newest.since if newest is not None else _since(report) if report is not None else None
    others = [item for item in found if where[item.period] != KNOWN or item is newest]
    latest = max(others, key=lambda item: item.period, default=None)

    def proven(period: Optional[str]) -> Optional[str]:
        other = known.get(period)
        return other.answer['id'] if other is not None and other is not mate and other.proven else None

    return {'known': newest and newest.answer['id'], 'with': mate and mate.answer['id'],
            'before': proven(_period_before(newest.period)) if newest is not None else None,
            'year_ago': proven(_year_ago(newest.period)) if newest is not None else None,
            'newer': _ids(item for item in important if item.notice.kind in 'FK' and since is not None and _since(item.notice) > since),
            'same_day': [item.answer['id'] for item in reversed(found) if where[item.period] == SAME_DAY],
            'latest': latest.answer['id'] if latest is not None and latest is not newest else None,
            'report': _notice_id(report) if report is not None else None}


def _year_ago(period: str) -> str:
    return f'{int(period[:4]) - 1}{period[4:]}'


def _period_before(period: str) -> str:
    """The end of the period of the report that comes directly before it: the quarter's before."""
    return _shifted(f'{period[:5]}{int(period[5:7]) - 2:02d}-01', -1)


# -- the answers ------------------------------------------------------------------------------------------------------------------

def _months_before(day: date, months: int) -> date:
    index = day.year * 12 + day.month - 1 - months
    year, month = index // 12, index % 12 + 1
    return date(year, month, min(day.day, monthrange(year, month)[1]))


def _first_day(today: date, oldest: Optional[str], cover: Optional[str]) -> str:
    """From when on the picture shows something: a year, three when the first trade is older than ``OLD_TRADE`` months, but not (except for
    that one year) from before the list of announcements begins."""
    year, three = ((_months_before(today, months) + timedelta(days=1)).isoformat() for months in (SHORT, LONG))
    if oldest is None or oldest >= _months_before(today, OLD_TRADE).isoformat():
        return year
    return min(year, max(three, cover or three))


def timeline(records: Records, ticker: str, account: Optional[str], clock: SessionClock) -> dict:
    """The answer of ``GET /api/facts/timeline``; ``UnknownAccount`` for an account nobody recorded."""
    if account is not None and account not in records.accounts:
        raise UnknownAccount(account)
    stock, now, today = _stock(records, ticker), clock.now(), clock.local_date()
    lines = [line for line in _lines(records, ticker) if account is None or line.account == account]
    said = [] if stock.kind == FUND else [_Said(notice, _placed(stock, clock, notice.published_at, notice.published_on))
                                          for notice in stock.notices]
    found = _company_reports(stock, clock) if stock.market == CN and stock.kind != FUND else []
    missing, us_days, openings = _without_figures(stock, said, found), _us_days(records, stock, lines, clock), _openings(lines)
    trades = _trades(stock, lines, clock, {name: days for name, days in us_days.items() if days == NEW_YORK})
    cover, levels = _events_cover(stock, now), [item.notice.level for item in said]
    oldest = min([trade.day for trade in trades] + [opening['day'] for opening in openings], default=None)
    return {
        'ticker': stock.ticker, 'name': stock.name, 'market': stock.market, 'kind': stock.kind,
        'from': _first_day(today, oldest, cover['from']), 'to': today.isoformat(), 'rules': {'window_days': WINDOW_DAYS},
        'us_days': us_days, 'openings': openings,
        'lanes': {'company': {'cover': _company_cover(stock, now, found, missing), 'figures': [report.answer for report in found]},
                  'events': {'cover': cover, 'items': [_event(stock, item) for item in said if item.notice.level == 1],
                             'minor': levels.count(2), 'other': sum(level in (0, 3) for level in levels)}},
        'trades': [_answer_of(stock, trade, said, found, missing) for trade in trades]}


def events(records: Records, ticker: str, level: int, after: Optional[str], limit: int, clock: SessionClock) -> dict:
    """One page of the announcements of a level, newest first, below the row ``after`` (its ``id``); ``UnknownNotice`` when there is none."""
    stock, below = _stock(records, ticker), None
    if after is not None:
        below = next((notice.id for notice in stock.notices if _notice_id(notice) == after), None)
        if below is None:
            raise UnknownNotice(after)
    rows, total, more = store.page_of(stock.key, level, below, limit)
    return {'ticker': stock.ticker, 'name': stock.name, 'level': level, 'total': total, 'more': more, 'cover': _events_cover(stock, clock.now()),
            'items': [_event(stock, _Said(row, _placed(stock, clock, row.published_at, row.published_on))) for row in rows]}


def status(records: Records, clock: SessionClock) -> dict:
    """How far the lists of every stock he holds or has traded were read, and when it publishes results next. Not of mainland funds."""
    from core.facts.collect import listings_of
    from core.routines.facts import next_routine
    now, today, stocks, waiting = clock.now(), clock.local_date().isoformat(), [], 0
    for listing in sorted(listings_of(records), key=lambda listing: MARKETS.index(listing.market)):
        stock = _stock(records, listing.key)
        said = [_Said(notice, _placed(stock, clock, notice.published_at, notice.published_on)) for notice in stock.notices
                if stock.market == CN and reports.report_of(notice)]
        found = _company_reports(stock, clock) if stock.market == CN else []
        waiting += stock.covers[SOURCE_DAYS].waiting if stock.market == HK and SOURCE_DAYS in stock.covers else 0
        stocks.append({'ticker': stock.ticker, 'name': stock.name, 'events': _events_cover(stock, now),
                       'company': _company_cover(stock, now, found, _without_figures(stock, said, found)), 'next': _next(stock, today)})
    read = [cover['checked_at'] for stock in stocks for cover in (stock['events'], stock['company']) if cover['checked_at']]
    due = next_routine(clock)
    return {'checked_at': max(read, default=None), 'next_at': due and due.isoformat(), 'waiting_texts': waiting, 'stocks': stocks}


def _next(stock: _Stock, today: str) -> Optional[dict]:
    """The next results. ``day`` is the day booked with the exchange or announced by the company; a booked report is mostly out on the
    evening before it (``brief.expected_on``)."""
    row, before, unread = store.next_day(stock.key, today)
    if row is not None:
        notice = next((notice for notice in stock.notices if notice.source_id == row.source_id), None)
        return {'day': row.day, 'report': reports.REPORT_OF_MONTH.get((row.period_end or '')[5:7]), 'sure': row.sure, 'before': before,
                'url': url_of(notice) if notice is not None else None}
    if unread is not None:
        return {'day': None, 'report': None, 'sure': 'unread', 'before': None, 'url': url_of(unread)}
    return None
