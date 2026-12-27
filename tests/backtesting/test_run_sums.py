"""Every number of a finished run adds up (``addsUp`` of the pages contract, contract_sums.py): on random runs of the engine, on every shared
example, and on whole runs of the service in every market, price mode and account setting."""
import datetime
import json
import math

import numpy as np
import pandas as pd
import pytest

from backtesting import page_result
from backtesting.broker.simulated import BrokerConfig
from backtesting.contracts import CorporateAction
from backtesting.data.actions import Actions
from backtesting.data.symbols import resolve
from backtesting.run_result import stored
from backtesting.service import BacktestService, TaskRegistry, parse_spec
from backtesting.simulation import Simulation, Traits, holding, result_of_record
from tests.backtesting.contract_sums import adds_up
from tests.backtesting.golden import ledgers, market_data
from tests.backtesting.random_rules import random_run
from tests.backtesting.shapes import differences, example
from tests.backtesting.test_real_golden import run_case

TODAY = datetime.date(2026, 11, 17)
CURRENCY = {"CN": "CNY", "HK": "HKD", "US": "USD"}


def simulated(record, market):
    """The run as the service has it, with its comparison."""
    symbol = resolve(market.ticker)
    config = BrokerConfig(**{key: value for key, value in record["config"].items() if key != "fee_schedule"})
    found = Simulation(record, market, CURRENCY[symbol.market])

    def make_hold(run):
        held, bought = holding(run, config=config, symbol=symbol)
        return (held, None) if bought else (None, "买不起一手")
    found.make_hold = make_hold
    return found, config, symbol


@pytest.mark.parametrize("part", range(12))
def test_random_runs_add_up(part):
    """Random stocks with random events, rules, capital, taxes and slippage, in every price mode: about 260 finished runs."""
    checked = 0
    for seed in range(part * 30, part * 30 + 30):
        market, _, record = random_run(seed)
        if record["base_date"] is None:                      # begun on the first bar: no run of the service does that
            continue
        found, _, _ = simulated(record, market)
        adds_up({"price_mode": record["price_mode"] or "none", "era": "current", **page_result.page_parts(found, label="这个策略")}, f"seed {seed}")
        checked += 1
    assert checked >= 17


@pytest.mark.parametrize("case", ledgers(), ids=lambda case: case["id"])
def test_every_shared_example_adds_up(case):
    result, _ = run_case(case)
    found = Simulation(result.record(), market_data(case), "CNY")
    found.make_hold = lambda run: (None, "没有对照")
    adds_up({"price_mode": "real", "era": "current", **page_result.page_parts(found, label="这个策略")}, case["id"])


def test_a_run_made_again_from_its_record_has_the_numbers_of_the_engine(monkeypatch):
    """Own code comes back from its process as a record; what is made of it is what the engine itself says of the same run."""
    from backtesting.engine import BacktestEngine
    kept, real = {}, BacktestEngine.run

    def run(self):
        kept.update(engine=self, result=real(self))
        return kept["result"]
    monkeypatch.setattr(BacktestEngine, "run", run)

    def compare(one, other, path):
        if isinstance(one, dict) and isinstance(other, dict):
            for key in {**one, **other}:
                compare(one.get(key, "-"), other.get(key, "-"), f"{path}/{key}")
        elif isinstance(one, (list, tuple)) and isinstance(other, (list, tuple)) and len(one) == len(other):
            for at, pair in enumerate(zip(one, other)):
                compare(*pair, f"{path}/{at}")
        elif isinstance(one, (int, float)) and isinstance(other, (int, float)) and not isinstance(one, bool):
            assert abs(one - other) <= max(0.0101, 1e-6 * abs(one)), (path, one, other)
        else:
            assert one == other, path
    compared = 0
    for seed in range(1000, 1040):
        market, _, record = random_run(seed)
        if record["base_date"] is None:
            continue
        _, config, _ = simulated(record, market)
        engine, there, label = kept["engine"], kept["result"], record["symbol"]
        again = result_of_record(record, there.markets[label], config=config, kind=there.kinds[label], start=engine._starts[label], run_id=there.run_id,
                                 warmup=there.warmup_info[label]["bars"],
                                 traits=Traits(False, False, bool(getattr(engine._strategy, "single_entry", False))))
        again.run_date, again.coverage = there.run_date, there.coverage
        one, other = there.to_dict(), again.to_dict()
        other["data_quality"] = one["data_quality"]
        compare(one, other, f"seed {seed}")
        compared += 1
    assert compared >= 25


# ------------------------------------------------------------------ #
#  Whole runs of the service
# ------------------------------------------------------------------ #

def walk(seed, base, start="2016-06-01", end="2026-11-16"):
    """Ten years of daily bars as they were traded, with the dividends and splits of ``events`` taken out of the price on their days."""
    dice, days = np.random.default_rng(seed), pd.bdate_range(start, end)
    grown = np.cumsum(dice.normal(0.0003, 0.012, len(days))) + 0.25 * np.sin(np.arange(len(days)) / 90)
    return days, base * np.exp(grown), dice


def stock(seed, base, dividends=(), splits=()):
    """(bars, events) of an invented stock. ``dividends``: (day, share of the price); ``splits``: (day, new shares per share)."""
    days, value, dice = walk(seed, base)
    price, actions = value.copy(), []
    for day, part in dividends:
        at = days.searchsorted(pd.Timestamp(day))
        cash = round(float(price[at - 1]) * part, 2)
        price[at:] *= 1 - cash / price[at - 1]
        actions.append(CorporateAction(str(days[at].date()), cash=cash, pay_date=str(days[at + 3].date())))
    for day, ratio in splits:
        at = days.searchsorted(pd.Timestamp(day))
        price[at:] /= 1 + ratio
        actions.append(CorporateAction(str(days[at].date()), share_ratio=ratio))
    opened = price * np.exp(dice.normal(0, 0.002, len(days)))
    frame = pd.DataFrame({"open": opened, "close": price}, index=days)
    frame["high"], frame["low"] = frame.max(axis=1) * 1.004, frame.min(axis=1) * 0.996
    frame = frame.round(2)
    frame["volume"] = np.round(dice.uniform(4e6, 9e6, len(days)))
    frame["amount"] = (frame["volume"] * frame["close"]).round(2)
    frame.index.name = "date"
    return frame[["open", "high", "low", "close", "volume", "amount"]], sorted(actions, key=lambda action: action.ex_date)


class Market:
    """Stands for the data sources: raw bars and the events."""

    def __init__(self):
        years = [f"{year}-06-15" for year in range(2017, 2027)]
        self.stocks = {
            "SHA:600519": stock(1, 60.0, [(day, 0.03) for day in years], [("2019-07-15", 0.4)]),
            "HKG:00700": stock(2, 90.0, [(day, 0.015) for day in years], [("2021-05-14", 4.0)]),
            "US:AAPL": stock(3, 80.0, [(f"{year}-{month}-10", 0.004) for year in range(2017, 2027) for month in ("02", "05", "08", "11") if
                                       (year, month) < (2026, "11")], [("2020-08-31", 3.0)]),
            "SHA:510300": stock(4, 4.0, [(f"{year}-01-18", 0.02) for year in range(2018, 2027)]),
            "IDX:000300": (walk_index(5, 3800.0), []), "IDX:H00300": (walk_index(5, 5000.0), []),
            "IDX:HSI": (walk_index(6, 25000.0), []), "IDX:SPX": (walk_index(7, 4000.0), []),
        }

    def get_daily(self, symbol, start_date, end_date, adjust=""):
        return self.stocks[symbol][0].loc[start_date:end_date].copy()

    def get_actions(self, symbol, start_date, end_date):
        return Actions([action for action in self.stocks[symbol][1] if start_date <= action.ex_date <= end_date])

    def get_second_source(self, *args):
        return None


def walk_index(seed, base):
    days, value, _ = walk(seed, base)
    frame = pd.DataFrame({name: np.round(value, 2) for name in ("open", "high", "low", "close")}, index=days)
    frame["volume"], frame["amount"] = 1e9, 1e12
    frame.index.name = "date"
    return frame


@pytest.fixture(scope="module")
def loader():
    return Market()


@pytest.fixture
def service(tmp_path, monkeypatch, loader):
    monkeypatch.setenv("TRACKER_BACKTEST_DIR", str(tmp_path / "bt"))
    monkeypatch.setenv("TRACKER_STRATEGY_DIR", str(tmp_path / "own"))
    monkeypatch.setenv("TRACKER_ALLOW_CUSTOM_STRATEGIES", "1")
    monkeypatch.delenv("TRACKER_DEMO_MODE", raising=False)
    from backend.api import backtest
    return BacktestService(strategy_resolver=backtest._get_strategy_class, loader_factory=lambda plan: loader, today=lambda: TODAY,
                           registry=TaskRegistry())


def finished(service, body):
    task = service.start(service.plan(parse_spec(body)))
    assert task.done_event.wait(60) and task.status == "completed", (task.error, task.problem)
    assert task.checks_done.wait(120)
    return task


RUNS = [
    {"ticker": "600519", "preset": "ma_trend", "period": "10y"},
    {"ticker": "600519", "preset": "stop_target", "period": "5y", "adjust": "qfq", "params": {"entry_date": "2022-03-01"}},
    {"ticker": "600519", "preset": "buy_and_hold", "period": "10y", "reinvest_dividends": True, "dividend_tax": "none"},
    {"ticker": "600519", "preset": "breakout", "period": "3y", "adjust": "hfq", "capital": 1_000_000},
    {"ticker": "00700", "preset": "ma_trend", "period": "10y", "dividend_tax": 0.1, "cash_rate": "market"},
    {"ticker": "00700", "preset": "rsi_rebound", "period": "5y", "cash_rate": 0.02, "lot_size": 100},
    {"ticker": "AAPL", "preset": "ma_trend", "period": "10y", "slippage_pct": 0.002},
    {"ticker": "AAPL", "preset": "rsi_rebound", "period": "5y", "slippage_pct": 0},
    {"ticker": "AAPL", "strategy": "sma_cross", "period": "3y"},
    {"ticker": "510300", "preset": "breakout", "period": "10y"},
    {"ticker": "510300", "strategy": "rsi_mean_reversion", "period": "1y", "benchmark": "none"},
    {"ticker": "510300", "strategy": "dual_ma", "period": "5y"},
]


@pytest.mark.parametrize("body", RUNS, ids=lambda body: "-".join(str(value) for value in body.values()))
def test_whole_runs_add_up_and_have_the_shape_of_the_contract(service, body):
    result = finished(service, body).result
    page = page_result.page_view(result)
    adds_up(page, body["ticker"])
    # What is missing, the kinds of the settings' values and what the method is made of depend on the run.
    unlike = differences(example("GET /runs/{id}?view=page")["result"], json.loads(json.dumps(page, allow_nan=False)))
    assert [row for row in unlike if ".missing." not in row and not row.startswith((".settings[", ".source."))] == []
    kept = stored(result)
    assert not {"equity", "prices"} & set(kept) and len(json.dumps(kept, ensure_ascii=False, allow_nan=False).encode("utf8")) < 1_500_000

    # The older tables say the same as the arrays.
    series, facts = page["series"], page["facts"]
    assert [row["date"] for row in result["equity"]] == series["dates"][series["window"]:]
    assert [row["total_value"] for row in result["equity"]][:-1] == series["equity"][series["window"]:-1]
    assert result["equity"][-1]["total_value"] == pytest.approx(facts["final_value"], abs=0.005)
    assert facts["total_return"] == page["core"]["strategy"]["total_return"] or not facts["fills"]
    assert facts["same_stock_return"] == page["core"]["hold"]["total_return"]
    assert facts["base_date"] == series["dates"][series["window"] - 1] and facts["first_date"] == series["dates"][series["window"]]
    assert page["price_mode"] == {"": "none"}.get(body.get("adjust", "real"), body.get("adjust", "real"))
    if body.get("benchmark") != "none":
        index = page["core"]["index"]
        assert index is not None and index["label"].endswith("（不含分红）" if body["ticker"] in ("00700", "AAPL") else "（含分红）"), page["caveats"]
    assert math.isclose(page["metrics"]["final_value"], facts["final_value"], abs_tol=0.005)
