"""Core rows, comparison lines and tables of the result page (analyzer/measures.py) against hand values."""
import math
import statistics
from datetime import date

import numpy as np
import pytest

from backtesting.analyzer import measures, robust, trades
from backtesting.analyzer.stats import BacktestStats
from backtesting.contracts import CorporateAction
from core.texts import english
from tests.backtesting.random_records import random_case
from tests.backtesting.records import Rules, buy, make_market, make_record, sell
from tests.backtesting.test_english import CHINESE

US = Rules(least=1, step=1, same_day=True, tax="flat")
free = lambda day: 0.0                                                                             # noqa: E731
two_percent = lambda day: 0.02                                                                     # noqa: E731


def walk(count=300, seed=1, drift=0.0004, start="2023-01-02", actions=()):
    """A market of ``count`` weekdays; open = the close before."""
    import pandas as pd
    dice, days = np.random.default_rng(seed), pd.bdate_range(start, periods=count)
    closes = np.round(100 * np.cumprod(1 + dice.normal(drift, 0.015, count)), 2)
    opens = np.concatenate([[100.0], closes[:-1]])
    bars = {str(day.date()): [o, max(o, c), min(o, c), c, 1e9] for day, o, c in zip(days, opens.tolist(), closes.tolist())}
    return make_market("US:TEST", bars, actions)


def curve(values, dates=None):
    dates = dates or [f"2024-01-{day:02}" for day in range(1, len(values) + 1)]
    return measures.Curve(list(dates), np.array(values, dtype=float), np.zeros(len(values) - 1))


# ------------------------------------------------------------------ the hurdle (DECISIONS 19)

def test_a_run_that_never_trades_has_no_excess_whatever_its_cash_earns():
    for interest in (0.0, 0.02, 0.05):
        record = make_record(walk(), rules=US, cash_rate=interest)
        line = measures.curve_of(record, two_percent)
        assert np.abs(line.excess).max() < 1e-12 and robust.yearly_sharpe(line.excess) is None
        assert line.total == pytest.approx(math.exp(interest * 418 / 365) - 1, abs=2e-4)


def test_the_sharpe_and_sortino_ratios_are_the_published_ones_of_the_whole_account():
    """Sharpe 1994: D = R - Rf, mean(D) / stdev(D) x sqrt(periods). Sortino and Price 1994: the same mean over the root of the mean of
    the squares below the target. Worked out here from the totals of the account and the days in between, with the plain formulas."""
    market = walk()
    orders = [buy("a", market.raw.index[0].date().isoformat(), 400), sell("b", market.raw.index[150].date().isoformat())]
    ratios = []
    for rate in (0.02, 0.0):
        record = make_record(market, orders, rules=US, cash_rate=rate)
        totals, days = [row["total"] for row in record["equity"][:-1]] + [record["final_value"]], [date.fromisoformat(row["date"]) for row in record["equity"]]
        above = [now / before - 1 - 0.02 * (day - last).days / 365 for before, now, last, day in zip(totals, totals[1:], days, days[1:])]
        sharpe = statistics.mean(above) / statistics.stdev(above) * math.sqrt(252)
        sortino = statistics.mean(above) * 252 / (math.sqrt(statistics.mean([min(one, 0) ** 2 for one in above])) * math.sqrt(252))
        line = measures.curve_of(record, two_percent)
        row = measures.core_row("x", line, invested=0.5, record=record, trades=trades.trades_of(record, market), costs=trades.costs(record))
        assert np.allclose(line.excess, above, atol=1e-12) and row["sharpe"] == pytest.approx(sharpe, abs=1e-4)
        curve = [(day, total, 0.0, total) for day, total in zip(days, totals)]
        told = BacktestStats(equity_curve=curve, trades=[], initial_cash=totals[0], risk_free=line.hurdle)
        assert told.sharpe_ratio == pytest.approx(sharpe, rel=1e-9) and told.sortino_ratio == pytest.approx(sortino, rel=1e-9)
        ratios.append(sharpe)
    # The method is in cash most of the time: cash that earns nothing costs it the risk-free rate, and that is in the ratio.
    assert ratios[0] > ratios[1] + 0.1


# ------------------------------------------------------------------ lines to compare with

def test_the_same_exposure_of_a_full_position_is_the_stock():
    market = walk(actions=[CorporateAction("2023-06-15", cash=1.0, share_ratio=0.1)])
    record = make_record(market, rules=US)
    line = measures.same_exposure(record, market, free, share=1.0)
    factors = market.factors.to_numpy()
    assert line.total == pytest.approx(market.raw["close"].iloc[-1] * factors[-1] / (market.raw["close"].iloc[0] * factors[0]) - 1, rel=1e-12)
    half = measures.same_exposure(record, market, free, share=0.5)
    assert np.allclose(half.returns, line.returns / 2) and np.allclose(measures.same_exposure(record, market, free, share=0.0).values, record["capital"])


def test_the_cash_of_the_same_exposure_earns_what_the_cash_of_the_run_earned():
    market = walk()
    record = make_record(market, [buy("a", market.raw.index[0].date().isoformat(), 500)], rules=US, cash_rate=0.03)
    share = measures.exposure(record)
    line = measures.same_exposure(record, market, two_percent)
    stock = measures.same_exposure(record, market, two_percent, share=1.0).returns
    gaps = np.diff(np.array([np.datetime64(day) for day in line.dates])).astype(int)
    assert np.allclose(line.returns, share * stock + (1 - share) * 0.03 * gaps / 365, atol=1e-9)
    assert np.allclose(line.hurdle, 0.02 * gaps / 365, atol=1e-12)              # its ratio is the usual one too
    # A method that does nothing but hold is not better than its own average position but for the drift of the weight.
    assert abs(measures.curve_of(record, two_percent).total - line.total) < 0.01


def test_exposure_counts_every_session_and_no_receivables():
    market = make_market("US:TEST", {f"2024-06-0{day}": [10, 10, 10, 10, 1e6] for day in (3, 4, 5, 6)}, [CorporateAction("2024-06-05", cash=1.0, pay_date="2024-07-01")])
    record = make_record(market, [buy("a", "2024-06-03", 50)], rules=US, capital=1000)
    # 50 shares at 10 on three days; on the last two 50 of dividend are owed: 500/1000, 500/1050, 500/1050.
    assert measures.position(record) == [0.5, 0.47619, 0.47619] and measures.exposure(record) == pytest.approx((0.5 + 2 * 0.47619) / 3)


def test_the_index_starts_with_the_capital_and_stands_still_on_its_holidays():
    line = measures.index_curve(["2024-01-02", "2024-01-03", "2024-01-04"], ["2024-01-01", "2024-01-02", "2024-01-04"], [90, 100, 110], 5000, free)
    assert line.values.tolist() == [5000, 5000, 5500]
    assert measures.index_curve(["2024-01-02", "2024-01-03"], ["2024-01-03"], [100], 5000, free) is None


# ------------------------------------------------------------------ rows and tables

def test_a_rate_per_year():
    assert measures.annualized(0.21, "2022-01-01", "2024-01-01") == pytest.approx(1.21 ** (365.25 / 730) - 1)
    assert measures.annualized(0.05, "2024-01-01", "2024-01-30") is None and measures.annualized(-1.0, "2024-01-01", "2024-12-31") == -1.0


@pytest.mark.parametrize("seed", range(12))
def test_a_core_row_says_why_for_every_figure_it_lacks(seed):
    market, _, record = random_case(seed)
    found, line = trades.trades_of(record, market), measures.curve_of(record, two_percent)
    rows = [measures.core_row("a", line, invested=measures.exposure(record), record=record, trades=found, costs=trades.costs(record)),
            measures.core_row("b", measures.same_exposure(record, market, two_percent)), measures.core_row("c", None)]
    for row in rows:
        for name, value in row.items():
            if name not in ("label", "missing"):
                assert (value is None) == (name in row["missing"]), (name, value)
        assert [text for text in row["missing"].values() if CHINESE.search(english(text))] == []
    if record["fills"]:
        assert rows[0]["total_return"] == pytest.approx(record["final_value"] / record["capital"] - 1, abs=1e-6)
        assert rows[0]["final_value"] == round(record["final_value"], 2)


def test_a_run_without_a_purchase_has_no_figures():
    record = make_record(walk(), rules=US, cash_rate=0.02)
    row = measures.core_row("x", measures.curve_of(record, free), invested=0.0, record=record, trades=[], costs=trades.costs(record))
    assert {name for name, value in row.items() if value is None} == {
        "total_return", "annualized_return", "max_drawdown", "volatility", "sharpe", "sharpe_low", "sharpe_high", "win_rate", "win_low", "win_high"}
    assert row["missing"]["total_return"] == "这段时间一次都没有买入。" and row["closed_trades"] == 0 and row["final_value"] > 100000


def test_the_figures_of_a_curve_by_hand():
    values = [100, 110, 99, 104.5, 121]
    row = measures.core_row("x", curve(values))
    returns = np.array([0.1, -0.1, 104.5 / 99 - 1, 121 / 104.5 - 1])
    assert row["total_return"] == 0.21 and row["max_drawdown"] == -0.1 and row["volatility"] == pytest.approx(returns.std(ddof=1) * math.sqrt(252), abs=1e-6)
    assert row["sharpe"] is None and "4 个" in row["missing"]["sharpe"] and row["annualized_return"] is None


@pytest.mark.parametrize("seed", range(6))
def test_the_years_multiply_to_the_whole(seed):
    market = walk(700, seed=seed, start="2022-03-01")
    record = make_record(market, [buy("a", "2022-03-01", 900), sell("b", "2023-05-04"), buy("c", "2023-08-01", 800)], rules=US)
    line, found = measures.curve_of(record, free), trades.trades_of(record, market)
    table = measures.yearly(line, measures.same_exposure(record, market, free, 1.0), None, found)
    assert [(row["year"], row["partial"]) for row in table] == [(2022, True), (2023, False), (2024, True)]
    for name, whole in (("strategy", line.total), ("hold", measures.same_exposure(record, market, free, 1.0).total)):
        assert np.prod([1 + row[name] for row in table]) - 1 == pytest.approx(whole, abs=1e-5)
    assert [row["trades"] for row in table] == [0, 1, 0] and {row["index"] for row in table} == {None}
    assert min(row["max_drawdown"] for row in table) >= min(measures.drawdown(line.values))


def test_a_year_that_ends_on_its_last_weekday_is_whole():
    line = curve([1, 2, 3], ["2022-12-30", "2023-06-01", "2023-12-29"])
    assert [row["partial"] for row in measures.yearly(line, None, None, [])] == [False]
    assert [row["partial"] for row in measures.yearly(curve([1, 2, 3], ["2022-12-30", "2023-06-01", "2023-12-28"]), None, None, [])] == [True]


def test_the_table_of_falls_by_hand():
    line = curve([100, 90, 95, 100, 120, 60, 90, 72, 130, 117])
    rows = measures.drawdowns(line)
    assert [(row["peak"][-2:], row["trough"][-2:], row["recovered"] and row["recovered"][-2:], row["depth"], row["days_down"], row["days_back"]) for row in rows] == [
        ("05", "06", "09", -0.5, 1, 3), ("01", "02", "04", -0.1, 1, 2), ("09", "10", None, -0.1, 1, None)]
    assert measures.drawdowns(curve([1, 2, 3])) == []


@pytest.mark.parametrize("seed", range(5))
def test_the_deepest_fall_is_the_same_in_the_table_and_in_the_row(seed):
    values = 100 * np.cumprod(1 + np.random.default_rng(seed).normal(0, 0.02, 600))
    line = curve(values, [f"d{number}" for number in range(600)])
    rows = measures.drawdowns(line, 1000)
    assert rows[0]["depth"] == min(measures.drawdown(values)) and [row["depth"] for row in rows] == sorted(row["depth"] for row in rows)
    under = sum(value < 0 for value in measures.drawdown(values))
    assert sum(row["days_down"] + (row["days_back"] - 1 if row["recovered"] else 599 - int(row["trough"][1:])) for row in rows) == under


def test_the_rolling_year():
    market = walk(400)
    record = make_record(market, [buy("a", "2023-01-02", 900)], rules=US)
    line, hold = measures.curve_of(record, free), measures.same_exposure(record, market, free, 1.0)
    out = measures.rolling(line, hold)
    assert out["dates"][-1] == line.dates[-1] and len({len(rows) for rows in out.values()}) == 1 and 28 <= len(out["dates"]) <= 32
    at = line.dates.index(out["dates"][3])
    assert out["strategy"][3] == pytest.approx(line.values[at] / line.values[at - 252] - 1, abs=1e-6)
    assert out["sharpe"][3] == pytest.approx(robust.yearly_sharpe(line.excess[at - 252:at]), abs=1e-4)
    assert measures.rolling(curve(np.ones(200)), curve(np.ones(200))) is None


def test_small_curves():
    assert measures.spark([]) == [] and measures.spark([100, 110], 100) == [1.0, 1.1] and measures.spark([None, 50, 55]) == [1.0, 1.1]
    long = measures.spark(list(range(1, 1001)), 1.0)
    assert len(long) == 40 and long[0] == 1.0 and long[-1] == 1000.0 and long == sorted(long)
    assert measures.true_days("a", [True, False, False]) == {"label": "a", "true_days": 1, "days": 3}
