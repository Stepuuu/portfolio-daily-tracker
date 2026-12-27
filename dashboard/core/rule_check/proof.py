"""按规则对账, the second way: the same question answered again from the booked trades alone (design 7.1).

Two cash books, his and the rule's, are kept day by day over the same bars; the difference of what is in them at the end has to be the sum of
the rows of the first way. On the way every booked trade gets its name once more: sold in time, too early, bought without a signal, and so on.

Nothing here comes from the first way (``follow.py``, ``path.py``, ``money.py``), the broker or the engine: a mistake made there would be made
here too and nobody would see it (a test reads the import lines). Bars, limits, ticks, events, conditions and fees are those of the referee of
the backtests. The books know no dividend tax, and unsold shares count at the plain last close: ``Books.side`` works the tax out by itself."""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Context, Decimal, localcontext
from typing import Any, Dict, List, Mapping, NamedTuple, Optional, Sequence, Tuple, Union

import numpy as np

from backtesting.analyzer.referee import _factor_of, _Stock
from backtesting.analyzer.referee_rules import CN, ONE, ZERO, Fees, down, flat_tax_rate, half_up, holding_tax_rate, number, up
from backtesting.analyzer.referee_signals import Table
from backtesting.contracts import CorporateAction, MarketData
from core.rule_check.model import Buy, Sale, Step, Stretch

NEVER = 10 ** 9
CRUMB = Decimal("1e-6")              # less of a share than this is what dividing and rounding leave
TRIES = 20                           # sessions in which a sale could have been made and was not, until it is given up
HOLD_ON = 20                         # sessions after which a sale in time is held against the close
LEVEL = Context(prec=9)              # two levels that agree in nine digits are one
SETTINGS = {"slippage_pct": 0, "enforce_price_limits": True, "enforce_t_plus_one": True, "block_one_word_limit": True}
FROM_THE_PURCHASE = ("stop_pct", "target_pct", "trailing_pct", "max_hold_days")
ASIDE = "set aside"

Words = Dict[str, Dict[str, Decimal]]
#: {(sale, day of the end, "" while there is none): [shares of the last bar, what he had more than by holding them on]}.
Ends = Dict[Tuple[str, str], List[Decimal]]


class Exit(NamedTuple):
    """The sale the rule asks for: the bars of the decision and of the sale (``NEVER``: not yet), and its price."""
    decided: int
    sold: int
    price: Optional[Decimal]


class _OwnFees:
    """A Hong Kong or US account with rates of its own: max(rate x amount, minimum) + fixed. A side without all three has the dated table."""

    def __init__(self, model: Mapping[str, Mapping[str, Any]], table: Fees):
        self.model, self.table = model, table

    def total(self, side: str, shares: Decimal, price: Decimal, day: str) -> Decimal:
        terms = self.model.get(side) or {}
        if any(terms.get(name) is None for name in ("rate", "min", "fixed")):
            return self.table.total(side, shares, price, day)
        rate, least, fixed = (Decimal(str(terms[name])) for name in ("rate", "min", "fixed"))
        return half_up(max(rate * shares * price, least)) + half_up(fixed)


class Books:
    """The bars of one stock and what one rule, or the versions of a standing one, said on them, read a second time. Its texts are
    normalised. ``whose``: which version decides at the close of each bar and inside the next one."""

    def __init__(self, market: MarketData, rule: Union[Mapping[str, Any], Stretch], profile: Optional[Mapping[str, Any]], *, market_word: str):
        profile, settings = profile or {}, {**SETTINGS, "market": market_word}
        steps, until = (rule.steps, rule.until) if isinstance(rule, Stretch) else ((Step("", rule),), None)
        whole, market = market, market if until is None or until >= market.raw.index[-1].strftime("%Y-%m-%d") else market.cut(until)
        rates = profile.get(CN) if market_word == CN else None
        if rates:
            settings.update(commission_buy=float(rates["commission_rate"]), commission_sell=float(rates["commission_rate"]),
                            min_commission=0 if rates.get("waive_minimum") else float(rates["commission_min"]))
        self.rules, self.stock = [step.rule for step in steps], _Stock(market.ticker, market, "real", settings, None)
        self.days, self.last = self.stock.days, len(self.stock.days) - 1
        self.bars = [self.stock.raw[day] for day in self.days]
        self.counted = [self.stock.shares[day] for day in self.days]
        self.begins = [sum(day < step.first for day in self.days) for step in steps]
        self.whose = [max((number for number, first in enumerate(self.begins) if first <= at), default=0) for at in range(len(self.days))]
        self._read(Table(self.stock))
        #: These bars and those after the end of a stretch, which decide nothing.
        self.onward = self.stock if whole is market else _Stock(market.ticker, whole, "real", settings, None)
        #: Those after the end: {day: (how many after the last one of the stretch, what one share of that one has become)}.
        self.after = {day: (at - self.last, self.became(at)) for at, day in enumerate(self.onward.days) if at > self.last}
        self.fees: Any = Fees(self.stock.item, settings, None, market.facts.stamp_exempt)
        if market_word != CN and profile.get(market_word):
            self.fees = _OwnFees(profile[market_word], self.fees)
        self._exits: Dict[tuple, Optional[Exit]] = {}
        self._reasons: Dict[tuple, Tuple[Optional[str], Optional[Decimal]]] = {}
        self._paid = self._dividends()
        self.worlds: Optional[_TwoWorlds] = None               # what ``verify`` made of the trades

    def _read(self, table: Table) -> None:
        """Every close by its own version. Nothing is sold before the first one begins; what it wants to buy is known from before too. Of a
        version that says nothing about buying the closes count for the next one that does."""
        said = [(table.true_on(rule["entry"]), np.logical_or.reduce([np.zeros(len(self.days), dtype=bool), *map(table.true_on, rule["exits"])]))
                for rule in self.rules]
        reads = [min([later for later, rule in enumerate(self.rules) if later >= own and rule["entry"].get("rule") != "always"], default=own)
                 for own in range(len(self.rules))]
        self.wants_in = [bool(said[reads[own]][0][at]) for at, own in enumerate(self.whose)]
        self.wants_out = [at >= self.begins[0] and bool(said[own][1][at]) for at, own in enumerate(self.whose)]

    def became(self, at: int) -> Decimal:
        """How many shares of bar ``at``, also of one after the end, one share of the last bar of the stretch is."""
        return self.onward.shares[self.onward.days[at]] / self.counted[-1]

    def rule_of(self, at: int) -> Mapping[str, Any]:
        return self.rules[self.whose[at]]

    def buys_once(self, at: int) -> bool:
        return self.rule_of(at)["entry"].get("rule") == "always"

    def exit(self, at: int, price: Decimal, *, at_open: bool = False, levels: bool = True) -> Optional[Exit]:
        """The sale the rule asks for of a purchase on bar ``at``. ``at_open``: its own purchase; None when nobody could buy there."""
        key = (at, None if at_open else price, levels)
        if key not in self._exits:
            held = _Held(self, at, self.pays(at) if at_open else price, at_open, levels)
            self._exits[key], self._reasons[key] = held.until_sold(), (held.reason, held.basis)
        return self._exits[key]

    def reason(self, at: int, price: Optional[Decimal], levels: bool) -> Tuple[Optional[str], Optional[Decimal]]:
        """(why the rule sells what was bought on bar ``at``, the price that level counts from on the day it is reached). ``price`` None: its
        own purchase at the open."""
        self.exit(at, price, at_open=price is None, levels=levels)
        return self._reasons[at, price, levels]

    def pays(self, at: int) -> Decimal:
        """What the rule pays at the open of bar ``at``: a price between two ticks is rounded against the one who trades."""
        day, bar = self.days[at], self.bars[at]
        price, limits = min(max(up(bar.open, self.stock.tick(day, bar.open)), bar.low), bar.high), self.stock.limits(day)
        return price if limits is None else min(price, limits.up)

    def _recorded(self, event: CorporateAction) -> str:
        """The record date; where nobody states it, the session before the ex-date."""
        return event.record_date or max((day for day in self.onward.sessions if day < event.ex_date), default=event.ex_date)

    def arrives(self, event: CorporateAction) -> Decimal:
        """What one share is paid. Until 2012 a mainland company kept the tax of private holders back, however long they had held."""
        kept = flat_tax_rate(self._recorded(event)) if self.stock.item.market == CN and self.stock.item.kind == "stock" else ZERO
        return number(event.cash) * (ONE - kept)

    def _dividends(self) -> List[Tuple[CorporateAction, Decimal, str]]:
        """(event, what one share of the last bar was paid by it, its record date): with every new share from before it, also from the same halt."""
        out, shares = [], ONE
        with localcontext(Context(prec=50)):
            for event in self.onward.actions:
                if self.days[0] < event.ex_date <= self.onward.days[-1]:
                    if event.cash:
                        out.append((event, shares * self.arrives(event) / self.counted[-1], self._recorded(event)))
                    shares *= ONE + number(event.share_ratio)
        return out

    def side(self, bought: str, since: int, until: int, units: Decimal) -> Tuple[Decimal, Decimal]:
        """(dividends, tax) of one side of one row: dividends after bar ``since``, tax on all of them since the day it ``bought``."""
        with localcontext(Context(prec=50)):
            got = tax = ZERO
            sold, taxed = self.onward.days[until], self.stock.item.market == CN and self.stock.item.kind == "stock"
            for event, cash, recorded in self._paid:
                if bought < event.ex_date <= sold:
                    paid = units * cash
                    got += paid if event.ex_date > self.days[since] else ZERO
                    tax += paid * holding_tax_rate(bought, sold, recorded) if taxed and not flat_tax_rate(recorded) else ZERO
            return got, tax


class _Held:
    """Shares of one purchase under the rule's exits, session by session."""

    def __init__(self, books: Books, at: int, price: Decimal, at_open: bool, levels: bool):
        self.books, self.stock, self.at, self.at_open, self.with_levels = books, books.stock, at, at_open, levels
        self.paid = self.high = number(price)                  # what the purchase cost and the highest price since, moved by every ex-date
        self._take(books.whose[at])
        self.reason: Optional[str] = None                      # of the first decision, and for a level the price it counts from
        self.basis: Optional[Decimal] = None
        self.waiting: Optional[str] = None                     # why it is to be sold at the next open
        self.decided, self.waited, self.first_hit = NEVER, 0, None
        self.given_up = False                                  # the sale after a stop was given up: every close asks for one from now on

    def _take(self, version: int) -> None:
        """The levels of a version, from the same price and the same highest price whoever held the shares before."""
        self.version, spec = version, self.books.rules[version] if self.with_levels else {}
        part = {name: number(spec[f"{name}_pct"]) / 100 for name in ("stop", "target", "trailing") if spec.get(f"{name}_pct")}
        self.trail, self.levels = part.get("trailing"), {
            name: self.high * (ONE - share) if name == "trailing" else self.paid * (ONE + share if name == "target" else ONE - share)
            for name, share in part.items()}

    def until_sold(self) -> Optional[Exit]:
        books, stock, day = self.books, self.stock, self.books.days[self.at]
        if self.at_open:
            limits = stock.limits(day)
            halted = self.at > 0 and stock.open_days[day] - stock.open_days[books.days[self.at - 1]] > 1      # the order was for a day without trade
            if halted or limits is not None and limits.shut_up:
                return None
            done = self._first_day(day, limits)
            if done is not None:
                return done
        self._decide(self.at)
        mark, coming = books.bars[self.at].close, [event for event in stock.actions if event.ex_date > day]
        for today in stock.sessions[stock.open_days[day] + 1:]:
            while coming and coming[0].ex_date <= today:
                mark = self._event(coming.pop(0), mark)
            if today in stock.raw:
                done = self._session(today)
                if done is not None:
                    return done
                mark = stock.raw[today].close
        return Exit(self.first_hit if self.first_hit is not None else self.decided if self.waiting else NEVER, NEVER, None)

    def _first_day(self, day: str, limits: Any) -> Optional[Exit]:
        """The rule bought at this open: where shares can be sold on the same day, the rest of the bar counts already."""
        bar = self.stock.raw[day]
        self.stock.begin(day)
        reached = None if self.stock.locked else self._reached(bar, day, at_open=False)
        if reached is not None and not (limits is not None and limits.shut_down):
            self._because(reached[0])
            return Exit(self.at, self.at, self._price(*reached, day, bar))
        self._draw_line(bar)
        return None

    def _session(self, today: str) -> Optional[Exit]:
        bar, at, limits = self.stock.raw[today], self.stock.place[today], self.stock.limits(today)
        shut = limits is not None and limits.shut_down
        if self.waiting and not shut:
            return Exit(self.decided if self.first_hit is None else self.first_hit, at, self._price(self.waiting, bar.open, today, bar))
        self.waited += bool(self.waiting)
        reached = self._reached(bar, today)
        if reached is not None and not self.waiting and self.first_hit is None and (not shut or reached[0] != "target"):
            self._because(reached[0])
        if reached is not None and not shut:
            return Exit(at if self.first_hit is None else self.first_hit, at, self._price(*reached, today, bar))
        if reached is not None and reached[0] != "target":     # reached, and nobody could sell: it goes at the first open that lets it
            self.first_hit = self.first_hit if self.first_hit is not None else self.decided if self.waiting else at
            self.waiting, self.waited = reached[0], 0
            self.levels, self.trail = {name: level for name, level in self.levels.items() if name == "target"}, None
        elif self.waiting and self.waited >= TRIES:
            self.given_up, self.waiting = self.given_up or self.waiting in ("stop", "trailing"), None
        self._draw_line(bar)
        if self.waiting is None:
            self.waited = 0
            self._decide(at)
        return None

    def _because(self, reason: str) -> None:
        self.reason, self.basis = reason, {"trailing": self.high, "stop": self.paid, "target": self.paid}.get(reason)

    def _decide(self, at: int) -> None:
        self.waiting = self._wanted(at)
        if self.waiting is not None:
            self.decided = at
            if self.first_hit is None:
                self._because(self.waiting)
        elif at < self.books.last and self.first_hit is None and self.books.whose[at + 1] != self.version:
            self._take(self.books.whose[at + 1])               # nothing is decided at the last close of a version: the next one has them

    def _wanted(self, at: int) -> Optional[str]:
        if self.books.wants_out[at] or self.given_up:
            return "signal"
        most = self.books.rule_of(at).get("max_hold_days") or 0 if self.with_levels and at >= self.books.begins[0] else 0
        return "max_hold" if 0 < most <= at - self.at else None

    def _event(self, event: CorporateAction, mark: Decimal) -> Decimal:
        """An ex-date moves every level like the price; what the last price has become."""
        factor = _factor_of(event, mark)
        self.high, self.paid = self.high * factor, self.paid * factor
        self.levels = {name: level * factor for name, level in self.levels.items()}
        return mark * factor

    def _draw_line(self, bar: Any) -> None:
        self.high = max(self.high, bar.high)
        if self.trail is not None:
            self.levels["trailing"] = max(self.levels["trailing"], self.high * (ONE - self.trail))

    def _reached(self, bar: Any, today: str, at_open: bool = True) -> Optional[Tuple[str, Decimal]]:
        """(which level, at what price), a stop before a target. Of a stop and a trailing line the higher one, the stop when they are equal."""
        near = max(((self.levels[name].normalize(LEVEL), name == "stop", name) for name in ("stop", "trailing") if name in self.levels), default=None)
        floor = None if near is None else down(self.levels[near[2]], self.stock.tick(today, self.levels[near[2]]))
        target = self.levels.get("target")
        roof = None if target is None else up(target, self.stock.tick(today, target))
        if at_open and floor is not None and bar.open <= floor:
            return near[2], bar.open
        if at_open and roof is not None and bar.open >= roof:
            return "target", bar.open
        if floor is not None and bar.low <= floor:
            return near[2], floor
        return ("target", roof) if roof is not None and bar.high >= roof else None

    def _price(self, why: str, basis: Decimal, today: str, bar: Any) -> Decimal:
        """A target is a limit order and gets its price; everything else sells at the market, a price between two ticks rounded down."""
        price = basis if why == "target" else down(basis, self.stock.tick(today, basis))
        price, limits = min(max(price, bar.low), bar.high), self.stock.limits(today)
        return price if limits is None else max(price, limits.down)


class _Parcel:
    """Shares of one purchase, counted as on the present bar, and who has them."""
    __slots__ = ("shares", "he", "rule", "exit", "asked", "number", "buy", "got", "sold", "sale", "obeyed")

    def __init__(self, shares: Decimal, rule: bool, exit_: Exit, asked: bool, number_: int, buy: str, got: int):
        self.shares, self.he, self.rule, self.exit, self.asked = shares, True, rule, exit_, asked
        self.number, self.buy, self.got, self.sold, self.sale = number_, buy, got, -1, None      # got: the bar on which he bought them last
        self.obeyed: Optional[_Obeyed] = None

    @property
    def told(self) -> str:
        """Which purchase it is, and when the rule decides to sell it and does."""
        return f"{self.buy}, bars {self.exit.decided} and {self.exit.sold}"

    def part(self, shares: Decimal) -> "_Parcel":
        """Takes ``shares`` of it away; they are the parcel that is returned."""
        other = _Parcel(shares, self.rule, self.exit, self.asked, self.number, self.buy, self.got)
        other.he, other.sold, other.sale, other.obeyed = self.he, self.sold, self.sale, self.obeyed
        self.shares -= shares
        return other


class _Obeyed:
    """Shares he sold in time, of the last bar. They wait for the purchase that replaces them, or for the day on which they are valued."""
    __slots__ = ("sale", "at", "today", "shares")

    def __init__(self, sale: Sale, at: int, today: bool, shares: Decimal):
        self.sale, self.at, self.today, self.shares = sale, at, today, shares       # today: bought on the day he sold them


class _Single:
    """One share the rule bought while he had none, what it was paid since and how many it has become."""

    def __init__(self, at: int, price: Decimal, exit_: Exit):
        self.at, self.price, self.exit, self.paid, self.became = at, price, exit_, ZERO, ONE


def verify(books: Books, buys: Sequence[Buy], sales: Sequence[Sale], within: int, *, fees: bool, after: Sequence[Sale] = ()) -> Tuple[Decimal, Words]:
    """(his world less the rule's, {booked trade: {what it is called, and which purchase it sells or refills: shares of the last bar}}).

    ``fees`` False: a fee of the account is not recorded, so none is counted. ``after``: what he sells after the end of a stretch."""
    with localcontext(Context(prec=50, rounding=ROUND_HALF_UP)):
        books.worlds = _TwoWorlds(books, buys, sales, within, fees, after)
        return books.worlds.run()


def went_on(books: Books, again: Sequence[Buy]) -> Ends:
    """How each sale in time among the trades that ``verify`` has just gone through went on (loop design, 3.7), without dividend tax.
    ``again``: what he buys after the end of a stretch."""
    with localcontext(Context(prec=50, rounding=ROUND_HALF_UP)):
        return books.worlds.went_on(again)


class _TwoWorlds:
    def __init__(self, books: Books, buys: Sequence[Buy], sales: Sequence[Sale], within: int, fees: bool, after: Sequence[Sale]):
        self.books, self.within, self.with_fees = books, within, fees
        self.after = [(*books.after[sale.day], sale.quantity) for sale in sorted(after, key=lambda sale: sale.day) if sale.day in books.after]
        place = books.stock.place
        self.buys: Dict[int, List[Buy]] = {}
        self.sales: Dict[int, List[Sale]] = {}
        for buy in buys:
            self.buys.setdefault(place[buy.day], []).append(buy)
        for sale in sales:
            self.sales.setdefault(place[sale.day], []).append(sale)
        self.number = {sale.id: number for number, sale in enumerate(sales)}
        self.first = min(place[buy.day] for buy in buys)
        self.begins = any(buy.price is None for buy in buys)
        self.cash = {"he": ZERO, "rule": ZERO}
        self.parcels: List[_Parcel] = []
        self.aside: Optional[_Parcel] = None                   # a beginning nobody can judge: its shares are in neither book
        self.single: Optional[_Single] = None                  # what the rule bought alone and still has
        self.singles: List[_Single] = []                       # ... and all of it that he did not buy later
        self.unsure, self.last_sale = -1, -NEVER
        self.open_to_buy = [not self.begins] * (books.last + 1)                # at that close the rule had nothing and its cool-down was over
        self.words: Words = {}
        self.count = 0
        self.obeyed: List[_Obeyed] = []
        self.new: List[Tuple[int, Buy, Decimal]] = []          # (bar, purchase, its shares that brought nothing back), of the last bar
        self.ends: Ends = {}

    def run(self) -> Tuple[Decimal, Words]:
        events = list(self.books.stock.actions)
        for at in range(self.first, self.books.last + 1):
            while events and events[0].ex_date <= self.books.days[at]:
                self._event(events.pop(0))
            self._rule_buys(at)
            self._rule_sells(at)
            late = self._he_sells(at)
            self.open_to_buy[at] = self._may_buy(at)
            self._he_buys(at)
            for sale, shares in late:
                if self._give(at, sale, shares) > CRUMB:
                    raise ValueError("more shares are sold than there are")
            self.open_to_buy[at] = self._may_buy(at)
        self._last_close()
        return self._worth("he") - self._worth("rule"), self.words

    def _last_close(self) -> None:
        """Words for what is not a booked trade: the shares he still holds, and what the rule bought alone."""
        last, held = self.books.last, [parcel for parcel in self.parcels if parcel.he]
        for parcel in held:
            if parcel.exit.decided == NEVER:
                self._call("still held", f"holding, {parcel.told}", last, parcel.shares)
        for parcel in sorted((parcel for parcel in held if parcel.exit.decided != NEVER), key=lambda parcel: (parcel.exit.sold, parcel.number, parcel.exit.decided)):
            missed = parcel.shares if parcel.exit.sold != NEVER and last - parcel.exit.sold >= self.within else self._not_sold_after_the_end(parcel)
            for word, shares in (("missed", missed), ("due", parcel.shares - missed)):
                if shares > CRUMB:
                    self._call("still held", f"{word}, {parcel.told}", last, shares)
        if self.aside is not None:
            self._call("still held", ASIDE, last, self.aside.shares)
        for single in self.singles:
            self._call("not bought", f"{self.books.days[single.at - 1]}, sold on bar {single.exit.sold}", last, ONE)

    def _not_sold_after_the_end(self, parcel: _Parcel) -> Decimal:
        """A sale the rule asked for while he still had time. The stretch has ended since: when that time is over too, the shares he did not
        sell in it are missed. A sale nobody could make yet counts from the first session after the end."""
        time = self.within - 1 - (self.books.last - parcel.exit.sold if parcel.exit.sold != NEVER else -1)
        if len(self.books.after) < time or not self.books.after:
            return ZERO
        left = parcel.shares
        for at, (number_, became, shares) in enumerate(self.after):
            if number_ <= time:
                part = min(shares / became, left)
                self.after[at] = number_, became, shares - part * became
                left -= part
        return left if left > CRUMB else ZERO

    def _worth(self, who: str) -> Decimal:
        return self.cash[who] + sum((parcel.shares for parcel in self.parcels if getattr(parcel, who)), ZERO) * self.books.bars[-1].close

    def _cost(self, side: str, shares: Decimal, price: Decimal, at: int) -> Decimal:
        return self.books.fees.total(side, shares, price, self.books.days[at]) if self.with_fees else ZERO

    def _call(self, trade: str, word: str, at: int, shares: Decimal) -> None:
        words = self.words.setdefault(trade, {})
        words[word] = words.get(word, ZERO) + shares * self.books.counted[-1] / self.books.counted[at]

    def _event(self, event: CorporateAction) -> None:
        cash, grown = self.books.arrives(event), ONE + number(event.share_ratio)
        for parcel in self.parcels:
            for who in ("he", "rule"):
                self.cash[who] += parcel.shares * cash if getattr(parcel, who) else ZERO
            parcel.shares *= grown
        if self.aside is not None:
            self.aside.shares *= grown
        if self.single is not None:
            self.single.paid += self.single.became * cash
            self.single.became *= grown

    # -- the rule ---------------------------------------------------------------------------------------------------

    def _may_buy(self, at: int) -> bool:
        """It holds nothing at this moment and has rested long enough. Nobody can say while it may still hold what is not judged."""
        rest = self.books.rule_of(at).get("cooldown_days") or 0
        rested = at - self.last_sale >= rest and (self.unsure < 0 or at - self.unsure >= rest)
        return at >= self.unsure and rested and self.single is None and not any(parcel.rule for parcel in self.parcels)

    def _signal(self, at: int) -> bool:
        return at >= 0 and self.books.wants_in[at]

    def _rule_buys(self, at: int) -> None:
        eve, price = at - 1, self.books.pays(at)
        if eve < max(self.unsure, 0) or self.books.buys_once(eve) or not self._signal(eve) or not self.open_to_buy[eve]:
            return
        plan = self.books.exit(at, price, at_open=True)
        if plan is None:
            return
        his = [parcel for parcel in self.parcels if parcel.he]
        if his or self.aside is not None:
            again = self._without_obeyed([parcel for parcel in his if not self._kept_open(parcel, eve)], at)
            for parcel in again:
                parcel.rule, parcel.exit, parcel.asked = True, plan, True
            if again:
                shares = sum((parcel.shares for parcel in again), ZERO)
                self.cash["rule"] -= shares * price + self._cost("buy", shares, price, at)
        elif eve + self.within <= self.books.last and not any(bar in self.buys for bar in range(eve, eve + self.within + 1)):
            self.single = _Single(at, price, plan)
            self.singles.append(self.single)

    def _kept_open(self, parcel: _Parcel, eve: int) -> bool:
        """What a version asked him to sell another one does not buy back until, at some close of its own, it would not have bought."""
        whose, decided = self.books.whose, parcel.exit.decided
        if decided > eve or whose[decided] == whose[eve]:
            return False
        return all(self.books.wants_in[at] for at in range(decided, eve + 1) if whose[at] == whose[eve])

    def _without_obeyed(self, parcels: Sequence[_Parcel], at: int) -> List[_Parcel]:
        """What he sells while the rule's own sale of it is still on time is no share to buy again. The sales to come are dealt out to the
        parcels whose time is over first."""
        to_come = [[bar, sum((sale.quantity for sale in self.sales.get(bar, ())), ZERO) * self.books.counted[at] / self.books.counted[bar]]
                   for bar in range(at, self.books.last + 1)]
        out = []
        for parcel in sorted(parcels, key=lambda parcel: (parcel.exit.sold, parcel.number, parcel.exit.decided)):
            goes = ZERO
            for entry in to_come if parcel.exit.decided < at else ():
                if entry[0] - parcel.exit.sold >= self.within:
                    break
                part = min(entry[1], parcel.shares - goes)
                entry[1] -= part
                goes += part
            if parcel.shares - goes <= CRUMB:
                continue
            if goes > CRUMB:
                self.parcels.append(parcel.part(goes))
            out.append(parcel)
        return out

    def _rule_sells(self, at: int) -> None:
        going = [parcel for parcel in self.parcels if parcel.rule and parcel.exit.sold == at]
        by_price: Dict[Decimal, Decimal] = {}
        for parcel in going:
            by_price[parcel.exit.price] = by_price.get(parcel.exit.price, ZERO) + parcel.shares
            parcel.rule = False
        for price, shares in by_price.items():
            self.cash["rule"] += shares * price - self._cost("sell", shares, price, at)
        single = self.single is not None and self.single.exit.sold == at
        if single:
            self.single = None
        if going or single:
            self.last_sale = at
        self._forget_empty()

    # -- he ---------------------------------------------------------------------------------------------------------

    def _he_sells(self, at: int) -> List[Tuple[Sale, Decimal]]:
        """What does not find its shares yet was bought on the same day."""
        given = [(sale, self._give(at, sale, sale.quantity)) for sale in self.sales.get(at, ())]
        return [(sale, left) for sale, left in given if left > CRUMB]

    def _give(self, at: int, sale: Sale, shares: Decimal) -> Decimal:
        """Takes the shares of a sale out of his parcels and books what they brought; what it did not find."""
        while shares > CRUMB:
            his = [parcel for parcel in (self.aside, *self.parcels) if parcel is not None and parcel.he]
            if not his:
                break
            parcel = min(his, key=lambda parcel: self._turn(parcel, at))
            rest = parcel.part(parcel.shares - shares) if parcel.shares - shares > CRUMB else None
            shares -= parcel.shares
            if parcel is self.aside:
                self.aside = rest
                self._call(sale.id, ASIDE, at, parcel.shares)
                continue
            self.parcels += [rest] if rest is not None else []
            self.cash["he"] += parcel.shares * sale.price - (parcel.shares / sale.quantity * (sale.fee or ZERO) if self.with_fees else ZERO)
            word = {0: "on_time", 1: "late"}.get(self._turn(parcel, at)[0], "early")
            self._call(sale.id, f"{word if parcel.asked else 'not asked for, ' + word}, {parcel.told}", at, parcel.shares)
            if word == "on_time":
                parcel.obeyed = _Obeyed(sale, at, parcel.got == at, parcel.shares / self.books.became(at))
                self.obeyed.append(parcel.obeyed)
            parcel.he, parcel.sold, parcel.sale = False, at, sale.id
        self._forget_empty()
        return shares

    def _turn(self, parcel: _Parcel, at: int) -> Tuple[int, int, int, int]:
        """Asked for now; asked for some time ago; never bought by the rule; the others, oldest first. What is alike in all that goes by the
        close at which it was asked for."""
        decided, sold, _ = parcel.exit
        if sold != NEVER and at - sold >= self.within:
            return 1, sold, parcel.number, decided
        if decided <= at:
            return 0, sold, parcel.number, decided
        return 3 if parcel.asked else 2, 0, parcel.number, 0

    def _he_buys(self, at: int) -> None:
        for buy in self.buys.get(at, ()):
            self.count += 1
            if buy.price is None:
                self._begins(at, buy)
                continue
            fee = (buy.fee or ZERO) if self.with_fees else ZERO
            self.cash["he"] -= buy.quantity * buy.price + fee
            shares = self._take_back(at, buy)
            if shares <= CRUMB:
                continue
            self.new.append((at, buy, shares / self.books.became(at)))
            if self.single is not None:
                self._follow_late(at, buy, shares)
                continue
            word = self._was_for(at)
            asked = word != "not_asked"
            self._call(buy.id, word, at, shares)
            self.parcels.append(_Parcel(shares, asked, self.books.exit(at, buy.price), asked, self.count, buy.id, at))
            if asked:
                self.cash["rule"] -= shares * buy.price + fee * shares / buy.quantity

    def _begins(self, at: int, buy: Buy) -> None:
        """Shares nobody knows the day and the price of. A rule that counts from the purchase, or asked for a sale on this day already, says
        nothing about them; until its conditions alone would have sold them nobody knows whether it holds them. Those a standing rule took
        over count from this close like a purchase."""
        self.open_to_buy[at] = False
        exit_ = self.books.exit(at, self.books.bars[at].close, levels=buy.taken)
        if not buy.taken and (any(self.books.rule_of(at).get(name) for name in FROM_THE_PURCHASE) or self.books.wants_out[at]):
            self.aside = _Parcel(buy.quantity, False, Exit(NEVER, NEVER, None), True, 0, buy.id, -1)
            self.unsure = at + 1 if self.books.wants_out[at] else min(exit_.sold, self.books.last + 1)
        else:
            self.parcels.append(_Parcel(buy.quantity, True, exit_, True, self.count, buy.id, -1))

    def _was_for(self, at: int) -> str:
        """What a purchase on bar ``at`` was for the rule: a signal up to ``within`` sessions before it counts, or one of that day."""
        if self.books.buys_once(at):
            return "none"
        signals = [bar for bar in range(at - self.within, at + 1) if self._signal(bar)]
        if any(self.open_to_buy[bar] for bar in signals):
            return "asked"
        return "unknown" if any(bar < self.unsure for bar in signals) else "not_asked"

    def _take_back(self, at: int, buy: Buy) -> Decimal:
        """Shares he sold and the rule still has come first, the oldest sale of them before the others."""
        shares = buy.quantity
        for parcel in sorted((parcel for parcel in self.parcels if parcel.rule and not parcel.he),
                             key=lambda parcel: (parcel.sold, self.number[parcel.sale], parcel.number)):
            if shares <= CRUMB:
                break
            if parcel.shares - shares > CRUMB:
                self.parcels.append(parcel.part(parcel.shares - shares))
            parcel.he, parcel.got = True, at
            shares -= parcel.shares
            self._call(buy.id, f"back, {parcel.buy}, {parcel.sale}", at, parcel.shares)
            if parcel.obeyed is not None:
                self._ends(parcel.obeyed, parcel.shares / self.books.became(at), at, buy.price, self._again_costs(buy))
                parcel.obeyed = None
        return shares

    def _follow_late(self, at: int, buy: Buy, shares: Decimal) -> None:
        """The rule had bought before him: its one share becomes as many as he buys now, with what they were paid in between."""
        single, self.single = self.single, None
        self.singles.remove(single)
        then = shares / single.became
        self.cash["rule"] += then * (single.paid - single.price) - self._cost("buy", then, single.price, single.at)
        self.parcels.append(_Parcel(shares, True, single.exit, True, self.count, buy.id, at))
        self._call(buy.id, "late", at, shares)

    def _forget_empty(self) -> None:
        self.parcels = [parcel for parcel in self.parcels if parcel.he or parcel.rule]

    # -- how the sales in time went on ----------------------------------------------------------------------------------

    def _again_costs(self, buy: Buy) -> Decimal:
        """The fee of each share of a purchase; an estimate where none is recorded, as after the end of a stretch."""
        fee = self.books.fees.total("buy", buy.quantity, buy.price, buy.day) if buy.fee is None else buy.fee
        return fee / buy.quantity if self.with_fees else ZERO

    def _ends(self, one: _Obeyed, shares: Decimal, at: int, price: Decimal, each: Decimal) -> None:
        """``shares`` of ``one`` end on bar ``at``, where a share is worth ``price``; ``each``: a fee of his for every one of them there."""
        books, sale = self.books, one.sale
        brought = shares * books.became(one.at) * (sale.price - ((sale.fee or ZERO) / sale.quantity if self.with_fees else ZERO))
        paid, _ = books.side(books.days[one.at], one.at, at, shares)
        end = self.ends.setdefault((sale.id, books.onward.days[at]), [ZERO, ZERO])
        end[0] += shares
        end[1] += brought - shares * books.became(at) * (price + each) - paid
        one.shares -= shares

    def went_on(self, again: Sequence[Buy]) -> Ends:
        """A purchase that brought back nothing the rule held replaces the oldest sale in time of the last ``HOLD_ON`` sessions; what no purchase
        replaces is sold at the last close of them, in one order for each sale."""
        books, days = self.books, self.books.onward.days
        later = [(books.last + books.after[buy.day][0], buy, buy.quantity / books.after[buy.day][1]) for buy in again if buy.day in books.after]
        waiting = sorted(self.obeyed, key=lambda one: (one.at, self.number[one.sale.id]))
        for at, buy, shares in (*self.new, *sorted(later, key=lambda entry: entry[0])):
            for one in waiting:
                if shares > CRUMB and one.shares > CRUMB and one.at + one.today <= at <= one.at + HOLD_ON:
                    part = min(shares, one.shares)
                    shares -= part
                    self._ends(one, part, at, buy.price, self._again_costs(buy))
        for sale in dict.fromkeys(one.sale.id for one in waiting if one.shares > CRUMB):
            own = [one for one in waiting if one.sale.id == sale and one.shares > CRUMB]
            end, shares = own[0].at + HOLD_ON, sum((one.shares for one in own), ZERO)
            if end >= len(days):
                self.ends[sale, ""] = [shares, ZERO]
                continue
            close, sold = books.onward.raw[days[end]].close, shares * books.became(end)
            fee = books.fees.total("sell", sold, close, days[end]) / sold if self.with_fees else ZERO
            for one in own:
                self._ends(one, one.shares, end, close, -fee)
        return self.ends
