"""core.facts.collect: which listings, in which order, from which day on, what is stored and what waits. Invented accounts and
announcements under public codes, a scripted source, no network."""
import logging
import re
import threading
from datetime import date, datetime, timedelta, timezone

import httpx
import pytest

from core import desk_store
from core.facts import collect, notices, store, web
from core.facts.model import SOURCE_DAYS, SOURCE_FIGURES, SOURCE_NOTICES, Notice
from core.market.calendar import SHANGHAI, SessionClock
from core.provider_errors import ERR_CONNECTION, ERR_PARSE, ERR_PROVIDER, ERR_TIMEOUT
from core.trade_review import ReviewUnavailable
from tests.facts.scripted import NOTICES, TABLES, TEXTS, Source, World
from tests.fakes import build_ledger, opening, position, trade

BANK, OTHER, MAKER, FUND = 'SHA:600036', 'SHA:601166', 'SHE:002594', 'SHA:510300'
BEER, US = 'HKG:00291', 'NASDAQ:NVDA'
ACCOUNT = '保密的账户名'
OLD, OLD_DAY = '示例:关于日常事项的公告', '2025-06-02'            # what every mainland share here once announced: a list of one is never empty


@pytest.fixture(autouse=True)
def desk(tmp_path, monkeypatch):
    monkeypatch.setenv('PORTFOLIO_DIR', str(tmp_path))
    return tmp_path


class Days:
    """The source, the ledger and the days: ``at(moment)`` runs the collection as if it were then. A mainland share has one old paper,
    unless it is among ``silent``."""

    def __init__(self, monkeypatch, directory, *tickers, more=(), since='2026-11-02', silent=()):
        self.world, self.directory = World(), directory
        for ticker in tickers:
            if ticker[:3] in ('SHA', 'SHE') and ticker not in silent:
                self.world.announce(ticker[4:], OLD, f'{OLD_DAY} 18:00')
        self.source = Source(monkeypatch, self.world.answer)
        build_ledger(directory, [opening(ACCOUNT, cash={'CNY': '1000000', 'HKD': '1000000', 'USD': '1000000'}, date=since,
                                         positions=[position(ticker, '731', '12.34') for ticker in tickers]), *more])

    def at(self, moment, evening=True, **options):
        now = datetime.fromisoformat(moment).replace(tzinfo=SHANGHAI)
        self.source.seen.clear()
        self.source.waits.waits.clear()
        with desk_store.pinned_now(now.astimezone(timezone.utc)):
            return collect.run(evening, SessionClock(lambda: now), stop=options.pop('stop', self.source.waits), **options)

    def busy(self, day, *codes):
        """Three papers of that day for each: the next list needs to go back no further."""
        for code in codes * 3:
            self.world.announce(code, OLD, f'{day} 18:00', day)

    def begun(self, host=NOTICES):
        """The codes and first days of the lists asked for, in order."""
        return [(params['stock_list'], params['begin_time']) for params in self.source.asked(host)]


@pytest.fixture
def days(monkeypatch, desk):
    return lambda *tickers, **options: Days(monkeypatch, desk, *tickers, **options)


def cover(key, source=SOURCE_NOTICES):
    return store.covers([key]).get((key, source))


# -- which listings ------------------------------------------------------------------------------------------

def test_held_and_once_traded_listings_but_no_mainland_fund(desk):
    build_ledger(desk, [
        opening('甲', cash={'CNY': '100000', 'HKD': '100000', 'USD': '100000'}, date='2026-11-02',
                positions=[position(BANK, '100', '30'), position(FUND, '100', '4'), position('SHE:159915', '100', '2'),
                           position('HKG:700', '100', '400'), position('HKG:02800', '500', '25')]),
        opening('乙', cash={'USD': '100000'}, date='2026-11-02', positions=[position('HKG:00700', '100', '400'), position(US, '5', '150')]),
        trade('sell', US, '5', '180', currency='USD', account='乙', date='2026-11-04')])
    clock = SessionClock(lambda: datetime(2026, 12, 26, 21, 40, tzinfo=SHANGHAI))
    assert collect.listings(clock) == [
        collect.Listing('HKG:00700', 'HK', True), collect.Listing('HKG:02800', 'HK', True),
        collect.Listing('NASDAQ:NVDA', 'US', False), collect.Listing(BANK, 'CN', True)]


def test_without_stocks_nothing_is_asked_for_and_nothing_stored(monkeypatch, desk):
    source = Source(monkeypatch, World().answer)
    clock = SessionClock(lambda: datetime(2026, 12, 26, 21, 40, tzinfo=SHANGHAI))
    assert collect.run(True, clock) == collect.Result((), (), 0) and source.seen == []
    assert not desk_store.path().exists()


def test_records_that_cannot_be_read_are_the_callers_to_say(monkeypatch, days):
    days = days(BANK)
    monkeypatch.setattr(collect, 'load_records', lambda today: (_ for _ in ()).throw(ReviewUnavailable('账本读不出来')))
    with pytest.raises(ReviewUnavailable):
        days.at('2026-12-26T21:40')
    assert days.source.seen == []


# -- announcements ------------------------------------------------------------------------------------------

def test_the_first_run_reads_three_years_and_the_next_one_three_days(days):
    days = days(BANK, BEER)
    days.world.announce('600036', '示例:2026年度业绩预告', '2026-12-25 19:32')
    days.world.announce('600036', '示例:关于日常事项的公告', '2024-01-05 18:00')
    result = days.at('2026-12-26T21:40')
    assert result == collect.Result((BANK, BEER), (), 3, None)
    first = str(date(2026, 12, 26) - timedelta(days=collect.FIRST_DAYS))
    assert set(days.begun()) == {('600036', first), ('00291', first)} and first < '2023-11-01'
    assert [(n.title, n.kind, n.level) for n in store.notices(BANK)] == [
        (OLD, 'N', 0), (OLD, 'N', 0), ('示例:2026年度业绩预告', 'F', 1)]
    assert (cover(BANK).first_day, cover(BANK).last_day, cover(BANK).problem) == (first, '2026-12-26', None)
    days.world.announce('00291', '盈利警告', '2026-12-26 22:10', '2026-12-26')
    result = days.at('2026-12-27T08:15', evening=False)
    assert result.new == 1 and result.unread == ()
    assert dict(days.begun()) == {'600036': '2024-01-06', '00291': str(date.fromisoformat(first) + timedelta(days=1))}, (
        'back to the third newest known; of the other nothing is known')
    days.busy('2026-12-27', '600036', '00291')
    days.at('2026-12-27T21:40')
    days.at('2026-12-28T08:15', evening=False)
    assert {begin for _, begin in days.begun()} == {'2026-12-24'}, 'three days before the one it is complete to'
    assert (cover(BEER).first_day, cover(BEER).last_day) == (first, '2026-12-28')
    assert days.at('2026-12-28T21:40').new == 0, 'what is known is not new again'


def test_when_the_source_is_down_it_is_asked_twice_and_then_left_alone(days):
    days = days(BANK, OTHER, BEER)
    days.world.down[NOTICES] = httpx.ConnectError('no route')
    result = days.at('2026-12-26T21:40')
    assert result.read == () and len(result.unread) == 3 and result.problem == ERR_CONNECTION
    assert len(days.begun()) == 2, 'one try and one more, for all three listings together'
    assert {cover(key).problem for key in (BANK, OTHER, BEER)} == {ERR_CONNECTION} and cover(BANK).last_day is None
    assert len(days.source.asked(TABLES)) == 2, 'another host is asked all the same: the bookings of two companies, and no figures'
    result = days.at('2026-12-26T21:55')
    assert result.read == () and len(days.begun()) == 1, 'the next run begins with a single request'
    days.world.down.clear()
    assert len(days.at('2026-12-26T22:25').read) == 3 and cover(BANK).problem is None and cover(BANK).last_day == '2026-12-26'


def test_what_was_not_read_comes_first_next_time(days):
    days = days(BANK, BEER, OTHER, more=[trade('sell', BANK, '731', '35', account=ACCOUNT, date='2026-11-03')])
    days.busy('2026-12-23', '600036', '601166', '00291')
    assert [code for code, _ in _one_each(days.at('2026-12-24T21:40'), days)] == ['00291', '601166', '600036'], 'what he holds before what he sold'
    seen = []

    def dies_after_one(host, params):
        if host == NOTICES:
            seen.append(params)
            if len(seen) > 1:
                return httpx.ReadTimeout('late')
        return days.world.answer(host, params)
    days.source.answer = dies_after_one
    result = days.at('2026-12-25T21:40')
    assert result.read == (BEER,) and result.unread == (OTHER, BANK) and result.problem == ERR_TIMEOUT
    days.source.answer = days.world.answer
    result = days.at('2026-12-26T21:40')
    assert [code for code, _ in days.begun()] == ['601166', '600036', '00291'] and result.unread == ()
    assert dict(days.begun()) == {'601166': '2026-12-21', '600036': '2026-12-21', '00291': '2026-12-22'}, 'each from its own day on'


def _one_each(result, days):
    assert result.unread == ()
    return days.begun()


def test_days_off_leave_no_hole(days):
    days = days(BANK)
    days.busy('2026-12-09', '600036')
    days.at('2026-12-10T21:40')
    missed = days.world.announce('600036', '示例:关于收到问询函的公告', '2026-12-15 20:31')
    result = days.at('2026-12-26T21:40')
    assert days.begun() == [('600036', '2026-12-07')] and result.new == 1
    assert store.notices(BANK)[-1].source_id == missed and cover(BANK).last_day == '2026-12-26'


def test_an_incomplete_answer_is_kept_but_the_day_stays_and_is_asked_for_again(days):
    days = days(BANK)
    days.busy('2026-12-19', '600036')
    days.at('2026-12-20T21:40')
    days.world.announce('600036', '示例:关于回购公司股份方案的公告', '2026-12-21 18:00')
    whole = days.world.answer
    days.source.answer = lambda host, params: whole(host, params) if host != NOTICES else {
        'data': {'list': whole(host, params)['data']['list'], 'total_hits': 9}}
    result = days.at('2026-12-21T21:40')
    assert result.unread == (BANK,) and result.new == 1 and result.problem == ERR_PARSE
    assert (cover(BANK).last_day, cover(BANK).problem) == ('2026-12-20', ERR_PARSE)
    days.source.answer = whole
    days.at('2026-12-28T21:40')
    assert days.begun() == [('600036', '2026-12-17')] and cover(BANK).last_day == '2026-12-28', 'a hole is never closed by later days'


def blank(host, params):
    return {'data': {'list': [], 'total_hits': 0}} if host == NOTICES else None


def test_an_empty_list_is_never_an_answer_however_long_it_lasts(days):
    """A source in trouble gives one with status 200. It used to be believed after four days, or at once of a company that had not
    announced anything in the last three, and what came out meanwhile was never asked for again."""
    days = days(BANK, OTHER)
    days.world.announce('600036', OLD, '2026-12-18 18:00')
    days.at('2026-12-24T21:40')
    whole = days.source.answer
    days.source.answer = lambda host, params: blank(host, params) or whole(host, params)
    lost = [days.world.announce('600036', '示例:关于收到行政处罚决定书的公告', '2026-12-25 18:30'),
            days.world.announce('601166', '示例:2026年度业绩预亏公告', '2026-12-25 22:30')]
    for day in (25, 26, 27, 28, 29, 30, 31):
        result = days.at(f'2026-12-{day}T21:40')
        assert (result.read, len(result.unread), result.problem) == ((), 2, ERR_PARSE)
        assert {(cover(key).last_day, cover(key).last_ok[:10]) for key in (BANK, OTHER)} == {('2026-12-24', '2026-12-24')}
    days.source.answer = whole
    assert days.at('2027-01-08T21:40').new == 2
    assert {store.notices(BANK)[-1].source_id, store.notices(OTHER)[-1].source_id} == set(lost), 'the days were still to be read'


def test_a_list_goes_back_over_three_known_ones_so_that_the_source_may_take_one_back(days):
    days = days(BANK)
    for day in ('2026-12-01', '2026-12-08', '2026-12-15', '2026-12-16'):
        days.world.announce('600036', OLD, f'{day} 18:00', day)
    days.at('2026-12-24T21:40')
    days.world.lists['600036'].pop()
    assert days.at('2026-12-25T21:40').read == (BANK,) and days.begun() == [('600036', '2026-12-08')], 'and it is one request'


def test_a_list_that_has_never_had_anything(days):
    """Of a fund abroad that is the truth. Of a mainland share it is not, and beside a list that lost what it had it is not believed."""
    days = days(BANK, BEER, US)
    assert days.at('2026-12-26T21:40').read == (BANK, BEER, US) and days.at('2026-12-27T21:40').read == (BANK, BEER, US)
    assert set(days.begun()) == {('600036', '2025-06-03'), ('00291', '2023-10-26'), ('NVDA', '2026-12-22'), ('NVDA', '2023-10-25')}, (
        'all of it is asked for again while nothing is known')
    late = days.world.announce('00291', '盈利警告', '2026-11-20 17:48', '2026-11-20')
    days.at('2026-12-28T21:40')
    assert [n.source_id for n in store.notices(BEER)] == [late], 'an empty first answer that was wrong is made good'
    days.world.lists.clear()
    result = days.at('2026-12-29T21:40')
    assert result.read == () and len(result.unread) == 3 and cover(US).problem == ERR_PARSE and cover(US).last_day == '2026-12-28'


def test_a_mainland_share_without_any_announcement_was_not_read(days):
    days = days(BANK, BEER, silent=[BANK])
    result = days.at('2026-12-26T21:40')
    assert result.read == () and result.problem == ERR_PARSE and cover(BANK).last_ok is None


def test_new_york_is_asked_for_a_longer_list_only_when_the_short_one_is_empty(days):
    """A bank there files a hundred papers a day that are not stored: going back to a known one would be dozens of requests."""
    days = days(US)
    days.world.announce('NVDA', 'Quarterly report', '2026-11-20 05:30', '2026-11-19', types=[('012001', '10-Q')])
    days.at('2026-12-26T21:40')
    days.world.announce('NVDA', 'Statement of changes', '2026-12-26 05:00', '2026-12-25', types=[('012002', '4')])
    assert days.at('2026-12-27T21:40').read == (US,) and [begin for _, begin in days.begun()] == ['2026-12-22']
    days.world.lists['NVDA'].pop()
    assert days.at('2027-01-05T21:40').read == (US,) and [begin for _, begin in days.begun()] == ['2026-12-23', '2026-11-18']
    days.world.lists.clear()
    assert days.at('2027-01-06T21:40').unread == (US,)


def test_a_second_attempt_asks_only_for_what_the_first_one_left(days):
    days = days(BANK, OTHER, BEER)
    days.at('2026-12-24T21:40')
    dies, whole = iter([None]), days.world.answer
    days.source.answer = lambda host, params: whole(host, params) if host != NOTICES or next(dies, 1) is None else httpx.Response(503)
    since = datetime(2026, 12, 25, 21, 40, tzinfo=SHANGHAI)
    first = days.at('2026-12-25T21:40', since=since)
    assert (len(first.read), len(first.unread), first.problem) == (1, 2, ERR_PROVIDER)
    days.source.answer = whole
    second = days.at('2026-12-25T21:56', since=since)
    assert len(days.begun()) == 2 and f'{first.read[0]}'[4:] not in dict(days.begun()) and set(second.read) == {BANK, OTHER, BEER}
    assert len(tables(days, 'RPT_PUBLIC_BS_APPOIN')) == 0, 'the bookings were read as well'
    assert len(days.at('2026-12-26T08:15', evening=False, since=since + timedelta(hours=10, minutes=35)).read) == 3 == len(days.begun())


def test_a_us_bank_waits_for_the_evening_the_first_time(days, monkeypatch):
    days = days(BANK, 'NYSE:JPM')
    monkeypatch.setattr(notices, 'MANY_ROWS', 150)
    for number in range(200):
        days.world.announce('JPM', 'Prospectus', f'{date(2026, 12, 26) - timedelta(days=number)} 05:00', types=[('012020', '424B2')])
    result = days.at('2026-12-26T08:15', evening=False)
    assert result.unread == ('NYSE:JPM',) and result.problem is None and cover('NYSE:JPM').waiting == 1
    assert days.at('2026-12-26T21:40').unread == () and days.begun()[0][0] == 'JPM', 'then it is the first'
    assert (cover('NYSE:JPM').first_day, cover('NYSE:JPM').last_day, cover('NYSE:JPM').waiting) == ('2026-10-27', '2026-12-26', 0)
    assert store.notices('NYSE:JPM') == []
    assert days.at('2026-12-27T08:15', evening=False).unread == ()


def test_new_rules_label_what_is_stored_anew(days):
    days = days(BANK)
    store.save_notices([Notice(BANK, SOURCE_NOTICES, 'AN1', '示例:2026年度业绩预告', (), None, None, '2026-01-20', None, 'N', 0)])
    days.at('2026-12-26T21:40')
    assert (store.notices(BANK)[-1].kind, store.notices(BANK)[-1].level) == ('F', 1), 'it was stored by the first rules'
    store.save_notices([Notice(BANK, SOURCE_NOTICES, 'AN2', '示例:2026年度业绩预告', (), None, None, '2026-01-21', None, 'N', 0)])
    days.at('2026-12-27T21:40')
    assert store.notices(BANK)[-1].kind == 'N', 'the same version changes nothing'


# -- results days --------------------------------------------------------------------------------------------

def booking(day, changed=None, published=None):
    return {'REPORT_DATE': '2026-12-31 00:00:00', 'FIRST_APPOINT_DATE': f'{day} 00:00:00',
            'FIRST_CHANGE_DATE': changed and f'{changed} 00:00:00', 'ACTUAL_PUBLISH_DATE': published and f'{published} 00:00:00'}


def tables(days, report):
    return [params['filter'] for params in days.source.asked(TABLES) if params['reportName'] == report]


def test_bookings_are_read_every_day_in_their_season_and_else_once_a_week(days):
    days = days(BANK, BEER, US)
    days.world.bookings['600036'] = [booking('2027-03-27')]
    asked = {}
    for day in ('2026-12-26', '2026-12-27', '2027-01-01', '2027-01-02', '2027-01-03', '2027-05-03', '2027-05-06', '2027-05-10'):
        days.at(f'{day}T08:15', evening=False)
        asked[day] = len(tables(days, 'RPT_PUBLIC_BS_APPOIN'))
        days.at(f'{day}T21:40')
        assert tables(days, 'RPT_PUBLIC_BS_APPOIN') == [], 'once a day is enough'
    assert asked == {'2026-12-26': 1, '2026-12-27': 0, '2027-01-01': 1, '2027-01-02': 1, '2027-01-03': 1, '2027-05-03': 1,
                     '2027-05-06': 0, '2027-05-10': 1}, 'and only for the mainland company'


def test_a_changed_booking_and_the_day_before_it(days):
    days = days(BANK)
    days.world.bookings['600036'] = [booking('2027-03-27')]
    days.at('2027-01-15T08:15', evening=False)
    assert store.next_day(BANK, '2027-01-15')[0].day == '2027-03-27'
    days.world.bookings['600036'] = [booking('2027-03-27', '2027-04-15')]
    days.at('2027-01-16T08:15', evening=False)
    day, before, unread = store.next_day(BANK, '2027-01-16')
    assert (day.day, day.sure, before, unread) == ('2027-04-15', 'booked', '2027-03-27', None)
    days.world.bookings['600036'] = [booking('2027-03-27', '2027-04-15', '2027-04-15')]
    days.at('2027-04-15T21:40')
    assert store.next_day(BANK, '2027-04-15')[0] is None, 'it is out'


def test_tables_that_do_not_answer_do_not_make_the_run_fail(days):
    days = days(BANK, OTHER)
    days.world.down[TABLES] = httpx.Response(503)
    result = days.at('2027-01-15T21:40')
    assert len(result.read) == 2 and result.problem is None
    assert len(days.source.asked(TABLES)) == 2 and cover(BANK, SOURCE_DAYS).problem == ERR_PROVIDER
    assert cover(BANK, SOURCE_FIGURES).problem == ERR_PROVIDER, 'the figures come from the same host'
    days.world.down.clear()
    days.at('2027-01-15T21:55')
    assert cover(BANK, SOURCE_DAYS).problem is None and cover(BANK, SOURCE_FIGURES).problem is None


def test_the_day_of_a_hong_kong_company_comes_from_the_text_of_its_notice(days):
    days = days(BEER, BANK)
    source_id = days.world.meeting('00291', '2027-01-20 17:03', date(2027, 2, 3))
    days.at('2027-01-20T21:40')
    day, before, unread = store.next_day(BEER, '2027-01-20')
    assert (day.day, day.sure, day.source_id, unread) == ('2027-02-03', 'announced', source_id, None)
    assert [params['art_code'] for params in days.source.asked(TEXTS)] == [source_id]
    days.at('2027-01-21T21:40')
    assert days.source.asked(TEXTS) == [], 'a text is read once'


def test_a_morning_reads_no_texts_and_no_figures(days):
    days = days(BEER, BANK)
    days.world.meeting('00291', '2027-01-20 17:03', date(2027, 2, 3))
    days.at('2027-01-21T08:15', evening=False)
    assert days.source.asked(TEXTS) == [] and tables(days, 'RPT_LICO_FN_CPD') == [] and store.next_day(BEER, '2027-01-21')[2] is not None


def test_a_notice_whose_text_is_refused_stays_and_goes_first(days):
    others = [f'HKG:{number:05d}' for number in range(1, 5)]
    days = days(BEER, *others)
    refused = days.world.meeting('00291', '2027-01-20 17:03', date(2027, 2, 3))
    days.world.down[TEXTS] = httpx.ConnectError('reset')
    result = days.at('2027-01-20T21:40')
    assert result.unread == () and len(days.source.asked(TEXTS)) == 2 and cover(BEER, SOURCE_DAYS).waiting == 1
    assert store.next_day(BEER, '2027-01-20')[2].source_id == refused
    for key in others:
        days.world.meeting(key[4:], '2027-01-21 17:03', date(2027, 2, 9))
    days.at('2027-01-21T21:40')
    assert [params['art_code'] for params in days.source.asked(TEXTS)] == [refused], 'one request to a host that was silent'
    days.world.down.clear()
    days.at('2027-01-22T21:40')
    asked = [params['art_code'] for params in days.source.asked(TEXTS)]
    assert len(asked) == 5 and asked[0] == refused and cover(BEER, SOURCE_DAYS).waiting == 0
    assert store.next_day(BEER, '2027-01-22')[0].day == '2027-02-03'


def test_at_most_twenty_texts_a_run_and_the_rest_the_next_evening(days):
    keys = [f'HKG:{number:05d}' for number in range(1, 24)]
    days = days(*keys)
    for key in keys:
        days.world.meeting(key[4:], '2027-01-20 17:03', date(2027, 2, 9))
    days.at('2027-01-20T21:40')
    assert len(days.source.asked(TEXTS)) == 20
    left = [key for key in keys if store.next_day(key, '2027-01-20')[2]]
    assert len(left) == 3 and all(cover(key, SOURCE_DAYS).waiting == 1 for key in left)
    days.at('2027-01-21T21:40')
    assert len(days.source.asked(TEXTS)) == 3 and not [key for key in keys if store.next_day(key, '2027-01-21')[2]]


def test_a_text_without_a_day_or_with_an_impossible_one_is_not_asked_for_again(days):
    days = days(BEER, 'HKG:00700')
    days.world.meeting('00291', '2027-01-20 17:03', None)
    days.world.meeting('00700', '2027-01-20 17:03', date(2027, 1, 19))
    for day in ('2027-01-20', '2027-01-21'):
        days.at(f'{day}T21:40')
        assert len(days.source.asked(TEXTS)) == (2 if day == '2027-01-20' else 0)
        assert all(store.next_day(key, day)[:2] == (None, None) and store.next_day(key, day)[2] for key in (BEER, 'HKG:00700'))


def test_a_notice_whose_text_is_not_there_yet_is_looked_at_for_some_days(days):
    days = days(BEER)
    source_id = days.world.meeting('00291', '2027-01-20 17:03', date(2027, 2, 3))
    text, days.world.texts[source_id] = days.world.texts[source_id], ''
    days.at('2027-01-20T21:40')
    assert store.page(source_id, 1) is None and cover(BEER, SOURCE_DAYS).waiting == 1
    days.world.texts[source_id] = text
    days.at('2027-01-21T21:40')
    assert store.next_day(BEER, '2027-01-21')[0].day == '2027-02-03'
    later = days.world.meeting('00291', '2027-03-01 17:03', date(2027, 3, 20))
    days.world.texts[later] = ' '
    asked = 0
    for day in range(1, 9):
        days.at(f'2027-03-{day:02d}T21:40')
        asked += len(days.source.asked(TEXTS))
    assert asked == 4 and store.page(later, 1) == ' ', 'then it is one without a text'


def test_a_notice_nobody_has_to_read_any_more_does_not_wait_for_ever(days):
    days = days(BEER)
    days.world.meeting('00291', '2027-01-20 17:03', date(2027, 2, 3))
    days.world.down[TEXTS] = httpx.ConnectError('reset')
    days.at('2027-01-20T21:40')
    days.world.announce('00291', '截至二零二六年十二月三十一日止年度之全年业绩公告', '2027-02-03 12:19', '2027-02-03', [('011001003005', '末期業績')])
    days.at('2027-02-03T21:40')
    assert cover(BEER, SOURCE_DAYS).waiting == 0 and cover(BEER, SOURCE_DAYS).problem is None and days.source.asked(TEXTS) == []


# -- figures ------------------------------------------------------------------------------------------------

def results(period, noticed, touched=None, revenue=100, growth=5):
    return {'REPORTDATE': f'{period} 00:00:00', 'NOTICE_DATE': f'{noticed} 00:00:00', 'UPDATE_DATE': f'{touched or noticed} 00:00:00',
            'TOTAL_OPERATE_INCOME': revenue, 'YSTZ': growth, 'PARENT_NETPROFIT': 10, 'SJLTZ': 6}


def revenue(key=BANK):
    return [f for f in store.figures(key) if f.metric == 'revenue']


def test_the_table_is_read_the_first_evening_then_weekly_and_when_a_report_is_new(days):
    days = days(BANK, BEER, US)
    old = days.world.report('600036', 'q3', '2026-10-30 17:55')
    days.world.figures['600036'] = [results('2026-09-30', '2026-10-31'), results('2025-09-30', '2025-10-30', '2026-10-31')]
    asked = {}
    for day in ('2026-12-26', '2026-12-27', '2027-01-02', '2027-01-03'):
        days.at(f'{day}T21:40')
        asked[day] = tables(days, 'RPT_LICO_FN_CPD')
    assert asked == {'2026-12-26': ['(SECURITY_CODE="600036")'], '2026-12-27': [], '2027-01-02': ['(SECURITY_CODE="600036")'], '2027-01-03': []}
    assert [(f.period_end, f.grade, f.published_at, f.source_id) for f in revenue()] == [
        ('2025-09-30', 'later', None, None), ('2026-09-30', 'untouched', '2026-10-30T17:55:00+08:00', old)]
    new = days.world.report('600036', 'fy', '2027-01-04 18:27')
    days.at('2027-01-04T21:40')
    assert len(tables(days, 'RPT_LICO_FN_CPD')) == 1 and len(revenue()) == 2, 'the report is out, its row is not there yet'
    days.world.figures['600036'].insert(0, results('2026-12-31', '2027-01-05'))
    days.at('2027-01-05T21:40')
    assert len(tables(days, 'RPT_LICO_FN_CPD')) == 1 and revenue()[-1].source_id == new
    days.at('2027-01-06T21:40')
    assert tables(days, 'RPT_LICO_FN_CPD') == [], 'now it is there'


def test_every_version_of_a_row_is_kept(days):
    days = days(BANK, since='2026-08-03')
    days.world.report('600036', 'h1', '2026-08-28 18:27')
    days.world.figures['600036'] = [results('2026-06-30', '2026-08-29', growth=17)]
    days.at('2026-09-01T21:40')
    days.world.figures['600036'] = [results('2026-06-30', '2026-08-29', '2026-09-03', revenue=104, growth=22)]
    days.at('2026-09-08T21:40')
    assert [(f.grade, f.growth, f.touched_on) for f in revenue()] == [('untouched', '17', '2026-08-29'), ('later', '22', '2026-09-03')]
    assert {f.published_at for f in revenue()} == {'2026-08-28T18:27:00+08:00'}


def test_a_new_row_waits_for_its_report_and_figures_wait_for_the_announcements(days):
    days = days(BANK)
    days.world.figures['600036'] = [results('2026-12-31', '2027-01-05'), results('2023-12-31', '2024-03-26', '2025-03-26')]
    days.world.down[NOTICES] = httpx.ConnectError('no route')
    days.at('2027-01-04T21:40')
    assert tables(days, 'RPT_LICO_FN_CPD') == [] and store.figures(BANK) == []
    days.world.down.clear()
    days.at('2027-01-05T21:40')
    assert [f.period_end for f in revenue()] == ['2023-12-31'], 'stored now, the new one would never get its time and link'
    source_id = days.world.report('600036', 'fy', '2027-01-04 23:50')
    days.at('2027-01-06T21:40')
    assert [(f.period_end, f.source_id) for f in revenue()] == [('2023-12-31', None), ('2026-12-31', source_id)]


# -- what leaves the machine, and what the log holds ----------------------------------------------------------

ALLOWED = {
    NOTICES: {'sr': '-1', 'page_size': '100', 'page_index': r'\d{1,2}', 'ann_type': '[AHU]', 'client_source': 'web',
              'stock_list': r'\d{5,6}|NVDA', 'begin_time': r'\d{4}-\d\d-\d\d', 'end_time': r'\d{4}-\d\d-\d\d', 'f_node': '0', 's_node': '0'},
    TABLES: {'reportName': 'RPT_[A-Z_]+', 'columns': '[A-Z_,]+', 'filter': r'\(SECURITY_CODE="\d{6}"\)', 'pageNumber': '1',
             'pageSize': r'\d{1,2}', 'sortTypes': '-1', 'sortColumns': 'REPORT_?DATE', 'source': 'WEB', 'client': 'WEB'},
    TEXTS: {'art_code': r'AN\d+', 'client_source': 'web', 'page_index': '1'},
}


def test_requests_have_codes_and_days_and_the_log_has_numbers_only(days, caplog):
    days = days(BANK, MAKER, BEER, US)
    days.world.meeting('00291', '2027-01-20 17:03', date(2027, 2, 3))
    days.world.announce('600036', '示例:一个不寻常的标题', '2027-01-20 18:00')
    with caplog.at_level(logging.DEBUG, 'core'):
        days.at('2027-01-20T21:40')
        requests = list(days.source.seen)
        days.world.down[TABLES] = httpx.Response(500)
        days.at('2027-01-28T21:40')
    assert {host for host, _, _, _ in requests} == set(ALLOWED)
    for host, params, headers, _ in requests:
        assert set(params) == set(ALLOWED[host])
        for name, value in params.items():
            assert re.fullmatch(ALLOWED[host][name], value), (name, value)
        assert headers['user-agent'] == 'reports-reader/1.0'
    assert '4 listings read, 0 not, 4 new announcements' in caplog.text
    for word in ('600036', '002594', '00291', 'NVDA', '不寻常', '董事会', ACCOUNT, '731', '12.34'):
        assert word not in caplog.text, word


def test_a_run_that_is_stopped_ends_at_its_next_request_and_keeps_what_it_has(days):
    days = days(BANK, OTHER, BEER)
    days.world.announce('00291', '盈利警告', '2026-12-25 17:48', '2026-12-25')
    stop = threading.Event()

    def stopped_after_the_first(host, params):
        stop.set()
        return days.world.answer(host, params)
    days.source.answer = stopped_after_the_first
    with pytest.raises(web.Stopped):
        days.at('2026-12-26T21:40', stop=stop)
    assert len(days.source.seen) == 1 and len(store.covers()) == 1


def test_two_runs_do_not_overlap(days):
    days = days(BANK)
    began, release, order = threading.Event(), threading.Event(), []

    def slow(host, params):
        order.append(threading.current_thread().name)
        began.set()
        release.wait(5)
        return days.world.answer(host, params)
    days.source.answer = slow
    clock = SessionClock(lambda: datetime(2026, 12, 26, 21, 40, tzinfo=SHANGHAI))
    threads = [threading.Thread(target=collect.run, args=(evening, clock), kwargs={'stop': days.source.waits}, name=name)
               for evening, name in ((False, 'morning'), (True, 'evening'))]
    threads[0].start()
    assert began.wait(5)
    threads[1].start()
    release.set()
    for thread in threads:
        thread.join(10)
    assert {'morning', 'evening'} == set(order) and 'morning' not in order[order.index('evening'):], 'one after the other'
