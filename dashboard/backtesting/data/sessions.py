"""The days an exchange was open.

Known from the shipped holiday table (``core/market/holidays.json``, 2021 on) and, before it, from the days the market's index has
a bar with a volume. A bar of a stock never makes a session: Hong Kong's storm closures of 2023-07-17, 2023-09-01 and 2023-09-08
have rows with volume 0 at some sources.
"""
from __future__ import annotations

from typing import Iterable, Optional

import pandas as pd

from backtesting.data.store import MARKETS, _session_clock

#: The index whose days stand for the exchange's before the holiday table begins.
SESSION_INDEX = {"CN": "IDX:000300", "HK": "IDX:HSI", "US": "IDX:SPX"}


def table_begins(market: str) -> Optional[pd.Timestamp]:
    """The first day the holiday table decides about."""
    years = _session_clock().table_years(market) if market in MARKETS else []
    return pd.Timestamp(years[0], 1, 1) if years else None


def session_days(bars: Optional[pd.DataFrame]) -> Optional[pd.DatetimeIndex]:
    """The days of an index's bars that were sessions: those with a volume, and after the first of them those on which its level moved
    (Tencent has the Hang Seng of 2000-12-01 without a volume). Before the source knows any volume nothing is known."""
    if bars is None or bars.empty:
        return None
    traded = bars["volume"] > 0
    if "high" in bars and "low" in bars:
        traded |= (bars["high"] > bars["low"]) & traded.cummax()
    days = bars.index[traded]
    return pd.DatetimeIndex(days).normalize() if len(days) else None


def was_closed(market: str, day) -> Optional[bool]:
    """Whether the exchange was closed on ``day``: a weekend, or a closure of the holiday table; None when the table does not know the year."""
    moment = pd.Timestamp(day)
    if moment.weekday() >= 5:
        return True
    clock = _session_clock()
    return not clock.is_trading_day(market, moment.date()) if moment.year in clock.table_years(market) else None


def expected_sessions(market: str, start, end, index_days: Optional[Iterable] = None) -> Optional[pd.DatetimeIndex]:
    """The days in [start, end] on which the exchange was open; None when nothing is known about them.

    ``index_days``: the sessions the market's index shows (``session_days``), used before the holiday table begins. When they do not
    reach back to ``start`` the answer begins later, with the first day that is known."""
    first, last = pd.Timestamp(start).normalize(), pd.Timestamp(end).normalize()
    begins = table_begins(market)
    if begins is None or last < first:
        return None
    clock = _session_clock()
    known_until = pd.Timestamp(clock.table_years(market)[-1], 12, 31)
    days = [day for day in pd.bdate_range(max(first, begins), min(last, known_until)) if clock.is_trading_day(market, day.date())]
    if first < begins and index_days is not None:
        earlier = pd.DatetimeIndex(index_days)
        days = [*earlier[(earlier >= first) & (earlier <= last) & (earlier < begins)], *days]
    return pd.DatetimeIndex(days, name=None).as_unit("ns") if days else None
