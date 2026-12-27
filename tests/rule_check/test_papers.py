"""The trades of a stock as the check needs them, and every reason why a stock or a beginning is not judged (design 3.1, 3.2, 3.9)."""
from decimal import Decimal

import pytest

from backtesting.contracts import CorporateAction
from core import trade_review
from core.rule_check.model import Buy, Paper, Problem, Sale
from core.rule_check.papers import fitted, later, papers, problem_of
from core.trade_review import load_records
from tests.fakes import book, build_ledger, opening, position, trade
from tests.rule_check.conftest import (
    A, ACCOUNT, BELOW, C, ONE_FOR_ONE, ONE_IN_CASH, R1, R2, Y, beginning, bought, checked, market_of, paper_of, rule, sma, sold, statuses)
from tests.rule_check.conftest import CLOSE, compare
from tests.test_portfolio_days import group, held, write_snapshot

D = Decimal
CN, HK = "SHA:T60001", "HKG:T0901"
BEFORE, TODAY = "2026-03-02", "2026-03-13"


def ledger(directory, *events, positions=(), accounts=("甲",)):
    cash = {"CNY": "1000000", "HKD": "1000000", "USD": "1000000"}
    built = build_ledger(directory, [opening(account, cash=cash, positions=positions if account == accounts[0] else (), date=BEFORE) for account in accounts])
    for event in events:
        book(built, [event])
    return papers(load_records(TODAY, directory))


def buy(quantity, price, day, fee="5", account="甲", ticker=CN, currency="CNY"):
    return trade("buy", ticker, str(quantity), str(price), fee=fee, date=day, account=account, currency=currency)


def sell(quantity, price, day, fee="5", account="甲", ticker=CN, currency="CNY"):
    return trade("sell", ticker, str(quantity), str(price), fee=fee, date=day, account=account, currency=currency)


def split(ratio, day, account="甲", ticker=CN):
    return {"kind": "split", "date": day, "account": account, "ticker": ticker, "ratio": str(ratio)}


def short(trades):
    return [(entry.account, entry.day, str(entry.quantity), entry.price and str(entry.price), entry.fee and str(entry.fee)) for entry in trades]


# -- out of the ledger ----------------------------------------------------------------------------------------------------

def test_one_paper_for_one_stock_in_all_accounts(tmp_path):
    first, second = ledger(
        tmp_path, buy(1000, "10.1", "2026-03-03"), buy(500, "9.8", "2026-03-05", account="乙"), sell(600, "9.75", "2026-03-05", "7.98"),
        buy(100, "300", "2026-03-04", ticker=HK, currency="HKD"), accounts=("甲", "乙"))
    assert (first.ticker, first.market, first.currency, second.ticker, second.market, second.currency) == (CN, "a_share", "CNY", HK, "hk", "HKD")
    assert short(first.buys) == [("甲", "2026-03-03", "1000", "10.1", "5"), ("乙", "2026-03-05", "500", "9.8", "5")]
    assert short(first.sales) == [("甲", "2026-03-05", "600", "9.75", "7.98")]
    assert len({entry.id for entry in (*first.buys, *first.sales)}) == 3 and first.problem is None and second.problem is None


def test_shares_from_before_the_records_have_no_price(tmp_path):
    found, = ledger(tmp_path, sell(100, "9.4", "2026-03-06"), positions=[position(CN, "300", "8.00")])
    assert found.buys == (Buy("beginning:甲", "甲", BEFORE, D(300), None, None),)
    assert short(found.sales) == [("甲", "2026-03-06", "100", "9.4", "5")]


def test_a_trade_seen_in_the_snapshots_is_estimated_and_has_no_fee(tmp_path):
    for day, quantity, price in (("2026-03-03", 100, 10.2), ("2026-03-04", 100, 10.3), ("2026-03-05", 60, 9.8), ("2026-03-06", 60, 9.4)):
        write_snapshot(tmp_path, day, {"甲": group(held(CN, quantity, price, cost=8))})
    found, = papers(load_records("2026-03-06", tmp_path))
    assert found.buys == (Buy("beginning:甲", "甲", "2026-03-03", D(100), None, None),)
    assert found.sales == (Sale("snapshot:甲:2026-03-05:1", "甲", "2026-03-05", D(40), D("9.8"), None, True),)


def test_a_reversed_entry_is_not_there(tmp_path):
    built = build_ledger(tmp_path, [opening("甲", cash={"CNY": "1000000"}, date=BEFORE)])
    book(built, [buy(1000, "10.1", "2026-03-03")])
    book(built, [buy(500, "9.8", "2026-03-05")])
    book(built, [{"kind": "reverse", "date": "2026-03-05", "target_id": built.history()[-1]["id"]}])
    found, = papers(load_records(TODAY, tmp_path))
    assert short(found.buys) == [("甲", "2026-03-03", "1000", "10.1", "5")]


def test_a_stock_he_only_had_a_dividend_of_is_no_paper(tmp_path):
    assert ledger(tmp_path, {"kind": "dividend", "date": "2026-03-04", "account": "甲", "ticker": CN, "currency": "CNY", "amount": "100"}) == []


def test_the_splits_of_every_account(tmp_path):
    found, = ledger(tmp_path, buy(100, 20, "2026-03-03"), buy(100, 20, "2026-03-03", account="乙"), split(2, "2026-03-05"), accounts=("甲", "乙"))
    assert found.splits == (("2026-03-05", D(2)),) and found.splits_of == {"甲": (("2026-03-05", D(2)),), "乙": ()}


@pytest.mark.parametrize("fee, code", [("0", "moved"), ("5", None)])
def test_g16_a_move_between_accounts(tmp_path, fee, code):
    """A sale and a purchase that are the same but for the account. With a fee they are two ordinary trades."""
    found, = ledger(tmp_path, buy(1000, "10.1", "2026-03-03"), sell(1000, "9.8", "2026-03-05", "0"), buy(1000, "9.8", "2026-03-05", fee, "乙"),
                    accounts=("甲", "乙"))
    assert found.problem == (code and Problem(code, {"day": "2026-03-05"}))


def test_records_that_do_not_explain_the_holding(tmp_path):
    """The text is that of 交易复盘."""
    for day, quantity in (("2026-03-03", 100), ("2026-03-04", 100)):
        write_snapshot(tmp_path, day, {"甲": group(held(CN, quantity, 10, cost=8)), "乙": group(held(HK, 1, 10, cost=8))})
    write_snapshot(tmp_path, "2026-03-05", {"乙": group(held(HK, 1, 10, cost=8))})
    records = load_records("2026-03-05", tmp_path)
    found = next(paper for paper in papers(records) if paper.ticker == CN)
    line = next(line for line in records.lines if line.ticker == CN)
    start = trade_review._start(line, None)
    assert found.problem.code == "records" and found.problem.values["text"] == trade_review._unexplained(line, start.quantity, start.steps)


@pytest.mark.parametrize("name", ["_start", "_unexplained", "_market", "SPLIT_SEARCH", "RANGE_MARGIN"])
def test_what_it_takes_from_the_trade_review_is_still_there(name):
    assert hasattr(trade_review, name)


# -- every code -----------------------------------------------------------------------------------------------------------

def refused(market, trades, splits=(), needs=1, ticker=None):
    found = problem_of(paper_of(trades, ticker or market.ticker, splits), market, needs)
    return found and (found.code, dict(found.values))


RIGHTS = CorporateAction("2026-04-08", rights_ratio=0.3, rights_price=8.0)
BEFORE_SPLIT, AFTER_SPLIT = bought("a", "2026-04-02", 1000, "20.2"), bought("b", "2026-04-09", 100, "10.2")


@pytest.mark.parametrize("trades, code, values", [
    ([bought("a", "2026-03-07", 1000, "9.4")], "no_bar", {"day": "2026-03-07"}),
    ([bought("a", "2026-03-04", 1000, "10.6")], "outside", {"day": "2026-03-04", "price": "10.6", "low": "10.1", "high": "10.4"}),
    ([bought("a", "2026-03-04", 1000, "10.50")], None, {}),                                                          # one per cent of room
    ([bought("a", "2026-03-05", 1000, "10.35", "unknown")], None, {}),                                               # the day before fits
    ([bought("a", "2026-03-05", 1000, "10.35")], "outside", {"day": "2026-03-05", "price": "10.35", "low": "9.7", "high": "10.2"}),
    ([bought("a", "2026-03-10", 1000, "9.9", "unknown")], "outside", {"day": "2026-03-10", "price": "9.9", "low": "9", "high": "9.6"}),
    ([bought("a", "2026-03-03", 100, "10.1"), sold("s", "2026-03-04", 102, "10.2")], "records", {}),
    ([bought("a", "2026-03-05", 100, "9.8"), sold("s", "2026-03-04", 100, "10.2")], "records", {})],
    ids=["no bar", "price", "price just inside", "estimated beside", "not estimated", "estimated and wrong", "too much sold", "sold before"])
def test_days_and_prices(trades, code, values):
    assert refused(market_of(A), trades) == (code and (code, values))


@pytest.mark.parametrize("actions, splits, trades, code, values", [
    (ONE_FOR_ONE, [("2026-04-08", 2)], [BEFORE_SPLIT], None, {}),
    (ONE_FOR_ONE, [("2026-04-10", 2)], [BEFORE_SPLIT], None, {}),                                                      # booked two sessions later
    (ONE_FOR_ONE, [], [BEFORE_SPLIT], "split_unbooked", {"day": "2026-04-08", "ratio": "2"}),
    (ONE_FOR_ONE, [("2026-04-08", 3)], [BEFORE_SPLIT], "split_other", {"booked_day": "2026-04-08", "booked": "3", "day": "2026-04-08", "ratio": "2"}),
    (ONE_FOR_ONE, [("2026-04-10", 1.5)], [BEFORE_SPLIT], "split_other", {"booked_day": "2026-04-10", "booked": "1.5", "day": "2026-04-08", "ratio": "2"}),
    (ONE_FOR_ONE, [], [AFTER_SPLIT], None, {}),
    ((), [("2026-04-08", 2)], [bought("a", "2026-04-09", 1000, "10.2")], None, {}),                                    # he held none then
    ((), [("2026-04-10", 1.5)], [bought("a", "2026-04-09", 1000, "10.2")], "split_unseen", {"day": "2026-04-10", "ratio": "1.5"}),
    ([RIGHTS], [], [BEFORE_SPLIT], "rights", {"day": "2026-04-08"}),
    ([RIGHTS], [], [AFTER_SPLIT], None, {}),
    ([RIGHTS], [], [BEFORE_SPLIT, sold("s", "2026-04-07", 1000, "21")], None, {})],
    ids=["booked", "booked late", "not booked", "another ratio", "another ratio, later", "bought after it", "a split before he held any",
         "not in the bars", "rights", "after the rights",
         "sold before the rights"])
def test_share_events(actions, splits, trades, code, values):
    assert refused(market_of(C, actions), trades, splits) == (code and (code, values))


def test_the_bars_have_to_go_back_far_enough():
    spec = rule(compare(CLOSE, ">", sma(3)), BELOW)
    trades = [bought("a", "2026-03-03", 1000, "10.1")]
    assert refused(market_of(A), trades, needs=5) == ("short_history", {"have": "1", "need": "5"})
    assert refused(market_of(A), [bought("a", "2026-03-09", 1000, "9.4")], needs=5) is None
    assert refused(market_of(A, listed="2026-03-02"), trades, needs=5) is None          # there is nothing older
    assert refused(market_of(A), [bought("a", "2026-02-27", 1000, "9.8")]) == ("short_history", {"have": "0", "need": "1"})
    assert checked(market_of(A, listed="2026-03-02"), spec, trades).verdicts == {"a": "not_asked"}


def test_a_beginning_from_before_an_event_that_nobody_can_place():
    """The records begin on a day without a bar, and between the last bar and that day lies an ex-date."""
    halted = [row for row in C if row[0] != "2026-04-08"]
    sessions = [row[0] for row in C]
    assert refused(market_of(halted, ONE_FOR_ONE, sessions=sessions), [beginning("2026-04-08", 1000)], [("2026-04-08", 2)]) == ("no_bar", {"day": "2026-04-08"})
    assert refused(market_of(A), [beginning("2026-03-08", 1000)]) is None
    assert refused(market_of(A), [beginning("2026-02-27", 1000)])[0] == "short_history"


def test_trades_after_the_last_bar_wait():
    market, own = market_of(A), paper_of([bought("a", "2026-03-04", 1000, "10.2"), sold("s", "2026-03-16", 1000, "99"), bought("b", "2026-03-17", 1, "98")])
    assert [(side, entry.id) for side, entry in later(own, market)] == [("sell", "s"), ("buy", "b")]
    assert problem_of(own, market, 1) is None
    assert [entry.id for entry in (*fitted(own, market)[ACCOUNT].buys, *fitted(own, market)[ACCOUNT].sales)] == ["a"]


# -- crumbs --------------------------------------------------------------------------------------------------------------

ONE_FOR_TEN = [CorporateAction("2026-04-08", share_ratio=0.1, record_date="2026-04-07")]
DROP = [*C[:4], *[(day, *[round(price * 1.8, 2) for price in prices]) for day, *prices in C[4:]]]          # 21 becomes about 18.5


@pytest.mark.parametrize("there, sale, code, quantity", [(1105, 1105, None, "1004.5454545"), (1106, 1106, None, "1005"), (1106, 1107, "records", None)],
                         ids=["the fraction was dropped", "rounded up", "more than that"])
def test_what_a_bonus_issue_rounds(there, sale, code, quantity):
    """1,005 shares become 1,105.5. The registrar gives whole ones, and the account shows none when they are sold."""
    market = market_of(DROP, ONE_FOR_TEN)
    trades = [bought("a", "2026-04-02", 1005, "20.2"), sold("s", "2026-04-13", sale, "18.9")]
    own = paper_of(trades, splits=[("2026-04-08", D(there) / 1005)])
    assert (problem_of(own, market, 1) or Problem(None)).code == code
    if code is None:
        found = fitted(own, market)[ACCOUNT]
        assert found.buys[0].quantity == pytest.approx(D(quantity)) and found.sales[0].quantity == min(D(sale), D("1105.5"))
        row, = checked(market, rule(max_hold_days=5), trades, own.splits).rows
        assert (row.status, row.buy.quantity) == ("on_time", D(1005))          # shown as booked


def test_a_fraction_he_still_holds_is_not_lost():
    """0.8 of a US share stays when he sells the rest: it goes on under the rule."""
    market = market_of(A, ticker="US:TEST")
    trades = [bought("a", "2026-03-03", "10.8", "10.10", "1", "US:TEST"), sold("s", "2026-03-04", 10, "10.20", "1", "US:TEST")]
    assert fitted(paper_of(trades, "US:TEST"), market)[ACCOUNT].buys[0].quantity == D("10.8")
    result = checked(market, R1, trades)
    assert [(row.status, row.actual.shares) for row in result.rows] == [("early", D(10)), ("missed", D("0.8"))]


def test_a_rounding_of_the_records_is_nothing():
    """Quantities come out of floats: a hundred-millionth of a share is not a holding."""
    trades = [bought("a", "2026-03-03", "3.33333333", "10.10"), sold("s", "2026-03-09", "3.33333332", "9.35")]
    result = checked(market_of(A), R1, trades)
    assert statuses(result) == ["on_time"] and result.holding == ()


def test_a_dividend_changes_no_shares():
    assert refused(market_of(Y, ONE_IN_CASH), [bought("a", "2026-04-02", 1000, "20.2")]) is None


def test_the_problem_of_the_records_comes_first():
    own = Paper("k", "SHA:600000", "n", "CNY", "a_share", (bought("a", "2026-03-07", 1, "1"),), (), (), Problem("moved", {"day": "x"}))
    from core.rule_check.judge import check_stock
    result = check_stock(market_of(A), R2, own, {})
    assert (result.problem.code, result.rows, result.checked, result.last_day, result.last_close) == ("moved", (), 0, "2026-03-13", D("9.1"))
