"""The importer for a page in English: what is translated, what stays the file's or the ledger's, what is stored."""
import json
import re

import pytest
from fastapi.testclient import TestClient

from core import texts
from core.importers import session, sniff, transactions
from core.ledger import LedgerError, normalize
from tests.importer_support import ACCOUNT, csv, fixture, ledger_at, open_account

EN = {'X-Tracker-Language': 'en'}
CHINESE = re.compile('[\u3000-\u303f\u4e00-\u9fff\uff00-\uffef]')
TRADE = ['成交日期', '证券代码', '证券名称', '操作', '成交数量', '成交均价', '成交金额', '手续费', '发生金额']


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('PORTFOLIO_DIR', str(tmp_path))
    monkeypatch.setenv('TRACKER_QUOTE_SOURCE', 'fake')
    monkeypatch.delenv('TRACKER_DEMO_MODE', raising=False)
    open_account(ledger_at(tmp_path))
    from backend.main import app
    # Without the lifespan: no background job is started.
    return TestClient(app, base_url='http://localhost', raise_server_exceptions=False)


def upload(client, data, name, headers=None, account=ACCOUNT):
    return client.post('/api/imports/parse', files={'file': (name, data, 'application/octet-stream')},
                       data={'account': account}, headers=headers or {})


def originals(value):
    """Every ``…_original`` key in an answer."""
    if isinstance(value, dict):
        return {k for k in value if k.endswith('_original')}.union(*map(originals, value.values()))
    return set().union(*map(originals, value)) if isinstance(value, list) else set()


def test_a_row_says_why_in_english_and_keeps_the_chinese_the_page_decides_by(client):
    data = csv(TRADE, ['2026-11-03', '600036', '招商银行', '证券卖出', '-5000', '40', '200000', '5', '199995'],
               ['2026-11-04', '000001', '平安银行', '资金调整', '100', '10', '1000', '5', '-1005'],
               ['2026-11-05', '600036', '招商银行', '股息入账', '0', '0', '0', '0', '120'])
    body = upload(client, data, 'rows.csv', EN).json()
    sell, unknown, dividend = body['rows']
    assert sell['status'] == 'review' and sell['category_label'] == 'Sell' and sell['category_label_original'] == '卖出'
    assert sell['messages'][0].startswith('5000 shares sold, but the ledger held only 1000 then.')
    assert sell['messages_original'][0].startswith('卖出 5000 股，但账本当时只持有 1000 股。')
    assert unknown['messages'] == ['The transaction “资金调整” is not known. Choose its type, or set the row to skip.']
    assert dividend['category_label'] == 'Dividend' and dividend['action'] == '股息入账', 'the words of the file stay'
    assert dividend['events'][0]['note'] == '股息入账', 'what the ledger will hold is not translated'
    assert body['status_labels']['possible_duplicate'] == 'Possible duplicate'
    # A row the page cannot fix is found by these words of the backend (frontend features/import/rows.ts).
    template = 'external_id,date,kind,account,currency,amount\nT-1,2026-11-03,reverse,示例账户,CNY,5\n'.encode()
    stuck = upload(client, template, 'template.csv', EN).json()['rows'][0]
    assert stuck['needs'] == [] and '这一行无法在这里修改' in stuck['messages_original'][0]
    assert 'This row cannot be changed here' in stuck['messages'][0] and not CHINESE.search(stuck['messages'][0])


def test_the_chinese_answer_has_no_extra_fields(client):
    body = upload(client, fixture('ths_trades_gbk.xls'), 'a.xls').json()
    assert originals(body) == set() and body['format']['label'] == 'GBK 制表符分隔文本（扩展名是 .xls）'
    english = client.get(f"/api/imports/{body['id']}", headers=EN).json()
    assert originals(english) <= {'messages_original', 'category_label_original', 'reason_original'}
    assert client.get(f"/api/imports/{body['id']}").json()['rows'] == body['rows']


def test_a_stored_session_is_plain_chinese_and_is_shown_in_either_language(client):
    """Uploaded from an English page, read from a Chinese one, and the other way round."""
    html = fixture('eastmoney_trades_html.xls')
    for headers in ({}, EN):
        body = upload(client, html, 'web.xls', headers).json()
        stored = session.load(body['id'])
        assert json.loads(json.dumps(stored)) == stored
        assert stored['table']['label'].startswith('网页表格（') and stored['table']['sheet'] == '表格 1'
        assert client.get(f"/api/imports/{body['id']}").json()['format']['label'] == stored['table']['label']
        shown = client.get(f"/api/imports/{body['id']}", headers=EN).json()['format']
        assert shown['label'].startswith('Web page table (') and not CHINESE.search(shown['label'])
        assert shown['sheet'] == '表格 1', 'the page sends this name back'
    # A label another version wrote is shown as it was stored.
    table = sniff.Table.from_json({**stored['table'], 'label': '另一种格式'})
    assert texts.english(sniff.shown_label(table)) == '另一种格式'


def test_the_opening_of_a_holdings_file_is_booked_with_the_chinese_note(client):
    body = upload(client, fixture('ths_holdings_gbk.xls'), 'h.xls', EN, account='新账户').json()
    assert not CHINESE.search(body['holdings']['cost_note'])
    opening = {'date': '2026-11-14', 'cash_balances': {'CNY': '1000'}, 'contributed_cny': '300000'}
    left = [{'row': row['row'], 'kind': 'skip'} for row in body['rows'] if row['status'] == 'review']
    client.patch(f"/api/imports/{body['id']}", json={'opening': opening, 'rows': left}, headers=EN)
    proposed = client.post(f"/api/imports/{body['id']}/propose", headers=EN)
    assert proposed.status_code == 200, proposed.text
    assert proposed.json()['proposal']['events'][0]['note'].startswith('券商“参考/摊薄成本”')


def test_the_refusal_of_the_ledger_keeps_its_figures_in_english():
    with pytest.raises(LedgerError) as refused:
        normalize({'kind': 'buy', 'date': '2026-11-03', 'account': ACCOUNT, 'ticker': 'SHA:900901', 'currency': 'USD',
                   'quantity': '100', 'price': '1', 'fee': '0'})
    reason = transactions.ledger_reason(refused.value)
    assert reason == str(refused.value).rstrip('。') and not reason.endswith('。')
    assert texts.english(reason).startswith('SHA:900901 is a B share traded in USD;')
