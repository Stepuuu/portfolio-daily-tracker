"""设置 for an English page: what the backend stores stays Chinese, and what it says about it is translated.

The names the app ships in config.json, the assistant's lesson and profile proposals, and the refusals of the memory.
What a person or the assistant wrote (a name, a lesson, a note) is never translated, and neither is the memory as the
language model reads it.
"""
import json
import re

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from backend.api import memory as memory_api, settings as settings_api
from backend.language import HEADER, Answer, LanguageOfRequest
from config.settings import Config
from core import lessons, llm_setup, proposals
from core.memory import manager as memory_manager
from core.memory.extractor import MemoryExtractor
from core.memory.models import ExperienceLevel, TradingLesson, UserMemory
from core.texts import current, english

CHINESE = re.compile(r'[\u3000-\u303f\u3400-\u9fff\uff00-\uffef]')
ENGLISH = {HEADER: 'en'}


@pytest.fixture
def asked_in_english():
    token = current.set('en')
    yield
    current.reset(token)


def client(router, prefix):
    app = FastAPI(default_response_class=Answer)
    app.include_router(router, prefix=prefix)
    app.add_middleware(LanguageOfRequest)

    @app.exception_handler(settings_api.HTTPException)
    async def refused(request, exc):
        return Answer({'detail': exc.detail}, exc.status_code)
    return TestClient(app)


def named(groups):
    """Every name and description of the API groups and their models."""
    for group in groups:
        for entry in (group, *group.get('models', [])):
            yield from (entry[field] for field in ('name', 'description') if entry.get(field))


def test_the_names_the_app_ships_are_english_and_a_persons_own_stay(tmp_path, monkeypatch):
    monkeypatch.delenv('TRACKER_CONFIG_FILE', raising=False)
    config = Config(str(tmp_path / 'config.json'))
    config.set('api_groups.mine', {'name': '我的接口', 'description': '自己写的说明', 'base_url': 'http://localhost:1/v1',
                                   'models': [{'id': 'm1', 'name': '模型一', 'description': ''}]})
    monkeypatch.setattr(settings_api, 'get_config', lambda: config)
    api = client(settings_api.router, '/api/settings')
    stored = json.loads((tmp_path / 'config.json').read_text(encoding='utf-8'))['api_groups']
    chinese = api.get('/api/settings/config').json()['api_groups']
    assert list(named(chinese.values())) == list(named(stored.values())), 'in Chinese it is what is stored'
    shown = api.get('/api/settings/config', headers=ENGLISH).json()['api_groups']
    assert shown.pop('mine')['name'] == '我的接口'
    left = [text for text in named(shown.values()) if CHINESE.search(text)]
    assert not left, f'add to SHIPPED in backend/api/settings.py: {left}'
    assert [text for text in named(llm_setup.PRESETS) if CHINESE.search(settings_api.SHIPPED.get(text, text)) and text not in settings_api.SHIPPED] == []


def test_the_markets_of_the_calendar_are_named_in_the_language_of_the_page():
    api = client(settings_api.router, '/api/settings')
    names = lambda **headers: [entry['label'] for entry in api.get('/api/settings/calendar', headers=headers).json()['markets'].values()]  # noqa: E731
    assert names() == ['A 股', '港股', '美股']
    assert names(**ENGLISH) == ['A-shares', 'Hong Kong', 'US']


def test_a_lesson_proposal_keeps_the_persons_words_and_translates_the_rest():
    payload = {'description': '追高买入后回撤', 'lesson': '等回踩再买', 'type': 'failure', 'symbol': 'SHA:600519', 'date': '2026-11-16'}
    text = lessons.describe(payload)
    assert text == '记录一条失败教训（SHA:600519）：等回踩再买（事件：追高买入后回撤）。日期 2026-11-16。确认后写入助手的记忆，以后的对话会参考它。'
    assert english(text) == ('Record a lesson from a failure (SHA:600519): 等回踩再买 (what happened: 追高买入后回撤). Date 2026-11-16. '
                             "Once confirmed it is written to the assistant's memory, and later conversations take it into account.")
    plain = lessons.describe({**payload, 'lesson': payload['description'], 'symbol': None, 'type': 'insight'})
    assert plain == '记录一条交易心得：追高买入后回撤。日期 2026-11-16。确认后写入助手的记忆，以后的对话会参考它。'
    assert english(plain).startswith('Record a trading insight: 追高买入后回撤. Date')


def test_every_profile_proposal_has_its_english():
    choices = [(field, member.value) for field, (_, members, _) in lessons._CHOICES.items() for member in members]
    for field, value in choices + [('preferred_sector', sector) for sector in MemoryExtractor.SECTORS]:
        text = lessons.describe_profile(lessons.validate_profile({'field': field, 'value': value}))
        assert not CHINESE.search(english(text)), english(text)
    assert text == '把「游戏」加入助手记忆中你的偏好板块。确认后写入助手的记忆，以后的对话会参考它。'
    assert lessons.describe_profile({'field': 'risk_tolerance', 'value': 'moderate'}) == \
        '把助手记忆中你的风险偏好改为「稳健（平衡收益与风险）」。确认后写入助手的记忆，以后的对话会参考它。'


def test_a_proposal_is_stored_in_chinese_and_shown_in_the_language_of_the_page(tmp_path, monkeypatch, asked_in_english):
    monkeypatch.setenv('PORTFOLIO_DIR', str(tmp_path))
    monkeypatch.delenv('TRACKER_DEMO_MODE', raising=False)
    monkeypatch.setattr(lessons, '_provider', None)
    made = lessons.propose_profile('preferred_sector', '半导体')
    assert english(made['summary']).startswith('Add “Semiconductors” to your preferred sectors')
    current.set('zh')
    assert proposals.get(made['id'])['summary'] == '把「半导体」加入助手记忆中你的偏好板块。确认后写入助手的记忆，以后的对话会参考它。'
    with pytest.raises(proposals.ProposalError) as refused:
        proposals.confirm(made['id'])
    assert str(refused.value) == lessons.NOT_RUNNING and not CHINESE.search(english(str(refused.value)))


def test_the_memory_is_plain_chinese_for_the_language_model_and_in_the_file(tmp_path, monkeypatch, asked_in_english):
    monkeypatch.delenv('TRACKER_DEMO_MODE', raising=False)
    memory = UserMemory()
    memory.profile.notes, memory.profile.experience_level = '一句备注', ExperienceLevel.EXPERT
    memory.history.lessons = [TradingLesson('2026-11-16', '虚构', 'failure', None, '虚构')]
    text = memory.to_context_string()
    assert type(text) is str and '经验等级: 专家（>5年）；交易风格: 波段交易' in text
    file = tmp_path / 'memory.json'
    manager = memory_manager.MemoryManager(str(file))
    manager.add_lesson('虚构教训', 'insight', '虚构教训')
    assert json.loads(file.read_text(encoding='utf-8'))['history']['lessons'][0]['lesson'] == '虚构教训'


def test_a_refused_change_of_the_memory_says_why_in_the_language_of_the_page(tmp_path, monkeypatch):
    monkeypatch.delenv('TRACKER_DEMO_MODE', raising=False)

    class Service:
        memory_manager = memory_manager.MemoryManager(str(tmp_path / 'memory.json'))
    monkeypatch.setattr(memory_api, 'get_service', lambda: Service)
    api = client(memory_api.router, '/api/memory')
    gone = {'expect': {'date': '2026-11-16', 'description': 'x', 'type': 'insight', 'symbol': None, 'lesson': 'x'}}
    refuse = lambda headers: api.request('DELETE', '/api/memory/history/lesson/0', json=gone, headers=headers)  # noqa: E731
    assert (refuse({}).status_code, refuse({}).json()['detail']) == (409, memory_manager.LESSON_MOVED)
    assert refuse(ENGLISH).json()['detail'].startswith('This lesson is no longer in the same place')
    named_file = memory_manager.UNREADABLE_REFUSAL.format(name='memory.json')
    assert named_file.startswith('记忆文件 memory.json 无法读取') and english(named_file).startswith('The memory file memory.json cannot be read')
