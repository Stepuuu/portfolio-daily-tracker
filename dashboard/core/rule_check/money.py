"""按规则对账, the first way: what each half of a row is worth. Orders with one fee and its parts, dividends, dividend tax (design 3.6, 3.7).

Quantities are carried in *units*: shares as they are counted on the last bar, so that a split changes nothing on the way. Money uses the
shares of the day. All of it is ``Decimal``; every part that is printed is rounded to the cent first, so that the printed sums are exact."""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Context, Decimal, localcontext
from typing import Any, Iterable, List, Mapping, Optional, Tuple

from backtesting.broker.fees import compute_fees
from backtesting.broker.ledger import Lot as TaxLot, _day_before
from backtesting.broker.market_rules import A_SHARE, STOCK, instrument_kind, withheld_at_payment
from core import fees
from core.rule_check.model import Side

ZERO, CENT = Decimal(0), Decimal("0.01")
TINY = Decimal("1e-6")               # less of a share than this is what dividing and rounding leave, not something he holds
STEP = Decimal("1e-8")               # the ledger's smallest part of a share or a price
#: What core.fees calls a market: an account's Hong Kong or US rates hold for every exchange there.
_EXCHANGE = {"hk": "HKG", "us": "NASDAQ"}


def exactly():
    """A context for sums of ledger figures: products stay exact, whatever another library did to the thread's own context."""
    return localcontext(Context(prec=50, rounding=ROUND_HALF_UP))


def as_decimal(value: float) -> Decimal:
    """The number as it is written: 9.35 is 9.35 and not its binary neighbour."""
    return Decimal(repr(float(value)))


def cents(value: Decimal) -> Decimal:
    return value.quantize(CENT, ROUND_HALF_UP)


def counted(shares: Decimal) -> Decimal:
    """A number of shares as the ledger would write it: eight decimals at most, 1000 and not 1E+3."""
    whole = shares.quantize(Decimal(1))
    return whole if abs(shares - whole) < STEP else shares.quantize(STEP).normalize()


class FeeBook:
    """What an order costs in one account: the account's own rates, and where they say nothing the engine's dated table.

    ``on`` False: the account has a trade whose fee is not recorded, so no fee is counted on either side."""

    def __init__(self, profile: Optional[Mapping[str, Any]], ticker: str, facts: Any, market_word: str, on: bool = True):
        self.profile, self.ticker, self.facts, self.market_word, self.on = profile or {}, ticker, facts, market_word, on
        self.named = f"{_EXCHANGE[market_word]}:{ticker.partition(':')[2]}" if market_word in _EXCHANGE else ticker
        rates = self.profile.get(A_SHARE) if market_word == A_SHARE else None
        # The commission is the account's also for a kind of security core.fees has no taxes for.
        self.commission = {} if not rates else {
            "commission_rate": rates["commission_rate"], "min_commission": ZERO if rates.get("waive_minimum") else rates["commission_min"]}

    def fee(self, side: str, shares: Decimal, price: Decimal, day: str) -> Decimal:
        shares, price = shares.quantize(STEP), price.quantize(STEP)
        if not self.on or shares <= 0:
            return ZERO
        own = fees.estimate(self.profile, self.named, side, shares, price, day).total if self.profile.get(self.market_word) else None
        if own is not None:
            return own
        return as_decimal(compute_fees(self.ticker, side, shares, price, day, market=self.market_word, facts=self.facts, **self.commission).total)


class Portion:
    """The part of an order that belongs to some of its shares. Two of them can be equal numbers, so they are told apart by identity."""
    __slots__ = ("units", "fee")

    def __init__(self, units: Decimal):
        self.units, self.fee = units, ZERO


class Order:
    """One order with one fee, whatever purchases its shares come from."""

    def __init__(self, at: int, price: Decimal, units: Decimal, fee: Optional[Decimal]):
        self.at, self.price, self.units, self.fee = at, price, units, fee or ZERO
        self.portions: List[Portion] = []

    def portion(self, units: Decimal) -> Portion:
        self.portions.append(Portion(units))
        return self.portions[-1]

    def withdraw(self, portion: Portion) -> None:
        self.portions = [other for other in self.portions if other is not portion]

    def share_out(self) -> None:
        """Splits the fee by shares, each part rounded to the cent; the last takes the rest."""
        left = self.fee
        for portion in self.portions[:-1]:
            portion.fee = min(cents(self.fee * portion.units / self.units), left)
            left -= portion.fee
        if self.portions:
            self.portions[-1].fee = left


class Half:
    """His half of a row or the rule's while it is worked out. Its fees are known when every order has shared its fee out."""

    def __init__(self, at: int, day: Optional[str], units: Decimal, shares: Decimal, price: Decimal, *, bought: str, since: int,
                 dividends: Decimal, tax: Optional[Decimal], order: Optional[Order] = None, trade: Optional[str] = None):
        self.at, self.day, self.units, self.shares, self.price = at, day, units, shares, price
        self.bought, self.since, self.dividends, self.tax = bought, since, dividends, tax
        self.order, self.trade = order, trade            # None: it goes on holding; the ledger's sale
        self.portions = [order.portion(units)] if order is not None else []

    @property
    def fee(self) -> Decimal:
        return sum((portion.fee for portion in self.portions), ZERO)

    def side(self, known: bool, taxed: bool = True) -> Side:
        """``known``: fees are recorded in this account. ``taxed`` False: nobody knows how long the shares were held."""
        return side_of([self], known, taxed)


def side_of(halves: Iterable[Half], known: bool, taxed: bool = True) -> Side:
    """The halves of equal rows as one: their shares, fees, dividends and taxes added up."""
    halves = list(halves)
    first, shares = halves[0], counted(sum((half.shares for half in halves), ZERO))
    gross, fee = cents(shares * first.price), sum((half.fee for half in halves), ZERO)
    dividends, tax = sum((half.dividends for half in halves), ZERO), sum((half.tax or ZERO for half in halves), ZERO) if taxed else ZERO
    return Side(day=first.day, shares=shares, price=first.price, gross=gross, fee=cents(fee) if known else None, dividends=cents(dividends),
                tax=cents(tax) if taxed else None, net=cents(gross - fee + dividends - tax))


class Money:
    """The orders, dividends and taxes of one stock in one account. ``stock``: the bars (``follow.RuleOnStock``)."""

    def __init__(self, stock: Any, book: FeeBook):
        self.stock, self.book, self.orders = stock, book, []
        market = stock.market
        self.taxed = stock.market_word == A_SHARE and instrument_kind(market.ticker, stock.market_word) == STOCK
        #: (ex-date, cash per unit as it arrived, record date, whether its tax goes by the time of holding)
        self.paid = self._dividends_per_unit()

    def _dividends_per_unit(self) -> List[Tuple[str, Decimal, str, bool]]:
        """A dividend is for the shares of the evening before its ex-date. Two events can fall into one halt: the second one then counts
        the shares the first has made. Until 2012 the tax was the same for every holder and was kept back when the dividend was paid."""
        out, days = [], self.stock.days
        evening, shares = -1, ZERO
        for action in self.stock.market.actions:
            if not days[0] < action.ex_date <= days[-1]:
                continue
            at = next(at for at, day in enumerate(days) if day >= action.ex_date) - 1
            if at != evening:
                evening, shares = at, 1 / self.stock.shares_now(at)
            if action.cash:
                kept = as_decimal(withheld_at_payment(self.stock.market.ticker, action.ex_date, self.stock.market_word))
                out.append((action.ex_date, shares * as_decimal(action.cash) * (1 - kept), action.record_date or _day_before(action.ex_date), not kept))
            shares *= 1 + as_decimal(action.share_ratio)
        return out

    def order(self, side: str, at: int, price: Decimal, units: Decimal) -> Order:
        """One of the rule's orders, or the sale that values unsold shares: its fee is an estimate."""
        return self.booked(at, price, units, self.book.fee(side, units / self.stock.shares_now(at), price, self.stock.days[at]))

    def booked(self, at: int, price: Decimal, units: Decimal, fee: Optional[Decimal]) -> Order:
        self.orders.append(Order(at, price, units, fee if self.book.on else ZERO))
        return self.orders[-1]

    def share_out(self) -> None:
        for order in self.orders:
            order.share_out()

    def dividends(self, after: int, until: int, units: Decimal) -> Decimal:
        """On shares held since bar ``after``: ex-dates after its day up to the day of bar ``until``."""
        first, last = self.stock.days[after], self.stock.days[until]
        return cents(sum((units * cash for day, cash, _, _ in self.paid if first < day <= last), ZERO))

    def tax(self, bought: str, until: int, units: Decimal) -> Decimal:
        """On all dividends since the purchase whose tax goes by how long the shares were held; taken when they are sold."""
        sold = self.stock.days[until]
        if not self.taxed:
            return ZERO
        lot = TaxLot(bought, 0, [(cash, record) for day, cash, record, by_time in self.paid if by_time and bought < day <= sold])
        return cents(units * lot.tax_per_share(sold))

    def owes_tax(self, bought: str, until: int) -> bool:
        """A dividend whose tax goes by the time of holding was paid after the day ``bought``."""
        return self.taxed and any(by_time and bought < day <= self.stock.days[until] for day, _, _, by_time in self.paid)

    def sold(self, order: Order, units: Decimal, *, bought: str, since: int, trade: Optional[str] = None, closing: bool = False) -> Half:
        """A half that sold ``units`` in ``order``. ``closing``: it did not, and is worth what a sale at the last close would bring."""
        return Half(order.at, None if closing else self.stock.days[order.at], units, units / self.stock.shares_now(order.at), order.price,
                    bought=bought, since=since, dividends=self.dividends(since, order.at, units), tax=self.tax(bought, order.at, units),
                    order=order, trade=trade)

    def parted(self, half: Half, units: Decimal) -> Tuple[Half, Half]:
        """``half`` as two: ``units`` of it, and the rest. It has one portion of its order and nothing is rounded for good yet, so each part
        is worked out again."""
        half.order.withdraw(half.portions[0])
        first, rest = (self.sold(half.order, own, bought=half.bought, since=half.since, trade=half.trade, closing=half.day is None)
                       for own in (units, half.units - units))
        return first, rest

    def held(self, at: int, price: Decimal, units: Decimal, *, bought: str, since: int) -> Half:
        """A half that goes on holding, at the price for which the other one bought again on bar ``at``."""
        return Half(at, None, units, units / self.stock.shares_now(at), price, bought=bought, since=since,
                    dividends=self.dividends(since, at, units), tax=ZERO)
