"""The days of an account with several stocks, and the evenings on which it decides.

    account_days(stocks)       every day on which the market of at least one stock was open, from that stock's first bar on
    base_day(stocks, first)    the evening on which the account is worth its capital and decides for the first time
    decision_days(...)         the last day of the account in each week, month or quarter
    open_after(stocks)         the next session by the exchange calendars, for the end of the data and for the next decision"""
from __future__ import annotations

from datetime import date
from typing import Any, Callable, Dict, List, Optional, Sequence, Set

import pandas as pd

from backtesting.portfolio.contracts import EVERY, Holding

OpenAfter = Callable[[str], Optional[str]]

#: Two days with the same answer lie in the same week, month or quarter.
_PERIOD: Dict[str, Callable[[str], Any]] = {
    "week": lambda day: date.fromisoformat(day).isocalendar()[:2],
    "month": lambda day: day[:7],
    "quarter": lambda day: (day[:4], (int(day[5:7]) - 1) // 3)}


def _together(lines: Sequence[pd.DatetimeIndex]) -> pd.DatetimeIndex:
    days = lines[0]
    for line in lines[1:]:
        days = days.union(line)
    return days


def account_days(stocks: Sequence[Holding]) -> List[str]:
    """In order. ``MarketData.sessions`` begins with the first bar, so a market counts from the first bar of its first stock on."""
    return _together([stock.market.sessions for stock in stocks]).strftime("%Y-%m-%d").tolist()


def base_day(stocks: Sequence[Holding], first: str) -> str:
    """The last day before ``first`` (the first day of the period) on which a stock of the list has a bar; without one the first day with a bar."""
    bars = _together([stock.market.raw.index for stock in stocks])
    before = int(bars.searchsorted(pd.Timestamp(first)))
    return bars[max(before - 1, 0)].strftime("%Y-%m-%d")


def open_after(stocks: Sequence[Holding]) -> OpenAfter:
    """``open_after(stocks)(day)``: the next session of any market of the list after ``day``, as the calendars have it. Of a year that is in no
    calendar only the weekends are known: then it may say too early a day, never too late a one."""
    from core.market.calendar import SessionClock
    clock, places = SessionClock(), tuple(dict.fromkeys(stock.place for stock in stocks))

    def following(place: str, day: date) -> date:
        while True:
            day = date.fromordinal(day.toordinal() + 1)
            if clock.is_trading_day(place, day):
                return day

    return lambda day: min(following(place, date.fromisoformat(day)) for place in places).isoformat()


def decision_days(days: Sequence[str], every: str, open_after: OpenAfter) -> Set[str]:
    """The evenings of decision among ``days`` (those of the account, the base day first). The base day is always one. The last day is the end of
    its week, month or quarter only when ``open_after`` knows no later session in it."""
    if every not in EVERY:
        raise ValueError(f"every must be one of {', '.join(EVERY)}")
    if every in ("day", "once") or not days:
        return set(days if every == "day" else days[:1])
    period, after = _PERIOD[every], open_after(days[-1])
    ends = {day for day, later in zip(days, days[1:]) if period(day) != period(later)}
    if after is None or period(after) != period(days[-1]):
        ends.add(days[-1])
    return {days[0]} | ends


def next_decision(day: str, every: str, open_after: OpenAfter) -> Optional[str]:
    """The first evening after ``day`` on which it decides again, by the calendars; None for ``once`` and ``day`` (a band has no dates)."""
    if every not in _PERIOD:
        return None
    period, found = _PERIOD[every], open_after(day)
    while found is not None:
        after = open_after(found)
        if after is None or period(after) != period(found):
            return found
        found = after
    return None
