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
    """Answers as Tencent does: the last ``count`` rows up to ``to``, whatever ``from`` says, and an error above its limit.
    ``asked`` has the requests to the first address, ``again`` those to the second one."""

    def __init__(self, rows, limit=2000, cap=None):
        self.rows, self.limit, self.cap, self.asked, self.again = rows, limit, cap, [], []
        self.transport = httpx.MockTransport(self.answer)

    def answer(self, request):
        symbol, period, first, last, count, _ = request.url.params['param'].split(',')
        assert request.url.host in ('web.ifzq.gtimg.cn', 'proxy.finance.qq.com') and period == 'day'
        (self.asked if request.url.host == 'web.ifzq.gtimg.cn' else self.again).append((symbol, first, last, int(count)))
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


# -- stocks and funds, Hong Kong and the US -------------------------------------------------------------

class Hosts:
    """Both addresses of Tencent: ``answers[host]`` is a function of (symbol, last day, count, adjust) or a status."""

    def __init__(self, first, second=None):
        self.answers, self.asked = {'web.ifzq.gtimg.cn': first, 'proxy.finance.qq.com': second if second is not None else first}, []
        self.transport = httpx.MockTransport(self.answer)

    def answer(self, request):
        symbol, _, _, last, count, adjust = request.url.params['param'].split(',')
        self.asked.append((request.url.host, symbol, last, int(count or 0), adjust))
        found = self.answers[request.url.host]
        return httpx.Response(found) if isinstance(found, int) else httpx.Response(200, json={'code': 0, 'data': {symbol: found(symbol, last, int(count or 0), adjust)}})


def stock(*days, key='day', name='某股票'):
    return lambda symbol, last, count, adjust: {key: [entry for entry in days if not last or entry[0] <= last][-count:],
                                                'qt': {symbol: ['1', name, symbol[2:]]}}


def test_a_row_of_a_stock_has_its_event_and_its_units():
    entry = row('2026-06-19', volume='300.50')
    entry[6] = {'cqr': '2026-06-19', 'djr': '2026-06-18', 'FHcontent': '10派308.76元'}
    server = Hosts(stock(row('2026-06-18'), entry))
    found = tencent_bars.daily_rows('sh600519', '2026-06-18', '2026-06-19', lot=100, unit=10_000, transport=server.transport)
    assert [bar.day for bar in found.rows] == ['2026-06-18', '2026-06-19'] and found.name == '某股票' and found.skipped == ()
    assert found.rows[1].volume == 30_050 and found.rows[1].amount == 205_000 and found.rows[1].turnover == 0.44
    assert found.rows[1].event['FHcontent'] == '10派308.76元' and found.rows[0].event == {}
    assert found.whole is False, 'the first row lies on the first day asked for: there may be more before it'


def test_a_listing_inside_the_range_is_known_because_both_addresses_have_nothing_before_it():
    server = Hosts(stock(row('2026-06-18')))
    found = tencent_bars.daily_rows('sh600519', '2020-01-01', '2026-06-19', transport=server.transport)
    assert found.whole is True and [host for host, *_ in server.asked] == ['web.ifzq.gtimg.cn', 'web.ifzq.gtimg.cn', 'proxy.finance.qq.com']


def test_one_wrong_empty_page_does_not_cut_years_off():
    """The first address answers nothing for the older page; the second one has it."""
    older, newer = row('2020-01-02'), row('2026-06-18')
    first = lambda symbol, last, count, adjust: {'day': [newer] if last >= '2026-06-18' else [], 'qt': {}}        # noqa: E731
    server = Hosts(first, stock(older, newer))
    found = tencent_bars.daily_rows('sh600519', '2020-01-02', '2026-06-19', transport=server.transport)
    assert [bar.day for bar in found.rows] == ['2020-01-02', '2026-06-18']


def test_the_second_address_answers_when_the_first_refuses():
    server = Hosts(503, stock(row('2026-06-18')))
    found = tencent_bars.daily_rows('hk00700', '2026-06-18', '2026-06-18', transport=server.transport)
    assert len(found.rows) == 1 and [host for host, *_ in server.asked] == ['web.ifzq.gtimg.cn', 'proxy.finance.qq.com']
    with pytest.raises(httpx.HTTPError):
        tencent_bars.daily_rows('hk00700', '2026-06-18', '2026-06-18', transport=Hosts(503, 502).transport)


def test_raw_prices_that_come_instead_of_adjusted_ones_are_refused():
    server = Hosts(stock(row('2026-06-18')))                     # asked for qfq, answered under "day"
    with pytest.raises(ValueError, match='no qfq prices'):
        tencent_bars.daily_rows('hk00700', '2026-06-18', '2026-06-18', adjust='qfq', transport=server.transport)
    adjusted = Hosts(stock(row('2026-06-18'), key='qfqday'))
    assert len(tencent_bars.daily_rows('sh510300', '2010-06-18', '2026-06-18', adjust='qfq', transport=adjusted.transport).rows) == 1
    assert max(count for *_, count, _ in adjusted.asked) == tencent_bars.QFQ_ROWS


def test_an_amount_or_a_turnover_of_zero_is_not_known():
    entry = row('2026-06-18')
    entry[7], entry[8] = '0.00', '0.0000'
    found = tencent_bars.daily_rows('usAAPL.OQ', '2026-06-18', '2026-06-18', transport=Hosts(stock(entry)).transport).rows[0]
    assert found.amount is None and found.turnover is None


def test_a_us_row_that_contradicts_itself_or_comes_twice_is_left_out_but_spoils_a_mainland_answer():
    days = [row('2017-06-15'), row('2017-06-16', high='99.00'), row('2017-06-19'), row('2017-06-19', close='100.90')]
    asked = dict(start='2017-06-15', end='2017-06-20', transport=Hosts(stock(*days)).transport)
    found = tencent_bars.daily_rows('usAAPL.OQ', **asked, lenient=True)
    assert [(bar.day, bar.close) for bar in found.rows] == [('2017-06-15', 100.5), ('2017-06-19', 100.9)] and found.skipped == ('2017-06-16',)
    with pytest.raises(ValueError):
        tencent_bars.daily_rows('sh600519', **asked)


def test_a_level_outside_its_high_and_low_widens_the_bar_of_an_index_and_a_number_that_is_none_does_not():
    """The Hang Seng on 2008-01-15 and 2000-10-16: the open above the high, the close under the low."""
    server = Server([row('2026-12-21', open='27019.131', close='25837.779', high='26800.520', low='25823.500'),
                     row('2026-12-22', open='15185.680', close='14973.400', high='15284.650', low='15185.680'), row('2026-12-23', close='0')])
    asked = dict(symbol='hkHSI', start='2026-12-01', end='2026-12-23', lenient=True, transport=server.transport)
    found = tencent_bars.daily_rows(**asked, widen=True)
    assert [entry[:5] for entry in found.rows] == [('2026-12-21', 27019.131, 27019.131, 25823.5, 25837.779), ('2026-12-22', 15185.68, 15284.65, 14973.4, 14973.4)]
    assert found.skipped == ('2026-12-23',) and tencent_bars.daily_rows(**asked).rows == []


def test_the_exchange_of_a_us_code_is_asked_once():
    tencent_bars.forget()
    server = Hosts(lambda symbol, *_: {'day': [row('2011-01-03')], 'qt': {symbol: ['200', '苹果', 'AAPL.OQ']}})
    assert [tencent_bars.us_symbol('AAPL', transport=server.transport) for _ in range(2)] == ['usAAPL.OQ'] * 2 and len(server.asked) == 1
    other = Hosts(lambda symbol, *_: {'day': [], 'qt': {symbol: ['200', '别的公司', 'OTHER.N']}})
    for transport in (other.transport, Hosts(lambda symbol, *_: {'day': [], 'qt': {}}).transport):
        with pytest.raises(ValueError, match='does not know'):
            tencent_bars.us_symbol('NOTHING', transport=transport)
    tencent_bars.forget()


# -- names ----------------------------------------------------------------------------------------------

@pytest.mark.parametrize('given, shown', [('万  科Ａ', '万科A'), ('五 粮 液', '五粮液'), ('ＴＣＬ科技', 'TCL科技'), ('*ST 天龙', '*ST天龙'), ('华宝添益', '华宝添益'),
                                          ('Apple Inc.', 'Apple Inc.'), ('  Berkshire  Hathaway ', 'Berkshire Hathaway'), ('', '')])
def test_a_name_is_written_as_people_write_it(given, shown):
    """The exchanges pad names of two and three characters and use wide letters."""
    assert tencent_bars.plain_name(given) == shown
    server = Hosts(stock(row('2026-12-22'), row('2026-12-23'), name=given))
    assert tencent_bars.daily_rows('sz000002', '2026-12-22', '2026-12-23', lot=100, unit=10_000, transport=server.transport).name == shown
