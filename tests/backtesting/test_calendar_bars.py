"""bars.last_of_month and the like: the exchange's calendar is known beforehand. Code that works the last day of a month out of the days it has is no
look-ahead either: the check tells it apart from code that knew a price (DECISIONS 44)."""
import pandas as pd
import pytest

from backtesting.data.feed import CALENDAR_COLUMNS, DataFeed, calendar_columns
from backtesting.strategies.columns import Bars, PositionStrategy
from backtesting.strategies.static_check import check, errors
from tests.backtesting.strategy_runs import children, market, orders, prices, run  # noqa: F401 - children is a fixture
from tests.backtesting.test_own_code import HEAD, accused, job
from tests.backtesting.test_run_sums import finished, loader, service  # noqa: F401  (fixtures)

GOLDEN_WEEK = pd.DatetimeIndex(["2024-09-25", "2024-09-26", "2024-09-27", "2024-09-30", "2024-10-08", "2024-10-09", "2024-10-10", "2024-10-11"])


def told(days, sessions=None, symbol="SHA:600519"):
    """{column: the days on which it is true}."""
    found = calendar_columns(days, sessions, symbol)
    return {name: [day.strftime("%m-%d") for day, true in zip(days, found[name]) if true] for name in CALENDAR_COLUMNS}


def test_the_days_are_those_of_the_exchange():
    assert told(GOLDEN_WEEK) == {"last_of_month": ["09-30"], "last_of_week": ["09-27", "09-30", "10-11"], "first_of_month": ["10-08"]}
    # What comes after the last bar stands in the holiday table: on 2024-09-30 the week and the month are over for Shanghai, in New York only the month.
    until = GOLDEN_WEEK[GOLDEN_WEEK <= "2024-09-30"]
    assert told(until)["last_of_month"] == ["09-30"] and told(until)["last_of_week"] == ["09-27", "09-30"]
    assert told(until, symbol="AAPL")["last_of_week"] == ["09-27"] and told(until[:-1], symbol="AAPL")["last_of_month"] == []


def test_a_halt_of_the_stock_does_not_move_them():
    """The stock had no trade on the 27th and the 30th: its last bar of the month is not the last session of the month."""
    mine = GOLDEN_WEEK[[0, 1, 4, 5]]
    assert told(mine, GOLDEN_WEEK) == {"last_of_month": [], "last_of_week": [], "first_of_month": ["10-08"]}
    assert told(mine)["last_of_month"] == ["09-26"], "without a calendar only its own days are known"


def test_a_year_the_table_does_not_know_counts_weekdays():
    days = pd.bdate_range("1999-01-04", "1999-01-29")
    assert told(days)["last_of_month"] == ["01-29"] and told(days, symbol="nothing")["last_of_week"][-1] == "01-29"
    assert calendar_columns(pd.DatetimeIndex([]), None, "AAPL")["last_of_month"].size == 0


def test_a_feed_has_them_and_a_cut_changes_nothing():
    bars = prices(300)
    feed = DataFeed("US:TEST", bars)
    feed.sessions = bars.index
    whole = feed.whole_table()
    short = DataFeed("US:TEST", bars.iloc[:200])
    short.sessions = bars.index                                       # the look-ahead test takes the days away, not the calendar
    for name in CALENDAR_COLUMNS:
        assert whole[name].dtype == bool and whole[name].to_numpy()[:200].tolist() == short.whole_table()[name].tolist()
    assert whole["last_of_month"].groupby([whole.index.year, whole.index.month]).sum().iloc[:-1].eq(1).all()


FORM = HEAD + "def position(bars):\n    return hold(bars.last_of_month & (bars.close > sma(bars.close, 20)), bars.first_of_month & (bars.close < sma(bars.close, 20)))\n"
CLASS = HEAD + '''class Monthly(Strategy):
    def init(self):
        self.ma = self.I.sma(20)
    def next(self):
        if self.data.last_of_month and self.data.close > self.ma and not self.position:
            self.buy()
        elif self.data["first_of_month"] and self.data.close < self.ma:
            self.close()
'''
#: The usual way: the last bar of a month is the one after which another month comes. With the later days removed the last bar has none after it.
BY_HAND = HEAD + '''def position(bars):
    d = bars.dates
    last = np.append(d.month[1:] != d.month[:-1], False)
    out, held = np.zeros(len(d)), 0.0
    good = (bars.close > sma(bars.close, 60)).to_numpy()
    for at in range(len(d)):
        if last[at]:
            held = float(good[at])
        out[at] = held
    return out
'''
#: The same months, and the close of the next day.
AND_TOMORROW = BY_HAND.replace("good = (bars.close > sma(bars.close, 60)).to_numpy()", "c = bars.close.to_numpy(); good = np.append(c[1:] > c[:-1], False)")


def test_both_forms_read_them():
    data = market(prices(400))
    made = {}
    for name, source in (("form", FORM), ("class", CLASS)):
        assert errors(check(source).problems) == []
        space = {}
        exec(source, space)
        cls = PositionStrategy.of(space["position"]) if name == "form" else space["Monthly"]
        made[name] = orders(run(cls, data, start="2023-06-01")[0])
    assert len(made["form"]) > 4 and [(day, side) for day, side, *_ in made["form"]] == [(day, side) for day, side, *_ in made["class"]]
    table = DataFeed("US:TEST", data.raw).whole_table()
    assert Bars(table).last_of_month.dtype == bool and (~Bars(table).last_of_month).sum() == len(table) - table["last_of_month"].sum()


@pytest.mark.parametrize("name, wanted", [("last_of_months", "bars.last_of_month"), ("month_end", "bars.last_of_month"), ("week_end", "bars.last_of_week")])
def test_a_near_name_is_told(name, wanted):
    [problem] = errors(check(HEAD + f"def position(bars):\n    return bars.{name}\n").problems)
    assert wanted in problem["hint"]


@pytest.mark.parametrize("source", [FORM, CLASS])
def test_with_the_calendar_nothing_is_left_to_say(children, source):  # noqa: F811
    answer = children.run_job("run", job(source, price_mode="real"))
    assert accused({**answer, "level": answer["level"] or {"differences": []}}) == ([], []) and answer["record"]["orders"]


#: A price of eighty days later: the runs that stop 45 days after a date do not reach it, and only the missing days change something there.
FAR_AHEAD = HEAD + '''def position(bars):
    c = bars.close.to_numpy()
    later = np.append(c[80:], np.full(80, np.nan))
    return pd.Series(later > c, index=bars.dates)
'''


@pytest.mark.parametrize("source, status, title", [(BY_HAND, "warn", None), (AND_TOMORROW, "bad", "不能用"), (FAR_AHEAD, "bad", "不能用")],
                         ids=["the last day by hand", "and the close of tomorrow", "eighty days ahead"])
def test_asking_which_day_comes_next_is_no_knowledge_of_prices(service, source, status, title):  # noqa: F811
    task = finished(service, {"ticker": "600519", "code": source, "period": "3y", "benchmark": "none"})
    trust = task.result["trust"]
    found = next(row for row in trust["checks"] if row["id"] == "lookahead")
    assert found["status"] == status and ("bars.last_of_month" in found["text"]) == (status == "warn")
    assert found.get("remark") == ("calendar" if status == "warn" else None)
    assert trust["title"] == title if title else trust["title"] not in ("不能用", "可能用到了未来数据") and "日历" not in trust["title"]


def test_half_a_strategy_that_never_ran_is_told_beside_the_result(service):  # noqa: F811
    """Two functions next: only the last one runs. The page of the result said no more than that nothing was ever bought."""
    from backtesting.run_task import RunTask
    from backtesting.sweep import SweepService, parse_sweep, plan_sweep
    twice = HEAD + "class A(Strategy):\n    def next(self):\n        self.buy()\n    def next(self):\n        if self.position:\n            self.close()\n"
    said = "代码里有两个 next：第 5 行的被第 7 行的盖掉了，没有运行。"
    result = finished(service, {"ticker": "600519", "code": twice, "period": "3y", "benchmark": "none"}).result
    assert [row["text"] for row in result["caveats"] if row["code"] == "written_twice" and row["level"] == "warning"] == [said] and result["facts"]["fills"] == 0
    plan = plan_sweep(service, parse_sweep({"tickers": ["600519"], "code": twice, "period": "3y", "grid": {}}))
    assert SweepService(service, processes=0).execute(plan, RunTask(plan.sweep_id, "sweep"))["caveats"][0] == said
    assert not [row for row in finished(service, {"ticker": "600519", "preset": "ma_trend", "period": "3y", "benchmark": "none"}).result["caveats"] if row["code"] == "written_twice"]
