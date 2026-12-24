"""Accounting invariants, import identity and transaction safety, using fictional balances."""
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal, localcontext
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from core.ledger import (Ledger, LedgerError, Conflict, csv_events, opening_events, amount, read_confirmed, read_only_connection,
                         replay)
from backend.api import ledger as ledger_api

DAY = '2026-08-03'


def event(kind, **values):
    return {'kind': kind, 'date': DAY, 'account': 'Example', **values}


@pytest.fixture
def ledger(tmp_path):
    return Ledger(tmp_path / 'ledger.sqlite3')


def book(ledger, events):
    return ledger.confirm(ledger.propose(events)['id'])


def opening(ledger):
    return book(ledger, [event('opening', cash_balances={'CNY': '10000', 'USD': '1000'}, contributed_cny='17000')])


def test_preview_is_not_a_financial_write_and_confirmation_is_idempotent(ledger):
    p = ledger.propose([event('opening', cash_balances={'CNY': '100'})])
    assert ledger.state()['accounts'] == {}
    assert ledger.history() == []
    receipt = ledger.confirm(p['id'])
    assert ledger.confirm(p['id']) == receipt
    assert len(ledger.history()) == 1
    assert ledger.state()['revision'] == 1


def test_fractional_shares_fees_weighted_cost_and_sale(ledger):
    opening(ledger)
    book(ledger, [event('buy', ticker='NASDAQ:EXAMPLE', currency='USD', quantity='1.5', price='100', fee='1.5'),
                  event('buy', ticker='NASDAQ:EXAMPLE', currency='USD', quantity='.5', price='110', fee='.5'),
                  event('sell', ticker='NASDAQ:EXAMPLE', currency='USD', quantity='.5', price='120', fee='1')])
    a = ledger.state()['accounts']['Example']
    assert amount(a['cash_balances']['USD']) == amount('852')
    assert amount(a['positions']['NASDAQ:EXAMPLE']['quantity']) == amount('1.5')
    assert amount(a['positions']['NASDAQ:EXAMPLE']['cost_price']) == amount('103.5')
    assert amount(a['realized']['USD']) == amount('7.25')
    assert a['contributed_cny'] == '17000'


def test_fx_transfer_dividend_and_external_flows(ledger):
    opening(ledger)
    book(ledger, [event('opening', account='Other'),
                  event('deposit', currency='USD', amount='10', fx_rate='7.2'),
                  event('dividend', currency='USD', amount='5'),
                  event('transfer', currency='USD', amount='100', to_account='Other', fx_rate='7.2'),
                  event('fx', account='Other', currency='USD', amount='10', to_currency='HKD', received_amount='77'),
                  event('withdrawal', account='Other', currency='HKD', amount='7', fx_rate='.9')])
    a = ledger.state()['accounts']
    assert amount(a['Example']['contributed_cny']) == amount('16352')
    assert amount(a['Other']['contributed_cny']) == amount('713.7')
    assert amount(a['Other']['cash_balances']['HKD']) == 70
    assert sum(amount(x['contributed_cny']) for x in a.values()) == amount('17065.7')


def test_split_preserves_basis_and_reversal_preserves_history(ledger):
    opening(ledger)
    bought = book(ledger, [event('buy', ticker='NASDAQ:EXAMPLE', currency='USD', quantity='2', price='100')])
    book(ledger, [event('split', ticker='NASDAQ:EXAMPLE', ratio='2')])
    p = ledger.state()['accounts']['Example']['positions']['NASDAQ:EXAMPLE']
    assert amount(p['quantity']) == 4 and amount(p['cost_price']) == 50
    split_id = ledger.history()[-1]['id']
    book(ledger, [{'kind': 'reverse', 'date': DAY, 'target_id': split_id}])
    assert amount(ledger.state()['accounts']['Example']['positions']['NASDAQ:EXAMPLE']['quantity']) == 2
    assert len(ledger.history()) == 4
    assert bought['applied'] == 1
    with pytest.raises(LedgerError):
        ledger.propose([{'kind': 'reverse', 'date': DAY, 'target_id': split_id}])


def test_invalid_reversal_cannot_orphan_later_sale(ledger):
    opening(ledger)
    book(ledger, [event('buy', ticker='NASDAQ:EXAMPLE', currency='USD', quantity='2', price='100')])
    buy_id = ledger.history()[-1]['id']
    book(ledger, [event('sell', ticker='NASDAQ:EXAMPLE', currency='USD', quantity='1', price='110')])
    before = ledger.state()
    with pytest.raises(LedgerError, match='sell'):
        ledger.propose([{'kind': 'reverse', 'date': DAY, 'target_id': buy_id}])
    assert ledger.state() == before


def test_backdated_event_replays_and_historical_state_excludes_later_reversal(ledger):
    opening(ledger)
    book(ledger, [event('deposit', date='2026-08-05', currency='CNY', amount='20')])
    target = ledger.history()[-1]['id']
    book(ledger, [event('deposit', date='2026-08-04', currency='CNY', amount='10')])
    book(ledger, [{'kind': 'reverse', 'date': '2026-08-06', 'target_id': target}])
    assert amount(ledger.state('2026-08-05')['accounts']['Example']['cash_balances']['CNY']) == 10030
    assert amount(ledger.state()['accounts']['Example']['cash_balances']['CNY']) == 10010
    with pytest.raises(LedgerError, match='follow'):
        ledger.propose([{'kind': 'reverse', 'date': '2026-08-01', 'target_id': ledger.history()[0]['id']}])


def test_historical_state_after_buy_reversal_and_backdated_buy(tmp_path, monkeypatch, ledger):
    # A buy entered on the wrong day is reversed and re-entered on the earlier, correct day.
    book(ledger, [event('opening', date='2026-08-01', cash_balances={'CNY': '1000'}, contributed_cny='1000')])
    buy = {'ticker': 'SHA:600000', 'currency': 'CNY', 'quantity': '100', 'price': '8'}
    book(ledger, [event('buy', date='2026-08-05', **buy)])
    mistaken = ledger.history()[-1]['id']
    book(ledger, [{'kind': 'reverse', 'date': '2026-08-10', 'target_id': mistaken}])
    book(ledger, [event('buy', date='2026-08-04', **buy)])

    def position(day=None):
        account = ledger.state(day)['accounts']['Example']
        held = account['positions'].get('SHA:600000')
        return amount(account['cash_balances']['CNY']), amount(held['quantity']) if held else 0

    assert position() == (200, 100)
    assert position('2026-08-03') == (1000, 0)
    assert position('2026-08-04') == (200, 100)
    # Between the mistaken buy and its reversal the two buys cannot both be paid for.
    # These dates used to raise "Insufficient native cash"; they show the corrected ledger.
    for day in ('2026-08-05', '2026-08-07', '2026-08-09'):
        assert position(day) == (200, 100)
    assert position('2026-08-10') == (200, 100)
    assert ledger.state('2026-08-05')['revision'] == 4

    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    monkeypatch.syspath_prepend(str(root / 'engine/scripts' if (root / 'engine').exists() else root / 'scripts'))
    from ledger_bridge import ledger_holdings
    # The snapshot engine reads holdings for a date through this bridge.
    group = ledger_holdings(tmp_path, '2026-08-05')['groups']['Example']
    assert group['cash'] == 200
    assert [(p['ticker'], p['quantity'], p['cost_price']) for p in group['positions']] == [('SHA:600000', 100, 8)]


# ── A past date when only some accounts have an impossible dated history ──

BUY = {'ticker': 'SHA:600000', 'currency': 'CNY', 'quantity': '100', 'price': '8'}


def open_account(ledger, account, cash='1000'):
    book(ledger, [event('opening', account=account, date='2026-08-01', cash_balances={'CNY': cash},
                        contributed_cny=cash)])


def corrected_buy(ledger, account, reversal):
    """A buy entered on Aug 5 by mistake, reversed on ``reversal`` and re-entered on Aug 4."""
    open_account(ledger, account)
    book(ledger, [event('buy', account=account, date='2026-08-05', **BUY)])
    book(ledger, [{'kind': 'reverse', 'date': reversal, 'target_id': ledger.history()[-1]['id']}])
    book(ledger, [event('buy', account=account, date='2026-08-04', **BUY)])


def reversed_deposit(ledger, account):
    """A deposit on Aug 5 reversed on Aug 10: the account holds it from Aug 5 to Aug 9."""
    open_account(ledger, account)
    book(ledger, [event('deposit', account=account, date='2026-08-05', currency='CNY', amount='20')])
    book(ledger, [{'kind': 'reverse', 'date': '2026-08-10', 'target_id': ledger.history()[-1]['id']}])


def cash(state, account):
    return amount(state['accounts'][account]['cash_balances']['CNY'])


def test_one_accounts_correction_leaves_another_account_as_dated(ledger):
    reversed_deposit(ledger, 'B')
    corrected_buy(ledger, 'A', reversal='2026-08-06')
    state = ledger.state('2026-08-05')
    # B's own dated replay is possible, so its Aug 10 reversal is not applied yet.
    assert cash(state, 'B') == 1020
    # A cannot pay for both buys on Aug 5; A alone shows the corrected ledger.
    assert cash(state, 'A') == 200
    assert amount(state['accounts']['A']['positions']['SHA:600000']['quantity']) == 100
    assert state['as_of_corrected_accounts'] == ['A']
    assert list(state['accounts']) == ['B', 'A']
    assert cash(ledger.state('2026-08-06'), 'B') == 1020
    assert 'as_of_corrected_accounts' not in ledger.state('2026-08-06')


def test_single_account_correction_is_reported_only_on_the_dates_it_is_used(ledger):
    corrected_buy(ledger, 'Example', reversal='2026-08-10')
    for day in ('2026-08-05', '2026-08-07', '2026-08-09'):
        state = ledger.state(day)
        assert (cash(state, 'Example'), state['as_of_corrected_accounts']) == (200, ['Example'])
    for day in ('2026-08-03', '2026-08-04', '2026-08-10', None):
        assert 'as_of_corrected_accounts' not in ledger.state(day)


def test_unaffected_account_history_does_not_depend_on_other_accounts(tmp_path):
    alone = Ledger(tmp_path / 'alone.sqlite3')
    reversed_deposit(alone, 'B')
    shared = Ledger(tmp_path / 'shared.sqlite3')
    reversed_deposit(shared, 'B')
    corrected_buy(shared, 'A', reversal='2026-08-07')
    corrected_buy(shared, 'C', reversal='2026-08-10')
    seen = []
    for day in ('2026-08-05', '2026-08-08', '2026-08-10'):
        state = shared.state(day)
        assert state['accounts']['B'] == alone.state(day)['accounts']['B'], day
        assert 'B' not in state.get('as_of_corrected_accounts', []), day
        seen.append((cash(state, 'B'), state.get('as_of_corrected_accounts')))
    assert seen == [(1020, ['A', 'C']), (1020, ['C']), (1000, None)]


def test_transfer_ties_accounts_only_when_a_later_reversal_removes_it(ledger):
    corrected_buy(ledger, 'A', reversal='2026-08-10')
    open_account(ledger, 'Kept', cash='100')
    book(ledger, [event('transfer', account='Kept', date='2026-08-02', to_account='A', currency='CNY', amount='50')])
    open_account(ledger, 'Undone', cash='100')
    book(ledger, [event('transfer', account='Undone', date='2026-08-03', to_account='A', currency='CNY', amount='30')])
    book(ledger, [{'kind': 'reverse', 'date': '2026-08-10', 'target_id': ledger.history()[-1]['id']}])
    state = ledger.state('2026-08-05')
    # The kept transfer is in both views, so "Kept" stays as dated. The undone
    # transfer leaves both of its accounts in the corrected view, never only one.
    assert (cash(state, 'A'), cash(state, 'Kept'), cash(state, 'Undone')) == (250, 50, 100)
    assert state['as_of_corrected_accounts'] == ['A', 'Undone']
    assert sum(cash(state, name) for name in state['accounts']) == 1200 - 800
    plain = ledger.state('2026-08-03')
    assert (cash(plain, 'A'), cash(plain, 'Kept'), cash(plain, 'Undone')) == (1080, 50, 70)


def test_stale_preview_rejected(ledger):
    opening(ledger)
    p = ledger.propose([event('deposit', currency='CNY', amount='10')])
    book(ledger, [event('deposit', currency='CNY', amount='20')])
    with pytest.raises(Conflict):
        ledger.confirm(p['id'])
    assert len(ledger.history()) == 2


def test_concurrent_confirmations_have_one_receipt(ledger):
    p = ledger.propose([event('opening')])
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: ledger.confirm(p['id']), range(8)))
    assert all(r == results[0] for r in results)
    assert len(ledger.history()) == 1


def test_duplicate_import_and_changed_external_identity(ledger):
    opening(ledger)
    row = event('deposit', currency='CNY', amount='10', source='broker-a', external_id='ref-001')
    book(ledger, [row, row])
    p = ledger.propose([row])
    assert p['duplicates'] == 1 and not p['events']
    revision = ledger.state()['revision']
    book(ledger, [row])
    assert ledger.state()['revision'] == revision
    with pytest.raises(Conflict):
        ledger.propose([{**row, 'amount': '11'}])


@pytest.mark.parametrize('patch', [
    {'amount': 'NaN'}, {'amount': 'Infinity'}, {'amount': True}, {'amount': '-1'},
    {'currency': 'EUR'}, {'currency': []}, {'date': '../secrets'}, {'date': '2026-02-30'},
    {'allow_margin': 'false'}, {'id': 'spoof'}, {'_sequence': -1},
])
def test_invalid_inputs_do_not_change_balance(ledger, patch):
    opening(ledger)
    with pytest.raises(LedgerError):
        ledger.propose([event('deposit', currency='CNY', amount='10') | patch])
    assert len(ledger.history()) == 1


def test_missing_fx_and_oversell_fail_whole_batch(ledger):
    opening(ledger)
    for row in [event('deposit', currency='USD', amount='10'),
                event('sell', ticker='NASDAQ:EXAMPLE', currency='USD', quantity='1', price='10'),
                event('buy', ticker='NASDAQ:EXAMPLE', currency='CNY', quantity='1', price='10'),
                event('buy', ticker='NASDAQ:EXAMPLE', currency='USD', quantity='100', price='100')]:
        with pytest.raises(LedgerError):
            ledger.propose([event('deposit', currency='CNY', amount='1'), row])
    assert len(ledger.history()) == 1


def test_explicit_margin_shows_warning(ledger):
    opening(ledger)
    p = ledger.propose([event('buy', ticker='NASDAQ:EXAMPLE', currency='USD', quantity='20', price='100', allow_margin=True)])
    assert p['warnings'] and '-1000' in p['warnings'][0]


def test_csv_template_bom_and_strict_columns():
    rows = csv_events('\ufeffexternal_id,date,kind,account,currency,amount\n001,2026-08-03,deposit,Example,CNY,10\n', 'broker')
    assert rows[0]['external_id'] == '001'
    for content in ['date,kind,account\n', 'external_id,date,kind,account\n,2026-08-03,buy,Example\n',
                    'external_id,date,kind,account\nx,2026-08-03,buy,Example,extra\n']:
        with pytest.raises(LedgerError):
            csv_events(content, 'broker')


def test_opening_migration_is_explicit_and_preserves_legacy(tmp_path, ledger):
    directory = tmp_path / 'holdings'; directory.mkdir()
    path = directory / f'{DAY}.json'
    original = json.dumps({'groups': {'Example': {'cash': 1, 'cash_balances': {'CNY': 1, 'USD': 2}, 'cost_basis': 15,
                                               'positions': [{'ticker': 'NASDAQ:EXAMPLE', 'quantity': .5, 'cost_price': 2}]}}})
    path.write_text(original)
    rows = opening_events(tmp_path, '2026-08-04')
    ledger.propose(rows)
    assert ledger.state()['accounts'] == {}
    assert path.read_text() == original
    assert rows[0]['cash_balances']['USD'] == 2


def test_backup_restores_all_confirmed_and_pending_data(tmp_path, ledger):
    opening(ledger)
    pending = ledger.propose([event('fee', currency='USD', amount='1')])
    restored_path = tmp_path / 'restored.sqlite3'
    restored_path.write_bytes(ledger.backup())
    restored = Ledger(restored_path)
    assert restored.state() == ledger.state()
    assert restored.proposals()[0]['id'] == pending['id']
    with sqlite3.connect(restored_path) as db:
        assert db.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('PORTFOLIO_DIR', str(tmp_path))
    app = FastAPI(); app.include_router(ledger_api.router, prefix='/api/ledger')
    return TestClient(app)


def test_http_preview_confirm_conflict_export_and_research(client):
    p = client.post('/api/ledger/proposals', json={'events': [event('opening')]}).json()
    assert client.get('/api/ledger').json()['revision'] == 0
    assert client.post(f"/api/ledger/proposals/{p['id']}/confirm").status_code == 200
    assert client.post('/api/ledger/proposals', json={'events': [event('deposit', currency='EUR', amount=1)]}).status_code == 422
    assert client.get('/api/ledger/template.csv').text.startswith('external_id,')
    assert client.get('/api/ledger/export.json').json()['format'] == 'portfolio-ledger-v1'
    assert client.get('/api/ledger/backup.sqlite3').content.startswith(b'SQLite format 3')
    journal = {'ticker': 'NASDAQ:EXAMPLE', 'thesis': 'Fictional thesis', 'invalidation': 'Fictional condition', 'review_on': DAY}
    assert client.post('/api/ledger/journal', json=journal).status_code == 200
    assert client.get('/api/ledger/journal').json()['entries'][0]['thesis'] == journal['thesis']


def test_snapshot_bridge_prefers_confirmed_ledger(tmp_path, monkeypatch, ledger):
    import sys
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    scripts = root / 'engine/scripts' if (root / 'engine').exists() else root / 'scripts'
    monkeypatch.syspath_prepend(str(scripts))
    from ledger_bridge import ledger_holdings, guard_legacy_write
    assert ledger_holdings(tmp_path, DAY) is None
    opening(ledger)
    assert ledger_holdings(tmp_path, DAY)['groups']['Example']['cash_balances']['USD'] == 1000
    with pytest.raises(ValueError, match='Ledger is active'):
        guard_legacy_write(tmp_path)
    assert ledger_holdings(tmp_path, '2026-08-01') is None


def test_image_recognition_never_mutates_financial_balances():
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, Mock
    from backend.services.agent_service import AgentService
    service = AgentService()
    service._build_context = AsyncMock(return_value=None)
    service.llm_provider = SimpleNamespace(chat=AsyncMock(return_value=SimpleNamespace(content='Fictional recognition')))
    service.llm_extractor = SimpleNamespace(extract=AsyncMock(return_value={
        'positions': [{'symbol': 'EXAMPLE', 'name': 'Example', 'quantity': 1, 'cost_price': 10}], 'cash': 100}))
    service.agent = SimpleNamespace(conversation=SimpleNamespace(add_message=Mock()))
    service.portfolio_provider = SimpleNamespace(set_cash=Mock(), add_position=Mock())
    result = asyncio.run(service.chat_with_images('Read this fictional position', []))
    service.portfolio_provider.set_cash.assert_not_called()
    service.portfolio_provider.add_position.assert_not_called()
    assert result['imported_positions'] == 0 and result['cash_updated'] is False
    assert len(result['proposed_positions']) == 1


def test_dashboard_agent_registers_proposal_only():
    from backend.services.agent_service import AgentService
    service = AgentService()
    service._init_agent()
    names = set(service.agent.tool_executor.tools)
    assert 'propose_ledger_events' in names
    assert not {'update_holdings', 'run_portfolio_pipeline'} & names


def test_fund_flows_and_valuation_do_not_change_contributions(ledger):
    opening(ledger)
    book(ledger, [event('fund_buy', amount='1000', fee='2'), event('fund_value', amount='1100'),
                  event('fund_sell', amount='500', fee='1')])
    account = ledger.state()['accounts']['Example']
    assert amount(account['cash_balances']['CNY']) == 9497
    assert account['fund_cny'] == '600'
    assert account['contributed_cny'] == '17000'
    with pytest.raises(LedgerError):
        ledger.propose([event('fund_sell', amount='601')])
    with pytest.raises(LedgerError):
        ledger.propose([event('fund_value', amount='-1')])


def test_interest_credits_cash_without_changing_contributions(ledger):
    opening(ledger)
    row = event('interest', currency='CNY', amount='12.34', source='broker:Example', external_id='h:repo:1')
    p = ledger.propose([row])
    assert p['events'][0]['amount'] == '12.34'
    ledger.confirm(p['id'])
    account = ledger.state()['accounts']['Example']
    assert amount(account['cash_balances']['CNY']) == amount('10012.34')
    assert account['contributed_cny'] == '17000'
    assert ledger.propose([row])['duplicates'] == 1
    for bad in ({'amount': '0'}, {'amount': '-1'}, {'currency': 'EUR'}, {'amount': None}):
        with pytest.raises(LedgerError):
            ledger.propose([event('interest', currency='CNY', amount='1') | bad])
    interest_id = ledger.history()[-1]['id']
    book(ledger, [{'kind': 'reverse', 'date': DAY, 'target_id': interest_id}])
    assert amount(ledger.state()['accounts']['Example']['cash_balances']['CNY']) == 10000


def test_pathological_precision_and_normalized_duplicate(ledger):
    with pytest.raises(LedgerError):
        amount('1e-99999999')
    opening(ledger)
    row = event('deposit', currency='CNY', amount='1', external_id='test')
    book(ledger, [row])
    assert ledger.propose([{**row, 'amount': '1.00'}])['duplicates'] == 1


def test_the_sales_collected_by_a_replay_sum_to_the_realised_result(ledger):
    """Partial sales, a split, a sale put right, a purchase booked late: every sale that counts is there once, with the
    average cost it was measured against, and together they are the account's own figure to the last digit."""
    def trade(kind, day, quantity, price, fee='5', ticker='SHA:T60001', currency='CNY'):
        return event(kind, date=day, ticker=ticker, currency=currency, quantity=quantity, price=price, fee=fee)
    book(ledger, [event('opening', cash_balances={'CNY': '100000', 'USD': '1000'}, contributed_cny='100000',
                        positions=[{'ticker': 'SHA:T60001', 'quantity': '300', 'cost_price': '9.87'}])])
    book(ledger, [trade('buy', '2026-11-03', '700', '10.13', '5.01'), trade('sell', '2026-11-04', '130', '11.07'),
                  trade('buy', '2026-11-05', '70', '10.91'), trade('sell', '2026-11-06', '333', '9.99')])
    wrong = ledger.history()[-1]
    book(ledger, [event('split', ticker='SHA:T60001', ratio='1.3', date='2026-11-09'), trade('sell', '2026-11-10', '101', '8.01')])
    book(ledger, [trade('buy', '2026-11-03', '3', '100', '1', 'NASDAQ:TESTCO', 'USD'),
                  trade('sell', '2026-11-04', '2', '110', '1', 'NASDAQ:TESTCO', 'USD')])
    book(ledger, [{'kind': 'reverse', 'date': '2026-11-12', 'target_id': wrong['id']}])
    book(ledger, [trade('buy', '2026-11-02', '11', '10.5')])                # booked last, dated before the others
    events = ledger.history()
    collected = []
    assert replay(events, sales=collected) == replay(events)
    account = ledger.state()['accounts']['Example']
    assert wrong['id'] not in [sale['event_id'] for sale in collected] and len(collected) == 3
    with localcontext() as context:
        context.prec = 100
        for unit in ('CNY', 'USD'):
            assert sum(sale['realized'] for sale in collected if sale['currency'] == unit) == Decimal(account['realized'][unit])
    dollar, = [sale for sale in collected if sale['currency'] == 'USD']
    assert dollar['cost_price'].quantize(Decimal('0.0001')) == Decimal('100.3333') and dollar['quantity'] == 2


# ── 更正 made after midnight: the day before holds the wrong entry, its replacement and no reversal yet ──


@pytest.mark.parametrize('right', [
    {'kind': 'buy', **BUY, 'price': '9'}, {'kind': 'buy', **BUY, 'quantity': '200'},
    {'kind': 'buy', **BUY, 'ticker': 'SHA:600001'}, {'kind': 'sell', **BUY, 'quantity': '100'}])
def test_a_correction_made_after_midnight_counts_once_on_the_day_before(ledger, right):
    """One proposal past midnight: the reversal, dated the new day, and the corrected entry on the original's day."""
    book(ledger, [event('opening', account='Held', date='2026-08-01', positions=[
        {'ticker': 'SHA:600000', 'quantity': '100', 'cost_price': '7'}])])
    account = {'account': 'Held', 'allow_margin': True}
    book(ledger, [event(**{'kind': 'buy', **BUY, **account, 'date': '2026-08-05'})])
    book(ledger, [{'kind': 'reverse', 'date': '2026-08-06', 'target_id': ledger.history()[-1]['id']},
                  event(**{**right, **account, 'date': '2026-08-05'})])
    now = ledger.state()
    # The evening's snapshot and report are made for Aug 5: they must hold what the corrected ledger holds.
    then = ledger.state('2026-08-05')
    assert then['accounts'] == now['accounts']
    assert then['as_of_corrected_accounts'] == ['Held']
    assert 'as_of_corrected_accounts' not in ledger.state('2026-08-06')


def test_a_plain_reversal_the_day_after_still_leaves_the_day_before_as_it_was(ledger):
    reversed_deposit(ledger, 'B')
    # Something else is booked later: it is no replacement of the deposit, whose dated view stays.
    book(ledger, [event('deposit', account='B', date='2026-08-11', currency='CNY', amount='7')])
    book(ledger, [event('fee', account='B', date='2026-08-04', currency='CNY', amount='3')])
    assert cash(ledger.state('2026-08-05'), 'B') == 1000 + 20 - 3
    assert 'as_of_corrected_accounts' not in ledger.state('2026-08-05')


# ── A correction stands where the entry it replaces stood ──

def a_day_of_trades(ledger, *trades, cash='100000', held=None):
    """Account Day opens on Aug 1 and makes ``(kind, quantity, price)`` on Aug 5, in this order; the events' ids."""
    book(ledger, [event('opening', account='Day', date='2026-08-01', cash_balances={'CNY': cash}, positions=[
        {'ticker': 'SHA:600000', 'quantity': str(held[0]), 'cost_price': str(held[1])}] if held else [])])
    for kind, quantity, price in trades:
        book(ledger, [on_the_day(kind, quantity, price)])
    return [entry['id'] for entry in ledger.history()[-len(trades):]]


def on_the_day(kind, quantity, price):
    return event(kind, account='Day', date='2026-08-05', ticker='SHA:600000', currency='CNY', quantity=str(quantity), price=str(price))


def correct(ledger, target, right, day='2026-08-09'):
    book(ledger, [{'kind': 'reverse', 'date': day, 'target_id': target}, right])
    return ledger.history()[-1]


def position_of(ledger, as_of=None):
    account = ledger.state(as_of)['accounts']['Day']
    held = account['positions'].get('SHA:600000') or {}
    return account['realized'].get('CNY'), held.get('quantity'), held.get('cost_price')


def test_a_corrected_purchase_is_still_made_before_the_sale_that_followed_it(ledger):
    first, _sale = a_day_of_trades(ledger, ('buy', 100, 10), ('sell', 100, 12), held=(100, 8))
    assert position_of(ledger) == ('300', '100', '9')                      # 100 * (12 - 9)
    entry = correct(ledger, first, on_the_day('buy', 100, '10.1'))
    # A cent more per share on the average cost, five yuan less realised. At the end of the day it would have been
    # 100 * (12 - 8) = 400 and the purchase alone in the position.
    assert position_of(ledger) == ('295', '100', '9.05') == position_of(ledger, '2026-08-05')
    assert entry['corrects'] == first and entry['date'] == '2026-08-05'
    # The correction can be corrected, and still stands there.
    correct(ledger, entry['id'], on_the_day('buy', 100, 11))
    assert position_of(ledger) == ('250', '100', '9.5')
    assert read_confirmed(ledger.path.parent, timeout=5).state() == ledger.state()


def test_shares_sold_the_same_day_do_not_stand_in_the_way_of_a_correction(ledger):
    first, _sale, _again = a_day_of_trades(ledger, ('buy', 100, 10), ('sell', 100, 12), ('buy', 100, 11))
    correct(ledger, first, on_the_day('buy', 100, '10.5'))
    assert position_of(ledger) == ('150', '100', '11')


def test_a_correction_that_is_impossible_at_its_old_place_stands_at_the_end_of_the_day(ledger):
    first, = a_day_of_trades(ledger, ('buy', 100, 10), cash='1000')
    book(ledger, [event('deposit', account='Day', date='2026-08-05', currency='CNY', amount='500')])
    entry = correct(ledger, first, on_the_day('buy', 100, 14))             # paid for only by the deposit after it
    assert 'corrects' not in entry and position_of(ledger)[1:] == ('100', '14')


def test_only_a_replacement_takes_an_entrys_place(ledger):
    first, sale = a_day_of_trades(ledger, ('buy', 100, 10), ('sell', 100, 12), held=(100, 8))
    def booked(*entries, target=first):
        preview = ledger.propose([{'kind': 'reverse', 'date': '2026-08-09', 'target_id': target}, *entries])
        return [entry.get('corrects') for entry in preview['events'][1:]]
    right = on_the_day('buy', 100, 11)
    assert booked(right) == [first]
    assert booked({**right, 'date': '2026-08-06'}) == [None]                # another day
    assert booked({**right, 'external_id': 'x'}) == [None]
    assert booked(event('fee', account='Day', date='2026-08-05', currency='CNY', amount='3')) == [None]
    assert booked({**right, 'ticker': 'SHA:600001'}) == [first]             # the wrong stock put right
    assert booked(event('fee', account='Day', date='2026-08-05', currency='CNY', amount='3'), right) == [None, first]
    assert booked(on_the_day('sell', 90, 12), target=sale) == [sale]
    with pytest.raises(LedgerError, match='Unknown event fields'):         # it is the ledger that says so, nobody else
        ledger.propose([{**right, 'corrects': first}])
    with pytest.raises(LedgerError, match='Unknown event fields'):
        ledger.propose([{**right, 'place': 1}])


# ── Warnings about borrowed cash ──

def test_a_preview_warns_only_about_the_borrowing_it_makes_larger(ledger):
    book(ledger, [event('opening', account='Margin', cash_balances={'USD': '-154003.91', 'CNY': '100'}),
                  event('opening', account='Plain', cash_balances={'CNY': '1000'})])

    def warnings(*events):
        return ledger.propose(list(events))['warnings']
    # Another account's old debt is no news.
    assert warnings(event('deposit', account='Plain', currency='CNY', amount='5')) == []
    assert warnings(event('fee', account='Plain', currency='CNY', amount='5')) == []
    # Paid back in part: still negative, but less so.
    assert warnings(event('deposit', account='Margin', currency='USD', amount='4', fx_rate='7')) == []
    assert warnings(event('fee', account='Margin', currency='USD', amount='3615')) == [
        '融资增加：Margin 的 USD 融资负债从 $154,003.91 增加到 $157,618.91']
    assert warnings(event('fee', account='Margin', currency='USD', amount='0.001')) == [
        '融资增加：Margin 的 USD 融资负债从 $154,003.91 增加到 $154,003.911']
    assert warnings(event('fee', account='Margin', currency='CNY', amount='151')) == ['Margin CNY: negative cash -51']


# ── Two programs booking at once ──

BOOKER = '''
import sys, threading, time
from core.ledger import Conflict, Ledger, read_confirmed, read_only_connection
path, tag, readers, until = sys.argv[1], sys.argv[2], int(sys.argv[3]), time.time() + float(sys.argv[4])
from pathlib import Path
path, booked = Path(path), 0
def read():
    while time.time() < until:
        try:
            read_confirmed(path.parent, timeout=5)
            with read_only_connection(path, timeout=5) as db:
                db.execute('SELECT COUNT(*) FROM events').fetchone()
        except Exception:
            pass
        time.sleep(.001)
for _ in range(readers):
    threading.Thread(target=read, daemon=True).start()
while time.time() < until:
    try:
        ledger = Ledger(path)
        made = ledger.propose([{'kind': 'deposit', 'date': '2026-08-05', 'account': 'Example', 'currency': 'CNY',
                                'amount': '1', 'source': tag}])
        ledger.confirm(made['id'])
        booked += 1
    except Conflict:
        pass                       # the other program was first
    except Exception as exc:       # a lock wait past its time is no loss; a damaged file is found by the check below
        if 'locked' not in str(exc):
            print(repr(exc)); break
    time.sleep(.01)
print(booked)
'''


def test_reading_the_header_never_drops_a_lock_this_process_holds(tmp_path, ledger):
    """Closing a descriptor of the ledger drops every POSIX lock of the process on it (fcntl(2)): a second program could
    then write while a booking of this one is under way."""
    opening(ledger)
    asks = ("import sqlite3, sys\ndb = sqlite3.connect(sys.argv[1], timeout=0)\n"
            "try:\n    db.execute('BEGIN IMMEDIATE')\nexcept sqlite3.OperationalError as exc:\n    print(exc)\nelse:\n    print('got it')\n")
    def another_program():
        return subprocess.run([sys.executable, '-c', asks, str(ledger.path)], capture_output=True, text=True, timeout=60).stdout.strip()
    with ledger.writing():
        assert another_program() == 'database is locked'
        for _ in range(3):
            assert read_confirmed(tmp_path, timeout=5).revision == 1
            with read_only_connection(ledger.path, timeout=5) as db:
                assert db.execute('SELECT COUNT(*) FROM events').fetchone()[0] == 1
        assert another_program() == 'database is locked'
    assert another_program() == 'got it'


def test_the_header_of_a_restored_ledger_is_the_new_files(tmp_path, ledger):
    from core import ledger as module
    opening(ledger)
    assert module._wal_header(ledger.path) is False
    copy = tmp_path / 'copy.sqlite3'
    copy.write_bytes(ledger.backup())
    db = sqlite3.connect(copy)
    db.execute('PRAGMA journal_mode=WAL')
    db.close()
    old = (ledger.path.stat().st_dev, ledger.path.stat().st_ino)
    os.replace(copy, ledger.path)
    assert module._wal_header(ledger.path) is True
    assert old not in module._headers                  # the replaced file is let go
    for number in range(module._MAX_HEADERS + 5):
        other = tmp_path / f'{number}.sqlite3'
        other.write_bytes(b'x' * 40)
        assert module._wal_header(other) is False
    assert len(module._headers) == module._MAX_HEADERS


def test_a_ledger_is_read_where_the_system_has_no_pread(tmp_path, ledger, monkeypatch):
    """Native Windows. No descriptor is kept there: it would stop a restore from replacing the file."""
    from core import ledger as module
    opening(ledger)
    monkeypatch.delattr(os, 'pread')
    monkeypatch.setattr(module, '_headers', {})
    assert read_confirmed(tmp_path, timeout=5).revision == 1
    with sqlite3.connect(ledger.path) as db:
        db.execute('PRAGMA journal_mode=WAL')
    assert module._wal_header(ledger.path) is True and module._headers == {}


def test_two_programs_booking_beside_readers_lose_nothing(tmp_path, ledger):
    """The web backend (books and reads) and the Feishu card service (books) on one ledger."""
    book(ledger, [event('opening', date='2026-08-01', cash_balances={'CNY': '0'})])
    environment = {**os.environ, 'PYTHONPATH': str(Path(__file__).resolve().parents[1] / 'dashboard'), 'PYTHONDONTWRITEBYTECODE': '1'}
    programs = [subprocess.Popen([sys.executable, '-c', BOOKER, str(ledger.path), tag, readers, '4'], env=environment,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for tag, readers in (('web', '3'), ('card', '0'))]
    said = [program.communicate(timeout=90) for program in programs]
    booked = [int(out) if out.strip().isdigit() else out + err for out, err in said]
    with sqlite3.connect(ledger.path) as db:
        assert db.execute('PRAGMA integrity_check').fetchone()[0] == 'ok', booked
    history = ledger.history()
    assert [sum(entry.get('source') == tag for entry in history) for tag in ('web', 'card')] == booked
    assert all(booked)
