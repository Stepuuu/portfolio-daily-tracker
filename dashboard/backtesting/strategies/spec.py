"""
规则策略的 spec: 格式, 校验, 信号, 一句话说明, 参数和对应的代码 (执行它的是 strategies/rules.py 的 RuleStrategy)

一个小的、可 JSON 序列化的 spec 决定全部行为, 所以一次回测的策略可以原样存进
运行记录里重放. 不写 Python 也能用: 预设 (backtesting/presets.py) 只是替用户把
几个数字填进 spec.

spec 格式 (所有百分数都是"百分之几", 8 表示 8%):

    {
      "version": 2,
      "name": "站上均线且放量",
      "entry": {"rule": "always"}                        # 第一根可交易 bar 买入, 只买一次
             | 条件,
      "exits": [ 条件, ... ],                             # 任一条成立即卖出 (可为空)
      "position_pct": 100,        # 用权益的百分之几买入, 受手数和可用现金约束
      "stop_pct": 8,              # 从买入价下跌 8% 止损 (盘中触发, 可选)
      "target_pct": 20,           # 从买入价上涨 20% 止盈 (盘中触发, 可选)
      "trailing_pct": 10,         # 从买入后最高价回落 10% 离场 (盘中触发, 可选)
      "max_hold_days": 20,        # 买入成交日算第 0 天, 第 N 天收盘后决定卖出 (可选)
      "cooldown_days": 5,         # 清仓成交日算第 0 天, 第 N 天收盘起才再决定买入 (可选, 仅版本 2)
      "entry_date": "2024-03-01"  # 可选: 在该日期当天或之后第一根可交易 bar 买入, 之后只管理离场
    }

    条件 = {"rule": "compare", "left": X, "op": 符号, "right": X 或 数字}
         | {"all": [条件, ...]} | {"any": [条件, ...]}      # 全部满足 / 任一满足, 最多套三层 (仅版本 2)
    符号 = > < >= <= cross_above cross_below                # 上穿: 今天大于, 前一根不大于 (仅版本 2)
    X    = {"indicator": "sma", "period": 20}               # 一个数字的指标
         | {"indicator": "macd_dif", "args": {"fast": 12, "slow": 26, "signal": 9}}     # 几个数字的指标 (仅版本 2)
           再加 "offset": n (n 根 bar 之前的值) 和 "times": k (乘以 k) (仅版本 2)

指标、公式和单位都在 strategies/indicators.py. 之前 N 天的最高/最低 (highest_close, lowest, ...) 不含当前这根 bar,
所以 `收盘 > highest_close(20)` 就是收盘创 20 日新高. 版本 1 只有 close sma ema rsi highest_close lowest_close 六个指标和前四个
符号, 存过的运行记录都是版本 1; 它的写法和结果在版本 2 里完全一样.

价格口径: 第 t 根 bar 上看到的历史价格和均线都折算成 t 当天的价格 (除权之后不会错位), 数字也按当天的价格比较.
差别小于十亿分之一的两个数算相等 (indicators.above).

规则里的数字就是它的参数, 名字是它在 spec 里的位置 (JSON pointer): "/entry/all/0/right/period".
"""
from __future__ import annotations

import copy
import json
import math
import numbers
import re
from datetime import date
from typing import Any, Dict, Iterator, List, Mapping, Optional, Tuple

import numpy as np
import pandas as pd

from backtesting.contracts import StrategyError, problem_record
from backtesting.strategies import indicators
from backtesting.strategies.indicators import INDICATORS, MAX_PERIOD
from core.texts import msg

SPEC_VERSION = 2

EXIT_REASON_LABELS = {
    "signal": "信号",
    "stop": "止损",
    "target": "止盈",
    "trailing": "回落",
    "max_hold": "到期",
    "end_mark": "期末估值",
}

COMPARISONS = (">", "<", ">=", "<=")
CROSSES = ("cross_above", "cross_below")
OPERATORS = COMPARISONS + CROSSES
RULE_NAMES = ("always", "compare")
MAX_DEPTH = 3                  # groups inside groups
MAX_CONDITIONS = 50
#: What version 1 knows; anything else needs version 2.
_FIRST = ("close", "sma", "ema", "rsi", "highest_close", "lowest_close")

_TOP_KEYS = {"version", "entry", "exits", "position_pct", "stop_pct", "target_pct", "trailing_pct",
             "max_hold_days", "cooldown_days", "entry_date",
             "preset", "name", "params"}          # the last three are informational (the run manifest)


class RuleError(StrategyError, ValueError):
    """A spec that cannot be run. ``problem["path"]`` is the JSON pointer of the wrong part."""

    kind = "rule"


# ---------------------------------------------------------------------- #
#  spec validation
# ---------------------------------------------------------------------- #

def _is_number(value) -> bool:
    return isinstance(value, numbers.Real) and not isinstance(value, bool) and math.isfinite(float(value))


def _num(value, what: str) -> float:
    if not _is_number(value):
        raise ValueError(msg("{what}应为数字, 收到 {value}", what=what, value=f"{value!r}"))
    return float(value)


def _int(value, what: str, low: int, high: int) -> int:
    number = _num(value, what)
    if number != int(number):
        raise ValueError(msg("{what}应为整数, 收到 {value}", what=what, value=f"{value!r}"))
    if not low <= number <= high:
        raise ValueError(msg("{what}要在 {low} 到 {high} 之间，现在是 {value}", what=what, low=low, high=high, value=f"{value!r}"))
    return int(number)


def _optional_pct(spec: Mapping[str, Any], key: str, label: str, high: float) -> Optional[float]:
    value = spec.get(key)
    if value is None:
        return None
    number = _num(value, label)
    if number == 0:
        return None                     # 0 means "off", the same as leaving it out
    if not 0 < number < high:
        raise ValueError(msg("{what}应大于 0 且小于 {high}, 收到 {value}", what=label, high=f"{high:g}", value=f"{value!r}"))
    return number


_DATE_TEXT = re.compile(r"\s*(\d{4})-(\d{1,2})-(\d{1,2})(?:[T ](\d{1,2}):(\d{2})(?::(\d{2})(?:\.\d{1,9})?)?)?\s*")
ENTRY_DATE_RANGE = (date(1900, 1, 1), date(2200, 12, 31))


def parse_entry_date(value) -> Optional[str]:
    """A buy date as YYYY-MM-DD, or None for no date (None or "").

    Accepted: a string YYYY-MM-DD, where month and day may have one digit (2024-1-2),
    optionally followed by a time of day (T or a space, then HH:MM[:SS[.fraction]]),
    which is dropped: a daily backtest buys on the first bar on or after that day.
    Refused with a ValueError: other orders (1/2/2024 is ambiguous), words (today,
    which changes with the day it is read), numbers, impossible dates, and dates
    outside 1900-01-01 .. 2200-12-31.
    """
    if value is None or value == "":
        return None
    match = _DATE_TEXT.fullmatch(value) if isinstance(value, str) else None
    if match is None:
        raise ValueError(msg("买入日期格式不对, 应为 YYYY-MM-DD, 收到 {value}", value=f"{value!r}"))
    year, month, day, hour, minute, second = match.groups()
    try:
        parsed = date(int(year), int(month), int(day))
        if hour is not None and not (int(hour) < 24 and int(minute) < 60 and int(second or 0) < 60):
            raise ValueError
    except ValueError:
        raise ValueError(msg("买入日期不存在, 应为 YYYY-MM-DD, 收到 {value}", value=f"{value!r}")) from None
    low, high = ENTRY_DATE_RANGE
    if not low <= parsed <= high:
        raise ValueError(msg("买入日期应在 {low} 到 {high} 之间, 收到 {value}", low=low, high=high, value=f"{value!r}"))
    return parsed.isoformat()


def _entry_date(value) -> Optional[str]:
    return parse_entry_date(value)


def _at(path: str, key: Any) -> str:
    return f"{path}/{str(key).replace('~', '~0').replace('/', '~1')}"


def _listed(names) -> str:
    return ", ".join(map(str, names))


class _Reader:
    """Reads a spec and notes every mistake with its place, so that a form can mark all of them at once."""

    def __init__(self):
        self.problems: List[Dict[str, Any]] = []
        self.conditions = 0
        self.modern: Optional[Tuple[str, str]] = None        # (path, what) of the first thing version 1 does not have

    def wrong(self, path: str, message: str, hint: Optional[str] = None) -> None:
        self.problems.append(problem_record(message, kind="rule", path=path, hint=hint))

    def needs_two(self, path: str, what: str) -> None:
        self.modern = self.modern or (path, what)

    def tried(self, path: str, read, *args):
        try:
            return read(*args)
        except ValueError as error:
            self.wrong(path, error.args[0])
            return None

    def fields(self, value: Mapping[str, Any], path: str, known) -> None:
        for key in value:
            if key not in known:
                self.wrong(_at(path, key), msg("{what}有未知的字段: {fields}", what=_place(path), fields=key),
                           msg("可以写的字段: {known}", known=_listed(sorted(known))))

    # -- parts ---------------------------------------------------------- #

    def operand(self, value: Any, path: str) -> Any:
        if _is_number(value):
            return float(value)
        if not isinstance(value, dict):
            self.wrong(path, msg("{what}应是指标或数字, 收到 {value}", what=_place(path), value=f"{value!r}"),
                       msg('指标这样写: {"indicator": "sma", "period": 20}'))
            return None
        name = value.get("indicator")
        if not isinstance(name, str) or name not in INDICATORS:
            self.wrong(_at(path, "indicator"), msg("未知的指标 {name}; 可用的指标: {known}", name=f"{name!r}", known=_listed(INDICATORS)))
            return None
        item, out = INDICATORS[name], {"indicator": name}
        if name not in _FIRST:
            self.needs_two(_at(path, "indicator"), name)
        own = {"period"} if item.single else {"args"} if item.args else set()
        if not own and "period" in value:
            self.wrong(_at(path, "period"), msg("指标 {name} 没有周期参数", name=name))
        self.fields(value, path, {"indicator", "offset", "times", *own} | ({"period"} if not own else set()))
        if item.single:
            arg = item.args[0]
            out["period"] = self.tried(_at(path, "period"), _int, value.get("period"), arg.full, int(arg.min), int(arg.max))
        elif item.args:
            out["args"] = self.numbers(item, value.get("args"), _at(path, "args"))
        if value.get("offset") not in (None, 0):
            self.needs_two(_at(path, "offset"), "offset")
            out["offset"] = self.tried(_at(path, "offset"), _int, value["offset"], msg("往前几天 offset"), 0, MAX_PERIOD)
        if value.get("times") is not None:
            self.needs_two(_at(path, "times"), "times")
            times = self.tried(_at(path, "times"), _num, value["times"], msg("倍数 times"))
            if times is not None and not 0 < times <= 1e6:
                self.wrong(_at(path, "times"), msg("倍数 times 应大于 0, 收到 {value}", value=f"{value['times']!r}"))
            elif times != 1:
                out["times"] = times
        return out

    def numbers(self, item: indicators.Indicator, given: Any, path: str) -> Dict[str, Any]:
        if given is None:
            given = {}
        if not isinstance(given, dict):
            self.wrong(path, msg("指标 {name} 的 args 应是 {known} 这几个数字", name=item.id, known=_listed(arg.key for arg in item.args)))
            return {}
        self.fields(given, path, {arg.key for arg in item.args})
        out = {}
        for arg in item.args:
            value, at, what = given.get(arg.key, arg.default), _at(path, arg.key), arg.full
            if arg.whole:
                out[arg.key] = self.tried(at, _int, value, what, int(arg.min), int(arg.max))
                continue
            number = self.tried(at, _num, value, what)
            if number is not None and not arg.min <= number <= arg.max:
                self.wrong(at, msg("{what}要在 {low} 到 {high} 之间，现在是 {value}", what=what, low=f"{arg.min:g}", high=f"{arg.max:g}",
                                   value=f"{value!r}"))
            out[arg.key] = number
        return out

    def node(self, value: Any, path: str, allow_always: bool = False, depth: int = 0) -> Any:
        if not isinstance(value, dict):
            self.wrong(path, msg("{what}应是一个规则, 收到 {value}", what=_place(path), value=f"{value!r}"))
            return None
        groups = [key for key in ("all", "any") if key in value]
        if groups and "rule" not in value:
            return self.group(value, groups[0], path, depth)
        name = value.get("rule")
        if name not in RULE_NAMES:
            self.wrong(_at(path, "rule"), msg("未知的规则 {name}; 可用的规则: {known}", name=f"{name!r}", known=_listed(RULE_NAMES)),
                       msg("几个条件一起用时写 {\"all\": [...]}（全部满足）或 {\"any\": [...]}（任一满足）"))
            return None
        if name == "always":
            if not allow_always or depth:
                self.wrong(path, msg("规则 always (第一根可交易 bar 就买) 只能用作入场规则"))
            elif set(value) - {"rule"}:
                self.wrong(path, msg("规则 always 没有其他参数"))
            return {"rule": "always"}
        self.conditions += 1
        if self.conditions == MAX_CONDITIONS + 1:
            self.wrong(path, msg("条件太多了, 最多 {limit} 条", limit=MAX_CONDITIONS))
        self.fields(value, path, {"rule", "left", "op", "right"})
        op = value.get("op")
        if op not in OPERATORS:
            self.wrong(_at(path, "op"), msg("未知的比较符号 {op}; 可用: {known}", op=f"{op!r}", known=" ".join(OPERATORS)))
        elif op in CROSSES:
            self.needs_two(_at(path, "op"), op)
        left, right = self.operand(value.get("left"), _at(path, "left")), self.operand(value.get("right"), _at(path, "right"))
        if isinstance(left, float) and isinstance(right, float):
            self.wrong(path, msg("{what}至少要有一侧是指标", what=_place(path)))
        return {"rule": "compare", "left": left, "op": op, "right": right}

    def group(self, value: Mapping[str, Any], key: str, path: str, depth: int) -> Any:
        self.needs_two(path, key)
        self.fields(value, path, {key})
        members, at = value[key], _at(path, key)
        if not isinstance(members, (list, tuple)) or not members:
            self.wrong(at, msg("{key} 里要有至少一个条件", key=key))
            return None
        if depth >= MAX_DEPTH:
            self.wrong(path, msg("条件最多套 {limit} 层", limit=MAX_DEPTH))
            return None
        return {key: [self.node(item, _at(at, number), depth=depth + 1) for number, item in enumerate(members)]}

    # -- the whole ------------------------------------------------------ #

    def spec(self, spec: Any) -> Optional[Dict[str, Any]]:
        if not isinstance(spec, dict):
            self.wrong("", msg("策略规则 spec 应是一个字典"))
            return None
        self.fields(spec, "", _TOP_KEYS)
        version = spec.get("version")
        if version is not None and (isinstance(version, bool) or version not in (1, SPEC_VERSION)):
            self.wrong("/version", msg("不支持的 spec 版本 {version} (当前 {current})", version=f"{version!r}", current=SPEC_VERSION))
            version = None

        entry_date = self.tried("/entry_date", _entry_date, spec.get("entry_date"))
        entry, dated = spec.get("entry"), spec.get("entry_date") not in (None, "")
        if dated:
            if entry not in (None, {"rule": "always"}):
                self.wrong("/entry", msg("设了买入日期就不能再设入场规则 (到那天直接买入)"))
            entry = {"rule": "always"}
        elif entry is None:
            self.wrong("/entry", msg("缺少入场规则 entry (或买入日期 entry_date)"))
        else:
            entry = self.node(entry, "/entry", allow_always=True)

        exits, listed = [], spec.get("exits") or []
        if isinstance(listed, (list, tuple)):
            exits = [self.node(item, f"/exits/{number}") for number, item in enumerate(listed)]
        else:
            self.wrong("/exits", msg("exits 应是规则列表"))

        size = self.tried("/position_pct", _num, 100 if spec.get("position_pct") is None else spec["position_pct"],
                          msg("仓位比例 position_pct"))
        if size is not None and not 0 < size <= 100:
            self.wrong("/position_pct", msg("仓位比例 position_pct 应在 0 到 100 之间 (不含 0), 收到 {value}", value=f"{size:g}"))

        def days(key: str, label: str) -> Optional[int]:
            return None if spec.get(key) in (None, 0) else self.tried(f"/{key}", _int, spec[key], label, 1, 5000)

        out: Dict[str, Any] = {
            "version": version,
            "entry": entry,
            "exits": exits,
            "position_pct": size,
            "stop_pct": self.tried("/stop_pct", _optional_pct, spec, "stop_pct", msg("止损 stop_pct"), 100),
            "target_pct": self.tried("/target_pct", _optional_pct, spec, "target_pct", msg("止盈 target_pct"), 10_000),
            "trailing_pct": self.tried("/trailing_pct", _optional_pct, spec, "trailing_pct", msg("回落 trailing_pct"), 100),
            "max_hold_days": days("max_hold_days", msg("最长持有天数 max_hold_days")),
            "entry_date": entry_date,
        }
        cooldown = days("cooldown_days", msg("卖出后隔几天再买 cooldown_days"))
        if cooldown is not None:
            self.needs_two("/cooldown_days", "cooldown_days")
        if version == 1 and self.modern:
            self.wrong(self.modern[0], msg("版本 1 的规则没有 {what}", what=self.modern[1]), msg('把 "version" 改成 2'))
        out["version"] = version or (SPEC_VERSION if self.modern else 1)
        if out["version"] != 1:
            out["cooldown_days"] = cooldown
        for key in ("preset", "name", "params"):
            if key in spec:
                out[key] = copy.deepcopy(spec[key])
        return out


def _place(path: str) -> str:
    """What a pointer means, for a sentence: 入场规则, 离场规则 2, 入场规则的 left."""
    parts = path.split("/")[1:]
    if not parts:
        return msg("规则")
    whole = msg("入场规则") if parts[0] == "entry" else msg("离场规则 {number}", number=int(parts[1]) + 1) \
        if parts[0] == "exits" and len(parts) > 1 else None
    if whole is None:
        return path
    side = next((part for part in parts if part in ("left", "right")), None)
    return whole if side is None else msg("{whole}的 {side}", whole=whole, side=side)


def check_spec(spec: Any) -> Tuple[Optional[Dict[str, Any]], List[Dict[str, Any]]]:
    """(the normalised spec or None, every problem): errors first, then warnings about conditions that cannot be meant so."""
    reader = _Reader()
    out = reader.spec(spec)
    if reader.problems:
        return None, reader.problems
    return out, spec_warnings(out)


def normalize_spec(spec: Any) -> Dict[str, Any]:
    """Validate a spec and return it fully resolved (every key present, plain JSON types). Normalising twice changes nothing.

    A spec without "version" is version 1 as long as version 1 can say it, so saved runs stay as they are.
    Raises RuleError (a ValueError with the place in ``problem["path"]``) for the first mistake; ``check_spec`` gives all."""
    out, problems = check_spec(spec)
    if out is None:
        first = problems[0]
        raise RuleError(first["message"], hint=first["hint"], path=first["path"])
    return out


def compact_spec(spec: Mapping[str, Any]) -> Dict[str, Any]:
    """A normalised spec as a file and the page keep it: what is off is left out."""
    return {key: copy.deepcopy(value) for key, value in spec.items() if value is not None}


# ---------------------------------------------------------------------- #
#  walking over a spec
# ---------------------------------------------------------------------- #

def leaves(node: Any, path: str = "") -> Iterator[Tuple[str, Dict[str, Any]]]:
    """(pointer, condition) of every comparison in a rule, in reading order."""
    if not isinstance(node, dict):
        return
    for key in ("all", "any"):
        for number, item in enumerate(node.get(key) or ()):
            yield from leaves(item, f"{path}/{key}/{number}")
    if node.get("rule") == "compare":
        yield path, node


def conditions(spec: Mapping[str, Any]) -> Iterator[Tuple[str, str, Dict[str, Any]]]:
    """(pointer, its name such as 买入条件 1, condition) of the whole spec."""
    for number, (path, item) in enumerate(leaves(spec.get("entry"), "/entry"), 1):
        yield path, msg("买入条件 {number}", number=number), item
    listed = [found for at, rule in enumerate(spec.get("exits") or ()) for found in leaves(rule, f"/exits/{at}")]
    for number, (path, item) in enumerate(listed, 1):
        yield path, msg("卖出条件 {number}", number=number), item


def _operands(spec: Mapping[str, Any]) -> Iterator[Tuple[str, Dict[str, Any], str]]:
    """(pointer, operand, op) of every indicator in the spec."""
    for path, _, item in conditions(spec):
        for side in ("left", "right"):
            if isinstance(item[side], dict):
                yield f"{path}/{side}", item[side], item["op"]


def args_of(operand: Mapping[str, Any]) -> Dict[str, float]:
    """The numbers of an operand's indicator."""
    item = INDICATORS[operand["indicator"]]
    return indicators.args_of(item, {"period": operand["period"]} if item.single and "period" in operand else operand.get("args"))


# ---------------------------------------------------------------------- #
#  indicators and rules -> boolean arrays (computed once)
# ---------------------------------------------------------------------- #

def indicator_series(df: pd.DataFrame, operand: Mapping[str, Any]) -> pd.Series:
    """One indicator over the whole frame, on the frame's own scale and without offset and times. The value on
    bar t uses bars <= t only (highest / lowest ones use bars < t)."""
    item = INDICATORS.get(operand["indicator"])
    if item is None:
        raise ValueError(f"unknown indicator {operand['indicator']!r}")          # unreachable after normalize_spec
    return item.make(df, **args_of(operand))


class _Table:
    """The bars of one evaluation, with every indicator worked out once."""

    def __init__(self, df: pd.DataFrame, factor=None, share_factor=None):
        self.df, self.length = df, len(df)
        self.factor, self.share_factor = indicators.factors_of(factor, share_factor, len(df))
        self._done: Dict[str, np.ndarray] = {}

    def seen(self, operand: Any, back: int = 0) -> np.ndarray:
        """What every bar sees of an operand as it was ``back`` bars before (its offset and times included)."""
        if not isinstance(operand, dict):
            return np.full(self.length, float(operand))
        item, args = INDICATORS[operand["indicator"]], args_of(operand)
        key = item.key(args)
        if key not in self._done:
            self._done[key] = item.make(self.df, **args).to_numpy(dtype=float)
        values = indicators.as_of(self._done[key], item.scale, self.factor, self.share_factor, back + operand.get("offset", 0))
        return values * operand.get("times", 1)

    def unit(self, rule: Mapping[str, Any], back: int = 0) -> Any:
        """What "equal" is measured against: the close for differences of prices, else 1 (indicators.above)."""
        sides = [side for side in (rule["left"], rule["right"]) if isinstance(side, dict)]
        return self.seen({"indicator": "close"}, back) if any(INDICATORS[side["indicator"]].difference for side in sides) else 1.0

    def signal(self, node: Mapping[str, Any]) -> np.ndarray:
        for key, joined in (("all", np.logical_and), ("any", np.logical_or)):
            if key in node:
                return np.asarray(joined.reduce([self.signal(item) for item in node[key]]), dtype=bool)
        if node["rule"] == "always":
            return np.ones(self.length, dtype=bool)
        left, right, op = self.seen(node["left"]), self.seen(node["right"]), node["op"]
        if op in COMPARISONS:
            return np.asarray(indicators.compare(left, op, right, self.unit(node)), dtype=bool)
        now, before = (">", "<=") if op == "cross_above" else ("<", ">=")
        return np.asarray(indicators.compare(left, now, right, self.unit(node))
                          & indicators.compare(self.seen(node["left"], 1), before, self.seen(node["right"], 1), self.unit(node, 1)),
                          dtype=bool)


def rule_signal(df: pd.DataFrame, rule: Mapping[str, Any], factor=None, share_factor=None) -> np.ndarray:
    """Boolean array: the rule (or group) is true at the close of each bar. A value without enough history makes its comparison
    False.

    ``df``: open high low close times the growth factor F, volume divided by the share factor S, amount as traded; ``factor`` and
    ``share_factor`` are F and S of the same bars. Bar t then compares what it saw: prices in its own prices, volumes in its
    own shares, older values and yesterday's side of a cross too. Without factors the frame is taken as it is."""
    return _Table(df, factor, share_factor).signal(rule)


def rule_conditions(df: pd.DataFrame, spec: Mapping[str, Any], factor=None, share_factor=None, first: int = 0) -> List[Dict[str, Any]]:
    """On how many bars from row ``first`` on each condition was true, for "why no trade": rows of RunRecord.conditions."""
    table = _Table(df, factor, share_factor)
    return [{"label": msg("{name}：{text}", name=name, text=_condition_text(item)),
             "true_days": int(table.signal(item)[first:].sum()), "days": max(len(df) - first, 0)}
            for _, name, item in conditions(spec)]


def rule_indicators(df: pd.DataFrame, spec: Mapping[str, Any], factor=None, share_factor=None) -> List[Dict[str, Any]]:
    """The lines a rule reads, each once, in the prices of their own day: rows of RunRecord.indicators."""
    table, out = _Table(df, factor, share_factor), {}
    for _, operand, _ in _operands(spec):
        item, args = INDICATORS[operand["indicator"]], args_of(operand)
        if item.args and item.key(args) not in out:
            out[item.key(args)] = indicators.line(item, args, table.seen({**operand, "offset": 0, "times": 1}))
    return list(out.values())


# ---------------------------------------------------------------------- #
#  what a spec needs and does
# ---------------------------------------------------------------------- #

def warmup_bars(spec: Mapping[str, Any]) -> int:
    """Bars to load before the first decision so that every indicator of the (normalised) spec is there and has forgotten
    where it began; at least 1, the bar the first decision is made on."""
    needs = [INDICATORS[operand["indicator"]].lookback(args_of(operand)) + operand.get("offset", 0) + (op in CROSSES)
             for _, operand, op in _operands(spec)]
    longest = max(needs, default=0)
    return math.ceil(longest) + 5 if longest else 1


def uses_indicators(spec: Mapping[str, Any]) -> bool:
    """True when a rule of the (normalised) spec reads something from before the present bar, i.e.
    needs bars before the first tradable one; entry "always", a buy date, fixed price
    levels and stop / target / trailing / max-hold exits need none."""
    return warmup_bars(spec) > 1


def single_entry(spec: Mapping[str, Any]) -> bool:
    """True when the spec buys at most once (entry "always" or a buy date): at most one round trip."""
    return (spec.get("entry") or {}).get("rule") == "always"


def holds_to_end(spec: Mapping[str, Any]) -> bool:
    """True for plain buy and hold: buy on the first tradable bar and never sell
    (no exits, stop, target, trailing line, holding limit or buy date) - nothing to tune."""
    return single_entry(spec) and not spec.get("exits") and not spec.get("entry_date") and not any(
        spec.get(key) for key in ("stop_pct", "target_pct", "trailing_pct", "max_hold_days"))


def _unit_name(operand: Mapping[str, Any]) -> str:
    """The unit, and for differences of prices (MACD, ATR) that they are one."""
    item = INDICATORS[operand["indicator"]]
    return "difference" if item.difference else item.unit


def spec_warnings(spec: Mapping[str, Any]) -> List[Dict[str, Any]]:
    """Things that run but can hardly be meant: two units compared, a limit an indicator never reaches, no way out."""
    out = []

    def warn(path: str, message: str, hint: Optional[str] = None) -> None:
        out.append(problem_record(message, kind="rule", level="warning", path=path, hint=hint))

    for path, name, item in conditions(spec):
        left, right = item["left"], item["right"]
        text = _condition_text(item)
        if isinstance(left, dict) and isinstance(right, dict):
            if left == right:
                warn(path, msg("{name}两边一样：{text}", name=name, text=text))
            elif _unit_name(left) != _unit_name(right):
                warn(path, msg("{name}比较的是两种单位：{text}", name=name, text=text),
                     msg("价格和价格比，成交量和成交量比；和一个数字比也可以。"))
            continue
        operand, number = (left, right) if isinstance(left, dict) else (right, left)
        if INDICATORS[operand["indicator"]].unit == "index" and not 0 < number / operand.get("times", 1) < 100 \
                and operand["indicator"].startswith("rsi"):
            warn(path, msg("{name}：RSI 只在 0 到 100 之间，{text}", name=name, text=text))
    for path, operand, _ in _operands(spec):
        args = args_of(operand)
        if "fast" in args and args["fast"] >= args["slow"]:
            warn(f"{path}/args", msg("MACD 的快线天数 {fast} 不比慢线 {slow} 短，正负会反过来", fast=args["fast"], slow=args["slow"]))
    if not single_entry(spec) and not spec.get("exits") and not any(
            spec.get(key) for key in ("stop_pct", "target_pct", "trailing_pct", "max_hold_days")):
        warn("/exits", msg("没有卖出条件：买入以后一直拿到最后"))
    return out


# ---------------------------------------------------------------------- #
#  the numbers of a rule are its parameters
# ---------------------------------------------------------------------- #

def _param(key: str, label: str, default: Any, low, high, step, unit=None, kind: str = "number") -> Dict[str, Any]:
    return {"key": key, "label": label, "type": kind, "unit": unit, "default": default, "min": low, "max": high, "step": step,
            "choices": None}


def rule_params(spec: Mapping[str, Any]) -> List[Dict[str, Any]]:
    """The numbers of a (normalised) spec as parameters of the pages contract; ``key`` is the JSON pointer of the number."""
    out = []
    for path, name, item in conditions(spec):
        labelled = lambda what: msg("{name} · {what}", name=name, what=what)                              # noqa: E731, B023
        for side in ("left", "right"):
            operand, at = item[side], f"{path}/{side}"
            if not isinstance(operand, dict):
                out.append(_param(at, labelled(msg("比较的数值")), operand, None, None, 1))
                continue
            indicator, args = INDICATORS[operand["indicator"]], args_of(operand)
            for arg in indicator.args:
                where = f"{at}/period" if indicator.single else f"{at}/args/{arg.key}"
                out.append(_param(where, labelled(arg.full), args[arg.key], arg.min, arg.max, 1 if arg.whole else 0.1,
                                  msg("日") if arg.whole else msg("倍"), "integer" if arg.whole else "number"))
            if "offset" in operand:
                out.append(_param(f"{at}/offset", labelled(msg("往前几天")), operand["offset"], 0, MAX_PERIOD, 1, msg("日"), "integer"))
            if "times" in operand:
                out.append(_param(f"{at}/times", labelled(msg("几倍")), operand["times"], 0.01, 100, 0.1, msg("倍")))
    if spec.get("entry_date"):
        out.append(_param("/entry_date", msg("买入日期"), spec["entry_date"], None, None, None, None, "date"))
    for key, label, low, high, step, unit, kind in (
            ("stop_pct", msg("亏损多少止损（0 表示不用）"), 0, 99, 0.5, "%", "number"),
            ("target_pct", msg("盈利多少止盈（0 表示不用）"), 0, 1000, 1, "%", "number"),
            ("trailing_pct", msg("从高点回落多少离场（0 表示不用）"), 0, 99, 0.5, "%", "number"),
            ("max_hold_days", msg("最长持有（0 表示不限）"), 0, 5000, 1, msg("日"), "integer"),
            ("cooldown_days", msg("卖出后隔几天再买（0 表示不等）"), 0, 5000, 1, msg("日"), "integer"),
            ("position_pct", msg("每次用总资产的多少买入"), 1, 100, 5, "%", "number")):
        if spec.get(key) is not None:
            out.append(_param(f"/{key}", label, spec[key], low, high, step, unit, kind))
    return out


def with_params(spec: Mapping[str, Any], values: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    """The (normalised) spec with other numbers: ``{"/entry/right/period": 30}``. RuleError for a key that is no parameter of it
    or a value out of range."""
    out, known = copy.deepcopy(dict(spec)), [param["key"] for param in rule_params(spec)]
    for key, value in (values or {}).items():
        if key not in known:
            raise RuleError(msg("这条规则没有参数 {key}", key=key), path=str(key), hint=msg("可用的参数: {known}", known=_listed(known) or msg("无")))
        *parents, last = [part.replace("~1", "/").replace("~0", "~") for part in key.split("/")[1:]]
        place: Any = out
        for part in parents:
            place = place[int(part) if isinstance(place, list) else part]
        place[last] = value
    return normalize_spec(out)


# ---------------------------------------------------------------------- #
#  one sentence
# ---------------------------------------------------------------------- #

def _number(value: float) -> str:
    return f"{value:g}" if abs(value) < 1e15 and f"{value:g}".find("e") < 0 else f"{value:,.0f}"


_WIDE = re.compile("[\u2e80-\u9fff\uff00-\uffef]")


def _apart(before: str, after: str) -> Tuple[str, str]:
    """Two pieces with a space between them where Chinese meets digits or letters. English has its own spaces."""
    pad = before and after and bool(_WIDE.match(before[-1])) != bool(_WIDE.match(after[0]))
    return before, msg(" {text}", text=after) if pad else after


def _operand_text(operand: Any, percent: bool = False) -> str:
    if not isinstance(operand, dict):
        return f"{_number(operand)}%" if percent else _number(operand)
    name, args = operand["indicator"], {key: _number(value) for key, value in args_of(operand).items()}
    usual = all(value == arg.default for value, arg in zip(args_of(operand).values(), INDICATORS[name].args))
    three = "" if usual else msg("（{numbers}）", numbers="/".join(args.values()))
    text = {
        "close": lambda: msg("收盘价"), "open": lambda: msg("开盘价"), "high": lambda: msg("最高价"), "low": lambda: msg("最低价"),
        "volume": lambda: msg("成交量"), "amount": lambda: msg("成交额"),
        "sma": lambda: msg("{period} 日均线", **args), "ema": lambda: msg("{period} 日指数均线", **args),
        "rsi": lambda: msg("{period} 日 RSI", **args),
        "macd_dif": lambda: msg("MACD 的 DIF") + three, "macd_dea": lambda: msg("MACD 的 DEA") + three,
        "macd_hist": lambda: msg("MACD 柱") + three,
        "boll_upper": lambda: msg("布林带上轨") + three, "boll_mid": lambda: msg("布林带中轨") + three,
        "boll_lower": lambda: msg("布林带下轨") + three,
        "atr": lambda: msg("{period} 日 ATR", **args),
        "highest_close": lambda: msg("前 {period} 日最高收盘价", **args), "lowest_close": lambda: msg("前 {period} 日最低收盘价", **args),
        "highest": lambda: msg("前 {period} 日最高价", **args), "lowest": lambda: msg("前 {period} 日最低价", **args),
        "volume_sma": lambda: msg("{period} 日均量", **args), "change_pct": lambda: msg("{period} 日涨跌幅", **args),
        "volatility": lambda: msg("{period} 日年化波动率", **args),
        "kdj_k": lambda: msg("KDJ 的 K 值") + three, "kdj_d": lambda: msg("KDJ 的 D 值") + three,
    }[name]()
    if operand.get("offset"):
        text = msg("{days} 天前的{what}", days=operand["offset"], what=_apart("的", text)[1])
    if operand.get("times"):
        text = msg("{what}的 {times} 倍", what=text, times=_number(operand["times"]))
    return text


def _condition_text(item: Mapping[str, Any]) -> str:
    """收盘价上穿 20 日均线"""
    sides = [item["left"], item["right"]]
    percent = any(isinstance(side, dict) and INDICATORS[side["indicator"]].unit == "percent" for side in sides)
    left, right = (_operand_text(side, percent) for side in sides)
    if not _WIDE.match(left[-1]):
        left = msg("{text} ", text=left)
    right = _apart("于", right)[1]
    return {">": lambda: msg("{left}大于{right}", left=left, right=right), "<": lambda: msg("{left}小于{right}", left=left, right=right),
            ">=": lambda: msg("{left}不低于{right}", left=left, right=right),
            "<=": lambda: msg("{left}不高于{right}", left=left, right=right),
            "cross_above": lambda: msg("{left}上穿{right}", left=left, right=right),
            "cross_below": lambda: msg("{left}下穿{right}", left=left, right=right)}[item["op"]]()


def _node_text(node: Mapping[str, Any], inside: bool = False) -> str:
    for key, word in (("all", msg("，并且")), ("any", msg("，或者"))):
        if key in node:
            if len(node[key]) == 1:
                return _node_text(node[key][0], inside)
            text = _joined(word, [_node_text(item, True) for item in node[key]])
            return msg("（{text}）", text=text) if inside else text
    return _condition_text(node)


def _joined(word: str, texts: List[str]) -> str:
    return word.join([texts[0], *(_apart(word, text)[1] for text in texts[1:])])


def describe(spec: Any) -> str:
    """A spec in one sentence, a text that can be shown in Chinese and in English (core.texts):
    收盘价上穿 20 日均线时买入；收盘价下穿 20 日均线时卖出；亏 8% 止损。"""
    spec = normalize_spec(spec)
    if spec["entry_date"]:
        parts = [msg("{date} 起第一个能成交的交易日买入", date=spec["entry_date"])]
    elif single_entry(spec):
        parts = [msg("第一个能成交的交易日买入")]
    else:
        parts = [_when(_node_text(spec["entry"]), lambda text: msg("{condition}时买入", condition=text))]
    if spec["position_pct"] != 100:
        parts.append(msg("每次用总资产的 {pct}%", pct=_number(spec["position_pct"])))
    exits = [item for item in spec["exits"]]
    if exits:
        text = _node_text(exits[0]) if len(exits) == 1 else _joined(msg("，或者"), [_node_text(item, True) for item in exits])
        parts.append(_when(text, lambda text: msg("{condition}时卖出", condition=text)))
    for key, sentence in (("stop_pct", lambda pct: msg("亏 {pct}% 止损", pct=pct)), ("target_pct", lambda pct: msg("赚 {pct}% 止盈", pct=pct)),
                          ("trailing_pct", lambda pct: msg("从买入后的最高价回落 {pct}% 卖出", pct=pct)),
                          ("max_hold_days", lambda days: msg("持有满 {days} 个交易日卖出", days=days)),
                          ("cooldown_days", lambda days: msg("卖出后过 {days} 个交易日才再买", days=days))):
        if spec.get(key):
            parts.append(sentence(_number(spec[key])))
    if not exits and not any(spec.get(key) for key in ("stop_pct", "target_pct", "trailing_pct", "max_hold_days")):
        parts.append(msg("一直拿到最后"))
    return msg("；").join(parts) + msg("。")


def _when(condition: str, sentence) -> str:
    return sentence(condition if _WIDE.match(condition[-1]) else msg("{text} ", text=condition))


# ---------------------------------------------------------------------- #
#  the same rule as code
# ---------------------------------------------------------------------- #

class _Code:
    """A rule written as a class of backtesting.write. Its numbers become Params, its indicators lines made in init."""

    def __init__(self, spec: Mapping[str, Any], say):
        self.spec, self.say = spec, say
        self.labels = {param["key"]: param for param in rule_params(spec)}
        self.params: List[str] = []
        self.made: List[str] = []
        self.names: Dict[str, str] = {}                  # what is said twice -> its name
        self.taken = {"init", "next", "名称"}
        self.crosses: List[str] = []

    def name(self, wanted: str) -> str:
        found, number = wanted, 1
        while found in self.taken:
            number += 1
            found = f"{wanted}_{number}"
        self.taken.add(found)
        return found

    def param(self, key: str, wanted: str, low: Any = None, short: Optional[str] = None) -> str:
        """self.<name> of the parameter at a JSON pointer. A second one of the same kind (``wanted``) with the same number is the same
        parameter: the 20 days of 站上 and 跌破 one average are one number in code."""
        param = self.labels[key]
        default, step = param["default"], param["step"]
        same = f"{wanted}={default!r}"
        if same in self.names:
            return self.names[same]
        label_text = short if short and wanted not in self.taken else param["label"]
        name = self.name(wanted)
        whole = param["type"] == "integer"
        shown = repr(default) if param["type"] == "date" else str(int(default)) if whole else repr(float(default))
        limits = [low if low is not None else param["min"], param["max"]]
        text = [shown, *([f"{limit:g}" for limit in limits] if None not in limits else [])]
        label = json.dumps(self.say(label_text), ensure_ascii=False)
        text.append(label if None not in limits else f"label={label}")
        if step not in (None, 1):
            text.append(f"step={step:g}")
        self.params.append(f"{name} = Param({', '.join(text)})")
        self.names[same] = f"self.{name}"
        return self.names[same]

    def operand(self, value: Any, path: str, other: Any = None) -> str:
        """The expression of one side of a comparison."""
        if not isinstance(value, dict):
            about = other["indicator"] if isinstance(other, dict) else "x"
            return self.param(path, f"{about}_level")
        indicator = INDICATORS[value["indicator"]]
        times = f" * {self.param(f'{path}/times', indicator.id + '_times')}" if "times" in value else ""
        if not indicator.args:
            days = f"({self.param(f'{path}/offset', indicator.id + '_ago')})" if value.get("offset") else ""
            return f"self.data.{indicator.id}{days}{times}"
        family = indicator.id if indicator.single else indicator.id.split("_")[0]
        numbers_ = [self.param(f"{path}/period" if indicator.single else f"{path}/args/{arg.key}",
                               f"{family}_days" if arg.key in ("period", "n") else f"{family}_{arg.key}", short=arg.full) for arg in indicator.args]
        made = f"self.I.{indicator.id}({', '.join(numbers_)})"
        if value.get("offset"):
            made += f".ago({self.param(f'{path}/offset', indicator.id + '_ago')})"
        line = self.line(made, indicator.id)
        return f"{line}{times}"

    def line(self, made: str, wanted: str) -> str:
        if made not in self.names:
            name = self.name(wanted.split("_")[1] if wanted.startswith(("macd_", "kdj_")) else wanted)
            self.names[made] = f"self.{name}"
            self.made.append(f"self.{name} = {made}")
        return self.names[made]

    def side_line(self, value: Any, path: str, other: Any) -> str:
        """A side of a cross: something that knows its value of the day before, so a multiple or an older price is made a line."""
        text = self.operand(value, path, other)
        if isinstance(value, dict) and ("times" in value or value.get("offset") and not INDICATORS[value["indicator"]].args):
            text = self.line(text, value["indicator"] + "_line")
        return text

    def condition(self, item: Mapping[str, Any], path: str) -> str:
        left, right, op = item["left"], item["right"], item["op"]
        if op in CROSSES:
            if op not in self.crosses:
                self.crosses.append(op)
            return f"{op}({self.side_line(left, path + '/left', right)}, {self.side_line(right, path + '/right', left)})"
        return f"{self.operand(left, path + '/left', right)} {op} {self.operand(right, path + '/right', left)}"

    def node(self, node: Mapping[str, Any], path: str, inside: str = "") -> str:
        for key, word in (("all", "and"), ("any", "or")):
            if key in node:
                around = word if len(node[key]) > 1 else inside              # a group of one is its only part
                parts = [self.node(item, f"{path}/{key}/{number}", around) for number, item in enumerate(node[key])]
                text = f" {word} ".join(parts)
                return f"({text})" if len(parts) > 1 and inside and inside != word else text
        return self.condition(node, path)

    def written(self) -> str:
        spec = self.spec
        always = single_entry(spec)
        entry = "" if always else self.node(spec["entry"], "/entry", "and" if spec.get("cooldown_days") else "")
        exits = [self.node(rule, f"/exits/{number}", "or" if len(spec["exits"]) > 1 else "") for number, rule in enumerate(spec["exits"])]
        order = []
        if spec["position_pct"] != 100:
            order.append(f"weight={self.param('/position_pct', 'position_pct')} / 100")
        order += [f"{key}={self.param('/' + key, key)}" for key in ("stop_pct", "target_pct", "trailing_pct") if spec.get(key)]
        if always:
            order.append(f"not_before={self.param('/entry_date', 'entry_date') if spec['entry_date'] else 'self.today'}")
        buy = f"self.buy({', '.join(order)})"

        body: List[str] = []
        sell = [("self.close()", " or ".join(exits))] if exits else []
        if spec.get("max_hold_days"):
            sell.append(('self.close("max_hold")', f"self.position.days >= {self.param('/max_hold_days', 'max_hold_days', 1, msg('最长持有几个交易日'))}"))
        if always:
            body += ["if not self.bought:", f"    {buy}" + ("" if spec["entry_date"] else f"      # {self.say(msg('等到能成交的那天为止'))}")]
            lead = "elif self.position:"
        else:
            rested = f"self.bars_since_exit >= {self.param('/cooldown_days', 'cooldown_days')} and " if spec.get("cooldown_days") else ""
            lead = "if self.position:"
        if sell:
            body.append(lead)
            for number, (what, when) in enumerate(sell):
                body += [f"    {'elif' if number else 'if'} {when}:", f"        {what}"]
        if not always:
            body += [f"elif {rested}{entry}:" if sell else f"if not self.position and {rested}{'(' + entry + ')' if ' or ' in entry else entry}:", f"    {buy}"]

        title = self.say(spec.get("name") or msg("我的规则"))
        sentence = self.say(describe(spec)).replace("\\", "/").replace('"', "'")
        out = [f"from backtesting.write import {', '.join(['Strategy', *(['Param'] if self.params else []), *self.crosses])}", "", "",
               "class Rule(Strategy):", f'    """{sentence}"""', f"    名称 = {json.dumps(title, ensure_ascii=False)}"]
        out += [f"    {line}" for line in self.params]
        if self.made:
            out += ["", "    def init(self):", *[f"        {line}" for line in self.made]]
        out += ["", "    def next(self):", *[f"        {line}" for line in body]]
        return "\n".join(out) + "\n"


def to_python(spec: Any, say=str) -> str:
    """The rule as the source of a class that makes the same trades (tests/backtesting/test_spec_code.py compares them): to read, or to go on from.
    ``say`` turns its texts into the language of the reader; as they stand they are Chinese."""
    return _Code(normalize_spec(spec), say).written()


# strategies/rules.py takes these two names from here.
def _operand(value, what: str):
    return _read(lambda reader: reader.operand(value, "/entry/left"))


def _rule(value, what: str, allow_always: bool) -> Dict[str, Any]:
    return _read(lambda reader: reader.node(value, "/entry", allow_always))


def _read(part):
    reader = _Reader()
    out = part(reader)
    if reader.problems:
        raise RuleError(reader.problems[0]["message"], path=reader.problems[0]["path"])
    return out
