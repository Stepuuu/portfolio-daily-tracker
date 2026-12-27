"""GET /api/trades/summary and /review: the routes, what they answer when something is missing, and that they write nothing."""
from dataclasses import replace
import hashlib
from pathlib import Path

import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api import trades
from backtesting.data.loader import EASTMONEY_PAUSE, DataLoader, _Fetched
from core import portfolio_days, trade_review
from core.market import closes, names
from core.market.runtime import set_market_runtime
from tests.fakes import FakeClock, ScriptedSource, build_ledger, book, fake_runtime, fx_rate, opening, quote, trade
from tests.test_portfolio_days import group, write_snapshot

CN, US = 'SHA:600001', 'NASDAQ:EXAMPLE'
SUMMARY_KEYS = {'from', 'to', 'ledger_from', 'history_from', 'price_time', 'total', 'rows', 'withheld', 'sells', 'realized', 'reason'}
TOTAL_KEYS = {'actual_cny', 'untouched_cny', 'effect_cny', 'buys_effect_cny', 'sells_effect_cny', 'dividends_cny', 'trades', 'sells',
              'estimated_trades', 'sample', 'reason'}
ROW_KEYS = {'ticker', 'name', 'currency', 'market', 'still_held', 'buys', 'sells', 'actual_cny', 'untouched_cny', 'effect_cny',
            'dividends_cny', 'estimated', 'estimated_reason', 'estimated_detail', 'withheld_reason'}
SELL_KEYS = {'event_id', 'date', 'account', 'ticker', 'name', 'currency', 'quantity', 'price', 'cost_price', 'fee', 'realized', 'effect', 'estimated'}
REVIEW_KEYS = {'ticker', 'name', 'currency', 'from', 'start_reason', 'to', 'source', 'demo', 'fetched_at', 'points', 'trades', 'summary',
               'index', 'caveats', 'reason'}
TRADE_KEYS = {'event_id', 'date', 'account', 'side', 'quantity', 'price', 'fee', 'estimated', 'bought_back', 'not_bought_back', 'effect', 'reason'}


@pytest.fixture
def desk(tmp_path, monkeypatch):
    """A ledger with a round trip in one stock, a sale in dollars, and scripted quotes."""
    directory = tmp_path / 'portfolio'
    directory.mkdir()
    monkeypatch.setenv('PORTFOLIO_DIR', str(directory))
    monkeypatch.setenv('TRACKER_BACKTEST_DIR', str(tmp_path / 'backtest'))
    monkeypatch.delenv('TRACKER_DEMO_MODE', raising=False)
    monkeypatch.delenv('TRACKER_QUOTE_SOURCE', raising=False)
    monkeypatch.chdir(tmp_path)
    ledger = build_ledger(directory, [opening('Main', cash={'CNY': '100000', 'USD': '10000'}, date='2026-11-02')])
    book(ledger, [trade('buy', CN, '100', '10', date='2026-11-03', account='Main'), trade('sell', CN, '100', '12', date='2026-11-05', account='Main'),
                  trade('buy', CN, '100', '11', date='2026-11-09', account='Main'),
                  trade('buy', US, '10', '50', currency='USD', date='2026-11-09', account='Main'),
                  trade('sell', US, '5', '60', currency='USD', date='2026-11-12', account='Main', fee='1')])
    write_snapshot(directory, '2026-11-02', {'Main': group(cash=170000)})       # it knows the dollar's rate, and none of the trades
    clock = FakeClock('2026-11-17 16:30')
    source = ScriptedSource({CN: quote(CN, '13', prev_close='12.5', at=clock.now()), US: quote(US, '58', at=clock.now())},
                            {'USD': fx_rate('USD', '7', at=clock.now())})
    set_market_runtime(fake_runtime(clock, source))
    closes.forget()
    EASTMONEY_PAUSE.reset()                      # a provider that fails here must not change another test's route
    yield tmp_path, source
    closes.forget()
    EASTMONEY_PAUSE.reset()
    set_market_runtime(None)


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(trades.router, prefix='/api/trades')
    return TestClient(app)


def bars(answers):
    """The loader's Yahoo function and its other providers, answering ``answers(ticker) -> closes by day`` or an error."""
    class Loader(DataLoader):
        def _answer(self, symbol):
            found = answers(symbol)
            if isinstance(found, Exception):
                raise found
            frame = pd.DataFrame({'date': pd.to_datetime(list(found)), 'close': list(found.values())})
            for name, factor in (('open', 1), ('high', 1.02), ('low', .98)):
                frame[name] = frame['close'] * factor
            return frame.assign(volume=1000.0)

        def _fetch_akshare_em(self, function, symbol, *args, **kwargs):
            return self._answer(symbol)

        def _fetch_tencent(self, sym, *args):
            return _Fetched(self._answer(sym.ticker), 'tencent.newfqkline')

        def _fetch_yahoo_daily(self, symbol, *args):
            return self._answer(symbol)
    return Loader


def round_trip(symbol):
    days = [day.strftime('%Y-%m-%d') for day in pd.bdate_range('2026-10-01', '2026-11-17')]
    if '600001' not in symbol:
        return {day: 1000.0 for day in days}
    return {day: 10.0 if day < '2026-11-04' else 11.0 if day < '2026-11-05' else 12.0 if day < '2026-11-09' else 11.0 if day < '2026-11-16' else 12.0 if day < '2026-11-17' else 13.0 for day in days}


def test_the_overview_follows_the_contract(desk, client):
    answer = client.get('/api/trades/summary')
    assert answer.status_code == 200
    data = answer.json()
    assert SUMMARY_KEYS <= set(data) and TOTAL_KEYS == set(data['total'])
    assert all(ROW_KEYS <= set(row) for row in data['rows']) and all(SELL_KEYS == set(sell) for sell in data['sells'])
    row = next(row for row in data['rows'] if row['ticker'] == CN)
    assert (row['actual_cny'], row['effect_cny'], row['untouched_cny']) == ('400.00', '400.00', '0.00')
    assert data['price_time'] == '2026-11-17T16:30:00+08:00' and data['to'] == '2026-11-17' and data['total']['sample'] == 'thin'
    assert set(data['realized']) == {'CNY', 'USD'} and data['realized']['USD']['amount'] == '49'
    assert client.get('/api/trades/summary?range=3m&account=Main').json()['total'] == data['total']


def test_a_name_the_ledger_does_not_have_is_filled_in_for_display(desk, client, monkeypatch):
    """The trades were booked without names. The stored one is shown, or the quote's, and nothing is written."""
    directory, source = desk
    monkeypatch.setattr(closes, '_loader', bars(round_trip))
    records = {path: path.read_bytes() for path in directory.rglob('*') if path.is_file()}
    monkeypatch.setattr(names, 'listed', lambda tickers: {})
    source.quotes = {ticker: replace(quote, name=ticker) for ticker, quote in source.quotes.items()}
    before = client.get('/api/trades/summary').json()
    assert {entry['name'] for entry in before['rows'] + before['sells']} == {CN, US}, 'nobody knows one: the ticker, never nothing'
    assert client.get('/api/trades/review', params={'ticker': CN}).json()['name'] == CN
    monkeypatch.setattr(names, 'listed', lambda tickers: {CN: '示例甲'} if CN in tickers else {})
    source.quotes[US] = replace(source.quotes[US], name='示例乙')
    set_market_runtime(fake_runtime(FakeClock('2026-11-17 16:30'), source))      # nothing fetched before is kept
    after = client.get('/api/trades/summary').json()
    for part in ('rows', 'sells'):
        assert {entry['ticker']: entry['name'] for entry in after[part]} == {CN: '示例甲', US: '示例乙'}
        assert [{**entry, 'name': None} for entry in after[part]] == [{**entry, 'name': None} for entry in before[part]]
    assert client.get('/api/trades/review', params={'ticker': CN}).json()['name'] == '示例甲'
    assert {path: path.read_bytes() for path in directory.rglob('*') if path.is_file()} == records


def test_the_stock_follows_the_contract(desk, client, monkeypatch):
    monkeypatch.setattr(closes, '_loader', bars(round_trip))
    data = client.get('/api/trades/review', params={'ticker': CN}).json()
    assert REVIEW_KEYS == set(data) and all(TRADE_KEYS <= set(entry) for entry in data['trades'])
    assert (data['summary']['actual_pnl'], data['summary']['kept_pnl'], data['summary']['sell_effect']) == ('400.00', '300.00', '100.00')
    assert set(data['points'][0]) == {'date', 'close', 'quantity', 'actual_pnl', 'kept_pnl', 'index_pnl'}
    assert data['source'] == '腾讯财经' and data['index'] == {'ticker': 'IDX:000300', 'name': '沪深300'} and data['reason'] is None
    assert data['points'][-1]['date'] == data['to'] == '2026-11-17'


def test_providers_that_fail_leave_the_trades_and_the_realised_results(desk, client, monkeypatch):
    _, source = desk
    source.down = '行情源不可用'
    monkeypatch.setattr(closes, '_loader', bars(lambda symbol: OSError('no network')))
    data = client.get('/api/trades/summary').json()
    assert data['withheld'] == 2 and data['total']['actual_cny'] is None and data['total']['reason']
    assert all('行情源不可用' in row['withheld_reason'] for row in data['rows'])
    assert len(data['sells']) == 2 and data['realized']['CNY']['amount'] == '200' and data['total']['trades'] == 5
    stock = client.get('/api/trades/review', params={'ticker': CN})
    assert stock.status_code == 200 and '尝试' in stock.json()['reason'] and stock.json()['points'] == []
    assert len(stock.json()['trades']) == 3 and stock.json()['summary']['realized'] == '200'
    assert 'no network' not in stock.text


def test_what_is_asked_wrongly(desk, client):
    assert client.get('/api/trades/summary?range=2w').status_code == 422
    assert client.get('/api/trades/summary?account=Nobody').status_code == 404
    assert client.get('/api/trades/review?ticker=600001').status_code == 422
    assert client.get('/api/trades/review', params={'ticker': CN, 'account': 'Nobody'}).status_code == 404
    never = client.get('/api/trades/review?ticker=SHE:000001')
    assert never.status_code == 200 and never.json()['reason'] == trade_review.NO_TRADES


def test_records_that_cannot_be_read_are_never_a_shorter_history(desk, client, monkeypatch):
    def broken(directory=None):
        raise portfolio_days.RecordsUnreadable('快照目录这次没有读出来（磁盘读取失败），请稍后重试')
    with monkeypatch.context() as patch:
        patch.setattr(portfolio_days, 'snapshots_signature', broken)
        for route in ('/api/trades/summary', f'/api/trades/review?ticker={CN}'):
            answer = client.get(route)
            assert answer.status_code == 503 and '请稍后重试' in answer.json()['detail']
    with monkeypatch.context() as patch:
        patch.setattr(portfolio_days, 'snapshots_signature', lambda directory=None: ('one day more',))
        patch.setattr(portfolio_days, 'load_snapshots', lambda directory=None: portfolio_days.Snapshots({}, unread=['2026-11-12']))
        assert '2026-11-12' in client.get('/api/trades/summary').json()['detail']
    assert client.get('/api/trades/summary').status_code == 200, 'nothing of it is kept'


def test_a_damaged_ledger_is_not_an_empty_one(desk, client):
    directory, _ = desk
    (directory / 'portfolio' / 'ledger.sqlite3').write_bytes(b'not a database' * 100)
    answer = client.get('/api/trades/summary')
    assert answer.status_code == 503 and '账本' in answer.json()['detail']


def test_reads_write_nothing_with_a_working_provider(desk, client, monkeypatch):
    directory, _ = desk
    asked = []

    def answers(symbol):
        asked.append(symbol)
        return round_trip(symbol)
    monkeypatch.setattr(closes, '_loader', bars(answers))

    def files():
        return {str(path.relative_to(directory)): hashlib.sha256(path.read_bytes()).hexdigest() for path in sorted(Path(directory).rglob('*')) if path.is_file()}
    before = files()
    assert client.get('/api/trades/summary').status_code == 200
    data = client.get('/api/trades/review', params={'ticker': CN}).json()
    assert data['points'] and asked, 'the prices came from the provider'
    assert files() == before


def test_the_records_are_read_again_when_the_ledger_changes(desk, client):
    from core.ledger import Ledger
    directory, _ = desk
    assert client.get('/api/trades/summary').json()['total']['trades'] == 5
    book(Ledger(directory / 'portfolio' / 'ledger.sqlite3'), [trade('buy', CN, '10', '13', date='2026-11-16', account='Main')])
    assert client.get('/api/trades/summary').json()['total']['trades'] == 6
