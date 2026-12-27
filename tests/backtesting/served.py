"""The whole service over ``fake_market``: a request as the page sends it, the stored data in a folder of the test, no network.

    service = serve(monkeypatch, tmp_path)
    put(service.market, "600000", {"2024-01-02": 10.0, ...})
    result = ran(service, ticker="600000", preset="buy_and_hold", start_date="2024-01-02", end_date="2024-06-28")
"""
import datetime as dt

import pandas as pd

from backtesting.data import loader as loader_module
from backtesting.run_spec import parse_spec
from backtesting.service import BacktestService
from tests.fake_market import FakeMarket, rows_of

TODAY = dt.date(2025, 6, 2)
WEEKDAYS = [str(day.date()) for day in pd.bdate_range("2016-01-04", "2025-05-30")]


def serve(monkeypatch, tmp_path):
    for name in ("TRACKER_BACKTEST_DIR", "PORTFOLIO_DIR"):
        (tmp_path / name).mkdir()
        monkeypatch.setenv(name, str(tmp_path / name))
    monkeypatch.delenv("TRACKER_DEMO_MODE", raising=False)
    service = BacktestService(today=lambda: TODAY)
    service.market = FakeMarket(monkeypatch)
    service.market.tencent["sh000300"] = rows_of(WEEKDAYS, close=[round(4000 + at, 2) for at in range(len(WEEKDAYS))], volume=1e6)
    return service


def put(market, code, closes, events=None, sina=None):
    """A mainland stock that every source has with these closes ({day: close}); ``events``: Tencent's words, ``sina``: factors by ex-date."""
    symbol = ("sh" if code.startswith("6") else "sz") + code
    market.tencent[symbol] = rows_of(list(closes), close=list(closes.values()), volume=100_000, events=events or {},
                                     amount=[close * 1000 for close in closes.values()])
    market.sina[symbol] = sina or {}
    market.bars[symbol] = [{"day": day, "open": close, "high": close, "low": close, "close": close, "volume": 10_000_000} for day, close in closes.items()]


def task_of(service, **body):
    """The finished task of one request."""
    loader_module.EVENTS_MEMORY.clear()
    body = {"preset": "buy_and_hold", "benchmark": "none", **({"period": "custom"} if "start_date" in body else {}), **body}
    return service.run_inline(service.plan(parse_spec(body)), kind="legacy")


def ran(service, **body):
    task = task_of(service, **body)
    assert task.error is None, task.error
    return task.result
