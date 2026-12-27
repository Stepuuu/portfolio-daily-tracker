"""strategies/templates.py: every template runs as it is, its rule and its code make the same trades, and its words are true of it."""
import re

import pytest

from backtesting import presets
from backtesting.strategies import templates
from backtesting.strategies.rules import RuleStrategy
from backtesting.strategies.spec import check_spec, normalize_spec
from backtesting.strategies.static_check import check
from core.texts import english
from tests.backtesting.strategy_runs import fills, market, prices, run
from tests.backtesting.test_spec_code import bars_with_events, compiled

ALL = {item["id"]: item for item in templates.listed()}


def test_the_nine_of_the_design():
    assert [item["name"] for item in ALL.values()] == ["一直持有", "均线趋势", "双均线", "突破", "布林带回归", "超跌反弹", "MACD", "放量突破", "定投"]
    assert [key for key, item in ALL.items() if item["rule"] is None] == ["monthly"], "rules cannot say: a fixed sum every month"


@pytest.mark.parametrize("key, preset", [("hold", "buy_and_hold"), ("sma", "ma_trend"), ("channel", "breakout"), ("rsi", "rsi_rebound")])
def test_a_template_with_the_name_of_a_method_is_that_method(key, preset):
    """One name, one method: whoever finds 突破 in both lists gets the same trades from both."""
    said = ("version", "name", "preset", "params", "cooldown_days")
    rule, method = ALL[key]["rule"], normalize_spec(presets.spec(preset, {}))
    assert {name: value for name, value in rule.items() if name not in said} == {name: value for name, value in method.items() if name not in said}
    assert presets.PRESETS[preset]["name"].startswith(ALL[key]["name"])


@pytest.mark.parametrize("key", ALL)
def test_nothing_is_wrong_with_a_template(key):
    item = ALL[key]
    report = check(item["code"])
    assert report.problems == [] and report.name == item["name"] and report.price_mode == "real" and report.params is not None
    assert all(row["label"] != row["key"] for row in report.params), "every parameter has a name for people"
    if item["rule"] is not None:
        spec, problems = check_spec(item["rule"])
        assert spec == item["rule"] and [problem["path"] for problem in problems] in ([], ["/exits"]) and spec["name"] == item["name"]
        assert problems == []
    spoken = templates.template(key, english)
    assert check(spoken["code"]).problems == [] and not re.search("[\u4e00-\u9fff]", spoken["code"].replace("名称", ""))


@pytest.mark.parametrize("seed", range(4))
@pytest.mark.parametrize("key", [key for key, item in ALL.items() if item["rule"] is not None])
def test_rule_and_code_make_the_same_trades(key, seed):
    bars, days = bars_with_events(seed + 20)
    rule = run(RuleStrategy, bars, start=days[60], spec=normalize_spec(ALL[key]["rule"]))[0]
    code = run(compiled(ALL[key]["code"]), bars, start=days[60])[0]
    assert fills(code) == fills(rule) and code["final_value"] == pytest.approx(rule["final_value"], rel=1e-12)


def test_the_templates_trade():
    bars, days = bars_with_events(21)
    counts = {key: len(fills(run(compiled(item["code"]), bars, start=days[60])[0])) for key, item in ALL.items()}
    assert counts["hold"] == 1 and all(count >= 1 for key, count in counts.items() if key != "volume"), counts


def test_the_monthly_plan_buys_once_a_month_and_saves_what_is_left():
    """5,000 a month, a hundred shares at a time: about 100 a share, so every second month is enough for one lot."""
    bars = prices(300, 9, sigma=0.003)
    record, _ = run(compiled(ALL["monthly"]["code"]), market(bars), start="2023-03-01", capital=1_000_000, lot=100)
    bought = fills(record)
    months = [date[:7] for date, *_ in bought]
    assert len(months) == len(set(months)) and all(side == "buy" for _, side, *_ in bought)
    spent, paid_in = sum(quantity * price for _, _, quantity, price, _ in bought), 5_000 * 12
    assert paid_in - 100 * bars["close"].max() <= spent <= paid_in
    assert all(quantity == 100 for _, _, quantity, _, _ in bought) and 4 <= len(bought) <= 7
