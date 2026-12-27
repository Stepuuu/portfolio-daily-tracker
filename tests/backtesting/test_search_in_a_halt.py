"""A search whose part for the test, or whose whole time, lies in a halt: no capital helps there, and what is known of the training part is shown (st-3)."""
import pytest

from backtesting.run_spec import parse_spec
from backtesting.service import RunTask
from backtesting.sweep import SweepService, parse_sweep, plan_sweep
from tests.backtesting.served import WEEKDAYS, put, serve
from tests.backtesting.strategy_runs import prices

HALTED = "2019-04-26"
RESUMED = "2020-06-15"


@pytest.fixture
def service(monkeypatch, tmp_path):
    service = serve(monkeypatch, tmp_path)
    closes = prices(len(WEEKDAYS), seed=4)["close"].tolist()
    put(service.market, "300104", {day: close for day, close in zip(WEEKDAYS, closes) if not HALTED <= day < RESUMED})
    put(service.market, "600036", dict(zip(WEEKDAYS, reversed(closes))))
    return service


def search(service, start, end, **body):
    asked = {"tickers": ["300104"], "preset": "ma_trend", "grid": {"period": [5, 20]}, "period": "custom", "start_date": start, "end_date": end, **body}
    plan = plan_sweep(service, parse_sweep(asked))
    return SweepService(service, processes=0).execute(plan, RunTask(plan.sweep_id, "sweep"))


@pytest.mark.parametrize("capital", [None, 10_000_000])
def test_a_test_part_that_was_halted_leaves_the_training_part(service, capital):
    result = search(service, "2018-01-24", "2019-12-31", **({"capital": capital} if capital else {}))
    [stock] = result["tickers"]
    assert stock["error"] is None and stock["test"]["start"] > HALTED and stock["test"]["hold_return"] is None and stock["train"]["hold_return"] is not None
    assert [row["train"]["fills"] > 0 and row["test"]["fills"] == 0 for row in stock["rows"]] == [True, True]
    verdict = stock["verdict"]
    assert verdict["code"] == "unknown" and "一直停牌" in verdict["text"] and "2019-04-25（停牌前最后一个交易日）" in verdict["text"] and "本金" not in verdict["text"]
    again = search(service, "2018-01-24", "2019-04-25")["tickers"][0]               # what the sentence says one should do
    assert again["error"] is None and again["test"]["hold_return"] is not None and any(row["test"]["fills"] for row in again["rows"])


def test_an_end_before_the_halt_that_leaves_too_little_is_not_promised_to_do(service):
    verdict = search(service, "2018-09-03", "2019-12-31")["tickers"][0]["verdict"]
    assert verdict["code"] == "unknown" and "再把开始日期提早一些" in verdict["text"] and "就有一段可以检验" not in verdict["text"]


def test_a_time_without_a_trade_says_so_and_nothing_of_capital(service):
    result = search(service, "2019-05-06", "2020-05-29", tickers=["300104", "600036"])
    halted, other = result["tickers"]
    assert "一直停牌" in halted["error"] and "本金" not in halted["error"] and halted["fix"] is None
    assert other["error"] is None and other["verdict"], "the other stock of the list is worked out all the same"


def test_the_capital_is_the_advice_only_when_it_is_the_reason(service):
    result = search(service, "2018-01-24", "2019-04-25", capital=300)
    assert "买不起一手" in result["tickers"][0]["error"] and result["tickers"][0]["fix"]["set"]["capital"] > 300


def test_a_single_run_in_the_halt_is_as_before(service):
    task = service.run_inline(service.plan(parse_spec({"ticker": "300104", "preset": "ma_trend", "params": {"period": 5}, "period": "custom", "start_date": "2018-01-24",
                                                       "end_date": "2019-12-31", "benchmark": "none"})), kind="legacy")
    assert task.error is None and task.result["facts"]["fills"] > 0
