"""The sale a rule asks for (design 3.3). The engine is the measure: what it does in a run is what ``follow`` has to say."""
import random
from decimal import Decimal

import pytest

from backtesting.strategies.spec import conditions
from core.rule_check.follow import NoPurchase, RuleOnStock, warmup_of
from core.rule_check.proof import Books
from tests.backtesting.random_records import KINDS
from tests.rule_check.conftest import (
    A, A_PLUS, ABOVE, BELOW, CLOSE, HONG_KONG, LIMIT_DOWN, bought, checked, compare, market_of, rule, sma)
from tests.rule_check.owners import READY, WITH_LEVELS, a_market, a_rule, engine_fills, market_word

D = Decimal
NAMED = {**{name: spec for name, spec in READY.items() if name != "hold"}, **WITH_LEVELS}


def round_trips(market, spec):
    """[(day and price of the purchase, None or day, price and reason of the sale)] of a run of the engine."""
    out = []
    for fill in engine_fills(market, spec):
        if fill["side"] == "buy":
            out.append([(fill["date"], fill["price"]), None])
        else:
            out[-1][1] = (fill["date"], D(repr(fill["price"])), fill["reason"])
    return out


def same_as_the_engine(market, spec, word):
    stock, trips = RuleOnStock(market, spec, word), round_trips(market, spec)
    for (day, price), sale in trips:
        at = stock.place[day]
        if stock.halts_before(at) and (at == 1 or not stock.judges_entry):
            continue                         # a run decides on the eve of its first day, also in a halt; and a purchase with a date waits for it
        asked = stock.follow(at, stock.opens[at], at_open=True)
        assert stock.pays(at) == D(repr(price))
        assert not isinstance(asked, NoPurchase)
        told = None if asked is None or asked.day is None else (asked.day, asked.price, asked.reason)
        assert told == sale, (market.ticker, day)
    return len(trips)


@pytest.mark.parametrize("name", NAMED)
def test_it_sells_like_the_engine(name):
    """Every round trip on six kinds of listings, with splits, dividends, halts and days at the limit."""
    trips = 0
    for kind in KINDS:
        for seed in range(3):
            trips += same_as_the_engine(a_market(random.Random(f"{name} {kind} {seed}"), kind, 220, rights=True), NAMED[name], market_word(kind))
    assert trips > 20


@pytest.mark.parametrize("seed", range(6))
def test_any_rule_sells_like_the_engine(seed):
    trips = 0
    for number in range(20):
        dice = random.Random(f"any rule {seed} {number}")
        kind = dice.choice(list(KINDS))
        market = a_market(dice, kind, 160, rights=True, off_ticks=number % 4 == 0)
        trips += same_as_the_engine(market, a_rule(dice, market), market_word(kind))
    assert trips > 30


@pytest.mark.parametrize("seed", range(4))
def test_it_never_looks_ahead(seed):
    """Other bars after the sale, or after the last close it was decided on, change nothing of what was asked for."""
    dice, looked = random.Random(f"ahead {seed}"), 0
    for _ in range(6):
        kind = dice.choice(list(KINDS))
        market = a_market(dice, kind, 120)
        spec, word = a_rule(dice, market), market_word(kind)
        stock = RuleOnStock(market, spec, word)
        for at in dice.sample(range(20, 100), 12):
            asked = stock.follow(at, stock.closes[at])
            if asked is None or asked.day is None or stock.place[asked.day] >= stock.last - 1:
                continue
            until = stock.place[asked.day]
            other = market.raw.iloc[until + 1:] * dice.choice([0.7, 1.4])
            changed = RuleOnStock(market.with_future(asked.day, other), spec, word)
            assert changed.follow(at, stock.closes[at]) == asked
            assert (changed.entry[:until + 1] == stock.entry[:until + 1]).all()
            looked += 1
    assert looked > 10


# -- by hand ---------------------------------------------------------------------------------------------------------------

def followed(bars, spec, day, price, word="a_share", ticker="SHA:600000", **more):
    stock = RuleOnStock(market_of(bars, ticker=ticker), spec, word)
    return stock.follow(stock.place[day], D(price), **more)


def test_g28_a_level_reached_at_limit_down_is_decided_that_day():
    asked = followed(LIMIT_DOWN, rule(stop_pct=8), "2026-03-04", "10.00")
    assert (asked.decided, asked.day, asked.price, asked.reason, asked.close) == ("2026-03-06", "2026-03-10", D("7.6"), "stop", D("8.82"))
    waiting = followed(LIMIT_DOWN[:4], rule(stop_pct=8), "2026-03-04", "10.00")
    assert (waiting.decided, waiting.day, waiting.price, waiting.reason) == ("2026-03-06", None, None, "stop")


def test_nothing_sells_on_the_day_of_a_booked_purchase():
    """Not even in Hong Kong, where the rule's own purchase at the open can be stopped out on the same day."""
    bars = [("2026-03-02", 300, 304, 260, 290), *HONG_KONG[1:]]
    his = followed(bars, rule(stop_pct=10), "2026-03-02", "300", "hk", "HKG:00700")
    assert (his.day, his.price) == ("2026-03-04", D("270"))
    own = followed(bars, rule(stop_pct=10), "2026-03-02", "300", "hk", "HKG:00700", at_open=True)
    assert (own.decided, own.day, own.price) == ("2026-03-02", "2026-03-02", D("270"))


def test_an_order_for_a_halted_day_is_no_purchase():
    """The exchange takes an order for one session. In a run the first halted one ends it, and the rule decides anew at the close after."""
    halted = market_of([bar for bar in A if bar[0] != "2026-03-04"], sessions=[bar[0] for bar in A])
    stock = RuleOnStock(halted, rule(None, BELOW), "a_share")
    at = stock.place["2026-03-05"]
    assert isinstance(stock.follow(at, stock.opens[at], at_open=True), NoPurchase)
    assert not isinstance(stock.follow(at + 1, stock.opens[at + 1], at_open=True), NoPurchase)
    assert stock.follow(at, stock.opens[at]) is not None                              # but he has booked it
    assert Books(halted, stock.course, None, market_word="a_share").exit(at, stock.opens[at], at_open=True) is None


@pytest.mark.parametrize("later, sale", [
    ([(9.5, 9.7, 9.4, 9.6), (9.6, 9.7, 9.45, 9.6)], None),
    ([(9.5, 9.7, 9.4, 9.6), (9.6, 9.7, 9.1, 9.2)], ("2026-03-05", D("9.2"), "stop")),
    ([(9.0, 9.7, 8.95, 9.6), (9.6, 9.7, 9.45, 9.6)], ("2026-03-04", D("9"), "stop"))])
def test_a_stop_reached_on_the_day_of_the_purchase_waits_until_it_is_reached_again(later, sale):
    """Mainland, bought at 10 with a stop at 9.2, the low of that day 8.9 (docs/FULL_GUIDE.md, the order of a day)."""
    days = ("2026-03-02", "2026-03-03", "2026-03-04", "2026-03-05")
    market = market_of([(day, *bar) for day, bar in zip(days, [(10, 10.1, 9.9, 10), (10, 10.1, 8.9, 9.5), *later])])
    [trip] = round_trips(market, rule(stop_pct=8))
    assert trip[0] == ("2026-03-03", 10.0) and trip[1] == sale


def test_nobody_can_buy_at_limit_up():
    bars = A[:2] + [("2026-03-04", *[11.22] * 4)] + A[3:]
    assert isinstance(followed(bars, rule(None, BELOW), "2026-03-04", "11.22", at_open=True), NoPurchase)
    assert followed(bars, rule(None, BELOW), "2026-03-04", "11.22").day == "2026-03-09"          # but he has booked it


def test_bars_without_any_volume_were_traded():
    market = market_of(A)
    market.raw["volume"] = 0.0
    stock = RuleOnStock(market, rule(None, BELOW), "a_share")
    assert stock.follow(1, D("10.10")).day == "2026-03-09"


def test_only_the_conditions_for_shares_nobody_knows_the_price_of():
    asked = followed(A, rule(None, BELOW, stop_pct=1), "2026-03-04", "10.3", levels=False)
    assert (asked.decided, asked.reason) == ("2026-03-06", "signal")
    assert followed(A, rule(stop_pct=1), "2026-03-04", "10.3", levels=False) is None


def test_why_names_the_conditions_that_decided_it():
    """Of two exits only the one that is true as a whole; of a group with "any" only its true members."""
    spec = rule(ABOVE, {"all": [BELOW, compare(CLOSE, ">", 100)]}, {"any": [compare(CLOSE, "<", 9.6), compare(CLOSE, ">", 50)]})
    asked = followed(A, spec, "2026-03-03", "10.10")
    assert [name for _, name, _ in conditions(spec)] == ["买入条件 1", "卖出条件 1", "卖出条件 2", "卖出条件 3", "卖出条件 4"]
    assert (asked.decided, asked.conditions) == ("2026-03-06", (3,))


def test_seen_are_the_indicators_of_the_exits_at_the_decision():
    asked = followed(A_PLUS, rule(compare(CLOSE, ">", sma(5)), compare(sma(3), "<", 9.7)), "2026-03-03", "10.10")
    assert (asked.decided, asked.seen) == ("2026-03-09", (("SMA 3", D("9.567")),))         # (9.8 + 9.4 + 9.5) / 3


def test_warmup():
    assert warmup_of(rule(None, BELOW)) == 1 and warmup_of(rule(compare(CLOSE, ">", sma(20)))) == 25


def test_a_rule_of_the_first_version_has_no_cool_down():
    spec = {"version": 1, "entry": compare(CLOSE, ">", sma(3)), "exits": [compare(CLOSE, "<", sma(3))]}
    assert "cooldown_days" not in RuleOnStock(market_of(A), spec, "a_share").rule
    assert followed(A, spec, "2026-03-04", "10.20").decided == "2026-03-05"


def test_what_was_decided_first_keeps_its_day_and_reason():
    """Decided at the close of 03-05; on 03-06 the stop is reached as well, and nobody can sell until 03-10."""
    asked = followed(LIMIT_DOWN, rule(None, compare(CLOSE, "<", 9.9), stop_pct=8), "2026-03-04", "10.00")
    assert (asked.decided, asked.day, asked.price, asked.reason, asked.conditions) == ("2026-03-05", "2026-03-10", D("7.6"), "signal", (0,))


OFF_TICKS = [("2026-03-02", 21.9, 22.5, 21.5, 22), ("2026-03-03", 21.91, 22.3, 21.7, 21.8),
             ("2026-03-04", 21.87, 22, 21.5, 21.7), ("2026-03-05", 21.7, 21.9, 21.5, 21.6)]


def test_an_open_between_two_ticks_is_rounded_against_the_rule():
    """Hong Kong shares of this price move in steps of 0.02. The rule buys at 21.92 and sells at 21.86; both ways say so."""
    market, spec = market_of(OFF_TICKS, ticker="HKG:00700"), rule(compare(CLOSE, ">", 21.9), compare(CLOSE, "<", 21.9))
    stock = RuleOnStock(market, spec, "hk")
    assert stock.pays(1) == D("21.92") and stock.follow(1, stock.opens[1], at_open=True).price == D("21.86")
    row, = checked(market, spec, [bought("a", "2026-03-02", 100, "22.00", ticker="HKG:00700")]).rows
    assert (row.status, row.asked.day, row.rule.price) == ("due", "2026-03-04", D("21.86"))
