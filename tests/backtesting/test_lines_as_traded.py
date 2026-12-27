"""Whatever prices a run is on, a line of prices and bars.real_close are in the money that was paid on the day (DECISIONS 61)."""
import numpy as np
import pytest

from backtesting.analyzer import lookahead
from backtesting.contracts import CorporateAction
from backtesting.data.feed import TRADED_COLUMNS
from tests.backtesting.strategy_runs import market, prices, run
from tests.backtesting.test_spec_code import compiled

HEAD = "from backtesting.write import *\nimport numpy as np\n\n\n"
MODES = ["real", "qfq", "hfq", ""]
CLASS = HEAD + """class A(Strategy):
    def init(self):
        self.ma = self.I.sma(20)
        self.volumes = self.I.volume_sma(20)

    def next(self):
        if self.data.close > self.ma:
            self.buy()
        else:
            self.close()
"""


def stock():
    """A 4:1 split and a dividend, far enough from each other for averages without an event in them."""
    bars = prices(300, 6, base=120.0)
    bars.iloc[180:, :4] = (bars.iloc[180:, :4] / 4).round(2)
    bars.iloc[180:, 4] *= 4
    days = [day.strftime("%Y-%m-%d") for day in bars.index]
    return market(bars, [CorporateAction(days[100], cash=2.0), CorporateAction(days[180], share_ratio=3.0)]), days


@pytest.mark.parametrize("mode", MODES)
def test_an_average_is_that_of_the_traded_closes(mode):
    data, days = stock()
    record, _ = run(compiled(CLASS), data, start=days[30], mode=mode)
    lines = {row["key"]: dict(zip(record["bar_dates"], row["values"])) for row in record["indicators"]}
    for at in (60, 150, 250):                                        # no event among the twenty days before
        assert lines["sma_20"][days[at]] == pytest.approx(data.raw["close"].iloc[at - 19:at + 1].mean(), rel=1e-9), days[at]
        assert lines["volume_sma_20"][days[at]] == pytest.approx(data.raw["volume"].iloc[at - 19:at + 1].mean(), rel=1e-9), days[at]
    assert next(row["scale"] for row in record["indicators"] if row["key"] == "sma_20") == "price"


@pytest.mark.parametrize("mode", MODES)
def test_the_price_as_traded_is_that_in_every_mode(mode):
    data, days = stock()
    level = float(data.raw["close"].iloc[150])
    source = HEAD + f"def position(bars):\n    for name in ('open', 'high', 'low', 'close'):\n        SEEN[name] = bars['real_' + name].tolist()\n    return bars.real_close < {level}\n"
    cls = compiled("SEEN = {}\n" + source)
    record, _ = run(cls, data, start=days[30], mode=mode)
    seen = cls.function.__globals__["SEEN"]
    for name in ("open", "high", "low", "close"):
        assert seen[name] == pytest.approx(data.raw[name].tolist(), rel=1e-12)
    first = next(day for at, day in enumerate(days) if at >= 29 and data.raw["close"].iloc[at] < level)
    assert record["orders"][0]["decided_on"] == first, "the same day in every mode"


def test_a_fixed_price_against_the_traded_one_does_not_go_by_the_level():
    """The way out that the reference names must pass the check: nobody's knowledge of later splits is in it."""
    data, days = stock()
    cls = compiled(HEAD + "def position(bars):\n    return bars.real_close < 110\n")
    runs = [run(cls, lookahead.at_level(data, times), start=days[30], mode="qfq")[0] for times in (1.0, 4.0, 1024.0)]
    assert runs[0]["orders"] and not lookahead.compare_sides(runs[0], runs[1]) and not lookahead.compare_sides(runs[0], runs[2])


@pytest.mark.parametrize("mode", MODES)
def test_the_next_day_of_the_look_ahead_test_has_a_traded_price_too(mode):
    """A slip of one day that reads bars.real_close is found: the other tomorrow is another one there as well."""
    data, days = stock()
    slip = compiled(HEAD + "def position(bars):\n    close = bars.real_close.to_numpy()\n    return np.append(close[1:] / close[:-1] - 1 > -0.02, False)\n")
    record, strategy = run(slip, data, start=days[30], mode=mode)
    assert record["orders"]
    table = strategy._desk.whole()
    assert set(TRADED_COLUMNS) <= set(table.columns)
    found = lookahead.every_day(strategy.formulas(), table, 30, 20.0)
    assert found.found
    columns = {name: table[name].to_numpy(dtype=float) for name in table.columns if table[name].dtype.kind in "fiu"}
    other = lookahead._next_day(columns, table.index, 200, 0.2)
    assert other["traded_close"].iloc[-1] == pytest.approx(data.raw["close"].iloc[200] * 1.2, rel=1e-9)
    assert np.isfinite(other[list(TRADED_COLUMNS)].to_numpy()).all()
