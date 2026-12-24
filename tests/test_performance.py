"""core.performance: returns, drawdown, ranges and borrowing. Every expected figure is worked out by hand in the comments
or by another library; every row, name and code is invented."""
from datetime import date, timedelta
from decimal import Decimal
from itertools import accumulate
import statistics

import pandas as pd
import pytest

from core import performance as figures
from core.market.calendar import SessionClock
from core.market.closes import Closes
from core.portfolio_days import DayRow, load_history, load_snapshots
from tests.fakes import FakeClock
from tests.test_portfolio_days import group, held, row, write_history, write_snapshot

D = Decimal
CLOCK = SessionClock(FakeClock('2026-12-23 20:00'))
MON, TUE, WED, THU, FRI = '2026-03-02', '2026-03-03', '2026-03-04', '2026-03-05', '2026-03-06'


def rows(*entries):
    """``(day, value, contributed[, stored flow])``; a weekend day stands on its Friday, as the reader puts it."""
    found = []
    for day, value, contributed, *stored in entries:
        real = date.fromisoformat(day)
        axis = real - timedelta(days=max(real.weekday() - 4, 0))
        found.append(DayRow(axis.isoformat(), day, D(str(value)), D(str(contributed)), D(str(stored[0])) if stored else None))
    return found


def weekdays(count, start='2026-01-05'):
    return [day.strftime('%Y-%m-%d') for day in pd.bdate_range(start, periods=count)]


def grown(changes, flows=None, start=1000):
    """The rows of a portfolio with these daily returns, and money arriving at the end of a day."""
    flows, value, paid = flows or {}, D(start), D(start)
    found = [(value, paid)]
    for position, change in enumerate(changes, 1):
        flow = D(str(flows.get(position, 0)))
        value, paid = value * (1 + D(str(change))) + flow, paid + flow
        found.append((value, paid))
    return rows(*[(day, value, paid) for day, (value, paid) in zip(weekdays(len(found)), found)])


def asked(entries, snapshots=None, **more):
    return figures.performance(entries, snapshots or {}, clock=more.pop('clock', CLOCK), **more)


def value(payload, name):
    metric = payload['summary'][name]
    assert (metric['value'] is None) == (metric['reason'] is not None), name
    return metric['value']


# The week every hand calculation below uses:
#   Mon 1000    paid 1000
#   Tue 1100    paid 1000   +100   / 1000 = +10%   index 1.1
#   Wed 1545    paid 1500   1545 - 1100 - 500 = -55 / 1100 = -5%   1.045
#   Thu 1390.5  paid 1500   -154.5 / 1545 = -10%   0.9405
#   Fri 1529.55 paid 1500   +139.05 / 1390.5 = +10%   1.03455
WEEK = rows((MON, 1000, 1000), (TUE, 1100, 1000), (WED, 1545, 1500), (THU, '1390.5', 1500), (FRI, '1529.55', 1500))


# -- returns -----------------------------------------------------------------------------------------

def test_a_week_by_hand():
    payload = asked(WEEK)
    assert [(p['date'], p['flow'], p['pnl'], p['return'], p['index']) for p in payload['points']] == [
        (MON, None, None, None, '1'), (TUE, '0', '100.00', '0.1', '1.1'), (WED, '500.00', '-55.00', '-0.05', '1.045'),
        (THU, '0', '-154.50', '-0.1', '0.9405'), (FRI, '0', '139.05', '0.1', '1.03455')]
    # Against the high of 1.1: 1.045 / 1.1 - 1, 0.9405 / 1.1 - 1, 1.03455 / 1.1 - 1
    assert [p['drawdown'] for p in payload['points']] == ['0', '0', '-0.05', '-0.145', '-0.0595']
    assert value(payload, 'pnl') == '29.55'                       # 1529.55 - 1000 - 500
    assert value(payload, 'twr') == '0.03455'
    assert value(payload, 'simple_return') == '0.0197'            # 29.55 / 1500
    assert value(payload, 'max_drawdown') == '-0.145'
    assert payload['drawdown'] == {'peak_date': TUE, 'trough_date': THU, 'recovered_date': None}
    assert payload['current_drawdown'] == {'value': '-0.0595', 'reason': None, 'peak_date': TUE, 'days_since_peak': 3}
    assert (payload['win_days'], payload['return_days'], value(payload, 'win_rate')) == (2, 4, '0.5')
    assert (value(payload, 'avg_gain'), value(payload, 'avg_loss')) == ('0.1', '-0.075')      # (0.05 + 0.1) / 2
    assert value(payload, 'payoff') == '1.3333333333'
    assert [day['date'] for day in payload['best_days']] == [FRI, TUE]
    assert payload['worst_days'] == [{'date': THU, 'source_date': THU, 'return': '-0.1', 'pnl': '-154.50'},
                                     {'date': WED, 'source_date': WED, 'return': '-0.05', 'pnl': '-55.00'}]
    # Too short for the rest, and it says so.
    assert {name: payload['summary'][name]['reason'] for name in ('annualized', 'money_weighted', 'volatility', 'sharpe')} == {
        'annualized': figures.NOT_ANNUAL, 'money_weighted': figures.NOT_WEIGHTED,
        'volatility': figures.FEW_RECORDS, 'sharpe': figures.FEW_RECORDS}
    assert (payload['as_of'], payload['first_date'], payload['observations']) == (FRI, MON, 5)
    assert payload['range'] == {'key': 'all', 'from': MON, 'to': FRI, 'base_date': MON}


CHANGES = ['0.02', '-0.03', '0.01', '0.004', '-0.015', '0.03', '0', '-0.01']


@pytest.mark.parametrize('position', range(1, len(CHANGES) + 1))
@pytest.mark.parametrize('flow', ['70000', '-900'])
def test_money_moving_in_or_out_leaves_the_index_alone(position, flow):
    still, moved = asked(grown(CHANGES)), asked(grown(CHANGES, {position: flow}, start=100000))
    index = list(accumulate([D(1), *CHANGES], lambda total, change: total * (1 + D(change))))
    for payload in (still, moved):
        assert all(abs(D(p['index']) - expected) < D('0.0001') for p, expected in zip(payload['points'], index))
    # To the cent of a portfolio of 100,000 the two are the same curve.
    bare = asked(grown(CHANGES, start=100000))
    assert all(abs(D(a['index']) - D(b['index'])) < D('1e-6') for a, b in zip(bare['points'], moved['points']))
    assert moved['points'][position]['flow'] == f'{D(flow):.2f}'
    # More money makes a larger result from the next day on; on the last day it came too late.
    assert (value(moved, 'pnl') != value(bare, 'pnl')) == (position < len(CHANGES))


def test_a_wrong_stored_flow_is_named_and_not_used():
    # Tuesday's stored flow is right, Wednesday's calls the whole deposit a gain, Thursday's is a rounding away.
    stored = rows((MON, 1000, 1000, 0), (TUE, 1100, 1000, 0), (WED, 1545, 1500, 0), (THU, '1390.5', 1500, '0.4'), (FRI, '1529.55', 1500, 0))
    payload = asked(stored)
    assert payload['quality']['recomputed_flow_days'] == [WED]
    assert [p['index'] for p in payload['points']] == [p['index'] for p in asked(WEEK)['points']]


def test_a_day_after_nothing_or_a_debt_has_no_return_and_breaks_the_chain():
    # 1000 -> 0: -100%. From 0 nothing has a return, and what is linked past it is unknown; the money is still counted.
    payload = asked(rows((MON, 1000, 1000), (TUE, 0, 1000), (WED, 500, 1400), (THU, 550, 1400)))
    assert [(p['pnl'], p['return'], p['index'], p['drawdown']) for p in payload['points'][1:]] == [
        ('-1000.00', '-1', '0', '-1'), ('100.00', None, None, None), ('50.00', '0.1', None, None)]
    reason = figures.CHAIN_BROKEN.format(day=WED)
    for name in ('twr', 'max_drawdown'):
        assert payload['summary'][name] == {'value': None, 'reason': reason}, name
    assert payload['current_drawdown'] == {'value': None, 'reason': reason, 'peak_date': None, 'days_since_peak': None}
    assert value(payload, 'pnl') == '-850.00' and (payload['win_days'], payload['return_days']) == (1, 2)
    assert payload['months'] == [{'year': 2026, 'month': 3, 'pnl': '-850.00', 'return': None, 'partial': True}]
    debt = asked(rows((MON, -100, 1000), (TUE, -50, 1000), (WED, 10, 1000)))
    assert [p['return'] for p in debt['points']] == [None, None, None] and value(debt, 'win_rate') is None
    assert debt['summary']['win_rate']['reason'] == figures.NO_RETURNS
    # Withdrawn more than was paid in: the ratio to it means nothing.
    assert asked(rows((MON, 500, -100), (TUE, 510, -100)))['summary']['simple_return'] == {'value': None, 'reason': figures.NO_CAPITAL}


def test_rows_before_any_money_came_in_are_left_out():
    payload = asked(rows((MON, 0, 0), (TUE, 0, 0), (WED, 1000, 1000), (THU, 1010, 1000)))
    assert (payload['first_date'], value(payload, 'twr')) == (WED, '0.01')


def test_a_missing_session_is_named_and_a_holiday_is_not():
    # 2026-03-04 has no row. 2026-10-01 to 10-08 the mainland was closed (National Day), 10-09 is missing.
    payload = asked(rows((MON, 1000, 1000), (TUE, 1010, 1000), (THU, 1020, 1000)))
    assert payload['quality']['missing_sessions'] == [WED]
    assert [p['sessions'] for p in payload['points']] == [1, 1, 2]
    clock = SessionClock(FakeClock('2026-12-23 20:00'), holidays={'CN': {2026: frozenset(
        date(2026, 10, day) for day in (1, 2, 5, 6, 7, 8))}})
    autumn = asked(rows(('2026-09-30', 1000, 1000), ('2026-10-12', 1010, 1000)), clock=clock)
    assert autumn['quality']['missing_sessions'] == ['2026-10-09'] and autumn['points'][-1]['sessions'] == 2
    # A year the calendar does not know: a holiday there cannot be told from a missing day, so nothing is claimed.
    unknown = asked(rows(('2014-09-30', 1000, 1000), ('2014-10-08', 1010, 1000)))
    assert unknown['quality']['missing_sessions'] == [] and unknown['points'][-1]['sessions'] == 1


def test_volatility_and_sharpe_against_another_library():
    changes = [0.012, -0.007, 0.004, 0.0, -0.011, 0.006, 0.009, -0.002, 0.001, -0.004] * 2
    payload = asked(grown([str(change) for change in changes], start=100000000))
    deviation = statistics.stdev(changes)                                       # n - 1
    assert float(value(payload, 'volatility')) == pytest.approx(deviation * 252 ** .5, rel=1e-6)
    assert float(value(payload, 'sharpe')) == pytest.approx((statistics.mean(changes) - .02 / 252) / deviation * 252 ** .5, rel=1e-6)
    enough, short = asked(grown(['0.01', '-0.01'] * 9 + ['0.01'])), asked(grown(['0.01', '-0.01'] * 9))
    assert value(enough, 'volatility') is not None and enough['observations'] == 20
    assert short['summary']['volatility']['reason'] == figures.FEW_RECORDS and short['observations'] == 19
    # A flat line has a volatility of zero and no Sharpe ratio.
    flat = asked(grown(['0'] * 25))
    assert value(flat, 'volatility') == '0' and flat['summary']['sharpe'] == {'value': None, 'reason': figures.NO_VARIATION}
    assert flat['summary']['payoff']['reason'] == figures.NO_GAIN


def test_yearly_rates_by_hand():
    # 1000 grows by half in a year, then 1000 more comes in and the 2500 lose a fifth: 2000.
    #   time-weighted: 1.5 * 0.8 = 1.2 over 730 days, so 1.2 ^ (365.25 / 730) a year
    #   money-weighted: 1000 (1+r)^2 + 1000 (1+r) = 2000, so r = 0: the late money lost what the early money made
    payload = asked(rows(('2024-06-03', 1000, 1000), ('2025-06-03', 2500, 2000), ('2026-06-03', 2000, 2000)))
    assert value(payload, 'twr') == '0.2'
    assert float(value(payload, 'annualized')) == pytest.approx(1.2 ** (365.25 / 730) - 1, abs=1e-10)
    assert abs(D(value(payload, 'money_weighted'))) < D('1e-9')
    # Without a flow both say what the money made: 10% in 365 days.
    plain = asked(rows(('2025-06-03', 1000, 1000), ('2026-06-03', 1100, 1000)))
    assert value(plain, 'money_weighted') == '0.1' and value(plain, 'pnl') == '100.00'
    # 90 days are enough, 89 are not.
    assert value(asked(rows((MON, 1000, 1000), ('2026-05-31', 1100, 1000))), 'annualized') is not None
    short = asked(rows((MON, 1000, 1000), ('2026-05-30', 1100, 1000)))
    assert (short['summary']['annualized']['reason'], short['summary']['money_weighted']['reason']) == (
        figures.NOT_ANNUAL, figures.NOT_WEIGHTED)


def test_a_money_weighted_return_without_one_answer_says_so():
    # -1000 + 2300 / x - 1320 / x^2 = 0 at x = 1.1 and x = 1.2: two rates explain the same payments.
    two = asked(rows(('2024-06-03', 1000, 1000), ('2025-06-03', 100, -1300), ('2026-06-03', 100, 120)))
    assert two['summary']['money_weighted'] == {'value': None, 'reason': figures.WEIGHTED_SOLUTIONS}
    gone = asked(rows(('2025-06-03', 1000, 1000), ('2026-06-03', 0, 1000)))
    assert gone['summary']['money_weighted']['reason'] == figures.WEIGHTED_BASE
    assert gone['summary']['annualized'] == {'value': None, 'reason': figures.LOST_ALL}


def test_a_high_that_lasts_counts_from_its_last_day():
    # 1100 on Tuesday and Wednesday, 990 on Thursday: the fall began on Wednesday.
    payload = asked(rows((MON, 1000, 1000), (TUE, 1100, 1000), (WED, 1100, 1000), (THU, 990, 1000), (FRI, 1100, 1000)))
    assert payload['drawdown'] == {'peak_date': WED, 'trough_date': THU, 'recovered_date': FRI}
    assert payload['current_drawdown'] == {'value': '0', 'reason': None, 'peak_date': FRI, 'days_since_peak': 0}


# -- ranges ------------------------------------------------------------------------------------------

YEAR = [('2025-11-28', 1000), ('2025-12-31', 1100), ('2026-01-05', 990), ('2026-05-29', 1200), ('2026-06-30', 1080),
        ('2026-09-23', 1150), ('2026-09-24', 1140), ('2026-11-23', 1161), ('2026-11-24', 1130), ('2026-12-23', 1170)]
LONG = rows(*[(day, amount, 1000) for day, amount in YEAR])


@pytest.mark.parametrize('key, base, first, pnl', [
    # From today, 2026-12-23. The base is the last row on or before the same day of an earlier month.
    ('1m', '2026-11-23', '2026-11-24', '9.00'), ('3m', '2026-09-23', '2026-09-24', '20.00'),
    ('6m', '2026-05-29', '2026-06-30', '-30.00'), ('ytd', '2025-12-31', '2026-01-05', '70.00'),
    ('1y', '2025-11-28', '2025-12-31', '170.00'), ('all', '2025-11-28', '2025-12-31', '170.00')])
def test_a_range_starts_from_the_last_row_before_it(key, base, first, pnl):
    payload = asked(LONG, key=key)
    assert (payload['range']['base_date'], payload['points'][1]['date'], value(payload, 'pnl')) == (base, first, pnl)
    assert payload['points'][0]['index'] == '1' and payload['points'][0]['pnl'] is None and payload['points'][0]['flow'] is None
    assert payload['range']['to'] == payload['as_of'] == '2026-12-23' and payload['observations'] == len(payload['points'])


def test_this_year_is_todays_year_and_not_the_last_rows():
    entries = rows(('2025-12-31', 1000, 1000), ('2026-06-30', 900, 1000), ('2026-12-31', 1100, 1000))
    january = SessionClock(FakeClock('2027-01-03 10:00'))
    payload = asked(entries, key='ytd', clock=january)
    assert payload['points'] == [] and payload['range'] == {'key': 'ytd', 'from': None, 'to': None, 'base_date': None}
    assert payload['summary'] == dict.fromkeys(figures.SUMMARY, {'value': None, 'reason': figures.NO_ROWS_YET})
    assert figures.contribution(entries, {}, [], key='ytd', clock=january)['reason'] == figures.NO_ROWS_YET
    assert figures.benchmark_days(entries, 'IDX:SPX', key='ytd', clock=january) is None
    # Every other range still ends with the last row, and counts back from today: a month to 3 January begins on 4 December.
    assert [asked(entries, key=key, clock=january)['range']['from'] for key in ('1m', '6m', 'all')] == ['2026-12-04', '2026-07-04', '2025-12-31']
    first = rows(('2025-12-31', 1000, 1000), ('2026-12-31', 1100, 1000), ('2027-01-04', 1111, 1000))
    started = asked(first, key='ytd', clock=SessionClock(FakeClock('2027-01-04 20:00')))
    assert (value(started, 'pnl'), started['range']['base_date'], started['range']['from']) == ('11.00', '2026-12-31', '2027-01-01')
    # New Year's Eve in New York is already January in Shanghai.
    assert asked(entries, key='ytd', clock=SessionClock(FakeClock('2026-12-31 23:59')))['observations'] == 3


def test_a_drawdown_restarts_with_the_range_and_the_current_one_does_not():
    # High 1200 on 05-29. Today 1170 / 1200 - 1 = -2.5% for every range.
    found = {key: asked(LONG, key=key) for key in figures.RANGES}
    assert {key: payload['current_drawdown'] for key, payload in found.items()} == dict.fromkeys(figures.RANGES, {
        'value': '-0.025', 'reason': None, 'peak_date': '2026-05-29', 'days_since_peak': 208})
    # 1130 / 1161 - 1; 990 / 1100 - 1 (the year's), the same for 6m: 1080 / 1200 - 1 = -10%
    assert value(found['1m'], 'max_drawdown') == '-0.0267011197'
    assert value(found['ytd'], 'max_drawdown') == '-0.1' == value(found['6m'], 'max_drawdown')
    assert found['ytd']['drawdown'] == {'peak_date': '2025-12-31', 'trough_date': '2026-01-05', 'recovered_date': '2026-05-29'}
    assert found['6m']['drawdown'] == {'peak_date': '2026-05-29', 'trough_date': '2026-06-30', 'recovered_date': None}
    # The months and years are the whole history's, whatever the range.
    assert found['1m']['months'] == found['all']['months'] and found['1m']['years'] == found['all']['years']


def test_a_range_by_days_is_inclusive_and_starts_mid_history():
    payload = asked(LONG, start='2026-05-01', end='2026-09-30')
    assert payload['range'] == {'key': 'custom', 'from': '2026-05-01', 'to': '2026-09-30', 'base_date': '2026-01-05'}
    assert [p['date'] for p in payload['points']] == ['2026-01-05', '2026-05-29', '2026-06-30', '2026-09-23', '2026-09-24']
    assert value(payload, 'pnl') == '150.00' and value(payload, 'twr') == '0.1515151515'         # 1140 / 990 - 1
    one = asked(LONG, start='2026-11-24', end='2026-11-24')
    assert (one['observations'], value(one, 'pnl'), one['range']['base_date']) == (2, '-31.00', '2026-11-23')
    assert asked(LONG, start='2026-11-24')['as_of'] == '2026-12-23'
    assert asked(LONG, end='2026-01-31')['range'] == {'key': 'custom', 'from': '2025-11-28', 'to': '2026-01-31', 'base_date': '2025-11-28'}


@pytest.mark.parametrize('days', [('2026-12-24', None), ('2024-01-01', '2024-02-01'), ('2026-02-01', '2026-02-27')])
def test_a_range_without_a_row_is_unavailable_and_not_zero(days):
    payload = asked(LONG, start=days[0], end=days[1])
    assert payload['points'] == [] and payload['observations'] == 0 and payload['as_of'] is None
    assert payload['summary'] == dict.fromkeys(figures.SUMMARY, {'value': None, 'reason': figures.NO_ROWS})
    assert payload['current_drawdown']['value'] == '-0.025' and payload['months']
    assert payload['exposure']['total']['net'] is None and payload['exposure']['total']['reason'] == figures.NO_SNAPSHOT


def test_one_row_has_nothing_to_compare_with_and_no_rows_have_nothing():
    single = asked(rows((MON, 1000, 1000)))
    assert single['observations'] == 1 and single['summary']['pnl'] == {'value': None, 'reason': figures.ONE_ROW}
    assert single['months'] == [{'year': 2026, 'month': 3, 'pnl': None, 'return': None, 'partial': True}]
    nothing = asked([])
    assert (nothing['as_of'], nothing['first_date'], nothing['months'], nothing['years']) == (None, None, [], [])
    assert nothing['summary']['twr']['reason'] == nothing['current_drawdown']['reason'] == figures.NO_ROWS


def test_a_weekend_row_is_found_by_its_real_day_its_friday_and_its_month():
    # Saturday 2026-08-01 (source) stands on Friday 07-31: July's result, whoever asks how.
    entries = rows(('2026-07-30', 1000, 1000), ('2026-08-01', 1050, 1000), ('2026-08-03', 1071, 1000))
    assert [(r.date, r.source_date) for r in entries][1] == ('2026-07-31', '2026-08-01')
    for day in ('2026-08-01', '2026-07-31', '2026-08-02'):
        payload = asked(entries, start=day, end=day)
        assert [(p['source_date'], p['pnl']) for p in payload['points']] == [('2026-07-30', None), ('2026-08-01', '50.00')], day
    july, august = (asked(entries, start=f'2026-{m}-01', end=f'2026-{m}-31') for m in ('07', '08'))
    assert (value(july, 'pnl'), value(august, 'pnl')) == ('50.00', '21.00')
    assert [(m['month'], m['pnl']) for m in july['months']] == [(7, '50.00'), (8, '21.00')]
    assert (july['range']['to'], august['range']['from']) == ('2026-07-31', '2026-08-01')


# -- months and years --------------------------------------------------------------------------------

def test_months_and_years_link_and_add_up():
    entries = rows(('2025-12-30', 1000, 1000), ('2025-12-31', 1100, 1000), ('2026-01-30', 1210, 1000), ('2026-02-02', 1089, 1000),
                   ('2026-02-27', 1300, 1200), ('2026-12-22', 1365, 1200))
    payload = asked(entries)
    # January 1210 / 1100; February 0.9 * (1300 - 200) / 1089 - 1; December 1365 / 1300
    assert payload['months'] == [
        {'year': 2025, 'month': 12, 'pnl': '100.00', 'return': '0.1', 'partial': True},        # holds the first row
        {'year': 2026, 'month': 1, 'pnl': '110.00', 'return': '0.1', 'partial': False},
        {'year': 2026, 'month': 2, 'pnl': '-110.00', 'return': '-0.0909090909', 'partial': False},
        {'year': 2026, 'month': 12, 'pnl': '65.00', 'return': '0.05', 'partial': True}]        # still running
    # 1.1 * 0.9 * 1100/1089 * 1.05 = 1.05
    assert payload['years'] == [{'year': 2025, 'pnl': '100.00', 'return': '0.1', 'partial': True},
                                {'year': 2026, 'pnl': '65.00', 'return': '0.05', 'partial': True}]
    assert sum(D(m['pnl']) for m in payload['months']) == sum(D(y['pnl']) for y in payload['years']) == D(value(payload, 'pnl'))


def test_a_month_whose_rows_stop_early_is_partial_and_a_finished_one_is_not():
    january = [('2025-12-31', 1000, 1000), ('2026-01-20', 1010, 1000)]
    assert asked(rows(*january))['months'][-1]['partial'] is True               # sessions followed, without rows
    whole = asked(rows(*january, ('2026-01-30', 1020, 1000)))                   # a Friday, the month's last session
    assert whole['months'][-1]['partial'] is False and whole['years'][-1]['partial'] is True
    evening = asked(rows(*january, ('2026-01-30', 1020, 1000)), clock=SessionClock(FakeClock('2026-01-31 09:00')))
    assert evening['months'][-1]['partial'] is True                             # the month is not over yet


# -- the files ---------------------------------------------------------------------------------------

def test_a_file_with_a_repeated_day_eight_columns_and_a_wrong_flow(tmp_path):
    write_history(tmp_path, row('2026-12-07', 900, 1000), row('2026-12-07', 1000, 1000), row('2026-12-08', 1650, 1500, flow=0),
                  row('2026-12-10', 1485, 1500), row('2026-12-12', 1633.5, 1500, extra=',9'))
    history = load_history(tmp_path)
    payload = asked(history.rows, moved=history.moved)
    # 150 of 1000; -165 of 1650; 148.5 of 1485
    assert [(p['date'], p['source_date'], p['pnl'], p['return']) for p in payload['points']] == [
        ('2026-12-07', '2026-12-07', None, None), ('2026-12-08', '2026-12-08', '150.00', '0.15'),
        ('2026-12-10', '2026-12-10', '-165.00', '-0.1'), ('2026-12-11', '2026-12-12', '148.50', '0.1')]
    assert payload['quality'] == {'source': 'history.csv', 'missing_sessions': ['2026-12-09'], 'recomputed_flow_days': ['2026-12-08'], 'estimated_days': [],
                                  'moved_rows': [{'from': '2026-12-12', 'to': '2026-12-11'}], 'notes': [figures.LARGE_FLOW.format(days='2026-12-08')]}
    old = tmp_path / 'old'
    old.mkdir()
    write_history(old, '2026-12-07,1000,1000,0,0,0,0,0', '2026-12-08,1650,1500,150,10,650,65,0',
                  header='date,total_value,total_cost,total_profit,return_pct,daily_change,daily_change_pct,max_drawdown_pct')
    payload = asked(load_history(old).rows)
    assert payload['points'][1]['return'] == '0.15' and payload['quality']['recomputed_flow_days'] == []     # none was stored


def test_an_estimated_day_and_one_nothing_is_known_about(tmp_path):
    write_history(tmp_path, *[row(f'2026-12-{day}', 1000, 1000) for day in ('07', '08', '09', '10')])
    write_snapshot(tmp_path, '2026-12-08', {'Main': group(cash=1000)}, summary={'estimated': True, 'estimated_reasons': ['示例']})
    write_snapshot(tmp_path, '2026-12-09', {'Main': group(cash=1000)}, summary={'estimated': False})
    write_snapshot(tmp_path, '2026-12-10', {'Main': group(cash=1000)})
    payload = asked(load_history(tmp_path).rows, load_snapshots(tmp_path))
    assert [p['estimated'] for p in payload['points']] == [None, True, False, None]
    assert payload['quality']['estimated_days'] == ['2026-12-08'] and payload['generated_at'] == '2026-12-10T16:30:00+08:00'


def test_an_accounts_own_rows_come_from_the_snapshots(tmp_path):
    write_snapshot(tmp_path, '2026-12-07', {'甲': group(cash=1000)})
    write_snapshot(tmp_path, '2026-12-08', {'甲': group(cash=1100), '乙': group(cash=0, cost_basis=0)})
    write_snapshot(tmp_path, '2026-12-09', {'甲': group(cash=900, cost_basis=800), '乙': group(cash=200, cost_basis=200)})
    write_snapshot(tmp_path, '2026-12-12', {'甲': group(cash=990, cost_basis=800), '乙': group(cash=210, cost_basis=200)})
    snapshots = load_snapshots(tmp_path)
    assert figures.account_names(snapshots) == ['甲', '乙']
    first = asked(figures.account_rows(snapshots, '甲'), snapshots, account='甲')
    # +100 of 1000, 0 after 200 went to the other account, +90 of 900: Saturday's row stands on Friday
    assert [(p['date'], p['flow'], p['pnl']) for p in first['points'][1:]] == [
        ('2026-12-08', '0', '100.00'), ('2026-12-09', '-200.00', '0'), ('2026-12-11', '0', '90.00')]
    assert (value(first, 'twr'), first['account_history_from'], first['account']) == ('0.21', '2026-12-07', '甲')
    second = asked(figures.account_rows(snapshots, '乙'), snapshots, account='乙')
    assert (second['account_history_from'], value(second, 'twr')) == ('2026-12-09', '0.05')        # opened empty the day before
    assert figures.account_rows(snapshots, '丙') == []


# -- invested and borrowed ---------------------------------------------------------------------------

def test_an_account_on_margin_by_hand(tmp_path):
    # Positions 6000 + 3000 + 1000 + 500, fund 500: gross 11000. Cash 1000 CNY and -500 USD at 7.2: 1000 - 3600 = -2600.
    # Net 8400, borrowed 3600 (the CNY balance does not reduce it), leverage 11000 / 8400.
    write_snapshot(tmp_path, '2026-12-08', {
        '融资': group(held('SHA:T60001', 600, 10, name='示例甲'), held('SHE:T30001', 300, 10, name='示例乙'),
                      held('SHA:T60002', 100, 10, name='示例丙'), held('SHA:T60003', 50, 10, name='示例丁'),
                      cash=-2600, fund=500, cost_basis=9000, cash_balances={'CNY': 1000, 'USD': -500},
                      cash_values_cny={'CNY': 1000, 'USD': -3600}),
        '现金': group(held('SHE:T30001', 400, 10, name='示例乙'), cash=600, cost_basis=5000, cash_balances={'CNY': 600},
                      cash_values_cny={'CNY': 600})},
        fx_rates={'CNY': 1, 'USD': 7.2})
    found = figures.exposure(load_snapshots(tmp_path), '2026-12-08', '2026-12-08')
    margin, cash = found['accounts']
    assert found['as_of'] == '2026-12-08' and [row['account'] for row in found['accounts']] == ['融资', '现金']
    assert margin == {'account': '融资', 'net': '8400.00', 'contributed': '9000.00', 'pnl': '-600.00', 'return': '-0.0666666667',
                      'gross': '11000.00', 'cash': '-2600.00', 'margin_debt': '3600.00', 'leverage': '1.3095238095',
                      'largest': {'ticker': 'SHA:T60001', 'name': '示例甲', 'weight': '0.5454545455'}, 'top3_weight': '0.9090909091',
                      'reason': None}
    assert (cash['margin_debt'], cash['leverage'], cash['top3_weight']) == ('0', '0.8695652174', '1')     # 4000 / 4600
    # Together: gross 15000, net 13000. The listing both hold is one holding of 7000; then 6000 and 1000.
    total = found['total']
    assert (total['account'], total['gross'], total['net'], total['margin_debt'], total['cash']) == (
        None, '15000.00', '13000.00', '3600.00', '-2000.00')
    assert total['leverage'] == '1.1538461538'
    assert total['largest'] == {'ticker': 'SHE:T30001', 'name': '示例乙', 'weight': '0.4666666667'}
    assert total['top3_weight'] == '0.9333333333'


def test_borrowing_without_balances_by_currency_and_what_cannot_be_worked_out(tmp_path):
    write_snapshot(tmp_path, '2026-12-07', {'旧': group(held('SHA:T60001', 100, 10), cash=-400)})       # the older format
    write_snapshot(tmp_path, '2026-12-08', {'旧': group(held('SHA:T60001', 100, 10), cash=-500, cash_balances={'CNY': 200, 'USD': -100})})
    write_snapshot(tmp_path, '2026-12-09', {'旧': group(held('SHA:T60001', 100, 10), cash=-500, cash_balances={'CNY': 200, 'JPY': -100})})
    write_snapshot(tmp_path, '2026-12-10', {'旧': group(held('SHA:T60001', 100, 10), cash=-1200, cost_basis=0)})
    write_snapshot(tmp_path, '2026-12-11', {'旧': group(cash=800)})
    snapshots = load_snapshots(tmp_path)

    def on(day):
        return figures.exposure(snapshots, '2026-12-01', f'2026-12-{day}')['total']
    # Only the net cash is known: 400 are borrowed at the least, a dollar balance may hide more. 1000 / 600
    assert (on('07')['margin_debt'], on('07')['leverage']) == (None, '1.6666666667')
    assert on('07')['reason'] == '这一天的快照只有现金合计，没有分币种，融资负债不确定，至少 ¥400.00'
    assert on('08')['margin_debt'] == '700.00' and on('08')['reason'] is None                          # 100 USD at 7
    assert on('09')['margin_debt'] is None and 'JPY' in on('09')['reason']
    under = on('10')
    assert (under['net'], under['leverage'], under['return'], under['margin_debt']) == ('-200.00', None, None, None)
    assert under['reason'] == f'{figures.NET_CASH_ONLY}，至少 ¥1,200.00；{figures.NET_NOT_POSITIVE}；{figures.NO_CAPITAL}'
    empty = on('11')
    assert (empty['gross'], empty['leverage'], empty['largest'], empty['top3_weight'], empty['reason']) == (
        '0', '0', None, None, f'{figures.NET_CASH_ONLY}；{figures.NOTHING_INVESTED}')
    assert figures.exposure(snapshots, '2026-12-12', '2026-12-31')['as_of'] is None


def test_a_loan_the_net_cash_hides_is_never_called_none(tmp_path):
    # In truth 5,000 CNY and -100 USD at 7: 4,300 in all, 700 borrowed. The old format keeps the 4,300 only.
    whole = {'cash': 4300, 'cash_balances': {'CNY': 5000, 'USD': -100}, 'cash_values_cny': {'CNY': 5000, 'USD': -700}}
    write_snapshot(tmp_path, '2026-12-07', {'甲': group(cash=4300), '乙': group(cash=-50)})
    write_snapshot(tmp_path, '2026-12-08', {'甲': group(**whole), '乙': group(cash=-50)})
    write_snapshot(tmp_path, '2026-12-09', {'甲': group(**whole), '乙': group(cash=-50, cash_balances={'CNY': -50})})
    snapshots = load_snapshots(tmp_path)
    old, mixed, new = (figures.exposure(snapshots, day, day) for day in ('2026-12-07', '2026-12-08', '2026-12-09'))
    assert [row['margin_debt'] for row in old['accounts']] == [None, None] == [old['total']['margin_debt'], mixed['total']['margin_debt']]
    assert old['accounts'][0]['reason'].startswith(figures.NET_CASH_ONLY) and '至少' not in old['accounts'][0]['reason']
    # The total: 50 at the least, and 750 once one of the two is known.
    assert '至少 ¥50.00' in old['total']['reason'] and '至少 ¥750.00' in mixed['total']['reason']
    assert (new['total']['margin_debt'], new['total']['reason']) == ('750.00', figures.NOTHING_INVESTED)


# -- accounts that come and go, and returns on next to nothing ---------------------------------------

def desk(directory, *days):
    """``(day, {account: (net assets, contributed)})``: the snapshots, and the rows the engine writes from them."""
    entries = []
    for day, accounts in days:
        write_snapshot(directory, day, {name: group(cash=net, cost_basis=paid) for name, (net, paid) in accounts.items()})
        entries.append((day, sum(net for net, _ in accounts.values()), sum(paid for _, paid in accounts.values())))
    return rows(*entries), load_snapshots(directory)


def test_an_account_enters_and_leaves_with_its_net_assets(tmp_path):
    # Nobody earned or lost anything until Friday, when 甲 makes 1,000 of 100,000.
    entries, snapshots = desk(tmp_path, (MON, {'甲': (100000, 100000)}), (TUE, {'甲': (100000, 100000), '乙': (60000, 100000)}),
                              (WED, {'甲': (100000, 100000), '乙': (60000, 100000)}), (THU, {'甲': (100000, 100000)}),
                              (FRI, {'甲': (101000, 100000)}))
    payload = asked(entries, snapshots)
    assert [(p['flow'], p['pnl'], p['return']) for p in payload['points'][1:]] == [
        ('60000.00', '0', '0'), ('0', '0', '0'), ('-60000.00', '0', '0'), ('0', '1000.00', '0.01')]
    assert (value(payload, 'pnl'), value(payload, 'twr'), value(payload, 'max_drawdown')) == ('1000.00', '0.01', '0')
    assert payload['quality']['notes'] == [
        f'{TUE} 起有账户「乙」的记录：它当时的净资产 ¥60,000.00 算作转入，不算那天的盈亏',
        f'{THU} 起没有账户「乙」的记录：它最后的净资产 ¥60,000.00 算作转出，不算那天的盈亏']
    assert payload['quality']['recomputed_flow_days'] == [] and payload['months'][0]['pnl'] == '1000.00'
    assert asked(entries, snapshots, start=FRI)['quality']['notes'] == []
    # The account's own page begins with it, and the index is compared with the same return.
    own = asked(figures.account_rows(snapshots, '乙'), snapshots, account='乙')
    assert value(own, 'pnl') == '0' and own['quality']['notes'] == []
    compared = figures.benchmark(entries, bars({day: 100 for day in (MON, TUE, WED, THU, FRI)}), ticker='IDX:000300', name='示例指数',
                                 clock=CLOCK, snapshots=snapshots)
    assert compared['portfolio_return'] == value(payload, 'twr')


def test_an_account_without_both_snapshots_enters_with_its_contributed_capital(tmp_path):
    entries, snapshots = desk(tmp_path, (TUE, {'甲': (1000, 1000), '乙': (500, 500)}))
    assert asked([*rows((MON, 1000, 1000)), *entries], snapshots)['points'][1]['pnl'] == '0'
    # Rows that are not about the snapshots' money keep their own difference.
    entries, snapshots = desk(tmp_path, (MON, {'甲': (1000, 1000)}), (TUE, {'甲': (1000, 1000), '乙': (500, 700)}))
    other = asked(rows((MON, 1000, 1000), (TUE, 1510, 1500)), snapshots)
    assert (other['points'][1]['flow'], other['points'][1]['pnl'], other['quality']['notes']) == ('500.00', '10.00', [figures.LARGE_FLOW.format(days=TUE)])


def test_an_account_that_enters_on_a_day_without_a_row(tmp_path):
    # Tuesday's snapshot has no row. 乙 comes with 600 on Tuesday, puts in 100 more and makes 50 on Wednesday.
    entries, snapshots = desk(tmp_path, (MON, {'甲': (1000, 1000)}), (TUE, {'甲': (1000, 1000), '乙': (600, 1000)}),
                              (WED, {'甲': (1000, 1000), '乙': (750, 1100)}))
    payload = asked([entries[0], entries[2]], snapshots)
    assert (payload['points'][1]['flow'], payload['points'][1]['pnl']) == ('700.00', '50.00')


def test_a_return_on_next_to_nothing_and_one_below_zero_are_named():
    payload = asked(rows((MON, 100000, 100000), (TUE, 100, 100000), (WED, 600, 100000), (THU, -5000, 100000)))
    assert [p['return'] for p in payload['points'][1:]] == ['-0.999', '5', '-9.3333333333']
    assert payload['quality']['notes'] == [figures.SMALL_BASE.format(days=f'{WED}、{THU}'), figures.BELOW_NOTHING.format(days=THU)]
    assert asked(WEEK, start=FRI)['quality']['notes'] == []


def test_a_day_on_which_much_money_came_or_went_is_named(tmp_path):
    # 90,000 arrive on Tuesday beside 10,000, are invested in the morning and make 2,000: 2% of what was there, but
    # 20% of the day before. On Thursday 60,000 of 102,000 leave.
    payload = asked(rows((MON, 10000, 10000), (TUE, 102000, 100000), (WED, 102000, 100000), (THU, 42000, 40000), (FRI, 42000, 40000)))
    assert [(p['flow'], p['return']) for p in payload['points'][1:]] == [('90000.00', '0.2'), ('0', '0'), ('-60000.00', '0'), ('0', '0')]
    assert payload['quality']['notes'] == [figures.LARGE_FLOW.format(days=f'{TUE}、{THU}')]
    # Up to 30% it is not worth a word, and many such days are counted.
    assert asked(rows((MON, 1000, 1000), (TUE, 1300, 1300), (WED, 910, 910)))['quality']['notes'] == []
    days = weekdays(6)
    assert asked(grown([0] * 5, {at: 1000 * 2 ** at for at in range(1, 6)}))['quality']['notes'] == [
        figures.LARGE_FLOW.format(days=f'{days[1]}、{days[2]}、{days[3]} 等 5 天')]
    # A day that another note explains is not named twice: 乙 enters, and the ledger was opened with another capital.
    entries, snapshots = desk(tmp_path, (MON, {'甲': (1000, 1000)}), (TUE, {'甲': (1000, 1000), '乙': (800, 700)}), (WED, {'甲': (1000, 1000), '乙': (800, 1700)}))
    opened = {'account': '乙', 'date': WED, 'contributed_cny': '1700'}
    assert asked(entries, snapshots, openings=[opened])['quality']['notes'] == [
        figures.ACCOUNT_ENTERED.format(day=TUE, account='乙', amount='800.00'),
        figures.OPENED_DIFFERENTLY.format(day=WED, account='乙', before='700.00', after='1,700.00')]


# -- the market next to it ---------------------------------------------------------------------------

def bars(closes):
    frame = pd.DataFrame({name: list(closes.values()) for name in ('open', 'high', 'low', 'close')}, dtype=float,
                         index=pd.DatetimeIndex(list(closes), name='date'))
    return Closes(frame=frame, source='示例来源', fetched_at='2026-12-23T20:00:00+08:00', last_date=max(closes), gaps=(),
                  note=None, demo=False, reason=None)


SAT_ROWS = rows(('2026-12-10', 1000, 1000), ('2026-12-12', 1050, 1000), ('2026-12-14', 1071, 1000), ('2026-12-15', '1060.29', 1000))
NEW_YORK = {'2026-12-08': 100, '2026-12-09': 200, '2026-12-10': 202, '2026-12-11': 210, '2026-12-14': 208}


def compared(entries, closes, ticker='IDX:SPX', **more):
    return figures.benchmark(entries, closes, ticker=ticker, name='示例指数', clock=CLOCK, **more)


def test_a_saturday_row_takes_new_yorks_friday():
    found = compared(SAT_ROWS, bars(NEW_YORK))
    # Thursday's snapshot books Wednesday night's close (200), Saturday's Friday's (210), Monday's too, Tuesday's Monday's.
    assert [(p['date'], p['source_date'], p['session'], p['index']) for p in found['points']] == [
        ('2026-12-10', '2026-12-10', '2026-12-09', '1'), ('2026-12-11', '2026-12-12', '2026-12-11', '1.05'),
        ('2026-12-14', '2026-12-14', '2026-12-11', '1.05'), ('2026-12-15', '2026-12-15', '2026-12-14', '1.04')]
    # The portfolio: 1.05 * 1.02 * 0.99 = 1.06029
    assert (found['return'], found['portfolio_return'], found['excess']) == ('0.04', '0.06029', '0.02029')
    assert (found['currency'], found['complete'], found['reason'], found['source']) == ('USD', True, None, '示例来源')
    # The mainland's Saturday is its Friday.
    home = compared(SAT_ROWS, bars({'2026-12-10': 50, '2026-12-11': 55, '2026-12-14': 60, '2026-12-15': 65}), ticker='IDX:000300')
    assert [p['session'] for p in home['points']] == ['2026-12-10', '2026-12-11', '2026-12-14', '2026-12-15']


def test_the_index_is_never_carried_past_its_last_bar():
    found = compared(SAT_ROWS, bars({day: close for day, close in NEW_YORK.items() if day <= '2026-12-11'}))
    assert [p['date'] for p in found['points']] == ['2026-12-10', '2026-12-11', '2026-12-14'] and found['complete'] is False
    assert (found['return'], found['portfolio_return'], found['excess']) == ('0.05', '0.071', '0.021')      # the same days
    # A closed session in between takes the bar before it.
    holiday = compared(SAT_ROWS, bars({'2026-12-09': 200, '2026-12-10': 202, '2026-12-14': 208}))
    assert [p['session'] for p in holiday['points']] == ['2026-12-09', '2026-12-10', '2026-12-10', '2026-12-14']


def test_an_index_that_cannot_be_compared_gives_a_reason():
    failed = Closes(frame=None, source=None, fetched_at=None, last_date=None, gaps=(), note=None, demo=False, reason='示例：连接超时')
    found = compared(SAT_ROWS, failed)
    assert (found['points'], found['return'], found['excess'], found['complete'], found['reason']) == ([], None, None, False, '示例：连接超时')
    late = compared(SAT_ROWS, bars({'2026-12-11': 210, '2026-12-14': 208}))
    assert late['points'] == [] and '2026-12-11' in late['reason']
    early = compared(SAT_ROWS, bars({'2026-12-07': 210, '2026-12-08': 208}))
    assert early['points'] == [] and '2026-12-08' in early['reason']
    assert compared([], failed)['reason'] == figures.NO_ROWS
    broken = compared(rows(('2026-12-10', 0, 1000), ('2026-12-11', 10, 1000)), bars(NEW_YORK))
    assert broken['return'] == '0.01' and broken['portfolio_return'] is None and broken['excess'] is None        # 202 / 200


def test_the_bars_asked_for_reach_back_past_a_holiday():
    assert figures.benchmark_days(SAT_ROWS, 'IDX:SPX', clock=CLOCK) == ('2026-11-25', '2026-12-14')
    assert figures.benchmark_days(SAT_ROWS, 'IDX:000300', start='2026-12-14', end='2026-12-14', clock=CLOCK) == ('2026-11-27', '2026-12-14')
    assert figures.benchmark_days([], 'IDX:SPX', clock=CLOCK) is None
