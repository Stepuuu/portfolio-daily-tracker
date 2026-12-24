"""Trades entered late, corrections and splits, from the ledger to the two pages that count them: the contribution of a
stock and its trade review. The snapshots are made as the engine makes them, from the ledger as far as it was booked that
evening; with one stock and no money coming in, its result is what the net assets gained."""
from dataclasses import replace
from decimal import Decimal as D

import pandas as pd
import pytest

from core import portfolio_days
from core.ledger import replay_as_of
from core.market.quotes import CLOSED
from core.performance import contribution
from core.portfolio_days import load_history, load_snapshots, quantity_changes
from core.trade_review import load_records, summarize
from tests.fakes import FakeClock, book, build_ledger, opening, position, quote, trade
from tests.test_portfolio_days import group, held, write_snapshot

STOCK, OTHER = 'SHA:600001', 'SHA:600002'
DAYS = [day.strftime('%Y-%m-%d') for day in pd.bdate_range('2026-10-12', periods=30)]


def buy(quantity, price, at):
    return trade('buy', STOCK, str(quantity), str(price), account='Main', date=DAYS[at])


def sell(quantity, price, at):
    return trade('sell', STOCK, str(quantity), str(price), account='Main', date=DAYS[at])


def split(at):
    return {'kind': 'split', 'date': DAYS[at], 'account': 'Main', 'ticker': STOCK, 'ratio': '2'}


def correct(place, at, *entry):
    """更正 on day ``at``: the entry booked as number ``place`` is taken back, and the right one booked, if any."""
    return lambda history: [{'kind': 'reverse', 'date': DAYS[at], 'target_id': history[place]['id']}, *entry]


def play(directory, entered, prices, *, holding=0, cash=True, beside=False):
    """A snapshot on each of ``DAYS``; ``entered`` is ``{day: what is booked before that day's snapshot}`` and ``prices``
    ``{day: the price from then on}``. Without ``cash`` the snapshots have none; ``beside``: they have a stock the ledger lacks."""
    directory.mkdir(exist_ok=True)
    built = build_ledger(directory, [opening('Main', cash={'CNY': '100000'}, date=DAYS[0],
                                             positions=[position(STOCK, str(holding), '10')] if holding else [])])
    for at, day in enumerate(DAYS):
        for batch in entered.get(at, ()):
            book(built, batch(built.history()) if callable(batch) else batch)
        price = prices[max(start for start in prices if start <= at)]
        state = replay_as_of(built.history(), day)['accounts']['Main']
        money = {currency: float(amount) for currency, amount in state['cash_balances'].items()}
        shares = [held(STOCK, float(each['quantity']), price) for each in state['positions'].values()]
        write_snapshot(directory, day, {'Main': group(
            *shares, *([held(OTHER, 1, 1)] if beside else []), **(dict(cash=sum(money.values()), cash_balances=money) if cash else {}))})
    return built


def counted(directory, built, start=0, end=len(DAYS) - 1):
    """``(the contribution of the stock, why it is an estimate)`` between the snapshots of two days."""
    snapshots = load_snapshots(directory)
    found = contribution(load_history(directory).rows, snapshots, quantity_changes(snapshots, built.history()), built.history(),
                         start=DAYS[start + 1], end=DAYS[end])
    assert found['covered_from'] == DAYS[start]
    row = next((row for row in found['rows'] if row['ticker'] == STOCK), None)
    return (D(row['pnl']), row['estimated_reason']) if row else (D(0), None)


def judged(directory, price):
    """``(the result in the trade review, why there is none)``"""
    clock = FakeClock(f'{DAYS[-1]} 16:30')
    now = {STOCK: replace(quote(STOCK, str(price), at=clock.now()), status=CLOSED, reason=None)}
    row, = [row for row in summarize(load_records(DAYS[-1], directory), 'all', None, now, {})['rows'] if row['ticker'] == STOCK]
    return row['actual_cny'] and D(row['actual_cny']), row['withheld_reason']


def gained(directory):
    snapshots = load_snapshots(directory)
    return snapshots[DAYS[-1]].accounts['Main'].total_value - snapshots[DAYS[0]].accounts['Main'].total_value


CASES = {
    # A statement from before a split: its shares are the old ones, the snapshots have the new.
    'bought before the split, sold after it': (300, dict(
        prices={0: 20, 5: 10, 20: 11}, entered={1: [[buy(100, 20, 1)]], 5: [[split(5)]], 26: [[buy(100, 21, 2), sell(100, 11, 22)]]})),
    'only bought before the split': (300, dict(
        prices={0: 20, 5: 10, 20: 11}, entered={1: [[buy(100, 20, 1)]], 5: [[split(5)]], 26: [[buy(100, 21, 2)]]})),
    # Two entries of one stock put right, the first before a snapshot could show it.
    'purchase and sale corrected': (220, dict(prices={0: 10, 8: 12}, entered={
        5: [[buy(100, 10, 5)], correct(1, 5, buy(110, 10, 5))], 8: [[sell(100, 12, 8)]], 10: [correct(4, 10, sell(110, 12, 8))]})),
    # What the page books: the removal is dated today, the right sale on its own day, when only 10 shares were left.
    'the sale of everything corrected': (220, dict(prices={0: 10, 8: 12}, entered={
        5: [[buy(110, 10, 5)]], 8: [[sell(100, 12, 8)]], 10: [correct(2, 10, sell(110, 12, 8))]})),
    'sold and bought back, entered three weeks later': (1000, dict(
        holding=1000, prices={0: 10}, entered={26: [[sell(1000, 12, 1), buy(1000, 11, 13)]]})),
}


@pytest.mark.parametrize('name', CASES)
def test_a_late_entry_or_a_correction_counts_in_full(tmp_path, name):
    result, story = CASES[name]
    built = play(tmp_path, **story)
    assert gained(tmp_path) == result                      # the example itself
    assert counted(tmp_path, built) == (result, None)
    assert judged(tmp_path, story['prices'][max(story['prices'])]) == (result, None)


@pytest.mark.parametrize('more', [dict(cash=False), dict(beside=True), dict(cash=False, beside=True)], ids=str)
@pytest.mark.parametrize('name', CASES)
def test_a_snapshot_that_is_not_the_ledgers_gives_no_wrong_result_without_a_mark(tmp_path, name, more):
    """Without the ledger's cash, or with a stock it does not have, only the quantities are left to go by."""
    _, story = CASES[name]
    truth, built = play(tmp_path / 'truth', **story), play(tmp_path / 'other', **story, **more)
    for start, end in [(at, at + 1) for at in range(len(DAYS) - 1)] + [(0, 12), (7, 20), (12, 29), (0, 29)]:
        (found, reason), (right, _) = counted(tmp_path / 'other', built, start, end), counted(tmp_path / 'truth', truth, start, end)
        assert found == right or reason is not None, (start, end)


def test_what_cancels_out_is_marked_where_the_range_ends_in_between(tmp_path):
    """Nothing but the cash shows when a round trip was entered: 1,000 shares before it and after it."""
    _, story = CASES['sold and bought back, entered three weeks later']
    built = play(tmp_path, **story, cash=False)
    change = quantity_changes(load_snapshots(tmp_path), built.history())[0]
    assert (change.date, change.unsure_until) == (DAYS[13], DAYS[-1])
    assert None not in (counted(tmp_path, built, 0, 15)[1], counted(tmp_path, built, 15, 20)[1])
    assert counted(tmp_path, built, 0, 3) == (0, None)


def test_a_split_taken_back_costs_nothing(tmp_path):
    """The free shares of a split entered by mistake come and go; nobody paid for them."""
    built = play(tmp_path, {1: [[buy(100, 20, 1)]], 5: [[split(5)]], 9: [correct(2, 9)]}, {0: 20, 15: 21})
    assert [(change.kind, change.delta, change.price) for change in quantity_changes(load_snapshots(tmp_path), built.history())] == [
        ('trade', 100, 20), ('correction', 100, 0), ('correction', -100, 0)]
    assert counted(tmp_path, built) == (100, None) and judged(tmp_path, 21) == (100, None)


def test_each_of_two_equal_trades_gets_its_own_correction(tmp_path):
    """Two purchases of 100 shares, both with a wrong price: the ledger says which entry replaced which."""
    built = play(tmp_path, {1: [[buy(100, 20, 1)]], 3: [[buy(100, 22, 3)]],
                            9: [correct(2, 9, buy(100, 21, 3)), correct(1, 9, buy(100, 19, 1))]}, {0: 20})
    changes = [change for change in quantity_changes(load_snapshots(tmp_path), built.history()) if change.kind == 'trade']
    assert [(change.date, change.price, change.corrected_on, change.session) for change in changes] == [
        (DAYS[1], 19, DAYS[9], DAYS[1]), (DAYS[3], 21, DAYS[9], DAYS[3])]
    assert counted(tmp_path, built) == (0, None)


def test_a_snapshot_made_again_does_not_count_a_late_trade_twice(tmp_path):
    """Day 4 was made again after a trade was entered late; days 5 to 7 still lack it. It is one trade, there for good from day 8."""
    built = play(tmp_path, {8: [[buy(100, 9, 3)]]}, {0: 10})
    money = {currency: float(amount) for currency, amount in replay_as_of(built.history(), DAYS[4])['accounts']['Main']['cash_balances'].items()}
    write_snapshot(tmp_path, DAYS[4], {'Main': group(held(STOCK, 100, 10), cash=sum(money.values()), cash_balances=money)})
    changes = quantity_changes(load_snapshots(tmp_path), built.history())
    assert [(change.date, change.kind, change.delta) for change in changes] == [
        (DAYS[4], 'correction', 100), (DAYS[5], 'correction', -100), (DAYS[8], 'trade', 100)]
    assert counted(tmp_path, built) == (100, None) and judged(tmp_path, 10) == (100, None)
    assert portfolio_days.NEVER_SHOWN not in {change.reason for change in changes}
