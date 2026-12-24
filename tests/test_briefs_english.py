"""A brief on an English page: it is stored in Chinese as before, with the templates of its texts in one hidden key.

What a page asks for in English comes in English; the Chinese answer, the facts for the model, the agent's tool and the
notifications have the Chinese words and never the hidden key. Fictional data only.
"""
import json
import re

import pytest
from fastapi.testclient import TestClient

from core import desk_store, notify
from core.market.runtime import set_market_runtime
from core.routines import brief_commentary, briefs, postmarket, premarket, scheduler
from core.texts import Msg, english, msg, texts_of, with_texts
from tests.brief_support import build, facts, runtime_for
from tests.test_briefs_postmarket import TUESDAY, day  # noqa: F401 (the fixture: a day with trades, plans and alerts)

CHINESE = re.compile('[\u3000-\u303f\u3400-\u9fff\uff00-\uffef]')
# What people, providers and the tests themselves wrote; the program has no English for it.
WRITTEN = re.compile('示例[一二三]号|示例(港股|美股)|示例：SHA:\\d+ 触发 -?[\\d.]+，现价 -?[\\d.]+')


def stored(kind=postmarket.KIND) -> str:
    with desk_store.connect() as db:
        return db.execute('SELECT payload FROM briefs WHERE kind=?', (kind,)).fetchone()['payload']


def replace(payload, kind=postmarket.KIND) -> None:
    with desk_store.transaction() as db:
        db.execute('UPDATE briefs SET payload=? WHERE kind=?', (json.dumps(payload, ensure_ascii=False), kind))


def strings(value):
    """Every text of a brief but the names of accounts and codes in ``ref``."""
    if isinstance(value, dict):
        return [text for key, item in value.items() if key != 'ref' for text in strings(item)]
    if isinstance(value, list):
        return [text for item in value for text in strings(item)]
    return [value] if isinstance(value, str) else []


@pytest.fixture
def made(day):  # noqa: F811
    directory, ledger, *_ = day
    brief, _ = build(postmarket, TUESDAY, directory, ledger)
    briefs.save(brief)
    set_market_runtime(runtime_for(directory))
    return directory, ledger, brief


# ── The general functions ──

def test_texts_of_keeps_only_what_msg_made_and_with_texts_puts_it_back():
    content = {'title': msg('持仓'), 'plain': '持仓', 'n': 3, 'none': None, 'rows': [
        {'text': '示例'}, {'text': msg('、').join([msg('持仓'), '示例'])}], 'deep': {'empty': {}, 'list': []}}
    kept = texts_of(content)
    assert set(kept) == {'title', 'rows'} and set(kept['rows']) == {'1'}
    assert texts_of({'a': ['x', 1, None, {}]}) is None and texts_of('x') is None
    through = json.loads(json.dumps(content, ensure_ascii=False))
    again = with_texts(through, json.loads(json.dumps(kept, ensure_ascii=False)))
    assert again == through == content
    assert english(again['title']) == 'Holdings' and english(again['rows'][1]['text']) == 'Holdings, 示例'
    assert type(again['plain']) is str and type(again['rows'][0]['text']) is str


@pytest.mark.parametrize('damaged', [
    None, 'x', 7, [], {'title': None}, {'title': 'x'}, {'title': {}}, {'title': {'key': '持仓'}},
    {'title': {'key': 7, 'values': {}}}, {'title': {'key': '持仓', 'values': []}},
    {'title': {'key': '{a}', 'values': {}}}, {'title': {'key': '别的话', 'values': {}}}, {'title': {'parts': 5}},
    {'rows': {'title': {'key': '持仓', 'values': {}}}}, {'gone': {'key': '持仓', 'values': {}}}, {'n': {'key': '3', 'values': {}}}])
def test_a_damaged_record_leaves_the_stored_words(damaged):
    content = {'title': '持仓', 'n': 3, 'rows': ['a']}
    shown = with_texts(content, damaged)
    assert shown == content and json.dumps(shown) == json.dumps(content) and english(shown['title']) == '持仓'


def test_a_template_this_version_does_not_know_stays_chinese():
    shown = with_texts({'title': '以后的 3 句'}, {'title': {'key': '以后的 {n} 句', 'values': {'n': '3'}}})
    assert shown == {'title': '以后的 3 句'} and english(shown['title']) == '以后的 3 句'


# ── A stored brief ──

def test_a_brief_is_stored_in_chinese_as_before_with_one_more_key(made):
    _, _, brief = made
    row = json.loads(stored())
    texts = row.pop('_texts')
    assert desk_store.encode(row) == desk_store.encode(brief), 'all else is what 4.1.0 stored'
    assert set(row) == {'version', 'kind', 'title', 'trading_date', 'generated_at', 'sections', 'notices', 'quality', 'commentary'}
    assert len(json.dumps(texts)) < briefs.MAX_PAYLOAD
    loaded = briefs.load('postmarket', TUESDAY)
    assert loaded == json.loads(desk_store.encode(brief)) and '_texts' not in loaded


def test_a_brief_of_4_1_0_loads_unchanged_and_stays_chinese(made):
    row = json.loads(stored())
    row.pop('_texts')
    replace(row)
    loaded = briefs.load('postmarket', TUESDAY)
    assert loaded == row and not any(isinstance(text, Msg) for text in strings(loaded))


@pytest.mark.parametrize('texts', [None, 'x', [1], {'sections': 'x'}, {'title': {'key': '盘前简报', 'values': {}}}])
def test_a_brief_whose_texts_are_damaged_is_shown_in_chinese(made, texts):
    row = json.loads(stored())
    replace({**row, '_texts': texts})
    row.pop('_texts')
    loaded = briefs.load('postmarket', TUESDAY)
    assert loaded == row and english(loaded['title']) == '盘后简报'


def test_a_brief_too_long_with_its_texts_is_stored_without_them(made, monkeypatch):
    _, _, brief = made
    monkeypatch.setattr(briefs, 'MAX_PAYLOAD', len(desk_store.encode(brief)) + 10)
    briefs.save(brief)
    assert '_texts' not in json.loads(stored()) and briefs.load('postmarket', TUESDAY) == json.loads(stored())
    monkeypatch.setattr(briefs, 'MAX_PAYLOAD', 100)
    with pytest.raises(ValueError):
        briefs.save(brief)


# ── Who reads it ──

def test_the_api_gives_each_page_its_language_and_no_hidden_key(made, monkeypatch, tmp_path):
    from backend.main import app
    directory, ledger, brief = made
    before, _ = build(premarket, TUESDAY, directory, ledger, news_provider='演示模式不联网查询公告与新闻')
    briefs.save(before)
    monkeypatch.chdir(tmp_path)
    client = TestClient(app, base_url='http://127.0.0.1')
    chinese = client.get('/api/briefs')
    assert '_texts' not in chinese.text and '_original' not in chinese.text
    items = chinese.json()['items']
    assert items['postmarket']['brief'] == json.loads(desk_store.encode(brief))
    assert items['premarket']['brief'] == json.loads(desk_store.encode(before))
    answer = client.get('/api/briefs', headers={'X-Tracker-Language': 'en'})
    assert '_texts' not in answer.text
    shown = answer.json()['items']
    left = []
    for item in shown.values():
        assert item['brief']['quality']['level'] == items[item['kind']]['brief']['quality']['level']
        texts = [text for key, part in item.items() if key != 'brief' for text in strings(part)]
        for part in [item['brief']] + facts(item['brief']) + item['brief']['sections']:
            texts += strings({key: value for key, value in part.items() if not key.endswith('_original')
                              and key not in ('sections', 'facts', 'status')})
            texts.append((part.get('status') or {}).get('reason') or '')
        left += [text for text in texts if CHINESE.search(WRITTEN.sub('', text)) and '演示模式不联网' not in text]
    assert left == []
    labels = [item['label'] for item in facts(shown['postmarket']['brief'])]
    assert {'Trades today', 'Buy 示例二号', 'Day profit in total', 'Past a stop or target'} <= set(labels)
    pairs = zip(facts(items['postmarket']['brief']), facts(shown['postmarket']['brief']))
    assert all(old['value'] == new['value'] and old['metric'] == new['metric'] and old['ref'] == new['ref'] for old, new in pairs)


def test_why_there_is_no_news_comes_in_english_too(made):
    from providers.news.cn_news_provider import ERR_COLUMNS, SRC_NOTICE, FakeCnNewsProvider
    directory, ledger, _ = made
    provider = FakeCnNewsProvider({'announcements': {'error': ERR_COLUMNS, 'source': SRC_NOTICE}, 'news': RuntimeError('boom')})
    brief, _ = build(premarket, TUESDAY, directory, ledger, news_provider=provider)
    briefs.save(brief)
    news = next(part for part in briefs.load('premarket', TUESDAY)['sections'] if part['id'] == 'news')
    said = {(item['text'], english(item['text'])) for item in news['facts'] if (item['status'] or {}).get('code') == 'unavailable'}
    assert said == {
        ('数据源不可用：数据源返回的列与预期不符（网站可能已改版）',
         'Source unavailable: The source sent other columns than expected (the website may have changed)'),
        ('数据源不可用：数据源出错', 'Source unavailable: The source reported an error')}
    assert english(news['status']['reason']).startswith('Source unavailable: The source sent other columns')


def test_the_model_the_agent_and_the_notification_have_the_chinese_words(made):
    from core.agent_tools import routine_tools
    _, _, brief = made
    plain = json.loads(desk_store.encode(brief))
    loaded = briefs.load('postmarket', TUESDAY)
    for reader in (brief_commentary.facts_for_model, briefs.summary, briefs.count_facts):
        assert json.dumps(reader(loaded), ensure_ascii=False) == json.dumps(reader(plain), ensure_ascii=False)
    report = json.dumps(routine_tools._report('postmarket', TUESDAY), ensure_ascii=False)
    assert '_texts' not in report and '"values"' not in report and '今日成交' in report and 'Trades today' not in report
    notify.publish('routine.postmarket', 'info', brief['title'], briefs.summary(loaded))
    [note] = notify.list_notifications()[:1]
    assert note['title'] == '盘后简报' and note['body'] == briefs.summary(plain) and '_texts' not in json.dumps(note)


# ── The runs of the daily jobs ──

def run_row(detail, summary):
    """What the store holds for an attempt that ended so, and what is read from it."""
    row = {'detail': scheduler._encode_detail(detail, scheduler._cut(summary)), 'summary': str.__str__(scheduler._cut(summary)),
           'status': 'ok', 'id': 1}
    return row['detail'], scheduler._decode({**row, 'next_attempt_at': None, 'lease_until': None, 'owner': None})


@pytest.mark.parametrize('detail', [None, {'sections': 3}, {}])
def test_the_summary_of_a_run_can_be_shown_in_english(detail):
    held, row = run_row(detail, msg('{count} 项不可用', count=2))
    assert row['summary'] == '2 项不可用' and english(row['summary']) == '2 unavailable'
    assert row['detail'] == (detail or None) and '_texts' in held
    held, row = run_row(detail, '2 项不可用')
    assert type(row['summary']) is str and row['detail'] == detail and '_texts' not in (held or '')


def test_a_detail_too_long_with_the_summary_is_stored_as_before(monkeypatch):
    monkeypatch.setattr(scheduler, 'MAX_DETAIL', len(desk_store.encode({'sections': 3})))
    held, row = run_row({'sections': 3}, msg('{count} 项不可用', count=2))
    assert held == desk_store.encode({'sections': 3}) and english(row['summary']) == '2 项不可用'
    held, _ = run_row({'long': 'x' * 100}, msg('{count} 项不可用', count=2))
    assert held == desk_store.encode({'note': 'detail was too large'})


def test_a_cut_summary_is_cut_as_before():
    long = msg('{count} 项不可用', count='9' * 600)
    assert scheduler._cut(long) == ('9' * 499 + '…') and type(scheduler._cut(long)) is str
    assert scheduler._cut(msg('{count} 项不可用', count=2)).key == '{count} 项不可用'
