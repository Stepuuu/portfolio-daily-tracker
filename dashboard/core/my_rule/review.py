"""我的规则: looking back. The answers of ``/api/my-rule/reflection``, ``/compare`` and ``/earlier``.

    reflection(clock, range_key, account, skip)     照做 and 没照做, better and worse, and what he said about it: of the rows of the answer of
                                                    按规则对账 to the same question, whose amounts these are
    compare(rule_id, clock)                         the present rule beside another one, both laid over all his trades
    earlier(rule_id, clock)                         the same two on quotes from before his first trade, for rules that only sell

Three questions that are never mixed into one number. A reading writes nothing and downloads nothing."""
from __future__ import annotations

import json
import logging
from dataclasses import replace
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any, Collection, Dict, Iterable, List, Mapping, NamedTuple, Optional, Sequence, Tuple

from backtesting import storage
from backtesting.data import checks
from backtesting.data.repository import warmup_calendar_days
from backtesting.data.symbols import SymbolError
from backtesting.strategies import library
from backtesting.strategies.spec import check_spec
from core.market import names
from core.market.calendar import SessionClock
from core.market.instruments import InstrumentError
from core.market.runtime import get_market_runtime
from core.market.today import money
from core.my_rule import cases, compare as compare_, earlier as earlier_, reflect, service, starts, words
from core.my_rule.store import Version
from core.rule_check import service as check
from core.rule_check import words as check_words
from core.rule_check.course import two_rules
from core.rule_check.follow import warmup_of
from core.rule_check.model import Problem
from core.rule_check.papers import lacks
from core.trade_review import SHORT_DAYS

logger = logging.getLogger(__name__)

ZERO = Decimal(0)
MOST_STOCKS = 6                          # of his that the two rules are tried on in earlier years: as many as the page 比方法 takes
A_YEAR = timedelta(days=365)             # so long the rule from before a change runs along
HALF_A_YEAR = timedelta(days=200)        # more than ``earlier.AFTER`` sessions
#: What a case is, by the first part of its key.
WHAT = {'sale': 'on_time', 'buy': 'bought'}


# -- the reflection --------------------------------------------------------------------------------------

def reflection(clock: SessionClock, range_key: str = 'all', account: Optional[str] = None, skip: Iterable[str] = ()) -> dict:
    """The ``GET /api/my-rule/reflection`` payload. service.Unknown before the first rule; else the errors of ``check.check``."""
    desk, skip = service._Desk(clock), tuple(skip)
    if check.mine() is None:
        raise service.Unknown(words.NO_RULE_YET)
    answer = check.check(check.MINE, range_key, account, skip)
    rows = {row['id']: row for row in (*answer['rows'], *answer['bought'])}
    done = reflect.placed(cases.of(desk.stocks, rows), reflect.printed(answer))
    said = {row.id: (row.kind, row.subject) for row in service._rows(desk) if row.id in rows}
    spans = answer['rule']['spans']
    since = spans[0]['from'] if spans else answer['rule']['saved_at']
    # Where nothing could be compared nobody knows whether it has asked.
    filtered = range_key != 'all' or account is not None or bool(skip)
    asked = filtered or not answer['counts']['judged'] or any(row['rule']['decided'] for row in answer['rows'])
    details = [_told(desk, one, rows, said) for one in done]
    say = reflect.say(done, desk.day(since), asked)
    current, _ = service._in_force(desk)
    if current and done:
        same = {v.id for v in desk.versions if not v.stopped and starts.asks(v.rule) == starts.asks(current.rule)}
        previous = sum(one.case.version not in same for one in done)
        if previous:
            start = current
            for version in reversed(desk.versions):
                if version.id > current.id:
                    continue
                if version.id not in same:
                    break
                start = version
            first = min(start.starts[paper.market] for paper in desk.papers.values())
            say = [{'code': 'versions', 'text': words.versions_in_review(desk.day(first), previous)}]
    return {
        'since': since, 'to': answer['to'], 'until': spans[-1]['until'] if spans else None, 'reason': answer['total']['reason'],
        'few': cases.FEW, 'days': cases.DAYS, 'sessions': SHORT_DAYS, **reflect.table(done, answer['total']['departed_cny']),
        'say': say, 'reasons': _reasons(details), 'cases': details,
        'shadow': _shadow(desk, account, {ticker.upper() for ticker in skip})}


def _told(desk: Any, one: reflect.Done, rows: Mapping[str, dict], said: Mapping[str, Tuple[str, str]]) -> dict:
    """One case, with the rows it is made of and what he said about it."""
    ids = list(dict.fromkeys(name for name, _ in one.case.rows))
    row = rows[ids[0]]
    answers = [answer for subject in dict.fromkeys(said[name] for name in ids if name in said) for answer in desk.answers_of(*subject)[-1:]]
    return {'followed': one.case.followed, 'state': one.state, 'what': WHAT.get(one.case.key[0], one.case.key[0]), 'day': one.case.day, 'until': one.case.until,
            **{name: row[name] for name in ('ticker', 'name', 'account')}, 'cny': money(one.cny), 'rows': ids, 'answer': answers[-1] if answers else None}


def _reasons(details: Sequence[dict]) -> List[dict]:
    """Count the very cases that open under each reason, including split sales."""
    kinds = {'missed': 'ask', 'late': 'ask', 'early': 'sale', 'bought': 'buy'}
    counts: Dict[Tuple[str, str], int] = {}
    for case in details:
        if case['followed'] or not case['answer']:
            continue
        key = (kinds[case['what']], case['answer']['code'])
        counts[key] = counts.get(key, 0) + 1
    place = {(kind, code): number for number, (kind, code) in enumerate((kind, code) for kind in words.OPTIONS for code, _ in words.OPTIONS[kind])}
    return [{'kind': kind, 'code': code, 'label': words.label(kind, code), 'count': count}
            for (kind, code), count in sorted(counts.items(), key=lambda item: (-item[1], place[item[0]]))]


# -- the rule from before the last change, running along ---------------------------------------------------

def _last_change(versions: Sequence[Version], markets: Collection[str]) -> Optional[Tuple[Version, Version]]:
    """(the version before it, the first with the present text). None: it is the first text since the rule began, or it was stopped."""
    held = {version.id for word in markets for version in starts.begun(versions, word)}
    kept = [version for version in versions if version.id in held]
    if not kept or kept[-1].stopped:
        return None
    for before, version in zip(kept[-2::-1], kept[:0:-1]):
        if before.stopped:
            return None
        if starts.asks(before.rule) != starts.asks(version.rule):
            return before, version
    return None


def _shadow(desk: Any, account: Optional[str], skip: Collection[str]) -> Optional[dict]:
    """The course without the last change against the one with it, for a year or until the next change. It never asks for anything."""
    markets = {paper.market for paper in desk.papers.values()}
    change = _last_change(desk.versions, markets)
    if change is None:
        return None
    before, version = change
    since = min(version.starts[word] for word in markets)
    if date.fromisoformat(since) + A_YEAR < date.fromisoformat(desk.today):
        return None
    without = tuple(replace(one, rule=before.rule) if one.id >= version.id and not one.stopped else one for one in desk.versions)
    rule = replace(check.mine(), spec=before.rule, versions=without)
    others = {stock.paper.key: stock for stock in check.results(rule, desk.records, desk.clock)}
    rates, found, looked = check.Rates(get_market_runtime().quotes.fx), [], False
    for stock in desk.stocks:
        if stock.paper.ticker.upper() in skip or stock.paper.key not in others:
            continue
        old = {(piece.firsts[:1], piece.accounts): piece for piece in others[stock.paper.key].pieces}
        for piece in stock.pieces:
            other = old.get((piece.firsts[:1], piece.accounts))
            if other is None or piece.result.problem is not None or other.result.problem is not None or version.id not in piece.versions:
                continue
            looked = True
            apart = two_rules(other.result, piece.result, account)
            found.append((apart, rates.of(stock.paper.currency) if apart.money else check.ONE))
    if not looked:                               # no close of the new text yet
        return None
    whole = compare_.together(found)
    return {'version': before.id, 'name': check_words.name_of(before.name, before.rule), 'sentence': check_words.sentence(before.rule), 'since': since,
            'different': whole.told(), 'text': [compare_.since_the_change(whole)]}


# -- old and new on his own trades -------------------------------------------------------------------------

class _Two(NamedTuple):
    """The present rule and another one, each as a plain rule laid over everything he has booked."""
    desk: Any
    old: check.Rule
    new: check.Rule

    @property
    def rules(self) -> Tuple[check.Rule, check.Rule]:
        return self.old, self.new

    @property
    def first_trade(self) -> Optional[str]:
        """Also the day on which the records begin, when he held something then."""
        return min((trade.day for paper in self.desk.papers.values() for trade in (*paper.buys, *paper.sales)), default=None)


def _two(rule_id: str, clock: SessionClock) -> _Two:
    """service.Unknown without a rule in force, service.Refused for that rule itself, check.RuleUnknown, check.RuleUnusable."""
    desk = service._Desk(clock)
    if not desk.watching:
        raise service.Unknown(words.NOT_IN_FORCE if desk.versions else words.NO_RULE_YET)
    if rule_id == check.MINE:
        raise service.Refused(words.SAME)
    present = desk.newest
    return _Two(desk, check.Rule(check.MINE, 'own', check_words.name_of(present.name, present.rule), present.rule), check.find(rule_id))


class _Pair(NamedTuple):
    """One of his stocks under both rules. ``refused``: holdings one of them cannot be laid over, {id: why}."""
    paper: Any
    results: List[Any]
    problem: Optional[Problem]
    refused: Dict[str, Problem]

    @property
    def counts(self) -> bool:
        """It is in both sums."""
        return self.problem is None and not all(buy.id in self.refused for buy in self.paper.buys) and all(result.checked for result in self.results)


def _pairs(two: _Two, clock: SessionClock) -> List[_Pair]:
    """The stocks he bought last come first."""
    found = []
    for stocks in zip(*(check.results(rule, two.desk.records, clock) for rule in two.rules)):
        results = [stock.pieces[0].result for stock in stocks]
        problem = next((result.problem for result in results if result.problem is not None), None)
        found.append(_Pair(stocks[0].paper, results, problem, {buy.id: why for result in results for buy, why in result.refused}))
    return found


def compare(rule_id: str, clock: SessionClock) -> dict:
    """The ``GET /api/my-rule/compare`` payload: both rules over all his booked trades from the first one, without a course, on the same stocks
    and the same closes. These are trades he knew when he thought of the new rule."""
    two = _two(rule_id, clock)
    rates, pairs = check.Rates(get_market_runtime().quotes.fx), _pairs(two, clock)
    stocks, without = [pair for pair in pairs if pair.counts], {pair.paper.ticker for pair in pairs if not pair.counts}
    left = [{'ticker': pair.paper.ticker, 'name': two.desk.name(pair.paper.ticker), **({'partial': True} if pair.counts else {}),
             'reason': check_words.problem(pair.problem or next(iter(pair.refused.values())))}
            for pair in pairs if pair.problem is not None or pair.refused]
    found = [(two_rules(*pair.results, without=pair.refused), rates.of(pair.paper.currency)) for pair in stocks]
    whole, sides = compare_.together(found), []
    refused = {f'{pair.paper.ticker}|{purchase}' for pair in stocks for purchase in pair.refused}
    for side, rule in enumerate(two.rules):
        judges = check_words.judges_entry(rule.spec)
        sides.append({'id': rule.id, 'name': rule.name, 'sentence': check_words.sentence(rule.spec), 'own_cny': _by_the_rule(check.check_rule(rule, skip=without), refused, bool(stocks)),
                      'sales': sum(apart.asked[side] for apart, _ in found), 'not_bought': sum(apart.not_bought[side] for apart, _ in found) if judges else None})
    more = None if None in [side['own_cny'] for side in sides] else Decimal(sides[1]['own_cny']) - Decimal(sides[0]['own_cny'])
    tries = _tries(two)
    return {
        'since': two.first_trade, 'to': max((pair.results[0].last_day for pair in stocks), default=None), 'stocks': len(stocks), 'left': left, 'old': sides[0], 'new': sides[1], 'more_cny': money(more),
        'different': whole.told(), 'days': whole.days, 'clear': whole.clear, 'tries': tries, 'text': compare_.sentences(whole, more, tries) if stocks else [],
        'earlier': _where(two, [pair.paper.ticker for pair in stocks])}


def _by_the_rule(answer: Mapping[str, Any], without: Collection[str], known: bool) -> Optional[str]:
    """How much more he would have by the rule than he has: the printed amounts of 按规则对账, less those of holdings one of the two rules
    cannot be laid over."""
    amounts = [row['difference_cny'] for row in answer['rows'] if row['counted'] and row['id'].rpartition('|')[0] not in without]
    amounts += [row['result_cny'] for row in answer['bought'] if row['id'] not in without]
    return money(-sum(map(Decimal, amounts), ZERO)) if known and None not in amounts else None


def _tries(two: _Two) -> int:
    """How many writings of the new rule he has saved since he last chose one."""
    if two.new.kind != 'own':
        return 1
    since, kept, texts = datetime.fromisoformat(two.desk.newest.confirmed_at), library.open_library(), set()
    try:
        for item in kept.versions(two.new.id)['items']:
            if datetime.fromisoformat(item['created_at']) >= since:
                spec, _ = check_spec(kept.version(two.new.id, item['sha256']).get('rule'))
                if spec is not None:
                    texts.add(json.dumps(starts.asks(spec), sort_keys=True))
    except (library.LibraryError, OSError):
        return 1
    return max(len(texts), 1)


def _where(two: _Two, tickers: Sequence[str]) -> Optional[dict]:
    """How the two can be compared on quotes that are older than his trades: on the page 比方法, or here by assumed purchases."""
    if not tickers or two.first_trade is None:
        return None
    tickers = list(tickers)[:MOST_STOCKS]
    if not all(check_words.judges_entry(rule.spec) for rule in two.rules):
        return {'kind': 'months', 'tickers': tickers, 'start': None, 'end': None}
    end = (date.fromisoformat(two.first_trade) - timedelta(days=1)).isoformat()
    return {'kind': 'methods', 'tickers': tickers, 'start': earlier_.years_before(end), 'end': end}


# -- old and new on earlier quotes -------------------------------------------------------------------------

def earlier(rule_id: str, clock: SessionClock) -> dict:
    """The ``GET /api/my-rule/earlier`` payload: a purchase assumed every month in the years before his first trade, of his latest stocks."""
    two = _two(rule_id, clock)
    # Some seconds of work for six stocks.
    return check.once(('earlier', two.old.key, two.new.key), lambda: _earlier(two, clock), two.desk.records, clock)


def _earlier(two: _Two, clock: SessionClock) -> dict:
    first = two.first_trade
    papers = [pair.paper for pair in _pairs(two, clock) if pair.counts][:MOST_STOCKS]
    lines, found, lacking = [], [], {}
    for paper in papers:
        stock, reason, start = _in_earlier_years(two, paper, first, clock)
        lines.append({'ticker': paper.ticker, 'name': paper.name, 'purchases': len(stock.bought) if stock is not None else 0, 'reason': reason})
        if stock is not None and stock.bought:
            found.append(stock)
        if start is not None:
            lacking[paper.ticker] = start
    names.name_rows(lines)
    return {'start': min((stock.start for stock in found), default=None), 'end': max((stock.end for stock in found), default=None),
            'sessions': earlier_.AFTER, 'stocks': lines, **earlier_.figures(found), 'reason': None if found else words.NO_EARLIER,
            'update': {'tickers': list(lacking), 'start': min(lacking.values())} if lacking else None}


def _in_earlier_years(two: _Two, paper: Any, first_trade: str, clock: SessionClock) -> Tuple[Optional[earlier_.Stock], Optional[str], Optional[str]]:
    """(the assumed purchases, why there are none, from which day on prices are missing)."""
    rules = [rule.spec for rule in two.rules]
    needs = max(map(warmup_of, rules))
    begins = (date.fromisoformat(earlier_.years_before(first_trade)) - HALF_A_YEAR).isoformat()
    start = max((date.fromisoformat(begins) - timedelta(days=warmup_calendar_days(needs))).isoformat(), check.FIRST_DAY)
    missing = None if storage.demo_mode() else start
    try:
        market = check.market_for(paper.ticker, begins, needs, clock)
        if market is None:
            return None, check_words.problem(Problem('no_quotes')), missing
        bad = next((item for item in market.checks if item.status == 'bad'), None)
        if bad is not None:
            return None, check_words.problem(Problem('quality', {'text': checks.finding(bad.text)})), None
        stock = earlier_.assumed(market, *rules, paper.market, first_trade)
        days = market.raw.index.strftime('%Y-%m-%d')
        if stock is None or lacks(sum(day < stock.start for day in days), needs, stock.start, days[0], market.listed):
            listed = market.listed is not None
            return None, words.NOT_LISTED_THEN if listed else words.NO_YEARS_BEFORE, None if listed else missing
        return stock, None if stock.bought else words.NOT_LISTED_THEN, None
    except (SymbolError, InstrumentError):
        return None, check_words.problem(Problem('unsupported')), None
    except Exception as exc:                     # the ticker and the kind of error only
        logger.warning('two rules could not be tried on earlier prices of %s: %s', paper.ticker, type(exc).__name__)
        return None, check_words.problem(Problem('failed')), None
