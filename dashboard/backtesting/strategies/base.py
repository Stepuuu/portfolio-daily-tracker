"""
策略基类
灵感: backtrader 的 Strategy + vnpy 的 CtaTemplate

策略生命周期:
  on_init()              → 初始化, 添加因子/参数
  on_start()             → 回测开始
  on_corporate_action()  → 除权除息 (只在真实价格模式)
  on_bar()               → 每个 bar 被调用 (主逻辑)
  on_order()             → 委托状态变化
  on_trade()             → 成交回调
  on_stop()              → 回测结束
"""
import logging
import math
import sys
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple


from backtesting.contracts import as_day
from core.texts import msg

logger = logging.getLogger(__name__)

#: Lines of a strategy's log that are kept, and how much they may be together (letters; a Chinese one counts three times, as it does where it is
#: stored); what comes later is counted (``logs_dropped``).
MAX_LOG_ROWS = 2000
MAX_LOG_SIZE = 1_000_000
#: Letters of one line that are kept.
MAX_LINE = 2000


def one_line(text: Any) -> str:
    """A line of the log as it is kept: of a long one the beginning, and how long it was."""
    text = str(text)
    return text if len(text) <= MAX_LINE else f"{text[:MAX_LINE]} …… [{MAX_LINE} / {len(text)}]"


def _size(text: str) -> int:
    """What a line takes up, with what is stored beside it."""
    return (len(text) if text.isascii() else len(text.encode("utf-8", "replace"))) + 60


def kept_lines(rows: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], int]:
    """(the first rows that fit into the log of a run, how many did not)."""
    room = MAX_LOG_SIZE
    for at, row in enumerate(rows[:MAX_LOG_ROWS]):
        room -= _size(row["text"])
        if room < 0:
            return rows[:at], len(rows) - at
    return rows[:MAX_LOG_ROWS], max(len(rows) - MAX_LOG_ROWS, 0)


@dataclass
class Order:
    """委托单"""
    order_id: str
    symbol: str
    direction: str       # "buy" / "sell"
    order_type: str      # "market" / "limit" / "stop" / "target" / "trailing" / "reinvest"
    quantity: float
    price: float         # 限价/触发价 (市价单填0)
    # pending / queued (waiting, sells only) / partially_filled / filled /
    # partial_cancelled (buy: rest dropped) / triggered (stop: the rest goes on as a market sell) / expired / cancelled / rejected
    status: str = "pending"
    filled_qty: float = 0.0
    filled_price: float = 0.0
    commission: float = 0.0
    timestamp: Optional[Any] = None
    slippage: float = 0.0
    reason: str = ""         # why the order did not (fully) fill, e.g. limit_up / suspended
    bars_waited: int = 0     # bars on which it could not (fully) fill
    # stop / target / trailing orders: protect the whole position at trigger time instead of `quantity`
    follow_position: bool = False
    # A dated entry: not filled before this day (YYYY-MM-DD), does not age, sized again from the last close before the open it can
    # fill at when it was sized by pct_cash or weight.
    not_before: Optional[str] = None
    pct_cash: Optional[float] = None     # how it was sized: share of the cash ...
    weight: Optional[float] = None       # ... or of the whole account
    # Protection that begins with the fill (buy orders), in percent: 8 is 8 %
    stop_pct: Optional[float] = None
    target_pct: Optional[float] = None
    trailing_pct: Optional[float] = None
    # An exit made by a purchase: that order's id and the distance in percent
    attached_to: Optional[str] = None
    pct: Optional[float] = None
    high_water: float = 0.0              # trailing: the highest price since the purchase
    bought_inside: Optional[str] = None  # the day of the purchase when it was inside the bar (its high may be from before)
    withdrawn: Optional[str] = None      # "cancelled" or "replaced": the strategy took it back
    exit_reason: Optional[str] = None    # why a sell was sent, for its fills (max_hold); None: signal
    # What it was when it was sent and what became of it (contracts.OrderRow)
    sent: Optional[Dict[str, Any]] = None
    changes: List[Dict[str, Any]] = field(default_factory=list)

    @property
    def is_buy(self) -> bool:
        return self.direction == "buy"

    @property
    def is_sell(self) -> bool:
        return self.direction == "sell"


@dataclass
class Trade:
    """成交记录"""
    trade_id: str
    order_id: str
    symbol: str
    direction: str
    quantity: float
    price: float
    commission: float
    timestamp: Any
    pnl: float = 0.0     # 本次成交带来的盈亏 (平仓时计算): 收入 - 费用 - 红利税 - 这部分股票的成本; 分红不在里面
    fees: Dict[str, float] = field(default_factory=dict)  # commission 的组成: 佣金/印花税/过户费/...
    reason: str = "signal"   # signal / stop / target / trailing / max_hold / reinvest / end_mark (forced close at the end of the data)
    basis: float = 0.0       # the price before slippage: the open, the level of the order or the last close
    phase: str = "open"      # open / inside (the bar) / end
    dividend_tax: float = 0.0    # taken with a sale; not part of commission
    ambiguous: bool = False      # a purchase inside the bar whose target only the high reached: the bar does not tell the order
    # Cost model "size" only (broker/trade_costs.py), else None: half the spread and the push of the order's own size, in cents. Not in ``price``
    # and not in ``commission`` and ``fees``; the money of the fill and ``pnl`` have them in.
    spread_cost: Optional[float] = None
    impact_cost: Optional[float] = None


@dataclass
class Position:
    """持仓. Two costs: ``avg_cost`` is a price, moved by every ex-date, for rules in percent; ``cost_basis`` is money, what was
    paid for the shares still held (fees and rights included), untouched by dividends, bonus shares and splits."""
    symbol: str
    quantity: float = 0.0       # 持仓数量 (正=多头)
    avg_cost: float = 0.0       # 平均成本价 (含买入费用; 除权日随价格调整)
    unrealized_pnl: float = 0.0
    realized_pnl: float = 0.0
    cost_basis: Optional[float] = None

    def __post_init__(self):
        if self.cost_basis is None:
            self.cost_basis = self.avg_cost * self.quantity

    @property
    def is_long(self) -> bool:
        return self.quantity > 0

    @property
    def market_value(self) -> float:
        return self.quantity * self.avg_cost

    def update_price(self, current_price: float):
        """更新浮盈"""
        self.unrealized_pnl = current_price * self.quantity - self.cost_basis


class Strategy(ABC):
    """
    策略抽象基类
    
    子类需实现 on_bar() 方法.
    通过 self.buy() / self.sell() / self.close_position() 下单.
    通过 self.data 访问当前价格数据.
    """

    # 策略名称 (子类可覆盖)
    name: str = "AbstractStrategy"

    # 参数字典 (可被外部优化器覆盖)
    parameters: Dict[str, Any] = {}

    def __init__(self):
        import copy
        self.parameters = copy.deepcopy(self.__class__.parameters)
        self._engine = None       # 由引擎注入
        self._data = None         # 当前标的的行情 (FeedView: 只有今天和以前)
        self._feed = None         # the DataFeed behind it, for code of the application only: it holds later bars too
        self._all_data: Dict = {}  # 多标的行情字典
        self._orders: List[Order] = []
        self._trades: List[Trade] = []
        self.log_rows: List[Dict[str, Any]] = []       # contracts.LogRow
        self.logs_dropped = 0
        self._log_room, self._long_told = MAX_LOG_SIZE, False
        self.plot_rows: List[Dict[str, Any]] = []      # contracts.PlotRow

    # ------------------------------------------------------------------ #
    #  引擎注入 (不直接调用)
    # ------------------------------------------------------------------ #

    def _set_engine(self, engine):
        self._engine = engine

    def _set_data(self, data_feed, all_feeds: Optional[Dict] = None, feed=None):
        self._data = data_feed
        self._feed = feed if feed is not None else data_feed
        if all_feeds:
            self._all_data = all_feeds

    # ------------------------------------------------------------------ #
    #  生命周期钩子 (子类按需覆盖)
    # ------------------------------------------------------------------ #

    def on_init(self):
        """初始化, 可在此设置参数、预热期等"""
        pass

    def on_start(self):
        """回测开始"""
        pass

    @abstractmethod
    def on_bar(self):
        """
        每个 bar 被调用 (主逻辑实现这里).
        通过 self.data.close() 获取价格, self.buy() / self.sell() 下单.
        """
        pass

    def on_corporate_action(self, event, price_factor: float):
        """A dividend, split or rights issue, at the close of the session it was booked in, before on_order and on_trade.

        Everything the engine keeps (stops, targets, limits, avg_cost, self.data) is restated already. A price the strategy
        remembers itself is not: multiply it by ``price_factor`` (0.9 after a dividend of 1 on 10, 0.5 after 1 new share for 1)."""
        pass

    def on_order(self, order: Order):
        """委托状态变化回调"""
        pass

    def on_trade(self, trade: Trade):
        """成交回调"""
        pass

    def on_stop(self):
        """回测结束"""
        pass

    # ------------------------------------------------------------------ #
    #  下单接口 (委托引擎执行)
    # ------------------------------------------------------------------ #

    def buy(
        self,
        symbol: Optional[str] = None,
        quantity: Optional[float] = None,
        price: float = 0.0,
        order_type: str = "market",
        pct_cash: Optional[float] = None,
        *,
        weight: Optional[float] = None,
        stop_pct: Optional[float] = None,
        target_pct: Optional[float] = None,
        trailing_pct: Optional[float] = None,
        not_before: Optional[str] = None,
    ) -> Optional[Order]:
        """
        买入. Give one of quantity, pct_cash and weight.
        
        Args:
            symbol: 标的代码, None 则使用主 data 的 symbol
            quantity: 买入数量 (股)
            price: 限价单价格
            order_type: "market" 或 "limit"
            pct_cash: 使用可用资金的比例 (0~1)
            weight: 这次买入占总资产 (现金 + 持仓 + 应收) 的比例 (0~1), 不超过可用资金
            stop_pct / target_pct / trailing_pct: 止损 / 止盈 / 从最高价回落, 百分之几 (8 = 8%), 从成交价算起. They protect
                the whole position from the fill on; on the day of the purchase only where shares can be sold the same day (HK, US,
                some mainland funds). A later purchase with its own ones replaces those of the same kind.
            not_before: "YYYY-MM-DD": 不早于这一天成交. The order waits as long as needed, for the first open on or after
                that day at which a purchase is possible, and is sized from the last close before it. With a weight and without a stop, target or
                trailing exit it goes on buying on the days after until it has what the first fill could have paid for; a sale ends that.
        Returns:
            Order 对象, 回测中会在下一根 bar 撮合
        """
        if self._engine is None:
            return None
        return self._engine.submit_order(
            strategy=self,
            symbol=symbol or self._data.symbol,
            direction="buy",
            quantity=quantity,
            price=price,
            order_type=order_type,
            pct_cash=pct_cash,
            weight=weight,
            stop_pct=stop_pct,
            target_pct=target_pct,
            trailing_pct=trailing_pct,
            not_before=not_before,
        )

    def sell(
        self,
        symbol: Optional[str] = None,
        quantity: Optional[float] = None,
        price: float = 0.0,
        order_type: str = "market",
        *,
        reason: Optional[str] = None,
    ) -> Optional[Order]:
        """卖出. ``reason``: how the sale is recorded, "signal" (default) or "max_hold" (held long enough)."""
        if self._engine is None:
            return None
        return self._engine.submit_order(
            strategy=self,
            symbol=symbol or self._data.symbol,
            direction="sell",
            quantity=quantity,
            price=price,
            order_type=order_type,
            reason=reason,
        )

    def _at_the_open(self, symbol: Optional[str] = None) -> List[Order]:
        """Before everything is sold: the market sells that already work. Sells with a limit are withdrawn, or the position would
        wait for their price instead of the next open."""
        sells = self.get_pending_orders(symbol, direction="sell")
        for order in sells:
            if order.order_type == "limit":
                self.cancel_order(order)
        return [order for order in sells if order.order_type == "market"]

    def close_position(self, symbol: Optional[str] = None, *, reason: Optional[str] = None) -> Optional[Order]:
        """清仓. A market sell already working for the whole position is returned instead
        of sending another one (sells blocked by limit-down keep retrying). Sells with a limit are withdrawn."""
        if self._engine is None:
            return None
        sym = symbol or self._data.symbol
        pos = self.get_position(sym)
        if not pos or pos.quantity <= 0:
            return None
        working = self._at_the_open(sym)
        covered = sum(o.quantity - o.filled_qty for o in working)
        if working and covered >= pos.quantity - 1e-9:
            return working[0]
        return self.sell(sym, quantity=pos.quantity - covered, reason=reason)

    def set_stop(self, price: float, symbol: Optional[str] = None,
                 quantity: Optional[float] = None) -> Optional[Order]:
        """Stop-loss sell that triggers inside a bar: it fills when the low reaches
        `price`, at min(open, price) less slippage (a gap below the stop fills at
        the open). quantity None protects the whole position. Replaces the stop
        already working for the symbol (move it every bar for a trailing stop).
        It respects A-share T+1 and limit-down boards, never expires, and is
        cancelled when the position is closed. With a target on the same bar the
        stop goes first unless the open is already above the target.
        An ex-date moves the level by itself (real prices). For a stop in percent
        of the purchase use buy(stop_pct=...), which also works on the day of the fill."""
        if self._engine is None:
            return None
        return self._engine.submit_exit(self, symbol or self._data.symbol, "stop", price, quantity)

    def set_target(self, price: float, symbol: Optional[str] = None,
                   quantity: Optional[float] = None) -> Optional[Order]:
        """Take-profit sell: fills when the high reaches `price`, at max(open,
        price). Replaces the target already working for the symbol; cancelled
        with the position like set_stop."""
        if self._engine is None:
            return None
        return self._engine.submit_exit(self, symbol or self._data.symbol, "target", price, quantity)

    def get_pending_orders(
        self,
        symbol: Optional[str] = None,
        direction: Optional[str] = None,
        order_type: Optional[str] = None,
    ) -> List[Order]:
        """Orders still working at the broker (a buy works for 1 bar, a sell for up
        to 20). Filter by symbol (None: the primary symbol; "*": all), direction
        and order type."""
        if self._engine is None:
            return []
        sym = None if symbol == "*" else (symbol or (self._data.symbol if self._data else None))
        return [
            order for order in self._engine.get_pending_orders(sym)
            if (direction is None or order.direction == direction)
            and (order_type is None or order.order_type == order_type)
        ]

    def has_pending_order(self, symbol: Optional[str] = None, direction: Optional[str] = None,
                          order_type: Optional[str] = None) -> bool:
        return bool(self.get_pending_orders(symbol, direction, order_type))

    def cancel_order(self, order: Order) -> bool:
        """Withdraw a working order. False if it already filled, expired or was cancelled."""
        if self._engine is None:
            return False
        return self._engine.cancel_order(order)

    # ------------------------------------------------------------------ #
    #  信息查询接口
    # ------------------------------------------------------------------ #

    @property
    def data(self):
        """当前主标的的行情: 今天和以前, 按今天的价格"""
        return self._data

    def get_data(self, symbol: str):
        """获取指定标的的行情，用于多标的策略。"""
        return self._all_data.get(symbol)

    @property
    def symbols(self) -> List[str]:
        """当前回测已加载的标的列表。"""
        return list(self._all_data.keys())

    def get_position(self, symbol: Optional[str] = None) -> Optional[Position]:
        """获取某标的持仓 (a copy: changing it changes nothing)"""
        if self._engine is None:
            return None
        sym = symbol or (self._data.symbol if self._data else "")
        return self._engine.get_position(sym)

    @property
    def cash(self) -> float:
        """可用资金"""
        return 0.0 if self._engine is None else self._engine.cash

    @property
    def portfolio_value(self) -> float:
        """总资产 (现金 + 持仓市值 + 已除息未到账的分红)"""
        return 0.0 if self._engine is None else self._engine.total_value

    def log(self, message: str, level: str = "info"):
        """策略日志. ``level``: "info" or "warn". A long line is cut, and a log that grows too large ends."""
        day = self._data.current_bar.date if self._data and self._data.current_bar else None
        text = one_line(message)
        self._log_room -= _size(text)
        if len(self.log_rows) >= MAX_LOG_ROWS or self._log_room < 0:
            self._log_room = -1                        # a shorter line after one that is missing would hide the gap
            self.logs_dropped += 1
            return
        row = {"date": None if day is None else as_day(day), "level": "warn" if level == "warn" else "info", "text": text, "line": self._line_of_caller()}
        self.log_rows.append(row)
        if text != message and len(text) > MAX_LINE and not self._long_told:
            self._long_told = True
            self.log_rows.append({**row, "level": "warn", "text": msg("这一行太长，只留了前 {kept} 个字；方括号里第二个数是原来的字数。后面太长的行也一样。", kept=MAX_LINE)})
        logger.info("[%s] %s %s", self.name, day if day is not None else "", text)

    def _line_of_caller(self) -> Optional[int]:
        """The line of the strategy's own file that is running."""
        own = next((function.__code__.co_filename for cls in type(self).__mro__ if cls.__module__ != __name__
                    for function in vars(cls).values() if hasattr(function, "__code__")), None)
        frame = sys._getframe(1)
        while frame is not None and frame.f_code.co_filename != own:
            frame = frame.f_back
        return frame.f_lineno if frame is not None else None

    def plot(self, name: str, value) -> None:
        """Draw ``value`` for today under ``name`` below the chart. The last value of a day counts; None and NaN leave a gap."""
        if self._data is None or self._data.current_bar is None or value is None or not math.isfinite(float(value)):
            return
        name, row = str(name), [as_day(self._data.current_bar.date), float(value)]
        line = next((plot["values"] for plot in self.plot_rows if plot["name"] == name), None)
        if line is None:
            line = []
            self.plot_rows.append({"name": name, "values": line})
        if line and line[-1][0] == row[0]:
            line[-1] = row
        else:
            line.append(row)

    # ------------------------------------------------------------------ #
    #  因子快捷方法: the indicator over every loaded bar, read today
    # ------------------------------------------------------------------ #

    def sma(self, period: int, col: str = "close") -> float:
        """当前 SMA 值"""
        return self._helper("sma", period, col)

    def ema(self, period: int, col: str = "close") -> float:
        """当前 EMA 值"""
        return self._helper("ema", period, col)

    def rsi(self, period: int = 14) -> float:
        """当前 RSI 值"""
        return self._helper("rsi", period, "close")

    def atr(self, period: int = 14) -> float:
        """当前 ATR 值 (Wilder)"""
        return self._helper("atr", period, "close")

    def _helper(self, kind: str, period: int, col: str) -> float:
        return self._feed.helper(kind, period, col)
