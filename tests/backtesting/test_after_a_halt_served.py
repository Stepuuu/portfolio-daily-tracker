"""A start in a halt through the service: every figure of the page counts from the last session before the start (f2-2, n2-2, n2-3)."""
import pytest

from backtesting.analyzer import measures
from tests.backtesting.served import WEEKDAYS, put, ran, serve
from tests.backtesting.strategy_runs import children  # noqa: F401 - a fixture

HALTED, RESUMED = "2018-01-02", "2020-06-15"
REQUEST = {"ticker": "600000", "start_date": RESUMED, "end_date": "2021-12-31", "benchmark": "IDX:000300"}


@pytest.fixture
def service(monkeypatch, tmp_path):
    service = serve(monkeypatch, tmp_path)
    monkeypatch.setenv("TRACKER_ALLOW_CUSTOM_STRATEGIES", "1")
    put(service.market, "600000", {day: 20.0 if day < HALTED else round(12 + 0.01 * (at % 7), 2) for at, day in enumerate(WEEKDAYS) if not HALTED <= day < RESUMED})
    return service


def test_every_figure_begins_at_the_last_session_before_the_start(service):
    result = ran(service, **REQUEST)
    facts, days = result["facts"], [day for day in WEEKDAYS if RESUMED <= day <= "2021-12-31"]
    assert (facts["base_date"], facts["first_date"], facts["period"]["bars"]) == ("2020-06-12", RESUMED, len(days))
    assert result["fills"][0]["date"] == RESUMED and facts["annualized_return"] == pytest.approx(
        measures.annualized(facts["total_return"], "2020-06-12", "2021-12-31"), abs=1e-6)
    index = {day: 4000 + at for at, day in enumerate(WEEKDAYS)}
    assert facts["index_return"] == pytest.approx(index["2021-12-31"] / index["2020-06-12"] - 1, abs=1e-6)
    assert [row["year"] for row in result["yearly"]] == [2020, 2021]
    assert facts["stock_return"] == pytest.approx(result["fills"][0]["price"] / 20 - 1, abs=0.02)       # the fall on the day it came back is in it
    assert "halted_before" in {item["code"] for item in result["caveats"]}


def test_twice_and_three_times_the_same(service):
    figures = [(result["facts"]["total_return"], result["facts"]["base_date"], result["fills"], [row["sha256"] for row in result["manifest"]["coverage"]])
               for result in (ran(service, **REQUEST) for _ in range(3))]
    assert figures[1] == figures[0] and figures[2] == figures[0]


CLASS = """from backtesting.write import *


class Buy(Strategy):
    def next(self):
        if not self.position and self.data.close() > 15:
            self.buy(weight=1)
"""
SHARE = "from backtesting.write import *\n\n\ndef position(bars):\n    return bars.close > 15\n"


@pytest.mark.parametrize("code", [CLASS, SHARE], ids=["class", "position"])
def test_own_code_gets_the_same_first_decision(service, children, code):  # noqa: F811
    """20 is the last close before the halt, and it comes back at 12: only the decision on the old bar buys."""
    result = ran(service, **{**REQUEST, "preset": None, "code": code})
    bought = next(row for row in result["fills"] if row["direction"] == "buy")
    assert result["facts"]["base_date"] == "2020-06-12" and bought["date"] == RESUMED
    rule = ran(service, **{**REQUEST, "preset": None, "rule": {"entry": {"rule": "compare", "left": {"indicator": "close"}, "op": ">", "right": 15}, "exits": []}})
    assert rule["fills"][0]["date"] == RESUMED and rule["facts"]["annualized_return"] is not None
    assert result["facts"]["stock_return"] == rule["facts"]["stock_return"]
    assert "halted_before" in {item["code"] for item in result["caveats"]}


def test_a_search_and_a_list_begin_there_too(service):
    from backtesting.sweep import SweepService, parse_sweep, plan_sweep
    from backtesting.service import RunTask
    put(service.market, "600001", {day: 10.0 for day in WEEKDAYS})
    asked = {"tickers": ["600000", "600001"], "preset": "ma_trend", "grid": {"period": [10, 20]}, "period": "custom", "start_date": RESUMED, "end_date": "2021-12-31"}
    plan = plan_sweep(service, parse_sweep(asked))
    result = SweepService(service, processes=0).execute(plan, RunTask(plan.sweep_id, "sweep"))
    assert [row["train"]["start"] for row in result["tickers"]] == [RESUMED, RESUMED], result["tickers"][0]


def test_the_halt_before_the_start_is_no_doubt_about_the_run(service):
    """st-6 (1): 151 days of a halt that was over on the first day of the run were "151 doubtful places in the prices"."""
    result = ran(service, **REQUEST)
    data = next(check for check in result["trust"]["checks"] if check["id"] == "data")
    assert "个交易日没有行情" not in str(data), data["text"]
