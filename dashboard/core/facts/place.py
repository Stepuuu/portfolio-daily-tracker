"""Where a publication stands in the days of trading, on which days a trade can have happened, and what was out before it.

A trade has a day and no time, sometimes not even a sure day. So there are three answers and not two: what came out before the first
moment at which it can have happened was ``known``, what came out after the last one is ``later``, and all between is ``same_day``: nobody
can say which came first. Pure: the calendar is handed in, no clock, no network, no database. Days are ``YYYY-MM-DD``.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Optional, Tuple

from core.facts.model import BEFORE, DAY_ENDS, DURING, KNOWN, LATER_SIDE, NEW_YORK, READ_BY, SAME_DAY, SHORT_DAY_ENDS, Place
from core.market.calendar import US, ZONES, SessionClock, snapshot_clock, snapshot_session


def place(market: str, clock: SessionClock, *, at: Optional[datetime] = None, on: Optional[date] = None) -> Place:
    """The first trading day whose decisions a publication can be part of, and whether all of that day is (``before``) or only what came
    after it (``during``). ``at``: the moment it was published; ``on``: its day, when no more is known."""
    local = at.astimezone(ZONES[market]) if at is not None else None
    day = local.date() if local is not None else on
    if not clock.is_trading_day(market, day):
        return Place(_next_day(market, clock, day), BEFORE)
    if local is None:
        return Place(day.isoformat(), DURING)
    if local.time() <= READ_BY[market]:
        return Place(day.isoformat(), BEFORE)
    ends = SHORT_DAY_ENDS[market] if market in SHORT_DAY_ENDS and clock.early_close(market, day) else DAY_ENDS[market]
    return Place(day.isoformat(), DURING) if local.time() < ends else Place(_next_day(market, clock, day), BEFORE)


def _next_day(market: str, clock: SessionClock, day: date) -> str:
    day += timedelta(days=1)
    while not clock.is_trading_day(market, day):
        day += timedelta(days=1)
    return day.isoformat()


def days_of(market: str, clock: SessionClock, step, *, us_days: Optional[str] = None, made: Optional[datetime] = None
            ) -> Tuple[Optional[str], str]:
    """``(first, last)``: the days between which a trade (``trade_review.Step``) happened, both counted. ``first`` None: not known.

    * Booked in the ledger: its day. In New York also the trading day before, for the ledger may have Beijing's date, on which New York
      still trades its day before; not when ``us_days`` says that this account's dates are New York's. A day without trading: from the
      trading day before it.
    * Worked out from two snapshots: from the day the earlier one booked, for it may have been made before his trade of that day, to the
      day under way or over when the later one was ``made``. ``step.day`` alone would not do: a complete sale stands on the day of the
      snapshot *before* it.
    """
    change, day = step.change, date.fromisoformat(step.day)
    booked = day if clock.is_trading_day(market, day) else clock.previous_trading_day(market, day)
    if change.source == 'ledger':
        either = market == US and us_days != NEW_YORK and booked == day
        return (clock.previous_trading_day(market, day) if either else booked).isoformat(), step.day
    first = snapshot_session(clock, market, change.prev_date) if change.prev_date else None
    shown = snapshot_session(clock, market, change.date)
    if made is not None:
        shown = max(shown, snapshot_clock(market, change.date, made).session_of(market))
    return first and min(first, day).isoformat(), max(shown, day).isoformat()


def side(placed: Place, first_day: Optional[str], last_day: str) -> str:
    """``known``, ``same_day`` or ``later``: a publication against the days on which a trade can have happened."""
    if first_day is not None and (placed.session < first_day or placed.session == first_day and placed.part == BEFORE):
        return KNOWN
    return LATER_SIDE if placed.session > last_day else SAME_DAY
