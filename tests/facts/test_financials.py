"""Statement normalization, isolated reads and safe retries, with invented filings."""
import json
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api.financials import router
from core import financials
from core.facts import statements, web
from core.market import polite
from core.market.instruments import parse


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv('PORTFOLIO_DIR', str(tmp_path / 'book'))
    monkeypatch.delenv('TRACKER_DEMO_MODE', raising=False)
    polite.forget()
    app = FastAPI()
    app.include_router(router, prefix='/api/financials')
    with TestClient(app) as connection:
        yield connection
    polite.forget()


def mainland(monkeypatch):
    def table(url, params):
        assert url == web.TABLES
        assert params['filter'] == '(SECUCODE="609999.SH")'
        values = {
            'RPT_F10_FINANCE_GINCOME': dict(TOTAL_OPERATE_INCOME=100, OPERATE_INCOME=90, OPERATE_COST=65, PARENT_NETPROFIT=-5),
            'RPT_F10_FINANCE_GBALANCE': dict(TOTAL_ASSETS=300, TOTAL_LIABILITIES=120, TOTAL_EQUITY=180, INVENTORY=0),
            'RPT_F10_FINANCE_GCASHFLOW': dict(NETCASH_OPERATE=20, NETCASH_INVEST=-11, NETCASH_FINANCE=-9, CONSTRUCT_LONG_ASSET=7),
        }[params['reportName']]
        rows = [dict(SECUCODE='609999.SH', REPORT_TYPE='中报', REPORT_DATE=f'{year}-06-30', CURRENCY='CNY',
                     NOTICE_DATE=f'{year}-08-30', **{key: v * factor for key, v in values.items()})
                for year, factor in ((2024, 1), (2025, 2))]
        return {'result': {'data': rows}}
    monkeypatch.setattr(web, 'get_json', table)


def test_statement_read_is_local_and_refresh_is_atomic(client, tmp_path, monkeypatch):
    url, ticker = '/api/financials', 'SHA:609999'
    monkeypatch.setattr(web, 'get_json', lambda *_: pytest.fail('unexpected call'))
    assert client.get(url, params={'ticker': ticker}).json()['status'] == 'empty'
    assert not (tmp_path / 'book').exists()
    mainland(monkeypatch)
    report = client.post(url + '/refresh', json={'ticker': ticker}).json()
    assert report['status'] == 'ok' and report['currency'] == 'CNY'
    assert report == client.get(url, params={'ticker': ticker}).json()
    latest, previous = report['periods']
    assert latest['values']['gross_profit'] == '50' and latest['values']['free_cash'] == '26'
    assert latest['values']['inventory'] == '0' and latest['values']['receivables'] is None
    assert latest['yoy']['revenue'] == '100.00' and latest['yoy']['net_profit'] is None
    assert previous['yoy']['net_profit'] is None
    path = financials._cache(parse(ticker))
    assert path.stat().st_mode & 0o077 == 0
    monkeypatch.setattr(web, 'get_json', lambda *_: pytest.fail('fresh report was downloaded twice'))
    assert financials.refresh(ticker) == report
    saved = json.loads(path.read_text())
    saved['fetched_at'] = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
    path.write_text(json.dumps(saved))
    rows = saved['periods']
    monkeypatch.setattr(statements, 'fetch', lambda stock: [{**rows[0], 'values': {'net_profit': '10'}}])
    assert financials.refresh(ticker)['periods'] == report['periods']
    assert json.loads(path.read_text()) == saved
    rows[0]['published'] = '2100-10-31'
    path.write_text(json.dumps(saved))
    assert financials.read(ticker)['status'] == 'empty'


def test_fund_invalid_ticker_and_demo_never_make_a_request(client, monkeypatch):
    monkeypatch.setattr(web, 'get_json', lambda *_: pytest.fail('unexpected call'))
    for ticker in ('SHA:000001', 'IDX:000300', 'NYSE:..', 'HKG:999999', 'SHE:609999'):
        assert client.get('/api/financials', params={'ticker': ticker}).status_code == 422
    assert client.post('/api/financials/refresh', json={'ticker': 'SHE:159999'}).json()['status'] == 'fund'
    monkeypatch.setenv('TRACKER_DEMO_MODE', '1')
    assert client.post('/api/financials/refresh', json={'ticker': 'NASDAQ:EXAMPLE'}).status_code == 403


def test_foreign_fiscal_periods_discard_single_quarters_and_revisions(client, monkeypatch):
    def table(url, params):
        assert url == statements.OVERSEAS
        if 'INCOME' not in params['reportName']:
            return {'result': {'data': []}}
        rows = [dict(SECUCODE='EXAMPLE.O', REPORT_DATE=end, REPORT=label, CURRENCY_ABBR=currency,
                     STD_ITEM_CODE='004001999', AMOUNT=value, NOTICE_DATE='2025-10-31')
                for label, end, value, currency in [('2025/Q4', '2025-09-27', 11, 'USD'),
                                                    ('2025/FY', '2025-09-27', 50, 'USD'),
                                                    ('2024/FY', '2024-09-28', 40, 'USD'),
                                                    ('2023/FY', '2023-09-30', 20, 'EUR')]]
        return {'result': {'data': rows}}
    monkeypatch.setattr(web, 'get_json', table)
    report = financials.refresh('NASDAQ:EXAMPLE')
    latest, previous = report['periods']
    assert latest['yoy']['revenue'] == '25.00' and latest['values']['revenue'] == '50'
    assert previous['yoy']['revenue'] is None and previous['published'] is None


def test_hk_uses_currency_of_accounts_and_not_of_share(client, monkeypatch):
    def table(url, params):
        meta = dict(SECUCODE='09999.HK', REPORT_DATE='2024-09-30', FISCAL_YEAR='03-31')
        name = params['reportName']
        if name.endswith('SUMMARY'):
            return {'result': {'data': [{'REPORT_LIST': [dict(meta, CURRENCY='人民币', REPORT_TYPE='中报')]}]}}
        items = {'INCOME': [('004025002', -5), ('004012999', -8)], 'CASHFLOW': [('003999', 32), ('005005', -17)], 'BALANCE': []}
        return {'result': {'data': [dict(meta, DATE_TYPE_CODE='002', STD_ITEM_CODE=code, AMOUNT=value)
                                     for code, value in items[name.split('_')[-2]]]}}
    monkeypatch.setattr(web, 'get_json', table)
    assert financials.refresh('HKG:9999')['currency'] == 'CNY'
    [period] = financials.read('HKG:09999')['periods']
    assert (period['period'], period['fiscal_year']) == ('h1', 2025)
    assert period['values']['net_profit'] == '-5' and period['values']['free_cash'] == '15'


def test_wrong_issuer_aborts_batch_without_writing(client, monkeypatch):
    calls = []

    def wrong(url, params):
        calls.append(url)
        return {'result': {'data': [{'SECUCODE': 'OTHER.O'}]}}
    monkeypatch.setattr(web, 'get_json', wrong)
    result = financials.refresh('NASDAQ:EXAMPLE')
    assert result['stale'] and not result['periods']
    assert len(calls) == 1 and not financials._cache(parse('NASDAQ:EXAMPLE')).exists()
