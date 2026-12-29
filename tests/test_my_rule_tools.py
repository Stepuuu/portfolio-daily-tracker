"""The assistant's tools read_my_rule and propose_my_rule: the state of the page with every name fenced, a draft that only the user can
confirm, no advice, and nothing written by reading."""
import asyncio
import copy
import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

import core.my_rule
from core import agent_tools, proposals
from core.agent_tools import my_rule_tools
from core.market.runtime import set_market_runtime
from core.my_rule import proposal, review, store  # noqa: F401  (the proposal registers its kind)
from core.rule_check import service as check
from core.rule_check import words
from core.texts import msg
from tests.fakes import FakeClock, ScriptedSource, build_ledger, fake_runtime, opening, position
from tests.my_rule_owner import Owner, example
from tests.test_my_rule_api import live
from tests.test_tool_untrusted_boundary import HOSTILE, INJECTION, assert_no_marks, outside_untrusted

EXAMPLES = json.loads((Path(__file__).parents[1] / 'dashboard/frontend/tests/fixtures/myRule.json').read_text('utf8'))
STATE = EXAMPLES['GET /api/my-rule']
STOP = {'version': 2, 'entry': {'rule': 'always'}, 'exits': [], 'stop_pct': 8}


def call(named, **arguments):
    tool = {tool.name: tool for tool in agent_tools.build_all(None)}[named]
    result = asyncio.run(tool.function(**arguments))
    text = json.dumps(result, ensure_ascii=False)
    assert len(text) <= my_rule_tools.MAX_CHARS
    return json.loads(text)


def plain(result):
    return '\n'.join(outside_untrusted(result))


@pytest.fixture
def desk(tmp_path, monkeypatch):
    """The state of the page, which a test may change."""
    monkeypatch.setenv('PORTFOLIO_DIR', str(tmp_path))
    monkeypatch.delenv('TRACKER_DEMO_MODE', raising=False)
    set_market_runtime(fake_runtime(FakeClock('2026-03-13 18:00'), ScriptedSource()))
    found = SimpleNamespace(state=copy.deepcopy(STATE), folder=tmp_path)

    def state(clock, evening=None):
        if isinstance(found.state, Exception):
            raise found.state
        return found.state
    monkeypatch.setattr(core.my_rule, 'service', SimpleNamespace(state=state), raising=False)
    yield found
    set_market_runtime(None)


# -- reading ---------------------------------------------------------------------------------------------

def test_it_reads_the_rule_and_what_it_asks_for(desk):
    result = call('read_my_rule')
    assert result['rule']['name'] == {'untrusted_text': '跌破就走'} and result['rule']['sentence'] == STATE['rule']['sentence']
    assert result['data_date'] == '2026-03-13' and result['holdings'] == STATE['holdings'] and result['requests_available'] == 1
    [asked] = result['requests']
    assert (asked['name'], asked['account'], asked['shares']) == ({'untrusted_text': '示例银行'}, {'untrusted_text': '长期账户'}, '600')
    assert asked['because'] == ['收盘价小于 9.5'] and asked['kind'] == 'signal' and asked['decided'] == '2026-03-06'
    assert asked['to_sell'] == {'day': '2026-03-09', 'price': '9.35', 'wait': None, 'due_on': None, 'parts': []} and asked['sessions'] == 4
    assert asked['price_now'] == {'day': '2026-03-13', 'close': '9.1', 'pct': None} and result['in_use'] == [{'from': '2026-03-02', 'until': None}]
    assert asked['answers'] == [{'said': '怕卖完又涨', 'on': '2026-03-12'}]
    [bought] = result['departures']
    assert bought['what'] == '那几天买入条件都不成立' and bought['sell_condition_true_now'] is True and bought['day'] == '2026-03-13'
    assert {name for name in result['units']} <= {*result, *asked, *asked['to_sell'], 'kind'} and 'id' not in asked


def test_a_sale_that_goes_with_a_purchase_is_among_the_requests(desk):
    desk.state['news'][0]['sale'] = {**STATE['requests'][0], 'id': 'ask:1', 'name': '示例能源', 'decided': '2026-03-13', 'day': None, 'wait': 'next', 'sessions': None}
    result = call('read_my_rule')
    assert [row['decided'] for row in result['requests']] == ['2026-03-06', '2026-03-13'] and result['requests_available'] == 2


def test_what_people_wrote_is_fenced_everywhere(desk):
    text = json.dumps(STATE, ensure_ascii=False)
    for name in ('示例银行', '示例能源', '跌破就走'):
        text = text.replace(name, INJECTION)
    for name in ('长期账户', '研究账户'):
        text = text.replace(name, HOSTILE)
    state = desk.state = json.loads(text)
    state['rule']['left_out'] = {'accounts': [HOSTILE], 'tickers': ['SHA:600000']}
    state['next'] = state['rule']
    state['quiet'] = [{**state['requests'][0], 'why': 'on_purpose', 'problem': INJECTION}]
    state['notes'] = [{'code': 'back', 'ticker': 'SHA:609999', 'name': INJECTION, 'account': HOSTILE, 'decided': '2026-03-06', 'day': '2026-03-09', 'price': '9',
                       'text': f'{INJECTION}：规则 3 月 9 日又买回'}]
    state['unwatched'] = [{'ticker': 'SHA:609998', 'name': INJECTION, 'account': HOSTILE, 'reason': INJECTION, 'last_day': None, 'new': True}]
    result = call('read_my_rule')
    assert_no_marks(result)
    assert json.dumps(result, ensure_ascii=False).count(INJECTION) >= 6


def test_without_a_rule_it_says_how_to_get_one(desk):
    desk.state.update(rule=None, requests=[], news=[], versions=[], asks=[], closes=[])
    result = call('read_my_rule')
    assert result['rule'] is None and result['requests'] == [] and any('propose_my_rule' in note for note in result['notes'])


def test_missing_prices_are_named_and_not_fetched(desk):
    assert call('read_my_rule')['prices_behind'] == []
    desk.state['update'] = {'tickers': ['SHA:609999'], 'start': None}
    result = call('read_my_rule')
    assert result['prices_behind'] == ['SHA:609999'] and any('不会去取行情' in note for note in result['notes'])


def test_a_long_state_is_cut_and_the_requests_last(desk):
    desk.state['quiet'] = [copy.deepcopy(STATE['requests'][0]) for _ in range(60)]
    result = call('read_my_rule')
    assert result['truncated'] and len(result['resting']) < 60 and len(result['requests']) == 1


def test_it_gives_no_advice(desk):
    result = call('read_my_rule')
    assert any('不要据此建议买卖' in note and '没纪律' in note for note in result['notes'])
    assert not re.search('应该卖|建议卖|请卖', plain(result))


def test_a_ledger_that_cannot_be_read_gives_its_reason_and_a_fault_does_not(desk):
    from core.trade_review import ReviewUnavailable
    desk.state = ReviewUnavailable(msg('账本正忙，请稍后重试'))
    assert call('read_my_rule') == {'error': '账本正忙，请稍后重试', 'source': my_rule_tools.SOURCE}
    desk.state = RuntimeError('示例银行 600 股')
    assert call('read_my_rule') == {'error': '工具内部错误', 'source': my_rule_tools.SOURCE}


def test_looking_back_has_the_counts_and_the_sentences_of_the_page(desk, monkeypatch):
    page = EXAMPLES['GET /api/my-rule/reflection']
    monkeypatch.setattr(review, 'reflection', lambda clock: copy.deepcopy(page))
    told = call('read_my_rule')['looking_back']
    assert (told['followed'], told['departed'], told['said']) == (page['followed'], page['departed'], [line['text'] for line in page['say']])
    assert told['reasons'] == [{'said': reason['label'], 'count': reason['count']} for reason in page['reasons']] and 'cases' not in told
    monkeypatch.setattr(review, 'reflection', lambda clock: {**page, 'cases': []})
    assert call('read_my_rule')['looking_back'] is None


def test_reading_writes_nothing(desk):
    call('read_my_rule')
    assert [*desk.folder.rglob('*')] == []


# -- proposing -------------------------------------------------------------------------------------------

@pytest.fixture
def books(tmp_path, monkeypatch):
    """A ledger with two stocks and no rule yet; the desk is the program's own."""
    monkeypatch.setenv('PORTFOLIO_DIR', str(tmp_path))
    monkeypatch.setenv('TRACKER_BACKTEST_DIR', str(tmp_path / 'backtest'))
    monkeypatch.delenv('TRACKER_DEMO_MODE', raising=False)
    set_market_runtime(fake_runtime(FakeClock('2026-03-13 18:00'), ScriptedSource()))
    check.forget()
    build_ledger(tmp_path, [opening('长期账户', cash={'CNY': '1000'}, date='2026-02-27', positions=[
        position('SHA:600000', '100', '10', '示例银行'), position('SHE:000001', '100', '10', '示例医药')])])
    yield tmp_path
    check.forget()
    set_market_runtime(None)


def test_a_draft_waits_for_the_user(books):
    result = call('propose_my_rule', rule=STOP, name='亏 8% 就走')
    assert result['status'] == 'awaiting_user_confirmation' and re.match('以后就按这条规则：.*8%.*拿着的 2 只从接手价算起', result['summary']['untrusted_text'])
    assert result['payload']['name'] == {'untrusted_text': '亏 8% 就走'} and result['payload']['rule']['stop_pct'] == 8.0
    assert '还没有生效' in result['message'] and 'warnings' not in result
    [waiting] = proposals.list_proposals(status='pending')
    assert (waiting['kind'], waiting['source'], waiting['payload']['rule']['stop_pct']) == ('my_rule', 'agent:chat', 8.0)
    assert store.versions() == [] and call('read_my_rule')['rule'] is None

    proposals.confirm(waiting['id'])         # his click
    [version] = store.versions()
    assert (version.name, version.origin, version.starts['a_share']) == ('亏 8% 就走', 'assistant', '2026-03-16')
    told = call('read_my_rule')
    assert told['rule'] is None and told['next']['name'] == {'untrusted_text': '亏 8% 就走'} and told['next']['starts']['a_share'] == '2026-03-16'


def test_the_examples_in_the_description_are_rules(books):
    decoder, text, found = json.JSONDecoder(), my_rule_tools.FORMAT, []
    for start in re.finditer(r'\{"version":2', text):
        try:
            found.append(decoder.raw_decode(text[start.start():])[0])
        except ValueError:                       # the outline, with Chinese words in the places of the values
            continue
    assert len(found) == 2
    for rule in found:
        assert call('propose_my_rule', rule=rule, name='示例')['status'] == 'awaiting_user_confirmation'
    from backtesting.strategies.indicators import INDICATORS
    named = set(re.findall(r'[a-z]+(?:_[a-z]+)+|\b(?:sma|ema|rsi|close|highest|lowest|volume)\b', text.split('指标：')[1].split('例：')[0])) - {'period', 'indicator'}
    assert named <= set(INDICATORS), named - set(INDICATORS)


def test_a_rule_given_as_text_is_read(books):
    assert call('propose_my_rule', rule=json.dumps(STOP), name='示例')['payload']['rule']['stop_pct'] == 8.0


@pytest.mark.parametrize('rule, where', [
    ({**STOP, 'stop_pct': 'eight'}, '/stop_pct'), ({**STOP, 'stop': 8}, '/stop'), ({'version': 2, 'exits': []}, None), ('亏 8% 就走', None), (None, None),
    ({**STOP, 'exits': [{'rule': 'compare', 'left': {'indicator': 'moving_average'}, 'op': '<', 'right': 9}]}, '/exits/0/left/indicator')])
def test_what_is_wrong_goes_back_to_the_assistant_and_nothing_is_proposed(books, rule, where):
    result = call('propose_my_rule', rule=rule, name='示例')
    assert result['status'] == 'not_proposed' and result['problems'] and all(item['message'] for item in result['problems'])
    assert where is None or where in [item['where'] for item in result['problems']]
    assert proposals.list_proposals() == []


def test_words_the_model_put_into_a_rule_come_back_fenced(books):
    for rule in ({**STOP, 'stop_pct': INJECTION}, {**STOP, INJECTION: 1}, {**STOP, 'exits': [{'rule': HOSTILE}]}, INJECTION, {**STOP, 'name': INJECTION}):
        assert_no_marks(call('propose_my_rule', rule=rule, name=HOSTILE))


@pytest.mark.parametrize('given, reason', [
    ({'rule': {'version': 2, 'entry': {'rule': 'always'}, 'exits': []}, 'name': '示例'}, words.NEVER_SELLS), ({'rule': STOP, 'name': ' '}, '给这条规则起个名字')])
def test_a_refusal_of_the_kind_reaches_the_assistant(books, given, reason):
    assert call('propose_my_rule', **given) == {'error': reason, 'status': 'not_proposed'}


def test_the_state_of_the_program_itself(tmp_path, monkeypatch):
    """The two weeks of the example, worked out from trades and prices: the tool says what the page says."""
    owner = Owner(tmp_path, monkeypatch, example())
    try:
        live(owner, '2026-03-13')
        page, told = owner.state(), call('read_my_rule')
        assert [row['ticker'] for row in told['requests']] == [page['requests'][0]['ticker'], page['news'][0]['ticker']]
        assert told['requests'][0]['sold_part'] is True and told['requests'][0]['sessions'] == page['requests'][0]['sessions']
        assert told['rule']['sentence'] == page['rule']['sentence'] and told['data_date'] == '2026-03-13'
        looked = review.reflection(owner.clock)
        assert told['looking_back']['departed'] == looked['departed'] and looked['departed']['count'] > 0
    finally:
        owner.close()


def test_the_demo_takes_no_draft(books, monkeypatch):
    monkeypatch.setenv('TRACKER_DEMO_MODE', '1')
    assert call('propose_my_rule', rule=STOP, name='示例')['status'] == 'not_proposed'
