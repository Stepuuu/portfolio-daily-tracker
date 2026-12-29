"""What may be said of one number of a report: the growth as it is shown, or words where a percentage would be nonsense, and whether it is
the number that was first published. Pure: no clock, no network, no database. Numbers are decimal strings.
"""
from __future__ import annotations

from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import NamedTuple, Optional, Sequence, Tuple

from core.facts.model import FRESH_DAYS, LATER, PROFIT, TEXT, UNTOUCHED, Figure

TURNED_PROFIT, TURNED_LOSS, STILL_LOSS_MORE, STILL_LOSS_LESS = 'turned_profit', 'turned_loss', 'still_loss_more', 'still_loss_less'
NO_BASE, OVER_TEN = 'no_base', 'over_ten'
TENTH, MOST = Decimal('0.1'), Decimal('999.9')


def _number(text: Optional[str]) -> Optional[Decimal]:
    return None if text is None else Decimal(text)


def growth(value: Optional[str], last_year: Optional[str], printed: Optional[str], metric: str) -> Tuple[Optional[str], Optional[str]]:
    """``(growth in percent, words)``, one of the two or neither.

    The growth is the ``printed`` one, else worked out from the two values, to one decimal (half up). Words instead: a loss in one of the
    two years, nothing to compare with (last year 0; for revenue also below 0), more than 999.9 %. Neither: a loss while last year's value
    is not known, or no numbers at all.
    """
    now, before = _number(value), _number(last_year)
    if metric == PROFIT and now is not None and (now < 0 or before is not None and before < 0):
        if before is None:
            return None, None
        if now >= 0:
            return None, TURNED_PROFIT
        if before >= 0:
            return None, TURNED_LOSS
        return None, STILL_LOSS_MORE if now < before else STILL_LOSS_LESS
    if before is not None and before <= 0:
        return None, NO_BASE
    rate = _number(printed)
    if rate is None:
        if now is None or before is None:
            return None, None
        rate = (now / before - 1) * 100
    rounded = rate.quantize(TENTH, ROUND_HALF_UP)
    if rounded > MOST:
        return None, OVER_TEN
    return format(rounded if rounded else abs(rounded), 'f'), None


class Evidence(NamedTuple):
    grade: str                              # text | untouched | later
    row: Figure                             # the version that counts
    fresh: bool                             # untouched, and so young that the source may still put it right
    now: Optional[Figure]                   # what the source says today, when its growth is another one


def evidence(rows: Sequence[Figure], today: date, next_on: Optional[str] = None) -> Evidence:
    """Which version of a number was the one first published, from all stored ones, in the order they were stored.

    A printed page proves itself (``text``). Else a row counts that the source had not touched since the publication when it was stored
    (``untouched``), unless the source gave another number before the same report of the next year was out (``next_on``, its formal day,
    None while it is not): then nobody knows which of the two was published, and the figure is only ``later``. A touch from that day on
    is the next report's and proves nothing against it. Numbers that differ on the very day of publication are the source putting itself
    right: the last of them counts.
    """
    last = next((row for row in reversed(rows) if row.grade != TEXT), rows[-1])
    page = next((row for row in rows if row.grade == TEXT), None)
    if page is not None:
        return Evidence(TEXT, page, False, _changed(page, last))
    first = next((row for row in rows if row.grade == UNTOUCHED), None)
    if first is not None:
        kept = [row for row in rows if row.grade == UNTOUCHED and row.touched_on == first.touched_on][-1]
        others = [row for row in rows if row.touched_on != first.touched_on and (next_on is None or row.touched_on < next_on)]
        if all(_numbers(row) == _numbers(kept) for row in others):
            return Evidence(UNTOUCHED, kept, (today - date.fromisoformat(kept.published_on)).days < FRESH_DAYS, _changed(kept, last))
    return Evidence(LATER, last, False, None)


def _numbers(row: Figure) -> Tuple[Optional[Decimal], Optional[Decimal]]:
    return _number(row.value), _number(row.growth)


def _changed(shown: Figure, last: Figure) -> Optional[Figure]:
    """``last`` when its growth is another one than the growth shown, by a tenth of a point or more."""
    if last is shown or shown.growth is None or last.growth is None:
        return None
    return last if abs(Decimal(last.growth) - Decimal(shown.growth)) >= TENTH else None
