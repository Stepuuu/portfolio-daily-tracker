"""Where a publication stands (``core.facts.place``): the settled examples, and every quarter of an hour of 2026. No network, no clock."""
from datetime import date, datetime, timedelta

import pytest

from core.facts.model import BEFORE, DURING, Place
from core.facts.place import place, side
from core.market.calendar import CN, HK, US, ZONES, SessionClock

CLOCK = SessionClock()

# The program's own calendar, times of the exchange.
SETTLED = [
    (CN, '2026-08-28 20:14', '2026-08-31', BEFORE), (CN, '2026-08-29 10:00', '2026-08-31', BEFORE), (CN, '2026-08-31 09:00', '2026-08-31', BEFORE),
    (CN, '2026-08-31 09:01', '2026-08-31', DURING), (CN, '2026-08-31 15:29', '2026-08-31', DURING), (CN, '2026-08-31 15:30', '2026-09-01', BEFORE),
    (CN, '2026-09-30 19:00', '2026-10-08', BEFORE),
    (HK, '2026-08-31 12:15', '2026-08-31', DURING), (HK, '2026-08-31 16:14', '2026-08-31', DURING), (HK, '2026-08-31 16:20', '2026-09-01', BEFORE),
    (HK, '2026-12-24 12:14', '2026-12-24', DURING), (HK, '2026-12-24 12:15', '2026-12-28', BEFORE),
    (US, '2026-08-26 16:05', '2026-08-26', DURING), (US, '2026-08-26 16:20', '2026-08-26', DURING), (US, '2026-08-26 20:00', '2026-08-27', BEFORE),
    (US, '2026-08-27 04:00', '2026-08-27', BEFORE), (US, '2026-08-27 07:00', '2026-08-27', DURING),
    (US, '2026-11-27 13:20', '2026-11-27', DURING), (US, '2026-11-27 17:00', '2026-11-30', BEFORE),
]


@pytest.mark.parametrize('market, published, session, part', SETTLED)
def test_the_settled_examples(market, published, session, part):
    assert place(market, CLOCK, at=datetime.fromisoformat(published).replace(tzinfo=ZONES[market])) == Place(session, part)


def test_only_the_day_is_known():
    assert place(CN, CLOCK, on=date(2026, 8, 31)) == Place('2026-08-31', DURING)
    assert place(CN, CLOCK, on=date(2026, 8, 29)) == Place('2026-08-31', BEFORE)


@pytest.mark.parametrize('market', [CN, HK, US])
def test_no_moment_of_a_year_contradicts_another(market):
    """Always a day of trading, never one before the publication, and never back to an earlier place."""
    moment, last = datetime(2026, 1, 1, tzinfo=ZONES[market]), ('', BEFORE)
    while moment.year == 2026:
        found = place(market, CLOCK, at=moment)
        assert CLOCK.is_trading_day(market, date.fromisoformat(found.session)) and found.session >= moment.date().isoformat()
        assert (found.session, found.part == DURING) >= (last[0], last[1] == DURING), moment
        last, moment = (found.session, found.part), moment + timedelta(minutes=15)


def test_the_side_of_a_publication():
    days = '2026-09-10', '2026-09-14'
    assert [side(Place(day, part), *days) for day, part in (
        ('2026-09-09', DURING), ('2026-09-10', BEFORE), ('2026-09-10', DURING), ('2026-09-14', DURING), ('2026-09-15', BEFORE))] == [
        'known', 'known', 'same_day', 'same_day', 'later']
    assert side(Place('2020-01-02', BEFORE), None, '2026-09-14') == 'same_day', 'nobody knows how early it can have been'
    assert side(Place('2026-09-15', BEFORE), None, '2026-09-14') == 'later'
