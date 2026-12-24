"""core.trade_review: what the owner's own trades did to the result. Every stock, price and trade here is invented, and the
expected figures are worked out by hand in the comments."""
from dataclasses import replace
from decimal import Decimal, localcontext
from datetime import date
import json
import random

import pandas as pd
import pytest

from core import portfolio_days, trade_review
from core.ledger import Ledger
from core.market.closes import Closes
from core.market.quotes import CLOSED
from core.performance import contribution
from core.trade_review import cents, load_records, range_start, review, summarize
from create_large_demo import create_large_demo
from tests.fakes import FakeClock, book, build_ledger, fx_rate, opening, position, quote, trade
from tests.test_portfolio_days import group, held, write_snapshot

D = Decimal
CN, OTHER, HK, US = 'SHA:T60001', 'SHE:T30001', 'HKG:00700', 'NASDAQ:TESTCO'
# Trading days of three markets, without a holiday.
MON, TUE, WED, THU, FRI = '2026-12-07', '2026-12-08', '2026-12-09', '2026-12-10', '2026-12-11'
MON2, TUE2, WED2, THU2, FRI2 = '2026-12-14', '2026-12-15', '2026-12-16', '2026-12-17', '2026-12-18'
DAYS = [MON, TUE, WED, THU, FRI, MON2, TUE2, WED2, THU2, FRI2]
BEFORE = '2026-12-04'


# -- the invented world ----------------------------------------------------------------------------------

def prices(closes, *, adjusted=False, spread='0.02', gaps=(), missing_before=None, note=None):
    """Daily bars around ``{day: close}``: each opens at its close and reaches ``spread`` up and down."""
    closes = {day: float(close) for day, close in closes.items()}
    wide = float(spread)
    frame = pd.DataFrame({'open': list(closes.values()), 'high': [close * (1 + wide) for close in closes.values()],
                          'low': [close * (1 - wide) for close in closes.values()], 'close': list(closes.values())},
                         index=pd.DatetimeIndex(list(closes), name='date')).sort_index()
    return Closes(frame=frame, source='测试行情', fetched_at='2026-12-18T16:00:00+08:00', last_date=frame.index[-1].strftime('%Y-%m-%d'),
                  gaps=tuple(gaps), note=note, demo=False, reason=None, split_adjusted=adjusted, missing_before=missing_before)


def failed(reason='东方财富：连接超时（2026-12-18 16:00 尝试）'):
    return Closes(frame=None, source=None, fetched_at=None, last_date=None, gaps=(), note=None, demo=False, reason=reason)


def flat(price, days=(BEFORE, *DAYS)):
    return {day: price for day in days}


def path(**by_day):
    """Closes for ``BEFORE`` and every day; ``MON=10`` holds until the next day given."""
    names = dict(BEFORE=BEFORE, MON=MON, TUE=TUE, WED=WED, THU=THU, FRI=FRI, MON2=MON2, TUE2=TUE2, WED2=WED2, THU2=THU2, FRI2=FRI2)
    given = {names[name]: price for name, price in by_day.items()}
    out, last = {}, next(iter(given.values()))
    for day in (BEFORE, *DAYS):
        last = given.get(day, last)
        out[day] = last
    return out


def reviewed(directory, stock, *, ticker=CN, index=None, account=None, today=FRI2):
    """``review`` over the ledger and snapshots in ``directory``; ``stock`` and ``index`` are ``Closes`` or ``{day: close}``."""
    answers = {ticker: stock if isinstance(stock, Closes) else prices(stock)}
    level = index if isinstance(index, Closes) else prices(index or flat(1000))
    return review(load_records(today, directory), ticker, account, closes=lambda asked, start, end: answers.get(asked, level))


def main(directory, *trades, positions=(), cash='1000000', day=BEFORE, account='Main'):
    """A ledger with one account and these trades; the snapshots, if any, are written by the test."""
    built = build_ledger(directory, [opening(account, cash={'CNY': cash, 'USD': cash, 'HKD': cash}, positions=positions, date=day)])
    for event in trades:
        book(built, [event])
    return built


def buy(quantity, price, day, fee='0', ticker=CN, account='Main', currency='CNY'):
    return trade('buy', ticker, str(quantity), str(price), fee=str(fee), date=day, account=account, currency=currency)


def sell(quantity, price, day, fee='0', ticker=CN, account='Main', currency='CNY'):
    return trade('sell', ticker, str(quantity), str(price), fee=str(fee), date=day, account=account, currency=currency)


def split(ratio, day, ticker=CN, account='Main'):
    return {'kind': 'split', 'date': day, 'account': account, 'ticker': ticker, 'ratio': str(ratio)}


def dividend(amount, day, ticker=CN, account='Main', currency='CNY'):
    return {'kind': 'dividend', 'date': day, 'account': account, 'ticker': ticker, 'currency': currency, 'amount': str(amount)}


def figures(answer):
    summary = answer['summary']
    assert answer['reason'] is None, answer['reason']
    # The three figures and the sales' effects add up as they are shown, and the last day is the summary.
    assert D(summary['actual_pnl']) - D(summary['kept_pnl']) == D(summary['sell_effect'])
    assert sum((D(entry['effect']) for entry in answer['trades'] if entry['effect'] is not None), D(0)) == D(summary['sell_effect'])
    last = answer['points'][-1]
    assert (last['actual_pnl'], last['kept_pnl'], last['index_pnl']) == (summary['actual_pnl'], summary['kept_pnl'], summary['index_pnl'])
    return D(summary['actual_pnl']), D(summary['kept_pnl']), D(summary['sell_effect'])


def sales(answer):
    return [entry for entry in answer['trades'] if entry['side'] == 'sell']


def part(entry, name):
    found = entry[name]
    return None if found is None else tuple(D(found[key]) for key in (('quantity', 'price', 'effect') if name == 'bought_back' else ('quantity', 'effect')))


# -- one stock: the round-trip rule, by hand -----------------------------------------------------------------

def test_sold_at_12_and_bought_back_at_11(tmp_path):
    main(tmp_path, buy(100, 10, MON), sell(100, 12, WED), buy(100, 11, FRI))
    answer = reviewed(tmp_path, path(MON=10, WED=12, FRI=11, FRI2=13))
    # 100 * 13 - 1000 + 1200 - 1100 = 400; never sold: 100 * (13 - 10) = 300.
    assert figures(answer) == (400, 300, 100)
    sale, = sales(answer)
    assert part(sale, 'bought_back') == (100, 11, 100) and sale['not_bought_back'] is None and D(sale['effect']) == 100
    assert (answer['from'], answer['start_reason'], answer['to']) == (MON, '第一次买入', FRI2)
    by_day = {point['date']: (point['quantity'], D(point['actual_pnl']), D(point['kept_pnl'])) for point in answer['points']}
    assert by_day[MON] == ('100', 0, 0) and by_day[WED] == ('0', 200, 200) and by_day[FRI] == ('100', 200, 100)


def test_part_of_the_sale_is_bought_back(tmp_path):
    main(tmp_path, buy(100, 10, MON), sell(100, 12, WED), buy(40, 11, FRI))
    answer = reviewed(tmp_path, path(MON=10, WED=12, FRI=11, FRI2=13))
    # 40 * 13 - 1000 + 1200 - 440 = 280; bought back 40 * (12 - 11) = 40, not bought back 60 * (12 - 13) = -60.
    assert figures(answer) == (280, 300, -20)
    sale, = sales(answer)
    assert part(sale, 'bought_back') == (40, 11, 40) and part(sale, 'not_bought_back') == (60, -60)


def test_more_is_bought_back_than_was_sold_and_the_fee_is_shared(tmp_path):
    main(tmp_path, buy(100, 10, MON, fee=2), sell(100, 12, WED, fee=3), buy(150, 11, FRI, fee=15))
    answer = reviewed(tmp_path, path(MON=10, WED=12, FRI=11, FRI2=13))
    # 150 * 13 - 1002 + 1197 - 1665 = 480. Never sold: 100 bought at 10 for 1002, and 50 new ones at 11 with 5 of the fee:
    # 150 * 13 - 1002 - 555 = 393. The sale: 100 * (12 - 11) - 3 - 10 = 87.
    assert figures(answer) == (480, 393, 87)
    assert part(sales(answer)[0], 'bought_back') == (100, 11, 87)
    assert D(answer['summary']['fees']) == 20


def test_two_sales_are_refilled_in_order(tmp_path):
    main(tmp_path, buy(200, 10, MON), sell(100, 12, TUE), sell(50, 13, WED), buy(120, 11, FRI))
    answer = reviewed(tmp_path, path(MON=10, TUE=12, WED=13, FRI=11, FRI2=14))
    # The first sale is bought back whole, 100 * (12 - 11); the second in part, 20 * (13 - 11) and 30 * (13 - 14).
    # 170 * 14 - 2000 + 1200 + 650 - 1320 = 910 against 200 * (14 - 10) = 800.
    assert figures(answer) == (910, 800, 110)
    first, second = sales(answer)
    assert part(first, 'bought_back') == (100, 11, 100) and first['not_bought_back'] is None
    assert part(second, 'bought_back') == (20, 11, 40) and part(second, 'not_bought_back') == (30, -30)


def test_one_sale_is_bought_back_in_two_parts_at_their_average_price(tmp_path):
    main(tmp_path, buy(100, 10, MON), sell(100, 12, TUE), buy(60, 11, WED), buy(40, 10, FRI))
    answer = reviewed(tmp_path, path(MON=10, TUE=12, WED=11, FRI=10, FRI2=13))
    # 60 * (12 - 11) + 40 * (12 - 10) = 140; the average buy-back price is (660 + 400) / 100 = 10.6.
    assert figures(answer) == (440, 300, 140)
    assert part(sales(answer)[0], 'bought_back') == (100, D('10.6'), 140)


@pytest.mark.parametrize('adjusted', [False, True], ids=['as traded', 'split-adjusted series'])
def test_a_split_inside_a_gap(tmp_path, adjusted):
    main(tmp_path, buy(200, 10, MON), sell(100, 11, WED), split(2, THU), buy(200, '5.2', FRI))
    raw = path(MON=10, WED=11, THU='5.5', FRI='5.2', FRI2='5.8')
    series = {day: D(price) / (2 if adjusted and day < THU else 1) for day, price in raw.items()}
    answer = reviewed(tmp_path, prices(series, adjusted=adjusted, gaps=() if adjusted else (THU,)))
    # In today's shares: 400 at 5, sold 200 at 5.5, bought back 200 at 5.2, now 5.8.
    # 400 * 5.8 - 2000 + 1100 - 1040 = 380 against 400 * 5.8 - 2000 = 320.
    assert figures(answer) == (380, 320, 60)
    sale, = sales(answer)
    assert part(sale, 'bought_back') == (100, D('10.4'), 60)        # in the sale's own shares: 200 at 5.2 are 100 at 10.4
    assert sale['reason'] == trade_review.SPLIT_BETWEEN
    points = {point['date']: point for point in answer['points']}
    assert D(points[WED]['quantity']) * D(points[WED]['close']) == 1100 and D(points[THU]['quantity']) == 200
    # The split itself changes nothing: 100 shares at 11 are 200 at 5.5.
    assert points[WED]['actual_pnl'] == points[THU]['actual_pnl'] and points[WED]['kept_pnl'] == points[THU]['kept_pnl']


def test_a_split_booked_a_day_after_the_bars_show_it(tmp_path):
    main(tmp_path, buy(100, 10, MON), split(2, FRI))
    answer = reviewed(tmp_path, prices(path(MON=10, THU=5, FRI2='5.5'), gaps=(THU,)))
    assert figures(answer) == (100, 100, 0)
    assert {D(point['actual_pnl']) for point in answer['points'][:-1]} == {D(0)}, 'no dip on the day between'


def test_everything_is_sold_and_stays_sold(tmp_path):
    main(tmp_path, buy(100, 10, MON), sell(100, 12, WED, fee=5))
    answer = reviewed(tmp_path, path(MON=10, WED=12, FRI2=13))
    assert figures(answer) == (195, 300, -105)
    sale, = sales(answer)
    assert sale['bought_back'] is None and part(sale, 'not_bought_back') == (100, -105)
    assert D(answer['summary']['realized']) == 195 and answer['points'][-1]['quantity'] == '0'


def test_a_dividend_counts_the_same_on_both_sides(tmp_path):
    main(tmp_path, buy(100, 10, MON), dividend(30, TUE), sell(50, 12, WED))
    answer = reviewed(tmp_path, path(MON=10, WED=12, FRI2=13))
    # 50 * 13 - 1000 + 600 + 30 = 280 against 100 * 13 - 1000 + 30 = 330: the sale is 50 * (12 - 13), without the dividend.
    assert figures(answer) == (280, 330, -50)
    assert D(answer['summary']['dividends']) == 30
    assert 'missed_dividends' in [caveat['code'] for caveat in answer['caveats']]


def test_a_dividend_booked_after_a_later_one_counts_from_its_own_day(tmp_path):
    # 30 dated Friday is booked first, 70 dated Tuesday after it. The price stays at 10: the result is the dividends alone.
    main(tmp_path, buy(100, 10, MON), dividend(30, FRI), dividend(70, TUE))
    answer = reviewed(tmp_path, path(MON=10))
    assert figures(answer) == (100, 100, 0) and D(answer['summary']['dividends']) == 100
    by_day = {point['date']: D(point['actual_pnl']) for point in answer['points']}
    assert [by_day[day] for day in (MON, TUE, WED, THU, FRI, MON2)] == [0, 70, 70, 70, 100, 100]
    # The last close is Thursday's: Friday's dividend is not in the figures yet, Tuesday's is.
    answer = reviewed(tmp_path, {day: 10 for day in (BEFORE, MON, TUE, WED, THU)})
    assert figures(answer) == (70, 70, 0) and D(answer['summary']['dividends']) == 70


def test_a_purchase_in_another_account_is_no_buy_back(tmp_path):
    built = main(tmp_path, buy(100, 10, MON), sell(100, 12, WED))
    book(built, [opening('Second', cash={'CNY': '10000'}, date=BEFORE)])
    book(built, [buy(100, 11, FRI, account='Second')])
    closes = path(MON=10, WED=12, FRI=11, FRI2=13)
    whole = reviewed(tmp_path, closes)
    # Main: 200 against 300. Second: 200 against 200. Together 400 against 500.
    assert figures(whole) == (400, 500, -100)
    assert part(sales(whole)[0], 'not_bought_back') == (100, -100) and sales(whole)[0]['account'] == 'Main'
    assert figures(reviewed(tmp_path, closes, account='Main')) == (200, 300, -100)
    second = reviewed(tmp_path, closes, account='Second')
    assert figures(second) == (200, 200, 0) and second['from'] == FRI


def one_share_at_a_time(events, closes):
    """The same question answered share by share, the slow and obvious way."""
    owned, kept, waiting, cash, kept_cash = 0, 0, [], D(0), D(0)
    for side, quantity, price in events:
        for _ in range(quantity):
            if side == 'sell':
                owned, cash = owned - 1, cash + price
                waiting.append(price)
            else:
                owned, cash = owned + 1, cash - price
                if waiting:
                    waiting.pop(0)
                else:
                    kept, kept_cash = kept + 1, kept_cash - price
    last = D(str(closes[FRI2]))
    return owned * last + cash, kept * last + kept_cash


@pytest.mark.parametrize('seed', range(8))
def test_random_histories_agree_with_a_share_by_share_count(tmp_path, seed):
    rng = random.Random(seed)
    closes = {day: 10 + rng.randint(-3, 3) for day in (BEFORE, *DAYS)}
    events, booked, owned = [], [], 0
    for day in DAYS:
        for _ in range(rng.randint(0, 2)):
            side = 'sell' if owned and rng.random() < .5 else 'buy'
            quantity = rng.randint(1, owned if side == 'sell' else 9)
            owned += quantity if side == 'buy' else -quantity
            events.append((side, quantity, D(closes[day])))
            booked.append((buy if side == 'buy' else sell)(quantity, closes[day], day))
    main(tmp_path, *booked)
    # Wild moves on purpose: these bars are not scanned for splits.
    actual, kept, _ = figures(reviewed(tmp_path, closes))
    assert (actual, kept) == one_share_at_a_time(events, closes)


# -- one stock: where it begins, the index, what is said ------------------------------------------------------

def test_it_begins_with_the_first_snapshot_that_holds_the_stock(tmp_path):
    for day, price in ((MON, 10), (TUE, 11), (WED, 12)):
        write_snapshot(tmp_path, day, {'Main': group(held(CN, 100 if day != WED else 60, price, cost=8))})
    answer = reviewed(tmp_path, path(MON=10, TUE=11, WED=12, FRI2=15), today=WED)
    assert (answer['from'], answer['start_reason']) == (MON, '第一份持仓快照里已经有')
    # 60 * 15 + 40 * 12 - 100 * 10 = 380 against 500: sold at the snapshot's price, no fee known.
    assert figures(answer) == (380, 500, -120)
    sale, = sales(answer)
    assert sale['estimated'] and sale['fee'] is None and sale['event_id'] is None and D(sale['realized']) == 160
    assert answer['summary']['fees'] is None and answer['summary']['realized'] is None, 'realised figures are the ledger’s only'
    assert {'estimated_trades', 'start_held', 'few_sells', 'short_period'} <= {caveat['code'] for caveat in answer['caveats']}


def test_it_begins_with_the_opening_of_a_ledger_without_snapshots(tmp_path):
    main(tmp_path, sell(40, 12, WED), positions=[position(CN, '100', '9')], day=MON)
    answer = reviewed(tmp_path, path(MON=10, WED=12, FRI2=13))
    # The opening's shares are worth that day's close, whatever they cost: 60 * 13 + 480 - 1000 = 260 against 300.
    assert (answer['from'], answer['start_reason']) == (MON, '账本期初已经有')
    assert figures(answer) == (260, 300, -40)


def test_the_same_money_in_the_index(tmp_path):
    main(tmp_path, buy(100, 10, MON), sell(50, 12, WED))
    answer = reviewed(tmp_path, path(MON=10, WED=12, FRI2=13), index=path(MON=1000, WED=1250, FRI2=1500))
    # 1000 buys 1 unit at 1000; 600 taken out at 1250 is 0.48; 0.52 * 1500 + 600 - 1000 = 380.
    assert D(answer['summary']['index_pnl']) == 380 and answer['index']['ticker'] == 'IDX:000300'
    assert 'index_capped' not in [caveat['code'] for caveat in answer['caveats']]


def test_more_is_taken_out_than_the_index_part_is_worth(tmp_path):
    main(tmp_path, buy(100, 10, MON), sell(100, 20, WED))
    answer = reviewed(tmp_path, path(MON=10, TUE=14, WED=20), index=path(MON=1000, WED=1100, FRI2=2000))
    # The unit is worth 1100 when 2000 is taken out: all of it goes, and nothing is left to rise with the index.
    assert D(answer['summary']['index_pnl']) == 100
    assert 'index_capped' in [caveat['code'] for caveat in answer['caveats']]


def test_without_the_index_the_rest_still_stands(tmp_path):
    main(tmp_path, buy(100, 10, MON), sell(100, 12, WED))
    answer = reviewed(tmp_path, path(MON=10, WED=12, FRI2=13), index=failed('雅虎财经：连接超时'))
    assert figures_without_index(answer) == (200, 300)
    text = next(caveat['text'] for caveat in answer['caveats'] if caveat['code'] == 'index_missing')
    assert '雅虎财经：连接超时' in text


def figures_without_index(answer):
    assert answer['reason'] is None and answer['summary']['index_pnl'] is None and answer['points'][-1]['index_pnl'] is None
    return D(answer['summary']['actual_pnl']), D(answer['summary']['kept_pnl'])


def test_a_trade_after_the_last_close_waits(tmp_path):
    main(tmp_path, buy(100, 10, MON), sell(100, 12, FRI2))
    answer = reviewed(tmp_path, {day: price for day, price in path(MON=10, WED=12).items() if day != FRI2})
    assert answer['to'] == THU2 and figures(answer) == (200, 200, 0)
    assert sales(answer)[0]['effect'] is None and sales(answer)[0]['reason'] == trade_review.WAITING
    main_only = tmp_path / 'new'
    main_only.mkdir()
    main(main_only, buy(100, 10, FRI2))
    answer = reviewed(main_only, {day: 10 for day in (BEFORE, *DAYS[:-1])})
    assert answer['points'] == [] and FRI2 in answer['reason'] and len(answer['trades']) == 1


def test_a_stock_nobody_held_and_an_index(tmp_path):
    main(tmp_path, buy(100, 10, MON))
    for ticker in (OTHER, 'IDX:000300'):
        answer = reviewed(tmp_path, flat(10), ticker=ticker)
        assert answer['reason'] == trade_review.NO_TRADES and answer['trades'] == [] and answer['from'] is None


def test_both_spellings_find_the_stock(tmp_path):
    main(tmp_path, buy(100, 400, MON, ticker='HKG:700', currency='HKD'))
    closes = prices(flat(400))
    for written in ('HKG:700', 'HKG:00700'):
        answer = review(load_records(FRI2, tmp_path), written, closes=lambda *asked: closes)
        assert len(answer['trades']) == 1 and answer['currency'] == 'HKD' and answer['index']['ticker'] == 'IDX:HSI'


# -- one stock: when it must say nothing ----------------------------------------------------------------------

def withheld(answer, trades=True):
    assert answer['points'] == [] and bool(answer['trades']) == trades
    assert [answer['summary'][key] for key in ('actual_pnl', 'kept_pnl', 'sell_effect', 'index_pnl')] == [None] * 4
    assert all(entry['effect'] is None for entry in answer['trades'])
    return answer['reason']


def test_a_trade_price_outside_its_days_range_withholds_the_comparison(tmp_path):
    main(tmp_path, buy(100, 10, MON), sell(100, '12.5', WED, fee=1))
    closes = path(MON=10, WED=12)                    # low 11.76, high 12.24; 1% more is 12.3624
    answer = reviewed(tmp_path, closes)
    reason = withheld(answer)
    assert WED in reason and '12.5' in reason and '11.76' in reason and '12.24' in reason
    assert sales(answer)[0]['reason'] == '这笔成交和日线对不上'
    assert D(answer['summary']['realized']) == 249, 'what the ledger knows is still there'
    just = tmp_path / 'just'
    just.mkdir()
    main(just, buy(100, 10, MON), sell(100, '12.36', WED))
    assert reviewed(just, closes)['reason'] is None


def test_a_trade_on_a_day_without_a_bar_withholds_the_comparison(tmp_path):
    main(tmp_path, buy(100, 10, MON), sell(100, 12, WED))
    closes = {day: price for day, price in path(MON=10, WED=12).items() if day != WED}
    assert withheld(reviewed(tmp_path, closes)) == trade_review.NO_BAR.format(day=WED)


@pytest.mark.parametrize('adjusted', [False, True], ids=['as traded', 'split-adjusted series'])
def test_a_split_the_ledger_does_not_have_withholds_the_comparison(tmp_path, adjusted):
    """1 share became 2 on Thursday and nobody booked it. The traded prices jump; the adjusted series does not, but then
    the prices paid before it do not fit their days."""
    main(tmp_path, buy(100, 10, MON), sell(50, 10, TUE))
    raw = path(MON=10, THU=5)
    if adjusted:
        reason = withheld(reviewed(tmp_path, prices({day: 5 for day in raw}, adjusted=True)))
        assert MON in reason and '账本少了一次拆分' in reason
    else:
        assert withheld(reviewed(tmp_path, prices(raw, gaps=(THU,)))) == trade_review.GAP.format(day=THU)


def test_a_recorded_split_the_bars_do_not_show_withholds_the_comparison(tmp_path):
    main(tmp_path, buy(100, 10, MON), split(2, THU))
    assert withheld(reviewed(tmp_path, flat(10))) == trade_review.SPLIT_UNSEEN.format(day=THU, ratio=2)


def test_a_snapshot_price_outside_its_days_range_withholds_the_comparison(tmp_path):
    for day, price in ((MON, 10), (TUE, 20), (WED, 10)):
        write_snapshot(tmp_path, day, {'Main': group(held(CN, 100, price, cost=8))}, summary={'estimated': False})
    main(tmp_path, sell(100, 10, THU), positions=[position(CN, '100', '8')], day=WED)
    reason = withheld(reviewed(tmp_path, flat(10)))
    assert TUE in reason and '快照价格 20' in reason


@pytest.mark.parametrize('summary', [{}, {'summary': {'estimated': False}}], ids=['the old format', 'one that says it is exact'])
def test_a_price_carried_over_from_the_session_before_is_no_contradiction(tmp_path, summary):
    for day, price in ((MON, 10), (TUE, 10), (WED, 10), (THU, 12)):
        write_snapshot(tmp_path, day, {'Main': group(held(CN, 100, price, cost=8))}, **summary)
    answer = reviewed(tmp_path, path(MON=10, WED=12, FRI2=13), today=THU)
    assert figures(answer) == (300, 300, 0) and offsets(answer) == '有 1 天的旧快照价格来自前后一个交易日，不影响买卖价格'


# Weeks of weekdays without a holiday, each close at least 4% away from its neighbours', with bars that reach 0.5% around it:
# a price of another session never fits the day's own range.
LONG = [day.strftime('%Y-%m-%d') for day in pd.bdate_range('2026-10-12', FRI2)]
CLOSES = {day: round(10 * (1 + (0, .05, .11, .04, .09, .15, .06)[number % 7]), 2) for number, day in enumerate(LONG)}


def told(answer, code):
    return [entry['text'] for entry in answer['caveats'] if entry['code'] == code]


def offsets(answer):
    text, = told(answer, 'snapshot_offset')
    assert [entry['level'] for entry in answer['caveats'] if entry['code'] == 'snapshot_offset'] == ['info']
    return text


def holding(directory, days, *trades, wrong=(), closes=CLOSES, accounts=('Main',), quantity=100, series=None):
    """100 shares held on ``days``, each snapshot at its day's close but for ``wrong``, ``{day: price}``. The ledger opens
    before them when there are trades, and the bars end with the last of them. The comparison's answer."""
    wrong = dict(wrong)
    closes = {day: price for day, price in closes.items() if day <= days[-1]}
    if trades:
        main(directory, *trades, day='2026-10-01')
    after = {}
    for day in days:
        moved = sum((D(entry['quantity']) if entry['kind'] == 'buy' else -D(entry['quantity']) for entry in trades if entry['date'] <= day), D(0))
        after[day] = int(moved) if trades else quantity
    for day in days:
        write_snapshot(directory, day, {account: group(held(CN, after[day], float(wrong.get(day, closes[day])), cost=8)) if after[day] else group(cash=1)
                                        for account in accounts})
    return reviewed(directory, series or prices(closes, spread='0.005'), today=days[-1])


def beside(position, step, days=LONG):
    """The day at ``position`` with the close of the session before (-1) or after (1)."""
    return days[position], CLOSES[days[position + step]]


def test_a_few_prices_of_the_neighbouring_sessions_change_nothing(tmp_path):
    """The snapshot of the day was made before its close was known, or after the next one's."""
    right, stale = tmp_path / 'right', tmp_path / 'stale'
    right.mkdir(), stale.mkdir()
    trades = buy(100, CLOSES[LONG[0]], LONG[0]), sell(40, CLOSES[LONG[9]], LONG[9])
    expected = holding(right, LONG[:25], *trades)
    answer = holding(stale, LONG[:25], *trades, wrong=[beside(3, -1), beside(9, -1), beside(16, 1)])
    assert offsets(answer) == '有 3 天的旧快照价格来自前后一个交易日，不影响买卖价格' and not told(expected, 'snapshot_offset')
    answer['caveats'] = [entry for entry in answer['caveats'] if entry['code'] != 'snapshot_offset']
    for entry in answer['trades'] + expected['trades']:
        entry.pop('event_id')                                   # two ledgers
    assert figures(answer) == figures(expected) and answer == expected


@pytest.mark.parametrize('days, count, allowed', [(12, 3, True), (12, 4, False), (39, 4, False), (40, 4, True), (49, 5, False), (50, 5, True)])
def test_how_many_stale_prices_are_a_slip(tmp_path, days, count, allowed):
    """At most three, or one checked day in ten."""
    answer = holding(tmp_path, LONG[:days], wrong=[beside(2 + 2 * number, -1) for number in range(count)])
    if allowed:
        assert figures(answer) and f'有 {count} 天' in offsets(answer)
    else:
        reason = withheld(answer, trades=False)
        assert LONG[2] in reason and f'这样的快照有 {count} 天' in reason and not told(answer, 'snapshot_offset')


def test_two_accounts_with_the_same_snapshots_count_a_day_once(tmp_path):
    answer = holding(tmp_path, LONG[:12], wrong=[beside(4, -1), beside(7, 1)], accounts=('Main', 'Second'))
    assert '有 2 天' in offsets(answer)


def test_a_stale_price_on_the_first_day_is_replaced_by_that_days_close(tmp_path):
    first = LONG[1]
    answer = holding(tmp_path, LONG[1:12], wrong=[(first, CLOSES[LONG[0]])])
    # 100 shares from that day's close to the last one; the snapshot's own price is not used.
    whole = 100 * (D(str(CLOSES[LONG[11]])) - D(str(CLOSES[first])))
    assert answer['from'] == first and figures(answer) == (whole, whole, 0) and D(answer['points'][0]['actual_pnl']) == 0
    assert '有 1 天' in offsets(answer)


def test_one_price_nobody_can_place_among_many_is_named(tmp_path):
    day = LONG[10]
    answer = holding(tmp_path, LONG[:20], wrong={day: 17})
    text, = told(answer, 'snapshot_price_off')
    assert figures(answer) and day in text and '17' in text and not told(answer, 'snapshot_offset')
    assert [entry['level'] for entry in answer['caveats'] if entry['code'] == 'snapshot_price_off'] == ['warn']


@pytest.mark.parametrize('days, wrong, trades', [
    (19, {10: 17}, ()), (30, {10: 17, 20: 17}, ()), (30, {0: 17}, ()), (30, {29: 17}, ()), (30, {12: 17}, (12,))],
    ids=['too few days', 'two of them', 'the first day', 'the last day', 'the day of a trade'])
def test_a_price_nobody_can_place_withholds_the_comparison(tmp_path, days, wrong, trades):
    booked = [buy(100, CLOSES[LONG[0]], LONG[0]), *(sell(10, CLOSES[LONG[at]], LONG[at]) for at in trades)] if trades else []
    answer = holding(tmp_path, LONG[:days], *booked, wrong={LONG[at]: price for at, price in wrong.items()})
    reason = withheld(answer, trades=bool(booked))
    assert LONG[min(wrong)] in reason and '快照价格 17' in reason and '先不给出比较' in reason


@pytest.mark.parametrize('ratio', ['0.96', '1.04', '0.5'])
def test_the_same_ratio_day_after_day_is_a_wrong_adjustment(tmp_path, ratio):
    """Snapshots in one adjustment, bars in another: every price is off by the same ratio."""
    wrong = {day: float(D(str(CLOSES[day])) * D(ratio)) for day in LONG[5:9]}
    assert '日线的复权口径不同' in withheld(holding(tmp_path, LONG[:40], wrong=wrong), trades=False)


def test_the_same_ratio_is_no_slip_even_when_every_price_fits_a_neighbour(tmp_path):
    """The stock gains 4% a day and three snapshots in a row are 4% too low: each is the close of the day before."""
    closes = {day: 10 * 1.04 ** min(number, 8) for number, day in enumerate(LONG)}
    days = LONG[:40]
    in_a_row = {days[at]: closes[days[at - 1]] for at in (4, 5, 6)}
    reason = withheld(holding(tmp_path / 'a', days, wrong=in_a_row, closes=closes), trades=False) if (tmp_path / 'a').mkdir() is None else ''
    assert days[4] in reason and '这样的快照有 3 天' in reason
    (tmp_path / 'b').mkdir()
    apart = {days[at]: closes[days[at - 1]] for at in (2, 4, 6)}
    assert '有 3 天' in offsets(holding(tmp_path / 'b', days, wrong=apart, closes=closes))


def test_the_same_small_ratio_is_found_although_most_days_are_wide_enough_for_it(tmp_path):
    """Three weeks of snapshots 2% above the closes, a dividend's worth. Every fifth day is a quiet one whose range does not
    hold that price; it fits a neighbour, and those days alone would be few enough for slips."""
    days = LONG[:40]
    closes = {day: 10 + number % 2 / 5 for number, day in enumerate(days)}
    wide = prices(closes, spread='0.015')
    for at in range(2, 15, 5):
        wide.frame.loc[days[at], ['high', 'low']] = closes[days[at]] * 1.001, closes[days[at]] * 0.999
    assert wide.frame['high'].iloc[2] * 1.01 < closes[days[2]] * 1.02 <= wide.frame['high'].iloc[3] * 1.01
    wrong = {day: closes[day] * 1.02 for day in days[:15]}
    assert '日线的复权口径不同' in withheld(holding(tmp_path, days, wrong=wrong, closes=closes, series=wide), trades=False)


@pytest.mark.parametrize('stale, allowed', [((2,), True), ((1, 3), True), ((1, 2, 4), False)])
def test_in_a_short_history_most_prices_must_fit(tmp_path, stale, allowed):
    """Five days: three slips are within the count, but then nothing says that the bars are the right ones."""
    answer = holding(tmp_path, LONG[:5], wrong=[beside(at, -1) for at in stale])
    assert (f'有 {len(stale)} 天' in offsets(answer)) if allowed else (LONG[stale[0]] in withheld(answer, trades=False))


@pytest.mark.parametrize('first, second, reason', [
    ({8: 17}, {15: 17}, '快照价格 17'), ({8: 17}, {8: 17}, None), ({8: 17}, {}, None),
    ({at: CLOSES[LONG[at - 1]] for at in (4, 8, 12)}, {at: CLOSES[LONG[at - 1]] for at in (6, 10, 14)}, '这样的快照有 6 天')],
    ids=['a wrong day each', 'the same day', 'one account only', 'three slips each'])
def test_the_accounts_of_a_stock_are_judged_together(tmp_path, first, second, reason):
    days = LONG[:30]
    for at, day in enumerate(days):
        write_snapshot(tmp_path, day, {name: group(held(CN, 100, wrong.get(at, CLOSES[day]), cost=8)) for name, wrong in (('Main', first), ('Second', second))})
    answer = reviewed(tmp_path, prices({day: CLOSES[day] for day in days}, spread='0.005'), today=days[-1])
    if reason:
        assert reason in withheld(answer, trades=False)
    else:
        assert figures(answer) and len(told(answer, 'snapshot_price_off')) == 1


@pytest.mark.parametrize('ratio', [2, 1.1], ids=['two for one', 'one bonus share for ten'])
def test_a_stale_price_on_the_day_of_a_split_is_a_slip(tmp_path, ratio):
    """The snapshot counts the new shares and still has the price of the day before, in old ones."""
    days, raw = LONG[:12], {day: round(CLOSES[day] / (ratio if at >= 6 else 1), 4) for at, day in enumerate(LONG[:12])}
    main(tmp_path, buy(1000, raw[days[0]], days[0]), split(ratio, days[6]), day='2026-10-01')
    for at, day in enumerate(days):
        write_snapshot(tmp_path, day, {'Main': group(held(CN, 1000 if at < 6 else round(1000 * ratio), raw[days[5]] if at == 6 else raw[day], cost=8))})
    answer = reviewed(tmp_path, prices(raw, spread='0.005'), today=days[-1])
    whole = cents(1000 * D(str(ratio)) * D(str(raw[days[-1]])) - 1000 * D(str(raw[days[0]])))
    assert figures(answer) == (whole, whole, 0) and '有 1 天' in offsets(answer)


@pytest.mark.parametrize('at', [1, 20, 38], ids=['the second day', 'in the middle', 'the day before the last'])
def test_an_unrecorded_split_withholds_the_comparison_wherever_it_lies(tmp_path, at):
    """One share became two and the snapshots still count the old ones. A split-adjusted series has no jump: only the
    prices before the split do not fit it, one of them when it came on the second day."""
    halved = prices({day: price / 2 for day, price in CLOSES.items() if day <= LONG[39]}, adjusted=True, spread='0.005')
    after = {day: CLOSES[day] / 2 for day in LONG[at:40]}
    assert '账本少了一次拆分' in withheld(holding(tmp_path, LONG[:40], wrong=after, series=halved), trades=False)


def test_a_ledgers_trade_is_held_to_its_own_session(tmp_path):
    """The price of the day before is wrong for a trade, however well it fits that day."""
    day, before = beside(8, -1)
    answer = holding(tmp_path, LONG[:30], buy(100, CLOSES[LONG[0]], LONG[0]), sell(10, before, day))
    assert day in withheld(answer) and f'成交价 {before}' in answer['reason'] and sales(answer)[0]['reason'] == '这笔成交和日线对不上'


@pytest.mark.parametrize('price, allowed', [('the day before', True), ('the day after', True), (17, False)])
def test_an_estimated_trade_follows_the_rule_of_the_snapshots(tmp_path, price, allowed):
    """Before the ledger a change of the shares is a trade at that day's snapshot price."""
    day = LONG[8]
    paid = {'the day before': CLOSES[LONG[7]], 'the day after': CLOSES[LONG[9]]}.get(price, price)
    for other in LONG[:30]:
        write_snapshot(tmp_path, other, {'Main': group(held(CN, 100 if other < day else 60, paid if other == day else CLOSES[other], cost=8))})
    answer = reviewed(tmp_path, prices({other: CLOSES[other] for other in LONG[:30]}, spread='0.005'), today=LONG[29])
    sale, = sales(answer)
    assert sale['estimated'] is True and D(sale['price']) == D(str(paid))
    if allowed:
        # 40 shares sold at the snapshot's price, worth the last close now.
        assert D(answer['summary']['sell_effect']) == cents(40 * (D(str(paid)) - D(str(CLOSES[LONG[29]]))))
        assert offsets(answer) == '有 1 天的旧快照价格来自前后一个交易日，其中 1 笔估算成交用的是这样的价格'
    else:
        assert '估算成交价 17' in withheld(answer) and sale['reason'] == '这笔成交和日线对不上'


def test_a_change_the_ledger_cannot_explain_withholds_the_comparison(tmp_path):
    for day, quantity in ((MON, 100), (TUE, 100), (WED, 70)):
        write_snapshot(tmp_path, day, {'Main': group(held(CN, quantity, 10, cost=8))})
    main(tmp_path, positions=[position(CN, '100', '8')], day=MON)
    answer = reviewed(tmp_path, flat(10), today=WED)
    assert answer['points'] == [] and WED in answer['reason'] and '账本没有能对上的买卖记录' in answer['reason']


def test_without_daily_bars_the_trades_and_the_realised_result_remain(tmp_path):
    main(tmp_path, buy(100, 10, MON), sell(60, 12, WED, fee=1))
    answer = reviewed(tmp_path, failed())
    assert withheld(answer) == failed().reason and '2026-12-18' in answer['reason']
    assert [(entry['side'], entry['price']) for entry in answer['trades']] == [('buy', '10'), ('sell', '12')]
    assert D(sales(answer)[0]['realized']) == 119 == D(answer['summary']['realized'])


def test_bars_that_could_not_be_read_back_to_the_start(tmp_path):
    main(tmp_path, buy(100, 10, MON), sell(100, 12, WED))
    closes = {day: price for day, price in path(MON=10, WED=12).items() if day >= WED}
    assert withheld(reviewed(tmp_path, prices(closes, missing_before=WED))) == trade_review.NOT_READ_BEFORE.format(day=WED)


# -- every stock --------------------------------------------------------------------------------------------------

def overview(directory, now, *, today=FRI2, range_key='all', account=None, rates=None, **more):
    """``summarize`` with these prices of now (None: no quote)."""
    clock = FakeClock(f'{today} 16:30')
    quotes = {}
    for ticker, price in now.items():
        found = quote(ticker, price, at=clock.now(), reason='停牌') if price is None else quote(ticker, str(price), at=clock.now())
        quotes[ticker] = found if price is None else replace(found, status=CLOSED, reason=None, **more)
    rates = {currency: fx_rate(currency, rate, at=clock.now()) for currency, rate in (rates or {'USD': '7', 'HKD': '0.9'}).items()}
    rates = {currency: replace(rate, status=CLOSED, reason=None) for currency, rate in rates.items()}
    answer = summarize(load_records(today, directory), range_key, account, quotes, rates)
    adds_up(answer)
    return answer


def adds_up(answer):
    """The rules of the contract (dashboard/frontend/tests/contracts.test.mjs), for every answer."""
    total, counted = answer['total'], [row for row in answer['rows'] if row['withheld_reason'] is None]
    figures = ('actual_cny', 'untouched_cny', 'effect_cny', 'dividends_cny')
    assert answer['withheld'] == len(answer['rows']) - len(counted)
    assert all(row[key] is None for row in answer['rows'] if row not in counted for key in figures)
    assert total['trades'] == sum(row['buys'] + row['sells'] for row in answer['rows']) and total['sells'] == len(answer['sells'])
    for block in ([total] if counted else []) + counted:
        assert D(block['actual_cny']) == D(block['untouched_cny']) + D(block['effect_cny']) + D(block['dividends_cny'])
    if counted:
        assert all(D(total[key]) == sum(D(row[key]) for row in counted) for key in figures)
        assert D(total['effect_cny']) == D(total['buys_effect_cny']) + D(total['sells_effect_cny'])
        assert D(total['sells_effect_cny']) == sum(D(sale['effect']) for sale in answer['sells'] if sale['effect'] is not None)
    else:
        assert all(total[key] is None for key in figures) and total['reason']
    for currency, realized in answer['realized'].items():
        booked = [sale for sale in answer['sells'] if sale['currency'] == currency and not sale['estimated']]
        with localcontext() as context:
            context.prec = 60           # as the review itself adds up: no digit is rounded away
            assert realized['sells'] == len(booked) and D(realized['amount']) == sum(D(sale['realized']) for sale in booked)


def row_of(answer, ticker=CN):
    return next(row for row in answer['rows'] if row['ticker'] == ticker)


def test_the_overview_of_the_same_round_trip(tmp_path):
    main(tmp_path, buy(100, 10, MON), sell(100, 12, WED), buy(100, 11, FRI))
    answer = overview(tmp_path, {CN: 13})
    # 100 * (13 - 10) = 300, 100 * (12 - 13) = -100, 100 * (13 - 11) = 200: together 400, all of it the trades'.
    assert (D(answer['total']['buys_effect_cny']), D(answer['total']['sells_effect_cny'])) == (500, -100)
    row = row_of(answer)
    assert (D(row['actual_cny']), D(row['untouched_cny']), D(row['effect_cny'])) == (400, 0, 400)
    assert (row['buys'], row['sells'], row['still_held'], row['estimated']) == (2, 1, True, False)
    assert answer['total']['sample'] == 'thin' and answer['from'] == BEFORE and answer['ledger_from'] == BEFORE
    sale, = answer['sells']
    assert (sale['date'], D(sale['effect']), D(sale['realized']), sale['cost_price']) == (WED, -100, 200, '10')


def snapshots_of(directory, *days):
    """``(day, {ticker: (quantity, price)}, ...)``: one account, valued as the engine writes it."""
    for day, holdings in days:
        write_snapshot(directory, day, {'Main': group(*(held(ticker, quantity, price, cost=8) for ticker, (quantity, price) in holdings.items()))})


def test_untouched_shares_are_valued_from_the_start_of_the_range(tmp_path):
    snapshots_of(tmp_path, ('2026-06-01', {CN: (100, 10)}), ('2026-09-17', {CN: (100, 11)}), (MON, {CN: (60, 12)}))
    whole = overview(tmp_path, {CN: 13}, today=FRI2)
    # From the first snapshot: 100 * (13 - 10) = 300, and 40 sold at 12 that are now 13: -40.
    assert (whole['from'], D(whole['total']['untouched_cny']), D(whole['total']['sells_effect_cny'])) == ('2026-06-01', 300, -40)
    assert range_start('3m', FRI2) == '2026-09-19'
    recent = overview(tmp_path, {CN: 13}, today=FRI2, range_key='3m')
    # The last snapshot before the range is the start: 100 * (13 - 11) = 200.
    assert (recent['from'], D(recent['total']['untouched_cny'])) == ('2026-09-17', 200)
    assert recent['total']['estimated_trades'] == 1 and row_of(recent)['estimated']


def test_the_first_days_of_the_ranges():
    assert [range_start(key, '2026-12-23') for key in trade_review.RANGES] == ['2026-09-24', '2026-06-24', '2026-01-01', '2025-12-24', None]
    assert range_start('3m', '2026-05-31') == '2026-03-01' and range_start('6m', '2026-03-31') == '2025-10-01'


def test_a_split_scales_what_came_before_it(tmp_path):
    main(tmp_path, buy(100, 10, MON), sell(50, 12, TUE), split(2, THU), buy(20, 6, FRI))
    answer = overview(tmp_path, {CN: 7})
    # 200 * 7 - 1000 = 400; the 50 sold are 100 now: 600 - 700 = -100; 20 * (7 - 6) = 20.
    assert (D(answer['total']['buys_effect_cny']), D(answer['total']['sells_effect_cny'])) == (420, -100)
    snapshots = tmp_path / 'held'
    snapshots.mkdir()
    write_snapshot(snapshots, BEFORE, {'Main': group(held(CN, 100, 10, cost=8))})
    write_snapshot(snapshots, MON, {'Main': group(held(CN, 200, 5, cost=4))})
    assert D(overview(snapshots, {CN: 6}, today=MON)['total']['untouched_cny']) == 200      # 200 * 6 - 100 * 10


def test_other_currencies_are_converted_at_each_days_rate(tmp_path):
    main(tmp_path, buy(10, 100, MON, fee=1, ticker=US, currency='USD'), sell(4, 120, WED, fee=1, ticker=US, currency='USD'))
    for day in (BEFORE, TUE, THU):
        write_snapshot(tmp_path, day, {'Main': group(*([] if day == BEFORE else [held(US, 10 if day == TUE else 6, 100 if day == TUE else 120)]))},
                       fx_rates={'CNY': 1.0, 'USD': {BEFORE: 6.9, TUE: 7.0, THU: 7.2}[day], 'HKD': 0.9})
    answer = overview(tmp_path, {US: 130}, rates={'USD': '7.5'})
    # Bought at 7.0: 10 * 130 * 7.5 - 1000 * 7 - 7 = 2743. Sold at 7.2: 480 * 7.2 - 4 * 130 * 7.5 - 7.2 = -451.2.
    assert (D(answer['total']['buys_effect_cny']), D(answer['total']['sells_effect_cny'])) == (2743, D('-451.2'))
    assert row_of(answer, US)['market'] == 'US'
    assert D(answer['realized']['USD']['amount']) == D('78.6') and list(answer['realized']) == ['USD']      # 4 * (120 - 100.1) - 1


def test_realised_results_are_never_added_up_across_currencies(tmp_path):
    main(tmp_path, buy(100, 10, MON), sell(50, 12, TUE), sell(50, 9, WED), buy(10, 100, MON, ticker=US, currency='USD'),
         sell(5, 110, WED, ticker=US, currency='USD'), buy(100, 50, MON, ticker='HKG:00001', currency='HKD'), sell(100, 45, WED, ticker='HKG:00001', currency='HKD'))
    answer = overview(tmp_path, {CN: 10, US: 100, 'HKG:00001': 50})
    assert {currency: (D(found['amount']), found['sells'], found['wins']) for currency, found in answer['realized'].items()} == {
        'CNY': (50, 2, 1), 'HKD': (-500, 1, 0), 'USD': (50, 1, 1)}
    cny = answer['realized']['CNY']
    assert (D(cny['avg_gain']), D(cny['avg_loss']), D(cny['payoff'])) == (100, -50, 2)
    assert answer['realized']['HKD']['payoff'] is None and answer['realized']['HKD']['avg_gain'] is None


def test_a_sold_stock_without_a_quote_is_withheld_and_still_listed(tmp_path):
    main(tmp_path, buy(100, 10, MON), sell(100, 12, WED), buy(10, 5, MON, ticker=OTHER))
    answer = overview(tmp_path, {CN: None, OTHER: 6})
    assert '停牌' in row_of(answer)['withheld_reason'] and answer['withheld'] == 1
    assert D(answer['total']['actual_cny']) == 10, 'the total is the other stock only'
    sale, = answer['sells']
    assert sale['effect'] is None and D(sale['realized']) == 200 and D(answer['realized']['CNY']['amount']) == 200


@pytest.mark.parametrize('price, reason', [('5.01', None), ('4.7', trade_review.SPLIT_SUSPECTED), ('29.9', None), ('30.1', trade_review.SPLIT_SUSPECTED)])
def test_a_sold_stock_whose_price_is_another_world_is_withheld(tmp_path, price, reason):
    main(tmp_path, buy(100, 10, MON), sell(100, 12, WED))       # 12 / 2.5 = 4.8, 12 * 2.5 = 30
    assert row_of(overview(tmp_path, {CN: price}))['withheld_reason'] == reason


def test_a_price_that_halves_while_the_shares_do_not_is_withheld(tmp_path):
    snapshots_of(tmp_path, (MON, {CN: (100, 10)}), (TUE, {CN: (100, 5)}))
    answer = overview(tmp_path, {CN: 5}, today=TUE)
    assert trade_review.SPLIT_SUSPECTED in row_of(answer)['withheld_reason'] and TUE in row_of(answer)['withheld_reason']
    fresh = tmp_path / 'fresh'
    fresh.mkdir()
    snapshots_of(fresh, (MON, {CN: (100, 10)}))
    assert row_of(overview(fresh, {CN: 10}, today=TUE))['withheld_reason'] is None
    assert row_of(overview(fresh, {CN: 5}, today=TUE))['withheld_reason'] == trade_review.SPLIT_SUSPECTED      # since the last snapshot


@pytest.mark.parametrize('days, wrong, now, doubtful', [
    (20, {10: 21}, 11, None), (20, {19: 21}, 11, None), (19, {10: 21}, 11, 10), (20, {10: 21, 15: 21}, 11, 10), (20, {0: 21}, 11, 1),
    (20, {10: 21, 11: 21}, 11, 10), (20, {at: 5.5 for at in range(10, 20)}, '5.5', 10), (20, {19: '5.5'}, '5.5', 19)],
    ids=['one wrong price', 'the last one', 'too few days', 'two of them', 'the first day', 'two days', 'a split', 'a split on the last day'])
def test_one_wrong_snapshot_price_is_no_split(tmp_path, days, wrong, now, doubtful):
    """No bars here: the days around it and the price of now tell a slip from a split."""
    snapshots_of(tmp_path, *((day, {CN: (100, float(wrong.get(at, 10)))}) for at, day in enumerate(LONG[:days])))
    row = row_of(overview(tmp_path, {CN: now}, today=LONG[days - 1]))
    if doubtful is None:
        assert row['withheld_reason'] is None and D(row['actual_cny']) == 100
    else:
        assert LONG[doubtful] in row['withheld_reason'] and trade_review.SPLIT_SUSPECTED in row['withheld_reason']


def test_a_wrong_price_that_a_trade_was_made_of_is_no_slip(tmp_path):
    """Before the ledger the trade of that day has the snapshot's price: the result would be made of it."""
    snapshots_of(tmp_path, *((day, {CN: (100 if at < 10 else 60, 21 if at == 10 else 10)}) for at, day in enumerate(LONG[:30])))
    assert LONG[10] in row_of(overview(tmp_path, {CN: 11}, today=LONG[29]))['withheld_reason']


def test_the_estimates_of_the_overview_have_one_text_for_one_cause(tmp_path):
    main(tmp_path, buy(100, 10, MON), buy(100, 10, MON, ticker=OTHER))
    rows = overview(tmp_path, {CN: 11, OTHER: 12}, calendar_confidence='weekday_only')['rows']
    assert {row['estimated_reason'] for row in rows} == {trade_review.UNVERIFIED_NOW}
    assert all(row['estimated_detail'].startswith(trade_review.UNVERIFIED_NOW) and '节假日' in row['estimated_detail'] for row in rows)


def test_a_dividend_goes_with_the_shares_it_was_paid_for(tmp_path):
    """Bought at 10, a dividend of 1 a share, and the price falls by it to 9: the purchase neither won nor lost."""
    main(tmp_path, buy(1000, 10, MON), dividend(1000, TUE), dividend(5, WED, ticker=OTHER))
    row = row_of(overview(tmp_path, {CN: 9, OTHER: 5}))
    assert (D(row['actual_cny']), D(row['effect_cny']), D(row['untouched_cny']), D(row['dividends_cny'])) == (0, 0, 0, 0)


@pytest.mark.parametrize('trades, effects, kept', [
    # 100 held from the start; 1 a share on Wednesday. Left alone they would have been paid 100.
    ([buy(300, 10, MON), dividend(400, WED)], [300], 100),
    ([sell(60, 10, MON), dividend(40, WED)], [-60], 100),
    ([buy(300, 10, MON), sell(200, 10, TUE), dividend(200, WED)], [300, -200], 100),
    # The day's own trades come too late for it, and money that comes after the last sale is for the shares sold.
    ([dividend(100, WED), buy(300, 10, WED)], [0], 100),
    ([buy(100, 10, MON), sell(200, 10, TUE), dividend(200, WED)], [100, 0], 100),
    # Two shares for one between: per share as it was that day.
    ([buy(100, 10, MON), dividend(200, TUE), split(2, WED)], [100], 100),
])
def test_the_dividends_of_the_start_stay_apart_from_what_the_trades_added_or_missed(tmp_path, trades, effects, kept):
    main(tmp_path, *trades, positions=[{'ticker': CN, 'quantity': '100', 'cost_price': '10'}], day=BEFORE)
    write_snapshot(tmp_path, BEFORE, {'Main': group(held(CN, 100, 10))})
    price = 5 if any(event['kind'] == 'split' for event in trades) else 10
    line = next(part for part in load_records(FRI2, tmp_path).lines if part.ticker == CN)
    found = trade_review._compare(line, None, trade_review._now(line, {CN: quote(CN, price)}, {}))
    assert found.reason is None
    assert (list(found.effects.values()), found.dividends, found.untouched) == (effects, kept, 0)
    paid = sum(D(event['amount']) for event in trades if event['kind'] == 'dividend')
    assert sum(found.effects.values()) + found.dividends == paid


def test_only_trades_of_compared_stocks_count_as_estimated_and_as_the_sample(tmp_path):
    main(tmp_path, *(buy(1, 10, MON) for _ in range(9)), *(buy(1, 5, TUE, ticker=OTHER) for _ in range(4)))
    total = overview(tmp_path, {CN: 11})['total']             # no price for the other one
    assert (total['trades'], total['sample']) == (13, 'thin')


def test_a_dividend_of_something_sold_before_the_range_needs_no_price(tmp_path):
    main(tmp_path, buy(100, 10, MON), sell(100, 12, TUE), buy(10, 5, MON, ticker=US, currency='USD'),
         sell(10, 5, TUE, ticker=US, currency='USD'), dividend(640, WED2), dividend(3, WED2, ticker=US, currency='USD'))
    write_snapshot(tmp_path, FRI, {'Main': group(cash_balances={'CNY': 1000200, 'USD': 1000000, 'HKD': 1000000})}, fx_rates={'CNY': 1.0})
    # The range begins after both were sold: 640, and 3 dollars at today's 7. Neither has a quote.
    line = {part.ticker: part for part in load_records(FRI2, tmp_path).lines}
    found = trade_review._compare(line[CN], MON2, trade_review._now(line[CN], {}, {}))
    assert (found.reason, found.dividends, found.untouched, found.effects, found.estimated) == (None, 640, 0, {}, None)
    rate = {'USD': fx_rate('USD', '7')}
    assert trade_review._compare(line[US], MON2, trade_review._now(line[US], {}, rate)).dividends == 21
    assert trade_review._compare(line[US], MON2, trade_review._now(line[US], {}, {})).reason == trade_review.NO_RATE.format(currency='USD')
    # With a trade inside the range the price is needed as before.
    assert '现价' in trade_review._compare(line[CN], None, trade_review._now(line[CN], {}, {})).reason


def test_a_wrong_entry_and_its_removal_are_not_trades(tmp_path):
    built = main(tmp_path)
    receipt = book(built, [buy(100, 100, MON)])
    write_snapshot(tmp_path, BEFORE, {'Main': group()})
    write_snapshot(tmp_path, MON, {'Main': group(held(CN, 100, 10))})
    wrong = next(event['id'] for event in built.history() if event['kind'] == 'buy')
    book(built, [{'kind': 'reverse', 'date': TUE, 'target_id': wrong}])
    book(built, [buy(100, 10, MON)])
    write_snapshot(tmp_path, TUE, {'Main': group(held(CN, 100, 10))})
    assert receipt
    answer = overview(tmp_path, {CN: 11}, today=TUE)
    assert answer['total']['trades'] == 1 and D(answer['total']['effect_cny']) == 100


def test_a_trade_entered_weeks_late_is_judged_once_a_snapshot_shows_it(tmp_path):
    calendar = [day.strftime('%Y-%m-%d') for day in pd.bdate_range('2026-11-24', periods=19)]
    main(tmp_path, positions=[position(OTHER, '1', '5')], day=calendar[0])
    for day in calendar[:18]:
        write_snapshot(tmp_path, day, {'Main': group(held(OTHER, 1, 5))})
    book(Ledger(tmp_path / 'ledger.sqlite3'), [buy(100, 20, calendar[1], fee=2)])
    write_snapshot(tmp_path, calendar[18], {'Main': group(held(OTHER, 1, 5), held(CN, 100, 26))})
    row = row_of(overview(tmp_path, {CN: 26, OTHER: 5}, today=calendar[18]))
    assert (row['withheld_reason'], D(row['effect_cny'])) == (None, 598)                       # 100 * (26 - 20) - 2


@pytest.mark.parametrize('count, every, cash, effect', [
    # 100 shares each time, at 10 and at 12 in turn, with a fee of 5, and the price is 13 when they are entered.
    # Twenty: 10 * 1000 + 10 * 1200 + 100 = 22,100 for 2,000 shares worth 26,000.
    (20, 1, 77900, 3900),
    # Nine: 5 * 1000 + 4 * 1200 + 45 = 9,845 for 900 shares worth 11,700.
    (9, 5, 90155, 1855),
], ids=['a purchase a day, entered after a month', 'a purchase a week, entered after two months'])
def test_a_statement_entered_at_its_end_is_judged_in_full(tmp_path, count, every, cash, effect):
    """Both pages: the result between the snapshots (core/performance.py) and the review of the trades."""
    calendar = [day.strftime('%Y-%m-%d') for day in pd.bdate_range('2026-09-14', periods=count * every + 2)]
    built = build_ledger(tmp_path, [opening('Main', cash={'CNY': '100000'}, contributed_cny='100000', date=calendar[0])])
    for day in calendar[:-1]:
        write_snapshot(tmp_path, day, {'Main': group(cash=100000, cost_basis=100000)})
    book(built, [buy(100, 12 if at % 2 else 10, calendar[1 + at * every], fee=5) for at in range(count)])
    end = calendar[-1]
    write_snapshot(tmp_path, end, {'Main': group(held(CN, 100 * count, 13), cash=cash, cost_basis=100000)})
    snapshots, events = portfolio_days.load_snapshots(tmp_path), built.history()
    parts = contribution(portfolio_days.load_history(tmp_path).rows, snapshots, portfolio_days.quantity_changes(snapshots, events), events)
    entry, = parts['rows']
    assert (D(entry['pnl']), entry['estimated_reason'], D(parts['other']['unexplained']), D(parts['total'])) == (effect, None, 0, effect)
    row = row_of(overview(tmp_path, {CN: 13}, today=end))
    assert (row['withheld_reason'], row['buys'], D(row['effect_cny']), D(row['actual_cny'])) == (None, count, effect, effect)


def test_a_withheld_stock_says_what_the_records_cannot_explain(tmp_path):
    for day, quantity in ((MON, 100), (TUE, 100), (WED, 70)):
        write_snapshot(tmp_path, day, {'Main': group(held(CN, quantity, 10, cost=8))})
    main(tmp_path, positions=[position(CN, '100', '8')], day=MON)
    answer = overview(tmp_path, {CN: 10}, today=WED)
    assert WED in row_of(answer)['withheld_reason'] and answer['total']['actual_cny'] is None
    assert answer['total']['reason'] == trade_review.NOTHING_COMPARABLE


def test_an_account_whose_records_end_is_not_carried_on(tmp_path):
    write_snapshot(tmp_path, MON, {'Old': group(held(CN, 100, 10)), 'Main': group(held(OTHER, 10, 5))})
    write_snapshot(tmp_path, TUE, {'Main': group(held(OTHER, 10, 5))})
    answer = overview(tmp_path, {CN: 11, OTHER: 6}, today=TUE)
    assert 'Old' in row_of(answer)['withheld_reason'] and D(answer['total']['actual_cny']) == 10


def test_one_account_alone(tmp_path):
    built = main(tmp_path, buy(100, 10, MON))
    book(built, [opening('Second', cash={'CNY': '10000'}, date=BEFORE)])
    book(built, [buy(10, 10, FRI, account='Second')])
    assert D(overview(tmp_path, {CN: 11})['total']['actual_cny']) == 110
    second = overview(tmp_path, {CN: 11}, account='Second')
    assert D(second['total']['actual_cny']) == 10 and second['total']['trades'] == 1 and second['accounts'] == ['Main', 'Second']
    with pytest.raises(trade_review.UnknownAccount):
        overview(tmp_path, {CN: 11}, account='Nobody')


def test_an_estimated_price_or_rate_marks_the_row(tmp_path):
    main(tmp_path, buy(100, 10, MON))
    row = row_of(overview(tmp_path, {CN: 11}, calendar_confidence='weekday_only'))
    assert row['estimated'] and '未经核实' in row['estimated_reason'] and D(row['effect_cny']) == 100


def test_a_trade_converted_at_a_rate_from_weeks_away_is_marked_and_from_months_away_withheld(tmp_path):
    for name, first, marked in (('near', MON, False), ('weeks', '2026-11-20', True), ('months', '2026-06-01', None)):
        directory = tmp_path / name
        directory.mkdir()
        main(directory, buy(10, 100, first, ticker=US, currency='USD'), day='2026-05-01')
        write_snapshot(directory, TUE, {'Main': group(held(US, 10, 100))})
        row = row_of(overview(directory, {US: 110}, today=TUE), US)
        assert (row['withheld_reason'] is not None) == (marked is None) and (marked is None or row['estimated'] == marked), name


def test_nothing_recorded_and_nothing_held(tmp_path):
    empty = overview(tmp_path, {})
    assert empty['reason'] == trade_review.NO_RECORDS and empty['rows'] == [] and empty['from'] is None and empty['to'] is None
    main(tmp_path)
    idle = overview(tmp_path, {})
    assert idle['reason'] is None and idle['total']['reason'] == trade_review.NO_STOCKS and idle['total']['trades'] == 0


def test_the_overview_and_the_stock_agree_on_the_same_prices(tmp_path):
    """In CNY, with the last close as the price of now, both ways of counting give one result; and so does the value of
    two snapshots less the money put in between them, which is how 收益与回撤 counts (core/performance.py)."""
    trades = [buy(100, 10, MON, fee=5), sell(60, 12, TUE, fee='5.1'), buy(20, 11, WED, fee=5), sell(30, '11.5', THU, fee='5.05'), buy(200, 12, FRI, fee='5.2')]
    main(tmp_path, *trades, dividend('12.34', FRI))
    closes = path(BEFORE=10, TUE=12, WED=11, THU='11.5', FRI=12, FRI2='12.6')
    quantity = 0
    changes = {MON: 100, TUE: -60, WED: 20, THU: -30, FRI: 200}
    for day in (BEFORE, *DAYS):
        quantity += changes.get(day, 0)
        write_snapshot(tmp_path, day, {'Main': group(*([held(CN, quantity, float(closes[day]))] if quantity else []))})
    stock, whole = reviewed(tmp_path, closes), overview(tmp_path, {CN: '12.6'})
    paid = sum((D(event['quantity']) * D(event['price']) * (1 if event['kind'] == 'buy' else -1) + D(event['fee']) for event in trades), D(0))
    assert D(stock['summary']['actual_pnl']) == D(row_of(whole)['actual_cny']) == 230 * D('12.6') - paid + D('12.34')


# -- a whole portfolio ----------------------------------------------------------------------------------------------

@pytest.fixture(scope='module')
def large(tmp_path_factory):
    directory = tmp_path_factory.mktemp('large') / 'portfolio'
    create_large_demo(directory, today=date(2026, 12, 23))
    # Its own evening, whatever the time is: the prices of now are the last snapshot's closes then, as the bars' are.
    quotes = directory / 'fake_quotes.json'
    quotes.write_text(json.dumps({**json.loads(quotes.read_text(encoding='utf-8')), 'now': '2026-12-23T20:00:00+08:00'}), encoding='utf-8')
    return directory


@pytest.mark.parametrize('account', [None, '波段账户'])
def test_every_stock_agrees_with_its_contribution_to_the_result(large, account):
    """收益与回撤 adds up what happened between every two snapshots; here only the start, the trades and the end count.
    With the last snapshot's own prices as the prices of now, both must find the same result for every stock."""
    snapshots = portfolio_days.load_snapshots(large)
    end = max(snapshots)
    records = load_records(end, large)
    last, now = snapshots[end], {}
    for line in records.lines:
        held_now = last.accounts[line.account].positions.get(line.key)
        traded = [step.change.price for step in line.steps if step.trade]
        now[line.ticker] = held_now.price if held_now is not None else traded[-1]      # a sold stock's result no longer moves
    answer = overview(large, now, today=end, account=account, rates={name: rate for name, rate in last.fx.items() if name != 'CNY'})
    history, ledger_events = portfolio_days.load_history(large), trade_review.read_confirmed(large, timeout=10).history()
    other = contribution(history.rows, snapshots, portfolio_days.quantity_changes(snapshots, ledger_events), ledger_events,
                         start=min(snapshots), end=end, account=account)
    theirs = {}
    for row in other['rows']:
        theirs[row['ticker']] = theirs.get(row['ticker'], D(0)) + D(row['pnl'])
    assert answer['withheld'] == 0 and len(answer['rows']) == len(theirs) and len(theirs) >= (22 if account is None else 9)
    for row in answer['rows']:
        # Prices and quantities are exact on both sides; what is left is the rounding of each part to the cent.
        assert abs(D(row['actual_cny']) - theirs[row['ticker']]) <= D('0.05'), row['ticker']


def test_the_large_demo_answers_for_the_whole_history(large, monkeypatch):
    monkeypatch.setenv('PORTFOLIO_DIR', str(large))
    monkeypatch.setenv('TRACKER_DEMO_MODE', '1')
    from core.market.runtime import build_runtime
    runtime = build_runtime()
    records = load_records(runtime.clock.local_date().isoformat())
    tickers, foreign = trade_review.tickers_of(records, None, 'all')
    answer = summarize(records, 'all', None, runtime.quotes.get(tickers), runtime.quotes.fx())
    adds_up(answer)
    assert foreign and answer['total']['sample'] == 'ok' and answer['total']['estimated_trades'] >= 25
    assert answer['from'] == answer['history_from'] < answer['ledger_from'] and answer['withheld'] == 1      # the suspended one
    for row in answer['rows']:
        stock = review(records, row['ticker'])
        actual, _, _ = figures(stock)
        assert stock['demo'] and len(stock['trades']) == row['buys'] + row['sells']
        assert all(bool(entry['estimated_reason']) == entry['estimated'] for entry in stock['trades'])
        if row['currency'] == 'CNY' and row['withheld_reason'] is None:
            assert actual == D(row['actual_cny']), row['ticker']
