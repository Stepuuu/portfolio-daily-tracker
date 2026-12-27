"""core.routines.facts: when both routines are due, what they report, and that nothing goes out in demo mode or with scripted quotes.
The collection is a stand-in, but for one evening and one morning through the scheduler with a scripted source. No network."""
import asyncio
import sys
import threading
import types
from datetime import datetime

import httpx
import pytest

from core import desk_store, notify
from core.facts import brief, collect, store, web
from core.facts.model import Result
from core.market.calendar import SHANGHAI, SessionClock
from core.provider_errors import ERR_CONNECTION
from core.routines import KIND_MODULES, briefs, facts, load_kinds, scheduler
from core.routines.scheduler import RunRefused, Scheduler
from core.texts import english
from core.trade_review import ReviewUnavailable
from tests.facts.scripted import NOTICES, Source, World
from tests.fakes import build_ledger, opening, position

SATURDAY = '2026-12-26'


def shanghai(text):
    return datetime.fromisoformat(text).replace(tzinfo=SHANGHAI)


@pytest.fixture(autouse=True)
def desk(tmp_path, monkeypatch):
    monkeypatch.setenv('PORTFOLIO_DIR', str(tmp_path))
    for name in ('TRACKER_DEMO_MODE', 'TRACKER_LAB_ONLY', 'TRACKER_QUOTE_SOURCE', 'TRACKER_FACTS'):
        monkeypatch.delenv(name, raising=False)
    return tmp_path


@pytest.fixture
def told(monkeypatch):
    """The evening's notice as a stand-in; every call is written down."""
    calls = []
    monkeypatch.setitem(sys.modules, 'core.facts.tell', types.SimpleNamespace(tell=lambda clock, day: calls.append(day)))
    monkeypatch.setattr('core.facts.tell', sys.modules['core.facts.tell'], raising=False)
    return calls


@pytest.fixture
def collected(monkeypatch):
    """``collect.run`` as a stand-in: ``answers`` is what it returns or raises."""
    state = types.SimpleNamespace(answer=Result(('SHA:600036',), (), 3), calls=[], now=shanghai('2026-12-26T21:41'))

    def run(evening, clock, *, since=None, stop=None):
        state.calls.append((evening, clock.now()))
        state.since = since
        if isinstance(state.answer, Exception):
            raise state.answer
        return state.answer
    monkeypatch.setattr(collect, 'run', run)
    monkeypatch.setattr(scheduler, 'wall_clock', lambda: state.now)
    return state


def go(kind, day=SATURDAY):
    return asyncio.run({'evening': facts.evening, 'morning': facts.morning}[kind](day))


def test_both_are_registered_and_due_every_calendar_day():
    load_kinds()
    kinds = {routine.kind: routine for routine in scheduler.registered()}
    assert 'core.routines.facts' in KIND_MODULES
    assert (kinds['facts_morning'].title, kinds['facts_evening'].title) == ('公告与财报日（早）', '公告与业绩（晚）')
    for day in ('2026-12-26', '2026-12-28', '2027-01-01', '2027-02-08'):      # a Saturday, a Monday, two holidays
        clock = SessionClock(lambda: shanghai(f'{day}T03:00'))
        assert kinds['facts_morning'].due(clock) == shanghai(f'{day}T08:15')
        assert kinds['facts_evening'].due(clock) == shanghai(f'{day}T21:40')


@pytest.mark.parametrize('value, on', [(None, True), ('1', True), ('0', False), ('off', False)])
def test_the_settings_page_knows_their_switch_and_their_times(monkeypatch, value, on):
    from backend.api import routines
    if value is not None:
        monkeypatch.setenv('TRACKER_FACTS', value)
    settings = routines.status()['settings']
    switch = {'enabled': on, 'env': {'enabled': 'TRACKER_FACTS'}}
    assert (settings['facts_morning'], settings['facts_evening']) == ({**switch, 'time': '08:15'}, {**switch, 'time': '21:40'})
    assert {'premarket', 'postmarket', 'close_snapshot'} <= set(settings)


def test_the_brief_takes_the_morning_s_look_for_what_it_is():
    """A brief counts a list as read when it was read after 08:15; the routine has to look at that time, not later."""
    assert facts.AT[facts.MORNING] == brief.MORNING < briefs.SETTINGS[briefs.PREMARKET][2]


def test_both_stand_on_the_settings_page(collected):
    listed = {item['kind']: item for item in scheduler.status_report()['routines']}
    assert listed['facts_morning']['title'] == '公告与财报日（早）' and listed['facts_evening']['title'] == '公告与业绩（晚）'
    assert listed['facts_evening']['next_due_at'].endswith('T21:40:00+08:00') and 'error' not in listed['facts_morning']


@pytest.mark.parametrize('name, value, category, summary', [
    ('TRACKER_DEMO_MODE', '1', 'demo', '演示模式'), ('TRACKER_QUOTE_SOURCE', 'fake', 'fake_quotes', '模拟行情模式'),
    ('TRACKER_FACTS', '0', 'disabled', '已关闭（TRACKER_FACTS=0）'), ('TRACKER_FACTS', 'off', 'disabled', '已关闭')])
def test_in_demo_mode_with_scripted_quotes_or_switched_off_nothing_is_read(monkeypatch, collected, told, name, value, category, summary):
    monkeypatch.setenv(name, value)
    for kind in ('morning', 'evening'):
        outcome = go(kind)
        assert (outcome.status, outcome.error_category) == ('skipped', category) and outcome.summary.startswith(summary)
    assert collected.calls == [] and told == [] and not desk_store.path().exists()


@pytest.mark.parametrize('answer, status, category, summary, spoken', [
    (Result(('A', 'B'), (), 1), 'ok', None, '读了 2 只，新公告 1 条', '2 stocks read, 1 new announcement'),
    (Result(tuple('ABCDEFGH'), ('I', 'J'), 4, ERR_CONNECTION), 'ok', None, '读了 8 只，2 只没有读到', '8 stocks read, 2 could not be read'),
    (Result((), ('A', 'B'), 0, ERR_CONNECTION), 'failed', 'provider', '2 只的公告都没有读到：数据源连接失败',
     'none of the 2 stocks could be read: the source cannot be reached'),
    (Result((), ('A',), 0), 'ok', None, '1 只的公告很多，第一次读取留给晚上那次', None),
    (Result((), (), 0), 'skipped', 'no_data', '还没有股票持仓或买卖，没有要读取的公告', None),
    (ReviewUnavailable('账本正忙'), 'failed', 'records', '读不到持仓记录：账本正忙', None),
    (web.Stopped(), 'failed', 'interrupted', '运行被中断：后端在运行期间停止', None)])
def test_what_a_run_reports(collected, told, answer, status, category, summary, spoken):
    collected.answer = answer
    outcome = go('evening')
    assert (outcome.status, outcome.error_category, outcome.summary) == (status, category, summary)
    if spoken:
        assert english(outcome.summary).lower() == spoken.lower()
    assert told == ([SATURDAY] if status == 'ok' else []), 'without anything read there is nothing to tell'


def test_the_evening_tells_and_the_morning_does_not(collected, told):
    collected.now = shanghai('2026-12-26T08:16')
    assert go('morning').status == 'ok' and told == [] and collected.calls == [(False, collected.now)]
    collected.now = shanghai('2026-12-26T21:41')
    assert go('evening').status == 'ok' and told == [SATURDAY] and collected.calls[-1] == (True, collected.now)


def test_a_notice_that_cannot_be_made_does_not_undo_the_run(monkeypatch, collected, told, caplog):
    def broken(clock, day):
        raise RuntimeError('words of a library')
    monkeypatch.setattr(sys.modules['core.facts.tell'], 'tell', broken)
    outcome = go('evening')
    assert outcome.status == 'ok' and 'words of a library' not in outcome.summary and 'RuntimeError' in caplog.text


def test_a_morning_that_is_made_up_for_in_the_evening_is_left_to_it(collected, told):
    collected.now = shanghai('2026-12-26T21:40')
    outcome = go('morning')
    assert (outcome.status, outcome.error_category) == ('skipped', 'evening') and collected.calls == []
    collected.now = shanghai('2026-12-26T21:39')
    assert go('morning').status == 'ok'


def test_stopping_the_backend_ends_the_run_at_its_next_request(monkeypatch, told):
    began, ended = threading.Event(), threading.Event()

    def run(evening, clock, *, since, stop):
        began.set()
        ended.stopped = stop.wait(10)
        ended.set()
    monkeypatch.setattr(collect, 'run', run)

    async def stopped():
        task = asyncio.create_task(facts.evening(SATURDAY))
        await asyncio.to_thread(began.wait, 5)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    asyncio.run(stopped())
    assert ended.wait(5) and ended.stopped and told == []


def test_an_evening_and_a_morning_through_the_scheduler(monkeypatch, desk, told):
    build_ledger(desk, [opening('示例账户', cash={'CNY': '1000'}, date='2026-11-02', positions=[position('SHA:600036', '100', '30')])])
    world = World()
    source = Source(monkeypatch, world.answer)
    real = collect.run
    monkeypatch.setattr(collect, 'run', lambda evening, clock, **options: real(evening, clock, **{**options, 'stop': source.waits}))
    world.announce('600036', '示例:2026年度业绩预告', '2026-12-26 19:32')
    now = [shanghai('2026-12-26T21:39')]
    monkeypatch.setattr(scheduler, 'wall_clock', lambda: now[0])
    load_kinds()
    ours = [routine for routine in scheduler.registered() if routine.kind in facts.AT]

    async def tick(moment):
        now[0] = shanghai(moment)
        running = Scheduler(ours, now=lambda: now[0])
        with desk_store.pinned_now(now[0]):          # also when what was read is written down
            await running.tick()
            await running.settle()
        return running
    running = asyncio.run(tick('2026-12-26T21:40'))
    evening, morning = scheduler.run_for('facts_evening', SATURDAY), scheduler.run_for('facts_morning', SATURDAY)
    assert (evening['status'], evening['summary']) == ('ok', '读了 1 只，新公告 1 条') and morning['status'] == 'skipped'
    assert evening['detail'] == {'read': 1, 'unread': 0, 'new': 1} and told == [SATURDAY]
    assert [n.kind for n in store.notices('SHA:600036')] == ['F']
    with pytest.raises(RunRefused):
        running.request_run('facts_evening')          # done is done, as for the other routines
    world.down[NOTICES] = httpx.ConnectError('no route')
    for moment, status, attempts in (('2026-12-27T08:15', 'failed', 1), ('2026-12-27T08:30', 'failed', 2), ('2026-12-27T09:00', 'failed', 3)):
        asyncio.run(tick(moment))
        row = scheduler.run_for('facts_morning', '2026-12-27')
        assert (row['status'], row['attempts'], row['error_category']) == (status, attempts, 'provider')
    assert row['next_attempt_at'] is None and row['summary'] == '1 只的公告都没有读到：数据源连接失败'
    [notice] = notify.list_notifications()
    assert '公告与财报日（早）' in notice['title'] and '600036' not in str(notice)


SHARES = {'SHA:600036': '示例银行', 'SHE:000002': '示例地产', 'SHE:002594': '示例汽车'}


@pytest.fixture
def scheduled(monkeypatch, desk):
    """Three shares, a scripted source, and a scheduler with both looks and the brief: ``tick(moment)`` is one round of it."""
    build_ledger(desk, [opening('示例账户', cash={'CNY': '1000'}, date='2026-11-02', positions=[
        position(ticker, '100', '30', name) for ticker, name in SHARES.items()])])
    world = World()
    for ticker in SHARES:
        world.announce(ticker[4:], '示例:关于日常事项的公告', '2026-12-01 18:00')
    source, real, now = Source(monkeypatch, world.answer), collect.run, [None]
    monkeypatch.setattr(collect, 'run', lambda evening, clock, **options: real(evening, clock, **{**options, 'stop': source.waits}))
    monkeypatch.setattr(scheduler, 'wall_clock', lambda: now[0])
    load_kinds()
    kinds = {routine.kind: routine for routine in scheduler.registered()}

    # The program's own one, with every routine. Its loop does not run here: each round below is made by hand, of these kinds alone.
    monkeypatch.setattr(scheduler, '_current', Scheduler(list(kinds.values()), now=lambda: now[0]))

    def tick(moment, *only):
        now[0] = shanghai(moment)

        async def round_():
            running = Scheduler([kinds[kind] for kind in only or facts.AT], now=lambda: now[0])
            await running.tick()
            await running.settle()
        with desk_store.pinned_now(now[0]):
            asyncio.run(round_())
        return {kind: scheduler.run_for(kind, moment[:10]) for kind in only or facts.AT}
    return types.SimpleNamespace(world=world, source=source, tick=tick, now=now)


def one_then_refused(source, answers=1):
    """The source answers so many requests for a list and refuses the rest, until ``well()``."""
    whole, left = source.answer, [answers]

    def answer(host, params):
        if host == NOTICES:
            left[0] -= 1
            if left[0] < 0:
                return httpx.Response(503)
        return whole(host, params)
    source.answer = answer

    def well():
        source.answer = whole
    return well


def test_a_run_that_was_cut_short_is_made_again_for_what_is_missing(scheduled, told):
    """It used to count as done: four of five companies stood unread in the brief of a morning whose source was well a minute later."""
    well = one_then_refused(scheduled.source)
    row = scheduled.tick('2027-01-20T08:15')['facts_morning']
    assert (row['status'], row['error_category'], row['summary']) == ('failed', 'provider', '读了 1 只，2 只没有读到')
    assert row['next_attempt_at'] == '2027-01-20T08:30:00+08:00'
    well()
    scheduled.source.seen.clear()
    scheduled.world.announce('002594', '示例:2026年度业绩预亏公告', '2027-01-19 22:30')
    row = scheduled.tick('2027-01-20T08:30')['facts_morning']
    assert (row['status'], row['summary'], row['attempts']) == ('ok', '读了 3 只，新公告 4 条', 2), 'with the first one of the first attempt'
    assert len(scheduled.source.asked(NOTICES)) == 2, 'only the two that were missing'


def test_the_notice_waits_for_the_attempt_that_reads_the_rest(scheduled, told):
    scheduled.tick('2027-01-20T08:15')
    well = one_then_refused(scheduled.source)
    assert scheduled.tick('2027-01-20T21:40')['facts_evening']['status'] == 'failed' and told == []
    well()
    assert scheduled.tick('2027-01-20T21:55')['facts_evening']['status'] == 'ok' and told == ['2027-01-20']


def test_what_cannot_be_read_three_times_ends_the_run_without_an_alarm(scheduled, told):
    scheduled.tick('2027-01-20T08:15')
    one_then_refused(scheduled.source)
    said = [scheduled.tick(f'2027-01-20T{at}')['facts_evening'] for at in ('21:40', '21:55', '22:25')]
    assert [(row['status'], row['summary']) for row in said] == [(status, '读了 1 只，2 只没有读到') for status in ('failed', 'failed', 'ok')]
    assert said[-1]['next_attempt_at'] is None and told == ['2027-01-20'] and notify.list_notifications() == []


# -- the brief and the look that begin in the same minute -------------------------------------------------------

@pytest.fixture
def quotes(monkeypatch):
    """The pre-market brief's own work as a stand-in: the section of the companies alone, made for the moment at which it begins."""
    from core.routines import premarket

    async def build(day, *, runtime, ledger, news_provider):
        now = scheduler.wall_clock()
        held = [('示例账户', ticker, name) for ticker, name in SHARES.items()]
        part = brief.section(held, SessionClock(lambda: now), day, now)
        return briefs.assemble(briefs.PREMARKET, day, now, [part]), []
    monkeypatch.setattr(premarket, 'build', build)
    monkeypatch.setattr('core.market.runtime.get_market_runtime', lambda: types.SimpleNamespace(clock=SessionClock(scheduler.wall_clock)))
    return premarket


def texts_of(day):
    [part] = briefs.load(briefs.PREMARKET, day)['sections']
    return {fact['label']: fact['text'] for fact in part['facts'] if fact['metric'] != 'results_soon_count'}


BOTH = ('premarket', 'facts_morning')


def test_after_a_late_start_the_brief_is_made_after_the_look_at_the_announcements(scheduled, told, quotes):
    """The server was off for two days and comes back at 13:00: both runs are due in the same round."""
    scheduled.tick('2027-01-26T08:15')
    scheduled.tick('2027-01-26T08:45', *BOTH)
    scheduled.world.announce('600036', '示例:关于收到行政处罚决定书的公告', '2027-01-27 19:00')
    scheduled.world.announce('000002', '示例:关于重大事项停牌的公告', '2027-01-28 10:00')
    rows = scheduled.tick('2027-01-29T13:00', *BOTH)
    assert rows['facts_morning']['status'] == 'ok' and briefs.load(briefs.PREMARKET, '2027-01-29') is None
    waits = rows['premarket']
    assert (waits['status'], waits['error_category'], waits['summary'], waits['attempts']) == ('pending', 'waiting', '公告还在读取，读完就生成', 0)
    assert waits['next_attempt_at'] == '2027-01-29T13:00:50+08:00', 'the next round'
    assert scheduled.tick('2027-01-29T13:01', *BOTH)['premarket']['status'] == 'ok'
    said = texts_of('2027-01-29')
    assert said['示例银行'] == said['示例地产'] == '1 件' and '没有公告' in said['其余 1 只（1 月 26 日 8:45 到今天 13:00）']


def test_a_look_that_takes_too_long_or_never_begins_does_not_keep_the_brief(scheduled, told, quotes, monkeypatch):
    for minute in range(9):
        assert scheduled.tick(f'2027-01-29T13:{minute:02d}', 'premarket')['premarket']['error_category'] == 'waiting', 'it is due and has no row'
    assert scheduled.tick('2027-01-29T13:10', 'premarket')['premarket']['status'] == 'ok'
    assert '还没有取过公告' in texts_of('2027-01-29').values()
    monkeypatch.setattr(scheduler, '_current', Scheduler([], now=scheduler.wall_clock))
    assert scheduled.tick('2027-02-01T08:45', 'premarket')['premarket']['status'] == 'ok', 'a scheduler without the look: nothing to wait for'


def test_with_either_part_switched_off_nobody_waits(scheduled, told, quotes, monkeypatch):
    with monkeypatch.context() as patch:
        patch.setenv('TRACKER_FACTS', '0')
        assert scheduled.tick('2027-01-29T13:00', 'premarket')['premarket']['error_category'] != 'waiting'
    monkeypatch.setenv('TRACKER_PREMARKET', '0')
    assert scheduled.tick('2027-02-01T13:00', 'premarket')['premarket']['status'] == 'skipped'


def test_a_brief_that_lacks_announcements_is_made_once_more_after_the_next_attempt(scheduled, told, quotes):
    scheduled.tick('2027-01-26T08:15')
    scheduled.tick('2027-01-26T08:45', *BOTH)
    scheduled.world.announce('600036', '示例:关于收到行政处罚决定书的公告', '2027-01-26 22:30')
    scheduled.world.down[NOTICES] = httpx.ConnectError('no route')
    scheduled.tick('2027-01-27T08:15'), scheduled.tick('2027-01-27T08:30')
    row = scheduled.tick('2027-01-27T08:45', *BOTH)['premarket']
    assert (row['status'], row['error_category'], row['summary']) == ('pending', 'waiting', '有公告还没有读到，读到后会再生成一次')
    assert row['next_attempt_at'] == '2027-01-27T09:00:00+08:00' and '没有取到公告' in ''.join(texts_of('2027-01-27').values())
    ready = [item['title'] for item in notify.list_notifications()]
    assert ready == ['盘前简报', '盘前简报'], 'yesterday\'s and this one: it is there and is announced, at its time'
    scheduled.world.down.clear()
    assert scheduled.tick('2027-01-27T09:00', *BOTH)['facts_morning']['status'] == 'ok'
    row = scheduled.tick('2027-01-27T09:01', *BOTH)['premarket']
    assert (row['status'], row['attempts'], row['next_attempt_at']) == ('ok', 1, None) and texts_of('2027-01-27')['示例银行'] == '1 件'
    assert [item['title'] for item in notify.list_notifications()] == ready, 'and announced once'


def test_when_no_attempt_is_left_the_brief_stays_as_it_is(scheduled, told, quotes):
    scheduled.world.down[NOTICES] = httpx.ConnectError('no route')
    for at in ('08:15', '08:30', '09:00'):
        scheduled.tick(f'2027-01-27T{at}')
    row = scheduled.tick('2027-01-27T09:01', *BOTH)['premarket']
    assert row['status'] == 'ok' and row['next_attempt_at'] is None


def test_a_brief_made_late_in_the_evening_is_not_put_off_beyond_its_day(scheduled, told, quotes):
    scheduled.world.down[NOTICES] = httpx.ConnectError('no route')
    both = ('premarket', 'facts_evening')
    assert scheduled.tick('2027-01-27T23:50', *both)['premarket']['error_category'] == 'waiting'
    assert scheduled.tick('2027-01-27T23:51', *both)['premarket']['status'] == 'ok', 'the next attempt is after midnight'
