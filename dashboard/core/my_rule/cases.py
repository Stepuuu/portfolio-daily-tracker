"""我的规则: what he did as the rule asked and what he did not, case by case. For the reflection and the warnings before a change.

    of(stocks, among)       every case since the first version, also of stretches that have ended; ``among``: only what is in these rows
    enough(cases)           at least 10 settled ones on at least 5 days: before that nothing is said about them
    clear(cases)            more than luck: the days together are at least twice as far from nothing as they would be by chance

照做 is a booked sale in time. Its money is what the sale brought less what the same shares held on for 20 sessions would have brought, or
until he bought them back. 没照做 is a departure, with the money of the page 按规则对账. A case has no result as long as it can still change:
``open``. Money is in the currency of the stock; ``rows`` names the rows of the answer of 按规则对账 that have it in CNY. No text, no file."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Container, Dict, Iterable, List, Optional, Sequence, Tuple

from core.rule_check.service import WITHIN, purchase_id, row_id

ZERO = Decimal(0)
FEW = 10                                 # settled cases, and
DAYS = 5                                 # ... days on which they fall, below which nobody can judge


@dataclass(frozen=True)
class Case:
    followed: bool                       # 照做; else 没照做
    key: Tuple[Any, ...]                 # what he finds in his ledger: one sale, one purchase, one sale that was asked for
    day: str                             # his sale (照做, too early), the decision (missed, late), the purchase
    money: Optional[Decimal]             # None: open and not known yet
    open: bool
    currency: str
    version: Optional[int]               # which one decided
    rows: Tuple[Tuple[str, Optional[int]], ...] = ()   # (id of a row or a purchase in the answer, the number of a part of that purchase)
    until: Optional[str] = None          # 照做: the close, or the day he bought again, up to which the shares are held on


def of(stocks: Iterable[Any], among: Optional[Container[str]] = None) -> List[Case]:
    found: Dict[Tuple[Any, ...], List[Case]] = {}
    for stock in stocks:
        for piece in stock.pieces:
            for case in (*_followed(piece, stock.days), *_departed(piece)):
                if among is None or all(name in among for name, _ in case.rows):
                    found.setdefault(case.key, []).append(case)
    return [_one(parts) for parts in found.values()]


def _one(parts: Sequence[Case]) -> Case:
    """One sale of his may be of several purchases, and one that was asked for of several rows."""
    first = min(parts, key=lambda case: case.day)
    money = None if any(case.money is None for case in parts) else sum((case.money for case in parts), ZERO)
    return Case(first.followed, first.key, first.day, money, any(case.open for case in parts), first.currency, first.version,
                tuple(row for case in parts for row in case.rows), max((case.until for case in parts if case.until), default=None))


def _followed(piece: Any, days: Sequence[str]) -> Iterable[Case]:
    currency = piece.paper.currency

    def case(sale: str, sold: Any, side: Any, day: str, step: int, row: Tuple[str, Optional[int]]) -> Case:
        money = None if sold.held_on is None else side.net - sold.held_on
        return Case(True, ('sale', piece.paper.key, sale), day, money, money is None, currency, _version(piece, step), (row,), sold.held_until)
    for row in piece.result.rows:
        if row.counted and row.status == 'on_time' and not (row.again is not None and row.again.by == 'rule'):
            yield case(row.sale_id, row, row.actual, row.actual.day, row.step, (row_id(piece, row), None))
    place = {day: at for at, day in enumerate(days)}
    for row in piece.result.bought:
        for number, part in enumerate(row.parts):
            if part.kind == 'sold' and _in_time(part, place):
                yield case(part.event_id, part, part.side, part.day, piece.step_of(part.asked.decided), (purchase_id(piece, row), number))


def _in_time(part: Any, place: Dict[str, int]) -> bool:
    """He sold shares the rule had not asked for from the close at which their exit was decided to the third session after it was due."""
    asked = part.asked
    if asked is None or part.day < asked.decided:
        return False
    return asked.day is None or place.get(part.day, 0) <= place.get(asked.day, 0) + WITHIN - 1


def _departed(piece: Any) -> Iterable[Case]:
    paper = piece.paper
    for row in piece.result.rows:
        if not row.counted or row.status not in ('missed', 'late', 'early'):
            continue
        asked, running = row.asked, row.again is None
        if row.status == 'missed':
            key = ('missed', paper.key, row.buy.account, asked.day or asked.decided, asked.price)
        else:
            key = (row.status, paper.key, row.sale_id)
            running = running and row.status == 'early' and (asked is None or asked.day is None)
        yield Case(False, key, row.day if row.status == 'early' else asked.decided, row.difference, running, paper.currency, _version(piece, row.step),
                   ((row_id(piece, row), None),))
    for row in piece.result.bought:
        yield Case(False, ('buy', paper.key, row.buy.id), row.buy.day, row.result, any(part.kind == 'held' for part in row.parts), paper.currency,
                   _version(piece, piece.step_of(row.buy.day)), ((purchase_id(piece, row), None),))


def _version(piece: Any, step: int) -> Optional[int]:
    return piece.versions[step] if step < len(piece.versions) else None


def enough(cases: Iterable[Case]) -> bool:
    settled = [case for case in cases if not case.open]
    return len(settled) >= FEW and len({case.day for case in settled}) >= DAYS


def clear(cases: Iterable[Case]) -> bool:
    """By luck alone this is true in 3 to 4 of 100 (design 14)."""
    settled = [case for case in cases if not case.open]
    if not enough(settled):
        return False
    days: Dict[str, Decimal] = {}
    for case in settled:
        days[case.day] = days.get(case.day, ZERO) + case.money
    whole = sum(days.values(), ZERO)
    return whole * whole >= 4 * sum((money * money for money in days.values()), ZERO)
