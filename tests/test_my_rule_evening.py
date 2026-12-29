"""The evening run of the standing rule (core/my_rule/evening.py): when it runs, what it says, what it leaves, and what a late close does."""
import asyncio
import copy
import json
import re
from collections import namedtuple
from datetime import date, datetime, time, timedelta
from pathlib import Path

import pandas as pd
import pytest

import core.my_rule
from core import desk_store, notify
from core.market.calendar import CN, HK, SHANGHAI, US, SessionClock
from core.market.instruments import parse
from core.market.runtime import set_market_runtime
from core.my_rule import evening
from core.routines import scheduler
from core.routines.scheduler import Routine, RunRefused, Scheduler
from core.texts import english, msg
from core.trade_review import ReviewUnavailable
from tests.fakes import FakeClock, ScriptedSource, fake_runtime

EXAMPLES = json.loads((Path(__file__).parents[1] / 'dashboard/frontend/tests/fixtures/myRule.json').read_text('utf8'))
STATE = EXAMPLES['GET /api/my-rule']
BANK, POWER = 'SHA:609999', 'SHA:609997'
KIND = evening.KIND


# -- when it runs ----------------------------------------------------------------------------------------

def weekdays(first, last):
    while first <= last:
        if first.weekday() < 5:
            yield first
        first += timedelta(days=1)


def run_on(day, clock=SessionClock()):
    return evening._run_on(clock, day)


def test_every_final_bar_is_told_before_its_market_opens_again():
    from backtesting.data.store import bar_final_at
    clock, idle = SessionClock(), []
    runs = [run_on(day) for day in weekdays(date(2026, 1, 1), date(2027, 12, 31))]
    runs = [moment for moment in runs if moment is not None]
    for market in (CN, HK, US):
        day, left = date(2026, 1, 1), []
        while day < date(2027, 12, 20):
            if clock.is_trading_day(market, day):
                final = bar_final_at(day, market)
                told = next(moment for moment in runs if moment >= final)
                assert told < clock.next_open(market, final), (market, day)
                left.append(clock.next_open(market, final) - told)
            day += timedelta(days=1)
        assert min(left) == {CN: timedelta(hours=16), HK: timedelta(hours=16), US: timedelta(hours=4)}[market]
    # Weekdays on which no market has anything new: spring festival after a New York holiday, and Easter.
    idle = [day.isoformat() for day in weekdays(date(2026, 1, 2), date(2027, 12, 31)) if run_on(day) is None]
    assert idle == ['2026-02-17', '2026-04-06']


@pytest.mark.parametrize('day, runs', [
    ('2026-03-13', True), ('2026-03-14', False), ('2026-03-15', False), ('2026-03-16', True),
    ('2026-10-01', True),                        # the mainland and Hong Kong are closed; New York had a session last night
    ('2026-02-17', False)])
def test_it_is_due_at_half_past_five_also_on_a_mainland_holiday(day, runs):
    clock = FakeClock(f'{day} 09:00')
    assert evening.due(clock.session()) == (datetime.combine(date.fromisoformat(day), time(17, 30), tzinfo=SHANGHAI) if runs else None)


def test_the_evening_before_a_market_opens_after_a_long_pause():
    """Worked out here from the calendar alone: the last weekday before the opening (New York opens after the run of the same day)."""
    clock, expected, found = SessionClock(), {CN: [], HK: [], US: []}, {CN: [], HK: [], US: []}
    for market in expected:
        for day in weekdays(date(2026, 1, 2), date(2027, 12, 20)):
            if clock.is_trading_day(market, day) and (day - clock.previous_trading_day(market, day)).days > 4:
                before = day if market == US else day - timedelta(days=1)
                while before.weekday() > 4:
                    before -= timedelta(days=1)
                expected[market].append(before)
            if run_on(day) is not None and evening._reopens(clock, market, run_on(day)):
                found[market].append(day)
    assert found == expected and [len(days) for days in found.values()] == [7, 3, 0]


# -- what it says ----------------------------------------------------------------------------------------

def request(**fields):
    return {**copy.deepcopy(STATE['requests'][0]), **fields}


def state_of(*requests, news=(), **fields):
    names = dict.fromkeys(item['name'] for item in [*requests, *(item for item in news if item['asks_sale'])])
    return {**copy.deepcopy(STATE), 'requests': [*requests], 'news': [*news], 'asks': [*names], **fields}


def line(**fields):
    """What is said of a request he was not told of before."""
    [told] = evening.notice(state_of(request(**{'new': True, **fields})), '2026-03-13').lines
    return told


ASKED_TODAY = dict(id='ask:9f8e7d6c5b4a3f2e', ticker=POWER, name='示例能源', account='研究账户', shares='500', decided='2026-03-13', day=None,
                   price=None, wait='next', due_on='2026-03-16', sessions=None, in_time=True, new=True, bought_by_rule=False, close='9.1')


def test_the_two_notifications_of_the_contract():
    first = state_of(request(sessions=1), request(id='ask:0', ticker='SHA:609998', name='示例电子', account='研究账户', shares='1000', sessions=1))
    second = copy.deepcopy(STATE)
    second['news'][0]['sale'] = request(**ASKED_TODAY)
    for state, day in ((first, '2026-03-10'), (second, '2026-03-13')):
        told, wanted = evening.notice(state, day), EXAMPLES[f'notification ({day})']
        assert {'level': told.level, 'title': told.title, 'body': told.body, 'dedupe_key': f'my_rule:{day}'} == wanted


def test_the_state_as_the_contract_has_it_is_enough_for_a_true_sentence():
    told = evening.notice(STATE, '2026-03-13')
    assert (told.level, told.title) == ('warning', '你的规则要求卖：示例能源')
    assert told.lines == ('示例能源：3 月 13 日买入，规则没有要求买，现在就满足卖出条件。', '还有 1 只之前就要求卖：示例银行。')


PARTS = [{'day': '2026-03-06', 'sessions': 4, 'shares': '400'}, {'day': '2026-03-09', 'sessions': 4, 'shares': '100'}, {'day': None, 'sessions': None, 'shares': '100'}]


@pytest.mark.parametrize('fields, said', [
    (dict(decided='2026-03-13', day=None, wait='next', sessions=None), '示例银行：3 月 13 日收盘价小于 9.5。按规则，下一个交易日开盘卖。'),
    (dict(day=None, wait='limit', sessions=None), '示例银行：3 月 6 日收盘价小于 9.5。一字跌停，那天卖不掉。能卖的那天开盘卖。'),
    (dict(day=None, wait='halt', sessions=None), '示例银行：3 月 6 日收盘价小于 9.5。停牌，卖不掉。复牌那天开盘卖。'),
    (dict(day=None, wait='missing', due_on='2026-03-13', sessions=None), '示例银行：3 月 6 日收盘价小于 9.5。3 月 13 日的收盘价还没有，可能停牌。能卖的那天开盘卖。'),
    # Shares that are not all to be sold on one day: both days, never the first with the reasons of both.
    (dict(parts=PARTS, sessions=4), '示例银行：3 月 6 日收盘价小于 9.5。按规则，一部分当天就该卖，一部分 3 月 9 日开盘该卖，一部分下一个交易日开盘卖。'),
    (dict(parts=PARTS[1:], sessions=4, wait='halt'), '示例银行：3 月 6 日收盘价小于 9.5。按规则，一部分 3 月 9 日开盘该卖，一部分等能卖的那天开盘卖。'),
    (dict(parts=[{**part, 'sessions': 0} for part in PARTS[:2]], sessions=0), '示例银行：3 月 6 日收盘价小于 9.5。按规则，一部分当天就该卖，一部分 3 月 9 日开盘该卖。'),
    (dict(parts=PARTS[:2], sessions=4), '示例银行：3 月 6 日收盘价小于 9.5，最早该卖的一部分已经过了 4 个交易日。'),
    (dict(sessions=0), '示例银行：3 月 6 日收盘价小于 9.5。按规则，3 月 9 日开盘该卖。'),
    (dict(sessions=0, day='2026-03-06', reason='stop', because=['止损 8%'], level={'pct': '8', 'from': 'buy', 'price': '10.1'}),
     '示例银行：3 月 6 日到了止损价（止损 8%）。按规则，当天就该卖。'),
    (dict(reason='target', because=['止盈 20%'], level={'pct': '20', 'from': 'taken', 'price': '7.8'}),
     '示例银行：3 月 6 日到了止盈价（止盈 20%），已经过了 4 个交易日。'),
    (dict(reason='trailing', because=['从最高点回落 12%'], level={'pct': '12', 'from': 'high', 'price': '10.7'}),
     '示例银行：3 月 6 日从最高价回落了 12%，已经过了 4 个交易日。'),
    (dict(reason='max_hold', because=['持有满 60 个交易日']), '示例银行：3 月 6 日持有满 60 个交易日，已经过了 4 个交易日。'),
    (dict(because=['卖出条件 1：收盘价小于 9.5', '卖出条件 12：收盘价小于 20 日均线']), '示例银行：3 月 6 日收盘价小于 9.5，收盘价小于 20 日均线，已经过了 4 个交易日。'),

    (dict(decided='2025-12-30'), '示例银行：2025 年 12 月 30 日收盘价小于 9.5，已经过了 4 个交易日。'),
    (dict(again={'on': '2026-03-10', 'kind': 'fallen', 'pct': '8.8'}),
     '示例银行：从你 3 月 10 日说这次不按规则起，又跌了 8.8%。'),
    (dict(again={'on': '2026-03-10', 'kind': 'true_again', 'pct': None}),
     '示例银行：从你 3 月 10 日说这次不按规则起，卖出条件又成立了。'),
    (dict(again={'on': '2026-02-10', 'kind': 'later', 'pct': None}),
     '示例银行：从你 2 月 10 日说这次不按规则起，过了 20 个交易日，卖出条件还成立。'),
    # It rested because its condition was not true, and he was told that it would be said again.
    (dict(new=False, woken={'on': '2026-03-13', 'day': '2026-03-13'}), '示例银行：3 月 13 日卖出条件又成立了：收盘价小于 9.5。'),
    (dict(new=False, woken={'on': '2026-03-13', 'day': '2026-03-13'}, reason='stop', because=['止损 8%'], level={'pct': '8', 'from': 'buy', 'price': '10.1'}),
     '示例银行：3 月 13 日收盘又到了止损价（止损 8%）。'),
    (dict(new=False, woken={'on': '2026-03-13', 'day': '2026-03-12'}, reason='trailing', because=['从最高点回落 12%'], level={'pct': '12', 'from': 'high', 'price': '10.7'}),
     '示例银行：3 月 12 日收盘又从最高价回落了 12%。'),
    (dict(problem='2026-03-02 的成交价 10.1 不在当天最低 9 到最高 10 之间，可能是日期或价格记错了'), '示例银行：3 月 6 日规则要求卖，还没有了结，现在核对不了。')])
def test_a_line_for_each_kind_of_request(fields, said):
    assert line(**fields) == said


def test_a_condition_keeps_its_words_when_it_can_be_translated():
    from core.rule_check import words
    from backtesting.strategies.spec import normalize_spec
    rule = normalize_spec({'version': 2, 'entry': {'rule': 'always'}, 'exits': [{'rule': 'compare', 'left': {'indicator': 'close'}, 'op': '<', 'right': 9.5}]})
    [label] = words.conditions(rule)[-1:]
    told = line(because=[label])
    assert told == '示例银行：3 月 6 日收盘价小于 9.5，已经过了 4 个交易日。'
    assert english(told).startswith('示例银行: Mar 6: ') and not re.search('[一-鿿]', english(told).replace('示例银行', ''))


def test_one_line_for_each_stock():
    both = [request(new=True), request(id='ask:1', account='研究账户', shares='200', new=True)]
    assert evening.notice(state_of(*both), '2026-03-13').lines == ('示例银行：3 月 6 日收盘价小于 9.5，已经过了 4 个交易日。',)
    apart = [request(decided='2026-03-13', day=None, wait='next', sessions=None, new=True), request(id='ask:1', account='研究账户', new=True)]
    assert evening.notice(state_of(*apart), '2026-03-13').lines == (
        '示例银行：3 月 13 日收盘价小于 9.5。按规则，下一个交易日开盘卖。另外，3 月 6 日收盘价小于 9.5，已经过了 4 个交易日。',), 'which is which can be read'
    apart[1]['new'] = False
    assert evening.notice(state_of(*apart), '2026-03-13').lines == ('示例银行：3 月 13 日收盘价小于 9.5。按规则，下一个交易日开盘卖。',), 'he knows the other one'


def test_what_is_new_or_awake_stands_first_and_the_others_in_one_short_line():
    old = [request(id=f'ask:{name}', ticker=f'SHA:60{number:04}', name=name) for number, name in enumerate(('甲', '乙'))]
    fresh = request(id='ask:new', ticker='SHA:600008', name='丙', new=True, sessions=1)
    awake = request(id='ask:awake', ticker='SHA:600009', name='丁', again={'on': '2026-03-10', 'kind': 'fallen', 'pct': '8.8'})
    told = evening.notice(state_of(*old, fresh, awake), '2026-03-13')
    assert (told.level, told.title) == ('warning', '你的规则要求卖：丙、丁')
    assert told.body == '丙：3 月 6 日收盘价小于 9.5，已经过了 1 个交易日。\n丁：从你 3 月 10 日说这次不按规则起，又跌了 8.8%。\n还有 2 只之前就要求卖：甲、乙。'
    ignored = evening.notice(state_of(*old), '2026-03-13')
    assert (ignored.level, ignored.title, ignored.body) == ('info', '你的规则要求卖：甲、乙', '都是之前就要求卖的，还没有卖：甲、乙。'), 'it still comes every evening'
    assert evening.notice(state_of(old[0]), '2026-03-13').body == '之前就要求卖的，还没有卖。'
    twice = [old[0], {**old[0], 'id': 'ask:2', 'account': '研究账户'}, old[1]]
    assert evening.notice(state_of(*twice, fresh), '2026-03-13').lines[-1] == '还有 2 只之前就要求卖：甲、乙。', 'stocks are counted, not requests'


def test_shares_bought_after_the_request_are_said_once_without_blame():
    added = {'day': '2026-03-13', 'shares': '300', 'new': True}
    told = evening.notice(state_of(request(added=added)), '2026-03-13')
    assert told.body == '之前就要求卖的，还没有卖。\n示例银行：3 月 13 日又买的不在里面，从买入价另算。'
    assert evening.notice(state_of(request(added={**added, 'new': False})), '2026-03-13').body == '之前就要求卖的，还没有卖。'


def many(count, new=True):
    return [request(id=f'ask:{number}', ticker=f'SHA:60{number:04}', name=f'示例{number}号', new=new) for number in range(count)]


def test_the_title_names_two_stocks_and_counts_the_others():
    titles = [evening.notice(state_of(*many(count)), '2026-03-13').title for count in (1, 2, 3, 4)]
    assert titles == ['你的规则要求卖：示例0号', '你的规则要求卖：示例0号、示例1号', '你的规则要求卖：示例0号、示例1号 等 3 只', '你的规则要求卖：示例0号、示例1号 等 4 只']


def test_a_long_list_ends_with_a_count():
    told = evening.notice(state_of(*many(300)), '2026-03-13')
    assert len(told.lines) == evening.MOST_LINES + 1 and told.lines[-1] == '还有 280 只，点开看全部。' and len(told.body) < notify.MAX_BODY
    old = evening.notice(state_of(*many(300, new=False)), '2026-03-13')
    assert len(old.lines) == 1 and len(old.body) < 300


def test_only_a_new_request_is_a_warning_and_nothing_asked_is_no_notice():
    assert evening.notice(state_of(request()), '2026-03-13').level == 'info'
    assert evening.notice(state_of(request(), request(id='ask:1', new=True)), '2026-03-13').level == 'warning'
    quiet = state_of(news=[{**STATE['news'][0], 'asks_sale': False}], quiet=[request()], notes=[{'code': 'back'}], unwatched=[{'ticker': BANK}])
    assert evening.notice(quiet, '2026-03-13') is None
    assert evening.notice(state_of(request()), '2026-03-13', only=[]) is None


def test_the_text_can_be_joined_with_other_news_of_the_evening():
    """Making the lines reads nothing but the state, and what stands on the page every evening is not in them."""
    before = copy.deepcopy(STATE)
    told = evening.notice(STATE, '2026-03-13')
    assert STATE == before and told.body == '\n'.join(told.lines) and '由你决定' not in told.body
    assert told.href == '/review', 'the block with the reasons and 已经卖了，去记上, without any money'


KINDS = [dict(), ASKED_TODAY, dict(problem='他在长期账户买了 600 股，10.1 元'), dict(old_rule='2026-03-11'), dict(day=None, wait='limit', sessions=None),
         dict(day=None, wait='halt', sessions=None), dict(again={'on': '2026-03-10', 'kind': 'fallen', 'pct': '8.8'}), dict(sessions=0),
         dict(sessions=1), dict(again={'on': '2025-03-10', 'kind': 'later', 'pct': None}), dict(again={'on': '2026-03-10', 'kind': 'true_again', 'pct': None}),
         *(dict(reason=reason, because=['…'], level={'pct': '7', 'from': 'buy', 'price': '12.34'}, day=day, sessions=0)
           for reason in ('stop', 'target', 'trailing') for day in ('2026-03-06', '2026-03-09')),
         dict(new=True, parts=PARTS), dict(new=True, parts=PARTS[:2]), dict(new=True, parts=PARTS[1:], wait='limit'), dict(added={'day': '2026-03-13', 'shares': '500', 'new': True}),
         dict(new=True, day=None, wait='missing', due_on='2026-03-13', sessions=None), dict(new=False, woken={'on': '2026-03-13', 'day': '2026-03-13'}),
         *(dict(new=False, woken={'on': '2026-03-13', 'day': '2026-03-13'}, reason=reason, level={'pct': '7', 'from': 'buy', 'price': '12.34'}) for reason in ('stop', 'target', 'trailing'))]


@pytest.mark.parametrize('fields', KINDS)
def test_nothing_personal_is_in_a_notification_and_nothing_tells_him_to_sell(fields):
    told = evening.notice(state_of(request(**{'shares': '6789', 'price': '43.21', 'close': '56.78', 'new': True, **fields})), '2026-03-13')
    text = f'{told.title}\n{told.body}'
    for personal in ('长期账户', '研究账户', '6789', '600 股', '500', '43.21', '56.78', '12.34', '10.1', '¥', '元'):
        assert personal not in text, personal
    assert not re.search('请卖|应该卖|建议|立刻|赶紧|快卖|今天', text)


@pytest.mark.parametrize('fields', KINDS)
def test_every_text_has_its_english(fields):
    asks = request(**{'new': True, **fields, 'name': 'Sample', 'because': ['close below 9.5']})
    told = [evening.notice(state, '2026-03-13') for state in (state_of(asks, *many(25)), state_of(asks, *many(3, new=False)), state_of(*many(3, new=False)), state_of(*many(1, new=False)))]
    text = ''.join(english(one.title) + english(one.body) for one in told)
    assert not re.search('[　-〿一-鿿＀-￯]', re.sub('示例|号|收盘价小于', '', text)), text


# -- the run ---------------------------------------------------------------------------------------------

class State(dict):
    """The answer with what stands beside it: the last close each request rests on."""
    last_days = {}


Row = namedtuple('Row', 'subject last_on')


class Desk:
    """Stands in for the store and the service: what is asked for is given by hand, the prices are known by their last day.

    ``published``: {ticker: [(day, moment from which a source has its bar)]}; ``open``: {ticker: the first evening the rule asks}."""

    def __init__(self, clock, published, opened):
        self.clock, self.published, self.opened = clock, published, opened
        self.stored, self.rule, self.downloads, self.rows, self.broken = {}, STATE['rule'], [], [], None
        self.looks, self.months = 0, {}

    # the sources and the stored prices
    def download(self, tickers, start, clock):
        self.downloads.append((f'{clock.now():%m-%d %H:%M}', tuple(tickers)))
        for ticker in tickers:
            days = [day for day, moment in self.published.get(ticker, ()) if moment <= clock.now()]
            if days:
                self.stored[ticker] = max(days)

    def last_bars(self, tickers):
        return {ticker: self.stored.get(ticker, '') for ticker in tickers}

    # core.my_rule.service
    def state(self, clock, day=None):
        assert day == f'{clock.now():%Y-%m-%d}'
        self.looks += 1
        if self.broken in ('state', 'ledger'):
            raise RuntimeError('示例') if self.broken == 'state' else ReviewUnavailable(msg('账本正忙，请稍后重试'))
        sessions = {market: last_session(clock, market) for market in (CN, HK, US)}
        behind = [ticker for ticker in self.published if self.stored.get(ticker, '') < sessions[parse(ticker).market]]
        known = {row['subject'] for row in self.told()}
        requests = [request(id=f'ask:{ticker}', ticker=ticker, name=ticker[-4:], decided=first, new=f'ask:{ticker}' not in known)
                    for ticker, first in self.opened.items() if self.rule and first <= self.stored.get(ticker, '')]
        found = State(state_of(*requests, rule=self.rule, update={'tickers': behind, 'start': None} if behind else None))
        found.last_days = {item['id']: self.stored[item['ticker']] for item in requests}
        return found

    def month(self, clock, of):
        return self.months.get(of)

    # core.my_rule.look and core.my_rule.store
    def told(self):
        if desk_store.schema_version('example_told') == 0:
            return []
        with desk_store.connect() as db:
            return [dict(row) for row in db.execute('SELECT * FROM example_told')]

    def to_tell(self, state, told, day):
        return [Row(item['id'], day) for item in state['requests']]

    def put_told(self, db, rows):
        desk_store.ensure_schema('example_told', [['CREATE TABLE example_told (subject TEXT PRIMARY KEY, last_on TEXT)']])
        db.executemany('INSERT INTO example_told VALUES (?, ?) ON CONFLICT(subject) DO UPDATE SET last_on=excluded.last_on', rows)
        if self.broken == 'table':
            raise RuntimeError('示例')


def last_session(clock, market):
    from backtesting.data.repository import last_settled_session
    return last_settled_session(market, clock.local_date(market), clock.now()).date().isoformat()


def shanghai(text):
    return datetime.fromisoformat(text).replace(tzinfo=SHANGHAI)


def bars(first, last, market=CN, at='16:00', but=()):
    """A bar of every session, there at ``at`` Beijing of that day (New York: of the next), except on the days of ``but``."""
    clock, day, out = SessionClock(), date.fromisoformat(first), []
    while day <= date.fromisoformat(last):
        if clock.is_trading_day(market, day) and day.isoformat() not in but:
            there = day + timedelta(days=1 if market == US else 0)
            out.append((day.isoformat(), shanghai(f'{there} {"08:00" if market == US else at}')))
        day += timedelta(days=1)
    return out


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setenv('PORTFOLIO_DIR', str(tmp_path))
    for name in ('TRACKER_DEMO_MODE', 'TRACKER_LAB_ONLY', 'TRACKER_QUOTE_SOURCE', evening.DISABLE_ENV):
        monkeypatch.delenv(name, raising=False)
    clock = FakeClock('2026-03-02 09:00')
    set_market_runtime(fake_runtime(clock, ScriptedSource()))

    def make(published, opened):
        desk = Desk(clock, published, opened)
        for name in ('look', 'service', 'store'):
            monkeypatch.setattr(core.my_rule, name, desk, raising=False)
        monkeypatch.setattr(evening, '_download', desk.download)
        monkeypatch.setattr(evening, '_last_bars', desk.last_bars)
        return desk
    yield make
    set_market_runtime(None)


def routine():
    return Routine(KIND, evening.due, evening.run, evening.TITLE, retry_until=evening.retry_until)


def at(desk, *moments):
    """Move the clock and let the scheduler do what is due."""
    async def go(planner):
        await planner.tick()
        await planner.settle()
    for moment in moments:
        desk.clock.set(moment)
        asyncio.run(go(Scheduler([routine()], now=desk.clock)))


def row(day):
    return scheduler.run_for(KIND, day)


def notes(unread=False):
    return [item for item in reversed(notify.list_notifications(limit=200)) if not unread or item['read_at'] is None]


def test_an_evening_with_a_request(world):
    desk = world({BANK: bars('2026-03-02', '2026-03-31')}, {BANK: '2026-03-06'})
    at(desk, '2026-03-05 17:30')
    assert row('2026-03-05')['summary'] == '规则现在没有要求卖的' and notes() == [] and desk.told() == []
    at(desk, '2026-03-06 17:29')
    assert row('2026-03-06') is None
    at(desk, '2026-03-06 17:30')
    [item] = notes()
    assert (item['kind'], item['level'], item['title']) == ('my_rule', 'warning', '你的规则要求卖：9999')
    assert item['data'] == {'kind': 'my_rule', 'trading_date': '2026-03-06', 'href': '/review'}
    saved = row('2026-03-06')
    assert (saved['status'], saved['summary']) == ('ok', '规则正要求卖 1 只')
    assert saved['detail'] == {'at': '2026-03-06T17:30:00+08:00', 'sent': [item['seq']], 'said': {f'ask:{BANK}': '2026-03-06'}, 'waited': 0, 'late': []}
    assert [(line_['subject'], line_['last_on']) for line_ in desk.told()] == [(f'ask:{BANK}', '2026-03-06')]
    assert evening.looked() == ('2026-03-06', '2026-03-06T17:30:00+08:00')
    at(desk, '2026-03-06 17:31', '2026-03-06 23:59')
    assert len(notes()) == 1
    at(desk, '2026-03-09 17:30')
    assert [(note['level'], note['read_at'] is None) for note in notes()] == [('warning', False), ('info', True)]


def test_ten_evenings_unread_leave_one(world):
    desk = world({BANK: bars('2026-03-02', '2026-03-31')}, {BANK: '2026-03-03'})
    evenings = [day for day in weekdays(date(2026, 3, 3), date(2026, 3, 16))]
    at(desk, *(f'{day} 17:30' for day in evenings))
    assert len(evenings) == len(notes()) == 10
    assert [note['data']['trading_date'] for note in notes(unread=True)] == ['2026-03-16']


def test_after_two_weeks_away_one_is_waiting(world):
    desk = world({BANK: bars('2026-03-02', '2026-04-30')}, {BANK: '2026-03-03'})
    at(desk, '2026-03-03 17:30', '2026-03-20 17:30')
    assert [note['data']['trading_date'] for note in notes(unread=True)] == ['2026-03-20'] and len(notes()) == 2


def test_on_a_holiday_of_one_market_its_stock_is_named_with_the_others(world):
    """New York's holiday: the run of the next evening is there for the mainland. It names what the pages show, and the one before it is read."""
    apple = 'NASDAQ:DEMOA'
    desk = world({apple: bars('2026-05-18', '2026-05-29', US), BANK: bars('2026-05-18', '2026-05-29')}, {apple: '2026-05-20', BANK: '2026-05-20'})
    said = {}
    for day in weekdays(date(2026, 5, 21), date(2026, 5, 28)):
        at(desk, f'{day} 17:30')
        said[day.isoformat()] = notes()[-1]['title']
    assert {day: set(re.split('[：、]', title)[1:]) for day, title in said.items()} == {day: {'9999', 'EMOA'} for day in said}, 'also on Tuesday 05-26'


def test_an_evening_without_a_new_close_of_his_stocks_says_nothing(world):
    desk = world({BANK: bars('2026-09-28', '2026-10-15')}, {BANK: '2026-09-29'})
    at(desk, '2026-09-30 17:30', '2026-10-01 17:30', '2026-10-02 17:30')
    assert [note['data']['trading_date'] for note in notes()] == ['2026-09-30'] and row('2026-10-01')['status'] == 'ok'
    assert row('2026-10-01')['detail']['said'] == {f'ask:{BANK}': '2026-09-30'}, 'what was said with which close is handed on'


def test_before_a_market_opens_after_a_long_pause_the_open_requests_are_said_once_more(world):
    clock = SessionClock()
    desk = world({BANK: bars('2026-09-28', '2026-10-15'), 'HKG:09999': bars('2026-09-28', '2026-10-15', HK)}, {BANK: '2026-09-29'})
    days = [day for day in weekdays(date(2026, 9, 29), date(2026, 10, 12)) if evening._run_on(clock, day)]
    at(desk, *(f'{day} 17:30' for day in days))
    opens = clock.next_open(CN, shanghai('2026-10-01 12:00')).date()
    eve = max(day for day in days if day < opens)
    said = [note['data']['trading_date'] for note in notes()]
    assert eve.isoformat() in said and not clock.is_trading_day(CN, eve)
    assert said == [day.isoformat() for day in days if clock.is_trading_day(CN, day) or day == eve]


def test_the_first_look_of_a_month_counts_the_month_before(world):
    """Only the counts, once, and only when there was a case."""
    desk = world({BANK: bars('2026-02-23', '2026-05-29')}, {BANK: '2026-04-02'})
    desk.months = {'2026-02': None, '2026-03': {'followed': 2, 'departed': 5}, '2026-04': {'followed': 0, 'departed': 1}}
    at(desk, *(f'{day} 17:30' for day in weekdays(date(2026, 3, 2), date(2026, 3, 31))))
    assert notes() == [], 'nothing in February'
    at(desk, '2026-04-01 17:30')
    [item] = notes()
    assert (item['title'], item['body'], item['level']) == ('3 月的回看好了', '照做 2 次，没照做 5 次。', 'info') and item['data']['href'] == '/trades?view=rule&rule=mine'
    assert (english(item['title']), english(item['body'])) == ('Looking back on Mar', '2 times by the rule, 5 times not.')
    at(desk, '2026-04-02 17:30')
    waiting = notes(unread=True)
    assert [note['title'] for note in waiting] == ['3 月的回看好了', '你的规则要求卖：9999'], 'what the rule asks for takes nothing away from it'
    at(desk, *(f'{day} 17:30' for day in weekdays(date(2026, 4, 3), date(2026, 4, 30)) if day != date(2026, 4, 6)), '2026-05-01 17:30')
    item = notes()[-1]
    assert item['title'] == '你的规则要求卖：9999' and item['body'].split('\n') == ['之前就要求卖的，还没有卖。', '4 月的回看好了：照做 0 次，没照做 1 次。'], 'on a holiday what still stands is said again beside it'
    assert item['read_at'] is None and [note['title'] for note in notes(unread=True)] == ['3 月的回看好了', '你的规则要求卖：9999']
    at(desk, '2026-05-06 17:30')
    assert [(note['title'], note['body']) for note in notes(unread=True)][1:] == [('4 月的回看好了', '照做 0 次，没照做 1 次。'), ('你的规则要求卖：9999', '之前就要求卖的，还没有卖。')], \
        'the request is told anew, the month stays until he has read it'


def test_nobody_has_a_rule(world):
    desk = world({BANK: bars('2026-03-02', '2026-03-31')}, {BANK: '2026-03-03'})
    desk.rule = None
    at(desk, '2026-03-06 17:30')
    assert (row('2026-03-06')['status'], row('2026-03-06')['summary']) == ('skipped', '现在没有在用的规则')
    assert notes() == [] and desk.downloads == [] and evening.looked() is None


def test_a_rule_that_was_stopped_still_ends_what_was_open(world, monkeypatch):
    desk = world({BANK: bars('2026-03-02', '2026-03-31')}, {BANK: '2026-03-03'})
    at(desk, '2026-03-05 17:30')
    desk.rule = None
    monkeypatch.setattr(desk, 'to_tell', lambda state, told, day: [(told[0]['subject'], day)], raising=False)
    at(desk, '2026-03-06 17:30')
    assert row('2026-03-06')['status'] == 'skipped' and desk.told()[0]['last_on'] == '2026-03-06' and len(notes()) == 1
    assert evening.looked()[0] == '2026-03-06'


# -- a late close ----------------------------------------------------------------------------------------

LATE = [(day, shanghai(f'{day} 18:20') if day == '2026-03-06' else moment) for day, moment in bars('2026-03-02', '2026-03-31')]
NEVER = bars('2026-03-02', '2026-03-31', but=['2026-03-06'])


def test_a_late_close_is_waited_for_and_what_it_shows_gets_a_second_notification(world):
    desk = world({BANK: bars('2026-03-02', '2026-03-31'), POWER: LATE}, {BANK: '2026-03-05', POWER: '2026-03-06'})
    at(desk, '2026-03-05 17:30', '2026-03-06 17:30')
    waiting = row('2026-03-06')
    assert (waiting['status'], waiting['status_text'], waiting['next_attempt_at']) == ('pending', '等待中', '2026-03-06T18:40:00+08:00')
    assert waiting['summary'] == '规则正要求卖 1 只；1 只还没有最近一个交易日的收盘价；18:40 再看'
    assert [note['title'] for note in notes(unread=True)] == ['你的规则要求卖：9999'], 'it does not wait to say what it knows'
    assert evening.looked() == ('2026-03-06', '2026-03-06T17:30:00+08:00')
    at(desk, '2026-03-06 18:39')
    assert row('2026-03-06') == waiting
    at(desk, '2026-03-06 18:40')
    done = row('2026-03-06')
    assert (done['status'], done['summary'], done['detail']['waited'], done['detail']['late']) == ('ok', '规则正要求卖 2 只', 1, [])
    [first, second] = notes()[-2:]
    assert (first['title'], first['level'], second['title'], second['level']) == ('你的规则要求卖：9999', 'info', '你的规则要求卖：9997', 'warning')
    assert notes(unread=True) == [second] and second['body'].split('\n')[1:] == ['还有 1 只之前就要求卖：9999。'], 'it takes the place of the first one'
    assert done['detail']['sent'] == [first['seq'], second['seq']]
    assert done['detail']['said'] == {f'ask:{BANK}': '2026-03-06', f'ask:{POWER}': '2026-03-06'}
    assert desk.downloads[-2:] == [('03-06 17:30', (BANK, POWER)), ('03-06 18:40', (POWER,))], 'the second look asks for the late one alone'
    at(desk, '2026-03-06 19:50', '2026-03-09 17:30')
    assert [note['data']['trading_date'] for note in notes(unread=True)] == ['2026-03-09']


def test_what_the_first_one_said_is_only_named_in_the_second_however_new_it_is(world):
    """Both are asked for on this evening for the first time. The first one was read: the second has the same words."""
    for read in (False, True):
        desk = world({BANK: bars('2026-03-02', '2026-03-31'), POWER: LATE}, {BANK: '2026-03-06', POWER: '2026-03-06'})
        at(desk, '2026-03-05 17:30', '2026-03-06 17:30')
        if read:
            notify.mark_read(notes()[-1]['seq'])
        at(desk, '2026-03-06 18:40')
        [note] = notes(unread=True)
        assert note['title'] == '你的规则要求卖：9997' and note['body'].split('\n')[1:] == ['还有 1 只之前就要求卖：9999。']
        desk_store.path().unlink()


def test_it_waits_twice_and_then_no_more(world):
    desk = world({BANK: bars('2026-03-02', '2026-03-31'), POWER: NEVER}, {BANK: '2026-03-05', POWER: '2026-03-05'})
    at(desk, '2026-03-05 17:30', '2026-03-06 17:30', '2026-03-06 18:40')
    assert (row('2026-03-06')['next_attempt_at'], row('2026-03-06')['detail']['waited']) == ('2026-03-06T19:50:00+08:00', 2)
    at(desk, '2026-03-06 19:50')
    done = row('2026-03-06')
    assert (done['status'], done['summary']) == ('ok', '规则正要求卖 2 只；1 只还没有最近一个交易日的收盘价')
    assert done['detail']['said'] == {f'ask:{BANK}': '2026-03-06', f'ask:{POWER}': '2026-03-05'}
    assert [note['title'] for note in notes(unread=True)] == ['你的规则要求卖：9999、9997'], 'the other one is open all the same'
    at(desk, '2026-03-06 20:30', '2026-03-09 17:30')
    assert len(desk.downloads) == 5 and row('2026-03-09')['status'] == 'ok'
    assert notes(unread=True)[0]['title'] in ('你的规则要求卖：9999、9997', '你的规则要求卖：9997、9999')


def test_a_third_look_sends_no_third_notification(world):
    later = [(day, shanghai(f'{day} 19:30') if day == '2026-03-06' else moment) for day, moment in bars('2026-03-02', '2026-03-31')]
    desk = world({BANK: bars('2026-03-02', '2026-03-31'), POWER: LATE, 'SHA:609996': later}, dict.fromkeys((BANK, POWER, 'SHA:609996'), '2026-03-06'))
    at(desk, '2026-03-05 17:30', '2026-03-06 17:30', '2026-03-06 18:40', '2026-03-06 19:50')
    assert [note['title'] for note in notes()] == ['你的规则要求卖：9999', '你的规则要求卖：9997']
    assert row('2026-03-06')['summary'] == '规则正要求卖 3 只' and 'ask:SHA:609996' not in row('2026-03-06')['detail']['said']
    at(desk, '2026-03-09 17:30')
    assert notes()[-1]['title'] == '你的规则要求卖：9996' and notes()[-1]['body'].startswith('9996：'), 'it is in the next one, and new'
    assert notes()[-1]['body'].split('\n')[-1].startswith('还有 2 只之前就要求卖：')


def test_a_request_that_waits_for_a_late_close_is_named_at_once_with_the_others(world):
    """It is an open request all the same, and the pages show it. Its close brings nothing he does not know: no second notification."""
    desk = world({BANK: bars('2026-03-02', '2026-03-31'), POWER: LATE}, {BANK: '2026-03-05', POWER: '2026-03-05'})
    at(desk, '2026-03-05 17:30', '2026-03-06 17:30', '2026-03-06 18:40')
    assert row('2026-03-06')['status'] == 'ok' and [(note['title'], note['level']) for note in notes(unread=True)] == [('你的规则要求卖：9999、9997', 'info')]
    at(desk, '2026-03-09 17:30')
    assert [note['title'] for note in notes(unread=True)] == ['你的规则要求卖：9999、9997'] and len(notes()) == 3


def test_the_second_notification_also_names_a_request_that_was_open_before(world):
    """The first one could not say it with the close of the evening."""
    gas = 'SHA:609996'
    desk = world({BANK: bars('2026-03-02', '2026-03-31'), POWER: LATE, gas: LATE}, {BANK: '2026-03-05', POWER: '2026-03-05', gas: '2026-03-06'})
    at(desk, '2026-03-05 17:30', '2026-03-06 17:30', '2026-03-06 18:40')
    assert [note['title'] for note in notes()[-2:]] == ['你的规则要求卖：9999、9997', '你的规则要求卖：9996'] and len(notes(unread=True)) == 1
    assert set(re.split('[：、]', notes()[-1]['body'].split('\n')[-1].rstrip('。'))[1:]) == {'9999', '9997'}
    assert row('2026-03-06')['detail']['said'] == {f'ask:{BANK}': '2026-03-06', f'ask:{POWER}': '2026-03-06', f'ask:{gas}': '2026-03-06'}


def test_when_every_close_is_late_the_first_notification_of_the_evening_comes_later(world):
    """A source that has the day's bars only after six: nothing is lost, and the evening before is marked as read then."""
    desk = world({POWER: LATE}, {POWER: '2026-03-05'})
    at(desk, '2026-03-05 17:30', '2026-03-06 17:30')
    assert [note['data']['trading_date'] for note in notes(unread=True)] == ['2026-03-05']
    at(desk, '2026-03-06 18:40')
    assert [note['data']['trading_date'] for note in notes(unread=True)] == ['2026-03-06']


def test_a_halted_stock_is_waited_for_on_the_first_evening_only(world):
    halted = bars('2026-03-02', '2026-03-05')
    desk = world({BANK: bars('2026-03-02', '2026-03-31'), POWER: halted}, {BANK: '2026-03-05', POWER: '2026-03-04'})
    at(desk, '2026-03-05 17:30', '2026-03-06 17:30')
    assert row('2026-03-06')['detail']['late'] == [POWER]
    at(desk, '2026-03-06 18:40', '2026-03-06 19:50', '2026-03-09 17:30')
    assert (row('2026-03-09')['status'], row('2026-03-09')['summary']) == ('ok', '规则正要求卖 2 只'), 'none on the evening before either: not late'
    assert notes()[-1]['title'] == '你的规则要求卖：9999、9997' and len(notes()) == 3, 'it is named with the other, and does not begin a second one'


def test_a_late_start_does_not_look_again_within_the_hour(world):
    desk = world({POWER: NEVER}, {})
    at(desk, '2026-03-06 18:05')
    desk.stored[POWER] = '2026-03-05'
    assert row('2026-03-06')['next_attempt_at'] == '2026-03-06T19:50:00+08:00'
    desk = world({POWER: NEVER}, {})
    at(desk, '2026-03-06 21:00')
    assert row('2026-03-06')['status'] == 'ok'


def test_more_stocks_than_one_update_takes_are_asked_for_in_turn(world, monkeypatch):
    tickers = [f'SHA:60{number:04}' for number in range(120)]
    desk = world({ticker: bars('2026-03-02', '2026-03-31') for ticker in tickers}, {})
    whole = desk.state

    def at_most_fifty(clock, day):
        state = whole(clock, day)
        if state['update']:
            state['update']['tickers'] = state['update']['tickers'][:50]
        return state
    monkeypatch.setattr(desk, 'state', at_most_fifty, raising=False)
    at(desk, '2026-03-06 17:30')
    assert [len(asked) for _, asked in desk.downloads] == [50, 50, 20]


def test_a_rule_that_turns_out_to_look_back_further_gets_the_older_prices_on_the_same_evening(world, monkeypatch):
    """With the last closes in the store a rule that began that day asks for years: the stocks are fetched a second time, further back."""
    desk = world({BANK: bars('2026-03-02', '2026-03-31')}, {BANK: '2026-03-06'})
    whole, asked, starts = desk.state, desk.download, []

    def download(tickers, start, clock):
        starts.append((tuple(tickers), start))
        asked(tickers, start, clock)

    def state(clock, day):
        found = whole(clock, day)
        if found['update']:
            found['update']['start'] = '2026-02-20'
        elif len(starts) < 2:
            found['update'] = {'tickers': [BANK], 'start': '2025-01-02'}
        return found
    monkeypatch.setattr(desk, 'state', state, raising=False)
    monkeypatch.setattr(evening, '_download', download)
    at(desk, '2026-03-06 17:30')
    assert starts == [((BANK,), '2026-02-20'), ((BANK,), '2025-01-02')] and row('2026-03-06')['detail']['late'] == []

    def never_there(clock, day):
        found = whole(clock, day)
        found['update'] = {'tickers': [BANK], 'start': '2024-01-02'}
        return found
    monkeypatch.setattr(desk, 'state', never_there, raising=False)
    starts.clear()
    at(desk, '2026-03-09 17:30')
    assert starts == [((BANK,), '2024-01-02')], 'what no source has is not asked for without end'


def test_scripted_quotes_ask_no_source_and_wait_for_nothing(world, monkeypatch):
    desk = world({POWER: NEVER}, {POWER: '2026-03-05'})
    desk.stored[POWER] = '2026-03-05'
    monkeypatch.setenv('TRACKER_QUOTE_SOURCE', 'fake')
    at(desk, '2026-03-06 17:30')
    assert desk.downloads == [] and row('2026-03-06')['status'] == 'ok' and len(notes()) == 1


GRID, PORT = 'SHA:600000', 'SHA:600004'       # the store takes only codes there are; the prices are invented


class Source:
    """Stands in for the loader of the backtester: a bar is there from the moment it is published."""
    published, asked, now, down = {}, [], None, False

    def __init__(self, source='', now=None):
        pass

    def get_daily(self, ticker, first, last, adjust):
        Source.asked.append((f'{Source.now():%H:%M}', ticker))
        if Source.down:
            raise ConnectionError('示例')
        days = [day for day, moment in Source.published[ticker] if moment <= Source.now() and first <= day <= last]
        frame = pd.DataFrame({name: 9.5 for name in ('open', 'high', 'low', 'close')}, index=pd.DatetimeIndex(days, name='date'))
        return frame.assign(volume=1e6, amount=9.5e6)


@pytest.fixture
def source(world, tmp_path, monkeypatch):
    """The stored prices as they are, with a source that is late with one stock of three; the desk reads what is stored."""
    monkeypatch.setenv('TRACKER_BACKTEST_DIR', str(tmp_path / 'backtest'))
    monkeypatch.setattr('backtesting.data.loader.DataLoader', Source)
    download, last_bars = evening._download, evening._last_bars
    desk = world({}, {GRID: '2026-03-05', PORT: '2026-03-06'})
    monkeypatch.setattr(evening, '_download', download)
    monkeypatch.setattr(evening, '_last_bars', last_bars)
    Source.published, Source.asked, Source.now, Source.down = {GRID: bars('2026-02-02', '2026-03-31'), PORT: LATE_SINCE_FEBRUARY,
                                                               'SHA:600006': bars('2026-02-02', '2026-03-04')}, [], desk.clock, False
    desk.published = Source.published
    state = desk.state

    def stored(clock, day=None):
        desk.stored = {ticker: last for ticker, last in last_bars(Source.published).items() if last}
        return state(clock, day)
    monkeypatch.setattr(desk, 'state', stored, raising=False)
    return desk


LATE_SINCE_FEBRUARY = [(day, shanghai(f'{day} 18:20') if day == '2026-03-06' else moment) for day, moment in bars('2026-02-02', '2026-03-31')]


def test_with_the_real_store_a_late_bar_is_asked_for_again_alone(source):
    halted = 'SHA:600006'
    at(source, '2026-03-05 17:30')
    assert evening._last_bars([GRID, PORT, halted, 'SHA:600010', 'LSE:X']) == {
        GRID: '2026-03-05', PORT: '2026-03-05', halted: '2026-03-04', 'SHA:600010': '', 'LSE:X': ''}
    assert row('2026-03-05')['detail']['late'] == [halted], 'it had a bar the day before'
    at(source, '2026-03-05 18:40', '2026-03-05 19:50')
    assert row('2026-03-05')['status'] == 'ok'
    Source.asked.clear()
    at(source, '2026-03-06 17:30')
    assert row('2026-03-06')['detail']['late'] == [PORT] and [note['title'] for note in notes(unread=True)] == ['你的规则要求卖：0000']
    assert {ticker for _, ticker in Source.asked} == {GRID, PORT, halted}
    Source.asked.clear()
    at(source, '2026-03-06 18:40')
    assert Source.asked == [('18:40', PORT)] and row('2026-03-06')['status'] == 'ok'
    [note] = notes(unread=True)
    assert note['title'] == '你的规则要求卖：0004' and note['body'].endswith('还有 1 只之前就要求卖：0000。')


def test_when_no_source_answers_it_says_what_it_knows_and_asks_again(source):
    at(source, '2026-03-05 17:30', '2026-03-05 18:40', '2026-03-05 19:50')
    Source.down = True
    at(source, '2026-03-06 17:30')
    saved = row('2026-03-06')
    assert (saved['status'], saved['detail']['late']) == ('pending', [GRID, PORT]) and len(notes()) == 1
    Source.down = False
    at(source, '2026-03-06 18:40')
    [note] = notes(unread=True)
    assert (note['title'], note['body'].split('\n')[-1]) == ('你的规则要求卖：0004', '还有 1 只之前就要求卖：0000。') and note['data']['trading_date'] == '2026-03-06'


# -- when something goes wrong ---------------------------------------------------------------------------

@pytest.mark.parametrize('where', ['table', 'notification'])
def test_the_table_and_the_notification_are_there_together_or_not_at_all(world, monkeypatch, where):
    desk = world({BANK: bars('2026-03-02', '2026-03-31')}, {BANK: '2026-03-05'})
    at(desk, '2026-03-05 17:30')
    before = desk.told(), notes()
    if where == 'table':
        desk.broken = 'table'
    else:
        monkeypatch.setattr(notify, 'mark_read', lambda seq: 1 / 0)                  # after the notification was written
    at(desk, '2026-03-06 17:30')
    assert (row('2026-03-06')['status'], row('2026-03-06')['summary']) == ('failed', '结果未能保存')
    assert (desk.told(), notes()) == before
    desk.broken = None
    monkeypatch.undo()
    monkeypatch.setenv('PORTFOLIO_DIR', str(desk_store.path().parent))


def test_the_next_attempt_says_it(world):
    desk = world({BANK: bars('2026-03-02', '2026-03-31')}, {BANK: '2026-03-05'})
    desk.broken = 'table'
    at(desk, '2026-03-05 17:30')
    desk.broken = None
    at(desk, '2026-03-05 17:44')
    assert notes() == []
    at(desk, '2026-03-05 17:45')
    assert row('2026-03-05')['status'] == 'ok' and len(notes()) == 1


@pytest.mark.parametrize('fault', ['state', 'ledger'])
def test_a_failed_second_look_still_knows_what_was_said(world, fault):
    desk = world({BANK: bars('2026-03-02', '2026-03-31'), POWER: LATE}, {BANK: '2026-03-05', POWER: '2026-03-06'})
    at(desk, '2026-03-05 17:30', '2026-03-06 17:30')
    before = row('2026-03-06')['detail']
    desk.broken = fault
    at(desk, '2026-03-06 18:40')
    failed = row('2026-03-06')
    assert failed['status'] == 'failed' and failed['detail'] == before and '示例' not in failed['summary']
    desk.broken = None
    at(desk, '2026-03-06 18:55')
    assert [note['title'] for note in notes()[-2:]] == ['你的规则要求卖：9999', '你的规则要求卖：9997'] and len(notes(unread=True)) == 1


def test_an_unreadable_ledger_gives_its_reason_and_is_tried_again(world):
    desk = world({BANK: bars('2026-03-02', '2026-03-31')}, {BANK: '2026-03-05'})
    desk.broken = 'ledger'
    at(desk, '2026-03-05 17:30')
    saved = row('2026-03-05')
    assert (saved['status'], saved['summary'], saved['error_category']) == ('failed', '账本正忙，请稍后重试', 'ledger_unavailable')
    assert saved['next_attempt_at'] == '2026-03-05T17:45:00+08:00'


def test_a_computer_that_slept_through_the_later_looks_gets_no_failure(world):
    desk = world({BANK: bars('2026-03-02', '2026-03-31'), POWER: LATE}, {BANK: '2026-03-05', POWER: '2026-03-06'})
    at(desk, '2026-03-05 17:30', '2026-03-06 17:30')
    before = row('2026-03-06')
    assert before['status'] == 'pending'
    at(desk, '2026-03-09 09:00')
    after = row('2026-03-06')
    assert (after['status'], after['summary'], after['detail']) == ('ok', '那天晚上没有再看，后来到的收盘价算在下一次里', before['detail'])
    assert len(notes()) == 2 and evening.looked() == ('2026-03-06', before['detail']['at'])
    at(desk, '2026-03-09 17:30')
    [note] = notes(unread=True)
    assert note['title'] == '你的规则要求卖：9997' and note['body'].endswith('还有 1 只之前就要求卖：9999。')


def test_an_evening_that_never_looked_is_given_up_at_midnight_and_says_so(world):
    desk = world({BANK: bars('2026-03-02', '2026-03-31')}, {BANK: '2026-03-05'})
    desk.broken = 'state'
    at(desk, '2026-03-05 23:50')
    desk.broken = None
    at(desk, '2026-03-06 09:00')
    [note] = notes()
    assert row('2026-03-05')['error_category'] == 'expired' and note['title'] == '我的规则未完成'


def test_switched_off(world, monkeypatch):
    desk = world({BANK: bars('2026-03-02', '2026-03-31')}, {BANK: '2026-03-05'})
    monkeypatch.setenv(evening.DISABLE_ENV, '0')
    at(desk, '2026-03-05 17:30')
    assert (row('2026-03-05')['status'], row('2026-03-05')['summary']) == ('skipped', '已关闭（TRACKER_MY_RULE=0）') and desk.looks == 0
    assert evening.settings() == {'enabled': False, 'time': '17:30', 'env': {'enabled': 'TRACKER_MY_RULE'}}
    kind = next(each for each in scheduler.registered() if each.kind == KIND)
    with pytest.raises(RunRefused, match='已关闭'):
        Scheduler([kind], now=desk.clock).request_run(KIND)


def test_the_demo_runs_nothing(world, monkeypatch):
    desk = world({}, {})
    monkeypatch.setenv('TRACKER_DEMO_MODE', '1')
    assert evening.run('2026-03-05').status == 'skipped' and desk.looks == 0


def test_the_log_says_nothing_of_what_he_holds(world, caplog):
    desk = world({BANK: bars('2026-03-02', '2026-03-31')}, {BANK: '2026-03-05'})
    desk.broken = 'state'
    with caplog.at_level('DEBUG'):
        at(desk, '2026-03-05 17:30')
    assert 'RuntimeError' in caplog.text and not re.search('示例|609999|长期账户', caplog.text)


# -- two years -------------------------------------------------------------------------------------------

@pytest.mark.parametrize('first, last', [('2026-01-05', '2026-06-30'), ('2026-07-01', '2026-12-31'), ('2027-01-04', '2027-06-30'), ('2027-07-01', '2027-12-17')])
def test_two_years_of_evenings(world, first, last):
    """Every weekday, three markets, a stock with late closes now and then that is halted for three weeks: no evening fails, one notification
    waits for him, and every close that is there in time is told before its market opens again."""
    clock = SessionClock()
    tickers = {BANK: CN, 'HKG:09999': HK, 'NASDAQ:DEMOA': US, POWER: CN}
    published = {ticker: bars(f'{int(first[:4]) - 1}-12-01', last, market) for ticker, market in tickers.items()}
    halted = (f'{first[:4]}-06-01', f'{first[:4]}-06-20')
    published[POWER] = [(day, moment + timedelta(hours=2, minutes=20) if number % 9 == 0 else moment)
                        for number, (day, moment) in enumerate(published[POWER]) if not halted[0] <= day <= halted[1]]
    desk, told, waited = world(published, dict.fromkeys(tickers, first)), {ticker: {} for ticker in tickers}, 0
    for ticker, days in published.items():
        desk.stored[ticker] = max(day for day, _ in days if day < first)
    for day in weekdays(date.fromisoformat(first), date.fromisoformat(last)):
        for moment in ('17:30', '18:40', '19:50'):
            at(desk, f'{day} {moment}')
            saved = row(day.isoformat())
            assert saved is None or saved['status'] == 'ok' or (saved['status'], saved['error_category']) == ('pending', 'waiting'), saved
            for name, close in (saved['detail']['said'] if saved else {}).items():
                told[name[4:]].setdefault(close, shanghai(f'{day} {moment}'))
        if saved:
            assert saved['status'] == 'ok' and len(notes(unread=True)) <= 1
            waited += saved['detail']['waited']
    assert waited > 5
    for ticker in tickers.keys() - {POWER}:
        for day, moment in published[ticker]:
            if first <= day and moment < shanghai(f'{last} 17:30'):
                assert told[ticker][day] < clock.next_open(tickers[ticker], clock.close_final(tickers[ticker], date.fromisoformat(day))), (ticker, day)


def test_the_settings_page_gets_its_switch_and_time(world, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from backend.api import routines
    app = FastAPI()
    app.include_router(routines.router, prefix='/api/routines')
    monkeypatch.setenv(evening.DISABLE_ENV, 'off')
    body = TestClient(app).get('/api/routines/status').json()
    assert body['settings']['my_rule'] == {'enabled': False, 'time': '17:30', 'env': {'enabled': 'TRACKER_MY_RULE'}}
    [item] = [item for item in body['routines'] if item['kind'] == KIND]
    assert (item['title'], item['today']) == ('我的规则', None) and item['next_due_at'].endswith('T17:30:00+08:00')
