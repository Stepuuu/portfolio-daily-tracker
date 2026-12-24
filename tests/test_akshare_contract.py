"""The akshare functions the application calls exist in the installed akshare and take the arguments it passes.

akshare renames functions and arguments between minor releases (1.20 broke A-share and Hong Kong daily bars and the
announcements of a published release that way), and every caller here turns such a failure into "no data". This test
is what says it out loud. It reads signatures only and never touches the network."""
import inspect

import pytest

from backtesting.data import loader
from core.market import search
from providers.market_data import akshare_provider as quotes
from providers.news import cn_news_provider as news

ak = pytest.importorskip('akshare')

BARS = dict(symbol='600519', period='daily', start_date='20260101', end_date='20261231')
DAILY = {'stock_zh_a_hist': {**BARS, 'adjust': 'qfq'}, 'stock_hk_hist': {**BARS, 'adjust': 'qfq'},
         'fund_etf_hist_em': {**BARS, 'adjust': 'qfq'}, 'index_zh_a_hist': BARS}


def takes(name, **arguments):
    function = getattr(ak, name, None)
    assert callable(function), f'akshare {ak.__version__} has no {name}'
    inspect.signature(function).bind(**arguments)


@pytest.mark.parametrize('name', sorted(DAILY))
def test_daily_bars(name):
    takes(name if hasattr(ak, name) else loader.AKSHARE_RENAMED.get(name, name), **DAILY[name])


def test_the_second_source_of_daily_bars():
    takes('stock_zh_a_hist_tx', symbol='sh600519', start_date='20260101', end_date='20261231', adjust='qfq')


def test_index_members():
    takes('index_stock_cons_weight_csindex', symbol='000300')


@pytest.mark.parametrize('spec', search.LISTS.values(), ids=lambda spec: spec.function)
def test_name_lists_of_the_search(spec):
    takes(spec.function)


def test_news_and_announcements():
    takes('stock_news_em', symbol='600519')
    takes('stock_individual_notice_report',
          **news.notice_arguments(ak.stock_individual_notice_report, '600519', '20260101', '20261231'))


def test_flash_and_market_breadth():
    takes(next((name for name in news.FLASH_FUNCTIONS if hasattr(ak, name)), news.FLASH_FUNCTIONS[0]), symbol='全部')
    for name in ('stock_market_activity_legu', 'stock_board_industry_name_em', 'stock_board_concept_name_em'):
        takes(name)


def test_quotes_of_stocks_and_indices():
    takes('stock_zh_a_spot_em')
    name = next((name for name in quotes.INDEX_FUNCTIONS if hasattr(ak, name)), quotes.INDEX_FUNCTIONS[0])
    for series in ('上证系列指数', '深证系列指数'):
        takes(name, symbol=series)
