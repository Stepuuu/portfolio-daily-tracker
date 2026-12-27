"""我的规则: the parts of the check that only a standing rule needs. Numbers, days and codes, no texts for the reader.

``taken_over`` is where such a rule begins: with the shares he holds at the last close before its first session. ``before_purchase`` is what it
says to a purchase that is not made yet."""
from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Collection, List, Optional, Tuple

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
