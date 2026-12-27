"""The notice of the evening: at most one, only for what is new and cannot wait, and nothing in it that belongs to somebody else.

In 2027 every important announcement of the three markets reaches him within a day, by the notice or by the brief before it, once.
"""
import json
import re
from datetime import date, datetime, timedelta

import pytest

from core import desk_store, notify
from core.facts import store, tell
from core.facts.brief import companies
from core.facts.model import HK_RESULTS, SOURCE_NOTICES, URGENT, US_RESULTS, ResultsDay
from core.market.calendar import CN, SessionClock
from core.routines import briefs, scheduler
from core.texts import english
from tests.facts.test_brief import (BANK, CHINESE, ELECTRONICS, ENERGY, HOLDING, NAMES, NEVER, SOFTWARE, at, booked, clock, desk,  # noqa: F401
                                    held, look, notice, store_brief)
from tests.facts.test_brief_year import CALENDAR, DAYS, LISTING, TIMES, beijing
from tests.fakes import build_ledger, opening, position

WEDNESDAY = '2027-01-27'


@pytest.fixture(autouse=True)
def holdings(monkeypatch):
    """Five companies, whatever the ledger says (one test below reads a real one)."""
    monkeypatch.setattr(tell, '_held', lambda day: held(ELECTRONICS, BANK, ENERGY, HOLDING, SOFTWARE))


def evening(day: str = WEDNESDAY, at_time: str = '21:43'):
    """``(title, body)`` of the notice that this evening's run sent, None without one."""
    moment = f'{day} {at_time}'
    with desk_store.pinned_now(at(moment)):
        seq = tell.tell(clock(moment), day)
    if seq is None:
        return None
    [item] = [item for item in notify.list_notifications(limit=200) if item['seq'] == seq]
    return item['title'], item['body']


def ran(day: str, finished: str = '21:44', status: str = 'ok') -> None:
    """The scheduler's row of an evening's run."""
    with desk_store.pinned_now(at(f'{day} {finished}')):
        desk_store.ensure_schema(scheduler.SCHEMA, scheduler.MIGRATIONS)
        with desk_store.transaction() as db:
            stamp = desk_store.now()
            db.execute('INSERT INTO routine_runs(kind, trading_date, status, attempts, started_at, finished_at, created_at, updated_at) '
                       'VALUES (?,?,?,1,?,?,?,?)', (tell.EVENING, day, status, *[stamp] * 4))


def test_one_company_with_one_announcement():
    look(f'{WEDNESDAY} 21:40', notice(ELECTRONICS, f'{WEDNESDAY} 19:32', '2026年度业绩预告', 'F', 1))
    assert evening() == ('示例电子：业绩预告', '19:32 公布。点开可看标题和原文。')
    [item] = notify.list_notifications()
    assert (item['kind'], item['level'], item['data']) == ('facts', 'info', {'trading_date': WEDNESDAY, 'href': '/review?date=2027-01-28'})
    assert evening(at_time='22:30') is None, 'a run made again says nothing twice'


def test_several_companies():
    look(f'{WEDNESDAY} 21:40', notice(BANK, f'{WEDNESDAY} 20:05', '关于重要事项停牌的公告', 'S', 1),
         notice(HOLDING, f'{WEDNESDAY} 17:48', '盈利警告', 'F', 1), notice(ELECTRONICS, f'{WEDNESDAY} 19:32', '2026年度业绩预告', 'F', 1))
    assert evening() == (
        '3 只股票有重要公告', '示例电子：19:32 业绩预告；示例银行：20:05 停复牌；示例控股：17:48 盈利警告。点开可看标题和原文。')
    look(f'{WEDNESDAY} 21:41', notice(BANK, f'{WEDNESDAY} 19:00', kind='G', level=1), notice(BANK, f'{WEDNESDAY} 18:00', kind='E', level=1))
    title, body = tell._words([(item, found) for item, found in _new_of_the_evening()], [], date(2027, 1, 27))
    assert body.split('；')[1] == '示例银行：20:05 停复牌，19:00 监管问询，18:00 减值、差错或非标意见', 'which word belongs to which time can be seen'


def _new_of_the_evening():
    now = clock(f'{WEDNESDAY} 21:43')
    found, _ = companies(held(ELECTRONICS, BANK, ENERGY, HOLDING, SOFTWARE))
    return tell._news(found, now, WEDNESDAY, now.now(), ())


def test_one_company_with_several_announcements():
    look(f'{WEDNESDAY} 21:40', notice(ENERGY, f'{WEDNESDAY} 20:05', kind='K', level=1), notice(ENERGY, f'{WEDNESDAY} 19:00', kind='G', level=1))
    assert evening() == ('示例能源：2 件重要公告', '20:05 业绩快报，19:00 监管问询。点开可看标题和原文。')


def test_results_due_tomorrow():
    """A booked report comes on the evening before its day: on the evening before that he is told, not when it is out."""
    look('2027-01-26 21:40', days=[booked(BANK, '2027-01-28')])
    assert evening('2027-01-26') == ('预计明天晚上公布业绩：示例银行', '年报，预约披露日 1 月 28 日，可能改期。')
    assert evening() is None, 'it is out by now, or comes in the next hours'


def test_a_board_meeting_tomorrow():
    look(f'{WEDNESDAY} 21:40', days=[ResultsDay(HOLDING, None, '2027-01-28', 'announced', SOURCE_NOTICES, 'AN20270127')])
    assert evening() == ('明天公布业绩：示例控股', '公司已公告董事会日期。')


def test_results_of_two_companies_and_results_beside_an_announcement():
    look('2027-01-25 21:40', days=[booked(BANK, '2027-01-29'), ResultsDay(HOLDING, None, '2027-01-28', 'announced', SOURCE_NOTICES, 'AN20270127')])
    assert evening() == ('预计明天公布业绩：示例银行、示例控股', '示例银行（年报，预约披露日 1 月 29 日，可能改期）；示例控股（公司已公告董事会日期）。')
    look('2027-01-29 21:40', notice(ENERGY, '2027-01-29 19:00', kind='W', level=1), days=[booked(ELECTRONICS, '2027-01-31')])
    assert evening('2027-01-29') == (
        '示例能源：债务兑付', '19:00 公布。点开可看标题和原文。预计明天晚上公布业绩：示例电子（年报，预约披露日 1 月 31 日，可能改期）。')


def test_results_are_announced_on_one_evening_also_on_a_sunday():
    look('2027-04-09 21:40', days=[booked(BANK, '2027-04-13')])
    told = {day: evening(day) for day in ('2027-04-09', '2027-04-10', '2027-04-11', '2027-04-12', '2027-04-13')}
    assert {day for day, said in told.items() if said} == {'2027-04-11'}
    assert tell.tell(clock('2027-04-12 00:05'), '2027-04-11') is None, 'after midnight tomorrow is another day'


def test_a_report_that_is_out_already_is_not_due_tomorrow():
    look(f'{WEDNESDAY} 21:40', notice(BANK, f'{WEDNESDAY} 19:30', '示例银行2026年年度报告', 'R', 1, codes=['001001001001001']),
         days=[booked(BANK, '2027-01-29')])
    assert evening() == ('示例银行：定期报告', '19:30 公布。点开可看标题和原文。')


@pytest.mark.parametrize('kind', 'FKRSGEAW')
def test_every_urgent_kind_is_told(kind):
    assert kind in URGENT and len(URGENT) == 8
    look(f'{WEDNESDAY} 21:40', notice(BANK, f'{WEDNESDAY} 19:30', kind=kind, level=1))
    assert evening()[0].startswith('示例银行：')


@pytest.mark.parametrize('kind, level', [('F', 2), ('R', 2), ('C', 1), ('H', 1), ('X', 1), ('N', 0), ('D', 2)])
def test_what_can_wait_waits_for_the_brief(kind, level):
    look(f'{WEDNESDAY} 21:40', notice(BANK, f'{WEDNESDAY} 19:30', kind=kind, level=level))
    assert evening() is None and notify.list_notifications() == []


def test_while_only_the_mainland_has_a_holiday_nothing_important_abroad_waits():
    """Hong Kong opens on 10 February 2027, five days before the next brief: a rights issue used to wait for it."""
    issue = [notice(HOLDING, '2027-02-09 17:30', '建议供股', 'I', 1), notice(SOFTWARE, '2027-02-09 07:30', 'Current report', 'M', 1, form='8-K 1.01')]
    look('2027-02-09 21:40', *issue, notice(BANK, '2027-02-09 17:00', '中标公告', 'C', 1), notice(HOLDING, '2027-02-09 17:31', '翌日披露报表'))
    assert evening('2027-02-09') == (
        '2 只股票有重要公告', '示例控股：17:30 发股或可转债；示例软件：07:30（纽约） 并购、出售或要约。点开可看标题和原文。')
    # On an ordinary Friday the brief of Monday comes before anything trades again.
    look('2027-03-05 21:40', notice(HOLDING, '2027-03-05 17:30', '建议供股', 'I', 1))
    assert evening('2027-03-05') is None


# -- new -----------------------------------------------------------------------------

def test_what_stands_in_a_brief_is_not_told():
    look(f'{WEDNESDAY} 08:15', notice(BANK, '2027-01-26 22:30', kind='F', level=1))
    assert evening() is not None, 'no brief was made'
    look('2027-01-28 08:15', notice(BANK, f'{WEDNESDAY} 22:30', kind='F', level=1))
    store_brief('2027-01-28 08:45')
    assert evening('2027-01-28') is None
    look('2027-01-29 08:15', notice(BANK, '2027-01-28 22:30', kind='F', level=1))
    look('2027-01-29 10:58', notice(BANK, '2027-01-29 10:30', kind='S', level=1))
    store_brief('2027-01-29 08:45')
    assert evening('2027-01-29')[0] == '示例银行：停牌或退市风险', 'seen after the brief was made'


def test_what_was_told_the_evening_before_is_not_told_again_and_what_that_run_brought_later_is():
    look('2027-01-26 21:40', notice(BANK, '2027-01-26 19:00', '早', 'F', 1))
    assert evening('2027-01-26')[0] == '示例银行：业绩预告'
    # The run is made again by hand at 23:00 and finds one more. It cannot tell a second time that evening: the next one does.
    look('2027-01-26 23:00', notice(BANK, '2027-01-26 22:40', '关于停牌的公告', 'S', 1))
    ran('2027-01-26', '23:01')
    assert evening('2027-01-26', '23:01') is None
    look('2027-01-27 21:40')
    assert evening() == ('示例银行：停复牌', '1 月 26 日 22:40 公布。点开可看标题和原文。')


def test_an_evening_that_had_nothing_to_tell_counts_and_one_that_failed_does_not():
    look('2027-02-08 21:40', notice(HOLDING, '2027-02-08 17:00', kind='C', level=2))
    assert evening('2027-02-08') is None
    ran('2027-02-08')
    look('2027-02-09 09:00', notice(HOLDING, '2027-02-08 22:00', '盈利警告', 'F', 1))
    ran('2027-02-09', status='failed')
    assert evening('2027-02-10', '21:43') == ('示例控股：盈利警告', '2 月 8 日 22:00 公布。点开可看标题和原文。')


def test_the_first_evening_does_not_tell_of_the_last_years():
    look(f'{WEDNESDAY} 21:40', *[notice(BANK, f'2027-01-{day} 19:00', kind='F', level=1) for day in ('04', '12', '25', '26')],
         notice(ENERGY, '2027-01-26', kind='F', level=1), notice(ELECTRONICS, '2027-01-20', kind='F', level=1))
    assert evening() == ('2 只股票有重要公告', '示例银行：1 月 26 日 19:00 业绩预告；示例能源：1 月 26 日 业绩预告。点开可看标题和原文。')


def test_after_days_without_the_program_he_is_told_of_all_of_them():
    """What was published more than a day before the last notice used to be left out, as if it were the first reading of the stock."""
    look('2027-01-16 21:40', notice(BANK, '2025-06-02 19:00'), notice(ENERGY, '2025-06-02 19:00'))
    ran('2027-01-16')
    look('2027-01-24 21:40', notice(BANK, '2027-01-18 19:00', kind='F', level=1), notice(BANK, '2027-01-08 19:00', kind='F', level=1),
         notice(ELECTRONICS, '2027-01-14 19:00', kind='F', level=1))
    assert evening('2027-01-24') == ('示例银行：业绩预告', '1 月 18 日 19:00 公布。点开可看标题和原文。'), (
        'not what is older than 14 days, and not the past of a stock that is read for the first time')


def test_a_time_without_a_day_is_of_the_day_on_which_it_is_read():
    """The evening's run can end after midnight: 19:32 was yesterday then."""
    look('2027-01-28 00:05', notice(BANK, f'{WEDNESDAY} 19:32', kind='F', level=1), notice(ENERGY, '2027-01-28 00:01', kind='F', level=1))
    with desk_store.pinned_now(at('2027-01-28 00:06')):
        tell.tell(clock('2027-01-28 00:06'), WEDNESDAY)
    [item] = notify.list_notifications()
    assert item['body'] == '示例银行：1 月 27 日 19:32 业绩预告；示例能源：00:01 业绩预告。点开可看标题和原文。'


# -- who hears of it -------------------------------------------------------------------

def test_switched_off_and_in_the_demo_nothing_is_told(monkeypatch):
    look(f'{WEDNESDAY} 21:40', notice(BANK, f'{WEDNESDAY} 19:30', kind='F', level=1))
    for name, value in (('TRACKER_FACTS', '0'), ('TRACKER_DEMO_MODE', '1')):
        with monkeypatch.context() as patch:
            patch.setenv(name, value)
            assert evening() is None
    monkeypatch.setenv('TRACKER_PREMARKET', '0')
    assert evening() == ('示例银行：业绩预告', '19:30 公布。点开可看标题和原文。'), 'the page has the titles without a brief too'


def test_only_companies_he_holds_that_evening(desk, monkeypatch):  # noqa: F811
    monkeypatch.undo()
    monkeypatch.setenv('PORTFOLIO_DIR', str(desk))
    urgent = [notice(ticker, f'{WEDNESDAY} 19:30', kind='F', level=1) for ticker in (BANK, ELECTRONICS, 'HKG:02800')]
    look(f'{WEDNESDAY} 21:40', *urgent)
    assert evening() is None, 'no ledger, nobody to tell'
    build_ledger(desk, [opening('Main', cash={'CNY': '1000'}, date='2026-11-02', positions=[
        position(BANK, '100', '4', '示例银行'), position('HKG:02800', '100', '20', '示例盈富基金')])])
    assert evening()[0] == '示例银行：业绩预告'


def test_a_holding_without_a_name_is_not_a_bare_code(desk, monkeypatch):  # noqa: F811
    """A statement can bring a position without a name; the brief looks it up, and so does the notice."""
    monkeypatch.undo()
    monkeypatch.setenv('PORTFOLIO_DIR', str(desk))
    build_ledger(desk, [opening('Main', cash={'CNY': '1000'}, date='2026-11-02', positions=[position(BANK, '100', '4', BANK)])])
    asked = []
    monkeypatch.setattr(tell.names, 'look_up', lambda tickers: asked.extend(tickers) or {BANK: '示例银行'})
    look(f'{WEDNESDAY} 21:40', notice(BANK, f'{WEDNESDAY} 19:30', kind='F', level=1))
    assert evening()[0] == '示例银行：业绩预告' and asked == [BANK]


# -- what it says ----------------------------------------------------------------------

@pytest.mark.parametrize('ticker, kind, title, form, said', [
    (HOLDING, 'F', '盈利警告', None, '盈利警告'), (HOLDING, 'F', '正面盈利预告', None, '业绩预告'), (HOLDING, 'R', '中期业绩公告', None, HK_RESULTS),
    (ELECTRONICS, 'F', '业绩预告', None, '业绩预告'), (ELECTRONICS, 'S', '关于股票可能被终止上市（退市）的风险提示公告', None, '退市或退市风险'),
    (ELECTRONICS, 'S', '关于复牌的公告', None, '停复牌'), (SOFTWARE, 'S', 'Notification of late filing', 'NT 10-K', '推迟交报告'),
    (ELECTRONICS, 'S', '关于某事项的公告', None, '停牌或退市风险'), (SOFTWARE, 'R', 'Current report', '8-K 2.02', US_RESULTS), (SOFTWARE, 'R', 'Quarterly report', '10-Q', '定期报告')])
def test_the_word_for_a_kind(ticker, kind, title, form, said):
    look(f'{WEDNESDAY} 21:40', notice(ticker, f'{WEDNESDAY} 07:30', title, kind, 1, form=form))
    title, body = evening()
    assert title == f'{NAMES[ticker]}：{said}' and body.startswith('07:30（纽约） 公布。' if ticker == SOFTWARE else '07:30 公布。')


def test_more_than_ten_companies_are_counted(monkeypatch):
    many = {f'SHA:6000{n:02d}': f'示例{n}' for n in range(10, 23)}
    monkeypatch.setattr(tell, '_held', lambda day: held(*many, names=many))
    look(f'{WEDNESDAY} 21:40', *[notice(ticker, f'{WEDNESDAY} 19:30', kind='F', level=1) for ticker in many])
    title, body = evening()
    assert title == '13 只股票有重要公告' and body.count('业绩预告') == 10 and '；另有 3 只。' in body


def test_nothing_of_the_source_and_no_number_of_his_and_english_throughout():
    secret = '某某公司关于收到<b>5000万元</b>罚款的公告'
    look(f'{WEDNESDAY} 21:40', notice(BANK, f'{WEDNESDAY} 19:30', secret, 'G', 1), notice(SOFTWARE, f'{WEDNESDAY} 07:00', secret, 'R', 1, form='8-K 2.02'),
         notice(HOLDING, f'{WEDNESDAY} 17:30', '盈利警告', 'F', 1), days=[booked(BANK, '2027-01-29')])
    with desk_store.pinned_now(at(f'{WEDNESDAY} 21:43')):
        tell.tell(clock(f'{WEDNESDAY} 21:43'), WEDNESDAY)
    [item] = notify.list_notifications()
    said = json.dumps(item, ensure_ascii=False)
    assert not any(part in said for part in ('某某', '5000', '<b>', 'eastmoney', 'AN2027')) and not NEVER.search(said)
    names = re.compile('|'.join(NAMES.values()))
    words = [english(item[part]) for part in ('title', 'body')]
    assert words[0] == '3 stocks have important announcements' and not [text for text in words if CHINESE.search(names.sub('', text))], words
    assert words[1].endswith('Results expected tomorrow evening: 示例银行 (annual report, booked for Jan 29, may still be moved).')


def test_the_page_it_leads_to_exists_before_its_brief_does():
    with desk_store.pinned_now(at(f'{WEDNESDAY} 21:43')):
        assert briefs.day_view('2027-01-28')['date'] == '2027-01-28'


# -- 2027 ------------------------------------------------------------------------------

@pytest.mark.parametrize('quarter', [1, 2, 3, 4])
def test_in_2027_every_urgent_announcement_reaches_him_once_and_within_a_day(quarter, monkeypatch):
    first = date(2027, 3 * quarter - 2, 1)
    days = [day for day in DAYS if first - timedelta(days=16) <= day <= first + timedelta(days=100)]
    waiting, told = [], {}
    for market, ticker in LISTING.items():
        for day in days[2:]:
            if CALENDAR.is_trading_day(market, day):
                waiting += [notice(ticker, f'{day} {when}', f'{market} {day} {when}', 'F', 1) for when in TIMES[market]]
    waiting.sort(key=lambda item: datetime.fromisoformat(item.published_at))
    wanted = {item.title: datetime.fromisoformat(item.published_at) for item in waiting}
    monkeypatch.setattr(tell, '_held', lambda day: [('账户甲', ticker, ticker) for ticker in LISTING.values()])
    words, moment = tell._words, None

    def reading(news, *rest):
        for _, notices in news:
            for item in notices:
                told.setdefault(item.title, []).append(moment)
        return words(news, *rest)
    monkeypatch.setattr(tell, '_words', reading)

    def seen(now: datetime) -> list:
        due = [item for item in waiting if datetime.fromisoformat(item.published_at) <= now]
        del waiting[:len(due)]
        with desk_store.pinned_now(now):
            store.save_notices(due)
        return [item.title for item in due]

    unread = []
    for day in days:
        unread += seen(beijing(day, 8, 15))
        if CALENDAR.is_trading_day(CN, day):
            moment = beijing(day, 8, 45)
            briefs.save(briefs.assemble(briefs.PREMARKET, day.isoformat(), moment, []))
            for title in unread:                             # what a brief holds: tests/facts/test_brief_year.py
                told.setdefault(title, []).append(moment)
            unread = []
        unread += seen(beijing(day, 21, 40))
        moment = beijing(day, 21, 43)
        with desk_store.pinned_now(moment):
            tell.tell(SessionClock(lambda: moment), day.isoformat())
        ran(day.isoformat())
        # Told in the evening, it stands in the next brief all the same.
        for title in [title for title in unread if title in told]:
            unread.remove(title)

    due = {title: when for title, when in wanted.items() if when <= beijing(days[-1], 21, 0)}
    assert len(due) > 600 and {title for title in due if len(told.get(title, [])) != 1} == set()
    longest = max(told[title][0] - when for title, when in due.items())
    assert timedelta(hours=12) < longest < timedelta(days=1)
