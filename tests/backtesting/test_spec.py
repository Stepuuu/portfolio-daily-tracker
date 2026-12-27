"""strategies/spec.py, version 2: what a rule may say, its mistakes with their place, its signals in the prices of each day, its sentence, its numbers as
parameters. (Version 1: test_rules.py.)"""
import copy
import json
import math

import numpy as np
import pandas as pd
import pytest

from backtesting.strategies import spec as rules
from backtesting.strategies.spec import RuleError, check_spec, describe, normalize_spec, rule_params, rule_signal, warmup_bars, with_params
from core.texts import english
from tests.backtesting.strategy_runs import prices


def of(indicator, period=None, **more):
    return {"indicator": indicator, **({"period": period} if period is not None else {}), **more}


def when(left, op, right):
    return {"rule": "compare", "left": left, "op": op, "right": right}


ABOVE = when(of("close"), ">", of("sma", 20))
BELOW = when(of("close"), "<", of("sma", 20))


def rule(entry=ABOVE, *exits, **more):
    return {"version": 2, "entry": entry, "exits": list(exits) or [BELOW], **more}


# -- reading -------------------------------------------------------------- #

def test_the_example_of_the_contract():
    spec = {"version": 2, "name": "站上均线且放量", "position_pct": 95, "stop_pct": 8,
            "entry": {"all": [when(of("close"), "cross_above", of("sma", 20)), when(of("volume"), ">", of("volume_sma", 20, times=1.5))]},
            "exits": [when(of("close"), "cross_below", of("sma", 20))]}
    out, problems = check_spec(spec)
    assert problems == [] and normalize_spec(out) == out and json.loads(json.dumps(out)) == out
    assert describe(spec) == "收盘价上穿 20 日均线，并且成交量大于 20 日均量的 1.5 倍时买入；每次用总资产的 95%；收盘价下穿 20 日均线时卖出；亏 8% 止损。"
    assert english(describe(spec)) == ("Buy when close crosses above the 20-day average, and volume is above 1.5 times the 20-day average volume; "
                                       "each time with 95% of the account; sell when close crosses below the 20-day average; stop at a loss of 8%.")
    assert warmup_bars(out) == 26                                                       # 20, one for the cross, five to spare


def test_a_spec_without_a_version_stays_version_1_while_that_can_say_it():
    old = {"entry": ABOVE, "exits": [BELOW]}
    assert normalize_spec(old)["version"] == 1 and "cooldown_days" not in normalize_spec(old)
    assert normalize_spec({**old, "entry": when(of("close"), "cross_above", 10)})["version"] == 2
    problem = check_spec({**old, "version": 1, "cooldown_days": 3})[1][0]
    assert problem["path"] == "/cooldown_days" and problem["hint"] == '把 "version" 改成 2'


@pytest.mark.parametrize("change, path, words", [
    (lambda s: s["entry"].update(op="=="), "/entry/op", "未知的比较符号"),
    (lambda s: s["entry"]["right"].update(period=0), "/entry/right/period", "要在 1 到 1000 之间"),
    (lambda s: s["entry"]["right"].update(period=2.5), "/entry/right/period", "应为整数"),
    (lambda s: s["entry"]["right"].pop("period"), "/entry/right/period", "应为数字"),
    (lambda s: s["entry"]["right"].update(indicator="ma"), "/entry/right/indicator", "未知的指标"),
    (lambda s: s["entry"]["right"].update(offset=-1), "/entry/right/offset", "要在 0 到 1000 之间"),
    (lambda s: s["entry"]["right"].update(times=0), "/entry/right/times", "大于 0"),
    (lambda s: s["entry"].update(extra=1), "/entry/extra", "未知的字段"),
    (lambda s: s["exits"].append({"all": []}), "/exits/1/all", "至少一个条件"),
    (lambda s: s["exits"].append({"rule": "always"}), "/exits/1", "只能用作入场规则"),
    (lambda s: s["exits"].append({"any": [ABOVE, {"all": [when(1, ">", 2)]}]}), "/exits/1/any/1/all/0", "至少要有一侧是指标"),
    (lambda s: s["exits"].append({"any": [{"any": [{"any": [{"any": [ABOVE]}]}]}]}), "/exits/1/any/0/any/0/any/0", "最多套 3 层"),
    (lambda s: s["exits"].append(when(of("macd_dif", args={"fast": 12, "slo": 26}), ">", 0)), "/exits/1/left/args/slo", "未知的字段"),
    (lambda s: s["exits"].append(when(of("boll_upper", args={"width": 99}), ">", of("close"))), "/exits/1/left/args/width", "要在 0.1 到 10 之间"),
    (lambda s: s.update(position_pct=0), "/position_pct", "0 到 100 之间"),
    (lambda s: s.update(stop_pct=100), "/stop_pct", "小于 100"),
    (lambda s: s.update(max_hold_days=1.5), "/max_hold_days", "应为整数"),
    (lambda s: s.update(cooldown_days=-1), "/cooldown_days", "要在 1 到 5000 之间"),
    (lambda s: (s.pop("entry"), s.update(entry_date="2024-02-30")), "/entry_date", "买入日期不存在"),
    (lambda s: s.update(entry_date="2024-02-20"), "/entry", "不能再设入场规则"),
    (lambda s: s.update(version=3), "/version", "不支持的 spec 版本"),
    (lambda s: s.pop("entry"), "/entry", "缺少入场规则"),
])
def test_a_mistake_is_told_with_its_place(change, path, words):
    spec = copy.deepcopy(rule())
    change(spec)
    out, problems = check_spec(spec)
    assert out is None
    assert [(problem["path"], problem["kind"], problem["level"]) for problem in problems] == [(path, "rule", "error")]
    assert words in problems[0]["message"]
    with pytest.raises(RuleError) as caught:
        normalize_spec(spec)
    assert isinstance(caught.value, ValueError) and caught.value.problem["path"] == path and str(caught.value) == problems[0]["message"]


def test_all_mistakes_are_told_at_once():
    spec = rule(when(of("ma", 5), "=", of("sma", 0)), stop_pct="8")
    assert {problem["path"] for problem in check_spec(spec)[1]} == {"/entry/left/indicator", "/entry/op", "/entry/right/period", "/stop_pct"}


@pytest.mark.parametrize("spec, path, words", [
    (rule(when(of("close"), ">", of("volume"))), "/entry", "两种单位"),
    (rule(when(of("macd_dif"), ">", of("close"))), "/entry", "两种单位"),
    (rule(when(of("rsi", 14), "<", 130)), "/entry", "0 到 100"),
    (rule(when(of("close"), ">", of("close"))), "/entry", "两边一样"),
    (rule(when(of("macd_dif", args={"fast": 26, "slow": 12}), ">", 0)), "/entry/left/args", "不比慢线"),
    ({"version": 2, "entry": ABOVE, "exits": []}, "/exits", "没有卖出条件"),
])
def test_what_can_hardly_be_meant_is_a_warning(spec, path, words):
    out, problems = check_spec(spec)
    assert out is not None and [(problem["path"], problem["level"]) for problem in problems] == [(path, "warning")] and words in problems[0]["message"]


# -- signals ------------------------------------------------------------------ #

def frame(close, factor=None, **more):
    """A table as the engine gives it: prices times F, volume over S."""
    close = np.asarray(close, dtype=float)
    factor = np.ones(len(close)) if factor is None else np.asarray(factor, dtype=float)
    columns = {name: np.asarray(more.get(name, close), dtype=float) * factor for name in ("open", "high", "low")}
    return pd.DataFrame({"close": close * factor, **columns, "volume": np.asarray(more.get("volume", np.ones(len(close))), dtype=float),
                         "amount": np.ones(len(close))}, index=pd.bdate_range("2024-01-01", periods=len(close)))


def true_on(spec, table, factor=None, share_factor=None):
    return np.flatnonzero(rule_signal(table, normalize_spec(rule(spec))["entry"], factor, share_factor)).tolist()


def test_comparisons_crosses_and_groups():
    table = frame([1, 2, 3, 2, 3, 3])
    assert true_on(when(of("close"), ">", 2), table) == [2, 4, 5]
    assert true_on(when(of("close"), ">=", 2), table) == [1, 2, 3, 4, 5]
    assert true_on(when(of("close"), "cross_above", 2), table) == [2, 4]
    assert true_on(when(of("close"), "cross_below", 3), table) == [3]
    assert true_on(when(2, "cross_below", of("close")), table) == [2, 4], "a number may stand on the left"
    both = {"all": [when(of("close"), ">", 2), when(of("close"), "cross_above", 2)]}
    assert true_on(both, table) == [2, 4]
    assert true_on({"any": [when(of("close"), "<", 2), both]}, table) == [0, 2, 4]
    assert true_on(when(of("close"), ">", of("close", offset=1)), table) == [1, 2, 4]
    assert true_on(when(of("close"), ">=", of("close", offset=1, times=1.5)), table) == [1, 2, 4]


def test_a_cross_needs_the_day_before():
    assert true_on(when(of("close"), "cross_above", 2), frame([3, 3])) == [], "above from the first bar on is no cross"
    assert true_on(when(of("close"), "cross_above", of("sma", 2)), frame([1, 2, 1, 2])) == [3], "no average on the first bar: no cross on the second"


def test_numbers_are_compared_with_the_price_of_their_day():
    """A split 2 for 1 before the third bar: 10 10 5 5. Nothing crossed anything."""
    factor = [1, 1, 2, 2]
    table = frame([10, 10, 5, 5.5], factor)
    assert true_on(when(of("close"), ">", 6), table, factor) == [0, 1]
    assert true_on(when(of("close"), "<", 5.2), table, factor) == [2]
    assert true_on(when(of("close"), ">", of("close", offset=1)), table, factor) == [3], "5 after a split is not below 10"
    assert true_on(when(of("close"), "cross_below", 6), table, factor) == [], "yesterday's 10 is 5 today: it was below already"
    assert true_on(when(of("close"), "cross_above", 5.2), table, factor) == [3]


def test_volumes_are_counted_in_the_shares_of_their_day():
    shares = [1, 1, 2, 2]
    table = frame([10, 10, 5, 5], shares, volume=np.array([100, 100, 200, 500]) / shares)
    assert true_on(when(of("volume"), ">", 150), table, shares, shares) == [2, 3]
    assert true_on(when(of("volume"), ">", of("volume", offset=1)), table, shares, shares) == [3]


def test_equal_means_equal_also_for_a_macd_of_an_expensive_stock():
    flat = frame([1500.1] * 80)
    for op in (">", "<", "cross_above", "cross_below"):
        assert true_on(when(of("macd_dif"), op, of("macd_dea")), flat) == []
    assert true_on(when(of("macd_dif"), ">=", 0), flat) == list(range(80))
    assert true_on(when(of("close"), ">", of("sma", 10)), frame([0.1 + 0.2, 0.3] * 20)) == []


def test_conditions_are_counted_for_the_question_why_nothing_was_bought():
    spec = normalize_spec(rule({"all": [when(of("close"), ">", 2), when(of("close"), "cross_above", 2)]}, when(of("close"), "<", 2)))
    rows = rules.rule_conditions(frame([1, 2, 3, 2, 3, 3]), spec, first=1)
    assert [(row["label"], row["true_days"], row["days"]) for row in rows] == [
        ("买入条件 1：收盘价大于 2", 3, 5), ("买入条件 2：收盘价上穿 2", 2, 5), ("卖出条件 1：收盘价小于 2", 0, 5)]


def test_lines_are_listed_once_in_the_prices_of_their_day():
    factor = [1, 1, 2, 2]
    rows = rules.rule_indicators(frame([10, 10, 5, 5.5], factor), normalize_spec(rule(when(of("close"), ">", of("sma", 2)), when(of("close"), "<", of("sma", 2, times=.9)))), factor)
    assert [(row["key"], row["label"], row["pane"], row["scale"], row["values"]) for row in rows] == [("sma_2", "SMA 2", "price", "price", [None, 10, 5, 5.25])]


# -- parameters ------------------------------------------------------------------ #

def test_every_number_is_a_parameter_with_its_place():
    spec = normalize_spec(rule({"all": [ABOVE, when(of("rsi", 14, offset=2), "<", 30)]}, when(of("macd_dif"), "<", 0), stop_pct=8, max_hold_days=20))
    params = {row["key"]: row for row in rule_params(spec)}
    assert list(params) == ["/entry/all/0/right/period", "/entry/all/1/left/period", "/entry/all/1/left/offset", "/entry/all/1/right",
                            "/exits/0/left/args/fast", "/exits/0/left/args/slow", "/exits/0/left/args/signal", "/exits/0/right",
                            "/stop_pct", "/max_hold_days", "/position_pct"]
    assert params["/entry/all/0/right/period"] == {"key": "/entry/all/0/right/period", "label": "买入条件 1 · 均线天数", "type": "integer", "unit": "日",
                                                   "default": 20, "min": 1, "max": 1000, "step": 1, "choices": None}
    changed = with_params(spec, {"/entry/all/0/right/period": 30, "/entry/all/1/right": 25, "/stop_pct": 0})
    assert changed["entry"]["all"][0]["right"]["period"] == 30 and changed["entry"]["all"][1]["right"] == 25 and changed["stop_pct"] is None
    assert spec["entry"]["all"][0]["right"]["period"] == 20, "the rule itself is not changed"


def test_wrong_parameters_name_their_place():
    spec = normalize_spec(rule())
    with pytest.raises(RuleError, match="这条规则没有参数 /entry/left/period"):
        with_params(spec, {"/entry/left/period": 5})
    with pytest.raises(RuleError) as caught:
        with_params(spec, {"/entry/right/period": 0})
    assert caught.value.problem["path"] == "/entry/right/period"


# -- the sentence -------------------------------------------------------------------- #

@pytest.mark.parametrize("spec, words", [
    ({"version": 2, "entry": {"rule": "always"}, "exits": []}, "第一个能成交的交易日买入；一直拿到最后。"),
    ({"version": 2, "entry_date": "2024-3-1", "exits": [], "target_pct": 20}, "2024-03-01 起第一个能成交的交易日买入；赚 20% 止盈。"),
    (rule(when(of("rsi", 14), "<", 30), when(of("rsi", 14), ">", 70), max_hold_days=20),
     "14 日 RSI 小于 30 时买入；14 日 RSI 大于 70 时卖出；持有满 20 个交易日卖出。"),
    (rule({"any": [when(of("close"), ">", of("highest", 20)), {"all": [when(of("change_pct", 5), ">", 10), when(of("macd_hist"), ">", 0)]}]}, cooldown_days=3),
     "收盘价大于前 20 日最高价，或者（5 日涨跌幅大于 10%，并且 MACD 柱大于 0）时买入；收盘价小于 20 日均线时卖出；卖出后过 3 个交易日才再买。"),
    (rule(when(of("close", offset=1), ">=", of("boll_upper", args={"period": 20, "width": 3}))),
     "1 天前的收盘价不低于布林带上轨（20/3）时买入；收盘价小于 20 日均线时卖出。"),
])
def test_a_rule_in_one_sentence(spec, words):
    assert describe(spec) == words
    assert english(describe(spec)).isascii() and english(describe(spec)).startswith("Buy ")


def test_warmup_covers_the_longest_look_back():
    needed = lambda entry: warmup_bars(normalize_spec(rule(entry, when(of("close"), "<", 1))))                       # noqa: E731
    assert needed(when(of("close"), ">", 5)) == 1, "the bar the first decision is made on"
    assert needed(when(of("close", offset=10), ">", 5)) == 15
    assert needed(when(of("ema", 20), ">", 5)) == math.ceil(3.5 * 20) + 5
    assert needed(when(of("rsi", 14, offset=2), ">", 5)) == 7 * 14 + 2 + 5
    assert needed(when(of("macd_dea"), ">", 5)) == math.ceil(3.5 * 26 + 3.5 * 9) + 5


def test_an_evaluation_never_looks_ahead():
    table = prices(260, 4)
    entry = {"any": [when(of("macd_dif"), "cross_above", of("macd_dea")), {"all": [when(of("close"), ">", of("highest", 20)), when(of("kdj_k"), "<", 90)]},
                     when(of("volume"), ">", of("volume_sma", 20, times=2, offset=3))]}
    whole = rule_signal(table, normalize_spec(rule(entry))["entry"])
    assert whole.sum() > 5
    for cut in (60, 150, 201):
        np.testing.assert_array_equal(rule_signal(table.iloc[:cut], normalize_spec(rule(entry))["entry"]), whole[:cut])
