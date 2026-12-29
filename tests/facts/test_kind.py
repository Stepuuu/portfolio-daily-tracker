"""``core.facts.kind``: a company, a fund, or perhaps a fund."""
import pytest

from core.facts.kind import kind_of
from core.facts.model import SOURCE_NOTICES, Cover, Notice

NO_RESULTS = [Notice('HKG:02800', SOURCE_NOTICES, 'AN1', '翌日披露报表', (), None, None, '2026-12-01', None, 'N', 3),
              Notice('HKG:02800', SOURCE_NOTICES, 'AN2', '分派公告', (), None, None, '2026-12-02', None, 'D', 1)]
RESULTS = [*NO_RESULTS, Notice('HKG:00823', SOURCE_NOTICES, 'AN3', '中期业绩公告', (), None, None, '2026-11-12', None, 'R', 1)]


def complete(first, last='2026-12-26'):
    return Cover('x', SOURCE_NOTICES, first, last, '2026-12-26T13:40:00+00:00', '2026-12-26T13:40:00+00:00')


THREE_YEARS = complete('2023-12-26')


@pytest.mark.parametrize('ticker, name, notices, cover, kind', [
    ('HKG:00823', '领展房产基金', RESULTS, THREE_YEARS, 'stock'),               # a property trust: it publishes results
    ('HKG:00823', '领展房产基金', [], None, 'fund'),                            # the same before anything was read
    ('SHA:510300', '沪深300ETF', NO_RESULTS, THREE_YEARS, 'fund'),
    ('SHA:510300', None, [], None, 'fund'),                                    # the code says it, without a name
    ('SHE:159915', '创业板', [], None, 'fund'), ('SHE:161725', '招商中证白酒', [], None, 'fund'), ('SHA:501018', '南方原油', [], None, 'fund'),
    ('HKG:02800', '盈富基金', NO_RESULTS, THREE_YEARS, 'fund'), ('HKG:03033', '南方恒生科技ETF', [], None, 'fund'), ('HKG:2800', '盈富基金', [], None, 'fund'),
    ('HKG:02778', '冠君产业信托', [], None, 'fund'), ('HKG:02778', '冠君產業信託', RESULTS, None, 'stock'),
    ('NYSE:SPY', 'SPDR S&P 500 ETF Trust', NO_RESULTS, THREE_YEARS, 'fund'), ('NASDAQ:QQQ', 'Invesco QQQ TRUST', [], None, 'fund'),
    ('NYSE:VTI', 'Vanguard Total Stock Market ETF', [], None, 'fund'), ('NYSE:CEF', 'A closed-end fund', [], None, 'fund'),
    ('SHA:600036', '招商银行', RESULTS, THREE_YEARS, 'stock'), ('SHA:600036', '招商银行', [], None, 'stock'),
    ('SHE:000563', '陕国投信托', [], None, 'stock'),                             # on the mainland the code decides, not the name
    ('SHA:LX5101', '示例红利指数基金', [], None, 'fund'), ('SHA:LX6101', '示例装备', [], None, 'stock'),      # a code of no range, as in the demo
    ('NASDAQ:NVDA', '英伟达', [], None, 'stock'), ('NASDAQ:NVDA', None, [], None, 'stock'),
    ('NYSE:X', 'Trustmark Fundamental Holdings', [], None, 'stock'),           # a part of a word is not the word
    ('NYSE:NTRS', 'Northern Trust Corporation', RESULTS, THREE_YEARS, 'stock'),
])
def test_company_or_fund(ticker, name, notices, cover, kind):
    assert kind_of(ticker, name, notices, cover) == kind


@pytest.mark.parametrize('first, last, kind', [
    ('2025-11-23', '2026-12-26', 'stock'),                                     # 399 days, the first and the last counted
    ('2025-11-22', '2026-12-26', 'maybe_fund'),                                # 400
    (None, '2026-12-26', 'stock'), ('2020-01-01', None, 'stock')])
def test_a_listing_without_results_is_perhaps_a_fund_after_400_complete_days(first, last, kind):
    assert kind_of('HKG:02801', '某只港股', NO_RESULTS, complete(first, last)) == kind
    assert kind_of('HKG:02801', '某只港股', RESULTS, complete(first, last)) == 'stock'
    assert kind_of('SHA:510300', None, NO_RESULTS, complete(first, last)) == 'fund'


def test_a_ticker_without_an_exchange_is_refused():
    with pytest.raises(ValueError):
        kind_of('600036', None, [], None)
