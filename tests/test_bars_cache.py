"""The bars kept in memory (``core.market.bars.CachedBarSource``): when the provider is asked, and what a failure serves.

Offline: a counting provider that invents bars on a clock the test moves. November 17, 2026 is a Tuesday.
"""
import asyncio
import threading
from datetime import date, datetime, timedelta

import pytest

from core.market.bars import (ADJUST_NONE, BarError, BarResult, CachedBarSource, FakeBarSource, LoaderBarSource,
                              get_bar_source, latest_session, set_bar_source)
from core.market.calendar import SHANGHAI, SessionClock
from core.market.instruments import parse

EVENING = '2026-11-17 18:00'
MORNING = '2026-11-17 10:00'
STEP = CachedBarSource.STEPS[0]


class Provider:
    """Answers with one bar per trading day up to the clock's own day; ``calls`` is what it was asked."""
    name = 'provider'

    def __init__(self, text):
        self.at(text)
        self.calls, self.fail, self.wait = [], None, None
        self.scale, self.provider, self.without = 1.0, 'akshare.stock_zh_a_hist', set()
        self.since = date(2020, 1, 1)

    def at(self, text):
        self.moment = datetime.fromisoformat(text).replace(tzinfo=SHANGHAI)

    def later(self, seconds):
        self.moment += timedelta(seconds=seconds)

    def now(self):
        return self.moment

    def source_label(self, ticker):
        return self.name

    def bar(self, clock, market, day):
        close = 10 + (day - date(2020, 1, 1)).days * .01
        if day == clock.local_date(market) and clock.close_settled(market, day) > self.moment:
            close += self.moment.minute / 100                       # still moving
        close = round(close * self.scale, 4)
        return {'date': day.isoformat(), 'open': close, 'high': close + .1, 'low': close - .1, 'close': close, 'volume': 1000.0}

    async def get_daily(self, ticker, days, adjust='qfq'):
        self.calls.append((ticker, days, adjust))
        if self.wait is not None:
            await asyncio.sleep(self.wait)
        if self.fail:
            raise BarError(self.fail, self.name)
        inst, clock = parse(ticker), SessionClock(self.now)
        day, found = clock.session_of(inst.market), []
        while len(found) < days and day >= self.since:
            if day.isoformat() not in self.without:
                found.append(self.bar(clock, inst.market, day))
            day = clock.previous_trading_day(inst.market, day)
        return BarResult(ticker=inst.ticker, source=self.provider, provider=self.provider, adjust=adjust,
                         currency=inst.currency, bars=found[::-1], coverage={}, market=inst.market,
                         fetched_at=self.moment.isoformat(timespec='seconds'))


def start(text):
    provider = Provider(text)
    return provider, CachedBarSource(provider, now=provider.now)


def ask(source, ticker='SHA:600001', days=60, adjust='qfq'):
    return asyncio.run(source.get_daily(ticker, days, adjust))


# -- when the provider is asked ----------------------------------------------------------------------

def test_a_second_request_in_the_same_session_asks_nobody():
    provider, source = start(EVENING)
    first = ask(source, days=60)
    assert first.cached is False and first.stale is False and len(first.bars) == 60
    provider.later(3 * 3600)
    again = ask(source, days=60)
    assert again.cached is True and again.stale is False and again.bars == first.bars
    assert again.fetched_at == first.fetched_at, 'the time is that of the reading, not of the answer'
    longer = ask(source, days=STEP)                    # another range of the same chart
    assert len(longer.bars) == STEP and longer.bars[-60:] == first.bars
    assert [call[1] for call in provider.calls] == [STEP]
    assert ask(source, days=5).coverage == {
        'first': '2026-11-11', 'last': '2026-11-17', 'rows': 5, 'requested_days': 5, 'requested_start': '2026-10-26',
        'requested_end': '2026-11-17', 'complete': True, 'latest_expected': '2026-11-17'}


def test_more_days_than_are_kept_are_fetched_once():
    provider, source = start(EVENING)
    ask(source, days=60)
    assert len(ask(source, days=800).bars) == 800 and len(ask(source, days=500).bars) == 500
    assert [call[1] for call in provider.calls] == [STEP, 800]


def test_what_a_caller_does_to_its_bars_stays_with_the_caller():
    _provider, source = start(EVENING)
    mine = ask(source)
    mine.bars[-1]['close'] = 0
    mine.bars.pop(0)
    mine.notes.append('mine')
    again = ask(source)
    assert len(again.bars) == 60 and again.bars[-1]['close'] > 0 and again.notes == []


def test_a_hong_kong_listing_is_one_series_however_it_is_written():
    provider, source = start(EVENING)
    assert ask(source, 'HKG:700').ticker == 'HKG:700' and ask(source, 'HKG:00700').ticker == 'HKG:00700'
    assert len(provider.calls) == 1


def test_each_adjustment_is_a_series_of_its_own():
    provider, source = start(EVENING)
    ask(source, 'IDX:000300', adjust=ADJUST_NONE)
    ask(source, 'IDX:000300', adjust='qfq')
    assert len(provider.calls) == 2


def test_the_running_day_is_read_again_after_a_minute_and_only_its_last_weeks():
    provider, source = start(MORNING)
    first = ask(source)
    assert first.bars[-1]['date'] == '2026-11-17' and first.coverage['latest_expected'] == '2026-11-16'
    provider.later(50)
    assert ask(source).cached is True and len(provider.calls) == 1
    provider.later(550)                                # 10:10
    second = ask(source)
    assert second.cached is False and len(provider.calls) == 2 and provider.calls[-1][1] < 40
    assert second.bars[-1]['close'] == pytest.approx(first.bars[-1]['close'] + .1)
    assert second.bars[:-1] == first.bars[:-1] and len(second.bars) == 60


def test_finished_sessions_are_kept_until_the_next_one_is_final():
    provider, source = start(EVENING)
    ask(source)
    provider.at('2026-11-18 08:50')                    # before the next session's first price
    assert ask(source).cached is True
    provider.at('2026-11-18 15:25')                    # closed, but its bar is not final before 15:30
    assert ask(source).bars[-1]['date'] == '2026-11-18'
    provider.at('2026-11-18 15:31')
    after = ask(source)
    assert after.cached is False and after.bars[-1]['date'] == after.coverage['latest_expected'] == '2026-11-18'
    assert len(provider.calls) == 3
    provider.at('2026-11-19 08:00')
    assert ask(source).cached is True and len(provider.calls) == 3


def test_a_weekend_asks_nobody():
    provider, source = start('2026-11-20 20:00')       # a Friday
    ask(source)
    provider.at('2026-11-22 12:00')
    assert ask(source).cached is True and len(provider.calls) == 1


def test_new_york_goes_by_its_own_clock():
    provider, source = start('2026-11-17 12:00')       # the evening of the 16th in New York
    assert ask(source, 'NASDAQ:TEST').coverage['latest_expected'] == '2026-11-16'
    provider.at('2026-11-17 21:00')                    # half an hour before New York opens
    assert ask(source, 'NASDAQ:TEST').cached is True
    provider.at('2026-11-17 23:00')
    assert ask(source, 'NASDAQ:TEST').bars[-1]['date'] == '2026-11-17' and len(provider.calls) == 2


def test_two_first_requests_at_once_make_one_call():
    provider, source = start(EVENING)
    provider.wait = .02

    async def both():
        return await asyncio.gather(source.get_daily('HKG:700', 60), source.get_daily('HKG:00700', 90))

    short, long = asyncio.run(both())
    assert len(provider.calls) == 1 and len(short.bars) == 60 and len(long.bars) == 90
    assert short.cached is False and long.cached is False


def test_requests_of_two_threads_share_one_call():
    provider, source = start(EVENING)
    provider.wait, found = .1, []
    threads = [threading.Thread(target=lambda: found.append(ask(source))) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(5)
    assert len(found) == 4 and len(provider.calls) == 1 and all(result.bars == found[0].bars for result in found)


def test_a_reader_that_goes_away_does_not_stop_the_request_for_the_others():
    provider, source = start(EVENING)
    provider.wait = .05

    async def leave():
        first = asyncio.ensure_future(source.get_daily('SHA:600001', 60))
        second = asyncio.ensure_future(source.get_daily('SHA:600001', 60))
        await asyncio.sleep(.01)
        first.cancel()
        return await second

    assert len(asyncio.run(leave()).bars) == 60 and len(provider.calls) == 1


def test_a_request_cut_off_by_a_closing_loop_leaves_nothing_behind():
    provider, source = start(EVENING)
    provider.wait = 5

    async def give_up():
        await asyncio.wait_for(source.get_daily('SHA:600001', 60), .01)

    with pytest.raises(asyncio.TimeoutError):
        asyncio.run(give_up())
    provider.wait = None
    assert len(ask(source).bars) == 60, 'nobody waits for the request that was cut off'


def test_only_so_many_series_are_kept(monkeypatch):
    monkeypatch.setattr(CachedBarSource, 'KEPT', 2)
    provider, source = start(EVENING)
    for code in ('600001', '600002', '600003', '600001'):
        ask(source, 'SHA:' + code)
    assert len(provider.calls) == 4 and len(source._kept) == 2


# -- a history that changed --------------------------------------------------------------------------

def test_a_finished_session_that_changed_fetches_the_whole_series_again():
    provider, source = start(EVENING)
    before = ask(source)
    provider.at('2026-11-18 18:00')
    provider.scale = .97                               # a dividend: every earlier adjusted price moves
    after = ask(source)
    assert [call[1] for call in provider.calls][0] == STEP and provider.calls[1][1] < 40 and provider.calls[2][1] == STEP
    assert len(provider.calls) == 3
    clock = SessionClock(provider.now)
    assert all(bar == provider.bar(clock, 'CN', date.fromisoformat(bar['date'])) for bar in after.bars)
    assert after.bars[-2]['close'] == pytest.approx(before.bars[-1]['close'] * .97, abs=1e-3)
    assert ask(source).cached is True and len(provider.calls) == 3


def test_a_session_that_is_gone_or_new_in_the_past_fetches_the_whole_series_again():
    provider, source = start(EVENING)
    provider.without = {'2026-11-12'}
    assert '2026-11-12' not in [bar['date'] for bar in ask(source).bars]
    provider.at('2026-11-18 18:00')
    provider.without = set()
    assert '2026-11-12' in [bar['date'] for bar in ask(source).bars] and len(provider.calls) == 3


def test_float_noise_is_not_a_change():
    provider, source = start(EVENING)
    ask(source)
    provider.at('2026-11-18 18:00')
    provider.scale = 1.000004
    ask(source)
    assert len(provider.calls) == 2


def test_two_providers_are_never_mixed_in_one_series():
    provider, source = start(EVENING)
    ask(source)
    provider.at('2026-11-18 18:00')
    provider.provider = 'akshare.stock_zh_a_hist_tx'
    after = ask(source)
    assert after.provider == 'akshare.stock_zh_a_hist_tx' and provider.calls[-1][1] == STEP and len(provider.calls) == 3


def test_a_long_pause_between_two_readings_still_meets():
    provider, source = start('2026-08-03 18:00')
    ask(source)
    provider.at(EVENING)
    after = ask(source, days=STEP)
    days = [bar['date'] for bar in after.bars]
    assert len(provider.calls) == 2 and len(days) == STEP == len(set(days)) and days == sorted(days)
    assert provider.calls[1][1] > 100


# -- a provider that fails ---------------------------------------------------------------------------

def test_kept_bars_are_served_with_their_date_when_every_provider_fails():
    provider, source = start(EVENING)
    kept = ask(source)
    provider.at('2026-11-18 18:00')
    provider.fail = '日线获取失败：数据源连接失败'
    stale = ask(source)
    assert stale.stale is True and stale.cached is True and stale.bars == kept.bars
    assert stale.fetched_at == kept.fetched_at == '2026-11-17T18:00:00+08:00'
    assert stale.coverage['last'] == '2026-11-17' and stale.coverage['latest_expected'] == '2026-11-18'
    assert stale.notes == ['最近一次更新没有成功（日线获取失败：数据源连接失败），以下是 2026-11-17 18:00 取得的日线。']
    provider.later(30)
    assert ask(source).stale is True and len(provider.calls) == 2, 'a failing provider is left alone for a minute'
    provider.later(31)
    provider.fail = None
    again = ask(source)
    assert again.stale is False and again.notes == [] and again.bars[-1]['date'] == '2026-11-18'


def test_a_slow_provider_does_not_hide_the_bars_that_are_kept(monkeypatch):
    monkeypatch.setattr(CachedBarSource, 'PATIENCE', .02)
    provider, source = start(EVENING)
    provider.wait = .05
    kept = ask(source)                                 # nothing is kept yet: it is waited for
    provider.at('2026-11-18 18:00')
    provider.wait = .1

    async def slow():
        late = await source.get_daily('SHA:600001', 60)
        await asyncio.sleep(.2)
        return late, await source.get_daily('SHA:600001', 60)

    late, after = asyncio.run(slow())
    assert late.stale is True and late.cached is True and late.bars == kept.bars
    assert late.notes == ['最近一次更新还没有返回，以下是 2026-11-17 18:00 取得的日线。']
    assert after.stale is False and after.cached is True and after.bars[-1]['date'] == '2026-11-18'
    assert len(provider.calls) == 2, 'its answer was kept for the next reader'


def test_a_provider_that_is_days_behind_does_not_take_kept_sessions_away():
    provider, source = start(EVENING)
    kept = ask(source)
    provider.at('2026-11-18 18:00')
    provider.provider, provider.without = 'yfinance', {'2026-11-16', '2026-11-17', '2026-11-18'}
    behind = ask(source)
    assert behind.stale is True and behind.bars == kept.bars and behind.provider == kept.provider
    assert '数据源这次只给到 2026-11-13' in behind.notes[-1] and len(provider.calls) == 2
    provider.later(61)
    longer = ask(source, days=800)                     # three years are worth more than the last two days
    assert len(longer.bars) == 800 and longer.provider == 'yfinance' and longer.stale is False
    assert longer.coverage['last'] == '2026-11-13' and longer.coverage['latest_expected'] == '2026-11-18'


def test_another_provider_s_much_shorter_answer_does_not_cut_the_series():
    provider, source = start(EVENING)
    kept = ask(source, days=STEP)
    provider.at('2026-11-18 18:00')
    provider.provider, provider.since = 'akshare.stock_zh_a_hist_tx', date(2026, 6, 1)
    short = ask(source, days=STEP)
    assert short.stale is True and short.bars == kept.bars and short.provider == kept.provider
    assert '只给了' in short.notes[-1] and f'{STEP} 根' in short.notes[-1]
    # A few days fewer are another provider's calendar, and more bars than before are welcome.
    provider.later(61)
    provider.since = date(2020, 1, 1)
    provider.without = {'2026-10-12', '2026-10-13'}
    assert ask(source, days=STEP).stale is False and ask(source).provider == 'akshare.stock_zh_a_hist_tx'
    # Its own correction counts.
    provider.at('2026-11-19 18:00')
    provider.since, provider.without, provider.scale = date(2026, 6, 1), set(), .97
    assert ask(source, days=STEP).stale is False


def test_a_failure_with_nothing_kept_is_raised_and_the_next_request_tries_again():
    provider, source = start(EVENING)
    provider.fail = '数据源超时（30 秒）'
    with pytest.raises(BarError) as caught:
        ask(source)
    assert str(caught.value) == '数据源超时（30 秒）' and caught.value.source == 'provider'
    provider.fail = None
    assert ask(source).stale is False and len(provider.calls) == 2


def test_a_shared_failure_reaches_every_reader():
    provider, source = start(EVENING)
    provider.wait, provider.fail = .02, '数据源出错'

    async def both():
        return await asyncio.gather(*(source.get_daily('SHA:600001', 60) for _ in range(3)), return_exceptions=True)

    assert [str(found) for found in asyncio.run(both())] == ['数据源出错'] * 3 and len(provider.calls) == 1


def test_a_failed_request_for_more_days_does_not_call_the_newest_ones_stale():
    provider, source = start(EVENING)
    ask(source)
    provider.fail = '数据源出错'
    long = ask(source, days=800)
    assert long.stale is False and len(long.bars) == STEP and long.coverage['complete'] is False
    assert long.notes == ['更早的日线这次没有取到（数据源出错）。']
    assert ask(source, days=60).stale is False


def test_a_morning_s_bar_is_not_passed_off_as_that_day_s():
    provider, source = start(MORNING)
    assert ask(source).bars[-1]['date'] == '2026-11-17'
    provider.fail = '数据源出错'
    provider.at('2026-11-17 14:00')
    midday = ask(source)
    assert midday.stale is True and midday.bars[-1]['date'] == '2026-11-17', 'the session is still under way'
    provider.at('2026-11-17 18:00')
    evening = ask(source)
    assert evening.stale is True and evening.bars[-1]['date'] == '2026-11-16'
    assert evening.coverage['latest_expected'] == '2026-11-17'


def test_a_missing_latest_session_is_asked_for_again_after_ten_minutes():
    provider, source = start(EVENING)
    provider.without = {'2026-11-17'}
    first = ask(source)
    assert first.stale is False and first.coverage['last'] == '2026-11-16' and first.coverage['latest_expected'] == '2026-11-17'
    provider.later(300)
    assert ask(source).cached is True
    provider.later(301)
    provider.without = set()
    assert ask(source).bars[-1]['date'] == '2026-11-17' and len(provider.calls) == 2


# -- the rules it rests on ---------------------------------------------------------------------------

@pytest.mark.parametrize('market', ['CN', 'HK', 'US'])
def test_a_bar_is_final_when_the_backtests_say_so(market):
    from core.market.closes import _last_over
    moment = datetime(2026, 11, 13, 0, 5, tzinfo=SHANGHAI)
    while moment < datetime(2026, 11, 30, tzinfo=SHANGHAI):    # with a weekend, Thanksgiving and an early close
        clock = SessionClock(lambda: moment)
        assert latest_session(clock, market) == _last_over(clock, market), moment
        moment += timedelta(minutes=25)


def test_the_app_keeps_the_loader_s_bars():
    set_bar_source(None)
    try:
        source = get_bar_source()
        assert isinstance(source, CachedBarSource) and isinstance(source._source, LoaderBarSource)
        assert get_bar_source() is source and 'stock_hk_hist' in source.source_label('HKG:700')
    finally:
        set_bar_source(None)


def test_an_unreadable_ticker_is_refused_without_a_call():
    source = CachedBarSource(FakeBarSource({}))
    with pytest.raises(BarError):
        ask(source, '600519')
    assert source._source.calls == []
