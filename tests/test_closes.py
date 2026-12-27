"""core.market.closes: unadjusted daily prices held in memory only. No network: the loader's provider calls are faked,
and every price is invented."""
import threading
import time
from decimal import Decimal

import pandas as pd
import pytest

from backtesting.data.loader import DataLoader, _Fetched
from core.isolated_call import BUSY_TEXT
from core.market import closes
from core.market.closes import NOTE_INDEX, NOTE_RAW, NOTE_YAHOO, daily_closes
from tests.fakes import FakeClock, write_fake_quotes

NOON = '2026-12-23 12:00'                 # a Wednesday: the mainland's and Hong Kong's day is still open
EVENING = '2026-12-23 16:45'


def bars(start, end, price=10.0, step=0.01, holidays=()):
    """One bar per weekday, rising a little each day."""
    days = [day for day in pd.bdate_range(start, end) if day.strftime('%Y-%m-%d') not in holidays]
    close = [round(price + step * number, 4) for number in range(len(days))]
    return pd.DataFrame({'date': days, 'open': close, 'high': [c * 1.01 for c in close], 'low': [c * 0.99 for c in close],
                         'close': close, 'volume': 1000.0})


class Provider:
    """What the outside world answers: ``answer[name]`` is a frame maker or an exception; ``calls`` what was asked."""

    def __init__(self):
        self.calls = []
        self.answer = {'tencent': bars, 'eastmoney': bars, 'yahoo': bars}

    def ask(self, name, symbol, start, end):
        self.calls.append((name, symbol, start, end))
        answer = self.answer[name]
        if isinstance(answer, Exception):
            raise answer
        return answer(start, end)

    @property
    def names(self):
        return [call[0] for call in self.calls]


@pytest.fixture
def provider(tmp_path, monkeypatch):
    monkeypatch.setenv('PORTFOLIO_DIR', str(tmp_path / 'portfolio'))
    monkeypatch.setenv('TRACKER_BACKTEST_DIR', str(tmp_path / 'backtest'))
    monkeypatch.delenv('TRACKER_DEMO_MODE', raising=False)
    monkeypatch.delenv('TRACKER_QUOTE_SOURCE', raising=False)
    monkeypatch.chdir(tmp_path)
    outside = Provider()

    class Loader(DataLoader):
        def _fetch_akshare_em(self, function, symbol, start_date, end_date, adjust=None, lots=True):
            assert not adjust, 'unadjusted prices are asked for'
            return outside.ask('eastmoney', f'{function} {symbol}', start_date, end_date)

        def _fetch_tencent(self, sym, start_date, end_date):
            return _Fetched(outside.ask('tencent', sym.ticker, start_date, end_date), 'tencent.newfqkline')

        def _fetch_index_abroad(self, sym, start_date, end_date):
            return _Fetched(outside.ask('tencent', sym.ticker, start_date, end_date), 'tencent.newfqkline')

        def _fetch_yahoo_daily(self, symbol, start_date, end_date, adjust):
            assert adjust == ''
            return outside.ask('yahoo', symbol, start_date, end_date)

    monkeypatch.setattr(closes, '_loader', Loader)
    closes.forget()
    yield outside
    closes.forget()


def at(text):
    return FakeClock(text).session()


# -- which provider, and what the answer says ------------------------------------

def test_a_mainland_stock_comes_from_the_loaders_route(provider):
    found = daily_closes('SHA:600001', '2026-12-01', '2026-12-31', clock=at(EVENING))
    assert provider.names == ['tencent'] and provider.calls[0][1] == 'SHA:600001'
    assert found.reason is None and found.demo is False and found.source == '腾讯财经' and found.note == NOTE_RAW
    assert found.fetched_at == '2026-12-23T16:45:00+08:00' and found.split_adjusted is False and found.gaps == ()
    assert list(found.frame.columns) == ['open', 'high', 'low', 'close']
    assert found.frame.index[0] == pd.Timestamp('2026-12-01') and found.last_date == '2026-12-23'


def test_the_loaders_fallback_is_named_as_the_source(provider):
    provider.answer['tencent'] = ConnectionError('refused')
    found = daily_closes('SHA:600001', '2026-12-01', clock=at(EVENING))
    assert found.source == '东方财富' and provider.names == ['tencent', 'eastmoney']
    provider.answer.update(tencent=bars, eastmoney=ConnectionError('refused'))           # an index: the other way round
    index = daily_closes('IDX:000300', '2026-12-01', clock=at(EVENING))
    assert index.source == '腾讯财经' and index.note == NOTE_INDEX


def test_hong_kong_asks_yahoo_first_and_the_loader_second(provider):
    found = daily_closes('HKG:1', '2026-12-01', clock=at(EVENING))
    assert [call[:2] for call in provider.calls] == [('yahoo', '0001.HK')]
    assert found.source == '雅虎财经' and found.note == NOTE_YAHOO and found.split_adjusted is True
    closes.forget()
    provider.answer['yahoo'] = ConnectionError('refused')
    found = daily_closes('HKG:00001', '2026-12-01', clock=at(EVENING))
    assert [call[:2] for call in provider.calls[1:]] == [('yahoo', '0001.HK'), ('tencent', 'HKG:00001')]
    assert found.source == '腾讯财经' and found.note == NOTE_RAW and found.split_adjusted is False


@pytest.mark.parametrize('ticker, asked, source, note', [
    ('NYSE:TEST.B', ('yahoo', 'TEST-B'), '雅虎财经', NOTE_YAHOO), ('IDX:HSI', ('tencent', 'IDX:HSI'), '腾讯财经', NOTE_INDEX),
    ('IDX:SPX', ('tencent', 'IDX:SPX'), '腾讯财经', NOTE_INDEX)])
def test_new_york_comes_from_yahoo_and_the_foreign_indices_by_the_loaders_route(provider, ticker, asked, source, note):
    found = daily_closes(ticker, '2026-12-01', clock=at(EVENING))
    assert [call[:2] for call in provider.calls] == [asked] and found.frame is not None
    assert (found.source, found.note) == (source, note)


def test_an_unknown_code_is_a_reason_not_an_error(provider):
    for ticker in ('600001', 'LSE:TEST', 'SHA:000001', 'SHA:TEST', None):
        found = daily_closes(ticker, clock=at(EVENING))
        assert found.frame is None and found.reason and found.on('2026-12-01') is None, ticker
    assert provider.calls == []


# -- which days ------------------------------------------------------------------

def test_only_sessions_that_are_over_are_returned(provider):
    assert daily_closes('SHA:600001', '2026-12-01', clock=at(NOON)).last_date == '2026-12-22'
    assert daily_closes('NASDAQ:TEST', '2026-12-01', clock=at(EVENING)).last_date == '2026-12-22'
    assert daily_closes('SHA:600001', '2026-12-01', clock=at(EVENING)).last_date == '2026-12-23'
    # Even when a provider sends more than it was asked for.
    provider.answer['tencent'] = lambda start, end: bars(start, '2026-12-25')
    closes.forget()
    assert daily_closes('SHA:600001', '2026-12-01', clock=at(NOON)).last_date == '2026-12-22'


def test_a_session_yahoo_lists_without_its_close_is_not_there_yet(provider):
    def without_a_close(start, end):
        frame = bars(start, end)
        frame.loc[frame.index[-1], 'close'] = float('nan')
        return frame
    provider.answer['yahoo'] = without_a_close
    found = daily_closes('NASDAQ:TEST', '2026-12-01', clock=at(EVENING))
    assert found.reason is None and found.last_date == '2026-12-21'


def test_on_gives_the_last_close_at_or_before_a_day(provider):
    provider.answer['tencent'] = lambda start, end: bars(start, end, price=12.3, step=0)
    found = daily_closes('SHA:600001', '2026-12-10', '2026-12-18', clock=at(EVENING))
    assert found.on('2026-12-12') == ('2026-12-11', Decimal('12.3'))        # a Saturday
    assert found.on('2026-12-31') == ('2026-12-18', Decimal('12.3')) and found.on('2026-12-09') is None


def test_a_range_without_a_bar_says_so(provider):
    found = daily_closes('SHA:600001', '2026-12-24', '2026-12-25', clock=at(EVENING))
    assert found.frame is None and '2026-12-24' in found.reason and found.last_date is None


def test_a_dividend_gap_is_reported_in_the_range_it_lies_in(provider):
    def halved(start, end):
        frame = bars(start, end, price=20, step=0)
        frame.loc[frame['date'] >= '2026-12-08', ['open', 'high', 'low', 'close']] /= 2
        return frame
    provider.answer['tencent'] = halved
    assert daily_closes('SHA:600001', '2026-12-01', clock=at(EVENING)).gaps == ('2026-12-08',)
    assert daily_closes('SHA:600001', '2026-12-10', clock=at(EVENING)).gaps == ()


# -- memory ------------------------------------------------------------------------

def test_bars_are_kept_until_the_next_session_is_over(provider):
    first = daily_closes('SHA:600001', '2026-12-01', clock=at(NOON))
    first.frame.iloc[:] = 0                                                  # a caller's copy
    assert daily_closes('SHA:600001', '2025-03-03', '2026-06-30', clock=at(NOON)).frame['close'].min() > 0
    assert len(provider.calls) == 1                                          # another range, the same bars
    assert daily_closes('SHA:600001', '2026-12-01', clock=at(EVENING)).last_date == '2026-12-23'
    assert len(provider.calls) == 2
    daily_closes('SHA:600001', '2020-05-06', clock=at(EVENING))              # further back than what is there
    assert [call[2] for call in provider.calls] == ['2025-01-01', '2025-01-01', '2020-01-01']
    daily_closes('SHA:600001', '2026-12-01', clock=at(EVENING))
    assert len(provider.calls) == 3


def test_a_missing_last_session_is_asked_for_again_later(provider, monkeypatch):
    provider.answer['tencent'] = lambda start, end: bars(start, end, holidays=('2026-12-23',))
    assert daily_closes('SHA:600001', '2026-12-01', clock=at(EVENING)).last_date == '2026-12-22'
    daily_closes('SHA:600001', '2026-12-01', clock=at(EVENING))
    assert len(provider.calls) == 1
    monkeypatch.setattr(closes, 'RETRY_SECONDS', 0)
    provider.answer['tencent'] = bars
    assert daily_closes('SHA:600001', '2026-12-01', clock=at(EVENING)).last_date == '2026-12-23'


def test_a_failure_gives_a_dated_reason_and_is_remembered_for_a_minute(provider, monkeypatch):
    provider.answer.update(tencent=ConnectionError('secret detail'), eastmoney=ConnectionError('secret detail'))
    found = daily_closes('SHA:600001', '2026-12-01', clock=at(EVENING))
    assert found.frame is None and found.source is None and found.last_date is None
    assert found.reason == '腾讯财经：数据源连接失败（2026-12-23 16:45 尝试）'
    asked = len(provider.calls)
    assert daily_closes('SHA:600001', '2026-12-01', clock=at(EVENING)).reason == found.reason and len(provider.calls) == asked
    monkeypatch.setattr(closes, 'FAILED_SECONDS', 0)
    closes.forget()
    daily_closes('SHA:600001', '2026-12-01', clock=at(EVENING))
    provider.answer['tencent'] = bars
    assert daily_closes('SHA:600001', '2026-12-01', clock=at(EVENING)).frame is not None


def test_both_hong_kong_failures_are_named(provider):
    provider.answer.update(yahoo=TimeoutError(), tencent=ConnectionError(), eastmoney=ConnectionError())
    reason = daily_closes('HKG:1', '2026-12-01', clock=at(EVENING)).reason
    assert reason == '雅虎财经：数据源响应超时；腾讯财经：数据源连接失败（2026-12-23 16:45 尝试）'


def test_a_failed_refresh_keeps_the_earlier_bars_and_says_so(provider):
    daily_closes('NASDAQ:TEST', '2026-12-01', clock=at('2026-12-22 12:00'))
    provider.answer['yahoo'] = ConnectionError()
    found = daily_closes('NASDAQ:TEST', '2026-12-01', clock=at(EVENING))
    assert found.last_date == '2026-12-21' and found.reason is None
    assert '没有成功' in found.note and '2026-12-23 16:45' in found.note and '2026-12-22 12:00' in found.note
    assert daily_closes('NASDAQ:TEST', '2026-12-01', clock=at(EVENING)).note == found.note and len(provider.calls) == 2


def test_earlier_days_nobody_could_read_are_not_called_days_without_bars(provider):
    daily_closes('NASDAQ:TEST', '2026-12-01', clock=at(EVENING))                       # kept from 2025 on
    provider.answer['yahoo'] = ConnectionError()
    before = daily_closes('NASDAQ:TEST', '2024-03-01', '2024-12-31', clock=at(EVENING))
    assert before.frame is None and '连接失败' in before.reason and '没有日线' not in before.reason
    assert before.missing_before == '2025-01-01'
    across = daily_closes('NASDAQ:TEST', '2024-03-01', clock=at(EVENING))
    assert across.frame.index[0] == pd.Timestamp('2025-01-01') and across.reason is None
    assert across.missing_before == '2025-01-01' and '2025-01-01 之前的日线这次没有取到' in across.note
    assert daily_closes('NASDAQ:TEST', '2024-12-25', '2025-01-01', clock=at(EVENING)).frame is not None
    inside = daily_closes('NASDAQ:TEST', '2025-03-03', clock=at(EVENING))
    assert inside.missing_before is None and len(provider.calls) == 2                  # the failure is remembered
    # A listing that is younger than the range simply starts later.
    provider.answer['yahoo'] = lambda start, end: bars('2026-06-01', end)
    closes.forget()
    young = daily_closes('NASDAQ:TEST', '2024-03-01', clock=at(EVENING))
    assert young.missing_before is None and young.frame.index[0] == pd.Timestamp('2026-06-01')


def test_many_tickers_at_once_wait_for_a_free_slot(provider):
    provider.answer['yahoo'] = lambda start, end: time.sleep(0.2) or bars(start, end)
    names, found = [f'NASDAQ:TEST{letter}' for letter in 'ABCDEFGHIJ'], {}
    threads = [threading.Thread(target=lambda name=name: found.update({name: daily_closes(name, '2026-12-01', clock=at(EVENING))}))
               for name in names]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(20)
    assert len(found) == 10 and all(result.reason is None for result in found.values()) and len(provider.calls) == 10


def test_a_busy_provider_is_not_remembered_as_a_failure(provider, monkeypatch):
    monkeypatch.setattr(closes, 'BUSY_WAIT', 0)
    release = threading.Event()
    provider.answer['yahoo'] = lambda start, end: release.wait(10) and bars(start, end)
    pool = closes._pool(closes.YAHOO)
    threads = [threading.Thread(target=pool.call, args=(lambda: release.wait(10), 10)) for _ in range(pool.max_threads)]
    for thread in threads:
        thread.start()
    while pool.alive < pool.max_threads:
        time.sleep(0.01)
    assert BUSY_TEXT in daily_closes('NASDAQ:TEST', '2026-12-01', clock=at(EVENING)).reason
    release.set()
    for thread in threads:
        thread.join(10)
    assert daily_closes('NASDAQ:TEST', '2026-12-01', clock=at(EVENING)).last_date == '2026-12-22'


def test_a_provider_that_hangs_is_left_after_the_timeout(provider, monkeypatch):
    release = threading.Event()
    monkeypatch.setattr(closes, 'TIMEOUT', 0.2)
    provider.answer['yahoo'] = lambda start, end: release.wait(20) and bars(start, end)
    began = time.monotonic()
    found = daily_closes('NASDAQ:TEST', '2026-12-01', clock=at(EVENING))
    release.set()
    assert found.frame is None and '超时' in found.reason and time.monotonic() - began < 5


def test_one_request_per_ticker_is_on_its_way(provider):
    started, release = threading.Event(), threading.Event()

    def slowly(start, end):
        started.set()
        release.wait(10)
        return bars(start, end)
    provider.answer['yahoo'] = slowly
    found = []
    ask = lambda: found.append(daily_closes('NASDAQ:TEST', '2026-12-01', clock=at(EVENING)))
    threads = [threading.Thread(target=ask) for _ in range(5)]
    for thread in threads:
        thread.start()
    assert started.wait(10)
    release.set()
    for thread in threads:
        thread.join(10)
    assert len(found) == 5 and all(result.last_date == '2026-12-22' for result in found)
    assert len(provider.calls) == 1


def test_waiting_for_another_request_ends_too(provider, monkeypatch):
    monkeypatch.setattr(closes, 'TIMEOUT', -4.9)
    monkeypatch.setattr(closes, 'BUSY_WAIT', 0)
    closes._on_the_way['SHA:600001'] = threading.Event()        # a request that never returns
    try:
        assert BUSY_TEXT in daily_closes('SHA:600001', '2026-12-01', clock=at(EVENING)).reason
    finally:
        closes._on_the_way.clear()


def test_it_writes_no_file_of_its_own(provider, tmp_path):
    """The loader is replaced here: yfinance's own cache in the user's cache directory is not covered."""
    def files():
        return sorted(str(path) for path in tmp_path.rglob('*'))
    before = files()
    for ticker in ('SHA:600001', 'HKG:1', 'NASDAQ:TEST', 'IDX:000300', 'IDX:HSI', 'IDX:SPX'):
        assert daily_closes(ticker, '2026-01-01', clock=at(EVENING)).frame is not None
    provider.answer.update(tencent=ConnectionError(), eastmoney=ConnectionError(), yahoo=ConnectionError())
    closes.forget()
    assert daily_closes('SHA:600001', '2026-01-01', clock=at(EVENING)).frame is None
    assert files() == before == []


# -- demo mode ---------------------------------------------------------------------

def test_demo_mode_serves_invented_bars_and_asks_nobody(provider, tmp_path, monkeypatch):
    directory = tmp_path / 'portfolio'
    directory.mkdir()
    write_fake_quotes(directory, {'SHA:DEMO': {'price': '60', 'prev_close': '59.6', 'age_seconds': 3}}, now='2026-12-23T16:45:00+08:00')
    before = sorted(str(path) for path in tmp_path.rglob('*'))
    monkeypatch.setenv('PORTFOLIO_DIR', str(directory))
    monkeypatch.setenv('TRACKER_DEMO_MODE', '1')
    found = daily_closes('SHA:DEMO', '2026-12-01')
    assert found.demo is True and '虚构' in found.source and '虚构' in found.note and found.reason is None
    assert found.last_date == '2026-12-23' and found.on('2026-12-23')[1] == 60 and found.on('2026-12-22')[1] == Decimal('59.6')
    for ticker in closes.INDEX_NAMES:
        assert daily_closes(ticker, '2026-12-01').demo is True and '虚构' in closes.index_name(ticker)
    unknown = daily_closes('SHA:600001', '2026-12-01')
    assert unknown.frame is None and unknown.reason == closes.DEMO_UNKNOWN and unknown.demo is True
    # During the session the unfinished day is left out, as with a real provider.
    write_fake_quotes(directory, {'SHA:DEMO': {'price': '60', 'prev_close': '59.6', 'age_seconds': 3}}, now='2026-12-23T10:00:00+08:00')
    assert daily_closes('SHA:DEMO', '2026-12-01').last_date == '2026-12-22'
    assert provider.calls == [] and sorted(str(path) for path in tmp_path.rglob('*')) == before


def test_fake_quotes_without_a_script_have_no_bars(provider, monkeypatch):
    monkeypatch.setenv('TRACKER_QUOTE_SOURCE', 'fake')
    for ticker in ('SHA:DEMO', 'IDX:HSI'):
        assert daily_closes(ticker).frame is None
    assert provider.calls == []


def test_index_names_outside_the_demo(provider):
    assert [closes.index_name(ticker) for ticker in ('IDX:000300', 'IDX:HSI', 'IDX:SPX')] == ['沪深300', '恒生指数', '标普500']
