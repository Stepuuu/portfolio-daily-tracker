"""The account of a run: cash, shares, dividends that are owed, tax lots, round trips and the value of every day.

The broker decides what fills and at what price; every change of money or shares goes through a method here, and there is no
other way: ``check`` works the final cash and shares out again from the list of fills, events and interest and refuses a run
whose books do not balance.

Two kinds of arithmetic:

    exact (real mode)   money is Decimal: prices as they are written, fees, dividends and taxes in cents. Interest is not rounded.
                        So 0.1 + 0.2 is 0.3, a purchase can use the last cent, and cash never goes below 0
    float               the adjusted and unadjusted modes, whose prices are no real prices anyway (the arithmetic of engine 2.2)

An event of real mode (``book_event``), in this order: the dividend is owed from the ex-date and counted at once; new shares are
whole, the fraction is paid at the reference price; rights are taken as far as the cash reaches; the mark becomes the reference
price (not rounded), so the value of the account does not jump. Tax lots are first in, first out (``Lot``).
"""
from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_FLOOR, Context, Decimal
from typing import Any, Dict, List, Optional, Tuple

from backtesting.contracts import CorporateAction, grow_shares, round_money
from backtesting.strategies.base import Position
from core.texts import msg

_EXACT = Context(prec=40)
ZERO = Decimal(0)


def _decimal(value) -> Decimal:
    """The number as it is written: 0.1 is 0.1."""
    return value if isinstance(value, Decimal) else Decimal(value) if isinstance(value, int) else Decimal(repr(float(value)))


#: Mainland dividend tax by how long the shares were held: up to a month, up to a year, longer. For record dates from 2013 on; what was
#: taken from every dividend before is market_rules.TAX_AT_PAYMENT.
TAX_MONTH, TAX_YEAR = Decimal("0.2"), Decimal("0.1")
#: Longer than a year, for record dates in these days (before and after them: nothing).
TAX_LONG, TAX_LONG_FROM, TAX_LONG_TO = Decimal("0.05"), "2013-01-01", "2015-09-07"


class BooksDoNotBalance(RuntimeError):
    """Cash or shares changed without a fill, an event, interest or a fee."""


def months_after(day: str, months: int) -> str:
    """The same day of the month ``months`` later, or the last day of a shorter month."""
    start = date.fromisoformat(day)
    year, month = divmod(start.year * 12 + start.month - 1 + months, 12)
    return date(year, month + 1, min(start.day, calendar.monthrange(year, month + 1)[1])).isoformat()


def _day_before(day: str) -> str:
    """For a record date nobody stated: it is the session before the ex-date, and no session lies between them."""
    return (date.fromisoformat(day) - timedelta(days=1)).isoformat()


@dataclass
class Lot:
    """Shares that became the holder's on one day, and the dividends per share they were entitled to since."""
    day: str
    shares: int
    dividends: List[Tuple[Decimal, str]] = field(default_factory=list)        # (per share, record date)

    def tax_per_share(self, sold: str) -> Decimal:
        if sold <= months_after(self.day, 1):
            return sum((cash for cash, _ in self.dividends), ZERO) * TAX_MONTH
        if sold <= months_after(self.day, 12):
            return sum((cash for cash, _ in self.dividends), ZERO) * TAX_YEAR
        return sum((cash for cash, record in self.dividends if TAX_LONG_FROM <= record <= TAX_LONG_TO), ZERO) * TAX_LONG


@dataclass
class Trip:
    """From flat to flat in one symbol. pnl = sales - their fees + dividends + fractions - dividend tax - (purchases + fees + rights).
    ``dividends`` before tax; ``tax``: withheld from them (HK, US) or taken with the sales (mainland)."""
    symbol: str
    opened: str
    paid: Any
    got: Any
    dividends: Any
    fractions: Any
    tax: Any
    closed: Optional[str] = None
    marked: bool = False                         # closed by the end valuation, not by a sale

    @property
    def pnl(self):
        return self.got + self.dividends + self.fractions - self.tax - self.paid


class Ledger:
    def __init__(self, capital: float, exact: bool = False):
        self.capital = capital
        self.positions: Dict[str, Position] = {}
        self.marks: Dict[str, float] = {}        # what a share is valued at: the last close, lowered by later events
        self.owed: List[Tuple[str, str, Any]] = []            # (day it becomes cash, symbol, amount)
        self.lots: Dict[str, List[Lot]] = {}
        self.trips: List[Trip] = []              # closed ones
        self._open: Dict[str, Trip] = {}
        self.interest: List[Tuple[str, Any]] = []
        self.flows: List[Tuple[str, str, Any, int]] = []      # (kind, symbol, money, shares) of every change
        self.exact = exact
        self.cash = self.money(capital)

    # ------------------------------------------------------------------ #
    #  Numbers
    # ------------------------------------------------------------------ #

    def money(self, value):
        return _decimal(value) if self.exact else float(value)

    def be_exact(self) -> None:
        """Real prices: from here on the money is Decimal. Only before the first change."""
        if not self.exact:
            if self.flows:
                raise ValueError("a run has either real prices or adjusted ones, not both")
            self.exact, self.cash = True, _decimal(self.cash)

    def amount(self, price: float, quantity):
        return _EXACT.multiply(_decimal(price), _decimal(quantity)) if self.exact else price * quantity

    @property
    def receivable(self) -> float:
        return float(sum((amount for _, _, amount in self.owed), ZERO)) if self.owed else 0.0

    def market_value(self) -> float:
        return sum(position.quantity * self.marks.get(symbol, position.avg_cost) for symbol, position in self.positions.items())

    def total(self) -> float:
        """Cash + what is owed + shares at their marks."""
        if not self.exact:
            return self.cash + self.market_value()
        value = self.cash + sum((amount for _, _, amount in self.owed), ZERO)
        for symbol, position in self.positions.items():
            value += self.amount(self.marks.get(symbol, position.avg_cost), position.quantity)
        return float(value)

    # ------------------------------------------------------------------ #
    #  Fills
    # ------------------------------------------------------------------ #

    def _trip(self, symbol: str, day: str) -> Trip:
        nothing = ZERO if self.exact else 0.0
        return self._open.setdefault(symbol, Trip(symbol, day, nothing, nothing, nothing, nothing, nothing))

    def buy(self, symbol: str, day: str, quantity, price: float, fees: float) -> None:
        cost = self.amount(price, quantity) + self.money(fees)
        self.cash -= cost
        self.flows.append(("buy", symbol, -cost, quantity))
        self._trip(symbol, day).paid += cost
        if self.exact:
            self.lots.setdefault(symbol, []).append(Lot(day, int(quantity)))
        held, cost = self.positions.get(symbol), float(cost)
        if held is None:
            self.positions[symbol] = Position(symbol=symbol, quantity=quantity, avg_cost=cost / quantity, cost_basis=cost)
            return
        total = held.quantity + quantity
        held.avg_cost = (held.quantity * held.avg_cost + cost) / total
        held.quantity = total
        held.cost_basis += cost

    def sell(self, symbol: str, day: str, quantity, price: float, fees: float, *, taxed: bool = False,
             marked: bool = False) -> Tuple[float, float]:
        """(profit of the sale, dividend tax taken with it). ``taxed``: the dividends of the shares sold are taxed by how long
        they were held (mainland stocks)."""
        held = self.positions[symbol]
        tax = self._tax(symbol, day, quantity, taxed)
        got = self.amount(price, quantity) - self.money(fees)
        cost = held.cost_basis if quantity >= held.quantity else held.cost_basis * (quantity / held.quantity)
        pnl = float(got) - tax - cost if self.exact else (price - held.avg_cost) * quantity - fees
        self.cash += got
        if tax:
            self.cash -= self.money(tax)
        self.flows.append(("sell", symbol, got - self.money(tax), -quantity))
        trip = self._trip(symbol, day)
        trip.got += got
        trip.tax += self.money(tax)
        held.quantity -= quantity
        held.cost_basis -= cost
        held.realized_pnl += pnl
        if held.quantity <= 1e-9:
            del self.positions[symbol]
            self.lots.pop(symbol, None)
            trip.closed, trip.marked = day, marked
            self.trips.append(self._open.pop(symbol))
        return pnl, tax

    def _tax(self, symbol: str, day: str, quantity, taxed: bool) -> float:
        """Dividend tax on ``quantity`` shares sold on ``day``, first in, first out; the lots are used up. In cents."""
        lots, left, due = self.lots.get(symbol, []), int(quantity), ZERO
        while left and lots:
            lot = lots[0]
            used = min(left, lot.shares)
            if taxed:
                due += used * lot.tax_per_share(day)
            lot.shares, left = lot.shares - used, left - used
            if not lot.shares:
                lots.pop(0)
        return round_money(due) if due else 0.0

    # ------------------------------------------------------------------ #
    #  Interest, events, dividends that arrive
    # ------------------------------------------------------------------ #

    def accrue(self, day: str, rate: float, days: int) -> None:
        """Interest on the cash for ``days`` calendar days at the yearly ``rate``. Not rounded."""
        if not rate or not days or not self.cash:
            return
        earned = _EXACT.divide(self.cash * _decimal(rate) * days, Decimal(365)) if self.exact else self.cash * rate * days / 365
        self.cash += earned
        self.interest.append((day, earned))

    def book_event(self, symbol: str, day: str, action: CorporateAction, rights: str, withheld: float = 0.0) -> Optional[Dict[str, Any]]:
        """Book one event for the shares held; the EventRow. None before the symbol's first close (there is no price to
        restate). ``withheld``: the share of a dividend that is kept back as tax and never arrives; it is not taxed again at the sale."""
        close = self.marks.get(symbol)
        if close is None:
            return None
        position = self.positions.get(symbol)
        held = int(position.quantity) if position else 0
        factor = action.price_factor(close)
        reference = close * factor
        dividend = round_money(held, action.cash)
        whole, part = grow_shares(held, action.share_ratio)
        fraction = round_money(part, reference) if part else 0.0
        offered = grow_shares(held, action.rights_ratio)[0] - held if action.rights_ratio else 0
        taken = self._rights_taken(offered, action.rights_price) if rights == "subscribe" else 0
        paid = self.amount(action.rights_price, taken) if taken else ZERO
        tax = _decimal(round_money(dividend, withheld)) if withheld and dividend else ZERO
        for amount in (_decimal(dividend) - tax, _decimal(fraction)):
            if amount:
                self.owed.append((action.due, symbol, amount))
        if held:
            trip = self._trip(symbol, day)
            trip.dividends += _decimal(dividend)
            trip.fractions += _decimal(fraction)
            trip.tax += tax
            trip.paid += paid
            self.cash -= paid
            self.flows.append(("event", symbol, _decimal(dividend) - tax + _decimal(fraction) - paid, whole + taken - held))
            self._grow_lots(symbol, action, held, whole, taken, taxed=bool(withheld))
            position.quantity = whole + taken
            position.avg_cost *= factor
            position.cost_basis += float(paid)
            if not position.quantity:                        # one share into a reverse split: only its value in cash is left
                del self.positions[symbol]
                self.lots.pop(symbol, None)
                trip.closed = day
                self.trips.append(self._open.pop(symbol))
        self.marks[symbol] = reference
        return {"date": day, "ex_date": action.ex_date, "symbol": symbol, "price_factor": factor, "shares_before": held,
                "shares_after": whole + taken, "dividend": dividend, "fraction_cash": fraction, "due": action.due,
                "rights_offered": offered, "rights_taken": taken, "rights_paid": float(paid),
                "value_lost": round_money(offered - taken, reference - action.rights_price) if offered > taken else 0.0,
                "kinds": list(action.kinds), "cash_per_share": action.cash, "share_ratio": action.share_ratio, "note": action.note}

    def _rights_taken(self, offered: int, price: float) -> int:
        if not offered:
            return 0
        affordable = _EXACT.divide(max(self.cash, ZERO), _decimal(price)).to_integral_value(rounding=ROUND_FLOOR)
        return min(offered, int(affordable))

    def _grow_lots(self, symbol: str, action: CorporateAction, held: int, whole: int, taken: int, taxed: bool) -> None:
        """Every lot is entitled to the dividend; bonus and rights shares are lots of the ex-date. A reverse split shrinks every
        lot, and what it was paid counts on the shares that are left. ``taxed``: the tax on this dividend is paid."""
        lots = self.lots.setdefault(symbol, [])
        if action.cash and not taxed:
            entitled = (_decimal(action.cash), action.record_date or _day_before(action.ex_date))
            for lot in lots:
                lot.dividends.append(entitled)
        if whole < held:
            seen = kept = 0
            for lot in lots:
                seen += lot.shares
                shares = whole * seen // held - kept
                if shares:
                    ratio = _EXACT.divide(Decimal(lot.shares), Decimal(shares))
                    lot.dividends = [(_EXACT.multiply(cash, ratio), record) for cash, record in lot.dividends]
                lot.shares, kept = shares, kept + shares
            self.lots[symbol] = lots = [lot for lot in lots if lot.shares]
        for shares in (whole - held, taken):
            if shares > 0:
                lots.append(Lot(action.ex_date, shares))

    def settle(self, day: str) -> Dict[str, Any]:
        """What was owed and is due by ``day`` becomes cash: {symbol: amount}."""
        if not self.owed:
            return {}
        arrived: Dict[str, Any] = {}
        for due, symbol, amount in self.owed:
            if due <= day:
                self.cash += amount
                arrived[symbol] = arrived.get(symbol, ZERO) + amount
        if arrived:
            self.owed = [item for item in self.owed if item[0] > day]
        return arrived

    # ------------------------------------------------------------------ #
    #  The books at the end
    # ------------------------------------------------------------------ #

    def profit(self) -> float:
        """Of all round trips; an open one is valued at its mark."""
        profit = sum((float(trip.pnl) for trip in self.trips), 0.0)
        for symbol, trip in self._open.items():
            held = self.positions.get(symbol)
            profit += float(trip.pnl) + (held.quantity * self.marks.get(symbol, held.avg_cost) if held else 0.0)
        return profit

    def check(self) -> None:
        """BooksDoNotBalance unless capital + fills + events + interest give the cash and the shares there are, no cash or
        share count is below 0, and capital + profit of all round trips + interest is the total."""
        allowed = max(0.02, 1e-9 * abs(self.total()))
        cash = float(self.money(self.capital) + sum((money for _, _, money, _ in self.flows), ZERO if self.exact else 0.0)
                     + sum((earned for _, earned in self.interest), ZERO if self.exact else 0.0)) - self.receivable
        shares: Dict[str, float] = {}
        for _, symbol, _, change in self.flows:
            shares[symbol] = shares.get(symbol, 0) + change
        wrong = [symbol for symbol in {*shares, *self.positions}
                 if abs(shares.get(symbol, 0) - (self.positions[symbol].quantity if symbol in self.positions else 0)) > 1e-6]
        total = self.capital + self.profit() + float(sum((earned for _, earned in self.interest), ZERO if self.exact else 0.0))
        if wrong:
            raise BooksDoNotBalance(msg("账目对不上：{symbols} 的持股和成交、送转记录不一致，这次结果不能用。",
                                        symbols=msg("、").join(sorted(wrong))))
        if abs(cash - float(self.cash)) > allowed or abs(total - self.total()) > allowed or float(self.cash) < -allowed \
                or any(position.quantity < 0 for position in self.positions.values()):
            raise BooksDoNotBalance(msg("账目对不上：现金应为 {expected}，实际是 {cash}，这次结果不能用。",
                                        expected=f"{cash:,.2f}", cash=f"{float(self.cash):,.2f}"))
