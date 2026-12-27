"""What an own strategy in the form of a class is written with (columns.py: the form of a function).

    from backtesting.write import Strategy, Param

    class 双均线(Strategy):
        快 = Param(10, 2, 60, "快线")
        慢 = Param(30, 5, 250, "慢线")

        def init(self):                                  # once: make the indicators
            self.fast = self.I.sma(self.快)
            self.slow = self.I.sma(self.慢)

        def next(self):                                  # after every close; orders fill at the next open
            if self.fast > self.slow and not self.position:
                self.buy(stop_pct=8)                     # the whole account, stop 8 % below the fill
            elif self.fast < self.slow:
                self.close()

Inside ``next`` every name is today's number: ``self.fast``, ``self.data.close``. ``self.fast(3)`` and ``self.data.close(3)`` are the
values of three days ago, in today's prices. There is no way to write tomorrow: ``close(-1)`` is refused.

A mistake is a StrategyError with a message and what to write instead; the child process adds the line and the day. Orders that cannot be
meant (95 for 95 %, a limit price that is not a number, an unknown keyword) are such errors, not orders that vanish.

The engine drives these classes like any other strategy (strategies/base.py). What they use of it: Strategy.buy / sell / close_position /
set_stop / set_target, ``_feed`` with whole_table() and add_indicator() / indicator(), ``log_rows`` and ``plot``.
"""
from __future__ import annotations

import difflib
import math
import numbers
import re
import sys
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Tuple

import numpy as np

from backtesting.contracts import FutureDataError, StrategyError, as_day
from backtesting.data.feed import CALENDAR_COLUMNS
from backtesting.strategies import indicators
from backtesting.strategies.base import Strategy as _Base
from backtesting.strategies.indicators import EQUAL, INDICATORS
from core.texts import msg

#: The name the code of an own strategy is compiled under: frames with it are the author's own lines.
STRATEGY_FILE = "<strategy>"


#: A function where its answer is meant.
BRACKETS = msg("函数后面少了括号，例如 self.data.history(20)[\"close\"].mean()；收盘价写 self.data.close。")


class NameMistake(StrategyError, AttributeError):
    """A name that does not exist. An AttributeError too, so hasattr() and copy work as usual."""

    kind = "name"


# ------------------------------------------------------------------ #
#  Did you mean
# ------------------------------------------------------------------ #

#: What people write out of habit from other tools, and what it is here.
HABITS: Dict[str, str] = {
    "ma": "sma", "mean": "sma", "average": "sma", "moving_average": "sma", "hhv": "highest", "llv": "lowest", "max": "highest",
    "min": "lowest", "highestclose": "highest_close", "lowestclose": "lowest_close", "roc": "change_pct", "std": "volatility",
    "bbands": "boll", "bollinger": "boll", "bollinger_bands": "boll", "vol_ma": "volume_sma", "volume_ma": "volume_sma",
    "dif": "macd_dif", "dea": "macd_dea", "hist": "macd_hist", "k": "kdj_k", "d": "kdj_d", "crossover": "cross_above",
    "cross": "cross_above", "crossup": "cross_above", "crossunder": "cross_below", "crossdown": "cross_below", "vol": "volume",
    "price": "close", "c": "close", "o": "open", "h": "high", "l": "low", "v": "volume", "adj_close": "close", "date": "today",
    "datetime": "today", "time": "today", "now": "today", "portfolio": "equity", "total_value": "equity", "value": "equity",
    "account": "equity", "balance": "cash", "size": "quantity", "shares": "quantity", "qty": "quantity", "amount_held": "quantity",
    "pos": "position", "positions": "position", "holding": "position", "sell_all": "close", "exit": "close", "clear": "close",
    "order_target_percent": "buy", "order_percent": "buy", "order": "buy", "print": "log", "params": "p", "param": "p",
    "stop": "stop_pct", "stoploss": "stop_pct", "stop_loss": "stop_pct", "sl": "stop_pct", "target": "target_pct", "tp": "target_pct",
    "take_profit": "target_pct", "takeprofit": "target_pct", "trail": "trailing_pct", "trailing": "trailing_pct",
    "trailing_stop": "trailing_pct", "side": "direction", "percent": "weight", "pct": "weight", "position_pct": "weight", "limit_price": "limit",
    "止损": "stop_pct", "止盈": "target_pct", "仓位": "weight", "数量": "quantity", "限价": "limit",
    "month_end": "last_of_month", "is_month_end": "last_of_month", "last_day_of_month": "last_of_month", "week_end": "last_of_week",
    "month_start": "first_of_month", "is_month_start": "first_of_month", "first_day_of_month": "first_of_month",
}


#: With more names than this, or longer ones, ``meant`` looks at fewer of them.
_MANY, _LONG = 400, 60


def meant(name: str, known: Iterable[str]) -> Optional[str]:
    """The known name that ``name`` is a slip of, or None."""
    name, known = str(name), sorted(set(known))
    same = {item.lower().replace("_", ""): item for item in known}
    plain = name.lower().replace("_", "")
    if plain in same:
        return same[plain]
    habit = HABITS.get(name.lower()) or HABITS.get(plain)
    if habit in known:
        return habit
    if len(name) > _LONG or len(known) > _MANY:            # comparing takes time for each pair of letters: only those that can be meant
        known = [item for item in known if len(item) <= _LONG and abs(len(item) - len(name)) <= 3][:_MANY] if len(name) <= _LONG else []
        same = {item.lower().replace("_", ""): item for item in known}
    close = difflib.get_close_matches(name, known, n=1, cutoff=0.7) or [
        same[found] for found in difflib.get_close_matches(plain, list(same), n=1, cutoff=0.75)]
    return close[0] if close else None


def did_you_mean(name: str, known: Iterable[str], shown: Callable[[str], str] = str, usual: Iterable[str] = ()) -> str:
    """The hint for a wrong name: the likely one, else the names there are."""
    known = list(known)
    found = meant(name, known)
    if found:
        return msg("是不是 {name}？", name=shown(found))
    return msg("可以写的有：{names}", names=msg("、").join([shown(item) for item in list(usual or known)[:30]]))


# ------------------------------------------------------------------ #
#  Parameters
# ------------------------------------------------------------------ #

_CHINESE_KEYS = {"默认": "default", "最小": "min", "最大": "max", "说明": "label", "名称": "label", "步长": "step", "选项": "choices",
                 "单位": "unit"}
_USAGE = msg('写成 Param(10, 2, 60, "快线")：默认值、最小、最大、名字')


class Param:
    """A number of a strategy that the page shows and the search tries: ``Param(default, min, max, label, step=None, choices=None)``.

    In a class ``self.fast`` (and always ``self.p.fast``) is the value of the run; in ``position(bars, fast=Param(...))`` the argument
    is. ``choices``: the values that can be picked, or {value: label}. A text like "2024-03-01" is a date. 参数 is the same thing,
    and its keywords may be Chinese: 参数(20, 最小=5, 最大=120, 步长=5, 说明="均线天数")."""

    def __init__(self, default: Any = None, min: Any = None, max: Any = None, label: Optional[str] = None, step: Any = None,
                 choices: Any = None, unit: Optional[str] = None, **more: Any):
        given = {"default": default, "min": min, "max": max, "label": label, "step": step, "choices": choices, "unit": unit}
        for key, value in more.items():
            if key not in _CHINESE_KEYS:
                raise StrategyError(msg("Param 没有 {key} 这一项", key=key), kind="load",
                                    hint=did_you_mean(key, [*given, *_CHINESE_KEYS]))
            given[_CHINESE_KEYS[key]] = value
        self.key: Optional[str] = None
        self.default, self.min, self.max = given["default"], given["min"], given["max"]
        self.label, self.step, self.unit = given["label"], given["step"], given["unit"]
        self.choices: Optional[List[Dict[str, Any]]] = None
        for what in ("min", "max"):
            if isinstance(getattr(self, what), str):
                raise StrategyError(msg("Param 的第 2、3 个数是最小和最大，这里写的是文字 {value}", value=repr(getattr(self, what))),
                                    kind="load", hint=_USAGE)
        if self.label is not None and not isinstance(self.label, str):
            raise StrategyError(msg("Param 的第 4 个是名字（文字），这里写的是 {value}", value=repr(self.label)), kind="load", hint=_USAGE)
        if given["choices"] is not None:
            pairs = given["choices"].items() if isinstance(given["choices"], Mapping) else [(item, str(item)) for item in given["choices"]]
            self.choices = [{"value": value, "label": str(text)} for value, text in pairs]
        self.type = self._kind()
        self._check_range()

    def _kind(self) -> str:
        value = self.default
        if self.choices is not None:
            return "choice"
        if isinstance(value, bool):
            return "boolean"
        if isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            return "date"
        if not isinstance(value, numbers.Real) or not math.isfinite(value):
            raise StrategyError(msg("Param 的默认值要是一个数字，这里是 {value}", value=repr(value)), kind="load", hint=_USAGE)
        whole = [item for item in (value, self.min, self.max, self.step) if item is not None]
        return "integer" if all(isinstance(item, numbers.Integral) for item in whole) else "number"

    def _check_range(self) -> None:
        if self.type == "choice":
            if not any(item["value"] == self.default for item in self.choices):
                raise StrategyError(msg("Param 的默认值 {value} 不在 choices 里", value=repr(self.default)), kind="load")
        elif self.type in ("integer", "number"):
            if self.min is not None and self.max is not None and self.min > self.max:
                raise StrategyError(msg("Param 的最小 {low} 比最大 {high} 还大", low=self.min, high=self.max), kind="load", hint=_USAGE)
            if self.min is not None and self.default < self.min or self.max is not None and self.default > self.max:
                raise StrategyError(msg("Param 的默认值 {value} 不在 {low} 到 {high} 之间", value=self.default, low=self._end(self.min),
                                        high=self._end(self.max)), kind="load", hint=_USAGE)

    @staticmethod
    def _end(value: Any) -> str:
        return msg("不限") if value is None else str(value)

    def __set_name__(self, owner: type, name: str) -> None:
        self.key = name

    def __get__(self, strategy: Any, owner: Optional[type] = None) -> Any:
        if strategy is None:
            return self
        return strategy.parameters[self.key]

    def describe(self, key: str) -> Dict[str, Any]:
        """As the pages contract writes a parameter."""
        choices = None if self.choices is None else [{"value": str(item["value"]), "label": item["label"]} for item in self.choices]
        return {"key": key, "label": self.label or key, "type": self.type, "unit": self.unit, "default":
                str(self.default) if self.type == "choice" else self.default, "min": self.min, "max": self.max,
                "step": self.step if self.step is not None else 1 if self.type == "integer" else None, "choices": choices}

    def value(self, key: str, given: Any) -> Any:
        """``given`` (from the page) as the value of this parameter. ValueError with a sentence when it does not fit."""
        label = self.label or key
        if self.type == "choice":
            for item in self.choices:
                if given == item["value"] or str(given) == str(item["value"]):
                    return item["value"]
            raise ValueError(msg("「{label}」只能选 {choices}, 收到 {value}", label=label, value=repr(given),
                                 choices=msg("、").join([str(item["value"]) for item in self.choices])))
        if self.type == "boolean":
            if not isinstance(given, bool):
                raise ValueError(msg("「{label}」应是 true 或 false, 收到 {value}", label=label, value=repr(given)))
            return given
        if self.type == "date":
            from backtesting.strategies.spec import parse_entry_date
            day = parse_entry_date(given)
            if day is None:
                raise ValueError(msg("「{label}」应为 YYYY-MM-DD 格式的日期, 收到 {value}{reason}", label=label, value=repr(given), reason=""))
            return day
        if isinstance(given, bool) or not isinstance(given, numbers.Real) or not math.isfinite(given):
            raise ValueError(msg("「{label}」应为数字, 收到 {value}", label=label, value=repr(given)))
        if self.type == "integer":
            if float(given) != int(given):
                raise ValueError(msg("「{label}」应为整数, 收到 {value}", label=label, value=repr(given)))
            given = int(given)
        if self.min is not None and given < self.min or self.max is not None and given > self.max:
            raise ValueError(msg("「{label}」应在 {low} 到 {high} 之间, 收到 {value}", label=label, low=self._end(self.min),
                                 high=self._end(self.max), value=given))
        return given

    def __repr__(self) -> str:
        return f"Param({self.default!r}, {self.min!r}, {self.max!r}, {self.label!r})"


参数 = Param


def resolve_params(params: Mapping[str, Param], given: Optional[Mapping[str, Any]], what: str) -> Dict[str, Any]:
    """Every parameter with its value: the given one, checked, or the default (also for None, an empty field). ValueError with a sentence."""
    given = given or {}
    for key in given:
        if key not in params:
            raise ValueError(msg("「{what}」没有参数 {key}；", what=what, key=key) + did_you_mean(key, params or [msg("无")]))
    return {key: param.default if given.get(key) is None else param.value(key, given[key]) for key, param in params.items()}


# ------------------------------------------------------------------ #
#  Numbers and lines
# ------------------------------------------------------------------ #

def back(n: Any, what: str = "close") -> int:
    """How many days back, checked: a whole number, 0 is today."""
    if isinstance(n, numbers.Real) and not isinstance(n, bool) and n < 0:
        raise FutureDataError(msg("{what}({n}) 是以后的数据，当天还不知道", what=what, n=n),
                              hint=msg("括号里是几天前：{what}(1) 是前一天，{what}(0) 或 {what} 是今天。", what=what))
    if isinstance(n, bool) or not isinstance(n, numbers.Real) or n != int(n):
        raise StrategyError(msg("{what}(…) 的括号里要写几天前，是一个整数，这里是 {value}", what=what, value=repr(n)),
                            hint=msg("例如 {what}(1) 是前一天。", what=what))
    return int(n)


def _no_brackets(what: str) -> StrategyError:
    return StrategyError(msg("{what} 后面不能用方括号", what=what),
                         hint=msg("今天的值直接写 {what}，前一天的写 {what}(1)。", what=what))


def _operand(other: Any, mine: str) -> Tuple[float, Optional[float]]:
    """(number, unit) of the other side of a comparison or sum. A clear error for what is no number."""
    if isinstance(other, Number):
        return float(other), other.unit
    if isinstance(other, Line):
        now = other.now()
        return float(now), now.unit
    if isinstance(other, (numbers.Real, np.number, np.bool_)):
        return float(other), None
    if isinstance(other, Holding):
        return float(other.quantity), None
    if callable(other) and getattr(other, "__name__", "") == "close":
        raise StrategyError(msg("self.close 是卖出，不是收盘价"), kind="name", hint=msg("收盘价写 self.data.close。"))
    if other is None:
        raise StrategyError(msg("{mine} 在和 None（没有值）比较或计算", mine=mine), hint=msg("先判断它有没有值：if x is not None and ..."))
    if isinstance(other, str):
        raise StrategyError(msg("{mine} 是一个数，不能和文字 {text} 比较或计算", mine=mine, text=repr(other)[:40]),
                            hint=msg("数字不要加引号；写日志用 self.log(\"收盘\", x)，拼接文字用 f\"收盘 {x}\"。"))
    if callable(other):
        raise StrategyError(msg("{mine} 是一个数，不能和函数比较或计算", mine=mine), hint=BRACKETS)
    raise StrategyError(msg("{mine} 是一个数，不能和 {other} 比较或计算", mine=mine, other=type(other).__name__))


class Number(float):
    """Today's value of a price or an indicator: a float that knows its earlier days (``x(1)``) and that calls two numbers which differ
    only by rounding equal (indicators.above). Sums and products of it are such numbers too."""

    __slots__ = ("line", "at", "unit")

    def __new__(cls, value: float, line: Optional["Line"] = None, unit: Optional[float] = None) -> "Number":
        self = super().__new__(cls, value)
        self.line, self.unit = line, unit
        self.at = line.desk.at if line is not None else None
        return self

    @property
    def _name(self) -> str:
        return self.line.name if self.line is not None else msg("这个数")

    def __call__(self, n: int = 0) -> "Number":
        n = back(n, self._name)
        if self.line is None:
            raise StrategyError(msg("算出来的数没有前几天的值"), hint=msg("在 init 里先算成一条线，例如 self.差 = self.快线 - self.慢线，再写 self.差(1)。"))
        if self.at != self.line.desk.at:
            raise StrategyError(msg("这是以前某一天记下的数，不能再问它的前几天"), hint=msg("直接写 {name}({n})。", name=self._name, n=n))
        return self.line.number(n)

    def __getitem__(self, item: Any) -> Any:
        raise _no_brackets(self._name)

    def _unit(self, other: Optional[float]) -> float:
        return max((item for item in (self.unit, other) if item is not None), default=1.0)

    def _above(self, other: Any, reverse: bool = False) -> bool:
        number, unit = _operand(other, self._name)
        left, right = (number, float(self)) if reverse else (float(self), number)
        return left - right > EQUAL * max(abs(left), abs(right), abs(self._unit(unit)))

    def __gt__(self, other: Any) -> bool:
        return self._above(other)

    def __lt__(self, other: Any) -> bool:
        return self._above(other, reverse=True)

    def __ge__(self, other: Any) -> bool:
        return self._known(other) and not self._above(other, reverse=True)

    def __le__(self, other: Any) -> bool:
        return self._known(other) and not self._above(other)

    def _known(self, other: Any) -> bool:
        return not math.isnan(self) and not math.isnan(_operand(other, self._name)[0])

    def __eq__(self, other: Any) -> bool:
        if not isinstance(other, (Line, Holding, numbers.Real, np.number, np.bool_)):
            return NotImplemented
        return self._known(other) and not self._above(other) and not self._above(other, reverse=True)

    def __ne__(self, other: Any) -> bool:
        return not self == other

    __hash__ = float.__hash__

    def __str__(self) -> str:
        return repr(round(float(self), 4))

    def __repr__(self) -> str:
        return float.__repr__(self)

    def __reduce__(self):
        return float, (float(self),)


def _number_sums() -> None:
    def make(name: str, reverse: bool):
        plain = getattr(float, name)

        def worked_out(self, other):
            number, unit = _operand(other, self._name)
            keep = unit if self.unit is None else self.unit
            # A sum stays in its unit, and so does a multiple by a plain number; a ratio of two values has none.
            stays = name.strip("_").lstrip("r") in ("add", "sub") or unit is None and not isinstance(other, (Number, Line))
            return Number(plain(float(self), number), unit=keep if stays else None)
        worked_out.__name__ = name
        return worked_out
    for name in ("add", "sub", "mul", "truediv", "floordiv", "mod", "pow"):
        for reverse in (False, True):
            own = f"__{'r' if reverse else ''}{name}__"
            setattr(Number, own, make(own, reverse))
    for name in ("__neg__", "__pos__", "__abs__"):
        setattr(Number, name, (lambda plain: lambda self: Number(plain(self), unit=self.unit))(getattr(float, name)))


_number_sums()


class Line:
    """An indicator or a price over all days. In ``init`` lines are made and combined; in ``next`` a line is today's Number."""

    def __init__(self, desk: "Desk", read: Callable[[int], float], name: str, *, values: Optional[np.ndarray] = None,
                 scale: str = "none", difference: bool = False, needs: float = 0):
        self.desk, self.read, self.name = desk, read, name
        self.values, self.scale = values, scale          # the column on the table's own scale; None when it has none
        self.difference, self.needs = difference, needs  # a difference of prices; bars before it can be trusted

    def number(self, n: int = 0) -> Number:
        self.desk.need_day(self.name)
        self.desk.looked_back(n + self.needs)
        return Number(self.read(n), self, self.desk.close(n) if self.difference else None)

    def now(self) -> Number:
        return self.number(0)

    def __call__(self, n: int = 0) -> Any:
        n = back(n, self.name)
        return self.ago(n) if self.desk.phase == "init" else self.number(n)

    def ago(self, n: int) -> "Line":
        """The same line, seen ``n`` days earlier."""
        n = back(n, self.name)
        moved = None
        if self.values is not None:
            moved = np.full(len(self.values), np.nan)
            moved[n:] = self.values[:len(self.values) - n]
        return Line(self.desk, lambda k: self.read(k + n), msg("{name}({n})", name=self.name, n=n), values=moved, scale=self.scale,
                    difference=self.difference, needs=self.needs + n)

    def __float__(self) -> float:
        return float(self.now())

    def __bool__(self) -> bool:
        raise StrategyError(msg("{name} 是一条线，不能直接当成是或否", name=self.name), hint=msg("写一个比较，例如 {name} > 0。", name=self.name))

    def __getitem__(self, item: Any) -> Any:
        raise _no_brackets(self.name)

    def __format__(self, spec: str) -> str:
        return format(self.now(), spec)

    def __str__(self) -> str:
        return str(self.now()) if self.desk.phase != "init" else self.name

    def __repr__(self) -> str:
        return f"<{self.name}>"

    __hash__ = object.__hash__

    def _joined(self, other: Any, plain: Callable[[float, float], float], sign: str, reverse: bool) -> Any:
        """In next: the sum of today's numbers. In init: a new line."""
        if self.desk.phase != "init":
            now = self.now()
            return plain(other, now) if reverse else plain(now, other)
        if not isinstance(other, Line):
            number, _ = _operand(other, self.name)
            theirs, scale, needs, difference = (lambda k: number), "number", 0, False
            values: Any = number
        else:
            theirs, scale, needs, difference, values = other.read, other.scale, other.needs, other.difference, other.values
        first, second = (theirs, self.read) if reverse else (self.read, theirs)

        def read(k: int) -> float:
            try:
                return float(plain(first(k), second(k)))
            except ZeroDivisionError:
                return math.nan
        kinds = (scale, self.scale) if reverse else (self.scale, scale)
        joined = joined_scale(sign, *kinds)
        column = None
        if joined and self.values is not None and values is not None:
            with np.errstate(divide="ignore", invalid="ignore"):
                column = np.asarray(plain(values, self.values) if reverse else plain(self.values, values), dtype=float)
                column = np.where(np.isfinite(column), column, np.nan)
        name = msg("{left} {sign} {right}", left=other if reverse else self.name, sign=sign, right=self.name if reverse else
                   other.name if isinstance(other, Line) else other)
        return Line(self.desk, read, name, values=column, scale=joined or "none", needs=max(self.needs, needs),
                    difference=joined == "price" and (sign == "-" or self.difference or difference))

    def _compared(self, other: Any, how: str) -> bool:
        if self.desk.phase == "init":
            raise StrategyError(msg("init 里还没有行情，不能判断 {name}", name=self.name),
                                hint=msg("init 只准备指标，买卖的判断写到 next 里。"))
        return getattr(self.now(), how)(other)


def joined_scale(sign: str, left: str, right: str) -> Optional[str]:
    """What two columns make: "price", "shares", "none", or None when the result means nothing on another day's scale (a price plus
    a number: the number belongs to today's prices, the price to the table's)."""
    if sign in "+-":
        return left if left == right else "none" if {left, right} <= {"none", "number"} else None
    if sign == "*":
        if "number" in (left, right) or "none" in (left, right):
            return next((kind for kind in (left, right) if kind not in ("none", "number")), "none")
        return None
    if sign == "/":
        if left == right:
            return "none"
        return ("none" if left == "number" else left) if right in ("none", "number") else None
    return None


def _line_sums() -> None:
    import operator
    for name, sign, plain in (("add", "+", operator.add), ("sub", "-", operator.sub), ("mul", "*", operator.mul),
                              ("truediv", "/", operator.truediv)):
        for reverse in (False, True):
            setattr(Line, f"__{'r' if reverse else ''}{name}__",
                    (lambda plain, sign, reverse: lambda self, other: self._joined(other, plain, sign, reverse))(plain, sign, reverse))
    for how in ("__gt__", "__lt__", "__ge__", "__le__", "__eq__", "__ne__"):
        setattr(Line, how, (lambda how: lambda self, other: self._compared(other, how))(how))


_line_sums()


# ------------------------------------------------------------------ #
#  What a strategy sees
# ------------------------------------------------------------------ #

#: The columns self.data has, with their scale.
DATA_COLUMNS = {"close": "price", "open": "price", "high": "price", "low": "price", "volume": "shares", "amount": "none"}
_MORE_COLUMNS = ("prev_close", "change", "pct_change", "turnover", "vwap")


class Desk:
    """What the parts of one running strategy share: the feed, the phase, and how far back it looked."""

    def __init__(self, strategy: "Strategy"):
        self.strategy, self.phase, self.lookback, self.table = strategy, "init", 0.0, None
        self.feed = strategy._feed
        self.made: Dict[str, Line] = {}
        #: The own formulas given to self.I(...): each gives its column again for another table of bars (the look-ahead test asks it).
        self.formulas: List[Callable[[Any], np.ndarray]] = []

    @property
    def at(self) -> int:
        return self.feed.current_index

    @property
    def first(self) -> int:
        """The bar of the first decision, as far as it is known in ``init``: the engine begins later when an indicator has no value there yet."""
        return int(self.feed.warmup)

    def close(self, n: int) -> float:
        return self.feed.close(n)

    def need_day(self, name: str) -> None:
        if self.phase == "init":
            raise StrategyError(msg("init 里还没有行情，读不到 {name} 的数值", name=name), hint=msg("init 只准备指标，数值在 next 里用。"))

    def looked_back(self, days: float) -> None:
        self.lookback = max(self.lookback, days)

    def whole(self):
        """The table of all bars, for indicators only."""
        if self.table is None:
            self.table = self.feed.whole_table()
        return self.table

    def column(self, name: str) -> Line:
        """A line of the data itself."""
        key = f"data.{name}"
        if key not in self.made:
            table = self.whole()
            values = table[name].to_numpy(dtype=float) if name in DATA_COLUMNS and name in table else None
            read = getattr(self.feed, name) if name in ("close", "open", "high", "low", "volume") else \
                (lambda n: self.feed.get_factor(name, n))
            self.made[key] = Line(self, read, f"self.data.{name}", values=values, scale=DATA_COLUMNS.get(name, "none"))
        return self.made[key]


class Data:
    """``self.data``: the bars up to today, in today's prices. ``close`` is today's close, ``close(5)`` that of five days ago,
    ``history(60)`` a table of the last 60 days. ``last_of_month``, ``last_of_week`` and ``first_of_month`` say whether today is that session
    of the exchange's calendar."""

    def __init__(self, desk: Desk, view: Any):
        object.__setattr__(self, "_desk", desk)
        object.__setattr__(self, "_view", view)

    @property
    def date(self) -> str:
        self._desk.need_day("self.data.date")
        return as_day(self._view.current_bar.date)

    today = date

    def history(self, n: int = 60) -> Any:
        """The last n days as a table, today last, in today's prices."""
        if isinstance(n, bool) or not isinstance(n, numbers.Real) or n != int(n) or n <= 0:
            raise StrategyError(msg("history(…) 的括号里要写天数，是大于 0 的整数，这里是 {value}", value=repr(n)), hint=msg("例如 self.data.history(60)。"))
        self._desk.need_day("self.data.history")
        self._desk.looked_back(int(n) - 1)
        return self._view.history(int(n))

    def __getattr__(self, name: str) -> Any:
        if name in DATA_COLUMNS or name in _MORE_COLUMNS:
            line = self._desk.column(name)
            return line if self._desk.phase == "init" else line.now()
        if name in CALENDAR_COLUMNS:
            self._desk.need_day(f"self.data.{name}")
            return self._desk.feed.on_calendar(name)
        if name.startswith("__") and name.endswith("__"):
            raise AttributeError(name)
        try:
            return getattr(self._view, name)             # private names raise FutureDataError there
        except StrategyError:
            raise
        except AttributeError:
            known = [*DATA_COLUMNS, *_MORE_COLUMNS, *CALENDAR_COLUMNS, "history", "date"]
            if name in INDICATORS or meant(name, INDICATORS) and not meant(name, known):
                found = name if name in INDICATORS else meant(name, INDICATORS)
                raise NameMistake(msg("self.data 里没有 {name}", name=name),
                                  hint=msg("指标写成 self.I.{name}(…)。", name=found)) from None
            raise NameMistake(msg("self.data 里没有 {name}", name=name),
                              hint=did_you_mean(name, known, lambda item: f"self.data.{item}",
                                                [*DATA_COLUMNS, "history"])) from None

    def __getitem__(self, name: Any) -> Any:
        if isinstance(name, str):
            return getattr(self, name)
        raise _no_brackets("self.data")

    def __setattr__(self, name: str, value: Any) -> None:
        raise StrategyError(msg("行情不能改（self.data.{name}）", name=name), hint=msg("自己的数存成 self.{name} = …。", name=f"my_{name.lstrip('_')}"))


class Holding:
    """``self.position``: true while something is held."""

    def __init__(self, strategy: "Strategy"):
        self._strategy = strategy
        held = strategy.get_position() if strategy._engine is not None else None
        self.quantity = int(held.quantity) if held is not None and held.quantity > 0 else 0
        self.avg_cost = float(held.avg_cost) if self.quantity else math.nan

    size = property(lambda self: self.quantity)

    @property
    def days(self) -> int:
        """Bars since the first purchase of this position; the day it was filled is 0."""
        since = self._strategy._entered_at
        return self._strategy._desk.at - since if self.quantity and since is not None else 0

    @property
    def value(self) -> float:
        return self.quantity * self._strategy._desk.close(0) if self.quantity else 0.0

    @property
    def weight(self) -> float:
        """Its share of the account."""
        total = self._strategy.equity
        return self.value / total if total else 0.0

    @property
    def profit_pct(self) -> float:
        """Percent above or below the average cost (fees of the purchase included), 5 is 5 %."""
        return (self._strategy._desk.close(0) / self.avg_cost - 1.0) * 100.0 if self.quantity else math.nan

    def close(self, reason: Optional[str] = None) -> Any:
        return self._strategy.close(reason)

    def __bool__(self) -> bool:
        return self.quantity > 0

    def __float__(self) -> float:
        return float(self.quantity)

    def __eq__(self, other: Any) -> bool:
        return other is not None and _operand(other, "self.position")[0] == self.quantity

    __hash__ = object.__hash__

    def __gt__(self, other: Any) -> bool:
        return self.quantity > _operand(other, "self.position")[0]

    def __lt__(self, other: Any) -> bool:
        return self.quantity < _operand(other, "self.position")[0]

    def __ge__(self, other: Any) -> bool:
        return self.quantity >= _operand(other, "self.position")[0]

    def __le__(self, other: Any) -> bool:
        return self.quantity <= _operand(other, "self.position")[0]

    def __call__(self, *args: Any) -> Any:
        raise StrategyError(msg("self.position 后面不用加括号"), hint=msg("有没有持仓写 if self.position，股数写 self.position.quantity。"))

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        raise NameMistake(msg("self.position 里没有 {name}", name=name),
                          hint=did_you_mean(name, HOLDING_NAMES, lambda item: f"self.position.{item}"))

    def __repr__(self) -> str:
        return f"<position {self.quantity}>"


HOLDING_NAMES = ("quantity", "avg_cost", "days", "value", "weight", "profit_pct", "close")


class _Values:
    """``self.p``: the parameters of the run."""

    def __init__(self, strategy: "Strategy"):
        object.__setattr__(self, "_strategy", strategy)

    def __getattr__(self, name: str) -> Any:
        values = self._strategy.parameters
        if name in values:
            return values[name]
        if name.startswith("__") and name.endswith("__"):
            raise AttributeError(name)
        raise NameMistake(msg("没有参数 {name}", name=name), hint=did_you_mean(name, values, lambda item: f"self.p.{item}") if values else
                          msg('在类里加一行 {name} = Param(20, 5, 120, "名字")。', name=name))

    def __getitem__(self, name: str) -> Any:
        return getattr(self, name)

    def __setattr__(self, name: str, value: Any) -> None:
        raise StrategyError(msg("参数在运行中不能改（self.p.{name}）", name=name), hint=msg("会变的数存成 self.{name} = …。", name=f"my_{name}"))


# ------------------------------------------------------------------ #
#  Indicators of a class
# ------------------------------------------------------------------ #

#: Indicators that come as several lines at once.
FAMILIES = {"macd": ("macd_dif", "macd_dea", "macd_hist"), "boll": ("boll_upper", "boll_mid", "boll_lower"), "kdj": ("kdj_k", "kdj_d")}
#: They need whole bars, not one column.
_WHOLE_BARS = ("atr", "kdj_k", "kdj_d")
INDICATOR_NAMES = (*[name for name in INDICATORS if name not in DATA_COLUMNS], *FAMILIES)


class Indicators:
    """``self.I``: ``self.I.sma(20)`` is the 20-day average of the close, ``self.I.sma(20, self.data.volume)`` that of the volume.

    Each is worked out once over all bars, is ready on the first day of the run (its history is loaded before it) and is drawn on the chart.
    ``self.I.macd()`` gives three lines, ``self.I.boll()`` three, ``self.I.kdj()`` two. An own formula: ``self.I(function, ...)``, called
    as ``function(bars, ...)`` with the columns of columns.Bars."""

    def __init__(self, desk: Desk):
        self._desk = desk

    def __getattr__(self, name: str) -> Callable[..., Any]:
        if name in FAMILIES:
            return lambda *args, **more: tuple(self._make(item, args, more) for item in FAMILIES[name])
        if name in INDICATORS:
            return lambda *args, **more: self._make(name, args, more)
        if name.startswith("__") and name.endswith("__"):
            raise AttributeError(name)
        raise NameMistake(msg("没有 {name} 这个指标", name=name), hint=did_you_mean(name, INDICATOR_NAMES, lambda item: f"self.I.{item}"))

    def _make(self, name: str, args: Tuple[Any, ...], more: Dict[str, Any]) -> Any:
        item, written = INDICATORS[name], f"self.I.{name}"
        source, given = more.pop("on", None), []
        for value in args:
            if isinstance(value, Line) or isinstance(value, str) and not value.strip().isdigit() or isinstance(value, Number) and value.line is not None:
                source = value
            else:
                given.append(value)
        if name in DATA_COLUMNS:
            return getattr(self._desk.strategy.data, name)
        values = arguments(item, given, more, written)
        line = self._line(item, values, self._source(source, name, written))
        return line if self._desk.phase == "init" else line.now()

    def _source(self, source: Any, name: str, written: str) -> Optional[Line]:
        if source is None:
            return None
        if name in _WHOLE_BARS:
            raise StrategyError(msg("{what} 用的是整根 K 线，不能指定一列", what=written), hint=msg("直接写 {what}(14)。", what=written))
        if isinstance(source, str):
            if source not in DATA_COLUMNS:
                raise NameMistake(msg("没有 {name} 这一列", name=source), hint=did_you_mean(source, DATA_COLUMNS, repr))
            source = self._desk.column(source)
        line = source.line if isinstance(source, Number) else source
        if line.values is None:
            raise StrategyError(msg("{line} 不能再做成指标", line=line.name), hint=msg("价格加减一个固定的数，除权以后就错了；用比例，例如 * 1.02。"))
        return line

    def _line(self, item: indicators.Indicator, values: Dict[str, float], source: Optional[Line]) -> Line:
        desk = self._desk
        plain = source is None or source.name == f"self.data.{_own_column(item)}"
        key, made_of = item.key(values), None if plain else source.name.replace("self.data.", "")
        label = indicators.label_of(item, values, made_of)
        if not plain:
            key = f"{key}({source.name})"
            if made_of not in DATA_COLUMNS:
                label = msg("{label} · {source}", label=label, source=made_of)
        if key not in desk.made:
            if plain:
                column, scale = item.make(desk.whole(), **values), item.scale
            else:
                import pandas as pd
                one = pd.Series(source.values, index=desk.whole().index)
                column = item.make({name: one for name in DATA_COLUMNS}, **values)
                scale = "none" if item.scale == "none" else source.scale
            needs = item.lookback(values) + (0 if source is None else source.needs)
            pane = item.pane if scale == "price" and not (source is not None and source.difference) else "own"
            desk.made[key] = self.declared(key, column.to_numpy(dtype=float), scale, label, pane, indicators.group_of(item, made_of, key),
                                           item.difference or source is not None and source.difference, needs)
        return desk.made[key]

    def declared(self, key: str, values: np.ndarray, scale: str, label: str, pane: str, group: str, difference: bool, needs: float) -> Line:
        """A line the engine knows: drawn, waited for, and read in the prices of each day."""
        feed = self._desk.feed
        feed.add_indicator(key, values, scale == "price", share_like=scale == "shares", label=label, pane=pane, group=group)
        self._desk.looked_back(needs)
        return Line(self._desk, lambda n: feed.indicator(key, n), label, values=values, scale=scale, difference=difference, needs=needs)

    def __call__(self, function: Callable[..., Any], *args: Any, label: Optional[str] = None, price: Optional[bool] = None, **more: Any) -> Any:
        """An own formula over whole columns: ``self.I(lambda bars: sma(bars.high, 20) - sma(bars.low, 20), label="宽度")``.

        ``price``: whether the values are prices (drawn over the candles, restated on ex-dates); None: as the columns it is made of."""
        if not callable(function):
            raise StrategyError(msg("self.I(…) 的括号里先写一个函数"), hint=msg("现成的指标写 self.I.sma(20)。"))
        from backtesting.strategies import columns
        name = label or getattr(function, "__name__", "").replace("<lambda>", "") or msg("自己的指标")
        key = f"own.{name}." + ".".join(map(repr, args))
        if key not in self._desk.made or self._desk.phase == "init":
            column, needs = columns.own_column(function, self._desk.whole(), args, more, name, self._desk.first)
            if self._desk.phase == "init":
                self._desk.formulas.append(columns.formula(function, args, more, name, self._desk.first))
            scale = ("price" if price else "none") if price is not None else column.kind or "none"
            if price is None and not column.kind:
                self._desk.strategy._once(key, msg("{name} 把价格和固定的数字混在一起算，除权以后可能不准；请用比例，例如 * 1.02。", name=name))
            taken = sum(1 for other in self._desk.made if other.startswith(key))
            key += f"#{taken}" if taken else ""
            self._desk.made[key] = self.declared(key, column.to_numpy(dtype=float), scale, name, "own", key, False, needs)
        line = self._desk.made[key]
        return line if self._desk.phase == "init" else line.now()


def _own_column(item: indicators.Indicator) -> str:
    """The column an indicator is made of when none is named."""
    return {"volume_sma": "volume", "highest": "high", "lowest": "low"}.get(item.id, "close")


def arguments(item: indicators.Indicator, given: List[Any], more: Mapping[str, Any], written: str, example: Optional[str] = None) -> Dict[str, float]:
    """The numbers of an indicator call, checked; the usual ones for those left out. ``n`` and ``period`` mean the same."""
    names = [arg.key for arg in item.args]
    usage = msg("例如 {example}。", example=example or f"{written}({', '.join(f'{arg.default:g}' for arg in item.args)})")
    if len(given) > len(names):
        raise StrategyError(msg("{what} 最多写 {count} 个数字，这里有 {given} 个", what=written, count=len(names), given=len(given)), hint=usage)
    values = dict(zip(names, given))
    for key, value in more.items():
        name = key if key in names else "period" if key in ("n", "days", "window", "timeperiod", "天数") and "period" in names else None
        if name is None:
            raise StrategyError(msg("{what} 没有 {key} 这一项", what=written, key=key), hint=did_you_mean(key, names))
        values[name] = value
    out = {}
    for arg in item.args:
        value = values.get(arg.key, arg.default)
        if isinstance(value, Param):
            value = value.default
        fits = isinstance(value, (numbers.Real, np.number)) and not isinstance(value, bool) and math.isfinite(value)
        if not fits or arg.whole and value != int(value):
            raise StrategyError(msg("{what} 的{label}要是{kind}，这里是 {value}", what=written, label=arg.label, value=repr(value),
                                    kind=msg("整数") if arg.whole else msg("数字")), hint=usage)
        if not arg.min <= value <= arg.max:
            raise StrategyError(msg("{what} 的{label}要在 {low} 到 {high} 之间，这里是 {value}", what=written, label=arg.label,
                                    low=f"{arg.min:g}", high=f"{arg.max:g}", value=f"{value:g}"), hint=usage)
        out[arg.key] = int(value) if arg.whole else float(value)
    return out


# ------------------------------------------------------------------ #
#  The class
# ------------------------------------------------------------------ #

_BUY_KEYS = ("weight", "stop_pct", "target_pct", "trailing_pct", "quantity", "amount", "limit", "not_before", "add")
_SELL_KEYS = ("part", "quantity", "limit", "reason")
_OLD_KEYS = ("symbol", "price", "order_type", "pct_cash")
_REASONS = {"signal": "signal", "max_hold": "max_hold", "信号": "signal", "到期": "max_hold"}


def _refuse(message: str, hint: Optional[str] = None) -> StrategyError:
    return StrategyError(message, kind="order", hint=hint)


def _amount(value: Any, what: str) -> float:
    """A number given to an order."""
    if isinstance(value, (Line, Number)):
        value = float(value)
    if isinstance(value, bool) or not isinstance(value, (numbers.Real, np.number)):
        raise _refuse(msg("{what} 要是一个数字，这里是 {value}", what=what, value=repr(value)[:60]),
                      msg("数字不要加引号。") if isinstance(value, str) else msg("它没有值：先判断 if x is not None。") if value is None else None)
    if math.isnan(value):
        raise _refuse(msg("{what} 是空值（NaN），不能下单", what=what), msg("用来计算它的数当天还没有：先判断 if x == x，或者把天数改短。"))
    return float(value)


def _protection(value: Any, key: str) -> Optional[float]:
    """A distance in percent; None and 0 are "none", as in the presets."""
    if value is None or value is False or isinstance(value, numbers.Real) and value == 0:
        return None
    number = _amount(value, key)
    usage = msg("{key}=8 表示 8%。", key=key)
    if number <= 0:
        raise _refuse(msg("{key} 要大于 0，这里是 {value}", key=key, value=f"{number:g}"), usage + msg("不要就不写这一项。"))
    if key != "target_pct" and number >= 100:
        raise _refuse(msg("{key} 要小于 100，这里是 {value}", key=key, value=f"{number:g}"), usage)
    return number


def taken_name(name: str) -> NameMistake:
    """The error for a method or an attribute of a class that would hide one of ours."""
    return NameMistake(msg("{name} 是系统的名字，不能定义成别的", name=name), hint=msg("换个名字，例如 my_{name}。", name=name))


TAKEN: frozenset = frozenset()                           # filled below, when the class is there


class Strategy(_Base):
    """The base of an own strategy: write ``init`` (make the indicators) and ``next`` (decide, after every close)."""

    名称: Optional[str] = None
    _named: Optional[str] = None                         # ``name`` of a class that sets it, also for the classes made of it
    _params: Dict[str, Param] = {}

    def __init_subclass__(cls, **more: Any):
        super().__init_subclass__(**more)
        taken = [name for name in vars(cls) if name in TAKEN]
        if taken:
            raise taken_name(taken[0])
        found: Dict[str, Param] = {}
        for base in reversed(cls.__mro__):
            found.update(base.__dict__.get("_params") or {})
            found.update({key: value for key, value in vars(base).items() if isinstance(value, Param)})
        cls._params = found
        old = getattr(cls, "parameters", None)
        cls.parameters = {**(old if isinstance(old, dict) else {}), **{key: item.default for key, item in found.items()}}
        if isinstance(cls.__dict__.get("name"), str):
            cls._named = cls.name
        cls.name = str(cls.名称 or cls._named or cls.__name__)

    def __init__(self):
        self._lines: Dict[str, Line] = {}
        self._desk: Any = None
        super().__init__()
        self._entered_at: Optional[int] = None           # bar of the first purchase of this position
        self._left_at: Optional[int] = None              # bar on which the position was last sold out
        self._ever_bought = False
        self._unsold = False                             # a stop was reached and gave up selling (limit-down for weeks): nothing protects any more
        self._told: set = set()
        self._I: Optional[Indicators] = None
        self.on_trade = self._tracked(self.on_trade)     # before the author's own on_trade, whether he wrote one or not
        self.on_order = self._noticed(self.on_order)
        self.on_init = self._prepared(self.on_init)
        self._ready = True

    # -- written by the author ------------------------------------------ #

    def init(self) -> None:
        """Make the indicators here."""

    def next(self) -> None:
        raise StrategyError(msg("这个类没有写 next(self)"), kind="load", hint=msg("每天收盘后要做的判断写在 def next(self): 里。"))

    def on_corporate_action(self, event: Any, price_factor: float) -> None:
        """On an ex-date, before ``next``. Prices, indicators, stops and self.position are restated already; a price the strategy keeps in a name of its
        own is not: ``self.top *= price_factor``."""

    # -- called by the engine --------------------------------------------- #

    def _set_data(self, *args: Any, **more: Any) -> None:
        super()._set_data(*args, **more)
        self._desk = Desk(self)
        self._I, self._view = Indicators(self._desk), Data(self._desk, self._data)

    def on_init(self) -> None:
        self.init()

    def _prepared(self, own: Callable[[], Any]) -> Callable[[], Any]:
        def on_init() -> None:
            own()
            self._desk.phase = "bar"
        return on_init

    def on_bar(self) -> None:
        if self._unsold:
            self.close()
        self.next()

    def _noticed(self, own: Callable[[Any], Any]) -> Callable[[Any], Any]:
        def on_order(order: Any) -> Any:
            if order.status == "expired" and order.direction == "sell" and getattr(order, "exit_reason", None) in ("stop", "trailing"):
                self._unsold = True
            return own(order)
        return on_order

    def _tracked(self, own: Callable[[Any], Any]) -> Callable[[Any], Any]:
        def on_trade(trade: Any) -> Any:
            at = self._desk.at if self._desk is not None else 0
            if trade.direction == "buy":
                self._ever_bought = True
                self._entered_at = at if self._entered_at is None else self._entered_at
            else:
                held = self.get_position(trade.symbol)
                if held is None or held.quantity <= 0:
                    self._entered_at, self._left_at, self._unsold = None, at, False
            return own(trade)
        return on_trade

    # -- names ------------------------------------------------------------ #

    def _shown(self, line: Line) -> Any:
        return line if self._desk is None or self._desk.phase == "init" else line.now()

    def __getattribute__(self, name: str) -> Any:
        # A line stored in init answers before a parameter or a helper of the same name (self.rsi = self.I.rsi(14)).
        if name[0] != "_":
            lines = object.__getattribute__(self, "__dict__").get("_lines")
            if lines and name in lines:
                return self._shown(lines[name])
        return object.__getattribute__(self, name)

    def __getattr__(self, name: str) -> Any:
        # Only names that nothing else answers come here.
        lines = self.__dict__.get("_lines", {})
        if name.startswith("__") and name.endswith("__"):
            raise AttributeError(name)
        raise unknown_name(name, [*lines, *[key for key in vars(self) if not key.startswith("_")]], type(self))

    def __setattr__(self, name: str, value: Any) -> None:
        if name in type(self)._params and self.__dict__.get("_ready"):
            raise StrategyError(msg("参数 {name} 在运行中不能改", name=name), kind="name", hint=msg("会变的数换个名字存，例如 self.my_{name}。", name=name))
        if self.__dict__.get("_ready") and name in TAKEN:
            raise StrategyError(msg("self.{name} 是系统的名字，不能改成别的", name=name),
                                kind="name", hint=msg("换个名字，例如 self.my_{name}。", name=name))
        if isinstance(value, Line):
            if self._desk is None or self._desk.phase == "init":
                self.__dict__.pop(name, None)
                self._lines[name] = value
                return
            value = value.now()                          # what is kept is today's number, not the line
        self.__dict__.get("_lines", {}).pop(name, None)
        object.__setattr__(self, name, value)

    @property
    def I(self) -> Indicators:                           # noqa: E743 - the name the pages teach
        if self._I is None:
            raise StrategyError(msg("现在还不能用 self.I"), kind="load", hint=msg("把它写到 def init(self): 里，不要写 __init__。"))
        return self._I

    @property
    def p(self) -> _Values:
        return _Values(self)

    @property
    def data(self) -> Any:
        if self._desk is None:
            raise StrategyError(msg("现在还不能用 self.data"), kind="load", hint=msg("把它写到 init 或 next 里，不要写 __init__。"))
        return self._view

    @property
    def position(self) -> Holding:
        """What is held; ``if self.position`` is true while something is."""
        return Holding(self)

    @property
    def equity(self) -> float:
        """The whole account: cash, shares at today's close, dividends on their way."""
        return self.portfolio_value

    @property
    def today(self) -> str:
        """The day, "2024-03-07"."""
        return self.data.date

    @property
    def bought(self) -> bool:
        """Whether anything was ever bought in this run."""
        return self._ever_bought

    @property
    def bars_since_exit(self) -> float:
        """Bars since the position was last sold out, 0 on that day; infinite before the first time."""
        return math.inf if self._left_at is None else self._desk.at - self._left_at

    # -- orders ------------------------------------------------------------- #

    def _once(self, key: str, text: str) -> None:
        """A note in the log, the first time only."""
        if key not in self._told:
            self._told.add(key)
            self.log(text, level="warn")

    def _in_next(self, what: str) -> None:
        if self._desk is None or self._desk.phase == "init":
            raise _refuse(msg("{what} 不能写在 init 里：还没有行情", what=what), msg("写到 next 里。"))

    def _old_keys(self, more: Dict[str, Any], known: Tuple[str, ...], what: str, limit: Any) -> Tuple[Any, Dict[str, Any]]:
        """(limit price, what else goes to the engine) of the keywords older strategies use; unknown ones are errors."""
        for key in more:
            if key not in _OLD_KEYS:
                raise _refuse(msg("{what} 没有 {key} 这一项", what=what, key=key), did_you_mean(key, known, lambda item: f"{item}=…"))
        kind = more.get("order_type", "market")
        if kind not in ("market", "limit"):
            raise _refuse(msg("没有 {kind} 这种委托", kind=repr(kind)), msg("市价不用写；限价写 limit=价格；止损写 stop_pct=8。"))
        symbol = more.get("symbol")
        if symbol is not None and symbol not in self.symbols:
            raise _refuse(msg("这次回测没有 {symbol} 的行情", symbol=repr(symbol)),
                          msg("有的是 {symbols}；只有一只股票时不用写。", symbols=msg("、").join(map(str, self.symbols))))
        if limit is None and kind == "limit":
            limit = more.get("price", math.nan)
        return limit, {"symbol": symbol} if symbol is not None else {}

    def _limit(self, limit: Any) -> Dict[str, Any]:
        if limit is None:
            return {}
        price = _amount(limit, msg("限价 limit"))
        if price <= 0:
            raise _refuse(msg("限价要大于 0，这里是 {value}", value=f"{price:g}"))
        return {"price": price, "order_type": "limit"}

    def buy(self, weight: Any = None, *, stop_pct: Any = None, target_pct: Any = None, trailing_pct: Any = None, quantity: Any = None,
            amount: Any = None, limit: Any = None, not_before: Any = None, add: bool = False, **more: Any) -> Any:
        """Buy at the next open.

            weight        share of the whole account, 0 to 1; 1 is all of it. As much of it as cash and whole lots allow
            quantity / amount   shares, or money, in place of a weight
            stop_pct / target_pct / trailing_pct   sell at 8 % below the fill, 20 % above it, 10 % below the highest price since
            limit         not above this price, for one day
            not_before    "2024-03-01": wait for the first day from then on at which it can be bought. A weight without a stop, target or trailing
                          exit goes on buying on the days after until it has what the first fill could have paid for; a sale ends that
            add           buy more while something is held. Without it a weight is bought once and not again until it is sold: a condition that
                          stays true for weeks must not buy every day

        Gives the order, or None when nothing was sent."""
        self._in_next("self.buy")
        limit, passed = self._old_keys(more, _BUY_KEYS, "self.buy", limit)
        exits = {key: _protection(value, key) for key, value in (("stop_pct", stop_pct), ("target_pct", target_pct),
                                                                 ("trailing_pct", trailing_pct))}
        for key, value in exits.items():
            if value is not None and value < 0.5:
                self._once(key, msg("{key}={value} 是 {value}%，不是 {percent}%。要 {percent}% 请写 {percent}。", key=key, value=f"{value:g}",
                                    percent=f"{value * 100:g}"))
        size = self._size(weight, quantity, amount, more.get("pct_cash"))
        if not_before is not None:
            passed["not_before"] = self._day(not_before)
        waiting = self.get_pending_orders(direction="buy")
        if waiting and not add:
            return waiting[0]
        if self.position and "weight" in size and not add:
            self._once("add", msg("已经持有，这次没有再买。要加仓请写 self.buy(weight=0.3, add=True)。"))
            return None
        return super().buy(**passed, **size, **self._limit(limit), **{key: value for key, value in exits.items() if value is not None})

    def _size(self, weight: Any, quantity: Any, amount: Any, pct_cash: Any) -> Dict[str, Any]:
        given = [item for item in (weight, quantity, amount, pct_cash) if item is not None]
        if len(given) > 1:
            raise _refuse(msg("weight、quantity、amount 只能写一个"), msg("按总资产的比例写 weight=0.5，按股数写 quantity=200，按金额写 amount=20000。"))
        if quantity is not None:
            number = _amount(quantity, msg("股数 quantity"))
            if number <= 0 or number != int(number):
                raise _refuse(msg("股数 quantity 要是大于 0 的整数，这里是 {value}", value=f"{number:g}"), msg("按比例买写 weight=0.5。"))
            return {"quantity": int(number)}
        if amount is not None:
            number = _amount(amount, msg("金额 amount"))
            if number <= 0:
                raise _refuse(msg("金额 amount 要大于 0，这里是 {value}", value=f"{number:g}"))
            return {"pct_cash": min(1.0, number / self.cash) if self.cash > 0 else 1.0}
        key, value = ("pct_cash", pct_cash) if pct_cash is not None else ("weight", 1.0 if weight is None else weight)
        if isinstance(value, str):
            raise _refuse(msg("self.buy 的第一项是仓位（0 到 1），这里是文字 {value}", value=repr(value)), msg("只有一只股票时不用写代码，写 self.buy(1.0)。"))
        number = _amount(value, key)
        if number > 1:
            raise _refuse(msg("{key}={value} 超过了全部资金", key=key, value=f"{number:g}"),
                          msg("比例是 0 到 1：{share} 表示 {value}%；按股数买写 quantity={value}。", share=f"{number / 100:g}", value=f"{number:g}")
                          if number <= 100 else msg("比例是 0 到 1；按股数买写 quantity={value}。", value=f"{number:g}"))
        if number <= 0:
            raise _refuse(msg("{key} 要大于 0，这里是 {value}", key=key, value=f"{number:g}"), msg("卖出写 self.close()。"))
        return {key: number}

    @staticmethod
    def _day(value: Any) -> str:
        from backtesting.strategies.spec import parse_entry_date
        try:
            day = parse_entry_date(value if isinstance(value, str) else as_day(value))
        except ValueError:
            day = None
        if day is None:
            raise _refuse(msg("not_before 要写日期，例如 \"2024-03-01\"，这里是 {value}", value=repr(value)))
        return day

    def sell(self, part: Any = 1.0, *, quantity: Any = None, limit: Any = None, reason: Optional[str] = None, **more: Any) -> Any:
        """Sell at the next open: everything, or ``part`` of what is held (0.5: half, rounded down to whole lots), or ``quantity`` shares."""
        self._in_next("self.sell")
        limit, passed = self._old_keys(more, _SELL_KEYS, "self.sell", limit)
        held = self.position.quantity
        if isinstance(part, str):
            raise _refuse(msg("self.sell 的第一项是卖出几分之几（0 到 1），这里是文字 {value}", value=repr(part)), msg("全部卖出写 self.close()。"))
        share = _amount(part, msg("卖出比例 part"))
        if not 0 < share <= 1:
            raise _refuse(msg("卖出比例要在 0 到 1 之间，这里是 {value}", value=f"{share:g}"), msg("全部卖出写 self.close()，按股数写 quantity=200。"))
        if quantity is not None:
            number = _amount(quantity, msg("股数 quantity"))
            if number <= 0 or number != int(number):
                raise _refuse(msg("股数 quantity 要是大于 0 的整数，这里是 {value}", value=f"{number:g}"), msg("全部卖出写 self.close()。"))
            wanted = min(int(number), held)
        else:
            wanted = held if share == 1 else math.floor(held * share + EQUAL)
        if not held:
            self._once("sell", msg("没有持仓，没有卖出（不支持做空）。"))
            return None
        if wanted >= held and limit is None:
            return self.close(reason)
        if quantity is None and share < 1:           # a third of 1,000 shares is no order an exchange takes; a number he wrote himself stays as it is
            wanted = self._engine.whole_lots(self.data.symbol, wanted)
            if not wanted:
                self._once("part", msg("要卖的那一部分不足一手，没有卖出。全部卖出写 self.close()。"))
        return super().sell(quantity=wanted, reason=self._reason(reason), **passed, **self._limit(limit)) if wanted > 0 else None

    @staticmethod
    def _reason(reason: Optional[str]) -> Optional[str]:
        if reason is None:
            return None
        if reason not in _REASONS:
            raise _refuse(msg("卖出原因只有「信号」和「到期」，这里是 {value}", value=repr(reason)), msg("要写自己的说明用 self.log(\"…\")。"))
        return _REASONS[reason]

    def close(self, reason: Optional[str] = None) -> Any:
        """Sell everything at the next open. Sales that wait for a limit are withdrawn: they would keep the shares until their price comes.
        Nothing happens when nothing is held, or when a sale of everything is already waiting for the open."""
        if isinstance(reason, (int, float)) and not isinstance(reason, bool):
            raise StrategyError(msg("self.close 是卖出，不是收盘价"), kind="name", hint=msg("{n} 天前的收盘价写 self.data.close({n})。", n=reason))
        self._in_next("self.close")
        why, held = self._reason(reason), self.position.quantity
        if not held:
            return None
        waiting = self._at_the_open()
        rest = held - sum(order.quantity - getattr(order, "filled_qty", 0) for order in waiting)
        return waiting[0] if waiting and rest <= 0 else super().sell(quantity=rest, reason=why)

    def close_position(self, symbol: Optional[str] = None, *, reason: Optional[str] = None) -> Any:
        """The older name of ``close``."""
        return self.close(reason)

    def set_stop(self, price: Any, *args: Any, **more: Any) -> Any:
        return super().set_stop(self._level(price, "self.set_stop"), *args, **more)

    def set_target(self, price: Any, *args: Any, **more: Any) -> Any:
        return super().set_target(self._level(price, "self.set_target"), *args, **more)

    def _level(self, price: Any, what: str) -> float:
        self._in_next(what)
        level = _amount(price, msg("{what} 的价格", what=what))
        if level <= 0:
            raise _refuse(msg("{what} 要写价格，这里是 {value}", what=what, value=f"{level:g}"), msg("按百分比写在买入里：self.buy(stop_pct=8)。"))
        return level

    # -- short forms: today's value of an indicator, made at its first use ---------- #

    def sma(self, period: int, col: str = "close") -> Any:
        return self.I.sma(period, col)

    def ema(self, period: int, col: str = "close") -> Any:
        return self.I.ema(period, col)

    def rsi(self, period: int = 14) -> Any:
        return self.I.rsi(period)

    def atr(self, period: int = 14) -> Any:
        return self.I.atr(period)

    # -- notes ---------------------------------------------------------------- #

    def log(self, *texts: Any, level: str = "info", **more: Any) -> None:
        """A line for the log, with the day and the line of the file. Several things may be given, as to print."""
        super().log(texts[0] if len(texts) == 1 and isinstance(texts[0], str) else " ".join(map(str, texts)), level=level)

    def plot(self, name: Any, value: Any = None) -> None:
        """Draw ``value`` for today under ``name``."""
        if isinstance(name, (Line, Number)) or not isinstance(name, str):
            raise StrategyError(msg("self.plot 先写名字，再写数值"), hint=msg('例如 self.plot("乖离", x)。'))
        if value is None:
            return
        super().plot(name, _plotted(value))

    def _line_of_caller(self) -> Optional[int]:
        frame = sys._getframe(1)
        while frame is not None and frame.f_code.co_filename != STRATEGY_FILE:
            frame = frame.f_back
        return frame.f_lineno if frame is not None else None


def _plotted(value: Any) -> float:
    if isinstance(value, (Line, numbers.Real, np.number, np.bool_)):
        return float(value)
    raise StrategyError(msg("self.plot 的第二项要是一个数字，这里是 {value}", value=repr(value)))


#: Names of the base class an author cannot put something else under. ``name`` and the methods he writes himself are free.
_FREE = {"name", "名称", "parameters", "init", "next", "warmup_bars", "log_rows", "logs_dropped", "sma", "ema", "rsi", "atr"}
TAKEN = frozenset(name for name in dir(Strategy) if not name.startswith("_") and name not in _FREE and not name.startswith("on_"))
#: What ``self.`` can be followed by, as the hints and the completion list it.
STRATEGY_NAMES = ("data", "I", "p", "position", "buy", "sell", "close", "set_stop", "set_target", "log", "plot", "today", "cash", "equity",
                  "bought", "bars_since_exit")


def unknown_name(name: str, own: Iterable[str], cls: Optional[type] = None) -> NameMistake:
    """The error for ``self.<name>``: the name that was meant, or where such things are."""
    own = [*own, *getattr(cls, "_params", {}), *[key for base in (cls.__mro__[:-1] if cls else ()) if base.__module__ not in (__name__, _Base.__module__)
                                                 for key in vars(base) if not key.startswith("_")]]
    message = msg("self 里没有 {name}", name=name)
    if name in own:
        return NameMistake(msg("self.{name} 现在还没有值", name=name), hint=msg("在 init 里先写 self.{name} = …。", name=name))
    shown = lambda item: f"self.{item}"                                                             # noqa: E731
    found = meant(name, own) or meant(name, [*STRATEGY_NAMES, *TAKEN])
    if name in DATA_COLUMNS or name in _MORE_COLUMNS or name.lower() in DATA_COLUMNS:
        return NameMistake(message, hint=msg("行情写成 self.data.{name}。", name=name.lower()))
    indicator = meant(name.lower().rstrip("0123456789_"), INDICATOR_NAMES) if name[-1].isdigit() else None
    if indicator and not meant(name, own):               # self.rsi14, self.ma_20: made nowhere
        return NameMistake(message, hint=msg("指标在 init 里写：self.{name} = self.I.{indicator}(…)。", name=name, indicator=indicator))
    if found and found not in ("close", "open"):
        return NameMistake(message, hint=msg("是不是 {name}？", name=shown(found)))
    if name in INDICATORS or name in FAMILIES or meant(name, INDICATOR_NAMES):
        return NameMistake(message, hint=msg("指标在 init 里写：self.{name} = self.I.{indicator}(…)。", name=name,
                                             indicator=name if name in INDICATORS or name in FAMILIES else meant(name, INDICATOR_NAMES)))
    if found:
        return NameMistake(message, hint=msg("是不是 {name}？", name=shown(found)))
    return NameMistake(message, hint=msg("自己的变量要先在 init 里写 self.{name} = …；系统有的：{names}", name=name,
                                         names=msg("、").join([shown(item) for item in STRATEGY_NAMES])))


# ------------------------------------------------------------------ #
#  Crosses, for numbers and for columns
# ------------------------------------------------------------------ #

def _sides(value: Any, what: str) -> Tuple[Number, Number]:
    """(today, the day before) of one side of a cross."""
    if isinstance(value, Line):
        return value.number(0), value.number(1)
    if isinstance(value, Number) and value.line is not None:
        return value, value(1)
    if isinstance(value, (numbers.Real, np.number)) and not isinstance(value, (bool, Number)):
        return Number(value), Number(value)
    if isinstance(value, Number):
        raise StrategyError(msg("{what} 要知道前一天的值，算出来的数没有", what=what),
                            hint=msg("在 init 里先算成一条线，例如 self.上沿 = self.均线 * 1.02，再写 {what}(self.data.close, self.上沿)。", what=what))
    raise StrategyError(msg("{what} 要两条线或一条线和一个数字，这里是 {value}", what=what, value=repr(value)),
                        hint=msg("例如 {what}(self.data.close, self.均线)。", what=what))


def cross_above(left: Any, right: Any) -> Any:
    """Today above, the day before not: true or false for lines and numbers of a class, a column for columns."""
    from backtesting.strategies import columns
    if columns.is_column(left) or columns.is_column(right):
        return columns.crossed(left, right, up=True)
    (now, before), (level, level_before) = _sides(left, "cross_above"), _sides(right, "cross_above")
    return now > level and before <= level_before


def cross_below(left: Any, right: Any) -> Any:
    """Today below, the day before not."""
    from backtesting.strategies import columns
    if columns.is_column(left) or columns.is_column(right):
        return columns.crossed(left, right, up=False)
    (now, before), (level, level_before) = _sides(left, "cross_below"), _sides(right, "cross_below")
    return now < level and before >= level_before
