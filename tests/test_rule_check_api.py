"""GET /api/rule-check and /rules: the answer made of the results of the stocks, the rules, the prices they need, and what an owner sees
when something is missing. Invented accounts, stocks and prices only."""
from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal
from functools import lru_cache, partial
import json
import os
import socket
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

from backtesting.contracts import MarketData
from backtesting.strategies.spec import normalize_spec
from core import account_profiles
from core.market.runtime import set_market_runtime
from core.rule_check import judge, service, words
from core.rule_check.model import Buy, Paper, Problem, Sale
from core.rule_check.papers import Booked
from core.texts import english
from tests.fakes import FakeClock, ScriptedSource, build_ledger, fake_runtime, fx_rate, opening

FIXTURES = Path(__file__).parents[1] / 'dashboard' / 'frontend' / 'tests' / 'fixtures'
EXAMPLE = (FIXTURES / 'ruleCheck.json').read_text('utf8')
LONG, STUDY = '长期账户', '研究账户'
OWN = 'custom:s_1a2b3c4d'
CLOSE = {'indicator': 'close'}
RULE = {'version': 2, 'name': '跌破就走', 'entry': {'rule': 'compare', 'left': CLOSE, 'op': '>', 'right': 10.1},
        'exits': [{'rule': 'compare', 'left': CLOSE, 'op': '<', 'right': 9.5}]}


# -- the trades behind the example ------------------------------------------------------------------------

def bars(*rows):
    return pd.DataFrame([row[1:] for row in rows], columns=['open', 'high', 'low', 'close'], index=pd.DatetimeIndex([row[0] for row in rows], name='date'),
                        dtype=float).assign(volume=1e6)


PRE = [(f'2026-02-{day}', 9.9, 10.0, 9.8, 9.9) for day in (23, 24, 25, 26, 27)]
FIRST = [('2026-03-02', 10, 10.2, 9.9, 10), ('2026-03-03', 10.1, 10.3, 10, 10.2), ('2026-03-04', 10.2, 10.4, 10.1, 10.3), ('2026-03-05', 10.2, 10.2, 9.7, 9.8),
         ('2026-03-06', 9.8, 9.9, 9.3, 9.4), ('2026-03-09', 9.35, 9.6, 9.2, 9.5), ('2026-03-10', 9.5, 9.6, 9.0, 9.1), ('2026-03-11', 9.1, 9.2, 8.8, 8.9),
         ('2026-03-12', 8.9, 9.1, 8.8, 9.0), ('2026-03-13', 9.0, 9.2, 8.9, 9.1)]
UP = [('2026-03-16', 9.3, 9.9, 9.2, 9.8), ('2026-03-17', 9.9, 10.4, 9.8, 10.3), ('2026-03-18', 10.35, 10.6, 10.2, 10.5), ('2026-03-19', 10.5, 10.7, 10.4, 10.6),
      ('2026-03-20', 10.6, 10.9, 10.5, 10.8), ('2026-03-23', 10.8, 11, 10.7, 10.9), ('2026-03-24', 10.9, 11.2, 10.8, 11.1), ('2026-03-25', 11.1, 11.4, 11, 11.3)]
FLAT = [(day, 9.1, 9.2, 9.0, 9.1) for day, *_ in UP]
HONG_KONG = [(day, 3.1, 3.2, 3.0, 3.12) for day, *_ in (*PRE, *FIRST, *UP)]


def bought(name, account, day, quantity, price, fee='5'):
    return Buy(name, account, day, Decimal(quantity), Decimal(price), Decimal(fee))


def sold(name, account, day, quantity, price, fee='5'):
    return Sale(name, account, day, Decimal(quantity), Decimal(price), Decimal(fee))


def begun(account, day, quantity):
    return Buy(f'beginning:{account}', account, day, Decimal(quantity), None, None)


#: (the trades, the prices) of each stock of ``ruleCheck.json``.
STOCKS = [
    (Paper('SHA:609999', 'SHA:609999', '示例银行', 'CNY', 'a_share',
           (bought('a1', LONG, '2026-03-03', '1000', '10.10', '5.10'), bought('a2', LONG, '2026-03-05', '500', '9.80', '5.05'), begun(STUDY, '2026-03-06', '300'),
            bought('a3', STUDY, '2026-03-13', '300', '9.10', '5.03')),
           (sold('s1', LONG, '2026-03-05', '600', '9.75', '7.98'), sold('s2', LONG, '2026-03-10', '700', '9.10', '8.25'), sold('s9', LONG, '2026-03-26', '100', '9.20')), ()),
     [*PRE, *FIRST, *FLAT]),
    (Paper('SHE:309999', 'SHE:309999', '示例电子', 'CNY', 'a_share',
           (bought('b1', STUDY, '2026-03-03', '1000', '10.10', '5.10'), bought('b2', STUDY, '2026-03-24', '1000', '11.00', '5.11'), bought('b3', LONG, '2026-03-03', '500', '10.10', '5.05')),
           (sold('s3', STUDY, '2026-03-12', '1000', '9.00', '9.50'),), ()), [*PRE, *FIRST, *UP]),
    (Paper('SHA:609998', 'SHA:609998', '示例食品', 'CNY', 'a_share', (bought('c1', STUDY, '2026-03-03', '1000', '10.10', '5.10'),),
           (sold('s4', STUDY, '2026-03-10', '1000', '9.10', '9.64'),), ()), [*PRE, *FIRST, *UP]),
    (Paper('HKG:09999', 'HKG:09999', '示例地产', 'HKD', 'hk', (bought('h1', LONG, '2026-03-02', '2000', '3.10'),), (), (('2026-03-04', Decimal(2)),)), HONG_KONG)]


@lru_cache(maxsize=None)
def results():
    """What the calculation gives for them."""
    rule, profiles = normalize_spec(RULE), {account: account_profiles.preset() for account in (LONG, STUDY)}
    return tuple(judge.check_stock(MarketData.build(paper.ticker, bars(*rows)), rule, paper, profiles, within=3) for paper, rows in STOCKS)


def write_rule(folder, rule=RULE, file='s_1a2b3c4d', at='2026-03-15T10:00:00+08:00'):
    """A rule file as another program leaves it: no version is known, its own time counts."""
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f'{file}.rule.json'
    path.write_text(json.dumps(rule, ensure_ascii=False), encoding='utf-8')
    os.utime(path, (datetime.fromisoformat(at).timestamp(),) * 2)
    return path


@pytest.fixture
def desk(tmp_path, monkeypatch):
    """Two accounts, a rule of one's own, and the results of the trades of ``ruleCheck.json``, which a test may change."""
    portfolio = tmp_path / 'portfolio'
    portfolio.mkdir()
    monkeypatch.setenv('PORTFOLIO_DIR', str(portfolio))
    monkeypatch.setenv('TRACKER_BACKTEST_DIR', str(tmp_path / 'backtest'))
    monkeypatch.setenv('TRACKER_STRATEGY_DIR', str(tmp_path / 'strategies'))
    for name in ('TRACKER_DEMO_MODE', 'TRACKER_QUOTE_SOURCE'):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)
    write_rule(tmp_path / 'strategies')
    build_ledger(portfolio, [opening(LONG, cash={'CNY': '1000'}, date='2026-03-02'), opening(STUDY, cash={'CNY': '1000'}, date='2026-03-02')])
    clock = FakeClock('2026-03-26 12:00')
    source = ScriptedSource(rates={'HKD': fx_rate('HKD', '0.92', at=clock.now()), 'USD': fx_rate('USD', '7', at=clock.now())})
    set_market_runtime(fake_runtime(clock, source))
    found = SimpleNamespace(tmp=tmp_path, portfolio=portfolio, clock=clock, source=source, results=[*results()], worked=[])

    def check_stock(market, rule, paper, profiles, *, within):
        found.worked.append(paper.ticker)
        result = next(result for result in found.results if result.paper.key == paper.key)
        if isinstance(result, Exception):
            raise result
        return result
    monkeypatch.setattr(service, 'papers', lambda records: [result.paper for result in found.results])
    monkeypatch.setattr(service, 'check_stock', check_stock)
    monkeypatch.setattr(service, '_market', lambda *about: SimpleNamespace(checks=(), coverage=None, raw=pd.DataFrame(index=pd.DatetimeIndex(['2026-03-25']))))
    service.forget()
    yield found
    service.forget()
    set_market_runtime(None)


def same(answer):
    return json.loads(json.dumps(answer, ensure_ascii=False))


def test_the_results_of_the_example_give_the_example_to_the_letter(desk):
    """What holds both contracts together: the records of the calculation and the file the page is built on."""
    assert same(service.check(OWN)) == json.loads(EXAMPLE)
    assert json.dumps(service.check(OWN), ensure_ascii=False, indent=1) == EXAMPLE


# -- what must hold in every answer (DESIGN 6.2) -----------------------------------------------------------

DEPARTED, WHOLE = ('bought', 'missed', 'late', 'early'), ('bought', 'missed', 'late', 'early', 'on_time', 'brief', 'due')
AMOUNTS = ('gross', 'fee', 'dividends', 'tax', 'net')


def total(amounts):
    """The sum as it is printed; None when one of them is unknown."""
    amounts = list(amounts)
    return None if None in amounts else sum(map(Decimal, amounts), Decimal(0))


def net(told):
    return total([told['gross'], '-' + (told['fee'] or '0'), told['dividends'], '-' + (told['tax'] or '0')])


def must_hold(answer):
    rows, bought, parts, whole = answer['rows'], answer['bought'], answer['total']['parts'], answer['total']
    for row in rows:
        if row['counted']:
            for told in (row['rule'], row['actual']):
                assert Decimal(told['net']) == net(told), row['id']
            assert Decimal(row['difference']) == Decimal(row['actual']['net']) - Decimal(row['rule']['net']), row['id']
            assert (row['difference_cny'] is None) == (row['reason'] is not None)
        else:
            assert {row['actual'][name] for name in ('event_id', 'day', 'price', *AMOUNTS)} == {None} and row['reason']
            assert {row['rule'][name] for name in AMOUNTS} | {row['difference'], row['difference_cny']} == {None}
        if row['rule']['decided'] is None:
            assert [row['rule'][name] for name in ('day', 'reason', 'because', 'seen', 'close')] == [None, None, [], [], None]
        else:
            assert row['rule']['because'] and row['rule']['close']
    for told in bought:
        assert Decimal(told['cost']) == (Decimal(told['shares']) * Decimal(told['price'])).quantize(Decimal('.01'), 'ROUND_HALF_UP') + Decimal(told['fee'] or 0)
        for part in told['parts']:
            fee = Decimal(part['fee'] or 0)
            assert Decimal(part['net']) == (net(part) if part['kind'] != 'rule' else Decimal(part['gross']) + fee + Decimal(part['dividends']))
        end = Decimal(told['rule']['cost']) if told['why'] == 'late' else sum((Decimal(part['net']) for part in told['parts']), Decimal(0))
        assert Decimal(told['result']) == end - Decimal(told['cost']) and (told['rule'] is None) == (told['why'] != 'late')
    ids = [told['id'] for told in (*rows, *bought, *answer['not_bought'])]
    assert len(ids) == len(set(ids))
    figures = [stock for stock in answer['stocks'] if not stock['skipped'] and stock['departed'] is not None]
    if figures:
        for name in WHOLE[1:]:
            assert total(row['difference_cny'] for row in rows if row['counted'] and row['status'] == name) == total([parts[name]['difference_cny']])
        assert total(told['result_cny'] for told in bought) == total([parts['bought']['difference_cny']])
        for name, of in (('departed', DEPARTED), ('difference', WHOLE)):
            assert total([whole[name + '_cny']]) == total(parts[part]['difference_cny'] for part in of) == total(stock[name + '_cny'] for stock in figures)
            for line in whole['by_currency']:
                assert Decimal(line[name]) == total(stock[name] for stock in figures if stock['currency'] == line['currency'])
    else:
        assert whole['departed_cny'] is None and whole['difference_cny'] is None and whole['by_currency'] == []
        assert {part['difference_cny'] for part in parts.values()} == {None}
    assert (whole['departed_cny'] is None or whole['difference_cny'] is None) == (whole['reason'] is not None)
    assert all(stock['reason'] for stock in answer['stocks'] if stock['departed_cny'] is None)
    first = answer['first']
    places = {'sale': [row for row in rows if row['counted'] and row['status'] in ('missed', 'late', 'early')], 'buy': bought}
    assert (first is None) == (not places['sale'] and not bought)
    if first:
        assert first['kind'] == ('sale' if places['sale'] else 'buy')
        assert (first['day'], first['id']) == min((told['day'], told['id']) for told in places[first['kind']])
    counts = answer['counts']
    assert counts['before_rule'] <= sum(parts[name]['count'] for name in DEPARTED) and len(answer['not_bought']) == min(counts['not_bought'], 200)
    if answer['purchases'] is not None:
        assert sum(answer['purchases'].values()) <= counts['purchases']
        assert (answer['purchases']['late'], answer['purchases']['not_asked']) == tuple(
            sum((told['why'] == 'late') == late for told in bought) for late in (True, False))
    skipped = {stock['ticker'] for stock in answer['stocks'] if stock['skipped']}
    for part in ('rows', 'bought', 'not_bought', 'not_judged', 'later'):
        assert skipped.isdisjoint(row['ticker'] for row in answer[part])
        assert {row['account'] for row in answer[part]} <= {*answer['accounts'], None}


def asked(**question):
    answer = same(service.check(OWN, **question))
    must_hold(answer)
    return answer


def test_an_account_is_chosen_with_its_own_rows_purchases_and_signals(desk):
    answer, everything = asked(account=STUDY), asked()
    assert answer['account'] == STUDY and answer['accounts'] == [LONG, STUDY]
    for part in ('rows', 'bought', 'not_bought', 'later'):
        assert answer[part] == [row for row in everything[part] if row['account'] == STUDY]
    assert [stock['ticker'] for stock in answer['stocks']] == ['SHA:609999', 'SHE:309999', 'SHA:609998']
    assert [(row['ticker'], row['account']) for row in answer['not_judged']] == [('SHA:609999', STUDY)]
    assert (answer['counts']['purchases'], answer['counts']['judged']) == (4, 4)
    assert answer['purchases'] == {'asked': 2, 'late': 1, 'not_asked': 1, 'back': 0, 'unknown': 0}
    assert asked(account=LONG)['purchases'] == {'asked': 2, 'late': 0, 'not_asked': 0, 'back': 1, 'unknown': 0}


def test_the_period_chooses_purchases_by_their_day_and_names_the_older_ones_that_wait(desk):
    desk.clock.set('2026-06-10 12:00')           # three months back is 2026-03-11
    answer = asked(range_key='3m')
    assert (answer['range'], answer['from']) == ('3m', '2026-03-11')
    assert [row['id'] for row in answer['rows']] == ['SHA:609999|a3|1'] and [row['event_id'] for row in answer['bought']] == ['a3', 'b2']
    assert [stock['ticker'] for stock in answer['stocks']] == ['SHA:609999', 'SHE:309999'], 'the others were bought before'
    assert answer['not_judged'] == [], 'a beginning belongs to the whole history only'
    assert (answer['counts']['purchases'], answer['counts']['judged'], answer['counts']['holding']) == (2, 2, 1)
    assert answer['counts']['older'] == 1, 'a1 is still to be sold; the rule has bought b3 back'
    assert [row['signal'] for row in answer['not_bought']] == ['2026-03-17'], 'a signal has a day of its own'
    assert answer['first'] == {'kind': 'buy', 'id': 'SHA:609999|a3', 'day': '2026-03-13'}
    assert asked(range_key='3m', account=STUDY)['counts']['older'] == 0
    assert asked(range_key='3m', skip=['SHA:609999'])['counts']['older'] == 0


def test_a_stock_that_is_left_out_keeps_its_figures_and_is_nowhere_else(desk):
    everything = asked()
    answer = asked(skip=['SHA:609999', 'SHA:000000'])
    assert [stock['skipped'] for stock in answer['stocks']] == [True, False, False, False]
    assert [{**stock, 'skipped': False} for stock in answer['stocks']] == everything['stocks']
    assert (answer['total']['departed_cny'], answer['total']['difference_cny']) == ('-487.30', '-737.17')
    assert answer['proof'] == {'checked': 3, 'withheld': 0} and answer['later'] == []
    nothing = asked(skip=[stock['ticker'] for stock in everything['stocks']])
    assert (nothing['total']['reason'], nothing['to'], nothing['counts']['judged']) == ('股票都去掉了', None, 0)
    assert len(nothing['stocks']) == 4


def test_another_choice_comes_from_memory_and_a_change_is_worked_out_again(desk):
    service.check(OWN)
    assert sorted(desk.worked) == ['HKG:09999', 'SHA:609998', 'SHA:609999', 'SHE:309999']
    desk.worked.clear()
    for question in ({}, {'range_key': '3m'}, {'account': LONG}, {'skip': ['SHA:609998']}):
        service.check(OWN, **question)
    write_rule(desk.tmp / 'strategies', {**RULE, 'name': '另一个名字', 'position_pct': 50})
    service.check(OWN)
    assert desk.worked == [], 'a new name asks for the same'
    write_rule(desk.tmp / 'strategies', {**RULE, 'stop_pct': 8})
    service.check(OWN)
    assert len(desk.worked) == 4
    from core import account_profiles
    account_profiles.save(LONG, {'a_share': {'commission_rate': '0.0001', 'commission_min': '0', 'waive_minimum': True}})
    service.check(OWN)
    assert len(desk.worked) == 8, 'another fee'
    from tests.fakes import book
    from core.ledger import Ledger
    book(Ledger(desk.portfolio / 'ledger.sqlite3'), [{'kind': 'deposit', 'date': '2026-03-20', 'account': LONG, 'currency': 'CNY', 'amount': '1'}])
    service.check(OWN)
    assert len(desk.worked) == 12, 'another record'
    desk.clock.set('2026-03-26 18:00')           # the day's session is over: its prices are missing now
    service.check(OWN)
    assert len(desk.worked) == 16


def test_the_results_of_the_last_eight_rules_are_kept(desk):
    for number in range(9):
        write_rule(desk.tmp / 'strategies', {**RULE, 'stop_pct': 5 + number}, file=f'own{number}')
        service.check(f'custom:own{number}')
    desk.worked.clear()
    service.check('custom:own1')
    assert desk.worked == []
    service.check('custom:own0')
    assert len(desk.worked) == 4


def changed(desk, ticker, **to):
    """The same results with another one for ``ticker``."""
    service.forget()
    desk.results = [replace(result, **to) if result.paper.ticker == ticker else result for result in desk.results]


def in_dollars(desk, ticker='SHE:309999'):
    paper = next(result.paper for result in desk.results if result.paper.ticker == ticker)
    changed(desk, ticker, paper=replace(paper, currency='USD', market='us'))


def test_every_currency_has_its_own_sum_and_the_whole_is_in_cny(desk):
    in_dollars(desk)
    answer = asked()
    assert answer['total']['by_currency'] == [{'currency': 'CNY', 'departed': '-62.46', 'difference': '-488.74'},
                                              {'currency': 'USD', 'departed': '-487.30', 'difference': '-487.30'}]
    row = next(row for row in answer['rows'] if row['id'] == 'SHE:309999|b3|1')
    assert (row['currency'], row['difference'], row['difference_cny'], row['reason']) == ('USD', '512.44', '3587.08', None)
    assert answer['total']['departed_cny'] == '-3473.56'


def test_without_a_rate_the_sums_in_cny_are_unknown_and_the_others_stay(desk):
    in_dollars(desk)
    desk.source.rates = {}
    answer, reason = asked(), '没有可用的 USD 汇率'
    whole = answer['total']
    assert (whole['departed_cny'], whole['difference_cny'], whole['reason']) == (None, None, reason)
    assert whole['by_currency'][1] == {'currency': 'USD', 'departed': '-487.30', 'difference': '-487.30'}
    assert (whole['parts']['late']['difference_cny'], whole['parts']['late']['count']) == (None, 1)
    assert whole['parts']['on_time']['difference_cny'] == '-426.28', 'no foreign stock is in this part'
    assert {row['reason'] for row in answer['rows'] if row['ticker'] == 'SHE:309999'} == {reason}
    assert answer['bought'][1]['result'] == '-650.01' and answer['bought'][1]['result_cny'] is None and answer['bought'][1]['reason'] == reason
    stock = answer['stocks'][1]
    assert (stock['departed'], stock['departed_cny'], stock['reason']) == ('-487.30', None, reason)
    assert asked(skip=['SHE:309999'])['total']['reason'] is None


def test_the_rate_is_asked_for_only_when_a_foreign_stock_was_judged(desk):
    asked()
    assert desk.source.fx_calls == [], 'the Hong Kong stock of the example is withheld'


def rows_of(desk, ticker):
    return next(result for result in desk.results if result.paper.ticker == ticker).rows


def test_a_thing_he_did_counts_once_whatever_purchases_it_was_for(desk):
    """Two purchases sold late in one order, and two whose sale the rule asked for on one day: one thing each."""
    late, missed = rows_of(desk, 'SHE:309999')
    twin, other = replace(late.buy, id='b9'), replace(missed.buy, id='b8')
    rows = (late, replace(late, buy=twin), replace(late, buy=replace(late.buy, id='b7'), status='on_time'),
            missed, replace(missed, buy=other), replace(missed, buy=other, number=2, asked=replace(missed.asked, day='2026-03-11')))
    changed(desk, 'SHE:309999', rows=rows, bought=(), verdicts={})
    counts = {name: part['count'] for name, part in asked()['total']['parts'].items()}
    assert counts == {'bought': 1, 'missed': 3, 'late': 1, 'early': 1, 'on_time': 3, 'brief': 0, 'due': 0}


def test_every_status_goes_into_its_own_part(desk):
    late, missed = rows_of(desk, 'SHE:309999')
    due = replace(missed, buy=replace(missed.buy, id='b5'), status='due', again=None, asked=replace(missed.asked, decided='2026-03-25', day=None, price=None),
                  day='2026-03-25', sessions=None, actual=missed.rule, difference=Decimal(0))
    changed(desk, 'SHE:309999', rows=(late, replace(missed, status='brief'), due))
    answer = asked()
    parts = answer['total']['parts']
    assert (parts['brief'], parts['due']) == ({'count': 1, 'difference_cny': '512.44'}, {'count': 1, 'difference_cny': '0.00'})
    told = next(row for row in answer['rows'] if row['status'] == 'due')
    assert (told['rule']['decided'], told['rule']['day'], told['day'], told['sessions']) == ('2026-03-25', None, '2026-03-25', None)
    assert answer['total']['departed_cny'] == '-1062.20' and answer['total']['difference_cny'] == '-976.04'


def test_what_the_rule_asked_for_is_told_in_words(desk):
    exits = [*RULE['exits'], {'rule': 'compare', 'left': CLOSE, 'op': '<', 'right': {'indicator': 'sma', 'period': 20, 'times': 0.97}},
             {'rule': 'compare', 'left': {'indicator': 'rsi', 'period': 14, 'offset': 1}, 'op': '<', 'right': 30}]
    write_rule(desk.tmp / 'strategies', {**RULE, 'exits': exits, 'stop_pct': 8, 'target_pct': 12.5, 'trailing_pct': 6, 'max_hold_days': 20})
    late, missed = rows_of(desk, 'SHE:309999')
    by = lambda reason: replace(late, buy=replace(late.buy, id=reason), asked=replace(late.asked, reason=reason, conditions=()))      # noqa: E731
    signal = replace(late, asked=replace(late.asked, seen=(('SMA 20', Decimal('9.5234999')), ('RSI 14', Decimal('28')))))
    changed(desk, 'SHE:309999', rows=(signal, *map(by, ('stop', 'target', 'trailing', 'max_hold'))))
    rows = {row['rule']['reason']: row['rule'] for row in asked()['rows'] if row['ticker'] == 'SHE:309999'}
    assert {reason: rule['because'] for reason, rule in rows.items()} == {
        'signal': ['卖出条件 1：收盘价小于 9.5'], 'stop': ['止损 8%'], 'target': ['止盈 12.5%'], 'trailing': ['从最高点回落 6%'], 'max_hold': ['持有满 20 个交易日']}
    assert rows['signal']['seen'] == [{'label': '20 日均线', 'value': '9.523'}, {'label': '14 日 RSI', 'value': '28'}], 'the names the condition has'


def test_the_base_of_a_level_and_the_splits_are_told(desk):
    late, missed = rows_of(desk, 'SHE:309999')
    split = (('2026-03-10', Decimal('1.8')),)
    changed(desk, 'SHE:309999', rows=(late, replace(missed, own=('2026-03-06', Decimal('9.35')), splits=split)))
    rows = {row['status']: row for row in asked()['rows'] if row['ticker'] == 'SHE:309999'}
    assert (rows['late']['rule']['own'], rows['late']['splits']) == (None, [])
    assert (rows['missed']['rule']['own'], rows['missed']['splits']) == ({'day': '2026-03-06', 'price': '9.35'}, [{'day': '2026-03-10', 'ratio': '1.8'}])


@pytest.mark.parametrize('reason, anchor, level', [('stop', '10.10', '9.29'), ('target', '10.10', '10.61'), ('trailing', '10.4', '9.56')])
def test_the_price_of_a_level_is_worked_out_from_where_it_counts(desk, reason, anchor, level):
    """On the tick, as the order has it: a stop and a trailing line downwards, a target upwards."""
    write_rule(desk.tmp / 'strategies', {**RULE, 'stop_pct': 8, 'target_pct': 5, 'trailing_pct': 8})
    late, missed = rows_of(desk, 'SHE:309999')
    changed(desk, 'SHE:309999', rows=(replace(late, asked=replace(late.asked, reason=reason, conditions=(), anchor=Decimal(anchor))), missed))
    rows = {row['status']: row['rule'] for row in asked()['rows'] if row['ticker'] == 'SHE:309999'}
    assert rows['late']['level'] == level and rows['missed']['level'] is None, 'a condition has none'


def test_a_ready_rule_that_only_sells_is_laid_over_the_trades(desk):
    answer = same(service.check('ready:stop_8'))
    assert answer['rule'] == {'id': 'ready:stop_8', 'kind': 'ready', 'name': '亏 8% 就走', 'sentence': '亏 8% 止损。', 'saved_at': None,
                              'judges_entry': False, 'entry_reason': '这条规则没有买入条件，只核对卖出'}
    assert answer['purchases'] is None and [stock['ticker'] for stock in answer['stocks']]


def test_prices_with_a_warning_count_and_say_so(desk, monkeypatch):
    """A gap in the bars counts as a halt: the figures stay and the warning goes with them. How far the prices reach is told elsewhere."""
    said = [SimpleNamespace(id='sessions', status='warn', text='缺 2 个交易日'), SimpleNamespace(id='fresh', status='warn', text='只到 2026-03-25'),
            SimpleNamespace(id='moves', status='pass', text='没有异常')]
    monkeypatch.setattr(service, '_market', lambda paper, *about: SimpleNamespace(checks=said, coverage=None, raw=pd.DataFrame(index=pd.DatetimeIndex(['2026-03-25']))))
    changed(desk, 'SHE:309999', problem=Problem('failed'), rows=(), bought=(), not_bought=(), verdicts={}, checked=0)
    stocks = {stock['ticker']: stock for stock in asked()['stocks']}
    assert {ticker: stock['doubt'] for ticker, stock in stocks.items()} == {
        'SHA:609999': '缺 2 个交易日', 'SHA:609998': '缺 2 个交易日', 'SHE:309999': None, 'HKG:09999': None}, 'only where there is a figure'
    assert stocks['SHA:609998']['difference'] is not None


def test_trades_of_the_snapshots_are_marked_and_have_no_id_of_the_ledger(desk):
    late, missed = rows_of(desk, 'SHE:309999')
    result = next(result for result in desk.results if result.paper.ticker == 'SHE:309999')
    buy, sale = replace(late.buy, id=f'snapshot:{STUDY}:2026-03-03:0', fee=None, estimated=True), replace(result.paper.sales[0], id='snapshot:x', fee=None, estimated=True)
    without = lambda side: replace(side, fee=None, net=side.net + side.fee)      # noqa: E731
    row = replace(late, buy=buy, sale_id=sale.id, rule=without(late.rule), actual=without(late.actual), difference=Decimal('-350.00'))
    changed(desk, 'SHE:309999', paper=replace(result.paper, buys=(buy, *result.paper.buys[1:]), sales=(sale,)), rows=(row, missed),
            verdicts={**result.verdicts, buy.id: 'asked'})
    answer = asked()
    told = next(row for row in answer['rows'] if row['status'] == 'late')
    assert (told['estimated'], told['buy']['event_id'], told['actual']['event_id']) == (True, None, None)
    assert (told['rule']['fee'], told['actual']['fee'], told['difference']) == (None, None, '-350.00')
    assert answer['counts']['estimated'] == 2 and sum(row['estimated'] for row in answer['rows']) == 1


def test_a_beginning_that_was_followed_has_neither_day_nor_price_nor_tax(desk):
    late, missed = rows_of(desk, 'SHE:309999')
    result = next(result for result in desk.results if result.paper.ticker == 'SHE:309999')
    buy = Buy(f'beginning:{STUDY}', STUDY, '2026-03-03', Decimal(1000), None, None)
    row = replace(late, buy=buy, rule=replace(late.rule, tax=None), actual=replace(late.actual, tax=None))
    changed(desk, 'SHE:309999', paper=replace(result.paper, buys=(buy, *result.paper.buys[1:])), rows=(row, missed))
    answer = asked()
    told = next(row for row in answer['rows'] if row['status'] == 'late')
    assert told['buy'] == {'event_id': None, 'day': None, 'quantity': '1000', 'price': None, 'taken': None}
    assert (told['rule']['tax'], told['actual']['tax']) == (None, None)
    assert (answer['counts']['purchases'], answer['counts']['judged']) == (7, 6), 'followed, and no purchase'


def test_shares_nobody_asked_for_are_counted_by_the_splits_of_their_own_account(desk):
    """Both accounts booked the same split, one of them a day later: it is one split for each."""
    result = next(result for result in desk.results if result.paper.ticker == 'SHA:609999')
    first, second = (('2026-03-18', Decimal(3)),), (('2026-03-19', Decimal(3)),)
    changed(desk, 'SHA:609999', paper=Booked(**{**vars(result.paper), 'splits': first + second}, splits_of={LONG: first, STUDY: second}))
    row = next(row for row in asked()['rows'] if not row['counted'])
    assert (row['account'], row['rule']['day'], row['shares']) == (STUDY, '2026-03-16', {'rule': '100', 'actual': '300'})


def test_a_stock_of_which_nothing_was_judged_has_no_figure_and_says_why(desk):
    """Its only shares are of the beginning, or were bought after the last close."""
    result = next(result for result in desk.results if result.paper.ticker == 'SHA:609998')
    begun = Buy(f'beginning:{STUDY}', STUDY, '2026-03-06', Decimal(300), None, None)
    nothing = dict(rows=(), bought=(), not_bought=(), verdicts={}, holding=(), checked=0)
    changed(desk, 'SHA:609998', paper=replace(result.paper, buys=(begun,), sales=()), refused=((begun, Problem('opening_levels', {'levels': 'stop,max_hold'})),), **nothing)
    stock = next(stock for stock in asked()['stocks'] if stock['ticker'] == 'SHA:609998')
    assert (stock['departed'], stock['difference_cny']) == (None, None)
    assert stock['reason'] == '记录开始时就有的，不知道哪天、多少钱买的；这条规则的止损、最长持有要从买入那天算起'
    new = Buy('new', STUDY, '2026-03-26', Decimal(300), Decimal(9), Decimal(5))
    changed(desk, 'SHA:609998', paper=replace(result.paper, buys=(new,), sales=()), refused=(), later=(('buy', new),), **nothing)
    answer = asked()
    assert next(stock for stock in answer['stocks'] if stock['ticker'] == 'SHA:609998')['reason'] == '买入都在最近一个收盘价之后，要等收盘价出来'
    assert {'ticker': 'SHA:609998', 'name': '示例食品', 'account': STUDY, 'day': '2026-03-26', 'side': 'buy', 'quantity': '300'} in answer['later']
    assert (answer['counts']['purchases'], answer['counts']['judged']) == (8, 5)
    alone = [stock['ticker'] for stock in answer['stocks'] if stock['ticker'] != 'SHA:609998']
    assert asked(skip=alone)['total']['reason'] == '买入都在最近一个收盘价之后，要等收盘价出来'


def test_nothing_booked_and_nothing_judged_have_their_reasons(desk):
    desk.results = [replace(result, problem=Problem('failed'), rows=(), bought=(), not_bought=(), refused=(), later=(), verdicts={}, checked=0) for result in desk.results]
    answer = asked()
    assert answer['total']['reason'] == '没有一批持股能核对，原因在最下面' and answer['first'] is None
    assert [row['reason'] for row in answer['not_judged']] == ['这只股票这次没有算成，其他股票不受影响'] * 4
    assert [row['account'] for row in answer['not_judged']] == [None, None, STUDY, LONG], 'two accounts hold the first two'
    desk.results = []
    service.forget()
    answer = asked()
    assert (answer['total']['reason'], answer['stocks'], answer['to']) == ('这段时间没有买入', [], None)


def test_the_two_ways_that_disagree_are_counted(desk):
    changed(desk, 'SHE:309999', problem=Problem('two_ways'), rows=(), bought=(), verdicts={}, checked=2)
    assert asked()['proof'] == {'checked': 5, 'withheld': 1}


def test_funds_outside_the_exchange_are_named(desk):
    from core.ledger import Ledger
    from tests.fakes import book
    book(Ledger(desk.portfolio / 'ledger.sqlite3'), [{'kind': 'fund_value', 'date': '2026-03-20', 'account': LONG, 'amount': '500'}])
    assert [asked(**question)['funds'] for question in ({}, {'account': LONG}, {'account': STUDY})] == [True, True, False]


# -- the rules ---------------------------------------------------------------------------------------------

def shape(value):
    """Keys and types, in order; a list by its first entry."""
    if isinstance(value, dict):
        return {key: shape(inner) for key, inner in value.items()}
    return [shape(value[0])] if isinstance(value, list) and value else type(value).__name__


@pytest.fixture
def dated(desk, monkeypatch):
    """The rules' library, whose versions are made at the time that is set."""
    from backtesting.strategies import library
    (desk.tmp / 'strategies' / 's_1a2b3c4d.rule.json').unlink()
    now = SimpleNamespace(text='2026-03-01T10:00:00+08:00')
    monkeypatch.setattr(library, '_now', lambda: now.text)
    kept = library.open_library()

    def save(at, rule, strategy_id=None):
        now.text = at
        body = {'kind': 'rule', 'rule': rule}
        file = kept.create(rule['name'], body) if strategy_id is None else kept.save(strategy_id, body, kept.read(strategy_id)['sha256'])
        return file['id']
    return save


def saved_at(rule_id):
    return next(rule['saved_at'] for rule in service.rules()['rules'] if rule['id'] == rule_id)


def test_a_rule_is_as_old_as_what_it_asks_for(dated):
    rule_id = dated('2026-03-01T10:00:00+08:00', RULE)
    assert saved_at(rule_id) == '2026-03-01'
    dated('2026-03-10T10:00:00+08:00', {**RULE, 'name': '跌破走人', 'position_pct': 30}, rule_id)
    assert saved_at(rule_id) == '2026-03-01', 'a new name and another position size ask for the same'
    dated('2026-03-14T20:30:00-05:00', {**RULE, 'stop_pct': 8}, rule_id)
    assert saved_at(rule_id) == '2026-03-15', 'the day in Shanghai'
    dated('2026-03-20T10:00:00+08:00', RULE, rule_id)
    assert saved_at(rule_id) == '2026-03-20', 'it asked for something else in between'
    assert service.check(rule_id)['rule']['saved_at'] == '2026-03-20'


def test_a_rule_file_that_was_written_elsewhere_is_as_old_as_the_file(desk, dated):
    rule_id = dated('2026-03-01T10:00:00+08:00', RULE)
    file = rule_id.split(':')[1]
    write_rule(desk.tmp / 'strategies', {**RULE, 'max_hold_days': 20}, file=file, at='2026-03-18T23:59:00+08:00')
    assert saved_at(rule_id) == '2026-03-18'
    write_rule(desk.tmp / 'strategies', {**RULE, 'name': '改了名字'}, file=file, at='2026-03-19T10:00:00+08:00')
    assert saved_at(rule_id) == '2026-03-01'


def test_what_came_before_the_rule_goes_by_the_day_of_the_decision(desk):
    """Bought on 3 March, the rule kept on the 6th, its sale decided at that day's close: he had the rule."""
    write_rule(desk.tmp / 'strategies', at='2026-03-06T10:00:00+08:00')
    answer = asked()
    assert {row['status'] for row in answer['rows'] if row['before_rule']} == {'early'}, 'his sale of 5 March'
    assert not any(row['before_rule'] for row in answer['bought']) and answer['counts']['before_rule'] == 1
    write_rule(desk.tmp / 'strategies', at='2026-03-07T10:00:00+08:00')
    assert asked()['counts']['before_rule'] == 4
    ready = same(service.check('template:sma'))
    assert ready['rule']['saved_at'] is None and ready['counts']['before_rule'] == 0


def test_the_list_of_rules_has_the_shape_of_the_example(desk):
    example = json.loads((FIXTURES / 'ruleCheckRules.json').read_text('utf8'))
    write_rule(desk.tmp / 'strategies', {'version': 2, 'name': '拿着', 'entry': {'rule': 'always'}, 'exits': []}, file='hold', at='2026-03-20T10:00:00+08:00')
    answer = same(service.rules())
    rules = {rule['id']: rule for rule in answer['rules']}
    assert [rule['id'] for rule in answer['rules']][:8] == [
        'custom:hold', OWN, 'ready:stop_8', 'ready:stop_8_trail_12', 'ready:below_sma_20', 'ready:below_low_10', 'template:hold', 'template:sma'], \
        'the one changed last first, then the ready ones, first those that only sell'
    for rule in example['rules']:
        assert rules[rule['id']] == rule
    assert rules['custom:hold']['reason'] == '这条规则从来不要求卖出，没有可以核对的'
    assert [(rules[f'ready:{name}'][key]) for name in ('stop_8', 'stop_8_trail_12', 'below_sma_20', 'below_low_10') for key in ('name', 'sentence')] == [
        '亏 8% 就走', '亏 8% 止损。', '亏 8% 就走，赚了也别全还回去', '亏 8% 止损；从买入后的最高价回落 12% 卖出。',
        '跌破 20 日均线就走', '收盘价小于 20 日均线时卖出。', '跌破前 10 日最低价就走', '收盘价小于前 10 日最低价时卖出。']
    assert answer['default'] == OWN and 'template:monthly' not in rules, 'the newest one that can be used; a method without a rule is none'
    assert list(answer) == list(example) and all(list(rule) == list(example['rules'][0]) for rule in answer['rules'])


def test_files_that_are_no_rule_are_not_listed(desk):
    folder = desk.tmp / 'strategies'
    (folder / 'broken.rule.json').write_text('{"version": 2, "entry": 1}', 'utf8')
    (folder / 'code.py').write_text('from backtesting.write import *\n', 'utf8')
    assert [rule['id'] for rule in service.rules()['rules'] if rule['kind'] == 'own'] == [OWN]
    with pytest.raises(service.RuleUnusable) as error:
        service.check('custom:broken')
    assert error.value.reason and error.value.reason != '没有这条规则，可能已经删掉了', 'it is there, and the reason is what is wrong with it'
    for rule_id in ('custom:code', 'custom:gone', 'template:monthly', 'template:x', 'ready:x', 'stop_8', 'mine', 'ma_cross', '', 'custom:' + OWN):
        with pytest.raises(service.RuleUnknown):
            service.check(rule_id)
    for rule_id in ('template:hold',):
        with pytest.raises(service.RuleUnusable, match='从来不要求卖出'):
            service.check(rule_id)


def test_the_list_says_whether_there_is_anything_to_check(desk, monkeypatch):
    assert service.rules()['booked'] is True
    desk.results = []
    assert service.rules()['booked'] is False

    def unreadable(*about):
        raise service.trade_review.ReviewUnavailable('…')
    monkeypatch.setattr(service.trade_review, 'load_records', unreadable)
    assert service.rules()['booked'] is True, 'nobody can say now, and the check has the reason'


def test_the_default_of_a_demo_and_of_an_owner_without_rules(desk, monkeypatch):
    (desk.tmp / 'strategies' / 's_1a2b3c4d.rule.json').unlink()
    assert service.rules()['default'] is None
    monkeypatch.setenv('TRACKER_DEMO_MODE', '1')
    assert service.rules()['default'] == 'template:sma'


# -- the prices the stocks need ----------------------------------------------------------------------------

BARS = [*PRE, *FIRST]
BANK = 'SHA:600000'


def keep(ticker, rows, begin=None, end=None, at='2026-03-13T18:00:00+08:00', actions=(), lot=1):
    """Bars as a finished download leaves them: the days asked for, the events, and when it was."""
    from backtesting.data.store import DataStore
    from backtesting.data.symbols import resolve
    store, symbol = DataStore(), resolve(ticker).ticker
    frame = bars(*rows).assign(amount=lambda made: made['close'] * 1e6 * lot)
    begin, end = begin or rows[0][0], end or rows[-1][0]
    store.save_daily(symbol, frame, '', at)
    store.record_download(symbol, '', begin, end, at, 'test')
    if actions is not None:
        store.save_actions(symbol, begin, end, actions, fetched_at=at, answered=['test'])
    return store


@pytest.fixture
def ledger_desk(desk, monkeypatch):
    """The trades of the ledger on stored bars, nothing stood in."""
    monkeypatch.undo()
    for name, value in (('PORTFOLIO_DIR', desk.portfolio), ('TRACKER_BACKTEST_DIR', desk.tmp / 'backtest'), ('TRACKER_STRATEGY_DIR', desk.tmp / 'strategies')):
        monkeypatch.setenv(name, str(value))
    monkeypatch.setenv('TRACKER_NAME_LOOKUP', '0')
    monkeypatch.chdir(desk.tmp)

    def no_network(*args, **kwargs):
        raise AssertionError('the rule check goes to the network')
    for name in ('connect', 'connect_ex'):
        monkeypatch.setattr(socket.socket, name, no_network)
    monkeypatch.setattr(socket, 'getaddrinfo', no_network)
    desk.clock.set('2026-03-13 20:00')
    desk.seen = {}
    good = service.check_stock

    def seen(market, rule, paper, profiles, *, within):
        desk.seen[paper.ticker] = market
        return good(market, rule, paper, profiles, within=within)
    monkeypatch.setattr(service, 'check_stock', seen)

    def buy(*tickers, day='2026-03-03', account=LONG):
        from core.ledger import Ledger
        from tests.fakes import book, trade
        currency = lambda ticker: {'HKG': 'HKD', 'NAS': 'USD'}.get(ticker[:3], 'CNY')      # noqa: E731
        book(Ledger(desk.portfolio / 'ledger.sqlite3'), [
            *({'kind': 'deposit', 'date': '2026-03-02', 'account': account, 'currency': currency(ticker), 'amount': '100000', 'fx_rate': '1'} for ticker in tickers),
            *(trade('buy', ticker, '100', '10.1', currency=currency(ticker), fee='5', account=account, date=day) for ticker in tickers)])
    desk.buy = buy
    return desk


def files(folder):
    return {path: path.read_bytes() for path in folder.rglob('*') if path.is_file()}


SMA = 'template:sma'                             # 20 sessions, 25 with the few it adds


def test_a_stock_without_prices_is_named_with_the_day_they_are_needed_from(ledger_desk):
    ledger_desk.buy(BANK)
    answer = same(service.check(OWN))
    must_hold(answer)
    assert [row['reason'] for row in answer['not_judged']] == ['还没有存过它的行情']
    assert answer['quotes'] == {'behind': [{'ticker': BANK, 'last_day': None}], 'update': {'tickers': [BANK], 'start': '2026-02-14'}}
    assert not (ledger_desk.tmp / 'backtest').exists(), 'nothing is created by looking'
    assert service.check(SMA)['quotes']['update']['start'] == '2026-01-09', 'the rule needs 25 sessions before the purchase'


def test_prices_that_are_all_there_ask_for_nothing(ledger_desk):
    ledger_desk.buy(BANK)
    keep(BANK, BARS)
    before = files(ledger_desk.tmp)
    answer = same(service.check(OWN))
    must_hold(answer)
    assert answer['quotes'] == {'behind': [], 'update': None} and answer['to'] == answer['to_oldest'] == '2026-03-13'
    assert ledger_desk.seen[BANK].raw.index[0].strftime('%Y-%m-%d') == '2026-03-02', 'one bar of warm-up, as the rule needs'
    assert files(ledger_desk.tmp) == before


def test_prices_that_end_early_are_used_and_asked_for(ledger_desk):
    ledger_desk.buy(BANK)
    keep(BANK, BARS[:-2], end='2026-03-11', at='2026-03-11T18:00:00+08:00')
    answer = same(service.check(OWN))
    assert answer['to'] == '2026-03-11' and answer['not_judged'] == [] and answer['total']['departed_cny'] == '0.00'
    assert answer['quotes'] == {'behind': [{'ticker': BANK, 'last_day': '2026-03-11'}], 'update': {'tickers': [BANK], 'start': None}}
    keep(BANK, BARS)
    answer = same(service.check(OWN))
    assert answer['quotes']['update'] is None and answer['to'] == '2026-03-13', 'worked out again when prices were stored'


def test_prices_that_begin_too_late_are_asked_for_from_the_day_needed(ledger_desk):
    ledger_desk.buy(BANK)
    keep(BANK, BARS)
    answer = same(service.check(SMA))
    assert [row['reason'] for row in answer['not_judged']] == ['第一次买入之前只有 6 天行情，这条规则要看 25 天']
    assert answer['quotes'] == {'behind': [{'ticker': BANK, 'last_day': '2026-03-13'}], 'update': {'tickers': [BANK], 'start': '2026-01-09'}}


def test_a_stock_listed_a_few_days_before_the_purchase_lacks_nothing(ledger_desk):
    ledger_desk.buy(BANK)
    keep(BANK, BARS, begin='2026-01-02').save_facts(BANK, {'listed': '2026-02-23'})
    answer = same(service.check(SMA))
    assert answer['not_judged'] == [] and answer['quotes']['update'] is None


def test_after_the_update_the_page_starts_nothing_is_missing_any_more(ledger_desk):
    """The day given in ``start`` is enough: the same question asks for nothing when its bars were fetched from there on."""
    ledger_desk.buy(BANK)
    start = service.check(SMA)['quotes']['update']['start']
    from backtesting.data.sessions import expected_sessions
    days = [day.strftime('%Y-%m-%d') for day in expected_sessions('CN', pd.Timestamp(start), pd.Timestamp('2026-03-13'))]
    keep(BANK, [(day, 10, 10.2, 9.9, 10) for day in days], begin=start)
    assert same(service.check(SMA))['quotes'] == {'behind': [], 'update': None}


def test_prices_without_their_dividends_and_prices_that_failed_their_check(ledger_desk):
    ledger_desk.buy(BANK, 'SHA:600004')
    keep(BANK, BARS, actions=None)
    keep('SHA:600004', BARS, lot=100)            # the volume is in lots
    answer = same(service.check(OWN))
    reasons = {row['ticker']: row['reason'] for row in answer['not_judged']}
    assert reasons[BANK] == '还没有存过它的行情' and reasons['SHA:600004'].startswith('行情核对没有通过：')
    assert answer['quotes']['behind'] == [{'ticker': BANK, 'last_day': None}]


def test_a_refusal_for_its_prices_does_not_speak_of_the_start_of_a_backtest(ledger_desk, monkeypatch):
    """The checks tell who runs a backtest from which day to start. Here there is no start to choose."""
    from backtesting.data import checks
    from core.texts import english, msg
    ledger_desk.buy(BANK)
    keep(BANK, BARS)
    text = msg('{text}要是你查过、确定是真实的涨跌，可以在“看数据”里这只股票下面确认。',
               text=checks._start_after(msg('{days}，价格超出了当天的涨跌停：', days='2026-03-04'), ['2026-03-04']))
    assert '开始回测' in text
    found = service._market

    def doubted(*args):
        market = found(*args)
        market.checks = [checks._check('moves', 'bad', text, ['2026-03-04'])]
        return market
    monkeypatch.setattr(service, '_market', doubted)
    [row] = service.check(OWN)['not_judged']
    assert row['reason'] == '行情核对没有通过：2026-03-04，价格超出了当天的涨跌停：要是你查过、确定是真实的涨跌，可以在“看数据”里这只股票下面确认。'
    assert english(row['reason']).isascii() is english(text).isascii() and 'backtest' not in english(row['reason'])


def test_only_codes_the_update_takes_are_asked_for(ledger_desk):
    """One it does not know would refuse all the others, on every visit; also when nothing at all is stored yet."""
    from backtesting.data.updates import update_tickers
    ledger_desk.buy(BANK, 'SHA:LX6101')
    for _ in range(2):
        answer = same(service.check(OWN))
        assert {row['ticker']: row['reason'] for row in answer['not_judged']} == {BANK: '还没有存过它的行情', 'SHA:LX6101': '这类代码没有行情可用'}
        assert answer['quotes']['behind'] == [{'ticker': BANK, 'last_day': None}] and update_tickers(answer['quotes']['update']['tickers']) == [BANK]
        keep('SHA:600004', BARS)


def test_one_stock_that_fails_leaves_the_others_and_the_log_says_little(ledger_desk, monkeypatch, caplog):
    from backtesting.data.symbols import SymbolError
    ledger_desk.buy(BANK, 'SHA:600004', 'SHA:600006', 'SHA:LX6101')
    for ticker in (BANK, 'SHA:600004', 'SHA:600006'):
        keep(ticker, BARS)
    good = service.check_stock

    def check_stock(market, rule, paper, profiles, *, within):
        if paper.ticker == 'SHA:600004':
            raise ZeroDivisionError(f'{paper.buys[0].quantity} shares of {paper.buys[0].account} at {paper.buys[0].price}')
        if paper.ticker == 'SHA:600006':
            raise SymbolError('x')
        return good(market, rule, paper, profiles, within=within)
    monkeypatch.setattr(service, 'check_stock', check_stock)
    answer = same(service.check(OWN))
    must_hold(answer)
    assert {row['ticker']: row['reason'] for row in answer['not_judged']} == {
        'SHA:600004': '这只股票这次没有算成，其他股票不受影响', 'SHA:600006': '这类代码没有行情可用', 'SHA:LX6101': '这类代码没有行情可用'}
    assert answer['counts']['judged'] == 1 and answer['total']['departed_cny'] == '-24.99' and answer['quotes']['update'] is None
    said = [record.getMessage() for record in caplog.records if record.name == service.__name__]
    assert said == ['the rule check of SHA:600004 failed: ZeroDivisionError']


def test_a_result_that_cannot_be_told_is_that_stock_s_own_failure(desk, caplog):
    changed(desk, 'SHE:309999', problem=Problem('a code nobody knows'))
    answer = asked()
    assert {row['ticker']: row['reason'] for row in answer['not_judged']}['SHE:309999'] == '这只股票这次没有算成，其他股票不受影响'
    assert answer['total']['departed_cny'] == '-62.46'


def test_fifty_stocks_are_updated_at_a_time_and_a_hundred_checked(ledger_desk, monkeypatch):
    tickers = [f'SHA:6010{number:02}' for number in range(55)]
    ledger_desk.buy(*tickers[:54])
    ledger_desk.buy(tickers[54], day='2026-03-05')
    quotes = service.check(OWN)['quotes']
    assert len(quotes['behind']) == 55 and quotes['update']['tickers'] == [tickers[54], *tickers[:49]], 'what was traded last comes first'
    monkeypatch.setattr(service, 'MOST', 3)
    answer = same(service.check(OWN))
    must_hold(answer)
    reasons = [row['reason'] for row in answer['not_judged']]
    assert reasons[:3] == ['还没有存过它的行情'] * 3 and reasons[3:] == ['一次最多核对 3 只股票，先看最近买卖过的'] * 52
    assert len(answer['quotes']['behind']) == 3 and len(answer['stocks']) == 55


# -- the routes --------------------------------------------------------------------------------------------

@pytest.fixture
def client(desk):
    from fastapi.testclient import TestClient
    from backend.main import app
    return TestClient(app, base_url='http://localhost', raise_server_exceptions=False)       # without the lifespan: no background job


def test_the_routes_answer_as_the_examples(client):
    answer = client.get('/api/rule-check', params={'rule': OWN})
    assert answer.status_code == 200 and answer.json() == json.loads(EXAMPLE)
    listed = client.get('/api/rule-check/rules').json()
    assert shape(listed) == shape(json.loads((FIXTURES / 'ruleCheckRules.json').read_text('utf8')))
    chosen = client.get('/api/rule-check', params={'rule': OWN, 'range': 'all', 'account': STUDY, 'skip': ' sha:609999 ,SHA:609998'}).json()
    assert {row['account'] for row in chosen['rows']} == {STUDY} and [stock['skipped'] for stock in chosen['stocks']] == [True, False, True]
    assert client.get('/api/rule-check', params={'rule': OWN, 'account': '', 'skip': ''}).json() == json.loads(EXAMPLE)


def test_every_refusal_has_its_status_and_a_text(client, monkeypatch):
    said = {}
    for name, params in {'no rule': {}, 'unknown rule': {'rule': 'custom:gone'}, 'never sells': {'rule': 'template:hold'},
                         'unknown account': {'rule': OWN, 'account': '没有的账户'}, 'range': {'rule': OWN, 'range': '2y'}}.items():
        answer = client.get('/api/rule-check', params=params)
        said[name] = (answer.status_code, answer.json()['detail'])
    assert {name: status for name, (status, _) in said.items()} == {'no rule': 422, 'unknown rule': 404, 'never sells': 422, 'unknown account': 404, 'range': 422}
    assert said['unknown rule'][1] == '没有这条规则，可能已经删掉了' and said['unknown account'][1] == '没有名为「没有的账户」的账户'
    assert said['never sells'][1] == '这条规则从来不要求卖出，没有可以核对的'
    from core import desk_store, trade_review

    def unreadable(*args, **kwargs):
        raise trade_review.ReviewUnavailable('账本正忙，请稍后重试')
    monkeypatch.setattr(trade_review, 'load_records', unreadable)
    answer = client.get('/api/rule-check', params={'rule': OWN})
    assert (answer.status_code, answer.json()['detail']) == (503, '账本正忙，请稍后重试')

    def damaged(*args, **kwargs):
        raise desk_store.DeskStoreError('x')
    monkeypatch.setattr(service, 'check', damaged)
    assert client.get('/api/rule-check', params={'rule': OWN}).status_code == 503


def chinese(value, path=''):
    """The places that still hold Chinese."""
    if isinstance(value, dict):
        return [found for key, inner in value.items() if not key.endswith('_original') for found in chinese(inner, f'{path}.{key}')]
    if isinstance(value, list):
        return [found for number, inner in enumerate(value) for found in chinese(inner, f'{path}[{number}]')]
    return [f'{path}: {value}'] if isinstance(value, str) and any('\u3400' <= letter <= '\u9fff' for letter in value) else []


def test_a_condition_has_its_number_only_beside_others():
    one, more = [{'version': 2, 'entry': {'rule': 'always'}, 'exits': RULE['exits'] * count} for count in (1, 2)]
    assert words.conditions(normalize_spec(one))[-1] == '收盘价小于 9.5' and words.conditions(normalize_spec(more))[-2:] == ['卖出条件 1：收盘价小于 9.5', '卖出条件 2：收盘价小于 9.5']


@pytest.mark.parametrize('kept, rule, called', [
    ('亏 8% 就走', {'stop_pct': 5}, '亏 5% 就走'), ('亏 8% 就走 2', {'stop_pct': 5}, '亏 5% 就走'), ('亏 8% 就走', {'stop_pct': 8}, '亏 8% 就走'),
    ('亏 8% 就走', {'stop_pct': 8, 'trailing_pct': 12}, '亏 8% 就走，赚了也别全还回去'), ('亏 8% 就走', {'stop_pct': 8, 'max_hold_days': 20}, '亏 8% 止损；持有满 20 个交易日卖出'),
    ('跌破 20 日均线就走', {'exits': [{'rule': 'compare', 'left': CLOSE, 'op': '<', 'right': {'indicator': 'sma', 'period': 60}}]}, '跌破 60 日均线就走'),
    ('我自己的止损', {'stop_pct': 5}, '我自己的止损'), ('亏 8% 就走，不等反弹', {'stop_pct': 5}, '亏 8% 就走，不等反弹')])
def test_a_name_the_program_made_follows_the_rule_and_one_of_his_stays(kept, rule, called):
    assert words.name_of(kept, normalize_spec({'version': 2, 'entry': {'rule': 'always'}, 'exits': [], **rule})) == called


def test_a_reason_that_stands_alone_on_the_page_begins_like_a_sentence():
    """Where nothing was judged the page shows ``total.reason`` by itself."""
    assert all(english(text)[0].isupper() for text in (words.NO_PURCHASES, words.ALL_SKIPPED, words.ALL_LATER, words.NOTHING_JUDGED))


def test_an_english_page_gets_english_and_only_what_people_wrote_stays(client):
    said = client.get('/api/rule-check', params={'rule': OWN}, headers={'X-Tracker-Language': 'en'}).json()
    left = [place for place in chinese(said) if not place.split(': ')[0].endswith(('.name', '.account')) and not place.startswith(('.accounts', '.not_bought[0].id'))]
    assert left == []
    assert said['rule']['sentence'].endswith('.') and said['rows'][1]['rule']['because'] == ['close is below 9.5']
    ready = client.get('/api/rule-check/rules', headers={'X-Tracker-Language': 'en'}).json()['rules']
    assert [place for rule in ready if rule['kind'] == 'ready' for place in chinese(rule)] == []


# -- the demos ---------------------------------------------------------------------------------------------

TODAY = '2026-12-23'


@pytest.fixture(scope='module', params=['demo zh', 'demo en', 'tour zh', 'tour en'])
def made(request, tmp_path_factory):
    """What ``make demo`` and ``make tour`` write, on a fixed day."""
    from create_demo import create_demo
    from create_large_demo import create_large_demo
    kind, language = request.param.split()
    folder = tmp_path_factory.mktemp('made') / 'portfolio'
    today = date.fromisoformat(TODAY)
    create_demo(folder, ledger=True, today=today, language=language) if kind == 'demo' else create_large_demo(folder, today=today, language=language)
    return folder, kind, language


@pytest.fixture
def shown(made, desk, monkeypatch):
    """The page of a demo: nothing stood in but the clock."""
    from core.market import demo_bars
    from core.market.sources_fake import FakeQuoteSource
    folder, kind, language = made
    monkeypatch.undo()
    for name, value in (('PORTFOLIO_DIR', folder), ('TRACKER_DEMO_MODE', '1'), ('TRACKER_BACKTEST_DIR', desk.tmp / 'backtest'), ('TRACKER_STRATEGY_DIR', desk.tmp / 'none')):
        monkeypatch.setenv(name, str(value))
    monkeypatch.chdir(desk.tmp)
    clock = FakeClock(f'{TODAY} 10:30')
    source = partial(FakeQuoteSource, now_fn=clock.now)
    monkeypatch.setattr(demo_bars, 'FakeQuoteSource', source)
    set_market_runtime(fake_runtime(clock, source(folder)))
    from fastapi.testclient import TestClient
    from backend.main import app
    client = TestClient(app, base_url='http://localhost', headers={'X-Tracker-Language': language})
    return SimpleNamespace(folder=folder, kind=kind, language=language, get=client.get)


def rule_trades_at_the_open(answer, folder):
    """The page says that a signal is followed at the next open: then the price has to be the open of the chart, also on invented bars."""
    from core.market.demo_bars import demo_bars
    trades = [(row['ticker'], row['rule']['day'], row['rule']['price']) for row in answer['rows'] if row['rule']['reason'] in ('signal', 'max_hold') and row['rule']['day']]
    trades += [(row['ticker'], row['again']['day'], row['again']['price']) for row in answer['rows'] if row['again'] and row['again']['by'] == 'rule']
    wrong = [trade for trade in trades if float(demo_bars(trade[0], trade[1], trade[1], folder).open.iloc[0]) != float(trade[2])]
    assert wrong == [] and (trades or answer['rule']['id'] != 'template:sma')


def test_the_demos_answer_and_say_what_they_cannot_judge(shown, monkeypatch):
    before = files(shown.folder)
    listed = shown.get('/api/rule-check/rules').json()
    assert listed['default'] == 'mine' and shape(listed['rules'][-1])['id'] == 'str'
    for rule in ('template:sma', *(('template:boll', 'template:rsi') if shown.language == 'zh' else ())):
        got = shown.get('/api/rule-check', params={'rule': rule})
        answer = got.json()
        assert got.status_code == 200, answer
        must_hold(answer)
        assert answer['total']['departed_cny'] is not None and (answer['rows'] or answer['bought']) and answer['quotes'] == {'behind': [], 'update': None}
        assert answer['not_judged'] and all(row['reason'] for row in answer['not_judged'])
        assert not [row for row in answer['not_judged'] if '两种算法' in row['reason'] or 'Two ways' in row['reason'] or 'not been worked out' in row['reason']]
        assert shown.language == 'zh' or chinese(answer) == []
        rule_trades_at_the_open(answer, shown.folder)
        if shown.kind == 'tour':
            split = next(row['reason'] for row in answer['not_judged'] if row['ticker'] == 'SHE:LX3003')
            assert ('记了 1 股变 2 股' if shown.language == 'zh' else '1 share became 2') in split

    def not_again(*args, **kwargs):
        raise AssertionError('worked out a second time')
    monkeypatch.setattr(service, 'check_stock', not_again)
    for params in ({}, {'range': '3m'}, {'skip': answer['stocks'][0]['ticker']}, {'account': answer['accounts'][0]}):
        choice = shown.get('/api/rule-check', params={'rule': rule, **params}).json()
        must_hold(choice)
        assert not [row for row in choice['not_judged'] if row['reason'].startswith(('这只股票这次没有算成', 'This stock'))]
    assert files(shown.folder) == before and not (shown.folder.parent / 'backtest').exists()
