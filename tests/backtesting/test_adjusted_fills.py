"""Fills on adjusted prices stay inside the adjusted bar of their day, in the engine and in the eyes of the referee (DECISIONS 57)."""
import copy

import pytest

from backtesting.analyzer import referee
from backtesting.broker.simulated import BrokerConfig
from backtesting.contracts import CorporateAction
from backtesting.engine import BacktestEngine
from backtesting.strategies.rules import RuleStrategy
from tests.backtesting.strategy_runs import market, prices

RULE = {"version": 2, "name": "均线", "entry": {"rule": "compare", "left": {"indicator": "close"}, "op": ">", "right": {"indicator": "sma", "period": 8}},
        "exits": [{"rule": "compare", "left": {"indicator": "close"}, "op": "<", "right": {"indicator": "sma", "period": 8}}], "position_pct": 100, "stop_pct": 4}


def run(ticker, mode, slip=0.002):
    """Every second bar opens at its high, every other at its low: any slippage would leave the day."""
    bars = prices(260, 4, base=40.0)
    bars.iloc[::2, 1], bars.iloc[1::2, 2] = bars[["open", "close"]].max(axis=1).iloc[::2], bars[["open", "close"]].min(axis=1).iloc[1::2]
    days = [day.strftime("%Y-%m-%d") for day in bars.index]
    data = market(bars, [CorporateAction(days[90], cash=1.0), CorporateAction(days[170], cash=2.0)], ticker=ticker)
    engine = BacktestEngine(500_000, BrokerConfig(slippage_pct=slip), use_cache=False, loader=object(), first_decision="before_start")
    engine.add_data(ticker, days[30], days[-1], adjust=mode, market=data, warmup=30)
    engine.add_strategy(RuleStrategy, spec=RULE)
    return engine.run().record(), data


def bar_of(data, mode, day):
    row = data.frame(mode).loc[day]
    return float(row["low"]), float(row["high"])


@pytest.mark.parametrize("ticker", ["SHA:600000", "HKG:00941", "US:KO"])
@pytest.mark.parametrize("mode", ["qfq", "hfq", "", "real"])
def test_no_fill_lies_outside_its_day(ticker, mode):
    record, data = run(ticker, mode)
    filled = [fill for fill in record["fills"] if fill["phase"] != "end"]
    outside = [(fill["date"], fill["side"], fill["price"]) for fill in filled
               if not bar_of(data, mode, fill["date"])[0] - 1e-9 <= fill["price"] <= bar_of(data, mode, fill["date"])[1] + 1e-9]
    capped = [fill for fill in filled if fill["side"] == "buy" and abs(fill["price"] - bar_of(data, mode, fill["date"])[1]) < 1e-9]
    assert outside == [] and len(filled) > 20 and capped, "some of the purchases were at an open that was the high"
    assert referee.check(record, data).problems == []


@pytest.mark.parametrize("mode", ["qfq", "hfq", ""])
def test_the_referee_sees_a_fill_above_the_adjusted_high(mode):
    """What the engine did until now: open x (1 + slippage) on a day whose open was its high."""
    record, data = run("US:KO", mode)
    wrong = copy.deepcopy(record)
    fill = next(fill for fill in wrong["fills"] if fill["side"] == "buy" and abs(fill["price"] - bar_of(data, mode, fill["date"])[1]) < 1e-9)
    fill["price"] = fill["basis"] * 1.002
    first = referee.check(wrong, data).problems[0]
    assert (first["code"], first["date"]) == ("outside_day", fill["date"])


@pytest.mark.parametrize("seed", [9247476, 9596213, 9562029, 9571689])
def test_a_tie_accuses_nobody(seed):
    """Random correct runs, one in some ten thousands: a limit at 7.815 and an adjusted open of 7.8149999999999995; 3 % of an adjusted volume that is 1,000
    shares or a hair less; one share sold at 3.57 with a least commission of 5; a reference price of 29.81449998."""
    from backtesting.analyzer import referee
    from tests.backtesting.random_records import random_case
    from tests.backtesting.records import schedule
    data, rules, record = random_case(seed)
    assert referee.check(record, data, schedule=schedule(rules)).problems == []


def test_a_sale_that_costs_more_than_it_brings_is_no_overspending():
    """On the real engine: all of the money is in the stock, and one share is sold at a least commission of 5. The account owes the rest; the run was
    called unusable for it."""
    from backtesting.analyzer import referee
    from backtesting.broker.simulated import BrokerConfig
    from backtesting.engine import BacktestEngine
    from tests.backtesting.strategy_runs import market, prices
    from tests.backtesting.test_spec_code import compiled
    data = market(prices(40, base=3.5))
    days = [day.strftime("%Y-%m-%d") for day in data.raw.index]
    engine = BacktestEngine(100_000, BrokerConfig(market="us", min_commission=5.0), use_cache=False, loader=object())
    engine.add_data("US:TEST", days[5], days[-1], adjust="real", market=data, warmup=5)
    engine.add_strategy(compiled("from backtesting.write import *\n\n\nclass A(Strategy):\n    def next(self):\n        self.sell(quantity=1) if self.position else self.buy()\n"))
    record = engine.run().record()
    assert min(row["cash"] for row in record["equity"]) < -1 and referee.check(record, data).problems == []
