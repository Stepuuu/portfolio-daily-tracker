"""买卖当时 in the demo: reports with figures, two of one evening, a loss, a fund, a US share with the question; and no page of a real company."""
import re
from datetime import date, datetime, timedelta

import pytest

import create_demo as small
import create_large_demo as large
from core import trade_review
from core.facts import demo_past, reports, store, timeline, titles
from core.facts.model import LATER, PROFIT, REVENUE
from core.market.calendar import SHANGHAI, SessionClock
from tests.facts.test_brief import CHINESE, NEVER
from tests.facts.test_timeline import must_hold

TODAY = date(2026, 12, 28)


@pytest.fixture(scope='module')
def demos(tmp_path_factory):
    folder = tmp_path_factory.mktemp('demos')
    small.create_demo(folder / 'small', ledger=True, today=TODAY)
    small.create_demo(folder / 'english', ledger=True, today=TODAY, language='en')
    large.create_large_demo(folder / 'large', TODAY)
    return folder


@pytest.fixture
def ask(demos, monkeypatch):
    monkeypatch.setenv('TRACKER_DEMO_MODE', '1')

    def answer(name, ticker, later=0):
        monkeypatch.setenv('PORTFOLIO_DIR', str(demos / name))
        moment = datetime(TODAY.year, TODAY.month, TODAY.day, 15, tzinfo=SHANGHAI) + timedelta(days=later)
        found = timeline.timeline(trade_review.load_records(moment.date().isoformat()), ticker, None, SessionClock(lambda: moment))
        must_hold(found)
        return found
    return answer


def test_a_mainland_company_with_two_reports_of_one_evening(ask):
    answer = ask('large', 'SHA:LX6102')
    first = answer['trades'][0]
    assert (first['company']['known'], first['company']['with'], first['estimated']) == ('f:2026-03-31', 'f:2025-12-31', True)
    assert answer['trades'][1]['company']['before'] == 'f:2026-06-30'
    figures = answer['lanes']['company']['figures']
    assert len(figures) == 13 and [figure[REVENUE]['grade'] != LATER for figure in figures] == [False] * 9 + [True] * 4
    assert answer['lanes']['company']['cover']['state'] == answer['lanes']['events']['cover']['state'] == 'ok'
    assert ask('large', 'SHA:LX6102', later=40)['lanes']['events']['cover']['state'] == 'ok', 'nobody looks again in the demo: it does not grow old'


def test_the_other_cases_of_the_page(ask):
    assert {figure[PROFIT]['words'] for figure in ask('large', 'SHA:LX6103')['lanes']['company']['figures'][-4:]} == {'turned_loss'}
    us = ask('large', 'NASDAQ:SAMPLHAL')
    assert us['us_days'] == {'波段账户': None} and {event['form'] for event in us['lanes']['events']['items']} >= {'8-K 2.02', '10-Q', '10-K'}
    holding = ask('large', 'HKG:HX0901')
    assert holding['lanes']['company']['cover']['reason'] == 'not_connected' and any(own['company']['report'] for own in holding['trades'])
    assert (ask('large', 'SHA:LX5101')['kind'], ask('small', 'SHA:DEMO')['kind']) == ('fund', 'maybe_fund')
    silent = ask('large', 'SHE:LX3003')['lanes']['events']['cover']
    assert (silent['state'], silent['reason'], silent['to']) == ('partly', 'gap', '2026-12-24')
    assert [own['company']['known'] for own in ask('small', 'SHE:DEMOZ')['trades']] == ['f:2026-09-30'] * 2


def test_titles_are_of_the_language_and_the_kind_the_program_gives_them(ask, demos, monkeypatch):
    for market, calendar in demo_past.CALENDAR.items():
        for said in calendar:
            title = said.title.format(year=2026, last=2025)
            assert titles.classify(title, said.codes, market, said.form or None) == (said.kind, said.level), title
            assert not NEVER.search(title) and not re.search('有限公司|Inc', title + said.english)
    for name, ticker in (('english', 'SHE:DEMOZ'), ('english', 'NASDAQ:DEMO')):
        ask(name, ticker)
        assert store.notices(ticker) and not [notice.title for notice in store.notices(ticker) if CHINESE.search(notice.title)]
    items = ask('small', 'NASDAQ:DEMO')['lanes']['events']['items'] + ask('small', 'SHE:DEMOZ')['lanes']['company']['figures']
    assert items and {item['url'] for item in items} == {None}, 'an invented announcement has no page at the source'


def test_the_growth_is_the_quotient_of_the_two_values(ask):
    ask('large', 'SHA:LX6101')
    rows = store.figures('SHA:LX6101')
    assert len(rows) == 26 and all(row.source_id for row in rows) and {reports.REPORT_OF_MONTH[row.period_end[5:7]] for row in rows} == {'q1', 'h1', 'q3', 'fy'}
    for row in rows:
        assert abs((float(row.value) / float(row.last_year) - 1) * 100 - float(row.growth)) < 0.01, row
