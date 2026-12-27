"""core.facts.days: booked, changed and published days, and the day in the text of a Hong Kong board meeting notice. No network."""
import json
from datetime import date
from pathlib import Path

import pytest

from core.facts import days, web
from core.provider_errors import ERR_PARSE
from tests.facts.scripted import TABLES, TEXTS, Source

NOTICES = json.loads((Path(__file__).parent / 'data' / 'board_notices.json').read_text('utf8'))


def row(period, *booked, published=None, code='600036'):
    columns = dict(zip(('FIRST_APPOINT_DATE', 'FIRST_CHANGE_DATE', 'SECOND_CHANGE_DATE', 'THIRD_CHANGE_DATE'), [*booked, None, None, None]))
    return {'SECURITY_CODE': code, 'REPORT_DATE': period + ' 00:00:00', 'ACTUAL_PUBLISH_DATE': published and published + ' 00:00:00',
            **{name: day and day + ' 00:00:00' for name, day in columns.items()}}


def booked(monkeypatch, rows, key='SHA:600036'):
    source = Source(monkeypatch, lambda host, params: {'result': {'data': rows}} if rows is not None
                    else {'result': None, 'code': 9201, 'success': False})
    with source.run():
        return source, days.booked(key)


def test_every_version_of_a_booked_day_in_the_order_it_was_booked(monkeypatch):
    source, found = booked(monkeypatch, [row('2026-12-31', '2027-03-27', '2027-04-15'),
                                         row('2026-09-30', '2026-10-31', published='2026-10-31')])
    assert [(d.period_end, d.day, d.sure, d.source_id) for d in found] == [
        ('2026-09-30', '2026-10-31', 'booked', ''), ('2026-09-30', '2026-10-31', 'published', ''),
        ('2026-12-31', '2027-03-27', 'booked', ''), ('2026-12-31', '2027-04-15', 'booked', 'change1')]
    assert {(d.key, d.source) for d in found} == {('SHA:600036', 'eastmoney.appoint')}
    [(host, params, _, _)] = source.seen
    assert host == TABLES and params['reportName'] == 'RPT_PUBLIC_BS_APPOIN' and params['filter'] == '(SECURITY_CODE="600036")'


def test_a_day_that_is_changed_back_stands_last_again(monkeypatch):
    _, found = booked(monkeypatch, [row('2026-12-31', '2027-03-27', '2027-04-15', '2027-03-27')])
    assert [(d.day, d.source_id) for d in found] == [('2027-03-27', ''), ('2027-04-15', 'change1'), ('2027-03-27', 'change2')]


def test_a_code_without_bookings_is_no_failure(monkeypatch):
    assert booked(monkeypatch, None)[1] == [] == booked(monkeypatch, [])[1]


@pytest.mark.parametrize('damage', [{'FIRST_APPOINT_DATE': 'soon'}, {'FIRST_APPOINT_DATE': 20270327}, {'REPORT_DATE': None},
                                    {'REPORT_DATE': '2026-12-30'}, {'SECURITY_CODE': '601166'}])
def test_a_table_that_cannot_be_read_is_refused(monkeypatch, damage):
    with pytest.raises(web.Refused) as caught:
        booked(monkeypatch, [{**row('2026-12-31', '2027-03-27'), **damage}])
    assert caught.value.kind == ERR_PARSE


@pytest.mark.parametrize('key, noticed, day, text', NOTICES, ids=[f'{row[0]} {row[1]}' for row in NOTICES])
def test_the_day_in_a_real_notice(key, noticed, day, text):
    """Nine notices of eight companies; for the eight that are past the results came out on that day."""
    assert days.board_day(text) == date.fromisoformat(day) > date.fromisoformat(noticed)


@pytest.mark.parametrize('text, day', [
    ('董事會謹定於 二零二七年 二月 三日 （星期三）舉行會議', date(2027, 2, 3)),
    ('本公司将于二〇二七年十一月二十九日召开董事会会议', date(2027, 11, 29)),
    ('董事局會議訂於二○二七年三月廿一日舉行', date(2027, 3, 21)),
    ('董事会会议定于2027年3月30日举行', date(2027, 3, 30)),
    ('本公司將於2027年5月20日舉行股東週年大會。本公司董事會將於2027年3月9日舉行會議', date(2027, 3, 9)),
    ('本公司將於2027年5月20日舉行股東週年大會。', None),
    ('董事會會議將於2027年2月30日舉行', None), ('董事會會議將於二零二七年十三月一日舉行', None),
    ('董事會會議日期另行公佈。截至2026年12月31日止年度', None), ('董事會會議已於2026年8月1日結束。股東大會其後舉行', None), ('', None)])
def test_the_ways_a_day_is_written(text, day):
    assert days.board_day(text) == day


def text_of(monkeypatch, answer):
    source = Source(monkeypatch, lambda host, params: answer)
    with source.run():
        return source, days.board_text('AN202612240000000001')


def test_the_text_of_a_notice(monkeypatch):
    source, found = text_of(monkeypatch, {'data': {'art_code': 'AN202612240000000001', 'notice_content': '本公司…', 'page_size': 2}})
    assert found == ('本公司…', 2)
    [(host, params, _, _)] = source.seen
    assert host == TEXTS and params == {'art_code': 'AN202612240000000001', 'client_source': 'web', 'page_index': '1'}
    assert text_of(monkeypatch, {'data': {'notice_content': None}})[1] == ('', None), 'only the file so far'


@pytest.mark.parametrize('answer', [{}, {'data': None}, {'data': []}, {'data': {'notice_content': 5}},
                                    {'data': {'art_code': 'AN999999', 'notice_content': 'of another one'}}])
def test_a_text_of_another_form_is_refused(monkeypatch, answer):
    with pytest.raises(web.Refused) as caught:
        text_of(monkeypatch, answer)
    assert caught.value.kind == ERR_PARSE


def test_texts_are_asked_for_three_seconds_apart(monkeypatch):
    source = Source(monkeypatch, lambda host, params: {'data': {'notice_content': 'x'}})
    with source.run():
        days.board_text('AN202612240000000001')
        days.board_text('AN202612240000000002')
    assert source.waits.waits == [3.0]
