"""core.market.demo_bars: invented bars that agree with the demo's snapshots, trades and scripted quotes."""
import json
from datetime import date
from decimal import Decimal

import pandas as pd
import pytest

from core import portfolio_days
from core.ledger import read_confirmed
from core.market.calendar import SessionClock
from core.market.demo_bars import COLUMNS, INDICES, demo_bars
from core.market.instruments import parse
from tests.fakes import book, build_ledger, opening, position, trade, write_fake_quotes
from tests.test_portfolio_days import FRI, MON, THU, TUE, WED, group, held, write_snapshot

DAY = date(2026, 12, 23)
NOW = '2026-12-23T16:45:00+08:00'
A, US = 'SHA:T60001', 'NASDAQ:TESTCO'


@pytest.fixture(scope='module', params=['small', 'large'])
def demo(request, tmp_path_factory):
    """Both demos, with the clock pinned to the evening of the day they were made for."""
    directory = tmp_path_factory.mktemp(request.param) / 'portfolio'
    if request.param == 'small':
        from create_demo import create_demo
        create_demo(directory, ledger=True, today=DAY)
    else:
        from create_large_demo import create_large_demo
        create_large_demo(directory, today=DAY)
    script = json.loads((directory / 'fake_quotes.json').read_text(encoding='utf-8'))
    (directory / 'fake_quotes.json').write_text(json.dumps({**script, 'now': NOW}, ensure_ascii=False), encoding='utf-8')
    return directory, script['quotes']


def test_every_trade_of_the_demo_lies_inside_its_days_range(demo):
    directory, _ = demo
    events = read_confirmed(directory, timeout=10).history()
    removed = {event['target_id'] for event in events if event['kind'] == 'reverse'}
    checked = 0
    for event in events:
        if event['kind'] in ('buy', 'sell') and event['id'] not in removed:
            bar = demo_bars(event['ticker'], event['date'], event['date'], directory).iloc[0]
            assert bar.low <= float(event['price']) <= bar.high, (event['ticker'], event['date'])
            checked += 1
    assert checked >= 3


@pytest.mark.parametrize('demo', ['large'], indirect=True)
def test_a_hong_kong_open_lies_on_a_step_of_the_exchange(demo):
    """The step depends on the price. A rule can trade only on a step, so an open between two of them is one it cannot pay."""
    from backtesting.broker.market_rules import tick_size
    directory, quotes = demo
    asked = [ticker for ticker in quotes if ticker.startswith('HKG:')]
    for ticker in asked:
        frame = demo_bars(ticker, directory=directory)
        for day, price in zip(frame.index, frame.open.tolist()):
            steps = price / tick_size(ticker, day, price, market='hk')
            assert abs(steps - round(steps)) < 1e-6, (ticker, day.date().isoformat(), price)
    assert asked


def test_the_last_bar_is_the_scripted_quote_and_the_one_before_its_previous_close(demo):
    directory, quotes = demo
    for ticker, quote in quotes.items():
        frame = demo_bars(ticker, directory=directory)
        if quote.get('unavailable'):
            assert (frame.index[-1].date().isoformat(), frame.close.iloc[-1]) == ('2026-12-22', float(quote['prev_close']))
            continue
        session = '2026-12-22' if parse(ticker).market == 'US' else '2026-12-23'
        assert frame.index[-1].date().isoformat() == session, ticker
        assert frame.close.iloc[-1] == float(quote['price']) and frame.close.iloc[-2] == float(quote['prev_close']), ticker
        for field in ('open', 'high', 'low', 'volume'):
            assert field not in quote or frame[field].iloc[-1] == float(quote[field]), (ticker, field)


def test_every_snapshot_price_is_the_close_of_the_session_it_booked(demo):
    from core.market.calendar import snapshot_session
    directory, quotes = demo
    clock, booked = SessionClock(), {}
    for day, snapshot in portfolio_days.load_snapshots(directory).items():
        for account in snapshot.accounts.values():
            for identity, holding in account.positions.items():
                if not holding.price_estimated:
                    booked[identity, snapshot_session(clock, parse(identity).market, day)] = holding.price
    frames = {identity: demo_bars(identity, directory=directory) for identity, _ in booked}
    for (identity, session), price in booked.items():
        if session < date(2026, 12, 21):                   # from there the quote's previous close decides
            assert frames[identity].close[pd.Timestamp(session)] == float(price), (identity, session)
    assert len(booked) >= 30


def test_the_bars_are_whole_and_on_trading_days_only(demo):
    directory, quotes = demo
    clock = SessionClock()
    for ticker in [*quotes, *INDICES]:
        frame = demo_bars(ticker, '2025-10-01', directory=directory)
        assert list(frame.columns) == list(COLUMNS) and len(frame) > 290
        assert frame.notna().all().all() and (frame > 0).all().all() and frame.index.is_monotonic_increasing and frame.index.is_unique
        assert (frame.low <= frame[['open', 'close']].min(axis=1)).all() and (frame.high >= frame[['open', 'close']].max(axis=1)).all()
        assert all(clock.is_trading_day(parse(ticker).market, stamp.date()) for stamp in frame.index)


def test_a_day_has_the_same_bar_whatever_range_is_asked_for(demo):
    directory, quotes = demo
    ticker = next(iter(quotes))
    whole = demo_bars(ticker, directory=directory)
    part = demo_bars(ticker, '2026-11-02', '2026-11-30', directory)
    assert part.equals(whole.loc['2026-11-02':'2026-11-30'])
    part.iloc[:] = 0                                       # the caller's own copy
    assert demo_bars(ticker, directory=directory).equals(whole)


def small(directory, quotes, events=(), days=()):
    write_fake_quotes(directory, quotes, now=NOW)
    for day, *positions in days:
        write_snapshot(directory, day, {'Main': group(*positions)})
    if events:
        built = build_ledger(directory, [events[0]])
        for event in events[1:]:
            book(built, [event])
    return directory


def test_a_split_is_a_gap_and_the_prices_around_it_are_the_days_own(tmp_path):
    split = {'kind': 'split', 'date': THU, 'account': 'Main', 'ticker': A, 'ratio': '2'}
    small(tmp_path, {A: {'price': '10.6', 'prev_close': '10.5', 'age_seconds': 3}},
          [opening('Main', cash={'CNY': '9000'}, positions=[position(A, '100', '18')], date=MON), split,
           trade('sell', A, '50', '10.7', account='Main', date=FRI)],
          [(MON, held(A, 100, 20, cost=18)), (WED, held(A, 100, 20.4, cost=18)), (THU, held(A, 200, 10.3, cost=9))])
    frame = demo_bars(A, '2026-11-02', directory=tmp_path)
    closes = {stamp.date().isoformat(): close for stamp, close in frame.close.items()}
    assert (closes[MON], closes[WED], closes[THU]) == (20, 20.4, 10.3) and 19 < closes[TUE] < 21.5
    assert 0.44 < closes[THU] / closes[WED] < 0.56 and frame.open[pd.Timestamp(THU)] < 11
    assert frame.close[:pd.Timestamp(WED)].min() > 15 and frame.close[pd.Timestamp(THU):].max() < 13
    assert frame.low[pd.Timestamp(FRI)] <= 10.7 <= frame.high[pd.Timestamp(FRI)]


def test_a_trade_far_from_the_close_still_lies_inside_the_day(tmp_path):
    small(tmp_path, {A: {'price': '10.6', 'prev_close': '10.5', 'age_seconds': 3}},
          [opening('Main', cash={'CNY': '9000'}, date=MON), trade('buy', A, '100', '11.234', account='Main', date=TUE),
           trade('buy', A, '100', '9.8', account='Main', date=TUE), trade('buy', A, '100', '10.1', account='Main', date=FRI)],
          [(TUE, held(A, 200, 10.4))])
    bar = demo_bars(A, TUE, TUE, tmp_path).iloc[0]
    assert bar.close == 10.4 and bar.low <= 9.8 and bar.high >= 11.234
    bar = demo_bars(A, FRI, FRI, tmp_path).iloc[0]                    # no snapshot: the close stays near the trade
    assert abs(bar.close / 10.1 - 1) < 0.005 and bar.low <= 10.1 <= bar.high


def test_a_new_york_price_belongs_to_the_night_before(tmp_path):
    small(tmp_path, {US: {'price': '110', 'prev_close': '108', 'age_seconds': 3}}, days=[(TUE, held(US, 10, 100)), (WED, held(US, 10, 101))])
    frame = demo_bars(US, directory=tmp_path)
    assert frame.close[pd.Timestamp(MON)] == 100 and frame.close[pd.Timestamp(TUE)] == 101
    assert frame.index[-1] == pd.Timestamp('2026-12-22') and list(frame.close.iloc[-2:]) == [108, 110]


def test_a_changed_script_or_snapshot_changes_the_bars(tmp_path):
    small(tmp_path, {A: {'price': '10.6', 'prev_close': '10.5', 'age_seconds': 3}}, days=[(MON, held(A, 100, 20))])
    assert demo_bars(A, directory=tmp_path).close.iloc[-1] == 10.6
    small(tmp_path, {A: {'price': '10.9', 'prev_close': '10.5', 'age_seconds': 3}}, days=[(MON, held(A, 100, 21)), (TUE, held(A, 100, 22))])
    frame = demo_bars(A, directory=tmp_path)
    assert frame.close.iloc[-1] == 10.9 and frame.close[pd.Timestamp(MON)] == 21 and frame.close[pd.Timestamp(TUE)] == 22


def test_what_the_demo_does_not_know_has_no_bars(tmp_path):
    small(tmp_path, {A: {'price': '10.6', 'prev_close': '10.5', 'age_seconds': 3}, US: {'unavailable': '停牌'}}, days=[(MON, held(A, 100, 20))])
    for ticker in ('SHA:600001', US, 'IDX:HSTECH', 'nonsense'):
        frame = demo_bars(ticker, directory=tmp_path)
        assert frame.empty and list(frame.columns) == list(COLUMNS), ticker
    # Held once, but without a quote: the series goes on to the last session that is over.
    small(tmp_path, {}, days=[(MON, held(A, 100, 20))])
    assert demo_bars(A, directory=tmp_path).index[-1] == pd.Timestamp('2026-12-23')


def test_invented_indices_end_with_the_last_finished_session(tmp_path):
    write_fake_quotes(tmp_path, {}, now='2026-12-23T10:00:00+08:00')
    for ticker, level in INDICES.items():
        frame = demo_bars(ticker, directory=tmp_path)
        assert frame.index[-1] == pd.Timestamp('2026-12-22'), ticker
        assert abs(frame.close[pd.Timestamp('2025-10-09')] / level - 1) < 0.001


def test_nothing_is_written(demo):
    directory, quotes = demo
    before = sorted((str(path), path.stat().st_mtime_ns) for path in directory.rglob('*'))
    for ticker in quotes:
        demo_bars(ticker, directory=directory)
    assert sorted((str(path), path.stat().st_mtime_ns) for path in directory.rglob('*')) == before
