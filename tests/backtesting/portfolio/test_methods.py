"""The methods without code (portfolio/methods.py), asked on invented evenings."""
from decimal import Decimal

import numpy as np
import pytest

from backtesting.portfolio.contracts import Evening
from backtesting.portfolio.methods import above, band, fixed, top

DAYS = {"2024-01-31"}


def evening(day="2024-01-31", first=False, since=9, held=None, price=None, lines=None, fresh=None, halted=(), cash=0.0, lot=100):
    """``held`` shares at ``price`` by ticker, ``lines`` the signals."""
    lines = lines or {}
    held = held or dict.fromkeys(lines, 0)
    price = {ticker: Decimal(str((price or {}).get(ticker, 10))) for ticker in held}
    worth = {ticker: held[ticker] * price[ticker] for ticker in held}
    value = sum(worth.values(), Decimal(str(cash)))
    return Evening(day=day, value=value, first=first, since=since, worth=worth, held=held, fresh=frozenset(held if fresh is None else fresh),
                   halted=frozenset(halted), whole=lambda ticker, weight: int(value * Decimal(str(weight)) / price[ticker]) // lot * lot,
                   signal=lambda ticker: np.array(lines.get(ticker, []), dtype=float))


def test_fixed_parts_on_their_days():
    decide = fixed({"A": 0.6, "B": 0.4}, DAYS)
    assert decide(evening()) == {"A": 0.6, "B": 0.4}
    assert decide(evening("2024-01-30")) is None and decide(evening("2024-01-30", first=True)) == {"A": 0.6, "B": 0.4}


def test_a_band_looks_from_the_fifth_evening_on_and_only_at_stocks_that_traded():
    decide, off = band({"A": 0.6, "B": 0.4}, 0.05), dict(held={"A": 7000, "B": 3000})
    assert decide(evening(first=True, since=1, cash=1e5, held={"A": 0, "B": 0})) == {"A": 0.6, "B": 0.4}
    assert [decide(evening(since=since, **off)) is None for since in (1, 4, 5, 6)] == [True, True, False, False]
    assert decide(evening(fresh=["A"], **off)) and decide(evening(fresh=["B"], **off)) and decide(evening(fresh=[], **off)) is None
    assert decide(evening(held={"A": 6500, "B": 3500})) is None, "exactly five points are not more"
    assert decide(evening(held={"A": 6600, "B": 3400})) is not None


def test_a_band_wants_a_target_that_lies_nearer():
    decide = band({"A": 0.2, "B": 0.8}, 0.05)
    # One lot of A is 30 % of the account: ten points too much, but none at all would be twenty too few.
    assert decide(evening(held={"A": 100, "B": 700}, price={"A": 300, "B": 100})) is not None, "B is off as well, and can be mended"
    only_a = dict(held={"A": 100, "B": 700}, price={"A": 300, "B": 100}, fresh=["A"])
    assert decide(evening(**only_a)) is None
    # Without a share the target of nothing is the same number: no reason either.
    assert decide(evening(held={"A": 0, "B": 700}, price={"A": 300, "B": 100}, cash=3000, fresh=["A"])) is None
    # Twenty points too much: none at all is only ten too few.
    assert band({"A": 0.1, "B": 0.9}, 0.05)(evening(**only_a)) == {"A": 0.1, "B": 0.9}
    # A stock without a weight: the same rule.
    assert band({"B": 1.0}, 0.05)(evening(held={"A": 100, "B": 900})) == {"B": 1.0}


UP, DOWN, FLAT = [10, 11, 12], [12, 11, 10], [10, 9, 10]


def test_the_best_by_growth():
    lines = {"A": UP, "B": [10, 10, 15], "C": DOWN, "D": FLAT, "E": [1, 9]}
    assert top(2, 2, DAYS)(evening(lines=lines)) == {"B": 0.5, "A": 0.5}
    assert top(4, 2, DAYS)(evening(lines=lines)) == {"B": 0.25, "A": 0.25}, "falling and flat ones take no place, nor does one with too few sessions"
    assert list(top(4, 2, DAYS, skip_falling=False)(evening(lines=lines))) == ["B", "A", "D", "C"]
    assert top(1, 1, DAYS)(evening(lines=lines)) == {"E": 1.0}
    assert top(2, 2, DAYS)(evening("2024-01-30", lines=lines)) is None and top(2, 2, set())(evening("2024-01-30", first=True, lines=lines))
    assert top(2, 2, DAYS)(evening(lines={"A": DOWN, "B": []})) == {}, "nothing is an answer too: sell"


def test_ties_go_by_the_order_of_the_list_also_with_the_noise_of_floats():
    lines = {"A": [0.1 * 3, 0.3 * 1.1], "B": [0.3, 0.33], "C": [30, 33]}
    assert len({line[1] / line[0] for line in lines.values()}) > 1, "the floats differ"
    assert list(top(2, 1, DAYS)(evening(lines=lines))) == ["A", "B"]
    assert list(top(2, 1, DAYS)(evening(lines=dict(reversed(lines.items()))))) == ["C", "B"]


def test_a_halted_stock_is_not_newly_chosen_but_keeps_its_rank():
    lines = {"A": UP, "B": [10, 10, 15]}
    for decide, whole in ((top(1, 2, DAYS), 1.0), (above(2, DAYS), 0.5)):
        assert "B" in decide(evening(lines=lines))
        assert decide(evening(lines=lines, halted=["B"])) == {"A": whole}
        assert "B" in decide(evening(lines=lines, held={"A": 0, "B": 100}, halted=["B"]))


def test_above_its_average():
    lines = {"A": UP, "B": DOWN, "C": [10, 10, 10], "D": [9, 12]}
    assert above(3, DAYS)(evening(lines=lines)) == {"A": 0.25}, "a close equal to the average is not above it; two sessions are too few"
    assert above(2, DAYS)(evening(lines=lines)) == {"A": 0.25, "D": 0.25}
    assert above(3, DAYS)(evening("2024-01-30", lines=lines)) is None
    noisy = [5.2271457322826665] * 5                                    # five equal numbers: their sum divided by five may be a hair less
    assert above(5, DAYS)(evening(lines={"A": noisy, "B": [0.1, 0.2, 0.3, 0.4, 0.25]})) == {}


def test_impossible_settings():
    for wrong in (lambda: top(0, 60, DAYS), lambda: top(3, 0, DAYS), lambda: above(0, DAYS)):
        with pytest.raises(ValueError):
            wrong()
