"""What each half of a row is worth: one fee in parts, dividends and the tax on them (design 3.6)."""
import random
from decimal import Decimal

import pandas as pd
import pytest

from backtesting.broker.fees import compute_fees
from backtesting.contracts import CorporateAction
from backtesting.data.instruments import facts
from core.rule_check.follow import RuleOnStock
from core.rule_check.money import ZERO, FeeBook, Money, Order, as_decimal, cents, counted, exactly, side_of
from core.rule_check.proof import Books
from tests.rule_check.conftest import C, HONG_KONG, ONE_FOR_ONE, PROFILE, R1, bought, checked, market_of, rule, sold

D = Decimal
HK_MODEL = {"rate": "0.002", "min": "25", "fixed": "15"}
US_MODEL = {"rate": "0", "min": "0", "fixed": "1.5"}
OWN = {**PROFILE, "hk": {"buy": HK_MODEL, "sell": HK_MODEL}, "us": {"buy": US_MODEL, "sell": {**US_MODEL, "fixed": "2.5"}}}


def fee_book(ticker, word, profile=PROFILE, on=True):
    return FeeBook(profile, ticker, facts(ticker), word, on)


# -- one fee and its parts ---------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("seed", range(20))
def test_the_parts_of_a_fee_add_up_and_none_is_negative(seed):
    dice = random.Random(seed)
    shares = [D(dice.choice([1, 7, 100, 333, 5000])) for _ in range(dice.randint(1, 9))]
    with exactly():
        order = Order(0, D("10"), sum(shares), D(dice.choice(["0", "0.01", "0.03", "5", "8.25", "123.45"])))
        parts = [order.portion(units) for units in shares]
        order.share_out()
    assert sum(part.fee for part in parts) == order.fee
    assert all(part.fee >= 0 and part.fee == cents(part.fee) for part in parts)


def test_a_part_that_is_taken_back_and_split():
    with exactly():
        order = Order(0, D("9.75"), D(600), D("7.98"))
        first = order.portion(D(600))
        order.withdraw(first)
        parts = order.portion(D(500)), order.portion(D(100))
        order.share_out()
    assert [part.fee for part in parts] == [D("6.65"), D("1.33")] and first.fee == ZERO


# -- what an order costs -----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("ticker, word, profile, side, shares, price, expected", [
    ("SHA:600000", "a_share", PROFILE, "sell", 1000, "9.35", "9.77"),                      # 5.00 at least + 4.675 stamp duty + 0.0935 transfer fee
    ("SHA:600000", "a_share", PROFILE, "buy", 100_000, "10", "260.00"),                    # 250 + 10
    ("SHA:600000", "a_share", {"a_share": {**PROFILE["a_share"], "waive_minimum": True}}, "buy", 1000, "10", "2.60"),
    ("HKG:00700", "hk", OWN, "sell", 100, "300", "75.00"),                                 # 60 + 15
    ("HKG:00700", "hk", OWN, "buy", 10, "300", "40.00"),                                   # 25 + 15
    ("NYSE:TEST", "us", OWN, "sell", 10, "50", "2.50"),
    ("AMEX:TEST", "us", OWN, "buy", 10, "50", "1.50")])
def test_the_rates_of_the_account(ticker, word, profile, side, shares, price, expected):
    book = fee_book(ticker, word, profile)
    assert book.fee(side, D(shares), D(price), "2026-03-09") == D(expected)
    assert fee_book(ticker, word, profile, on=False).fee(side, D(shares), D(price), "2026-03-09") == ZERO


@pytest.mark.parametrize("ticker, word", [("HKG:00700", "hk"), ("US:TEST", "us")])
@pytest.mark.parametrize("side", ["buy", "sell"])
def test_an_account_without_rates_has_the_dated_table(ticker, word, side):
    expected = as_decimal(compute_fees(ticker, side, D(100), D("300"), "2026-03-09", market=word, facts=facts(ticker)).total)
    assert (expected > 0) == (word == "hk")
    assert [fee_book(ticker, word, profile).fee(side, D(100), D("300"), "2026-03-09") for profile in (PROFILE, None, {})] == [expected] * 3


@pytest.mark.parametrize("ticker, word", [("SHA:600000", "a_share"), ("SHA:510300", "a_share"), ("SHA:LX6101", "a_share"), ("HKG:00700", "hk"), ("NASDAQ:DEMOA", "us")])
@pytest.mark.parametrize("profile", [PROFILE, OWN, {}], ids=["mainland rates", "rates everywhere", "none"])
def test_both_ways_estimate_the_same_fee(ticker, word, profile):
    book, books = fee_book(ticker, word, profile), Books(market_of(HONG_KONG, ticker=ticker), RuleOnStock(market_of(HONG_KONG), R1, word).rule, profile, market_word=word)
    for side in ("buy", "sell"):
        for shares, price in ((1, "300"), (100, "300"), (12345, "7.77")):
            assert abs(book.fee(side, D(shares), D(price), "2026-03-04") - books.fees.total(side, D(shares), D(price), "2026-03-04")) <= D("0.01")


# -- dividends and their tax -------------------------------------------------------------------------------------------------

def money_on(market, word="a_share"):
    return Money(RuleOnStock(market, R1, word), fee_book(market.ticker, word))


def test_a_dividend_is_for_the_shares_of_the_evening_before():
    """1,000 shares before the split are 2,000 units; one yuan each for 1,000 of them."""
    money = money_on(market_of(C, ONE_FOR_ONE))
    with exactly():
        assert [money.dividends(since, until, D(2000)) for since, until in ((0, 3), (0, 4), (3, 4), (4, 10))] == [0, 1000, 1000, 0]
        # Bought on 04-02 and sold within a month: 20 %. A sale before the ex-date owes nothing.
        assert [money.tax("2026-04-02", until, D(2000)) for until in (3, 4, 10)] == [0, 200, 200]


@pytest.mark.parametrize("bought_on, rate", [("2026-04-02", "0.2"), ("2026-02-20", "0.1"), ("2025-01-10", "0")])
def test_the_tax_depends_on_how_long_the_shares_were_held(bought_on, rate):
    money = money_on(market_of(C, ONE_FOR_ONE))
    with exactly():
        assert money.tax(bought_on, 10, D(2000)) == 1000 * D(rate)


@pytest.mark.parametrize("ticker, word", [("HKG:00700", "hk"), ("US:TEST", "us"), ("SHA:510300", "a_share")])
def test_only_mainland_shares_pay_it(ticker, word):
    money = money_on(market_of(C, ONE_FOR_ONE, ticker=ticker), word)
    with exactly():
        assert money.tax("2026-04-02", 10, D(2000)) == 0 and money.dividends(0, 10, D(2000)) == 1000


@pytest.mark.parametrize("ex_date, record, arrives, tax", [
    ("2005-06-13", None, "800", "0"), ("2005-06-14", None, "900", "0"), ("2012-12-20", None, "900", "0"), ("2013-01-04", "2012-12-31", "900", "0"),
    ("2013-01-07", None, "1000", "200"), ("2015-09-08", None, "1000", "200")])
def test_until_2012_the_tax_was_kept_back_when_the_dividend_was_paid(ex_date, record, arrives, tax):
    """Bought ten days before and sold within a month. In both ways, as in an account of the backtester (market_rules.TAX_AT_PAYMENT)."""
    days = [day.strftime("%Y-%m-%d") for day in pd.bdate_range(end=ex_date, periods=9)] + [
        day.strftime("%Y-%m-%d") for day in pd.bdate_range(start=ex_date, periods=5)[1:]]
    market = market_of([(day, 20, 20.4, 19.8, 20) for day in days], [CorporateAction(ex_date, cash=1.0, record_date=record)])
    money, books = money_on(market), Books(market, R1, None, market_word="a_share")
    with exactly():
        assert (money.dividends(0, 12, D(1000)), money.tax(days[0], 12, D(1000))) == (D(arrives), D(tax)) == books.side(days[0], 0, 12, D(1000))
        assert money.owes_tax(days[0], 12) == (tax != "0"), "of shares from before the records it is known all the same"


def test_two_events_inside_one_halt():
    """One for one on 04-07, then 1.00 for each of the 2,000 shares on 04-08; the next bar is that of 04-09. Both ways have to see it."""
    rows = [row for row in C if row[0] not in ("2026-04-07", "2026-04-08")]
    events = [CorporateAction("2026-04-07", share_ratio=1.0, record_date="2026-04-03"), CorporateAction("2026-04-08", cash=1.0, record_date="2026-04-07")]
    market = market_of(rows, events, sessions=[row[0] for row in C])
    with exactly():
        assert money_on(market).dividends(0, 3, D(2000)) == 2000
    row, = checked(market, rule(max_hold_days=1), [bought("a", "2026-04-02", 1000, "20.2")], [("2026-04-07", 2)]).rows
    assert (row.status, row.asked.day, row.rule.dividends, row.actual.dividends, row.actual.tax) == ("missed", "2026-04-09", D(2000), D(2000), D(400))


# -- numbers ---------------------------------------------------------------------------------------------------------------------

def test_shares_are_written_as_in_the_ledger():
    with exactly():
        assert [str(counted(D(text))) for text in ("1000", "1E+3", "999.999999999", "0.80", "33.333333333333")] == ["1000", "1000", "1000", "0.8", "33.33333333"]
    assert as_decimal(9.35) == D("9.35") and as_decimal(1e-7) == D("0.0000001")


def test_a_side_adds_up_as_it_is_printed():
    """Two halves of one order: the gross amount is that of all shares, and net is what the printed parts give."""
    money = money_on(market_of(C, ONE_FOR_ONE))
    with exactly():
        order = money.order("sell", 6, D("10.215"), D(1001))
        halves = [money.sold(order, units, bought="2026-04-02", since=1) for units in (D(334), D(667))]
        money.share_out()
        side = side_of(halves, True)
        assert (side.shares, side.gross) == (D(1001), D("10225.22"))
        assert side.net == side.gross - side.fee + side.dividends - side.tax and side.fee == cents(order.fee)
        assert (side_of(halves, False).fee, side_of(halves, True, taxed=False).tax) == (None, None)


def test_an_account_whose_fees_are_not_known_has_none_on_either_side():
    row, = checked(market_of(C), rule(max_hold_days=1), [bought("a", "2026-04-02", 1000, "20.2", "unknown"), sold("s", "2026-04-08", 1000, "10.2")]).rows
    assert (row.rule.fee, row.actual.fee, row.rule.net, row.actual.net) == (None, None, D("20600.00"), D("10200.00"))
