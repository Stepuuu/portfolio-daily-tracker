"""我的规则: what the rule asks for as it stands at the last close, and what is said of it (design 3.3 to 3.4).

    look_at(stocks, versions, told, held)      every request that is open, and what became of those the evenings spoke of before
    said(request, answers)                     whether a request is said, and why it is or is not (3.3a)
    deviations(stocks, versions, told, day)    his sales and purchases that differ from the rule and were not asked about yet (3.4)
    to_tell(state, told, day)                  the rows of ``my_rule_told`` that the evening of ``day`` leaves

``stocks`` are the results of ``core.rule_check.service``, one for each stock, cut at its last close; everything here follows from them, from
what was said and from what he answered. No clock, no file, no text: codes, days and numbers. ``day`` is always an evening, YYYY-MM-DD.

A request is all shares of one account and stock for which the rule asked at one close. Its name, the subject, is made of that day; a
correction of the ledger that moves the day leaves the name, and with it his answers."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field, replace
from datetime import date
from decimal import Decimal
from typing import Any, Dict, Iterable, List, Mapping, NamedTuple, Optional, Sequence, Tuple

from core.my_rule import starts
from core.my_rule.store import Answer, Told, Version
from core.portfolio_days import identity_of
from core.rule_check.model import Again, BuyRow, Problem, SaleRow
from core.rule_check.service import WITHIN, still_held
from core.texts import texts_of
from core.trade_review import SHORT_DAYS

ZERO = Decimal(0)
GONE = 3                                 # closes in a row without its reason after which a dismissed request can come back
FALLS = ('stop', 'trailing')
ON_PURPOSE = 'on_purpose'                # the answer that ends the reminder for this time


def subject(kind: str, *parts: str) -> str:
    text = json.dumps(list(parts), ensure_ascii=False, separators=(',', ':'))
    return f'{kind}:{hashlib.sha256(text.encode()).hexdigest()[:16]}'


# -- the requests ----------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Request:
    subject: str
    ticker: str
    account: str
    piece: Any                           # rule_check.service.Piece
    rows: Tuple[SaleRow, ...]
    parts: Tuple[Tuple[SaleRow, Decimal], ...]         # (row, shares) of each day and price at which it was to be sold, the most shares first;
                                         # without what he sold after the last bar
    closes: Tuple[Tuple[str, Decimal, bool], ...]      # (day, close, still asked for) from the decision on
    last_day: str
    halted: bool                         # the exchange was open after the last bar
    sold_part: bool                      # some of what was asked for is sold
    later_sale: bool                     # ... after the last bar
    told: Optional[Told] = None

    @property
    def row(self) -> SaleRow:
        """The one that is shown: day, price, reason and sessions are all its own."""
        return self.parts[0][0]

    @property
    def shares(self) -> Decimal:
        return sum((shares for _, shares in self.parts), ZERO)

    @property
    def decided(self) -> str:
        return self.row.asked.decided

    @property
    def rule(self) -> Mapping[str, Any]:
        return self.piece.rules[self.row.step]

    @property
    def sessions(self) -> Optional[int]:
        """Since the day on which it was to be sold; None: that is still to come."""
        return sessions_of(self.row)

    @property
    def in_time(self) -> bool:
        """As long as one part is."""
        return any(_in_time(sessions_of(row)) for row, _ in self.parts)

    @property
    def still(self) -> bool:
        """The reason of the decision holds at the last close."""
        return self.closes[-1][2] if self.closes else True

    @property
    def counted(self) -> bool:
        """The rule had asked for one of the purchases."""
        return any(row.counted for row in self.rows)

    @property
    def fresh(self) -> bool:
        """Decided at the last close, to be sold at the next open."""
        return self.row.asked.day is None and self.decided == self.last_day


def sessions_of(row: SaleRow) -> Optional[int]:
    return None if row.asked.day is None else row.sessions or 0


def _in_time(sessions: Optional[int]) -> bool:
    return sessions is None or sessions < WITHIN


class Kept(NamedTuple):
    """An open request of a stock nobody can judge now: as it was said last."""
    told: Told
    problem: Problem
    held: Decimal


class Over(NamedTuple):
    """A request the evenings spoke of that is not open any more. ``again``: the purchase by which the rule came back."""
    told: Told
    code: str                            # store.ENDS
    again: Optional[Again] = None


@dataclass
class Look:
    requests: List[Request] = field(default_factory=list)
    kept: List[Kept] = field(default_factory=list)
    over: List[Over] = field(default_factory=list)


def look_at(stocks: Iterable[Any], versions: Sequence[Version], told: Mapping[str, Told], held: Mapping[Tuple[str, str], Decimal]) -> Look:
    """``held``: the shares of the ledger by (identity of the listing, account)."""
    newest, found = versions[-1] if versions else None, Look()
    waiting: Dict[Tuple[str, str], List[Told]] = {}
    for row in told.values():
        if row.kind == 'ask' and row.ended is None:
            waiting.setdefault((identity_of(row.ticker), row.account), []).append(row)
    for stock in stocks:
        for account in dict.fromkeys(account for piece in stock.pieces for account in piece.accounts):
            key = (identity_of(stock.paper.ticker), account)
            if starts.under(newest, account, stock.paper.ticker):
                _account(found, stock, account, waiting.pop(key, []), told, held.get(key, ZERO), _in_use(versions, stock.paper, account))
    for (key, account), rows in waiting.items():
        for row in rows:
            there = held.get((key, account), ZERO) > 0
            found.over.append(Over(row, 'sold' if not there else 'corrected' if starts.under(newest, account, row.ticker) else 'out'))
    found.requests.sort(key=lambda request: (not request.in_time, -(request.sessions or 0), request.ticker, request.account, request.decided))
    return found


def _in_use(versions: Sequence[Version], paper: Any, account: str) -> Tuple[int, ...]:
    """The versions the account is under now without a stop in between; what an earlier one asked for is over."""
    courses = starts.courses(versions, paper.market, paper.ticker, (account,))
    return courses[-1].versions if courses and courses[-1].stretch.until is None else ()


def _account(found: Look, stock: Any, account: str, waiting: List[Told], told: Mapping[str, Told], held: Decimal, in_use: Tuple[int, ...]) -> None:
    pieces = [piece for piece in stock.pieces if account in piece.accounts]
    running = [piece for piece in pieces if piece.ends is None]
    problem = next((piece.result.problem for piece in running if piece.result.problem is not None), None)
    if problem is not None:
        for row in waiting:
            if held <= 0:
                found.over.append(Over(row, 'sold'))
            elif row.version_id is not None and row.version_id not in in_use:
                found.over.append(Over(row, 'out'))
            else:
                found.kept.append(Kept(row, problem, held))
        return
    groups: Dict[str, List[Tuple[Any, SaleRow]]] = {}
    for piece in running:
        for row in piece.result.rows:
            if row.buy.account == account and row.asked is not None and row.status in ('due', 'missed') and row.again is None:
                groups.setdefault(row.asked.decided, []).append((piece, row))
    rows = [found for piece in pieces for found in _sales_asked_for(piece, account)]
    named = _subjects(stock.paper.ticker, account, groups, waiting, told, {row.decided for row in rows})
    left = _after_the_sales(stock, account, running, [entry for group in groups.values() for entry in group])
    for decided in sorted(groups):
        part = any(row.decided == decided and row.followed for row in rows)
        request = _request(stock, account, groups[decided], named[decided], told, left, part)
        if request is not None:
            found.requests.append(request)
    taken = set(named.values())
    for row in waiting:
        if row.subject not in taken:
            since = any(sale.account == account and sale.day >= row.last_on for sale in stock.paper.sales)
            found.over.append(_over(row, rows, held, since))


def _after_the_sales(stock: Any, account: str, running: Sequence[Any], open_: Sequence[Tuple[Any, SaleRow]]) -> Dict[int, Decimal]:
    """{id of a row: its shares without those he sold after the last bar}. A sale goes to what is asked for in time first, the earliest day
    first, then to what is overdue, as when its close is known (``rule_check.path``)."""
    left = {id(row): row.actual.shares if row.counted else still_held(piece.result, row) for piece, row in open_}
    place = {buy.id: number for piece in running for number, buy in enumerate(piece.result.paper.buys)}
    for sale in sorted({trade.id: trade for piece in running for side, trade in piece.result.later if side == 'sell' and trade.account == account}.values(),
                       key=lambda trade: trade.day):
        units, passed = sale.quantity, _sessions_until(stock, sale.day)

        def turn(row: SaleRow) -> tuple:
            sessions = sessions_of(row)
            return not _in_time(None if sessions is None else sessions + passed), row.asked.day or '9999', place.get(row.buy.id, 0), row.asked.decided
        for row in sorted((row for _, row in open_), key=turn):
            gone = min(units, left[id(row)])
            left[id(row)] -= gone
            units -= gone
    return left


def _sessions_until(stock: Any, day: str) -> int:
    """How many sessions of the stock lie after its last bar, up to ``day``."""
    last, count = max(piece.result.last_day or '' for piece in stock.pieces), 0
    while last and day > last:
        count += day not in stock.sessions
        day = starts.evening_before(starts.MARKETS[stock.paper.market], day)
    return count


class _Asked(NamedTuple):
    """A sale the rule asked for, whatever became of it."""
    piece: Any
    decided: str
    followed: bool                       # he sold after the decision, in time or late
    again: Optional[Again]


def _sales_asked_for(piece: Any, account: str) -> Iterable[_Asked]:
    """Also of shares it had not asked him to buy: those he sold, and those the rule has bought since, stand in the row of the purchase."""
    for row in piece.result.rows:
        if row.buy.account == account and row.asked is not None:
            yield _Asked(piece, row.asked.decided, row.status in ('on_time', 'late'), row.again)
    for row in piece.result.bought:
        for part in row.parts:
            if row.buy.account == account and part.asked is not None and part.kind != 'held':
                back = Again('rule', None, part.day, part.side.price, None) if part.kind == 'rule' else None
                yield _Asked(piece, part.asked.decided, back is None and part.day > part.asked.decided, back)


def _subjects(ticker: str, account: str, groups: Mapping[str, Any], waiting: Sequence[Told], told: Mapping[str, Told], days: set) -> Dict[str, str]:
    """The name of each open request by its day. One the evenings did not speak of takes the name of the nearest one they did speak of
    and whose day is in the result no more; else it gets a new one."""
    names = {row.decided: row.subject for row in waiting if row.decided in groups}
    free = [row for row in waiting if row.decided not in days]
    for decided in sorted(set(groups) - set(names)):
        moved = min(free, key=lambda row: (abs((date.fromisoformat(row.decided) - date.fromisoformat(decided)).days), row.decided), default=None)
        if moved is not None:
            free.remove(moved)
            names[decided] = moved.subject
            continue
        names[decided] = subject_of(ticker, account, decided, told)
    return names


def subject_of(ticker: str, account: str, decided: str, told: Mapping[str, Told]) -> str:
    """The name the request of that day has or had; a new one when nobody spoke of it."""
    key = identity_of(ticker)
    known = [row for row in told.values() if row.kind == 'ask' and row.decided == decided and row.account == account and identity_of(row.ticker) == key]
    if known:
        return min(known, key=lambda row: row.ended is not None).subject
    name, number = subject('ask', account, ticker, decided), 1
    while name in told:                      # it was moved to another day since
        number += 1
        name = subject('ask', account, ticker, decided, str(number))
    return name


def _request(stock: Any, account: str, group: List[Tuple[Any, SaleRow]], name: str, told: Mapping[str, Told], left: Mapping[int, Decimal],
             part: bool) -> Optional[Request]:
    """None when everything of it was sold after the last bar. ``left``: that of ``_after_the_sales``."""
    piece, together = group[0][0], {}
    for _, row in group:
        together.setdefault((row.asked.day, row.asked.price, row.asked.reason, row.asked.anchor), []).append(row)
    parts = [(rows[0], sum((left[id(row)] for row in rows), ZERO)) for rows in together.values()]
    parts = sorted((entry for entry in parts if entry[1] > 0), key=lambda entry: entry[1], reverse=True)
    if not parts:
        return None
    rows = [row for row, _ in parts]
    closes = tuple((days[0][0], days[0][1], any(still for _, _, still in days)) for days in zip(*(row.asked.closes for row in rows if row.asked.closes)))
    off = any(left[id(row)] < (row.actual.shares if row.counted else still_held(piece.result, row)) for _, row in group)
    return Request(name, stock.paper.ticker, account, piece, tuple(row for _, row in group), tuple(parts), closes, piece.result.last_day,
                   bool(stock.sessions), part or off, off, told.get(name))


def _over(row: Told, rows: Sequence[_Asked], held: Decimal, sold_since: bool) -> Over:
    """What became of a request of a stock that can be judged. ``sold_since``: he has sold some since it was said last. A sale in time
    can change what the rule had done in the days before it, and that is no correction."""
    own = [found for found in rows if found.decided == row.decided]
    back = next((found.again for found in own if found.again is not None and found.again.by == 'rule'), None)
    if back is not None:
        return Over(row, 'back', back)
    if own and all(found.piece.ends is not None for found in own):
        return Over(row, 'out')
    return Over(row, 'sold' if own or held <= 0 or sold_since else 'corrected')


# -- what is said ----------------------------------------------------------------------------------------

class Speaks(NamedTuple):
    """A dismissed request that is said again: since the answer of ``on``."""
    on: str                              # when he answered, with its zone
    kind: str                            # fallen, true_again, later
    pct: Optional[Decimal] = None        # fallen: by how much, from the close he saw


def standing(answers: Sequence[Answer]) -> List[Answer]:
    """His answers since he last took one back."""
    kept: List[Answer] = []
    for answer in answers:
        kept = [*kept, answer] if answer.code is not None else []
    return kept


def said(request: Request, answers: Sequence[Answer]) -> Tuple[bool, Optional[str], Optional[Speaks]]:
    """(it is said, why it is not: "on_purpose" or "not_true", why it speaks again after 想好了)."""
    true, given = request.in_time or request.still, standing(answers)
    again = None
    if given and given[-1].code == ON_PURPOSE:
        again = _wakes(request, given[-1])
        if again is None:
            return False, ON_PURPOSE, None
    return (True, None, again) if true else (False, 'not_true', None)


def _wakes(request: Request, answer: Answer) -> Optional[Speaks]:
    """The first close after the one he saw at which the request speaks again."""
    seen = answer.about.get('to') or answer.said_at[:10]
    base = next((close for day, close, _ in reversed(request.closes) if day <= seen), None)
    if base is None:
        base = Decimal(str(answer.about['close'])) if answer.about.get('close') else None
    later = [found for found in request.closes if found[0] > seen]
    reason, gone, run, spoke = request.row.asked.reason, False, 0, None
    for number, (_, close, still) in enumerate(later, 1):
        if still and gone:
            spoke = Speaks(answer.said_at, 'true_again')
        elif still and reason in FALLS and base and _fallen(base, close) >= Decimal(str(request.rule[f'{reason}_pct'])):
            now = _fallen(base, later[-1][1])
            spoke = Speaks(answer.said_at, 'fallen', max(now, _fallen(base, close)))
        elif still and reason in ('signal', 'max_hold') and number >= SHORT_DAYS:
            spoke = Speaks(answer.said_at, 'later')
        if spoke is not None:
            return spoke
        run = 0 if still else run + 1
        gone = gone or run >= GONE
    return None


def _fallen(base: Decimal, close: Decimal) -> Decimal:
    return 100 * (1 - close / base)


# -- departures of the day -------------------------------------------------------------------------------

@dataclass(frozen=True)
class Deviation:
    subject: str
    kind: str                            # sale, buy
    piece: Any
    rows: Tuple[Any, ...]                # SaleRow of one sale of his, or one BuyRow
    trade: str                           # the id of the booked trade
    day: str
    shares: Decimal
    price: Optional[Decimal]

    @property
    def account(self) -> str:
        return self.rows[0].buy.account


def deviations(stocks: Iterable[Any], versions: Sequence[Version], told: Mapping[str, Told], day: Optional[str]) -> List[Deviation]:
    """The newest first, without those from before a stop. ``day``: the newest evening that spoke: what it said for the first time still stands."""
    newest, found = versions[-1] if versions else None, {}
    for stock in stocks:
        for piece in stock.pieces:
            for deviation in _of(piece):
                known = told.get(deviation.subject)
                if (known is None or known.first_on == day) and starts.under(newest, deviation.account, stock.paper.ticker) \
                        and {*piece.versions} & {*_in_use(versions, stock.paper, deviation.account)}:
                    found.setdefault(deviation.subject, deviation)
    return sorted(found.values(), key=lambda one: (one.day, one.piece.paper.ticker, one.trade), reverse=True)


def _of(piece: Any) -> Iterable[Deviation]:
    early: Dict[str, List[SaleRow]] = {}
    for row in piece.result.rows:
        if row.counted and row.status == 'early':
            early.setdefault(row.sale_id, []).append(row)
    for sale, rows in early.items():
        yield Deviation(subject('sale', sale), 'sale', piece, tuple(rows), sale, rows[0].day, sum((row.actual.shares for row in rows), ZERO), rows[0].actual.price)
    for row in piece.result.bought:
        yield _purchase(piece, row)


def _purchase(piece: Any, row: BuyRow) -> Deviation:
    return Deviation(subject('buy', row.buy.id), 'buy', piece, (row,), row.buy.id, row.buy.day, row.shares, row.buy.price)


def asks_sale(deviation: Deviation, requests: Iterable[Request]) -> Optional[Request]:
    """The request that was made at the same close as the evening asks about the purchase: one line for both."""
    if deviation.kind != 'buy':
        return None
    return next((request for request in requests if request.fresh and request.account == deviation.account
                 and any(row.buy.id == deviation.trade for row in request.rows)), None)


# -- what an evening leaves ------------------------------------------------------------------------------

def to_tell(state: Mapping[str, Any], told: Mapping[str, Told], day: str) -> List[Told]:
    """What the evening of ``day`` writes down of the state it showed. ``state`` is that of ``service.state``; of a plain dictionary with the
    same keys only what stands in the answer is known: neither the departures behind ``news_more`` nor why a request is gone."""
    rows: Dict[str, Told] = {}
    sales = [item['sale'] for item in state['news'] if item.get('sale')]
    for request in [*state['requests'], *sales]:
        rows[request['id']] = _spoken(request, told.get(request['id']), day)
    for request in state['quiet']:
        rows[request['id']] = _resting(request, told.get(request['id']), day)
    for item in getattr(state, 'untold', state['news']):
        if item['id'] not in told:
            rows[item['id']] = Told(item['id'], item['account'], item['ticker'], item['day'], day, day)
    rows.update(_stocks(state, told, day))
    over = getattr(state, 'over', None)
    if over is None:
        over = {name: 'sold' for name, row in told.items() if row.kind == 'ask' and row.ended is None and name not in rows}
    rows.update({name: replace(told[name], ended=code, ended_on=day) for name, code in over.items() if name in told})
    return [row for name, row in rows.items() if told.get(name) != row]


def _spoken(request: Mapping[str, Any], known: Optional[Told], day: str) -> Told:
    known = known if known is not None and known.ended is None else None
    first = day if known is None else known.first_on
    if request['problem'] is not None and known is not None:          # as last said: that stays what was said
        return replace(known, last_on=day)
    return Told(request['id'], request['account'], request['ticker'], request['decided'], first, day, request['version'], _to_keep(request))


def _resting(request: Mapping[str, Any], known: Optional[Told], day: str) -> Told:
    known = known if known is not None and known.ended is None else None
    if known is None:
        known = Told(request['id'], request['account'], request['ticker'], request['decided'], day, day, request['version'], _to_keep(request))
    if request['problem'] is None:
        known = replace(known, decided=request['decided'], version_id=request['version'])
    return replace(known, rested_on=known.rested_on or day) if request['why'] == 'not_true' else known


def _to_keep(request: Mapping[str, Any]) -> Dict[str, Any]:
    """A request as it was shown, with what is needed to say it in English again; without what belongs to the moment."""
    shown = {key: value for key, value in request.items() if key not in ('options', 'answers', 'again', 'problem', 'later_sale', 'new', 'why', 'texts')}
    return {**shown, 'texts': texts_of(shown)}


def _stocks(state: Mapping[str, Any], told: Mapping[str, Told], day: str) -> Dict[str, Told]:
    """Stocks without a verdict or without a price, from the first evening on that names them, and those that have one again."""
    now = {stock_subject(item['account'], item['ticker']): (item, 'problem', item['last_day'] or day, item['reason']) for item in state['unwatched']}
    now.update({stock_subject(item['account'], item['ticker']): (item, 'no_price', item['day'], item['text']) for item in getattr(state, 'without_price', ())})
    rows = {}
    for name, (item, code, since, reason) in now.items():
        known = told.get(name)
        same = known is not None and known.ended is None and known.last_said.get('code') == code
        rows[name] = Told(name, item['account'], item['ticker'], known.decided if same else since, known.first_on if same else day, day,
                          last_said={'code': code, 'reason': str(reason)})
    end = 'out' if state['versions'] and state['versions'][0]['stopped'] else 'again'
    rows.update({name: replace(row, ended=end, ended_on=day) for name, row in told.items()
                 if row.kind == 'stock' and row.ended is None and name not in now})
    return rows


def stock_subject(account: str, ticker: str) -> str:
    return subject('stock', account, ticker)
