"""Price history, indicators and the chart's bars state the provider, adjustment, volume unit and
session state that are TRUE for the instrument, with only the upstream stubbed.

The real ``DataLoader`` runs; ``akshare`` and ``yfinance`` are fake modules, and Tencent, Yahoo's chart address and the sources
of the dividends are ``tests/fake_market.py``.
"""
import asyncio
import sys
import types
from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest

from core.agent_tools import market_tools
from backtesting.data.loader import DataLoader
from core.market.bars import ADJUST_NONE, BarError, LoaderBarSource, set_bar_source
from tests.fake_market import FakeMarket, a_event, rows_of, yahoo_answer

SHANGHAI = timezone(timedelta(hours=8))


def run(coroutine):
    return asyncio.run(coroutine)


def at(day, hour, minute=0):
    return lambda: datetime(2026, 11, day, hour, minute, tzinfo=SHANGHAI)


def em_frame(last='2026-11-17', rows=300, volume=1000):
    days = pd.bdate_range(end=last, periods=rows)
    return pd.DataFrame({
        '日期': [d.strftime('%Y-%m-%d') for d in days], '开盘': 10.0, '最高': 10.5, '最低': 9.5, '收盘': 10.2,
        '成交量': float(volume), '成交额': 1.0e7, '涨跌幅': 0.1, '涨跌额': 0.01, '换手率': 0.5})


def yahoo_frame(last='2026-11-17', rows=300, volume=1000):
    days = pd.bdate_range(end=last, periods=rows)
    return pd.DataFrame({'Open': 10.0, 'High': 10.5, 'Low': 9.5, 'Close': 10.2, 'Volume': float(volume)},
                        index=pd.DatetimeIndex(days, name='Date'))


class Upstream(types.SimpleNamespace):
    """Another ``last`` day or ``volume`` is another answer of every source."""

    def __setattr__(self, name, value):
        super().__setattr__(name, value)
        if name in ('last', 'volume', 'fill') and hasattr(self, 'fill'):
            self.fill()


@pytest.fixture
def upstream(monkeypatch):
    """Fake akshare and yfinance; ``calls`` records which function got which arguments."""
    DataLoader.eastmoney_pause.reset()
    state = Upstream(calls=[], last='2026-11-17', volume=1000, eastmoney=True)

    def em(name):
        def function(**kwargs):
            state.calls.append((name, kwargs))
            if not state.eastmoney:
                raise ConnectionError('dropped')
            return em_frame(state.last, volume=state.volume)
        return function

    akshare = types.ModuleType('akshare')
    for name in ('stock_zh_a_hist', 'fund_etf_hist_em', 'stock_hk_hist', 'index_zh_a_hist'):
        setattr(akshare, name, em(name))

    def shares(name):
        def function(**kwargs):
            state.calls.append((name, kwargs))
            columns = {'日期': 'date', '开盘': 'open', '最高': 'high', '最低': 'low', '收盘': 'close', '成交量': 'volume'}
            return em_frame(state.last, volume=state.volume).rename(columns=columns)[list(columns.values())]
        return function

    akshare.stock_zh_a_hist_tx = shares('stock_zh_a_hist_tx')

    def index_bars(code, start, end):
        state.calls.append(('tencent.newfqkline', {'code': code}))
        frame = em_frame(state.last, volume=state.volume)
        return list(zip(frame['日期'], frame['开盘'], frame['最高'], frame['最低'], frame['收盘'], frame['成交量'], frame['成交额']))
    monkeypatch.setattr('core.market.tencent_bars.index_bars', index_bars)
    state.market = FakeMarket(monkeypatch)
    state.market.exchanges['AAPL'] = 'OQ'

    def fill():
        """Tencent and Yahoo have the bars up to ``last``; ``volume`` is in Tencent's unit."""
        days = [day.strftime('%Y-%m-%d') for day in pd.bdate_range(end=state.last, periods=300)]
        prices = dict(close=10.2, open=10.0, high=10.5, low=9.5)
        rows = rows_of(days, volume=state.volume, **prices)
        state.market.tencent.update({symbol: rows for symbol in ('sh510300', 'sz000001', 'hk00700', 'usAAPL.OQ', 'hkHSI', 'us.INX')})
        state.market.yahoo['AAPL'] = yahoo_answer('AAPL', [(day, 10.0, 10.5, 9.5, 10.2, float(state.volume)) for day in days])
    state.fill = fill
    yfinance = types.ModuleType('yfinance')

    def download(symbol, **kwargs):
        state.calls.append(('yfinance.download', dict(kwargs, symbol=symbol)))
        return yahoo_frame(state.last, volume=state.volume)

    yfinance.download = download
    monkeypatch.setitem(sys.modules, 'akshare', akshare)
    monkeypatch.setitem(sys.modules, 'yfinance', yfinance)
    yield state
    set_bar_source(None)
    DataLoader.eastmoney_pause.reset()


def history(ticker, now, days=10):
    set_bar_source(LoaderBarSource(now=now))
    return run(market_tools.get_price_history(ticker, days))


def test_hong_kong_stock_during_hong_kong_trading_hours(upstream):
    """The reviewer's case: HKG:700 at 15:30 Shanghai, bar of today, exchange still open."""
    upstream.volume = 5_000_000
    out = history('HKG:700', at(17, 15, 30))
    assert 'error' not in out, out
    assert '腾讯财经' in out['source'] and 'yfinance' not in out['source']
    assert out['provider'] == 'tencent.newfqkline'
    assert out['adjust'] == 'qfq' and out['currency'] == 'HKD' and out['market'] == 'HK'
    assert out['data_date'] == '2026-11-17' and out['last_bar_provisional'] is True
    assert ('tencent', 'hk00700', '') in upstream.market.asked and upstream.calls == [], 'the traded prices, from Tencent'
    assert out['rows'][-1][5] == 5_000_000.0 and out['units']['volume'] == '股'
    # Changed with the HK/US tables: Hong Kong's 2026 calendar is known, so there is no weekday-only note.
    assert not any('工作日' in note for note in out['notes'])
    assert out['calendar'] == 'calendar'


def test_hong_kong_session_states(upstream):
    assert history('HKG:700', at(17, 12, 30))['last_bar_provisional'] is True       # lunch break: bar incomplete
    assert history('HKG:700', at(17, 16, 30))['last_bar_provisional'] is False      # closed since 16:00
    upstream.last = '2026-11-16'
    assert history('HKG:700', at(17, 15, 30))['last_bar_provisional'] is False      # last bar is not today's


def test_a_hong_kong_bar_stays_provisional_until_the_closing_auction_has_ended(upstream):
    # HKEX: continuous trading ends at 16:00, the closing auction session closes
    # at random between 16:08 and 16:10. Codex re-review: 16:06 was reported final.
    assert history('HKG:700', at(17, 16, 6))['last_bar_provisional'] is True
    assert history('HKG:700', at(17, 16, 9))['last_bar_provisional'] is True
    assert history('HKG:700', at(17, 16, 12))['last_bar_provisional'] is False


def test_mainland_and_new_york_bars_are_final_at_their_closing_auctions(upstream):
    # The mainland closing call auction runs 14:57-15:00; New York's closing auctions run at 16:00.
    # Changed with the 2026-11-18 observations: New York's official closes reach the providers minutes after
    # the bell, so its bar is final when its close has settled, at 16:30 (calendar.SessionClock.close_settled).
    assert history('SHE:000001', at(17, 14, 59))['last_bar_provisional'] is True
    assert history('SHE:000001', at(17, 15, 0))['last_bar_provisional'] is False
    upstream.last = '2026-11-16'
    assert history('NASDAQ:AAPL', at(17, 4, 59))['last_bar_provisional'] is True     # 15:59 in New York
    assert history('NASDAQ:AAPL', at(17, 5, 0))['last_bar_provisional'] is True      # 16:00: not settled yet
    assert history('NASDAQ:AAPL', at(17, 5, 29))['last_bar_provisional'] is True
    assert history('NASDAQ:AAPL', at(17, 5, 30))['last_bar_provisional'] is False    # 16:30 in New York


def test_hong_kong_is_not_judged_by_the_mainland_close(upstream):
    # 15:30 Shanghai: the mainland has closed (15:00) but Hong Kong has not (16:00)
    assert history('HKG:700', at(17, 15, 30))['last_bar_provisional'] is True
    assert history('SHE:000001', at(17, 15, 30))['last_bar_provisional'] is False


def test_a_year_without_a_table_is_weekday_only_and_says_so(upstream):
    upstream.last = '2028-11-14'
    out = history('HKG:700', lambda: datetime(2028, 11, 14, 15, 30, tzinfo=SHANGHAI))
    assert out['calendar'] == 'weekday_only' and any('工作日' in note for note in out['notes'])
    assert out['last_bar_provisional'] is True


def test_an_early_close_day_bar_is_final_after_the_early_close(upstream):
    # Hong Kong's Christmas Eve half day ends at 12:00, not 16:00.
    upstream.last = '2026-12-24'
    half_day = lambda hour, minute: (lambda: datetime(2026, 12, 24, hour, minute, tzinfo=SHANGHAI))
    assert history('HKG:700', half_day(11, 0))['last_bar_provisional'] is True
    assert history('HKG:700', half_day(12, 1))['last_bar_provisional'] is True        # closing auction session
    assert history('HKG:700', half_day(12, 9))['last_bar_provisional'] is True        # random close 12:08-12:10
    assert history('HKG:700', half_day(12, 11))['last_bar_provisional'] is False
    assert history('HKG:700', half_day(12, 30))['last_bar_provisional'] is False
    # New York closes at 13:00 on the day after Thanksgiving: 02:00 Saturday in Shanghai.
    upstream.last = '2026-11-27'
    friday = history('NASDAQ:AAPL', lambda: datetime(2026, 11, 28, 1, 30, tzinfo=SHANGHAI))
    assert friday['data_date'] == '2026-11-27' and friday['last_bar_provisional'] is True
    unsettled = history('NASDAQ:AAPL', lambda: datetime(2026, 11, 28, 2, 12, tzinfo=SHANGHAI))   # 13:12 New York
    assert unsettled['last_bar_provisional'] is True, 'closed at 13:00, settled at 13:30'
    assert history('NASDAQ:AAPL', lambda: datetime(2026, 11, 28, 2, 30, tzinfo=SHANGHAI))['last_bar_provisional'] is False


def test_etf_uses_the_etf_endpoint_and_fund_share_units(upstream):
    upstream.volume = 20_000                       # lots of 100 units, converted by the loader
    out = history('SHA:510300', at(17, 15, 30))
    assert 'error' not in out, out
    assert '腾讯财经' in out['source'] and out['provider'] == 'tencent.newfqkline'
    assert out['adjust'] == 'qfq' and out['market'] == 'CN'
    assert ('tencent', 'sh510300', '') in upstream.market.asked
    assert out['rows'][-1][5] == 2_000_000.0 and out['units']['volume'] == '份'
    assert out['last_bar_provisional'] is False and out['calendar'] == 'calendar'
    assert not any('工作日' in note for note in out['notes']), 'the 2026 mainland holiday table is known'
    assert history('SHA:510300', at(17, 10, 30))['last_bar_provisional'] is True


def test_a_share_stock_endpoint_and_volume_in_shares(upstream):
    upstream.volume = 1000
    out = history('SHE:000001', at(17, 10, 30))
    assert '腾讯财经' in out['source'] and out['provider'] == 'tencent.newfqkline'
    assert out['adjust'] == 'qfq' and out['rows'][-1][5] == 100_000.0 and out['units']['volume'] == '股'
    assert out['last_bar_provisional'] is True and out['currency'] == 'CNY'


def test_us_ticker_uses_yahoo_and_new_york_hours(upstream):
    open_now = history('NASDAQ:AAPL', at(17, 22, 30))                 # 09:30 in New York
    assert 'yfinance' in open_now['source'] and open_now['provider'] == 'yfinance.unsplit'
    assert open_now['adjust'] == 'qfq' and open_now['currency'] == 'USD' and open_now['market'] == 'US'
    assert ('yahoo', 'AAPL') in upstream.market.asked
    assert open_now['last_bar_provisional'] is True and open_now['units']['volume'] == '股'
    assert open_now['calendar'] == 'calendar' and not any('工作日' in note for note in open_now['notes'])
    upstream.last = '2026-11-16'
    closed = history('NASDAQ:AAPL', at(17, 6, 0))                      # 17:00 on the 16th in New York
    assert closed['data_date'] == '2026-11-16' and closed['last_bar_provisional'] is False


def test_indicators_report_the_same_provenance_and_units(upstream):
    set_bar_source(LoaderBarSource(now=at(17, 15, 30)))
    out = run(market_tools.get_indicators('SHA:510300', ['volume_ma_20', 'obv', 'sma_5'], 3))
    assert 'error' not in out, out
    assert '腾讯财经' in out['source'] and out['provider'] == 'tencent.newfqkline'
    assert out['units']['volume_ma_20'].startswith('份') and out['units']['obv'].startswith('份')
    assert out['units']['sma_5'].startswith('价格')
    hk = run(market_tools.get_indicators('HKG:700', ['sma_5'], 3))
    assert '腾讯财经' in hk['source'] and hk['adjust'] == 'qfq' and hk['last_bar_provisional'] is True
    assert hk['market'] == 'HK' and hk['calendar'] == 'calendar' and not any('工作日' in note for note in hk['notes'])


def test_source_label_before_a_fetch_names_the_endpoint_the_ticker_will_use(upstream):
    source = LoaderBarSource(now=at(17, 15, 30))
    for ticker in ('SHA:510300', 'HKG:700', 'SHE:000001'):
        assert source.source_label(ticker) == 'tencent.newfqkline（腾讯财经）'
    assert source.source_label('NASDAQ:AAPL') == 'sina.us_daily（新浪财经美股）'


class Stub:
    def __init__(self, frame):
        self.frame = frame

    def get_daily(self, symbol, start, end, adjust='qfq'):
        return self.frame


def stub_frame(**attrs):
    days = pd.bdate_range(end='2026-11-16', periods=40)
    frame = pd.DataFrame({'open': 10.0, 'high': 10.5, 'low': 9.5, 'close': 10.2, 'volume': 1000.0}, index=days)
    frame.attrs.update(attrs)
    return frame


def test_provider_comes_from_the_loader_result_not_from_the_market():
    source = LoaderBarSource(lambda: Stub(stub_frame(source='akshare.fund_etf_hist_em', volume_unit='shares')),
                             now=at(17, 9, 0))
    result = run(source.get_daily('SHE:000001', 10))        # an A-share ticker, but the loader says: ETF endpoint
    assert result.provider == 'akshare.fund_etf_hist_em' and 'fund_etf_hist_em' in result.source


def test_an_undeclared_provider_is_routed_by_the_loader_table_and_said_so():
    result = run(LoaderBarSource(lambda: Stub(stub_frame()), now=at(17, 9, 0)).get_daily('SHA:510300', 10))
    assert result.provider == 'akshare.fund_etf_hist_em'
    assert any('未声明' in note for note in result.notes)


@pytest.mark.parametrize('attrs', [{'source': 'somewhere.else'}, {'source': 'yfinance', 'volume_unit': 'lots'}])
def test_unknown_provider_or_volume_unit_is_an_error_not_a_guess(attrs):
    with pytest.raises(BarError):
        run(LoaderBarSource(lambda: Stub(stub_frame(**attrs)), now=at(17, 9, 0)).get_daily('SHA:600519', 10))


# -- indices, and the fallbacks' labels -------------------------------------------------------------

@pytest.mark.parametrize('ticker, asked, provider, currency', [
    ('IDX:000300', '000300', 'akshare.index_zh_a_hist', 'CNY'), ('IDX:399006', '399006', 'akshare.index_zh_a_hist', 'CNY'),
    ('IDX:HSI', 'hkHSI', 'tencent.newfqkline', 'HKD'), ('IDX:SPX', 'us.INX', 'tencent.newfqkline', 'USD')])
def test_an_index_has_levels_and_says_where_they_come_from(upstream, ticker, asked, provider, currency):
    upstream.fill()
    result = run(LoaderBarSource(now=at(17, 18, 0)).get_daily(ticker, 10, ADJUST_NONE))
    if currency == 'CNY':
        name, kwargs = upstream.calls[-1]
        assert (name, kwargs['symbol']) == ('index_zh_a_hist', asked) and kwargs.get('adjust', '') == ''
    else:
        assert upstream.calls == [] and {call for call in upstream.market.asked} == {('tencent', asked, '')}, 'and nobody else, Yahoo least of all'
    assert result.provider == provider and provider.split('.')[-1] in result.source and result.currency == currency
    assert result.adjust == ADJUST_NONE and result.volume_label == '股' and len(result.bars) == 10


def test_a_mainland_index_falls_back_to_tencent_and_says_so(upstream):
    upstream.eastmoney = False
    result = run(LoaderBarSource(now=at(17, 18, 0)).get_daily('IDX:000300', 10, ADJUST_NONE))
    assert upstream.calls[-1] == ('tencent.newfqkline', {'code': '000300'})
    assert result.source.endswith('（腾讯财经）') and result.adjust == ADJUST_NONE and result.volume_label == '股'


def test_an_adjusted_index_and_a_stock_without_adjustment_are_refused_before_any_call(upstream):
    source = LoaderBarSource(now=at(17, 18, 0))
    with pytest.raises(BarError, match='前复权'):
        run(source.get_daily('SHA:600519', 10, ADJUST_NONE))
    with pytest.raises(BarError, match='指数'):                      # what the agent's tools ask for
        run(source.get_daily('IDX:000300', 10))
    assert upstream.calls == []


@pytest.mark.parametrize('silent, provider', [(set(), 'tencent.newfqkline'), ({'tencent'}, 'akshare.fund_etf_hist_em')])
def test_a_fund_counts_its_units_whoever_answers(upstream, silent, provider):
    upstream.market.silent |= silent
    out = history('SHA:510300', at(17, 15, 30))
    assert out['provider'] == provider and out['units']['volume'] == '份'
    assert history('SHE:000001', at(17, 15, 30))['units']['volume'] == '股'


# -- the adjustment is ours --------------------------------------------------------------------------

def test_a_chart_is_adjusted_with_the_dividends_and_ends_at_the_traded_price(upstream):
    """10派20元: a holder got 2.00 a share, so the price of 10.20 before it is worth 8.20 after it."""
    days = [day.strftime('%Y-%m-%d') for day in pd.bdate_range(end='2026-11-17', periods=300)]
    closes = [10.2 if day < '2026-11-13' else 8.2 for day in days]
    upstream.market.tencent['sz000001'] = rows_of(days, close=closes, volume=1000, events=a_event('2026-11-13', '10派20元'))
    upstream.market.sina['sz000001'] = {'2026-11-13': 10.2 / 8.2}
    out = history('SHE:000001', at(17, 18, 0))
    assert out['adjust'] == 'qfq' and {row[4] for row in out['rows']} == {8.2}


def test_without_the_dividends_a_chart_shows_the_traded_prices_and_says_so(upstream):
    from core.market.bars import ADJUST_QFQ
    upstream.market.silent |= {'sina', 'eastmoney', 'yahoo'}             # nobody tells the dividends of a US stock
    result = run(LoaderBarSource(now=at(17, 18, 0)).get_daily('NASDAQ:AAPL', 10, ADJUST_QFQ))
    assert result.adjust == ADJUST_NONE and result.unadjusted and len(result.bars) == 10
    assert result.provider == 'tencent.newfqkline' and any('不复权' in note for note in result.notes)
    out = history('NASDAQ:AAPL', at(17, 18, 0))
    assert out['adjust'] == 'none' and '真实成交价' in out['adjust_note'], out
