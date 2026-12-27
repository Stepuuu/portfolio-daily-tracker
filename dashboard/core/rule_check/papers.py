"""按规则对账: the booked trades of one stock as the check needs them, and why some cannot be checked (design 3.1, 3.2, 3.9).

``papers`` reads the records of 交易复盘, so that a trade is the same thing on both pages. ``problem_of`` holds a stock against its bars, and
``fitted`` gives the trades of each account that have a bar, with the crumbs a bonus issue leaves behind taken off."""
from __future__ import annotations

from bisect import bisect_left, bisect_right
from dataclasses import dataclass, field, replace
from decimal import Decimal
from typing import Dict, List, Mapping, NamedTuple, Optional, Sequence, Tuple, Union

from backtesting.contracts import CorporateAction, MarketData
from core import trade_review
from core.portfolio_days import QUANTITY_TOLERANCE
from core.rule_check.model import Buy, Paper, Problem, Sale
from core.rule_check.money import TINY, ZERO, as_decimal, exactly
from core.trade_review import RANGE_MARGIN, SPLIT_SEARCH, Line, Records

ONE = Decimal(1)
WORDS = {"CN": "a_share", "HK": "hk", "US": "us"}
Splits = Tuple[Tuple[str, Decimal], ...]
Trade = Union[Buy, Sale]


@dataclass(frozen=True)
class Booked(Paper):
    """What ``papers`` gives: it also keeps the splits account by account, because every account books its own, or forgets to."""
    splits_of: Mapping[str, Splits] = field(default_factory=dict)


def splits_in(paper: Paper, account: str) -> Splits:
    """The splits as this account booked them. A plain ``Paper`` has one list for all its accounts."""
    return paper.splits_of.get(account, ()) if isinstance(paper, Booked) else paper.splits


class Account(NamedTuple):
    """The trades of one account up to the last bar."""
    buys: Tuple[Buy, ...]
    sales: Tuple[Sale, ...]


class _Refused(Exception):
    def __init__(self, code: str, **values: str):
        super().__init__(code)
        self.problem = Problem(code, values)


# -- from the records ------------------------------------------------------------------------------------------------

def papers(records: Records) -> List[Paper]:
    """Every stock that was bought, sold or there when the records begin, all accounts together."""
    by_stock: Dict[str, List[Line]] = {}
    for line in records.lines:
        by_stock.setdefault(line.key, []).append(line)
    found = [_paper(key, lines) for key, lines in by_stock.items()]
    return [paper for paper in found if paper.buys or paper.sales or paper.problem is not None]


def _paper(key: str, lines: Sequence[Line]) -> Booked:
    buys: List[Buy] = []
    sales: List[Sale] = []
    splits: Dict[str, Splits] = {}
    problem = None
    for line in lines:
        start = trade_review._start(line, None)
        if not start.quantity and not start.steps and not line.now:
            continue                         # only a dividend is left of it
        if start.quantity:
            buys.append(Buy(f"beginning:{line.account}", line.account, start.day, start.quantity, None, None))
        for number, step in enumerate((step for step in start.steps if step.trade), 1):
            (buys if step.change.delta > 0 else sales).append(_trade(line.account, step, number))
        splits[line.account] = tuple((step.day, step.change.ratio) for step in start.steps if step.change.kind == "split")
        text = trade_review._unexplained(line, start.quantity, start.steps)
        if text is not None and problem is None:
            problem = Problem("records", {"text": text})
    first = lines[0]
    return Booked(key=key, ticker=first.ticker, name=first.name, currency=first.currency,
                  market=WORDS[trade_review._market(first.ticker, first.currency)], buys=tuple(buys), sales=tuple(sales),
                  splits=tuple(sorted({split for own in splits.values() for split in own})), problem=problem or _moved(buys, sales), splits_of=splits)


def _trade(account: str, step: trade_review.Step, number: int) -> Trade:
    change = step.change
    return (Buy if change.delta > 0 else Sale)(
        change.event_id or f"snapshot:{account}:{step.day}:{number}", account, step.day, abs(change.delta), change.price,
        None if change.estimated else change.fee, change.estimated)


def _moved(buys: Sequence[Buy], sales: Sequence[Sale]) -> Optional[Problem]:
    days = [buy.day for buy, _ in moves(buys, sales)]
    return Problem("moved", {"day": min(days)}) if days else None


def moves(buys: Sequence[Buy], sales: Sequence[Sale]) -> List[Tuple[Buy, str]]:
    """Sales and purchases that look like shares carried from one account into another: (the purchase, the account they came from)."""
    free = {(sale.day, sale.quantity, sale.price, sale.account) for sale in sales if not sale.fee}
    return [(buy, account) for buy in buys if buy.price is not None and not buy.fee
            for day, quantity, price, account in free if (day, quantity, price) == (buy.day, buy.quantity, buy.price) and account != buy.account]


# -- against the bars ----------------------------------------------------------------------------------------------------

def problem_of(paper: Paper, market: MarketData, needs: Union[int, Sequence[Tuple[str, int]]]) -> Optional[Problem]:
    """Why these bars and these records cannot be held against each other. ``needs``: bars the rule reads before its first decision
    (``follow.warmup_of``); of a standing rule the first session of each version and that number. A rights issue while only the rule holds
    is found on its path, not here."""
    with exactly():
        try:
            bars = _Bars(market)
            for number, (first, bars_before) in enumerate([("", needs)] if isinstance(needs, int) else needs):
                if number == 0 or first <= bars.days[-1]:                    # a version that has not begun yet reads nothing
                    _long_enough(paper, bars, first, bars_before)
            for trade in sorted((*paper.buys, *paper.sales), key=lambda trade: trade.day):
                _on_its_day(trade, bars)
            _fitted(paper, bars)
        except _Refused as refused:
            return refused.problem
    return None


def on_their_days(trades: Sequence[Trade], market: MarketData) -> bool:
    """Every trade up to the last bar has a bar on its day, and its price lies in it."""
    with exactly():
        bars = _Bars(market)
        try:
            for trade in trades:
                _on_its_day(trade, bars)
        except _Refused:
            return False
    return True


def fitted(paper: Paper, market: MarketData) -> Dict[str, Account]:
    """The trades of each account up to the last bar, for a paper without a problem. A beginning stands on the last bar up to its day. What
    a bonus issue left over or gave too much, less than a share each time, is taken off a purchase or a sale (design 3.2)."""
    with exactly():
        return _fitted(paper, _Bars(market))


def later(paper: Paper, market: MarketData) -> Tuple[Tuple[str, Trade], ...]:
    """The trades after the last bar: not looked at yet."""
    last = market.raw.index[-1].strftime("%Y-%m-%d")
    found = [("buy", buy) for buy in paper.buys if buy.price is not None] + [("sell", sale) for sale in paper.sales]
    return tuple(sorted((entry for entry in found if entry[1].day > last), key=lambda entry: entry[1].day))


def held_before(paper: Paper, account: str, first: str, market: MarketData) -> Tuple[List[Tuple[Buy, Decimal]], Splits]:
    """What the account has left of each purchase at the last close before the day ``first``, counted as on that close, first in, first out;
    and the splits it books for later events.

    The count is that of the ledger, with the splits as they are booked there, however wrong an old trade may be. Only a split that is booked
    on the other side of this close than the bars have it counts from its ex-date: the shares have to fit the price they are taken over at."""
    with exactly():
        bars, own = _Bars(market), _own(paper, account)
        eve = bars.days[bars.after(first) - 1] if bars.after(first) else ""
        splits = _beside(eve, own, splits_in(paper, account), bars)
        return _left(own, [split for split in splits if split[0] <= eve], first), tuple(split for split in splits if split[0] > eve)


def ended(paper: Paper, until: str, market: MarketData) -> Paper:
    """The paper of a stretch without the trades after its last session. ``market`` has the bars after it too: a split that is booked some
    days late or early belongs to the side its ex-date is on."""
    with exactly():
        bars = _Bars(market)
        last = max(day for day in bars.days if day <= until)
        splits = {account: _beside(last, _own(paper, account), splits_in(paper, account), bars)
                  for account in dict.fromkeys(buy.account for buy in paper.buys)}
        buys, sales = (tuple(trade for trade in trades if trade.day <= until) for trades in (paper.buys, paper.sales))
        same = {name: getattr(paper, name) for name in ("key", "ticker", "name", "currency", "market", "splits", "problem")}
        return Booked(**same, buys=buys, sales=sales, splits_of=splits)


def _own(paper: Paper, account: str) -> Account:
    return Account(*(tuple(trade for trade in trades if trade.account == account) for trades in (paper.buys, paper.sales)))


def _beside(close: str, own: Account, booked: Splits, bars: "_Bars") -> List[Tuple[str, Decimal]]:
    """The booked splits for a cut after the close of the day ``close``: one that is booked on the other side of it than the bars have it
    moves to its ex-date."""
    days = [_ex_date(split, own, booked, bars) for split in booked]
    return [(day if (split[0] <= close) != (day <= close) else split[0], split[1]) for split, day in zip(booked, days)]


def _ex_date(split: Tuple[str, Decimal], own: Account, splits: Splits, bars: "_Bars") -> str:
    """From which day the bars count a booked split; its own when they show none of that ratio near it."""
    at = bars.after(split[0])
    near = [event for event in bars.events if event.share_ratio and abs(bars.after(event.ex_date) - at) <= SPLIT_SEARCH]
    shares = sum((quantity for _, quantity in _left(own, splits, split[0])), ZERO) if near else ZERO
    near = [event for event in near if abs(split[1] - ONE - as_decimal(event.share_ratio)) * shares <= ONE]
    return min(near, key=lambda event: abs(bars.after(event.ex_date) - at)).ex_date if near else split[0]


def _left(own: Account, splits: Sequence[Tuple[str, Decimal]], before: str) -> List[Tuple[Buy, Decimal]]:
    """What the ledger has left of each purchase on the evening before the day ``before``. On one day a split comes first, a sale last."""
    entries = [(split[0], 0, split) for split in splits] + [(buy.day, 1, buy) for buy in own.buys] + [(sale.day, 2, sale) for sale in own.sales]
    lots: List[Tuple[Buy, Decimal]] = []
    for day, kind, entry in sorted(entries, key=lambda entry: entry[:2]):
        if day >= before:
            break
        if kind == 0:
            lots = [(buy, quantity * entry[1]) for buy, quantity in lots]
        elif kind == 1:
            lots.append((entry, entry.quantity))
        else:
            lots = _less(lots, entry.quantity)
    return lots


def _less(lots: Sequence[Tuple[Buy, Decimal]], sold: Decimal) -> List[Tuple[Buy, Decimal]]:
    """Without the shares sold, the oldest first. A sale of everything may be rounded: what is left of it then is nothing."""
    held, out = sum((quantity for _, quantity in lots), ZERO), []
    if held - sold <= held * QUANTITY_TOLERANCE + TINY:
        return out
    for buy, quantity in lots:
        gone = min(quantity, sold)
        sold -= gone
        if quantity - gone > TINY:
            out.append((buy, quantity - gone))
    return out


class _Bars:
    """What the records are held against."""

    def __init__(self, market: MarketData):
        self.days: List[str] = market.raw.index.strftime("%Y-%m-%d").tolist()
        self.place = {day: at for at, day in enumerate(self.days)}
        self.low, self.high = ([as_decimal(price) for price in market.raw[name].tolist()] for name in ("low", "high"))
        self.shares = [as_decimal(factor) for factor in market.share_factors.tolist()]
        self.listed = market.listed
        self.actions = [action for action in market.actions if action.ex_date <= self.days[-1]]
        self.events = [action for action in self.actions if action.share_ratio or action.rights_ratio]

    def now(self, at: int) -> Decimal:
        """How many shares of the last bar one share of bar ``at`` has become."""
        return self.shares[-1] / self.shares[at]

    def after(self, day: str) -> int:
        """The first bar on ``day`` or later."""
        return bisect_left(self.days, day)


def _plain(value: Decimal) -> str:
    text = format(value, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def _long_enough(paper: Paper, bars: _Bars, begins: str, needs: int) -> None:
    """The rule decides from the first purchase on, a standing one not before it ``begins``. A stock that was new when he bought it has
    nothing before: a condition that cannot be worked out yet is not true."""
    first = max(begins, min((buy.day for buy in paper.buys), default=bars.days[0]))
    before = bars.after(first)
    if lacks(before, needs, first, bars.days[0], bars.listed):
        raise _Refused("short_history", have=str(before), need=str(needs), **({"lacks": str(max(needs - before, 1))} if begins else {}))


def lacks(before: int, needs: int, first: str, begins: str, listed: Optional[str]) -> bool:
    """The rule reads ``needs`` bars before the day ``first`` and there are only ``before``. ``begins``: the day of the first bar."""
    return listed is None and (before < needs if needs > 1 else first < begins)


def _on_its_day(trade: Trade, bars: _Bars) -> None:
    """The day has a bar and the price lies in its range, or, for a price taken from a snapshot, in that of the bar before or after."""
    if trade.price is None or trade.day > bars.days[-1]:
        return
    at = bars.place.get(trade.day)
    if at is None:
        raise _Refused("no_bar", day=trade.day)

    def fits(bar: int) -> bool:
        """A split may lie between the two bars, and the price be quoted before or after it."""
        if not 0 <= bar < len(bars.days):
            return False
        prices = {trade.price, trade.price * bars.shares[at] / bars.shares[bar]}
        return any(bars.low[bar] * (ONE - RANGE_MARGIN) <= price <= bars.high[bar] * (ONE + RANGE_MARGIN) for price in prices)
    if not fits(at) and not (trade.estimated and (fits(at - 1) or fits(at + 1))):
        raise _Refused("outside", day=trade.day, price=_plain(trade.price), low=_plain(bars.low[at]), high=_plain(bars.high[at]))


def _fitted(paper: Paper, bars: _Bars) -> Dict[str, Account]:
    out = {}
    for account in dict.fromkeys(trade.account for trade in (*paper.buys, *paper.sales)):
        buys = [_stood(buy, bars) for buy in paper.buys if buy.account == account]
        own = Account(tuple(buy for buy in buys if buy.day <= bars.days[-1]),
                      tuple(sale for sale in paper.sales if sale.account == account and sale.day <= bars.days[-1]))
        if own.buys or own.sales:
            out[account] = _Count(own, splits_in(paper, account), bars).run()
    return out


def _stood(buy: Buy, bars: _Bars) -> Buy:
    """A beginning counts as held at the close of the last bar up to the day the records begin."""
    if buy.price is not None:
        return buy
    at = bisect_right(bars.days, buy.day) - 1
    if at < 0 or any(bars.days[at] < action.ex_date <= buy.day for action in bars.actions):
        raise _Refused("no_bar", day=buy.day)          # nobody can say whether these shares are from before or after the event
    return replace(buy, day=bars.days[at])


class _Count:
    """Counts one account's shares over the bars, beside the count the ledger keeps with its own splits."""

    def __init__(self, own: Account, splits: Splits, bars: _Bars):
        self.bars, self.buys, self.sales = bars, list(own.buys), list(own.sales)
        self.splits = [split for split in splits if split[0] <= bars.days[-1]]
        self.unseen = list(self.splits)
        self.held, self.ledger = ZERO, ZERO                    # in shares of the last bar; as the ledger counts
        self.round: List[int] = []                             # purchases since he last held none
        self.grown: List[int] = []                             # bars of the share events since then

    def run(self) -> Account:
        events: Dict[int, List[CorporateAction]] = {}
        for event in self.bars.events:
            events.setdefault(self.bars.after(event.ex_date), []).append(event)
        booked: Dict[int, List[Tuple[str, Decimal]]] = {}
        for split in self.splits:
            booked.setdefault(self.bars.after(split[0]), []).append(split)
        busy = {self.bars.place[trade.day] for trade in (*self.buys, *self.sales)}
        for at in sorted({*events, *booked, *busy}):
            for event in events.get(at, ()):
                self._event(event, at)
            for split in booked.get(at, ()):
                self.ledger *= split[1]
                if not self.ledger and split in self.unseen:
                    self.unseen.remove(split)          # another account's: this one held none
            if at in busy:
                self._trades(at)
        if self.unseen:
            raise _Refused("split_unseen", day=self.unseen[0][0], ratio=_plain(self.unseen[0][1]))
        if abs(self.held - self.ledger) > self._crumbs(len(self.bars.days) - 1):
            raise _Refused("records")
        return Account(tuple(self.buys), tuple(self.sales))

    def _event(self, event: CorporateAction, at: int) -> None:
        if self.held <= self._slack():
            return
        if event.rights_ratio:
            raise _Refused("rights", day=event.ex_date)
        ratio, shares = ONE + as_decimal(event.share_ratio), self.held / self.bars.now(at - 1)
        found = next((split for split in self.unseen if abs(self.bars.after(split[0]) - at) <= SPLIT_SEARCH
                      and abs(split[1] - ratio) * shares <= ONE), None)
        if found is None:
            near = next((split for split in self.unseen if abs(self.bars.after(split[0]) - at) <= SPLIT_SEARCH), None)
            if near is not None:                       # it is booked, with another ratio: a second entry would make it worse
                raise _Refused("split_other", booked_day=near[0], booked=_plain(near[1]), day=event.ex_date, ratio=_plain(ratio))
            raise _Refused("split_unbooked", day=event.ex_date, ratio=_plain(ratio))
        self.unseen.remove(found)
        self.grown.append(at)

    def _slack(self) -> Decimal:
        """The records hold quantities as floats, and a sale of everything may be rounded."""
        return max(self.held, self.ledger) * QUANTITY_TOLERANCE + TINY

    def _crumbs(self, at: int) -> Decimal:
        """What the registrar may have rounded: less than one share of the day at each event."""
        return sum((self.bars.now(bar) for bar in self.grown), ZERO) + self._slack() * self.bars.now(at)

    def _trades(self, at: int) -> None:
        day, now = self.bars.days[at], self.bars.now(at)
        for number, buy in enumerate(self.buys):
            if buy.day == day:
                self.round.append(number)
                self.held += buy.quantity * now
                self.ledger += buy.quantity
        for number, sale in enumerate(self.sales):
            if sale.day != day:
                continue
            over = sale.quantity * now - self.held
            if over > self._crumbs(at):
                raise _Refused("records")
            if over > 0:
                self.sales[number] = replace(sale, quantity=sale.quantity - over / now)
            self.held -= sale.quantity * now - max(over, ZERO)
            self.ledger -= sale.quantity
        if abs(self.ledger) <= self._slack():
            self._none_left(at)

    def _none_left(self, at: int) -> None:
        """The ledger says that he holds none: what these bars still count are crumbs, or the records are wrong."""
        if self.held > self._crumbs(at):
            raise _Refused("records")
        if self.held > 0:
            self._take_off(self.held, at)
        self.held, self.ledger, self.round, self.grown = ZERO, ZERO, [], []

    def _take_off(self, units: Decimal, at: int) -> None:
        """Off the last purchase from before the last share event, or an earlier one, without ever selling more than there is."""
        before = self.bars.days[self.grown[-1]] if self.grown else "9999"
        for number in sorted(self.round, key=lambda number: (self.buys[number].day < before, number), reverse=True):
            buy = self.buys[number]
            quantity = buy.quantity - units / self.bars.now(self.bars.place[buy.day])
            if quantity > 0:
                changed = [*self.buys[:number], replace(buy, quantity=quantity), *self.buys[number + 1:]]
                if self._enough(changed, at):
                    self.buys = changed
                    return
        raise _Refused("records")

    def _enough(self, buys: Sequence[Buy], until: int) -> bool:
        """Up to bar ``until`` nothing is sold that is not there; purchases come first on their day."""
        place, held = self.bars.place, ZERO
        moves = [(place[buy.day], 0, buy.quantity) for buy in buys] + [(place[sale.day], 1, -sale.quantity) for sale in self.sales]
        for at, _, quantity in sorted(moves):
            held += quantity * self.bars.now(at) if at <= until else ZERO
            if held < -TINY:
                return False
        return True
