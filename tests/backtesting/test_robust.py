"""Ranges and probabilities (analyzer/robust.py) against published figures, hand values and simulation."""
import math

import numpy as np
import pytest

from backtesting.analyzer import robust


def series(sharpe, count, skew=0.0, seed=1):
    """Returns whose sample has exactly this daily Sharpe ratio."""
    values = np.random.default_rng(seed).normal(size=count)
    values = (values - values.mean()) / values.std(ddof=1)
    return 0.01 * (values + sharpe)


# ------------------------------------------------------------------ Lo (2002) and Wilson (1927)

def test_the_range_of_a_sharpe_ratio_is_that_of_lo():
    # S = 1 a year over 252 days: 1 +- 1.96 sqrt(252 (1 + S^2/2) / 252) = 1 +- 1.96 x 1.00099
    low, high = robust.sharpe_range(series(1 / math.sqrt(252), 252))
    assert (low, high) == (pytest.approx(1 - 1.9619, abs=1e-3), pytest.approx(1 + 1.9619, abs=1e-3))
    # Ten years are ten times the data: the range shrinks by sqrt(10).
    wide = robust.sharpe_range(series(1 / math.sqrt(252), 2520))
    assert (wide[1] - wide[0]) == pytest.approx((high - low) / math.sqrt(10), rel=1e-6)


def test_the_range_holds_the_true_ratio_in_95_of_100_samples():
    dice, true, held = np.random.default_rng(7), 0.05, 0
    for _ in range(10_000):
        low, high = robust.sharpe_range(dice.normal(true * 0.01, 0.01, 750))
        held += low <= true * math.sqrt(252) <= high
    assert 0.945 <= held / 10_000 <= 0.955


@pytest.mark.parametrize("wins, count, low, high", [(18, 30, 0.4232, 0.7541), (3, 5, 0.2307, 0.8824), (0, 10, 0.0, 0.2775), (10, 10, 0.7225, 1.0)])
def test_the_range_of_a_win_rate_is_that_of_wilson(wins, count, low, high):
    assert robust.wilson(wins, count) == (pytest.approx(low, abs=1e-4), pytest.approx(high, abs=1e-4))


def test_no_trades_no_range():
    assert robust.wilson(0, 0) is None


# ------------------------------------------------------------------ Bailey and Lopez de Prado

def test_the_probability_of_the_paper():
    # The Sharpe Ratio Efficient Frontier (2012): 24 months, yearly ratio 1.59 (0.458 a month), skew -2.448, kurtosis 10.164: 0.913 against 0;
    # with a normal curve 0.982.
    assert robust.probability_of(0.458, 24, -2.448, 10.164) == pytest.approx(0.913, abs=2e-3)
    assert robust.probability_of(0.458, 24, 0.0, 3.0) == pytest.approx(0.982, abs=2e-3)


@pytest.mark.parametrize("tries, expected", [(100, 0.9004), (46, 0.9505)])
def test_the_deflated_ratio_of_the_paper(tries, expected):
    # The Deflated Sharpe Ratio (2014): yearly ratio 2.5, 250 observations a year for 5 years, variance of the tries 1/2 a year, skew -3, kurtosis 10.
    best = robust.expected_best(tries, 0.5 / 250)
    assert robust.probability_of(2.5 / math.sqrt(250), 1250, -3, 10, best) == pytest.approx(expected, abs=1e-4)


def test_the_expected_best_is_what_the_best_of_useless_methods_shows():
    dice = np.random.default_rng(3)
    for tries in (5, 12, 100):
        best = dice.normal(0, 0.03, (20_000, tries)).max(axis=1).mean()
        assert robust.expected_best(tries, 0.03 ** 2) == pytest.approx(best, rel=0.05)
    assert robust.expected_best(1, 0.01) == 0.0 == robust.expected_best(50, 0.0)


def test_one_try_is_the_plain_probability_and_more_tries_only_lower_it():
    excess = series(0.08, 1000)
    chances = [robust.deflated(excess, tries) for tries in (1, 2, 5, 20, 100, 1000)]
    assert chances[0] == robust.probability(excess) and chances == sorted(chances, reverse=True) and chances[0] > 0.95 > chances[-1]
    # Without the ratios of the tries, their variance is that of a ratio without skill: 1 / (n - 1).
    assert robust.deflated(excess, 20) == robust.deflated(excess, 20, 1 / 999)


def test_the_length_that_is_needed_brings_the_probability_to_95_percent():
    excess = series(0.05, 1500, seed=5)
    needed = robust.min_returns(excess)
    skew, kurtosis = robust.moments(excess)
    assert robust.probability_of(robust.daily_sharpe(excess), 1500, skew, kurtosis) == robust.probability(excess)
    spread = 1 - skew * 0.05 + (kurtosis - 1) / 4 * 0.05 ** 2
    assert (0.05 * math.sqrt(needed - 1)) / math.sqrt(spread) == pytest.approx(1.6449, abs=1e-3)
    assert robust.min_returns(series(-0.02, 500)) is None is robust.min_returns(series(0.05, 1500), benchmark=0.06)


@pytest.mark.parametrize("excess", [[], [0.01], [0.0] * 500, [0.001] * 500, list(series(0.1, 59))])
def test_no_figure_without_enough_returns_that_differ(excess):
    assert robust.sharpe_range(excess) is robust.yearly_sharpe(excess) is robust.probability(excess) is robust.deflated(excess, 3) is robust.min_returns(excess) is None


# ------------------------------------------------------------------ random entries

def trade(buy, sell, earned, cost=1000.0, fees=0.0):
    return {"buy_date": buy, "sell_date": sell, "open": sell is None, "return": earned, "cost": cost, "fees": fees, "slippage": 0.0, "dividend_tax": 0.0}


def test_random_entries_put_a_perfect_method_on_top_and_the_worst_at_the_bottom():
    days = [f"d{number:04}" for number in range(400)]
    opens = 100 * np.cumprod(1 + 0.02 * np.where(np.arange(400) % 20 < 10, 1, -1))              # ten days up, ten days down
    rising = [trade(days[at], days[at + 10], opens[at + 10] / opens[at] - 1) for at in range(19, 380, 20)]
    falling = [trade(days[at], days[at + 10], opens[at + 10] / opens[at] - 1) for at in range(9, 380, 20)]
    good, bad = (robust.random_entries(rows, days, opens, [1.0] * len(rows)) for rows in (rising, falling))
    assert good["percentile"] == 1.0 and bad["percentile"] == 0.0 and good["draws"] == 1000
    assert robust.random_entries(rising, days, opens, [1.0] * len(rising)) == good               # the same every time
    assert robust.random_entries(rising, days, opens, [1.0] * len(rising), seed=1)["median_return"] != good["median_return"]


def test_random_entries_of_a_method_without_skill_are_in_the_middle():
    dice, places = np.random.default_rng(11), []
    days = [f"d{number:04}" for number in range(500)]
    for run in range(200):
        opens = 100 * np.cumprod(1 + dice.normal(0.0005, 0.02, 500))
        starts = np.sort(dice.choice(48, 12, replace=False)) * 10
        rows = [trade(days[at], days[at + 7], opens[at + 7] / opens[at] - 1) for at in starts]
        places.append(robust.random_entries(rows, days, opens, [1.0] * 12, seed=run, draws=200)["percentile"])
    assert 0.44 < np.mean(places) < 0.56 and 0.05 < np.mean(np.array(places) > 0.9) < 0.16


def test_random_trades_pay_the_same_costs_and_never_overlap():
    days, flat = [f"d{number}" for number in range(30)], [10.0] * 30
    rows = [trade(days[at], days[at + 5], -0.01, fees=10.0) for at in (0, 10, 20)]
    out = robust.random_entries(rows, days, flat, [1.0] * 3)
    assert out["median_return"] == pytest.approx(0.99 ** 3 - 1) and out["percentile"] == 0.5      # prices never move: every draw is the run
    # 3 x 9 days fit into 29 steps in few ways, 3 x 10 do not fit at all.
    assert robust.random_entries([trade(days[at], days[at + 9], 0.0) for at in (0, 9, 18)], days, flat, [1.0] * 3) is not None
    assert robust.random_entries([trade(days[at], days[at + 10], 0.0) for at in (0, 9, 19)], days, flat, [1.0] * 3) is None


# ------------------------------------------------------------------ slippage

def test_the_slippage_at_which_a_method_only_equals_holding():
    result = lambda slip: 1.5 * (1 - slip) ** 80 - 1                                             # noqa: E731 - 40 round trips
    reruns = [(slip, result(slip)) for slip in (0.0, 0.0002, 0.0004, 0.0006)]
    exact = 1 - (1.2 / 1.5) ** (1 / 80)
    assert robust.break_even_slippage(reruns, 0.2) == pytest.approx(exact, rel=2e-3)              # beyond the reruns
    assert robust.break_even_slippage(reruns, result(0.0003)) == pytest.approx(0.0003, rel=1e-3)     # between two
    assert robust.break_even_slippage(reruns, 0.6) is None                                       # behind already
    assert robust.break_even_slippage([(0.0, 0.5), (0.0002, 0.5)], 0.2) is None                  # slippage changes nothing
    assert robust.break_even_slippage(reruns, None) is None is robust.break_even_slippage(reruns[:1], 0.2)


# ------------------------------------------------------------------ the record of the page

def test_every_figure_that_is_missing_has_a_reason():
    from tests.backtesting.test_english import CHINESE
    from core.texts import english
    days, opens = [f"d{number}" for number in range(100)], [10.0] * 100
    few = [trade("d1", "d2", 0.1)] * 3
    for excess, options in (([], {}), (series(0.1, 30), {}), ([0.0] * 100, {}), (series(-0.1, 100), {}), (series(0.1, 100), {"single": True})):
        out = robust.robust(excess, few, days, opens, [1.0] * 3, **options)
        for name in ("random_entry", "psr", "dsr", "min_years"):
            assert (out[name] is None) == (name in out["missing"]), name
        assert not [text for text in out["missing"].values() if CHINESE.search(english(text))]
    # What is left after the luck of picking is the same figure that the title of the trust panel goes by: against the same exposure.
    full = robust.robust(series(0.1, 100), [trade(f"d{at}", f"d{at + 2}", 0.01) for at in range(0, 60, 5)], days, opens, [1.0] * 12, tries=3, stocks=2,
                         chance=robust.chance_of(series(0.05, 100), 5))
    assert full["missing"] == {} and (full["tries"], full["other_stocks"]) == (3, 2) and full["dsr"] < full["psr"] and full["min_years"] > 0
