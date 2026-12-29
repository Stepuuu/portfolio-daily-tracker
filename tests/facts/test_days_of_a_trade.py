"""The days on which a trade can have happened (``core.facts.place.days_of``), with the program's own snapshots and changes: the settled
examples, every pair of neighbouring days of 2026, and random trades against random publications whose true order is known."""
import random
from datetime import date, datetime, time, timedelta
from decimal import Decimal as D
from types import SimpleNamespace

import pytest

from core import portfolio_days
from core.facts.place import days_of, place, side
from core.market.calendar import CN, HK, SHANGHAI, US, ZONES, SessionClock
from core.trade_review import Step

CLOCK = SessionClock()
LISTING = {CN: ('SHA:600999', 'CNY'), HK: ('HKG:09999', 'HKD'), US: ('NASDAQ:DEMOX', 'USD')}
KINDS = ((0, 100), (100, 200), (200, 100), (100, 0))                 # new, more, fewer, all sold
DAYS = [day for day in (date(2026, 1, 5) + timedelta(days=n) for n in range(355)) if CLOCK.is_trading_day(CN, day)]


def made_on(day: str) -> datetime:
    """When the snapshot of a day is made on an ordinary day."""
    return datetime.combine(date.fromisoformat(day), time(16, 10), tzinfo=SHANGHAI)


def snapshot(market, day, quantity, made):
    ticker, currency = LISTING[market]
    rate = D(7) if currency == 'USD' else D(1)
    held = {portfolio_days.identity_of(ticker): portfolio_days.Holding(ticker, 'Sample', currency, D(quantity), D(10), D(10), rate, D(quantity) * 70)}
    account = portfolio_days.AccountDay(D(1000), D(1000), D(0), D(1000), {'CNY': D(1000)}, None, held if quantity else {})
    return portfolio_days.Snapshot(day, made.isoformat(), {'USD': D(7), 'HKD': D('0.9')}, False, (), {'A': account})


def from_snapshots(market, first, second, before, after, made=None):
    """``(the program's step, its first and last day)`` of a change between the snapshots of two days."""
    made = made or made_on(second)
    [change] = portfolio_days.quantity_changes({first: snapshot(market, first, before, made_on(first)),
                                                second: snapshot(market, second, after, made)}, [])
    step = Step(change, change.session or change.date)
    return step, days_of(market, CLOCK, step, made=made)


def from_ledger(market, day, us_days=None):
    return days_of(market, CLOCK, Step(SimpleNamespace(source='ledger'), day), us_days=us_days)


def where(market, published, days):
    return side(place(market, CLOCK, at=datetime.fromisoformat(published).replace(tzinfo=ZONES[market])), *days)


@pytest.mark.parametrize('market, first, second, before, after, expected, published', [
    (CN, '2026-09-10', '2026-09-14', 0, 300, ('2026-09-14', '2026-09-10', '2026-09-14'), {
        '2026-09-10 08:30': 'known', '2026-09-10 20:00': 'same_day', '2026-09-11 20:00': 'same_day', '2026-09-14 20:00': 'later'}),
    # A complete sale stands on the snapshot before it.
    (CN, '2026-09-10', '2026-09-11', 300, 0, ('2026-09-10', '2026-09-10', '2026-09-11'), {'2026-09-10 20:00': 'same_day', '2026-09-11 20:00': 'later'}),
    (US, '2026-08-26', '2026-08-27', 0, 100, ('2026-08-26', '2026-08-25', '2026-08-26'), {
        '2026-08-25 03:00': 'known', '2026-08-26 07:00': 'same_day', '2026-08-26 16:20': 'same_day', '2026-08-27 07:00': 'later'}),
])
def test_worked_out_from_snapshots(market, first, second, before, after, expected, published):
    step, days = from_snapshots(market, first, second, before, after)
    assert (step.day, *days) == expected
    assert {moment: where(market, moment, days) for moment in published} == published


def test_booked_in_the_ledger():
    assert from_ledger(CN, '2026-08-31') == from_ledger(HK, '2026-08-31') == ('2026-08-31', '2026-08-31')
    assert from_ledger(CN, '2026-08-29') == ('2026-08-28', '2026-08-29'), 'a Saturday: the Friday before it, or a purchase dated late'
    assert from_ledger(US, '2026-08-27') == from_ledger(US, '2026-08-27', 'shanghai') == ('2026-08-26', '2026-08-27')
    assert from_ledger(US, '2026-08-27', 'new_york') == ('2026-08-27', '2026-08-27')
    assert from_ledger(US, '2026-08-31') == ('2026-08-28', '2026-08-31'), 'a Monday in Beijing can be the Friday of New York'
    assert from_ledger(US, '2026-08-29') == from_ledger(US, '2026-08-29', 'new_york') == ('2026-08-28', '2026-08-29')


def test_without_an_earlier_snapshot_nothing_is_known_to_have_been_out():
    step = Step(SimpleNamespace(source='snapshot', prev_date=None, date='2026-09-14'), '2026-09-14')
    days = days_of(CN, CLOCK, step, made=made_on('2026-09-14'))
    assert days == (None, '2026-09-14') and where(CN, '2020-01-02 20:00', days) == 'same_day'
    assert days_of(CN, CLOCK, step) == days, 'and when it is not known when the snapshot was made, its own day counts'


@pytest.mark.parametrize('market', [CN, HK, US])
def test_every_pair_of_neighbouring_days(market):
    dated_early = 0
    for first, second in zip(DAYS, DAYS[1:]):
        for before, after in KINDS:
            step, (begin, end) = from_snapshots(market, first.isoformat(), second.isoformat(), before, after)
            assert begin <= step.day <= end, (first, second, before, after)
            dated_early += after == 0 and end > step.day
    assert dated_early > 200, 'the case that needs a last day of its own is nearly every complete sale'


HOURS = {CN: [(9.25, 11.5), (13, 15.5)], HK: [(9, 12), (13, 16.17)], US: [(4, 20)]}


def random_trade(chance, market):
    day = chance.choice([day for day in DAYS[5:-8] if CLOCK.is_trading_day(market, day)])
    hour = chance.uniform(*chance.choice(HOURS[market]))
    if CLOCK.early_close(market, day):
        hour = min(hour, 11.9 if market == HK else 16.9)
    return datetime.combine(day, time(0), tzinfo=ZONES[market]) + timedelta(seconds=int(hour * 3600))


def against(chance, market, traded, days):
    """How many of some publications before and after the trade are on the right side, open, and on the wrong one."""
    found = {'right': 0, 'open': 0, 'known': 0, 'later': 0}
    for _ in range(6):
        published = traded + timedelta(minutes=chance.randint(-4 * 1440, 4 * 1440))
        truth, said = 'known' if published < traded else 'later', side(place(market, CLOCK, at=published), *days)
        found['right' if said == truth else 'open' if said == 'same_day' else said] += 1
    return found


def total(rows):
    return {name: sum(row[name] for row in rows) for name in ('right', 'open', 'known', 'later')}


@pytest.mark.parametrize('market', [CN, HK, US])
def test_against_the_truth_from_snapshots(market):
    """``known`` is never something published after the trade. ``later`` is never something published before it, but in New York for the
    ten minutes between four in the morning and the snapshot."""
    chance, rows, first_design = random.Random(20261226), [], []
    for _ in range(700):
        traded = random_trade(chance, market)
        entered = traded + timedelta(minutes=chance.choice([1, 30, 600]))
        at = next(n for n, day in enumerate(DAYS) if made_on(day.isoformat()) > entered)
        first, second = DAYS[at - 1].isoformat(), DAYS[at].isoformat()
        step, days = from_snapshots(market, first, second, *chance.choice(KINDS))
        rows.append(against(chance, market, traded, days))
        day_after = next(day for day in (date.fromisoformat(first) + timedelta(days=n) for n in range(1, 30)) if CLOCK.is_trading_day(market, day))
        first_design.append(against(chance, market, traded, (day_after.isoformat(), step.day)))
    found = total(rows)
    assert found['known'] == 0 and found['later'] <= (3 if market == US else 0) and found['right'] > 2.0 * found['open'] > 0
    assert total(first_design)['known'] + total(first_design)['later'] > 50, 'the day after the earlier snapshot is not enough'


@pytest.mark.parametrize('market, said, dated', [(CN, None, 'own'), (HK, None, 'own'), (US, None, 'own'), (US, None, 'beijing'), (US, 'new_york', 'own')])
def test_against_the_truth_from_the_ledger(market, said, dated):
    chance, rows = random.Random(7), []
    for _ in range(1500):
        traded = random_trade(chance, market)
        day = (traded.astimezone(SHANGHAI) if dated == 'beijing' else traded).date().isoformat()
        rows.append(against(chance, market, traded, from_ledger(market, day, said)))
    found = total(rows)
    assert found['known'] == found['later'] == 0 and found['right'] > 2.5 * found['open'] > 0
