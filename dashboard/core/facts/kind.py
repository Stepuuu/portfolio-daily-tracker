"""Whether a listing is a company or a fund: a fund has no results and no company announcements. No clock, no network, no database.

``core.market.instruments.parse`` calls everything that is listed ``equity``, and a name alone misleads: Hong Kong's property trusts
have 基金 in theirs and publish results like a company.
"""
from __future__ import annotations

import re
from datetime import date
from typing import Iterable, Optional

from core.facts.model import FUND, FUND_DAYS, MAYBE_FUND, STOCK, Cover, Notice
from core.importers.codes import a_share
from core.market.instruments import CN, parse

# In an English name a word of its own: not Fundamental, not Trustmark. Chinese characters may stand right beside it (南方恒生ETF).
FUND_NAME = re.compile(r'基金|信托|信託|(?<![A-Za-z])(?:ETFs?|Trust|Funds?)(?![A-Za-z])', re.IGNORECASE)


def kind_of(ticker: str, name: Optional[str], notices: Iterable[Notice], cover: Optional[Cover]) -> str:
    """``stock``, ``fund`` or ``maybe_fund``. The first of these that holds:

    results or a regular report among ``notices``: a company, whatever it is called; a mainland code of the funds' ranges, elsewhere (and
    for a code of no range) a name that says so: a fund; ``FUND_DAYS`` days of complete announcements without any results: perhaps a
    fund. Else a company.
    """
    if any(notice.kind == 'R' for notice in notices):
        return STOCK
    instrument = parse(ticker)
    by_code = a_share(instrument.code).kind if instrument.market == CN else None
    if by_code in ('etf', 'fund') or by_code is None and FUND_NAME.search(name or ''):
        return FUND
    return MAYBE_FUND if _complete_days(cover) >= FUND_DAYS else STOCK


def _complete_days(cover: Optional[Cover]) -> int:
    """How many days the list of announcements is complete for, the first and the last counted."""
    if cover is None or not cover.first_day or not cover.last_day:
        return 0
    return (date.fromisoformat(cover.last_day) - date.fromisoformat(cover.first_day)).days + 1
