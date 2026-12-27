"""Both ways together (design 7.1): they have to agree on any owner, whoever obeys reads 0.00, and a mistake in the first way withholds the stock."""
import json
import random
import time
from collections import Counter
from dataclasses import replace
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

import numpy as np
import pytest

from backtesting.contracts import CorporateAction
from core.rule_check import money, path
from core.rule_check.follow import RuleOnStock
from core.rule_check.judge import check_stock
from core.rule_check.model import DEPARTURES, STATUSES, VERDICTS, Buy, Problem, Sale
from core.rule_check.money import FeeBook
from tests.rule_check.conftest import (
    A, A_LONG, ACCOUNT, BEFORE_A, C, ONE_FOR_ONE, PROFILE, R1, R2, beginning, bought, checked, market_of, paper_of, rule, sold, whole)
from tests.rule_check.owners import READY, WITH_LEVELS, a_market, an_owner, cases, engine_fills, market_word, profiles
from tests.rule_check.owners import paper_of as booked

D = Decimal
OTHER = "研究账户"
NAMED = {**{name: spec for name, spec in READY.items() if name != "hold"}, **WITH_LEVELS}
FIXTURE = Path(__file__).resolve().parents[2] / "dashboard" / "frontend" / "tests" / "fixtures" / "ruleCheck.json"



# -- any owner -----------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("seed", range(16))
def test_both_ways_agree_on_any_owner(seed):
    """2,400 of them: one purchase held, sold and bought back on one day, trades at random, with shares from before the records."""
    seen, owners = Counter(), 0
    for stock, paper in cases(f"owners {seed}", markets=5, rules=3, owners=10):
        result = check_stock(stock.market, stock.rule, paper, profiles())
        assert result.problem is None, (stock.market.ticker, stock.rule, paper)
        owners += 1
        booked_ids = {buy.id: buy for buy in paper.buys}
        for row in result.rows:
            seen[row.status] += 1
            assert row.buy is booked_ids[row.buy.id] or row.buy == booked_ids[row.buy.id]
            if row.counted:
                assert row.difference == row.actual.net - row.rule.net
                for side in (row.actual, row.rule):
                    assert side.net == side.gross - side.fee + side.dividends - (side.tax or 0)
        for row in result.bought:
            assert row.result == (row.rule.cost - row.cost if row.rule else sum((part.side.net for part in row.parts), D(0)) - row.cost)
        seen.update(result.verdicts.values())
        assert set(result.verdicts.values()) <= set(VERDICTS) and set(result.verdicts) == {buy.id for buy in paper.buys if buy.price is not None}
    assert owners == 150 and {"early", "late", "missed", "on_time"} <= set(seen) <= {*STATUSES, *VERDICTS}


# -- who does what the rule does -----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("seed", range(8))
def test_whoever_obeys_reads_nothing(seed):
    """Everything on its day and at its price, several purchases sold in one order, stops of their own, round after round."""
    rounds = 0
    for stock, paper in cases(f"obeys {seed}", markets=4, rules=5, owners=2, habits=("obeys",)):
        if paper.buys:
            result = check_stock(stock.market, stock.rule, paper, profiles())
            assert result.problem is None and whole(result) == 0 and not result.bought and not result.not_bought
            assert not [row for row in result.rows if row.status in DEPARTURES or row.status == "brief"]
            rounds += len(paper.sales)
    assert rounds > 30


@pytest.mark.parametrize("kind", ["main", "chinext", "star"])
@pytest.mark.parametrize("name", [name for name in NAMED if not NAMED[name].get("trailing_pct")])
def test_the_engine_itself_reads_nothing(name, kind):
    """A whole run of the engine as the owner: mainland, where nothing is sold on the day it is bought, and without a trailing
    line, which starts at the high of the day when the rule buys and at his price when he does (design D3)."""
    spec, trades, seed = NAMED[name], 0, -1
    while trades < 3:
        seed += 1
        market = a_market(random.Random(f"run {name} {kind} {seed}"), kind, 260)
        stock = RuleOnStock(market, spec, market_word(kind))
        paper = _ledger_of(stock, engine_fills(market, spec))
        if not paper.buys:
            continue
        result = check_stock(market, spec, paper, profiles())
        assert result.problem is None and whole(result) == 0, (seed, result.problem, whole(result))
        assert {row.status for row in result.rows} <= {"on_time", "due"} and not result.bought
        # An order of the engine is gone when the next session is a halt; here the rule buys at the first open after it (design 3.4).
        sessions = [session.strftime("%Y-%m-%d") for session in market.sessions]
        assert all(sessions[sessions.index(one.signal) + 1] not in stock.place for one in result.not_bought)
        trades += len(paper.sales)


def _ledger_of(stock, fills):
    """A run of the engine as it would be booked: what it holds after a bonus issue is whole shares."""
    market = stock.market
    book, buys, sales, splits, held = FeeBook(PROFILE, market.ticker, market.facts, stock.market_word), [], [], [], D(0)
    coming = [action for action in market.actions if action.share_ratio]
    for number, fill in enumerate([*fills, {"date": "9999"}]):
        while coming and coming[0].ex_date <= fill["date"]:
            action = coming.pop(0)
            grown = int(held * (1 + D(repr(action.share_ratio))))
            splits += [(action.ex_date, grown / held)] if held else []
            held = D(grown)
        if "side" in fill:
            quantity, price = D(repr(fill["quantity"])), D(repr(fill["price"]))
            entry, own = (Buy, buys) if fill["side"] == "buy" else (Sale, sales)
            own.append(entry(str(number), "A", fill["date"], quantity, price, book.fee(fill["side"], quantity, price, fill["date"])))
            held += quantity if entry is Buy else -quantity
    return replace(booked(stock), buys=tuple(buys), sales=tuple(sales), splits=tuple(splits))


# -- a wrong first way ---------------------------------------------------------------------------------------------------------

def _without_a_row(monkeypatch):
    whole_list = path._Walker._sale_rows

    def shorter(self):
        rows = whole_list(self)
        gone = max((row for row in rows if row.counted), key=lambda row: abs(row.difference), default=None)
        return tuple(row for row in rows if row is not gone or not gone.difference)
    monkeypatch.setattr(path._Walker, "_sale_rows", shorter)


def _one_day_late(monkeypatch):
    plain = RuleOnStock.__init__

    def late(self, *given):
        plain(self, *given)
        self.exit = np.roll(self.exit, 1)
    monkeypatch.setattr(RuleOnStock, "__init__", late)


MISTAKES = {
    "a row is left out": _without_a_row,
    "dividends are left out": lambda patch: patch.setattr(money.Money, "dividends", lambda self, after, until, units: D("0.00")),
    "the dividend tax is left out": lambda patch: patch.setattr(money.Money, "tax", lambda self, bought, until, units: D("0.00")),
    "a split is left out": lambda patch: patch.setattr(RuleOnStock, "shares_now", lambda self, at: D(1)),
    "an exit comes one day later": _one_day_late,
    "the rule never buys again": lambda patch: patch.setattr(path._Walker, "_rule_buys", lambda self, at: None),
    "first in, first out": lambda patch: patch.setattr(path._Walker, "_rank", lambda self, lot, at: (0, 0, lot.order)),
    "every sale is on time": lambda patch: patch.setattr(path._Walker, "_in_time", lambda self, lot, at: "on_time" if lot.asked is not None else "early"),
    "every purchase is asked for": lambda patch: patch.setattr(path._Walker, "_verdict", lambda self, at: ("asked" if self.stock.judges_entry else "none", "")),
    "a purchase refills the newest sale first": lambda patch: patch.setattr(path, "sorted", _backwards, raising=False),
    "a fee is taken twice": lambda patch: patch.setattr(FeeBook, "fee", _doubled(FeeBook.fee))}


def _backwards(items, key=None):
    return sorted(items, key=key, reverse=key is not None)


def _doubled(fee):
    return lambda self, *order: 2 * fee(self, *order)


def same_answer(one, other):
    """The same rows, purchases, signals and words. Only their order and the cent that is left over when a fee is shared out may differ."""
    def rows(result):
        found = [((row.buy.id, row.status, row.counted, row.day, row.sale_id or "", str(row.again and (row.again.event_id, row.again.day)),
                   row.actual.shares if row.actual else 0), row.difference or D(0)) for row in result.rows]
        found += [((row.buy.id, row.why, str([(part.kind, part.event_id, part.side.shares) for part in row.parts]), "", "", "", row.shares), row.result)
                  for row in result.bought]
        return sorted(found, key=repr)
    mine, its = rows(one), rows(other)
    return ([key for key, _ in mine] == [key for key, _ in its] and all(abs(a - b) <= D("0.02") for (_, a), (_, b) in zip(mine, its))
            and (one.not_bought, one.verdicts, set(one.holding)) == (other.not_bought, other.verdicts, set(other.holding)))


@lru_cache(maxsize=1)
def _right_answers():
    stocks = list(cases("mistakes", markets=8, rules=2, owners=5))
    return stocks, [check_stock(stock.market, stock.rule, paper, profiles()) for stock, paper in stocks]


@pytest.mark.parametrize("mistake", MISTAKES)
def test_a_wrong_first_way_is_noticed(mistake, monkeypatch):
    """Whenever the mistake changes anything in the answer, the answer is not given."""
    stocks, right = _right_answers()
    MISTAKES[mistake](monkeypatch)
    noticed = 0
    for (stock, paper), before in zip(stocks, right):
        assert before.problem is None
        try:
            now = check_stock(stock.market, stock.rule, paper, profiles())
        except ValueError as error:                      # more is sold than there is: the page withholds the stock too
            assert "more shares" in str(error)
            noticed += 1
            continue
        if now.problem is not None:
            assert (now.problem, now.rows, now.bought) == (Problem("two_ways"), (), ())
            noticed += 1
        else:
            assert same_answer(now, before), (mistake, stock.market.ticker, paper)
    assert noticed >= 5


# -- one stock in two accounts -------------------------------------------------------------------------------------------------

LATE = [bought("a", "2026-03-03", 1000, "10.10"), sold("s", "2026-03-12", 1000, "9.00", "9.50")]


def test_a_signal_he_followed_in_another_account_is_not_missed():
    """The signal of 03-17: bought on 03-18 by the other account, or too late there for this one."""
    market = market_of(A_LONG)
    everywhere = {ACCOUNT: PROFILE, OTHER: PROFILE}
    alone = checked(market, R2, LATE, profiles=everywhere)
    assert [(one.account, one.signal) for one in alone.not_bought] == [(ACCOUNT, "2026-03-17")]
    followed = checked(market, R2, [*LATE, bought("b", "2026-03-18", 100, "10.40", account=OTHER)], profiles=everywhere)
    assert followed.not_bought == () and followed.verdicts == {"a": "asked", "b": "asked"} and followed.checked == 2
    too_late = checked(market, R2, [*LATE, bought("b", "2026-03-24", 100, "11.00", account=OTHER)], profiles=everywhere)
    assert [one.signal for one in too_late.not_bought] == ["2026-03-17"]


def test_every_account_has_its_own_rates_and_its_own_fees():
    """The second account sells below the first one's minimum commission; the third has a trade without a fee, and so no fees at all."""
    dear = {**PROFILE, "a_share": {**PROFILE["a_share"], "commission_min": "50"}}
    trades = [entry for number, account in enumerate(("一", "二", "三")) for entry in (
        bought(f"a{number}", "2026-03-03", 1000, "10.10", "unknown" if account == "三" else None, account=account),
        sold(f"s{number}", "2026-03-12", 1000, "9.00", "9.50", account=account))]
    result = checked(market_of(A), R1, trades, profiles={"一": PROFILE, "二": dear, "三": PROFILE})
    assert [(row.buy.account, row.rule.fee, row.difference) for row in result.rows] == [
        ("一", D("9.77"), D("-349.73")), ("二", D("54.77"), D("-304.73")), ("三", None, D("-350.00"))]
    assert result.without_fees == ("三",) and result.checked == 3


def test_an_account_nobody_has_rates_for_has_the_dated_table():
    one, other = (checked(market_of(A), R1, LATE, profiles=rates).rows[0].rule for rates in ({}, {ACCOUNT: {}}))
    assert one == other and one.fee > 0


# -- what is withheld ----------------------------------------------------------------------------------------------------------

def test_a_rights_issue_while_only_the_rule_holds():
    """He has sold before the ex-date, the rule goes on: nobody knows whether it would have taken part."""
    market = market_of(C, [CorporateAction("2026-04-08", rights_ratio=0.3, rights_price=8.0)])
    trades = [bought("a", "2026-04-01", 1000, "20.00"), sold("s", "2026-04-03", 1000, "20.50")]
    own = paper_of(trades)
    held, gone = (check_stock(market, spec, own, {ACCOUNT: PROFILE}).problem for spec in (rule(max_hold_days=5), rule(max_hold_days=1)))
    assert held == Problem("rights", {"day": "2026-04-08"}) and gone is None


def test_a_withheld_stock_says_nothing_but_why():
    result = check_stock(market_of(C, ONE_FOR_ONE), R1, paper_of([bought("a", "2026-04-02", 1000, "20.2")]), {ACCOUNT: PROFILE})
    assert result.problem == Problem("split_unbooked", {"day": "2026-04-08", "ratio": "2"})
    assert (result.rows, result.bought, result.not_bought, result.verdicts, result.checked) == ((), (), (), {}, 0)
    assert (result.last_day, result.last_close) == ("2026-04-16", D("10.8"))


def test_only_trades_after_the_last_bar():
    result = check_stock(market_of(A), R1, paper_of([bought("a", "2026-03-16", 1000, "9.1")]), {ACCOUNT: PROFILE})
    assert result.problem is None and result.rows == () and result.checked == 0 and [side for side, _ in result.later] == ["buy"]


# -- the example answer of the page --------------------------------------------------------------------------------------------

FLAT = [(day, 9.1, 9.2, 9.0, 9.1) for day in ("2026-03-16", "2026-03-17", "2026-03-18", "2026-03-19", "2026-03-20", "2026-03-23", "2026-03-24", "2026-03-25")]
EXAMPLE = {
    "SHA:609999": (BEFORE_A + FLAT, [
        bought("a1", "2026-03-03", 1000, "10.10", "5.10"), bought("a2", "2026-03-05", 500, "9.80", "5.05"), sold("s1", "2026-03-05", 600, "9.75", "7.98"),
        sold("s2", "2026-03-10", 700, "9.10", "8.25"), beginning("2026-03-06", 300, OTHER), bought("a3", "2026-03-13", 300, "9.10", "5.03", account=OTHER),
        sold("later", "2026-03-26", 100, "9.10", "5.50")]),
    "SHE:309999": (A_LONG, [
        bought("b1", "2026-03-03", 1000, "10.10", "5.10", account=OTHER), bought("b2", "2026-03-24", 1000, "11.00", "5.11", account=OTHER),
        sold("s3", "2026-03-12", 1000, "9.00", "9.50", account=OTHER), bought("b3", "2026-03-03", 500, "10.10", "5.05")]),
    "SHA:609998": (A_LONG, [bought("c1", "2026-03-03", 1000, "10.10", "5.10", account=OTHER), sold("s4", "2026-03-10", 1000, "9.10", "9.64", account=OTHER)])}


def plain(value):
    return None if value is None else D(value)


def test_the_example_answer_of_the_page():
    """dashboard/frontend/tests/fixtures/ruleCheck.json was made by another program: these trades give every figure of it."""
    answer = json.loads(FIXTURE.read_text(encoding="utf-8"))
    results = {ticker: checked(market_of(bars, ticker=ticker), R2, trades, profiles={ACCOUNT: PROFILE, OTHER: PROFILE})
               for ticker, (bars, trades) in EXAMPLE.items()}
    rows = {f"{ticker}|{row.buy.id}|{row.number}": row for ticker, result in results.items() for row in result.rows}
    assert rows.keys() == {row["id"] for row in answer["rows"]}
    for expected in answer["rows"]:
        row = rows[expected["id"]]
        assert (row.buy.account, row.status, row.counted, row.day, row.sessions) == tuple(expected[key] for key in ("account", "status", "counted", "day", "sessions"))
        assert ((row.asked.decided, row.asked.day, row.asked.reason) if row.asked else (None,) * 3) == tuple(expected["rule"][key] for key in ("decided", "day", "reason"))
        for side, name in ((row.rule, "rule"), (row.actual, "actual")):
            printed = [getattr(side, key, None) for key in ("shares", "price", "gross", "fee", "dividends", "tax", "net")]
            shown = [expected["shares"][name], *(expected[name][key] for key in ("price", "gross", "fee", "dividends", "tax", "net"))]
            assert row.counted is False or printed == [plain(value) for value in shown], expected["id"]
        again = expected["again"]
        assert (row.again and (row.again.by, row.again.event_id, row.again.day, row.again.price, row.again.fee)) == (
            again and (again["by"], again["event_id"], again["day"], D(again["price"]), D(again["fee"])))
        assert row.difference == plain(expected["difference"])
    purchases = {f"{ticker}|{row.buy.id}": row for ticker, result in results.items() for row in result.bought}
    assert purchases.keys() == {row["id"] for row in answer["bought"]}
    for expected in answer["bought"]:
        row = purchases[expected["id"]]
        assert (row.why, row.last_signal, row.sessions) == (expected["why"], expected["last_signal"], expected["sessions"])
        assert (row.shares, row.fee, row.cost, row.result) == tuple(D(expected[key]) for key in ("shares", "fee", "cost", "result"))
        assert [(part.kind, part.event_id, part.day, part.side.net) for part in row.parts] == [
            (part["kind"], part["event_id"], part["day"], D(part["net"])) for part in expected["parts"]]
        assert (row.rule and (row.rule.signal, row.rule.day, row.rule.price, row.rule.cost)) == (
            expected["rule"] and (expected["rule"]["signal"], expected["rule"]["day"], D(expected["rule"]["price"]), D(expected["rule"]["cost"])))
    signals = [(one.account, one.signal, one.day, one.price, round(one.change * 100, 2)) for result in results.values() for one in result.not_bought]
    assert signals == [(one["account"], one["signal"], one["day"], D(one["price"]), D(one["change_pct"])) for one in answer["not_bought"]]
    assert sum(whole(result) for result in results.values()) == D(answer["total"]["difference_cny"])
    assert Counter(verdict for result in results.values() for verdict in result.verdicts.values()) == Counter({k: v for k, v in answer["purchases"].items() if v})
    refused = [(ticker, buy.account, problem.code) for ticker, result in results.items() for buy, problem in result.refused]
    assert refused == [("SHA:609999", OTHER, "opening_true")] and sum(len(result.holding) for result in results.values()) == answer["counts"]["holding"]
    assert sum(result.checked for result in results.values()) == answer["proof"]["checked"]


# -- time ----------------------------------------------------------------------------------------------------------------------

def test_a_stock_is_worked_out_quickly():
    """1,045 bars, ten purchases, a rule that comes and goes: far below what a second look at a page may take. Measured: about 0.1 s."""
    market = a_market(random.Random("quick"), "main", 1045)
    stock = RuleOnStock(market, READY["sma"], "a_share")
    dice = random.Random("ten purchases")
    owner = an_owner(dice, stock, "trades_at_random", first=60)
    while len(owner.buys) < 10:
        owner = an_owner(dice, stock, "trades_at_random", first=60)
    paper, times = booked(stock, owner), []
    for _ in range(3):
        begun = time.perf_counter()
        assert check_stock(market, READY["sma"], paper, profiles()).problem is None
        times.append(time.perf_counter() - begun)
    assert min(times) < 1.0
