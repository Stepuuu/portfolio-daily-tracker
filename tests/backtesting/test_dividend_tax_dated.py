"""Dividend tax of the mainland around 2013: a flat share kept back when the dividend was paid, then the tax by the time held
(Caishui 2005 No. 102, 2012 No. 85, 2015 No. 101). Every account is worked out by hand and read by the second program."""
import pytest

from backtesting.analyzer import referee, trades
from backtesting.broker import market_rules
from backtesting.contracts import CorporateAction, InstrumentFacts, MarketData
from tests.backtesting.real_runs import free, play, table

CN = "SHE:000001"
NO_FEES = {"markets": {}}


def held(days, actions, sell_on=None, ticker=CN, price=10.0, count=1000, facts=None, **config):
    """(record, market, trades): ``count`` shares bought at the second open and kept, or sold at the open after ``sell_on``."""
    market = MarketData.build(ticker, table([price] * len(days), dates=days), actions, facts=facts)
    plan = {days[0]: lambda s: s.buy(quantity=count)}
    if sell_on:
        plan[sell_on] = lambda s: s.close_position()
    record = play(market, plan, symbol=ticker, config=free(**{"dividend_tax": "rule", **config})).record()
    report = referee.check(record, market, schedule=NO_FEES)
    assert report.ok, report.problems[:3]
    return record, market, trades.trades_of(record, market)


WINTER = ["2012-10-15", "2012-10-16", "2012-10-19", "2012-12-28", "2012-12-31", "2013-01-04", "2013-01-07", "2013-03-01", "2013-11-01", "2014-02-03"]


def gone(record):
    """What the taxes took: 100,000 at a price that never moves, plus the dividends, less what there is."""
    return round(100_000 + sum(event["dividend"] for event in record["events"]) - record["final_value"], 2)


@pytest.mark.parametrize("sell_on", [None, "2012-10-19", "2013-03-01", "2013-11-01"])
def test_a_dividend_recorded_before_2013_loses_a_tenth_when_it_is_paid_and_nothing_later(sell_on):
    """The review's case in small: 0.10 a share on 2012-10-19. 1,000 shares: 100.00, of which 90.00 arrive, however long they are held."""
    record, _, rows = held(WINTER, [CorporateAction("2012-10-19", cash=0.10, record_date="2012-10-18")], sell_on)
    [paid] = [row for row in record["equity"] if row["date"] == "2012-10-19"]
    assert paid["cash"] == 90_000 + 90.0 and record["events"][0]["dividend"] == 100.0
    assert gone(record) == 10.0 and all(fill["dividend_tax"] == 0 for fill in record["fills"])
    assert [(row["dividends"], row["dividend_tax"]) for row in rows] == [(100.0, 10.0)] and trades.costs(record)["parts"][-1]["amount"] is not None


def test_the_first_ex_date_of_2013_still_belongs_to_the_old_rule():
    """The session before 2013-01-04 was 2012-12-31: what went ex on the 4th was recorded in 2012. The next one follows the time held."""
    old, new = CorporateAction("2013-01-04", cash=0.10), CorporateAction("2013-01-07", cash=0.10)
    for stated in (False, True):
        given = CorporateAction("2013-01-04", cash=0.10, record_date="2012-12-31") if stated else old
        record, *_ = held(WINTER, [given])
        assert gone(record) == 10.0 and record["fills"][-1]["dividend_tax"] == 0
    record, *_ = held(WINTER, [new], "2013-01-07")                                # sold after four months: 10 %, with the sale
    assert gone(record) == 10.0 and [fill["dividend_tax"] for fill in record["fills"]] == [0, 10.0]
    record, *_ = held(WINTER, [new])                                               # sold after 15 months: 5 %
    assert gone(record) == 5.0 and record["fills"][-1]["dividend_tax"] == 5.0
    record, *_ = held(WINTER, [old, new], "2013-01-07")                            # one of each: neither is taxed twice
    assert gone(record) == 20.0 and [fill["dividend_tax"] for fill in record["fills"]] == [0, 10.0]


def test_until_june_2005_it_was_a_fifth():
    days = ["2005-06-01", "2005-06-02", "2005-06-10", "2005-06-13", "2005-06-14", "2005-06-15", "2006-08-01"]
    assert gone(held(days, [CorporateAction("2005-06-13", cash=0.10)])[0]) == 20.0        # recorded on Friday the 10th
    assert gone(held(days, [CorporateAction("2005-06-14", cash=0.10)])[0]) == 10.0        # recorded on the day the notice was issued


def test_the_last_record_date_with_a_tax_after_a_year():
    """2015-09-07 was the last record date with 5 % after a year; its ex-date is the 8th, also when nobody states the record date."""
    days = ["2014-06-02", "2014-06-03", "2015-09-07", "2015-09-08", "2015-09-09", "2016-01-04"]
    assert gone(held(days, [CorporateAction("2015-09-08", cash=0.10)])[0]) == 5.0
    assert gone(held(days, [CorporateAction("2015-09-09", cash=0.10)])[0]) == 0.0


def test_who_never_paid_it():
    """Funds pay none; without the setting nobody does; Hong Kong and the US have the rate of the account on every day."""
    action = CorporateAction("2012-10-19", cash=0.10, record_date="2012-10-18")
    assert gone(held(WINTER, [action], ticker="SHA:510300", price=2.5)[0]) == 0.0
    assert gone(held(WINTER, [action], dividend_tax="none")[0]) == 0.0
    hk = InstrumentFacts(lot=100, lot_source="exchange", same_day_resale=True)
    for ticker, facts in (("HKG:00005", hk), ("US:TEST", None)):
        for actions in ([action], [CorporateAction("2013-01-07", cash=0.10)]):
            record, _, rows = held(WINTER, actions, ticker=ticker, facts=facts, dividend_tax_rate=0.28)
            assert gone(record) == 28.0 and rows[0]["dividend_tax"] == 28.0


def test_reinvested_money_is_what_arrived():
    """1.00 a share on 1,000 shares: 900.00 arrive and buy nine more lots of one at ... 100 shares would need 1,000."""
    record, *_ = held(WINTER, [CorporateAction("2012-10-19", cash=1.0)], reinvest_dividends=True, price=9.0)
    assert [(fill["quantity"], fill["price"]) for fill in record["fills"] if fill["reason"] == "reinvest"] == [(100, 9.0)]       # 900.00 exactly
    record, *_ = held(WINTER, [CorporateAction("2012-10-19", cash=1.0)], reinvest_dividends=True, price=9.5)
    assert not [fill for fill in record["fills"] if fill["reason"] == "reinvest"]                                               # 950 would be needed


@pytest.mark.parametrize("symbol, day, rate", [
    ("SHE:000001", "2004-05-10", 0.2), ("SHE:000001", "2012-12-31", 0.1), ("SHE:000001", "2013-01-04", 0.1), ("SHE:000001", "2013-01-07", 0.0),
    ("SHA:510300", "2012-06-01", 0.0), ("HKG:00005", "2012-06-01", 0.0), ("US:TEST", "2004-06-01", 0.0)])
def test_the_table(symbol, day, rate):
    assert market_rules.withheld_at_payment(symbol, day) == rate
