"""买卖当时 as the page gets it (``core.facts.timeline``): from the rows behind ``facts.json`` comes ``facts.json``, what must hold in every
answer, nothing from the future, and the cases that file does not have. No network, no clock."""
import copy
import random
from dataclasses import replace
from datetime import date, datetime, timedelta

import pytest

from core import desk_store, trade_review
from core.facts import reports, store, timeline
from core.facts.model import (LATER, PROFIT, REPORT_TYPES, REVENUE, SOURCE_FIGURES, SOURCE_NOTICES, UNTOUCHED, Figure, Notice)
from core.market.calendar import SHANGHAI, ZONES, SessionClock
from core.market.instruments import parse
from core.provider_errors import ERR_CONNECTION
from tests.facts.timeline_rows import CLOCK, CN, ETF, HK, LONG, NOW, US, fill_records, fill_store, fixture
from tests.fakes import build_ledger, opening, position, trade
from tests.test_portfolio_days import group, write_snapshot

STOCK, FUND, SOFTWARE = 'SHA:600001', 'SHA:510300', 'NASDAQ:EXMP'
CODES = {kind: code for code, kind in REPORT_TYPES.items()}


@pytest.fixture
def desk(tmp_path, monkeypatch):
    monkeypatch.setenv('PORTFOLIO_DIR', str(tmp_path))
    for name in ('TRACKER_DEMO_MODE', 'TRACKER_FACTS', 'TRACKER_QUOTE_SOURCE'):
        monkeypatch.delenv(name, raising=False)
    return tmp_path


def records(day=NOW.date().isoformat()):
    return trade_review.load_records(day)


def clock(moment):
    return SessionClock(lambda: datetime.fromisoformat(moment).replace(tzinfo=SHANGHAI))


def ask(ticker=STOCK, account=None, moment='2026-12-25 22:00'):
    answer = timeline.timeline(records(moment[:10]), ticker, account, clock(moment))
    must_hold(answer)
    return answer


# -- the contract with the page ---------------------------------------------------------------------------------------------------

def test_from_the_rows_behind_the_contract_comes_the_contract(desk):
    fill_records(desk)
    fill_store()
    want = settled(fixture())
    got = {'timeline': timeline.timeline(records(), CN, None, CLOCK), 'timeline_hk': timeline.timeline(records(), 'HKG:9999', None, CLOCK),
           'timeline_us': timeline.timeline(records(), US, LONG, CLOCK), 'timeline_fund': timeline.timeline(records(), ETF, None, CLOCK),
           'events': timeline.events(records(), CN, 2, None, 2, CLOCK), 'status': timeline.status(records(), CLOCK)}
    store.say_us_days(LONG, 'new_york')
    got['timeline_us_said'] = timeline.timeline(records(), US, None, CLOCK)
    for name, answer in got.items():
        for part in {**answer, **want[name]}:
            assert answer[part] == want[name][part], f'{name}: {part}'
        if 'trades' in answer:
            must_hold(answer)


def settled(answers):
    """The contract with what a real store cannot give: a link is made of the listing's code, a stop is called a stop, and the
    37 other announcements between the third and the fourth trade are all within 60 days of the fourth."""
    text = copy.deepcopy(answers)
    for part in ('timeline', 'events'):
        items = text[part]['items'] if part == 'events' else [*text[part]['lanes']['events']['items'], *text[part]['lanes']['company']['figures']]
        for item in items:
            item['url'] = item['url'].replace('/000000/', '/DEMO1/')
            if item.get('kind') == 'S':
                item['label'] = '停复牌'
    text['timeline']['trades'][3]['events']['known_other'] = 37
    return text


def side_of(item, trade_):
    """The page's own two comparisons, on strings."""
    session = item['at']['session']
    if trade_['first_day'] and (session < trade_['first_day'] or session == trade_['first_day'] and item['at']['part'] == 'before'):
        return 'known'
    return 'later' if session > trade_['last_day'] else 'same_day'


def must_hold(answer):
    figures, items = answer['lanes']['company']['figures'], answer['lanes']['events']['items']
    ids = {item['id']: item for item in figures + items}
    assert len(ids) == len(figures) + len(items) and all(item['level'] == 1 for item in items)
    for own in answer['trades']:
        assert (own['first_day'] or '') <= own['day'] <= own['last_day'] and own['fills'] >= 1
        company, events = own['company'], own['events']
        named = [company[part] for part in ('known', 'with', 'before', 'year_ago', 'latest', 'report') if company[part]]
        assert all(name in ids for name in [*named, *company['newer'], *company['same_day'], *events['known'], *events['same_day']])
        since = (date.fromisoformat(own['day']) - timedelta(days=60)).isoformat()
        assert events['known'] == [item['id'] for item in reversed(items) if side_of(item, own) == 'known' and item['at']['session'] >= since]
        assert events['same_day'] == [item['id'] for item in reversed(items) if side_of(item, own) == 'same_day']
        assert events['after'] == sum(side_of(item, own) == 'later' for item in items)
        assert all(side_of(ids[company[part]], own) == 'known' for part in ('known', 'with', 'before', 'year_ago', 'report') if company[part])
        assert all(side_of(ids[name], own) == 'known' for name in company['newer'])
        assert company['same_day'] == [item['id'] for item in reversed(figures) if side_of(item, own) == 'same_day']
        for part in ('before', 'year_ago'):
            assert not company[part] or {ids[company[part]][metric]['grade'] for metric in (REVENUE, PROFIT)} != {LATER}
        assert not company['with'] or ids[company['with']]['at'] == ids[company['known']]['at']


# -- invented rows ----------------------------------------------------------------------------------------------------------------

def bought(*days, ticker=STOCK, account=LONG, currency='CNY', kind='buy', shares='100', price='10'):
    return [trade(kind, ticker, shares, price, currency=currency, account=account, date=day) for day in days]


def book(directory, *events, accounts=(LONG,), opened='2025-01-02', held=()):
    build_ledger(directory, [*(opening(account, cash={'CNY': '1000000', 'USD': '100000', 'HKD': '100000'}, date=opened,
                                       positions=[position(ticker, '300', '10') for ticker in held]) for account in accounts), *events])


def paper(when, title='示例公告', kind='N', level=0, *, ticker=STOCK, codes=('x',), form=None, formal=None, n=0):
    """An announcement, published at ``when`` on its exchange's clock."""
    paper.number += 1
    moment = datetime.fromisoformat(when).replace(tzinfo=ZONES[parse(ticker).market]).astimezone(SHANGHAI)
    on = moment.date()
    return Notice(ticker, SOURCE_NOTICES, f'AN{on:%Y%m%d}{n or paper.number:010d}', title, tuple(codes), form, moment.isoformat(), on.isoformat(),
                  formal or (on + timedelta(days=1)).isoformat(), kind, level)


paper.number = 0


def report(sort, when, **more):
    return paper(when, f'示例报告 {sort}', 'R', 1, codes=(CODES[sort],), **more)


def numbers(period, printed, formal, grade=UNTOUCHED, *, touched=None, value='100', metric=REVENUE):
    return Figure(STOCK, metric, f'{period[:4]}-01-01', period, value, None, printed, 'CNY', None, formal, grade, SOURCE_FIGURES, None, touched or formal)


def keep(notices=(), figures=(), *, ticker=STOCK, read='2026-12-25', at='2026-12-25 21:45', ok=True, first='2025-01-01', cover=True):
    """One evening's look: announcements first, then the table, joined to them as ``core.facts.collect`` does."""
    with desk_store.pinned_now(datetime.fromisoformat(at).replace(tzinfo=SHANGHAI)):
        store.save_notices(notices)
        store.save_figures(reports.match(figures, store.notices(ticker)))
        if cover:
            store.save_cover(ticker, SOURCE_NOTICES, first=first, last=read, ok=ok, problem=None if ok else ERR_CONNECTION)
            if parse(ticker).market == 'CN':
                store.save_cover(ticker, SOURCE_FIGURES, last=read, ok=ok, problem=None if ok else ERR_CONNECTION)


def company(answer, at=0):
    return answer['trades'][at]['company']


# -- the company at a trade -------------------------------------------------------------------------------------------------------

def test_two_reports_of_one_evening_and_the_quarter_after(desk):
    book(desk, *bought('2026-04-27', '2026-04-28', '2026-08-31', '2027-04-29'))
    keep([report('q3', '2025-10-30 18:00'), report('fy', '2026-04-27 20:05'), report('q1', '2026-04-27 20:06'), report('h1', '2026-08-28 20:00'),
          report('q1', '2027-04-28 20:00')],
         [numbers('2025-09-30', '30.9', '2025-10-31', LATER, touched='2026-10-30'), numbers('2025-12-31', '27.8', '2026-04-28'),
          numbers('2026-03-31', '24.0', '2026-04-28'), numbers('2026-06-30', '17.2', '2026-08-29'), numbers('2027-03-31', '9.9', '2027-04-29')],
         read='2027-05-10', at='2027-05-10 21:45')
    before, evening, autumn, year_later = (company(ask(moment='2027-05-10 22:00'), n) for n in range(4))
    assert (before['known'], before['before'], before['latest']) == ('f:2025-09-30', None, 'f:2027-03-31')
    assert (evening['known'], evening['with'], evening['before'], evening['year_ago']) == ('f:2026-03-31', 'f:2025-12-31', None, None)
    assert (autumn['known'], autumn['with'], autumn['before']) == ('f:2026-06-30', None, 'f:2026-03-31')
    assert (year_later['known'], year_later['before'], year_later['year_ago'], year_later['latest']) == ('f:2027-03-31', None, 'f:2026-03-31', None), \
        'the report before it would be the annual one, which is not there: the one before that is not called the last one'


def test_the_annual_report_alone_and_three_reports_on_one_day(desk):
    book(desk, *bought('2026-04-01', '2026-06-02'))
    keep([report('fy', '2026-03-27 20:00'), report('q1', '2026-06-01 19:00'), report('q3', '2026-06-01 19:01', formal='2026-06-03'),
          report('h1', '2026-06-01 19:02')],
         [numbers('2025-12-31', '27.8', '2026-03-28'), numbers('2026-03-31', '24.0', '2026-06-02'), numbers('2025-09-30', '3.0', '2026-06-03'),
          numbers('2025-06-30', '2.0', '2026-06-02')])
    alone, late = company(ask(), 0), company(ask(), 1)
    assert (alone['known'], alone['with'], alone['before']) == ('f:2025-12-31', None, None)
    # A company that was late for a year: the newest period is in force, the next newest of that evening goes with it.
    assert (late['known'], late['with'], late['before']) == ('f:2026-03-31', 'f:2025-09-30', 'f:2025-12-31')


def test_a_figure_without_its_announcement_has_a_day_and_no_link(desk):
    book(desk, *bought('2026-08-29', '2026-08-31', '2026-09-01'))
    keep([], [numbers('2026-06-30', '17.2', '2026-08-31')])
    answer = ask()
    [figure] = answer['lanes']['company']['figures']
    assert (figure['published'], figure['url'], figure['at']) == ('2026-08-31', None, {'session': '2026-08-31', 'part': 'during'})
    assert [company(answer, n)['known'] for n in range(3)] == [None, None, 'f:2026-06-30'] and company(answer, 1)['same_day'] == ['f:2026-06-30']
    # The announcement is found later: time and link are there from then on, and the row in the store is as it was.
    kept = store.figures(STOCK)
    keep([report('h1', '2026-08-29 09:30', formal='2026-08-31', n=2), report('h1', '2026-08-28 20:14', formal='2026-08-31', n=1)])
    [figure] = ask()['lanes']['company']['figures']
    assert figure['published'] == '2026-08-28T20:14:00+08:00' and figure['url'].endswith('/600001/AN202608280000000001.html')
    assert store.figures(STOCK) == kept


def test_a_number_that_was_changed(desk):
    book(desk, *bought('2026-09-01'))
    keep([report('h1', '2026-08-28 20:14')], [numbers('2026-06-30', '17.2', '2026-08-29'), numbers('2026-06-30', '5', '2026-08-29', metric=PROFIT)],
         at='2026-08-28 21:45', read='2026-08-28')
    [figure] = ask(moment='2026-09-01 22:00')['lanes']['company']['figures']
    assert figure['fresh'] and figure[REVENUE] == {'value': '100', 'growth': '17.2', 'words': None, 'grade': UNTOUCHED, 'now': None}
    assert not ask(moment='2026-09-12 22:00')['lanes']['company']['figures'][0]['fresh'], 'the 15th day after the evening it came out'
    # Next year's report touches the row on its own day; the row of that report is in the same answer.
    keep([report('h1', '2027-08-27 20:00')], [numbers('2026-06-30', '14.04', '2026-08-29', LATER, touched='2027-08-28', value='98'),
                                              numbers('2027-06-30', '3.3', '2027-08-28')], at='2027-08-27 21:45', read='2027-08-27')
    first, second = ask(moment='2027-08-27 22:00')['lanes']['company']['figures']
    assert first[REVENUE]['growth'] == '17.2' and first[REVENUE]['now'] == {'growth': '14.0', 'seen': '2027-08-27'}
    assert first[PROFIT]['now'] is None and second[REVENUE]['growth'] == '3.3'


def test_a_number_the_source_put_right_is_not_proven_any_more(desk):
    book(desk, *bought('2026-09-08', '2026-11-02'))
    notices = [report('h1', '2026-08-28 20:14'), report('q3', '2026-10-30 18:00')]
    keep(notices, [numbers('2026-06-30', '17.2', '2026-08-29'), numbers('2026-06-30', '21.9', '2026-08-29', LATER, touched='2026-08-31', value='104'),
                   numbers('2026-09-30', '9', '2026-10-31')])
    answer = ask()
    figure = answer['lanes']['company']['figures'][0]
    assert (figure[REVENUE]['grade'], figure[REVENUE]['growth'], figure['fresh']) == (LATER, '21.9', False)
    assert company(answer, 0)['known'] == 'f:2026-06-30', 'the page names the report and does not show the number'
    assert company(answer, 1)['before'] is None, 'without evidence it is not shown beside another'


def test_a_report_without_numbers_yet_is_the_newest_all_the_same(desk):
    book(desk, *bought('2026-08-28', '2026-08-31'))
    keep([report('q1', '2026-04-27 20:00'), paper('2026-07-10 18:00', '业绩预告', 'F', 1), report('h1', '2026-08-28 20:14'),
          paper('2026-08-30 18:00', '业绩快报', 'K', 1)], [numbers('2026-03-31', '24.0', '2026-04-28')])
    answer = ask()
    assert (company(answer, 0)['known'], len(company(answer, 0)['newer'])) == ('f:2026-03-31', 1)
    after = company(answer, 1)
    assert after['known'] is None and after['report'] == answer['lanes']['events']['items'][2]['id'], 'never an older figure as the newest one'
    assert after['newer'] == [answer['lanes']['events']['items'][3]['id']] and after['latest'] is None
    cover = answer['lanes']['company']['cover']
    assert (cover['state'], cover['reason'], cover['to']) == ('partly', 'gap', '2026-08-27')
    keep([report('q3', '2026-10-30 19:00')], [numbers('2026-09-30', '27.2', '2026-10-31')])
    assert company(ask(), 1)['known'] is None, 'Q3 cannot revive Q1 for a trade after the missing interim report'
    # The report of a year ago, corrected and published again, is no newer report.
    keep([report('fy', '2026-09-10 18:00', n=77)], [numbers('2026-06-30', '17.2', '2026-08-29'), numbers('2025-12-31', '1', '2026-03-28')])
    cover = ask()['lanes']['company']['cover']
    assert (cover['state'], cover['to'], company(ask(), 1)['known']) == ('ok', '2026-12-25', 'f:2026-06-30')


def test_where_there_are_no_figures_a_forecast_after_the_report_is_named_too(desk):
    holding = 'HKG:00001'
    book(desk, *bought('2026-11-02', ticker=holding, currency='HKD'))
    keep([paper('2026-03-20 12:19', '年度业绩公告', 'R', 1, ticker=holding), paper('2026-10-05 17:40', '盈利警告', 'F', 1, ticker=holding)], ticker=holding)
    answer = ask(holding)
    [results, warning] = answer['lanes']['events']['items']
    assert (company(answer)['known'], company(answer)['report'], company(answer)['newer']) == (None, results['id'], [warning['id']])
    assert (results['label'], warning['label']) == ('业绩公告', '业绩预告') and answer['lanes']['company']['cover']['reason'] == 'not_connected'


# -- his trades -------------------------------------------------------------------------------------------------------------------

def test_several_bookings_of_a_day_are_one_trade_and_two_accounts_are_two(desk):
    book(desk, *bought('2026-08-31', shares='200', price='11'), *bought('2026-08-31', shares='100', price='11.305'),
         *bought('2026-08-31', kind='sell', shares='50', price='12'), *bought('2026-08-31', account='研究账户'), accounts=(LONG, '研究账户'))
    answer = ask()
    assert [(own['side'], own['account'], own['shares'], own['price'], own['fills']) for own in answer['trades']] == [
        ('buy', LONG, '300', '11.102', 2), ('sell', LONG, '50', '12.00', 1), ('buy', '研究账户', '100', '10.00', 1)]
    assert len({own['id'] for own in answer['trades']}) == 3
    assert [own['account'] for own in ask(account='研究账户')['trades']] == ['研究账户']
    with pytest.raises(trade_review.UnknownAccount):
        ask(account='没有的账户')


def test_a_trade_worked_out_from_snapshots(desk):
    def day(when, shares, **more):
        held = [{'ticker': STOCK, 'name': '示例电子', 'currency': 'CNY', 'quantity': shares, 'cost_price': 10, 'current_price': 12.4,
                 'fx_rate': 1, 'market_value_cny': 12.4 * shares}] if shares else []
        write_snapshot(desk, when, {LONG: group(*held)}, **more)
    day('2026-09-10', 300)
    day('2026-09-11', 0)
    day('2026-09-14', 100)
    keep([paper('2026-09-10 20:00', '收购', 'M', 1), paper('2026-09-11 20:00', '诉讼', 'L', 1), paper('2026-09-10 21:00')])
    answer = ask()
    sold, back = answer['trades']
    assert (sold['day'], sold['first_day'], sold['last_day'], sold['side'], sold['estimated']) == ('2026-09-10', '2026-09-10', '2026-09-11', 'sell', True)
    assert (sold['events']['same_day'], sold['events']['same_day_other'], sold['events']['after']) == ([answer['lanes']['events']['items'][0]['id']], 1, 1)
    assert (back['first_day'], back['last_day'], back['price']) == ('2026-09-11', '2026-09-14', '12.40')
    assert answer['openings'] == [{'account': LONG, 'day': '2026-09-10', 'shares': '300'}] and answer['name'] == '示例电子'


def test_whose_days_the_dates_of_his_us_trades_are(desk):
    book(desk, *bought('2026-08-27', ticker=SOFTWARE, currency='USD'), *bought('2026-08-27', ticker=SOFTWARE, currency='USD', account='研究账户'),
         *bought('2026-08-29', ticker='NYSE:EXMP', currency='USD', account='研究账户'), accounts=(LONG, '研究账户', '第三个账户'))
    keep([paper('2026-08-26 16:23', 'Current report, items 2.02 and 9.01', 'R', 1, ticker=SOFTWARE, form='8-K 2.02')], ticker=SOFTWARE)
    answer = ask(SOFTWARE)
    # A Saturday in New York can only be Beijing's: the question is not asked for this account.
    assert answer['us_days'] == {LONG: None, '研究账户': 'shanghai'} and [own['first_day'] for own in answer['trades']] == ['2026-08-26'] * 2
    assert [len(own['events']['same_day']) for own in answer['trades']] == [1, 1]
    store.say_us_days(LONG, 'new_york')
    answer = ask(SOFTWARE)
    assert answer['us_days'][LONG] == 'new_york' and [len(own['events']['known']) for own in answer['trades']] == [1, 0]
    store.say_us_days(LONG, 'shanghai')
    assert ask(SOFTWARE, LONG)['us_days'] == {LONG: 'shanghai'} and ask(SOFTWARE, LONG)['trades'][0]['first_day'] == '2026-08-26'
    assert ask('NYSE:EXMP', '研究账户')['trades'][0]['last_day'] == '2026-08-29'


def test_held_when_the_ledger_began(desk):
    book(desk, held=[STOCK])
    keep()
    answer = ask()
    assert (answer['openings'], answer['trades'], answer['from']) == ([{'account': LONG, 'day': '2025-01-02', 'shares': '300'}], [], '2025-01-01')


# -- how far it was read ----------------------------------------------------------------------------------------------------------

def test_a_stock_nobody_asked_about_an_empty_store_and_one_he_never_had(desk):
    book(desk, *bought('2026-09-01'))
    for ticker in (STOCK, 'HKG:00005'):
        answer = ask(ticker)
        assert answer['lanes']['events'] == {'cover': {'state': 'none', 'from': None, 'to': None, 'checked_at': None, 'reason': None, 'problem': None},
                                             'items': [], 'minor': 0, 'other': 0}
    assert ask('HKG:00005')['trades'] == [] and not (desk / 'desk.sqlite3').exists(), 'and nothing is written'
    keep(ok=False)
    cover = ask()['lanes']['events']['cover']
    assert (cover['state'], cover['reason'], cover['problem']) == ('none', None, ERR_CONNECTION), 'tried once and never read'


def test_the_covers_say_since_when_something_is_missing(desk):
    book(desk, *bought('2026-09-01'), *bought('2026-09-01', ticker=FUND))
    keep([report('h1', '2026-08-28 20:14')], [numbers('2026-06-30', '17.2', '2026-08-29')], read='2026-12-21', at='2026-12-21 21:45')

    def states(moment='2026-12-22 22:00', ticker=STOCK):
        lanes = ask(ticker, moment=moment)['lanes']
        return [(lanes[lane]['cover']['state'], lanes[lane]['cover']['reason'], lanes[lane]['cover']['to']) for lane in ('events', 'company')]
    assert states() == [('ok', None, '2026-12-21')] * 2
    assert states('2026-12-23 09:46') == [('partly', 'gap', '2026-12-21'), ('ok', None, '2026-12-21')], '36 hours; the table is asked once a week'
    # The announcements were read since and hold no new report: then there are no newer figures either.
    store_cover(SOURCE_NOTICES, '2026-12-24', '2026-12-24 21:45')
    assert states('2026-12-25 08:00') == [('ok', None, '2026-12-24')] * 2
    assert states('2026-12-30 08:00')[1] == ('partly', 'gap', '2026-12-21'), 'more than a week without the table'
    store_cover(SOURCE_FIGURES, None, '2026-12-25 07:00', problem=ERR_CONNECTION)
    cover = ask(moment='2026-12-25 08:00')['lanes']['company']['cover']
    assert (cover['state'], cover['reason'], cover['problem'], cover['checked_at']) == ('partly', 'gap', ERR_CONNECTION, '2026-12-21T21:45:00+08:00')
    assert states(ticker=FUND) == [('none', 'not_applicable', None)] * 2


def store_cover(source, last, at, problem=None, waiting=0):
    with desk_store.pinned_now(datetime.fromisoformat(at).replace(tzinfo=SHANGHAI)):
        store.save_cover(STOCK, source, first=last, last=last, ok=problem is None and not waiting, problem=problem, waiting=waiting)


def test_the_first_day_of_the_picture():
    today = date(2026, 12, 25)
    assert timeline._first_day(today, None, None) == timeline._first_day(today, '2026-03-25', '2023-12-01') == '2025-12-26'
    assert timeline._first_day(today, '2026-03-24', '2023-12-01') == timeline._first_day(today, '2026-03-24', None) == '2023-12-26'
    assert timeline._first_day(today, '2026-03-24', '2026-11-01') == '2025-12-26' and timeline._first_day(today, '2024-05-01', '2025-10-01') == '2025-10-01'


def test_the_status_names_the_next_results_and_the_next_look(desk, monkeypatch):
    fill_records(desk)
    fill_store()
    assert timeline.status(records(), SessionClock(lambda: NOW - timedelta(minutes=21)))['next_at'] == '2026-12-25T21:40:00+08:00'
    store.save_cover(HK, 'eastmoney.appoint', ok=False, waiting=1)
    assert timeline.status(records(), CLOCK)['waiting_texts'] == 1
    monkeypatch.setenv('TRACKER_FACTS', '0')
    assert timeline.status(records(), CLOCK)['next_at'] is None


def test_the_pages_of_the_dialog_give_every_row_once(desk):
    """Thirty of one minute: the next page begins below the last row, not at the next time."""
    book(desk, *bought('2026-09-01'))
    keep([paper('2026-08-28 20:14', f'第 {n} 条', 'N', n % 2 * 3) for n in range(30)] + [paper('2026-08-20 20:14') for _ in range(5)])
    seen, after, more = [], None, True
    while more:
        answer = timeline.events(records(), STOCK, 0, after, 8, CLOCK)
        assert (answer['total'], answer['level'], len(answer['items']) <= 8) == (35, 0, True)
        seen += [item['id'] for item in answer['items']]
        after, more = seen[-1], answer['more']
    assert len(seen) == len(set(seen)) == 35
    with pytest.raises(timeline.UnknownNotice):
        timeline.events(records(), STOCK, 0, 'e:AN0', 8, CLOCK)


# -- nothing from the future ------------------------------------------------------------------------------------------------------

def three_years(chance):
    """Reports with their numbers and other announcements of three years, at moments a mainland company would choose."""
    notices, figures, quarters = [], [], {'q1': ('03-31', 0, 4, 29), 'h1': ('06-30', 0, 8, 28), 'q3': ('09-30', 0, 10, 29), 'fy': ('12-31', 1, 4, 27)}
    for year in (2024, 2025, 2026):
        for sort, (end, later, month, last) in quarters.items():
            on = date(year + later, month, last) - timedelta(days=chance.randint(0, 9))
            if on <= date(2026, 12, 20):
                notices.append(report(sort, f'{on} {chance.choice(["18:00", "20:30", "07:30", "12:10"])}'))
                figures.append(numbers(f'{year}-{end}', str(chance.randint(-30, 60)), notices[-1].formal_on, chance.choice([UNTOUCHED, LATER]),
                                       touched=None, value=str(chance.randint(1, 900))))
    for _ in range(80):
        moment = datetime(2024, 5, 1) + timedelta(minutes=chance.randint(0, 960 * 1440))
        notices.append(paper(f'{moment:%Y-%m-%d %H:%M}', kind=chance.choice('FKDLM'), level=chance.choice([0, 1, 1, 2])))
    return notices, figures


def known_at(answer):
    return {own['id']: (own['events']['known'], own['events']['known_other'],
                        *(own['company'][part] for part in ('known', 'with', 'newer', 'report'))) for own in answer['trades']}


@pytest.mark.parametrize('seed', range(3))
def test_what_was_known_does_not_change_with_what_came_later(desk, monkeypatch, seed):
    """Cut at a day, with only what was published up to it, the answer says the same of every trade up to that day."""
    chance = random.Random(seed)
    notices, figures = three_years(chance)
    days = sorted({(date(2025, 1, 6) + timedelta(days=chance.randint(0, 710))).isoformat() for _ in range(25)} | {'2026-08-28', '2026-10-30'})
    days = [day for day in days if CLOCK.is_trading_day('CN', date.fromisoformat(day))]
    book(desk, *bought(*days))
    keep(notices, figures)
    whole = known_at(ask())
    for day in chance.sample(days, 8):
        monkeypatch.setenv('PORTFOLIO_DIR', str(folder := desk / day))
        folder.mkdir()
        book(folder, *bought(*days))
        until = [row for row in notices if row.published_on <= day]
        keep(until, [row for row in figures if any(reports.match([row], until)[0].source_id == other.source_id for other in until)], read=day)
        cut = known_at(ask(moment='2026-12-25 22:00'))
        assert {name: said for name, said in cut.items() if name[2:12] <= day} == {name: said for name, said in whole.items() if name[2:12] <= day}


def test_neither_the_formal_day_nor_the_end_of_the_period_says_what_was_known(desk):
    book(desk, *bought('2026-08-28', '2026-08-31'))
    keep([report('h1', '2026-08-28 20:14', formal='2026-08-29')], [numbers('2026-06-30', '17.2', '2026-08-29')])
    answer = ask()
    assert [company(answer, n)['known'] for n in (0, 1)] == [None, 'f:2026-06-30'], 'two months after the period, on the evening after his purchase'
    keep([replace(paper('2026-08-28 08:30', '重组', 'M', 1), formal_on='2026-08-31')])
    assert len(ask()['trades'][0]['events']['known']) == 1, 'known on the morning, three days before its formal day'
