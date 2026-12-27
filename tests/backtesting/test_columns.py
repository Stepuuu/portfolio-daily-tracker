"""strategies/columns.py, the function form: position(bars) and the columns it works with."""
import math

import numpy as np
import pandas as pd
import pytest

from backtesting.contracts import CorporateAction, FutureDataError, StrategyError
from backtesting.strategies import indicators
from backtesting.strategies.columns import Bars, PositionStrategy, own_column, wanted_shares
from backtesting.write import (
    Param, atr, boll, change_pct, cross_above, cross_below, ema, highest, hold, kdj, lowest, macd, rsi, sma, volatility,
)
from tests.backtesting.strategy_runs import fills, market, orders, prices, run

RAW = prices(200)
DAYS = [day.strftime("%Y-%m-%d") for day in RAW.index]


def table(days=60, factor=None):
    bars = prices(days)
    return bars.assign(factor=np.ones(days) if factor is None else factor, share_factor=1.0)


def wanted(position, bars=None, **params):
    return wanted_shares(position, table() if bars is None else bars, params)[0]


def ran(position, bars=RAW, actions=(), start=100, **params):
    return run(PositionStrategy.of(position), market(bars, actions), start=DAYS[start], **params)


# -- columns ------------------------------------------------------------------- #

def test_the_functions_are_the_formulas_of_indicators():
    data = table(120)
    bars, close = Bars(data), data["close"]
    for mine, theirs in ((sma(bars.close, 20), indicators.sma(close, 20)), (ema(bars.close, 20), indicators.ema(close, 20)),
                         (rsi(bars.close), indicators.rsi(close, 14)), (highest(bars.high, 5), indicators.highest(data["high"], 5)),
                         (lowest(bars.low, 5), indicators.lowest(data["low"], 5)), (change_pct(bars.close, 3), indicators.change_pct(close, 3)),
                         (volatility(bars.close, 20), indicators.volatility(close, 20)), (atr(bars, 14), indicators.atr(data["high"], data["low"], close, 14)),
                         *zip(macd(bars.close), indicators.macd(close)), *zip(boll(bars.close, 20, 2), indicators.boll(close, 20, 2)),
                         *zip(kdj(bars), indicators.kdj(data["high"], data["low"], close)[:2])):
        np.testing.assert_array_equal(mine.to_numpy(), theirs.to_numpy())


def test_prices_are_without_steps_and_the_traded_ones_are_there_too():
    factor = np.r_[np.ones(30), np.full(30, 2.0)]
    bars = Bars(table(60, factor))
    np.testing.assert_allclose(bars.real_close.to_numpy(), bars.close.to_numpy() / factor)
    np.testing.assert_array_equal(bars.raw_close.to_numpy(), bars.real_close.to_numpy())
    assert len(bars) == 60 and list(bars.dates) == list(bars.close.index) and bars["open"].equals(bars.open)


def test_what_is_done_to_a_column_does_not_change_the_bars():
    bars = Bars(table())
    first = bars.close.iloc[0]
    mine = bars.close
    mine.iloc[0] = 0
    assert bars.close.iloc[0] == first


def test_comparisons_know_rounding_and_missing_values():
    bars = Bars(table())
    third = bars.close * 0 + 0.1 + 0.2
    assert not (third > 0.3).any() and (third >= 0.3).all() and (third == 0.3).all() and not (third != 0.3).any()
    late = sma(bars.close, 20)
    assert not (late > 0).iloc[:19].any() and (late > 0).iloc[19:].all() and not (late <= 1e9).iloc[:19].any()


def test_a_cross_and_hold():
    data = table(120)
    bars = Bars(data)
    up, down = cross_above(bars.close, sma(bars.close, 5)), cross_below(bars.close, sma(bars.close, 5))
    close, ma = data["close"], data["close"].rolling(5).mean()
    np.testing.assert_array_equal(up.to_numpy(), ((close > ma) & (close.shift(1) <= ma.shift(1))).to_numpy())
    np.testing.assert_array_equal(down.to_numpy(), ((close < ma) & (close.shift(1) >= ma.shift(1))).to_numpy())
    index = pd.bdate_range("2024-01-01", periods=6)
    enter, leave = pd.Series([0, 1, 1, 0, 1, 0], index).astype(bool), pd.Series([1, 1, 0, 1, 1, 0], index).astype(bool)
    assert hold(enter, leave).astype(int).tolist() == [0, 1, 1, 0, 1, 1], "while nothing is held only enter counts, then only leave"


@pytest.mark.parametrize("look", [
    lambda c: c.shift(-1), lambda c: c.shift(periods=-1), lambda c: c.diff(-1), lambda c: c.pct_change(-2), lambda c: c.rolling(5, center=True), lambda c: c.bfill(),
    lambda c: c.interpolate(),
])
def test_looking_ahead_is_refused(look):
    with pytest.raises(FutureDataError) as caught:
        look(Bars(table()).close)
    assert caught.value.problem["hint"]


# -- the answer ------------------------------------------------------------------------ #

def test_true_shares_and_missing_values():
    assert set(wanted(lambda bars: bars.close > sma(bars.close, 5))) <= {0.0, 1.0}
    assert wanted(lambda bars: (bars.close > 0) * 0.5).tolist() == [0.5] * 60
    assert wanted(lambda bars: [1] * len(bars)).tolist() == [1.0] * 60
    values, _, gaps, first = wanted_shares(lambda bars: (bars.close > 0) * 1.0 * bars.close.where(bars.close.index != bars.close.index[40]) / bars.close, table(), {})
    assert values[40] == 0 and (gaps, first) == (1, table().index[40].strftime("%Y-%m-%d"))


@pytest.mark.parametrize("position, words, hint", [
    (lambda bars: None, "没有返回值", "return"),
    (lambda bars: 1, "返回了 1，要返回每天一个值的一列", "return bars.close > 0"),
    (lambda bars: "买", "返回了 '买'", ""),
    (lambda bars: (bars.close, bars.open), "返回了 2 样东西", ""),
    (lambda bars: {"a": 1}, "返回了 dict", ""),
    (lambda bars: (bars.close > 0).iloc[5:], "返回了 55 个值，行情有 60 天", "dropna"),
    (lambda bars: ["买"] * len(bars), "有 '买'，不是数字", "True"),
    (lambda bars: (bars.close > 0) * 95, "仓位是 95", "0.95"),
    (lambda bars: sma(bars.close, 5), "仓位是", "不是价格"),
    (lambda bars: (bars.close > 0) * -1, "仓位是 -1", "做空"),
    (lambda bars: 1 if bars.close > 5 else 0, "不能直接当成是或否", "&"),
    (lambda bars: bars.close[3] > 5, "不能写 3", "shift(1)"),
    (lambda bars: bars.clos > 5, "bars 里没有 clos", "bars.close"),
    (lambda bars: bars.rolling(5), "不能直接 .rolling", "bars.close.rolling"),
    (lambda bars: sma(20) > 5, "sma 要先写一列数据", "sma(bars.close, 20)"),
    (lambda bars: sma(bars, 20) > 5, "不是整张 bars", "sma(bars.close, 20)"),
    (lambda bars: atr(bars.close) > 5, "要整张 bars", "atr(bars)"),
    (lambda bars: sma(bars.close, 2.5) > 5, "要是整数", "sma(bars.close, 20)"),
    (lambda bars: bars.close > "5", "不能和 '5' 比较", ""),
    (lambda bars: hold(bars.close, bars.open), "hold 要两列是或否", ""),
    (lambda bars: setattr(bars, "close", 5), "行情不能改", ""),
])
def test_a_mistake_is_told_with_what_to_write(position, words, hint):
    with pytest.raises(StrategyError) as caught:
        wanted(position)
    problem = caught.value.problem
    assert words in problem["message"] and hint in (problem["hint"] or "")


def test_a_wrong_size_names_its_day():
    data = table()
    with pytest.raises(StrategyError) as caught:
        wanted(lambda bars: (bars.close > 0) * 1.0 + (bars.dates >= data.index[30]), data)
    assert caught.value.problem["bar_date"] == data.index[30].strftime("%Y-%m-%d")


# -- trading it ---------------------------------------------------------------------------- #

def test_it_is_traded_at_the_next_open():
    wanted_on = np.zeros(200)
    wanted_on[105:112], wanted_on[120:] = 1, 1
    record, _ = ran(lambda bars: wanted_on)
    assert [(date, side) for date, side, *_ in fills(record)] == [(DAYS[106], "buy"), (DAYS[113], "sell"), (DAYS[121], "buy")]


def test_a_share_is_adjusted_when_it_changes_and_not_when_prices_move():
    wanted_on = np.zeros(200)
    wanted_on[100:120], wanted_on[120:140], wanted_on[140:] = 0.5, 0.8, 0.3
    record, _ = ran(lambda bars: wanted_on)
    sent = orders(record)
    assert [(day, side) for day, side, *_ in sent] == [(DAYS[100], "buy"), (DAYS[120], "buy"), (DAYS[140], "sell")]
    share = lambda at: next(row["shares"]["US:TEST"] * RAW["close"].iloc[at] / row["total"] for row in record["equity"] if row["date"] == DAYS[at])  # noqa: E731
    assert share(121) == pytest.approx(0.8, abs=0.03) and share(141) == pytest.approx(0.3, abs=0.03)


def test_a_purchase_that_did_not_fill_is_tried_again_while_it_is_wanted():
    """A share costs more than there is, until the price has fallen far enough."""
    bars = RAW.copy()
    for name in ("open", "high", "low", "close"):
        bars[name] = np.round(np.linspace(100, 50, 200), 2)
    record, _ = ran(lambda bars: bars.close > 0, bars, capital=60.0)
    first = next(at for at in range(200) if bars["close"].iloc[at] <= 60)
    assert fills(record)[0][:3] == (DAYS[first + 1], "buy", 1)


def test_parameters_of_a_function():
    def position(bars, fast=Param(3, 1, 60, "快线"), slow=10):
        return sma(bars.close, fast) > sma(bars.close, slow)
    cls = PositionStrategy.of(position, "双均线")
    assert cls.name == "双均线" and cls.parameters == {"fast": 3, "slow": 10} and [cls._params[key].label for key in cls._params] == ["快线", None]
    one, two = run(cls, market(RAW), start=DAYS[100])[0], run(cls, market(RAW), start=DAYS[100], fast=8, slow=30)[0]
    assert fills(one) != fills(two) and two["parameters"] == {"fast": 8, "slow": 30}


def test_trades_do_not_depend_on_dividends_and_splits():
    """The same company once with its price halved by a split: the days bought and sold are the same."""
    halved = RAW.copy()
    halved.iloc[130:, :4] = halved.iloc[130:, :4] / 2
    halved.iloc[130:, 4] *= 2

    def position(bars):
        return (bars.close > sma(bars.close, 10)) & (bars.volume > 0.5 * sma(bars.volume, 10))
    plain, split = ran(position)[0], ran(position, halved, [CorporateAction(DAYS[130], share_ratio=1.0)])[0]
    assert [row[:2] for row in fills(plain)] == [row[:2] for row in fills(split)] and len(fills(plain)) > 5
    assert split["final_value"] == pytest.approx(plain["final_value"], rel=2e-3)


def test_hold_begins_with_nothing_on_the_first_day():
    """What was true before the start is no purchase, and how many earlier bars there are changes nothing."""
    enter, leave = np.zeros(200, bool), np.zeros(200, bool)
    enter[95], enter[130], leave[120], leave[150] = True, True, True, True
    results = []
    for warmup in (100, 5):
        first = 100 - warmup
        def position(bars):
            print(len(bars))
            return hold(pd.Series(enter[200 - len(bars):], bars.dates), pd.Series(leave[200 - len(bars):], bars.dates))
        record, _ = run(PositionStrategy.of(position), market(RAW.iloc[first:]), start=DAYS[100], warmup=warmup)
        results.append([row[:2] for row in fills(record)])
    assert results[0] == results[1] == [(DAYS[131], "buy"), (DAYS[151], "sell")]
    enter[99] = True
    record, _ = ran(lambda bars: hold(pd.Series(enter, bars.dates), pd.Series(leave, bars.dates)))
    assert [row[:2] for row in fills(record)][0] == (DAYS[100], "buy"), "the day of the first decision counts"


def test_what_it_used_is_drawn_and_its_look_back_known():
    def position(bars, days=Param(20, 2, 60, "天数")):
        dif, dea, bar = macd(bars.close)
        return (bars.close > sma(bars.close, days)) & (dif > dea)
    record, strategy = ran(position)
    assert [(row["key"], row["pane"], row["scale"]) for row in record["indicators"]] == [
        ("macd_dif_12_26_9", "own", "price"), ("macd_dea_12_26_9", "own", "price"), ("macd_hist_12_26_9", "own", "price"), ("sma_20", "price", "price")]
    assert strategy._desk.lookback == pytest.approx(3.5 * 26 + 3.5 * 9)
    assert ran(lambda bars: bars.close > bars.close.shift(7))[1]._desk.lookback == 7


def test_gaps_are_told_once():
    def position(bars):
        return (bars.close / bars.close.where(bars.close.index != bars.close.index[150]) > 0.5) * 1.0 * bars.close.where(bars.close.index != bars.close.index[150]) / bars.close
    record, _ = ran(position)
    assert [row["text"] for row in record["logs"]] == [f"position 有 1 天没有算出值（NaN），这些天按空仓处理，第一天是 {DAYS[150]}"]


def test_the_wanted_shares_can_be_compared():
    _, strategy = ran(lambda bars: bars.close > sma(bars.close, 5))
    rows = strategy.wanted()
    assert len(rows) == 200 and rows[0] == [DAYS[0], 0.0] and {share for _, share in rows} == {0.0, 1.0}


# -- formulas for self.I ------------------------------------------------------------------------ #

@pytest.mark.parametrize("formula, kind", [
    (lambda bars: sma(bars.close, 5) - sma(bars.close, 9), "price"), (lambda bars: bars.close.rolling(5).std(), "price"),
    (lambda bars: bars.close.rolling(5).skew(), "none"), (lambda bars: bars.close / bars.open, "none"), (lambda bars: bars.volume.rolling(5).max(), "shares"),
    (lambda bars: np.log(bars.close).diff(1), "none"), (lambda bars: bars.close - 10, ""),
])
def test_the_scale_of_a_formula_is_found_by_trying(formula, kind):
    column, _ = own_column(formula, table(), (), {}, "x")
    assert column.kind == kind


def test_a_formula_needs_its_look_back():
    column, needs = own_column(lambda bars: sma(bars.close, 5).shift(3), table(), (), {}, "x")
    assert needs == 8 and math.isnan(column.iloc[6]) and not math.isnan(column.iloc[7])


def test_an_array_on_the_days_of_the_bars_is_a_column():
    """bars.dates.isin([...]) and bars.dates.month == 5 are arrays without days: hold() and the crosses take them for what they are."""
    from tests.backtesting.strategy_runs import fills, market, prices, run
    from tests.backtesting.test_spec_code import compiled
    head = "from backtesting.write import *\n\ndef position(bars):\n    return "
    bars = prices(80)
    days = [day.strftime("%Y-%m-%d") for day in bars.index]
    source = head + f"hold(bars.dates.isin(['{days[20]}', '{days[50]}']), bars.dates.isin(['{days[30]}', '{days[60]}']))\n"
    assert [row[:2] for row in fills(run(compiled(source), market(bars))[0])] == [(days[21], "buy"), (days[31], "sell"), (days[51], "buy"), (days[61], "sell")]
    assert fills(run(compiled(head + "cross_above(bars.close.to_numpy(), sma(bars.close, 5))\n"), market(bars))[0])
    with pytest.raises(StrategyError, match="两列的天数不一样") as error:
        run(compiled(head + "hold(bars.dates.isin([])[1:], bars.close > 5)\n"), market(bars))
    assert "不要删掉某些天" in error.value.problem["hint"]
