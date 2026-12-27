"""The real backtest service for the browser smokes, on invented bars: every route, store, check and process as in the application, only the
providers of prices are replaced.

``InventedLoader`` stands where ``DataLoader`` asks a provider. Its bars are the demo's deterministic walk (backtesting.demo.synthetic_bars) on
the sessions of the exchange, brought to about the price the stock is known for, so that one lot of 贵州茅台 costs more than the usual capital;
each stock pays one dividend a year, and a second source agrees with everything. Exchange rates newer than the shipped ones stand still. ``SHA:600999`` and ``IDX:HSI`` have no bars, and
``US:MSFT`` takes ``BACKTEST_FIXTURE_SLOW_SECONDS`` to arrive, so that a run on its way can be watched and left. The reading is the one
made by rules (no model), written after ``BACKTEST_FIXTURE_REFLECT_SECONDS``. External services are not started, as in ``browser_app``.
"""
import asyncio
import os
import time
from contextlib import asynccontextmanager

import pandas as pd

from backend.main import app
from backend.api import backtest
from backtesting.contracts import CorporateAction
from backtesting.data import loader as providers
from backtesting.data.actions import Actions
from backtesting.data.sessions import expected_sessions
from backtesting.data.store import DataStore
from backtesting.data.symbols import PROVIDER_TENCENT, resolve
from backtesting.demo import EPOCH, synthetic_bars
from backtesting.portfolio import rates
from backtesting.reflection import BacktestReflector

NO_BARS = {"SHA:600999", "IDX:HSI"}
SLOW = {"US:MSFT"}
#: What it is called, and about what it costs.
KNOWN = {
    "SHA:600519": ("贵州茅台", 1500.0), "SHA:510300": ("沪深300ETF", 4.0), "SHE:000001": ("平安银行", 12.0), "HKG:00700": ("腾讯控股", 480.0), "US:AAPL": ("苹果", 230.0),
    "US:MSFT": ("微软", 420.0), "IDX:000300": ("沪深300", 4000.0), "IDX:SPX": ("标普500", 5800.0),
}
SOURCES = ("tencent", "sina")
PLACES = {"HK": 1}


def invented(symbol) -> pd.DataFrame:
    """Every bar there is of a stock: the same whatever is asked for."""
    bars = synthetic_bars(symbol.ticker, EPOCH, DataStore.last_complete_day(None, symbol.market))
    days = expected_sessions(symbol.market, bars.index[0], bars.index[-1], bars.index)
    bars = bars[bars.index.isin(days)]
    _, price = KNOWN.get(symbol.ticker, ("", 0.0))
    places = 3 if symbol.ticker == "SHA:510300" else PLACES.get(symbol.market, 2)
    prices = ["open", "high", "low", "close"]
    bars[prices] = (bars[prices] * (price / bars["close"].median() if price else 1.0)).round(places)
    bars["amount"] = (bars["close"] * bars["volume"]).round(2)
    return bars


class InventedLoader(providers.DataLoader):
    def _fetch_routed(self, symbol, start_date, end_date):
        symbol = resolve(symbol)
        if symbol.ticker in NO_BARS:
            raise RuntimeError(f"fixture: no bars for {symbol.ticker}")
        if symbol.ticker in SLOW:
            time.sleep(float(os.environ.get("BACKTEST_FIXTURE_SLOW_SECONDS", "4")))
        bars = invented(symbol).loc[pd.Timestamp(start_date):pd.Timestamp(end_date)]
        if bars.empty:
            raise RuntimeError(f"fixture: no bars for {symbol.ticker} in {start_date} to {end_date}")
        return providers._Fetched(bars.reset_index(), PROVIDER_TENCENT, name=KNOWN.get(symbol.ticker, ("",))[0])

    def _ask_for_events(self, sym, start_date):
        return None

    def get_actions(self, symbol, start_date, end_date):
        """A dividend of about 2 % on the first session after the middle of June."""
        symbol = resolve(symbol)
        if not symbol.adjustable:
            return Actions()
        bars = self._raw(symbol, start_date, end_date)
        paid = []
        for year in sorted(set(bars.index.year)):
            days = bars.index[(bars.index >= pd.Timestamp(year, 6, 15)) & (bars.index.year == year)]
            if len(days) and days[0] > bars.index[0] and days[0].month == 6:
                day = days[0].strftime("%Y-%m-%d")
                paid.append(CorporateAction(day, cash=round(float(bars["close"].loc[days[0]]) * .02, 2), pay_date=day, kinds=("cash",), sources=SOURCES, checked=True))
        first, last = (day.strftime("%Y-%m-%d") for day in (bars.index[0], bars.index[-1]))
        return Actions(paid, answered=SOURCES, fetched_at=bars.attrs.get("fetched_at")).within(first, last)

    def get_second_source(self, symbol, start_date, end_date):
        symbol = resolve(symbol)
        if not symbol.adjustable:
            return None
        frame = self._raw(symbol, start_date, end_date)[["open", "high", "low", "close", "volume"]].copy()
        frame.attrs.update(source=SOURCES[1], compare="level")
        return frame

    def refresh_facts(self, symbol, directory=None):
        return None


def still_rates(after):
    """The answer of the bank for the days after ``after``: every working day until now, without a change."""
    days = pd.bdate_range(pd.Timestamp(after) + pd.Timedelta(days=1), pd.Timestamp.now().normalize()).strftime("%Y-%m-%d").tolist()
    return {"dates": days, "USD": [7.0] * len(days), "HKD": [0.9] * len(days)}


class SlowReflector:
    """The rule-based reading, after a pause."""

    async def reflect_facts(self, payload):
        await asyncio.sleep(float(os.environ.get("BACKTEST_FIXTURE_REFLECT_SECONDS", "3")))
        return await BacktestReflector(use_llm=False).reflect_facts(payload)


@asynccontextmanager
async def fixture_lifespan(app):
    yield


app.router.lifespan_context = fixture_lifespan
providers.DataLoader = InventedLoader
rates.load.__kwdefaults__["fetch"] = still_rates
backtest.SERVICE.reflector_factory = lambda use_llm: SlowReflector()
