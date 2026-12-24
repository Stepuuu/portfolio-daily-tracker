"""The assistant for an English page: it is told to answer in English, its figures are checked as strictly as in Chinese,
and what the code adds to an answer is English. For a Chinese page nothing of this is said. Offline, fictional data."""
import asyncio
import json
from types import SimpleNamespace

import pytest

from agents.trader import prompts
from core.agent_tools.grounding import footnote, ungrounded_numbers
from core.memory.extractor import LLMMemoryExtractor, MemoryExtractor
from core.texts import Msg, current
from tests.test_agent_grounding_wiring import FOOTNOTE_START, desk, run_chat, service_with  # noqa: F401
from tests.test_trader_multiround import answer


@pytest.fixture
def in_english():
    token = current.set('en')
    yield
    current.reset(token)


HOLDING = {'positions': [{'ticker': 'SHA:600001', 'name': 'Sample Co', 'quantity': '1300', 'price': '117.50',
                          'prev_close': '116.80', 'cost_price': '100', 'market_value_cny': '1234567.89',
                          'weight_pct': '13.32'}]}


@pytest.mark.parametrize('text', [
    'You hold 1,300 shares of Sample Co.', 'You own 13 lots.', 'The position is 1,300 shares, worth CNY 1,234,567.89.',
    'It trades at $117.50, up 0.6 percent.', 'Price: USD 117.50, previous close 116.80.', 'Worth about 1.2M yuan.',
    'Its value is CNY 1.23 million, 13.32% of the total.', 'Its weight is 13.32 per cent.', 'That is ¥1,235K.',
    '1,300 shares were bought at 100 dollars.', 'The gain is 17.5%, or $17.50 a share.',
])
def test_figures_of_the_data_are_found_in_english_sentences(text):
    assert ungrounded_numbers(text, [HOLDING]) == []


@pytest.mark.parametrize('text, missing', [
    ('You hold 1,400 shares of Sample Co.', ['1,400 shares']),
    ('1,400 shares were sold.', ['1,400 shares']),
    ('Adding 250 more shares would double it.', ['250 more shares']),
    ('It trades at $118.50.', ['118.50']),
    ('The fee is CNY 25.', ['25']),
    ('The fee is 25 yuan.', ['25 yuan']),
    ('Up 5 percent, or 2 percentage points.', ['5 percent', '2 percentage points']),
    ('Worth 1.4M, once 3.5 billion.', ['1.4M', '3.5 billion']),
    ('Turnover was $850K.', ['850K']),
    ('Turnover was $5M.', ['5M']),
    ('The price is $0.00.', ['0.00']),
    ('It closed at CNY 0.', ['0']),
    ('In March 12.75% of it was lost.', ['12.75%']),
])
def test_figures_that_are_in_no_data_are_listed(text, missing):
    assert ungrounded_numbers(text, [HOLDING]) == missing


@pytest.mark.parametrize('text', [
    'On Nov 17, 2026 and 17 November 2026, at 10:32.', 'Since March 2026.', 'A-shares trade in lots of 100 shares.',
    'Dividends are paid per 10 shares.', 'A board lot is 100 shares.', 'Look at the 3M and 6M charts and the 20-day average.',
    'It has been 1.5 years, or 2.5 months more than planned.', 'There are 3 alerts and 2 plans.', 'See rule #12 and No. 3.',
    'It rose on 5 of the last 20 trading days.', 'One lot is 100 shares.',
])
def test_dates_counts_periods_and_lot_sizes_are_not_figures(text):
    assert ungrounded_numbers(text, [HOLDING]) == []


def test_an_english_count_or_date_in_the_data_proves_no_amount():
    said = 'I have 3 alerts, 1.5 years of history, bought on Nov 17 and hold 40 shares at $12.50.'
    assert ungrounded_numbers('Loss 17%, price $1.50, 3%.', [], user_text=said) == ['17%', '1.50', '3%']
    assert ungrounded_numbers('You hold 40 shares at 12.50 dollars.', [], user_text=said) == []


def test_the_footnote_speaks_the_language_of_the_page(in_english):
    note = footnote([f'{n}.5%' for n in range(10)], image=True)
    assert type(note) is str and note.startswith('These figures are not in the data of this turn, so check them: 0.5%, 1.5%')
    assert ' and others, 10 in all\nThis turn has pictures' in note
    token = current.set('zh')
    try:
        assert footnote(['1.5%', '2 股']) == '以下数字未在本轮数据中找到，请核对：1.5%、2 股'
        assert isinstance(footnote(['1.5%']), Msg)
    finally:
        current.reset(token)


def test_the_prompt_asks_for_english_only_for_an_english_page():
    chinese = prompts.build_system_prompt('现价 12 元')
    token = current.set('en')
    try:
        english = prompts.build_system_prompt('现价 12 元')
    finally:
        current.reset(token)
    assert english == chinese + prompts.ENGLISH_ANSWERS
    assert '英文' not in chinese


@pytest.mark.parametrize('stream', [True, False])
def test_a_whole_turn_in_english(desk, in_english, stream):  # noqa: F811
    service, provider = service_with([answer('Sample is at CNY 12.00, and will reach CNY 99.90.')])
    text = ''.join(run_chat(service, 'How is it?', stream))
    assert text.endswith('\n\nThese figures are not in the data of this turn, so check them: 99.90')
    system = provider.calls[0]['messages'][0]['content'] if isinstance(provider.calls[0], dict) else provider.calls[0][0]['content']
    assert '用英文回答' in system and '现价' in system, 'the data for the model stay as they are'
    assert service.agent.conversation.messages[-1].content == text


def test_a_failed_call_is_told_in_english_with_the_same_status(monkeypatch):
    import httpx
    from fastapi.testclient import TestClient
    from backend import main
    from providers.llm.error_utils import format_httpx_error

    class Service:
        async def chat(self, message, stream=True):
            response = httpx.Response(429, request=httpx.Request('POST', 'https://model.example'))
            raise RuntimeError(format_httpx_error('OpenAI', httpx.HTTPStatusError('x', request=response.request, response=response)))
            yield ''
    monkeypatch.setattr(main, 'get_agent_service', lambda: Service())
    client = TestClient(main.app, base_url='http://localhost', raise_server_exceptions=False)
    body = {'message': 'x', 'stream': False}
    chinese = client.post('/api/chat/message', json=body)
    english = client.post('/api/chat/message', json=body, headers={'X-Tracker-Language': 'en'})
    assert (chinese.status_code, english.status_code) == (429, 429)
    assert chinese.json() == {'detail': 'OpenAI 触发限流 (429)。请稍后重试'}
    assert english.json()['detail'] == 'OpenAI limits the number of requests (429). Try again later'


def test_the_fixed_memory_rules_read_chinese_only():
    rules = MemoryExtractor()
    assert rules.extract_from_user_message('Ask the AI about my holdings') == []
    assert [(m.key, m.value) for m in rules.extract_from_user_message('我喜欢AI板块')] == [('preferred_sector', 'AI')]


def test_the_extraction_asks_for_english_texts_only_for_an_english_page():
    asked = []

    class Model:
        async def chat(self, messages):
            asked.append(messages[0]['content'])
            return SimpleNamespace(content=json.dumps({'memory_updates': []}))
    extractor = LLMMemoryExtractor(Model())
    asyncio.run(extractor.extract('a', 'b'))
    token = current.set('en')
    try:
        asyncio.run(extractor.extract('a', 'b'))
    finally:
        current.reset(token)
    assert asked[1] == asked[0] + extractor.ENGLISH_TEXTS
    assert '科技、新能源' in extractor.ENGLISH_TEXTS
