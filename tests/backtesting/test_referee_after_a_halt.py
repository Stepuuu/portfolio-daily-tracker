"""The referee on a run whose first decision has no bar of its own day: the stock was halted at the last session before the start, and the last bar
before the halt decided (test_after_a_halt.py)."""
import pytest

from backtesting.analyzer import referee
from backtesting.broker.simulated import BrokerConfig
from backtesting.contracts import CorporateAction, MarketData
from backtesting.engine import BacktestEngine
from backtesting.simulation import account_settings
from backtesting.strategies.rules import RuleStrategy

halt = pytest.importorskip("tests.backtesting.test_after_a_halt", reason="comes with the engine that begins a run within a halt")
HOLD, halted = halt.HOLD, halt.halted
ABOVE = {"rule": "compare", "left": {"indicator": "close"}, "op": ">", "right": 15}
SPECS = {"hold": HOLD, "rule": {"entry": ABOVE, "exits": []}, "sized": {"entry": ABOVE, "exits": [], "position_pct": 40, "stop_pct": 8},
         "dated": {"entry_date": "2018-05-20", "exits": []}}
EVENTS = [None, CorporateAction("2018-03-01", share_ratio=1.0, kinds=("bonus",)), CorporateAction("2018-05-16", cash=0.5, kinds=("cash",))]


def played(spec, start, event):
    raw, sessions = halted("2018-01-02", "2018-05-16")
    market = MarketData.build("SHA:600000", raw, [event] if event else [], sessions=sessions)
    config = BrokerConfig(cash_rate=0.02)
    engine = BacktestEngine(100_000.0, config, first_decision="before_start")
    engine.add_data("600000", start, "2019-12-31", adjust="real", market=market, warmup=20)
    engine.add_strategy(RuleStrategy, spec=spec)
    return engine.run().record(), market, account_settings(config)


@pytest.mark.parametrize("name", SPECS)
@pytest.mark.parametrize("start", ["2018-05-16", "2018-03-05"])
@pytest.mark.parametrize("event", EVENTS)
def test_the_referee_comes_to_the_same_account(name, start, event):
    record, market, config = played(SPECS[name], start, event)
    report = referee.check(record, market, config=config, capital=100_000.0, spec=SPECS[name])
    assert report.problems == [] and report.compared_days == len(record["dates"]), report.problems[:4]


@pytest.mark.parametrize("day", ["2018-05-14", "2017-05-31"])
def test_another_day_without_a_bar_is_no_base_day(day):
    """Sessions lie between it and the start, or there was no bar yet to decide on."""
    record, market, config = played(HOLD, "2018-05-16", None)
    wrong = {**record, "base_date": day, "equity": [{**record["equity"][0], "date": day}, *record["equity"][1:]]}
    assert "sessions" in {row["code"] for row in referee.check(wrong, market, config=config, capital=100_000.0).problems}
