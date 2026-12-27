"""strategies/indicators.py: the formulas against numbers worked out by hand and against factors/technical.py, that none of them looks ahead, how a
value is brought to the prices of a day, and when two numbers are the same."""
import math
import re

import numpy as np
import pandas as pd
import pytest

from backtesting.factors.technical import TechnicalFactors
from backtesting.strategies import indicators as ind
from backtesting.strategies.indicators import INDICATORS, args_of, group_of, label_of
from tests.backtesting.strategy_runs import prices
from tests.backtesting.golden import golden

NAN = math.nan


def column(*values):
    return pd.Series(values, index=pd.bdate_range("2024-01-01", periods=len(values)), dtype=float)


def table(days=400, seed=1):
    return prices(days, seed)


def same(left, right, tolerance=1e-9):
    np.testing.assert_allclose(np.asarray(left, dtype=float), np.asarray(right, dtype=float), rtol=tolerance, atol=1e-9, equal_nan=True)


# -- by hand ---------------------------------------------------------- #

def test_averages_by_hand():
    same(ind.sma(column(1, 2, 3, 6), 3), [NAN, NAN, 2, 11 / 3])
    same(ind.ema(column(1, 2, 3), 3), [1, 1.5, 2.25])                                    # a = 2 / 4
    same(ind.wilder(np.array([NAN, 3.0, 5.0, 1.0]), 2), [NAN, NAN, 4, 2.5])              # mean of the first two, then (4 * 1 + 1) / 2


def test_rsi_by_hand():
    # Changes +2 -1 +1 -2: mean gain 1, mean loss .5; then 1 and .25; then .5 and 1.125.
    same(ind.rsi(column(10, 12, 11, 12, 10), 2), [NAN, NAN, 100 - 100 / 3, 80, 100 - 100 / (1 + .5 / 1.125)])
    same(ind.rsi(column(1, 2, 3, 4), 2), [NAN, NAN, 100, 100])
    assert np.isnan(ind.rsi(column(5, 5, 5, 5), 2)).all(), "a price that never moved has no RSI"


def test_macd_is_the_difference_and_not_twice_that():
    close = table()["close"]
    dif, dea, bar = ind.macd(close, 12, 26, 9)
    same(dif, close.ewm(span=12, adjust=False).mean() - close.ewm(span=26, adjust=False).mean())
    same(bar, dif - dea)


def test_bollinger_divides_by_the_number_of_days():
    """Of all n closes, not of a sample: Bollinger's own definition and that of the other tools. Squares around 3: 4 + 1 + 0 + 9 = 14."""
    upper, middle, lower = ind.boll(column(1, 2, 3, 6), 4, 2)
    assert middle.iloc[-1] == 3 and upper.iloc[-1] == pytest.approx(3 + 2 * math.sqrt(14 / 4)) and lower.iloc[-1] == pytest.approx(3 - 2 * math.sqrt(14 / 4))
    features = TechnicalFactors.bollinger_bands(column(1, 2, 3, 6), 4, 2)          # the columns a strategy finds in its bars
    assert [line.iloc[-1] for line in features] == pytest.approx([line.iloc[-1] for line in (upper, middle, lower)])
    # The volatility is that of a sample: / (n - 1).
    assert ind.deviation(column(1, 2, 3, 6), 4).iloc[-1] == pytest.approx(math.sqrt(14 / 3))


def test_atr_by_hand_counts_from_the_second_bar():
    high, low, close = column(10, 12, 11, 15), column(9, 10, 8, 14), column(9.5, 11, 9, 14.5)
    # Ranges 2.5 (12 - 9.5), 3 (11 - 8), 6 (15 - 9): (2.5 + 3) / 2, then (2.75 + 6) / 2.
    same(ind.atr(high, low, close, 2), [NAN, NAN, 2.75, 4.375])


def test_the_highest_and_lowest_leave_out_today():
    same(ind.highest(column(3, 5, 4, 9), 2), [NAN, NAN, 5, 5])
    same(ind.lowest(column(3, 5, 4, 1), 2), [NAN, NAN, 3, 4])


def test_change_and_volatility_are_in_percent():
    same(ind.change_pct(column(10, 11, 9.9), 1), [NAN, 10, -10])
    close = column(10, 11, 10, 12)
    steps = np.log([1.1, 10 / 11, 1.2])
    same(ind.volatility(close, 3), [NAN, NAN, NAN, np.std(steps, ddof=1) * math.sqrt(252) * 100])


def test_kdj_by_hand_and_50_on_a_flat_price():
    high, low, close = column(12, 12, 14), column(10, 10, 11), column(11, 12, 12)
    # Raw values 50, 100, 50 of (10..12), (10..12), (10..14) over 2 days: from the second bar on 100, 50.
    k, d, j = ind.kdj(high, low, close, 2, 3, 3)
    same(k, [NAN, 100, (2 * 100 + 50) / 3])
    same(d, [NAN, 100, (2 * 100 + 250 / 3) / 3])
    same(j, 3 * k - 2 * d)
    flat = column(7, 7, 7)
    same(ind.kdj(flat, flat, flat, 2, 3, 3)[0], [NAN, 50, 50])


# -- the library's other formulas ---------------------------------------- #

@pytest.mark.parametrize("seed", range(3))
def test_they_agree_with_factors_technical(seed):
    bars = table(seed=seed)
    close, high, low = bars["close"], bars["high"], bars["low"]
    other = TechnicalFactors
    for n in (5, 20, 60):
        same(ind.sma(close, n), other.sma(close, n))
        same(ind.ema(close, n).iloc[n:], other.ema(close, n).iloc[n:])
    same(ind.rsi(close, 14), other.rsi(close, 14))
    for mine, theirs in zip(ind.boll(close, 20, 2), other.bollinger_bands(close, 20, 2)):
        same(mine, theirs)
    same(ind.atr(high, low, close, 14), other.atr(high, low, close, 14))
    dif, dea, _ = other.macd(close, 12, 26, 9)
    same(ind.macd(close, 12, 26, 9)[0].iloc[60:], dif.iloc[60:])
    same(ind.macd(close, 12, 26, 9)[1].iloc[60:], dea.iloc[60:])


# -- properties of the whole list -------------------------------------------- #

@pytest.mark.parametrize("name", INDICATORS)
def test_no_indicator_knows_a_later_bar(name):
    item, bars = INDICATORS[name], table(160)
    whole = item.make(bars, **args_of(item)).to_numpy()
    changed = bars.copy()
    changed.iloc[100:] *= 3.7
    np.testing.assert_array_equal(item.make(changed, **args_of(item)).to_numpy()[:100], whole[:100])
    np.testing.assert_array_equal(item.make(bars.iloc[:100], **args_of(item)).to_numpy(), whole[:100])


@pytest.mark.parametrize("name", INDICATORS)
def test_the_scale_of_an_indicator_is_what_it_says(name):
    """Twice the prices give twice a price and the same RSI; volumes only move what is made of them."""
    item, bars = INDICATORS[name], table(160)
    before = item.make(bars, **args_of(item)).to_numpy()
    dearer, busier = bars.copy(), bars.copy()
    dearer[["open", "high", "low", "close"]] *= 2
    busier["volume"] *= 2
    same(item.make(dearer, **args_of(item)), before * (2 if item.scale == "price" else 1), 1e-7)
    same(item.make(busier, **args_of(item)), before * (2 if item.scale == "shares" else 1))


@pytest.mark.parametrize("name", [name for name, item in INDICATORS.items() if item.args])
def test_after_its_look_back_an_indicator_has_forgotten_where_it_began(name):
    """The value over the last ``lookback`` + 1 bars is within 0.1 % of the one over a long history."""
    item, bars = INDICATORS[name], table(900, seed=5)
    args = args_of(item)
    needed = math.ceil(item.lookback(args)) + 1
    size = bars["close"].iloc[-1] if item.scale == "price" else 100.0 if item.unit == "index" else 0.0
    whole, short = item.make(bars, **args).iloc[-1], item.make(bars.iloc[-needed:], **args).iloc[-1]
    assert short == pytest.approx(whole, rel=1e-3, abs=size * 1e-3)


# -- as of a day ----------------------------------------------------------------- #

def test_values_are_seen_in_the_prices_of_the_day():
    """golden/ledger.json, as_of: a dividend of 1.2 and one new share for one before the fourth bar."""
    case = golden()["as_of"]
    raw = pd.DataFrame({name: case[name] for name in ("close", "high", "low", "volume")}, dtype=float)
    factor, shares = np.array([1, 1, 1, 1 / 0.45, 1 / 0.45]), np.array(case["S"], dtype=float)
    frame = pd.DataFrame({name: raw[name] * factor for name in ("close", "high", "low")}).assign(volume=raw["volume"] / shares)

    def seen(name, back=0, **args):
        item = INDICATORS[name]
        return ind.as_of(item.make(frame, **args_of(item, args)).to_numpy(), item.scale, factor, shares, back)
    for bar, values in case["seen_at_bar"].items():
        at = int(bar) - 1
        for back, close in enumerate(reversed(values["close"])):
            assert seen("close", back)[at] == pytest.approx(close, abs=1e-6)
            assert seen("volume", back)[at] == pytest.approx(values["volume"][-1 - back])
        for key, name, back, args in (("sma3", "sma", 0, {"period": 3}), ("sma3_offset_1", "sma", 1, {"period": 3}), ("ema2", "ema", 0, {"period": 2}),
                                      ("atr2", "atr", 0, {"period": 2}), ("change_pct_1", "change_pct", 0, {"period": 1}),
                                      ("volume_sma3", "volume_sma", 0, {"period": 3}), ("highest_close_2", "highest_close", 0, {"period": 2})):
            if values[key] is None:
                assert np.isnan(seen(name, back, **args)[at])
            else:
                assert seen(name, back, **args)[at] == pytest.approx(values[key], abs=1e-4), (bar, key)


# -- equal -------------------------------------------------------------------------- #

def test_rounding_is_no_difference():
    assert not ind.above(0.1 + 0.2, 0.3) and not ind.above(0.3, 0.1 + 0.2)
    assert ind.compare(0.1 + 0.2, "<=", 0.3) and ind.compare(0.3, ">=", 0.1 + 0.2)
    assert ind.above(100.0001, 100) and ind.compare(100, "<", 100.0001)
    assert not ind.above(1e-10, 0), "1 is the unit"
    assert not ind.above(1e-7, 0, unit=1500) and ind.above(1e-5, 0, unit=1500), "the price is the unit of a MACD"


@pytest.mark.parametrize("op", (">", "<", ">=", "<="))
def test_a_missing_value_makes_every_comparison_false(op):
    assert not ind.compare(NAN, op, 1) and not ind.compare(1, op, NAN) and not ind.compare(NAN, op, NAN)


def test_a_flat_price_gives_no_macd_signal():
    close = column(*[10.1] * 200)
    dif, dea, _ = ind.macd(close * 1.0000000000000002, 12, 26, 9)
    assert not ind.above(dif, dea, close).any() and not ind.above(dea, dif, close).any()


# -- names --------------------------------------------------------------------------- #

def test_lines_have_names_for_people_and_for_programs():
    assert INDICATORS["sma"].name({"period": 20}) == "SMA 20" and INDICATORS["sma"].key({"period": 20}) == "sma_20"
    assert INDICATORS["highest"].name({"period": 20}) == "最高价 20"
    for item in INDICATORS.values():                  # one form for all: the name, a space, the numbers
        assert not item.args or re.fullmatch(r"\S+( \S+)* [\d.]+(/[\d.]+)*", item.name({arg.key: arg.default for arg in item.args})), item.id


@pytest.mark.parametrize("source, label, group", [(None, "SMA 20", "price"), ("volume", "均量 20", "volume"), ("high", "SMA 20 · 最高价", "key"), ("", "SMA 20", "key")])
def test_a_line_says_what_it_was_made_of(source, label, group):
    assert label_of(INDICATORS["sma"], {"period": 20}, source) == label and group_of(INDICATORS["sma"], source, "key") == group
    assert INDICATORS["boll_upper"].key({"period": 20, "width": 2.5}) == "boll_upper_20_2.5"


def test_the_list_for_the_page_is_that_of_the_contract():
    listed = ind.listed()
    assert [item["id"] for item in listed] == [
        "close", "open", "high", "low", "volume", "amount", "sma", "ema", "rsi", "macd_dif", "macd_dea", "macd_hist", "boll_upper", "boll_mid",
        "boll_lower", "atr", "highest_close", "lowest_close", "highest", "lowest", "volume_sma", "change_pct", "volatility", "kdj_k", "kdj_d"]
    assert {item["unit"] for item in listed} == {"price", "shares", "money", "percent", "index"}
    assert listed[9]["args"][0] == {"key": "fast", "label": "快线天数", "default": 12, "min": 1, "max": 1000}
