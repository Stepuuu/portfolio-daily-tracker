"""Two rules on quotes from before his first trade (core/my_rule/earlier.py, review.earlier): a purchase assumed every month, against the same
worked out by hand from one stock's prices; which stocks have no such years, and that nothing from his own time is read."""
from decimal import Decimal

import pandas as pd
import pytest

from backtesting.contracts import CorporateAction, MarketData
from core.my_rule import earlier, review, words
from core.my_rule.earlier import AFTER, assumed, figures, years_before
from core.rule_check import service as check
from tests.my_rule_owner import BANK, ELECTRON, LONG, V1, Owner, above, below, bought, rule, stock
from tests.test_my_rule_api import OWN, same, writes

from backtesting.strategies.spec import normalize_spec

STOP_8, STOP_12 = (normalize_spec(rule(stop_pct=pct)) for pct in (8, 12))
FIRST_TRADE = '2026-03-02'


def sessions(first, last):
    from backtesting.data.sessions import expected_sessions
    return [day.strftime('%Y-%m-%d') for day in expected_sessions('CN', pd.Timestamp(first), pd.Timestamp(last))]


def waves(days, start=10.0):
    """Slowly up and down, with a fall of about a tenth now and then."""
    out, price = [], start
    for at, day in enumerate(days):
        price = round(max(price * (1.004 if at % 60 < 45 else .985), 2), 2)
        out.append((day, price, round(price * 1.01, 2), round(price * .99, 2), price))
    return out


def market_of(rows, ticker=BANK, actions=(), listed=None):
    table = pd.DataFrame([row[1:5] for row in rows], index=pd.DatetimeIndex([row[0] for row in rows]), columns=['open', 'high', 'low', 'close'], dtype=float)
    return MarketData.build(ticker, table.assign(volume=1e6), list(actions), listed=listed)


DAYS = sessions('2022-06-01', '2026-03-31')
ROWS = waves(DAYS)


def by_hand(rows, at, pct):
    """The stop from the close of bar ``at``: the first later bar whose low reaches it sells there, or at the open when that is below already."""
    close = rows[at][4]
    line = Decimal(str(close)) * (100 - pct) / 100
    line = line.quantize(Decimal('0.01'), rounding='ROUND_DOWN')
    for row in rows[at + 1:at + 1 + AFTER]:
        if Decimal(str(row[3])) <= line:
            return min(line, Decimal(str(row[1]))) / Decimal(str(close)) - 1
    return Decimal(str(rows[at + AFTER][4])) / Decimal(str(close)) - 1


def test_every_month_against_the_same_by_hand():
    found = assumed(market_of(ROWS), STOP_8, STOP_12, 'a_share', FIRST_TRADE)
    known = [row for row in ROWS if row[0] < FIRST_TRADE]
    last = len(known) - 1 - AFTER
    assert (found.end, found.start) == (known[last][0], years_before(known[last][0]))
    places = [at for at in range(1, last + 1) if known[at][0] >= found.start and known[at][0][:7] != known[at - 1][0][:7]]
    assert [one.day for one in found.bought] == [known[at][0] for at in places] and len(places) == 36
    for one, at in zip(found.bought, places):
        assert (one.old, one.new) == (by_hand(known, at, 8), by_hand(known, at, 12)), one.day
        assert one.hold == Decimal(str(known[at + AFTER][4])) / Decimal(str(known[at][4])) - 1
    told = figures([found, found])
    average = lambda values: f'{100 * sum(values) / len(values):.2f}'      # noqa: E731
    assert told['purchases'] == 72 and told['better'] + told['worse'] + told['same'] == 72 and told['better'] and told['worse']
    assert (told['old_pct'], told['new_pct'], told['hold_pct']) == tuple(average([one[place] for one in found.bought]) for place in (1, 2, 3))


def test_nothing_from_his_own_time_is_read():
    other = [row if row[0] < FIRST_TRADE else (row[0], 1.0, 1.1, .9, 1.0) for row in ROWS]
    assert assumed(market_of(ROWS), STOP_8, STOP_12, 'a_share', FIRST_TRADE) == assumed(market_of(other), STOP_8, STOP_12, 'a_share', FIRST_TRADE)


def test_a_split_is_no_loss():
    flat = [(day, 10.0, 10.0, 10.0, 10.0) if day < '2025-01-02' else (day, 5.0, 5.0, 5.0, 5.0) for day in DAYS]
    found = assumed(market_of(flat, actions=[CorporateAction("2025-01-02", cash=0.0, share_ratio=1.0)]), STOP_8, STOP_12, 'a_share', FIRST_TRADE)
    assert {(one.old, one.new, one.hold) for one in found.bought} == {(0, 0, 0)}


def test_a_new_share_has_fewer_months_and_one_that_was_not_listed_has_none():
    young = waves(sessions('2025-01-06', '2026-03-31'))
    found = assumed(market_of(young, listed=young[0][0]), STOP_8, STOP_12, 'a_share', FIRST_TRADE)
    assert found.bought[0].day == '2025-01-06' and len(found.bought) == 8, 'its first day is one of them'
    assert assumed(market_of(young), STOP_8, STOP_12, 'a_share', FIRST_TRADE).bought[0].day == '2025-02-05', 'the first bar there is may be anywhere in its month'
    assert assumed(market_of(waves(sessions('2025-10-09', '2026-03-31'))), STOP_8, STOP_12, 'a_share', FIRST_TRADE) is None
    assert figures([]) == {'purchases': 0, 'old_pct': None, 'new_pct': None, 'hold_pct': None, 'better': 0, 'worse': 0, 'same': 0}
    assert years_before('2024-02-29') == '2021-02-28'


# -- the answer ------------------------------------------------------------------------------------------

@pytest.fixture
def owner(tmp_path, monkeypatch):
    one = Owner(tmp_path, monkeypatch, [
        stock(BANK, '示例银行', ROWS, bought('a1', BANK, LONG, FIRST_TRADE, 100, float(next(row[4] for row in ROWS if row[0] == FIRST_TRADE)))),
        stock(ELECTRON, '示例电子', ROWS[-60:], bought('b1', ELECTRON, LONG, '2026-03-03', 100, float(next(row[4] for row in ROWS if row[0] == '2026-03-03'))))])
    one.chooses(rule(stop_pct=12), '2026-03-01 20:00')
    one.at('2026-03-25 20:00')
    yield one
    one.close()


def test_the_answer_names_a_stock_without_those_years_and_what_to_fetch(owner):
    answer = same(review.earlier('ready:stop_8', owner.clock))
    assert set(answer) == {'start', 'end', 'sessions', 'stocks', 'purchases', 'old_pct', 'new_pct', 'hold_pct', 'better', 'worse', 'same', 'reason', 'update'}
    lines = {line['ticker']: (line['purchases'], line['reason']) for line in answer['stocks']}
    assert lines == {BANK: (36, None), ELECTRON: (0, words.NO_YEARS_BEFORE)}
    assert answer['update']['tickers'] == [ELECTRON] and answer['update']['start'] < '2022-09-01' and answer['reason'] is None
    found = assumed(market_of(ROWS), STOP_12, STOP_8, 'a_share', FIRST_TRADE)
    assert {name: answer[name] for name in figures([found])} == figures([found]) and (answer['start'], answer['end']) == (found.start, found.end)
    asked = len(owner.asked_for)
    assert same(review.earlier('ready:stop_8', owner.clock)) == answer and len(owner.asked_for) == asked, 'the second time from memory'


def test_no_stock_has_those_years(owner):
    owner.stock(BANK).rows[:] = ROWS[-60:]
    check.forget()
    answer = same(review.earlier('ready:stop_8', owner.clock))
    assert (answer['purchases'], answer['old_pct'], answer['reason']) == (0, None, '这些股票都没有更早的行情可以比。')
