"""core.facts.web: the name, the pace, two tries and then no more, and what a refusal says. No network."""
import json
import logging
from decimal import Decimal

import httpx
import pytest

from core.facts import web
from core.provider_errors import ERR_CONNECTION, ERR_PARSE, ERR_PROVIDER, ERR_TIMEOUT
from tests.facts.scripted import Source

ONE, TWO = 'https://one.example/list', 'https://two.example/table'


def refused(url=ONE, **params):
    with pytest.raises(web.Refused) as caught:
        web.get_json(url, params)
    return caught.value.kind


def test_it_says_an_honest_name_and_nothing_about_who_asks(monkeypatch):
    source = Source(monkeypatch, lambda host, params: {'growth': 5})
    with source.run() as budget:
        assert web.get_json(ONE, {'stock_list': '600036', 'page_index': 1}) == {'growth': 5}
    [(host, params, headers, _)] = source.seen
    assert (host, params) == ('one.example', {'stock_list': '600036', 'page_index': '1'})
    assert headers['user-agent'] == 'reports-reader/1.0' and 'mozilla' not in json.dumps(headers).lower()
    assert set(headers) <= {'host', 'user-agent', 'accept', 'accept-encoding', 'connection'}, 'no cookie, no referer, no name of ours'
    assert budget.requests == 1


def test_numbers_with_a_point_stay_as_they_were_written(monkeypatch):
    source = Source(monkeypatch, lambda host, params: httpx.Response(200, content=b'{"a": 8745240687.64, "b": 21.8701734467, "c": 3}'))
    with source.run():
        assert web.get_json(ONE, {}) == {'a': Decimal('8745240687.64'), 'b': Decimal('21.8701734467'), 'c': 3}


def test_one_request_at_a_time_and_a_pause_before_the_next_one_to_the_same_host(monkeypatch):
    source = Source(monkeypatch, lambda host, params: {})
    with source.run():
        web.get_json(ONE, {})
        web.get_json(TWO, {})
        web.get_json(ONE, {})
        web.get_json(ONE, {}, gap=web.TEXT_GAP)
    at = [moment for _, _, _, moment in source.seen]
    assert at[1] - at[0] == pytest.approx(0.3), 'another host does not wait'
    assert at[2] - (at[0] + 0.3) == pytest.approx(1.2) and at[3] - (at[2] + 0.3) == pytest.approx(3.0)


@pytest.mark.parametrize('failure, kind', [
    (httpx.ConnectError('no route'), ERR_CONNECTION), (httpx.ReadTimeout('late'), ERR_TIMEOUT), (httpx.Response(403), ERR_PROVIDER),
    (httpx.Response(500), ERR_PROVIDER), (httpx.Response(302, headers={'location': 'https://elsewhere.example/'}), ERR_PROVIDER),
    (httpx.Response(200, content=b'<html>slow down</html>'), ERR_PARSE), (httpx.Response(200, content=b'[1, 2]'), ERR_PARSE),
    (httpx.Response(200, content=b'{"a": NaN}'), ERR_PARSE), (httpx.Response(200, content=b'[' * 100000), ERR_PARSE)])
def test_two_tries_and_then_the_host_is_left_alone(monkeypatch, failure, kind):
    source = Source(monkeypatch, lambda host, params: failure if host == 'one.example' else {'fine': True})
    with source.run() as budget:
        assert refused(stock_list='600036') == kind
        assert len(source.seen) == 2 and source.waits.waits == [5.0], 'once more after five seconds'
        assert refused(stock_list='601166') == kind and refused() == kind
        assert len(source.seen) == 2, 'nothing more is sent there'
        assert web.get_json(TWO, {}) == {'fine': True}, 'another host is asked as before'
        assert budget.silent == {'one.example': kind} and budget.requests == 3


def test_a_second_try_that_succeeds_is_an_answer(monkeypatch):
    answers = [httpx.ConnectError('dropped'), {'n': 1}, httpx.ReadTimeout('late'), {'n': 2}]
    source = Source(monkeypatch, lambda host, params: answers.pop(0))
    with source.run() as budget:
        assert [web.get_json(ONE, {})['n'], web.get_json(ONE, {})['n']] == [1, 2]
        assert budget.silent == {} and len(source.seen) == 4


def test_a_host_that_was_silent_last_time_gets_one_request_first(monkeypatch):
    answers = [httpx.ConnectError('still down')]
    source = Source(monkeypatch, lambda host, params: answers.pop(0) if answers else {})
    with source.run(careful=['one.example']):
        assert refused() == ERR_CONNECTION
        assert len(source.seen) == 1 and source.waits.waits == []
    answers[:] = []
    with source.run(careful=['one.example']) as budget:
        web.get_json(ONE, {})
        answers[:] = [httpx.ConnectError('again'), httpx.ConnectError('again')]
        assert refused() == ERR_CONNECTION
        assert budget.requests == 3, 'it answered once, so it gets its two tries again'


def test_what_the_source_or_a_library_said_reaches_only_the_log(monkeypatch, caplog):
    source = Source(monkeypatch, lambda host, params: httpx.ConnectError('secret words'))
    with source.run(), caplog.at_level(logging.WARNING, 'core.facts.web'):
        with pytest.raises(web.Refused) as caught:
            web.get_json(ONE, {'stock_list': '600036'})
    assert str(caught.value) == ERR_CONNECTION
    assert 'secret words' in caplog.text and '600036' not in caplog.text


def test_an_answer_that_is_too_long_is_not_read_to_its_end(monkeypatch):
    monkeypatch.setattr(web, 'MAX_BYTES', 1000)
    source = Source(monkeypatch, lambda host, params: httpx.Response(200, content=b' ' * 5000))
    with source.run():
        assert refused() == ERR_PARSE


def test_a_run_that_is_stopped_ends_at_its_next_wait(monkeypatch):
    source = Source(monkeypatch, lambda host, params: {})
    with source.run() as budget:
        web.get_json(ONE, {})
        source.waits.stopped = True
        with pytest.raises(web.Stopped):
            web.get_json(ONE, {})
        assert len(source.seen) == 1 and budget.silent == {}


def test_outside_a_run_every_request_stands_alone(monkeypatch):
    source = Source(monkeypatch, lambda host, params: {})
    web.get_json(ONE, {})
    assert len(source.seen) == 1


def test_a_budget_counts_the_texts():
    budget = web.Budget(2)
    assert [budget.take_text() for _ in range(4)] == [True, True, False, False]


def test_a_table_gives_its_rows_or_says_that_there_are_none(monkeypatch):
    answers = [{'success': True, 'code': 0, 'result': {'count': 2, 'data': [{'A': 1}, {'A': 2}]}},
               {'success': False, 'code': 9201, 'message': '返回数据为空', 'result': None}]
    source = Source(monkeypatch, lambda host, params: answers.pop(0))
    with source.run():
        rows = [web.get_table('RPT_X', '(SECURITY_CODE="600036")', columns=('A', 'B'), newest_by='A', rows=20) for _ in range(2)]
    assert rows == [[{'A': 1}, {'A': 2}], []]
    assert source.asked()[0] == {'reportName': 'RPT_X', 'columns': 'A,B', 'filter': '(SECURITY_CODE="600036")', 'pageNumber': '1',
                                 'pageSize': '20', 'sortTypes': '-1', 'sortColumns': 'A', 'source': 'WEB', 'client': 'WEB'}


@pytest.mark.parametrize('answer', [{}, {'result': None, 'code': 500}, {'result': {'data': None}}, {'result': {'data': [1]}},
                                    {'result': []}])
def test_a_table_of_another_form_is_unreadable_and_the_host_stays(monkeypatch, answer):
    source = Source(monkeypatch, lambda host, params: answer)
    with source.run() as budget:
        with pytest.raises(web.Refused) as caught:
            web.get_table('RPT_X', '', columns=('A',), newest_by='A', rows=1)
        assert caught.value.kind == ERR_PARSE and budget.silent == {}
