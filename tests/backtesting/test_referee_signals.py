"""The referee's second derivation of the orders of written rules (analyzer/referee_signals.py): its indicators against numbers worked out by
hand, runs of a rule traded by another hand, the same runs with one mistake, and random rules on the real engine."""
import math
import random
from fractions import Fraction

import pytest

from backtesting.analyzer import referee, referee_signals
from backtesting.contracts import CorporateAction
from tests.backtesting import random_rules
from tests.backtesting.random_records import random_market
from tests.backtesting.records import CONFIG, copy_of, make_market, make_record, schedule

DAYS = ["2024-03-04", "2024-03-05", "2024-03-06", "2024-03-07", "2024-03-08"]
NAN = None


def table(closes, actions=(), volumes=None, spread=1.0):
    bars = {day: [close, close + spread, close - spread, close, volume] for day, close, volume in zip(DAYS, closes, volumes or [1000.0] * 5)}
    market = make_market("US:TEST", bars, actions)
    return referee_signals.Table(referee._Stock(market.ticker, market, "real", CONFIG, None))


# closes 10 11 12 11 13, high and low one away from them
INDICATORS = [
    ({"indicator": "sma", "period": 3}, [NAN, NAN, 11, 34 / 3, 12]),
    ({"indicator": "ema", "period": 3}, [10, 10.5, 11.25, 11.125, 12.0625]),
    ({"indicator": "rsi", "period": 2}, [NAN, NAN, 100, 50, 250 / 3]),
    ({"indicator": "macd_dif", "args": {"fast": 1, "slow": 3, "signal": 3}}, [0, 0.5, 0.75, -0.125, 0.9375]),
    ({"indicator": "macd_dea", "args": {"fast": 1, "slow": 3, "signal": 3}}, [0, 0.25, 0.5, 0.1875, 0.5625]),
    ({"indicator": "macd_hist", "args": {"fast": 1, "slow": 3, "signal": 3}}, [0, 0.25, 0.25, -0.3125, 0.375]),
    ({"indicator": "boll_upper", "args": {"period": 3, "width": 2.0}}, [NAN, NAN, 11 + 2 * math.sqrt(2 / 3), 34 / 3 + 2 * math.sqrt(2 / 9), 12 + 2 * math.sqrt(2 / 3)]),
    ({"indicator": "boll_mid", "args": {"period": 3, "width": 2.0}}, [NAN, NAN, 11, 34 / 3, 12]),
    ({"indicator": "boll_lower", "args": {"period": 3, "width": 1.0}}, [NAN, NAN, 11 - math.sqrt(2 / 3), 34 / 3 - math.sqrt(2 / 9), 12 - math.sqrt(2 / 3)]),
    ({"indicator": "atr", "period": 2}, [NAN, NAN, 2, 2, 2.5]),
    ({"indicator": "highest_close", "period": 2}, [NAN, NAN, 11, 12, 12]),
    ({"indicator": "lowest_close", "period": 2}, [NAN, NAN, 10, 11, 11]),
    ({"indicator": "highest", "period": 2}, [NAN, NAN, 12, 13, 13]),
    ({"indicator": "lowest", "period": 2}, [NAN, NAN, 9, 10, 10]),
    ({"indicator": "change_pct", "period": 2}, [NAN, NAN, 20, 0, 100 / 12]),
    ({"indicator": "volatility", "period": 2}, [NAN, NAN, *(abs(math.log(b / a) - math.log(c / b)) / math.sqrt(2) * math.sqrt(252) * 100
                                                          for a, b, c in ((10, 11, 12), (11, 12, 11), (12, 11, 13)))]),
    # range of 2 days: 10..12+1 around the closes: rsv = 100 (close - low) / (high - low)
    ({"indicator": "kdj_k", "args": {"n": 2, "k": 2, "d": 2}}, [NAN, 200 / 3, 200 / 3, (200 / 3 + 100 / 3) / 2, (50 + 75) / 2]),
    ({"indicator": "kdj_d", "args": {"n": 2, "k": 2, "d": 2}}, [NAN, 200 / 3, 200 / 3, (200 / 3 + 50) / 2, ((200 / 3 + 50) / 2 + 62.5) / 2]),
    ({"indicator": "close", "offset": 2}, [NAN, NAN, 10, 11, 12]),
    ({"indicator": "close", "times": 1.5}, [15, 16.5, 18, 16.5, 19.5]),
    ({"indicator": "sma", "period": 2, "offset": 1, "times": 2.0}, [NAN, NAN, 21, 23, 23]),
]


@pytest.mark.parametrize("operand, expected", INDICATORS, ids=lambda value: value["indicator"] if isinstance(value, dict) else "")
def test_an_indicator_by_hand(operand, expected):
    values = table([10, 11, 12, 11, 13]).seen(operand)[0]
    assert values.tolist() == pytest.approx([math.nan if value is None else value for value in expected], nan_ok=True)


def test_values_before_an_ex_date_are_read_in_the_shares_of_today():
    """One free share for each held: 22 the day before is 11 today, and 1000 shares traded are 2000."""
    bars = table([20, 22, 11.5, 12, 12], [CorporateAction("2024-03-06", share_ratio=1.0)], [1000, 1000, 2000, 2000, 2100])
    assert bars.seen({"indicator": "close", "offset": 1})[0][1:4].tolist() == [20, 11, 11.5]
    assert bars.seen({"indicator": "volume", "offset": 1})[0][1:4].tolist() == [1000, 2000, 2000]
    assert bars.seen({"indicator": "sma", "period": 3})[0][2] == pytest.approx((10 + 11 + 11.5) / 3)
    higher = {"rule": "compare", "left": {"indicator": "close"}, "op": ">", "right": {"indicator": "close", "offset": 1}}
    more = {"rule": "compare", "left": {"indicator": "volume"}, "op": ">", "right": {"indicator": "volume", "offset": 1}}
    assert bars.true_on(higher).tolist() == [False, True, True, True, False] and bars.true_on(more).tolist() == [False, False, False, False, True]


@pytest.mark.parametrize("op, expected", [
    (">", [False, False, True, False, True]), ("<", [False, False, False, True, False]), (">=", [True, True, True, False, True]),
    ("<=", [True, True, False, True, False]), ("cross_above", [False, False, True, False, True]), ("cross_below", [False, False, False, True, False])])
def test_a_comparison(op, expected):
    """11, 11, 12, 10, 12 against 11: equal is neither above nor below, and a cross starts from equal too."""
    rule = {"rule": "compare", "left": {"indicator": "close"}, "op": op, "right": 11}
    assert table([11, 11, 12, 10, 12]).true_on(rule).tolist() == expected


def test_groups_and_what_is_not_known():
    up, long = ({"rule": "compare", "left": {"indicator": "close"}, "op": op, "right": right} for op, right in ((">", 10.5), ("<=", {"indicator": "sma", "period": 4})))
    bars = table([10, 11, 12, 11, 13])
    assert bars.true_on(long).tolist() == [False] * 5 or bars.true_on(long).tolist() == [False, False, False, True, False]
    assert bars.true_on({"all": [up, long]}).tolist() == [False, False, False, True, False]
    assert bars.true_on({"any": [up, long]}).tolist() == [False, True, True, True, True]
    assert bars.true_on({"rule": "always"}).all()
    for unknown in ({"indicator": "vwap_magic"}, {"indicator": "sma", "args": {"speed": 3}}, {"indicator": "_k"}, {"indicator": "of"}):
        with pytest.raises((referee_signals.Unknown, KeyError, ValueError)):
            bars.true_on({"rule": "compare", "left": unknown, "op": ">", "right": 1})


# ------------------------------------------------------------------ a rule traded by another hand

SPEC = {"version": 2, "entry": {"rule": "compare", "left": {"indicator": "close"}, "op": ">", "right": {"indicator": "sma", "period": 5}},
        "exits": [{"rule": "compare", "left": {"indicator": "close"}, "op": "<", "right": {"indicator": "sma", "period": 5}}],
        "position_pct": 50, "stop_pct": 8, "target_pct": None, "trailing_pct": None, "max_hold_days": 6, "cooldown_days": 2, "entry_date": None}


class Trader:
    """Buys half of the account above the average of five closes, sells below it or after six days; two days of rest after a sale.
    Exact fractions and plain loops. ``mistake`` names what it gets wrong, once or always."""

    def __init__(self, mistake=None):
        self.mistake, self.sent, self.made = mistake, 0, False

    def once(self, name):
        if self.mistake != name or self.made or self.sent < 2:
            return False
        self.made = True
        return True

    def above(self, desk, day):
        """1 above, -1 below, 0 neither: closes as they are seen on the day."""
        days = [other for other in desk.bar_dates if other <= day][-5:]
        if len(days) < 5:
            return 0
        now = desk.market.factors[day]
        closes = [float(desk.raw[other][3]) * (1.0 if self.mistake == "prices before an ex-date as they were" else float(desk.market.factors[other] / now))
                  for other in days]
        last, mean = float(desk.raw[day][3]), sum(closes) / 5
        return 0 if abs(last - mean) < 1e-9 * last else 1 if last > mean else -1

    def __call__(self, desk, day):
        if desk.bar(day) is None:
            return
        fills, at = desk.rows["fills"], desk.bar_dates.index(day)
        if desk.held:
            if any(work["row"]["side"] == "sell" and work["row"]["type"] == "market" for work in desk.working):
                return
            empty = [row["date"] for row in desk.rows["equity"] if not row["shares"]][-1]                     # it never sells and buys on one day
            started = next(fill["date"] for fill in fills if fill["side"] == "buy" and fill["date"] > empty)
            late = at - desk.bar_dates.index(started) >= (7 if self.mistake == "a day too long" else 6)
            if (self.above(desk, day) < 0 or late or self.once("sells without a reason")) and not self.once("forgets to sell"):
                self.send(desk, day, "sell", desk.held)
            return
        sold = [desk.bar_dates.index(fill["date"]) for fill in fills if fill["side"] == "sell"]
        if sold and at - sold[-1] < (1 if self.mistake == "no rest" else 2):
            return
        if (self.above(desk, day) > 0 or self.once("buys without a reason")) and not self.once("forgets to buy"):
            price = desk.bar(day)[3]
            total = desk.rows["equity"][-1]["total"]
            budget = min(desk.cash, Fraction(total) * (Fraction(3, 5) if self.once("buys too much") else Fraction(1, 2)))
            shares = desk._lots(int(budget / price))
            while shares and shares * price + sum(desk.fees("buy", shares * price).values()) > budget:
                shares = desk._lots(shares - desk.rules.step)
            if shares:
                self.send(desk, day, "buy", shares, **({} if self.once("forgets the stop") else {"stop_pct": 9.0 if self.once("another stop") else 8.0}))

    def send(self, desk, day, side, shares, **more):
        self.sent += 1
        desk.send({"id": f"r{self.sent:03d}", "decided_on": day, "side": side, "type": "market", "quantity": shares, "level": None, **more})


def traded(seed, mistake=None, kind=None):
    dice = random.Random(seed)
    market, rules = random_market(dice, kind or dice.choice(["main", "us", "hk"]), 90)
    trader = Trader(mistake)
    record = make_record(market, rules=rules, decide=trader, parameters={"spec": SPEC}, enforce_price_limits=False)
    trader.rules = rules
    return market, record, trader


def codes(market, record, trader, **more):
    report = referee.check(record, market, schedule=schedule(trader.rules), **more)
    return report, {problem["code"] for problem in report.problems}


@pytest.mark.parametrize("seed", range(12))
def test_a_rule_traded_as_written_is_not_accused(seed):
    market, record, trader = traded(seed)
    report, found = codes(market, record, trader)
    assert not found and trader.sent >= 4 and report.signals == sum(day >= record["base_date"] for day in record["bar_dates"]), report.problems[:3]


MISTAKES = {
    "forgets to buy": {"signal_missing"}, "forgets to sell": {"signal_missing"}, "buys without a reason": {"signal_extra"},
    "sells without a reason": {"signal_extra"}, "buys too much": {"signal_size"}, "forgets the stop": {"exit_missing"}, "another stop": {"exit_missing"},
    "a day too long": {"signal_missing"}, "no rest": {"signal_extra"}, "prices before an ex-date as they were": {"signal_missing", "signal_extra"}}


@pytest.mark.parametrize("mistake", MISTAKES)
def test_a_mistake_of_the_trader_is_found_and_named(mistake):
    """The books of such a run balance and every fill is allowed: only the rules themselves can tell."""
    differing = 0
    for seed in range(12):
        market, record, trader = traded(seed, mistake)
        if record["orders"] == traded(seed)[1]["orders"]:
            continue                                       # the mistake had no chance to show in this run
        differing += 1
        report, found = codes(market, record, trader)
        assert found and found <= {"signal_missing", "signal_extra", "signal_size", "exit_missing"} and found & MISTAKES[mistake], (seed, report.problems[:3])
    assert differing >= 4


@pytest.mark.parametrize("name, value", [
    ("position_pct", 100), ("stop_pct", 7), ("stop_pct", None), ("target_pct", 10), ("trailing_pct", 5), ("max_hold_days", 5), ("max_hold_days", None),
    ("cooldown_days", None), ("cooldown_days", 4), ("exits", []), ("entry", {"rule": "always"}), ("entry", {**SPEC["entry"], "op": "<"}),
    ("entry", {**SPEC["entry"], "right": {"indicator": "sma", "period": 6}}), ("entry", {**SPEC["entry"], "left": {"indicator": "close", "offset": 1}})])
def test_the_rules_the_caller_asked_for_are_the_measure(name, value):
    """The record can say what it wants about its rules: the ones that were asked for count."""
    found = [codes(*run, spec={**SPEC, name: value})[1] for run in (traded(seed) for seed in range(4))]
    assert any(found) and all(part <= {"signal_missing", "signal_extra", "signal_size", "exit_missing"} for part in found)


def test_rules_this_file_does_not_know_are_not_passed_over():
    odd = {**SPEC, "entry": {**SPEC["entry"], "left": {"indicator": "something_new"}}}
    report, _ = codes(*traded(0), spec=odd)
    assert report.ok and not report.clean and report.signals is None and [row["code"] for row in report.unchecked] == ["rules_not_read"]


def test_an_order_on_a_day_without_a_bar_is_named():
    market, record, trader = traded(3)
    halted = sorted(set(record["dates"]) - set(record["bar_dates"]))
    order = next(row for row in record["orders"] if row["side"] == "buy" and row["attached_to"] is None)
    assert halted, "the market of this seed has a halt"
    broken = copy_of(record)
    broken["orders"].append({**order, "id": "x1", "decided_on": halted[0], "status": "cancelled", "reason": "cancelled",
                             "changes": [{"date": halted[0], "quantity": order["quantity"], "level": None, "cause": "strategy"}]})
    assert "signal_extra" in codes(market, broken, trader)[1]


# ------------------------------------------------------------------ the real engine

@pytest.mark.skipif(not random_rules.ready(), reason="the engine and the rules of version 3 are not here yet")
@pytest.mark.parametrize("part", range(10))
def test_random_rules_on_the_real_engine(part):
    fills = 0
    for seed in range(part * 12, part * 12 + 12):
        market, spec, record = random_rules.random_run(seed)
        report = referee.check(record, market)
        assert not report.problems and report.signals is not None, (seed, spec, report.problems[:3])
        fills += report.fills
    assert fills > 20


def test_a_purchase_for_the_last_cent_at_an_adjusted_price():
    """100000 at 1.6 are 62500 shares; with a price of 1.6000000000000003 they are 62499 and a bit. Traded prices have no such digits."""
    class Stock:
        mode = "qfq"

        @staticmethod
        def bar(day):
            return referee.Bar(*[referee.number(1.6000000000000003)] * 5)

    def affordable(stock, price, money, day):
        return int(money / price)

    close = referee_signals.Close("2024-03-04", 0, referee.number(100000), referee.number(100000), None, False, False, False)
    assert [referee_signals._size({"position_pct": 100}, Stock, close, affordable, sent) for sent in (None, 62499, 62500, 62501)] == [62499, 62499, 62500, 62499]
    Stock.mode = "real"
    assert referee_signals._size({"position_pct": 100}, Stock, close, affordable, 62500) == 62499
