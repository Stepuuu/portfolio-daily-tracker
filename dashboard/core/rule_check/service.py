"""按规则对账: one saved rule laid over the purchases and sales that are booked.

    rules()                                      the rules that can be laid over them: GET /api/rule-check/rules
    check(rule_id, range_key, account, skip)     what he has against what he would have by the rule: GET /api/rule-check
    check_rule(rule, range_key, account, skip)   the same for a rule that is in no list
    results(rule, records, clock)                the results themselves, for the standing rule (``core.my_rule``): the evening's reminder, the
                                                 line before a purchase and this page rest on the same ones
    on_its_bars(rule, paper, first, last, clock)     a rule on the bars of a stock, before anything was decided about it
    asks_at_once(rule, spec, ...)                whether a rule that took over from the standing one now would ask for a sale at once
    market_for(ticker, first, needs, clock)      the bars all of them read

It only reads: the ledger and the snapshots (``core.trade_review``), the stored prices (``backtesting.simulation.stored``) and the
fees of the accounts. Prices that are missing are named in ``quotes`` and fetched by the job of the data page, never from here.

Each stock is worked out by itself and over its whole history (``core.rule_check.judge``); a stock that fails is withheld and the
others are answered. The standing rule ``mine`` counts from its first session only, each stretch and each group of accounts for itself
(``core.my_rule.starts``), so a stock can have several results, the ``Piece``s. The period, the account and the stocks left out only
choose from the results. These are kept in memory for the last rules until a record, a price, a fee or the last session changes, so that
another choice answers at once.

Amounts are decimal strings, None is unknown and stands with a reason. The shapes are those of
``dashboard/frontend/tests/fixtures/ruleCheck.json`` and ``ruleCheckRules.json``."""
from __future__ import annotations

import hashlib
import json
import logging
import re
import threading
from collections import Counter, OrderedDict
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from decimal import Decimal
from functools import partial
from typing import Any, Callable, Dict, FrozenSet, Iterable, List, Mapping, NamedTuple, Optional, Sequence, Tuple, Union

from backtesting import data_since, storage
from backtesting.broker.market_rules import tick_size
from backtesting.contracts import BarsUnavailableError, MarketData, order_level
from backtesting.data import checks
from backtesting.data.instruments import facts
from backtesting.data.repository import PROVIDER_LAG, last_settled_session, warmup_calendar_days
from backtesting.data.symbols import SymbolError, resolve
from backtesting.simulation import stored
from backtesting.strategies import library, templates
from backtesting.strategies.spec import check_spec
from core import account_profiles, trade_review
from core.ledger import LedgerUnavailable, portfolio_directory, read_confirmed
from core.market import names
from core.market.calendar import SHANGHAI
from core.market.demo_bars import demo_bars
from core.market.instruments import MARKETS, InstrumentError
from core.market.runtime import get_market_runtime
from core.market.sources_fake import FILE_NAME
from core.market.today import effective_events, exact, money, plain
from core.my_rule import starts, store
from core.portfolio_days import QUANTITY_TOLERANCE
from core.rule_check import course as course_
from core.rule_check import words
from core.rule_check.course import taken_over
from core.rule_check.follow import RuleOnStock, warmup_of
from core.rule_check.judge import check_stock
from core.rule_check.model import DEPARTURES, Asked, Buy, BuyRow, NotBought, Paper, Part, Problem, SaleRow, Side, Step, StockResult, Stretch
from core.rule_check.money import as_decimal
from core.rule_check.papers import lacks, papers, splits_in
from core.texts import msg

logger = logging.getLogger(__name__)

ZERO, ONE = Decimal(0), Decimal(1)
WITHIN = 3                               # sessions that count as on time
MOST = 100                               # stocks of one check
MOST_UPDATED = 50                        # stocks of one POST /api/backtest/data/update
MOST_NOT_BOUGHT = 200                    # purchases he did not make that are listed; all are counted
KEPT_RULES = 8                           # the standing one, the one of the page, those of a comparison
FIRST_DAY = '1990-01-01'                 # the update takes no earlier day
TAXED_FOR = timedelta(days=396)          # after a year and a little, a dividend of the mainland has no tax any more
BOOKED_LATE = 10                         # sessions a bonus issue may be booked after its ex-date: both have to be seen
TEMPLATE, READY, MINE = 'template:', 'ready:', 'mine'
DEMO_RULE = TEMPLATE + 'sma'
#: The invented fund of the tour has a code no exchange has, which the trading rules would take for a stock: prices in cents, stamp duty,
#: dividend tax. They work with this code instead, which is a fund's and belongs to none.
DEMO_FUND, FUND = re.compile(r'SHA:LX5\d+'), 'SHA:510000'

#: The parts of the whole, as the answer lists them. The first four depart from the rule.
PARTS = ('bought', 'missed', 'late', 'early', 'on_time', 'brief', 'due')
DEPARTED = PARTS[:4]
#: A sale of his is one thing, whatever purchases it was for; of the other rows it is the sale the rule asked for.
HIS_SALE = ('late', 'early', 'on_time')


class RuleUnknown(LookupError):
    """Nobody kept a rule under this id; ``reason`` is a text to show."""

    def __init__(self):
        super().__init__(words.NO_RULE)
        self.reason = words.NO_RULE


class RuleUnusable(ValueError):
    """The rule is there and cannot be followed; ``reason`` says why."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


# -- the rules -------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Rule:
    id: str
    kind: str                            # own, ready, mine
    name: str
    spec: Mapping[str, Any]              # normalised; of ``mine`` that of the version in force
    saved_at: Optional[str] = None       # the day since when it has asked for what it asks for now; of ``mine`` its first session
    versions: Tuple[store.Version, ...] = ()       # mine
    until: Optional[str] = None          # mine, when it was stopped: its last session
    spans: Tuple[Tuple[str, Optional[str]], ...] = ()         # mine: (first, last session) of each time it was in use; None: it goes on

    @property
    def reason(self) -> Optional[str]:
        """Why it cannot be used; None when it can."""
        return words.NEVER_SELLS if words.never_sells(self.spec) else None

    @property
    def judges(self) -> bool:
        """It says something about purchases; of ``mine`` any of its versions."""
        return any(map(words.judges_entry, (version.rule for version in self.versions if not version.stopped))) if self.versions \
            else words.judges_entry(self.spec)

    @property
    def key(self) -> str:
        """The same for rules that ask for the same, whatever their names are."""
        asked = [[version.starts, version.accounts_out, version.tickers_out, version.rule and starts.asks(version.rule)] for version in self.versions]
        return hashlib.sha256(json.dumps(asked or starts.asks(self.spec), sort_keys=True).encode()).hexdigest()

    def told(self) -> dict:
        return {'id': self.id, 'kind': self.kind, 'name': self.name, 'sentence': words.sentence(self.spec), 'saved_at': self.saved_at,
                'judges_entry': self.judges, 'entry_reason': None if self.judges else words.SELLS_ONLY,
                **({'until': self.until, 'spans': [{'from': first, 'until': last} for first, last in self.spans]} if self.kind == MINE else {})}


def rules() -> dict:
    """The standing rule, one's own rules, the one changed last first, then the ready-made ones, first those that only sell; ``default`` is
    what a first visit can begin with, ``booked`` whether there is anything to lay a rule over."""
    kept = library.open_library()
    items = [item for item in kept.items() if item['kind'] == 'rule' and item['problem'] is None]
    items.sort(key=lambda item: datetime.fromisoformat(item['updated_at']), reverse=True)
    own = [rule for rule in (_own_or_none(kept, item['id']) for item in items) if rule is not None]
    standing = mine(_markets())
    default = MINE if standing is not None and standing.until is None else next(
        (rule.id for rule in own if rule.reason is None), DEMO_RULE if storage.demo_mode() else None)
    return {'rules': [{**rule.told(), 'reason': rule.reason} for rule in [*([standing] if standing is not None else []), *own, *_ready()]],
            'default': default, 'booked': _booked()}


def _markets() -> List[str]:
    """Those of his stocks; none when nobody can say now."""
    try:
        return [paper.market for paper in papers(trade_review.load_records(get_market_runtime().clock.local_date().isoformat()))]
    except trade_review.ReviewUnavailable:
        return []


def mine(markets: Iterable[str] = ()) -> Optional[Rule]:
    """The standing rule with all its versions; None as long as none was in force, or waits for its first session. It is called after the
    version in force, and after the newest one when none is. ``markets``: those of his stocks, whose sessions ``spans`` names."""
    versions = store.versions()
    counts = [(version.starts[word], version) for word in starts.MARKETS for version in starts.begun(versions, word) if not version.stopped]
    if not counts:
        return None
    running, spans = starts.in_force(versions, get_market_runtime().clock), starts.spans(versions, markets) or starts.spans(versions)
    named = running[0] if running else max((version for _, version in counts), key=lambda version: version.id)     # not the one that waits
    return Rule(MINE, MINE, words.name_of(named.name, named.rule), named.rule, min(first for first, _ in counts), tuple(versions), spans[-1][1], spans)


def _booked() -> bool:
    """A purchase, a sale or shares from the beginning are on record. True also when nobody can say now: the check itself gives the reason."""
    try:
        return bool(papers(trade_review.load_records(get_market_runtime().clock.local_date().isoformat())))
    except trade_review.ReviewUnavailable:
        return True


def _ready() -> List[Rule]:
    return ([Rule(READY + key, 'ready', name, spec) for key, name, spec in words.ready_rules()]
            + [Rule(TEMPLATE + item['id'], 'ready', item['name'], item['rule']) for item in templates.listed() if item['rule']])


def find(rule_id: str) -> Rule:
    """RuleUnknown when there is none, RuleUnusable when nothing can be worked out with it."""
    if rule_id == MINE:
        rule = mine()
        if rule is None:
            raise RuleUnknown()
    elif rule_id.startswith((TEMPLATE, READY)):
        rule = next((rule for rule in _ready() if rule.id == rule_id), None)
        if rule is None:
            raise RuleUnknown()
    else:
        try:
            rule = _own(library.open_library(), rule_id)
        except library.NotFound:
            raise RuleUnknown() from None
        except library.LibraryError as exc:
            raise RuleUnusable(exc.args[0]) from None
    if rule.reason is not None:
        raise RuleUnusable(rule.reason)
    return rule


def _own_or_none(kept: library.Library, rule_id: str) -> Optional[Rule]:
    try:
        return _own(kept, rule_id)
    except (library.LibraryError, RuleUnknown, OSError):         # deleted or broken since it was listed
        return None


def _own(kept: library.Library, rule_id: str) -> Rule:
    file = kept.read(rule_id)
    if file['kind'] != 'rule':
        raise RuleUnknown()
    if file['problem'] is not None:
        raise library.LibraryError(file['problem']['message'])
    spec, _ = check_spec(file['rule'])
    return Rule(file['id'], 'own', words.name_of(file['name'], spec), spec, _saved_at(kept, file, spec))


def _saved_at(kept: library.Library, file: Mapping[str, Any], spec: Mapping[str, Any]) -> str:
    """The day (Shanghai) since when the rule has asked for what it asks for now: the oldest of its newest versions that ask for the
    same. A text no version has was written by another program: the file's own time."""
    wanted, since = starts.asks(spec), file['updated_at']
    for item in kept.versions(file['id'])['items']:
        version, _ = check_spec(kept.version(file['id'], item['sha256']).get('rule'))
        if version is None or starts.asks(version) != wanted:
            break
        since = item['created_at']
    return datetime.fromisoformat(since).astimezone(SHANGHAI).date().isoformat()


# -- the stocks, worked out ------------------------------------------------------------------------------

class _Fetch(NamedTuple):
    """Prices the stock lacks."""
    last_day: Optional[str]              # the last one stored
    start: Optional[str]                 # the first one needed, when the stored ones begin too late


@dataclass(frozen=True)
class Piece:
    """One working out of a stock: under a plain rule its whole history, under the standing rule one stretch in the accounts that share it."""
    result: StockResult
    rules: Tuple[Mapping[str, Any], ...]            # what was in force, by ``SaleRow.step``
    firsts: Tuple[str, ...] = ()         # the standing rule: the first session of each step
    versions: Tuple[int, ...] = ()       # ... and its version
    accounts: Tuple[str, ...] = ()
    until: Optional[str] = None          # ... the last session of a stretch that has ended
    ends: Optional[str] = None           # ... the same as soon as he has confirmed it: from then on nothing is asked for, whatever closes are known
    taken: Mapping[str, Decimal] = field(default_factory=dict)       # day -> its close, for shares held when the rule began
    mark: str = ''                       # what the ids of its rows end with, when an earlier stretch had the same purchase

    @property
    def paper(self) -> Paper:
        return self.result.paper

    @property
    def buys(self) -> List[Buy]:
        """Without what he bought after the end of the stretch."""
        return [buy for buy in self.paper.buys if self.until is None or buy.day <= self.until]

    @property
    def later(self) -> List[Tuple[str, Any]]:
        return [(side, trade) for side, trade in self.result.later if self.until is None or trade.day <= self.until]

    def step_of(self, day: str) -> int:
        """The version whose close decided something on ``day``."""
        return max(sum(first <= day for first in self.firsts) - 1, 0)


@dataclass(frozen=True)
class _Stock:
    paper: Paper
    pieces: Tuple[Piece, ...]            # none: the standing rule has never had anything of it
    fetch: Optional[_Fetch] = None
    doubt: Optional[str] = None          # what the checks of its prices warn of; the figures rest on these prices all the same
    days: Tuple[str, ...] = ()           # under the standing rule: the days of its bars,
    sessions: Tuple[str, ...] = ()       # ... and those of the exchange after them on which it was halted for certain


@dataclass
class _Desk:
    """What the results rest on, and the results of the last rules by the listing's key."""
    records: trade_review.Records
    stamp: tuple
    papers: List[Paper]
    profiles: Dict[str, Mapping]
    with_funds: FrozenSet[str]           # accounts that hold off-exchange funds
    results: 'OrderedDict[str, Dict[str, _Stock]]' = field(default_factory=OrderedDict)
    tried: Dict[tuple, 'Tried'] = field(default_factory=dict)
    others: Dict[tuple, Any] = field(default_factory=dict)       # what ``once`` keeps


_lock = threading.Lock()
_desk: Optional[_Desk] = None


def forget() -> None:
    """Drop what is kept (tests)."""
    global _desk
    with _lock:
        _desk = None


def _desk_of(records: trade_review.Records, clock) -> _Desk:
    global _desk
    profiles = {account: account_profiles.get(account) for account in records.accounts}
    stamp = (_prices_stamp(clock), json.dumps(profiles, sort_keys=True))
    if _desk is None or _desk.records is not records or _desk.stamp != stamp:
        found = sorted(papers(records), key=lambda paper: paper.ticker)
        found.sort(key=last_trade, reverse=True)
        _desk = _Desk(records, stamp, found, profiles, _with_funds(records.today))
    return _desk


def _prices_stamp(clock) -> tuple:
    """Changes with the stored prices, and with the last session there should be a price of."""
    now = clock.now()
    if storage.demo_mode():
        try:
            script = (portfolio_directory() / FILE_NAME).stat()
            file = (script.st_mtime_ns, script.st_size)
        except OSError:
            file = None
        return file, *(clock.session_of(market) for market in MARKETS)
    return data_since.signature(), *(last_settled_session(market, clock.local_date(market), now) for market in MARKETS)


def last_trade(paper: Paper) -> str:
    return max((trade.day for trade in (*paper.buys, *paper.sales)), default='')


def _with_funds(today: str) -> FrozenSet[str]:
    try:
        ledger = read_confirmed(timeout=trade_review.LEDGER_SECONDS)
    except LedgerUnavailable as exc:
        raise trade_review.ReviewUnavailable(msg('{reason}，请稍后重试', reason=exc.reason)) from exc
    return frozenset(event['account'] for event in effective_events(ledger.history() if ledger is not None else [])
                     if event['date'] <= today and (event['kind'].startswith('fund_') or Decimal(event.get('fund_cny') or 0)))


def _halted(market: MarketData, last: str, word: str, clock) -> Tuple[str, ...]:
    """The sessions after its last bar without a trade of the stock. The newest one may still be late at the source; those before it are
    certain when the source was asked ``PROVIDER_LAG`` after their close."""
    known = tuple(day for day in market.sessions.strftime('%Y-%m-%d') if day > last)
    coverage = market.coverage
    if known or coverage is None or not coverage.ends_early or not coverage.fetched_at:
        return known
    asked, day, found = datetime.fromisoformat(coverage.fetched_at), date.fromisoformat(last), []
    while (day := starts.following(clock, starts.MARKETS[word], day)).isoformat() < coverage.last_session:
        if clock.close_settled(starts.MARKETS[word], day) + PROVIDER_LAG <= asked:
            found.append(day.isoformat())
    return tuple(found)


def _work_out(rule: Rule, paper: Paper, desk: _Desk, clock) -> _Stock:
    """One stock. Whatever goes wrong with it is its own reason and nobody else's."""
    fetch, courses = None, _courses(rule, paper, desk)
    if courses == []:
        return _Stock(paper, ())
    about = paper if courses is None else _under(paper, courses)
    try:
        if courses is None and paper.problem is not None:
            return _refused(paper, paper.problem.code, **paper.problem.values)
        first, needs = (min(trade.day for trade in (*paper.buys, *paper.sales)), warmup_of(rule.spec)) if courses is None else _reach(courses, paper)
        start = max((date.fromisoformat(first) - timedelta(days=warmup_calendar_days(needs))).isoformat(), FIRST_DAY)
        market = market_for(paper.ticker, first, needs, clock, desk.records.today)
        if market is None:
            return _refused(about, 'no_quotes', None if storage.demo_mode() else _Fetch(None, start))
        last = market.raw.index[-1].strftime('%Y-%m-%d')
        if market.coverage is not None and market.coverage.ends_early:
            fetch = _Fetch(last, None)
        bad = next((check for check in market.checks if check.status == 'bad'), None)
        if bad is not None:
            return _refused(about, 'quality', fetch, text=checks.finding(bad.text))
        asked = replace(paper, ticker=_code_for_the_rules(paper.ticker))
        pieces = [Piece(replace(check_stock(market, rule.spec, asked, desk.profiles, within=WITHIN), paper=paper), (rule.spec,))] if courses is None \
            else _pieces(asked, paper.ticker, courses, market, last, desk)
        short = any(piece.result.problem is not None and piece.result.problem.code == 'short_history' for piece in pieces)
        if (short or courses is not None and _reads_more(courses, paper, market)) and not storage.demo_mode():
            fetch = _Fetch(last, start)
        judged = any(piece.result.problem is None for piece in pieces)
        doubt = _doubt(market) if judged else None
        if courses is None:
            return _Stock(paper, tuple(pieces), fetch, doubt)
        return _Stock(paper, tuple(pieces), fetch, doubt, tuple(market.raw.index.strftime('%Y-%m-%d')), _halted(market, last, paper.market, clock))
    except (SymbolError, InstrumentError):
        return _refused(about, 'unsupported')
    except Exception as exc:
        # The ticker and the kind of error only: the message may quote what he holds.
        logger.warning('the rule check of %s failed: %s', paper.ticker, type(exc).__name__)
        return _refused(about, 'failed', fetch)


def _courses(rule: Rule, paper: Paper, desk: _Desk) -> Optional[List[starts.Course]]:
    """The stretches in which something was held or traded; None for a plain rule, which is laid over everything."""
    if not rule.versions:
        return None
    found = starts.courses(rule.versions, paper.market, paper.ticker, [trade.account for trade in (*paper.buys, *paper.sales)])
    kept = []
    for course in found:
        accounts = tuple(account for account in course.accounts if _concerned(paper, account, course.stretch, desk))
        if accounts and course.first <= desk.records.today:
            kept.append(course._replace(accounts=accounts))
    return kept


def _reach(courses: Sequence[starts.Course], paper: Paper) -> Tuple[str, int]:
    """(the first day, bars to be read before it) that everybody loads who looks at the stock: the first session of the earliest stretch, or
    the purchase of what may be taken over then, whose dividends are taxed by the day it was bought."""
    begins = courses[0].first
    taxed = (date.fromisoformat(begins) - TAXED_FOR).isoformat()
    accounts = {account for course in courses for account in course.accounts if held_before(paper, account, begins) > 0}
    first = min([begins, *(buy.day for buy in paper.buys if buy.account in accounts and taxed <= buy.day)])
    return first, max(BOOKED_LATE, max(warmup_of(step.rule) for course in courses for step in course.stretch.steps) + WITHIN + 1)


def _reads_more(courses: Sequence[starts.Course], paper: Paper, market: MarketData) -> bool:
    """A version reads more bars than there are, also one that has not begun yet: its first evening is too late to notice."""
    days = market.raw.index.strftime('%Y-%m-%d').tolist()
    for course in courses:
        bought = min((buy.day for buy in paper.buys if buy.account in course.accounts), default=days[0])
        for step in course.stretch.steps:
            first = max(step.first, bought)
            if lacks(sum(day < first for day in days), warmup_of(step.rule), first, days[0], market.listed):
                return True
    return False


def _concerned(paper: Paper, account: str, stretch: Stretch, desk: _Desk) -> bool:
    first, until = stretch.steps[0].first, stretch.until
    return (any(first <= trade.day and (until is None or trade.day <= until) for trade in (*paper.buys, *paper.sales) if trade.account == account)
            or held_before(paper, account, first) > 0)


def held_before(paper: Paper, account: str, day: str) -> Decimal:
    """The shares the records have at the close of the last day before ``day``."""
    moves = [(split[0], 0, split[1]) for split in splits_in(paper, account)] + [
        (trade.day, side, trade.quantity) for side, trades in ((1, paper.buys), (2, paper.sales)) for trade in trades if trade.account == account]
    held = ZERO
    for at, side, value in sorted(moves):
        if at < day:
            held = held * value if side == 0 else held + value if side == 1 else held - value
    return held if held > QUANTITY_TOLERANCE else ZERO


def _under(paper: Paper, courses: Sequence[starts.Course]) -> Paper:
    """The trades of the accounts that are under the rule."""
    accounts = {account for course in courses for account in course.accounts}
    return replace(paper, buys=tuple(buy for buy in paper.buys if buy.account in accounts), sales=tuple(sale for sale in paper.sales if sale.account in accounts))


def _pieces(paper: Paper, ticker: str, courses: Sequence[starts.Course], market: MarketData, last: str, desk: _Desk) -> List[Piece]:
    """Each stretch from its first session on: what he held then is taken over at the close before it."""
    out: List[Piece] = []
    closes = dict(zip(market.raw.index.strftime('%Y-%m-%d'), market.raw['close'].tolist()))
    seen: set = set()
    for whole in courses:
        course = starts.until_now(whole, last)
        if course is None:
            continue
        own = taken_over(paper, course.accounts, course.first, market)
        if not own.buys and not own.sales and own.problem is None:
            continue
        result = replace(check_stock(market, course.stretch, own, desk.profiles, within=WITHIN), paper=replace(own, ticker=ticker))
        held = {buy.id for buy in own.buys}
        out.append(Piece(result, tuple(step.rule for step in course.stretch.steps), tuple(step.first for step in course.stretch.steps), course.versions,
                         course.accounts, course.stretch.until, whole.stretch.until,
                         {buy.day: as_decimal(closes[buy.day]) for buy in own.buys if buy.taken and buy.day in closes}, course.first if held & seen else ''))
        seen |= held
    return out


def _refused(paper: Paper, code: str, fetch: Optional[_Fetch] = None, **values: str) -> _Stock:
    accounts = tuple(dict.fromkeys(trade.account for trade in (*paper.buys, *paper.sales)))
    return _Stock(paper, (Piece(StockResult(paper, Problem(code, values)), (), accounts=accounts),), fetch)


def _doubt(market: MarketData) -> Optional[str]:
    """How far the prices reach is told by ``last_day`` and ``quotes`` already."""
    return msg(' ').join(check.text for check in market.checks if check.status == 'warn' and check.id != 'fresh') or None


def _code_for_the_rules(ticker: str) -> str:
    return FUND if storage.demo_mode() and DEMO_FUND.fullmatch(ticker) else ticker


def market_for(ticker: str, first: str, needs: int, clock, today: Optional[str] = None) -> Optional[MarketData]:
    """The bars from ``needs`` sessions before ``first`` on, of whatever asks for them: the evening, the page, the line before a purchase."""
    today = clock.local_date().isoformat() if today is None else today
    return _market(ticker, first, max(first, today), needs, clock)


def _market(ticker: str, first: str, today: str, needs: int, clock) -> Optional[MarketData]:
    """The stored prices from ``needs`` sessions before the first trade on; None without prices, or without their dividends and splits:
    every dividend would look like a loss. SymbolError for a code there are no prices of."""
    if storage.demo_mode():
        return _demo_market(ticker)
    resolve(ticker)                      # also when nothing is stored at all: one code the update does not take refuses all the others
    try:
        market = stored(ticker, 'real', first, today, needs, now=clock.now)
    except BarsUnavailableError:
        return None
    return None if market is None or market.coverage.actions['checked'] is None else market


def _demo_market(ticker: str) -> Optional[MarketData]:
    """The demo's own daily bars, which agree with its ledger. Those of the demo's backtests do not."""
    bars = demo_bars(ticker)
    if bars.empty:
        return None
    code = _code_for_the_rules(ticker)
    return MarketData.build(code, bars.assign(turnover=float('nan')), facts=facts(code), checks=[checks.demo()])


def results(rule: Rule, records: trade_review.Records, clock) -> List[_Stock]:
    """Every stock under the rule with its pieces, from the same memory as the page's. A stock without a piece waits for its first close."""
    return _worked_out(rule, records, _Choice('all', None, None, frozenset()), clock)[1]


class Tried(NamedTuple):
    """A rule on a stock he holds, before he chooses it."""
    problem: Optional[str] = None        # why there is nothing to say
    fetch: Optional[_Fetch] = None       # prices it lacks
    settled: bool = False                # the close of the day that was asked for is known: a stock that was halted then has none
    stock: Optional[RuleOnStock] = None
    asks: Optional[bool] = None          # it would ask for a sale at the last close


def on_its_bars(rule: Mapping[str, Any], paper: Paper, first: str, last: str, clock) -> Tried:
    """The rule on the bars from ``first`` to ``last``, for shares it would take over at that close."""
    def lay(market: MarketData, needs: int, fetch: Optional[_Fetch], start: _Fetch) -> Tried:
        if market.raw.index[0].strftime('%Y-%m-%d') > last:
            return Tried(words.problem(Problem('no_quotes')), start)
        bars, settled = market.cut(last), _knows(market, paper, last, clock)
        if bars.listed is None and len(bars.raw) < needs:
            return Tried(words.problem(Problem('short_history', {'need': str(needs), 'lacks': str(needs - len(bars.raw))})), start, settled)
        stock = RuleOnStock(bars, rule, paper.market)
        return Tried(None, fetch, settled, stock, bool(stock.exit[-1]))
    return _tried(paper, first, warmup_of(rule), clock, lay)


def asks_at_once(rule: Rule, spec: Mapping[str, Any], records: trade_review.Records, paper: Paper, account: str, clock) -> Tried:
    """What the first evening of ``spec`` would ask for of shares the standing ``rule`` has looked after, unless the prices move: it takes
    over from it with the last close there is, and goes on counting from the same purchases."""
    desk = _desk_known(records, clock)
    key = rule.key, json.dumps(starts.asks(spec), sort_keys=True), paper.key, account
    if key not in desk.tried:
        course = starts.courses(rule.versions, paper.market, paper.ticker, [account])[-1]
        follows = Stretch((*course.stretch.steps, Step(course.stretch.steps[-1].first, spec)))
        first, needs = _reach([course._replace(stretch=follows)], paper)
        desk.tried[key] = _tried(paper, first, needs, clock, partial(_taking_over, course, spec, paper, account, desk))
    return desk.tried[key]


def _taking_over(course: starts.Course, spec: Mapping[str, Any], paper: Paper, account: str, desk: _Desk, market: MarketData, needs: int,
                 fetch: Optional[_Fetch], start: _Fetch) -> Tried:
    last = market.raw.index[-1].strftime('%Y-%m-%d')
    before = tuple(step for step in course.stretch.steps if step.first < last)
    stretch = Stretch((*before, Step(last, spec)))
    own = taken_over(replace(paper, ticker=_code_for_the_rules(paper.ticker)), [account], stretch.steps[0].first, market)
    result = check_stock(market, stretch, own, desk.profiles, within=WITHIN)
    if result.problem is not None:
        return Tried(words.problem(result.problem), start if result.problem.code == 'short_history' else fetch, True)
    if not before:                       # the present rule has not begun: the shares are taken over at this very close
        return Tried(None, fetch, True, None, bool(RuleOnStock(market, spec, paper.market).exit[-1]))
    return Tried(None, fetch, True, None, any(row.asked is not None and row.asked.decided == last and row.status in ('due', 'missed') and row.again is None
                                              for row in result.rows))


def _tried(paper: Paper, first: str, needs: int, clock, lay: Callable[..., Tried]) -> Tried:
    """``lay`` with the bars, the bars that are missing at their end, and what to ask for when they begin too late."""
    start = max((date.fromisoformat(first) - timedelta(days=warmup_calendar_days(needs))).isoformat(), FIRST_DAY)
    try:
        market = market_for(paper.ticker, first, needs, clock)
        if market is None:
            return Tried(words.problem(Problem('no_quotes')), None if storage.demo_mode() else _Fetch(None, start))
        bad = next((check for check in market.checks if check.status == 'bad'), None)
        if bad is not None:
            return Tried(words.problem(Problem('quality', {'text': checks.finding(bad.text)})))
        last = market.raw.index[-1].strftime('%Y-%m-%d')
        late = _Fetch(last, None) if market.coverage is not None and market.coverage.ends_early else None
        return lay(market, needs, late, late if storage.demo_mode() else _Fetch(last, start))
    except (SymbolError, InstrumentError):
        return Tried(words.problem(Problem('unsupported')))
    except Exception as exc:
        logger.warning('the rule could not be laid on %s: %s', paper.ticker, type(exc).__name__)
        return Tried(words.problem(Problem('failed')))


class Verdict(NamedTuple):
    """What the standing rule says to a purchase that is not booked yet. ``code`` None: it asks for it, or has nothing to say."""
    code: Optional[str] = None           # no_signal, adding, cooldown, late, sold_since, asks_sale, exit_true; no_quotes
    past: bool = False                   # the bar of its day is known: the verdict is that of 按规则对账
    to: Optional[str] = None             # the last close it rests on
    day: Optional[str] = None            # of the rule's purchase, its sale or its request
    sessions: Optional[int] = None
    rule: Optional[Mapping[str, Any]] = None                  # the version that speaks
    places: Tuple[int, ...] = ()         # exit_true: the conditions that are true
    start: Optional[str] = None          # no_quotes: from which day prices are needed


def before_purchase(rule: Rule, records: trade_review.Records, paper: Paper, buy: Buy, clock) -> Verdict:
    """The answer for one purchase of ``paper``, a stock that may be new: nothing of the account it is for is looked at beside this stock."""
    desk = _desk_known(records, clock)
    paper = next((known for known in desk.papers if known.key == paper.key), paper)
    mine_ = starts.courses(rule.versions, paper.market, paper.ticker, [buy.account])
    if not mine_ or mine_[-1].stretch.until is not None or buy.day < mine_[-1].first:
        return Verdict()
    course = mine_[-1]
    try:
        first, needs = _reach(_courses(rule, paper, desk) or [course], paper)
        first = min(first, course.first)
        market = market_for(paper.ticker, first, needs, clock)
        if market is None:
            start = max((date.fromisoformat(first) - timedelta(days=warmup_calendar_days(needs))).isoformat(), FIRST_DAY)
            return Verdict('no_quotes', start=start)
        if any(check.status == 'bad' for check in market.checks):
            return Verdict()
        last = market.raw.index[-1].strftime('%Y-%m-%d')
        asked = replace(paper, ticker=_code_for_the_rules(paper.ticker))
        if buy.day <= last:
            return _verdict_of_the_report(asked, course, buy, market, last, desk)
        stock = RuleOnStock(market, course.stretch, paper.market)
        own = taken_over(asked, [buy.account], course.first, market)
        result = check_stock(market, course.stretch, own, desk.profiles, within=WITHIN) if own.buys or own.sales or own.problem else None
        if result is not None and result.problem is not None:
            return Verdict()
        found = course_.before_purchase(result, stock, buy.account, buy.quantity, buy.day, WITHIN)
        return Verdict() if found is None else Verdict(found.code, False, last, found.day, found.sessions, stock.rule, found.places)
    except (SymbolError, InstrumentError):
        return Verdict()
    except Exception as exc:
        logger.warning('the rule could not be asked about a purchase of %s: %s', paper.ticker, type(exc).__name__)
        return Verdict()


def _verdict_of_the_report(paper: Paper, course: starts.Course, buy: Buy, market: MarketData, last: str, desk: _Desk) -> Verdict:
    """A purchase on a day whose bar is there, as 按规则对账 will call it once it is booked."""
    own = taken_over(replace(paper, buys=(*paper.buys, buy)), [buy.account], course.first, market)
    result = check_stock(market, course.stretch, own, desk.profiles, within=WITHIN)
    row = next((row for row in result.bought if row.buy.id == buy.id), None)
    if row is None:
        return Verdict()
    rule = [step.rule for step in course.stretch.steps if step.first <= buy.day][-1]
    return Verdict(row.why, True, last, row.rule.day if row.rule is not None else row.last_signal, row.sessions, rule)


def _desk_known(records: trade_review.Records, clock) -> _Desk:
    with _lock:
        return _desk_of(records, clock)


def once(key: tuple, work: Callable[[], Any], records: trade_review.Records, clock) -> Any:
    """What ``work`` gives, kept until a record, a price or the last session changes."""
    desk = _desk_known(records, clock)
    if key not in desk.others:
        desk.others[key] = work()
    return desk.others[key]


def _knows(market: MarketData, paper: Paper, day: str, clock) -> bool:
    """The bars say what the close of ``day`` was, or that there was none."""
    if market.raw.index[-1].strftime('%Y-%m-%d') >= day:
        return True
    code = starts.MARKETS[paper.market]
    last = last_settled_session(code, clock.local_date(code), clock.now())
    return market.coverage is not None and not market.coverage.ends_early and last is not None and last.strftime('%Y-%m-%d') >= day


def _worked_out(rule: Rule, records: trade_review.Records, choice: '_Choice', clock) -> Tuple[_Desk, List[_Stock]]:
    """The stocks of the question first, those traded last at the head, then the others: what he bought earlier may still have a
    sale to be made. At most ``MOST`` are worked out; the rest of the chosen ones say so."""
    with _lock:                                                  # a second question waits for the first
        desk = _desk_of(records, clock)
        done = desk.results.setdefault(rule.key, {})
        desk.results.move_to_end(rule.key)
        while len(desk.results) > KEPT_RULES:
            desk.results.popitem(last=False)
        papers_ = desk.papers if not rule.versions else [paper for paper in desk.papers if _courses(rule, paper, desk)]
        chosen = [paper for paper in papers_ if choice.concerns(paper)]
        others = [paper for paper in papers_ if not choice.concerns(paper)]
        wanted = [*chosen, *others][:MOST]
        for paper in wanted:
            if paper.key not in done:
                done[paper.key] = _work_out(rule, paper, desk, clock)
        found = [done[paper.key] for paper in wanted]
        return desk, found + [_refused(paper, 'most', most=str(MOST)) for paper in chosen[MOST:]]


# -- what a question chooses, and its figures --------------------------------------------------------------

@dataclass(frozen=True)
class _Choice:
    range: str
    since: Optional[str]                 # the first day of the period; None: everything
    account: Optional[str]
    skip: FrozenSet[str]

    def account_is(self, account: str) -> bool:
        return self.account in (None, account)

    def takes(self, buy) -> bool:
        """A purchase by its day. Shares that were there when the records begin have none and belong to the whole history only."""
        day = buy.bought if buy.taken else None if buy.price is None else buy.day
        return self.account_is(buy.account) and (self.since is None or day is not None and day >= self.since)

    def concerns(self, paper: Paper) -> bool:
        """A stock with a purchase or a beginning of the question; in the whole history also shares nobody can say the purchase of."""
        if paper.buys:
            return any(map(self.takes, paper.buys))
        return self.since is None and (self.account is None or any(sale.account == self.account for sale in paper.sales))


class Rates:
    """CNY for one unit of a currency, asked for when a foreign stock needs it."""

    def __init__(self, ask: Callable[[], Mapping[str, Any]]):
        self._ask, self._found = ask, None

    def of(self, currency: str) -> Optional[Decimal]:
        if currency == 'CNY':
            return ONE
        if self._found is None:
            self._found = self._ask()
        entry = self._found.get(currency)
        return entry.rate if entry is not None and entry.rate is not None and entry.rate > 0 else None


class _Picked:
    """What the question chooses of one stock: the rows in words, and their sums."""

    def __init__(self, stock: _Stock, choice: _Choice, rule: Rule, rates: Rates):
        self.stock, self.paper = stock, stock.paper
        pieces, asked = stock.pieces, [piece for piece in stock.pieces if choice.concerns(piece.paper)]
        good = self.good = [piece for piece in pieces if piece.result.problem is None]
        self.skipped = self.paper.ticker in choice.skip
        self.shown = bool(asked)
        self.last = (asked or pieces)[-1].result                   # says how far the prices reach
        #: Each purchase once, also when a later stretch has taken its shares over.
        self.buys = [buy for buy in {buy.id: buy for piece in pieces for buy in piece.buys}.values() if choice.takes(buy)]
        self.withheld = [(piece, words.problem(piece.result.problem)) for piece in asked if piece.result.problem is not None]
        self.refused = [(buy, words.problem(why)) for piece in good for buy, why in piece.result.refused if choice.takes(buy)]
        self.later = [(side, trade) for side, trade in {trade.id: (side, trade) for piece in pieces for side, trade in piece.later}.values()
                      if choice.account_is(trade.account)]
        self.verdicts: Dict[str, Optional[str]] = {}               # of the purchases that were judged
        for piece in good:
            apart = {buy.id for buy, _ in piece.result.refused} | {trade.id for _, trade in piece.result.later}
            for buy in piece.buys:
                if buy.id not in apart and choice.takes(buy):
                    self.verdicts[buy.id] = self.verdicts.get(buy.id) or piece.result.verdicts.get(buy.id)
        self.judged = [buy for buy in self.buys if buy.id in self.verdicts]
        self.rate = rates.of(self.paper.currency) if self.judged else None
        self.no_rate = None if self.rate is not None else trade_review.NO_RATE.format(currency=self.paper.currency)
        told = [(piece, _Said(self, piece, rule)) for piece in pieces]
        self.rows = [(row, said.sale(row)) for piece, said in told for row in piece.result.rows if choice.takes(row.buy)]
        self.bought = [(row, said.purchase(row)) for piece, said in told for row in piece.result.bought if choice.takes(row.buy)]
        self.not_bought = [said.not_bought(row) for piece, said in told for row in piece.result.not_bought
                           if choice.account_is(row.account) and (choice.since is None or row.signal >= choice.since)]
        self.waiting = [(self.paper.ticker, *_order(row)) for piece in stock.pieces for row in piece.result.rows
                        if piece.ends is None and row.status in ('missed', 'due') and row.again is None and choice.account_is(row.buy.account)
                        and not choice.takes(row.buy)]

    @property
    def holding(self) -> int:
        """Purchases of which both still hold shares and the rule has not asked."""
        held = {purchase for piece in self.good if piece.ends is None for purchase in piece.result.holding}
        return sum(buy.id in held for buy in self.judged)

    @property
    def reason(self) -> Optional[str]:
        """Why there is no figure of the stock, or none in CNY."""
        if not self.judged:
            return self.withheld[0][1] if self.withheld else self.refused[0][1] if self.refused else words.ALL_LATER
        return self.no_rate if None in self.in_cny(PARTS) else None

    def difference(self, parts: Iterable[str]) -> Optional[Decimal]:
        """In the stock's own currency; None when nothing of it was judged."""
        if not self.judged:
            return None
        return sum([row.difference for row, _ in self.rows if row.counted and row.status in parts]
                   + [row.result for row, _ in self.bought if 'bought' in parts], ZERO)

    def in_cny(self, parts: Iterable[str]) -> List[Optional[str]]:
        """The printed amounts of the parts, so that what is added up is what can be read."""
        return ([told['difference_cny'] for row, told in self.rows if row.counted and row.status in parts]
                + [told['result_cny'] for _, told in self.bought if 'bought' in parts])

    def estimated(self) -> int:
        """Trades taken from the daily snapshots among those that were judged."""
        seen = {row.sale_id for row, _ in self.rows} | {part.event_id for row, _ in self.bought for part in row.parts}
        sales = {sale.id: sale for piece in self.good for sale in piece.paper.sales if sale.id in seen}
        return sum(buy.estimated for buy in self.judged) + sum(sale.estimated for sale in sales.values())

    def told(self) -> dict:
        """The stock's line in ``stocks``."""
        return {'ticker': self.paper.ticker, 'name': self.paper.name, 'currency': self.paper.currency, 'last_day': self.last.last_day,
                'last_close': exact(self.last.last_close),
                'departed': money(self.difference(DEPARTED)), 'departed_cny': _sum_cny(self.in_cny(DEPARTED), self.judged),
                'difference': money(self.difference(PARTS)), 'difference_cny': _sum_cny(self.in_cny(PARTS), self.judged),
                'skipped': self.skipped, 'reason': self.reason, 'doubt': self.stock.doubt}


def _sum_cny(amounts: Sequence[Optional[str]], known: Any = True) -> Optional[str]:
    """None when one of them is missing, or when nothing was ``known`` at all."""
    return money(sum(map(Decimal, amounts), ZERO)) if known and None not in amounts else None


def _order(row: SaleRow) -> tuple:
    """The sale the rule asked for. Purchases that are sold on one day at one price are one order."""
    return row.buy.account, row.asked.day or row.asked.decided, row.asked.price


# -- the rows in words -----------------------------------------------------------------------------------

class _Said:
    """The rows of one piece of a stock as the page gets them."""

    def __init__(self, picked: _Picked, piece: Piece, rule: Rule):
        self.paper, self.result, self.rate, self.no_rate = piece.paper, piece.result, picked.rate, picked.no_rate
        self.piece, self.saved_at, self.labels = piece, rule.saved_at, [words.conditions(spec) for spec in piece.rules]
        self.standing = rule.kind == MINE
        self.estimated = {trade.id for trade in (*self.paper.buys, *self.paper.sales) if trade.estimated}
        #: A stretch that has ended: the close at which what is still open is valued, its first and last session, and whether the whole rule
        #: was stopped or only this stock left out.
        self.ended = None if piece.ends is None else {
            'day': self.result.last_day, 'close': exact(self.result.last_close), 'from': piece.firsts[0] if piece.firsts else None, 'until': piece.ends,
            'stopped': starts.stopped_after(rule.versions, self.paper.market, piece.ends)}

    def _of(self, account: str) -> dict:
        return {'ticker': self.paper.ticker, 'name': self.paper.name, 'account': account, 'currency': self.paper.currency}

    def _event(self, trade_id: Optional[str]) -> Optional[str]:
        """The ledger's id; a trade seen in the snapshots has none."""
        return None if trade_id in self.estimated else trade_id

    def _cny(self, amount: Optional[Decimal]) -> Optional[str]:
        return None if amount is None or self.rate is None else money(amount * self.rate)

    def _went_on(self, sold: Union[SaleRow, Part], side: Optional[Side]) -> dict:
        """The standing rule only: a sale in time against the same shares held on for 20 sessions, or until he bought them back; None as long as
        that is not over (``core.my_rule.cases``)."""
        if not self.standing:
            return {}
        if sold.held_on is None:
            return {'held_on': None}
        gain = side.net - sold.held_on
        return {'held_on': {'until': sold.held_until, 'net': money(sold.held_on), 'difference': money(gain), 'difference_cny': self._cny(gain)}}

    def _before(self, day: str) -> bool:
        return self.saved_at is not None and day < self.saved_at

    def _entry(self, signal: str, places: Iterable[int]) -> List[str]:
        """The entry conditions that were true, by the version of that day."""
        return words.named(places, self.labels[self.piece.step_of(signal)])

    def _buy(self, buy: Buy) -> dict:
        """The purchase of a row. Shares that were held when the standing rule began have no price here: they count from ``taken``."""
        day = buy.bought if buy.taken else None if buy.price is None else buy.day
        taken = self.piece.taken.get(buy.day) if buy.taken else None
        return {'event_id': None if day is None else self._event(buy.id), 'day': day, 'quantity': exact(buy.quantity), 'price': exact(buy.price),
                'taken': None if taken is None else {'day': buy.day, 'price': exact(taken)}}

    def _still_held(self, row: SaleRow) -> dict:
        """The shares of a purchase nobody asked for that are still there: such a row has no sides of its own."""
        now = still_held(self.result, row)
        then = now
        for day, ratio in splits_in(self.paper, row.buy.account):
            if row.asked.day is not None and day > row.asked.day:
                then /= ratio
        return {'rule': plain(then), 'actual': plain(now)}

    def sale(self, row: SaleRow) -> dict:
        buy, asked, again = row.buy, row.asked, row.again
        spec, labels = self.piece.rules[row.step], self.labels[row.step]
        return {
            'id': row_id(self.piece, row), **self._of(buy.account), 'status': row.status, 'counted': row.counted,
            'day': row.day, 'sessions': row.sessions,
            'buy': self._buy(buy),
            'shares': {'rule': plain(row.rule.shares), 'actual': plain(row.actual.shares)} if row.counted else self._still_held(row),
            'rule': {'decided': asked and asked.decided, 'day': asked and asked.day, 'reason': asked and asked.reason,
                     'because': words.because(asked, spec, labels) if asked else [],
                     'seen': words.seen(asked, spec) if asked else [],
                     'close': exact(asked.close) if asked else None, 'level': exact(level_of(asked, spec, self.paper)) if asked else None,
                     'own': None if row.own is None else {'day': row.own[0], 'price': exact(row.own[1])},
                     **(_side(row.rule) if row.counted else {**NO_AMOUNTS, 'price': exact(asked.price)})},
            'actual': {'event_id': self._event(row.sale_id), 'day': row.actual.day, **_side(row.actual)} if row.counted
            else {'event_id': None, 'day': None, **NO_AMOUNTS},
            'again': None if again is None else {'by': again.by, 'event_id': self._event(again.event_id), 'day': again.day,
                                                 'price': exact(again.price), 'fee': money(again.fee)},
            'splits': _splits(row.splits),
            'difference': money(row.difference), 'difference_cny': self._cny(row.difference), **self._went_on(row, row.actual),
            'reason': self.no_rate if row.counted else words.IN_PURCHASES, 'ended': self.ended,
            'before_rule': self._before(row.day if row.status == 'early' else asked.decided),
            'estimated': not self.estimated.isdisjoint((buy.id, row.sale_id, again and again.event_id))}

    def purchase(self, row: BuyRow) -> dict:
        buy, own = row.buy, row.rule
        return {
            'id': purchase_id(self.piece, row), **self._of(buy.account), 'event_id': self._event(buy.id), 'day': buy.day,
            'quantity': exact(buy.quantity), 'price': exact(buy.price), 'why': row.why, 'last_signal': row.last_signal,
            'sessions': row.sessions, 'shares': plain(row.shares), 'fee': money(row.fee), 'cost': money(row.cost),
            'rule': None if own is None else {
                'signal': own.signal, 'because': self._entry(own.signal, own.conditions), 'day': own.day, 'price': exact(own.price),
                'quantity': None if own.quantity is None else plain(own.quantity),
                'fee': money(own.fee), 'dividends': money(own.dividends), 'cost': money(own.cost)},
            'parts': [{'kind': part.kind, 'event_id': self._event(part.event_id), 'day': part.day, 'shares': plain(part.side.shares),
                       **_side(part.side), **self._went_on(part, part.side)} for part in row.parts],
            'splits': _splits(row.splits), 'result': money(row.result), 'result_cny': self._cny(row.result), 'reason': self.no_rate, 'ended': self.ended,
            'before_rule': self._before(buy.day),
            'estimated': not self.estimated.isdisjoint((buy.id, *(part.event_id for part in row.parts)))}

    def not_bought(self, row: NotBought) -> dict:
        return {
            'id': f'{self.paper.ticker}|{row.account}|{row.signal}', **self._of(row.account), 'signal': row.signal,
            'because': self._entry(row.signal, row.conditions), 'day': row.day, 'price': exact(row.price), 'sold': row.sold,
            'sold_price': exact(row.sold_price), 'last_close': exact(self.result.last_close) if row.sold is None else None,
            'change_pct': money(row.change * 100)}


def row_id(piece: Piece, row: SaleRow) -> str:
    """The rows of a second stretch of the same purchase begin to count again and end with its first session."""
    return '|'.join([piece.paper.ticker, row.buy.id, str(row.number), *([piece.mark] if piece.mark else [])])


def purchase_id(piece: Piece, row: BuyRow) -> str:
    return f'{piece.paper.ticker}|{row.buy.id}'


def still_held(result: StockResult, row: SaleRow) -> Decimal:
    """The shares of a purchase nobody asked for that are still there, as they are counted now: its row has no sides of its own."""
    return sum((part.side.shares for bought in result.bought if bought.buy.id == row.buy.id for part in bought.parts if part.kind == 'held'), ZERO)


def level_of(asked: Asked, spec: Mapping[str, Any], paper: Paper) -> Optional[Decimal]:
    """The price of the stop, the target or the trailing line itself; None when something else sells or nobody knows from where it counts."""
    if asked.reason not in ('stop', 'target', 'trailing') or asked.anchor is None:
        return None
    return level(asked.anchor, asked.reason, spec, paper, asked.decided)


def level(since: Decimal, reason: str, spec: Mapping[str, Any], paper: Paper, day: str) -> Decimal:
    """The price that is the rule's percentage away from ``since``, on the tick of ``day`` as an order has it."""
    share = Decimal(str(spec[f'{reason}_pct'])) / 100
    price = since * (1 + share if reason == 'target' else 1 - share)
    return as_decimal(order_level(price, tick_size(_code_for_the_rules(paper.ticker), day, price, market=paper.market), 'sell', reason))


NO_AMOUNTS = dict.fromkeys(('price', 'gross', 'fee', 'dividends', 'tax', 'net'))


def _splits(found: Iterable[Tuple[str, Decimal]]) -> List[dict]:
    return [{'day': day, 'ratio': plain(ratio)} for day, ratio in found]


def _side(side: Side) -> dict:
    return {'price': exact(side.price), 'gross': money(side.gross), 'fee': money(side.fee), 'dividends': money(side.dividends),
            'tax': money(side.tax), 'net': money(side.net)}


# -- the answer ------------------------------------------------------------------------------------------

def check(rule_id: str, range_key: str = 'all', account: Optional[str] = None, skip: Iterable[str] = ()) -> dict:
    """The ``GET /api/rule-check`` payload. RuleUnknown, RuleUnusable, trade_review.UnknownAccount, trade_review.ReviewUnavailable."""
    return check_rule(find(rule_id), range_key, account, skip)


def check_rule(rule: Rule, range_key: str = 'all', account: Optional[str] = None, skip: Iterable[str] = ()) -> dict:
    runtime = get_market_runtime()
    records = trade_review.load_records(runtime.clock.local_date().isoformat())
    if rule.versions:
        rule = mine(paper.market for paper in papers(records))
    if account is not None and account not in records.accounts:
        raise trade_review.UnknownAccount(account)
    choice = _Choice(range_key, trade_review.range_start(range_key, records.today), account, frozenset(skip))
    desk, stocks = _worked_out(rule, records, choice, runtime.clock)
    rates = Rates(runtime.quotes.fx)
    found = [_picked(stock, choice, rule, rates) for stock in stocks if stock.pieces]
    answer = _answer(rule, found, choice, desk)
    if rule.versions:
        answer['waiting'] = _waiting(rule, stocks, choice, desk)
    names.name_rows([row for part in ('rows', 'bought', 'not_bought', 'stocks', 'not_judged', 'later') for row in answer[part]])
    return answer


def _waiting(rule: Rule, stocks: Sequence[_Stock], choice: _Choice, desk: _Desk) -> dict:
    """``mine``: how many stocks he holds the rule looks after without having seen a close yet, and the first session of each of their markets."""
    begun = {(stock.paper.key, account) for stock in stocks for piece in stock.pieces if piece.ends is None for account in piece.accounts}
    held = {(line.key, line.account) for line in desk.records.lines if line.now is not None and line.now > QUANTITY_TOLERANCE and choice.account_is(line.account)}
    known, found, first = {stock.paper.key for stock in stocks}, set(), {}
    for paper in desk.papers:
        accounts = [account for key, account in held - begun if key == paper.key]
        for course in starts.courses(rule.versions, paper.market, paper.ticker, accounts):
            if course.stretch.until is None and (paper.key in known or course.first > desk.records.today):
                found.add(paper.key)
                first[paper.market] = min(course.first, first.get(paper.market, course.first))
    return {'stocks': len(found), 'starts': first}


def _picked(stock: _Stock, choice: _Choice, rule: Rule, rates: Rates) -> _Picked:
    try:
        return _Picked(stock, choice, rule, rates)
    except Exception as exc:
        logger.warning('the rule check of %s could not be told: %s', stock.paper.ticker, type(exc).__name__)
        return _Picked(_refused(stock.paper, 'failed', stock.fetch), choice, rule, rates)


def _answer(rule: Rule, found: Sequence[_Picked], choice: _Choice, desk: _Desk) -> dict:
    kept = [stock for stock in found if not stock.skipped]
    shown = [stock for stock in kept if stock.shown]             # the others were bought before the period
    judged = [stock for stock in shown if stock.judged]
    rows = sorted((pair for stock in kept for pair in stock.rows), key=lambda pair: (pair[1]['day'], pair[1]['ticker'], pair[1]['id']))
    bought = sorted((told for stock in kept for _, told in stock.bought), key=lambda told: (told['day'], told['id']))
    not_bought = sorted((told for stock in kept for told in stock.not_bought), key=lambda told: (told['ticker'], told['account']))
    not_bought.sort(key=lambda told: told['signal'], reverse=True)
    verdicts = Counter(verdict for stock in judged for verdict in stock.verdicts.values())
    things = _things(rows, bought)
    departures = [told for row, told in rows if row.counted and row.status in DEPARTURES]
    kind, first = ('sale', departures) if departures else ('buy', bought)
    first = min(first, key=lambda told: (told['day'], told['id']), default=None)
    departed = [things[part].values() for part in DEPARTED]
    last_days = [stock.last.last_day for stock in judged]
    return {
        'rule': rule.told(), 'range': choice.range, 'from': choice.since, 'to': max(last_days, default=None), 'to_oldest': min(last_days, default=None),
        'account': choice.account, 'accounts': list(desk.records.accounts), 'within': WITHIN,
        'counts': {
            'purchases': sum(buy.price is not None for stock in shown for buy in stock.buys),
            'judged': sum(verdict != 'back' for stock in judged for verdict in stock.verdicts.values()),
            'before_rule': sum(any(told['before_rule'] for told in thing) for part in departed for thing in part),
            'estimated': sum(stock.estimated() for stock in judged),
            'holding': sum(stock.holding for stock in judged),
            'older': len({order for stock in kept for order in stock.waiting}), 'not_bought': len(not_bought)},
        'first': None if first is None else {'kind': kind, 'id': first['id'], 'day': first['day']},
        'total': _total(found, judged, things, desk.records, rule),
        'purchases': {name: verdicts[name] for name in ('asked', 'late', 'not_asked', 'back', 'unknown')}
        if rule.judges else None,
        'rows': [told for _, told in rows], 'bought': bought, 'not_bought': not_bought[:MOST_NOT_BOUGHT],
        'stocks': [stock.told() for stock in found if stock.shown],
        'not_judged': _not_judged(shown), 'later': _later(shown), 'funds': any(map(choice.account_is, desk.with_funds)),
        'quotes': _quotes(shown),
        'proof': {'checked': sum(piece.result.checked for stock in shown for piece in stock.stock.pieces),
                  'withheld': sum(any(piece.result.problem.code == 'two_ways' for piece, _ in stock.withheld) for stock in shown)}}


def _things(rows: Sequence[Tuple[SaleRow, dict]], bought: Sequence[dict]) -> Dict[str, Dict[Any, List[dict]]]:
    """For each part what a person can find in his ledger or on a chart, with its rows: a sale of his, or a sale the rule asked for,
    may be of several purchases and is one thing."""
    found: Dict[str, Dict[Any, List[dict]]] = {part: {} for part in PARTS}
    for told in bought:
        found['bought'][told['id']] = [told]
    for row, told in rows:
        if row.counted:
            thing = row.sale_id if row.status in HIS_SALE else _order(row)
            found[row.status].setdefault((told['ticker'], thing), []).append(told)
    return found


def _total(found: Sequence[_Picked], judged: Sequence[_Picked], things: Mapping[str, Mapping], records: trade_review.Records, rule: Rule) -> dict:
    parts = {part: _sum_cny([amount for stock in judged for amount in stock.in_cny([part])], judged) for part in PARTS}
    currencies = dict.fromkeys(stock.paper.currency for stock in judged)
    summed = {name: _sum_cny([parts[part] for part in of]) for name, of in (('departed_cny', DEPARTED), ('difference_cny', PARTS))}
    shown = [stock for stock in found if stock.shown]
    if judged:
        reason = next((stock.reason for stock in judged if stock.reason), None)
    elif not records.accounts:
        reason = trade_review.NO_RECORDS
    elif not found and rule.versions:
        reason = words.NOTHING_YET.format(day=rule.saved_at)
    elif not shown:
        reason = words.NO_PURCHASES
    elif all(stock.skipped for stock in shown):
        reason = words.ALL_SKIPPED
    elif all(stock.reason is words.ALL_LATER for stock in shown if not stock.skipped):
        reason = words.ALL_LATER
    else:
        reason = words.NOTHING_JUDGED
    return {**summed, 'reason': reason,
            'by_currency': [{'currency': currency, **{name: money(sum((stock.difference(of) for stock in judged if stock.paper.currency == currency), ZERO))
                                                      for name, of in (('departed', DEPARTED), ('difference', PARTS))}} for currency in currencies],
            'parts': {part: {'count': len(things[part]), 'difference_cny': parts[part]} for part in PARTS}}


def _not_judged(shown: Sequence[_Picked]) -> List[dict]:
    """Stocks that are withheld, then the shares of beginnings."""
    def line(stock: _Picked, accounts: Iterable[str], quantity: Optional[Decimal], why: str) -> dict:
        named = {*accounts}
        return {'ticker': stock.paper.ticker, 'name': stock.paper.name, 'account': named.pop() if len(named) == 1 else None, 'day': None,
                'quantity': exact(quantity), 'reason': why}
    return ([line(stock, (trade.account for trade in piece.paper.buys or piece.paper.sales), None, why) for stock in shown for piece, why in stock.withheld]
            + [line(stock, [buy.account], buy.quantity, why) for stock in shown for buy, why in stock.refused])


def _later(shown: Sequence[_Picked]) -> List[dict]:
    found = [{'ticker': stock.paper.ticker, 'name': stock.paper.name, 'account': trade.account, 'day': trade.day, 'side': side,
              'quantity': exact(trade.quantity)} for stock in shown for side, trade in stock.later]
    return sorted(found, key=lambda told: (told['day'], told['ticker']))


def _quotes(shown: Sequence[_Picked]) -> dict:
    """The stocks whose prices are missing or end too early, and what to ask ``POST /api/backtest/data/update`` for."""
    behind = [(stock.paper.ticker, stock.stock.fetch) for stock in shown if stock.stock.fetch is not None]
    now = behind[:MOST_UPDATED]
    return {'behind': [{'ticker': ticker, 'last_day': fetch.last_day} for ticker, fetch in behind],
            'update': {'tickers': [ticker for ticker, _ in now], 'start': min((fetch.start for _, fetch in now if fetch.start), default=None)}
            if now else None}
