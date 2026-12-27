"""core.facts.reports: the figures of the table, last year's value beside them, and the announcement a figure belongs to. No network."""
from decimal import Decimal

import httpx
import pytest

from core.facts import reports, web
from core.facts.model import Notice
from core.provider_errors import ERR_PARSE
from tests.facts.scripted import TABLES, Source

KEY = 'SHA:600036'
FULL = {'fy': '001001001001001', 'h1': '001001001002001', 'q1': '001001001003001', 'q3': '001001001004001'}


def row(period, noticed, touched=None, revenue='100', growth='17.2', profit='10', profit_growth='6.3', code='600036'):
    say = '"{}": {}'.format
    return '{' + ', '.join([say('SECURITY_CODE', f'"{code}"'), say('REPORTDATE', f'"{period} 00:00:00"'),
                            say('NOTICE_DATE', f'"{noticed} 00:00:00"'), say('UPDATE_DATE', f'"{touched or noticed} 00:00:00"'),
                            say('EITIME', '"2031-01-01 00:00:00"'), say('TOTAL_OPERATE_INCOME', revenue), say('YSTZ', growth),
                            say('PARENT_NETPROFIT', profit), say('SJLTZ', profit_growth)]) + '}'


def fetched(monkeypatch, *rows):
    source = Source(monkeypatch, lambda host, params: httpx.Response(200, content='{"result": {"data": [%s]}}' % ', '.join(rows)))
    with source.run():
        return source, reports.fetch(KEY)


def notice(number, report, at, formal, title='示例:2026年半年度报告', kind='R', level=1):
    return Notice(KEY, 'eastmoney.ann', f'AN{number:010d}', title, (FULL.get(report, report),), None, at and at + '+08:00',
                  at[:10] if at else formal, formal, kind, level)


def test_a_figure_is_what_the_table_says_and_last_years_value_comes_from_the_row_a_year_before(monkeypatch):
    source, found = fetched(monkeypatch, row('2026-06-30', '2026-08-29', revenue='178181000000', growth='4.8314692679'),
                            row('2025-06-30', '2025-08-30', '2026-08-29', revenue='169969000000.55'))
    assert [(f.metric, f.period_end, f.grade) for f in found] == [
        ('revenue', '2025-06-30', 'later'), ('profit', '2025-06-30', 'later'),
        ('revenue', '2026-06-30', 'untouched'), ('profit', '2026-06-30', 'untouched')]
    old, new = found[0], found[2]
    assert (new.value, new.last_year, new.growth) == ('178181000000', '169969000000.55', '4.8314692679')
    assert (new.period_start, new.unit, new.touched_on, new.source) == ('2026-01-01', 'CNY', '2026-08-29', 'eastmoney.cpd')
    assert old.last_year is None and old.touched_on == '2026-08-29'
    assert all((f.published_at, f.source_id) == (None, None) for f in found), 'its own EITIME is not the publication'
    [(host, params, _, _)] = source.seen
    assert host == TABLES and params['reportName'] == 'RPT_LICO_FN_CPD' and params['filter'] == '(SECURITY_CODE="600036")'
    assert 'EITIME' not in params['columns'] and 'NAME' not in params['columns']


def test_numbers_that_are_missing(monkeypatch):
    _, found = fetched(monkeypatch, row('2026-03-31', '2026-04-29', revenue='null', growth='null', profit='-5', profit_growth='null'))
    [only] = found
    assert (only.metric, only.value, only.growth, only.last_year) == ('profit', '-5', None, None)
    assert fetched(monkeypatch)[1] == []


def test_four_years_are_kept_and_the_oldest_of_them_have_last_years_value_too(monkeypatch):
    ends = ('03-31', '06-30', '09-30', '12-31')
    rows = [row(f'{year}-{end}', f'{year + 1}-05-01', revenue=str(year)) for year in range(2026, 2021, -1) for end in reversed(ends)]
    source, found = fetched(monkeypatch, *rows)
    assert source.asked()[0]['pageSize'] == '20' and len(found) == 32
    assert [f.last_year for f in found if f.metric == 'revenue' and f.period_end.startswith('2023')] == ['2022'] * 4


@pytest.mark.parametrize('damaged', [
    row('2026-06-29', '2026-08-29'), row('2026-06-30', '2026-08-29', revenue='"many"'), row('2026-06-30', '2026-08-29', growth='true'),
    row('2026-06-30', '2026-08-29', code='601166'), row('2026-06-30', '2026-08-29').replace('"2026-08-29 00:00:00"', 'null')])
def test_a_table_that_cannot_be_read_is_refused(monkeypatch, damaged):
    with pytest.raises(web.Refused) as caught:
        fetched(monkeypatch, damaged)
    assert caught.value.kind == ERR_PARSE


def test_time_and_link_come_from_the_report_whose_formal_day_is_the_rows(monkeypatch):
    _, found = fetched(monkeypatch, row('2026-06-30', '2026-08-29'))
    joined = reports.match(found, [
        notice(3, 'h1', '2026-08-28T21:00:00', '2026-08-29'), notice(2, 'h1', '2026-08-28T18:27:36', '2026-08-29'),
        notice(1, 'h1', '2026-08-27T18:00:00', '2026-08-28')])
    assert {(f.source_id, f.published_at, f.published_on) for f in joined} == {
        ('AN0000000002', '2026-08-28T18:27:36+08:00', '2026-08-28')}, 'the earliest of that formal day'
    assert [f.touched_on for f in joined] == ['2026-08-29'] * 2 and [f.grade for f in joined] == ['untouched'] * 2


def test_two_reports_of_one_evening_are_not_mixed_up(monkeypatch):
    _, found = fetched(monkeypatch, row('2026-03-31', '2026-04-29'), row('2025-12-31', '2026-04-29'))
    joined = reports.match(found, [notice(1, 'q1', '2026-04-28T18:00:00', '2026-04-29'), notice(2, 'fy', '2026-04-28T18:05:00', '2026-04-29')])
    assert {(f.period_end, f.source_id) for f in joined} == {('2026-03-31', 'AN0000000001'), ('2025-12-31', 'AN0000000002')}


@pytest.mark.parametrize('others', [
    [], [notice(1, 'h1', '2026-08-28T18:00:00', '2026-08-30')], [notice(1, 'q1', '2026-08-28T18:00:00', '2026-08-29')],
    [notice(1, 'h1', '2026-08-28T18:00:00', '2026-08-29', '港股公告:2026年半年度报告', level=2)],
    [notice(1, 'h1', '2026-08-28T18:00:00', '2026-08-29', '示例:关于2026年半年度报告的说明', 'N', 0)],
    [notice(1, '001001001002002', '2026-08-28T18:00:00', '2026-08-29')]])
def test_without_its_report_only_the_day_is_known_and_there_is_no_link(monkeypatch, others):
    _, found = fetched(monkeypatch, row('2026-06-30', '2026-08-29'))
    assert reports.match(found, others) == found
    assert {(f.published_at, f.published_on, f.source_id) for f in found} == {(None, '2026-08-29', None)}
