"""The standing rule in the demo (core/my_rule/demo.py): on whatever day it is made, the page shows one open request with the answer to it, and
one sale that came before the rule asked with another. It is written without the calculation; here the calculation reads it."""
import json
import os
import re
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / 'engine' / 'scripts'))
from create_demo import create_demo                                 # noqa: E402
from create_large_demo import create_large_demo                     # noqa: E402

from backtesting.strategies.spec import normalize_spec              # noqa: E402
from core import notify                                             # noqa: E402
from core.demo_seed import history_days                             # noqa: E402
from core.demo_words import words                               # noqa: E402
from core.market.calendar import SHANGHAI, SessionClock             # noqa: E402
from core.market.runtime import set_market_runtime                  # noqa: E402
from core.market.sources_fake import FILE_NAME, FakeQuoteSource     # noqa: E402
from core.my_rule import demo, look, service, store                 # noqa: E402
from core.my_rule import evening as run                             # noqa: E402
from core.routines import briefs                                    # noqa: E402
from core.rule_check import service as check                        # noqa: E402
from core.texts import english                                      # noqa: E402

DAYS = [date(2026, 1, 12) + timedelta(days=85 * number) for number in range(8)]      # nearly two years, every weekday


@pytest.fixture
def make(tmp_path, monkeypatch):
    def made(today, language='zh', at='08:00'):
        folder = tmp_path / f'{today}-{language}'
        if not folder.exists():
            monkeypatch.delenv('TRACKER_DEMO_MODE', raising=False)
            create_demo(folder, ledger=True, today=today, language=language)
        monkeypatch.setenv('PORTFOLIO_DIR', str(folder))
        monkeypatch.setenv('TRACKER_DEMO_MODE', '1')
        script = json.loads((folder / FILE_NAME).read_text('utf8'))
        (folder / FILE_NAME).write_text(json.dumps({**script, 'now': f'{today}T{at}:00+08:00'}, ensure_ascii=False), encoding='utf8')
        check.forget()
        return service.state(SessionClock(FakeQuoteSource(folder).now))
    yield made
    check.forget()


@pytest.mark.parametrize('today', DAYS, ids=str)
def test_one_open_request_with_its_answer_on_whatever_day_it_is_made(make, today):
    day = history_days(today)
    for at in ('08:00', '12:00', '18:00'):
        state = make(today, at=at)
        [request], [sale] = state['requests'], state['news']
        assert (request['ticker'], request['shares'], request['reason'], request['decided']) == (demo.KEPT, '1000', 'max_hold', day[3].isoformat())
        assert request['day'] == day[2].isoformat() and request['in_time'] and [answer['code'] for answer in request['answers']] == ['fear']
        assert (sale['ticker'], sale['code'], [answer['code'] for answer in sale['answers']]) == (demo.SOLD, 'early', ['on_purpose'])
        assert state['quiet'] == state['unwatched'] == state['notes'] == [] and state['update'] is None and state['checked_at'] is None
        assert state['holdings'] == {'under': 1, 'left_out': 1} and state['rule']['starts']['a_share'] == day[12].isoformat()


def test_what_it_writes_is_what_the_program_would_write(make):
    make(date(2026, 11, 17))
    [version], answers = store.versions(), store.answers()
    assert version.rule == normalize_spec(demo.RULE) == demo.RULE
    assert demo._subject('ask', '长期账户', demo.KEPT, '2026-11-12') == look.subject('ask', '长期账户', demo.KEPT, '2026-11-12')
    assert len(answers) == 2 and store.told() == {}
    [moment] = [answer.said_at for given in answers.values() for answer in given if answer.kind == 'ask']
    assert moment == '2026-11-16T21:10:00+08:00' and version.confirmed_at < moment


def test_it_is_in_the_language_of_the_demo(make):
    state = make(date(2026, 11, 17), language='en')
    assert state['rule']['name'] == 'Hold 10 days at most, out at a loss of 12%' and len(state['requests'][0]['answers']) == 1
    assert state['rule']['left_out']['accounts'] == [words('en')('研究账户')] != ['研究账户']
    assert make(date(2026, 11, 17))['rule']['name'] == '最多拿 10 天，亏 12% 就走'


@pytest.fixture(params=['demo', 'tour'])
def either(request, tmp_path, monkeypatch):
    """The small demo or the large one, made for a day, and opened on it."""
    def made(today, language='zh'):
        folder = tmp_path / f'{request.param}-{today}-{language}'
        monkeypatch.delenv('TRACKER_DEMO_MODE', raising=False)
        create_demo(folder, ledger=True, today=today, language=language) if request.param == 'demo' else create_large_demo(folder, today=today, language=language)
        monkeypatch.setenv('PORTFOLIO_DIR', str(folder))
        monkeypatch.setenv('TRACKER_DEMO_MODE', '1')
        script = json.loads((folder / FILE_NAME).read_text('utf8'))
        (folder / FILE_NAME).write_text(json.dumps({**script, 'now': f'{today}T12:00:00+08:00'}, ensure_ascii=False), encoding='utf8')
        check.forget()
        set_market_runtime(None)         # one of an earlier test has the real clock
        return request.param, SessionClock(FakeQuoteSource(folder).now)
    yield made
    check.forget()
    set_market_runtime(None)


@pytest.mark.parametrize('today', [*DAYS, date(2026, 12, 28), date(2027, 2, 16)], ids=str)      # also after Christmas, and after Spring Festival
def test_one_evening_has_one_notification_of_the_rule_and_of_a_company_s_news(either, today):
    """It names the stocks the calculation finds, and leads to the page on which the block and the announcement stand."""
    which, clock = either(today)
    state, day = service.state(clock), history_days(today)
    asked = {request['name'] for request in state['requests']}
    assert len(asked) == {'demo': 1, 'tour': 2}[which]
    if which == 'demo':
        assert {request['decided'] for request in state['requests']} == {day[3].isoformat()}
    else:                               # asked for weeks ago, and every evening since
        assert not any(request['new'] or request['in_time'] for request in state['requests']) and [request['ticker'] for request in state['quiet']] == [demo.TOUR_LEFT]
    assert state['unwatched'] == state['notes'] == [] and state['update'] is None and len(state['news']) == {'demo': 1, 'tour': 0}[which]
    entries = [item for item in notify.list_notifications(limit=200) if item['kind'] in ('facts', 'my_rule')]
    joined, rule = entries
    assert joined['read_at'] is None and rule['read_at'] is not None and joined['data']['replaces'] == [rule['seq']]
    news, line = joined['body'].split('\n')
    assert '公布。点开可看标题和原文。' in news and set(line.removeprefix('你的规则要求卖：').rstrip('。').split('、')) == asked and '规则' not in joined['title']
    evening = date.fromisoformat(joined['data']['trading_date'])
    assert day[2] <= evening < day[1] and [item['read_at'] is None for item in notify.find([f'brief:postmarket:{evening}'])] == ([False] if which == 'tour' else [])
    assert joined['data']['href'] == f'/review?date={day[1]}'
    brief = briefs.load(briefs.PREMARKET, day[1].isoformat())
    [events] = [part for part in brief['sections'] if part['id'] == 'company_events']
    assert joined['title'].split('：')[0] in {fact['label'] for fact in events['facts'] if fact['metric'] == 'company_notice_count'}
    assert briefs.day_view(None, clock)['latest_date'] == day[1].isoformat() and run.expected() == {'stocks': len(asked), 'trades': 0}


def test_in_the_english_demos_the_evening_is_english(either):
    either(date(2026, 11, 17), 'en')
    joined = next(item for item in notify.list_notifications(limit=200) if item['kind'] == 'facts')
    said = english(joined['title']) + english(joined['body'])
    assert 'Your rule asks for a sale: Sample' in said and not re.search('[　-〿一-鿿＀-￯]', said), said


def test_the_demo_is_made_without_the_packages_of_the_calculation(tmp_path):
    """``make demo`` runs the generator with the ``python3`` of the system."""
    script = ("import sys\nfor name in ('pandas', 'numpy', 'fastapi'): sys.modules[name] = None\n"
              f"sys.path.insert(0, {str(ROOT / 'engine' / 'scripts')!r})\nfrom datetime import date\nfrom create_demo import create_demo\n"
              f"create_demo({str(tmp_path / 'made')!r}, ledger=True, today=date(2026, 11, 17))\n"
              f"from create_large_demo import create_large_demo\ncreate_large_demo({str(tmp_path / 'tour')!r}, today=date(2026, 11, 17))\n")
    env = {name: value for name, value in os.environ.items() if name not in ('PORTFOLIO_DIR', 'TRACKER_DEMO_MODE')}
    done = subprocess.run([sys.executable, '-B', '-c', script], env=env, capture_output=True, text=True, cwd=tmp_path)
    assert done.returncode == 0, done.stderr
    assert (tmp_path / 'made' / 'desk.sqlite3').is_file() and not (tmp_path / 'made' / 'desk.sqlite3-wal').exists()
