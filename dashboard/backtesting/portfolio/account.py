"""The account of a run with several stocks: one purse in home money, and the engine's broker on it.

    Stock      a stock of the list as plain lists, with a place for every day of the account
    Settings   the BrokerConfigs of the markets as one: fees and dividend tax are those of the stock's market
    Purse      the Ledger with home money only
    Broker     the SimulatedBroker whose purchases count in home money

Every amount is worked out in the currency of the stock to the cent, multiplied by the rate of the day and rounded to the cent; for a foreign
stock the exchange cost, a share of that same product, is rounded and taken off as well. So all money belongs to a stock, and what the stocks
earned is what the account earned, to the cent.

What fills, how much of it, at which price and what the order itself costs (broker/trade_costs.py) is decided by the broker of the engine; only
market orders at the open come here."""
from __future__ import annotations

from dataclasses import fields, replace
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Dict, Iterable, List, Mapping, NamedTuple, Optional, Sequence, Tuple

import pandas as pd

from backtesting.broker.fees import FeeBreakdown
from backtesting.broker.ledger import ZERO, BooksDoNotBalance, Ledger, Lot, _decimal
from backtesting.broker.simulated import BrokerConfig, SimulatedBroker, Terms
from backtesting.broker.trade_costs import amounts
from backtesting.contracts import CorporateAction, round_money
from backtesting.data.feed import SessionBar
from backtesting.portfolio.contracts import Holding, PortfolioFill
from backtesting.strategies.base import Order, Position, Trade
from core.texts import msg

CENT = Decimal("0.01")
#: The settings that belong to a market; all others have to be the same for every market of the list.
OF_A_MARKET = ("commission_buy", "commission_sell", "min_commission", "dividend_tax", "dividend_tax_rate", "fee_schedule", "market")
NO_END = 10 ** 9                             # a sale waits until it is done or the next decision takes its place


def cents(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


class Stock:
    """``row[n]``: the bar of the account's day n, -1 without one. ``seen[n]``: sessions of its market up to that day. ``signal``: close x growth
    factor, one per session; in a halt the last one stands."""

    def __init__(self, holding: Holding, days: Sequence[str]) -> None:
        self.ticker, self.name, self.currency, self.place, self.market = holding.ticker, holding.name, holding.currency, holding.place, holding.market
        raw, sessions, account = self.market.raw, self.market.sessions, pd.DatetimeIndex(days)
        self.row = raw.index.get_indexer(account).tolist()
        self.open = (sessions.get_indexer(account) >= 0).tolist()
        self.seen = sessions.searchsorted(account, side="right").tolist()
        traded = sessions.isin(raw.index)
        self.halted = [count > 0 and not traded[count - 1] for count in self.seen]
        self.signal = (raw["close"] * self.market.factors).to_numpy(dtype=float)[raw.index.searchsorted(sessions, side="right") - 1]
        self.signal.flags.writeable = False
        self._bars = list(zip(*(raw[name].tolist() for name in ("open", "high", "low", "close", "volume")), self.market.reference.tolist()))
        self._days = raw.index.strftime("%Y-%m-%d").tolist()
        self.first = self._days[0]
        listed = self.market.listed
        self._listed = self._days.index(listed) if listed in self._days else None
        self.actions = self.market.actions
        self.booked = sum(action.ex_date <= days[0] for action in self.actions)             # events up to the base day are none of this account

    def close(self, n: int) -> Optional[float]:
        return self._bars[self.row[n]][3] if self.row[n] >= 0 else None

    def bar(self, n: int) -> Optional[SessionBar]:
        """As ``DataFeed.session_bar`` makes it with real prices."""
        at = self.row[n]
        if at < 0:
            return None
        *prices, volume, reference = self._bars[at]
        known = reference if reference > 0 else None                                        # NaN on the first bar
        number = None if self._listed is None else at - self._listed + 1
        return SessionBar(self.ticker, self._days[at], *prices, volume, known or 0.0, known, 1.0, number)

    def mark_before(self, day: str) -> Optional[float]:
        """What a share is valued at on the evening of ``day`` when nobody looked before: the last close, lowered by the events since."""
        at = int(self.market.raw.index.searchsorted(pd.Timestamp(day), side="right")) - 1
        if at < 0:
            return None
        mark = self._bars[at][3]
        for action in self.actions:
            if self._days[at] < action.ex_date <= day:
                mark *= action.price_factor(mark)
        return mark


class Settings(BrokerConfig):
    """Rights issues are not taken and a sale waits without an end, whatever the settings of the markets say."""

    def __init__(self, stocks: Sequence[Stock], costs: Mapping[str, BrokerConfig]) -> None:
        own = {place: replace(costs[place]) for place in dict.fromkeys(stock.place for stock in stocks)}
        first, *others = ({item.name: getattr(config, item.name) for item in fields(config) if item.name not in OF_A_MARKET} for config in own.values())
        if any(other != first for other in others):
            raise ValueError("the settings of the markets may differ in fees and dividend tax only")
        super().__init__(**{**first, "rights": "skip", "sell_retry_bars": NO_END, "buy_expiry_bars": 1})
        self.of: Dict[str, BrokerConfig] = {stock.ticker: own[stock.place] for stock in stocks}
        for stock in stocks:
            for config in (self, own[stock.place]):
                config.know(stock.ticker, stock.market.facts)

    def fees_for(self, symbol: str, side: str, quantity, price, when) -> FeeBreakdown:
        return self.of[symbol].fees_for(symbol, side, quantity, price, when)


class Purse(Ledger):
    """The owner sets ``rate`` every morning: home money for one unit of the currency of each foreign stock. ``owed`` stays in the currency
    of the stock until it arrives. Prices are real ones, so all money is Decimal."""

    def __init__(self, capital: float, foreign: Iterable[str], exchange_cost: float) -> None:
        super().__init__(capital, exact=True)
        self.rate: Dict[str, Decimal] = {ticker: ZERO for ticker in foreign}
        self.exchange_cost = _decimal(exchange_cost)
        self.moved: Dict[str, Decimal] = {}                  # what every stock brought into the cash or took from it
        self.lost: Dict[str, Decimal] = {}                   # the exchange cost in it

    def home(self, symbol: str, amount: Decimal) -> Decimal:
        rate = self.rate.get(symbol)
        return cents(amount if rate is None else amount * rate)

    def exchange(self, symbol: str, amount: Decimal) -> Decimal:
        """What it costs to change ``amount`` of the stock's currency; 0 for a stock in home money."""
        rate = self.rate.get(symbol)
        return ZERO if rate is None else cents(amount * rate * self.exchange_cost)

    def price_of(self, symbol: str, amount: Decimal) -> Decimal:
        """The home money that a payment of ``amount`` takes."""
        return self.home(symbol, amount) + self.exchange(symbol, amount)

    def _move(self, symbol: str, money: Decimal, lost: Decimal) -> None:
        self.cash += money
        self.moved[symbol] = self.moved.get(symbol, ZERO) + money
        self.lost[symbol] = self.lost.get(symbol, ZERO) + lost
        if self.cash < 0:
            raise BooksDoNotBalance(msg("账目对不上：现金应为 {expected}，实际是 {cash}，这次结果不能用。", expected=">= 0", cash=f"{self.cash:,.2f}"))

    def buy(self, symbol: str, day: str, quantity: int, price: float, fees) -> Decimal:
        """``fees``: all that is paid beside the price, both costs included. Returns the exchange cost."""
        paid = cents(self.amount(price, quantity) + self.money(fees))
        lost = self.exchange(symbol, paid)
        self._move(symbol, -self.home(symbol, paid) - lost, lost)
        self.lots.setdefault(symbol, []).append(Lot(day, quantity))
        held = self.positions.setdefault(symbol, Position(symbol, 0, price))
        held.quantity += quantity
        return lost

    def sell(self, symbol: str, day: str, quantity: int, price: float, fees, *, taxed: bool = False, marked: bool = False) -> Tuple[Decimal, float]:
        """(the exchange cost, the dividend tax in the currency of the stock)."""
        tax = self._tax(symbol, day, quantity, taxed)
        got = cents(self.amount(price, quantity) - self.money(fees) - self.money(tax))
        lost = self.exchange(symbol, got)
        self._move(symbol, self.home(symbol, got) - lost, lost)
        held = self.positions[symbol]
        held.quantity -= quantity
        if not held.quantity:
            del self.positions[symbol]
            self.lots.pop(symbol, None)
        return lost, tax

    def brings(self, symbol: str, day: str, quantity: int, price: float, fees, *, taxed: bool = False) -> Decimal:
        """What ``sell`` would add to the cash; below 0 when fees and tax are more than the shares are worth. Nothing is booked."""
        lots = self.lots.get(symbol, [])
        self.lots[symbol] = [replace(lot) for lot in lots]                     # (the tax uses the lots up)
        try:
            got = cents(self.amount(price, quantity) - self.money(fees) - self.money(self._tax(symbol, day, quantity, taxed)))
        finally:
            self.lots[symbol] = lots
        return self.home(symbol, got) - self.exchange(symbol, got)

    def book_event(self, symbol: str, day: str, action: CorporateAction, rights: str, withheld: float = 0.0) -> Optional[Dict[str, Any]]:
        """As in the account of one stock. Dividend and fraction are one payment, exchanged and rounded once."""
        waiting = len(self.owed)
        row = super().book_event(symbol, day, action, "skip", withheld)
        if row is None:
            return None
        new = self.owed[waiting:]
        if new:
            self.owed[waiting:] = [(action.due, symbol, sum((amount for _, _, amount in new), ZERO))]
        return {**row, "withheld": round_money(row["dividend"], withheld) if withheld else 0.0}

    def settle(self, day: str) -> Dict[str, Any]:
        """What was owed and is due by ``day`` is exchanged and becomes cash."""
        due = [item for item in self.owed if item[0] <= day]
        for _, symbol, amount in due:
            lost = self.exchange(symbol, amount)
            self._move(symbol, self.home(symbol, amount) - lost, lost)
        if due:
            self.owed = [item for item in self.owed if item[0] > day]
        return {}

    def owed_worth(self, symbol: Optional[str] = None) -> Decimal:
        return sum((self.home(ticker, amount) for _, ticker, amount in self.owed if symbol in (None, ticker)), ZERO)

    def worth(self, symbol: str) -> Decimal:
        held = self.positions.get(symbol)
        return self.home(symbol, self.amount(self.marks[symbol], held.quantity)) if held else ZERO

    def total(self) -> Decimal:
        return self.cash + self.owed_worth() + sum((self.worth(symbol) for symbol in self.positions), ZERO)

    def earned(self, symbol: str) -> Decimal:
        """Price changes, dividends, fees, costs, taxes, changed rates and exchange, up to now."""
        return self.moved.get(symbol, ZERO) + self.worth(symbol) + self.owed_worth(symbol)


class Bill(NamedTuple):
    """What a fill pays beside its price, in the currency of the stock."""
    fees: FeeBreakdown
    spread: Decimal
    impact: Decimal

    @property
    def total(self) -> Decimal:
        return sum(map(_decimal, self.fees.parts().values()), self.spread + self.impact)


class Broker(SimulatedBroker):
    """``fills``: every fill as the record has it."""

    ledger: Purse
    config: Settings

    def __init__(self, stocks: Sequence[Stock], home: str, capital: float, costs: Mapping[str, BrokerConfig], exchange_cost: float) -> None:
        super().__init__(capital, Settings(stocks, costs))
        self.ledger = Purse(capital, [stock.ticker for stock in stocks if stock.currency != home], exchange_cost)
        for stock in stocks:
            self._terms[stock.ticker] = Terms(stock.ticker, self.config.of[stock.ticker], real=True)
            self._price_basis[stock.ticker] = "raw"
            self.know_market(stock.ticker, stock.market)
        self.fills: List[PortfolioFill] = []

    # -- what a trade costs --------------------------------------------- #

    def bill(self, symbol: str, side: str, quantity: int, price: float, day: str) -> Bill:
        """While a session is matched its price limit counts too, as in ``SimulatedBroker._cost``."""
        fees = self.config.fees_for(symbol, side, quantity, price, day)
        return Bill(fees, *amounts(self._cost(symbol, side, quantity, price, day), quantity, price))

    def _pays(self, symbol: str, quantity: int, price: float, cash: Decimal, day: str) -> bool:
        paid = cents(self.ledger.amount(price, quantity) + self.bill(symbol, "buy", quantity, price, day).total)
        return self.ledger.price_of(symbol, paid) <= cash

    def _most_affordable(self, rule, symbol: str, price: float, cash: Decimal, when, order_type: str = "market") -> int:
        if not self._pays(symbol, rule.minimum, price, cash, when):
            return 0
        rate = float(self.ledger.rate.get(symbol, 1))
        fewest, most = 0, max(0, int(float(cash) / (price * rate)) - rule.minimum) // rule.step + 1            # steps above the minimum; ``fewest`` is paid
        while fewest < most:
            middle = (fewest + most + 1) // 2
            if self._pays(symbol, rule.minimum + middle * rule.step, price, cash, when):
                fewest = middle
            else:
                most = middle - 1
        return rule.minimum + fewest * rule.step

    def affordable_at_open(self, bar: SessionBar, cash: Decimal) -> int:
        """The most shares that ``cash`` pays at the open of ``bar``, everything included."""
        self._matching, self._limits_today = {bar.symbol: bar}, {}
        try:
            price = self._at_open(Order("", bar.symbol, "buy", "market", 1, 0.0), bar)
            return self._most_affordable(self.config.lot_rule_for(bar.symbol), bar.symbol, price, cash, bar.date)
        finally:
            self._matching = {}

    def _at_open(self, order: Order, bar: SessionBar) -> float:
        """The price of a fill of a market order at the open, as ``_try_fill`` has it."""
        price, limits = self._fill_price(order, bar, bar.open), self._limits_of(bar.symbol, bar)
        return price if limits is None else limits.within(price, bar, order.is_buy)

    # -- hooks of the engine's broker ------------------------------------ #

    def _sell_quantity(self, order: Order, target, max_fill: float, cap_reason: str, available_qty) -> Tuple[Any, Optional[str]]:
        """A sale of next to nothing whose fees are more than it brings is not made when the cash cannot pay the difference: it waits, as after a day at
        the limit."""
        quantity, limited_by = super()._sell_quantity(order, target, max_fill, cap_reason, available_qty)
        if quantity <= 0:
            return quantity, limited_by
        bar, symbol, shares = self._matching[order.symbol], order.symbol, int(quantity)
        price, day = self._at_open(order, bar), str(bar.date)[:10]
        brought = self.ledger.brings(symbol, day, shares, price, self.bill(symbol, "sell", shares, price, day).total, taxed=self.terms(symbol).taxed)
        return (0, "fees_unpaid") if self.ledger.cash + brought < 0 else (quantity, limited_by)

    def _buy_quantity(self, order: Order, wanted, max_fill: float, cap_reason: str, price: float, when) -> Tuple[int, Optional[str]]:
        rule, limited_by = self.config.lot_rule_for(order.symbol), None
        if wanted > max_fill:
            wanted, limited_by = max_fill, cap_reason
        quantity = rule.round_buy(wanted)
        if quantity <= 0:
            return 0, limited_by or "below_min_lot"
        if self._pays(order.symbol, quantity, price, self.ledger.cash, when):
            return quantity, limited_by
        return min(quantity, self._most_affordable(rule, order.symbol, price, self.ledger.cash, when)), "insufficient_cash"

    def _execute(self, order: Order, qty, fill_price: float, when, basis: float, phase: str) -> Trade:
        symbol, quantity, day = order.symbol, int(qty), str(when)[:10]
        bill, tax = self.bill(symbol, order.direction, quantity, fill_price, day), 0.0
        if bill.fees.assumed and (bill.fees.market, day) not in self._fee_assumed:
            self._fee_assumed.append((bill.fees.market, day))
        if order.is_sell:
            lost, tax = self.ledger.sell(symbol, day, quantity, fill_price, bill.total, taxed=self.terms(symbol).taxed)
        else:
            lost = self.ledger.buy(symbol, day, quantity, fill_price, bill.total)
            self._buy_today[symbol], self._bought_quantity[symbol] = day, quantity              # T+1
        self.fills.append({
            "date": day, "decided": str(order.timestamp), "order": order.order_id, "ticker": symbol, "side": order.direction, "shares": quantity,
            "price": fill_price, "fees": bill.fees.parts(), "spread_cost": float(bill.spread), "impact_cost": float(bill.impact), "dividend_tax": tax,
            "rate": float(self.ledger.rate.get(symbol, 1)), "exchange": float(lost)})
        return Trade(trade_id=self.new_id("t"), order_id=order.order_id, symbol=symbol, direction=order.direction, quantity=quantity, price=fill_price,
                     commission=bill.fees.total, timestamp=when, fees=bill.fees.parts(), basis=basis, phase=phase, dividend_tax=tax)
