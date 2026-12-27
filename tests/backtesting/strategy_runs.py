"""Made-up prices, a market of them and one run on the engine, for the tests of writing strategies."""
import numpy as np
import pandas as pd
import pytest


def prices(days=300, seed=3, start="2023-01-02", base=100.0, sigma=0.02):
    """Bars of a random walk, on ticks of a cent."""
    rng = np.random.default_rng(seed)
    close = np.round(base * np.exp(np.cumsum(rng.normal(0, sigma, days))), 2)
    open_ = np.round(np.r_[close[0], close[:-1]] * (1 + rng.normal(0, sigma / 4, days)), 2)
    top, bottom = np.maximum(open_, close), np.minimum(open_, close)
    return pd.DataFrame({"open": open_, "high": np.round(top * (1 + abs(rng.normal(0, sigma / 4, days))), 2),
                         "low": np.round(bottom * (1 - abs(rng.normal(0, sigma / 4, days))), 2), "close": close,
                         "volume": np.round(1e6 * np.exp(rng.normal(0, 0.5, days))), "amount": np.round(1e8 * np.exp(rng.normal(0, 0.5, days)))},
                        index=pd.bdate_range(start, periods=days))


def market(bars, actions=(), ticker="US:TEST", **more):
    """contracts.MarketData of a frame."""
    from backtesting.contracts import MarketData
    return MarketData.build(ticker, bars, actions, **more)


def run(cls, data, start=None, capital=100_000, mode="real", warmup=None, lot=None, rules="us", **params):
    """(record, strategy) of one run. ``start``: the first day of the window; None: the second bar. ``rules``: the broker's market."""
    from backtesting.broker.simulated import BrokerConfig
    from backtesting.engine import BacktestEngine
    days, made = data.raw.index, []
    first = pd.Timestamp(start) if start else days[1]

    def begin(self, *args, **more):
        made.append(self)
        super(watched, self).__init__(*args, **more)
    watched = type(cls.__name__, (cls,), {"__init__": begin, "__module__": cls.__module__})
    config = BrokerConfig(slippage_pct=0.0, commission_buy=0.0, commission_sell=0.0, min_commission=0.0, lot_size=lot, enforce_price_limits=False,
                          market=rules)
    engine = BacktestEngine(capital, config, use_cache=False, loader=object(), first_decision="before_start")
    engine.add_data(data.ticker, first.strftime("%Y-%m-%d"), days[-1].strftime("%Y-%m-%d"), adjust=mode, market=data,
                    warmup=int(days.searchsorted(first)) if warmup is None else warmup)
    engine.add_strategy(watched, **params)
    return engine.run().record(), made[0]


def fills(record):
    return [(row["date"], row["side"], row["quantity"], round(row["price"], 6), row["reason"]) for row in record["fills"] if row["phase"] != "end"]


def orders(record):
    return [(row["decided_on"], row["side"], row["type"], row["quantity"]) for row in record["orders"]]


@pytest.fixture
def children():
    """The sandbox; no child process outlives the test."""
    from backtesting import sandbox
    yield sandbox
    sandbox.shutdown()
