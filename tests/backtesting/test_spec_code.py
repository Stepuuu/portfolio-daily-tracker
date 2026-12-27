"""spec.to_python: the class written for a rule makes the trades of the rule, on random rules and prices with dividends and splits."""
import sys

import numpy as np
import pytest

from backtesting.contracts import CorporateAction
from backtesting.strategies import spec as rules
from backtesting.strategies.rules import RuleStrategy
from backtesting.strategies.spec import normalize_spec, rule_params, to_python
from backtesting.strategies.static_check import check
from backtesting.write import Strategy
from core.texts import english
from tests.backtesting.strategy_runs import fills, market, orders, prices, run


def compiled(source):
    """The strategy of a source, as the child process loads it."""
    from backtesting.sandbox_child import Module
    try:
        [(_, cls)] = Module(source).fresh(0)
    finally:
        sys.modules.pop("own_strategy", None)
    return cls


RNG = np.random.default_rng


def random_rule(seed):
    """A rule of every kind of part, that trades now and then."""
    rng = RNG(seed)
    pick = lambda items: items[int(rng.integers(len(items)))]                                                   # noqa: E731

    def operand(unit):
        name = pick({"price": ["close", "sma", "ema", "boll_upper", "boll_mid", "highest", "lowest_close", "open"], "shares": ["volume", "volume_sma"],
                     "index": ["rsi", "kdj_k", "kdj_d"], "difference": ["macd_dif", "macd_dea", "macd_hist"], "percent": ["change_pct"]}[unit])
        item = rules.INDICATORS[name]
        out = {"indicator": name}
        if item.single:
            out["period"] = int(rng.integers(max(2, item.args[0].min), 25))
        elif item.args:
            out["args"] = {"boll": {"period": 15, "width": 1.5}, "macd": {"fast": 6, "slow": 13, "signal": 5}, "kdj": {"n": 9, "k": 3, "d": 3}}[name.split("_")[0]]
        if rng.random() < 0.3:
            out["offset"] = int(rng.integers(1, 6))
        if rng.random() < 0.25:
            out["times"] = float(np.round(rng.uniform(0.95, 1.05), 2))
        return out

    def condition():
        unit = pick(["price"] * 5 + ["shares", "index", "difference", "percent"])
        op = pick([">", "<", ">=", "<=", "cross_above", "cross_below"])
        level = {"price": 100.0, "shares": 1e6, "index": float(rng.integers(30, 71)), "difference": 0.0, "percent": 0.5}[unit]
        return {"rule": "compare", "left": operand(unit), "op": op, "right": level if rng.random() < 0.25 else operand(unit)}

    def node(depth=0):
        if depth < 2 and rng.random() < 0.4:
            return {pick(["all", "any"]): [node(depth + 1) for _ in range(int(rng.integers(1, 4)))]}
        return condition()
    out = {"version": 2, "name": f"第 {seed} 条", "entry": node(), "exits": [node() for _ in range(int(rng.integers(0, 3)))], "position_pct": pick([100, 60])}
    for key, value in (("stop_pct", 6), ("target_pct", 9), ("trailing_pct", 7.5), ("max_hold_days", 12), ("cooldown_days", 4)):
        if rng.random() < 0.35:
            out[key] = value
    return out


def bars_with_events(seed):
    bars = prices(320, seed)
    days = [day.strftime("%Y-%m-%d") for day in bars.index]
    bars.iloc[200:, :4] = (bars.iloc[200:, :4] / 2).round(2)
    bars.iloc[200:, 4] *= 2
    return market(bars, [CorporateAction(days[140], cash=float(bars["close"].iloc[139]) * 0.03), CorporateAction(days[200], share_ratio=1.0)]), days


@pytest.mark.parametrize("seed", range(60))
def test_the_code_of_a_rule_makes_its_trades(seed):
    spec = normalize_spec(random_rule(seed))
    source, (bars, days) = to_python(spec), bars_with_events(seed)
    report = check(source)
    assert report.problems == [] and not report.remembers_prices, source
    rule, _ = run(RuleStrategy, bars, start=days[100], spec=spec)
    code, _ = run(compiled(source), bars, start=days[100])
    assert fills(code) == fills(rule), source
    # A rule that buys on its first day says "from tomorrow on", its code "from today on": the fills and everything else are the same.
    assert orders(code) == orders(rule) and code["final_value"] == rule["final_value"], source


def test_the_random_rules_do_trade():
    """The comparison above would be empty if they did not."""
    traded = sum(bool(fills(run(RuleStrategy, bars_with_events(seed)[0], start=bars_with_events(seed)[1][100], spec=normalize_spec(random_rule(seed)))[0]))
                 for seed in range(20))
    assert traded >= 14


@pytest.mark.parametrize("spec", [
    {"version": 2, "entry": {"rule": "always"}, "exits": []},
    {"version": 2, "entry": {"rule": "always"}, "exits": [], "stop_pct": 5, "position_pct": 50},
    {"version": 2, "entry_date": "2023-08-05", "exits": [], "target_pct": 10, "max_hold_days": 30},
])
def test_one_purchase_only(spec):
    bars, days = bars_with_events(1)
    rule, code = run(RuleStrategy, bars, start=days[100], spec=normalize_spec(spec))[0], run(compiled(to_python(spec)), bars, start=days[100])[0]
    assert fills(code) == fills(rule) and [row[1] for row in fills(code)][:1] == ["buy"] and code["final_value"] == rule["final_value"]


def test_groups_of_one_do_not_change_the_order_of_and_and_or():
    """Found by random rules on the real engine: the waiting time after a sale held for the first of two conditions only."""
    any_two = {"any": [{"rule": "compare", "left": {"indicator": "close"}, "op": ">", "right": 1}, {"rule": "compare", "left": {"indicator": "close"}, "op": ">", "right": 2}]}
    leave = [{"rule": "compare", "left": {"indicator": "close"}, "op": "<", "right": {"indicator": "sma", "period": 5}}]
    source = to_python({"version": 2, "entry": {"any": [any_two]}, "exits": leave, "cooldown_days": 4})
    assert "self.cooldown_days and (self.data.close > self.close_level or self.data.close > self.close_level_2):" in source
    source = to_python({"version": 2, "entry": {"all": [{"any": [any_two]}, any_two["any"][0]]}, "exits": leave})
    assert "elif (self.data.close > self.close_level or self.data.close > self.close_level_2) and self.data.close > self.close_level:" in source


def test_the_parameters_of_the_code_are_the_numbers_of_the_rule():
    spec = normalize_spec(random_rule(11) | {"entry": {"rule": "compare", "left": {"indicator": "close"}, "op": ">", "right": {"indicator": "sma", "period": 20}},
                                            "exits": [{"rule": "compare", "left": {"indicator": "close"}, "op": "<", "right": {"indicator": "sma", "period": 20}}],
                                            "stop_pct": 6})
    cls = compiled(to_python(spec))
    assert cls.parameters["sma_days"] == 20 and "sma_days_2" not in cls.parameters, "one average, one number"
    assert cls.parameters["stop_pct"] == 6.0
    bars, days = bars_with_events(2)
    changed = rules.with_params(spec, {"/entry/right/period": 8, "/exits/0/right/period": 8, "/stop_pct": 3})
    rule, code = run(RuleStrategy, bars, start=days[100], spec=changed)[0], run(cls, bars, start=days[100], sma_days=8, stop_pct=3.0)[0]
    assert fills(code) == fills(rule) and len(rule_params(spec)) > len(cls.parameters) - 1


def test_the_code_speaks_the_language_of_the_reader():
    source = to_python({"version": 2, "name": "x", "entry": {"rule": "compare", "left": {"indicator": "rsi", "period": 14}, "op": "<", "right": 30},
                        "exits": [], "max_hold_days": 5}, english)
    assert source.replace("名称", "").isascii() or "·" in source
    assert '"""Buy when the 14-day RSI is below 30; sell after 5 trading days."""' in source and check(source).problems == []


def test_a_name_with_quotes_does_not_break_the_code():
    spec = {"version": 2, "name": 'a"""b\\', "entry": {"rule": "always"}, "exits": []}
    assert compiled(to_python(spec)).name == 'a"""b\\'
