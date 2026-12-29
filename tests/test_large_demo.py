"""engine/scripts/create_large_demo.py: the second fictional portfolio, large and untidy on purpose."""
import csv
import json
import re
import sqlite3
import subprocess
import sys
from collections import Counter
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

from core import portfolio_days
from core.ledger import read_confirmed
from core.market.calendar import SessionClock, snapshot_session
from core.market.instruments import parse
from create_large_demo import STOCKS, _on_step, create_large_demo

ROOT = Path(__file__).resolve().parents[1]
DAY = date(2026, 12, 23)
RANDOM = re.compile(rb'[0-9a-f]{32}|[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}')
TICKER = re.compile(r'\b(?:SHA|SHE|HKG|NASDAQ|NYSE):[A-Z0-9.]+')


@pytest.fixture(scope='module')
def made(tmp_path_factory):
    directory = tmp_path_factory.mktemp('large') / 'portfolio'
    return directory, create_large_demo(directory, today=DAY)


def content(directory):
    """Everything in the demo, file by file, databases as SQL; random ids replaced by their order of appearance."""
    found = {}
    for path in sorted(path for path in directory.rglob('*') if path.is_file()):
        if path.suffix == '.sqlite3':
            with sqlite3.connect(f'file:{path}?mode=ro', uri=True) as db:
                data = '\n'.join(db.iterdump()).encode()
        else:
            data = path.read_bytes()
        seen = {}
        found[str(path.relative_to(directory))] = RANDOM.sub(lambda match: b'id%d' % seen.setdefault(match.group(), len(seen)), data)
    return found


def test_the_same_day_gives_the_same_demo(made, tmp_path):
    create_large_demo(tmp_path / 'again', today=DAY)
    first, second = content(made[0]), content(tmp_path / 'again')
    assert first.keys() == second.keys() and [name for name in first if first[name] != second[name]] == []


def test_an_invented_open_is_one_the_exchange_takes():
    """The demo is made without the packages of the backtester, so it has the steps itself."""
    from backtesting.broker.market_rules import tick_size
    from backtesting.contracts import is_on_tick
    prices = [Decimal(cent) / 1000 for cent in [*range(101, 1200, 7), *range(1200, 60000, 331), *range(60000, 990000, 7919)]]
    for day in ('2025-08-04', '2026-08-02', '2026-08-03', '2027-07-05'):
        for price in (_on_step('HKG:HX0901', price) for price in prices):
            assert is_on_tick(float(price), tick_size('HKG:HX0901', day, price, market='hk')), (day, price)
    assert _on_step('SHA:LX6101', Decimal('36.27')) == Decimal('36.27')


def test_it_is_large_and_has_the_flaws_it_should_have(made):
    directory, counts = made
    lines = (directory / 'history.csv').read_text(encoding='utf-8').splitlines()
    rows = list(csv.reader(lines[1:]))
    assert counts['rows'] == len(rows) == 340 and any(len(row) == 12 for row in rows) and any(len(row) == 11 for row in rows)
    saturdays = [row[0] for row in rows if date.fromisoformat(row[0]).weekday() == 5]
    assert len(saturdays) >= 4
    history = portfolio_days.load_history(directory)
    assert [entry['from'] for entry in history.moved] == saturdays and len(history.rows) > 300
    # A trading day without a row, that no Saturday stands for.
    clock, present = SessionClock(), {row.date for row in history.rows}
    day, missing = date.fromisoformat(history.rows[0].date), []
    while day < date.fromisoformat(history.rows[-1].date):
        day += timedelta(days=1)
        if clock.is_trading_day('CN', day) and day.isoformat() not in present:
            missing.append(day)
    assert len(missing) == 1
    wrong = [now.date for before, now in zip(history.rows, history.rows[1:])
             if now.stored_flow is not None and abs(now.stored_flow - (now.contributed - before.contributed)) > 1]
    assert 3 <= len(wrong) <= 8

    snapshots = portfolio_days.load_snapshots(directory)
    assert 185 <= counts['snapshots'] == len(snapshots) <= 200
    assert sum(snapshot.estimated is None for snapshot in snapshots.values()) > 100           # older ones do not say
    assert 5 <= sum(snapshot.estimated is True for snapshot in snapshots.values()) <= 15
    last = snapshots[max(snapshots)]
    assert last.total_value < last.total_cost
    assert max(snapshots) == '2026-12-22'
    held = [(name, key) for name, account in last.accounts.items() for key in account.positions]
    assert len(last.accounts) == 2 and len(held) == 14
    negative = [(name, currency) for name, account in last.accounts.items() for currency, amount in account.cash_balances.items() if amount < 0]
    assert len(negative) == 1 and negative[0][1] == 'USD'
    sold = {key for snapshot in snapshots.values() for account in snapshot.accounts.values() for key in account.positions} - {key for _, key in held}
    assert 9 <= len(sold) <= 12
    assert max(len(holding.name) for account in last.accounts.values() for holding in account.positions.values()) >= 16


def test_the_ledger_covers_three_months_with_every_kind_of_entry(made):
    directory, counts = made
    events = read_confirmed(directory, timeout=10).history()
    kinds = Counter(event['kind'] for event in events)
    assert 65 <= counts['events'] == len(events) <= 85
    assert {'opening', 'buy', 'sell', 'split', 'dividend', 'fund_value', 'reverse', 'fee', 'interest', 'fx', 'deposit'} <= set(kinds)
    assert kinds['split'] == 1 and kinds['dividend'] >= 2 and kinds['fund_value'] >= 2
    days = [date.fromisoformat(event['date']) for event in events]
    assert 90 <= (DAY - min(days)).days <= 105 and max(days) < DAY
    sources = {event.get('source') for event in events}
    assert 'feishu-card' in sources and len(sources) >= 3
    assert all(event.get('external_id') for event in events if event.get('source') == 'feishu-card')
    trades = [(event['account'], event['ticker'], event['kind']) for event in events if event['kind'] in ('buy', 'sell')]
    again = {(account, ticker) for position, (account, ticker, kind) in enumerate(trades)
             if kind == 'buy' and (account, ticker, 'sell') in trades[:position]}
    assert len(again) >= 3                                 # bought back after a sale


def test_the_snapshots_and_the_ledger_agree_on_every_share(made):
    directory, _ = made
    snapshots = portfolio_days.load_snapshots(directory)
    changes = portfolio_days.quantity_changes(snapshots, read_confirmed(directory, timeout=10).history())
    assert Counter(change.kind for change in changes) == {'trade': len(changes) - 1, 'split': 1}
    assert not any(change.pending for change in changes)
    assert sum(change.estimated for change in changes) >= 20 and sum(not change.estimated for change in changes) >= 36
    days = sorted(snapshots)
    for before, now in zip(days, days[1:]):
        moved = Counter()
        for change in changes:
            if before < change.date <= now:
                moved[change.account, change.identity] += change.delta
        for name, account in snapshots[now].accounts.items():
            earlier = snapshots[before].accounts[name].positions
            for key in {*earlier, *account.positions}:
                difference = (account.positions[key].quantity if key in account.positions else Decimal(0)) - (
                    earlier[key].quantity if key in earlier else Decimal(0))
                assert abs(difference - moved[name, key]) < Decimal('0.0001'), (now, name, key)


@pytest.mark.parametrize('today', [None, '2026-12-21', '2026-12-28', '2026-10-08'])
def test_the_quotes_follow_the_last_snapshot(made, tmp_path, today):
    """Also on a Monday, after the mainland's long holiday and after a New York one: today's move starts from the last
    snapshot's price wherever that was the session before, and the bars never contradict a snapshot."""
    from core.market.demo_bars import demo_bars
    directory = made[0]
    if today is not None:
        directory = tmp_path / 'portfolio'
        create_large_demo(directory, today=date.fromisoformat(today))
    script = json.loads((directory / 'fake_quotes.json').read_text(encoding='utf-8'))
    pinned = tmp_path / 'pinned'
    pinned.mkdir()
    for name in ('snapshots', 'ledger.sqlite3'):
        (pinned / name).symlink_to(directory / name)
    (pinned / 'fake_quotes.json').write_text(json.dumps({**script, 'now': f'{today or DAY}T16:45:00+08:00'}), encoding='utf-8')
    snapshots = portfolio_days.load_snapshots(directory)
    last, clock, checked, following = max(snapshots), SessionClock(), 0, 0
    for account in snapshots[last].accounts.values():
        for identity, holding in account.positions.items():
            quote, market = script['quotes'][holding.ticker], parse(identity).market
            frame = demo_bars(identity, directory=pinned)
            booked, shown = snapshot_session(clock, market, last), frame.index[-1].date()
            assert frame.close.iloc[-1] == float(quote['price']), holding.ticker
            assert frame.close[pd.Timestamp(booked)] == float(holding.price), (holding.ticker, booked)
            if shown == booked:                                    # New York was closed since
                assert Decimal(quote['price']) == holding.price and market == 'US', holding.ticker
            elif clock.previous_trading_day(market, shown) == booked:
                assert Decimal(quote['prev_close']) == holding.price, holding.ticker
                following += 1
            else:
                assert market != 'CN' and today == '2026-10-08', holding.ticker      # only the mainland was closed
            checked += 1
    assert checked == 14 and following == {None: 14, '2026-12-21': 14, '2026-12-28': 11, '2026-10-08': 7}[today]


def test_a_mistyped_price_does_not_decide_the_figures(made):
    directory, _ = made
    snapshots = portfolio_days.load_snapshots(directory)
    changes = portfolio_days.quantity_changes(snapshots, read_confirmed(directory, timeout=10).history())
    (put_right,) = [change for change in changes if change.corrected_on]
    assert put_right.date < put_right.corrected_on and put_right.kind == 'trade' and put_right.reason
    values = {row.date: row for row in portfolio_days.load_history(directory).rows}
    days = sorted(values)
    results = {now: (values[now].value - values[before].value - values[now].contributed + values[before].contributed) / values[before].value
               for before, now in zip(days, days[1:])}
    assert put_right.date not in (min(results, key=results.get), max(results, key=results.get))
    assert abs(put_right.delta) < Decimal('0.001') * values[days[-1]].value        # one yuan a share


def test_one_holding_changes_its_spelling_on_the_way(made):
    snapshots = portfolio_days.load_snapshots(made[0])
    spelled = {(key, holding.ticker) for snapshot in snapshots.values() for account in snapshot.accounts.values()
               for key, holding in account.positions.items() if holding.ticker != key}
    assert len(spelled) == 1


def test_everything_in_it_is_invented(made):
    directory, _ = made
    for ticker, stock in STOCKS.items():
        exchange, code = ticker.split(':')
        assert '示例' in stock.name or 'Sample' in stock.name, ticker
        # Mainland and Hong Kong codes are digits only; New York has no code of six letters or more.
        assert not code.isdigit() if exchange in ('SHA', 'SHE', 'HKG') else len(code) >= 6, ticker
    known = set(STOCKS) | {'SHA:LX3002'}                                    # the spelling mistake
    for name, data in content(directory).items():
        text = data.decode('utf-8')
        assert set(TICKER.findall(text)) <= known, name
    quotes = json.loads((directory / 'fake_quotes.json').read_text(encoding='utf-8'))['quotes']
    assert set(quotes) == set(STOCKS) and sum(bool(quote.get('unavailable')) for quote in quotes.values()) == 1
    assert json.loads((directory / 'demo.json').read_text(encoding='utf-8'))['large'] is True


def test_the_inbox_has_48_unread_notices(made, monkeypatch):
    monkeypatch.setenv('PORTFOLIO_DIR', str(made[0]))
    with sqlite3.connect(f"file:{made[0] / 'desk.sqlite3'}?mode=ro", uri=True) as db:
        assert db.execute("SELECT level, COUNT(*) FROM notifications WHERE read_at IS NULL GROUP BY level").fetchall() == [('info', 48)]


def test_another_day_and_a_directory_that_is_taken(made, tmp_path):
    script = ROOT / 'engine/scripts/create_large_demo.py'

    def run(target, day):
        return subprocess.run([sys.executable, str(script), '--output', str(target), '--today', day], cwd=tmp_path,
                              capture_output=True, text=True, timeout=120)
    done = run(tmp_path / 'spring', '2026-05-06')
    assert done.returncode == 0, done.stderr[-2000:]
    snapshots = portfolio_days.load_snapshots(tmp_path / 'spring')
    assert max(snapshots) < '2026-05-06' and len(portfolio_days.load_history(tmp_path / 'spring').rows) > 300
    before = content(made[0])
    refused = run(made[0], '2026-12-23')
    assert refused.returncode != 0 and content(made[0]) == before
    refused = run(tmp_path / 'early', '0001-03-01')
    assert refused.returncode == 2 and 'earlier trading days' in refused.stderr and not (tmp_path / 'early' / 'history.csv').exists()


def test_every_tool_answers_on_it(made, monkeypatch):
    """The figures of 今日, valued through the application's own code."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from backend import features
    from core.market.runtime import set_market_runtime
    monkeypatch.setenv('PORTFOLIO_DIR', str(made[0]))
    monkeypatch.setenv('TRACKER_DEMO_MODE', '1')
    set_market_runtime(None)
    app = FastAPI()
    for router, prefix, tags in features.routers():
        app.include_router(router, prefix=prefix, tags=tags)
    try:
        data = TestClient(app).get('/api/today').json()
    finally:
        set_market_runtime(None)
    assert sum(len(account['positions']) for account in data['accounts']) == 14
    borrowed = {account['name']: Decimal(account['margin_debt_cny']) for account in data['accounts']}
    assert sorted(debt > 0 for debt in borrowed.values()) == [False, True]
    totals = data['totals']
    assert Decimal(totals['margin_debt_cny']) == sum(borrowed.values()) and Decimal(totals['cumulative_pnl_cny']) < 0
    assert [Decimal(account['leverage']) > 1 for account in data['accounts']] == [debt > 0 for debt in borrowed.values()]
