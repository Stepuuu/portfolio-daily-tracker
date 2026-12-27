"""
数据馈送器 - 向回测引擎逐 bar 提供数据
灵感: backtrader 的 DataFeed 机制

在回测期间模拟实时数据流,每次 advance() 推进一个交易日.

两种用法:
  * 普通 (qfq / hfq / 不复权): 策略看到的就是这张表里的数字.
  * 真实价格 (real, 传入 factors): 当天的价格就是当天的成交价; 更早的价格换算成"从今天看"的价格
    raw(s) * F(s) / F(t), 成交量 volume(s) * S(t) / S(s), 所以除权日不会出现假的涨跌. 指标在 raw * F 上一次算好,
    读的时候再除以今天的 F(t). F 和 S 见 contracts.py.

策略拿到的是 FeedView, 不是 DataFeed: 整张表 (含以后的行情) 和一切私有的东西都不给.
"""
import math
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from backtesting.contracts import FutureDataError
from backtesting.factors.technical import TechnicalFactors
from core.texts import msg

#: Columns in the prices of one share: seen today as value(s) * F(s) / F(t).
PRICE_LIKE = frozenset({
    "open", "high", "low", "close", "prev_close", "change", "vwap", "ma_5", "ma_10", "ma_20", "ma_60", "ema_12", "ema_26",
    "macd_line", "macd_signal", "macd_hist", "bb_upper_20", "bb_middle_20", "bb_lower_20", "atr_14"})
#: Columns that count shares: seen today as value(s) * S(t) / S(s). Everything else (ratios, RSI, money) is as it is.
SHARE_LIKE = frozenset({"volume", "volume_ma_5", "volume_ma_20", "obv"})
TRADED = ("open", "high", "low", "close")
#: The same four in whole_table(), as traded.
TRADED_COLUMNS = tuple(f"traded_{name}" for name in TRADED)
#: What the exchange's calendar says of a day. It is published beforehand: no look-ahead (DECISIONS 44).
CALENDAR_COLUMNS = ("last_of_month", "last_of_week", "first_of_month")

_BAR_FIELDS = ("open", "high", "low", "close", "volume", "amount", "pct_change", "turnover", "prev_close", "change",
               "amplitude", "gap_pct", "intraday_return", "vwap", "returns", "log_returns")


def _safe_float(value, default: float = 0.0) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return default if math.isnan(number) else number


class Bar:
    """单根 K 线数据容器. A value the data does not have is 0."""
    __slots__ = ["symbol", "date", *_BAR_FIELDS, "factors"]      # factors: 额外的因子值

    def __init__(self, symbol: str, date, row):
        self.symbol = symbol
        self.date = date
        for name in _BAR_FIELDS:
            setattr(self, name, _safe_float(row.get(name, 0)))
        self.factors: Dict[str, float] = {}

    def __repr__(self):
        return (
            f"Bar({self.symbol} {self.date} "
            f"O={self.open:.2f} H={self.high:.2f} "
            f"L={self.low:.2f} C={self.close:.2f})"
        )


def calendar_columns(days, sessions: Optional[pd.DatetimeIndex], symbol: str) -> Dict[str, np.ndarray]:
    """For every day whether it is the last session of its month or week, or the first of its month, at the exchange, whichever days the stock itself was
    traded on. ``sessions``: the days the exchange was open; None: ``days``. What lies before and after them comes from the holiday table, and where
    that does not know the year every weekday counts as a session."""
    from backtesting.broker import market_rules
    from backtesting.data.sessions import was_closed
    days = pd.DatetimeIndex(days).normalize()
    known = days if sessions is None else pd.DatetimeIndex(sessions).normalize().union(days)
    if not len(known):
        return {name: np.zeros(0, dtype=bool) for name in CALENDAR_COLUMNS}
    try:
        market = {market_rules.A_SHARE: "CN", market_rules.HK: "HK", market_rules.US: "US"}[market_rules.market_for(symbol)]
    except (ValueError, KeyError):
        market = ""

    def beyond(day: pd.Timestamp, step: int) -> pd.Timestamp:
        day += pd.Timedelta(days=step)
        while was_closed(market, day):
            day += pd.Timedelta(days=step)
        return day
    all_days = known.union([beyond(known[0], -1), beyond(known[-1], 1)])
    at, month = all_days.searchsorted(days), all_days.year * 12 + all_days.month
    week = (all_days - pd.to_timedelta(all_days.weekday, unit="D")).asi8
    month, week = np.asarray(month), np.asarray(week)
    return {"last_of_month": month[at] != month[at + 1], "last_of_week": week[at] != week[at + 1], "first_of_month": month[at] != month[at - 1]}


class SessionBar:
    """One bar as the broker matches orders against it. It is made from the data as loaded: nothing a strategy does to its feed
    (add_factor) reaches it.

    prev_close   the previous close of this series; in real mode the official one (the reference price on an ex-date)
    reference    the exchange's previous close in traded prices, scale: this series' price / traded price of the day. Both None when
                 the traded prices are not known (an adjusted frame passed in alone): limits are then tested as a ratio
    number       trading days since the listing, this one included; None when the data do not show the listing"""
    __slots__ = ("symbol", "date", "open", "high", "low", "close", "volume", "prev_close", "reference", "scale", "number")

    def __init__(self, symbol, date, open_, high, low, close, volume, prev_close, reference=None, scale=None, number=None):
        self.symbol, self.date = symbol, date
        self.open, self.high, self.low, self.close, self.volume = open_, high, low, close, volume
        self.prev_close, self.reference, self.scale, self.number = prev_close, reference, scale, number


def _offset(n) -> int:
    if not isinstance(n, int) or isinstance(n, bool) or n < 0:
        raise ValueError("History offset must be a nonnegative integer")
    return n


class _Line:
    """An indicator over every loaded bar and how it is seen from a later day."""
    __slots__ = ("values", "scale", "label", "pane", "group", "declared", "first")

    def __init__(self, values: np.ndarray, scale: str, label=None, pane=None, group=None, declared=False):
        self.values, self.scale = values, scale              # scale: price / share / none
        self.label, self.pane, self.group, self.declared = label, pane, group, declared
        known = np.flatnonzero(np.isfinite(values))
        self.first: Optional[int] = int(known[0]) if len(known) else None


class DataFeed:
    """
    数据馈送器

    回测引擎通过此类遍历历史数据; 策略通过 self.data (FeedView) 访问当前 bar 和历史窗口.

    使用示例:
        feed = DataFeed("600519", df)
        while not feed.is_done:
            feed.advance()
            bar = feed.current_bar
            window = feed.get_window(20)  # 最近20根K线

    Args:
        df:         one row per bar: the prices of the run and any feature columns
        warmup:     bars before the first one that is traded
        factors, share_factors   F(t) and S(t) on the rows of df. Given: df is on the scale raw * F (volume / S), and every
                    accessor answers in today's prices. None: df is read as it is
        raw:        the traded bars of the same days (real mode: what today's prices are; other modes: only for the limit prices)
        reference:  the official previous close of every row, in traded prices
        listed:     position of the first trading day after the listing among the rows, when the data show it
    """

    def __init__(
        self,
        symbol: str,
        df: pd.DataFrame,
        warmup: int = 0,  # 预热期 (不触发 on_bar 的 bar 数)
        *,
        factors: Optional[pd.Series] = None,
        share_factors: Optional[pd.Series] = None,
        raw: Optional[pd.DataFrame] = None,
        reference: Optional[pd.Series] = None,
        listed: Optional[int] = None,
    ):
        self.symbol = symbol
        self.warmup = warmup
        self._cursor = -1  # 当前 bar 位置
        self._len = len(df)
        self.days: List[Any] = list(df.index)                # of every loaded bar
        self.real = factors is not None
        table = df.copy()
        if "prev_close" not in table.columns:
            table["prev_close"] = table["close"].shift(1)
        ones = np.ones(self._len)
        self._growth = factors.to_numpy(dtype=float) if self.real else ones
        self._shares = share_factors.to_numpy(dtype=float) if self.real and share_factors is not None else ones
        steps = np.flatnonzero((np.diff(self._growth) != 0) | (np.diff(self._shares) != 0)) + 1
        self._changed = np.zeros(self._len, dtype=int)       # row -> the last row up to it on which F or S stepped
        self._changed[steps] = steps
        self._changed = np.maximum.accumulate(self._changed) if self._len else self._changed
        self._table = table                                  # real mode: raw * F and volume / S
        self._traded = None if raw is None else {name: raw[name].to_numpy(dtype=float) for name in (*TRADED, "volume")}      # as traded, in every mode
        self._per_price, self._per_share = self._from_traded(table)
        self.closes: List[float] = table["close"].tolist()   # as loaded, total return in real mode: what holding the stock gave
        self._df = self._own_day(table, raw, reference) if self.real else table        # every row in the prices of its own day
        if self.real and "pct_change" in self._df:
            table["pct_change"] = self._df["pct_change"].to_numpy()      # from the reference price, not what the provider wrote
        self._plain = set()                                  # columns a strategy overwrote: never rescaled
        self._columns: Dict[str, np.ndarray] = {}            # column -> values of _df
        self._helpers: Dict[tuple, _Line] = {}
        self._lines: Dict[str, _Line] = {}
        self._bar: Optional[Bar] = None
        self._bar_at = -1
        self._bar_columns: Optional[List[List[float]]] = None
        self.sessions: Optional[pd.DatetimeIndex] = None      # the days the exchange was open, set by the engine; None: the days of the bars
        self._calendar: Optional[Dict[str, np.ndarray]] = None
        self._match = self._match_columns(raw, reference, listed)

    # ------------------------------------------------------------------ #
    #  How the tables are made
    # ------------------------------------------------------------------ #

    def _from_traded(self, table: pd.DataFrame) -> Tuple[np.ndarray, np.ndarray]:
        """(price of the table / price traded on that day, shares of the day / shares of the table) of every row: F and S with real prices, what the
        frame was adjusted by in the other modes; 1 where the traded bars are not known."""
        if self.real or self._traded is None:
            return self._growth, self._shares
        with np.errstate(divide="ignore", invalid="ignore"):
            price = table["close"].to_numpy(dtype=float) / self._traded["close"]
            share = self._traded["volume"] / table["volume"].to_numpy(dtype=float) if "volume" in table else np.ones(self._len)
        return tuple(np.where(np.isfinite(steps) & (steps > 0), steps, 1.0) for steps in (price, share))

    def _own_day(self, table: pd.DataFrame, raw: Optional[pd.DataFrame], reference: Optional[pd.Series]) -> pd.DataFrame:
        """The table with every row in the prices and shares of its own day; the traded columns exactly as traded."""
        out = table.copy()
        for name in table.columns:
            if name in PRICE_LIKE:
                out[name] = table[name].to_numpy(dtype=float) / self._growth
            elif name in SHARE_LIKE:
                out[name] = table[name].to_numpy(dtype=float) * self._shares
        if raw is not None:
            for name in (*TRADED, "volume"):
                out[name] = raw[name].to_numpy(dtype=float)
        if reference is not None:
            official = reference.to_numpy(dtype=float)
            with np.errstate(divide="ignore", invalid="ignore"):
                out["prev_close"], out["change"] = official, out["close"].to_numpy() - official
                out["pct_change"] = (out["close"].to_numpy() / official - 1) * 100
        return out

    def _match_columns(self, raw, reference, listed):
        """Plain lists for session_bar, taken before any strategy runs."""
        zero = [0.0] * self._len
        column = lambda name: [_safe_float(value) for value in self._df[name].tolist()] if name in self._df else zero   # noqa: E731
        rows = [column(name) for name in (*TRADED, "volume", "prev_close")]
        official = scale = [None] * self._len
        if reference is not None:
            known = reference.to_numpy(dtype=float).tolist()
            official = [value if value == value and value > 0 else None for value in known]
        if raw is not None:
            traded = raw["close"].to_numpy(dtype=float)
            with np.errstate(divide="ignore", invalid="ignore"):
                scale = (self._df["close"].to_numpy(dtype=float) / traded).tolist()
        number = [None if listed is None else at - listed + 1 for at in range(self._len)]
        return list(zip(self.days, *rows, official, scale, number))

    def session_bar(self) -> Optional[SessionBar]:
        """The current bar for the broker."""
        return SessionBar(self.symbol, *self._match[self._cursor]) if 0 <= self._cursor < self._len else None

    def whole_table(self) -> pd.DataFrame:
        """Every loaded bar, later days included, for code of the application that computes an indicator once; never for a
        strategy's own code. Prices are raw * F and volume is raw / S (amount and turnover as traded), with F and S in the
        columns ``factor`` and ``share_factor``. In qfq, hfq and unadjusted runs: the frame of the run, both factors 1. ``traded_close`` and the
        others of TRADED_COLUMNS are the prices as traded, the same in every mode, where they are known. A copy."""
        out = self._table.copy()
        out["factor"], out["share_factor"] = self._growth, self._shares
        traded = {} if self._traded is None else {f"traded_{name}": self._traded[name] for name in TRADED}
        return out.assign(**traded, **self.calendar)

    @property
    def calendar(self) -> Dict[str, np.ndarray]:
        """calendar_columns of the loaded bars, worked out once."""
        if self._calendar is None:
            self._calendar = calendar_columns(self.days, self.sessions, self.symbol)
        return self._calendar

    def on_calendar(self, name: str) -> bool:
        """What the exchange's calendar says of today."""
        return bool(self.calendar[name][self._cursor])

    # ------------------------------------------------------------------ #
    #  迭代接口
    # ------------------------------------------------------------------ #

    def reset(self):
        """重置游标到初始位置"""
        self._cursor = -1

    def advance(self) -> bool:
        """
        推进到下一根 bar.
        返回 True 表示还有数据, False 表示已结束.
        """
        self._cursor += 1
        return self._cursor < self._len

    @property
    def is_done(self) -> bool:
        return self._cursor >= self._len - 1

    @property
    def is_warmup(self) -> bool:
        """当前是否处于预热期"""
        return self._cursor < self.warmup

    @property
    def current_bar(self) -> Optional[Bar]:
        """当前 bar"""
        at = self._cursor
        if at < 0 or at >= self._len:
            return None
        if self._bar_at != at:
            if self._bar_columns is None:
                self._bar_columns = [np.nan_to_num(self._column(name), nan=0.0, posinf=np.inf, neginf=-np.inf).tolist()
                                     if name in self._df.columns else [0.0] * self._len for name in _BAR_FIELDS]
            bar = Bar.__new__(Bar)
            bar.symbol, bar.date, bar.factors = self.symbol, self.days[at], {}
            for name, values in zip(_BAR_FIELDS, self._bar_columns):
                setattr(bar, name, values[at])
            self._bar, self._bar_at = bar, at
        return self._bar

    @property
    def current_index(self) -> int:
        return self._cursor

    @property
    def total_bars(self) -> int:
        return self._len

    # ------------------------------------------------------------------ #
    #  数据访问接口 (供策略使用): 真实价格模式下都换算成今天的价格和股数
    # ------------------------------------------------------------------ #

    def _column(self, name: str) -> np.ndarray:
        values = self._columns.get(name)
        if values is None:
            values = pd.to_numeric(self._df[name], errors="coerce").to_numpy(dtype=float)
            self._columns[name] = values
        return values

    def _scale(self, name: str) -> str:
        if not self.real or name in self._plain:
            return "none"
        return "price" if name in PRICE_LIKE else "share" if name in SHARE_LIKE else "none"

    def _to_today(self, scale: str, start: int, end: int):
        """What the rows start .. end - 1 of _df are multiplied with to be seen from today: a number (1.0 when nothing
        happened in between) or an array."""
        at = min(self._cursor, self._len - 1)
        if scale == "none" or start >= self._changed[at]:
            return 1.0
        return self._growth[start:end] / self._growth[at] if scale == "price" else self._shares[at] / self._shares[start:end]

    def _seen(self, name: str, n: int) -> float:
        at = self._cursor - _offset(n)
        if at < 0 or at >= self._len or name not in self._df.columns:
            return float("nan")
        value, scale = float(self._column(name)[at]), self._scale(name)
        if scale == "price" and self._growth[at] != self._growth[self._cursor]:
            return value * float(self._growth[at] / self._growth[self._cursor])
        if scale == "share" and self._shares[at] != self._shares[self._cursor]:
            return value * float(self._shares[self._cursor] / self._shares[at])
        return value

    def get_window(self, n: int) -> pd.DataFrame:
        """
        获取最近 n 根 K 线 (含当前 bar).
        返回 DataFrame (副本), 最新的在最后一行.
        """
        if not isinstance(n, int) or isinstance(n, bool) or n <= 0:
            raise ValueError("Window length must be a positive integer")
        if self._cursor < 0:
            return pd.DataFrame()
        start, end = max(0, self._cursor - n + 1), min(self._cursor + 1, self._len)
        out = self._df.iloc[start:end].copy()
        if self.real:
            for scale in ("price", "share"):
                steps = self._to_today(scale, start, end)
                if not isinstance(steps, float):
                    for name in out.columns:
                        if self._scale(name) == scale:
                            out[name] = out[name].to_numpy(dtype=float) * steps
        return out

    def history(self, n: int) -> pd.DataFrame:
        """The last n bars, today included, as a table in today's prices (get_window)."""
        return self.get_window(n)

    def close(self, n: int = 0) -> float:
        """获取收盘价, n=0 当前, n=1 上一根, 以此类推"""
        return self._seen("close", n)

    def open(self, n: int = 0) -> float:
        return self._seen("open", n)

    def high(self, n: int = 0) -> float:
        return self._seen("high", n)

    def low(self, n: int = 0) -> float:
        return self._seen("low", n)

    def volume(self, n: int = 0) -> float:
        return self._seen("volume", n)

    def get_series(self, col: str, periods: Optional[int] = None) -> pd.Series:
        """
        获取某列的时间序列 (截止当前 bar, 副本).
        col: 列名, 如 "close", "volume", "rsi" (因子)
        """
        if self._cursor < 0 or col not in self._df.columns:
            return pd.Series(dtype=float)
        end = min(self._cursor + 1, self._len)
        start = max(0, end - periods) if periods is not None else 0
        out = self._df[col].iloc[start:end].copy()
        scale = self._scale(col)
        if scale != "none" and end > start:
            steps = self._to_today(scale, start, end)
            if not isinstance(steps, float):
                out = out * steps
        return out

    def add_factor(self, name: str, values: pd.Series):
        """向 DataFrame 中添加因子列. The values are read back as they are given (a factor has no price scale); a column of
        the data that is overwritten changes what this strategy reads, never the prices its orders are matched at."""
        self._df[name] = values
        if self._table is not self._df:
            self._table[name] = values
        self._plain.add(name)
        self._columns.pop(name, None)
        self._helpers = {key: line for key, line in self._helpers.items() if key[1] != name}
        self._bar_columns, self._bar_at = None, -1

    def get_factor(self, name: str, n: int = 0) -> float:
        """获取某因子的当前值 (或历史值)"""
        return self._seen(name, n)

    # ------------------------------------------------------------------ #
    #  Indicators: computed once over every loaded bar, read as of today
    # ------------------------------------------------------------------ #

    def add_indicator(self, key: str, values, price_like: bool = True, *, share_like: bool = False, label: Optional[str] = None,
                      pane: Optional[str] = None, group: Optional[str] = None) -> None:
        """Declare an indicator: one value per row of whole_table(), on its scale. ``price_like``: seen on day t as
        value / F(t); ``share_like`` (averages of the volume): value * S(t); neither: as it is. Value t may use bars <= t only.

        Declared before the first bar (on_init), the run waits for it: with first_decision="before_start" the base day moves
        to the first close on which every declared indicator has a value."""
        numbers = np.asarray(values, dtype=float)
        if numbers.shape != (self._len,):
            raise ValueError(f"indicator {key!r} needs {self._len} values, one per bar, got shape {numbers.shape}")
        scale = "price" if price_like else "share" if share_like else "none"
        self._lines[key] = _Line(numbers.copy(), scale, label, pane, group, declared=True)

    def indicator(self, key: str, n: int = 0) -> float:
        """The indicator n bars ago in today's prices. NaN before its first value; KeyError for a key that was not declared."""
        return self._read(self._lines[key], n)

    def _read(self, line: _Line, n: int = 0) -> float:
        at = self._cursor - _offset(n)
        if at < 0 or at >= self._len:
            return float("nan")
        value = float(line.values[at])
        if line.scale == "price":
            return value / float(self._growth[self._cursor])
        return value * float(self._shares[self._cursor]) if line.scale == "share" else value

    def helper(self, kind: str, period: int, col: str = "close") -> float:
        """The value of sma / ema / rsi / atr today, from every loaded bar: the same as the indicator over the whole history,
        not an approximation from the last few bars. NaN before ``period`` bars."""
        key = (kind, col, period)
        line = self._helpers.get(key)
        if line is None:
            if kind != "atr" and col not in self._table.columns:
                return float("nan")
            scale = "none" if kind == "rsi" else self._scale("close" if kind == "atr" else col)
            values = self._compute(kind, period, col).to_numpy(dtype=float).copy()
            values[:max(period - 1, 0)] = np.nan
            line = self._helpers[key] = _Line(values, scale)
        return self._read(line)

    def _compute(self, kind: str, period: int, col: str) -> pd.Series:
        table = self._table
        if kind == "atr":
            return TechnicalFactors.atr(table["high"], table["low"], table["close"], period)
        series = pd.to_numeric(table[col], errors="coerce").astype(float)
        return {"sma": TechnicalFactors.sma, "ema": TechnicalFactors.ema, "rsi": TechnicalFactors.rsi}[kind](series, period)

    def ready_at(self) -> Optional[int]:
        """The first bar on which every declared indicator has a value; None when nothing is declared. One that never gets a
        value (its period is longer than the data, or it is undefined on them) does not count: waiting would not help."""
        firsts = [line.first for line in self._lines.values() if line.declared and line.first is not None]
        return max(firsts) if firsts else None

    def first_values(self) -> Dict[str, Optional[int]]:
        """{indicator: position of the first bar with a value, None: never}, of everything that was declared or read."""
        found = {key: line.first for key, line in self._lines.items()}
        found.update({_helper_key(key): line.first for key, line in self._helpers.items()})
        return found

    def label_of(self, name: str) -> str:
        """What a line of ``first_values`` is called on the page: SMA 60."""
        return next((row["label"] for row in self.lines() if row["key"] == name), name)

    def lines(self) -> List[Dict[str, Any]]:
        """What indicators the strategy used, each value in the prices traded on its own day, whatever prices the run is on (IndicatorRow, without
        NaN): so a line of prices fits the traded bars, and is adjusted with the same factor as they are."""
        used = [(key, line) for key, line in self._lines.items()]
        used += [(_helper_key(key), _named(key, line)) for key, line in self._helpers.items()]
        out = []
        for key, line in used:
            values = line.values
            if line.scale == "price":
                values = values / self._per_price
            elif line.scale == "share":
                values = values * self._per_share
            pane = line.pane or ("price" if line.scale == "price" else "own")
            out.append({"key": key, "label": line.label or key, "pane": pane, "group": line.group or ("price" if pane == "price" else key),
                        "scale": "price" if line.scale == "price" else "none",
                        "values": [value if math.isfinite(value) else None for value in values.tolist()]})
        return out


def _helper_key(key: tuple) -> str:
    kind, col, period = key
    return f"{kind}({period})" if col == "close" else f"{kind}({col},{period})"


def _named(key: tuple, line: _Line) -> _Line:
    """The line of self.sma(20) with the name it has everywhere else: SMA 20."""
    from backtesting.strategies import indicators
    kind, col, period = key
    item, source = indicators.INDICATORS[kind], None if col == "close" else col
    return _Line(line.values, line.scale, indicators.label_of(item, {"period": period}, source), None, indicators.group_of(item, source, _helper_key(key)))


class FeedView:
    """What a strategy gets as ``self.data``: today and the past, in today's prices. Everything private, the whole table and
    whatever tells where the data end (``total_bars``, ``is_done``) raises FutureDataError."""
    __slots__ = ("__feed",)

    def __init__(self, feed: DataFeed):
        object.__setattr__(self, "_FeedView__feed", feed)

    symbol = property(lambda self: self.__feed.symbol)
    warmup = property(lambda self: self.__feed.warmup)
    is_warmup = property(lambda self: self.__feed.is_warmup)
    current_bar = property(lambda self: self.__feed.current_bar)
    current_index = property(lambda self: self.__feed.current_index)

    def close(self, n: int = 0) -> float:
        return self.__feed._seen("close", n)

    def open(self, n: int = 0) -> float:
        return self.__feed._seen("open", n)

    def high(self, n: int = 0) -> float:
        return self.__feed._seen("high", n)

    def low(self, n: int = 0) -> float:
        return self.__feed._seen("low", n)

    def volume(self, n: int = 0) -> float:
        return self.__feed._seen("volume", n)

    def get_window(self, n: int) -> pd.DataFrame:
        return self.__feed.get_window(n)

    def history(self, n: int) -> pd.DataFrame:
        return self.__feed.get_window(n)

    def get_series(self, col: str, periods: Optional[int] = None) -> pd.Series:
        return self.__feed.get_series(col, periods)

    def get_factor(self, name: str, n: int = 0) -> float:
        return self.__feed.get_factor(name, n)

    def add_factor(self, name: str, values: pd.Series) -> None:
        self.__feed.add_factor(name, values)

    def indicator(self, key: str, n: int = 0) -> float:
        return self.__feed.indicator(key, n)

    def __getattr__(self, name: str):
        # Only names that are not above come here.
        if name.startswith("__") and name.endswith("__"):
            raise AttributeError(name)
        if name.startswith("_") or hasattr(self.__feed, name):
            raise FutureDataError(
                msg("策略拿不到今天之后的数据（self.data.{name}）。", name=name),
                hint=msg("要用指标请写 self.I.sma(20) 或 self.sma(20)，要用最近的行情请写 self.data.history(60)。"))
        raise AttributeError(f"self.data has no {name!r}")

    def __setattr__(self, name: str, value) -> None:
        raise FutureDataError(msg("策略不能改行情（self.data.{name}）。", name=name),
                              hint=msg("要存自己的数值请写 self.{name} = ...。", name=name.lstrip("_") or name))

    def __repr__(self) -> str:
        return f"<data of {self.symbol}, bar {self.current_index}>"
