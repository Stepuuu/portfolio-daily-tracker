"""我的规则: the parts of the check that only a standing rule needs. Numbers, days and codes, no texts for the reader.

``taken_over`` is where such a rule begins: with the shares he holds at the last close before its first session. ``before_purchase`` is what it
says to a purchase that is not made yet. ``two_rules`` tells what two rules, or two courses of one, do differently with the same trades."""
from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Collection, Dict, List, Optional, Set, Tuple

from backtesting.contracts import MarketData
from core.rule_check import papers, path
from core.rule_check.follow import RuleOnStock
from core.rule_check.model import Buy, Paper, Problem, Sale, StockResult, Stretch
from core.rule_check.money import counted


@dataclass(frozen=True)
class Standing:
    """The trades of one account as they were judged, up to the last bar: enough to go the same way again."""
    buys: Tuple[Buy, ...]
    sales: Tuple[Sale, ...]


@dataclass(frozen=True)
class Before:
    """Why the rule does not ask for a purchase in the next session.

    asks_sale   a sale is asked for and not made. ``day``: of the oldest decision
    late        the rule bought ``sessions`` before, on ``day``, and still holds the shares
    exit_true   it has no entry condition, and the exit conditions ``places`` are true at the last close, ``day``
    no_signal   no entry condition was true at the closes in time. The last one before was on ``day``, ``sessions`` before; None: there is none
    adding      it still holds some
    cooldown    it sold on ``day``, ``sessions`` before, and waits. 0 sessions: it sells at the open of that session
    sold_since  the entry condition was last true on ``day``. It held some then and has sold them since, or does at the next open"""
    code: str
    day: Optional[str] = None
    sessions: Optional[int] = None
    places: Tuple[int, ...] = ()             # in ``spec.conditions`` of the version of the last close


def before_purchase(result: Optional[StockResult], stock: RuleOnStock, account: str, shares: Decimal, day: str, within: int = 3) -> Optional[Before]:
    """What the standing rule of ``stock`` says to a purchase of ``shares`` on ``day``, the session after the last bar (loop design, 3.5). None:
    it asks for it, has no entry condition, or the shares only replace some that he sold and the rule still holds; also outside of the stretch
    and on a day whose bar is known, for which ``check_stock`` has the verdict once the purchase is among the trades.

    ``result``: the answer of ``check_stock`` for the trades up to the last bar, None when there are none."""
    course = stock.course
    if isinstance(course, Stretch) and (day < course.steps[0].first or course.until is not None and day > course.until) or day <= stock.days[-1]:
        return None
    own = result.standing.get(account) if result is not None else None
    told = path.before(stock, own.buys if own else (), own.sales if own else (), within, shares)
    if told is None:
        return None
    code, its_day, sessions, places = told
    return Before(code, day if sessions == 0 else its_day, sessions, places)


def taken_over(paper: Paper, accounts: Collection[str], first: str, market: MarketData) -> Paper:
    """The trades of ``accounts`` as a standing rule sees them that begins with the session ``first`` (loop design, 3.2).

    Every purchase of which something is left at the last close before it becomes a parcel of its own. It has no price: everything counts
    from that close. ``bought`` is the day of the real purchase, for the dividend tax; None when nobody knows it. The trades from before are
    gone, and with them what is wrong with them. Only shares the records cannot explain still withhold the stock. An account whose records
    begin later, with shares in it, is taken over at the close of that day.

    ``market`` may end before ``first``: then the shares are taken over at the last close there is, until the next one is known."""
    parcels: List[Buy] = []
    splits = {}
    eve = max((day for day in market.raw.index.strftime("%Y-%m-%d") if day < first), default=None)
    carried = {buy.id for buy, _ in papers.moves(paper.buys, paper.sales)}
    for account in dict.fromkeys(buy.account for buy in paper.buys if buy.account in accounts):
        held, splits[account] = papers.held_before(paper, account, first, market)
        for buy, quantity in held:
            bought = buy.bought if buy.taken else None if buy.price is None or buy.id in carried else buy.day
            parcels.append(Buy(buy.id, account, eve or buy.day, counted(quantity), None, None, taken=True, bought=bought))
    buys, sales = ([trade for trade in trades if trade.day >= first] for trades in (paper.buys, paper.sales))
    problem = paper.problem
    if problem is not None and problem.code == "moved":
        days = [buy.day for buy, source in papers.moves(buys, sales) if buy.account in accounts or source in accounts]
        problem = Problem("moved", {"day": min(days)}) if days else None
    return papers.Booked(
        **{name: getattr(paper, name) for name in ("key", "ticker", "name", "currency", "market")}, problem=problem, splits_of=splits,
        buys=(*parcels, *(replace(buy, taken=True) if buy.price is None else buy for buy in buys if buy.account in accounts)),
        sales=tuple(sale for sale in sales if sale.account in accounts),
        splits=tuple(sorted({split for own in splits.values() for split in own})))


@dataclass(frozen=True)
class Apart:
    """What two rules do differently with the trades of one stock (loop design, 3.8). ``money``: of every purchase of his for which they do
    something else, the first day of it, and how much more he would have by the second rule; in the currency of the stock."""
    sales: int = 0
    purchases: int = 0
    money: Tuple[Tuple[str, Decimal], ...] = ()
    asked: Tuple[int, int] = (0, 0)      # how many sales each of the two asks for,
    not_bought: Tuple[int, int] = (0, 0)     # ... and how many of his purchases it would not have made


def two_rules(old: StockResult, new: StockResult, account: Optional[str] = None, without: Collection[str] = ()) -> Apart:
    """``account``: only the trades of this one; ``without``: purchases one of the two could not be laid over.

    A sale is one of a day, a price and an account, whatever purchases it is for; what a rule buys is a purchase of his that it would have
    made, and when, or shares it buys back by itself. Of what only one of them does the larger number counts. Without the buying back there
    would be money between two rules that did nothing different."""
    first, second = (_deeds(result, account, without) for result in (old, new))
    made = sum(first.made.get(purchase) != second.made.get(purchase) for purchase in first.made.keys() | second.made.keys())
    money = []
    for purchase in {**first.does, **second.does, **first.money, **second.money}:
        more = first.money.get(purchase, ZERO) - second.money.get(purchase, ZERO)
        days = [deed[0] for deed in first.does.get(purchase, set()) ^ second.does.get(purchase, set())]
        if more or days:
            money.append((min(days, default=first.bought.get(purchase) or second.bought.get(purchase)), more))
    both = first, second
    return Apart(_unlike(first.sales, second.sales), made + _unlike(first.back, second.back), tuple(sorted(money)),
                 tuple(len(one.sales) for one in both), tuple(sum(day is None for day in one.made.values()) for one in both))


ZERO = Decimal(0)


class _Deeds:
    """What one rule does with his trades. ``does``: the same by the purchase of his it comes from; ``money``: what he has more than by it."""

    def __init__(self) -> None:
        self.sales: Set[tuple] = set()
        self.back: Set[tuple] = set()
        self.made: Dict[str, Optional[str]] = {}
        self.does: Dict[str, Set[tuple]] = {}
        self.money: Dict[str, Decimal] = {}
        self.bought: Dict[str, str] = {}

    def does_it(self, purchase: str, *deed: object) -> None:
        self.does.setdefault(purchase, set()).add(deed)


def _deeds(result: StockResult, account: Optional[str], without: Collection[str]) -> _Deeds:
    out = _Deeds()
    ours = {buy.id: buy for buy in result.paper.buys if account in (None, buy.account) and buy.id not in without}
    out.bought = {buy.id: buy.day for buy in ours.values()}

    def sells(buy: Buy, asked: object) -> None:
        if asked is not None and asked.day is not None:
            out.sales.add((buy.account, asked.day, asked.price))
            out.does_it(buy.id, asked.day, "sells", asked.price)

    def buys_back(buy: Buy, day: str, price: Decimal) -> None:
        out.back.add((buy.account, day, price))
        out.does_it(buy.id, day, "buys", price)
    for row in result.rows:
        if row.buy.id in ours:
            sells(row.buy, row.asked)
            if row.again is not None and row.again.by == "rule":
                buys_back(row.buy, row.again.day, row.again.price)
            if row.counted:
                out.money[row.buy.id] = out.money.get(row.buy.id, ZERO) + row.difference
    late = {}
    for row in result.bought:
        if row.buy.id in ours:
            late[row.buy.id] = row.rule.day if row.rule is not None else None
            out.money[row.buy.id] = out.money.get(row.buy.id, ZERO) + row.result
            for part in row.parts:
                sells(row.buy, part.asked)
                if part.kind == "rule":
                    buys_back(row.buy, part.day, part.side.price)
    for purchase, verdict in result.verdicts.items():
        if purchase in ours:
            day = late.get(purchase) if verdict == "late" else None if verdict == "not_asked" else ours[purchase].day
            out.made[purchase] = day
            out.does_it(purchase, day or ours[purchase].day, "makes" if day else "does not make", None)
    return out


def _unlike(first: Set[tuple], second: Set[tuple]) -> int:
    return max(len(first - second), len(second - first))
