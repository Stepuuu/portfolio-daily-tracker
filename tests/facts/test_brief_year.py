"""All of 2027 with the program's calendar: every publication of the three markets stands in exactly one pre-market brief.

The store looks at 08:15 and 21:40 on every calendar day, the brief is made at 08:45 on the mainland's trading days and, on every
fifth of them, once more at 11:00. The longest pause is from 4 to 15 February.
"""
from collections import Counter
from datetime import date, datetime, time, timedelta

import pytest

from core import desk_store
from core.facts import brief as events
from core.facts import store
from core.facts.model import SOURCE_DAYS, SOURCE_NOTICES
from core.market.calendar import CN, HK, SHANGHAI, US, SessionClock
from core.routines import briefs
from tests.facts.test_brief import desk, notice  # noqa: F401 (the fixture)

LISTING = {CN: 'SHA:600001', HK: 'HKG:00001', US: 'NASDAQ:EXMP'}
TIMES = {CN: ('07:30', '12:18', '17:48', '20:12'), HK: ('07:30', '12:18', '17:48', '20:12'), US: ('07:00', '09:00', '16:12', '17:24')}
DAYS = [date(2026, 12, 28) + timedelta(days=n) for n in range(369)]
CALENDAR = SessionClock()


def beijing(day: date, hour: int, minute: int) -> datetime:
    return datetime.combine(day, time(hour, minute), tzinfo=SHANGHAI)


def publications(market: str, days) -> dict:
    """``{title: Notice}``: four on every trading day of the market, half of them important."""
    found = {}
    for day in days:
        if CALENDAR.is_trading_day(market, day):
            for n, clock in enumerate(TIMES[market]):
                title = f'{day} {clock}'
                found[title] = notice(LISTING[market], title, title, 'C' if n % 2 else 'N', n % 2)
    return found


def stand_in(part) -> list:
    """The titles that this section lists; every announcement it counts is among them."""
    listed = [item['title']['untrusted_text'] for fact in part['facts'] for item in fact.get('items') or [] if 'title' in item]
    counted = sum(fact['value'] for fact in part['facts'] if fact['metric'] in ('company_notice_count', 'other_notice_count'))
    quiet = [fact for fact in part['facts'] if fact['metric'] == 'quiet_company_count']
    assert len(listed) == counted + sum(len(fact.get('items') or []) for fact in quiet)
    return listed


@pytest.mark.parametrize('quarter', [1, 2, 3, 4])
@pytest.mark.parametrize('market', [CN, HK, US])
def test_every_publication_of_2027_stands_in_exactly_one_brief(market, quarter):
    first = date(2027, 3 * quarter - 2, 1)
    days = [day for day in DAYS if first - timedelta(days=16) <= day <= first + timedelta(days=106)]
    wanted = publications(market, days[2:])
    waiting = sorted(wanted.values(), key=lambda item: datetime.fromisoformat(item.published_at))
    key, held = LISTING[market], [('账户甲', LISTING[market], '示例公司')]
    stands_in, again, made = {title: [] for title in wanted}, Counter(), 0

    def look(moment: datetime) -> None:
        due = [item for item in waiting if datetime.fromisoformat(item.published_at) <= moment]
        del waiting[:len(due)]
        with desk_store.pinned_now(moment):
            store.save_notices(due)
            for source in (SOURCE_NOTICES, SOURCE_DAYS):
                store.save_cover(key, source, first=days[0], last=moment.date(), ok=True)

    def make(moment: datetime) -> list:
        day = moment.date().isoformat()
        part = events.section(held, SessionClock(lambda: moment), day)
        briefs.save(briefs.assemble(briefs.PREMARKET, day, moment, [part]))
        return stand_in(part)

    for day in days:
        look(beijing(day, 8, 15))
        if CALENDAR.is_trading_day(CN, day):
            titles = make(beijing(day, 8, 45))
            made += 1
            if made % 5 == 0:
                assert make(beijing(day, 11, 0)) == titles
                again[day] += 1
            for title in titles:
                stands_in[title].append(day)
        look(beijing(day, 21, 40))

    last = [day for day in days if CALENDAR.is_trading_day(CN, day)][-1]
    seen = {title: days_ for title, days_ in stands_in.items() if datetime.fromisoformat(wanted[title].published_at) < beijing(last, 8, 0)}
    assert len(seen) > 200 and len(again) > 10
    assert {title: days_ for title, days_ in seen.items() if len(days_) != 1} == {}
    assert not waiting or datetime.fromisoformat(waiting[0].published_at) > beijing(days[-1], 21, 40)


def test_the_brief_of_15_february_holds_the_eleven_days_since_the_4th():
    trading = [day for day in DAYS if CALENDAR.is_trading_day(CN, day)]
    pauses = [(b - a).days for a, b in zip(trading, trading[1:])]
    assert max(pauses) == 11 and (date(2027, 2, 4), date(2027, 2, 15)) in set(zip(trading, trading[1:]))
