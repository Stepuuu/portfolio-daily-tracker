"""The second way: two cash books kept from the booked trades alone (design 7.1). It is only worth something while it shares nothing with the first."""
import ast
import random
from decimal import Decimal
from pathlib import Path

import pytest

from core.rule_check import follow, judge, money, papers, path, proof
from core.rule_check.follow import NoPurchase, RuleOnStock
from core.rule_check.proof import NEVER, Books, verify
from tests.backtesting.random_records import KINDS
from tests.rule_check.conftest import A, C, ONE_FOR_ONE, PROFILE, R1, bought, market_of, rule, sold
from tests.rule_check.owners import a_market, a_rule, market_word

D = Decimal


def imports(module):
    """Every module this one takes something from, wherever in the file it does so."""
    out = set()
    for node in ast.walk(ast.parse(Path(module.__file__).read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            out |= {name.name for name in node.names}
        elif isinstance(node, ast.ImportFrom):
            assert not node.level
            out |= {node.module, *(f"{node.module}.{name.name}" for name in node.names)}
    return out


def test_the_second_way_takes_nothing_from_the_first():
    names = imports(proof)
    assert {name for name in names if name.startswith("core.")} <= {name for name in names if name.startswith("core.rule_check.model")}
    ours = {name for name in names if name.startswith("backtesting")}
    allowed = ("backtesting.analyzer.referee", "backtesting.contracts", "backtesting.analyzer")
    assert ours and all(name.startswith(allowed) for name in ours)
    assert not {name for name in names if "import_module" in name or name == "importlib"}


def test_the_first_way_takes_nothing_from_the_second():
    for module in (follow, path, money, papers):
        assert not [name for name in imports(module) if name.startswith("backtesting.analyzer") or "proof" in name], module.__name__
    assert "core.rule_check.proof" in imports(judge)


@pytest.mark.parametrize("seed", range(6))
def test_both_ways_find_the_same_sale(seed):
    """Any rule, any purchase: the session of the decision, that of the sale and its price; also of the rule's own purchase at an open."""
    dice, sales = random.Random(f"exits {seed}"), 0
    for number in range(5):
        kind = dice.choice(list(KINDS))
        market = a_market(dice, kind, 120, rights=True, off_ticks=number == 0)
        stock = RuleOnStock(market, a_rule(dice, market), market_word(kind))
        books = Books(market, stock.rule, PROFILE, market_word=market_word(kind))
        for at in range(1, stock.last + 1):
            price = stock.closes[at] * D(dice.choice(["1", "0.99", "1.003"]))
            for more in ({}, {"at_open": True}, {"levels": False}):
                one, other = stock.follow(at, price, **more), books.exit(at, price, **more)
                if isinstance(one, NoPurchase):
                    assert other is None
                    continue
                place = {None: NEVER, **stock.place}
                expected = (NEVER, NEVER, None) if one is None else (place[one.decided], place[one.day], one.price)
                assert tuple(other) == expected, (stock.days[at], more)
                sales += expected[1] != NEVER
            if not isinstance(stock.follow(at, price, at_open=True), NoPurchase):
                assert stock.pays(at) == books.pays(at)
    assert sales > 100


def test_two_cash_books_by_hand():
    """He sells 1,000 at 9.00 three days late, the rule at 9.35: 9,000 - 9.50 - (9,350 - 9.77) = -349.73."""
    market = market_of(A)
    books = Books(market, RuleOnStock(market, R1, "a_share").rule, PROFILE, market_word="a_share")
    difference, words = verify(books, [bought("a", "2026-03-03", 1000, "10.10")], [sold("s", "2026-03-12", 1000, "9.00", "9.50")], 3, fees=True)
    assert difference.quantize(D("0.01")) == D("-349.73")
    assert words == {"a": {"none": D(1000)}, "s": {"late, a, bars 4 and 5": D(1000)}}
    without, _ = verify(books, [bought("a", "2026-03-03", 1000, "10.10")], [sold("s", "2026-03-12", 1000, "9.00", "9.50")], 3, fees=False)
    assert without == D("-350")


def test_dividends_and_tax_of_one_side():
    market = market_of(C, ONE_FOR_ONE)
    books = Books(market, RuleOnStock(market, rule(max_hold_days=3), "a_share").rule, PROFILE, market_word="a_share")
    assert books.side("2026-04-02", 1, 10, D(2000)) == (1000, 200)
    assert books.side("2026-04-02", 5, 10, D(2000)) == (0, 200)          # the row began later; the tax is on all of them
    assert books.side("2026-04-02", 1, 3, D(2000)) == (0, 0)
