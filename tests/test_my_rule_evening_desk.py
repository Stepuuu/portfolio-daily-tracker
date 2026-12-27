"""The evening run on everything the program itself has: a ledger, the store of prices with an invented source behind it, the calculation, the
standing rule, the scheduler, the notifications and the pages' answers (test 23 of the design: the state after the run is what the GET says).
Invented accounts, trades and prices."""
import asyncio
import json
from datetime import date, datetime, timedelta

import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api import my_rule, routines
from backtesting.data.actions import Actions
from backtesting.strategies.spec import normalize_spec
from core import notify
from core.market.calendar import CN, SHANGHAI, SessionClock
from core.market.runtime import set_market_runtime
from core.my_rule import evening, look, service, starts, store
from core.rule_check import service as check
from core.routines import scheduler
from core.routines.scheduler import Routine, Scheduler
from tests.fakes import FakeClock, ScriptedSource, book, build_ledger, fake_runtime, fx_rate, opening, position, trade

LONG, STUDY = '长期账户', '研究账户'
FALLS, HALTED, STEADY = 'SHA:600000', 'SHA:600004', 'SHE:000001'
RULE = {'version': 2, 'name': '跌破就走', 'entry': {'rule': 'always'},
        'exits': [{'rule': 'compare', 'left': {'indicator': 'close'}, 'op': '<', 'right': 9.5}]}
SESSIONS = [day.date().isoformat() for day in pd.bdate_range('2025-12-01', '2026-04-03') if SessionClock().is_trading_day(CN, day.date())]


def closes(**since):
    """10 until a day, from then on another price: {'2026-03-05': 9.4}."""
    changes, close, out = sorted((day.replace('d', '', 1).replace('_', '-'), price) for day, price in since.items()), 10.0, {}
    for day in SESSIONS:
        close = next((price for at, price in reversed(changes) if at <= day), 10.0)
        out[day] = close
    return out


class Source:
    """The loader of the backtester: a bar is there from 16:00 of its day, or from the moment in ``late``; ``without``: days without one."""
    prices, late, without, now, asked = {}, {}, {}, None, []

    def __init__(self, source='', now=None):
        pass

    def _days(self, ticker, first, last):
        for day in self.prices[ticker]:
            there = datetime.fromisoformat(self.late.get((ticker, day), f'{day} 16:00')).replace(tzinfo=SHANGHAI)
            if first <= day <= last and there <= Source.now() and day not in self.without.get(ticker, ()):
                yield day

    def get_daily(self, ticker, first, last, adjust=''):
        Source.asked.append((f'{Source.now():%m-%d %H:%M}', ticker))
        days = [*self._days(ticker, first, last)]
        frame = pd.DataFrame({name: [self.prices[ticker][day] for day in days] for name in ('open', 'high', 'low', 'close')},
                             index=pd.DatetimeIndex(days, name='date'), dtype=float)
        frame = frame.assign(volume=1e6, amount=1e7)
        frame.attrs.update(source='test', fetched_at=Source.now().isoformat())
        return frame

    def get_actions(self, ticker, first, last):
        return Actions(answered=['test'], fetched_at=Source.now().isoformat())

    def get_second_source(self, ticker, first, last):
        return None

    def refresh_facts(self, ticker, directory=None):
        pass


class Owner:
    def __init__(self, tmp_path, monkeypatch):
        portfolio = tmp_path / 'portfolio'
        portfolio.mkdir()
        for name, folder in (('PORTFOLIO_DIR', portfolio), ('TRACKER_BACKTEST_DIR', tmp_path / 'backtest'), ('TRACKER_STRATEGY_DIR', tmp_path / 'strategies')):
            monkeypatch.setenv(name, str(folder))
        for name in ('TRACKER_DEMO_MODE', 'TRACKER_LAB_ONLY', 'TRACKER_QUOTE_SOURCE', evening.DISABLE_ENV):
            monkeypatch.delenv(name, raising=False)
        monkeypatch.setattr('backtesting.data.loader.DataLoader', Source)
        self.now = FakeClock('2026-03-01 20:00')
        self.runtime = fake_runtime(self.now, ScriptedSource(rates={'USD': fx_rate('USD', '7'), 'HKD': fx_rate('HKD', '0.9')}))
        set_market_runtime(self.runtime)
        check.forget()
        Source.prices, Source.late, Source.without, Source.now, Source.asked = {}, {}, {}, self.now, []
        self.ledger = build_ledger(portfolio, [
            opening(LONG, cash={'CNY': '50000'}, date='2026-02-27', positions=[position(FALLS, '1000', '10', '示例银行'), position(STEADY, '500', '10', '示例医药')]),
            opening(STUDY, cash={'CNY': '50000'}, date='2026-02-27', positions=[position(HALTED, '800', '10', '示例能源')])])
        app = FastAPI()
        app.include_router(my_rule.router, prefix='/api/my-rule')
        app.include_router(routines.router, prefix='/api/routines')
        self.client, self.seen = TestClient(app), []
        state = service.state

        def watched(clock, evening=None):
            found = state(clock, evening)
            if evening is not None:
                self.seen.append(found)
            return found
        monkeypatch.setattr(service, 'state', watched)

    def confirms(self, rule=RULE):
        clock = self.runtime.clock
        store.add_version(confirmed_at=clock.now(), starts=starts.starts_at(clock.now(), clock), origin='own' if rule else 'stop',
                          name=rule and rule['name'], rule=rule and normalize_spec(rule))

    def at(self, *moments):
        async def go(planner):
            await planner.tick()
            await planner.settle()
        for moment in moments:
            self.now.set(moment)
            asyncio.run(go(Scheduler([Routine(evening.KIND, evening.due, evening.run, evening.TITLE, retry_until=evening.retry_until)], now=self.now)))

    def get(self):
        answer = self.client.get('/api/my-rule')
        assert answer.status_code == 200, answer.text
        return answer.json()

    def spans(self):
        return self.get()['spans']

    def check_the_page(self):
        """What the page shows after a run is what the run saw. Only the time of the look is written by the run itself."""
        page, run = self.get(), json.loads(json.dumps(self.seen[-1], ensure_ascii=False))
        detail = self.run()['detail']
        assert page.pop('checked_at') == detail['at'] and run.pop('checked_at') != detail['at']
        assert page == run
        return page

    def run(self, day=None):
        return scheduler.run_for(evening.KIND, day or f'{self.now():%Y-%m-%d}')


def notes(unread=False):
    return [item for item in reversed(notify.list_notifications(limit=200)) if not unread or item['read_at'] is None]


@pytest.fixture
def owner(tmp_path, monkeypatch):
    yield Owner(tmp_path, monkeypatch)
    set_market_runtime(None)
    check.forget()


def test_the_state_after_the_run_is_what_the_get_says(owner):
    Source.prices = {FALLS: closes(d2026_03_05=9.4), HALTED: closes(), STEADY: closes()}
    owner.confirms()
    assert owner.get()['checked_at'] is None and owner.get()['requests'] == []
    for day in ('2026-03-02', '2026-03-03', '2026-03-04'):
        owner.at(f'{day} 17:30')
        page = owner.check_the_page()
        assert page['requests'] == [] and page['update'] is None and [close['to'] for close in page['closes']] == [day]
        assert owner.run()['status'] == 'ok' and owner.run()['summary'] == '规则现在没有要求卖的'
    assert notes() == []

    owner.at('2026-03-05 17:30')
    [asked] = owner.check_the_page()['requests']
    assert (asked['ticker'], asked['decided'], asked['new'], asked['due_on']) == (FALLS, '2026-03-05', True, '2026-03-06')
    [note] = notes(unread=True)
    assert (note['title'], note['level']) == ('你的规则要求卖：示例银行', 'warning')
    assert note['body'].splitlines()[0] == '示例银行：3 月 5 日收盘价小于 9.5。按规则，下一个交易日开盘卖。'
    assert store.told()[asked['id']].first_on == '2026-03-05' and owner.run()['summary'] == '规则正要求卖 1 只'

    owner.at('2026-03-06 17:30')
    [again] = owner.check_the_page()['requests']
    assert (again['id'], again['new'], again['sessions'], again['day']) == (asked['id'], False, 0, '2026-03-06')
    [note] = notes(unread=True)
    assert note['level'] == 'info' and note['body'] == '之前就要求卖的，还没有卖。', 'what he knows is not told again at length'

    # He sells; it is booked on the same evening, and the next one has nothing to say.
    owner.now.set('2026-03-06 21:00')
    book(owner.ledger, [trade('sell', FALLS, '1000', '9.4', account=LONG, date='2026-03-06')])
    assert owner.get()['requests'] == []
    owner.at('2026-03-09 17:30')
    page = owner.check_the_page()
    assert page['requests'] == [] and store.told()[asked['id']].ended == 'sold' and len(notes()) == 2
    assert notes(unread=True) == [], 'what was asked for is done: nothing waits for him any more'


def test_what_he_did_otherwise_is_asked_once(owner):
    Source.prices = {FALLS: closes(), HALTED: closes(), STEADY: closes()}
    owner.confirms()
    owner.at('2026-03-02 17:30')
    owner.now.set('2026-03-03 14:00')
    book(owner.ledger, [{**trade('sell', STEADY, '500', '10', account=LONG, date='2026-03-03'), 'name': '示例医药'}])
    owner.at('2026-03-03 17:30')
    [sale] = owner.check_the_page()['news']
    assert (sale['kind'], sale['code'], sale['ticker'], sale['name']) == ('sale', 'early', STEADY, '示例医药') and notes() == []
    owner.at('2026-03-04 17:30')
    assert owner.check_the_page()['news'] == []


def test_a_late_close_is_waited_for_and_a_halted_stock_on_the_first_evening_only(owner):
    Source.prices = {FALLS: closes(d2026_03_05=9.4), HALTED: closes(), STEADY: closes()}
    Source.late[FALLS, '2026-03-05'] = '2026-03-05 18:20'
    Source.without = {HALTED: ('2026-03-05', '2026-03-06', '2026-03-09')}
    owner.confirms()
    owner.at('2026-03-04 17:30', '2026-03-05 17:30')
    saved = owner.run()
    assert saved['status'] == 'pending' and saved['detail']['late'] == [FALLS, HALTED] and notes() == []
    owner.check_the_page()
    Source.asked.clear()
    owner.at('2026-03-05 18:40')
    assert sorted(Source.asked) == [('03-05 18:40', FALLS), ('03-05 18:40', HALTED)] and [note['title'] for note in notes()] == ['你的规则要求卖：示例银行']
    assert owner.check_the_page()['requests'][0]['new'] and owner.run()['detail']['late'] == [HALTED]
    owner.at('2026-03-05 19:50')
    owner.check_the_page()
    assert owner.run()['status'] == 'ok' and len(notes()) == 1
    for day in ('2026-03-06', '2026-03-09', '2026-03-10'):
        owner.at(f'{day} 17:30')
        owner.check_the_page()
        assert owner.run()['status'] == 'ok' and owner.run()['detail']['late'] == []


def test_a_halt_is_named_once_and_its_request_waits_for_the_first_open(owner):
    Source.prices = {FALLS: closes(), HALTED: closes(d2026_03_04=9.4), STEADY: closes()}
    Source.without = {HALTED: ('2026-03-05', '2026-03-06', '2026-03-09')}
    owner.confirms()
    named, waits = [], []
    for day in ('2026-03-04', '2026-03-05', '2026-03-06', '2026-03-09', '2026-03-10'):
        owner.at(f'{day} 17:30', f'{day} 18:40', f'{day} 19:50')
        page = owner.check_the_page()
        named.append([note['text'] for note in page['notes'] if note['code'] == 'no_price'])
        waits.append(page['requests'][0]['wait'])
    assert named == [[], [], ['示例能源 3 月 5 日没有成交价，可能停牌，有了再看。'], [], []]
    assert waits == ['next', 'missing', 'halt', 'halt', None], 'on the first evening without a price it is not said to be sold at an open that is over'


def test_a_rule_that_is_stopped_says_no_more(owner):
    Source.prices = {FALLS: closes(d2026_03_05=9.4), HALTED: closes(), STEADY: closes()}
    owner.confirms()
    owner.at('2026-03-05 17:30')
    owner.now.set('2026-03-05 21:00')
    owner.confirms(None)
    owner.at('2026-03-06 17:30')
    saved = owner.run()
    assert (saved['status'], saved['summary']) == ('skipped', '现在没有在用的规则') and len(notes()) == 1
    assert owner.spans() == [{'from': '2026-03-02', 'until': '2026-03-05'}]
    assert [row.ended for row in store.told().values() if row.kind == 'ask'] == ['out']
    page = owner.get()
    assert page['rule'] is None and page['requests'] == []
    owner.at('2026-03-09 17:30')
    assert owner.run()['status'] == 'skipped' and len(notes()) == 1


def test_stopping_takes_back_the_notification_nobody_has_read(owner):
    """你的规则要求卖 must not wait for him any more once the rule is gone; one he has read stays as it is."""
    Source.prices = {FALLS: closes(d2026_03_05=9.4), HALTED: closes(), STEADY: closes()}
    owner.confirms()
    owner.at('2026-03-05 17:30')
    assert len(notes(unread=True)) == 1
    owner.now.set('2026-03-05 21:00')
    assert owner.client.post('/api/my-rule/stop', json={'token': str(owner.get()['rule']['id'])}).status_code == 200
    assert notes(unread=True) == [] and len(notes()) == 1


def test_the_brief_page_knows_how_much_place_the_block_takes(owner):
    """It is told with the briefs, without working the rule out, and what the block then speaks of is that."""
    Source.prices = {FALLS: closes(d2026_03_05=9.4), HALTED: closes(d2026_03_05=9.4), STEADY: closes()}

    def spoken():
        state = owner.get()
        return {'stocks': len({request['ticker'] for request in state['requests']}), 'trades': len(state['news'])}
    assert evening.expected() is None
    owner.confirms()
    owner.now.set('2026-03-02 09:00')
    assert evening.expected() == spoken() == {'stocks': 0, 'trades': 0}, 'its first evening is still to come'
    owner.at('2026-03-04 17:30')
    assert evening.expected() == spoken() == {'stocks': 0, 'trades': 0}
    owner.at('2026-03-05 17:30')
    assert evening.expected() == spoken() == {'stocks': 2, 'trades': 0}
    [first, second] = owner.get()['requests']
    assert owner.client.post('/api/my-rule/answers', json={'subject': first['id'], 'code': 'on_purpose'}).status_code == 200
    assert evening.expected() == {'stocks': 1, 'trades': 0}
    owner.now.set('2026-03-06 14:00')
    book(owner.ledger, [{**trade('sell', STEADY, '500', '10', account=LONG, date='2026-03-06'), 'name': '示例医药'}])
    owner.at('2026-03-06 17:30')
    assert evening.expected() == spoken() == {'stocks': 1, 'trades': 1}
    owner.confirms(None)
    assert evening.expected() is None


def test_without_a_look_since_the_rule_began_a_place_for_one_is_kept(owner):
    Source.prices = {FALLS: closes(d2026_03_05=9.4), HALTED: closes(), STEADY: closes()}
    owner.confirms()
    owner.now.set('2026-03-02 17:29')
    assert evening.expected() == {'stocks': 0, 'trades': 0}
    owner.now.set('2026-03-06 09:00')
    assert evening.expected() == {'stocks': 1, 'trades': 0}, 'the backend was off since; nobody has looked'


def test_a_rule_that_looks_back_further_is_checked_on_its_first_evening(owner):
    """The stop asks for the bars of a week. The 20-day average that follows needs a month more, and has it on the evening on which it begins."""
    Source.prices = {FALLS: closes(d2026_03_04=9.8), HALTED: closes(), STEADY: closes()}
    owner.confirms({'version': 2, 'name': '亏 8% 就走', 'entry': {'rule': 'always'}, 'stop_pct': 8, 'exits': []})
    owner.at('2026-03-02 17:30', '2026-03-03 17:30')
    owner.now.set('2026-03-03 21:00')
    average = {'rule': 'compare', 'left': {'indicator': 'close'}, 'op': '<', 'right': {'indicator': 'sma', 'period': 20}}
    owner.confirms({'version': 2, 'name': '跌破均线就走', 'entry': {'rule': 'always'}, 'exits': [average]})
    owner.at('2026-03-04 17:30')
    page = owner.check_the_page()
    assert page['unwatched'] == [] and page['update'] is None and owner.run()['detail']['late'] == []
    assert [(asked['ticker'], asked['decided'], asked['because']) for asked in page['requests']] == [(FALLS, '2026-03-04', ['收盘价小于 20 日均线'])]
    assert [note['title'] for note in notes()] == ['你的规则要求卖：示例银行']


def test_before_a_rule_that_looks_back_further_begins_the_dialog_names_the_prices_it_lacks(owner):
    Source.prices = {FALLS: closes(), HALTED: closes(), STEADY: closes()}
    owner.confirms({'version': 2, 'name': '亏 8% 就走', 'entry': {'rule': 'always'}, 'stop_pct': 8, 'exits': []})
    owner.at('2026-03-02 17:30')
    owner.now.set('2026-03-02 21:00')
    preview = owner.client.get('/api/my-rule/preview', params={'rule': 'ready:below_sma_20'}).json()
    assert set(preview['update']['tickers']) == {FALLS, HALTED, STEADY} and preview['update']['start'] < '2026-01-20'
    assert preview['first_evening'] == {'names': [], 'unknown': 3, 'text': '行情还不够，说不了第一个晚上会要求卖哪些。'}
    assert '还差' in preview['holdings'][0]['text']


def test_stopped_and_begun_again_the_old_request_is_not_said_again(owner):
    """The price has not come back. Between the stop and the first close of the next rule there is nothing to ask for, and the dialog said so."""
    Source.prices = {FALLS: closes(d2026_03_05=9.1), HALTED: closes(), STEADY: closes()}
    owner.confirms()
    owner.at('2026-03-05 17:30')
    owner.now.set('2026-03-05 21:00')
    owner.confirms(None)
    owner.now.set('2026-03-06 10:00')
    preview = owner.client.get('/api/my-rule/preview', params={'rule': 'ready:stop_8'}).json()
    assert [(item['code'], item['text']) for item in preview['warnings']] == [('restart', '停用时要求卖的 示例银行 不再提醒，记录还在；新的从接手价重新算。')]
    owner.confirms({'version': 2, 'name': '亏 8% 就走', 'entry': {'rule': 'always'}, 'stop_pct': 8, 'exits': []})
    assert owner.get()['requests'] == [], 'it has been stopped, and the new one has not begun'
    owner.at('2026-03-06 17:30')
    assert owner.run()['status'] == 'skipped' and owner.get()['requests'] == []
    owner.at('2026-03-09 17:30')
    page = owner.check_the_page()
    assert page['requests'] == [] and page['notes'] == [] and len(notes()) == 1, 'from 9.1 the new stop is far away'
    assert owner.spans() == [{'from': '2026-03-02', 'until': '2026-03-05'}, {'from': '2026-03-09', 'until': None}]


def test_a_rule_that_has_not_begun_says_so(owner):
    Source.prices = {FALLS: closes(d2026_02_27=9.4), HALTED: closes(), STEADY: closes()}
    owner.now.set('2026-02-27 17:00')
    owner.confirms()
    owner.at('2026-02-27 17:30')
    assert (owner.run()['status'], owner.run()['summary']) == ('skipped', '规则还没有开始') and owner.get()['next']['starts']['a_share'] == '2026-03-02'
    owner.at('2026-03-02 17:30')
    [asked] = owner.check_the_page()['requests']
    assert (asked['ticker'], asked['decided']) == (FALLS, '2026-03-02') and len(notes(unread=True)) == 1
