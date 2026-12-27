"""The language of the backend's texts (core/texts.py, backend/language.py): every text has its English, an English page
gets it, and nothing else changes: not what is stored, not the Chinese answers, not what a person wrote."""
import ast
import copy
import json
import pickle
import re
import sqlite3
import sys
from pathlib import Path

import pytest

DASHBOARD = Path(__file__).resolve().parents[1] / 'dashboard'
sys.path.insert(0, str(DASHBOARD))

from core import texts  # noqa: E402
from core.texts import Msg, current, english, msg, recognised, spoken, templates_of  # noqa: E402
from core.texts_en import ENGLISH  # noqa: E402

SLOT = re.compile(r'\{(\w+)(?::[^{}|]*\|[^{}|]*)?\}')


def in_code():
    """The templates given to ``msg`` in the backend, and the places that give it something else than a literal."""
    found, other = {}, []
    for path in sorted(DASHBOARD.rglob('*.py')):
        source = path.read_text('utf8')
        if 'texts import' not in source or path.name == 'texts.py':
            continue
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'msg':
                place = f'{path.relative_to(DASHBOARD)}:{node.lineno}'
                if isinstance(node.args[0], ast.Constant):
                    found.setdefault(node.args[0].value, place)
                else:
                    other.append(place)
    return found, other


@pytest.fixture
def spoken_english():
    token = texts.current.set('en')
    yield
    texts.current.reset(token)


def test_every_text_has_its_english_and_there_is_no_other():
    found, other = in_code()
    assert not other, 'give msg() the text itself, so that this test can read it'
    assert {key: place for key, place in found.items() if key not in ENGLISH} == {}
    assert [key for key in ENGLISH if key not in found] == [], 'in texts_en.py but not in the code'
    for key, text in ENGLISH.items():
        assert set(SLOT.findall(key)) == set(SLOT.findall(text)), key
        assert not re.search('[\u3000-\u303f\u3400-\u9fff\uff00-\uffef]', text), text
        assert text.strip() or not key.strip(), key


def written(path):
    """[(text, English)] of the dictionary in a file as it is written there, also what a later line would replace."""
    [table] = [node.value for node in ast.parse(path.read_text('utf8')).body
               if isinstance(node, ast.Assign) and node.targets[0].id == 'ENGLISH' and isinstance(node.value, ast.Dict)]
    return [(ast.literal_eval(key), ast.literal_eval(value)) for key, value in zip(table.keys, table.values)]


def test_the_backtester_has_a_file_of_texts_for_each_of_its_parts():
    """Several people add texts at the same time, each in the file of his part: none may replace another's English."""
    from core.texts_en_backtest import PARTS
    folder = DASHBOARD / 'core' / 'texts_en_backtest'
    assert {path.stem for path in folder.glob('*.py')} == {*PARTS, '__init__'} == {
        'data', 'rules', 'engine', 'author', 'proof', 'service', 'library', 'rule_check',
        'my_rule', 'my_rule_evening', 'facts_model', 'facts_store', 'facts_fetch', 'facts_brief', 'evening_notice',
        'cost', 'portfolio_account', 'portfolio_proof', 'portfolio_service', '__init__'}
    said = {}
    for path in [DASHBOARD / 'core' / 'texts_en.py', *(folder / f'{part}.py' for part in PARTS)]:
        pairs = written(path)
        twice = [text for text in dict(pairs) if [key for key, _ in pairs].count(text) > 1] if len(dict(pairs)) != len(pairs) else []
        assert twice == [], f'twice in {path.name}'
        for text, translation in pairs:
            assert said.setdefault(text, translation) == translation, f'{path.name} has another English for: {text}'
    assert said == ENGLISH


def test_a_text_is_its_chinese_everywhere_but_in_an_english_answer():
    text = msg('没有 {ticker} 的日线', ticker='SHA:600519')
    assert text == '没有 SHA:600519 的日线' and hash(text) == hash('没有 SHA:600519 的日线')
    assert repr(text) == repr('没有 SHA:600519 的日线')
    assert json.dumps({'reason': text}, ensure_ascii=False) == '{"reason": "没有 SHA:600519 的日线"}'
    database = sqlite3.connect(':memory:')
    stored = database.execute('SELECT ?', (text,)).fetchone()[0]
    assert stored == text and type(stored) is str
    for other in (copy.deepcopy(text), pickle.loads(pickle.dumps(text)), str(text), str(ValueError(text))):
        assert isinstance(other, Msg) and other == text and other.key == text.key and other.values == text.values
    assert spoken({'reason': text})['reason'] is text, 'a Chinese answer is not even copied'


def test_values_are_put_in_as_an_f_string_would():
    from datetime import date
    from decimal import Decimal
    values = {'a': Decimal('1.50'), 'b': 3, 'c': None, 'd': 0.1, 'e': date(2026, 12, 24), 'f': True}
    a, b, c, d, e, f = values.values()
    assert msg('{a}、{b}、{c}、{d}、{e}、{f}', **values) == f'{a}、{b}、{c}、{d}、{e}、{f}'
    assert msg('{a}{b}', a='{b}', b='x') == '{b}x', 'a value is never read as a slot'
    assert msg('写成 {"ticker": "SHE:000001"}') == '写成 {"ticker": "SHE:000001"}'


def test_pieces_put_together_are_translated_piece_by_piece(monkeypatch):
    monkeypatch.setattr('core.texts_en.ENGLISH', {
        '没有行情。': 'No quote.', '请稍后重试。': 'Try again later.', '、': ', ', '共 {n} 只': '{n} {n:stock|stocks}',
        '{what}：{reason}': '{what}: {reason}', '停牌': 'suspended', '{label}暂不可用': '{label} is unavailable'})
    assert english(msg('没有行情。') + msg('请稍后重试。')) == 'No quote. Try again later.'
    assert english('A：' + msg('停牌')) == 'A：suspended'
    assert english(msg('、').join(['甲', msg('停牌')])) == '甲, suspended'
    assert msg('、').join(['甲', msg('停牌')]) == '甲、停牌'
    assert [english(msg('共 {n} 只', n=n)) for n in (1, 2)] == ['1 stock', '2 stocks']
    assert english(msg('{what}：{reason}', what='停牌', reason=msg('停牌'))) == '停牌: suspended', \
        'a plain value is what a person or a source wrote'
    template = msg('{label}暂不可用')
    assert template.format(label=msg('停牌')) == '停牌暂不可用'
    assert english(template.format(label=msg('停牌'))) == 'suspended is unavailable'
    assert english(msg('没有英文的一句')) == '没有英文的一句'


def test_an_english_answer_keeps_the_chinese_of_what_the_page_reads_as_a_code(spoken_english):
    row = {'name': '持仓', 'reason': msg('没有行情'), 'note': '没有行情', 'items': [msg('没有行情')], 'label': msg('持仓')}
    assert spoken(row) == {'name': '持仓', 'reason': 'No quote', 'reason_original': '没有行情', 'note': '没有行情',
                           'items': ['No quote'], 'label': 'Holdings'}


def test_content_stored_as_json_keeps_how_its_texts_were_made_beside_it():
    content = {'label': msg('持仓'), 'note': '持仓', 'n': 1, 'rows': [{'text': '示例'}, {'text': msg('、').join([msg('持仓'), 'X'])}]}
    beside = texts.texts_of(content)
    assert set(beside) == {'label', 'rows'} and set(beside['rows']) == {'1'}
    assert texts.texts_of({'note': '持仓', 'rows': [1, None]}) is None
    stored, beside = json.loads(json.dumps([content, beside], ensure_ascii=False))
    again = texts.with_texts(stored, beside)
    assert again == stored == content and english(again['label']) == 'Holdings'
    assert english(again['rows'][1]['text']) == 'Holdings, X' and type(again['note']) is str
    # A record that is damaged, or says something else than what is stored, leaves the stored words.
    for damaged in (None, [], 'x', {'label': 5}, {'label': {'key': '{a}', 'values': {}}}, {'label': {'key': '现金', 'values': {}}}):
        assert english(texts.with_texts(stored, damaged)['label']) == '持仓', damaged


def test_a_text_that_was_not_cut_stays_translatable():
    text = msg('没有行情')
    assert texts.kept(text, text[:100]) is text and texts.kept(text, text.strip()) is text
    assert type(texts.kept(text, text[:2])) is str and texts.kept(text, text[:2]) == '没有'


@pytest.fixture
def client(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    monkeypatch.setenv('PORTFOLIO_DIR', str(tmp_path / 'portfolio'))
    monkeypatch.setenv('TRACKER_QUOTE_SOURCE', 'fake')
    from backend.main import app
    # Without the lifespan: no background job is started.
    return TestClient(app, base_url='http://localhost', raise_server_exceptions=False)


EN = {'X-Tracker-Language': 'en'}


def test_the_language_header_decides_and_nothing_stays_behind(client):
    path = '/api/market/bars?ticker=abc'
    chinese = client.get(path)
    assert chinese.status_code == 422 and '代码' in chinese.json()['detail'] and set(chinese.json()) == {'detail'}
    told = client.get(path, headers=EN).json()
    assert told == {'detail': 'The code is not in the right form. Use “exchange:code”, e.g. SHA:600519.',
                    'detail_original': chinese.json()['detail']}
    for headers in ({}, {'X-Tracker-Language': 'zh'}, {'X-Tracker-Language': 'fr'}, {'X-Tracker-Language': ''}):
        assert client.get(path, headers=headers).content == chinese.content, headers


def test_an_error_keeps_its_status_and_headers(client):
    assert client.get('/api/nothing-here', headers=EN).status_code == 404
    assert client.get('/api/nothing-here', headers=EN).json() == client.get('/api/nothing-here').json()
    refused = client.post('/api/watchlist', json={}, headers={**EN, 'Origin': 'https://elsewhere.example'})
    assert refused.status_code == 403 and refused.json()['detail'].startswith('Only requests from the pages of this app')
    assert client.post('/api/watchlist', json={}, headers={'Origin': 'https://elsewhere.example'}).json() == {
        'detail': refused.json()['detail_original']}


@pytest.fixture
def desk(monkeypatch, tmp_path):
    monkeypatch.setenv('PORTFOLIO_DIR', str(tmp_path))
    return tmp_path


@pytest.fixture
def in_english():
    token = current.set('en')
    yield
    current.reset(token)


def test_a_stored_notification_can_be_shown_in_english(desk, spoken_english):
    """The row holds the Chinese words, as before; how they were made is kept beside the notification's own data."""
    from core import notify

    notify.publish('alert', 'warning', msg('没有行情'), msg('、').join([msg('持仓'), 'X']), data={'href': '/alerts'})
    notify.publish('alert', 'info', '没有行情', '一句普通的话')
    plain, made = notify.inbox(None, 10)['items']
    assert (made['title'], made['body'], made['data']) == ('没有行情', '持仓、X', {'href': '/alerts'})
    assert (english(made['title']), english(made['body'])) == ('No quote', 'Holdings, X')
    assert (english(plain['title']), plain['data']) == ('没有行情', None), 'what was not made here stays as it is'


def test_an_overlong_notification_is_cut_as_before(desk):
    from core import notify
    notify.publish('alert', 'info', msg('持仓'), msg('备注：{note}', note='长' * 5000))
    [item] = notify.inbox(None, 10)['items']
    assert item['body'] == ('备注：' + '长' * 5000)[:notify.MAX_BODY - 1] + '…'
    assert english(item['title']) == 'Holdings' and item['data'] is None


def test_a_pending_proposal_is_worded_again_for_an_english_page(desk, in_english):
    from core import proposals, watchlist
    made = proposals.propose(watchlist.PROPOSAL_KIND, {'ticker': 'NASDAQ:DEMOQ', 'name': 'Sample Co', 'note': '备注'}, source='agent:chat')
    shown = proposals.get(made['id'])['summary']
    assert shown == '把 Sample Co（NASDAQ:DEMOQ） 加入自选，备注：备注。只关注，不会下单。' or 'Sample Co（NASDAQ:DEMOQ）' in shown
    assert re.search('[一-龥]', english(shown).replace('备注', '')) is None, english(shown)


def test_what_a_trade_did_against_its_plan_can_be_shown_in_english():
    from core import plans
    templates = templates_of(plans._buy_deviations, plans._sell_deviations, plans._price_unknown, plans._no_plan_hint,
                             plans._conflict, plans._scope, plans.check_events)
    sentences = [text for text in templates if '{' in text and text.endswith('。')]
    assert len(sentences) >= 10
    for template in sentences:
        values = {name: f'v{index}' for index, name in enumerate(re.findall(r'\{(\w+)', template))}
        stored = msg(template, **values).plain()
        again = recognised(stored, templates)
        assert again == stored and english(again) != stored, stored
    held = recognised('买入后持有 1300 股（账户“持仓”），超过计划的 1200 股。', templates)
    assert english(held) == 'After this purchase you hold 1300 shares (account “持仓”), more than the 1200 of the plan.'
    assert type(recognised('别处写的一句话。', templates)) is str
    assert english(recognised('止损价、目标价', ['止损价', '目标价'])) == 'Stop price, Target price'
