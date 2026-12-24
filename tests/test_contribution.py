"""core.performance.contribution: which holdings a result came from. The parts always add up, because what is left over is
returned as ``unexplained``; the real test is that nothing is left over where everything is known. Every figure is worked
out by hand in the comments; every name, code and amount is invented."""
from datetime import date
from decimal import Decimal

import pytest

from core import performance as figures
from core import portfolio_days
from core.ledger import read_confirmed
from core.market.calendar import SessionClock
from tests.fakes import FakeClock, build_ledger, book, opening, position, trade
from tests.test_portfolio_days import group, held, write_history, write_snapshot
from tests.test_portfolio_days import row as line

D = Decimal
CLOCK = SessionClock(FakeClock('2026-12-23 20:00'))
A, B, US = 'SHA:T60001', 'SHE:T30001', 'NASDAQ:TESTCO'
MON, TUE, WED, THU, FRI = '2026-11-16', '2026-11-17', '2026-11-18', '2026-11-19', '2026-11-20'


class Desk:
    """The files of a portfolio and the answer for them."""

    def __init__(self, directory, *batches):
        self.directory, self.rows = directory, []
        self.ledger = build_ledger(directory, batches[0]) if batches else None
        for batch in batches[1:]:
            book(self.ledger, batch)

    def day(self, day, *positions, cash, paid, usd=0, rate=7.0, fund=0, account='Example', **more):
        """One snapshot of one account and its row. ``positions``: ``(ticker, quantity, price, cost)`` in their own currency."""
        listed = [held(ticker, quantity, price, cost, name=f'示例{ticker[-2:]}',
                       **({'fx_rate': rate, 'market_value_cny': round(quantity * price * rate, 2)} if ticker == US else {}))
                  for ticker, quantity, price, cost in positions]
        balances = {'CNY': cash, 'USD': usd}
        values = {'CNY': cash, 'USD': round(usd * rate, 2)}
        whole = group(*listed, cash=round(sum(values.values()), 2), fund=fund, cost_basis=paid, cash_balances=balances, cash_values_cny=values)
        write_snapshot(self.directory, day, {account: whole}, fx_rates={'CNY': 1.0, 'USD': rate}, **more)
        self.rows.append(line(day, whole['total_value'], paid))

    def ask(self, start=None, end=None, account=None, key='all'):
        write_history(self.directory, *self.rows)
        snapshots = portfolio_days.load_snapshots(self.directory)
        events = self.ledger.history() if self.ledger else []
        entries = portfolio_days.load_history(self.directory).rows if account is None else figures.account_rows(snapshots, account)
        payload = figures.contribution(entries, snapshots, portfolio_days.quantity_changes(snapshots, events), events, key=key,
                                       start=start, end=end, account=account, clock=CLOCK)
        adds_up(payload)
        total = figures.performance(entries, snapshots, key=key, start=start, end=end, clock=CLOCK)['summary']['pnl']['value']
        assert payload['total'] == total, 'the same result as the performance route'
        return payload


def adds_up(payload):
    rows, other = payload['rows'], payload['other']
    made = sum((D(entry['pnl']) for entry in rows), D(0))
    assert made + D(payload['fund']['pnl']) + D(other['total']) + D((payload['uncovered'] or {'amount': 0})['amount']) == D(payload['total'] or 0)
    assert D(other['cash_fx']) + D(other['dividends_fees']) + D(other['unexplained']) == D(other['total'])
    for part in ('by_account', 'by_market'):
        assert sum((D(entry['pnl']) for entry in payload[part]), D(0)) == made, part
    assert all(entry['estimated'] == (entry['estimated_reason'] is not None) == (entry['estimated_detail'] is not None) for entry in rows)
    assert len({entry['key'] for entry in rows}) == len(rows)


def results(payload):
    return {entry['ticker']: entry['pnl'] for entry in payload['rows']}


def other(payload):
    return tuple(payload['other'][name] for name in ('cash_fx', 'dividends_fees', 'unexplained'))


# -- everything known --------------------------------------------------------------------------------

@pytest.fixture
def week(tmp_path):
    """Five days in which the ledger explains every cent. Cash and values follow from these entries by hand:

    Mon  opening: 10,000 CNY, 1,000 USD at 7.0, 100 A at 10, fund 500. Net 18,500, all of it paid in.
    Tue  rate 7.1. Buy 200 B at 5, fee 1. A closes 11, B 5.2.                    cash 8,999
    Wed  sell 50 A at 12, fee 2 (cash 9,597); B splits 1:2; Tuesday night in New York 10 US at 50 USD, fee 1 (499 USD left).
         A closes 12.5, B 2.7, US 52.
    Thu  rate 7.2. Sell the other 50 A at 12, fee 1; B pays 30; a fee of 5; 1,000 come in; the fund rose to 503 and 200 go
         into it, fee 1 (cash 11,020). B closes 2.6, US 51.
    Fri  100 USD become 715 CNY (the day's rate makes it 720); interest 2 (cash 11,737, 399 USD). Prices stand still.
    """
    def cash(kind, amount, day, **more):
        return {'kind': kind, 'date': day, 'account': 'Example', 'currency': 'CNY', 'amount': str(amount), **more}
    desk = Desk(tmp_path, [
        opening(cash={'CNY': '10000', 'USD': '1000'}, positions=[position(A, '100', '10', '示例甲')], date=MON,
                contributed_cny='18500', fund_cny='500'),
        trade('buy', B, '200', '5', fee='1', date=TUE), trade('buy', US, '10', '50', currency='USD', fee='1', date=TUE),
        trade('sell', A, '50', '12', fee='2', date=WED),
        {'kind': 'split', 'date': WED, 'account': 'Example', 'ticker': B, 'ratio': '2'},
        trade('sell', A, '50', '12', fee='1', date=THU), cash('dividend', 30, THU, ticker=B), cash('fee', 5, THU),
        cash('deposit', 1000, THU), cash('fund_value', 503, THU), cash('fund_buy', 200, THU, fee='1'),
        {'kind': 'fx', 'date': FRI, 'account': 'Example', 'currency': 'USD', 'to_currency': 'CNY', 'amount': '100', 'received_amount': '715'},
        cash('interest', 2, FRI)])
    desk.day(MON, (A, 100, 10, 10), cash=10000, usd=1000, fund=500, paid=18500)
    desk.day(TUE, (A, 100, 11, 10), (B, 200, 5.2, 5.005), cash=8999, usd=1000, rate=7.1, fund=500, paid=18500)
    desk.day(WED, (A, 50, 12.5, 10), (B, 400, 2.7, 2.5025), (US, 10, 52, 50.1), cash=9597, usd=499, rate=7.1, fund=500, paid=18500)
    desk.day(THU, (B, 400, 2.6, 2.5025), (US, 10, 51, 50.1), cash=11020, usd=499, rate=7.2, fund=703, paid=19500)
    desk.day(FRI, (B, 400, 2.6, 2.5025), (US, 10, 51, 50.1), cash=11737, usd=399, rate=7.2, fund=703, paid=19500)
    state = desk.ledger.state()['accounts']['Example']         # the snapshots say what the ledger says
    assert state['cash_balances'] == {'CNY': '11737', 'USD': '399'} and (state['fund_cny'], state['contributed_cny']) == ('703', '19500')
    return desk


@pytest.mark.parametrize('day, total, by_ticker, fund, rest', [
    # A 100 x 1; B 200 x 5.2 - 1001; 1000 USD x 0.1
    (TUE, '239.00', {A: '100.00', B: '39.00'}, '0', ('100.00', '0', '0')),
    # A 50 x 12.5 - 100 x 11 + 598; B 400 x 2.7 - 200 x 5.2, no cost; US (520 - 501) x 7.1
    (WED, '297.90', {A: '123.00', B: '40.00', US: '134.90'}, '0', ('0', '0', '0')),
    # A 599 - 625; B -40 + the dividend of 30; US 510 x 7.2 - 520 x 7.1; fund 703 - 500 - 200; 499 x 0.1; fees 5 + 1
    (THU, '-9.10', {A: '-26.00', B: '-10.00', US: '-20.00'}, '3.00', ('49.90', '-6.00', '0')),
    # 715 - 720 on the exchange, interest 2
    (FRI, '-3.00', {B: '0', US: '0'}, '0', ('-5.00', '2.00', '0')),
])
def test_one_day_by_hand(week, day, total, by_ticker, fund, rest):
    payload = week.ask(start=day, end=day)
    assert (payload['total'], results(payload), payload['fund']['pnl'], other(payload)) == (total, by_ticker, fund, rest)
    assert payload['uncovered'] is None and payload['fund']['estimated'] is False and payload['reason'] is None
    assert not any(entry['estimated'] for entry in payload['rows'])


def test_a_week_by_hand(week):
    payload = week.ask()
    # A 100 + 123 - 26; B 39 + 40 - 10; US 134.9 - 20; the dollars 100 + 49.9 - 5
    assert payload['total'] == '524.80' and results(payload) == {A: '197.00', US: '114.90', B: '69.00'}
    assert other(payload) == ('144.90', '-4.00', '0') and payload['fund'] == {'pnl': '3.00', 'estimated': False}
    assert (payload['from'], payload['to'], payload['covered_from'], payload['includes_fx']) == (MON, FRI, MON, True)
    assert payload['by_market'] == [{'market': 'CN', 'pnl': '266.00'}, {'market': 'US', 'pnl': '114.90'}]
    assert payload['by_account'] == [{'account': 'Example', 'pnl': '380.90'}]
    first, second, third = payload['rows']                       # the best first
    assert first == {'key': f'Example|{A}', 'ticker': A, 'name': '示例01', 'account': 'Example', 'market': 'CN', 'currency': 'CNY',
                     'pnl': '197.00', 'dividend': '0', 'still_held': False, 'estimated': False, 'estimated_reason': None,
                     'estimated_detail': None}
    assert (second['still_held'], second['market'], second['currency']) == (True, 'US', 'USD') and third['dividend'] == '30.00'
    # Sold since, although it was held at the end of this range.
    assert [entry['still_held'] for entry in week.ask(end=TUE)['rows'] if entry['ticker'] == A] == [False]


def test_a_foreign_deposit_at_another_rate_is_a_currency_result(tmp_path):
    # 100 USD come in at 7.0 in the books and 7.2 in the snapshot; then 50 go out at 7.3 and 7.2.
    desk = Desk(tmp_path, [opening(cash={'CNY': '1000'}, date=MON, contributed_cny='1000'),
                           {'kind': 'deposit', 'date': TUE, 'account': 'Example', 'currency': 'USD', 'amount': '100', 'fx_rate': '7'},
                           {'kind': 'withdrawal', 'date': WED, 'account': 'Example', 'currency': 'USD', 'amount': '50', 'fx_rate': '7.3'}])
    desk.day(MON, cash=1000, usd=0, rate=7.0, paid=1000)
    desk.day(TUE, cash=1000, usd=100, rate=7.2, paid=1700)
    desk.day(WED, cash=1000, usd=50, rate=7.2, paid=1335)
    assert other(desk.ask(start=TUE, end=TUE)) == ('20.00', '0', '0')
    assert other(desk.ask(start=WED, end=WED)) == ('5.00', '0', '0')


def test_two_accounts_and_the_money_between_them(tmp_path):
    batch = [opening('甲', cash={'CNY': '1000'}, positions=[position(A, '100', '10', '示例甲')], date=MON, contributed_cny='2000'),
             opening('乙', cash={'CNY': '500'}, positions=[position(A, '10', '10', '示例甲')], date=MON, contributed_cny='600'),
             {'kind': 'transfer', 'date': TUE, 'account': '甲', 'to_account': '乙', 'currency': 'CNY', 'amount': '300'}]
    events = build_ledger(tmp_path, batch).history()
    for day, price, first, second in ((MON, 10, 1000, 500), (TUE, 11, 700, 800)):
        write_snapshot(tmp_path, day, {
            '甲': group(held(A, 100, price), cash=first, cost_basis=2000 - 1000 + first, cash_balances={'CNY': first}, cash_values_cny={'CNY': first}),
            '乙': group(held(A, 10, price), cash=second, cost_basis=600 - 500 + second, cash_balances={'CNY': second}, cash_values_cny={'CNY': second})})
    snapshots = portfolio_days.load_snapshots(tmp_path)
    changes = portfolio_days.quantity_changes(snapshots, events)
    both = figures.contribution(portfolio_days.load_history(tmp_path).rows, snapshots, changes, events, clock=CLOCK)
    adds_up(both)
    assert both['total'] == '110.00' and both['by_account'] == [{'account': '甲', 'pnl': '100.00'}, {'account': '乙', 'pnl': '10.00'}]
    assert [entry['key'] for entry in both['rows']] == [f'甲|{A}', f'乙|{A}'] and other(both) == ('0', '0', '0')
    one = figures.contribution(figures.account_rows(snapshots, '乙'), snapshots, changes, events, account='乙', clock=CLOCK)
    adds_up(one)
    assert one['total'] == '10.00' and [entry['account'] for entry in one['rows']] == ['乙'] and other(one) == ('0', '0', '0')


# -- before the ledger ------------------------------------------------------------------------------

def test_a_new_holding_never_shows_its_total_profit_as_the_days(tmp_path):
    # 100 bought long ago at 4 show up at 10: nothing was made that day. Then the price rises by 1.
    desk = Desk(tmp_path)
    desk.day(MON, cash=2000, paid=2000)
    desk.day(TUE, (A, 100, 10, 4), cash=1000, paid=2000)
    desk.day(WED, (A, 100, 11, 4), cash=1000, paid=2000)
    first = desk.ask(start=TUE, end=TUE)
    assert first['total'] == '0' and results(first) == {A: '0'}
    assert first['rows'][0]['estimated_reason'] == figures.TRADES_ESTIMATED
    second = desk.ask(start=WED, end=WED)
    assert results(second) == {A: '100.00'} and second['rows'][0]['estimated'] is False       # that day is known
    # The first snapshot of an account is a start too, whatever its holdings had gained by then.
    start = desk.ask(end=MON)
    assert start['total'] is None and start['rows'] == [] and start['reason'] == figures.ONE_ROW


def test_a_new_account_brings_its_old_profit_and_no_result(tmp_path):
    desk = Desk(tmp_path)
    desk.day(MON, cash=2000, paid=2000)
    write_snapshot(tmp_path, TUE, {'Example': group(cash=2000, cost_basis=2000), '新': group(held(A, 100, 10, 4), cost_basis=400)})
    desk.rows.append(line(TUE, 3000, 2400))
    payload = desk.ask()
    assert payload['total'] == '0' and payload['rows'] == [] and other(payload) == ('0', '0', '0')
    # From then on it counts like any other. It is missing for a day, and what it made meanwhile is nobody's result.
    write_snapshot(tmp_path, WED, {'Example': group(cash=2000, cost_basis=2000), '新': group(held(A, 100, 11, 4), cost_basis=400)})
    write_snapshot(tmp_path, THU, {'Example': group(cash=2000, cost_basis=2000)})
    write_snapshot(tmp_path, FRI, {'Example': group(cash=2000, cost_basis=2000), '新': group(held(A, 100, 15, 4), cost_basis=400)})
    desk.rows += [line(WED, 3100, 2400), line(THU, 2000, 2000), line(FRI, 3500, 2400)]
    payload = desk.ask()
    assert payload['total'] == '100.00' and results(payload) == {A: '100.00'} and other(payload) == ('0', '0', '0')
    assert desk.ask(account='新')['total'] == '500.00'


def test_a_full_exit_without_the_ledger_is_valued_at_the_price_before(tmp_path):
    # Sold for 1,150 in truth. Only the price before, 11, is known: the row stays at what it had made, 50 are left over.
    desk = Desk(tmp_path)
    desk.day(MON, (A, 100, 10, 10), cash=1000, paid=2000)
    desk.day(TUE, (A, 100, 11, 10), cash=1000, paid=2000)
    desk.day(WED, cash=2150, paid=2000)
    exit_day = desk.ask(start=WED, end=WED)
    assert results(exit_day) == {A: '0'} and other(exit_day) == ('0', '0', '50.00')
    whole = desk.ask()
    assert results(whole) == {A: '100.00'} and whole['total'] == '150.00' and whole['rows'][0]['still_held'] is False
    assert whole['rows'][0]['estimated'] is True


def test_a_split_before_the_ledger_costs_nothing(tmp_path):
    desk = Desk(tmp_path)
    desk.day(MON, (A, 100, 20, 16), cash=0, paid=2000)
    desk.day(TUE, (A, 200, 10.2, 8), cash=0, paid=2000)
    payload = desk.ask()
    assert results(payload) == {A: '40.00'} and payload['total'] == '40.00'
    assert payload['rows'][0]['estimated_reason'] == portfolio_days.SPLIT_GUESS


@pytest.mark.parametrize('stale', ['the day before', 'the day after'])
def test_a_split_next_to_a_stale_price_costs_nothing_either(tmp_path, stale):
    """Two for one on Wednesday, with Wednesday's snapshot still at Tuesday's price, or Tuesday's already at Wednesday's."""
    desk = Desk(tmp_path)
    tuesday, wednesday = (20, 20) if stale == 'the day before' else (10.1, 10.2)
    for day, shares, price, cost in ((MON, 100, 20, 16), (TUE, 100, tuesday, 16), (WED, 200, wednesday, 8), (THU, 200, 10.2, 8)):
        desk.day(day, (A, shares, price, cost), cash=0, paid=2000)
    payload = desk.ask()
    assert results(payload) == {A: '40.00'} and payload['total'] == '40.00' and other(payload) == ('0', '0', '0')
    assert payload['rows'][0]['estimated_reason'] == portfolio_days.SPLIT_GUESS
    lasting = tmp_path / 'lasting'                 # a price that stays where it was is no split
    lasting.mkdir()
    desk = Desk(lasting)
    for day, shares, cost in ((MON, 100, 16), (TUE, 100, 16), (WED, 200, 8), (THU, 200, 8)):
        desk.day(day, (A, shares, 20, cost), cash=0, paid=2000)
    assert desk.ask()['rows'][0]['estimated_reason'] == portfolio_days.SPLIT_UNCLEAR


def test_a_jump_of_the_fund_before_the_ledger_is_money_and_a_small_move_a_result(tmp_path):
    desk = Desk(tmp_path)
    desk.day(MON, cash=2000, fund=1000, paid=3000)
    desk.day(TUE, cash=2000, fund=1030, paid=3000)           # +3%: a result
    desk.day(WED, cash=1500, fund=1530.9, paid=3000)         # +48.6%: 500 went in, and 0.90 cannot be told from it
    desk.day(THU, cash=3030, fund=0, paid=3000)              # sold
    assert desk.ask(start=TUE, end=TUE)['fund'] == {'pnl': '30.00', 'estimated': False}
    jump = desk.ask(start=WED, end=WED)
    assert jump['fund'] == {'pnl': '0', 'estimated': True} and other(jump) == ('0', '0', '0.90')
    assert desk.ask()['fund'] == {'pnl': '30.00', 'estimated': True}


def test_with_a_ledger_a_large_move_of_the_fund_is_its_result(tmp_path):
    desk = Desk(tmp_path, [opening(cash={'CNY': '2000'}, date=MON, contributed_cny='3000', fund_cny='1000'),
                           {'kind': 'fund_value', 'date': TUE, 'account': 'Example', 'currency': 'CNY', 'amount': '900'},
                           {'kind': 'fund_sell', 'date': TUE, 'account': 'Example', 'currency': 'CNY', 'amount': '400', 'fee': '2'}])
    desk.day(MON, cash=2000, fund=1000, paid=3000)
    desk.day(TUE, cash=2398, fund=500, paid=3000)
    payload = desk.ask()
    assert payload['fund'] == {'pnl': '-100.00', 'estimated': False} and other(payload) == ('0', '-2.00', '0')


# -- what the records do not say ---------------------------------------------------------------------

def test_the_time_before_the_first_snapshot_is_its_own_part(tmp_path):
    desk = Desk(tmp_path)
    desk.rows += [line('2026-11-12', 1000, 1000), line('2026-11-13', 1100, 1000)]
    desk.day(MON, (A, 100, 10, 10), cash=600, paid=1500)     # 1600 - 1500: another 0 since Friday, 100 in all
    desk.day(TUE, (A, 100, 11, 10), cash=600, paid=1500)
    payload = desk.ask()
    assert payload['total'] == '200.00' and results(payload) == {A: '100.00'}
    assert payload['uncovered'] == {'amount': '100.00', 'until': MON, 'reason': figures.NO_HOLDINGS_BEFORE} and payload['covered_from'] == MON
    assert other(payload) == ('0', '0', '0')
    assert desk.ask(start=TUE)['uncovered'] is None
    before = desk.ask(end='2026-11-13')
    assert before['rows'] == [] and before['uncovered']['amount'] == before['total'] == '100.00' and before['reason'] == figures.NO_HOLDINGS


def test_a_period_that_begins_on_a_day_without_a_snapshot_says_that(tmp_path):
    # There were holdings before: only Tuesday's snapshot is missing.
    desk = Desk(tmp_path)
    desk.day(MON, (A, 100, 10, 10), cash=0, paid=1000)
    desk.rows.append(line(TUE, 1050, 1000))
    desk.day(WED, (A, 100, 11, 10), cash=0, paid=1000)
    desk.day(THU, (A, 100, 12, 10), cash=0, paid=1000)
    payload = desk.ask(start=WED)
    assert payload['uncovered'] == {'amount': '50.00', 'until': WED, 'reason': figures.NO_SNAPSHOT_THEN.format(day=TUE)}
    assert results(payload) == {A: '100.00'} and desk.ask()['uncovered'] is None


def test_a_first_snapshot_without_its_row_still_ends_the_time_before(tmp_path):
    # An interrupted run leaves a snapshot without its row: Monday's 1,040 say what was made until then.
    desk = Desk(tmp_path)
    desk.rows.append(line('2026-11-13', 1000, 1000))
    desk.day(MON, (A, 100, 10.4, 10), cash=0, paid=1000)
    desk.rows.pop()
    desk.day(TUE, (A, 100, 11, 10), cash=0, paid=1000)
    payload = desk.ask()
    assert payload['uncovered']['amount'] == '40.00' and results(payload) == {A: '60.00'} and other(payload) == ('0', '0', '0')


def test_the_result_after_the_last_snapshot_is_left_over(tmp_path):
    desk = Desk(tmp_path)
    desk.day(MON, (A, 100, 10, 10), cash=0, paid=1000)
    desk.day(TUE, (A, 100, 11, 10), cash=0, paid=1000)
    desk.rows.append(line(WED, 1130, 1000))
    payload = desk.ask()
    assert results(payload) == {A: '100.00'} and payload['uncovered'] is None and other(payload) == ('0', '0', '30.00')


def test_a_price_carried_at_either_end_makes_the_row_an_estimate(tmp_path):
    desk = Desk(tmp_path)
    for day, price, more in ((MON, 10, {}), (TUE, 10, {'estimated_reason': '示例：停牌'}), (WED, 12, {})):
        write_snapshot(tmp_path, day, {'Example': group(held(A, 100, price, 10, **more), cost_basis=1000)})
        desk.rows.append(line(day, 100 * price, 1000))
    last, first = desk.ask(start=TUE, end=TUE)['rows'][0], desk.ask(start=WED, end=WED)['rows'][0]
    assert last['estimated_reason'] == first['estimated_reason'] == '区间起止日的价格未经核实'
    assert last['estimated_detail'] == figures.END_ESTIMATED.format(reason='示例：停牌')
    assert first['estimated_detail'] == figures.START_ESTIMATED.format(reason='示例：停牌')
    assert desk.ask()['rows'][0]['estimated'] is False                     # what lies in between cancels out


def test_rows_with_one_cause_have_one_text_and_keep_the_quote_times_apart(tmp_path):
    """The engine marks every holding with the time of its own quote: the page groups by the cause."""
    seen, older = '行情时间 {}（北京时间）', '沿用快照 {}（北京时间）'
    desk = Desk(tmp_path)
    last = {A: seen.format('12-08 14:58'), B: seen.format('12-08 14:57') + '；汇率 USD/CNY：行情过时；按上一日记入',
            US: older.format('12-07 05:00'), 'SHA:T60009': f'{TUE} 没有新的成交价（可能停牌或数据源未更新），按 {MON} 的收盘价记入'}
    for day, notes in ((MON, {A: seen.format('12-07 14:56')}), (TUE, last)):
        listed = [held(ticker, 100, 10, 10, **({'estimated_reason': notes[ticker]} if ticker in notes else {})) for ticker in last]
        write_snapshot(tmp_path, day, {'Example': group(*listed, cost_basis=1000)})
        desk.rows.append(line(day, round(sum(entry['market_value_cny'] for entry in listed), 2), 1000))
    rows = {entry['ticker']: entry for entry in desk.ask()['rows']}
    at_quote, carried, rate = figures.ENDS_ESTIMATED['seen'], figures.ENDS_ESTIMATED['carried'], figures.ENDS_ESTIMATED['rate']
    assert {ticker: entry['estimated_reason'] for ticker, entry in rows.items()} == {
        A: at_quote, B: f'{at_quote}；{rate}', US: carried, 'SHA:T60009': carried}
    assert not any(character.isdigit() for entry in rows.values() for character in entry['estimated_reason'])
    assert not any('；' in cause for cause in figures.CAUSES)
    # Both ends and everything the source said stay in the detail, once each.
    assert rows[A]['estimated_detail'] == '；'.join((figures.START_ESTIMATED.format(reason=seen.format('12-07 14:56')),
                                                    figures.END_ESTIMATED.format(reason=last[A])))
    assert rows[B]['estimated_detail'] == figures.END_ESTIMATED.format(reason=last[B])


def test_a_change_the_ledger_does_not_know_is_marked_and_left_over(tmp_path):
    # 50 shares appear that nobody booked: they are not a profit of the holding, the 500 cannot be explained.
    desk = Desk(tmp_path, [opening(cash={'CNY': '1000'}, positions=[position(A, '100', '10', '示例甲')], date=MON, contributed_cny='2000')])
    desk.day(MON, (A, 100, 10, 10), cash=1000, paid=2000)
    desk.day(TUE, (A, 150, 10, 10), cash=1000, paid=2000)
    payload = desk.ask()
    assert results(payload) == {A: '0'} and other(payload) == ('0', '0', '500.00')
    assert payload['rows'][0]['estimated_reason'] == figures.UNMATCHED and '50' in payload['rows'][0]['estimated_detail']


def test_a_price_put_right_later_leaves_an_opposite_pair(tmp_path):
    # Booked at 9 on Tuesday, right was 10, put right on Wednesday: the cash of Tuesday's snapshot is 100 too high.
    desk = Desk(tmp_path, [opening(cash={'CNY': '2000'}, date=MON, contributed_cny='2000')], [trade('buy', A, '100', '9', date=TUE)])
    wrong = next(event for event in desk.ledger.history() if event['kind'] == 'buy')
    book(desk.ledger, [{'kind': 'reverse', 'date': WED, 'target_id': wrong['id']}, trade('buy', A, '100', '10', date=TUE)])
    desk.day(MON, cash=2000, paid=2000)
    desk.day(TUE, (A, 100, 10, 9), cash=1100, paid=2000)
    desk.day(WED, (A, 100, 10.5, 10), cash=1000, paid=2000)
    assert [other(desk.ask(start=day, end=day))[2] for day in (TUE, WED)] == ['100.00', '-100.00']
    payload = desk.ask()
    assert results(payload) == {A: '50.00'} and other(payload) == ('0', '0', '0')


def test_a_dividend_of_something_sold_and_one_of_nothing_held(tmp_path):
    desk = Desk(tmp_path, [
        opening(cash={'CNY': '1000'}, positions=[position(A, '100', '10', '示例甲')], date=MON, contributed_cny='2000'),
        trade('sell', A, '100', '10', date=TUE),
        {'kind': 'dividend', 'date': THU, 'account': 'Example', 'currency': 'CNY', 'amount': '25', 'ticker': A},
        {'kind': 'dividend', 'date': THU, 'account': 'Example', 'currency': 'CNY', 'amount': '4'}])
    desk.day(MON, (A, 100, 10, 10), cash=1000, paid=2000)
    for day, cash in ((TUE, 2000), (WED, 2000), (THU, 2029)):
        desk.day(day, cash=cash, paid=2000)
    payload = desk.ask(start=THU, end=THU)
    assert [(entry['ticker'], entry['name'], entry['pnl'], entry['dividend'], entry['still_held']) for entry in payload['rows']] == [
        (A, '示例01', '25.00', '25.00', False)]
    assert other(payload) == ('0', '4.00', '0')


def test_an_empty_history_has_nothing_to_show():
    payload = figures.contribution([], {}, [], clock=CLOCK)
    assert payload['total'] is None and payload['reason'] == figures.NO_ROWS and payload['rows'] == []
    adds_up(payload)


# -- the demos --------------------------------------------------------------------------------------

@pytest.fixture(scope='module')
def large(tmp_path_factory):
    from create_large_demo import create_large_demo
    directory = tmp_path_factory.mktemp('large') / 'portfolio'
    create_large_demo(directory, today=date(2026, 12, 23))
    snapshots = portfolio_days.load_snapshots(directory)
    events = read_confirmed(directory, timeout=10).history()
    return portfolio_days.load_history(directory).rows, snapshots, portfolio_days.quantity_changes(snapshots, events), events


@pytest.mark.parametrize('key', figures.RANGES)
def test_the_large_demo_leaves_little_unexplained(large, key):
    entries, snapshots, changes, events = large
    payload = figures.contribution(entries, snapshots, changes, events, key=key, clock=CLOCK)
    adds_up(payload)
    whole = sum(abs(D(entry['pnl'])) for entry in payload['rows'])
    assert abs(D(payload['other']['unexplained'])) < whole * D('0.02'), 'under 2% of what the rows moved'
    assert (payload['uncovered'] is not None) == (key in ('ytd', '1y', 'all'))
    for name in figures.account_names(snapshots):
        adds_up(figures.contribution(figures.account_rows(snapshots, name), snapshots, changes, events, key=key, account=name, clock=CLOCK))


def test_every_day_of_the_large_demos_ledger_is_explained_to_the_cent(large):
    entries, snapshots, changes, events = large
    opened = next(event['date'] for event in events if event['kind'] == 'opening')
    corrected = {change.corrected_on for change in changes if change.corrected_on}
    left = {}
    for before, entry in zip(entries, entries[1:]):
        if before.source_date >= opened:
            payload = figures.contribution(entries, snapshots, changes, events, start=entry.source_date, end=entry.source_date, clock=CLOCK)
            adds_up(payload)
            left[entry.source_date] = D(payload['other']['unexplained'])
    # A trade typed at a wrong price, and the day it was put right: the same amount both ways, but for rounding. The rest is rounding:
    # two accounts, each row and each cash balance to the cent.
    pair = {day: amount for day, amount in left.items() if abs(amount) > D('0.05')}
    assert len(left) > 15 and len(pair) == 2 and abs(sum(pair.values())) <= D('0.05') and {max(pair)} == corrected
