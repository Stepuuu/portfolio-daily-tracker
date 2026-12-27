"""
模拟撮合经纪商
灵感: backtrader 的 BackBroker + rqalpha 的 sys_simulation Mod

支持:
  - 市价单: 下一根 bar 的开盘价成交 (符合"昨信号今开盘执行"逻辑)
  - 限价单, 止损单, 止盈单, 从最高价回落的止损单: 见 SimulatedBroker.process_bars
  - 跟着买单一起来的止损 / 止盈: 从成交那一刻起生效 (T+1 市场从下一个交易日起)
  - 指定日期的买单: 不过期, 等到那一天或之后第一个买得进的开盘; 按总资产比例买又不带止损止盈的 (HoldEntry), 当天买不完的以后几天接着买
  - 交易成本: 佣金 (用户设置, 最低佣金只作用于佣金) + 按市场与日期的税费
    (印花税、过户费、港股交易费与征费、美股 SEC 费, 见 fees.py / fee_schedules.json)
  - 滑点模拟; 或按单子大小估的点差和冲击 (cost_model, trade_costs.py): 另外记账, 成交价就是开盘价或触发价
  - 持仓管理; 现金和股数的每一次变化都记在 ledger.py

成交价在哪种价格模式下都不超出当天的最高最低价 (复权价格用当天复权后的 K 线).
真实价格模式 (use_real_prices): 成交价是当天真实的价格, 按最小价位取整, 也不超出涨跌停价;
除权除息由 book_event 记账, 并把还在等的委托换算到新的价格和股数.
"""
import logging
import math
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, ClassVar, Dict, List, Optional, Tuple, Union
from dataclasses import dataclass, fields

from backtesting.contracts import CorporateAction, InstrumentFacts, MarketData, grow_shares, order_level, round_to_tick
from backtesting.strategies.base import Order, Trade, Position
from backtesting.broker import market_rules
from backtesting.broker.cash_rates import cash_rate
from backtesting.broker.fees import FeeBreakdown, FeeSchedule, compute_fees, default_schedule  # noqa: F401
from backtesting.broker.ledger import Ledger
from backtesting.broker.trade_costs import MODELS, Cost, Usual, UsualDays, amounts, cost as size_cost, number

logger = logging.getLogger(__name__)

# Sells that wait for a price and protect a position. A stop and a trailing line sell when the price falls to them, a target
# when it rises to it.
STOP_TYPES = ("stop", "trailing")
EXIT_TYPES = (*STOP_TYPES, "target")
# Orders that take whatever price there is: they pay slippage, or the spread and their own push. The others name their price.
AT_ANY_PRICE = ("market", "reinvest", *STOP_TYPES)
# Participation cap: all fills on one symbol in one bar together stay within this
# share of the bar's volume (limit_queue_fill_ratio near a price limit).
VOLUME_CAP = 0.10
# A purchase cut by the cash is no news when it lost at most one lot or this share of the order: the open is above the close
# it was sized with on half of all days.
SMALL_CUT = 0.02
CENTS = Decimal("0.01")
FREE = Cost(Decimal(0), Decimal(0), Decimal(0), Decimal(0))


def _day(value) -> Optional[str]:
    """YYYY-MM-DD of a bar date (Timestamp, date or string)."""
    if value is None or value == "":
        return None
    if hasattr(value, "strftime"):
        return value.strftime("%Y-%m-%d")
    return str(value)[:10]


@dataclass
class BrokerConfig:
    """经纪商配置

    commission_buy / commission_sell / min_commission are the broker commission
    only (the minimum applies to the commission, not to taxes). Stamp duty,
    transfer fee, exchange fees and levies come from the dated schedule in
    fee_schedules.json for the symbol's market and the trade date. None means the
    market default stated in that file (A-share/HK 0.025% with a minimum of 5, US 0).

    dividend_tax, dividend_tax_rate, reinvest_dividends and rights matter in real mode only: the other modes book no events.
    """
    commission_buy: Optional[float] = None    # 买入佣金率 (仅佣金)
    commission_sell: Optional[float] = None   # 卖出佣金率 (仅佣金, 不含印花税)
    min_commission: Optional[float] = None    # 每笔最低佣金 (仅佣金)
    slippage_pct: float = 0.0002       # 滑点 0.02%
    lot_size: Optional[int] = None     # automatic: A/HK 100, US 1; explicit overrides are preserved
    allow_short: bool = False          # 是否允许做空 (A股默认不允许)
    enforce_price_limits: bool = True  # 是否启用涨跌停限制
    block_one_word_limit: bool = True  # 一字涨跌停不允许成交
    limit_queue_fill_ratio: float = 0.03  # 涨跌停板时假设最多成交当日量的3%
    market: str = "auto"                 # auto / a_share / hk / us
    enforce_t_plus_one: bool = True     # only applies to A-shares that cannot be sold on the day of the purchase
    buy_expiry_bars: int = 1            # an unfilled buy is dropped after this many bars (and on the first halted session)
    sell_retry_bars: int = 20           # an unfilled sell keeps trying for this many bars (halted sessions do not count)
    dividend_tax: str = "none"          # "none" | "rule": mainland stocks by holding time (never funds), HK and US at the flat rate
    dividend_tax_rate: float = 0.0      # HK and US: the share withheld from every dividend, a fraction
    reinvest_dividends: bool = False    # dividends that became cash buy whole lots at the next open; the rest is carried
    rights: str = "subscribe"           # "subscribe" (as far as the cash reaches) | "skip"
    cash_rate: Union[float, str] = 0.0  # interest on idle cash: a yearly rate as a fraction, or "market" (the dated table)
    fee_schedule: Optional[FeeSchedule] = None        # None: fee_schedules.json; another one for tests
    #: How a market order is charged for the spread and its own size (trade_costs.py). fixed: ``slippage_pct``. size: worked out from the order and
    #: the days before, ``cost_times`` times; ``slippage_pct`` does not count. none: nothing, neither this nor slippage.
    cost_model: str = "fixed"
    cost_times: float = 1.0
    #: The part of a day's volume that can be traded. No setting: only the test with another price level lifts it (lookahead.PLAIN).
    volume_cap: ClassVar[float] = VOLUME_CAP
    #: Sales are cut to whole lots instead of being refused. No setting either, for the same test: a third of the shares is there a third of the lots.
    round_sales: ClassVar[bool] = False

    def __post_init__(self):
        # What is known about each symbol beyond its code (contracts.InstrumentFacts); not a setting.
        self._facts: Dict[str, InstrumentFacts] = {}
        if self.market not in {"auto", "a_share", "hk", "us"}:
            raise ValueError("Unsupported broker market")
        if self.allow_short:
            raise ValueError("Short selling is not implemented by this research broker")
        if self.lot_size is not None and (not isinstance(self.lot_size, int) or isinstance(self.lot_size, bool) or self.lot_size <= 0):
            raise ValueError("lot_size must be a positive integer")
        rates = [self.slippage_pct, self.limit_queue_fill_ratio, self.dividend_tax_rate]
        rates += [value for value in (self.commission_buy, self.commission_sell) if value is not None]
        rates += [self.cash_rate] if self.cash_rate != "market" else []
        for value in rates:
            if isinstance(value, (str, bool)) or not math.isfinite(value) or not 0 <= value < 1:
                raise ValueError("Broker rates must be finite, nonnegative and below one")
        if self.min_commission is not None and (not math.isfinite(self.min_commission) or self.min_commission < 0):
            raise ValueError("Minimum commission must be finite and nonnegative")
        for value in (self.buy_expiry_bars, self.sell_retry_bars):
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError("Order lifetimes must be positive integers")
        if self.dividend_tax not in ("none", "rule"):
            raise ValueError("dividend_tax must be none or rule")
        if self.rights not in ("subscribe", "skip"):
            raise ValueError("rights must be subscribe or skip")
        if self.cost_model not in MODELS:
            raise ValueError(f"cost_model must be one of {', '.join(MODELS)}")
        if isinstance(self.cost_times, (str, bool)) or not math.isfinite(self.cost_times) or self.cost_times < 0:
            raise ValueError("cost_times must be finite and nonnegative")

    def settings(self) -> Dict[str, Any]:
        """The settings as a record, a manifest and a child process have them, without a fee table of its own. With the cost model ``fixed``
        its two fields are left out: what is written then is what was written before there were others."""
        left_out = ("fee_schedule", "cost_model", "cost_times") if self.cost_model == "fixed" else ("fee_schedule",)
        return {item.name: getattr(self, item.name) for item in fields(self) if item.name not in left_out}

    def know(self, symbol: str, facts: Optional[InstrumentFacts]) -> None:
        """Use these facts for the lots, limits, resale and fees of ``symbol`` from now on."""
        if facts is not None:
            self._facts[symbol] = facts

    def market_for(self, symbol: str) -> str:
        return market_rules.market_for(symbol, self.market)

    def lot_rule_for(self, symbol: str) -> market_rules.LotRule:
        """Board lot rule (STAR 200+1, BSE 100+1, A/HK 100, US 1), the exchange's own lot where the facts have it, or the
        explicit lot_size."""
        return market_rules.lot_rule(symbol, self.market_for(symbol), self.lot_size, self._facts.get(symbol))

    def lot_for(self, symbol: str) -> int:
        """Smallest buy quantity (one lot)."""
        return self.lot_rule_for(symbol).minimum

    def fees_for(self, symbol: str, side: str, quantity, price, when) -> FeeBreakdown:
        """Commission plus the dated taxes and levies of one fill."""
        rate = self.commission_buy if side == "buy" else self.commission_sell
        return compute_fees(symbol, side, quantity, price, when, commission_rate=rate,
                            min_commission=self.min_commission, market=self.market_for(symbol), schedule=self.fee_schedule,
                            facts=self._facts.get(symbol))


class Terms:
    """What the rules of its market say about one symbol: ticks, limits, resale, dividend tax. The one place that asks
    broker/market_rules.py and broker/cash_rates.py for them, with the facts of the instrument."""

    def __init__(self, symbol: str, config: BrokerConfig, real: bool = False):
        self.symbol, self.config, self.real = symbol, config, real
        self.facts = config._facts.get(symbol)
        self.market = config.market_for(symbol)
        self.a_share = self.market == market_rules.A_SHARE
        self.fixed_tick = market_rules.price_tick(symbol, config.market)
        # Dividends of mainland stocks (never funds) are taxed when the shares are sold, elsewhere a flat share is withheld.
        self.ruled = config.dividend_tax == "rule"
        self.taxed = self.ruled and self.a_share and market_rules.instrument_kind(symbol, self.market) == market_rules.STOCK

    def withheld(self, ex_date: str) -> float:
        """The share of a dividend that is kept back as tax and never arrives: the rate of the account in Hong Kong and the US; for
        mainland stocks the flat rate there was until 2012."""
        if not self.ruled:
            return 0.0
        return market_rules.withheld_at_payment(self.symbol, ex_date, self.config.market) if self.a_share else self.config.dividend_tax_rate

    def same_day(self, day: Optional[str]) -> bool:
        """Shares bought on ``day`` can be sold on it."""
        if not (self.a_share and self.config.enforce_t_plus_one):
            return True
        return market_rules.can_resell_same_day(self.symbol, self.facts, day=day, market=self.config.market)

    def tick(self, day: Optional[str], price: float):
        return market_rules.tick_size(self.symbol, day, price, self.facts, market=self.config.market)

    def limits(self, day: Optional[str], reference: float, number: Optional[int]) -> Optional[Tuple[float, float]]:
        """(limit up, limit down) of the day in traded prices, None without a daily limit."""
        if not self.a_share:
            return None
        return market_rules.price_limits(self.symbol, day, reference, facts=self.facts, trading_day_no=number, market=self.config.market)

    def may_be_st(self, day) -> bool:
        """The stock may have a 5% limit nobody told us of: a board of 10%, and the facts do not say which limit it has."""
        if self.facts is not None and self.facts.limit_class is not None:
            return False
        return market_rules.st_pattern_applies(self.symbol, day, self.market)

    def st_limits(self, day: Optional[str], reference: float) -> Optional[Tuple[float, float]]:
        """(limit up, limit down) of the day if it was such a stock."""
        return market_rules.st_limits(self.symbol, day, reference, market=self.config.market)

    def cash_rate(self, day: str) -> float:
        """The yearly rate of the market's currency on ``day``, from the dated table."""
        return cash_rate({"a_share": "CNY", "hk": "HKD", "us": "USD"}[self.market], day)

    def size_cost(self, side: str, quantity, price: float, day: Optional[str], usual: Optional[Usual], *, scale: float = 1.0, already=0,
                  limit: Optional[float] = None) -> Cost:
        """What an order pays in the model ``size`` (trade_costs.cost), as often as the account says.

        ``scale``: this series' price / traded price of the day. The tick, the limit and the usual turnover belong to the traded price; the
        order is worth what the account pays for it, so at the traded price it has ``scale`` times as many shares. Only the rate goes over."""
        times = self.config.cost_times
        if scale == 1.0:
            return size_cost(side, number(quantity), price, self.tick(day, price), usual, already=already, limit=limit, times=times)
        traded, shares = Decimal(f"{price / scale:.10g}"), number(scale)         # ten digits: 16.000000000000004 is 16
        found = size_cost(side, number(quantity) * shares, traded, self.tick(day, float(traded)), usual, already=number(already) * shares,
                          limit=limit, times=times)
        return Cost(found.spread, found.impact, found.rate, (number(quantity) * number(price) * found.rate).quantize(CENTS, ROUND_HALF_UP))


@dataclass
class TriggeredSell(Order):
    """The unfilled rest of a triggered stop, working as a market sell.

    A stop that triggered stays triggered: whatever it could not sell on the
    trigger bar (volume cap, T+1, limit-down board) becomes this order, which
    sells at the next open under the normal sell-retry rules. It is a separate
    order, so moving or cancelling the stop does not withdraw it; its fills are
    recorded with Trade.reason "stop" (or "trailing").
    """
    triggered_by: str = ""        # order_id of the stop
    exit_reason: str = "stop"
    tried: bool = False           # it had a session of its own; until then ``reason`` is that of the stop


@dataclass
class HoldEntry(Order):
    """"Own the stock from that day on": a dated purchase of a share of the account that brings no exits of its own. The strategy
    sends it as ``buy(weight=..., not_before=...)``; the comparison "always holding" is one.

    The first open that sells anything decides how many shares it is: as many as the money pays at that price. What the volume
    leaves over is bought at the opens that follow, until that number is reached or the cash pays no further lot. It never ages;
    a sale of the stock ends it. Until the first fill ``quantity`` is only an estimate from the last close."""
    record_type: ClassVar[str] = "hold"      # contracts.OrderRow.type
    tried_at: Optional[float] = None         # the price of its turn on the current bar; None: the bar offered none

    @property
    def begun(self) -> bool:
        return self.filled_qty > 0


@dataclass
class _LimitState:
    """Limit-up / limit-down tests for one bar (see SimulatedBroker._limit_state)."""
    prev: float
    pct: float = 0.0                       # adjusted basis: the limit as a ratio
    up_price: Optional[float] = None       # traded prices known: exchange-rounded limit prices
    down_price: Optional[float] = None
    tolerance: Optional[float] = None      # adjusted basis: ratio tolerance
    pattern_up: bool = False               # one price all day, at the 5% limit (ST status unknown)
    pattern_down: bool = False
    scale: float = 1.0                     # price of the series / traded price of the day

    def at_up(self, price: float) -> bool:
        if self.tolerance is None:
            return self.up_price is not None and price / self.scale >= self.up_price - 1e-6
        return price / self.prev - 1 >= self.pct - self.tolerance - 1e-12

    def at_down(self, price: float) -> bool:
        if self.tolerance is None:
            return self.down_price is not None and price / self.scale <= self.down_price + 1e-6
        return price / self.prev - 1 <= -(self.pct - self.tolerance) + 1e-12

    def one_word_up(self, bar) -> bool:
        return self.pattern_up or (self.at_up(bar.open) and self.at_up(bar.low))

    def one_word_down(self, bar) -> bool:
        return self.pattern_down or (self.at_down(bar.open) and self.at_down(bar.high))

    def within(self, price: float, bar, buy: bool) -> float:
        """``price`` kept inside the board: slippage never fills a buy above limit up or a sell below limit
        down. Traded prices known: the exchange's limit price. Adjusted prices alone: a price at the board is capped at the
        bar's high (low), the board's own price in that series; nothing traded beyond it."""
        if buy:
            if self.tolerance is None:
                return min(price, self.up_price * self.scale) if self.up_price is not None else price
            return min(price, float(bar.high)) if self.at_up(price) else price
        if self.tolerance is None:
            return max(price, self.down_price * self.scale) if self.down_price is not None else price
        return max(price, float(bar.low)) if self.at_down(price) else price


# When an order meets a bar (SimulatedBroker._rank).
AT_OPEN, INSIDE = 0, 1
MICRO = Decimal("0.000001")
_OVER = ("cancelled", "filled", "triggered")


class _Session:
    """What happens in one call of process_bars."""

    def __init__(self, bars: Dict[str, object]):
        self.bars = bars
        self.results: Dict[str, Tuple[List[Trade], List[Order]]] = {symbol: ([], []) for symbol in bars}
        self.working = set()                    # id of the orders that stay after this bar
        self.closed = set()                     # symbols that a sale on this bar sold out
        self.new: List[Order] = []              # orders made on this bar: protection of a purchase, the rest of a stop
        self.fresh: List[Order] = []            # of them: exits that work on the rest of this bar
        self.later: List[List[Order]] = []      # exits that begin with the next bar (T+1)


def _whole(quantity):
    """A share count as an int when it is one (records want whole numbers)."""
    return int(quantity) if float(quantity).is_integer() else float(quantity)


class SimulatedBroker:
    """
    模拟撮合经纪商
    
    持有账户状态, 处理委托, 模拟成交.
    """

    def __init__(
        self,
        initial_cash: float = 1_000_000,
        config: Optional[BrokerConfig] = None,
    ):
        self.initial_cash = initial_cash
        self.config = config or BrokerConfig()
        if not math.isfinite(initial_cash) or initial_cash <= 0:
            raise ValueError("Initial cash must be finite and positive")

        self.ledger = Ledger(initial_cash)
        self._terms: Dict[str, Terms] = {}
        self._pending_orders: List[Order] = []
        self._filled_orders: List[Order] = []
        self._trades: List[Trade] = []
        self._buy_today: Dict[str, str] = {}        # symbol -> date, T+1 限制
        self._bought_quantity: Dict[str, float] = {}

        # 净值曲线记录
        self._equity_curve: List[Tuple] = []  # [(date, total_value, cash, market_value)]
        self._fee_assumed: List[Tuple[str, str]] = []
        self._price_basis: Dict[str, str] = {}      # symbol -> raw / adjusted (see set_price_basis)
        # Signals that did not (fully) fill: [{symbol, direction, reason, outcome, ...}]
        self._unfilled: List[dict] = []
        self._entries: Dict[int, dict] = {}         # id(working order) -> its unfilled entry
        self._halted: Dict[str, List[dict]] = {}    # symbol -> unfilled entries of the halt it is in
        self._volume_taken: Dict[str, Tuple[str, float]] = {}   # listing -> (bar day, shares filled)
        # The cost model ``size``: what the days before were like, and what is known while a session is matched
        self._known_markets: Dict[str, MarketData] = {}
        self._usual: Dict[str, UsualDays] = {}
        self._filled_on: Dict[Tuple[str, str], Tuple[str, Any]] = {}       # (listing, side) -> (day, shares): one order more of that day pushes on
        self._matching: Dict[str, object] = {}                             # symbol -> its bar; empty between the sessions
        self._limits_today: Dict[str, Optional["_LimitState"]] = {}
        self._scales: Dict[str, float] = {}                                # symbol -> price of the series / traded price, on its last bar
        self.book: List[Order] = []                # every order that was sent, in that order (contracts.OrderRow)
        self._reinvest: Dict[str, Any] = {}         # symbol -> dividend money not reinvested yet
        self._reinvested = 0
        self.events: List[Dict[str, Any]] = []      # contracts.EventRow
        self.equity_rows: List[Dict[str, Any]] = []            # contracts.EquityRow, without the end valuation
        self._ids: Dict[str, int] = {}
        self.open_at_end = set()                    # id of the orders that still worked at the end of the data
        self.closing = False                        # the run is over: orders sent now are not recorded

    # ------------------------------------------------------------------ #
    #  公开属性
    # ------------------------------------------------------------------ #

    @property
    def cash(self) -> float:
        return float(self.ledger.cash)

    @property
    def _positions(self) -> Dict[str, Position]:
        return self.ledger.positions

    @property
    def total_value(self) -> float:
        """总资产 = 现金 + 持仓市值 (按最新市价) + 已除息未到账的分红"""
        return self.ledger.total()

    @property
    def positions(self) -> Dict[str, Position]:
        return self.ledger.positions

    @property
    def trades(self) -> List[Trade]:
        return self._trades

    @property
    def equity_curve(self) -> List[Tuple]:
        return self._equity_curve

    def new_id(self, kind: str) -> str:
        """The next id of a kind ("o" orders, "t" trades): the same run gives the same ids."""
        self._ids[kind] = self._ids.get(kind, 0) + 1
        return f"{kind}{self._ids[kind]:05d}"

    # ------------------------------------------------------------------ #
    #  How a symbol is traded
    # ------------------------------------------------------------------ #

    def use_real_prices(self, symbol: str) -> None:
        """Real mode for ``symbol``: fills on ticks inside the bar and the limits, exact money, events booked by book_event."""
        self.ledger.be_exact()
        self._terms[symbol] = Terms(symbol, self.config, real=True)
        self._price_basis[symbol] = "raw"

    def know_market(self, symbol: str, market: MarketData) -> None:
        """The traded bars of ``symbol``. The cost model ``size`` reads from them what is usual for the stock; without them it cannot charge."""
        self._known_markets[symbol] = market
        self._usual.pop(symbol, None)

    def terms(self, symbol: str) -> Terms:
        found = self._terms.get(symbol)
        if found is None:
            found = self._terms[symbol] = Terms(symbol, self.config)
        return found

    def set_price_basis(self, symbol: str, basis: str) -> None:
        """How limit prices are detected for `symbol` when its bars do not carry the traded prices (SessionBar.reference).

        raw:      the series is the traded price; limit = previous close x (1 +/- pct)
                  rounded half-up to the tick, as the exchange computes it.
        adjusted: qfq/hfq prices. Rounding the adjusted previous close to the tick
                  breaks at low adjusted prices, so the move is compared as a ratio
                  on the same series with a tolerance of 1.5 ticks relative to the
                  previous close (the series rounds both prices, and the exchange
                  rounded the real limit price).
        """
        if basis not in ("raw", "adjusted"):
            raise ValueError("price basis must be raw or adjusted")
        # The engine calls this when a symbol's data is added: an unresolvable
        # symbol (SymbolError) stops the run before any order.
        self.config.market_for(symbol)
        self._price_basis[symbol] = basis

    # ------------------------------------------------------------------ #
    #  委托处理
    # ------------------------------------------------------------------ #

    def submit_order(self, order: Order) -> Order:
        """提交委托

        market / limit: buy or sell. stop / target: sells that trigger inside a bar
        (see _fill_price); follow_position=True protects the whole position.
        Raises SymbolError when the symbol's market cannot be determined (with
        market="auto"): its lots, limits, T+1 and fees would be unknown.
        """
        self.config.market_for(order.symbol)
        exit_order = order.order_type in ("stop", "target")
        dated = order.is_buy and order.not_before is not None and order.order_type == "market"
        valid_quantity = math.isfinite(order.quantity) and (
            order.quantity > 0 or (exit_order and order.follow_position and order.quantity == 0)
            or (dated and order.quantity == 0))
        if (order.direction not in {"buy", "sell"} or order.order_type not in {"market", "limit", "stop", "target"}
                or not valid_quantity
                or not math.isfinite(order.price) or order.price < 0
                or (order.order_type != "market" and order.price <= 0)
                or (exit_order and order.direction != "sell")):
            order.status = "rejected"
            return order
        if self.config.round_sales and order.is_sell and order.quantity:
            order.quantity = self.config.lot_rule_for(order.symbol).round_sell(order.quantity, self._positions[order.symbol].quantity) \
                if order.symbol in self._positions else order.quantity
            if not order.quantity:
                order.status = "rejected"
                return order
        self._keep(order)
        self._pending_orders.append(order)
        logger.debug(f"[Broker] 提交委托: {order}")
        return order

    def _keep(self, order: Order) -> None:
        """Write the order into the book as it is now."""
        order.sent = {"quantity": order.quantity, "level": order.price, "date": _day(order.timestamp)}
        if not self.closing:
            self.book.append(order)

    def pending_orders(self, symbol: Optional[str] = None) -> List[Order]:
        """Orders still working (queued buys/sells), oldest first."""
        return [order for order in self._pending_orders if symbol is None or order.symbol == symbol]

    def cancel_order(self, order: Order, day=None) -> bool:
        """Withdraw a working order. Returns False if it is no longer pending. ``day``: the close at which that was decided."""
        if order not in self._pending_orders:
            return False
        self._pending_orders.remove(order)
        order.status = "cancelled"
        order.withdrawn = "replaced" if order.reason == "replaced" else "cancelled"
        order.reason = order.reason or "cancelled"
        if day is not None:
            self._changed(order, _day(day), "strategy")
        self._finish_entry(order, "cancelled")
        return True

    @staticmethod
    def _changed(order: Order, day: Optional[str], cause: str) -> None:
        """Record what the order is now: the shares still to fill (None: the whole position) and its level."""
        open_ended = order.follow_position or order.order_type == "reinvest" or isinstance(order, HoldEntry)
        left = None if open_ended else order.quantity - order.filled_qty
        order.changes.append({"date": day, "quantity": None if left is None else _whole(left),
                              "level": order.price if order.order_type in ("limit", *EXIT_TYPES) else None, "cause": cause})

    def process_bar(self, symbol: str, bar) -> Tuple[List[Trade], List[Order]]:
        """
        处理当前 bar 的挂单撮合 (one symbol: ``process_bars({symbol: bar})``).

        Life-cycle (BrokerConfig.buy_expiry_bars / sell_retry_bars): a buy that does
        not fill expires after 1 bar; a sell keeps retrying for up to 20 bars. Every
        bar an order fails to (fully) fill is recorded in `unfilled` with its reason.

        Args:
            symbol: 当前处理的标的
            bar:    当前 Bar 对象
        Returns:
            (本 bar 成交的 Trade 列表, 状态发生变化的订单列表)
        """
        return self.process_bars({symbol: bar})[symbol]

    def process_bars(self, bars: Dict[str, object]) -> Dict[str, Tuple[List[Trade], List[Order]]]:
        """Match the working orders of every symbol in `bars` against its bar of one day.

        One session, two phases, each across all the symbols: first everything that
        fills at the open, then everything inside the bar (_rank has the table). Within a phase orders
        go by step, then in the order they were submitted, whatever symbol they are
        for. So the result does not depend on the order of `bars` (the order the data
        was added), and a sale inside the bar can never pay for a purchase at that
        morning's open: a buy at the open has the cash there was at the open plus the
        proceeds of sales that filled at the open before it.

        The exits a purchase brings along (stop_pct ...) begin with its fill where shares can be sold the same day: after a
        purchase at the open the rest of the bar counts for them, after one inside the bar see _after_purchase. In T+1 markets
        they begin on the next bar; a touch on the day of the purchase is not remembered.

        Returns {symbol: (trades, orders whose state changed)} for every symbol in `bars`.
        """
        self._matching, self._limits_today = bars, {}
        try:
            return self._match(bars)
        finally:
            self._matching = {}

    def _match(self, bars: Dict[str, object]) -> Dict[str, Tuple[List[Trade], List[Order]]]:
        session = _Session(bars)
        for symbol in bars:
            self._halted.pop(symbol, None)
            self._scales[symbol] = getattr(bars[symbol], "scale", None) or 1.0
        candidates = []
        for order in self._pending_orders:
            if order.symbol in bars:
                if order.not_before is not None and (_day(bars[order.symbol].date) or "") < order.not_before:
                    session.working.add(id(order))            # its day has not come
                else:
                    candidates.append(order)
        sequence = {id(order): number for number, order in enumerate(self._pending_orders)}

        def ranked(orders):
            ranks = [(*self._rank(order, bars[order.symbol]), sequence.setdefault(id(order), len(sequence))) for order in orders]
            return [(rank, orders[at]) for at, rank in sorted(enumerate(ranks), key=lambda item: item[1])]

        inside = []
        for rank, order in ranked(candidates):
            early = order.order_type in EXIT_TYPES and order.symbol not in self._positions
            if rank[0] == AT_OPEN and not early:              # (an exit without a position: a purchase at this open may bring it)
                self._work(order, session)
            else:
                inside.append(order)
        inside, session.fresh = inside + session.fresh, []
        for _, order in ranked(inside):
            flat = order.symbol not in self._positions
            trade = self._work(order, session)
            if trade is not None and order.is_buy:
                self._after_purchase(order, trade, session, flat)

        for made in session.later:
            self._replace(made, session)
        self._pending_orders = [order for order in self._pending_orders + session.new
                                if order.symbol not in bars or id(order) in session.working]
        for symbol in bars:
            if symbol in session.closed and symbol not in self._positions:
                session.results[symbol][1].extend(self._cancel_exits(symbol, "position_closed"))
        return session.results

    # Order of events inside one daily bar. OHLC does not show the path, so when
    # two orders could both fill and their order is unknowable, the outcome worse
    # for the holder is assumed (the stop).
    #
    #   step  when            orders                                      fill price
    #   1     at the open     market sells                                open - slippage, never beyond the board
    #   2     at the open     stops at or above the open (gap through)    open - slippage
    #   3     at the open     sell limits and targets at or below the     open
    #                         open
    #   4     at the open     market buys                                 open + slippage
    #   5     at the open     buy limits at or above the open             open
    #   6     inside the bar  stops below the open that the low reaches   stop - slippage
    #   7     inside the bar  sell limits and targets above the open      limit / target
    #                         that the high reaches
    #   8     inside the bar  buy limits below the open the low reaches   limit
    #   9                     anything else (not reached: waits / ages)
    #
    # "- slippage" is the cost model ``fixed``. With ``size`` and ``none`` the fill price is the open or the level itself (_fill_price).
    #
    # So all sales at an open come before all purchases, in every price mode: what they bring in pays for the purchases, and a sale of everything
    # never sells what the same open has just bought (DECISIONS 43).
    # Within a step the order whose level the price passes first is first, in every price mode: the higher stop, the lower sell limit or
    # target, the higher purchase; then the order they were submitted in. So a sale at 11 that still waits when one at 10 sells everything has
    # its turn after it, and ends with the position instead of selling the next one. A stop and a sell
    # limit both touched inside the bar: the stop first (step 6 before 7). Once a
    # sell empties the position, the symbol's other sells are cancelled
    # (position_closed). There are no buy stops: exit orders are sells only.
    # The steps at the open of every symbol of the session come before step 6 of any symbol
    # (process_bars).
    def _rank(self, order: Order, bar) -> Tuple[int, int, float]:
        """(AT_OPEN / INSIDE, step, what decides between two orders of that step)."""
        try:
            open_ = float(bar.open)
        except (AttributeError, TypeError, ValueError):
            return INSIDE, 9, 0.0
        kind, passed = order.order_type, float(f"{order.price:.9g}")          # equal but for the noise of floats: equal
        if kind in ("market", "reinvest"):
            return AT_OPEN, 4 if order.is_buy else 1, 0.0
        level = self._level(order, bar)
        if kind in STOP_TYPES:
            return (AT_OPEN, 2, -passed) if open_ <= level else (INSIDE, 6, -passed)
        if order.is_sell:
            return (AT_OPEN, 3, 0.0) if open_ >= level else (INSIDE, 7, passed)
        return (AT_OPEN, 5, 0.0) if open_ <= level else (INSIDE, 8, -passed)

    def _level(self, order: Order, bar) -> float:
        """The price the bar is compared with: in real mode the order's level on the tick (contracts.order_level)."""
        terms = self.terms(order.symbol)
        if not terms.real:
            return order.price
        return order_level(order.price, terms.tick(_day(bar.date), order.price), order.direction, order.order_type)

    def _work(self, order: Order, session: "_Session", bought_at: Optional[float] = None) -> Optional[Trade]:
        """One order on its bar; the trade it made, if any. ``bought_at``: right after a purchase inside the bar at that price."""
        symbol, bar = order.symbol, session.bars[order.symbol]
        trades, changed = session.results[symbol]
        if order.status in _OVER:
            return None                                       # something earlier in this bar ended it
        gone = symbol not in self._positions
        if order.order_type == "reinvest" and symbol not in self._reinvest or gone and symbol in session.closed and order.is_sell \
                and order.order_type not in EXIT_TYPES:
            # A stop (or another sell) earlier in the bar sold the position out (and with it went the money to reinvest).
            self._end(order, "cancelled", "position_closed", changed)
            session.working.discard(id(order))
            return None
        before = len(trades)
        keep = (self._process_exit(order, bar, session, bought_at) if order.order_type in EXIT_TYPES
                else self._process_order(order, bar, session))
        (session.working.add if keep else session.working.discard)(id(order))
        trade = trades[before] if len(trades) > before else None
        if trade is not None and trade.direction == "sell" or order.status == "triggered":
            for other in self._pending_orders:
                if other.symbol == symbol and isinstance(other, HoldEntry) and other.begun and other.status in ("pending", "queued", "partially_filled"):
                    self._end(other, "cancelled", "position_closed", changed)      # sold from: it is not bought further
                    session.working.discard(id(other))
        if trade is not None and trade.direction == "sell" and symbol not in self._positions:
            session.closed.add(symbol)
            for other in self._pending_orders + session.new:
                if other.symbol == symbol and other.attached_to and other is not order \
                        and other.status not in _OVER:
                    self._end(other, "cancelled", "position_closed", changed)
                    session.working.discard(id(other))
        return trade

    def _end(self, order: Order, status: str, reason: str, changed: List[Order]) -> None:
        order.status, order.reason = status, reason
        self._finish_entry(order, status)
        changed.append(order)

    # -- exits that belong to a purchase ------------------------------- #

    def _protect(self, order: Order, trade: Trade, session: "_Session") -> None:
        """Make the stop, trailing line and target of a purchase from its fill price. They protect the whole position."""
        wanted = [(kind, pct) for kind, pct in (("stop", order.stop_pct), ("trailing", order.trailing_pct),
                                                ("target", order.target_pct)) if pct]
        made = []
        terms = self.terms(order.symbol)
        for kind, pct in wanted:
            level = trade.price * (1 + pct / 100.0 if kind == "target" else 1 - pct / 100.0)
            made.append(Order(
                order_id=f"{order.order_id}-{kind}", symbol=order.symbol, direction="sell", order_type=kind, quantity=0.0,
                price=level if terms.real else round(level, 4), timestamp=trade.timestamp, follow_position=True,
                attached_to=order.order_id, pct=pct, high_water=trade.price,
                bought_inside=_day(trade.timestamp) if trade.phase == "inside" else None))
        if not made:
            return
        for item in made:
            self._keep(item)
            session.working.add(id(item))
        session.new += made
        if terms.same_day(_day(trade.timestamp)):
            self._replace(made, session)
            session.fresh += made
        else:
            session.later.append(made)

    def _replace(self, made: List[Order], session: "_Session") -> None:
        """The exits of a purchase take the place of older ones of the same kind."""
        kinds, changed = {order.order_type for order in made}, session.results[made[0].symbol][1]
        newer = next(at for at, order in enumerate(session.new) if order is made[0])
        for old in self._pending_orders + session.new[:newer]:
            if old.symbol == made[0].symbol and old.order_type in kinds and old.status not in _OVER:
                self._changed(old, _day(made[0].timestamp), "strategy")
                self._end(old, "cancelled", "replaced", changed)
                session.working.discard(id(old))

    def _after_purchase(self, order: Order, trade: Trade, session: "_Session", flat: bool) -> None:
        """The exits after a purchase inside the bar (a buy limit below the open). The price passed the limit on its way to the
        low, so a stop below it that the low reaches was hit. The high may have been before the purchase: only the close shows
        that a target was reached. If just the high reached it nothing sells, and the purchase is ``ambiguous``."""
        exits, session.fresh = session.fresh, []
        terms = self.terms(order.symbol)
        if flat and terms.same_day(_day(trade.timestamp)):
            exits = exits + [other for other in self._pending_orders if other.symbol == order.symbol and not other.attached_to
                             and other.order_type in EXIT_TYPES and id(other) in session.working]
        bar, reached = session.bars[order.symbol], False
        for _, item in sorted(enumerate(exits), key=lambda pair: (pair[1].order_type not in STOP_TYPES,
                                                                  -pair[1].price if pair[1].order_type in STOP_TYPES else 0, pair[0])):
            if order.symbol not in self._positions:
                break
            self._work(item, session, bought_at=trade.price)
            reached = reached or item.status in ("filled", "triggered", "partially_filled")
        targets = [item for item in exits if item.order_type == "target" and item.attached_to]
        trade.ambiguous = not reached and any(bar.high >= self._level(item, bar) > bar.close for item in targets)

    def _process_exit(self, order: Order, bar, session: "_Session", bought_at: Optional[float] = None) -> bool:
        """Evaluate a stop, trailing line or target on one bar. Returns True while it keeps working."""
        new_trades, changed = session.results[order.symbol]
        if order.symbol not in self._positions:
            return True                       # nothing to protect (yet)
        try:
            triggered = self._basis(order, bar, bought_at) is not None
        except (TypeError, ValueError):
            triggered = False
        if not triggered:
            return True                       # not touched on this bar
        trade, reason = self._try_fill(order, bar, bought_at)
        if trade is None:
            if reason == "suspended":
                return True
            if order.status == "rejected":
                order.reason = reason or "rejected"
                entry = self._entry(order, bar.date, order.reason, self._wanted(order))
                entry["outcome"] = "rejected"
                self._entries.pop(id(order), None)
                changed.append(order)
                return False
            if order.order_type in STOP_TYPES:
                # Triggered but blocked (T+1, limit-down board, volume): it stays triggered.
                self._carry_stop(order, bar, reason or "not_filled", session)
                return False
            # A target touched but blocked keeps working as a limit at its price.
            order.reason = reason or "not_filled"
            self._entry(order, bar.date, order.reason, self._wanted(order))
            if order.status != "queued":
                order.status = "queued"
                changed.append(order)
            return True
        self._add_fill(order, trade, new_trades, changed)
        finished = order.symbol not in self._positions or (
            not order.follow_position and order.quantity - order.filled_qty <= 1e-9)
        if finished:
            self._finish(order, bar)
            return False
        if order.order_type in STOP_TYPES:
            self._carry_stop(order, bar, reason or "partial", session)
            return False
        order.status = "partially_filled"
        order.reason = reason or "partial"
        self._entry(order, bar.date, order.reason, self._wanted(order))
        return True

    def _add_fill(self, order: Order, trade: Trade, new_trades: List[Trade], changed: List[Order]) -> None:
        new_trades.append(trade)
        self._trades.append(trade)
        done_before = order.filled_qty
        order.filled_qty = done_before + trade.quantity
        order.filled_price = (order.filled_price * done_before + trade.price * trade.quantity) / order.filled_qty
        order.commission += trade.commission
        changed.append(order)

    def _finish(self, order: Order, bar) -> None:
        order.status = "filled"
        self._filled_orders.append(order)
        self._close_entry(order, bar)

    def _close_entry(self, order: Order, bar) -> None:
        """The order filled after all: its unfilled entry says when."""
        entry = self._entries.pop(id(order), None)
        if entry is not None:
            entry.update(outcome="filled_late", filled_date=_day(bar.date),
                         filled_price=round(order.filled_price, 4), filled_quantity=order.filled_qty)
            self._say_total(order, entry)

    def _carry_stop(self, order: Order, bar, reason: str, session: "_Session") -> None:
        """A stop triggered on `bar` that did not sell in full: the rest becomes a
        TriggeredSell (market) from the next bar on. Its unfilled-log entry is the
        stop's, with carried_by / triggered_date, and follows the market sell to
        its outcome (filled_late, expired, open_at_end). A second stop line of the same purchase has nothing left to protect
        and ends with it."""
        changed = session.results[order.symbol][1]
        held = self._positions.get(order.symbol)
        quantity = min(self._wanted(order), held.quantity if held else 0.0)
        order.status = "triggered"
        order.reason = reason
        if order not in changed:
            changed.append(order)
        if quantity <= 1e-9:
            self._finish_entry(order, "filled_late")
            return
        rest = TriggeredSell(
            order_id=f"{order.order_id}-rest", symbol=order.symbol, direction="sell", order_type="market",
            quantity=quantity, price=0.0, timestamp=bar.date, status="queued", reason=reason,
            triggered_by=order.order_id, exit_reason=order.order_type,
        )
        entry = self._entry(order, bar.date, reason, quantity)
        self._entries.pop(id(order), None)
        entry.update(carried_by=rest.order_id, triggered_date=_day(bar.date), filled_at_trigger=order.filled_qty)
        self._entries[id(rest)] = entry
        self._keep(rest)
        session.new.append(rest)
        session.working.add(id(rest))
        changed.append(rest)
        for other in self._pending_orders + session.new:
            if order.attached_to and other.attached_to == order.attached_to and other is not order \
                    and other.order_type in STOP_TYPES and other.status not in _OVER:
                self._changed(other, _day(bar.date), "strategy")
                self._end(other, "cancelled", "replaced", changed)
                session.working.discard(id(other))
        logger.info(f"[Broker] 止损已触发未全部成交: {order.symbol} 剩余 {quantity} 转为市价卖单 原因={reason}")

    def _cancel_exits(self, symbol: str, reason: str) -> List[Order]:
        """Stops and targets of a closed position (one cancels the other)."""
        cancelled = []
        for order in [o for o in self._pending_orders if o.symbol == symbol and o.order_type in EXIT_TYPES]:
            self._pending_orders.remove(order)
            self._end(order, "cancelled", reason, cancelled)
        return cancelled

    def move_trailing_lines(self, bars: Dict[str, object]) -> None:
        """At the close: a trailing line follows the highest price since the purchase. The high of the day of the purchase
        counts when it was bought at the open. The line works from the next bar on and never moves down."""
        for order in self._pending_orders:
            bar = bars.get(order.symbol) if order.order_type == "trailing" else None
            if bar is None:
                continue
            if order.bought_inside == _day(bar.date):
                continue
            order.high_water = max(order.high_water, float(bar.high))
            level = order.high_water * (1 - order.pct / 100.0)
            level = level if self.terms(order.symbol).real else round(level, 4)
            if level > order.price:
                order.price = level
                self._changed(order, _day(bar.date), "trail")

    # ------------------------------------------------------------------ #
    #  Dated entries, dividends reinvested, corporate actions
    # ------------------------------------------------------------------ #

    def budget(self, pct_cash: Optional[float] = None, weight: Optional[float] = None):
        """The cash a purchase may use: a share of the cash, or a share of the whole account as far as the cash reaches."""
        cash = self.cash
        if weight is not None:
            pct_cash = min(1.0, weight * self.total_value / cash) if cash > 0 else 0.0
        if not self.ledger.exact:
            return cash * pct_cash
        return min(self.ledger.cash, (self.ledger.cash * self.ledger.money(pct_cash)).quantize(MICRO))      # a third of 3 is 1

    def size_dated_entries(self, symbols, day: str, last_close_day: str) -> None:
        """Before the session of ``day``: entries of ``symbols`` that may fill on it are sized again with the last close before
        that open (of the session ``last_close_day``)."""
        for order in self._pending_orders:
            if order.not_before is None or order.symbol not in symbols or order.not_before > day or order.pct_cash is None and order.weight is None:
                continue
            if isinstance(order, HoldEntry):
                continue                      # sized by the open it fills at
            price = self.ledger.marks.get(order.symbol)
            if price is None:
                continue
            quantity = self.affordable_quantity(order.symbol, price, self.budget(order.pct_cash, order.weight), last_close_day, order.order_type)
            if quantity <= 0:
                self.log_unaffordable(order, price, last_close_day)
            if quantity != order.quantity:
                order.quantity = quantity
                self._changed(order, _day(last_close_day), "size")

    def log_unaffordable(self, order: Order, price: float, day) -> None:
        """A purchase sized to less than one lot: a dated entry goes on working, any other was not sent."""
        lot, available = self.config.lot_for(order.symbol), float(self.budget(order.pct_cash, order.weight))
        reason = "lot_unaffordable" if available > 0 else "insufficient_cash"
        entry = self._entry(order, day, reason, lot) if order.not_before is not None else self.log_unfilled(
            symbol=order.symbol, direction="buy", order_type=order.order_type, quantity=lot, reason=reason, signal_date=day,
            outcome="not_submitted")
        entry.update(lot=lot, price=round(price, 4), lot_cost=round(self.lot_cost(order.symbol, price, day, order.order_type), 2),
                     budget=round(available, 2))

    def accrue(self, symbol: str, since, until) -> None:
        """Interest on the cash from the close of the session ``since`` to the session ``until``, at the rate of ``since`` in the
        currency of ``symbol``."""
        rate = self.config.cash_rate
        if rate == "market":
            rate = self.terms(symbol).cash_rate(_day(since))
        if rate:
            self.ledger.accrue(_day(until), rate, (until - since).days)

    def book_event(self, symbol: str, action: CorporateAction, day: str, recorded: bool = True) -> Optional[Dict[str, Any]]:
        """Real mode: book a corporate action in the account and restate the working orders. The EventRow, or None before the
        symbol's first bar. ``recorded``: False before the run has begun; then only the mark moves.

        Levels are multiplied by the price factor. A purchase of a fixed number of shares grows with the share ratio. A sale
        that covered the whole position covers the new one, a smaller one becomes a legal part of it."""
        row = self.ledger.book_event(symbol, day, action, self.config.rights, self.terms(symbol).withheld(action.ex_date))
        if row is None:
            return None
        if recorded:
            self.events.append(row)
        factor, held, now = row["price_factor"], row["shares_before"], row["shares_after"]
        for order in list(self._pending_orders):
            if order.symbol != symbol:
                continue
            level = order.price
            if order.order_type in ("limit", *EXIT_TYPES):
                order.price, order.high_water = level * factor, order.high_water * factor
            moved = order.price != level
            if not order.follow_position and order.order_type != "reinvest":
                left = order.quantity - order.filled_qty
                if order.is_buy:
                    after = grow_shares(left, action.share_ratio)[0]
                elif left >= held:
                    after = now
                else:
                    after = self.config.lot_rule_for(symbol).round_sell(grow_shares(left, action.share_ratio)[0], now)
                order.quantity, moved = order.filled_qty + after, moved or after != left
                if order.is_sell and after <= 0:
                    self._pending_orders.remove(order)
                    self._end(order, "cancelled", "below_min_lot" if now else "position_closed", [])
                    continue
            if moved and not isinstance(order, HoldEntry):
                self._changed(order, day, "event")
        if held and not now:
            self._cancel_exits(symbol, "position_closed")
            self._reinvest.pop(symbol, None)
        return row

    def settle(self, day) -> None:
        """Real mode, after the matching of a session: dividends that are due become cash. With reinvest_dividends that money
        buys shares at the next open, while the position is held."""
        for symbol, amount in self.ledger.settle(_day(day)).items():
            if not self.config.reinvest_dividends or symbol not in self._positions:
                continue
            self._reinvest[symbol] = self._reinvest.get(symbol, 0) + amount
            if not any(order.order_type == "reinvest" and order.symbol == symbol for order in self._pending_orders):
                self._reinvested += 1
                order = Order(order_id=f"reinvest-{self._reinvested}", symbol=symbol, direction="buy", order_type="reinvest",
                              quantity=0.0, price=0.0, timestamp=day)
                self._keep(order)
                self._pending_orders.append(order)

    def _wanted(self, order: Order):
        """Quantity still to fill (the whole position for follow_position exits)."""
        if order.follow_position:
            held = self._positions.get(order.symbol)
            return held.quantity if held else 0
        if isinstance(order, HoldEntry) and not order.begun:
            return max(order.quantity, self.config.lot_for(order.symbol))
        return order.quantity - order.filled_qty

    # ------------------------------------------------------------------ #
    #  Orders that wait
    # ------------------------------------------------------------------ #

    def process_missing_bar(self, symbol: str, date) -> List[Order]:
        """A session without a bar for `symbol`: it is suspended, nothing fills. A purchase dies, a sale keeps waiting (such a
        session does not count for its lifetime), stops and targets stay, a dated entry waits for the first bar."""
        changed: List[Order] = []
        remaining = []
        waiting = self._halted.setdefault(symbol, [])         # entries of orders this halt met: they say how long it was
        for order in self._pending_orders:
            if order.symbol != symbol or order.order_type in (*EXIT_TYPES, "reinvest") \
                    or (order.not_before is not None and (_day(date) or "") < order.not_before):
                remaining.append(order)
                continue
            entry = self._entry(order, date, "suspended", self._wanted(order))
            if not any(entry is other for other in waiting):
                entry["halted_sessions"] = 0
                waiting.append(entry)
            if self._wait(order, date, "suspended", changed):
                remaining.append(order)
        for entry in waiting:
            entry["halted_sessions"] += 1
        self._pending_orders = remaining
        return changed

    def close_pending(self, date) -> List[Order]:
        """End of data: orders still working are logged as open_at_end and dropped."""
        changed = list(self._pending_orders)
        for order in changed:
            order.status = "cancelled"
            if order.order_type in (*EXIT_TYPES, "reinvest") and id(order) not in self._entries:
                order.reason = "end_of_data"        # never triggered: not a missed signal
                continue
            entry = self._entry(order, date, order.reason or "end_of_data", self._wanted(order))
            entry["outcome"] = "open_at_end"
            self._say_total(order, entry)
            self._entries.pop(id(order), None)
            order.reason = order.reason or "end_of_data"
        self._pending_orders = []
        self.open_at_end = {id(order) for order in changed}
        return changed

    def _process_order(self, order: Order, bar, session: "_Session") -> bool:
        """Try one order on one bar. Returns True while the order keeps working."""
        new_trades, changed = session.results[order.symbol]
        if isinstance(order, HoldEntry):
            return self._process_hold(order, bar, new_trades, changed)
        if order.not_before is not None and order.quantity - order.filled_qty <= 0:
            return True                       # a dated entry that is less than one lot today
        trade, reason = self._try_fill(order, bar)
        if order.order_type == "reinvest":
            return self._after_reinvesting(order, trade, reason, new_trades, changed)
        if trade is None:
            if order.status == "rejected":
                order.reason = reason or "rejected"
                entry = self._entry(order, bar.date, order.reason, order.quantity - order.filled_qty)
                entry["outcome"] = "rejected"
                self._entries.pop(id(order), None)
                changed.append(order)
                return False
            return self._wait(order, bar.date, reason or "not_filled", changed)

        self._add_fill(order, trade, new_trades, changed)
        if order.is_buy:
            self._protect(order, trade, session)
        left = order.quantity - order.filled_qty
        if left <= 1e-9 or (order.is_sell and order.symbol not in self._positions):
            self._finish(order, bar)
            return False
        if order.is_buy:
            # The rest of a buy is not carried to the next bar.
            order.status = "partial_cancelled"
            order.reason = reason or "partial"
            self._filled_orders.append(order)
            small = max(self.config.lot_for(order.symbol), SMALL_CUT * order.quantity)
            if order.reason == "insufficient_cash" and left <= small + 1e-9:
                self._close_entry(order, bar)                 # the open was a little above the close: no missed signal
                return False
            entry = self._entry(order, bar.date, order.reason, left)
            entry.update(outcome="partial", filled_quantity=order.filled_qty)
            self._entries.pop(id(order), None)
            return False
        # The rest of a sell keeps working.
        order.status = "partially_filled"
        return self._wait(order, bar.date, reason or "partial", changed, already_changed=True)

    def _process_hold(self, order: HoldEntry, bar, new_trades: List[Trade], changed: List[Order]) -> bool:
        """One bar of a HoldEntry. True while something is left to buy."""
        order.tried_at = None
        trade, reason = self._try_fill(order, bar)
        if trade is not None:
            self._add_fill(order, trade, new_trades, changed)
        left = order.quantity - order.filled_qty
        if order.begun:
            complete = self.config.lot_rule_for(order.symbol).round_buy(left) <= 0
            if complete or order.tried_at is not None and self.affordable_quantity(order.symbol, order.tried_at, self.ledger.cash, bar.date) <= 0:
                order.status = "filled" if complete else "partial_cancelled"         # (the price rose: the money is used up)
                order.reason = "" if complete else "insufficient_cash"
                self._filled_orders.append(order)
                self._close_entry(order, bar)
                if trade is None:
                    changed.append(order)
                return False
        elif reason in ("lot_unaffordable", "insufficient_cash"):
            self.log_unaffordable(order, order.tried_at, bar.date)
        self._wait(order, bar.date, reason or "volume_cap", changed, already_changed=trade is not None)
        if order.begun:
            order.status = "partially_filled"
        elif reason not in ("suspended", "limit_up", "limit_queue"):     # the market sold, and one lot was too much: see measures.holding
            self._entries[id(order)].setdefault("possible_since", _day(bar.date))
        return True

    def _after_reinvesting(self, order: Order, trade: Optional[Trade], reason: Optional[str], new_trades, changed) -> bool:
        """The purchase of a dividend's money works on one bar. What it did not use is carried to the next dividend; that is no
        missed signal, so nothing is logged."""
        if trade is None:
            if reason == "suspended":
                return True
            self._end(order, "expired", reason or "not_filled", changed)
            return False
        self._add_fill(order, trade, new_trades, changed)
        beside = sum(self.ledger.money(part) for part in (trade.spread_cost, trade.impact_cost) if part)
        self._reinvest[order.symbol] -= self.ledger.amount(trade.price, trade.quantity) + self.ledger.money(trade.commission) + beside
        order.status = "filled"
        self._filled_orders.append(order)
        return False

    def _wait(self, order: Order, date, reason: str, changed: List[Order], already_changed: bool = False) -> bool:
        """Count one bar without a (full) fill; expire the order when its time is up. A halted day ends a purchase and is not
        counted for a sale; a dated entry waits as long as it takes."""
        halted, dated = reason == "suspended", order.not_before is not None
        if order.is_buy and not dated or not halted:
            order.bars_waited += 1
        order.reason = reason
        if isinstance(order, TriggeredSell):
            order.tried = True
        entry = self._entry(order, date, reason, self._wanted(order))
        limit = self.config.sell_retry_bars if order.is_sell else 1 if halted else self.config.buy_expiry_bars
        if not dated and order.bars_waited >= limit:
            order.status = "expired"
            entry["outcome"] = "expired"
            self._entries.pop(id(order), None)
            if not already_changed:
                changed.append(order)
            logger.info(f"[Broker] 委托过期: {order.symbol} {order.direction} 原因={reason} 等待 {order.bars_waited} 根K线")
            return False
        if order.status not in ("queued", "partially_filled"):
            order.status = "queued"
            if not already_changed:
                changed.append(order)
        return True

    def _entry(self, order: Order, date, reason: str, quantity) -> dict:
        """The unfilled-log entry of a working order (created at its first miss)."""
        entry = self._entries.get(id(order))
        if entry is None:
            entry = self.log_unfilled(
                symbol=order.symbol, direction=order.direction, order_type=order.order_type,
                quantity=quantity, reason=reason, signal_date=order.timestamp, date=date,
                order_id=order.order_id, outcome="pending", reasons=[reason], bars_waited=order.bars_waited,
            )
            self._entries[id(order)] = entry
        else:
            entry["quantity"] = quantity
            entry["bars_waited"] = order.bars_waited
            if reason not in entry["reasons"]:
                entry["reasons"].append(reason)
        return entry

    def _finish_entry(self, order: Order, outcome: str) -> None:
        entry = self._entries.pop(id(order), None)
        if entry is not None:
            entry["outcome"] = "partial" if isinstance(order, HoldEntry) and order.begun else outcome
            self._say_total(order, entry)

    @staticmethod
    def _say_total(order: Order, entry: dict) -> None:
        """The entry of a HoldEntry that ends speaks of all its days."""
        if isinstance(order, HoldEntry) and order.begun:
            entry.update(quantity=order.quantity, filled_quantity=order.filled_qty)

    # ------------------------------------------------------------------ #
    #  Values
    # ------------------------------------------------------------------ #

    def update_positions_price(self, symbol: str, current_price: float):
        """更新持仓的当前市值"""
        self.ledger.marks[symbol] = current_price
        if symbol in self._positions:
            self._positions[symbol].update_price(current_price)

    def record_equity(self, date, market_prices: Dict[str, float]):
        """记录当日净值 (使用收盘价)"""
        ledger = self.ledger
        ledger.marks.update(market_prices)
        total, held = self.total_value, ledger.positions
        self._put_equity((date, total, self.cash, ledger.market_value()))
        self.equity_rows.append({
            "date": _day(date), "shares": {symbol: int(round(position.quantity)) for symbol, position in held.items()},
            "mark": {symbol: float(ledger.marks.get(symbol, position.avg_cost)) for symbol, position in held.items()},
            "cash": self.cash, "receivable": ledger.receivable, "total": total})

    def record_final_value(self, date) -> None:
        """After the end valuation: the last point of the curve is the account in cash, its costs paid."""
        self._put_equity((date, self.total_value, self.cash, self.ledger.market_value()))

    def _put_equity(self, row: Tuple) -> None:
        if self._equity_curve and self._equity_curve[-1][0] == row[0]:
            self._equity_curve[-1] = row
        else:
            self._equity_curve.append(row)

    def get_position(self, symbol: str) -> Optional[Position]:
        return self._positions.get(symbol)

    def sell_block_reason(self, symbol: str, bar) -> Optional[str]:
        """Why a sell could not trade on `bar` at all: suspended / limit_down / None."""
        try:
            valid = all(math.isfinite(float(getattr(bar, name))) and float(getattr(bar, name)) > 0
                        for name in ("open", "high", "low", "close", "volume"))
        except (AttributeError, TypeError, ValueError):
            valid = False
        if not valid:
            return "suspended"
        if self.config.enforce_price_limits:
            limits = self._limit_state(symbol, bar)
            if limits is not None and limits.one_word_down(bar):
                return "limit_down"
        return None

    def t_plus_one_locked(self, symbol: str, when) -> float:
        """Shares of `symbol` bought on `when` that A-share T+1 keeps from being sold that day."""
        if self.terms(symbol).same_day(_day(when)):
            return 0.0
        if self._buy_today.get(symbol) != _day(when):
            return 0.0
        held = self._positions.get(symbol)
        return min(self._bought_quantity.get(symbol, 0.0), held.quantity if held else 0.0)

    @property
    def unfilled(self) -> List[dict]:
        """Every signal that did not fill in full, with the reason (see log_unfilled)."""
        return [dict(entry) for entry in self._unfilled]

    def log_unfilled(self, *, symbol: str, direction: str, order_type: str, quantity, reason: str,
                     signal_date, outcome: str, date=None, order_id: Optional[str] = None, **extra) -> dict:
        """Record a signal that did not fill.

        reason:  lot_unaffordable / insufficient_cash / limit_up / limit_down /
                 suspended / t_plus_one / volume_cap / limit_queue / ...
        outcome: not_submitted (never became an order), expired, partial
                 (remainder cancelled), filled_late, open_at_end, rejected.
        """
        entry = {
            "symbol": symbol,
            "direction": direction,
            "order_type": order_type,
            "order_id": order_id,
            "signal_date": _day(signal_date),
            "date": _day(date if date is not None else signal_date),
            "quantity": quantity,
            "reason": reason,
            "outcome": outcome,
            **extra,
        }
        self._unfilled.append(entry)
        return entry

    def force_close(self, symbol: str, price: float, timestamp) -> Optional[Trade]:
        """在回测结束时按指定价格强制平仓: the end valuation, with the fees and the dividend tax of a sale."""
        pos = self._positions.get(symbol)
        if pos is None or pos.quantity <= 0:
            return None
        self.ledger.marks[symbol] = price
        trade = self._book_sale(symbol, pos.quantity, price, timestamp, order_id="FORCE_CLOSE", reason="end_mark", basis=price,
                                phase="end")
        self._trades.append(trade)
        return trade

    # ------------------------------------------------------------------ #
    #  内部方法
    # ------------------------------------------------------------------ #

    def _fees(self, symbol: str, side: str, qty, price, when) -> FeeBreakdown:
        fees = self.config.fees_for(symbol, side, qty, price, when)
        if fees.assumed:
            key = (fees.market, str(when)[:10])
            if key not in self._fee_assumed:
                self._fee_assumed.append(key)
        return fees

    def _cost(self, symbol: str, side: str, quantity, price: float, when, order_type: str = "market") -> Cost:
        """What a fill pays beside its fees: nothing but in the model ``size``, and there only what takes any price (AT_ANY_PRICE). While a
        session is matched the fills before it on the same side and the day's price limit count; a purchase that is only planned in the
        evening knows neither. ValueError when nobody said what is usual for the stock."""
        if self.config.cost_model != "size" or order_type not in AT_ANY_PRICE:
            return FREE
        usual = self._usual.get(symbol)
        if usual is None:
            if symbol not in self._known_markets:
                raise ValueError(f"the cost model size needs the traded bars of {symbol} (know_market)")
            usual = self._usual[symbol] = UsualDays(self._known_markets[symbol])
        day, bar, already, limit = _day(when), self._matching.get(symbol), 0, None
        if bar is not None:
            filled = self._filled_on.get((self._listing_key(symbol), side))
            already = filled[1] if filled is not None and filled[0] == day else 0
            limits = self._limits_of(symbol, bar)
            if limits is not None:
                limit = limits.up_price if side == "buy" else limits.down_price
        return self.terms(symbol).size_cost(side, quantity, price, day, usual.on(day), scale=self._scales.get(symbol, 1.0), already=already, limit=limit)

    def _limits_of(self, symbol: str, bar) -> Optional["_LimitState"]:
        """The limits of the session that is matched, worked out once; None when the account does not ask for any."""
        if not self.config.enforce_price_limits:
            return None
        if symbol not in self._limits_today:
            self._limits_today[symbol] = self._limit_state(symbol, bar)
        return self._limits_today[symbol]

    def _with_cost(self, fees: float, cost: Cost) -> float:
        """Fees and cost in one amount, as the account books them."""
        return float(number(fees) + cost.money) if cost.money else fees

    def _amounts(self, cost: Cost, quantity, price: float) -> Dict[str, float]:
        """The two fields of a Trade; none of them unless the model is ``size``."""
        if self.config.cost_model != "size":
            return {}
        spread, impact = amounts(cost, number(quantity), price) if cost.money else (0, 0)
        return {"spread_cost": float(spread), "impact_cost": float(impact)}

    def affordable_quantity(self, symbol: str, price: float, cash, when, order_type: str = "market") -> int:
        """Largest buy quantity allowed by the lot rule whose price, fees and cost fit in `cash`."""
        rule = self.config.lot_rule_for(symbol)
        if price <= 0 or cash <= 0:
            return 0
        if self.ledger.exact or self.config.cost_model == "size":
            return self._most_affordable(rule, symbol, price, self.ledger.money(cash), when, order_type)
        qty = rule.round_buy(cash / price)
        while qty > 0:
            over = price * qty + self._peek_fees(symbol, "buy", qty, price, when) - cash
            if over <= 1e-9:
                break
            # Step down by the overshoot first, then step by step.
            qty = rule.round_buy(qty - max(rule.step, int(over / price) // rule.step * rule.step))
        return max(qty, 0)

    def _most_affordable(self, rule, symbol: str, price: float, cash, when, order_type: str = "market") -> int:
        """To the cent. The cost only grows with the quantity, so the answer is searched by halves."""
        cash = cash if self.ledger.exact else cash + 1e-9

        def fits(quantity: int) -> bool:
            return self.ledger.amount(price, quantity) + self.ledger.money(self._charge(symbol, quantity, price, when, order_type)) <= cash

        if not fits(rule.minimum):
            return 0
        fewest, most = 0, (int(float(cash) / price) - rule.minimum) // rule.step + 1         # steps above the minimum; ``fewest`` fits
        while fewest < most:
            middle = (fewest + most + 1) // 2
            if fits(rule.minimum + middle * rule.step):
                fewest = middle
            else:
                most = middle - 1
        return rule.minimum + fewest * rule.step

    def lot_cost(self, symbol: str, price: float, when, order_type: str = "market") -> float:
        """Cost of the smallest allowed buy, fees included."""
        qty = self.config.lot_for(symbol)
        return price * qty + self._charge(symbol, qty, price, when, order_type)

    def _charge(self, symbol: str, qty, price, when, order_type: str = "market") -> float:
        """What a candidate purchase pays besides its price: fees, and the cost of the model ``size``."""
        return self._with_cost(self._peek_fees(symbol, "buy", qty, price, when), self._cost(symbol, "buy", qty, price, when, order_type))

    def _peek_fees(self, symbol: str, side: str, qty, price, when) -> float:
        """Fees of a candidate fill without recording schedule assumptions."""
        return self.config.fees_for(symbol, side, qty, price, when).total

    @property
    def fee_assumptions(self) -> List[Tuple[str, str]]:
        """(market, trade date) of fills charged at a schedule row dated after the trade."""
        return list(self._fee_assumed)

    def _limit_pct_for_symbol(self, symbol: str, when=None) -> Optional[float]:
        """Daily limit of the symbol's board on `when` (market_rules.LIMIT_TABLE)."""
        return market_rules.price_limit_pct(symbol, when, self.config.market_for(symbol))

    def _limit_prices(self, symbol: str, bar) -> Tuple[Optional[float], Optional[float]]:
        """(limit up, limit down) in traded prices from the exchange's previous close, or from the bar's own one."""
        reference = getattr(bar, "reference", None) or getattr(bar, "prev_close", 0) or 0
        if reference <= 0:
            return None, None
        return self.terms(symbol).limits(_day(getattr(bar, "date", None)), reference, getattr(bar, "number", None)) or (None, None)

    def _limit_state(self, symbol: str, bar) -> Optional["_LimitState"]:
        """Limit detection for one bar of an A-share symbol, or None without a limit."""
        terms = self.terms(symbol)
        if not terms.a_share:
            return None
        prev_close = float(getattr(bar, "prev_close", 0) or 0)
        if not math.isfinite(prev_close) or prev_close <= 0:
            return None
        state, day = _LimitState(prev=prev_close), getattr(bar, "date", None)
        traded = getattr(bar, "reference", None) is not None
        if traded or self._price_basis.get(symbol, "raw") == "raw":
            state.up_price, state.down_price = self._limit_prices(symbol, bar)
            if state.up_price is None:
                return None
            state.scale = (getattr(bar, "scale", None) or 1.0) if traded else 1.0
            half_a_tick = float(terms.tick(_day(day), state.up_price)) / 2
            if traded and (bar.high / state.scale > state.up_price + half_a_tick
                           or bar.low / state.scale < state.down_price - half_a_tick):
                return None                   # it traded beyond the limits of the rule: they were not those of this day
        else:
            state.pct = self._limit_pct_for_symbol(symbol, day)
            if state.pct is None:
                return None
            state.tolerance = 1.5 * float(terms.fixed_tick) / prev_close
        if terms.may_be_st(day):
            if (bar.high - bar.low) <= 1e-9 * max(abs(bar.high), 1.0):
                state.pattern_up, state.pattern_down = self._at_st_limit(terms, bar, state)
        return state

    def _at_st_limit(self, terms: Terms, bar, state: "_LimitState") -> Tuple[bool, bool]:
        """Whether the one price of the day is the upper or the lower limit of an ST share."""
        if state.tolerance is None:
            reference = getattr(bar, "reference", None) or state.prev
            up, down = terms.st_limits(_day(bar.date), reference) or (0.0, 0.0)
            traded = bar.close / state.scale
            return abs(traded - up) < 1e-6, abs(traded - down) < 1e-6
        share = market_rules.in_force(market_rules.LIMIT_TABLE[market_rules.ST], market_rules._as_date(bar.date))
        move = bar.close / state.prev - 1                   # adjusted prices alone: as near as their rounding allows
        return abs(move - share) <= state.tolerance + 1e-12, abs(move + share) <= state.tolerance + 1e-12

    def _sellable(self, order: Order, wanted, day: str) -> Tuple[Any, Optional[float], Optional[str]]:
        """(shares to sell, shares that T+1 leaves free or None, why nothing can be sold)."""
        held = self._positions.get(order.symbol)
        if held is None or held.quantity <= 0:
            logger.warning(f"[Broker] 无持仓可卖: {order.symbol}")
            order.status = "rejected"
            return 0, None, "no_position"
        # Every sell follows the lot rule (LotRule.valid_sell): whole lots, the
        # entire odd remainder or the whole position, never a fraction of a share.
        target = min(wanted, held.quantity)
        if not self.config.lot_rule_for(order.symbol).valid_sell(target, held.quantity):
            logger.warning(f"[Broker] 卖出数量不符合整手规则: {order.symbol} {target} / 持仓 {held.quantity}")
            order.status = "rejected"
            return 0, None, "odd_lot"
        # --- T+1 限制: 当日买入的股票不能当日卖出 ---
        if not day or self._buy_today.get(order.symbol) != day or self.terms(order.symbol).same_day(day):
            return target, None, None
        free = max(0.0, held.quantity - self._bought_quantity.get(order.symbol, 0.0))
        return target, free, None if free > 0 else "t_plus_one"

    def _try_fill(self, order: Order, bar, bought_at: Optional[float] = None) -> Tuple[Optional[Trade], Optional[str]]:
        """Try to fill what is left of `order` on `bar`.

        Returns (trade, reason): reason says why nothing filled (trade None) or why
        only part of the order filled (trade set), e.g. suspended, limit_up,
        limit_down, t_plus_one, volume_cap, limit_queue, insufficient_cash.
        """
        cfg = self.config
        date_str = _day(bar.date) or ""
        if not all(math.isfinite(float(getattr(bar, field, float("nan")))) and float(getattr(bar, field, 0)) > 0
                   for field in ("open", "high", "low", "close", "volume")):
            return None, "suspended"
        target, available_qty = self._wanted(order), None
        if order.is_sell:
            target, available_qty, blocked = self._sellable(order, target, date_str)
            if blocked:
                return None, blocked

        limits = self._limits_of(order.symbol, bar)
        if limits is not None and cfg.block_one_word_limit and (
                (order.is_buy and limits.one_word_up(bar)) or (order.is_sell and limits.one_word_down(bar))):
            logger.debug(f"[Broker] 一字涨跌停无法成交: {order.symbol} {order.direction}")
            return None, "limit_up" if order.is_buy else "limit_down"

        basis = self._basis(order, bar, bought_at)
        if basis is None:
            return None, "price_not_reached"
        fill_price = self._fill_price(order, bar, basis)
        if limits is not None and cfg.cost_model == "fixed":
            # A fill at the board is a fill at the limit price (and queued: limit_queue below), not beyond it.
            fill_price = limits.within(fill_price, bar, order.is_buy)
        if order.order_type == "reinvest":
            budget = min(self._reinvest[order.symbol], self.ledger.cash)
            order.quantity = target = self.affordable_quantity(order.symbol, fill_price, budget, bar.date, order.order_type)
            if target <= 0:
                return None, "below_min_lot"
        elif isinstance(order, HoldEntry):
            order.tried_at = fill_price
            if not order.begun:
                budget = self.budget(weight=order.weight)
                order.quantity = target = self.affordable_quantity(order.symbol, fill_price, budget, bar.date)
                if target <= 0:
                    return None, "lot_unaffordable" if budget > 0 else "insufficient_cash"

        at_open = bought_at is None and self._rank(order, bar)[0] == AT_OPEN
        max_fill, cap_reason = self._volume_left(order, bar, fill_price, limits, at_open)
        if order.is_sell:
            qty, limited_by = self._sell_quantity(order, target, max_fill, cap_reason, available_qty)
        else:
            qty, limited_by = self._buy_quantity(order, target, max_fill, cap_reason, fill_price, bar.date)
        if qty <= 0:
            return None, limited_by

        trade = self._execute(order, qty, fill_price, bar.date, basis, "open" if at_open else "inside")
        self._volume_taken[self._listing_key(order.symbol)] = (
            date_str, self._volume_used(order.symbol, bar) + trade.quantity)
        return trade, limited_by

    def _volume_left(self, order: Order, bar, fill_price: float, limits, at_open: bool) -> Tuple[float, str]:
        """(shares that can still trade on this bar, the name of the cap)."""
        # 成交量限制: 本 bar 该标的所有成交合计不超过成交量的 10% (防止不切实际的大单).
        # One budget per listing and bar, shared by every order on the instrument
        # whatever symbol text it was sent under (600000, SHA:600000, 600000.SH),
        # used up in the order the bar's events are processed (see _rank).
        cap, cap_reason = bar.volume * self.config.volume_cap, "volume_cap"
        # 若处于涨跌停附近，进一步假设只有少量排队成交机会 (同样是整根 bar 合计).
        # A fill at the open happens before the rest of the bar: only its own price
        # counts. Inside the bar the path is unknown, so a bar that touched the
        # limit counts as near it.
        if limits is None:
            near = False
        elif order.is_buy:
            near = limits.at_up(fill_price) or (not at_open and limits.at_up(bar.high))
        else:
            near = limits.at_down(fill_price) or (not at_open and limits.at_down(bar.low))
        if near and bar.volume * self.config.limit_queue_fill_ratio < cap:
            cap, cap_reason = bar.volume * self.config.limit_queue_fill_ratio, "limit_queue"
        return max(cap - self._volume_used(order.symbol, bar), 0.0), cap_reason

    def _sell_quantity(self, order: Order, target, max_fill: float, cap_reason: str, available_qty) -> Tuple[Any, Optional[str]]:
        """A partial fill (volume cap, T+1) must leave a rest that is itself a valid sell."""
        limit_qty, limited_by = target, None
        if max_fill < limit_qty - 1e-9:
            logger.debug(f"[Broker] 成交量限制: 委托{target}股 > 可成交{max_fill:.0f}股")
            limit_qty, limited_by = max_fill, cap_reason
        if available_qty is not None and available_qty < limit_qty:
            limit_qty, limited_by = available_qty, "t_plus_one"
        if limit_qty >= target - 1e-9:
            return target, limited_by
        held = self._positions[order.symbol].quantity
        return self.config.lot_rule_for(order.symbol).partial_sell(limit_qty, held, target), limited_by or "below_min_lot"

    def _buy_quantity(self, order: Order, wanted, max_fill: float, cap_reason: str, price: float, when) -> Tuple[Any, Optional[str]]:
        rule, limited_by = self.config.lot_rule_for(order.symbol), None
        if wanted > max_fill:
            logger.debug(f"[Broker] 成交量限制: 委托{wanted}股 > 可成交{max_fill:.0f}股")
            max_fill = rule.round_buy(max_fill)
            if max_fill <= 0:
                return 0, cap_reason
            limited_by = cap_reason
        # 计算数量 (如果用 pct_cash 模式, 由 engine 预先计算 quantity)
        qty = min(wanted, max_fill)
        rounded = rule.round_buy(qty)
        if rounded < qty and limited_by is None:
            limited_by = "lot_rounding"
        if rounded <= 0:
            return 0, "below_min_lot"
        cost = self.ledger.amount(price, rounded) + self.ledger.money(self._charge(order.symbol, rounded, price, when, order.order_type))
        if cost <= self.ledger.cash:
            return rounded, limited_by
        # 按可用资金调整数量 (含全部费用)
        affordable = min(rounded, self.affordable_quantity(order.symbol, price, self.ledger.cash, when, order.order_type))
        if affordable <= 0:
            logger.warning(f"[Broker] 资金不足, 买单未成交: cash={self.cash:.0f}")
        return affordable, "insufficient_cash"

    def _listing_key(self, symbol: str) -> str:
        """The listed instrument behind `symbol` (market_rules.listing_key)."""
        return market_rules.listing_key(symbol, self.config.market)

    def _volume_used(self, symbol: str, bar) -> float:
        """Shares already filled on `symbol`'s listing in this bar (the participation budget used)."""
        taken = self._volume_taken.get(self._listing_key(symbol))
        return taken[1] if taken is not None and taken[0] == (_day(bar.date) or "") else 0.0

    def _basis(self, order: Order, bar, bought_at: Optional[float] = None) -> Optional[float]:
        """The price of a fill of `order` on `bar` before slippage; None when the bar did not reach its level.

        ``bought_at``: an exit right after a purchase inside the bar at that price. What the open was does not matter to it, and
        of the high nobody knows whether it came later: a target is reached when the close is there."""
        if order.order_type in ("market", "reinvest"):
            return bar.open
        level, start = self._level(order, bar), bar.open if bought_at is None else bought_at
        if order.order_type in STOP_TYPES:
            # 止损: 盘中触及按止损价, 跳空低开按开盘价; 触发后按市价卖出, 计滑点
            return min(start, level) if bar.low <= level else None
        if order.is_buy:
            return min(level, start) if bar.low <= level else None
        # 止盈和限价卖出: 盘中触及按目标价, 跳空高开按开盘价
        return max(level, start) if (bar.high if bought_at is None else bar.close) >= level else None

    def _fill_price(self, order: Order, bar, basis: float) -> float:
        """What is paid or received: market orders and stops with slippage, and never a price the bar did not trade at, adjusted
        prices (inside the adjusted bar) included. Real prices are on a tick, rounded against the trader. In the other cost models
        it is ``basis``, a price that was traded."""
        if self.config.cost_model != "fixed":
            return basis
        slips = order.order_type in AT_ANY_PRICE
        price = basis * (1 + self.config.slippage_pct * (1 if order.is_buy else -1)) if slips else basis
        terms = self.terms(order.symbol)
        if slips and terms.real:
            price = round_to_tick(price, terms.tick(_day(bar.date), price), order.direction)
        return min(max(price, float(bar.low)), float(bar.high))

    def _execute(self, order: Order, qty, fill_price: float, when, basis: float, phase: str) -> Trade:
        """Book a fill of `qty` at `fill_price`: cash, position, T+1 record, fees."""
        reason = order.order_type if order.order_type in (*EXIT_TYPES, "reinvest") else order.exit_reason or "signal"
        if self.ledger.exact:
            qty = int(qty)
        symbol, day = order.symbol, _day(when) or ""
        if order.is_sell:
            qty = min(qty, self._positions[symbol].quantity)
            trade = self._book_sale(symbol, qty, fill_price, when, order_id=order.order_id, reason=reason, basis=basis, phase=phase,
                                    cost=self._cost(symbol, "sell", qty, fill_price, when, order.order_type))
            self._note_filled(symbol, "sell", day, qty)
            return trade
        fees, cost = self._fees(symbol, "buy", qty, fill_price, when), self._cost(symbol, "buy", qty, fill_price, when, order.order_type)
        self.ledger.buy(symbol, day, qty, fill_price, self._with_cost(fees.total, cost))
        self._note_filled(symbol, "buy", day, qty)
        # 记录T+1: 今天买入, 今天不能卖
        before = self._bought_quantity.get(symbol, 0.0) if self._buy_today.get(symbol) == day else 0.0
        self._buy_today[symbol], self._bought_quantity[symbol] = day, before + qty
        logger.debug(f"[Broker] 成交: {symbol} buy {qty}@{fill_price:.2f}")
        return Trade(trade_id=self.new_id("t"), order_id=order.order_id, symbol=symbol, direction="buy", quantity=qty,
                     price=fill_price, commission=fees.total, timestamp=when, fees=fees.parts(), reason=reason, basis=basis, phase=phase,
                     **self._amounts(cost, qty, fill_price))

    def _note_filled(self, symbol: str, side: str, day: str, qty) -> None:
        """Several fills of one stock and side on a day push the price like one order."""
        if self.config.cost_model == "size":
            key = self._listing_key(symbol), side
            before = self._filled_on.get(key)
            self._filled_on[key] = (day, (before[1] if before is not None and before[0] == day else 0) + qty)

    def _book_sale(self, symbol: str, qty, price: float, when, *, order_id: str, reason: str, basis: float, phase: str, cost: Cost = FREE) -> Trade:
        """A sale in the account: fees, dividend tax, profit. ``cost``: of the model ``size``; the end valuation has none."""
        terms, fees = self.terms(symbol), self._fees(symbol, "sell", qty, price, when)
        pnl, tax = self.ledger.sell(symbol, _day(when) or "", qty, price, self._with_cost(fees.total, cost), taxed=terms.taxed, marked=phase == "end")
        if symbol not in self._positions:
            self._reinvest.pop(symbol, None)
        logger.debug(f"[Broker] 成交: {symbol} sell {qty}@{price:.2f}")
        return Trade(trade_id=self.new_id("t"), order_id=order_id, symbol=symbol, direction="sell", quantity=qty, price=price,
                     commission=fees.total, timestamp=when, pnl=pnl, fees=fees.parts(), reason=reason, basis=basis, phase=phase,
                     dividend_tax=tax, **self._amounts(cost, qty, price))
