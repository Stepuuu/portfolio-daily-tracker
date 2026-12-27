"""Runs in real mode for the tests: a strategy that sends what it is told on the days it is told, and an engine around it."""
from typing import Any, Callable, Dict, Iterable, List, Optional

import pandas as pd

from backtesting.broker.fees import FeeSchedule
from backtesting.broker.simulated import BrokerConfig
from backtesting.contracts import CorporateAction, InstrumentFacts, MarketData, validate_record
from backtesting.engine import BacktestEngine
from backtesting.strategies.base import Strategy

FREE = FeeSchedule({"version": "test: nothing", "markets": {}})


def rates(transfer_fee=0.0, stamp_duty=0.0) -> FeeSchedule:
    """Mainland fees at one rate each, for every day."""
    part = lambda rate, sides: {"sides": sides, "applies_to": ["stock"], "rows": [{"from": "1990-01-01", "rate": str(rate)}]}  # noqa: E731
    return FeeSchedule({"version": "test: one rate", "markets": {"a_share": {"components": {
        "transfer_fee": part(transfer_fee, ["buy", "sell"]), "stamp_duty": part(stamp_duty, ["sell"])}}}})


def free(**options) -> BrokerConfig:
    """No fees and no slippage; ``options`` as given."""
    return BrokerConfig(**{"commission_buy": 0.0, "commission_sell": 0.0, "min_commission": 0.0, "slippage_pct": 0.0,
                           "fee_schedule": FREE, **options})


class Script(Strategy):
    """``plan``: {day: function of the strategy}, called at the close of that day. Everything it is told is in ``seen``."""

    name = "Script"
    parameters: Dict[str, Any] = {"plan": None}

    def on_init(self):
        self.plan, self.seen = self.parameters.pop("plan") or {}, []

    def today(self) -> str:
        return str(self.data.current_bar.date)[:10]

    def on_bar(self):
        self.seen.append(("bar", self.today()))
        if self.today() in self.plan:
            self.plan[self.today()](self)

    def on_corporate_action(self, event, price_factor):
        self.seen.append(("event", event.date, price_factor))

    def on_order(self, order):
        self.seen.append(("order", order.order_id, order.status, order.reason))

    def on_trade(self, trade):
        self.seen.append(("trade", trade.direction, trade.quantity, trade.price))


def days(count: int, start="2024-06-03") -> List[str]:
    return [str(day.date()) for day in pd.bdate_range(start, periods=count)]


def table(rows: Iterable[Any], start="2024-06-03", dates: Optional[List[str]] = None, volume=1_000_000) -> pd.DataFrame:
    """Bars: a number (all four prices) or (open, high, low, close[, volume]) per day."""
    rows = [row if isinstance(row, (tuple, list)) else (row,) * 4 for row in rows]
    rows = [tuple(row) + ((volume,) if len(row) == 4 else ()) for row in rows]
    return pd.DataFrame(rows, columns=["open", "high", "low", "close", "volume"], dtype=float,
                        index=pd.DatetimeIndex(dates or days(len(rows), start)))


def play(market, plan: Optional[Dict[str, Callable]] = None, *, capital=100_000.0, config: Optional[BrokerConfig] = None, symbol="US:TEST",
         strategy=Script, mode="real", start="", end="", warmup=0, actions=(), sessions=None, facts: Optional[InstrumentFacts] = None,
         first_decision="first_bar", **parameters):
    """Run it; the BacktestResult, its record checked. ``market``: MarketData, or a table of bars with ``actions`` and ``sessions``."""
    engine = BacktestEngine(capital, config or free(), use_cache=False, loader=object(), first_decision=first_decision)
    given = {"market": market} if isinstance(market, MarketData) else {"df": market, "actions": list(actions), "sessions": sessions, "facts": facts}
    engine.add_data(symbol, start, end, adjust=mode, warmup=warmup, **given)
    if issubclass(strategy, Script):
        parameters["plan"] = plan
    engine.add_strategy(strategy, **parameters)
    result = engine.run()
    validate_record(result.record())
    return result


def event(day: str, **what) -> CorporateAction:
    return CorporateAction(ex_date=day, **what)


def fills(result, **only) -> List[tuple]:
    """(day, side, quantity, price, reason) of every fill but the end valuation."""
    return [(row["date"], row["side"], row["quantity"], row["price"], row["reason"]) for row in result.record()["fills"] if row["phase"] != "end"]


def totals(result) -> List[float]:
    return [row["total"] for row in result.record()["equity"]]
