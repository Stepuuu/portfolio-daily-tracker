"""Where two parts of the backtester meet: cases that random runs of the whole program brought up."""
import pandas as pd
import pytest

from backtesting.analyzer import referee
from backtesting.broker.simulated import BrokerConfig
from backtesting.contracts import CorporateAction
from backtesting.engine import BacktestEngine
from backtesting.strategies.rules import RuleStrategy
from tests.backtesting.random_rules import random_run

CLOSE = {"indicator": "close"}


def compare(left, op, right):
    return {"rule": "compare", "left": left, "op": op, "right": right}


def test_what_a_reverse_split_took_leaves_no_memory_for_the_next_position():
    """Eight shares go into a split of 1 for 10 and are gone without a sale: the holding time of the next position starts at its own purchase."""
    days = pd.bdate_range("2024-01-02", periods=24)
    closes = [10.0] * 6 + [30.0] * 18
    bars = pd.DataFrame({"open": closes, "high": closes, "low": closes, "close": closes, "volume": 1e6, "amount": [1e6 * x for x in closes]}, index=days)
    config = BrokerConfig(slippage_pct=0, commission_buy=0, commission_sell=0, min_commission=0, market="us", dividend_tax="none")
    engine = BacktestEngine(120, config, use_cache=False, loader=object(), first_decision="before_start")
    engine.add_data("US:TEST", days[1].strftime("%Y-%m-%d"), days[-1].strftime("%Y-%m-%d"), adjust="real", df=bars, warmup=1,
                    actions=[CorporateAction(days[6].strftime("%Y-%m-%d"), share_ratio=-0.9)])
    spec = {"version": 2, "entry": compare(CLOSE, ">", 1), "exits": [], "position_pct": 70, "max_hold_days": 8}
    engine.add_strategy(RuleStrategy, spec=spec)
    record = engine.run().record()
    held = 0
    assert record["events"][0]["shares_after"] == 0
    bought = None
    for row in record["fills"]:
        if row["side"] == "buy":
            bought = row["date"]
        elif row["reason"] == "max_hold":
            assert record["dates"].index(row["date"]) - record["dates"].index(bought) == 9, "eight closes after the purchase, sold at the next open"
            held += 1
    assert held


@pytest.mark.parametrize("seed", [260678, 257890, 44595, 45134, 91325, 150753, 165851])
def test_runs_in_which_the_referee_once_found_the_engine_wrong(seed):
    market, _, record = random_run(seed)
    assert referee.check(record, market).problems == []
