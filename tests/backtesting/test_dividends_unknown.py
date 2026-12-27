"""Nobody was asked for the dividends: the price by itself is not called "with dividends", and the verdict says that they are missing (DECISIONS 65)."""
import json

import pytest

from backtesting import simulation
from backtesting.analyzer import measures
from backtesting.contracts import CorporateAction
from backtesting.service import RunTask
from backtesting.sweep import SweepService, parse_sweep, plan_sweep
from tests.backtesting.strategy_runs import market, prices
from tests.backtesting.test_service import FakeLoader, frames, loader, run, svc, wave  # noqa: F401  (fixtures)

WITH, WITHOUT, MISSING = "价格（含分红）", "价格（不含分红）", "没有这段时间的分红数据，这里的收益都不含分红。"


@pytest.fixture(params=[False, True], ids=["unknown", "known"])
def known(request):
    return request.param


@pytest.fixture
def loader(known, frames):  # noqa: F811
    return FakeLoader(frames) if known else NeverAsked(FakeLoader(frames))


class NeverAsked:
    """A loader without ``get_actions``: a source of prices that knows no dividends."""

    def __init__(self, loader):  # noqa: F811
        self._loader = loader

    def __getattr__(self, name):
        if name == "get_actions":
            raise AttributeError(name)
        return getattr(self._loader, name)


def named(answer, right, wrong):
    """Every sentence of an answer names the one line and never the other."""
    text = json.dumps(answer, ensure_ascii=False)
    assert right in text and wrong not in text


def test_a_run_a_search_and_a_list_call_the_price_what_it_is(svc, known, frames):  # noqa: F811
    right, wrong = (WITH, WITHOUT) if known else (WITHOUT, WITH)
    # One lot is about three quarters of it: holding buys too little, so the method is compared with the price by itself.
    capital = round(float(frames["SHA:600519"].loc["2023-11-17":, "open"].iloc[0]) * 100 * 1.4, 2)
    task = run(svc, capital=capital, preset="ma_trend", params={"period": 20}, benchmark="none")
    assert task.status == "completed", task.error
    result = task.result
    assert result["core"]["hold"]["usable"] is False, "else nothing here is compared with the price"
    assert result["facts"]["dividends_known"] is known
    for part in (result["trust"], result["headline_zh"], result["core"]["hold"]["note"]):
        named(part, right, wrong)
    assert (MISSING in result["trust"]["reason"], MISSING in result["trust"]["text"]) == (not known, not known)
    assert ("价格, 含分红" in task.legacy["summary"]) is known
    for body in ({"params": {"period": 20}, "grid": {}}, {"grid": {"period": [10, 20]}}):
        plan = plan_sweep(svc, parse_sweep({"tickers": ["600519"], "period": "3y", "preset": "ma_trend", "capital": capital, **body}))
        answer = SweepService(svc, processes=0).execute(plan, RunTask(plan.sweep_id, "sweep"))
        [stock] = answer["tickers"]
        assert stock["dividends_known"] is known and (MISSING in stock["notes"], MISSING in answer["caveats"]) == (not known, not known)
        named([stock["verdict"], stock.get("whole"), stock.get("test")], right, wrong)


def test_known_means_asked_for_over_all_of_the_days():
    bars = prices(120)
    days = [day.strftime("%Y-%m-%d") for day in bars.index]
    data = market(bars, [CorporateAction(days[50], cash=1.0)])

    class Told:
        def __init__(self, actions):
            self.actions = actions
    for actions, right in ((None, True), ({"count": 0, "sources": [], "checked": None}, False), ({"count": 1, "sources": ["x"], "checked": True}, True),
                           ({"count": 1, "sources": ["x"], "checked": False}, True), ({"count": 1, "sources": ["x"], "checked": True, "asked_for": [days[0], days[-1]]}, True),
                           ({"count": 1, "sources": ["x"], "checked": True, "asked_for": [days[40], days[-1]]}, False),
                           ({"count": 1, "sources": ["x"], "checked": True, "asked_for": [days[0], days[90]]}, False)):
        data.coverage = Told(actions)
        assert simulation.dividends_known(data, days[20], days[-1]) is right, actions
        assert simulation.dividends_known(data, "2000-01-03", "2099-01-05") is right, "days before the first bar and after the last have none"
    assert measures.price_label(True) == WITH and measures.price_label(False) == WITHOUT
