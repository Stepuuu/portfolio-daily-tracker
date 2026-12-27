"""按规则对账, the first way: the path of the rule beside the trades that are booked, one account and one stock (design 3.2 to 3.8).

``walk`` goes over the sessions once. In each one the rule buys at the open, the rule sells, he sells, he buys, and he sells what he bought
on that day. A stretch in which one of the two holds shares of a purchase and the other does not becomes a row, with its money on both
sides. ``Walk.said`` is what it calls every booked trade: ``proof.py`` finds these words and the sum of
the rows again from the booked trades alone."""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from decimal import Decimal
from typing import Dict, Iterable, List, Mapping, Optional, Sequence, Tuple, Union

from core.rule_check.follow import NoPurchase, RuleOnStock
from core.rule_check.model import Again, Asked, Buy, BuyRow, NotBought, Part, Problem, RuleBuy, Sale, SaleRow
from core.rule_check.money import TINY, ZERO, FeeBook, Half, Money, Order, Portion, as_decimal, cents, counted, exactly, side_of

#: What ``before`` gives: a code, the day of the rule it is about, how many sessions before the next one that was, places of conditions.
Told = Tuple[str, Optional[str], Optional[int], Tuple[int, ...]]
#: How sales in time went on: (units, his net less that of holding on without tax on either side, number of parts).
Went = Tuple[Decimal, Decimal, int]
NEVER = 10 ** 9
HOLD_ON = 20                         # sessions after which a sale in time is held against the close
ONE = Decimal(1)
#: What ``Walk.said`` has beside the booked trades: what becomes of the shares he still holds, and the signals he did not follow.
HELD, NOT_BOUGHT, ASIDE = "still held", "not bought", "set aside"
#: What a stop, a target, a trailing line and a holding limit count from, by the names of the reason "opening_levels".
FROM_THE_PURCHASE = (("stop_pct", "stop"), ("target_pct", "target"), ("trailing_pct", "trailing"), ("max_hold_days", "max_hold"))


@dataclass(eq=False)
class Lot:
    """Shares of one purchase that have had the same fate so far. Compared by identity: two of them can be equal numbers."""
    buy: Buy
    units: Decimal
    order: int                               # its place among the purchases of the account
    since: int                               # the bar from which both hold them: dividends of the next row count from there
    his_day: str                             # his own last purchase of them, and the rule's: for the dividend tax
    rule_day: str
    rule_price: Optional[Decimal] = None     # what the rule paid when it bought them itself; None: it has them since his purchase
    asked: Optional[Asked] = None            # the sale the rule asks for
    decided: int = NEVER                     # its bars
    due: int = NEVER
    he: bool = True                          # who holds them now
    rule: bool = True
    counted: bool = True                     # False: the rule had not asked for the purchase and has not bought them since
    judged: bool = True                      # False: a beginning outside both worlds
    sold: Optional[Half] = None              # his half while he is out, and what his sale was
    status: str = ""
    out: Optional[Half] = None               # the rule's half while it is out
    in_time: bool = False                    # the stretch has ended, and he sells them (or may still sell them) in time all the same

    @property
    def beginning(self) -> bool:
        return self.buy.price is None


@dataclass(eq=False)
class _HeldOn:
    """The shares of a sale in time, had he held them on until bar ``at``."""
    at: int
    half: Half
    fee: Decimal = ZERO                      # of his buying again, which he would not have paid

    def net(self, known: bool, taxed: bool = True) -> Decimal:
        return self.half.side(known, taxed).net + (self.fee if known else ZERO)


@dataclass(eq=False)
class _Row:
    lot: Lot                                 # as it was when the row ended
    status: str
    rule: Optional[Half] = None
    actual: Optional[Half] = None
    end: Optional[int] = None                # the bar of his sale or of the rule's purchase; None: still open at the last close
    again: Optional[Tuple[str, Optional[str], int, Decimal, Portion]] = None      # by, his purchase, bar, price, its fee
    level: bool = False                      # both hold, and the rule has only decided
    held: Optional[_HeldOn] = None           # sold in time, under a standing rule; None: its end is not known yet


@dataclass(eq=False)
class _Alone:
    """Shares the rule bought while he had none. How many is not known."""
    signal: int
    at: int
    price: Decimal
    asked: Optional[Asked]
    decided: int
    due: int


@dataclass(eq=False)
class _Part:
    """What became of shares of a purchase that the rule had not asked for."""
    kind: str
    actual: Half
    fee: Optional[Portion] = None            # of the rule's purchase
    asked: Optional[Asked] = None            # the sale the rule had asked for
    in_time: bool = False
    held: Optional[_HeldOn] = None


@dataclass(eq=False)
class _Bought:
    """A purchase that departs from the rule."""
    buy: Buy
    at: int
    why: str
    units: Decimal
    fee: Portion
    alone: Optional[_Alone] = None           # late: what the rule had bought
    rule_fee: Optional[Portion] = None
    parts: List[_Part] = field(default_factory=list)


@dataclass(frozen=True)
class Walk:
    """What became of one account's trades."""
    rows: Tuple[SaleRow, ...]
    bought: Tuple[BuyRow, ...]
    not_bought: Tuple[NotBought, ...]
    verdicts: Mapping[str, str]
    holding: Tuple[str, ...]
    refused: Optional[Tuple[Buy, Problem]]   # the beginning, when it is outside both worlds
    left_out: Mapping[str, Decimal]          # {sale: shares of its day that went to it}
    said: Mapping[str, Mapping[str, Decimal]]      # {booked trade: {what it is called, and which purchase it sells or refills: units}}
    halves: Tuple[Half, ...]                 # every half before equal rows were joined
    closing: Tuple[Order, ...]               # the sales that value unsold shares
    held_by_rule: Tuple[bool, ...]           # at the close of every bar
    went_on: Mapping[Tuple[str, str], Went]  # how the sales in time went on, when that was asked for


def walk(stock: RuleOnStock, buys: Sequence[Buy], sales: Sequence[Sale], within: int, book: FeeBook, after: Sequence[Sale] = (),
         again: Optional[Sequence[Buy]] = None) -> Walk:
    """The rule's path beside these trades. All of them have a bar, and never more is sold than held (``papers.fitted``). ``after``: what he
    sells after the end of a stretch. ``again``: what he buys after it, which says how his sales in time went on; None: that is not worked out."""
    with exactly():
        return _Walker(stock, buys, sales, within, book, after, again).run()


def before(stock: RuleOnStock, buys: Sequence[Buy], sales: Sequence[Sale], within: int, shares: Decimal) -> Optional[Told]:
    """What the rule says after the last close to a purchase of ``shares`` in the next session: (code, day, sessions, places of the
    conditions), or None when it asks for it. The trades are those of ``walk``, there may be none."""
    with exactly():
        return _Walker(stock, buys, sales, within, FeeBook(None, stock.market.ticker, stock.market.facts, "", False)).before(shares)


class _Walker:
    def __init__(self, stock: RuleOnStock, buys: Sequence[Buy], sales: Sequence[Sale], within: int, book: FeeBook, after: Sequence[Sale] = (),
                 again: Optional[Sequence[Buy]] = None):
        self.stock, self.within, self.known, self.last, self.book = stock, within, book.on, stock.last, book
        self.money, self.account = Money(stock, book), buys[0].account if buys else ""
        self.buys, self.sales = {}, {}
        for trades, by_bar in ((buys, self.buys), (sales, self.sales)):
            for trade in trades:
                by_bar.setdefault(stock.place[trade.day], []).append(trade)
        self.number = {sale.id: number for number, sale in enumerate(sales)}
        self.onward = stock.onward()
        self.after = self._after_the_end(after)
        self.settles, self.others = again is not None, []      # (bar, purchase, its units that brought back nothing the rule held)
        self.again = [(self.onward.place[buy.day], buy) for buy in sorted(again or (), key=lambda buy: buy.day) if buy.day in self.onward.place]
        self.first = min(self.buys, default=self.last + 1)
        self.lots: List[Lot] = []
        self.alone: Optional[_Alone] = None
        self.last_sale = -NEVER              # of the rule
        self.unsure = -1                     # before this bar the rule may still hold a beginning that is not judged
        begins = any(buy.price is None for buy in buys)
        self.empty = [not begins] * self.first + [False] * (self.last + 1 - self.first)      # the rule holds nothing at that close
        self.rested = [True] * (self.last + 1)                                             # ... and its cool-down is over
        self.rows: List[_Row] = []
        self.bought: Dict[str, _Bought] = {}
        self.signals: List[_Alone] = []
        self.verdicts: Dict[str, str] = {}
        self.said: Dict[str, Dict[str, Decimal]] = {}
        self.refused: Optional[Tuple[Buy, Problem]] = None
        self.left_out: Dict[str, Decimal] = {}
        self.purchases = 0

    def run(self) -> Walk:
        self._go()
        self._end_the_stretch()
        self._value()
        if self.settles:
            self._hold_on()
        self.money.share_out()
        return self._result()

    def _go(self) -> None:
        for at in range(self.first, self.last + 1):
            if at and self.stock.judges_at(at - 1) and self._free(at - 1):
                self._rule_buys(at)
            self._rule_sells(at)
            waiting = self._he_sells(at)
            self._look(at)
            self._he_buys(at)
            for sale, order, units in waiting:
                if self._sell(at, sale, order, units) > TINY:
                    raise ValueError("more shares are sold than there are")
            self._look(at)
            self.lots = [lot for lot in self.lots if lot.he or lot.rule]

    def before(self, shares: Decimal) -> Optional[Told]:
        """The next session opens before he can buy in it: what the rule has decided to sell is gone by then."""
        self._go()
        coming, days = self.last + 1, self.stock.days
        requests = [lot.decided for lot in self.lots if lot.he and lot.judged and lot.asked is not None]
        for lot in self.lots:
            if lot.rule and lot.judged and lot.asked is not None:
                lot.rule, self.last_sale = False, coming
        if self.alone is not None and self.alone.asked is not None:
            self.alone, self.last_sale = None, coming
        self.empty.append(True)
        self.rested.append(True)
        self._look(coming)
        back = sum((lot.units for lot in self.lots if lot.rule and lot.judged and not lot.he), ZERO)
        if shares * self.stock.shares_now(self.last) - back <= TINY:
            return None                      # it only brings back what he sold and the rule still holds
        if requests:
            return "asks_sale", days[min(requests)], None, ()
        if self.alone is not None:
            return "late", days[self.alone.at], coming - self.alone.at, ()
        if not self.stock.judges_at(coming):
            return ("exit_true", days[self.last], None, self.stock.why(self.last, "exits")) if self.stock.exit[self.last] else None
        verdict, why = self._verdict(coming)
        return self._told_now(why, coming) if verdict == "not_asked" else None

    def _told_now(self, why: str, coming: int) -> Told:
        """``cooldown``: the day the rule sold, None for the next open."""
        bar = None if why == "adding" else self.last_sale if why == "cooldown" else self._last_signal(coming)
        return why, None if bar in (None, coming) else self.stock.days[bar], None if bar is None else coming - bar, ()

    # -- when may the rule buy? ------------------------------------------------------------------------------

    def _look(self, at: int) -> None:
        """What the rule holds at this moment of bar ``at``: before his purchases, and again at the close."""
        self.empty[at] = self.alone is None and not any(lot.rule and lot.judged for lot in self.lots)
        last = max(self.last_sale, self.unsure if 0 <= self.unsure <= at else -NEVER)
        self.rested[at] = at - last >= self.stock.rests_at(at)

    def _free(self, at: int) -> bool:
        """At the close of bar ``at`` nothing kept the rule from buying."""
        return bool(at >= self.unsure and self.stock.entry[at] and self.empty[at] and self.rested[at])

    # -- 1. the rule buys at the open --------------------------------------------------------------------------

    def _rule_buys(self, at: int) -> None:
        """The same shares he holds, but for a request that is still open; or, when he has none and buys none in time, a purchase of its own.
        When nobody can buy at this open the next free close is tried."""
        asked = self.stock.follow(at, self.stock.opens[at], at_open=True)
        if isinstance(asked, NoPurchase):
            return
        his = [lot for lot in self.lots if lot.he]
        if his:
            open_to_it = [lot for lot in his if lot.judged and not self._stays_asked(lot, at - 1)]
            again = self._not_sold_in_time(sorted(open_to_it, key=lambda lot: (lot.due, lot.order, lot.decided)), at)
            if again:
                self._buy_again(at, again)
        elif at - 1 + self.within <= self.last and not any(self._purchase_on(bar) for bar in range(at - 1, at + self.within)):
            self.alone = _Alone(at - 1, at, self.stock.pays(at), asked, *self._bars_of(asked))
            self.signals.append(self.alone)

    def _stays_asked(self, lot: Lot, at: int) -> bool:
        """An earlier version of a standing rule decided to sell ``lot``. A later one does not take that back before its own entry condition
        has been false at one close since it began: a rule that is in at once would wipe the request out (loop design, E5)."""
        if lot.decided > at or self.stock.step[lot.decided] == self.stock.step[at]:
            return False
        return bool(self.stock.entry[self.stock.starts[self.stock.step[at]]:at + 1].all())

    def _purchase_on(self, at: int) -> bool:
        return any(buy.price is not None for buy in self.buys.get(at, ()))

    def _not_sold_in_time(self, lots: Sequence[Lot], at: int) -> List[Lot]:
        """Without the shares whose sale the rule asked for before and that he sells while that is still on time: he did what it asked. That
        holds for a purchase it had not asked for as well."""
        coming = {bar: sum((sale.quantity * self.stock.shares_now(bar) for sale in sales), ZERO) for bar, sales in self.sales.items() if bar >= at}
        out = []
        for lot in lots:
            stays = _sold_by(lot.due + self.within - 1, coming, lot.units) if lot.decided < at else ZERO
            if lot.units - stays > TINY:
                out.append(self._split(lot, stays) if stays > TINY else lot)
        return out

    def _buy_again(self, at: int, lots: Sequence[Lot]) -> None:
        price, units = self.stock.pays(at), sum((lot.units for lot in lots), ZERO)
        order = self.money.order("buy", at, price, units)
        for lot in lots:
            his, fee = self.money.held(at, price, lot.units, bought=lot.his_day, since=lot.since), order.portion(lot.units)
            if lot.counted:
                lot.out.portions.append(fee)
                self._end_row(lot, "brief" if at <= lot.due + self.within - 1 else "missed", lot.out, his, at, ("rule", None, at, price, fee))
            else:
                self.bought[lot.buy.id].parts.append(_Part("rule", his, fee, lot.asked if lot.decided < at else None))
            lot.counted, lot.rule, lot.out, lot.rule_day, lot.rule_price, lot.since = True, True, None, self.stock.days[at], price, at
            self._ask(lot, self.stock.follow(at, price, at_open=True))

    # -- 2. the rule sells ---------------------------------------------------------------------------------------

    def _rule_sells(self, at: int) -> None:
        """Each purchase by its own exit; what goes at one price is one order."""
        going = [lot for lot in self.lots if lot.rule and lot.judged and lot.due == at]
        for price in sorted({lot.asked.price for lot in going}):
            lots = [lot for lot in going if lot.asked.price == price]
            order = self.money.order("sell", at, price, sum((lot.units for lot in lots), ZERO))
            for lot in lots:
                lot.out, lot.rule = self.money.sold(order, lot.units, bought=lot.rule_day, since=lot.since), False
                if not lot.he:
                    self._end_row(lot, lot.status, lot.out, lot.sold, lot.sold.at)
        if self.alone is not None and self.alone.due == at:
            self.alone, self.last_sale = None, at
        if going:
            self.last_sale = at

    # -- 3. and 5. he sells --------------------------------------------------------------------------------------

    def _he_sells(self, at: int) -> List[Tuple[Sale, Order, Decimal]]:
        """The sales of the day out of what he held before it; what they do not find there waits for the purchases of the day."""
        waiting = []
        for sale in self.sales.get(at, ()):
            units = sale.quantity * self.stock.shares_now(at)
            order = self.money.booked(at, sale.price, units, sale.fee)
            left = self._sell(at, sale, order, units)
            if left > TINY:
                waiting.append((sale, order, left))
        return waiting

    def _sell(self, at: int, sale: Sale, order: Order, units: Decimal) -> Decimal:
        while units > TINY:
            his = [lot for lot in self.lots if lot.he]
            if not his:
                break
            lot = min(his, key=lambda lot: self._rank(lot, at))
            if lot.units - units > TINY:
                self._split(lot, units)
            units -= lot.units
            lot.he = False
            self._sold(at, sale, order, lot)
        return units

    def _rank(self, lot: Lot, at: int) -> Tuple[int, int, int, int]:
        """Whose turn it is (design 3.2): what the rule is asking to sell, what it asked for earlier, what it never asked for, the rest. Of two
        parts of one purchase that are due on one day, that which was asked for first: the other one the rule bought back in between."""
        in_time = lot.due + self.within - 1
        if lot.judged and at > in_time:
            return 1, lot.due, lot.order, lot.decided
        if lot.judged and at >= lot.decided:
            return 0, lot.due, lot.order, lot.decided
        if lot.judged and not lot.counted:
            return 2, 0, lot.order, 0
        return 3, 0 if lot.beginning else 1, lot.order, 0

    def _sold(self, at: int, sale: Sale, order: Order, lot: Lot) -> None:
        if not lot.judged:                   # outside both worlds; it takes its share of the fee along
            order.portion(lot.units)
            self.left_out[sale.id] = self.left_out.get(sale.id, ZERO) + lot.units / self.stock.shares_now(at)
            self._say(sale.id, ASIDE, lot.units)
            return
        half = self.money.sold(order, lot.units, bought=lot.his_day, since=lot.since, trade=sale.id)
        status = self._in_time(lot, at)
        self._say(sale.id, f"{status if lot.counted else 'not asked for, ' + status}, {_told(lot)}", lot.units)
        if not lot.counted:
            self.bought[lot.buy.id].parts.append(_Part("sold", half, None, lot.asked, status == "on_time"))
        elif lot.rule:
            lot.sold, lot.status = half, status
        else:
            self._end_row(lot, status, lot.out, half, at)

    def _in_time(self, lot: Lot, at: int) -> str:
        """What a sale on bar ``at`` is for the rule (design 3.5)."""
        return "late" if at > lot.due + self.within - 1 else "on_time" if at >= lot.decided else "early"

    # -- 4. he buys --------------------------------------------------------------------------------------------------

    def _he_buys(self, at: int) -> None:
        for buy in self.buys.get(at, ()):
            self.purchases += 1
            units = buy.quantity * self.stock.shares_now(at)
            if buy.price is None:
                self._begin(at, buy, units)
                continue
            order = self.money.booked(at, buy.price, units, buy.fee)
            units = self._refill(at, buy, order, units)
            if units <= TINY:
                self.verdicts[buy.id] = "back"
                continue
            self.others.append((at, buy, units))
            if self.alone is not None:
                self._bought_late(at, buy, order, units)
            else:
                self._bought_new(at, buy, order, units)

    def _begin(self, at: int, buy: Buy, units: Decimal) -> None:
        """Shares that were there when the records begin. They are judged when only conditions sell and none is true on that day. What a
        standing rule took over is always judged: everything counts from the close of that day, but for the tax."""
        lot = Lot(buy, units, self.purchases, at, buy.bought or buy.day, buy.bought or buy.day)
        rule = self.stock.rules[self.stock.step[at]]
        levels = [name for key, name in FROM_THE_PURCHASE if rule[key]]
        if buy.taken or not levels and not self.stock.exit[at]:
            self._ask(lot, self.stock.follow(at, self.stock.closes[at]))
            self.empty[at] = False
        else:
            lot.judged = lot.rule = False
            self.refused = (buy, Problem("opening_levels", {"levels": ",".join(levels)}) if levels else Problem("opening_true", {"day": buy.day}))
            asked = self.stock.follow(at, self.stock.closes[at], levels=False)
            self.unsure = at + 1 if self.stock.exit[at] else min(self._bars_of(asked)[1], self.last + 1)
        self.lots.append(lot)

    def _refill(self, at: int, buy: Buy, order: Order, units: Decimal) -> Decimal:
        """A purchase first replaces shares he sold and the rule still holds, the oldest sale first; what is left of it is returned."""
        for lot in sorted((lot for lot in self.lots if lot.rule and lot.judged and not lot.he),
                          key=lambda lot: (lot.sold.at, self.number[lot.sold.trade], lot.order)):
            if units <= TINY:
                break
            if lot.units - units > TINY:
                self._split(lot, units)
            units -= lot.units
            his, fee = lot.sold, order.portion(lot.units)
            his.portions.append(fee)
            rule = self.money.held(at, buy.price, lot.units, bought=lot.rule_day, since=lot.since)
            self._end_row(lot, lot.status, rule, his, his.at, ("own", buy.id, at, buy.price, fee))
            lot.he, lot.sold, lot.his_day, lot.since = True, None, buy.day, at
            self._say(buy.id, f"back, {lot.buy.id}, {his.trade}", lot.units)
        return units

    def _bought_late(self, at: int, buy: Buy, order: Order, units: Decimal) -> None:
        """The rule had bought before him: its purchase becomes one of as many shares, and is no longer one he did not make."""
        alone, self.alone = self.alone, None
        self.signals.remove(alone)
        self.verdicts[buy.id] = "late"
        self._say(buy.id, "late", units)
        fee = self.money.order("buy", alone.at, alone.price, units).portion(units)
        self.bought[buy.id] = _Bought(buy, at, "late", units, order.portion(units), alone, fee)
        self.lots.append(Lot(buy, units, self.purchases, at, buy.day, self.stock.days[alone.at], alone.price, alone.asked, alone.decided, alone.due))

    def _bought_new(self, at: int, buy: Buy, order: Order, units: Decimal) -> None:
        verdict, why = self._verdict(at)
        self.verdicts[buy.id] = verdict
        asked = verdict != "not_asked"
        self._say(buy.id, verdict, units)
        fee = order.portion(units)
        if not asked:
            self.bought[buy.id] = _Bought(buy, at, why, units, fee)
        lot = Lot(buy, units, self.purchases, at, buy.day, buy.day, rule=asked, counted=asked)
        self._ask(lot, self.stock.follow(at, buy.price))
        self.lots.append(lot)

    def _verdict(self, at: int) -> Tuple[str, str]:
        """(what the purchase was for the rule, why it had not asked for it). The reason is what the rule was doing on his day."""
        if not self.stock.judges_at(at):
            return "none", ""
        signals = self._signals(at)
        if any(self._free(bar) for bar in signals):
            return "asked", ""
        if any(bar < self.unsure for bar in signals):
            return "unknown", ""
        if not signals:
            return "not_asked", "no_signal"
        if not self.empty[at]:
            return "not_asked", "adding"
        return "not_asked", "cooldown" if not self.rested[at] or self.empty[signals[-1]] else "sold_since"

    def _signals(self, at: int) -> List[int]:
        """The closes in time for a purchase on bar ``at`` at which the entry condition was true."""
        return [bar for bar in range(max(at - self.within, 0), min(at, self.last) + 1) if self.stock.entry[bar]]

    def _last_signal(self, at: int) -> Optional[int]:
        """The last close before bar ``at`` at which an entry condition was true."""
        return next((bar for bar in range(at - 1, -1, -1) if self.stock.entry[bar]), None)

    # -- lots and rows ----------------------------------------------------------------------------------------------

    def _bars_of(self, asked: Optional[Asked]) -> Tuple[int, int]:
        """(bar of the decision, bar of the sale)."""
        if asked is None:
            return NEVER, NEVER
        return self.stock.place[asked.decided], NEVER if asked.day is None else self.stock.place[asked.day]

    def _ask(self, lot: Lot, asked: Optional[Asked]) -> None:
        lot.asked, (lot.decided, lot.due) = asked, self._bars_of(asked)

    def _split(self, lot: Lot, units: Decimal) -> Lot:
        """``lot`` keeps ``units``; the rest goes on as a lot of its own, which is returned."""
        rest = replace(lot, units=lot.units - units)
        lot.units = units
        for name in ("sold", "out"):
            self._part_half(name, lot, rest, units)
        self.lots.insert(self.lots.index(lot) + 1, rest)
        return rest

    def _part_half(self, name: str, one: object, rest: object, units: Decimal) -> None:
        if getattr(one, name, None) is not None:
            for owner, half in zip((one, rest), self.money.parted(getattr(one, name), units)):
                setattr(owner, name, half)

    def _end_row(self, lot: Lot, status: str, rule: Optional[Half], actual: Optional[Half], end: Optional[int] = None, again=None, level=False) -> None:
        self.rows.append(_Row(replace(lot), status, rule, actual, end, again, level))

    def _say(self, trade: str, word: str, units: Decimal) -> None:
        words = self.said.setdefault(trade, {})
        words[word] = words.get(word, ZERO) + units

    # -- the last close -----------------------------------------------------------------------------------------------

    def _after_the_end(self, sales: Sequence[Sale]) -> Dict[int, Decimal]:
        """{bar after the end of the stretch: units he sells on it}."""
        out: Dict[int, Decimal] = {}
        for sale in sales:
            at = self.onward.place.get(sale.day, -1)
            if at > self.last:
                out[at] = out.get(at, ZERO) + sale.quantity * self.onward.shares_now(at)
        return out

    def _end_the_stretch(self) -> None:
        """What the rule asked for in the last sessions before a stretch ends would be ``due`` for ever. It is missed instead, but for the
        shares he sells while that sale is in time, although the rule has ended, and unless that time still runs (loop design, 3.3b)."""
        known = len(self.onward.days) - 1
        if known == self.last:
            return
        for lot in sorted((lot for lot in self.lots if lot.he and lot.judged and lot.asked is not None), key=lambda lot: (lot.due, lot.order, lot.decided)):
            until = min(lot.due, self.last + 1) + self.within - 1
            stays = lot.units if until > known else _sold_by(until, self.after, lot.units)
            if TINY < stays < lot.units - TINY:
                self._split(lot, stays)
            lot.in_time = stays > TINY

    def _still_open(self, lot: Lot) -> str:
        """What the rule has asked for and he still holds: his time runs, or it is over."""
        ended = len(self.onward.days) - 1 > self.last
        return "due" if self.last <= lot.due + self.within - 1 and (lot.in_time or not ended) else "missed"

    def _value(self) -> None:
        """A side that still holds is worth what one sale of everything it holds would bring."""
        lots, last, price = [lot for lot in self.lots if lot.judged], self.last, self.stock.closes[self.last]
        for lot in self.lots:
            if not lot.judged:
                self._say(HELD, ASIDE, lot.units)
        self.closing = {who: self.money.order("sell", last, price, units) for who in ("he", "rule")
                        if (units := sum((lot.units for lot in lots if getattr(lot, who)), ZERO))}
        self.holding: List[str] = []
        for alone in self.signals:
            self._say(NOT_BOUGHT, f"{self.stock.days[alone.signal]}, sold on bar {alone.due}", ONE)
        for lot in lots:
            due = self._still_open(lot)
            if lot.he:
                self._say(HELD, f"{'holding' if lot.asked is None else due}, {_told(lot)}", lot.units)
            if lot.he and lot.rule:
                halves = self._worth(lot, "rule"), self._worth(lot, "he")
                if lot.asked is None:
                    self.holding.append(lot.buy.id)
                else:
                    self._end_row(lot, due, *halves, level=True)
            elif lot.rule:
                self._end_row(lot, lot.status, self._worth(lot, "rule"), lot.sold, lot.sold.at)
            elif lot.counted:
                self._end_row(lot, due, lot.out, self._worth(lot, "he"))
            else:
                self.bought[lot.buy.id].parts.append(_Part("held", self._worth(lot, "he"), None, lot.asked))
                if lot.asked is not None:
                    self._end_row(lot, due, None, None)

    def _worth(self, lot: Lot, who: str) -> Half:
        return self.money.sold(self.closing[who], lot.units, bought=lot.his_day if who == "he" else lot.rule_day, since=lot.since, closing=True)

    # -- what he sold in time, held on --------------------------------------------------------------------------------------

    def _hold_on(self) -> None:
        """Every sale in time beside the same shares held on (loop design, 3.7): until he buys as many again within ``HOLD_ON`` sessions, else to
        the close of the last of them. A purchase has first brought back what the rule still held; what is left of it replaces sales in
        time, the oldest first. For shares bought and sold on one day only a purchase of a later day counts."""
        bars, money = self.onward, self.money if self.onward is self.stock else Money(self.onward, self.book)
        sold = self._sold_in_time()
        for at, buy, units in (*self.others, *((at, buy, buy.quantity * bars.shares_now(at)) for at, buy in self.again)):
            whole = buy.quantity * bars.shares_now(at)
            fee = self.book.fee("buy", buy.quantity, buy.price, buy.day) if buy.fee is None else buy.fee
            for one in list(sold):
                half = one.actual
                if units <= TINY:
                    break
                if one.held is None and half.at + (half.bought == bars.days[half.at]) <= at <= half.at + HOLD_ON:
                    if half.units - units > TINY:
                        sold.insert(sold.index(one) + 1, self._part_off(one, units))
                        half = one.actual
                    units -= half.units
                    one.held = _HeldOn(at, money.held(at, buy.price, half.units, bought=half.bought, since=half.since), cents(fee * half.units / whole))
        for own in _by_sale(one for one in sold if one.held is None):
            end = own[0].actual.at + HOLD_ON
            if end < len(bars.days):
                order = money.order("sell", end, bars.closes[end], sum((one.actual.units for one in own), ZERO))
                for one in own:
                    one.held = _HeldOn(end, money.sold(order, one.actual.units, bought=one.actual.bought, since=one.actual.since))
        if money is not self.money:
            money.share_out()

    def _sold_in_time(self) -> List[Union[_Row, _Part]]:
        """The oldest sale first. A row that he ended himself by buying again has its other side already: that of the rule, which held on."""
        rows = [row for row in self.rows if row.lot.counted and row.status == "on_time"]
        for row in rows:
            row.held = _HeldOn(row.again[2], row.rule) if row.again is not None else row.held
        parts = [part for purchase in self.bought.values() for part in purchase.parts if part.in_time]
        return sorted((*rows, *parts), key=lambda one: (one.actual.at, self.number[one.actual.trade]))

    def _part_off(self, one: Union[_Row, _Part], units: Decimal) -> Union[_Row, _Part]:
        """``one`` keeps ``units`` of its shares; the rest is a row or a part of its own, which is returned."""
        rest = replace(one)
        if isinstance(one, _Row):
            one.lot, rest.lot = replace(one.lot, units=units), replace(one.lot, units=one.lot.units - units)
        for name in ("rule", "actual"):
            self._part_half(name, one, rest, units)
        together = next(items for items in (self.rows, *(purchase.parts for purchase in self.bought.values())) if one in items)
        together.insert(together.index(one) + 1, rest)
        return rest

    def _went_on(self) -> Dict[Tuple[str, str], Went]:
        """{(sale, day of its end, "" while it is open): (units, his net less that of holding on, both without tax, in how many parts)}."""
        out: Dict[Tuple[str, str], Went] = {}
        for one in self._sold_in_time():
            key = one.actual.trade, "" if one.held is None else self.onward.days[one.held.at]
            more = ZERO if one.held is None else one.actual.side(self.known, False).net - one.held.net(self.known, False)
            units, money, parts = out.get(key, (ZERO, ZERO, 0))
            out[key] = units + one.actual.units, money + more, parts + 1
        return out

    # -- the answer ------------------------------------------------------------------------------------------------------

    def _result(self) -> Walk:
        rows, bought = self._sale_rows(), tuple(self._buy_row(purchase) for purchase in self.bought.values())
        ended = [*self.rows, *(part for purchase in self.bought.values() for part in purchase.parts)]
        halves = [half for one in ended for half in (getattr(one, "rule", None), one.actual, one.held and one.held.half) if half is not None]
        return Walk(rows=rows, bought=bought, not_bought=tuple(self._not_bought(signal) for signal in self.signals), verdicts=self.verdicts,
                    holding=tuple(dict.fromkeys(self.holding)), refused=self.refused, left_out=self.left_out, said=self.said,
                    halves=tuple(halves), closing=tuple(self.closing.values()),
                    held_by_rule=tuple(not empty for empty in self.empty), went_on=self._went_on() if self.settles else {})

    def _sale_rows(self) -> Tuple[SaleRow, ...]:
        """Rows of one purchase with the same status, the same sale of his and the same orders of the rule are one row."""
        joined: Dict[tuple, List[_Row]] = {}
        for row in self.rows:
            joined.setdefault((row.lot.buy.id, row.status, row.lot.counted, _orders(row.rule), _orders(row.actual), row.again and row.again[:3],
                               row.lot.decided, row.lot.due, row.held and row.held.at), []).append(row)
        numbers: Dict[str, int] = {}
        out = []
        for rows in joined.values():
            purchase = rows[0].lot.buy.id
            numbers[purchase] = numbers.get(purchase, 0) + 1
            out.append(self._sale_row(rows, numbers[purchase]))
        return tuple(out)

    def _sale_row(self, rows: Sequence[_Row], number: int) -> SaleRow:
        row, lot, days = rows[0], rows[0].lot, self.stock.days
        rule = actual = difference = None
        end = max(row.rule.at, row.actual.at) if lot.counted else self.last
        if lot.counted:
            # Of a beginning nobody knows how long it was held, which matters only when there was a dividend to tax.
            taxed = not (lot.beginning and lot.buy.bought is None and self.money.owes_tax(days[0] if lot.buy.taken else lot.buy.day, end))
            rule = side_of([other.rule for other in rows], self.known, taxed)
            actual = rule if row.level else side_of([other.actual for other in rows], self.known, taxed)
            difference = actual.net - rule.net
        again = None
        if row.again is not None:
            by, purchase, at, price, _ = row.again
            again = Again(by, purchase, days[at], price, sum((other.again[4].fee for other in rows), ZERO) if self.known else None)
        # He was back before the rule had asked, on the day of its decision at the latest: this row knows nothing of its sale.
        asked = None if row.status == "early" and row.again is not None and row.again[2] <= lot.decided else lot.asked
        step = 0 if asked is None else self.stock.step[lot.decided]
        if asked is not None and row.end is None:
            asked = replace(asked, closes=self.stock.closes_since(asked))
        known_day = not lot.beginning or lot.buy.bought is not None
        held = None if row.held is None else cents(sum((other.held.net(self.known, known_day) for other in rows), ZERO))
        return SaleRow(
            buy=lot.buy, number=number, status=row.status, counted=lot.counted, day=days[row.actual.at] if row.status == "early" else asked.day or asked.decided,
            sessions=None if asked is None or lot.due == NEVER else (self.last if row.end is None else row.end) - lot.due, asked=asked,
            sale_id=row.actual.trade if row.actual is not None else None, rule=rule, actual=actual, again=again, difference=difference,
            own=None if lot.rule_price is None else (lot.rule_day, lot.rule_price), splits=self._splits(lot.buy.day, end), step=step,
            held_on=held, held_until=None if held is None else self.onward.days[row.held.at])

    def _splits(self, after: str, until: int) -> Tuple[Tuple[str, Decimal], ...]:
        """Every split and bonus issue after day ``after`` up to bar ``until``: why the numbers of shares of a row can differ."""
        return tuple((action.ex_date, ONE + as_decimal(action.share_ratio)) for action in self.stock.market.actions
                     if action.share_ratio and after < action.ex_date <= self.stock.days[until])

    def _buy_row(self, purchase: _Bought) -> BuyRow:
        buy, days, known = purchase.buy, self.stock.days, self.known
        shares = counted(purchase.units / self.stock.shares_now(purchase.at))
        cost = cents(shares * buy.price) + purchase.fee.fee
        row = BuyRow(buy=buy, why=purchase.why, shares=shares, fee=cents(purchase.fee.fee) if known else None, cost=cents(cost),
                     last_signal=None, sessions=None, rule=None, parts=(), result=ZERO)
        if purchase.alone is not None:
            rule = self._rule_buy(purchase)
            return replace(row, sessions=purchase.at - purchase.alone.at, rule=rule, result=cents(rule.cost - cost), splits=self._splits(rule.day, purchase.at))
        parts = tuple(self._part(part) for part in purchase.parts)
        before = self._last_signal(purchase.at) if purchase.why in ("no_signal", "sold_since") else None
        return replace(row, parts=parts, result=cents(sum((part.side.net for part in parts), ZERO) - cost),
                       last_signal=None if before is None else days[before], sessions=None if before is None else purchase.at - before,
                       splits=self._splits(buy.day, max(part.actual.at for part in purchase.parts)))

    def _rule_buy(self, purchase: _Bought) -> RuleBuy:
        alone, stock = purchase.alone, self.stock
        dividends, shares = self.money.dividends(alone.at, purchase.at, purchase.units), counted(purchase.units / stock.shares_now(alone.at))
        cost = cents(shares * alone.price) + purchase.rule_fee.fee - dividends
        return RuleBuy(signal=stock.days[alone.signal], conditions=stock.why(alone.signal, "entry"), day=stock.days[alone.at], price=alone.price,
                       fee=cents(purchase.rule_fee.fee) if self.known else None, dividends=dividends, cost=cents(cost), quantity=shares)

    def _part(self, part: _Part) -> Part:
        side, held = part.actual.side(self.known), part.held
        if part.kind == "rule":              # the rule paid that much more for the shares than he did
            side = replace(side, fee=cents(part.fee.fee) if self.known else None, net=cents(side.gross + part.fee.fee + side.dividends))
        return Part(part.kind, part.actual.trade, self.stock.days[part.actual.at], side, part.asked,
                    None if held is None else held.net(self.known), None if held is None else self.onward.days[held.at])

    def _not_bought(self, alone: _Alone) -> NotBought:
        stock, sold = self.stock, alone.due != NEVER
        end, price = (alone.due, alone.asked.price) if sold else (self.last, stock.closes[self.last])
        return NotBought(account=self.account, signal=stock.days[alone.signal], conditions=stock.why(alone.signal, "entry"), day=stock.days[alone.at],
                         price=alone.price, sold=stock.days[alone.due] if sold else None, sold_price=price if sold else None,
                         change=price * stock.growth[end] / (alone.price * stock.growth[alone.at]) - 1)


def _by_sale(sold: Iterable[Union[_Row, _Part]]) -> List[List[Union[_Row, _Part]]]:
    out: Dict[str, List[Union[_Row, _Part]]] = {}
    for one in sold:
        out.setdefault(one.actual.trade, []).append(one)
    return list(out.values())


def _sold_by(until: int, coming: Dict[int, Decimal], units: Decimal) -> Decimal:
    """How many of ``units`` he sells up to bar ``until``. They are taken out of ``coming``, {bar: units he sells on it}, for the next shares."""
    gone = ZERO
    for bar in sorted(coming):
        if bar <= until:
            part = min(coming[bar], units - gone)
            coming[bar] -= part
            gone += part
    return gone


def _told(lot: Lot) -> str:
    """Which purchase it is, and when the rule decides to sell it and does: for the comparison of both ways."""
    return f"{lot.buy.id}, bars {lot.decided} and {lot.due}"


def _orders(half: Optional[Half]) -> Optional[tuple]:
    """What tells two halves apart: the order or the price they stand at. A purchase by which it came back is another one."""
    return None if half is None else (id(half.order) if half.order is not None else None, half.at, half.price, len(half.portions))
