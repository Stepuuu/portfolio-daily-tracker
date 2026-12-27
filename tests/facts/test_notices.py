"""core.facts.notices: what is asked for, what a row becomes, and when a list is complete. The rows are invented. No network."""
import httpx
import pytest

from core.facts import notices, web
from core.provider_errors import ERR_CONNECTION, ERR_PARSE
from tests.facts.scripted import NOTICES, Source


def row(number, title='示例电子:关于日常事项的公告', at='2026-12-22 18:06:13:000', formal='2026-12-23 00:00:00', code='600036',
        types=(('001002009', '其它'),), **more):
    return {'art_code': f'AN2026{number:014d}', 'codes': [{'stock_code': '000000'}, {'stock_code': code, 'short_name': '示例电子'}],
            'columns': [{'column_code': a, 'column_name': b} for a, b in types], 'eiTime': at, 'notice_date': formal, 'title': title,
            'display_time': 'never read', **more}


class List:
    """The source's list of one listing, newest first, given a hundred rows at a time."""

    def __init__(self, rows, stated=None):
        self.rows, self.stated, self.pages = list(rows), stated, []

    def __call__(self, host, params):
        assert host == NOTICES
        page = int(params['page_index'])
        self.pages.append(page)
        part = self.rows[(page - 1) * 100:page * 100]
        return {'data': {'list': part, 'total_hits': len(self.rows) if self.stated is None else self.stated}, 'success': 1}


def read(monkeypatch, answer, key='SHA:600036', first='2026-12-20', last='2026-12-23', **options):
    source = Source(monkeypatch, answer)
    with source.run():
        return source, notices.fetch(key, first, last, **options)


def test_what_is_asked_for_is_a_code_and_days(monkeypatch):
    for key, sort, code, begin in (('SHA:600036', 'A', '600036', '2026-12-20'), ('HKG:00700', 'H', '00700', '2026-12-20'),
                                   ('NASDAQ:NVDA', 'U', 'NVDA', '2026-12-19'), ('NYSE:BRK.B', 'U', 'BRK_B', '2026-12-19')):
        source, answer = read(monkeypatch, List([]), key)
        assert answer.complete and answer.rows == [] and answer.received == 0
        # The formal day may lie days after the publication, in New York the day before Beijing's.
        assert source.asked() == [{'sr': '-1', 'page_size': '100', 'page_index': '1', 'ann_type': sort, 'client_source': 'web',
                                   'stock_list': code, 'begin_time': begin, 'end_time': '2026-12-30', 'f_node': '0', 's_node': '0'}]


def test_a_mainland_row(monkeypatch):
    _, answer = read(monkeypatch, List([row(7, '示例电子:2026年度业绩预告', types=[('001002004001', '业绩预告')])]))
    [found] = answer.rows
    assert (found.key, found.source, found.source_id) == ('SHA:600036', 'eastmoney.ann', 'AN202600000000000007')
    assert found.title == '示例电子:2026年度业绩预告', 'unchanged'
    assert found.published_at == '2026-12-22T18:06:13+08:00' and found.published_on == '2026-12-22'
    assert found.formal_on == '2026-12-23' and found.codes == ('001002004001',) and found.form is None
    assert (found.kind, found.level) == ('F', 1)


def test_a_us_row_keeps_its_form_and_insiders_forms_are_counted_only(monkeypatch):
    rows = [row(1, 'Current report, items 2.02 and 9.01', '2026-11-18 05:23:14:000', '2026-11-17 00:00:00', 'NVDA',
                [('012131', '8-K'), ('012131006', '8-K 2.02'), ('012131030', '8-K 9.01')]),
            row(2, 'Statement of changes in beneficial ownership of securities', code='NVDA', types=[('012070', '4')])]
    _, answer = read(monkeypatch, List(rows), 'NASDAQ:NVDA', '2026-11-17')
    [found] = answer.rows
    assert answer.complete and answer.received == 2
    assert (found.form, found.kind, found.level) == ('8-K 2.02', 'R', 1)
    assert found.published_at == '2026-11-18T05:23:14+08:00' and found.formal_on == '2026-11-17', 'Beijing, as the source gives it'


def test_pages_are_read_until_every_row_is_there_and_the_oldest_comes_first(monkeypatch):
    rows = [row(number, at=f'2026-12-{22 - number // 100:02d} 18:00:{number % 60:02d}:000') for number in range(250)]
    source, answer = read(monkeypatch, List(rows))
    assert answer.complete and answer.received == len(answer.rows) == 250 and answer.first == '2026-12-20' and answer.problem is None
    assert source.answer.pages == [1, 2, 3]
    assert [r.published_at for r in answer.rows] == sorted(r.published_at for r in answer.rows)


def test_exactly_a_hundred_rows_are_one_request(monkeypatch):
    source, answer = read(monkeypatch, List([row(n) for n in range(100)]))
    assert answer.complete and source.answer.pages == [1]


def test_a_list_that_grows_while_it_is_read_is_begun_once_more(monkeypatch):
    listed = List([row(number) for number in range(150)])

    def growing(host, params):
        if params['page_index'] == '2':
            listed.rows.insert(0, row(900))          # the last row of the first page stands on the second now
        return listed(host, params)
    source, answer = read(monkeypatch, growing)
    assert answer.complete and answer.received == 151 and listed.pages == [1, 2, 1]
    assert len({r.source_id for r in answer.rows}) == len(answer.rows) == 151, 'the row that came twice is there once'


def test_fewer_rows_than_the_source_states_are_kept_but_the_list_is_not_complete(monkeypatch):
    source, answer = read(monkeypatch, List([row(n) for n in range(130)], stated=400))
    assert not answer.complete and answer.problem == ERR_PARSE and len(answer.rows) == 130
    assert source.answer.pages == [1, 2, 1], 'and it does not go on asking'
    source, answer = read(monkeypatch, List([], stated=12))
    assert not answer.complete and answer.problem == ERR_PARSE and answer.rows == [] and source.answer.pages == [1]


def test_a_source_that_gives_the_same_page_for_ever_is_not_asked_for_ever(monkeypatch):
    source, answer = read(monkeypatch, lambda host, params: {'data': {'list': [row(n) for n in range(100)], 'total_hits': 5000}})
    assert not answer.complete and len(answer.rows) == 100 and len(source.seen) == 3


def test_a_failure_in_the_middle_keeps_what_came_before_it(monkeypatch):
    listed = List([row(number) for number in range(250)])
    source, answer = read(monkeypatch, lambda host, params: httpx.ConnectError('dropped') if params['page_index'] == '3'
                          else listed(host, params))
    assert not answer.complete and answer.problem == ERR_CONNECTION and len(answer.rows) == 200


@pytest.mark.parametrize('answer', [{}, {'data': None}, {'data': {'list': None, 'total_hits': 0}}, {'data': {'list': []}},
                                    {'data': {'list': [], 'total_hits': '0'}}, {'data': {'list': [], 'total_hits': True}}])
def test_an_answer_of_another_form_is_no_empty_list(monkeypatch, answer):
    _, found = read(monkeypatch, lambda host, params: answer)
    assert not found.complete and found.problem == ERR_PARSE and found.rows == []


@pytest.mark.parametrize('damage, kept', [
    ({'eiTime': 'soon'}, True), ({'eiTime': None}, True), ({'notice_date': ''}, True), ({'columns': None}, True),
    ({'columns': [{'column_code': 5}]}, True), ({'title': None}, False), ({'title': '  '}, False), ({'title': 'x' * 1001}, False),
    ({'title': 'half \ud83d'}, False),
    ({'eiTime': '', 'notice_date': None}, False), ({'art_code': None}, False), ({'art_code': '../../x'}, False),
    ({'codes': [{'stock_code': '601166'}]}, False), ({'codes': None}, False)])
def test_a_row_that_cannot_be_read_whole_holds_up_the_cover(monkeypatch, damage, kept):
    _, answer = read(monkeypatch, List([row(1), {**row(2), **damage}, row(3)]))
    assert not answer.complete and answer.problem == ERR_PARSE
    assert len(answer.rows) == (3 if kept else 2)
    if 'eiTime' in damage and kept:
        assert [(r.published_at, r.published_on) for r in answer.rows if r.published_at is None] == [(None, '2026-12-23')]


def test_a_row_that_is_no_object_does_not_stop_the_rest(monkeypatch):
    _, answer = read(monkeypatch, List([row(1), 'x', None, row(3)]))
    assert not answer.complete and len(answer.rows) == 2


def test_the_announcements_of_everybody_are_not_taken_for_those_of_this_listing(monkeypatch):
    _, answer = read(monkeypatch, List([row(n, code='601166') for n in range(40)]))
    assert answer.rows == [] and not answer.complete


def bank(number_a_day, days):
    """A US bank: note prospectuses all day long, and a report now and then."""
    from datetime import date, timedelta
    rows = [row(day * 1000 + n, 'Prospectus', f'{date(2026, 12, 23) - timedelta(days=day)} 05:00:00:000',
                f'{date(2026, 12, 22) - timedelta(days=day)} 00:00:00', 'JPM', [('012020', '424B2')])
            for day in range(days) for n in range(number_a_day)]
    rows[5] = row(5, 'Current report, items 2.02 and 9.01', '2026-12-23 04:00:00:000', '2026-12-22 00:00:00', 'JPM',
                  [('012131', '8-K'), ('012131006', '8-K 2.02')])

    def answer(host, params):
        wanted = [r for r in rows if params['begin_time'] <= r['notice_date'][:10] <= params['end_time']]
        page = int(params['page_index'])
        return {'data': {'list': wanted[(page - 1) * 100:page * 100], 'total_hits': len(wanted)}}
    return answer


def test_a_us_listing_with_more_than_a_thousand_rows_is_read_for_sixty_days(monkeypatch):
    source, answer = read(monkeypatch, bank(20, 200), 'NYSE:JPM', '2023-10-01')
    assert answer.complete and answer.first == '2026-10-24', 'its cover begins there'
    assert answer.received == 20 * 61 and [r.form for r in answer.rows] == ['8-K 2.02']
    assert [params['begin_time'] for params in source.asked()][:2] == ['2023-09-30', '2026-10-23']
    assert len(source.seen) == 1 + 13


def test_a_short_run_leaves_such_a_list_to_the_evening(monkeypatch):
    source, answer = read(monkeypatch, bank(20, 200), 'NYSE:JPM', '2023-10-01', long=False)
    assert answer == notices.Answer([], 0, False, '2023-10-01', None, True) and len(source.seen) == 1
    source, answer = read(monkeypatch, bank(100, 20), 'NYSE:JPM', '2026-12-20', long=False)
    assert answer.complete and answer.received == 400, 'a few days of it are read at any time'


def test_a_mainland_listing_with_many_rows_is_read_whole(monkeypatch):
    source, answer = read(monkeypatch, List([row(n) for n in range(1100)]), first='2023-10-01')
    assert answer.complete and answer.received == 1100 and answer.first == '2023-10-01'


def test_a_run_that_is_stopped_does_not_look_like_a_failure_of_the_source(monkeypatch):
    source = Source(monkeypatch, List([row(n) for n in range(150)]))
    with source.run(), pytest.raises(web.Stopped):
        source.waits.stopped = True
        notices.fetch('SHA:600036', '2026-12-20', '2026-12-23')
