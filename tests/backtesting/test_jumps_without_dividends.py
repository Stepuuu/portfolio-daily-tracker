"""Prices that jump in a run without dividends (pg-3). A day the owner called real was refused all the same, the way out that was offered led back to
the first refusal, and a search took the same prices without a word."""
import pytest

from backtesting.data import sources
from backtesting.data.repository import BarRepository
from backtesting.service import RunTask, UserError
from backtesting.simulation import open_store
from backtesting.sweep import SweepService, parse_sweep, plan_sweep
from tests.backtesting.served import WEEKDAYS, put, serve, task_of
from tests.fake_market import a_event, rows_of

DAY = "2021-02-03"
SPAN = {"period": "custom", "start_date": "2020-06-15", "end_date": "2021-12-31"}
TICKER = "US:JUMP"


@pytest.fixture
def service(monkeypatch, tmp_path):
    """A US stock that falls to 38 % on one day and stays there, and nobody who can be asked for its dividends."""
    service = serve(monkeypatch, tmp_path)
    monkeypatch.setattr(sources, "YAHOO_ASKED", False)
    closes = {day: round((100.0 if day < DAY else 38.0) + 0.1 * (at % 5), 2) for at, day in enumerate(WEEKDAYS)}
    service.market.us["JUMP"], service.market.exchanges["JUMP"] = list(closes.items()), "OQ"
    service.market.tencent["usJUMP.OQ"] = rows_of(WEEKDAYS, close=list(closes.values()), volume=1e6, amount=[close * 1e6 for close in closes.values()])
    return service


def nobody_knows(monkeypatch):
    from backtesting.contracts import ActionsUnavailable
    from backtesting.data.loader import DataLoader

    def none(self, *_):
        raise ActionsUnavailable("nobody answered")
    monkeypatch.setattr(DataLoader, "get_actions", none)


def run(service, **asked):
    return task_of(service, **{"ticker": TICKER, **SPAN, **asked})


def confirm(real=True):
    BarRepository(store=open_store()).confirm(TICKER, DAY, real)


def test_a_confirmed_day_is_real_without_dividends_too(service, monkeypatch):
    nobody_knows(monkeypatch)
    first = run(service)
    assert first.status == "failed" and first.error["fix"]["set"] == {"adjust": "none"}
    wrong = run(service, adjust="none")
    assert wrong.status == "failed" and wrong.error["code"] == "data" and DAY in wrong.error["message"] and "“看数据”" in wrong.error["message"]
    assert wrong.error["fix"] is None, "real prices are refused as well: that would be a circle"
    confirm()
    done = run(service, **first.error["fix"]["set"])
    assert done.status == "completed", done.error
    assert done.result["facts"]["total_return"] == pytest.approx(0.38 - 1, abs=0.01)
    confirm(real=False)
    assert run(service, adjust="none").status == "failed"


@pytest.mark.parametrize("ticker, fall", [("600003", 0.38), ("600003", 0.8), ("US:JUMP", 0.62), ("US:JUMP", 0.55)])
def test_every_day_such_a_run_stops_at_can_be_confirmed(service, monkeypatch, ticker, fall):
    """A mainland stock whose jump no second source denies was only a warning, so there was nothing to press; nor was there for a fall by a third."""
    from backtesting.data.catalogue import quality
    closes = {day: round((100.0 if day < DAY else 100 * fall) + 0.1 * (at % 5), 2) for at, day in enumerate(WEEKDAYS)}
    if ticker == "600003":
        put(service.market, ticker, closes)
        service.market.silent.add("sina")
    else:
        service.market.us["JUMP"] = list(closes.items())
        service.market.tencent["usJUMP.OQ"] = rows_of(WEEKDAYS, close=list(closes.values()), volume=1e6, amount=[close * 1e6 for close in closes.values()])
    nobody_knows(monkeypatch)
    wrong = run(service, ticker=ticker, adjust="none")
    assert wrong.status == "failed" and DAY in wrong.error["message"] and "确认" in wrong.error["message"], wrong.error
    said = next(check for check in quality(open_store(), ticker)["checks"] if check["id"] == "moves")
    assert said["status"] != "ok" and [(row["date"], row["can_confirm"]) for row in said["days"]] == [(DAY, True)], said
    BarRepository(store=open_store()).confirm(ticker, DAY, True)
    assert run(service, ticker=ticker, adjust="none").status == "completed"
    BarRepository(store=open_store()).confirm(ticker, DAY, False)
    assert run(service, ticker=ticker, adjust="none").status == "failed"


def test_a_search_and_a_list_make_the_same_check(service, monkeypatch):
    nobody_knows(monkeypatch)
    put(service.market, "600001", {day: 10 + 0.01 * (at % 7) for at, day in enumerate(WEEKDAYS)})

    def search(grid, tickers):
        plan = plan_sweep(service, parse_sweep({"tickers": tickers, "preset": "ma_trend", "grid": grid, "adjust": "none", **SPAN}))
        return SweepService(service, processes=0).execute(plan, RunTask(plan.sweep_id, "sweep"))
    for grid in ({"period": [10, 20]}, {}):
        try:
            said = next(str(row["error"]) for row in search(grid, [TICKER, "600001"])["tickers"] if row["ticker"] == TICKER)
        except UserError as exc:
            said = exc.message
        assert DAY in said, said
    confirm()
    row = next(row for row in search({"period": [10, 20]}, [TICKER])["tickers"])
    assert not row.get("error"), row.get("error")


def test_where_the_dividends_are_known_real_prices_are_the_way_out(service):
    """A split of 2 for 1 that is listed: the button leads to a run."""
    put(service.market, "600002", {day: 20.0 if day < DAY else 10.0 for day in WEEKDAYS})
    service.market.tencent["sh600002"] = rows_of(WEEKDAYS, close=[20.0 if day < DAY else 10.0 for day in WEEKDAYS], volume=100_000,
                                                 amount=[20000.0 if day < DAY else 10000.0 for day in WEEKDAYS], events=a_event(DAY, "10转10股"))
    service.market.sina["sh600002"] = {DAY: 2.0}
    wrong = run(service, ticker="600002", adjust="none")
    assert (wrong.status, wrong.error["code"]) == ("failed", "data"), wrong.error
    assert wrong.error["fix"], wrong.error
    assert wrong.error["fix"]["set"] == {"adjust": "real"} and "真实价格" in wrong.error["message"]
    assert run(service, ticker="600002", **wrong.error["fix"]["set"]).status == "completed"
