"""The names shown for securities the ledger holds without one. Fictional codes, no network."""
import io
import json

import httpx
import pandas
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from core.importers import aliases
from core.ledger import Ledger
from core.market import name_lists, names, search

HELD = [{'ticker': 'SHA:600001', 'quantity': '100', 'cost_price': '10'},
        {'ticker': 'SHA:600002', 'name': '自己写的名字', 'quantity': '100', 'cost_price': '10'},
        {'ticker': 'HKG:09999', 'quantity': '100', 'cost_price': '10'}]


@pytest.fixture
def desk(tmp_path, monkeypatch):
    monkeypatch.setenv('PORTFOLIO_DIR', str(tmp_path))
    monkeypatch.delenv('TRACKER_DEMO_MODE', raising=False)
    monkeypatch.delenv('TRACKER_QUOTE_SOURCE', raising=False)
    names.forget()
    index = search.SymbolIndex({'a_stock': lambda: [('600001', '示例甲'), ('600002', '示例乙')],
                                'etf': lambda: [('159001', '示例ETF')]}, min_rows={'a_stock': 1, 'etf': 1})
    search.set_symbol_index(index)
    yield index
    search.set_symbol_index(None)
    names.forget()


class Source:
    def __init__(self, known, fail=False):
        self.known, self.fail, self.asked = known, fail, []

    def fetch(self, tickers):
        self.asked.append(list(tickers))
        if self.fail:
            raise RuntimeError('no route')
        return {t: type('Quote', (), {'name': self.known.get(t)})() for t in tickers}


def test_stored_lists_name_a_listing_and_nothing_is_created_by_reading(desk, tmp_path):
    assert names.listed(['SHA:600001']) == {}
    assert not (tmp_path / 'desk.sqlite3').exists()
    desk.refresh()
    assert names.listed(['SHA:600001', 'SHE:159001', 'HKG:09999', 'NASDAQ:EXAMPLE', None]) == {
        'SHA:600001': '示例甲', 'SHE:159001': '示例ETF'}
    aliases.remember('US:EXAMPLE', 'NASDAQ:EXAMPLE', '示例公司')
    assert names.listed(['NASDAQ:EXAMPLE']) == {'NASDAQ:EXAMPLE': '示例公司'}


def test_an_unreadable_store_leaves_the_tickers(desk, monkeypatch):
    desk.refresh()
    monkeypatch.setattr(desk, 'names', lambda codes: (_ for _ in ()).throw(OSError('locked')))
    assert names.listed(['SHA:600001']) == {}


def test_a_quote_names_what_no_list_has_and_is_asked_once(desk):
    desk.refresh()
    source = Source({'HKG:09999': ' 示例港股 ', 'NASDAQ:NONE': 'NASDAQ:NONE'})
    wanted = ['SHA:600001', 'HKG:09999', 'NASDAQ:NONE']
    assert names.look_up(wanted, source) == {'SHA:600001': '示例甲', 'HKG:09999': '示例港股'}
    assert names.look_up(wanted, source) == {'SHA:600001': '示例甲', 'HKG:09999': '示例港股'}
    assert source.asked == [['HKG:09999', 'NASDAQ:NONE']]


def test_a_failed_request_is_not_repeated_at_once(desk, monkeypatch):
    broken = Source({}, fail=True)
    assert names.look_up(['HKG:09999'], broken) == {} and names.look_up(['HKG:09999'], broken) == {}
    assert len(broken.asked) == 1
    clock = names.time.monotonic() + names.RETRY_SECONDS + 1
    monkeypatch.setattr(names.time, 'monotonic', lambda: clock)
    assert names.look_up(['HKG:09999'], Source({'HKG:09999': '示例港股'})) == {'HKG:09999': '示例港股'}


@pytest.mark.parametrize('variable, value', [('TRACKER_NAME_LOOKUP', '0'), ('TRACKER_DEMO_MODE', '1'),
                                             ('TRACKER_QUOTE_SOURCE', 'fake')])
def test_no_request_when_it_is_off_or_the_data_is_fictional(desk, monkeypatch, variable, value):
    monkeypatch.setenv('TRACKER_NAME_LOOKUP', '')
    monkeypatch.setenv(variable, value)
    from core.market import sources_tencent
    monkeypatch.setattr(sources_tencent, 'TencentSource', lambda **k: pytest.fail('the network was used'))
    assert names.look_up(['HKG:09999']) == {}


def test_the_ledger_api_shows_names_and_the_events_stay_as_booked(desk, tmp_path):
    from backend.api import ledger as api
    ledger = Ledger(tmp_path / 'ledger.sqlite3')
    ledger.confirm(ledger.propose([{'kind': 'opening', 'date': '2026-01-05', 'account': 'Example',
                                    'cash_balances': {'CNY': '5000'}, 'contributed_cny': '8000', 'positions': HELD}])['id'])
    ledger.propose([{'kind': 'buy', 'date': '2026-01-06', 'account': 'Example', 'ticker': 'SHE:159001', 'currency': 'CNY',
                     'quantity': '100', 'price': '1', 'fee': '0'}])
    desk.refresh()
    app = FastAPI()
    app.include_router(api.router, prefix='/api/ledger')
    client = TestClient(app)
    body = client.get('/api/ledger').json()
    shown = {t: p['name'] for t, p in body['accounts']['Example']['positions'].items()}
    assert shown == {'SHA:600001': '示例甲', 'SHA:600002': '自己写的名字', 'HKG:09999': 'HKG:09999'}
    assert body['pending'][0]['after']['accounts']['Example']['positions']['SHE:159001']['name'] == '示例ETF'
    then = client.get('/api/ledger/as-of?date=2026-01-05').json()
    assert then['accounts']['Example']['positions']['SHA:600001']['name'] == '示例甲'
    assert ledger.state()['accounts']['Example']['positions']['SHA:600001']['name'] == 'SHA:600001'
    assert client.get('/api/ledger/events').json()['events'][0]['positions'][0]['name'] == 'SHA:600001'


def test_a_snapshot_shows_the_name_and_the_holdings_it_is_compared_by_do_not_change(desk, monkeypatch):
    import copy
    from engine.scripts import portfolio_snapshot as engine
    desk.refresh()
    holdings = {'date': '2026-01-05', 'groups': {'Example': {'positions': [
        {'ticker': 'SHA:600001', 'name': 'SHA:600001', 'quantity': 1, 'cost_price': 1},
        {'ticker': 'SHA:600002', 'name': '自己写的名字', 'quantity': 1, 'cost_price': 1}]}}}
    before, print_before = copy.deepcopy(holdings), engine._fingerprint({}, holdings)
    assert engine.missing_names(holdings) == {'SHA:600001': '示例甲'}
    assert holdings == before and engine._fingerprint({}, holdings) == print_before


def exchange_sites(calls, *, szse=200):
    """The three public pages with fictional rows."""
    book = io.BytesIO()
    pandas.DataFrame({'A股代码': [f'{n:06d}' for n in range(1, 1201)], 'A股简称': ['示例 深市'] * 1200}).to_excel(book, index=False)

    def answer(request):
        calls.append(request.url.host)
        if request.url.host == 'query.sse.com.cn':
            start = 600000 if request.url.params['STOCK_TYPE'] == '1' else 688000
            return httpx.Response(200, json={'result': [{'A_STOCK_CODE': str(start + n), 'SEC_NAME_CN': '示例沪市'}
                                                        for n in range(1100)]})
        if request.url.host == 'www.szse.cn':
            return httpx.Response(szse, content=book.getvalue())
        rows = [{'symbol': f'sz{159000 + n}', 'name': '示例ETF'} for n in range(400)]
        return httpx.Response(200, content=f'/*x*/\nIO({json.dumps(rows)});'.encode('gbk'))
    return httpx.MockTransport(answer)


def test_the_lists_are_read_from_the_exchanges(monkeypatch):
    calls = []
    transport = exchange_sites(calls)
    rows = search.clean_rows(name_lists.stocks(transport))
    assert len(rows) == 1200 + 2200 and dict(rows)['000001'] == '示例深市' and dict(rows)['688000'] == '示例沪市'
    assert dict(name_lists.etfs(transport))['159000'] == '示例ETF'


def test_half_a_list_is_an_error_and_both_routes_are_tried(monkeypatch):
    calls = []
    monkeypatch.setattr(name_lists.urllib.request, 'getproxies', lambda: {'https': 'http://127.0.0.1:9'})
    with pytest.raises(name_lists.ListError):
        name_lists.stocks(exchange_sites(calls, szse=502))
    assert calls.count('www.szse.cn') == 2
    monkeypatch.setitem(name_lists.MIN_ROWS, 'etf', 5000)
    with pytest.raises(name_lists.ListError, match='400 条'):
        name_lists.etfs(exchange_sites(calls))


def test_akshare_is_asked_when_the_exchanges_fail(monkeypatch):
    def fail():
        raise name_lists.ListError('示例')
    monkeypatch.setitem(name_lists.FETCHERS, 'a_stock', fail)
    monkeypatch.setattr(search, 'akshare_fetcher', lambda spec: lambda: [('600001', spec.name)])
    assert search.listed_fetcher(search.LISTS['a_stock'])() == [('600001', 'a_stock')]
    monkeypatch.setitem(name_lists.FETCHERS, 'a_stock', lambda: [('600001', ' 示例 甲 '), ('x', '无效')])
    assert search.listed_fetcher(search.LISTS['a_stock'])() == [('600001', '示例甲')]


@pytest.mark.parametrize('ticker', ['SHE:600001', 'SHA:159001', 'SHA:000001'])
def test_a_code_written_with_the_other_exchange_gets_no_name(desk, ticker):
    search.set_symbol_index(search.SymbolIndex({'a_stock': lambda: [('600001', '示例甲'), ('000001', '示例深市')],
                                                'etf': lambda: [('159001', '示例ETF')]}, min_rows={'a_stock': 1, 'etf': 1}))
    search.get_symbol_index().refresh()
    source = Source({ticker: '别的公司'})
    assert names.listed([ticker]) == {} and names.look_up([ticker], source) == {} and source.asked == []


@pytest.mark.parametrize('name, ticker, kept', [
    ('N示例科技', 'SHE:301639', ''), ('XD示例股', 'SHA:600001', ''), ('C示例', 'SHA:688001', ''), ('示例甲', 'SHA:600001', '示例甲'),
    ('NVIDIA', 'NASDAQ:NVDA', 'NVIDIA'), ('TCL示例', 'SHE:000100', 'TCL示例'), ('*ST示例', 'SHA:600001', '*ST示例'),
    ('长' * 90, 'NASDAQ:EXAMPLE', ''), (None, 'SHA:600001', '')])
def test_only_a_lasting_name_is_recorded(name, ticker, kept):
    assert names.lasting(name, ticker) == kept


def test_a_hanging_source_costs_no_more_than_the_total(desk, monkeypatch):
    import threading
    import time
    release = threading.Event()

    class Hanging:
        def fetch(self, tickers):
            release.wait(20)
            return {}
    monkeypatch.setattr(names, 'TOTAL_SECONDS', 0.2)
    started = time.monotonic()
    assert names.look_up(['HKG:09999'], Hanging()) == {}
    assert time.monotonic() - started < 3
    release.set()


def test_a_missing_board_is_an_error():
    def answer(request):
        count = 1700 if request.url.params['STOCK_TYPE'] == '1' else 0
        return httpx.Response(200, json={'result': [{'A_STOCK_CODE': str(600000 + n), 'SEC_NAME_CN': '示例'} for n in range(count)]})
    with pytest.raises(name_lists.ListError, match='科创板'):
        name_lists.stocks(httpx.MockTransport(answer))
