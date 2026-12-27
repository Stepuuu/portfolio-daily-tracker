"""The indicators of rules and of own strategies: one list, one formula each, nothing that looks ahead.

Every function takes whole columns (pandas Series, ascending days) and gives a column of the same length; the value on bar t
comes from bar t and earlier ones. A value that does not exist yet is NaN, never 0. They are worked out on one table without
steps (prices times the growth factor F, volume divided by the share factor S; see contracts.py), and whoever reads them on day
t scales the result to that day: ``scale`` says how.

    price     divide by F(t)     sma ema macd boll atr highest lowest ...
    shares    multiply by S(t)   volume, volume_sma
    none      as it is           rsi, kdj, change_pct, volatility, amount

Formulas (x: the column, n: the number of days; "exact" means nothing before the window counts):

    sma            mean of the last n values, today included. Exact
    ema            a * x(t) + (1 - a) * ema(t-1) with a = 2 / (n + 1); starts with the first value of the column
    rsi            Wilder: mean gain and mean loss of the first n changes, then avg = (avg * (n - 1) + new) / n;
                   100 - 100 / (1 + gain / loss); 100 without a loss; NaN while the price has not moved at all
    macd_dif       ema(close, fast) - ema(close, slow)
    macd_dea       ema(macd_dif, signal)
    macd_hist      macd_dif - macd_dea. Many Chinese charts show twice this number
    boll_mid       sma(close, n); boll_upper / boll_lower: that plus / minus width times the standard deviation of the
                   same n closes, all of them and not a sample: divided by n (Bollinger 2001; every chart does it so)
    atr            Wilder's average of the true range max(high - low, |high - close before|, |low - close before|)
    highest(_close), lowest(_close)
                   highest high (close), lowest low (close) of the n days BEFORE today, so "close > highest" is a new high
    volume_sma     mean volume of the last n days, today included
    change_pct     (close / close n days ago - 1) * 100
    volatility     sample standard deviation of the last n daily log returns, times sqrt(252), times 100
    kdj_k, kdj_d   rsv = 100 * (close - lowest low) / (highest high - lowest low) of the last n days, today included; 50 when
                   both are equal. K = ((k - 1) * K(t-1) + rsv) / k and D = ((d - 1) * D(t-1) + K) / d; K starts with the first
                   rsv, D with the first K. J = 3 * K - 2 * D

The numbers agree with factors/technical.py (tests/backtesting/test_indicators.py), KDJ apart from its missing 1e-8.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Callable, Dict, Mapping, Optional, Tuple

import numpy as np
import pandas as pd

from core.texts import msg

#: Two numbers this close (relative, or to their unit) are the same number: no ">" and no "<" between them.
EQUAL = 1e-9
MAX_PERIOD = 1000


# ------------------------------------------------------------------ #
#  Equal, above, below
# ------------------------------------------------------------------ #

def above(left: Any, right: Any, unit: Any = 1.0) -> np.ndarray:
    """left > right by more than rounding: the difference is over 1e-9 of the largest of |left|, |right| and ``unit``.

    ``unit`` is 1, and the close for differences of prices (MACD), so that a flat price does not make a signal of 1e-16. A
    missing value is not above anything. Numbers or arrays; "below" is above(right, left)."""
    left, right = np.asarray(left, dtype=float), np.asarray(right, dtype=float)
    with np.errstate(invalid="ignore"):
        slack = EQUAL * np.maximum(np.maximum(np.abs(left), np.abs(right)), np.nan_to_num(np.abs(unit), nan=1.0))
        return (left - right) > slack


def known(*values: Any) -> np.ndarray:
    """True where none of the values is missing."""
    out: Any = True
    for value in values:
        out = out & ~np.isnan(np.asarray(value, dtype=float))
    return np.asarray(out)


def compare(left: Any, op: str, right: Any, unit: Any = 1.0) -> np.ndarray:
    """One of > < >= <= with the rule of ``above``; False where a value is missing."""
    if op == ">":
        return above(left, right, unit)
    if op == "<":
        return above(right, left, unit)
    if op == ">=":
        return known(left, right) & ~above(right, left, unit)
    if op == "<=":
        return known(left, right) & ~above(left, right, unit)
    raise ValueError(f"unknown comparison {op!r}")


# ------------------------------------------------------------------ #
#  Formulas
# ------------------------------------------------------------------ #

def _like(column: pd.Series, values: np.ndarray) -> pd.Series:
    return pd.Series(values, index=column.index)


def _windows(column: pd.Series, n: int, work: Callable[[np.ndarray], np.ndarray]) -> pd.Series:
    """``work`` over every full window of n values: nothing before the window leaves a trace, not even in the rounding."""
    values = column.to_numpy(dtype=float)
    out = np.full(len(values), np.nan)
    if len(values) >= n:
        out[n - 1:] = work(np.lib.stride_tricks.sliding_window_view(values, n))
    return _like(column, out)


def sma(values: pd.Series, n: int = 20) -> pd.Series:
    return _windows(values, n, lambda window: window.mean(axis=1))


def deviation(values: pd.Series, n: int, sample: bool = True) -> pd.Series:
    """Standard deviation of the last n values, as of a sample (n - 1 in the denominator) or of the values themselves (n)."""
    return _windows(values, n, lambda window: window.std(axis=1, ddof=int(sample)) if n > 1 else np.full(len(window), np.nan))


def ema(values: pd.Series, n: int = 20) -> pd.Series:
    return values.astype(float).ewm(span=n, adjust=False).mean()


def wilder(values: np.ndarray, n: int) -> np.ndarray:
    """Wilder's average: the mean of the first n values, then (average * (n - 1) + value) / n. A gap starts it again."""
    out, total, count = np.full(len(values), np.nan), 0.0, 0
    for at, value in enumerate(values.tolist()):
        if not math.isfinite(value):
            total, count = 0.0, 0
            continue
        count += 1
        total = total + value if count < n else (total + value) / n if count == n else (total * (n - 1) + value) / n
        if count >= n:
            out[at] = total
    return out


def rsi(close: pd.Series, n: int = 14) -> pd.Series:
    prices = close.to_numpy(dtype=float)
    change = np.full(len(prices), np.nan)
    change[1:] = prices[1:] - prices[:-1]
    with np.errstate(invalid="ignore"):          # a price that stood still over an ex-date moves by 1e-16 on the table
        change[1:][np.abs(change[1:]) <= EQUAL * np.maximum(np.abs(prices[1:]), np.abs(prices[:-1]))] = 0.0
        gain, loss = wilder(np.where(change < 0, 0.0, change), n), wilder(np.where(change > 0, 0.0, -change), n)
        out = np.where(loss > 0, 100.0 - 100.0 / (1.0 + gain / np.where(loss > 0, loss, 1.0)), np.where(gain > 0, 100.0, np.nan))
    return _like(close, np.where(known(gain, loss), out, np.nan))


def macd(close: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> Tuple[pd.Series, pd.Series, pd.Series]:
    """(dif, dea, dif - dea)."""
    dif = ema(close, fast) - ema(close, slow)
    dea = ema(dif, signal)
    return dif, dea, dif - dea


def boll(close: pd.Series, n: int = 20, width: float = 2.0) -> Tuple[pd.Series, pd.Series, pd.Series]:
    """(upper, middle, lower)."""
    middle, spread = sma(close, n), deviation(close, n, sample=False) * width
    return middle + spread, middle, middle - spread


def atr(high: pd.Series, low: pd.Series, close: pd.Series, n: int = 14) -> pd.Series:
    before = close.shift(1).to_numpy(dtype=float)
    top, bottom = high.to_numpy(dtype=float), low.to_numpy(dtype=float)
    ranges = np.maximum(top - bottom, np.maximum(np.abs(top - before), np.abs(bottom - before)))
    return _like(close, wilder(ranges, n))       # the first bar has no close before it: NaN, not high - low


def highest(values: pd.Series, n: int = 20) -> pd.Series:
    return values.shift(1).rolling(n).max()


def lowest(values: pd.Series, n: int = 20) -> pd.Series:
    return values.shift(1).rolling(n).min()


def change_pct(close: pd.Series, n: int = 1) -> pd.Series:
    return (close / close.shift(n) - 1.0) * 100.0


def volatility(close: pd.Series, n: int = 20) -> pd.Series:
    with np.errstate(divide="ignore", invalid="ignore"):
        steps = np.log(close.astype(float) / close.shift(1))
    return deviation(steps, n) * (math.sqrt(252) * 100.0)


def _smoothed(values: np.ndarray, n: float) -> np.ndarray:
    out, last = np.full(len(values), np.nan), math.nan
    for at, value in enumerate(values.tolist()):
        if math.isfinite(value):
            last = value if math.isnan(last) else ((n - 1) * last + value) / n
        out[at] = last
    return out


def kdj(high: pd.Series, low: pd.Series, close: pd.Series, n: int = 9, k: int = 3, d: int = 3) \
        -> Tuple[pd.Series, pd.Series, pd.Series]:
    """(K, D, J)."""
    top = high.rolling(n).max().to_numpy(dtype=float)
    bottom = low.rolling(n).min().to_numpy(dtype=float)
    price = close.to_numpy(dtype=float)
    span = top - bottom
    flat = known(top, bottom) & ~above(top, bottom)
    with np.errstate(divide="ignore", invalid="ignore"):
        rsv = np.where(flat, 50.0, 100.0 * (price - bottom) / np.where(flat, 1.0, span))
    fast = _smoothed(rsv, k)
    slow = _smoothed(fast, d)
    return _like(close, fast), _like(close, slow), _like(close, 3 * fast - 2 * slow)


# ------------------------------------------------------------------ #
#  The list: what a rule can name, what self.I offers, what the form shows
# ------------------------------------------------------------------ #

@dataclass(frozen=True)
class Arg:
    """A number of an indicator."""
    key: str
    label: str
    default: float
    min: float
    max: float
    whole: bool = True
    full: str = ""                               # with the name of the indicator: 均线天数

    def to_dict(self) -> Dict[str, Any]:
        """As the pages contract writes it."""
        return {"key": self.key, "label": self.label, "default": self.default, "min": self.min, "max": self.max}


@dataclass(frozen=True)
class Indicator:
    id: str
    label: str                                   # its name in a list: 均线
    unit: str                                    # price, shares, money, percent, index: what may be compared with what
    scale: str                                   # price, shares, none: how a value is brought to the prices of a day
    make: Callable[..., pd.Series]               # (table, **args) -> column on the table's own scale
    args: Tuple[Arg, ...] = ()
    lookback: Callable[[Mapping[str, float]], float] = lambda args: 0        # bars before its value can be trusted
    pane: str = "own"                            # price: drawn over the candles
    group: str = ""                              # lines of one group share a pane
    short: Any = ""                              # {period} ... are replaced: SMA {period}; or a function of the numbers that gives a text
    difference: bool = False                     # a difference of prices, around 0: not comparable with a price

    @property
    def single(self) -> bool:
        """Written with ``period`` in a rule; those with several numbers with ``args``."""
        return len(self.args) == 1 and self.args[0].key == "period"

    def name(self, args: Mapping[str, float]) -> str:
        """The name of its line: SMA 20."""
        shown = {key: f"{value:g}" for key, value in args.items()}
        return self.short(shown) if callable(self.short) else self.short.format(**shown) or self.label

    def key(self, args: Mapping[str, float]) -> str:
        """A name for programs: sma_20, boll_upper_20_2."""
        return "_".join([self.id, *(f"{args[item.key]:g}" for item in self.args)])

    def to_dict(self) -> Dict[str, Any]:
        """As GET /strategies/library lists it."""
        return {"id": self.id, "label": self.label, "unit": self.unit, "args": [item.to_dict() for item in self.args]}


def _days(full: str, default: int, low: int = 1) -> Tuple[Arg, ...]:
    return (Arg("period", msg("天数"), default, low, MAX_PERIOD, full=full),)


_MACD = (Arg("fast", msg("快线天数"), 12, 1, MAX_PERIOD, full=msg("MACD 快线天数")),
         Arg("slow", msg("慢线天数"), 26, 1, MAX_PERIOD, full=msg("MACD 慢线天数")),
         Arg("signal", msg("信号线天数"), 9, 1, MAX_PERIOD, full=msg("MACD 信号线天数")))
_BOLL = (Arg("period", msg("天数"), 20, 2, MAX_PERIOD, full=msg("布林带天数")),
         Arg("width", msg("几倍标准差"), 2, 0.1, 10, False, msg("布林带几倍标准差")))
_KDJ = (Arg("n", msg("天数"), 9, 1, MAX_PERIOD, full=msg("KDJ 天数")), Arg("k", msg("K 的平滑天数"), 3, 1, 100, full=msg("K 的平滑天数")),
        Arg("d", msg("D 的平滑天数"), 3, 1, 100, full=msg("D 的平滑天数")))

# An average that never forgets is within 0.1 % of the one over the whole history after these many days: (1 - 2 / (n + 1)) ** (3.5 n)
# and (1 - 1 / n) ** (7 n) are both below 0.001.
_EMA, _WILDER = 3.5, 7.0


def _whole(args: Mapping[str, float]) -> float:
    return args["period"]


def _macd_days(args: Mapping[str, float]) -> float:
    return _EMA * max(args["fast"], args["slow"])


def _macd_dea_days(args: Mapping[str, float]) -> float:
    return _macd_days(args) + _EMA * args["signal"]


def _column(name: str) -> Callable[..., pd.Series]:
    return lambda table: table[name].astype(float)


_ALL = (
    Indicator("close", msg("收盘价"), "price", "price", _column("close"), pane="price", group="price"),
    Indicator("open", msg("开盘价"), "price", "price", _column("open"), pane="price", group="price"),
    Indicator("high", msg("最高价"), "price", "price", _column("high"), pane="price", group="price"),
    Indicator("low", msg("最低价"), "price", "price", _column("low"), pane="price", group="price"),
    Indicator("volume", msg("成交量"), "shares", "shares", _column("volume"), group="volume"),
    Indicator("amount", msg("成交额"), "money", "none", _column("amount"), group="amount"),
    Indicator("sma", msg("均线"), "price", "price", lambda t, period: sma(t["close"], period), _days(msg("均线天数"), 20), _whole,
              "price", "price", "SMA {period}"),
    Indicator("ema", msg("指数均线"), "price", "price", lambda t, period: ema(t["close"], period), _days(msg("指数均线天数"), 20),
              lambda a: _EMA * a["period"], "price", "price", "EMA {period}"),
    Indicator("rsi", "RSI", "index", "none", lambda t, period: rsi(t["close"], period), _days(msg("RSI 天数"), 14),
              lambda a: _WILDER * a["period"], "own", "rsi", "RSI {period}"),
    Indicator("macd_dif", "MACD DIF", "price", "price", lambda t, fast, slow, signal: macd(t["close"], fast, slow, signal)[0],
              _MACD, _macd_days, "own", "macd", "DIF {fast}/{slow}", True),
    Indicator("macd_dea", "MACD DEA", "price", "price", lambda t, fast, slow, signal: macd(t["close"], fast, slow, signal)[1],
              _MACD, _macd_dea_days, "own", "macd", "DEA {fast}/{slow}/{signal}", True),
    Indicator("macd_hist", msg("MACD 柱（DIF 减 DEA，没有乘 2）"), "price", "price",
              lambda t, fast, slow, signal: macd(t["close"], fast, slow, signal)[2],
              _MACD, _macd_dea_days, "own", "macd", "MACD {fast}/{slow}/{signal}", True),
    Indicator("boll_upper", msg("布林带上轨"), "price", "price", lambda t, period, width: boll(t["close"], period, width)[0],
              _BOLL, _whole, "price", "price", "BOLL+ {period}/{width}"),
    Indicator("boll_mid", msg("布林带中轨"), "price", "price", lambda t, period, width: boll(t["close"], period, width)[1],
              _BOLL, _whole, "price", "price", "BOLL {period}"),
    Indicator("boll_lower", msg("布林带下轨"), "price", "price", lambda t, period, width: boll(t["close"], period, width)[2],
              _BOLL, _whole, "price", "price", "BOLL- {period}/{width}"),
    Indicator("atr", msg("平均真实波幅 ATR"), "price", "price", lambda t, period: atr(t["high"], t["low"], t["close"], period),
              _days(msg("ATR 天数"), 14), lambda a: _WILDER * a["period"], "own", "atr", "ATR {period}", True),
    Indicator("highest_close", msg("之前 N 天最高收盘价"), "price", "price", lambda t, period: highest(t["close"], period),
              _days(msg("最高收盘价看几天"), 20), lambda a: a["period"] + 1, "price", "price", lambda a: msg("最高收盘价 {period}", **a)),
    Indicator("lowest_close", msg("之前 N 天最低收盘价"), "price", "price", lambda t, period: lowest(t["close"], period),
              _days(msg("最低收盘价看几天"), 20), lambda a: a["period"] + 1, "price", "price", lambda a: msg("最低收盘价 {period}", **a)),
    Indicator("highest", msg("之前 N 天最高价"), "price", "price", lambda t, period: highest(t["high"], period),
              _days(msg("最高价看几天"), 20), lambda a: a["period"] + 1, "price", "price", lambda a: msg("最高价 {period}", **a)),
    Indicator("lowest", msg("之前 N 天最低价"), "price", "price", lambda t, period: lowest(t["low"], period),
              _days(msg("最低价看几天"), 20), lambda a: a["period"] + 1, "price", "price", lambda a: msg("最低价 {period}", **a)),
    Indicator("volume_sma", msg("均量"), "shares", "shares", lambda t, period: sma(t["volume"], period), _days(msg("均量天数"), 20), _whole,
              "own", "volume", lambda a: msg("均量 {period}", **a)),
    Indicator("change_pct", msg("N 天涨跌幅"), "percent", "none", lambda t, period: change_pct(t["close"], period), _days(msg("涨跌幅看几天"), 1),
              lambda a: a["period"] + 1, "own", "change", lambda a: msg("涨跌幅 {period}", **a)),
    Indicator("volatility", msg("年化波动率"), "percent", "none", lambda t, period: volatility(t["close"], period), _days(msg("波动率天数"), 20, 2),
              lambda a: a["period"] + 1, "own", "volatility", lambda a: msg("年化波动率 {period}", **a)),
    Indicator("kdj_k", "KDJ K", "index", "none", lambda t, n, k, d: kdj(t["high"], t["low"], t["close"], n, k, d)[0],
              _KDJ, lambda a: a["n"] + _WILDER * a["k"], "own", "kdj", "K {n}/{k}"),
    Indicator("kdj_d", "KDJ D", "index", "none", lambda t, n, k, d: kdj(t["high"], t["low"], t["close"], n, k, d)[1],
              _KDJ, lambda a: a["n"] + _WILDER * (a["k"] + a["d"]), "own", "kdj", "D {n}/{k}/{d}"),
)

#: By id, in the order the form shows them.
INDICATORS: Dict[str, Indicator] = {item.id: item for item in _ALL}


def label_of(item: Indicator, args: Mapping[str, float], source: Optional[str] = None) -> str:
    """The name of a line, always the indicator and its numbers: SMA 20, 均量 20. ``source``: the column of the bars it was made of when that is
    another than usual: SMA 20 · 最高价."""
    if item.id == "sma" and source == "volume":
        return INDICATORS["volume_sma"].name(args)
    own = INDICATORS.get(source or "")
    return item.name(args) if own is None else msg("{label} · {source}", label=item.name(args), source=own.label)


def group_of(item: Indicator, source: Optional[str], key: str) -> str:
    """The lines it shares a pane with: averages of the volume lie over the volume."""
    return "volume" if source == "volume" and item.scale != "none" else (item.group or item.id) if source is None else key


def factors_of(factor: Any, share_factor: Any, length: int) -> Tuple[np.ndarray, np.ndarray]:
    """(F, S) as arrays of ``length``; None is 1 everywhere (adjusted bars, or no events)."""
    out = tuple(np.ones(length) if item is None else np.asarray(item, dtype=float) for item in (factor, share_factor))
    if any(len(item) != length for item in out):
        raise ValueError(f"the factors need one value for each of the {length} bars")
    return out


def as_of(values: np.ndarray, scale: str, factor: np.ndarray, share_factor: np.ndarray, back: int = 0) -> np.ndarray:
    """What day t sees of the value ``back`` bars earlier: a price in the prices of day t, a volume in its shares."""
    if back:
        moved = np.full(len(values), np.nan)
        moved[back:] = values[:-back] if back < len(values) else values[:0]
        values = moved
    return values / factor if scale == "price" else values * share_factor if scale == "shares" else values


def listed() -> list:
    """The indicators of GET /strategies/library."""
    return [item.to_dict() for item in _ALL]


def args_of(item: Indicator, given: Optional[Mapping[str, float]] = None) -> Dict[str, float]:
    """The numbers of an indicator: those given, the usual ones for the rest."""
    given = given or {}
    return {arg.key: given.get(arg.key, arg.default) for arg in item.args}


def line(item: Indicator, args: Mapping[str, float], seen: np.ndarray) -> Dict[str, Any]:
    """A row of RunRecord.indicators: ``seen`` holds what each day saw of it (``as_of``)."""
    return {"key": item.key(args), "label": item.name(args), "pane": item.pane, "group": item.group or item.id,
            "scale": "price" if item.scale == "price" else "none", "values": numbers(seen)}


def numbers(values: np.ndarray) -> list:
    """Plain numbers for JSON; None where there is none."""
    return [value if math.isfinite(value) else None for value in np.asarray(values, dtype=float).tolist()]
