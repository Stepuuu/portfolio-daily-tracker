"""Yahoo's terms do not allow programs, so nobody asks it (``sources.YAHOO_ASKED``): what is missing then is said, once and as it is,
and never as a source that "did not answer" (offline)."""
import pandas as pd
import pytest

from backtesting.data import sources
from tests.fake_market import World, rows_of

FIRST, LAST = "2024-05-01", "2024-05-24"
DAYS = [str(day.date()) for day in pd.bdate_range(FIRST, LAST)]


@pytest.fixture
def world(monkeypatch, tmp_path):
    world = World(monkeypatch, tmp_path)
    monkeypatch.setattr(sources, "YAHOO_ASKED", False)
    world.market.exchanges["TEST"] = "OQ"
    world.market.tencent["usTEST.OQ"] = rows_of(DAYS, close=10.0, volume=1e6, amount=1e7)
    world.market.tencent["hk00005"] = rows_of(DAYS, close=100.0, volume=1e6)
    world.market.lots["00005"] = 400
    return world


@pytest.mark.parametrize("ticker, source, compared", [("US:TEST", "sina.us_daily", "ok"), ("HKG:00005", "tencent.newfqkline", "unknown")])
def test_nobody_asks_and_nobody_is_called_silent(world, ticker, source, compared):
    world.market.us["TEST"] = [(day, 10.0) for day in DAYS]
    market = world.repo.load_market(ticker, FIRST, LAST)
    assert len(market.raw) and market.coverage.source == source
    asked = {request[0] for request in world.market.asked}
    assert "yahoo" not in asked and "sina" in asked
    said = {check.id: check for check in market.checks}
    assert said["second_source"].status == compared
    assert compared == "ok" or said["second_source"].text == "没有第二处来源的价格可以核对。"
    assert not any("雅虎" in check.text for check in market.checks), [check.text for check in market.checks]
    before = len(world.market.asked)
    again = world.repo.load_market(ticker, FIRST, LAST)
    assert again.coverage.sha256 == market.coverage.sha256 and len(world.market.asked) == before, "a source that does not exist is not awaited"


def test_a_us_stock_names_the_days_that_may_be_spin_offs(world):
    closes = [100.0 if day < "2024-05-15" else 78.0 for day in DAYS]
    world.market.tencent["usTEST.OQ"] = rows_of(DAYS, close=closes, volume=1e6, amount=[close * 1e6 for close in closes])
    said = {check.id: check for check in world.repo.load_market("US:TEST", FIRST, LAST).checks}
    assert said["moves"].status == "warn" and "2024-05-15" in said["moves"].text and "分拆" in said["moves"].text
    assert "公司分拆" in said["events"].text


def test_the_lot_of_the_quote_is_used_with_its_source(world):
    from backtesting.broker.market_rules import lot_rule
    facts = world.repo.load_market("HKG:00005", FIRST, LAST).facts
    assert (facts.lot, facts.lot_source, facts.lot_as_of) == (400, "exchange", "2026-12-24")
    assert "腾讯财经" in lot_rule("HKG:00005", facts=facts).note


def test_the_index_with_dividends_of_the_us_is_refused_without_a_request(world):
    """Like an index nobody knows, with the reason; older records still find its name (f1-7)."""
    from backtesting.data.symbols import SymbolError, benchmark_name, resolve
    for text in ("IDX:SPXTR", " idx:spxtr", "^SP500TR"):
        with pytest.raises(SymbolError, match="没有允许程序查询的来源") as refused:
            resolve(text)
        assert "IDX:SPX，" in str(refused.value) and "SPY" in str(refused.value)
    with pytest.raises(SymbolError):
        world.repo.load_market("IDX:SPXTR", FIRST, LAST)
    assert world.market.asked == [] and benchmark_name("IDX:SPXTR") == "标普500全收益" and resolve("IDX:H00300").code == "H00300"
