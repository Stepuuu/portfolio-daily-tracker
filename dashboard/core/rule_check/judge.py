"""按规则对账: one stock under one rule or under the versions of a standing rule, all its accounts. The first way gives the rows, the second has
to agree, or the stock is withheld."""
from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from typing import Dict, Iterable, List, Mapping, Optional, Sequence, Tuple, Union

from backtesting.contracts import MarketData
from core.rule_check import papers
from core.rule_check.course import Standing
from core.rule_check.follow import RuleOnStock, warmup_of
from core.rule_check.model import Buy, NotBought, Paper, Problem, Sale, Side, StockResult, Stretch
from core.rule_check.money import CENT, ZERO, FeeBook, exactly
from core.rule_check.path import Walk, walk
from core.rule_check.proof import Books, verify, went_on

ROUNDING = Decimal("0.02")           # what rounding every printed part of one row to the cent can add up to
SAME_SHARES = Decimal("1e-4")        # units
SAME_PRICE = Decimal("1e-6")         # after some ex-dates, worked out with floats on one side


def check_stock(market: MarketData, rule: Union[Mapping, Stretch], paper: Paper, profiles: Mapping[str, Mapping], *, within: int = 3) -> StockResult:
    """What the rule asked for beside what he did with one stock, over the whole history. ``profiles``: the fees of each account
    (``core.account_profiles``); ``within``: sessions in which a sale or a purchase is on time.

    With a ``Stretch`` the answer is that of a standing rule: ``paper`` is what ``course.taken_over`` made of the trades, and the accounts
    in it are all under these versions. A stretch that has ended is worked out up to its last session. Give the bars and the trades after it
    too: they decide nothing.

    Two programs work it out. When they do not agree on every sum and on every word, nothing is given but the problem ``two_ways``."""
    stock = RuleOnStock(market, rule, paper.market)
    market, course = stock.market, stock.course
    own = papers.ended(paper, stock.days[-1], stock.beyond) if market is not stock.beyond else paper
    problem = own.problem or papers.problem_of(own, market, _needs(course))
    result = StockResult(paper, problem, last_day=stock.days[-1], last_close=stock.closes[-1])
    if problem is not None:
        return result
    accounts = papers.fitted(own, market)
    with exactly():
        walks = {}
        for account, own in accounts.items():
            profile = profiles.get(account)
            known = all(trade.fee is not None for trade in (*own.buys, *own.sales) if trade.price is not None)
            after, again = _after_the_end(paper, account, stock)
            found = walk(stock, own.buys, own.sales, within, FeeBook(profile, paper.ticker, market.facts, paper.market, known), after, again)
            books = Books(stock.beyond, course, profile, market_word=paper.market)
            if not _agree(stock, found, own, books, within, known, after) or again is not None and not _went_on_the_same(found, went_on(books, again)):
                return replace(result, problem=Problem("two_ways"))
            walks[account] = found
        if accounts and not _same_sales(stock, books):
            return replace(result, problem=Problem("two_ways"))
        offered = _rights_of_the_rule(market, stock, walks.values())
        if offered is not None:
            return replace(result, problem=Problem("rights", {"day": offered}))
        return _together(result, stock, accounts, walks, _later(paper, stock), within)


def _after_the_end(paper: Paper, account: str, stock: RuleOnStock) -> Tuple[List[Sale], Optional[List[Buy]]]:
    """What the account sells and what it buys after the end of a stretch. The purchases are None, and it is not said how its sales in time went
    on, for a plain rule and when a purchase does not fit its bar."""
    sales, buys = ([trade for trade in trades if trade.account == account and trade.day > stock.days[-1]] for trades in (paper.sales, paper.buys))
    if not isinstance(stock.course, Stretch):
        return [], None
    if stock.market is stock.beyond:
        return [], []                        # it goes on: what comes after the last bar is ``later``
    buys = [buy for buy in buys if buy.price is not None]
    return sales, buys if papers.on_their_days(buys, stock.beyond) else None


def _later(paper: Paper, stock: RuleOnStock) -> Tuple[Tuple[str, object], ...]:
    """The trades after the last bar, but for those after the end of a stretch."""
    until = stock.course.until if isinstance(stock.course, Stretch) else None
    return tuple(entry for entry in papers.later(paper, stock.beyond) if until is None or entry[1].day <= until)


def _needs(course: Union[Mapping, Stretch]) -> List[Tuple[str, int]]:
    """[(first session, bars to be read before it)] of every version; a plain rule begins with the first trade."""
    return [(step.first, warmup_of(step.rule)) for step in course.steps] if isinstance(course, Stretch) else [("", warmup_of(course))]


def _rights_of_the_rule(market: MarketData, stock: RuleOnStock, walks: Iterable[Walk]) -> Optional[str]:
    """A rights issue while the rule held shares: nobody knows whether it would have taken part."""
    held = [any(day) for day in zip(*(walk.held_by_rule for walk in walks))]
    for action in market.actions:
        evening = sum(day < action.ex_date for day in stock.days) - 1
        if action.rights_ratio and held and evening >= 0 and held[evening]:
            return action.ex_date
    return None


def _together(result: StockResult, stock: RuleOnStock, accounts: Mapping[str, papers.Account], walks: Mapping[str, Walk],
              later: Tuple[Tuple[str, object], ...], within: int) -> StockResult:
    """All accounts in one answer, with every purchase as it was booked."""
    booked = {buy.id: buy for buy in result.paper.buys}

    def as_booked(buy: Buy) -> Buy:
        return replace(buy, quantity=booked[buy.id].quantity)
    judged = [found for found in walks.values() if found.rows or found.holding or found.verdicts]
    return replace(
        result, rows=tuple(replace(row, buy=as_booked(row.buy)) for found in walks.values() for row in found.rows),
        bought=tuple(replace(row, buy=as_booked(row.buy)) for found in walks.values() for row in found.bought),
        not_bought=tuple(_not_bought_anywhere(stock, accounts, walks, within)),
        verdicts={purchase: verdict for found in walks.values() for purchase, verdict in found.verdicts.items()},
        holding=tuple(purchase for found in walks.values() for purchase in found.holding),
        refused=tuple(found.refused for found in walks.values() if found.refused is not None), later=later,
        without_fees=tuple(account for account, own in accounts.items()
                           if any(trade.fee is None for trade in (*own.buys, *own.sales) if trade.price is not None)),
        checked=len(judged), standing={account: Standing(own.buys, own.sales) for account, own in accounts.items()})


def _not_bought_anywhere(stock: RuleOnStock, accounts: Mapping[str, papers.Account], walks: Mapping[str, Walk], within: int) -> List[NotBought]:
    """Without the signals he followed in time in another account."""
    out = []
    for account, found in walks.items():
        elsewhere = [stock.place[buy.day] for other, own in accounts.items() if other != account for buy in own.buys if buy.price is not None]
        for signal in found.not_bought:
            at = stock.place[signal.signal]
            if not any(at <= bar <= at + within for bar in elsewhere):
                out.append(replace(signal, account=account))
    return out


# -- do the two ways agree? --------------------------------------------------------------------------------------------

def _agree(stock: RuleOnStock, found: Walk, own: papers.Account, books: Books, within: int, known: bool, after: Sequence[Sale]) -> bool:
    difference, words = verify(books, own.buys, own.sales, within, fees=known, after=after)
    lines = len(found.rows) + sum(max(1, len(row.parts)) for row in found.bought)
    return (abs(in_the_books(found) - difference) <= ROUNDING * max(1, lines) and _same_words(found.said, words) and _every_sale_once(found, own.sales)
            and _same_payments(stock, found, books) and _same_closing_fees(found, books, known))


def _same_sales(stock: RuleOnStock, books: Books) -> bool:
    """Every sale the rule asks for: when, at what price, why, and the price a stop, a target or a trailing line counts from. The sums and the
    words do not know all of it: a signal he did not follow has no money, and of two lines at one price either could be the reason."""
    for (at, price, levels), asked in stock.answers.items():
        decided, sold, at_price = books.exit(at, price, at_open=price is None, levels=levels)
        reason, basis = books.reason(at, price, levels)
        day = None if at_price is None else stock.days[sold]
        if (stock.days[decided], day, at_price, reason) != (asked.decided, asked.day, asked.price, asked.reason):
            return False
        if asked.anchor is not None and abs(basis - asked.anchor) > SAME_PRICE:
            return False
    return True


def in_the_books(found: Walk) -> Decimal:
    """The sum of all rows and purchases as two cash books have it: without dividend tax, and unsold shares at the plain last close."""
    def put_back(side: Side) -> Decimal:
        return side.net + (side.tax or ZERO) + ((side.fee or ZERO) if side.day is None else ZERO)
    out = sum((put_back(row.actual) - put_back(row.rule) for row in found.rows if row.counted), ZERO)
    for row in found.bought:
        out += row.result if row.rule is not None else -row.cost + sum(
            (part.side.net if part.kind == "rule" else put_back(part.side) for part in row.parts), ZERO)
    return out


def _every_sale_once(found: Walk, sales: Sequence[Sale]) -> bool:
    """All shares of each sale are in a row, in a purchase that was not asked for, or set aside with a beginning."""
    seen = dict(found.left_out)
    halves = [(row.sale_id, row.actual) for row in found.rows if row.counted and row.sale_id is not None]
    halves += [(part.event_id, part.side) for row in found.bought for part in row.parts if part.kind == "sold"]
    for sale, side in halves:
        seen[sale] = seen.get(sale, ZERO) + side.shares
    return all(abs(seen.get(sale.id, ZERO) - sale.quantity) < SAME_SHARES for sale in sales)


def _same_words(first: Mapping[str, Mapping[str, Decimal]], second: Mapping[str, Mapping[str, Decimal]]) -> bool:
    """Every booked trade is called the same, with the same number of shares for each word."""
    def flat(words: Mapping[str, Mapping[str, Decimal]]) -> Dict[Tuple[str, str], Decimal]:
        return {(trade, word): units for trade, own in words.items() for word, units in own.items()}
    one, other = flat(first), flat(second)
    return one.keys() == other.keys() and all(abs(units - other[key]) < SAME_SHARES for key, units in one.items())


def _went_on_the_same(found: Walk, second: Mapping[Tuple[str, str], Sequence[Decimal]]) -> bool:
    """The sales in time end on the same days, with the same shares and the same money: each part has a side more than a row to be rounded."""
    return found.went_on.keys() == second.keys() and all(
        abs(units - second[key][0]) < SAME_SHARES and abs(money - second[key][1]) <= ROUNDING * (parts + 1)
        for key, (units, money, parts) in found.went_on.items())


def _same_payments(stock: RuleOnStock, found: Walk, books: Books) -> bool:
    """Dividends and tax of every half, before equal rows were joined. A half that goes on holding pays its tax when it sells."""
    for half in found.halves:
        dividends, tax = books.side(half.bought, half.since, half.at, half.units)
        if abs(dividends - half.dividends) > CENT or half.order is not None and abs(tax - half.tax) > CENT:
            return False
    for row in found.bought:
        if row.rule is not None:
            since, until = stock.place[row.rule.day], stock.place[row.buy.day]
            if abs(books.side(row.rule.day, since, until, row.shares * stock.shares_now(until))[0] - row.rule.dividends) > CENT:
                return False
    return True


def _same_closing_fees(found: Walk, books: Books, known: bool) -> bool:
    return not known or all(abs(books.fees.total("sell", order.units, order.price, books.days[-1]) - order.fee) <= CENT for order in found.closing)
