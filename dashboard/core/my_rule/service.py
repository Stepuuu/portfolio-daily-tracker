"""我的规则: the answers of ``/api/my-rule``. One rule that he chose watches what he holds, after every close.

    state(clock, evening=None)               what the rule asks for as it stands, what differs from it and was not asked about yet, what
                                             cannot be watched: GET ''. The evening run asks the same and gives its own day as ``evening``
    month(clock, of)                         how often he did and did not do as the rule asked in a month, for the notification
    preview(rule_id, left_out, clock)        what a choice would mean, before it is made: GET /preview
    choose(rule_id, left_out, token, clock)  the choice: POST ''
    stop(token, clock)                       停用: POST /stop
    answer(subject, code, clock)             why he did it: POST /answers
    purchase(proposal_id, clock)             what the rule says to the purchases of a booking he is about to confirm: GET /purchase
    why(account, clock)                      his answers beside the rows of 按规则对账, and what the evenings said: GET /why

Every figure comes from ``core.rule_check.service``, with the same bars and the same memory as the page 按规则对账, so that the evening and the
report cannot say different things. A reading writes nothing and downloads nothing; ``update`` names the prices that are missing.

Amounts, prices and shares are decimal strings, None is unknown. The shapes are those of ``dashboard/frontend/tests/fixtures/myRule.json``."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from functools import cached_property
from itertools import takewhile
from typing import Any, Dict, Iterable, Iterator, List, Mapping, NamedTuple, Optional, Sequence, Tuple

from backtesting import storage
from backtesting.data.repository import last_settled_session
from backtesting.strategies import library
from backtesting.strategies.spec import compact_spec
from core import trade_review
from core.ledger import LedgerUnavailable, portfolio_directory, read_only_connection
from core.market import names
from core.market.calendar import SHANGHAI, SessionClock
from core.market.instruments import parse
from core.market.today import exact, money, plain
from core.my_rule import cases, look, starts, store, words
from core.my_rule.store import Answer, Told, Version
from core.portfolio_days import QUANTITY_TOLERANCE, identity_of
from core.rule_check import service as check
from core.rule_check import words as check_words
from core.rule_check.follow import RuleOnStock
from core.rule_check.model import Buy, Paper
from core.texts import with_texts

ZERO = Decimal(0)
MOST_NEWS = 3                            # departures asked about at once
MOST_LINES = 3                           # ... and purchases of one booking with a line
BACK = 60                                # sessions: "假如 60 个交易日前就定了它"
RECENTLY = 30                            # days in which another change or a stop is worth a word
FOLLOWED_FOR = timedelta(days=45)        # a stock he sold keeps its prices up to date for so long: 20 sessions and some


class Unknown(LookupError):
    """404: there is no such thing now; ``reason`` is a text to show, as in the two below."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


class Conflict(RuntimeError):
    """409: what he saw is not so any more."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


class Refused(ValueError):
    """422"""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


class State(dict):
    """The answer of GET /api/my-rule. The evening run needs a little more than a page: ``untold``, all departures nobody was asked about yet;
    ``over``, {subject: store.ENDS} of the requests that are gone; ``without_price``, stocks without a price of the last session;
    ``last_days``, {id of a request: the last close it rests on}."""

    untold: List[dict] = []
    over: Dict[str, str] = {}
    without_price: List[dict] = []
    last_days: Dict[str, Optional[str]] = {}


class LeftOut(NamedTuple):
    accounts: Tuple[str, ...] = ()
    tickers: Tuple[str, ...] = ()

    def takes(self, account: str, ticker: str) -> bool:
        return account not in self.accounts and identity_of(ticker) not in map(identity_of, self.tickers)

    def same_as(self, version: Version) -> bool:
        return (set(self.accounts), set(map(identity_of, self.tickers))) == (set(version.accounts_out), set(map(identity_of, version.tickers_out)))


@dataclass(frozen=True)
class Holding:
    paper: Paper
    account: str
    shares: Decimal

    @property
    def ticker(self) -> str:
        return self.paper.ticker


# -- everything one answer rests on ------------------------------------------------------------------------

class _Desk:
    """What is stored, what is booked and what the rule makes of it, each read once and only when it is asked for."""

    def __init__(self, clock: SessionClock, evening: Optional[str] = None):
        self.clock, self.today = clock, clock.local_date().isoformat()
        self.versions, self.told, self.answers = store.versions(), store.told(), store.answers()
        self.looked = _looked()
        #: The newest evening that spoke: what it said for the first time still stands.
        self.evening = evening or (self.looked[0] if self.looked is not None else max((row.last_on for row in self.told.values()), default=None))

    @property
    def newest(self) -> Optional[Version]:
        return self.versions[-1] if self.versions else None

    @property
    def watching(self) -> bool:
        return self.newest is not None and not self.newest.stopped

    @cached_property
    def records(self) -> trade_review.Records:
        return trade_review.load_records(self.today)

    @cached_property
    def papers(self) -> Dict[str, Paper]:
        return {paper.key: paper for paper in check.papers(self.records)}

    @cached_property
    def holdings(self) -> List[Holding]:
        """The listed stocks of all accounts, as the ledger has them now."""
        found = [Holding(self.papers[line.key], line.account, line.now) for line in self.records.lines
                 if line.now is not None and line.now > QUANTITY_TOLERANCE and line.key in self.papers]
        return sorted(found, key=lambda one: (one.ticker, one.account))

    @cached_property
    def held(self) -> Dict[Tuple[str, str], Decimal]:
        return {(identity_of(one.ticker), one.account): one.shares for one in self.holdings}

    @cached_property
    def stocks(self) -> List[Any]:
        rule = check.mine()
        return check.results(rule, self.records, self.clock) if rule is not None else []

    @cached_property
    def look(self) -> look.Look:
        return look.look_at(self.stocks if self.watching else [], self.versions, self.told, self.held)

    def running(self, one: Holding) -> Tuple[Optional[Any], List[Any]]:
        """(the stock, its results under the rule in force) of a holding; more than one piece only when nobody could work it out."""
        stock = next((stock for stock in self.stocks if stock.paper.key == one.paper.key), None)
        return stock, [piece for piece in stock.pieces if one.account in piece.accounts and piece.ends is None] if stock is not None else []

    def problem_of(self, one: Holding) -> Optional[str]:
        """Why it cannot be watched; None when it can."""
        return next((check_words.problem(piece.result.problem) for piece in self.running(one)[1] if piece.result.problem is not None), None)

    @cached_property
    def names(self) -> Dict[str, str]:
        rows = [{'ticker': paper.ticker, 'name': paper.name} for paper in self.papers.values()]
        names.name_rows(rows)
        return {row['ticker']: row['name'] for row in rows}

    def name(self, ticker: str, else_: Optional[str] = None) -> str:
        return self.names.get(ticker) or else_ or ticker

    def called(self, ticker: str, else_: Optional[str] = None) -> str:
        """In a sentence: a stock without a name is its number alone, as on the pages."""
        name = self.name(ticker, else_)
        return name.partition(':')[2] or name if name == ticker else name

    def day(self, text: str) -> str:
        return words.day(text, self.today)

    def given(self, subject: str) -> List[Answer]:
        return self.answers.get(subject, [])

    def answers_of(self, kind: str, subject: str) -> List[dict]:
        return [{'code': one.code, 'label': words.label(kind, one.code), 'on': _day_of(one.said_at)} for one in look.standing(self.given(subject))]

    def expected(self, market: str) -> Optional[str]:
        """The last session whose close is final."""
        code = starts.MARKETS[market]
        if storage.demo_mode():
            return max((stock.pieces[-1].result.last_day for stock in self.stocks if stock.pieces and stock.paper.market == market
                        and stock.pieces[-1].result.last_day), default=None)
        found = last_settled_session(code, self.clock.local_date(code), self.clock.now())
        return None if found is None else found.strftime('%Y-%m-%d')


def _day_of(moment: str) -> str:
    return datetime.fromisoformat(moment).astimezone(SHANGHAI).date().isoformat()


def _looked() -> Optional[Tuple[str, str]]:
    """(evening, time) of the newest look of the evening run."""
    from core.my_rule import evening
    return evening.looked()


# -- the state -------------------------------------------------------------------------------------------

def state(clock: SessionClock, evening: Optional[str] = None) -> State:
    """The ``GET /api/my-rule`` payload. trade_review.ReviewUnavailable when the records cannot be read just now. ``evening``: the day of the
    run that asks (YYYY-MM-DD); what an earlier evening said once is then over."""
    return _state(_Desk(clock, evening))


def _state(desk: _Desk) -> State:
    rule, coming = _in_force(desk)
    out = State({'rule': None if rule is None else _version(rule, text=True), 'next': None if coming is None else _version(coming, text=True),
                 'versions': _versions(desk.versions), 'spans': _spans(desk), 'holdings': {'under': 0, 'left_out': 0}, 'closes': [], 'requests': [], 'quiet': [], 'news': [],
                 'news_more': 0, 'notes': [], 'unwatched': [], 'asks': [], 'checked_at': desk.looked[1] if desk.looked is not None else None, 'update': None})
    out.over = {one.told.subject: one.code for one in desk.look.over} if desk.versions else {}
    if not desk.watching:
        return out
    held = [one for one in desk.holdings if starts.under(desk.newest, one.account, one.ticker)]
    stocks = {identity_of(one.ticker) for one in held}
    out['holdings'] = {'under': len(stocks), 'left_out': len({identity_of(one.ticker) for one in desk.holdings} - stocks)}
    _what_is_asked(desk, out)
    _what_cannot_be_watched(desk, held, out)
    out['notes'] = [*_said_once(desk, out), *out['notes']]
    out['closes'] = _closes(desk, held)
    out['update'] = _update(desk, stocks)
    return out


def _in_force(desk: _Desk) -> Tuple[Optional[Version], Optional[Version]]:
    """(the rule in force in at least one market, the one that was confirmed and has not begun in every market). While another version
    waits, the first is the one before it. A rule that was stopped is over at once: nothing is said of it any more."""
    if not desk.watching:
        return None, None
    running = starts.in_force(desk.versions, desk.clock)
    if not running:
        return None, desk.newest
    older = [version for version in running if version.id != desk.newest.id]
    return (older[-1], desk.newest) if older else (desk.newest, None)


def _version(version: Version, text: bool = False) -> dict:
    """``text``: with the rule itself, from which the page makes a file when there is none."""
    return {'id': version.id, 'name': check_words.name_of(version.name, version.rule), 'sentence': check_words.sentence(version.rule),
            'origin': version.origin, 'source': version.source,
            'starts': dict(version.starts), 'confirmed_at': version.confirmed_at,
            'left_out': {'accounts': list(version.accounts_out), 'tickers': list(version.tickers_out)}, 'judges_entry': check_words.judges_entry(version.rule),
            **({'rule': compact_spec(version.rule)} if text else {})}


def _versions(versions: Sequence[Version]) -> List[dict]:
    """The newest first. A stop has the words of the rule that was stopped."""
    out, last = [], None
    for version in versions:
        last = version if not version.stopped else last
        out.append({'id': version.id, 'name': last and check_words.name_of(last.name, last.rule), 'sentence': last and check_words.sentence(last.rule),
                    'starts': dict(version.starts), 'confirmed_at': version.confirmed_at, 'stopped': version.stopped})
    return out[::-1]


def _spans(desk: _Desk) -> List[dict]:
    """From when to when a rule was in use without a stop, in the markets of his stocks; ``until`` None: it still is."""
    if not desk.versions:
        return []
    return [{'from': first, 'until': last} for first, last in starts.spans(desk.versions, {paper.market for paper in desk.papers.values()})]


# -- requests

def _what_is_asked(desk: _Desk, out: State) -> None:
    """Requests that are said and those that rest, and the departures. A purchase nobody asked for, to be sold at once, is one line and not two."""
    found = look.deviations(desk.stocks, desk.versions, desk.told, desk.evening)
    told = {one.subject: look.said(one, desk.given(one.subject)) for one in desk.look.requests}
    said = [one for one in desk.look.requests if told[one.subject][0]]
    shown = [(one, look.asks_sale(one, said)) for one in found[:MOST_NEWS]]
    asked = {one.trade for one, sale in shown if sale is not None}
    hidden = {sale.subject for _, sale in shown if sale is not None and {row.buy.id for row in sale.rows} <= asked}
    requests = {one.subject: _request(desk, one, told[one.subject][2], loud=told[one.subject][0]) for one in desk.look.requests}
    kept = [(_kept(desk, one), _why_quiet(desk, one)) for one in desk.look.kept]
    spoken = sorted([*(requests[one.subject] for one in said), *(request for request, quiet in kept if quiet is None)], key=_order)
    out['requests'] = [request for request in spoken if request['id'] not in hidden]
    out['quiet'] = [*({**requests[name], 'why': why} for name, (loud, why, _) in told.items() if not loud),
                    *({**request, 'why': quiet} for request, quiet in kept if quiet is not None)]
    out['news'] = [_deviation(desk, one, None if sale is None else requests[sale.subject]) for one, sale in shown]
    out['news_more'] = len(found) - len(shown)
    out['asks'] = list(dict.fromkeys(request['name'] for request in spoken))
    out.untold = [{'id': one.subject, 'account': one.account, 'ticker': one.piece.paper.ticker, 'day': one.day} for one in found]
    out.last_days = {**{one.subject: one.last_day for one in said}, **{request['id']: _last_day(desk, request) for request, quiet in kept if quiet is None}}


def _order(request: Mapping[str, Any]) -> tuple:
    return not request['in_time'], -(request['sessions'] or 0), request['ticker'], request['account'], request['decided']


def _request(desk: _Desk, one: look.Request, again: Optional[look.Speaks], loud: bool) -> dict:
    row, piece, asked = one.row, one.piece, one.row.asked
    because = dict.fromkeys(text for row, _ in one.parts for text in check_words.because(row.asked, piece.rules[row.step], check_words.conditions(piece.rules[row.step])))
    wait = None if asked.day is not None else 'halt' if one.halted else 'next' if one.fresh and asked.reason in ('signal', 'max_hold') else 'limit'
    due = starts.following(desk.clock, starts.MARKETS[piece.paper.market], date.fromisoformat(one.decided)).isoformat() if wait == 'next' else None
    if due is not None and due <= (desk.expected(piece.paper.market) or ''):         # that session is over and there is no close of it
        wait = 'missing'
    splits = [(day, ratio) for day, ratio in check.splits_in(piece.paper, one.account) if one.decided < day <= one.last_day]
    level, close = _level(row, piece, splits), piece.result.last_close
    return {
        'id': one.subject, 'ticker': one.ticker, 'name': desk.name(one.ticker), 'account': one.account, 'shares': plain(one.shares),
        'sold_part': one.sold_part, 'decided': one.decided, 'day': asked.day, 'price': exact(asked.price), 'wait': wait, 'due_on': due,
        'reason': asked.reason, 'because': list(because), 'seen': check_words.seen(asked, piece.rules[row.step]), 'level': level,
        'close': exact(asked.close), 'sessions': one.sessions, 'in_time': one.in_time, 'still': one.still, 'parts': _parts(one),
        'now': {'day': one.last_day, 'close': exact(close), 'pct': None if level is None else f"{100 * (close / Decimal(level['now']) - 1):.1f}"},
        'splits': [{'day': day, 'ratio': plain(ratio)} for day, ratio in splits], 'added': _added(desk, one),
        'new': one.told is None or one.told.ended is not None or one.told.first_on == desk.evening, 'bought_by_rule': one.counted,
        'version': piece.versions[row.step], 'old_rule': piece.firsts[row.step + 1] if len(piece.firsts) > row.step + 1 else None,
        'again': _again(again), 'woken': _woken(desk, one) if loud else None,
        'problem': None, 'later_sale': one.later_sale, 'options': words.options('ask', waiting=asked.day is None),
        'answers': desk.answers_of('ask', one.subject)}


def _again(speaks: Optional[look.Speaks]) -> Optional[dict]:
    return None if speaks is None else {'on': _day_of(speaks.on), 'kind': speaks.kind, 'pct': None if speaks.pct is None else f'{speaks.pct:.1f}'}


def _woken(desk: _Desk, one: look.Request) -> Optional[dict]:
    """Its reason was gone, the evenings said that it rests, and it is true again: with which close, until the next evening has spoken."""
    if one.told is None or one.told.ended is not None:
        return None
    if one.told.rested_on is not None:
        return {'on': desk.evening, 'day': one.last_day}
    known = one.told.last_said.get('woken')
    return known if known is not None and known['on'] == desk.evening else None


def _level(row: Any, piece: Any, splits: Iterable[Tuple[str, Decimal]]) -> Optional[dict]:
    """The percentage of a level, the price it counts from and the line itself, all as they were at the decision; ``now``: the line in the
    shares of today."""
    asked, rule = row.asked, piece.rules[row.step]
    line = check.level_of(asked, rule, piece.paper)
    if line is None:
        return None
    since = 'high' if asked.reason == 'trailing' else 'taken' if row.buy.taken and row.own is None else 'buy'
    now = line
    for _, ratio in splits:
        now /= ratio
    return {'pct': f"{rule[asked.reason + '_pct']:g}", 'from': since, 'price': exact(asked.anchor), 'line': exact(line),
            'now': exact(line if now == line else now.quantize(Decimal('0.001')))}


def _parts(one: look.Request) -> List[dict]:
    """The days on which the shares were to be sold, when they are not all of one: the earliest first, those still to come last."""
    days: Dict[Optional[str], dict] = {}
    for row, shares in one.parts:
        there = days.setdefault(row.asked.day, {'day': row.asked.day, 'sessions': look.sessions_of(row), 'shares': ZERO})
        there['shares'] += shares
    parts = sorted(days.values(), key=lambda part: part['day'] or '9999')
    return [{**part, 'shares': plain(part['shares'])} for part in parts] if len(parts) > 1 else []


def _added(desk: _Desk, one: look.Request) -> Optional[dict]:
    """What he bought of the stock after the rule had asked for its sale: these shares count from their own purchase and are not in the request.
    ``new``: the evenings have not said so yet. Under a rule with an entry condition such a purchase is asked about in ``news`` instead."""
    if check_words.judges_entry(one.piece.rules[-1]):
        return None
    bought = [buy for buy in one.piece.paper.buys if buy.account == one.account and not buy.taken and buy.day > one.decided]
    asked = sum((other.shares for other in desk.look.requests if (other.ticker, other.account) == (one.ticker, one.account)), ZERO)
    left = min(sum((buy.quantity for buy in bought), ZERO), desk.held.get((identity_of(one.ticker), one.account), ZERO) - asked)
    if left <= QUANTITY_TOLERANCE:
        return None
    day = max(buy.day for buy in bought)
    known = ((one.told.last_said if one.told is not None and one.told.ended is None else {}).get('added') or {}).get('day')
    return {'day': day, 'shares': plain(left), 'new': known is None or known < day}


def _kept(desk: _Desk, one: look.Kept) -> dict:
    """A request of a stock that cannot be judged now: as it was said last, and never more shares than the ledger has."""
    shown = _as_said(one.told)
    shares = min(Decimal(shown['shares']), one.held)
    return {'parts': [], 'now': None, 'splits': [], 'added': None, **shown,
            'name': desk.name(one.told.ticker, shown['name']), 'shares': plain(shares), 'new': False, 'again': None, 'woken': None,
            'problem': check_words.problem(one.problem), 'later_sale': False, 'options': words.options('ask', waiting=shown['day'] is None),
            'answers': desk.answers_of('ask', one.told.subject)}


def _as_said(told: Told) -> dict:
    """The request as it was shown last, in the language of the question."""
    return with_texts({key: value for key, value in told.last_said.items() if key != 'texts'}, told.last_said.get('texts'))


def _why_quiet(desk: _Desk, one: look.Kept) -> Optional[str]:
    given = look.standing(desk.given(one.told.subject))
    return look.ON_PURPOSE if given and given[-1].code == look.ON_PURPOSE else 'not_true' if one.told.rested_on is not None else None


def _last_day(desk: _Desk, request: Mapping[str, Any]) -> Optional[str]:
    return next((piece.result.last_day for stock in desk.stocks if stock.paper.ticker == request['ticker'] for piece in reversed(stock.pieces)), None)


def _deviation(desk: _Desk, one: look.Deviation, sale: Optional[dict]) -> dict:
    row, bought = one.rows[0], one.kind == 'buy'
    rule_day = (row.rule and row.rule.day) if bought else next((row.asked.day for row in one.rows if row.asked is not None), None)
    return {
        'id': one.subject, 'kind': one.kind, 'ticker': one.piece.paper.ticker, 'name': desk.name(one.piece.paper.ticker), 'account': one.account,
        'event_id': None if one.trade in {trade.id for trade in (*one.piece.paper.buys, *one.piece.paper.sales) if trade.estimated} else one.trade,
        'day': one.day, 'shares': plain(one.shares), 'price': exact(one.price), 'code': row.why if bought else 'early', 'rule_day': rule_day,
        'last_signal': row.last_signal if bought else None, 'sessions': row.sessions if bought else None, 'asks_sale': sale is not None, 'sale': sale,
        'options': words.options(one.kind), 'answers': desk.answers_of(one.kind, one.subject)}


# -- what is said once, and what cannot be watched

def _note(desk: _Desk, code: str, ticker: str, account: str, text: str, decided: Optional[str] = None, day: Optional[str] = None,
          price: Optional[str] = None) -> dict:
    return {'code': code, 'ticker': ticker, 'name': desk.name(ticker), 'account': account, 'decided': decided, 'day': day, 'price': price, 'text': text}


def _said_once(desk: _Desk, out: State) -> List[dict]:
    """The end of a request, and a request whose reason is gone: on the evening it is seen first, and until the next one has spoken."""
    over = [(one.told, one.code, one.again) for one in desk.look.over]
    over += [(row, row.ended, None) for row in desk.told.values() if row.kind == 'ask' and row.ended is not None and row.ended_on == desk.evening]
    open_ = {(request['ticker'], request['account']) for request in (*out['requests'], *out['quiet'], *(item['sale'] for item in out['news'] if item['sale']))}
    notes = []
    for row, code, again in over:
        if code == 'back':
            again = again or _bought_back(desk, row)
            if again is not None:
                text = words.back(desk.called(row.ticker), desk.day(again.day), exact(again.price), desk.day(row.decided))
                notes.append(_note(desk, code, row.ticker, row.account, text, row.decided, again.day, exact(again.price)))
        elif code == 'corrected' and (row.ticker, row.account) not in open_:
            notes.append(_note(desk, code, row.ticker, row.account, words.corrected(desk.called(row.ticker), desk.day(row.decided)), row.decided))
    for one in desk.look.requests:
        rests = next((request for request in out['quiet'] if request['id'] == one.subject and request['why'] == 'not_true'), None)
        if rests is not None and (one.told is None or one.told.ended is not None or one.told.rested_on in (None, desk.evening)):
            text = words.not_true(desk.called(one.ticker), desk.day(one.decided), rests['now']['close'], rests['reason'], (rests['level'] or {}).get('now'))
            notes.append(_note(desk, 'not_true', one.ticker, one.account, text, one.decided, one.last_day, rests['now']['close']))
    return _once_a_stock(notes)


def _once_a_stock(notes: Sequence[dict]) -> List[dict]:
    """The same said of a stock in two accounts, or of two requests, is said once."""
    return list({(note['code'], note['ticker'], note['text']): note for note in notes[::-1]}.values())[::-1]


def _bought_back(desk: _Desk, row: Told) -> Optional[Any]:
    return next((found.again for stock in desk.stocks if identity_of(stock.paper.ticker) == identity_of(row.ticker) for piece in stock.pieces
                 for found in piece.result.rows if found.buy.account == row.account and found.asked is not None and found.asked.decided == row.decided
                 and found.again is not None and found.again.by == 'rule'), None)


def _what_cannot_be_watched(desk: _Desk, held: Sequence[Holding], out: State) -> None:
    """Held stocks without a verdict, and those without a price of the last session although the source was asked: they may be halted."""
    for one in held:
        (stock, running), problem = desk.running(one), desk.problem_of(one)
        if problem is not None:
            last = next((piece.result.last_day for piece in running if piece.result.last_day), None) or (stock.fetch and stock.fetch.last_day)
            out['unwatched'].append({'ticker': one.ticker, 'name': desk.name(one.ticker), 'account': one.account, 'reason': problem,
                                     'last_day': last, 'new': _named_first(desk, one, 'problem')})
        elif running and (stock.fetch is None or stock.sessions):
            last, expected = running[-1].result.last_day, desk.expected(one.paper.market)
            if expected is not None and last < expected:
                day = next((day for day in stock.sessions if day > last), expected)
                note = _note(desk, 'no_price', one.ticker, one.account, words.no_price(desk.called(one.ticker), desk.day(day)), day=day)
                out.without_price = [*out.without_price, note]
                if _named_first(desk, one, 'no_price'):
                    out['notes'] = _once_a_stock([*out['notes'], note])


def _named_first(desk: _Desk, one: Holding, code: str) -> bool:
    known = desk.told.get(look.stock_subject(one.account, one.ticker))
    return known is None or known.ended is not None or known.last_said.get('code') != code or known.first_on == desk.evening


def _closes(desk: _Desk, held: Sequence[Holding]) -> List[dict]:
    """How far the closes reach, for each market in which he holds something under the rule."""
    out = []
    for word in starts.MARKETS:
        keys = {one.paper.key for one in held if one.paper.market == word}
        if keys:
            days = [piece.result.last_day for stock in desk.stocks if stock.paper.key in keys for piece in stock.pieces if piece.result.last_day]
            out.append({'market': word, 'to': max(days, default=None), 'expected': desk.expected(word)})
    return out


def _update(desk: _Desk, held: Iterable[str]) -> Optional[dict]:
    """What to ask ``POST /api/backtest/data/update`` for: stocks under the rule that are held or were traded lately."""
    held, since = set(held), (date.fromisoformat(desk.today) - FOLLOWED_FOR).isoformat()
    lacking = [(stock.paper.ticker, stock.fetch) for stock in desk.stocks if stock.fetch is not None
               and (identity_of(stock.paper.ticker) in held or check.last_trade(stock.paper) >= since)][:check.MOST_UPDATED]
    return {'tickers': [ticker for ticker, _ in lacking], 'start': min((fetch.start for _, fetch in lacking if fetch.start), default=None)} if lacking else None


def month(clock: SessionClock, of: str) -> Optional[Dict[str, int]]:
    """``of``: YYYY-MM. A case belongs to the month of its day: his sale, the decision he did not follow, his purchase. None without any."""
    desk = _Desk(clock)
    found = [one.followed for one in cases.of(desk.stocks) if one.day.startswith(of)]
    return {'followed': sum(found), 'departed': len(found) - sum(found)} if found else None


# -- a choice --------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Choice:
    """The rule he looks at, what he leaves out, and against which version."""
    rule: check.Rule
    left_out: LeftOut
    desk: _Desk
    starts: Mapping[str, str]

    @property
    def old(self) -> Optional[Version]:
        """The version it would replace; None after a stop, and before the first."""
        return self.desk.newest if self.desk.watching else None

    @property
    def other_rule(self) -> bool:
        return self.old is None or starts.asks(self.old.rule) != starts.asks(self.rule.spec)

    @property
    def same(self) -> bool:
        return not self.other_rule and self.left_out.same_as(self.old)

    @property
    def token(self) -> str:
        """Names all that he saw: the version in force, the text of the rule, what is left out and the first sessions."""
        seen = [starts.asks(self.rule.spec), sorted(self.left_out.accounts), sorted(self.left_out.tickers), dict(self.starts)]
        number = self.desk.newest.id if self.desk.newest is not None else 0
        return f'{number}:{hashlib.sha256(json.dumps([number, *seen], sort_keys=True).encode()).hexdigest()[:16]}'


def _choice(rule_id: str, left_out: LeftOut, clock: SessionClock) -> Choice:
    return Choice(check.find(rule_id), left_out, _Desk(clock), starts.starts_at(clock.now(), clock))


def drafted(name: str, spec: Mapping[str, Any], clock: SessionClock) -> Choice:
    """A rule of the assistant, which is in no file. What he left out of the newest rule stays left out."""
    desk = _Desk(clock)
    last = next((version for version in reversed(desk.versions) if not version.stopped), None)
    left_out = LeftOut() if last is None else LeftOut(last.accounts_out, last.tickers_out)
    return Choice(check.Rule('', 'own', name, spec), left_out, desk, starts.starts_at(clock.now(), clock))


def preview(rule_id: str, left_out: LeftOut, clock: SessionClock) -> dict:
    """The ``GET /api/my-rule/preview`` payload. check.RuleUnknown, check.RuleUnusable, trade_review.ReviewUnavailable."""
    choice = _choice(rule_id, left_out, clock)
    rule, old = choice.rule, choice.old
    holdings = [_Shown(choice, one) for one in choice.desk.holdings]
    lacking = {one.one.ticker: one.tried.fetch for one in holdings if one.tried is not None and one.tried.fetch is not None}
    return {
        'rule': {'id': rule.id, 'kind': rule.kind, 'name': rule.name, 'sentence': check_words.sentence(rule.spec), 'judges_entry': check_words.judges_entry(rule.spec),
                 'levels': [name for name in ('stop', 'target', 'trailing') if rule.spec[f'{name}_pct']] + ['max_hold'] * bool(rule.spec['max_hold_days'])},
        'starts': dict(choice.starts), 'first': old is None, 'same': choice.same, 'old': None if old is None else _version(old),
        'holdings': [one.told() for one in holdings], 'would_ask': _would_ask(holdings) if old is None else None,
        'first_evening': first_evening(choice, holdings), 'warnings': warnings(choice), 'token': choice.token,
        'update': _to_fetch(lacking) if lacking else None}


class _Shown:
    """One holding in the table of the dialog: its price when it is taken over newly; one that goes on from before has none."""

    def __init__(self, choice: Choice, one: Holding):
        self.choice, self.one = choice, one
        self.under = choice.left_out.takes(one.account, one.ticker)
        self.goes_on = choice.old is not None and starts.under(choice.old, one.account, one.ticker)
        self.day = starts.evening_before(starts.MARKETS[one.paper.market], choice.starts[one.paper.market])       # the session whose close counts
        self.tried: Optional[check.Tried] = None
        if self.under and (choice.other_rule or not self.goes_on):
            self.tried = self._try()

    @property
    def stock(self) -> Optional[RuleOnStock]:
        return self.tried.stock if self.tried is not None else None

    def _try(self) -> check.Tried:
        paper, desk, spec = self.one.paper, self.choice.desk, self.choice.rule.spec
        if self.goes_on:
            return check.asks_at_once(check.mine(), spec, desk.records, paper, self.one.account, desk.clock)
        first = (date.fromisoformat(self.day) - timedelta(days=BACK * 2)).isoformat()               # sixty sessions and any closure
        return check.on_its_bars(spec, paper, first, self.day, desk.clock)

    def told(self) -> dict:
        one, price, stop, state, text = self.one, None, None, None, None
        problem = self.tried.problem if self.tried is not None else self.choice.desk.problem_of(one) if self.under else None
        if self.stock is not None:
            price = self.stock.closes[-1]
            stop = self._stop(price)
        if problem is not None:
            state, text = 'unknown', problem
        elif self.asks:
            state, text = 'condition', words.TRUE_ALREADY
        new = self.under and not self.goes_on
        return {'ticker': one.ticker, 'name': self.choice.desk.name(one.ticker), 'account': one.account, 'shares': plain(one.shares), 'under': self.under,
                'price': exact(price), 'day': self.day if new else None, 'settled': self.tried.settled if new else None, 'stop': exact(stop),
                'state': state, 'text': text}

    def _stop(self, price: Decimal) -> Optional[Decimal]:
        """The higher one of the stop and the trailing line, from the close at which the shares are taken over."""
        found = [check.level(price, reason, self.stock.rule, self.one.paper, self.day) for reason in look.FALLS if self.stock.rule[f'{reason}_pct']]
        return max(found, default=None)

    @property
    def asks(self) -> bool:
        """The first evening of the rule would ask for its sale, as the prices stand, and the present one has not done so already."""
        return self.tried is not None and bool(self.tried.asks) and (self.one.ticker, self.one.account) not in _asking(self.choice.desk)

    @property
    def asked(self) -> Optional[bool]:
        """Whether the rule would have asked for a sale, had it begun sixty sessions ago; None without so many bars."""
        if self.stock is None or self.stock.last < BACK:
            return None
        at = self.stock.last - BACK
        return self.stock.follow(at, self.stock.closes[at]) is not None


def _would_ask(holdings: Sequence[_Shown]) -> Optional[dict]:
    """假如 60 个交易日前就定了它: of the stocks he holds now, those with bars from so long ago."""
    asked: Dict[str, bool] = {}
    for one in holdings:
        if one.asked is not None:
            asked[one.one.paper.key] = one.asked
    return {'sessions': BACK, 'of': len(asked), 'asked': sum(asked.values())} if asked else None


def first_evening(choice: Choice, holdings: Optional[Sequence[_Shown]] = None) -> Optional[dict]:
    """How many of the stocks he holds the rule would ask for on its first evening, as the prices stand; what the present rule asks for
    already is not among them. None when no rule changes."""
    tried = [one for one in (holdings if holdings is not None else [_Shown(choice, one) for one in choice.desk.holdings]) if one.tried is not None]
    if not tried:
        return None
    names = _names(choice.desk, [(one.one.ticker, one.one.account) for one in tried if one.asks])
    unknown = len({one.one.paper.key for one in tried if one.tried.asks is None})
    text = words.first_evening(names, unknown, more=bool(_asking(choice.desk)), known=any(one.tried.asks is not None for one in tried))
    return {'names': names, 'unknown': unknown, 'text': text}


def _to_fetch(lacking: Mapping[str, Any]) -> dict:
    """What to ask ``POST /api/backtest/data/update`` for."""
    tickers = list(lacking)[:check.MOST_UPDATED]
    return {'tickers': tickers, 'start': min((lacking[ticker].start for ticker in tickers if lacking[ticker].start), default=None)}


def warnings(choice: Choice) -> List[dict]:
    """What to know before the change, none of which stops it (design 3.9)."""
    desk, old, out = choice.desk, choice.old, []
    now = {(identity_of(one.ticker), one.account) for one in desk.holdings}

    def add(code: str, text: str) -> None:
        out.append({'code': code, 'text': text})
    asking = _asking(desk) if old is not None else []
    staying = _names(desk, [one for one in asking if choice.left_out.takes(one[1], one[0])])
    if staying and choice.other_rule:
        add('asks', words.warn_asks(staying))
    restart = _asked_when_it_ended(choice, now)
    if restart:
        add('restart', words.warn_restart(restart))
    elif old is None and any(starts.begun(desk.versions, word) for word in starts.MARKETS):
        add('before', words.WARN_BEFORE)
    if old is not None and choice.other_rule:
        known, present = cases.of(desk.stocks), _since_it_asks_the_same(desk.versions)
        followed = [one for one in known if one.followed and one.version in present]
        settled = [one for one in followed if not one.open]
        sessions = _in_use(desk, present)
        if len(settled) < cases.FEW and sessions:
            add('few', words.warn_few(sessions, len(followed), len(settled)))
        less = [one for one in known if not one.followed and not one.open and one.money < 0]
        if less:
            add('discipline', words.warn_discipline(len(less), _cny(less)))
        if any(key for key in now if starts.under(old, key[1], key[0])):
            for reason in look.FALLS:
                before, after = old.rule[f'{reason}_pct'], choice.rule.spec[f'{reason}_pct']
                if before and (not after or after > before):
                    add('wider', words.warn_wider(reason, f'{before:g}', f'{after:g}' if after else None))
        times = _changes(desk.versions, desk.clock.now())
        if times:
            add('again', words.warn_again(times))
    for name in _names(desk, [one for one in asking if not choice.left_out.takes(one[1], one[0])]):
        add('out', words.warn_out(name))
    return out


def _in_use(desk: _Desk, versions: set) -> int:
    """For how many sessions these versions, the newest ones, have been in force, by the bars of the stock that saw most of them."""
    first = {word: min((one.starts[word] for one in starts.begun(desk.versions, word) if one.id in versions), default='9999') for word in starts.MARKETS}
    return max((sum(day >= first[stock.paper.market] for day in stock.days) for stock in desk.stocks), default=0)


def _asking(desk: _Desk) -> List[Tuple[str, str]]:
    """(ticker, account) of every request whose reason holds, also of a stock nobody can judge now."""
    if not desk.watching:
        return []
    return [*((one.ticker, one.account) for one in desk.look.requests if one.in_time or one.still),
            *((one.told.ticker, one.told.account) for one in desk.look.kept if one.told.rested_on is None)]


def _names(desk: _Desk, listings: Iterable[Tuple[str, str]]) -> List[str]:
    return list(dict.fromkeys(desk.called(ticker) for ticker, _ in listings))


def _since_it_asks_the_same(versions: Sequence[Version]) -> set:
    """The newest version and those just before it that differ from it only in what is left out."""
    wanted = starts.asks(versions[-1].rule)
    same = takewhile(lambda one: not one.stopped and starts.asks(one.rule) == wanted, reversed(versions))
    return {one.id for one in same}


def _asked_when_it_ended(choice: Choice, held: set) -> List[str]:
    """Stocks whose sale was asked for when the rule was stopped, or they were left out, in the last 30 days, that are held and come back now."""
    desk = choice.desk
    since = (date.fromisoformat(desk.today) - timedelta(days=RECENTLY)).isoformat()
    names = {}
    for stock in desk.stocks if desk.versions else []:
        for piece in stock.pieces:
            for row in piece.result.rows:
                ticker, account = stock.paper.ticker, row.buy.account
                if (piece.ends is not None and piece.ends >= since and row.status in ('missed', 'due') and row.asked is not None and row.again is None
                        and (identity_of(ticker), account) in held and choice.left_out.takes(account, ticker)
                        and not (choice.old is not None and starts.under(choice.old, account, ticker))):
                    names[ticker] = desk.called(ticker)
    return list(names.values())


def _changes(versions: Sequence[Version], now: datetime) -> int:
    """How often the rule became another one in the last 30 days. What is left out does not count."""
    rules, count = [version for version in versions if not version.stopped], 0
    for before, version in zip(rules, rules[1:]):
        if starts.asks(before.rule) != starts.asks(version.rule):
            count += now - datetime.fromisoformat(version.confirmed_at) <= timedelta(days=RECENTLY)
    return count


def _cny(found: Sequence[Any]) -> Optional[str]:
    """What the cases together are short of, as a positive amount; None without a rate for one of them."""
    from core.market.runtime import get_market_runtime
    rates = check.Rates(get_market_runtime().quotes.fx)
    total = ZERO
    for one in found:
        rate = rates.of(one.currency)
        if rate is None:
            return None
        total -= Decimal(money(one.money * rate))
    return f'{total:,.2f}'


def choose(rule_id: str, left_out: LeftOut, token: str, clock: SessionClock) -> State:
    """``Conflict`` when something he saw has changed since, ``Refused`` when nothing would change."""
    choice = _choice(rule_id, left_out, clock)
    if token != choice.token:
        raise Conflict(words.CHANGED)
    if choice.same:
        raise Refused(words.SAME)
    add(choice, 'ready' if choice.rule.kind == 'ready' else 'own')
    return state(clock)


def add(choice: Choice, origin: str) -> int:
    """The new version, inside the caller's transaction when there is one. Under ``mine`` only what is left out changes."""
    rule, newest = choice.rule, choice.desk.newest
    known = max((version for version in choice.desk.versions if not version.stopped), key=lambda version: version.id) if rule.kind == check.MINE else None
    file = _file_of(rule.id) if rule.kind == 'own' and rule.id else None
    try:
        return store.add_version(
            confirmed_at=choice.desk.clock.now(), starts=choice.starts, origin=known.origin if known else origin, name=rule.name, rule=rule.spec,
            source=known.source if known else rule.id or None, source_sha256=known.source_sha256 if known else file, accounts_out=choice.left_out.accounts,
            tickers_out=choice.left_out.tickers, warnings=warnings(choice), after=newest.id if newest is not None else 0)
    except store.Changed:
        raise Conflict(words.CHANGED) from None


def _file_of(rule_id: str) -> Optional[str]:
    try:
        return library.open_library().read(rule_id)['sha256']
    except (library.LibraryError, OSError):
        return None


def stop(token: str, clock: SessionClock) -> State:
    """停用. ``token``: that of a preview, or only the id of the version he saw."""
    desk = _Desk(clock)
    if not desk.watching:
        raise Conflict(words.NOT_IN_FORCE)
    if token.partition(':')[0] != str(desk.newest.id):
        raise Conflict(words.CHANGED)
    try:
        store.add_version(confirmed_at=clock.now(), starts=starts.starts_at(clock.now(), clock), origin='stop', after=desk.newest.id)
    except store.Changed:
        raise Conflict(words.CHANGED) from None
    from core.my_rule import evening
    evening.withdraw()
    return state(clock)


# -- before a purchase -----------------------------------------------------------------------------------

def purchase(proposal_id: str, clock: SessionClock) -> dict:
    """The ``GET /api/my-rule/purchase`` payload: a line for each purchase of a booking the rule does not ask for. Nothing is said when it does,
    when the stock is left out, or on a day before the rule began. ``missing``: tickers without prices, which ``update`` asks for."""
    events, desk = _booking(proposal_id), _Desk(clock)
    if events is None:
        raise Unknown(words.NO_PROPOSAL)
    lines, missing, begins = [], [], []
    rule = check.mine() if desk.watching else None
    for number, event in enumerate(event for event in events if event.get('kind') == 'buy' and event.get('ticker')):
        if rule is None or not starts.under(desk.newest, event['account'], event['ticker']):
            continue
        paper, buy = _as_paper(event, number)
        verdict = check.before_purchase(rule, desk.records, paper, buy, clock)
        if verdict.code == 'no_quotes':
            missing.append(paper.ticker)
            begins.append(verdict.start)
        elif verdict.code is not None:
            lines.append(_line(desk, paper, buy.account, verdict))
    missing = list(dict.fromkeys(missing))[:check.MOST_UPDATED]
    return {'lines': lines[:MOST_LINES], 'more': max(len(lines) - MOST_LINES, 0), 'missing': missing,
            'update': {'tickers': missing, 'start': min(begins)} if missing else None}


def _booking(proposal_id: str) -> Optional[List[dict]]:
    """The events of a ledger proposal, read without touching the file."""
    path = portfolio_directory() / 'ledger.sqlite3'
    if not path.is_file():
        return None
    try:
        with read_only_connection(path, timeout=trade_review.LEDGER_SECONDS) as db:
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='proposals'").fetchone() is None:
                return None
            row = db.execute('SELECT payload FROM proposals WHERE id=?', (proposal_id,)).fetchone()
    except LedgerUnavailable as exc:
        raise trade_review.ReviewUnavailable(exc.reason) from exc
    return None if row is None else json.loads(row['payload']).get('events') or []


def _as_paper(event: Mapping[str, Any], number: int) -> Tuple[Paper, Buy]:
    """The stock of an event, which may be new, and the purchase as it will be booked."""
    instrument = parse(event['ticker'])
    fee = event.get('fee')
    buy = Buy(f'preview:{number}', event['account'], event['date'], Decimal(event['quantity']), Decimal(event['price']), None if fee is None else Decimal(fee))
    word = next(word for word, market in starts.MARKETS.items() if market == instrument.market)
    return Paper(identity_of(event['ticker']), event['ticker'], event.get('name') or event['ticker'], instrument.currency, word, (), (), ()), buy


def _line(desk: _Desk, paper: Paper, account: str, verdict: check.Verdict) -> dict:
    name, rule = desk.name(paper.ticker, paper.name), verdict.rule
    because = check_words.named(verdict.places, check_words.conditions(rule)) if verdict.places else check_words.entry_conditions(rule)
    values = {'name': desk.called(paper.ticker, paper.name), 'to': desk.day(verdict.to), 'day': desk.day(verdict.day) if verdict.day else '', 'because': words.conditions(because),
              'count': rule['cooldown_days'] if verdict.code == 'cooldown' else verdict.sessions}
    said = f'past_{verdict.code}' if verdict.past else 'sells_first' if verdict.code == 'cooldown' and verdict.sessions == 0 else verdict.code
    return {'ticker': paper.ticker, 'name': name, 'account': account, 'code': verdict.code, 'to': verdict.to, 'text': words.purchase(said, values)}


# -- why he did it ---------------------------------------------------------------------------------------

class _Row(NamedTuple):
    """A row or a purchase of 按规则对账 that he can say something about."""
    id: str
    subject: str
    kind: str
    account: str
    options: List[Dict[str, str]]
    about: Dict[str, Any]


def _rows(desk: _Desk) -> Iterator[_Row]:
    """``mine`` on 按规则对账: every departure, and what is to be sold now."""
    open_ = {(one.ticker, one.account, one.decided): one.subject for one in desk.look.requests}
    for stock in desk.stocks:
        ticker = stock.paper.ticker
        for piece in stock.pieces:
            for row in piece.result.rows:
                account, asked = row.buy.account, row.asked
                if asked is not None and (row.status in ('missed', 'late', 'due') or not row.counted):
                    subject = open_.get((ticker, account, asked.decided)) or look.subject_of(ticker, account, asked.decided, desk.told)
                    shares = row.actual.shares if row.counted else check.still_held(piece.result, row)
                    yield _Row(check.row_id(piece, row), subject, 'ask', account, words.options('ask', late=row.status == 'late', waiting=asked.day is None),
                               _about(piece, account, asked.decided, shares))
                elif row.counted and row.status == 'early':
                    yield _Row(check.row_id(piece, row), look.subject('sale', row.sale_id), 'sale', account, words.options('sale'),
                               _about(piece, account, row.day, row.actual.shares))
            for row in piece.result.bought:
                yield _Row(check.purchase_id(piece, row), look.subject('buy', row.buy.id), 'buy', row.buy.account, words.options('buy'),
                           _about(piece, row.buy.account, row.buy.day, row.shares))


def _sold_in_time(desk: _Desk) -> Iterator[_Row]:
    """What he did as the rule asked: nothing to ask him about, but the evenings may have spoken of it, and he may have said something then."""
    for stock in desk.stocks:
        for piece in stock.pieces:
            for row in piece.result.rows:
                if row.counted and row.status == 'on_time':
                    account, decided = row.buy.account, row.asked.decided
                    yield _Row(check.row_id(piece, row), look.subject_of(stock.paper.ticker, account, decided, desk.told), 'ask', account, [], {})


def _told_then(desk: _Desk, subject: str) -> Optional[dict]:
    """What the evenings said of it: the first and the last on which they did, and a request as it stood there last. None: none of them did."""
    known = desk.told.get(subject)
    if known is None:
        return None
    said = {**_as_said(known), 'again': None, 'problem': None} if known.kind == 'ask' and known.last_said else None
    return {'first_on': known.first_on, 'last_on': known.last_on, 'said': said}


def _about(piece: Any, account: str, day: str, shares: Decimal) -> Dict[str, Any]:
    """What he was looking at when he answered, readable also when the booking is gone."""
    return {'ticker': piece.paper.ticker, 'account': account, 'day': day, 'shares': plain(shares), 'to': piece.result.last_day, 'close': exact(piece.result.last_close)}


def why(account: Optional[str], clock: SessionClock) -> dict:
    """The ``GET /api/my-rule/why`` payload: {id of a row or a purchase of the answer of ``mine``: subject, options, answers, what the evenings
    said of it (``told``); of a request that is open also why it rests (``quiet``), or why it speaks again after 想好了 (``again``)}. A sale in
    time has no ``options``."""
    desk = _Desk(clock)
    if check.mine() is None:
        raise Unknown(words.NO_RULE_YET)
    open_ = {one.subject: _as_it_stands(desk, one) for one in desk.look.requests}
    return {row.id: {'subject': row.subject, 'options': row.options, 'answers': desk.answers_of(row.kind, row.subject), 'told': _told_then(desk, row.subject),
                     **(row.options and open_.get(row.subject) or {'quiet': None, 'again': None, 'asks': None})}
            for row in (*_rows(desk), *_sold_in_time(desk)) if account in (None, row.account)}


def _as_it_stands(desk: _Desk, one: look.Request) -> dict:
    """``asks``: with what the rule asks, which decides when it speaks again after 想好了."""
    _, quiet, speaks = look.said(one, desk.given(one.subject))
    level = _level(one.row, one.piece, ())
    return {'quiet': quiet, 'again': _again(speaks), 'asks': {'reason': one.row.asked.reason, 'level': level and {'pct': level['pct']}}}


def answer(subject: str, code: Optional[str], clock: SessionClock) -> dict:
    """Keeps one more answer; ``code`` None takes the ones before it back. Only about what ``state`` or ``why`` shows now."""
    kind = subject.partition(':')[0]
    if code is not None and kind in words.OPTIONS and code not in dict(words.OPTIONS[kind]):
        raise Refused(words.NO_SUCH_CODE)
    about = _what_he_sees(_Desk(clock), subject)
    if about is None:
        raise Unknown(words.NOTHING_ASKED)
    store.add_answer(subject, kind, code, about, clock.now())
    return {'answers': _Desk(clock).answers_of(kind, subject)}


def _what_he_sees(desk: _Desk, subject: str) -> Optional[Dict[str, Any]]:
    for one in desk.look.requests:
        if one.subject == subject:
            return _about(one.piece, one.account, one.decided, one.shares)
    for kept in desk.look.kept:
        if kept.told.subject == subject:
            said = kept.told.last_said
            return {'ticker': kept.told.ticker, 'account': kept.told.account, 'day': kept.told.decided, 'shares': said['shares'], 'to': kept.told.last_on, 'close': None}
    return next((row.about for row in _rows(desk) if row.subject == subject), None)
