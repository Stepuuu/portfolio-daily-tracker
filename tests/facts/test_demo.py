"""The announcements of the demo: every kind of row, invented, each of a day before the demo was made, in the demo's own language."""
import re
import sqlite3
from datetime import date

import pytest

import create_demo as small
import create_large_demo as large
from core import demo_seed
from core.facts import demo as facts_demo
from core.facts import store, titles
from core.market.instruments import parse
from core.routines import briefs
from tests.brief_support import Context, shanghai, walk
from tests.facts.test_brief import CHINESE, NEVER, lines

TODAY = date(2026, 11, 17)                  # a Tuesday: the brief is that of Monday, the evening look that of Sunday
DAY = '2026-11-16'
#: Days on which the demo could be made: after a weekend, after a holiday in New York, in January, after Spring Festival.
OTHER_DAYS = [date(2026, 11, 18), date(2026, 11, 27), date(2027, 1, 5), date(2027, 2, 16), date(2027, 7, 6)]


def events_of(directory, monkeypatch, day=DAY):
    monkeypatch.setenv('PORTFOLIO_DIR', str(directory))
    brief = briefs.load(briefs.PREMARKET, day)
    return brief, next(part for part in brief['sections'] if part['id'] == 'company_events')


def test_the_small_demo_shows_a_company_with_results_and_the_other_titles(tmp_path, monkeypatch):
    small.create_demo(tmp_path / 'demo', ledger=True, today=TODAY)
    brief, part = events_of(tmp_path / 'demo', monkeypatch)
    assert lines(part) == [
        '示例研究标的　2 件',
        '11-13 16:42（纽约）　定期报告（10-Q）　Quarterly report [Sections 13 or 15(d)]',
        '11-13 07:12（纽约）　业绩公布（8-K 2.02）　Current report, items 2.02 and 9.01',
        '其余 1 只（11 月 13 日 15:00 到今天 8:15）　有公告，但程序看标题没有判断为重要：示例宽基 2 条（可能判断错，点开看标题）。',
        '示例宽基 11-13 17:32　其他　关于新增流动性服务商的公告',
        '示例宽基 11-13 17:31　其他　关于调整申购赎回清单的公告',
        '业绩日　美股哪天公布业绩，程序目前查不到。']
    assert [part['id'] for part in brief['sections']][3:5] == ['company_events', 'news']
    counts = walk(brief, Context(directory=tmp_path / 'demo', trading_date=DAY, now=shanghai('2026-11-16 08:45')))
    assert counts['company_notice_count'] == counts['quiet_company_count'] == counts['results_unknown_count'] == 1


@pytest.mark.parametrize('today', OTHER_DAYS)
def test_it_shows_the_same_on_whatever_day_it_is_made(today, tmp_path, monkeypatch):
    small.create_demo(tmp_path / 'demo', ledger=True, today=today)
    day = demo_seed.history_days(today)[1]
    _, part = events_of(tmp_path / 'demo', monkeypatch, day.isoformat())
    assert [(fact['metric'], fact['value'], len(fact.get('items', ()))) for fact in part['facts']] == [
        ('company_notice_count', 2, 2), ('quiet_company_count', 1, 2), ('results_unknown_count', 1, 0)]
    with sqlite3.connect(tmp_path / 'demo' / 'desk.sqlite3') as db:
        latest = db.execute('SELECT MAX(published_at), MAX(published_on) FROM facts_events').fetchone()
    assert latest[0] < f'{day}T08:15' and latest[1] <= day.isoformat()


@pytest.fixture
def tour(tmp_path, monkeypatch):
    """The large demo (``make tour``)."""
    def make(language='zh'):
        large.create_large_demo(tmp_path / language, TODAY, language)
        return events_of(tmp_path / language, monkeypatch)
    return make


def test_the_large_demo_shows_every_kind_of_row(tour):
    brief, part = tour()
    said = {fact['label']: fact for fact in part['facts']}
    text = '\n'.join(lines(part))
    assert said['示例霁川精密装备制造']['text'] == '2 件' and '11-13 18:04　增减持　关于持股5%以上股东减持股份计划的公告' in text
    assert '快公布业绩　1 只\n示例南汀互动娱乐-W　11 月 25 日（公司已公告董事会日期）\n美股哪天公布业绩，程序目前查不到。' in text
    assert said['另有其他公告']['text'].startswith('示例霁川精密装备制造 1 条') and said['另有其他公告']['fold']
    rest = next(fact for fact in part['facts'] if fact['metric'] == 'quiet_company_count')
    assert rest['fold'] and '示例远泊港口物流集团 2 条（可能判断错，点开看标题）。另外 ' in rest['text']
    silent = [fact for fact in part['facts'] if fact['value'] is None]
    assert [fact['text'] for fact in silent] == ['11 月 15 日 21:40 以后没有取到公告：数据源连接失败', '11 月 15 日 21:40 以后没有取到预约的业绩日：数据源连接失败']
    assert not NEVER.search(text) and brief['trading_date'] == DAY


def test_the_english_demo_has_no_chinese_title(tour, tmp_path, monkeypatch):
    small.create_demo(tmp_path / 'demo', ledger=True, today=TODAY, language='en')
    _, part = tour('en')
    for directory in (tmp_path / 'en', tmp_path / 'demo'):
        with sqlite3.connect(directory / 'desk.sqlite3') as db:
            titles = [row[0] for row in db.execute('SELECT title FROM facts_events')]
        assert titles and not [title for title in titles if CHINESE.search(title)]
    assert any('A major sales contract was signed' in line for line in lines(part))


def test_no_row_leads_out_of_the_demo_and_nothing_real_is_named(tour):
    _, part = tour()
    assert not any('url' in item for fact in part['facts'] for item in fact.get('items') or [])
    names = re.compile('|'.join(name for name in ('有限公司', '证券', '银行', 'Inc', 'Corp')))
    assert not [paper for rows in facts_demo.PAPERS.values() for paper in rows if names.search(paper.title + paper.english)]


def test_the_kinds_are_those_the_program_gives_these_titles():
    for ticker, papers in facts_demo.PAPERS.items():
        for paper in papers:
            assert titles.classify(paper.title, paper.codes, parse(ticker).market, paper.form) == (paper.kind, paper.level), paper


def test_the_demo_is_made_anew_as_it_was(tmp_path):
    """A refresh compares the store with one it makes again: a row of its own must not look like something a person added."""
    demo = tmp_path / 'demo'
    assert small.refresh_demo(demo, ledger=True, today=TODAY) == 'created'
    assert small.foreign_content(demo) is None
    with sqlite3.connect(demo / 'desk.sqlite3') as db:
        assert db.execute("SELECT COUNT(*) FROM facts_events WHERE published_on >= '2026-11-10'").fetchone() == (4,)
    assert store.SCHEMA == 'facts'
