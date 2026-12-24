"""core.market.tencent_bars: an index's daily bars from Tencent. The answers are invented, in the form recorded on 2026-12-24."""
from datetime import date, timedelta
import json

import httpx
import pytest

from core.market import tencent_bars
from core.market.instruments import INDICES, TENCENT_INDICES


def weekdays(first, last):
    day, end = date.fromisoformat(first), date.fromisoformat(last)
    while day <= end:
        if day.weekday() < 5:
            yield day.isoformat()
        day += timedelta(days=1)


def row(day, **other):
    values = {'open': '100.10', 'close': '100.50', 'high': '101.00', 'low': '99.90', 'volume': '2000.00', **other}
    return [day, values['open'], values['close'], values['high'], values['low'], values['volume'], {}, '0.44', '20.50', '0.00', '0.00']


class Server:
    """Answers as Tencent does: the last ``count`` rows up to ``to``, whatever ``from`` says, and an error above its limit."""

    def __init__(self, rows, limit=2000, cap=None):
        self.rows, self.limit, self.cap, self.asked = rows, limit, cap, []
        self.transport = httpx.MockTransport(self.answer)

    def answer(self, request):
        symbol, period, first, last, count, _ = request.url.params['param'].split(',')
        assert request.url.host == 'web.ifzq.gtimg.cn' and period == 'day'
        self.asked.append((symbol, first, last, int(count)))
        if int(count) > self.limit:
            return httpx.Response(200, json={'code': 0, 'msg': 'param error', 'data': []})
        found = [entry for entry in self.rows if entry[0] <= last][-min(int(count), self.cap or self.limit):]
        return httpx.Response(200, json={'code': 0, 'msg': '', 'data': {symbol: {'day': found, 'qt': {}}}})


def read(server, code='000300', start='2026-12-01', end='2026-12-23'):
    return tencent_bars.index_bars(code, start, end, transport=server.transport)


def test_a_row_is_date_open_close_high_low_and_comes_in_shares_and_yuan():
    server = Server([row('2026-12-22'), row('2026-12-23', open='101.00', close='99.00', high='102.00', low='98.00')])
    assert read(server) == [('2026-12-22', 100.1, 101.0, 99.9, 100.5, 200_000.0, 205_000.0),
                            ('2026-12-23', 101.0, 102.0, 98.0, 99.0, 200_000.0, 205_000.0)]


@pytest.mark.parametrize('code', [code for code, (market, *_) in INDICES.items() if market == 'CN'])
def test_every_mainland_index_is_asked_for_by_the_symbol_of_the_quotes(code):
    assert tencent_bars.symbol_of(code) == TENCENT_INDICES[code]


def test_a_short_range_is_one_short_request_without_the_days_before_it():
    server = Server([row(day) for day in weekdays('2026-01-01', '2026-12-23')])
    bars = read(server)
    assert [bar[0] for bar in bars] == list(weekdays('2026-12-01', '2026-12-23'))
    assert len(server.asked) == 1 and server.asked[0][3] < 40


@pytest.mark.parametrize('cap', [None, 640], ids=['2000 rows a page', 'a limit that was lowered'])
def test_a_long_range_is_read_page_by_page_without_a_hole(cap):
    days = list(weekdays('2005-01-03', '2026-12-23'))
    server = Server([row(day) for day in days], cap=cap)
    assert [bar[0] for bar in read(server, start='2000-01-01')] == days
    assert all(count <= 2000 for *_, count in server.asked) and len(server.asked) < 15


def test_nothing_in_the_range_is_nothing_and_no_error():
    server = Server([row('2026-12-22')])
    assert read(server, start='2026-11-02', end='2026-11-06') == [] and read(server, start='2026-12-23', end='2026-12-01') == []


@pytest.mark.parametrize('rows', [
    [row('2026-12-22', high='99.00')], [row('2026-12-22', low='100.40')], [row('2026-12-22', close='nan')],
    [row('2026-12-22', open='inf', high='inf')], [row('2026-12-22', low='0', open='0')], [row('2026-12-22', volume='-1')],
    [row('2026-12-22'), row('2026-12-22')], [row('2026-12-23'), row('2026-12-22')], [row('2026-12-22')[:4]], ['2026-12-22'],
    [row(None)], [row('22.12.2026')],
], ids=['high below the close', 'low above the open', 'nan', 'infinite', 'zero', 'negative volume', 'twice', 'backwards',
        'short', 'no row', 'no day', 'another date'])
def test_a_bar_that_cannot_be_spoils_the_answer(rows):
    transport = httpx.MockTransport(lambda request: httpx.Response(200, content=json.dumps(
        {'code': 0, 'data': {'sh000300': {'day': rows}}}).encode()))
    with pytest.raises(ValueError):
        tencent_bars.index_bars('000300', '2026-12-01', '2026-12-23', transport=transport)


def test_rows_after_the_last_day_asked_for_are_not_taken():
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json={'data': {'sh000300': {'day': [row('2026-12-28')]}}}))
    with pytest.raises(ValueError):
        tencent_bars.index_bars('000300', '2026-12-01', '2026-12-23', transport=transport)


@pytest.mark.parametrize('answer', [
    httpx.Response(200, json={'code': 0, 'msg': 'param error', 'data': []}), httpx.Response(200, json=[]),
    httpx.Response(200, json={'data': {'sh000001': {'day': []}}}), httpx.Response(200, text='<html>'),
    httpx.Response(200, content=b' ' * (tencent_bars.MAX_BYTES + 1))], ids=['param error', 'list', 'another index', 'page', 'too long'])
def test_an_answer_of_another_kind_is_an_error(answer):
    with pytest.raises(ValueError):
        tencent_bars.index_bars('000300', '2026-12-01', '2026-12-23', transport=httpx.MockTransport(lambda request: answer))


def test_a_refusal_is_an_http_error():
    with pytest.raises(httpx.HTTPError):
        read(type('Refusing', (), {'transport': httpx.MockTransport(lambda request: httpx.Response(501))}))


@pytest.mark.parametrize('variable, through', [(None, False), ('1', True)])
def test_it_is_reached_directly_unless_the_proxy_is_asked_for(monkeypatch, variable, through):
    seen, real = [], tencent_bars.open_client

    def client(**options):
        seen.append(options['use_env_proxy'])
        return real(**options)
    monkeypatch.setattr(tencent_bars, 'open_client', client)
    if variable is None:
        monkeypatch.delenv('TRACKER_TENCENT_PROXY', raising=False)
    else:
        monkeypatch.setenv('TRACKER_TENCENT_PROXY', variable)
    read(Server([row('2026-12-22')]))
    assert seen == [through]
