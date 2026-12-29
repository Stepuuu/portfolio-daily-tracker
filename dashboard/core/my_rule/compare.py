"""我的规则: the present rule beside another one. Pure: from what ``core.rule_check.course.two_rules`` found for each stock.

    judged(stocks)             the sentences about how much the two do differently, and whether that says anything
    Difference                 all stocks together, in CNY"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Iterable, List, Optional, Tuple

from core.my_rule import words
from core.my_rule.cases import FEW, ZERO, clear
from core.my_rule.reflect import in_cny
from core.rule_check.course import Apart

MANY_TRIES = 4                           # writings of a rule after which one of them may look good by chance


@dataclass(frozen=True)
class Difference:
    sales: int
    purchases: int
    dated: Tuple[Tuple[str, Decimal], ...]             # (day, how much more by the new rule) of each purchase of his they treat differently
    more: Optional[Decimal]              # None: no rate for one of the currencies

    @property
    def count(self) -> int:
        return self.sales + self.purchases

    @property
    def days(self) -> int:
        return len({day for day, _ in self.dated})

    @property
    def clear(self) -> bool:
        """At least ten differences, and more than luck by the days they fall on."""
        return self.count >= FEW and self.more is not None and clear(in_cny(self.dated))

    def told(self) -> dict:
        return {'sales': self.sales, 'purchases': self.purchases}


def together(stocks: Iterable[Tuple[Apart, Optional[Decimal]]]) -> Difference:
    """``stocks``: what the two do differently with each, and its rate."""
    sales, purchases, dated, more = 0, 0, [], ZERO
    for apart, rate in stocks:
        sales, purchases = sales + apart.sales, purchases + apart.purchases
        for day, amount in apart.money:
            if rate is None:
                more = None
                continue
            dated.append((day, amount * rate))
            more = None if more is None else more + amount * rate
    return Difference(sales, purchases, tuple(sorted(dated)), more)


def sentences(found: Difference, more: Optional[Decimal], tries: int = 1) -> List[str]:
    """Under the figures of old and new. ``more``: the difference of the two printed amounts, which the sentence repeats."""
    said = [_what_differs(found, more)]
    if found.count or found.dated:
        said.append(words.KNEW_THEM)
    if tries >= MANY_TRIES:
        said.append(words.many_tries(tries))
    return said


def since_the_change(found: Difference) -> str:
    """The rule from before the change, running along: what it has done differently since. He has not known these trades beforehand."""
    if not (found.count or found.dated):
        return words.STILL_THE_SAME
    return words.since_the_change(_what_differs(found, found.more))


def _what_differs(found: Difference, more: Optional[Decimal]) -> str:
    if not (found.count or found.dated):
        return words.BOTH_THE_SAME
    if found.count < FEW:
        return words.differ_few(found.count, found.sales, found.purchases)
    if more is None:
        return words.NO_RATE
    return words.differ_clear(found.count, more) if found.clear and more else words.differ_mixed(found.count)
