"""What the chat providers send to each service, by model: the parameters newer models refuse are left out."""
import pytest

from core import llm_setup
from core.llm.base import THINKING_HEADROOM, LLMConfig
from providers.llm.claude import ClaudeProvider, fixed_sampling
from providers.llm.openai import OpenAIProvider

TOOLS = [{'name': 'look', 'description': 'd', 'input_schema': {'type': 'object', 'properties': {}}}]
ASK = [{'role': 'user', 'content': 'x'}]


def openai(model, url, **kwargs):
    config = LLMConfig(api_key='fixture', model=model, base_url=url, max_tokens=4096, temperature=0.7)
    return OpenAIProvider(config)._payload(ASK, kwargs)


def claude(model, temperature=0.7, **kwargs):
    return ClaudeProvider(LLMConfig(api_key='fixture', model=model, max_tokens=4096, temperature=temperature))._limits(kwargs)


@pytest.mark.parametrize('model, fixed', [
    ('claude-opus-5-6', True), ('claude-sonnet-5', True), ('claude-haiku-5-5', True), ('claude-fable-5-2', True),
    ('claude-opus-4-7', True), ('anthropic.claude-opus-5-5', True), ('claude-opus-4-6', False),
    ('anthropic/claude-opus-4.7', True), ('anthropic/claude-opus-4.6', False),
    ('claude-opus-4-5-20251101', False), ('claude-sonnet-4-20250514', False), ('claude-3-7-sonnet-20250219', False),
    ('some-other-model', False), ('', False)])
def test_claude_models_that_take_no_temperature(model, fixed):
    assert fixed_sampling(model) is fixed


def test_a_new_claude_gets_room_to_think_and_no_temperature():
    assert claude('claude-opus-5-6', temperature=0.2, max_tokens=6000) == {
        'model': 'claude-opus-5-6', 'max_tokens': 6000 + THINKING_HEADROOM}
    assert claude('claude-opus-4-6', temperature=0.2) == {'model': 'claude-opus-4-6', 'max_tokens': 4096, 'temperature': 0.2}
    assert 'temperature' not in claude('claude-opus-4-6', temperature=0.0)


def test_openai_reasoning_models_take_tools_without_reasoning():
    sent = openai('gpt-6-luna', 'https://api.openai.com/v1', tools=TOOLS)
    assert sent['reasoning_effort'] == 'none' and sent['max_completion_tokens'] == 4096
    assert not {'max_tokens', 'temperature', 'thinking'} & sent.keys()
    plain = openai('gpt-6.2-sol', 'https://api.openai.com/v1', temperature=0.2, max_tokens=6000)
    assert plain['max_completion_tokens'] == 6000 + THINKING_HEADROOM and 'reasoning_effort' not in plain
    assert 'reasoning_effort' not in openai('o3', 'https://api.openai.com/v1', tools=TOOLS)


def test_deepseek_answers_without_thinking():
    sent = openai('deepseek-flash', 'https://api.deepseek.com/v1', tools=TOOLS)
    assert sent['thinking'] == {'type': 'disabled'} and sent['max_tokens'] == 4096


@pytest.mark.parametrize('model, url', [
    ('gpt-4.1', 'https://api.openai.com/v1'), ('gpt-6-luna', 'http://127.0.0.1:11434/v1'),
    ('deepseek-flash', 'https://api.example.com/v1')])
def test_any_other_model_or_address_gets_the_plain_request(model, url):
    sent = openai(model, url, tools=TOOLS)
    assert sent['max_tokens'] == 4096 and sent['temperature'] == 0.7
    assert not {'thinking', 'reasoning_effort', 'max_completion_tokens'} & sent.keys()


def test_no_preset_names_a_retired_model():
    retired = {'deepseek-chat', 'deepseek-reasoner', 'gpt-4o', 'gpt-4o-mini', 'claude-sonnet-4-20250514'}
    assert not retired & {model['id'] for preset in llm_setup.PRESETS for model in preset['models']}


def test_messages_reasoning_uses_explicit_budget_only_when_requested():
    assert claude('compatible-model', reasoning_effort='max', max_tokens=65536) == {
        'model': 'compatible-model', 'max_tokens': 65536,
        'thinking': {'type': 'enabled'}, 'output_config': {'effort': 'max'}}
    assert 'max_tokens' not in claude('compatible-model', reasoning_effort='high', max_tokens=None)
    assert 'thinking' not in claude('compatible-model')
