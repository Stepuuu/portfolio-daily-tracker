"""core.portfolio_days: the one reader of history.csv and the daily snapshots, and what changed each holding's
quantity. Every row, name and code here is invented."""
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import json
import os
from pathlib import Path
import threading

import pytest

from core import portfolio_days
from core.portfolio_days import RecordsUnreadable, load_history, load_snapshots, quantity_changes
from tests.fakes import book, build_ledger, opening, position, trade

D = Decimal
HEADER = ('date,total_value,total_cost,total_profit,return_pct,daily_change,daily_change_pct,max_drawdown_pct,'
          'capital_change,market_daily_change,market_daily_change_pct')
A, B, HK, US = 'SHA:T60001', 'SHE:T30001', 'HKG:700', 'NASDAQ:TESTCO'
MON, TUE, WED, THU, FRI, SAT = ('2026-12-07', '2026-12-08', '2026-12-09', '2026-12-10', '2026-12-11', '2026-12-12')


def replaced(path, text):
    """Written as the application writes these files: a new file takes the old one's place."""
    fresh = path.with_name(path.name + '.new')
    fresh.write_text(text, encoding='utf-8')
    os.replace(fresh, path)


def write_history(directory, *lines, header=HEADER):
    replaced(directory / 'history.csv', '\n'.join((header, *lines)) + '\n')


def row(day, value, cost, flow='0', extra=''):
    return f'{day},{value},{cost},0,0,0,0,0,{flow},0,0{extra}'


def held(ticker, quantity, price, cost=None, name='示例甲', **more):
    currency = {'HKG': 'HKD', 'NASDAQ': 'USD', 'NYSE': 'USD'}.get(ticker.split(':')[0], 'CNY')
    rate = {'HKD': 0.9, 'USD': 7.0}.get(currency, 1.0)
    return {'ticker': ticker, 'name': name, 'quantity': quantity, 'cost_price': price if cost is None else cost, 'current_price': price,
            'currency': currency, 'fx_rate': rate, 'market_value_cny': round(quantity * price * rate, 2), **more}


def group(*positions, cash=0, fund=0, cost_basis=1000, **more):
    total = round(sum(p['market_value_cny'] for p in positions) + cash + fund, 2)
    return {'cost_basis': cost_basis, 'fund': fund, 'cash': cash, 'positions': list(positions), 'total_value': total, **more}


def write_snapshot(directory, day, groups, summary=None, **more):
    (directory / 'snapshots').mkdir(exist_ok=True)
    total = round(sum(g['total_value'] for g in groups.values()), 2)
    content = {'date': day, 'generated_at': f'{day}T16:30:00+08:00', 'fx_rates': {'CNY': 1.0, 'USD': 7.0, 'HKD': 0.9}, 'groups': groups,
               'summary': {'total_value': total, 'total_cost': sum(g['cost_basis'] for g in groups.values()), 'capital_change': 0,
                           **(summary or {})}, **more}
    replaced(directory / 'snapshots' / f'{day}.json', json.dumps(content, ensure_ascii=False))


def days(directory, *held_by_day):
    """One account ``Main``: ``(day, position, position, ...)`` per snapshot."""
    for day, *positions in held_by_day:
        write_snapshot(directory, day, {'Main': group(*positions)})
    return load_snapshots(directory)


def ledger(directory, *batches):
    built = build_ledger(directory, batches[0])
    for batch in batches[1:]:
        book(built, batch)
    return built.history()


def brief(change):
    return (change.date, change.kind, change.source, str(change.delta), None if change.price is None else str(change.price))


# -- history.csv ----------------------------------------------------------------

def test_rows_are_sorted_and_the_last_row_of_a_day_wins(tmp_path):
    write_history(tmp_path, row(WED, '103', '90'), row(MON, '100', '90'), row(TUE, '99', '90'), row(MON, '101.10', '90.5', flow='0.5'))
    history = load_history(tmp_path)
    assert [(r.date, r.source_date, r.value, r.contributed, r.stored_flow) for r in history.rows] == [
        (MON, MON, D('101.10'), D('90.5'), D('0.5')), (TUE, TUE, D('99'), D('90'), D('0')), (WED, WED, D('103'), D('90'), D('0'))]
    assert history.moved == [] and history.last_row_generated_at is None
    assert str(history.rows[0].value) == '101.10'         # the file's own digits, never through a float


def test_a_twelfth_field_the_old_eight_columns_and_broken_lines(tmp_path):
    write_history(tmp_path, row(MON, '100', '90', extra=',7'), f'{TUE},101,90,11,12.2,1,1,0', 'not a row', f'{WED},,90,0,0,0,0,0,0,0,0',
                  f'{THU},nan,90,0,0,0,0,0,0,0,0', '2026-13-01,1,1,0,0,0,0,0,0,0,0', '')
    assert [(r.date, r.value, r.stored_flow) for r in load_history(tmp_path).rows] == [(MON, D(100), D(0)), (TUE, D(101), None)]
    old = tmp_path / 'old'
    old.mkdir()
    write_history(old, f'{MON},100,90,10,11.1,0,0,0', f'{TUE},120,110,10,9.1,20,20,0', header=','.join(HEADER.split(',')[:8]))
    assert [(r.date, r.contributed, r.stored_flow) for r in load_history(old).rows] == [(MON, D(90), None), (TUE, D(110), None)]


def test_a_weekend_row_stands_on_its_friday_and_keeps_its_real_day(tmp_path):
    sunday = '2026-12-13'
    write_history(tmp_path, row(THU, '100', '90'), row(FRI, '101', '95', flow='5'), row(SAT, '102', '96', flow='1'))
    write_snapshot(tmp_path, SAT, {'Main': group()}, generated_at='2026-12-12T09:20:00+08:00')
    history = load_history(tmp_path)
    assert [(r.date, r.source_date, r.value) for r in history.rows] == [(THU, THU, D(100)), (FRI, SAT, D(102))]
    assert history.rows[-1].stored_flow == 6                # Friday's and Saturday's: the row covers both days now
    assert history.moved == [{'from': SAT, 'to': FRI}]
    assert history.last_row_generated_at == '2026-12-12T09:20:00+08:00'
    both = tmp_path / 'both'
    both.mkdir()
    write_history(both, row(THU, '100', '90'), row(SAT, '102', '90'), row(sunday, '103', '90'))
    history = load_history(both)
    assert [(r.date, r.source_date, r.value) for r in history.rows] == [(THU, THU, D(100)), (FRI, sunday, D(103))]
    assert history.moved == [{'from': sunday, 'to': FRI}]


def test_without_a_csv_the_snapshots_are_the_history(tmp_path):
    write_snapshot(tmp_path, MON, {'Main': group(cash=1000)}, summary={'capital_change': None})
    write_snapshot(tmp_path, TUE, {'Main': group(cash=1500, cost_basis=1400)}, summary={'capital_change': 400})
    history = load_history(tmp_path)
    assert [(r.date, r.value, r.contributed, r.stored_flow) for r in history.rows] == [(MON, D(1000), D(1000), None), (TUE, D(1500), D(1400), D(400))]
    assert load_history(tmp_path / 'missing').rows == [] and load_snapshots(tmp_path / 'missing') == {}


def test_a_changed_file_is_read_again_and_callers_cannot_change_the_cache(tmp_path):
    write_history(tmp_path, row(MON, '100', '90'))
    load_history(tmp_path).rows.clear()
    assert len(load_history(tmp_path).rows) == 1
    write_history(tmp_path, row(MON, '100', '90'), row(TUE, '101', '90'))
    assert len(load_history(tmp_path).rows) == 2
    snapshots = days(tmp_path, (MON, held(A, 100, 10)))
    snapshots.clear()
    assert list(load_snapshots(tmp_path)) == [MON]
    days(tmp_path, (MON, held(A, 200, 10)), (TUE, held(A, 200, 10)))
    assert [snapshot.accounts['Main'].positions[A].quantity for snapshot in load_snapshots(tmp_path).values()] == [200, 200]
    os.unlink(tmp_path / 'snapshots' / f'{MON}.json')
    assert list(load_snapshots(tmp_path)) == [TUE]


class Disk:
    """A disk that fails: ``fail[file name]`` reads and stats raise before the next one succeeds."""

    def __init__(self, monkeypatch):
        self.fail = {}
        for method in ('read_bytes', 'read_text', 'stat', 'iterdir'):
            monkeypatch.setattr(Path, method, self.failing(getattr(Path, method), method))
        monkeypatch.setattr(portfolio_days, '_AGAIN', 0)

    def failing(self, real, method):
        def call(path, *args, **kwargs):
            if self.fail.get((path.name, method), 0) > 0:
                self.fail[path.name, method] -= 1
                raise OSError(5, 'Input/output error')
            return real(path, *args, **kwargs)
        return call


@pytest.fixture
def disk(monkeypatch):
    return Disk(monkeypatch)


def test_one_failed_read_changes_nothing(tmp_path, disk):
    write_history(tmp_path, row(MON, '100', '90'), row(TUE, '101', '90'))
    write_snapshot(tmp_path, MON, {'Main': group(cash=7)})
    write_snapshot(tmp_path, TUE, {'Main': group(cash=8)})
    disk.fail = {('history.csv', 'read_bytes'): 1, ('history.csv', 'stat'): 1, (f'{MON}.json', 'read_bytes'): 1, ('snapshots', 'iterdir'): 1}
    assert [r.date for r in load_history(tmp_path).rows] == [MON, TUE] and load_history(tmp_path).source == 'history.csv'
    assert list(load_snapshots(tmp_path)) == [MON, TUE] and load_snapshots(tmp_path).unread == ()


@pytest.mark.parametrize('method', ['read_bytes', 'stat'])
def test_an_unreadable_history_is_an_error_and_never_the_shorter_one(tmp_path, disk, method):
    write_history(tmp_path, row(MON, '100', '90'), row(TUE, '101', '90'))
    write_snapshot(tmp_path, TUE, {'Main': group(cash=7)})
    disk.fail = {('history.csv', method): 2}
    with pytest.raises(RecordsUnreadable, match='history.csv 这次没有读出来'):
        load_history(tmp_path)
    assert [r.value for r in load_history(tmp_path).rows] == [100, 101]           # nothing of the failure is kept


def test_a_snapshot_the_disk_does_not_give_is_named_and_read_next_time(tmp_path, disk):
    days(tmp_path, (MON, held(A, 100, 10)), (TUE, held(A, 150, 10)), (WED, held(A, 150, 10)))
    (tmp_path / 'snapshots' / f'{THU}.json').write_text('{', encoding='utf-8')
    portfolio_days._files.clear()
    portfolio_days._views.clear()
    disk.fail = {(f'{TUE}.json', 'read_bytes'): 2}
    first, second = load_snapshots(tmp_path), load_snapshots(tmp_path)
    assert (list(first), first.unread, first.damaged) == ([MON, WED], (TUE,), (THU,))
    assert (list(second), second.unread, second.damaged) == ([MON, TUE, WED], (), (THU,))
    disk.fail = {('snapshots', 'iterdir'): 2}
    with pytest.raises(RecordsUnreadable, match='快照目录'):
        load_snapshots(tmp_path)
    disk.fail = {(f'{MON}.json', 'stat'): 2}
    with pytest.raises(RecordsUnreadable):
        load_snapshots(tmp_path)
    # Without a history.csv the snapshots are the history: a day that was not read would be a hole nobody sees.
    portfolio_days._files.clear()
    portfolio_days._views.clear()
    disk.fail = {(f'{TUE}.json', 'read_bytes'): 2}
    with pytest.raises(RecordsUnreadable, match=TUE):
        load_history(tmp_path)
    assert [r.date for r in load_history(tmp_path).rows] == [MON, TUE, WED]


def test_a_damaged_line_costs_that_line_only(tmp_path):
    path = tmp_path / 'history.csv'
    lines = [HEADER, row(MON, '100', '90'), row(TUE, '"101', '90'), 'x' * 200000, row(WED, '102', '90'), '2026/12/10,103,90,0,0,0,0,0,0,0,0',
             f'"{THU}","103","90"', '', row(FRI, '104', '90')]
    path.write_bytes('\n'.join(lines).encode() + b'\n\xff\xfe,1,1\n')
    history = load_history(tmp_path)
    assert [(r.date, r.value) for r in history.rows] == [(MON, 100), (WED, 102), (THU, 103), (FRI, 104)]
    assert history.skipped == 4 and history.source == 'history.csv'


@pytest.mark.parametrize('text', ['', HEADER + '\n', HEADER + '\nnot a row\n'])
def test_a_csv_without_a_usable_row_leaves_the_snapshots(tmp_path, text):
    write_snapshot(tmp_path, MON, {'Main': group(cash=1000)})
    (tmp_path / 'history.csv').write_text(text, encoding='utf-8')
    history = load_history(tmp_path)
    assert [(r.date, r.value) for r in history.rows] == [(MON, 1000)] and history.source == 'snapshots'


def test_reading_creates_no_file(tmp_path):
    write_history(tmp_path, row(MON, '100', '90'))
    days(tmp_path, (MON, held(A, 100, 10)))
    before = sorted(str(path) for path in tmp_path.rglob('*'))
    quantity_changes(load_snapshots(tmp_path), [])
    load_history(tmp_path)
    assert sorted(str(path) for path in tmp_path.rglob('*')) == before


# -- snapshots ------------------------------------------------------------------

def test_a_snapshot_with_currency_balances_and_estimates(tmp_path):
    write_snapshot(tmp_path, MON, {'Main': group(held(HK, 100, 50.25, cost=51.47083333333333), cash=-690.5, fund=200,
                                                 cash_balances={'CNY': 10, 'USD': -100.0714}, cash_values_cny={'CNY': 10, 'USD': -700.5})},
                   summary={'estimated': True, 'estimated_reasons': ['汇率 USD/CNY：过时']})
    snapshot = load_snapshots(tmp_path)[MON]
    account = snapshot.accounts['Main']
    assert snapshot.estimated is True and snapshot.reasons == ('汇率 USD/CNY：过时',) and snapshot.fx == {'CNY': 1, 'USD': 7, 'HKD': D('0.9')}
    assert snapshot.generated_at == f'{MON}T16:30:00+08:00'
    assert account.cash_balances == {'CNY': 10, 'USD': D('-100.0714')} and account.cash_values_cny == {'CNY': 10, 'USD': D('-700.5')}
    assert account.cash_cny == D('-690.5') and account.fund == 200 and account.cost_basis == 1000
    assert account.total_value == D('4522.5') + 200 - D('690.5')
    holding = account.positions['HKG:00700']                  # HKG:700 is the same listing
    assert holding.ticker == HK and holding.price == D('50.25') and holding.fx_rate == D('0.9')
    assert str(holding.cost_price) == '51.47083333333333'      # the file's own text, not a float's 28 digits


def test_a_carried_price_is_told_from_a_carried_rate(tmp_path):
    write_snapshot(tmp_path, MON, {'Main': group(
        held(A, 100, 10, estimated_reason=f'{MON} 没有新的成交价，按前一日的收盘价记入'), held(US, 10, 100, estimated_reason='汇率 USD/CNY：过时'),
        held(B, 10, 5))})
    held_then = load_snapshots(tmp_path)[MON].accounts['Main'].positions
    assert [held_then[key].price_estimated for key in (A, US, B)] == [True, False, False]
    assert held_then[US].estimated_reason == '汇率 USD/CNY：过时' and held_then[B].estimated_reason is None


def test_an_older_snapshot_says_what_it_does_not_know(tmp_path):
    write_snapshot(tmp_path, MON, {'Main': group(held(A, 100, 0), cash=5)}, generated_at=f'{MON}T16:30:00')
    snapshot = load_snapshots(tmp_path)[MON]
    account = snapshot.accounts['Main']
    assert snapshot.estimated is None and account.cash_values_cny is None and account.cash_balances == {'CNY': 5}
    assert account.positions[A].price is None                  # a price of 0 is no price
    assert snapshot.generated_at.endswith('+08:00')


def test_a_damaged_snapshot_leaves_its_day_without_one(tmp_path):
    write_snapshot(tmp_path, MON, {'Main': group(cash=5)})
    (tmp_path / 'snapshots' / f'{TUE}.json').write_text('{"date":', encoding='utf-8')
    (tmp_path / 'snapshots' / f'{WED}.json').write_text(json.dumps({'groups': {'Main': {'positions': [], 'cost_basis': 1}}}), encoding='utf-8')
    (tmp_path / 'snapshots' / 'notes.json').write_text('{}', encoding='utf-8')
    assert list(load_snapshots(tmp_path)) == [MON]


def test_one_listing_under_two_spellings_is_one_holding(tmp_path):
    snapshot = days(tmp_path, (MON, held('HKG:700', 100, 50, cost=40), held('HKG:00700', 300, 50, cost=48)))[MON]
    holding = snapshot.accounts['Main'].positions['HKG:00700']
    assert (holding.quantity, holding.cost_price, holding.market_value_cny, holding.ticker) == (400, 46, 18000, 'HKG:00700')


# -- quantity changes before the ledger -------------------------------------------

def test_before_the_ledger_a_difference_is_an_estimated_trade_at_the_days_price(tmp_path):
    snapshots = days(tmp_path, (MON, held(A, 100, 10)), (TUE, held(A, 300, 11)), (WED, held(A, 250, 12), held(B, 40, 8, name='示例乙')),
                     (THU, held(B, 40, 9, name='示例乙')), (FRI, held(A, 80, 14), held(B, 40, 9, name='示例乙')))
    changes = quantity_changes(snapshots, [])
    assert [(c.identity, *brief(c)) for c in changes] == [
        (A, TUE, 'trade', 'snapshot', '200', '11'), (A, WED, 'trade', 'snapshot', '-50', '12'), (B, WED, 'trade', 'snapshot', '40', '8'),
        (A, THU, 'trade', 'snapshot', '-250', '12'),      # a full exit: the day has no price any more, so the last one
        (A, FRI, 'trade', 'snapshot', '80', '14')]         # ... and bought back the next day
    assert all(c.estimated and c.fee == 0 and c.event_id is None and c.reason and not c.pending for c in changes)
    assert changes[3].session == WED and changes[3].prev_date == WED and '前一次快照价' in changes[3].reason
    assert [c.fx for c in changes] == [1] * 5


def test_a_new_york_difference_names_the_session_whose_close_the_snapshot_booked(tmp_path):
    (change,) = quantity_changes(days(tmp_path, (MON, held(US, 10, 100)), (TUE, held(US, 30, 110))), None)
    assert change.date == TUE and change.session == MON and change.fx == 7 and change.currency == 'USD'


def test_a_split_is_recognised_by_quantity_cost_and_price_together(tmp_path):
    def kinds(name, before, after):
        directory = tmp_path / name
        directory.mkdir()
        return [(c.kind, None if c.ratio is None else c.ratio.normalize(), str(c.delta)) for c in
                quantity_changes(days(directory, (MON, before), (TUE, after)), [])]
    assert kinds('two for one', held(A, 100, 20, cost=18), held(A, 200, 10.4, cost=9)) == [('split', 2, '100')]
    assert kinds('one for eight', held(A, 800, 2, cost=1.5), held(A, 100, 15.5, cost=12)) == [('split', D('0.125'), '-700')]
    assert kinds('bonus', held(A, 1000, 13, cost=26), held(A, 1300, 10.1, cost=20.002)) == [('split', D('1.3'), '300')]
    # doubled by buying: the cost moved with the price paid, not by the ratio
    assert kinds('bought', held(A, 100, 20, cost=18), held(A, 200, 20, cost=19)) == [('trade', None, '100')]
    # half sold: the cost did not move
    assert kinds('sold', held(A, 100, 20, cost=18), held(A, 50, 20, cost=18)) == [('trade', None, '-50')]
    # a small purchase far below the average cost is not a 1.01 split, and a larger one no 1.1 split
    assert kinds('topped up', held(A, 1000, 2, cost=40), held(A, 1010, 2, cost=39.62)) == [('trade', None, '10')]
    assert kinds('topped up more', held(A, 1000, 2, cost=40), held(A, 1100, 2, cost=40200 / 1100)) == [('trade', None, '100')]
    assert kinds('topped up at 3', held(A, 1000, 3, cost=40), held(A, 1060, 3.05, cost=40180 / 1060)) == [('trade', None, '60')]
    # ... while free shares at such a price are still a split, also on a day the price recovers
    assert kinds('bonus far below', held(A, 1000, 2, cost=40), held(A, 1100, 1.9, cost=40000 / 1100)) == [('split', D('1.1'), '100')]


def test_a_split_the_price_does_not_confirm_is_unmatched_with_a_reason(tmp_path):
    (change,) = quantity_changes(days(tmp_path, (MON, held(A, 100, 20, cost=18)), (TUE, held(A, 200, 20, cost=9))), [])
    assert change.kind == 'unmatched' and change.estimated and '价格没有相应变化' in change.reason


def test_a_respelled_listing_is_one_listing_and_no_trade(tmp_path):
    snapshots = days(tmp_path, (MON, held('SHA:T00001', 100, 10, name='示例 丙')), (TUE, held('SHA:T00001', 150, 11, cost=10.5, name='示例 丙')),
                     (WED, held('SHE:T00001', 150, 12, cost=10.5, name='示例丙')), (THU, held('SHE:T00001', 120, 12, cost=10.5, name='示例丙')))
    assert [list(s.accounts['Main'].positions) for s in snapshots.values()] == [['SHE:T00001']] * 4
    assert snapshots[MON].accounts['Main'].positions['SHE:T00001'].ticker == 'SHA:T00001'      # the spelling of the day is kept
    changes = quantity_changes(snapshots, [])
    assert [(c.identity, *brief(c)) for c in changes] == [
        ('SHE:T00001', TUE, 'trade', 'snapshot', '50', '11'), ('SHE:T00001', THU, 'trade', 'snapshot', '-30', '12')]
    assert [c.ticker for c in changes] == ['SHE:T00001'] * 2           # a link to the stock needs the right one


@pytest.mark.parametrize('after', [
    held('SHE:T00001', 150, 10, name='示例丁'),               # another name
    held('SHE:T00001', 151, 10, name='示例丙'),               # another quantity
    held('HKG:00001', 150, 10, name='示例丙'),                # the same company's listing in another currency
    held('SHE:T00001', 150, 4, name='示例丙'),                # another manager's fund of the same name, bought at 4
])
def test_a_switch_into_another_listing_is_two_trades(tmp_path, after):
    changes = quantity_changes(days(tmp_path, (MON, held('SHA:T00001', 150, 10, name='示例丙')), (TUE, after)), [])
    assert sorted((c.kind, c.delta > 0) for c in changes) == [('trade', False), ('trade', True)]


def test_without_a_recorded_cost_the_price_tells_a_respelling_from_a_switch(tmp_path):
    def changes(name, price):
        directory = tmp_path / name
        directory.mkdir()
        return quantity_changes(days(directory, (MON, held('SHA:T00001', 150, 10, cost=0, name='示例丙')),
                                     (TUE, held('SHE:T00001', 150, price, cost=8, name='示例丙'))), [])
    assert changes('same', 10.4) == [] and len(changes('other', 4)) == 2


def test_an_account_that_sold_before_the_spelling_was_put_right_has_the_right_one_too(tmp_path):
    def two(main, other):
        return {'Main': group(*main), 'Other': group(*other)}
    old, new = [held(f'{exchange}:T00001', 100, 10, name='示例丙') for exchange in ('SHA', 'SHE')]
    write_snapshot(tmp_path, MON, two([old], [held('SHA:T00001', 50, 10, name='示例丙'), held('SHA:T00002', 5, 10, name='示例丁')]))
    write_snapshot(tmp_path, TUE, two([old], []))
    write_snapshot(tmp_path, WED, two([new], []))
    snapshots = load_snapshots(tmp_path)
    assert list(snapshots[MON].accounts['Other'].positions) == ['SHE:T00001', 'SHA:T00002']
    assert [(c.account, c.identity, c.ticker, str(c.delta)) for c in quantity_changes(snapshots, [])] == [
        ('Other', 'SHE:T00001', 'SHE:T00001', '-50'), ('Other', 'SHA:T00002', 'SHA:T00002', '-5')]
    # Another stock's name under the old code: another listing.
    write_snapshot(tmp_path, MON, two([old], [held('SHA:T00001', 50, 10, name='示例戊')]))
    assert list(load_snapshots(tmp_path)[MON].accounts['Other'].positions) == ['SHA:T00001']


def test_names_that_only_repeat_the_code_never_make_a_respelling(tmp_path):
    changes = quantity_changes(days(tmp_path, (MON, held('SHA:T00001', 150, 10, name='SHA:T00001')), (TUE, held('SHE:T00001', 150, 10, name='SHE:T00001'))), [])
    assert len(changes) == 2


def test_an_accounts_first_snapshot_is_its_start(tmp_path):
    write_snapshot(tmp_path, MON, {'Main': group(held(A, 100, 10))})
    write_snapshot(tmp_path, TUE, {'Main': group(held(A, 100, 10)), 'New': group(held(B, 50, 8))})
    write_snapshot(tmp_path, WED, {'Main': group(held(A, 100, 10)), 'New': group(held(B, 60, 8))})
    changes = quantity_changes(load_snapshots(tmp_path), [])
    assert [(c.account, *brief(c)) for c in changes] == [('New', WED, 'trade', 'snapshot', '10', '8')]
    assert quantity_changes(load_snapshots(tmp_path), [], account='Main') == []


# -- quantity changes from the ledger's opening on ---------------------------------

def test_ledger_trades_keep_their_own_price_fee_and_id(tmp_path):
    events = ledger(tmp_path / 'l', [opening('Main', cash={'CNY': '100000'}, positions=[position(A, '300', '9')], date=TUE)], [
        trade('buy', A, '100', '11.2', fee='5', account='Main', date=WED), trade('sell', A, '150', '11.9', fee='6', account='Main', date=WED)],
        [trade('sell', A, '250', '12', account='Main', date=THU)], [trade('buy', A, '40', '11', account='Main', date=FRI)])
    snapshots = days(tmp_path, (MON, held(A, 100, 10)), (TUE, held(A, 300, 11)), (WED, held(A, 250, 12)), (THU,), (FRI, held(A, 40, 11.5)))
    changes = quantity_changes(snapshots, events)
    assert [brief(c) for c in changes] == [
        (TUE, 'trade', 'snapshot', '200', '11'),                              # up to the opening: from the snapshots
        (WED, 'trade', 'ledger', '100', '11.2'), (WED, 'trade', 'ledger', '-150', '11.9'),
        (THU, 'trade', 'ledger', '-250', '12'), (FRI, 'trade', 'ledger', '40', '11')]     # sold out, then bought back
    ids = [event['id'] for event in events if event['kind'] in ('buy', 'sell')]
    assert [c.event_id for c in changes[1:]] == ids and [c.fee for c in changes[1:]] == [5, 6, 0, 0]
    assert [c.estimated for c in changes] == [True, False, False, False, False] and changes[1].reason is None
    assert [c.session for c in changes[1:]] == [WED, WED, THU, FRI]


def test_trades_on_the_opening_day_and_an_opening_that_differs_from_the_last_snapshot(tmp_path):
    events = ledger(tmp_path / 'l', [opening('Main', cash={'CNY': '100000'}, positions=[position(A, '300', '9')], date=TUE)],
                    [trade('buy', A, '50', '11.2', account='Main', date=TUE)])
    changes = quantity_changes(days(tmp_path, (MON, held(A, 100, 10)), (TUE, held(A, 350, 11))), events)
    assert [brief(c) for c in changes] == [(TUE, 'trade', 'snapshot', '200', '11'), (TUE, 'trade', 'ledger', '50', '11.2')]


def test_a_new_york_trade_belongs_to_the_next_snapshot(tmp_path):
    # Traded in New York on Tuesday, after Tuesday's snapshot was made in Shanghai.
    events = ledger(tmp_path / 'l', [opening('Main', cash={'USD': '100000'}, positions=[position(US, '10', '90')], date=MON)],
                    [trade('buy', US, '5', '101', currency='USD', fee='1', account='Main', date=TUE)])
    changes = quantity_changes(days(tmp_path, (MON, held(US, 10, 100)), (TUE, held(US, 10, 100)), (WED, held(US, 15, 102))), events)
    assert [(brief(c), c.session, c.prev_date, c.estimated) for c in changes] == [((WED, 'trade', 'ledger', '5', '101'), TUE, TUE, False)]


def test_a_new_york_round_trip_belongs_to_the_next_snapshot(tmp_path):
    # Sold and bought back on Tuesday night: Tuesday's quantity fits with and without the two.
    events = ledger(tmp_path / 'l', [opening('Main', cash={'USD': '100000'}, positions=[position(US, '100', '90')], date=MON)],
                    [trade('sell', US, '100', '110', currency='USD', account='Main', date=TUE)],
                    [trade('buy', US, '100', '100', currency='USD', account='Main', date=TUE)])
    changes = quantity_changes(days(tmp_path, *((day, held(US, 100, 100)) for day in (MON, TUE, WED, THU))), events)
    assert [(c.date, c.session, str(c.delta)) for c in changes] == [(WED, TUE, '-100'), (WED, TUE, '100')]


def test_a_new_york_trade_the_snapshot_does_show_is_taken_at_once(tmp_path):
    # Dated on Shanghai's day, or a snapshot made again later: the quantity decides.
    events = ledger(tmp_path / 'l', [opening('Main', cash={'USD': '100000'}, positions=[position(US, '10', '90')], date=MON)],
                    [trade('buy', US, '5', '101', currency='USD', account='Main', date=TUE)])
    changes = quantity_changes(days(tmp_path, (MON, held(US, 10, 100)), (TUE, held(US, 15, 100)), (WED, held(US, 15, 100))), events)
    assert [(c.date, c.session, str(c.delta)) for c in changes] == [(TUE, TUE, '5')]


def test_of_two_equal_trades_the_one_booked_first_was_in_the_snapshot(tmp_path):
    events = ledger(tmp_path / 'l', [opening('Main', cash={'CNY': '100000'}, date=MON)], [trade('buy', A, '100', '12', account='Main', date=WED)],
                    [trade('buy', A, '100', '10', account='Main', date=TUE)])
    changes = quantity_changes(days(tmp_path, (MON,), (TUE,), (WED, held(A, 100, 12)), (THU, held(A, 100, 12)), (FRI, held(A, 200, 12))), events)
    assert [(c.date, c.session, str(c.price)) for c in changes] == [(WED, WED, '12'), (FRI, TUE, '10')]


def test_an_entry_booked_days_later_is_still_found(tmp_path):
    events = ledger(tmp_path / 'l', [opening('Main', cash={'CNY': '100000'}, positions=[position(A, '100', '9')], date=MON)],
                    [trade('buy', A, '30', '10', account='Main', date=TUE)], [trade('sell', A, '20', '11', account='Main', date=WED)])
    changes = quantity_changes(days(tmp_path, (MON, held(A, 100, 10)), (TUE, held(A, 100, 10)), (WED, held(A, 80, 11)), (THU, held(A, 110, 11))), events)
    assert [(c.date, c.session, str(c.delta)) for c in changes] == [(WED, WED, '-20'), (THU, TUE, '30')]


def test_the_ledgers_split_is_not_a_trade(tmp_path):
    split = {'kind': 'split', 'date': TUE, 'account': 'Main', 'ticker': A, 'ratio': '2'}
    events = ledger(tmp_path / 'l', [opening('Main', cash={'CNY': '100000'}, positions=[position(A, '100', '18')], date=MON)],
                    [split, trade('buy', A, '30', '10', account='Main', date=TUE)])
    changes = quantity_changes(days(tmp_path, (MON, held(A, 100, 20)), (TUE, held(A, 230, 10.1))), events)
    assert [(c.kind, c.ratio, str(c.delta), str(c.price), c.estimated) for c in changes] == [
        ('split', 2, '100', '10.1', False), ('trade', None, '30', '10', False)]


def test_a_change_the_ledger_cannot_explain_is_unmatched(tmp_path):
    events = ledger(tmp_path / 'l', [opening('Main', cash={'CNY': '100000'}, positions=[position(A, '100', '9'), position(B, '10', '5')], date=MON)],
                    [trade('buy', A, '30', '10', account='Main', date=TUE)])
    snapshots = days(tmp_path, (MON, held(A, 100, 10), held(B, 10, 5)), (TUE, held(A, 170, 10.5), held(B, 10, 5)), (WED, held(A, 170, 11)))
    changes = quantity_changes(snapshots, events)
    assert [(c.identity, *brief(c)) for c in changes] == [(A, TUE, 'unmatched', 'snapshot', '70', '10.5'), (B, WED, 'unmatched', 'snapshot', '-10', '5'),
                                                          (A, THU, 'trade', 'ledger', '30', '10')]
    assert '对不上' in changes[0].reason and '没有能对上' in changes[1].reason and '-10' in changes[1].reason
    assert changes[0].estimated and changes[2].pending      # the purchase itself has not been in a snapshot yet


def test_an_event_no_snapshot_shows_is_given_up_with_a_reason(tmp_path, monkeypatch):
    monkeypatch.setattr(portfolio_days, 'CARRY', 2)
    events = ledger(tmp_path / 'l', [opening('Main', cash={'CNY': '100000'}, positions=[position(A, '100', '9')], date=MON)],
                    [trade('buy', A, '30', '10', account='Main', date=TUE)])
    changes = quantity_changes(days(tmp_path, *((day, held(A, 100, 10)) for day in (MON, TUE, WED, THU, FRI))), events)
    assert [(c.date, c.kind, c.delta, c.session, c.event_id == events[1]['id']) for c in changes] == [(THU, 'unmatched', 0, TUE, True)]
    assert changes[0].reason == portfolio_days.NEVER_SHOWN


def test_a_forgotten_trade_booked_long_after_is_found_however_late(tmp_path):
    """Bought on the second day and entered 17 snapshots later: the next snapshot shows the shares."""
    import pandas as pd
    calendar = [day.strftime('%Y-%m-%d') for day in pd.bdate_range('2026-10-12', periods=21)]
    built = build_ledger(tmp_path / 'l', [opening('Main', cash={'CNY': '100000'}, positions=[position(A, '50', '9')], date=calendar[0])])
    book(built, [trade('sell', A, '20', '11', account='Main', date=calendar[15])])
    book(built, [trade('buy', A, '100', '20', fee='2', account='Main', date=calendar[1])])
    snapshots = days(tmp_path, *[(day, held(A, 50 if at < 15 else 30 if at < 18 else 130, 21)) for at, day in enumerate(calendar)])
    changes = quantity_changes(snapshots, built.history())
    assert [(c.date, c.kind, str(c.delta), str(c.price), c.fee, c.session, c.reason) for c in changes] == [
        (calendar[15], 'trade', '-20', '11', 0, calendar[15], None), (calendar[18], 'trade', '100', '20', 2, calendar[1], None)]
    # Until that snapshot is there, the entry is one nobody has seen.
    early = quantity_changes({day: snapshots[day] for day in calendar[:18]}, built.history())
    assert [(c.kind, c.reason) for c in early if c.delta == 0] == [('unmatched', portfolio_days.NEVER_SHOWN)]


def test_of_several_forgotten_trades_only_the_one_that_fits_is_taken(tmp_path, monkeypatch):
    monkeypatch.setattr(portfolio_days, 'CARRY', 1)
    events = ledger(tmp_path / 'l', [opening('Main', cash={'CNY': '100000'}, positions=[position(A, '100', '9')], date=MON)],
                    [trade('buy', A, '30', '10', account='Main', date=TUE)], [trade('buy', A, '40', '12', account='Main', date=TUE)],
                    [trade('buy', A, '40', '13', account='Main', date=TUE)], [trade('buy', A, '5', '14', account='Main', date=FRI)])
    snapshots = days(tmp_path, *[(day, held(A, quantity, 10)) for day, quantity in ((MON, 100), (TUE, 100), (WED, 100), (THU, 100), (FRI, 145))])
    changes = quantity_changes(snapshots, events)
    # 45 on Friday: Friday's own 5, and of the two purchases of 40 the one entered last. The others stay unexplained.
    assert [(c.date, c.kind, str(c.delta), str(c.price)) for c in changes] == [
        (WED, 'unmatched', '0', '10'), (WED, 'unmatched', '0', '12'), (FRI, 'trade', '40', '13'), (FRI, 'trade', '5', '14')]
    # A change no entry fits is still one the ledger cannot explain.
    snapshots = days(tmp_path, *[(day, held(A, quantity, 10)) for day, quantity in ((MON, 100), (TUE, 100), (WED, 100), (THU, 100), (FRI, 151))])
    assert [str(c.delta) for c in quantity_changes(snapshots, events) if c.kind == 'unmatched' and c.delta] == ['51']


def test_a_whole_statement_entered_at_its_end_is_found_however_many_trades_it_has(tmp_path):
    """Twenty purchases in New York, one a day, and one put right on the way, all entered on the last day. The night's own
    purchase is not in that day's snapshot yet."""
    import pandas as pd
    calendar = [day.strftime('%Y-%m-%d') for day in pd.bdate_range('2026-09-14', periods=23)]
    built = build_ledger(tmp_path / 'l', [opening('Main', cash={'USD': '100000'}, positions=[position(US, '7', '9')], date=calendar[0])])
    wrong = trade('buy', US, '50', '10', currency='USD', account='Main', date=calendar[2])
    book(built, [wrong])
    entered = built.history()[-1]['id']
    bought = [trade('buy', US, '100', str(10 + at), currency='USD', account='Main', date=day) for at, day in enumerate(calendar[1:22])]
    book(built, [{'kind': 'reverse', 'date': calendar[21], 'target_id': entered}, *bought])
    # The wrong entry reached the snapshots from the third day on; 57 is what they show until the statement is entered.
    snapshots = days(tmp_path, *[(day, held(US, 7 if at < 3 else 57 if at < 21 else 2007 if at == 21 else 2107, 31)) for at, day in enumerate(calendar)])
    changes = quantity_changes(snapshots, built.history())
    assert [(c.date, c.kind, str(c.delta), str(c.price), c.session) for c in changes if c.kind == 'trade'] == [
        *[(calendar[21], 'trade', '100', str(10 + at), day) for at, day in enumerate(calendar[1:21])],
        (calendar[22], 'trade', '100', '30', calendar[21])]
    assert [(c.date, c.kind, str(c.delta)) for c in changes if c.kind != 'trade'] == [
        (calendar[3], 'correction', '50'), (calendar[21], 'correction', '-50')]
    # Fifty shares less than the ledger has: nobody knows which purchases the snapshot shows.
    short = days(tmp_path, (calendar[21], held(US, 1957, 31)))
    changes = quantity_changes({day: short[day] for day in calendar[:22]}, built.history())
    assert [str(c.delta) for c in changes if c.kind == 'unmatched' and c.delta] == ['1900']
    assert not [c for c in changes if c.kind == 'trade' and not c.pending]


def test_many_entries_no_snapshot_shows_do_not_make_a_change(tmp_path, monkeypatch):
    monkeypatch.setattr(portfolio_days, 'MAX_SUBSETS', 50)
    events = ledger(tmp_path / 'l', [opening('Main', cash={'CNY': '100000'}, positions=[position(A, '100', '9')], date=MON)],
                    [trade('buy', A, str(quantity), '10', account='Main', date=TUE) for quantity in range(1, 12)])
    changes = quantity_changes(days(tmp_path, (MON, held(A, 100, 10)), (TUE, held(A, 100, 10)), (WED, held(A, 166, 10))), events)
    assert [(c.date, c.kind, str(c.delta)) for c in changes] == [(WED, 'trade', str(quantity)) for quantity in range(1, 12)]


def test_reversed_events_are_dropped(tmp_path):
    wrong = trade('buy', A, '30', '100', account='Main', date=TUE)
    built = build_ledger(tmp_path / 'l', [opening('Main', cash={'CNY': '100000'}, positions=[position(A, '100', '9')], date=MON)])
    book(built, [wrong])
    # The price was wrong, the quantity right: reversed and booked again on the original day.
    book(built, [{'kind': 'reverse', 'date': WED, 'target_id': built.history()[-1]['id']}, {**wrong, 'price': '10'}])
    changes = quantity_changes(days(tmp_path, (MON, held(A, 100, 10)), (TUE, held(A, 130, 10)), (WED, held(A, 130, 10))), built.history())
    assert [brief(c) for c in changes] == [(TUE, 'trade', 'ledger', '30', '10')]
    # Tuesday's snapshot paid 100 a share: whoever compares the days' cash needs to know.
    assert changes[0].corrected_on == WED and WED in changes[0].reason and '100' in changes[0].reason


def test_a_trade_first_seen_after_its_correction_is_an_ordinary_one(tmp_path):
    wrong = trade('buy', US, '30', '100', currency='USD', account='Main', date=TUE)
    built = build_ledger(tmp_path / 'l', [opening('Main', cash={'USD': '100000'}, positions=[position(US, '10', '9')], date=MON)])
    book(built, [wrong])
    book(built, [{'kind': 'reverse', 'date': WED, 'target_id': built.history()[-1]['id']}, {**wrong, 'price': '10'}])
    changes = quantity_changes(days(tmp_path, (MON, held(US, 10, 10)), (TUE, held(US, 10, 10)), (WED, held(US, 40, 10))), built.history())
    assert [(brief(c), c.corrected_on, c.reason) for c in changes] == [((WED, 'trade', 'ledger', '30', '10'), None, None)]


def test_a_wrong_quantity_corrected_days_later_leaves_only_the_real_trade(tmp_path):
    wrong = trade('buy', A, '30', '10', fee='5', account='Main', date=TUE)
    built = build_ledger(tmp_path / 'l', [opening('Main', cash={'CNY': '100000'}, positions=[position(A, '100', '9')], date=MON)])
    book(built, [wrong])
    book(built, [{'kind': 'reverse', 'date': THU, 'target_id': built.history()[-1]['id']}, {**wrong, 'quantity': '80'}])
    snapshots = days(tmp_path, (MON, held(A, 100, 10)), (TUE, held(A, 130, 10)), (WED, held(A, 130, 11)), (THU, held(A, 180, 11)))
    changes = quantity_changes(snapshots, built.history())
    assert [(*brief(c), c.fee) for c in changes] == [
        (TUE, 'correction', 'ledger', '30', '10', 5), (THU, 'trade', 'ledger', '80', '10', 5), (THU, 'correction', 'ledger', '-30', '10', -5)]
    assert [(c.date, c.session) for c in changes if c.kind == 'trade'] == [(THU, TUE)]


def test_events_after_the_last_snapshot_are_pending_and_outside_every_interval(tmp_path):
    events = ledger(tmp_path / 'l', [opening('Main', cash={'CNY': '1000', 'USD': '100000'}, positions=[position(US, '10', '90')], date=MON),
                                     opening('Other', cash={'CNY': '9000'}, date=MON)],
                    [trade('sell', US, '4', '101', currency='USD', account='Main', date=TUE)], [trade('sell', US, '6', '99', currency='USD', account='Main', date=THU)],
                    [trade('buy', B, '10', '8', account='Other', date=WED)])
    changes = quantity_changes(days(tmp_path, (MON, held(US, 10, 100)), (TUE, held(US, 10, 100))), events)
    assert [(c.account, c.date, c.prev_date, c.session, str(c.delta), c.pending) for c in changes] == [
        ('Main', WED, TUE, TUE, '-4', True), ('Other', WED, None, WED, '10', True), ('Main', THU, TUE, THU, '-6', True)]
    assert all(c.kind == 'trade' and not c.estimated for c in changes)


def test_trades_the_first_snapshot_already_contains_have_no_earlier_day(tmp_path):
    events = ledger(tmp_path / 'l', [opening('Main', cash={'CNY': '100000'}, positions=[position(A, '100', '9')], date=MON)],
                    [trade('buy', A, '30', '10', account='Main', date=TUE)], [trade('sell', A, '10', '11', account='Main', date=THU)])
    changes = quantity_changes(days(tmp_path, (WED, held(A, 130, 10)), (THU, held(A, 120, 11))), events)
    assert [(c.date, c.prev_date, str(c.delta), c.pending) for c in changes] == [(TUE, None, '30', False), (THU, WED, '-10', False)]


def test_a_ledger_opened_after_the_last_snapshot_with_another_quantity(tmp_path):
    events = ledger(tmp_path / 'l', [opening('Main', cash={'CNY': '1'}, positions=[position(A, '90', '9')], date=THU)])
    (change,) = quantity_changes(days(tmp_path, (MON, held(A, 100, 10)), (TUE, held(A, 100, 10))), events)
    assert (change.kind, str(change.delta), change.date, change.pending) == ('unmatched', '-10', THU, True) and change.reason


def test_every_change_adds_up_to_the_snapshots_on_the_small_demo_and_the_ledger(tmp_path):
    """The quantities of consecutive snapshots differ by exactly the changes between them."""
    from datetime import date
    from create_demo import create_demo
    from core.ledger import Ledger
    create_demo(tmp_path / 'demo', ledger=True, today=date(2026, 12, 23))
    built = Ledger(tmp_path / 'demo' / 'ledger.sqlite3')
    changes = quantity_changes(load_snapshots(tmp_path / 'demo'), built.history())
    assert [(c.identity, str(c.delta), c.pending) for c in changes] == [('SHE:DEMOZ', '500', True), ('SHA:DEMO', '200', True), ('SHE:DEMOZ', '-500', True)]


# -- one computation for everybody who asks ----------------------------------------

def test_requests_at_one_time_share_a_computation_and_another_directory_does_not_wait(tmp_path, monkeypatch):
    """收益与回撤 and 交易复盘 ask for the same changes, in as many threads as the page has requests."""
    from backend.api import performance as routes
    from core.trade_review import load_records
    first, second = tmp_path / 'first', tmp_path / 'second'
    for directory, after in ((first, 130), (second, 140)):
        ledger(directory, [opening('Main', cash={'CNY': '100000'}, positions=[position(A, '100', '9')], date=MON)],
               [trade('buy', A, str(after - 100), '10', account='Main', date=TUE)])
        days(directory, (MON, held(A, 100, 10)), (TUE, held(A, after, 10)))
    monkeypatch.setenv('PORTFOLIO_DIR', str(first))
    begun, go_on, worked, work = threading.Event(), threading.Event(), [], quantity_changes

    def slow(snapshots, events, account=None):
        held_last = int(snapshots[TUE].accounts['Main'].positions[A].quantity)
        worked.append(held_last)
        if held_last == 130:
            begun.set()
            assert go_on.wait(20)
        return work(snapshots, events, account)
    monkeypatch.setattr(portfolio_days, 'quantity_changes', slow)
    with ThreadPoolExecutor(max_workers=8) as pool:
        asked = [pool.submit(lambda: routes._changes(load_snapshots())[0]) for _ in range(3)]
        reviews = [pool.submit(load_records, TUE, first) for _ in range(3)]
        try:
            assert begun.wait(20)
            other = pool.submit(load_records, TUE, second).result(20)          # while the first is still at it
        finally:
            go_on.set()
        assert [[brief(c) for c in answer.result(20)] for answer in asked] == [[(TUE, 'trade', 'ledger', '30', '10')]] * 3
        assert [str(line.steps[0].change.delta) for answer in reviews for line in answer.result(20).lines] == ['30'] * 3
    assert [str(line.steps[0].change.delta) for line in other.lines] == ['40'] and sorted(worked) == [130, 140]
    # The review up to Monday has fewer of the ledger's events: it is another question, with its own answer.
    assert [line.steps for line in load_records(MON, first).lines] != [line.steps for line in reviews[0].result().lines]
    assert sorted(worked) == [130, 130, 140]


def test_a_computation_that_fails_is_tried_again_by_the_next_request(tmp_path, monkeypatch):
    days(tmp_path, (MON, held(A, 100, 10)), (TUE, held(A, 130, 10)))
    work = quantity_changes

    def broken(*_):
        raise MemoryError()
    monkeypatch.setattr(portfolio_days, 'quantity_changes', broken)
    with pytest.raises(MemoryError):
        portfolio_days.shared_changes(load_snapshots(tmp_path), [], None, tmp_path)
    monkeypatch.setattr(portfolio_days, 'quantity_changes', work)
    answer = portfolio_days.shared_changes(load_snapshots(tmp_path), [], None, tmp_path)
    assert [str(c.delta) for c in answer] == ['30'] and portfolio_days._working == {}
    answer.clear()                                         # the list is the caller's own
    assert len(portfolio_days.shared_changes(load_snapshots(tmp_path), [], None, tmp_path)) == 1
