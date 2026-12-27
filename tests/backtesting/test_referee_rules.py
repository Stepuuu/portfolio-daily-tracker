"""The referee's own market rules (analyzer/referee_rules.py): days and prices looked up in the exchanges' rules, and the same questions
to the broker's rules, which were written by somebody else from the same sources."""
import random
from datetime import date, timedelta
from decimal import Decimal

import pytest

from backtesting.analyzer import referee_rules as rules
from backtesting.broker import fees, market_rules
from backtesting.contracts import InstrumentFacts

D = Decimal
both = pytest.mark.skipif(not hasattr(market_rules, "price_limits"), reason="broker/market_rules.py of version 3 is not here yet")
lists = pytest.mark.skipif(not rules.instrument_lists(), reason="broker/instrument_lists.json is not here yet")


@pytest.mark.parametrize("ticker, market, kind", [
    ("SHA:600519", rules.CN, "stock"), ("600519.SH", rules.CN, "stock"), ("000001.SZ", rules.CN, "stock"), ("SHA:510300", rules.CN, "fund"), ("159915", rules.CN, "fund"),
    ("SHE:300750", rules.CN, "stock"), ("BJ:920002", rules.CN, "stock"), ("IDX:000300", rules.CN, "index"), ("HKG:00700", rules.HK, "stock"), ("US:AAPL", rules.US, "stock"),
    ("ARCA:SPY", rules.US, "stock"), ("LOF:162411", rules.CN, "fund")])
def test_where_a_ticker_belongs(ticker, market, kind):
    item = rules.listing(ticker)
    assert (item.market, item.kind) == (market, kind)


@pytest.mark.parametrize("ticker", ["", "AAPL", "XYZ:1", "12"])
def test_an_unknown_ticker_is_not_guessed(ticker):
    with pytest.raises(ValueError):
        rules.listing(ticker)


@pytest.mark.parametrize("ticker, day, percent", [
    ("SHA:600000", "1996-12-13", None), ("SHA:600000", "1996-12-16", "0.10"), ("SHE:300001", "2020-08-21", "0.10"), ("SHE:300001", "2020-08-24", "0.20"),
    ("SHA:688981", "2020-07-16", "0.20"), ("BJ:920002", "2024-01-02", "0.30"), ("SHA:510300", "2024-01-02", "0.10"), ("SHA:588000", "2024-01-02", "0.20"),
    ("SHA:588000", "2020-08-21", "0.10"), ("HKG:00700", "2024-01-02", None), ("IDX:000300", "2024-01-02", None)])
def test_the_daily_limit_by_board_and_day(ticker, day, percent):
    found = rules.LIMITS.get(rules.limit_class(rules.listing(ticker)))
    assert (rules.in_force(found, day) if found else None) == (None if percent is None else D(percent))


def test_a_stated_class_wins_but_st_is_for_the_main_board():
    main, growth = rules.listing("SHA:600000"), rules.listing("SHE:300001")
    assert rules.limit_class(main, "st") == "st" and rules.limit_class(growth, "st") == "chinext" and rules.limit_class(main, "none") == "none"
    assert rules.in_force(rules.LIMITS["st"], "2026-07-03") == D("0.05") and rules.in_force(rules.LIMITS["st"], "2026-07-06") == D("0.10")


@pytest.mark.parametrize("ticker, day, price, tick", [
    ("SHA:600000", "2024-01-02", "9.87", "0.01"), ("SHA:510300", "2024-01-02", "3.5", "0.001"), ("US:F", "2024-01-02", "0.99", "0.0001"), ("US:F", "2024-01-02", "1", "0.01"),
    ("US:F", "2005-01-03", "0.99", "0.01"),
    # Hong Kong: a price that ends a band belongs to it; 2025-08-04 and 2026-08-03 cut two bands and one.
    ("HKG:00700", "2025-08-01", "20", "0.02"), ("HKG:00700", "2025-08-04", "20", "0.01"), ("HKG:00700", "2025-08-01", "20.05", "0.05"), ("HKG:00700", "2025-08-04", "20.02", "0.02"),
    ("HKG:00700", "2026-07-31", "9.99", "0.01"), ("HKG:00700", "2026-08-03", "9.99", "0.005"), ("HKG:00700", "2024-01-02", "350", "0.2"), ("HKG:00700", "2006-07-21", "8", "0.05")])
def test_ticks(ticker, day, price, tick):
    assert rules.tick_of(rules.listing(ticker), day, D(price)) == D(tick)


@lists
@pytest.mark.parametrize("ticker, day, price, tick", [("HKG:02800", "2024-01-02", "18", "0.01"), ("HKG:02800", "2020-05-29", "18", "0.02"), ("HKG:02819", "2024-01-02", "99", "0.05")])
def test_ticks_of_funds_in_hong_kong(ticker, day, price, tick):
    assert rules.tick_of(rules.listing(ticker), day, D(price)) == D(tick)


@pytest.mark.parametrize("ticker, day, stated, free", [
    ("SHA:600000", "2024-01-02", None, False), ("SHA:510300", "2024-01-02", None, False), ("SHA:518880", "2014-01-02", None, True), ("SHA:511010", "2014-01-02", None, True),
    ("SHA:513100", "2015-01-16", None, False), ("SHA:513100", "2015-01-19", None, True), ("SHA:513100", "2015-01-16", True, False), ("SHA:510900", "2024-01-02", None, True),
    ("SHE:159941", "2024-01-02", True, True), ("SHA:510300", "2024-01-02", True, True), ("HKG:00700", "2024-01-02", None, True), ("US:AAPL", "2024-01-02", None, True)])
def test_what_can_be_sold_on_the_day_of_the_purchase(ticker, day, stated, free):
    assert rules.sold_same_day(rules.listing(ticker), day, stated) is free


@pytest.mark.parametrize("bought, sold, recorded, rate", [
    ("2024-01-31", "2024-02-29", "2024-02-01", "0.2"), ("2024-01-31", "2024-03-01", "2024-02-01", "0.1"), ("2024-01-15", "2024-02-15", "2024-02-01", "0.2"),
    ("2024-01-15", "2025-01-15", "2024-02-01", "0.1"), ("2024-01-15", "2025-01-16", "2024-02-01", "0"), ("2013-05-01", "2014-06-01", "2013-06-01", "0.05"),
    ("2015-01-05", "2016-06-01", "2015-09-08", "0")])
def test_the_tax_on_a_dividend_by_the_time_held(bought, sold, recorded, rate):
    assert rules.holding_tax_rate(bought, sold, recorded) == D(rate)


@pytest.mark.parametrize("lots, shares, held, legal", [
    ((100, 100), 100, 350, True), ((100, 100), 50, 350, True), ((100, 100), 150, 350, True), ((100, 100), 60, 350, False), ((100, 100), 350, 350, True), ((100, 100), 351, 350, False),
    ((200, 1), 200, 500, True), ((200, 1), 201, 500, True), ((200, 1), 199, 500, False), ((200, 1), 199, 199, True), ((1, 1), 3, 7, True), ((100, 100), 0, 100, False)])
def test_what_can_be_sold(lots, shares, held, legal):
    assert rules.Lots(*lots).can_sell(shares, held) is legal


def test_rounding():
    assert rules.half_up(D("1.005")) == D("1.01") and rules.half_up(D("2.675")) == D("2.68") and rules.down(D("9.999999999999"), D("0.01")) == D("10.00")
    assert rules.up(D("10.000000000001"), D("0.01")) == D("10.00") and rules.up(D("10.001"), D("0.01")) == D("10.01") and rules.number(0.1) == D("0.1")
    assert rules.grown(300, D(repr(1 / 3))) == (400, 0) and rules.grown(7, D("0.5")) == (10, D("0.5")) and rules.grown(1, D("-0.5")) == (0, D("0.5"))


# ------------------------------------------------------------------ the same questions to the broker

TICKERS = ["SHA:600000", "SHE:000001", "SHE:300750", "SHA:688981", "BJ:920002", "SHA:510300", "SHA:588000", "SHA:518880", "SHA:513100", "SHA:510900", "SHE:159915", "SHE:159941",
           "SHE:159985", "SHA:588300", "HKG:00700", "HKG:02800", "HKG:02819", "HKG:00823", "HKG:03067", "US:AAPL", "US:F", "ARCA:SPY"]


def questions(seed, count=400):
    dice = random.Random(seed)
    for _ in range(count):
        day = date(1995, 1, 3) + timedelta(days=dice.randrange(365 * 32))
        price = round(dice.choice([0.3, 0.9, 1.0, 5, 12, 20, 45, 130, 800, 4000]) * dice.uniform(0.8, 1.2), 3)
        yield dice, dice.choice(TICKERS), day, price


@both
@pytest.mark.parametrize("seed", range(8))
def test_the_broker_and_the_referee_have_the_same_rules(seed):
    for dice, ticker, day, price in questions(seed):
        item, text = rules.listing(ticker), day.isoformat()
        facts = InstrumentFacts(stamp_exempt=dice.choice([None, None, None, True, False]), same_day_resale=dice.choice([None, None, None, True, False]),
                                limit_class=dice.choice([None] * 6 + ["st", "none", "main"]) if item.kind == "stock" else None)
        asked = (ticker, text, price, facts)
        assert float(rules.tick_of(item, text, D(repr(price)))) == market_rules.tick_size(ticker, day, price, facts), asked
        assert rules.sold_same_day(item, text, facts.same_day_resale) is market_rules.can_resell_same_day(ticker, facts, day=day), asked
        rows = rules.LIMITS.get(rules.limit_class(item, facts.limit_class))
        mine, theirs = rows and rules.in_force(rows, text), market_rules.price_limit_pct(ticker, day, facts=facts)
        assert (None if mine is None else float(mine)) == theirs, asked
        side, shares = dice.choice(["buy", "sell"]), dice.choice([1, 100, 700, 12300])
        paid = rules.Fees(item, {}, None, facts.stamp_exempt).of(side, shares, D(repr(price)), text)
        other = fees.compute_fees(ticker, side, shares, price, day, facts=facts)
        assert float(sum(paid.values(), D(0))) == pytest.approx(other.total, abs=1e-9), asked
        lots, rule, held, part = rules.lots_of(item, facts.lot), market_rules.lot_rule(ticker, facts=facts), dice.randrange(1, 2000), dice.randrange(1, 2000)
        assert lots.buy(part) == rule.round_buy(part) and lots.can_sell(part, held) is rule.valid_sell(part, held) and lots.after_event(part, held) == rule.round_sell(part, held), asked
        assert lots.part_of_sale(D(part), held, held) == rule.partial_sell(part, held, held), asked
