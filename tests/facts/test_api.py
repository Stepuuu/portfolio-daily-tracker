"""GET /api/facts/timeline, /events, /status and POST /us-days: the routes, what they refuse, and that asking writes nothing."""
import hashlib
import sys

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api import facts
from core import desk_store, trade_review
from core.facts import store, timeline
from core.market import names
from core.market.runtime import set_market_runtime
from core.texts import english
from tests.facts.timeline_rows import CLOCK, CN, HK, LONG, NOW, RESEARCH, US, fill_records, fill_store, fixture
from tests.fakes import FakeClock, ScriptedSource, build_ledger, fake_runtime, opening, trade

PATHS = [('/timeline', {'ticker': CN}), ('/timeline', {'ticker': HK, 'account': RESEARCH}), ('/timeline', {'ticker': 'HKG:00005'}),
         ('/events', {'ticker': CN, 'level': 0}), ('/events', {'ticker': US}), ('/status', {})]


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('PORTFOLIO_DIR', str(tmp_path))
    for name in ('TRACKER_DEMO_MODE', 'TRACKER_FACTS', 'TRACKER_QUOTE_SOURCE'):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(names, 'listed', lambda tickers: {})
    set_market_runtime(fake_runtime(FakeClock(f'{NOW:%Y-%m-%d %H:%M}'), ScriptedSource({})))
    app = FastAPI()
    app.include_router(facts.router, prefix='/api/facts')
    client = TestClient(app)
    client.directory = tmp_path
    yield client
    set_market_runtime(None)


@pytest.fixture
def filled(client):
    fill_records(client.directory)
    fill_store()
    return client


def ask(client, path, **values):
    return client.get(f'/api/facts{path}', params=values)


def files(directory):
    return {str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in directory.rglob('*') if path.is_file()}


def test_every_answer_has_the_shape_of_the_contract(filled):
    want = fixture()
    for name, answer in (('timeline', ask(filled, '/timeline', ticker=CN)), ('timeline_hk', ask(filled, '/timeline', ticker='HKG:9999')),
                         ('timeline_us', ask(filled, '/timeline', ticker=US, account=LONG)), ('events', ask(filled, '/events', ticker=CN, level=2)),
                         ('status', ask(filled, '/status'))):
        assert answer.status_code == 200, answer.text
        assert shape(answer.json(), want[name]) == [], name


def shape(got, want, where=''):
    """Where two answers have other keys or kinds of values; a list by its first item."""
    if isinstance(want, dict) and isinstance(got, dict):
        if where.endswith('us_days'):
            return []
        return [f'{where}: {sorted(set(got) ^ set(want))}'] * (set(got) != set(want)) + [
            wrong for key in set(got) & set(want) for wrong in shape(got[key], want[key], f'{where}.{key}')]
    if isinstance(want, list) and isinstance(got, list):
        return shape(got[0], want[0], f'{where}[]') if got and want else []
    return [] if None in (got, want) or type(got) is type(want) else [f'{where}: {got!r} {want!r}']


def test_what_cannot_be_asked(filled):
    assert ask(filled, '/timeline', ticker='600519.SS').status_code == ask(filled, '/events', ticker='x').status_code == 422
    assert ask(filled, '/timeline', ticker='IDX:000300').json()['detail'] == '只有股票和基金有这个页面，指数没有公司公告'
    assert ask(filled, '/timeline').status_code == 422
    unknown = ask(filled, '/timeline', ticker=CN, account='没有的账户')
    assert (unknown.status_code, unknown.json()['detail']) == (404, '没有名为「没有的账户」的账户')
    assert [ask(filled, '/events', ticker=CN, level=level).status_code for level in (3, -1, 'x')] == [422] * 3
    assert [ask(filled, '/events', ticker=CN, limit=limit).status_code for limit in (0, 201)] == [422] * 2


def test_the_next_page_goes_on_below_a_row_of_the_same_stock(filled):
    first = ask(filled, '/events', ticker=CN, level=1, limit=3).json()
    second = ask(filled, '/events', ticker=CN, level=1, limit=3, after=first['items'][-1]['id']).json()
    assert [item['published'][:10] for item in first['items'] + second['items']] == [
        '2026-12-07', '2026-12-01', '2026-11-20', '2026-10-30', '2026-10-29', '2026-09-15']
    assert (first['total'], first['more'], second['name']) == (14, True, '示例电子')
    of_another = ask(filled, '/events', ticker=HK, level=1, after=first['items'][0]['id'])
    assert (of_another.status_code, of_another.json()['detail']) == (422, '列表里没有这一条，请关掉再打开')


def test_asking_writes_nothing(filled):
    before = files(filled.directory)
    assert [ask(filled, path, **values).status_code for path, values in PATHS] == [200] * len(PATHS)
    assert files(filled.directory) == before


def test_without_a_store_or_any_records_there_is_an_answer(client):
    assert [ask(client, path, **values).status_code for path, values in PATHS if 'account' not in values] == [200] * 5
    assert ask(client, '/status').json() == {'checked_at': None, 'next_at': '2026-12-26T08:15:00+08:00', 'waiting_texts': 0, 'stocks': []}
    assert files(client.directory) == {}


def test_records_and_a_store_that_cannot_be_read(filled, monkeypatch):
    def refuse(*args, **kwargs):
        raise trade_review.ReviewUnavailable('账本正忙，请稍后重试')
    with monkeypatch.context() as patch:
        patch.setattr(trade_review, 'load_records', refuse)
        assert [ask(filled, path, **values).status_code for path, values in PATHS] == [503] * len(PATHS)
        assert ask(filled, '/status').json()['detail'] == '账本正忙，请稍后重试'

    def busy(*args, **kwargs):
        raise desk_store.DeskStoreError('文件比程序新')
    monkeypatch.setattr(store, 'covers', busy)
    answer = ask(filled, '/timeline', ticker=CN)
    assert answer.status_code == 503 and '数据存储暂时不可用' in answer.json()['detail']


def test_he_says_whose_days_his_us_trades_have(filled):
    def say(account, days):
        return filled.post('/api/facts/us-days', json={'account': account, 'days': days})
    said = say(LONG, 'new_york')
    assert (said.status_code, said.json()) == (200, fixture()['us_days'])
    answer = ask(filled, '/timeline', ticker=US).json()
    assert answer['us_days'] == {LONG: 'new_york'} and len(answer['trades'][0]['events']['known']) == 3
    assert say(LONG, 'shanghai').status_code == 200 and store.us_days() == {LONG: 'shanghai'}
    assert say('没有的账户', 'new_york').status_code == 404 and say(LONG, 'berlin').status_code == 422 and say(None, 'new_york').status_code == 422
    assert store.us_days() == {LONG: 'shanghai'}


@pytest.mark.skipif(sys.version_info < (3, 10), reason='backend.main needs Python 3.10+')
def test_it_is_mounted_and_the_demo_takes_no_answer(filled, monkeypatch):
    from backend.main import app
    monkeypatch.setenv('TRACKER_DEMO_MODE', '1')
    whole = TestClient(app, base_url='http://localhost')
    assert whole.get('/api/facts/timeline', params={'ticker': CN}).status_code == 200
    assert whole.post('/api/facts/us-days', json={'account': LONG, 'days': 'new_york'}).status_code == 403 and store.us_days() == {}
    assert whole.get('/api/facts/status').json()['next_at'] is None, 'the demo asks no source'


def test_names_and_reasons_are_translated_and_titles_are_not(filled):
    lanes = timeline.timeline(trade_review.load_records('2026-12-25'), CN, None, CLOCK)['lanes']
    assert [figure['label'] for figure in lanes['company']['figures']] == ['2025 三季报', '2025 年报', '2026 一季报', '2026 半年报', '2026 三季报']
    assert english(lanes['company']['figures'][0]['label']) == '2025 third-quarter report'
    event = lanes['events']['items'][0]
    assert english(event['label']) == 'Periodic report' and type(event['title']) is str


def test_a_name_the_ledger_does_not_have_is_filled_in_for_display(client, monkeypatch):
    build_ledger(client.directory, [opening(LONG, cash={'CNY': '100000'}, date='2026-01-05'),
                                    trade('buy', 'SHA:600001', '100', '10', account=LONG, date='2026-09-01')])
    monkeypatch.setattr(names, 'listed', lambda tickers: {'SHA:600001': '示例甲'})
    assert ask(client, '/timeline', ticker='SHA:600001').json()['name'] == ask(client, '/status').json()['stocks'][0]['name'] == '示例甲'
