"""The short form of an own strategy: a function that says, for every day, what share of the account should be held.

    from backtesting.write import sma, Param

    名称 = "双均线"

    def position(bars, fast=Param(10, 2, 60, "快线"), slow=Param(30, 5, 250, "慢线")):
        return sma(bars.close, fast) > sma(bars.close, slow)      # held while true; 0.5 is half

``bars.close`` and the others are whole columns. They are on one scale without steps, the traded price times the growth factor F that
is 1 on the first loaded day, so moving averages and percentages are right across dividends and splits; the prices as traded, whatever prices
the run is on, are ``bars.real_close``, ``real_open``, ``real_high`` and ``real_low``. Whether a day is the last session of its month or week is
``bars.last_of_month`` and ``bars.last_of_week``, from the calendar of the exchange. A column also holds the days after the present one:
only looking back is honest. ``shift(-1)`` and the like are refused here; the look-ahead test of a run (sandbox_child.py) finds the rest.

What the function wants at a close is traded at the next open: a purchase when nothing is held and something is wanted, a sale when nothing
is wanted any more, and an adjustment when the wanted share itself changes. A share that drifts with the price is left alone.
A purchase that did not fill is tried again while it is still wanted.
"""
from __future__ import annotations

import contextlib
import contextvars
import inspect
import io
import math
import numbers
import operator
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple

import numpy as np
import pandas as pd

from backtesting.contracts import FutureDataError, StrategyError, as_day
from backtesting.data.feed import CALENDAR_COLUMNS, TRADED_COLUMNS
from backtesting.strategies import indicators
from backtesting.strategies.authoring import (
    BRACKETS, DATA_COLUMNS, NameMistake, Param, Strategy, arguments, did_you_mean, joined_scale,
)
from backtesting.strategies.indicators import INDICATORS
from core.texts import msg

_SIGNS = {"add": "+", "sub": "-", "mul": "*", "truediv": "/", "radd": "+", "rsub": "-", "rmul": "*", "rtruediv": "/"}


class _Notes:
    """What one call of the function used: its indicators, and how many days it had to wait for a value."""

    def __init__(self, first: int = 0, days: Optional[pd.Index] = None):
        self.lines: Dict[str, Dict[str, Any]] = {}
        self.days = days                                 # of the bars the function was given
        self.needs = 0.0
        self.first, self.holds = first, False            # the bar of the first decision; whether hold() was used, which begins there

    def compared(self, *sides: Any) -> None:
        for side in sides:
            if isinstance(side, Column):
                self.needs = max(self.needs, side.needs, _missing_at_start(side))


_notes: contextvars.ContextVar[Optional[_Notes]] = contextvars.ContextVar("strategy_columns", default=None)


def _missing_at_start(column: pd.Series) -> int:
    if column.dtype.kind != "f":
        return 0
    known = np.flatnonzero(~np.isnan(column.to_numpy()))
    return int(known[0]) if len(known) else 0


def _future(what: str, hint: str) -> FutureDataError:
    return FutureDataError(msg("{what} 用到了以后的数据，当天还不知道", what=what), hint=hint)


def _hint(other: Any) -> Optional[str]:
    """What to write when ``other`` stands where a number or a column is meant."""
    return BRACKETS if callable(other) else msg("数字不要加引号。") if isinstance(other, str) else None


class Column(pd.Series):
    """A pandas column that knows whether it holds prices, volumes or neither (``kind``: price, shares, none), how many days before its
    first good value it needs, and that refuses to look ahead."""

    _metadata = [*pd.Series._metadata, "kind", "needs", "level"]
    kind = "none"
    needs = 0
    level: Optional[np.ndarray] = None           # a difference of prices (MACD): the prices, what "equal" is measured against
    plain: Optional[str] = None                  # "close" for bars.close itself, not for anything made of it

    @property
    def _constructor(self):
        return Column

    def __bool__(self) -> bool:
        raise StrategyError(msg("一整列不能直接当成是或否"),
                            hint=msg("几个条件一起用时写 (条件一) & (条件二)，或者用 |，每个条件加括号；不能用 and、or、not、if。"))

    __nonzero__ = __bool__

    def __getitem__(self, key: Any) -> Any:
        if isinstance(key, numbers.Integral) and not isinstance(key, bool):
            raise StrategyError(msg("列后面的方括号里不能写 {n}", n=key), hint=msg("前一天的值写 .shift(1)，整列一起算，不用取某一天。"))
        return super().__getitem__(key)

    # -- comparisons and sums --------------------------------------------- #

    def _cmp_method(self, other: Any, op: Callable) -> Any:
        side = other if isinstance(other, (pd.Series, np.ndarray, numbers.Real, np.number)) else None
        if side is None:
            if callable(other) or other is None or isinstance(other, str):
                raise StrategyError(msg("一列数不能和 {other} 比较", other=getattr(other, "__name__", None) or repr(other)[:40]), hint=_hint(other))
            return super()._cmp_method(other, op)
        _same_days(self, other)
        theirs = np.asarray(other)
        if self.dtype.kind not in "fiu" or theirs.dtype.kind not in "fiu":
            return super()._cmp_method(other, op)
        notes = _notes.get()
        if notes is not None:
            notes.compared(self, other)
        mine, theirs = self.to_numpy(dtype=float), theirs.astype(float)
        name = op.__name__
        unit = next((side.level for side in (self, other) if isinstance(side, Column) and side.level is not None and len(side.level) == len(mine)), 1.0)
        if name in ("eq", "ne"):
            same = indicators.compare(mine, ">=", theirs, unit) & indicators.compare(mine, "<=", theirs, unit)
            result = same if name == "eq" else ~same
        else:
            result = indicators.compare(mine, {"gt": ">", "lt": "<", "ge": ">=", "le": "<="}[name], theirs, unit)
        return _column(result, self.index, "none", max(self.needs, getattr(other, "needs", 0)))

    def _arith_method(self, other: Any, op: Callable) -> Any:
        if isinstance(other, str) or other is None or callable(other):
            raise StrategyError(msg("一列数不能和 {other} 计算", other=getattr(other, "__name__", None) or repr(other)[:40]), hint=_hint(other))
        _same_days(self, other)
        with np.errstate(divide="ignore", invalid="ignore"):
            result = super()._arith_method(other, op)
        name = op.__name__.strip("_")
        kind = joined_scale(_SIGNS[name], *((self.kind, _kind(other)) if not name.startswith("r") else (_kind(other), self.kind))) \
            if name in _SIGNS else None
        result.kind, result.needs = kind or "none", max(self.needs, getattr(other, "needs", 0))
        return result

    def __array_ufunc__(self, ufunc, method, *inputs, **more):
        result = super().__array_ufunc__(ufunc, method, *inputs, **more)
        if isinstance(result, Column):
            result.kind = "none" if ufunc not in (np.maximum, np.minimum, np.fmax, np.fmin, np.abs, np.where) else self.kind
        return result

    # -- days -------------------------------------------------------------- #

    def shift(self, periods: Any = 1, *args: Any, **more: Any) -> "Column":
        if isinstance(periods, numbers.Real) and periods < 0:
            raise _future(f"shift({periods})", msg("前一天写 .shift(1)；.shift(-1) 是明天。"))
        result = super().shift(periods, *args, **more)
        result.kind, result.needs = self.kind, self.needs + (periods if isinstance(periods, numbers.Real) else 0)
        if self.level is not None and isinstance(periods, numbers.Integral):
            result.level = np.r_[np.full(min(int(periods), len(self)), np.nan), self.level[:max(len(self) - int(periods), 0)]]
        return result

    def diff(self, periods: Any = 1) -> "Column":
        if periods < 0:
            raise _future(f"diff({periods})", msg("和前一天比写 .diff(1)。"))
        result = super().diff(periods)
        result.kind, result.needs = self.kind, self.needs + periods
        return result

    def pct_change(self, periods: Any = 1, *args: Any, **more: Any) -> "Column":
        if periods < 0:
            raise _future(f"pct_change({periods})", msg("和前一天比写 .pct_change(1)。"))
        result = super().pct_change(periods, *args, **{"fill_method": None, **more})
        result.kind, result.needs = "none", self.needs + periods
        return result

    def rolling(self, window: Any, *args: Any, center: bool = False, **more: Any) -> Any:
        if center:
            raise _future("rolling(center=True)", msg("去掉 center=True，只看以前的天数。"))
        return super().rolling(window, *args, **more)

    def bfill(self, *args: Any, **more: Any) -> Any:
        raise _future("bfill()", msg("用以前的值填写 .ffill()，或者填一个数 .fillna(0)。"))

    backfill = bfill

    def interpolate(self, *args: Any, **more: Any) -> Any:
        raise _future("interpolate()", msg("用以前的值填写 .ffill()。"))

    def fillna(self, *args: Any, **more: Any) -> Any:
        if more.get("method") in ("bfill", "backfill"):
            return self.bfill()
        return super().fillna(*args, **more)


def is_column(value: Any) -> bool:
    return isinstance(value, pd.Series)


def _kind(value: Any) -> str:
    return value.kind if isinstance(value, Column) else "none" if isinstance(value, (pd.Series, np.ndarray)) else "number"


def _column(values: Any, index: pd.Index, kind: str, needs: float = 0) -> Column:
    out = Column(values, index=index)
    out.kind, out.needs = kind, needs
    return out


def _same_days(column: pd.Series, other: Any) -> None:
    if isinstance(other, pd.Series) and not column.index.equals(other.index) or \
            isinstance(other, np.ndarray) and other.ndim and len(other) != len(column):
        raise StrategyError(msg("两列的天数不一样（{mine} 和 {theirs}），不能一起算", mine=len(column), theirs=len(other)),
                            hint=msg("不要删掉某些天（dropna、切片）；空值会自动当作「不成立」。"))


# ------------------------------------------------------------------ #
#  The table the function gets
# ------------------------------------------------------------------ #

BAR_NAMES = (*DATA_COLUMNS, "real_close", "real_open", "real_high", "real_low", *CALENDAR_COLUMNS, "dates")


def _days_that_know_texts(index: pd.Index) -> pd.Index:
    """The days with an ``isin`` that takes texts, as a comparison does: from pandas 3 on isin(["2024-03-12"]) finds nothing and says nothing."""
    days = index.view()

    def isin(values: Any, level: Any = None) -> np.ndarray:
        given = list(values)
        return index.isin([] if not given else pd.DatetimeIndex([pd.Timestamp(str(item)) if isinstance(item, (str, int)) else pd.Timestamp(item) for item in given]))
    if isinstance(index, pd.DatetimeIndex):
        days.isin = isin
    return days


class Bars:
    """``bars``: one column for each of close, open, high, low, volume, amount, and the prices as traded real_close, real_open, real_high,
    real_low. ``bars.dates`` are the days; last_of_month, last_of_week and first_of_month say from the exchange's calendar, which is known
    beforehand, whether a day is the last session of its month, of its week, or the first of its month."""

    def __init__(self, table: pd.DataFrame):
        factor = table["factor"] if "factor" in table else 1.0
        columns = {name: _column(table[name].to_numpy(dtype=float), table.index, kind) for name, kind in DATA_COLUMNS.items() if name in table}
        for name in ("close", "open", "high", "low"):
            traded = table[f"traded_{name}"] if f"traded_{name}" in table else table[name] / factor
            columns[f"real_{name}"] = _column(traded.to_numpy(dtype=float), table.index, "none")
        columns.update({name: _column(table[name].to_numpy(dtype=bool), table.index, "none") for name in CALENDAR_COLUMNS if name in table})
        self.__dict__["_columns"] = columns
        self.__dict__["dates"] = _days_that_know_texts(table.index)
        self.__dict__["_table"] = table

    index = property(lambda self: self.dates)

    def __len__(self) -> int:
        return len(self.dates)

    def __getattr__(self, name: str) -> Any:
        if name.startswith("__") and name.endswith("__"):
            raise AttributeError(name)
        columns = self.__dict__.get("_columns", {})
        plain = name.replace("raw_", "real_", 1) if name.startswith("raw_") else name
        if plain in columns:
            column = columns[plain].copy()               # what the function does to it changes nothing for the next line
            column.plain = plain
            return column
        if name.startswith("_"):
            raise FutureDataError(msg("bars.{name} 不能用", name=name), hint=msg("行情写 bars.close、bars.volume 等。"))
        if name in ("shift", "rolling", "mean", "iloc", "loc", "ewm", "max", "min", "pct_change", "diff"):
            raise NameMistake(msg("bars 是整张行情表，不能直接 .{name}", name=name), hint=msg("先选一列，例如 bars.close.{name}。", name=name))
        raise NameMistake(msg("bars 里没有 {name}", name=name), hint=did_you_mean(name, BAR_NAMES, lambda item: f"bars.{item}"))

    def __getitem__(self, name: Any) -> Any:
        if isinstance(name, str):
            return getattr(self, name)
        raise StrategyError(msg("bars 后面的方括号里要写列名"), hint=msg('例如 bars["close"]，或者 bars.close。'))

    def __setattr__(self, name: str, value: Any) -> None:
        raise StrategyError(msg("行情不能改（bars.{name}）", name=name), hint=msg("算出来的列存成自己的变量，例如 ma = sma(bars.close, 20)。"))


# ------------------------------------------------------------------ #
#  Functions for columns
# ------------------------------------------------------------------ #

def _as_column(value: Any, what: str, example: str) -> Column:
    if isinstance(value, Column):
        return value
    if value is None:
        raise StrategyError(msg("{what} 的括号里要先写一列数据", what=what), hint=msg("例如 {example}。", example=example))
    if isinstance(value, pd.Series):
        return _column(value.to_numpy(), value.index, "none")
    plain = _on_the_days(value)
    if plain is not None:
        return plain
    if isinstance(value, Bars):
        raise StrategyError(msg("{what} 的第一项要一列数据，不是整张 bars", what=what), hint=msg("例如 {example}。", example=example))
    raise StrategyError(msg("{what} 的第一项要一列数据，这里是 {value}", what=what, value=repr(value)[:60]), hint=msg("例如 {example}。", example=example))


def _on_the_days(value: Any) -> Optional[Column]:
    """An array with one value for every bar as a column: bars.dates.isin([...]) and bars.dates.month == 5 are such arrays. None for anything else."""
    notes = _notes.get()
    if notes is None or notes.days is None or not isinstance(value, np.ndarray) or value.ndim != 1:
        return None
    if len(value) != len(notes.days):
        raise StrategyError(msg("两列的天数不一样（{mine} 和 {theirs}），不能一起算", mine=len(notes.days), theirs=len(value)),
                            hint=msg("不要删掉某些天（dropna、切片）；空值会自动当作「不成立」。"))
    return _column(value, notes.days, "none")


def _from_class(value: Any, name: str, given: Tuple[Any, ...], more: Mapping[str, Any]) -> Any:
    """The same call written in a class, on a line: self.I does it. None when it is not."""
    from backtesting.strategies.authoring import Line, Number
    line = value if isinstance(value, Line) else value.line if isinstance(value, Number) else None
    if line is not None:
        return getattr(line.desk.strategy.I, name)(line, *given, **more)
    if isinstance(value, (numbers.Real, np.number)):
        raise StrategyError(msg("{what} 要先写一列数据，这里只有数字", what=name),
                            hint=msg("写成 {what}(bars.close, 20)；在类里写 self.I.{what}(20)。", what=name))
    return None


def _record(item: indicators.Indicator, values: Mapping[str, float], source: Column, result: pd.Series, kind: str, own: bool) -> Column:
    needs = item.lookback(values) + source.needs
    out = _column(result.to_numpy(dtype=float), result.index, kind, needs)
    if item.difference:
        out.level = np.abs(source.to_numpy(dtype=float))
    notes = _notes.get()
    if notes is not None:
        key = item.key(values) if own else f"{item.key(values)}#{len(notes.lines)}"
        pane, made_of = item.pane if kind == "price" else "own", None if own else source.plain or ""
        notes.needs = max(notes.needs, needs)
        notes.lines.setdefault(key, {"values": out.to_numpy(), "kind": kind, "label": indicators.label_of(item, values, made_of), "pane": pane,
                                     "group": indicators.group_of(item, made_of, key)})
    return out


def _single(name: str, item_id: Optional[str] = None) -> Callable[..., Column]:
    """The function of an indicator made of one column: sma(bars.close, 20)."""
    item = INDICATORS[item_id or name]
    usual = {"highest": "bars.high", "lowest": "bars.low"}.get(name, "bars.close")
    example = f"{name}({usual}, {item.args[0].default:g})"

    def function(values: Any = None, *given: Any, **more: Any) -> Column:
        line = _from_class(values, name, given, more)
        if line is not None:
            return line
        column = _as_column(values, name, example)
        numbers_ = arguments(item, [value.default if isinstance(value, Param) else value for value in given], more, name, example)
        result = item.make({key: column for key in DATA_COLUMNS}, **numbers_)
        return _record(item, numbers_, column, result, "none" if item.scale == "none" else column.kind, _is_plain(column, item))
    function.__name__ = function.__qualname__ = name
    function.__doc__ = f"{example}: {item.label}"
    return function


def _is_plain(column: Column, item: indicators.Indicator) -> bool:
    """Whether the column is the one the indicator is usually made of: then its line has the usual name."""
    return column.plain == {"highest": "high", "lowest": "low", "volume_sma": "volume"}.get(item.id, "close")


sma, ema, rsi = _single("sma"), _single("ema"), _single("rsi")
highest, lowest = _single("highest"), _single("lowest")
change_pct, volatility = _single("change_pct"), _single("volatility")


def _family(name: str, members: Tuple[str, ...], whole_bars: bool) -> Callable[..., Tuple[Column, ...]]:
    items = [INDICATORS[member] for member in members]
    example = f"{name}(bars)" if whole_bars else f"{name}(bars.close)"

    def function(values: Any = None, *given: Any, **more: Any) -> Any:
        if whole_bars:
            table, plain = _table_of(values, name, example), True
            column = _column(table["close"].to_numpy(), table["close"].index, "price")
        else:
            line = _from_class(values, name, given, more)
            if line is not None:
                return line
            column = _as_column(values, name, example)
            table, plain = {key: column for key in DATA_COLUMNS}, _is_plain(column, items[0])
        usual = "".join(f", {arg.default:g}" for arg in items[0].args)
        numbers_ = arguments(items[0], [value.default if isinstance(value, Param) else value for value in given], more, name,
                             example.replace(")", f"{usual})"))
        made = tuple(_record(item, numbers_, column, item.make(table, **numbers_), "none" if item.scale == "none" else column.kind, plain)
                     for item in items)
        return made if len(made) > 1 else made[0]
    function.__name__ = function.__qualname__ = name
    function.__doc__ = f"{example}: {', '.join(item.label for item in items)}"
    return function


def _table_of(values: Any, name: str, example: str) -> Any:
    if isinstance(values, Bars):
        return values._table if "_table" in values.__dict__ else values
    raise StrategyError(msg("{what} 的第一项要整张 bars", what=name), hint=msg("例如 {example}。", example=example))


macd = _family("macd", ("macd_dif", "macd_dea", "macd_hist"), False)
boll = _family("boll", ("boll_upper", "boll_mid", "boll_lower"), False)
kdj = _family("kdj", ("kdj_k", "kdj_d"), True)
atr = _family("atr", ("atr",), True)


def crossed(left: Any, right: Any, up: bool) -> Column:
    """cross_above / cross_below of columns: true on the day of the cross."""
    left, right = (side if (column := _on_the_days(side)) is None else column for side in (left, right))
    base = left if isinstance(left, pd.Series) else right
    sides = [side if isinstance(side, Column) else _column(side.to_numpy(), side.index, "none") if isinstance(side, pd.Series)
             else _column(np.full(len(base), float(side)), base.index, "none") for side in (left, right)]
    _same_days(*sides)
    now, before = (operator.gt, operator.le) if up else (operator.lt, operator.ge)
    return now(sides[0], sides[1]) & before(sides[0].shift(1), sides[1].shift(1)).fillna(False).astype(bool)


def hold(enter: Any, leave: Any) -> Column:
    """1 from a day on which ``enter`` is true until ``leave`` is, else 0: ``return hold(cross_above(a, b), close < stop)``.
    While nothing is held only ``enter`` counts, while something is only ``leave``. It begins with nothing on the day of the first decision: a
    condition that was true before the start is no purchase, and the result does not depend on how many earlier bars were loaded."""
    enter, leave = (_as_column(side, "hold", "hold(买入条件, 卖出条件)") for side in (enter, leave))
    _same_days(enter, leave)
    if enter.dtype.kind != "b" or leave.dtype.kind != "b":
        raise StrategyError(msg("hold 要两列是或否"), hint=msg("例如 hold(bars.close > ma, bars.close < ma)。"))
    notes, first = _notes.get(), 0
    if notes is not None:
        notes.holds, first = True, notes.first
    out, held = np.zeros(len(enter)), False
    for at, (into, out_of) in enumerate(zip(enter.tolist(), leave.tolist())):
        held = (not out_of if held else into) and at >= first
        out[at] = held
    return _column(out, enter.index, "none", max(enter.needs, leave.needs))


_PRICE_COLUMNS = ("open", "high", "low", "close", "prev_close", "vwap", *TRADED_COLUMNS)


# ------------------------------------------------------------------ #
#  Calling the function
# ------------------------------------------------------------------ #

def _run(function: Callable[..., Any], table: pd.DataFrame, args: Tuple[Any, ...], more: Mapping[str, Any], first: int = 0) -> Tuple[Any, _Notes]:
    notes = _Notes(first, table.index)
    token = _notes.set(notes)
    try:
        return function(Bars(table), *args, **more), notes
    finally:
        _notes.reset(token)


def own_column(function: Callable[..., Any], table: pd.DataFrame, args: Tuple[Any, ...], more: Mapping[str, Any], name: str, first: int = 0) \
        -> Tuple[Column, float]:
    """(column, days it needs) of an own formula given to self.I(...). Its kind is found by trying: twice the prices give twice the values of a
    price. "" when they give neither that nor the same: such a formula mixes prices with fixed numbers and means nothing after an ex-date."""
    def values_of(bars: pd.DataFrame) -> Tuple[Any, np.ndarray, _Notes]:
        result, notes = _run(function, bars, args, more, first)
        return result, _checked(result, bars, name).astype(float), notes
    result, values, notes = values_of(table)
    kind = "none"
    for tried, names in (("price", _PRICE_COLUMNS), ("shares", ("volume",))):
        again = values_of(table.assign(**{key: table[key] * 2.0 for key in names if key in table}))[1]
        if np.allclose(again, values * 2.0, rtol=1e-6, atol=0.0, equal_nan=True) and np.nanmax(np.abs(values), initial=0.0) > 0:
            kind = tried
        elif not np.allclose(again, values, rtol=1e-6, atol=1e-9, equal_nan=True):
            kind = ""
        if kind != "none":
            break
    column = _column(values, table.index, kind, getattr(result, "needs", 0))
    return column, max(notes.needs, column.needs, _missing_at_start(column))


def formula(function: Callable[..., Any], args: Tuple[Any, ...], more: Mapping[str, Any], name: str, first: int = 0) -> Callable[[pd.DataFrame], np.ndarray]:
    """What works out an own formula on another table of bars: one value per bar (analyzer/lookahead.py, every_day)."""
    return lambda table: _checked(_run(function, table, args, more, first)[0], table, name).astype(float)


def _checked(result: Any, table: pd.DataFrame, name: str) -> np.ndarray:
    """What a function gave back as an array with one value per bar; a clear error for everything else."""
    usage = msg("最后一行写 return 一列，例如 return sma(bars.close, 10) > sma(bars.close, 30)。")
    if result is None:
        raise StrategyError(msg("{name} 没有返回值", name=name), hint=usage)
    if isinstance(result, tuple):
        raise StrategyError(msg("{name} 返回了 {count} 样东西，只能返回一列", name=name, count=len(result)), hint=usage)
    if isinstance(result, pd.DataFrame):
        if result.shape[1] != 1:
            raise StrategyError(msg("{name} 返回了一张表，要返回一列", name=name), hint=usage)
        result = result.iloc[:, 0]
    if isinstance(result, (str, numbers.Real, np.number, np.bool_)):
        raise StrategyError(msg("{name} 返回了 {value}，要返回每天一个值的一列", name=name, value=repr(result.item() if hasattr(result, "item") else result)[:60]),
                            hint=msg("一直持有写 return bars.close > 0；其他情况返回一个比较，例如 return bars.close > sma(bars.close, 20)。"))
    if isinstance(result, list):
        result = np.asarray(result)
    if not isinstance(result, (pd.Series, np.ndarray)):
        raise StrategyError(msg("{name} 返回了 {kind}，要返回每天一个值的一列", name=name, kind=type(result).__name__), hint=usage)
    if len(result) != len(table) or isinstance(result, pd.Series) and not result.index.equals(table.index):
        raise StrategyError(msg("{name} 返回了 {given} 个值，行情有 {days} 天，要每天一个", name=name, given=len(result), days=len(table)),
                            hint=msg("不要删掉某些天（dropna、切片）；空值会自动当作空仓。"))
    values = result.to_numpy() if isinstance(result, pd.Series) else result
    if values.dtype.kind in "OUS":
        try:
            values = np.array([np.nan if item is None or item is pd.NA else float(item) for item in values])
        except (TypeError, ValueError):
            strange = next(item for item in values if not isinstance(item, (numbers.Real, type(None))))
            raise StrategyError(msg("{name} 返回的列里有 {value}，不是数字", name=name, value=repr(strange.item() if hasattr(strange, "item") else strange)[:60]),
                                hint=msg("持有写 True 或 1，空仓写 False 或 0，半仓写 0.5。")) from None
    return values


def wanted_shares(function: Callable[..., Any], table: pd.DataFrame, params: Mapping[str, Any], name: str = "position", first: int = 0) \
        -> Tuple[np.ndarray, _Notes, int, Optional[str]]:
    """(the share wanted at every close, notes, how many later days had no value, the first of them). A day without a value is 0; a value
    outside 0..1 is an error that names the day. ``first``: the bar of the first decision, on which hold() begins."""
    result, notes = _run(function, table, (), params, first)
    values = _checked(result, table, name).astype(float)
    known = np.isfinite(values)
    wrong = np.flatnonzero(known & ((values < -1e-9) | (values > 1 + 1e-9)))
    if len(wrong):
        value = values[wrong[0]]
        few = len(np.unique(np.round(values[known], 6))) <= 10       # a handful of sizes, not a price of every day
        hint = (msg("不支持做空；空仓写 0。") if value < 0 and few else
                msg("0.5 是半仓，1 是满仓；{value} 要写成 {share}。", value=f"{value:g}", share=f"{value / 100:g}") if 1 < value <= 100 and few else
                msg("要返回的是仓位，不是价格或指标：写一个比较，例如 bars.close > sma(bars.close, 20)。"))
        raise StrategyError(msg("{name} 在这一天给出的仓位是 {value}，要在 0（空仓）到 1（满仓）之间", name=name, value=f"{value:g}"),
                            kind="order", hint=hint, bar_date=as_day(table.index[wrong[0]]))
    if isinstance(result, Column):
        notes.needs = max(notes.needs, result.needs)
    begins = int(np.flatnonzero(known)[0]) if known.any() else len(values)
    gaps = np.flatnonzero(~known[begins:]) + begins
    notes.needs = max(notes.needs, begins if known.any() else 0)
    return np.where(known, np.clip(values, 0.0, 1.0), 0.0), notes, len(gaps), as_day(table.index[gaps[0]]) if len(gaps) else None


def function_params(function: Callable[..., Any]) -> Dict[str, Param]:
    """The parameters of ``position(bars, fast=Param(...), n=20)``; a plain default is a parameter without limits."""
    try:
        listed = list(inspect.signature(function).parameters.values())
    except (TypeError, ValueError):
        raise StrategyError(msg("position 要是一个函数"), kind="load") from None
    named = [item for item in listed if item.kind in (item.POSITIONAL_ONLY, item.POSITIONAL_OR_KEYWORD, item.KEYWORD_ONLY)]
    if not named:
        raise StrategyError(msg("position 的括号里要先写 bars"), kind="load", hint="def position(bars):")
    out = {}
    for item in named[1:]:
        if item.default is item.empty:
            raise StrategyError(msg("参数 {name} 没有默认值", name=item.name), kind="load",
                                hint=msg('写成 {name}=Param(20, 5, 120, "名字") 或 {name}=20。', name=item.name))
        out[item.name] = item.default if isinstance(item.default, Param) else Param(item.default)
    return out


class PositionStrategy(Strategy):
    """Trades what a position function wants. ``of(function)`` makes the class for one."""

    function: Optional[Callable[..., Any]] = None

    @classmethod
    def of(cls, function: Callable[..., Any], name: Optional[str] = None) -> type:
        params = function_params(function)
        return type(function.__name__, (cls,), {"function": staticmethod(function), "名称": name or function.__name__, "_params": params,
                                                "__doc__": function.__doc__})

    def init(self) -> None:
        table = self._desk.whole()
        first = self._desk.first
        self._wanted, notes, gaps, first_gap = wanted_shares(type(self).function, table, self.parameters, first=first)
        self._holds_from = first if notes.holds else None
        for key, line in notes.lines.items():
            self._desk.feed.add_indicator(key, line["values"], line["kind"] == "price", share_like=line["kind"] == "shares",
                                          label=line["label"], pane=line["pane"], group=line["group"])
        self._desk.looked_back(notes.needs)
        self._acted_on: Optional[float] = None           # the wanted share the holding was last brought to
        self._days = [as_day(day) for day in table.index]
        if gaps:
            self._gaps = (gaps, first_gap)

    def wanted(self) -> List[List[Any]]:
        """[day, share] of every bar, for the look-ahead test."""
        return [[day, value] for day, value in zip(self._days, self._wanted.tolist())]

    def formulas(self) -> List[Callable[[pd.DataFrame], np.ndarray]]:
        """The function itself as something that can be worked out on another table of bars."""
        first = self._desk.first
        return [lambda table: wanted_shares(type(self).function, table, self.parameters, first=first)[0]]

    def next(self) -> None:
        if self._holds_from not in (None, self._desk.at):            # the run began later, on the first day with all indicators
            with contextlib.redirect_stdout(io.StringIO()):         # what it prints is in the log already
                self._wanted = wanted_shares(type(self).function, self._desk.whole(), self.parameters, first=self._desk.at)[0]
        self._holds_from = None
        if getattr(self, "_gaps", None):
            count, first = self._gaps
            self._once("gaps", msg("position 有 {count} 天没有算出值（NaN），这些天按空仓处理，第一天是 {day}", count=count, day=first))
        share = float(self._wanted[self._desk.at])
        held = self.position
        if any(order.order_type in ("market", "limit") for order in self.get_pending_orders(direction="sell")):
            return                                       # a sale that could not fill yet goes on by itself
        if not held:
            if share > 0:
                self._acted_on = share
                super().buy(share)
        elif share <= 0:
            self.close()
        elif self._acted_on is not None and abs(share - self._acted_on) > 1e-9:
            self._adjust(held, share)

    def _adjust(self, held: Any, share: float) -> None:
        """More or less of what is held, once for every change of the wanted share, and again while a purchase did not fill. It is traded in whole
        lots, never more than is asked for: what is less than one lot away from the wish is no order (DECISIONS 56)."""
        surplus = held.quantity - math.floor(share * self.equity / self._desk.close(0) + 1e-9)
        lots = self._engine.whole_lots(self.data.symbol, surplus)
        if lots < 0 and super().buy(share - held.weight, add=True) is not None:
            self._asked = share
            return
        self._acted_on = share
        if lots > 0:
            super().sell(quantity=lots)
        elif not lots:
            self._once("lots", msg("想要的仓位变了，但和现在相差不到一手，没有下单。一手的钱占本金太多时，仓位只能大致做到。"))

    def on_trade(self, trade: Any) -> None:
        if trade.direction == "buy" and getattr(self, "_asked", None) is not None:
            self._acted_on, self._asked = self._asked, None
