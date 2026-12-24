"""GET /api/tracker/performance, /benchmark and /contribution: the shapes the page is built on, the figures of the demos,
and what is answered when something cannot be read. Everything is invented."""
from datetime import date
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
import shutil

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.api import performance as routes
from core import performance as figures
from core import portfolio_days
from core.market import closes, names
from core.market.runtime import set_market_runtime
from core.portfolio_days import RecordsUnreadable
from core.texts import ORIGINALS
from tests.fakes import book, build_ledger, opening, position, trade
from tests.test_portfolio_days import group, held, row, write_history, write_snapshot

D = Decimal
ROOT = Path(__file__).resolve().parents[1]
FIXTURE = json.loads((ROOT / 'dashboard/frontend/tests/fixtures/performance.json').read_text(encoding='utf-8'))
FIXTURE['performance']['quality'].setdefault('notes', ['示例'])       # sentences about single days; newer than the fixture
for entry in FIXTURE['contribution']['rows']:
    entry.setdefault('estimated_detail', None)                      # optional, and newer than the fixture too
DAY = date(2026, 12, 23)
ROUTES = ('performance', 'contribution', 'benchmark')


@pytest.fixture(scope='module')
def demos(tmp_path_factory):
    from create_demo import create_demo
    from create_large_demo import create_large_demo
    root = tmp_path_factory.mktemp('demos')
    create_demo(root / 'small', ledger=True, today=DAY)
    create_large_demo(root / 'large', today=DAY)
    for name in ('small', 'large'):               # their own day, whatever today is: the ranges count back from it
        at_moment(root / name, f'{DAY}T20:00:00+08:00')
    return root


def at_moment(directory, now):
    quotes = directory / 'fake_quotes.json'
    quotes.write_text(json.dumps({**json.loads(quotes.read_text(encoding='utf-8')), 'now': now}), encoding='utf-8')


@pytest.fixture
def ask(tmp_path, monkeypatch):
    """``ask(directory, route, status=200, **query)`` -> the answer's JSON. Nothing reaches the network."""
    (tmp_path / 'work').mkdir()
    monkeypatch.chdir(tmp_path / 'work')          # importing the application creates data directories here
    for name in ('TRACKER_LAB_ONLY', 'TRACKER_EXTENSIONS'):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv('TRACKER_DEMO_MODE', '1')
    monkeypatch.setenv('TRACKER_QUOTE_SOURCE', 'fake')
    import backend.main as main
    client = TestClient(main.app, base_url='http://127.0.0.1')
    set_market_runtime(None)                      # the demo's clock, not what an earlier test installed

    def get(directory, route, status=200, language=None, **query):
        monkeypatch.setenv('PORTFOLIO_DIR', str(directory))
        if route == 'benchmark':
            query.setdefault('ticker', 'IDX:000300')
        response = client.get(f'/api/tracker/{route}', params={name.rstrip('_'): value for name, value in query.items()},
                              headers={'X-Tracker-Language': language} if language else {})
        assert response.status_code == status, response.text[:500]
        return response.json()
    yield get
    set_market_runtime(None)


# -- the shape ---------------------------------------------------------------------------------------

def differences(expected, found, where=''):
    """Where the keys of an answer are not the fixture's, or a figure is not text. ``null`` fits everything."""
    if expected is None or found is None:
        return []
    if isinstance(expected, dict):
        if not isinstance(found, dict) or set(expected) != set(found):
            return [f'{where}: {sorted(set(expected) ^ set(found)) if isinstance(found, dict) else type(found).__name__}']
        return [entry for key in expected for entry in differences(expected[key], found[key], f'{where}.{key}')]
    if isinstance(expected, list):
        if not isinstance(found, list):
            return [f'{where}: {type(found).__name__}']
        # Every element has the keys of the fixture's first one.
        return [entry for position, item in enumerate(found if expected else []) for entry in differences(expected[0], item, f'{where}[{position}]')]
    return [] if type(expected) is type(found) else [f'{where}: {type(found).__name__} instead of {type(expected).__name__}']


@pytest.mark.parametrize('name', ['small', 'large'])
@pytest.mark.parametrize('route', ROUTES)
def test_the_answers_have_the_shape_the_page_is_built_on(ask, demos, name, route):
    for key in figures.RANGES:
        assert differences(FIXTURE[route], ask(demos / name, route, range=key)) == [], key
    empty = ask(demos / name, route, from_='2020-01-01', to='2020-01-31')
    assert differences(FIXTURE[route], empty) == []


# -- the figures of the demo --------------------------------------------------------------------------

def test_the_small_demo_since_its_start(ask, demos):
    payload = ask(demos / 'small', 'performance')
    summary = {name: metric['value'] and round(D(metric['value']), 6) for name, metric in payload['summary'].items()}
    assert (summary['twr'], summary['max_drawdown'], payload['drawdown']['trough_date']) == (D('0.114186'), D('-0.047982'), '2026-11-18')
    assert payload['current_drawdown']['value'] == '0' and payload['current_drawdown']['days_since_peak'] == 0
    assert round(summary['volatility'], 4) == D('0.2854') and (payload['win_days'], payload['return_days']) == (18, 19)
    assert [(month['year'], month['month'], round(D(month['return']), 6)) for month in payload['months']] == [
        (2026, 11, D('0.095895')), (2026, 12, D('0.016690'))]
    # Two dollar and Hong Kong balances, no loan; the only price moves are the two holdings'.
    total = payload['exposure']['total']
    assert total['margin_debt'] == '0' and D(total['net']) == D(total['gross']) + D(total['cash'])
    assert D(total['net']) == D(payload['points'][-1]['value']) and total['reason'] is None
    parts = ask(demos / 'small', 'contribution')
    assert parts['total'] == payload['summary']['pnl']['value'] == '12617.50'
    assert {entry['ticker']: entry['pnl'] for entry in parts['rows']} == {'SHA:DEMO': '10000.00', 'NASDAQ:DEMO': '2567.50'}
    assert parts['other'] == {'total': '50.00', 'cash_fx': '50.00', 'dividends_fees': '0', 'unexplained': '0'} and parts['uncovered'] is None


def test_the_large_demo_holds_together(ask, demos):
    found = {key: ask(demos / 'large', 'performance', range=key) for key in figures.RANGES}
    assert len({json.dumps(payload['current_drawdown']) for payload in found.values()}) == 1
    assert len({payload['summary']['max_drawdown']['value'] for payload in found.values()}) > 2
    whole = found['all']
    assert len(whole['quality']['recomputed_flow_days']) == 5 and len(whole['quality']['moved_rows']) >= 4
    assert len(whole['quality']['missing_sessions']) == 1 and whole['quality']['estimated_days']
    for payload in found.values():
        points = payload['points']
        assert D(points[-1]['value']) - D(points[0]['value']) == sum(D(p['flow']) + D(p['pnl']) for p in points[1:])
        assert payload['summary']['pnl']['value'] == f"{sum(D(p['pnl']) for p in points[1:]):.2f}"
    exposure = whole['exposure']
    for name in ('net', 'contributed', 'pnl', 'gross', 'cash', 'margin_debt'):
        assert D(exposure['total'][name]) == sum(D(account[name]) for account in exposure['accounts']), name
    assert [D(account['margin_debt']) > 0 for account in exposure['accounts']] == [False, True]
    assert all(D(entry['net']) == D(entry['gross']) + D(entry['cash']) for entry in [exposure['total'], *exposure['accounts']])
    for name in whole['accounts']:
        account = ask(demos / 'large', 'performance', account=name)
        assert account['account'] == name and account['account_history_from'] == account['first_date'] > whole['first_date']
        assert account['points'][-1]['value'] == next(entry['net'] for entry in exposure['accounts'] if entry['account'] == name)
        assert ask(demos / 'large', 'contribution', account=name)['by_account'][0]['account'] == name


def test_a_range_counts_back_from_the_same_day_as_the_trade_review(ask, demos, tmp_path):
    """Both pages follow the demo's own clock, whatever today is, and begin 3月 on the same day."""
    from core import trade_review
    for name in ('small', 'large'):
        for key in ('3m', '6m', 'ytd', '1y'):
            since = trade_review.range_start(key, DAY.isoformat())
            for route in ROUTES:
                payload = ask(demos / name, route, range=key)
                if route == 'performance':
                    assert payload['range']['from'] == max(since, payload['first_date']), (name, key)
                    assert payload['points'][1]['date'] >= payload['range']['from'] > payload['range']['base_date'] or len(payload['points']) == 20
    # The first days of January: nothing of last year is called this year's.
    shutil.copytree(demos / 'large', tmp_path / 'january')
    at_moment(tmp_path / 'january', '2027-01-03T10:00:00+08:00')
    this_year = ask(tmp_path / 'january', 'performance', range='ytd')
    assert this_year['points'] == [] and this_year['summary']['pnl']['reason'] == figures.NO_ROWS_YET
    assert this_year['first_date'] and this_year['months'] and this_year['current_drawdown']['value']
    assert ask(tmp_path / 'january', 'contribution', range='ytd')['reason'] == figures.NO_ROWS_YET
    assert ask(tmp_path / 'january', 'benchmark', range='ytd')['reason'] == figures.NO_ROWS_YET
    assert ask(tmp_path / 'january', 'performance', range='1m')['points']


def test_an_opening_with_another_capital_than_the_snapshots_is_named(ask, tmp_path):
    directory = desk(tmp_path / 'portfolio')
    build_ledger(directory, [opening(cash={'CNY': '900'}, positions=[position('SHA:T60001', '10', '10')], contributed_cny='1200', date='2026-12-09')])
    write_history(directory, row('2026-12-08', 1000, 1000), row('2026-12-09', 1010, 1200))
    write_snapshot(directory, '2026-12-09', {'Example': group(held('SHA:T60001', 10, 11, 10), cash=900, cost_basis=1200)})
    payload = ask(directory, 'performance')
    assert payload['points'][1]['return'] == '-0.19' and payload['quality']['notes'] == [figures.OPENED_DIFFERENTLY.format(
        day='2026-12-09', account='Example', before='1,000.00', after='1,200.00')]
    assert ask(directory, 'performance', account='Example')['quality']['notes'] == payload['quality']['notes']
    # The note is not worth a wait or an error.
    (directory / 'ledger.sqlite3').write_bytes(b'this is not a database' * 100)
    assert ask(directory, 'performance')['quality']['notes'] == []


def test_the_demos_have_nothing_to_be_said_about_single_days(ask, demos):
    for name in ('small', 'large'):
        assert ask(demos / name, 'performance')['quality']['notes'] == [], name


def test_the_real_day_of_a_weekend_row_gives_that_rows_result(ask, demos):
    payload = ask(demos / 'large', 'performance')
    moved = payload['quality']['moved_rows'][-1]
    point = next(point for point in payload['points'] if point['source_date'] == moved['from'])
    assert point['date'] == moved['to']
    for route in ('performance', 'contribution'):
        one = ask(demos / 'large', route, from_=moved['from'], to=moved['from'])
        assert (one['total'] if route == 'contribution' else one['summary']['pnl']['value']) == point['pnl']
    assert ask(demos / 'large', 'contribution', from_=moved['from'], to=moved['from'])['rows']
    index = ask(demos / 'large', 'benchmark', ticker='IDX:SPX')['points']
    aligned = next(entry for entry in index if entry['source_date'] == moved['from'])
    assert aligned['session'] == aligned['date'] == moved['to']           # New York's Friday, not Thursday


def test_the_index_of_the_demo_is_marked_as_invented(ask, demos):
    for ticker, currency in (('IDX:000300', 'CNY'), ('IDX:HSI', 'HKD'), ('IDX:SPX', 'USD')):
        payload = ask(demos / 'large', 'benchmark', ticker=ticker, range='ytd')
        assert payload['demo'] is True and '虚构' in payload['name'] and payload['currency'] == currency
        own = ask(demos / 'large', 'performance', range='ytd')
        assert payload['complete'] and [p['source_date'] for p in payload['points']] == [p['source_date'] for p in own['points']]
        assert payload['portfolio_return'] == own['summary']['twr']['value'] and payload['points'][0]['index'] == '1'
        assert D(payload['excess']) == D(payload['portfolio_return']) - D(payload['return'])


# -- reading ----------------------------------------------------------------------------------------

def files(directory):
    return {str(path.relative_to(directory)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(directory.rglob('*')) if path.is_file()}


def test_no_answer_creates_or_changes_a_file(ask, demos, tmp_path):
    shutil.copytree(demos / 'large', tmp_path / 'portfolio')
    ask(tmp_path / 'portfolio', 'performance')
    before = files(tmp_path)
    account = portfolio_days.load_snapshots(tmp_path / 'portfolio')['2026-12-22'].accounts
    for route in ROUTES:
        for query in ({}, {'range': 'ytd'}, {'from_': '2026-12-05', 'to': '2026-12-05'}, {'account': list(account)[0]}):
            ask(tmp_path / 'portfolio', route, **query)
    for ticker in figures.BENCHMARKS:
        ask(tmp_path / 'portfolio', 'benchmark', ticker=ticker)
    assert files(tmp_path) == before


def test_reading_with_a_provider_that_answers_writes_nothing_either(ask, demos, tmp_path, monkeypatch):
    # Outside demo mode the index comes from a provider; its library is replaced by a frame.
    shutil.copytree(demos / 'small', tmp_path / 'portfolio')
    ask(tmp_path / 'portfolio', 'performance')
    before = files(tmp_path)
    days = pd.bdate_range('2025-01-01', '2026-12-22')
    frame = pd.DataFrame({name: [100.0 + position / 10 for position in range(len(days))] for name in closes.PRICES}, index=days)
    for name in ('TRACKER_DEMO_MODE', 'TRACKER_QUOTE_SOURCE'):
        monkeypatch.delenv(name)
    monkeypatch.setattr(closes, '_routes', lambda instrument: [(closes.YAHOO, lambda start, end: frame.loc[start:end])])
    closes.forget()
    try:
        for route in ROUTES:
            payload = ask(tmp_path / 'portfolio', route)
        assert payload['demo'] is False and payload['source'] == '雅虎财经' and payload['points'][0]['index'] == '1'
        assert D(payload['points'][-1]['index']) > 1 and payload['reason'] is None
    finally:
        closes.forget()
    assert files(tmp_path) == before


def desk(directory):
    directory.mkdir()
    write_history(directory, row('2026-12-08', 1000, 1000), row('2026-12-09', 1010, 1000))
    write_snapshot(directory, '2026-12-08', {'Example': group(cash=1000)})
    write_snapshot(directory, '2026-12-09', {'Example': group(held('SHA:T60001', 10, 11, 10), cash=900)})
    return directory


def test_a_day_written_again_and_a_ledger_that_changed_show_at_once(ask, tmp_path):
    directory = desk(tmp_path / 'portfolio')
    assert ask(directory, 'performance')['summary']['twr']['value'] == '0.01'
    first = ask(directory, 'contribution')
    assert first['rows'][0]['estimated'] is True and first['rows'][0]['pnl'] == '0'            # at the day's price
    ledger = build_ledger(directory, [opening(cash={'CNY': '1000'}, contributed_cny='1000', date='2026-12-08')])
    book(ledger, [trade('buy', 'SHA:T60001', '10', '10', date='2026-12-09')])
    second = ask(directory, 'contribution')
    assert second['rows'][0]['estimated'] is False and second['rows'][0]['pnl'] == '10.00'     # at the ledger's
    write_history(directory, row('2026-12-08', 1000, 1000), row('2026-12-09', 1020, 1000))
    write_snapshot(directory, '2026-12-09', {'Example': group(held('SHA:T60001', 10, 12, 10), cash=900)})
    assert ask(directory, 'performance')['summary']['twr']['value'] == '0.02'
    assert ask(directory, 'contribution')['rows'][0]['pnl'] == '20.00'


def test_a_name_the_snapshots_do_not_have_is_filled_in(ask, tmp_path, monkeypatch):
    directory = tmp_path / 'portfolio'
    directory.mkdir()
    for day, price in (('2026-12-08', 10), ('2026-12-09', 11)):
        write_snapshot(directory, day, {'Example': group(held('SHA:T60001', 10, price, name='SHA:T60001'), held('SHA:T60002', 1, 10))})
    monkeypatch.setattr(names, 'listed', lambda tickers: {ticker: '示例补全' for ticker in tickers})
    # A name that was learnt meanwhile is no change of the records.
    assert {entry['ticker']: entry['name'] for entry in ask(directory, 'contribution')['rows']} == {'SHA:T60001': '示例补全', 'SHA:T60002': '示例甲'}
    assert ask(directory, 'performance')['exposure']['total']['largest']['name'] == '示例补全'


# -- what cannot be answered -------------------------------------------------------------------------

@pytest.mark.parametrize('route', ROUTES)
def test_nothing_recorded_yet_is_an_answer(ask, tmp_path, route):
    payload = ask(tmp_path / 'missing', route)
    assert payload.get('points', []) == [] and payload.get('rows', []) == []
    reason = payload['summary']['pnl']['reason'] if route == 'performance' else payload['reason']
    assert reason == figures.NO_ROWS and not (tmp_path / 'missing').exists()


@pytest.mark.parametrize('route', ROUTES)
@pytest.mark.parametrize('query', [{'range': '5y'}, {'from_': '2026-02-30'}, {'to': '20261201'}, {'from_': '2026-12-02', 'to': '2026-12-01'}])
def test_a_range_that_makes_no_sense_is_refused(ask, demos, route, query):
    ask(demos / 'small', route, status=422, **query)


@pytest.mark.parametrize('route', ROUTES)
def test_an_unknown_account_is_not_an_empty_one(ask, demos, route):
    assert '示例账户' in ask(demos / 'small', route, status=404, account='示例账户')['detail']


def test_only_the_three_indices_are_compared(ask, demos):
    ask(demos / 'small', 'benchmark', status=422, ticker='SHA:DEMO')


@pytest.mark.parametrize('route', ROUTES)
@pytest.mark.parametrize('reader', ['load_history', 'load_snapshots'])
def test_records_the_disk_does_not_give_are_an_error_and_never_a_shorter_history(ask, demos, monkeypatch, route, reader):
    def fails(directory=None):
        raise RecordsUnreadable('示例')
    monkeypatch.setattr(portfolio_days, reader, fails)
    assert ask(demos / 'small', route, status=503)['detail'] == routes.RECORDS_UNREADABLE


def test_a_damaged_ledger_stops_only_what_needs_it(ask, demos, tmp_path):
    shutil.copytree(demos / 'small', tmp_path / 'portfolio')
    (tmp_path / 'portfolio' / 'ledger.sqlite3').write_bytes(b'this is not a database' * 100)
    assert ask(tmp_path / 'portfolio', 'contribution', status=503)['detail']
    assert ask(tmp_path / 'portfolio', 'performance')['observations'] == 20
    assert ask(tmp_path / 'portfolio', 'benchmark')['points']


def test_a_snapshot_the_disk_did_not_give_is_no_day_without_holdings(ask, tmp_path, monkeypatch):
    directory = desk(tmp_path / 'portfolio')
    write_history(directory, *[row(f'2026-12-{day}', value, 1000) for day, value in (('08', 1000), ('09', 1010), ('10', 1010), ('11', 1010))])
    for day in ('10', '11'):
        write_snapshot(directory, f'2026-12-{day}', {'Example': group(held('SHA:T60001', 10, 11, 10), cash=900)})
    whole = portfolio_days.load_snapshots(directory)
    monkeypatch.setattr(portfolio_days, 'load_snapshots', lambda directory=None: portfolio_days.Snapshots(
        {day: snapshot for day, snapshot in whole.items() if day != '2026-12-09'}, unread=['2026-12-09']))
    portfolio_days._results.clear()
    for query in ({}, {'from_': '2026-12-09', 'to': '2026-12-09'}, {'from_': '2026-12-10', 'to': '2026-12-10'}):
        assert ask(directory, 'contribution', status=503, **query)['detail'] == routes.RECORDS_UNREADABLE
    assert ask(directory, 'contribution', from_='2026-12-11')['rows'][0]['pnl'] == '0'           # that day was read
    assert portfolio_days._results == {}, 'nothing computed from it is kept'
    # An account's history is made of the snapshots, so it would be shorter; the whole one is not.
    ask(directory, 'performance', status=503, account='Example')
    assert ask(directory, 'performance')['observations'] == 4


def test_an_index_that_does_not_answer_is_a_reason_and_not_an_error(ask, demos, monkeypatch):
    asked = []

    def nothing(ticker, start=None, end=None):
        asked.append((ticker, start, end))
        return closes.Closes(frame=None, source=None, fetched_at=None, last_date=None, gaps=(), note=None, demo=False, reason='示例：连接超时')
    monkeypatch.setattr(closes, 'daily_closes', nothing)
    payload = ask(demos / 'small', 'benchmark', ticker='IDX:HSI')
    assert payload['points'] == [] and payload['excess'] is None and payload['reason'] == '示例：连接超时'
    assert payload['currency'] == 'HKD' and asked[0][0] == 'IDX:HSI' and asked[0][1] < asked[0][2]


# -- the same in English -----------------------------------------------------------------------------

CHINESE = re.compile('[\u3000-\u303f\u3400-\u9fff\uff00-\uffef]')


def translated(chinese, english, where=''):
    """The (field, Chinese, English) of every text that differs. Figures, days and names are the same in both answers."""
    if isinstance(chinese, dict):
        assert set(english) - set(chinese) <= {f'{key}_original' for key in ORIGINALS}, where
        for key in ORIGINALS & set(chinese):
            if isinstance(chinese[key], str) and chinese[key] != english[key]:
                assert english[f'{key}_original'] == chinese[key], where
        return [entry for key in chinese for entry in translated(chinese[key], english[key], f'{where}.{key}')]
    if isinstance(chinese, list):
        assert len(chinese) == len(english), where
        return [entry for index, item in enumerate(chinese) for entry in translated(item, english[index], f'{where}[]')]
    return [] if chinese == english else [(where, chinese, english)]


@pytest.mark.parametrize('route', ROUTES)
def test_an_english_answer_differs_in_the_reasons_only(ask, demos, route):
    found = []
    for query in ({}, {'range': '1m'}, {'range': 'all'}, {'from_': '2020-01-01', 'to': '2020-01-31'}):
        found += translated(ask(demos / 'large', route, **query), ask(demos / 'large', route, language='en', **query))
    assert found or route == 'benchmark'
    assert [entry for entry in found if CHINESE.search(entry[2])] == []


def test_an_account_nobody_recorded_is_refused_in_english_too(ask, demos):
    detail = ask(demos / 'small', 'performance', status=404, language='en', account='Nobody')['detail']
    assert 'Nobody' in detail and not CHINESE.search(detail)
