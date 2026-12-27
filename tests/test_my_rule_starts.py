"""From which session a version of the standing rule counts, and which versions a stock in an account is under (core/my_rule/starts.py)."""
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from core.market.calendar import SHANGHAI, SessionClock
from core.my_rule import starts
from core.my_rule.store import Version

CLOCK = SessionClock()
ZONES = {'a_share': SHANGHAI, 'hk': ZoneInfo('Asia/Hong_Kong'), 'us': ZoneInfo('America/New_York')}


def begins(word, moment):
    return starts.starts_at(datetime.fromisoformat(moment).replace(tzinfo=ZONES[word]), CLOCK)[word]


@pytest.mark.parametrize('moment, wanted', [
    ('2026-03-01 20:14', ('2026-03-02', '2026-03-02', '2026-03-02')),      # a Sunday
    ('2026-03-13 21:02', ('2026-03-16', '2026-03-16', '2026-03-13')),      # New York opens half an hour later
    ('2026-03-16 10:15', ('2026-03-17', '2026-03-17', '2026-03-16'))])
def test_the_table_of_the_design(moment, wanted):
    found = starts.starts_at(datetime.fromisoformat(moment).replace(tzinfo=SHANGHAI), CLOCK)
    assert tuple(found[word] for word in ('a_share', 'hk', 'us')) == wanted


@pytest.mark.parametrize('word, today', [('a_share', ('08:59', '09:00', '09:14')), ('hk', ('08:30', '08:59')), ('us', ('09:00', '09:20', '09:29'))])
def test_today_counts_only_before_the_first_price_of_the_day(word, today):
    """In the time of the exchange, on Monday 16 March. At noon the afternoon is not a session of its own."""
    for time in today:
        assert begins(word, f'2026-03-16 {time}') == '2026-03-16', time
    for time in ('09:30', '10:15', '12:10', '14:00', '15:30', '21:02'):
        assert begins(word, f'2026-03-16 {time}') == '2026-03-17', time
    assert begins('a_share', '2026-03-16 09:15') == '2026-03-17' and begins('hk', '2026-03-16 09:00') == '2026-03-17'


def test_weekends_holidays_and_summer_time():
    assert begins('a_share', '2026-03-13 15:30') == '2026-03-16', 'Friday after the close'
    assert begins('a_share', '2026-09-30 20:00') == '2026-10-08' and begins('hk', '2026-09-30 20:00') == '2026-10-02'
    # New York changes its clocks on 8 March 2026: half past nine there is 22:30 and then 21:30 in Shanghai.
    of = lambda moment: starts.starts_at(datetime.fromisoformat(moment).replace(tzinfo=SHANGHAI), CLOCK)['us']      # noqa: E731
    assert (of('2026-03-06 22:00'), of('2026-03-06 22:31')) == ('2026-03-06', '2026-03-09')
    assert (of('2026-03-09 21:29'), of('2026-03-09 21:31')) == ('2026-03-09', '2026-03-10')


# -- the versions a stock is under -----------------------------------------------------------------------

A, B = ({'version': 2, 'entry': {'rule': 'always'}, 'exits': [], 'stop_pct': pct} for pct in (8, 5))


def version(number, first, rule=A, accounts=(), tickers=(), **by_market):
    return Version(id=number, confirmed_at='2026-03-01T20:00:00+08:00', name=None if rule is None else 'x', rule=rule, origin='stop' if rule is None else 'own',
                   source=None, source_sha256=None, starts={'a_share': first, 'hk': first, 'us': first, **by_market}, accounts_out=tuple(accounts), tickers_out=tuple(tickers))


def told(found):
    return [([(step.first, step.rule['stop_pct']) for step in stretch.steps], stretch.until) for stretch in found]


def test_a_change_goes_on_and_a_stop_ends_the_stretch():
    versions = [version(1, '2026-03-02'), version(2, '2026-03-16', B), version(3, '2026-03-20', None), version(4, '2026-03-25', A)]
    assert told(starts.stretches(versions, 'a_share', 'a', 'SHA:600519')) == [
        ([('2026-03-02', 8), ('2026-03-16', 5)], '2026-03-19'), ([('2026-03-25', 8)], None)]


def test_a_version_that_never_began_in_a_market_was_not_there():
    """Confirmed again on the same evening; in New York the first one was already in force."""
    versions = [version(1, '2026-03-02'), version(2, '2026-03-16', B, us='2026-03-13'), version(3, '2026-03-16', A, us='2026-03-16')]
    assert told(starts.stretches(versions, 'a_share', 'a', 'SHA:600519')) == [([('2026-03-02', 8)], None)], 'and the third asks for what the first asked for'
    assert told(starts.stretches(versions, 'us', 'a', 'NASDAQ:NVDA')) == [([('2026-03-02', 8), ('2026-03-13', 5), ('2026-03-16', 8)], None)]
    assert starts.stretches([version(1, '2026-03-02'), version(2, '2026-03-02', None)], 'hk', 'a', 'HKG:00700') == []


def test_leaving_out_ends_it_for_that_stock_alone_and_coming_back_begins_anew():
    versions = [version(1, '2026-03-02'), version(2, '2026-03-10', A, tickers=['HKG:700']), version(3, '2026-03-16', A, accounts=['b'])]
    assert told(starts.stretches(versions, 'hk', 'a', 'HKG:00700')) == [([('2026-03-02', 8)], '2026-03-09'), ([('2026-03-16', 8)], None)], 'one listing, two spellings'
    assert told(starts.stretches(versions, 'hk', 'a', 'HKG:09988')) == [([('2026-03-02', 8)], None)], 'what is left out of it is no new step'
    assert told(starts.stretches(versions, 'hk', 'b', 'HKG:09988')) == [([('2026-03-02', 8)], '2026-03-13')]


def test_accounts_that_share_a_stretch_are_worked_out_together():
    versions = [version(1, '2026-03-02'), version(2, '2026-03-16', B, accounts=['b'])]
    found = starts.courses(versions, 'a_share', 'SHA:600519', ['a', 'b', 'c', 'a'])
    assert [(course.first, course.accounts, course.versions, course.stretch.until) for course in found] == [
        ('2026-03-02', ('b',), (1,), '2026-03-13'), ('2026-03-02', ('a', 'c'), (1, 2), None)]


def test_a_course_reaches_as_far_as_a_close_is_known():
    [course] = starts.courses([version(1, '2026-03-02'), version(2, '2026-03-16', None)], 'a_share', 'SHA:600519', ['a'])
    assert starts.until_now(course, '2026-02-27') is None
    assert starts.until_now(course, '2026-03-13').stretch.until is None, 'on its last evening it is still in force'
    assert starts.until_now(course, '2026-03-16').stretch.until == '2026-03-13'
    [course] = starts.courses([version(1, '2026-03-02'), version(2, '2026-03-16', B)], 'a_share', 'SHA:600519', ['a'])
    assert starts.until_now(course, '2026-03-13').versions == (1,) and starts.until_now(course, '2026-03-16').versions == (1, 2)
