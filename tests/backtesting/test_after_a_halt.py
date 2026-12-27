"""A run that begins while the stock is halted, or on the day trading resumes: the last bar before the halt decides, the account begins at the
last session before the start, and the same request has the same answer whatever is stored (N10, n2-2, n2-3, f2-2, f2-3)."""
import datetime as dt

import pandas as pd
import pytest

from backtesting.contracts import CorporateAction, MarketData, validate_record
from backtesting.engine import BacktestEngine
from backtesting.data import loader as loader_module
from backtesting.data.store import DataStore
from backtesting.strategies.base import Strategy
from backtesting.strategies.rules import RuleStrategy
from tests.backtesting.real_runs import fills, free
from tests.fake_market import TICKER, World, rows_of

HOLD = {"entry": {"rule": "always"}}
WEEKDAYS = [str(day.date()) for day in pd.bdate_range("2017-06-01", "2024-12-31")]


def halted(first, last):
    """(the stock's bars, the exchange's days): no bar from ``first`` up to, not with, ``last``; 20 before the halt and 12 after it."""
    days = pd.DatetimeIndex([day for day in WEEKDAYS if not first <= day < last])
    close = [20.0 if str(day.date()) < first else 12.0 for day in days]
    raw = pd.DataFrame({name: close for name in ("open", "high", "low", "close")}, index=days)
    return raw.assign(volume=1e6), pd.DatetimeIndex(WEEKDAYS)


def play(start, end="2020-12-31", strategy=RuleStrategy, actions=(), halt=("2018-01-02", "2018-05-16"), config=None, **params):
    raw, sessions = halted(*halt)
    market = MarketData.build("SHA:600000", raw, actions, sessions=sessions)
    engine = BacktestEngine(100_000.0, config or free(), first_decision="before_start")
    engine.add_data("600000", start, end, adjust="real", market=market, warmup=20)
    engine.add_strategy(strategy, **(params or {"spec": HOLD} if strategy is RuleStrategy else params))
    result = engine.run()
    validate_record(result.record())
    return result


@pytest.mark.parametrize("start, base", [("2018-05-16", "2018-05-15"), ("2018-05-15", "2018-05-14"), ("2018-03-01", "2018-02-28"), ("2018-01-02", "2018-01-01")])
def test_the_account_begins_at_the_last_session_before_the_start(start, base):
    result = play(start)
    record, bought = result.record(), fills(result)[0]
    assert (record["base_date"], record["dates"][0], record["equity"][0]["total"]) == (base, start, 100_000.0)
    assert bought[0] == "2018-05-16"                                                    # the first day on which anybody could buy
    assert result.period["first_date"] == start and result.period["calendar_days"] == (pd.Timestamp("2020-12-31") - pd.Timestamp(base)).days
    assert {item["code"] for item in result.caveats} & {"halted_before", "no_day_before"} == ({"halted_before"} if start > "2018-01-02" else set())


def test_nothing_happens_in_the_months_before_the_start():
    """Interest, equity and the benchmark: none of them from the time of the halt (f2-2)."""
    class Never(Strategy):
        def on_bar(self):
            seen.append(self.data.close())

    seen = []
    result = play("2018-05-16", "2018-12-31", strategy=Never, config=free(cash_rate=0.0365))
    days = (pd.Timestamp("2018-12-31") - pd.Timestamp("2018-05-15")).days
    assert result.record()["interest"][0][0] == "2018-05-16" and result.stats.total_return == pytest.approx(days * 0.0365 / 365, rel=0.02)
    assert seen[:2] == [20.0, 12.0] and len(seen) == len([day for day in WEEKDAYS if "2018-05-16" <= day <= "2018-12-31"]) + 1
    assert result.stats.benchmark_return == pytest.approx(12 / 20 - 1)


def test_a_rule_that_is_true_at_the_last_bar_before_the_halt_buys_when_trading_resumes():
    rule = {"entry": {"rule": "compare", "left": {"indicator": "close"}, "op": ">", "right": 15}, "exits": []}
    result = play("2018-05-16", strategy=RuleStrategy, spec=rule)
    assert fills(result)[0][:2] == ("2018-05-16", "buy") and result.record()["orders"][0]["decided_on"] == "2018-05-15"
    late = play("2018-05-17", strategy=RuleStrategy, spec=rule)
    assert late.trades == [] and late.record()["base_date"] == "2018-05-16"             # 12 by then


def test_an_event_in_the_halt_restates_the_orders_of_the_first_decision():
    """10 for 10 new shares while nothing was traded: a limit written in the old prices is halved with them, and it is booked once."""
    class Limit(Strategy):
        def on_bar(self):
            if not self.get_position() and not self.sent:
                self.sent = self.buy(quantity=100, price=self.data.close() * 0.65, order_type="limit")

        def on_init(self):
            self.sent = None

    split = CorporateAction("2018-03-01", share_ratio=1.0, kinds=("bonus",))
    result = play("2018-05-16", strategy=Limit, actions=[split])
    row = result.record()["events"][0]
    assert [(row["date"], row["ex_date"], row["shares_before"])] == [("2018-05-16", "2018-03-01", 0)] and len(result.record()["events"]) == 1
    changed = result.record()["orders"][0]["changes"][0]
    assert (changed["level"], changed["quantity"]) == (6.5, 200) and result.trades == []            # it stands at 12: 6.5 is not reached


def test_a_start_after_a_weekend_or_a_holiday_is_no_halt():
    result = play("2019-01-07")
    assert result.record()["base_date"] == "2019-01-04" and "halted_before" not in {item["code"] for item in result.caveats}


# ------------------------------------------------------------------ #
#  Through the store
# ------------------------------------------------------------------ #

@pytest.fixture
def world(monkeypatch, tmp_path):
    w = World(monkeypatch, tmp_path)
    w.moment = pd.Timestamp("2025-06-02 20:00", tz="Asia/Shanghai").to_pydatetime()
    fill(w, "2018-01-02", "2020-06-15")
    w.market.tencent["sh000300"] = rows_of(WEEKDAYS, close=4000.0, volume=1e6)
    return w


def fill(w, first, last, begins="2017-06-01"):
    """Every source has the stock from ``begins``, without the halt [first, last)."""
    days = [day for day in WEEKDAYS if day >= begins and not first <= day < last]
    closes = {day: 20.0 if day < first else 12.0 for day in days}
    w.market.tencent["sh600000"] = rows_of(days, close=list(closes.values()), volume=100_000, amount=[close * 1000 for close in closes.values()])
    w.market.sina["sh600000"] = {}
    w.market.bars["sh600000"] = [{"day": day, "open": close, "high": close, "low": close, "close": close, "volume": 10_000_000} for day, close in closes.items()]


def run(w, start, end="2021-12-31", **options):
    loader_module.EVENTS_MEMORY.clear()
    engine = BacktestEngine(100_000.0, free(), loader=loader_module.DataLoader(now=lambda: w.moment), now=lambda: w.moment, first_decision="before_start")
    engine._store_instance = w.store
    engine.add_data("600000", start, end, adjust="real", warmup=20, **options)
    engine.add_strategy(RuleStrategy, spec=HOLD)
    return engine.run()


def told(result):
    record = result.record()
    return record["base_date"], record["dates"][0], fills(result)[0][0], record["bar_dates"][:record["warmup_rows"]], round(record["final_value"], 2)


RESUMED = ("2020-06-12", "2020-06-15", "2020-06-15")


@pytest.mark.parametrize("before", [None, ("2020-06-15", "2021-12-31"), ("2020-06-16", "2021-12-31"), ("2020-07-01", "2020-12-31"), ("2019-03-01", "2021-12-31"),
                                    ("2017-09-01", "2024-12-31")])
def test_the_same_request_has_the_same_answer_whatever_is_stored(world, tmp_path, before):
    """Two and a half years of halt: the first step back finds nothing, and said for good that nothing was there."""
    if before is not None:
        run(world, *before)
    first = told(run(world, "2020-06-15"))
    assert first[:3] == RESUMED and first[3][-1] == "2018-01-01" and len(first[3]) == 20
    for _ in range(2):
        assert told(run(world, "2020-06-15")) == first
    assert told(run(world, "2020-06-15", allow_download=False)) == first
    world.store = DataStore(str(tmp_path / "another.db"))
    assert told(run(world, "2020-06-15")) == first


def test_a_store_that_was_told_wrongly_is_asked_again(world):
    run(world, "2020-06-16")
    world.store.save_facts(TICKER, {"begins": "2020-06-15"})
    assert told(run(world, "2020-06-15"))[:3] == RESUMED


def test_a_stock_that_was_listed_in_the_window_is_asked_about_once(world):
    fill(world, "2018-01-02", "2018-01-02", begins="2020-03-02")
    first = run(world, "2020-01-02")
    assert told(first)[:3] == ("2020-03-02", "2020-03-03", "2020-03-03")
    said = {item["code"]: str(item["text"]) for item in first.caveats}
    assert "2020-01-02 之前没有行情" in said["no_day_before"]
    asked = len(world.market.asked)
    assert told(run(world, "2020-01-02")) == told(first) and len(world.market.asked) == asked


def test_what_nobody_could_ask_is_not_called_nothing(world):
    """The window is stored and no more, and the source is silent: whether there was a bar before is not known."""
    world.load("2020-06-15", "2021-12-31")
    world.market.silent.add("tencent")
    before = len(world.market.asked)
    result = run(world, "2020-06-15")
    said = {item["code"]: item for item in result.caveats}
    assert said["no_day_before"]["level"] == "warning" and "没有取到 2020-06-15 之前的行情" in said["no_day_before"]["text"]
    assert sum(name == "tencent" for name, *_ in world.market.asked[before:]) <= 2
    world.market.silent.clear()
    assert told(run(world, "2020-06-15"))[:3] == RESUMED

