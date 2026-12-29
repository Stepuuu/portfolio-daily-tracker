"""我的规则: two rules on quotes from before his first trade, a purchase assumed every month. Pure.

A rule that only sells makes one round trip in a run of the backtester and then stands still, so two of them are compared like this: the stock is
bought at the close of the first session of every month in the three years that end ``AFTER`` sessions before his first trade, sold by each rule,
or held, and looked at ``AFTER`` sessions later. No fees, no buying back; dividends are in the percentages. Neighbouring months run through the
same prices, so these are not as many chances as there are purchases, and they are not his trades."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Dict, Iterable, List, Mapping, NamedTuple, Optional, Sequence

from backtesting.contracts import MarketData
from core.rule_check.follow import RuleOnStock
from core.rule_check.model import Asked

AFTER = 120                              # sessions: half a year
YEARS = 3
ONE = Decimal(1)


class Bought(NamedTuple):
    """One assumed purchase: what became of it by the old rule, by the new one, and held; 0.05 is 5 %."""
    day: str
    old: Decimal
    new: Decimal
    hold: Decimal


@dataclass(frozen=True)
class Stock:
    start: str                           # the three years in which it is bought
    end: str
    bought: List[Bought]


def years_before(day: str, years: int = YEARS) -> str:
    """The same day so many years earlier; 28 February for the 29th."""
    then = date.fromisoformat(day)
    try:
        return then.replace(year=then.year - years).isoformat()
    except ValueError:
        return then.replace(year=then.year - years, day=28).isoformat()


def assumed(market: MarketData, old: Mapping, new: Mapping, market_word: str, first_trade: str, after: int = AFTER) -> Optional[Stock]:
    """None when there are no ``after`` sessions before his first trade. Nothing from that day on is read."""
    days = [day for day in market.raw.index.strftime('%Y-%m-%d') if day < first_trade]
    if len(days) <= after:
        return None
    known, last = market.cut(days[-1]), len(days) - 1 - after
    start = years_before(days[last])
    stocks = [RuleOnStock(known, rule, market_word) for rule in (old, new)]
    # The first bar there is opens a month only when it is the first session of the stock.
    months = [at for at in range(last + 1) if days[at] >= start and (days[at - 1][:7] != days[at][:7] if at else market.listed == days[0])]
    return Stock(start, days[last], [Bought(days[at], *(_sold(stock, at, after) for stock in stocks), _change(stocks[0], at, at + after)) for at in months])


def _sold(stock: RuleOnStock, at: int, after: int) -> Decimal:
    asked = stock.follow(at, stock.closes[at])
    if isinstance(asked, Asked) and asked.day is not None and stock.place[asked.day] <= at + after:
        return _change(stock, at, stock.place[asked.day], asked.price)
    return _change(stock, at, at + after)


def _change(stock: RuleOnStock, at: int, until: int, price: Optional[Decimal] = None) -> Decimal:
    return (stock.closes[until] if price is None else price) * stock.growth[until] / (stock.closes[at] * stock.growth[at]) - ONE


def figures(stocks: Iterable[Stock]) -> Dict[str, object]:
    """The averages in percent, and how often one of the two did better. None without a purchase."""
    bought: Sequence[Bought] = [one for stock in stocks for one in stock.bought]

    def average(values: Iterable[Decimal]) -> Optional[str]:
        return f'{100 * sum(values, Decimal(0)) / len(bought):.2f}' if bought else None
    return {'purchases': len(bought), 'old_pct': average(one.old for one in bought), 'new_pct': average(one.new for one in bought),
            'hold_pct': average(one.hold for one in bought), 'better': sum(one.new > one.old for one in bought),
            'worse': sum(one.new < one.old for one in bought), 'same': sum(one.new == one.old for one in bought)}
