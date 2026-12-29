"""The evening of the standing rule: once a day, after the closes, what the rule asks to be sold is worked out and said.

    due(clock)               17:30 Beijing on every weekday since whose last one a daily bar has become final, in any of the markets
    run(trading_date)        brings the prices up to date, asks ``service.state`` (the answer of GET /api/my-rule), keeps what was said and
                             publishes at most one notification, and a second one for what only a late close shows. It goes through
                             ``core.routines.evening_notice``, which leaves one unread entry a day of this run, the brief and the company news
    notice(state, evening)   that notification, from the state alone: None when there is nothing to say. What is new, or awake again, stands
                             first with its reason and gives the title; what he knows already follows in one short line
    month_before(clock, evening)     of the first look of a month: how often he did as the rule asked in the month before, only the counts
    still_asked(clock, day)  the stocks the notification of that day named and the rule still asks for, for a later one of the same evening
    looked()                 the newest evening on which the run looked, and when
    expected()               of how many stocks and trades the brief page will probably speak, from what is stored

At 17:30 the closes of the mainland, Hong Kong and last night's New York are final and none of them has opened again. The run says what it
knows then. A stock that had a bar of the session before and has none of the last one is waited for until 18:40, and once more until 19:50;
one that had none on the evening before either is taken for halted.

A request is said again with the next close of any of them, and once more on the evening before its market opens after a long pause. All that a
run leaves (``my_rule_told``, the notification, the older one marked as read) is written in the transaction that records the run, or not at
all. What the next look needs stands in the run's ``detail``: ``at`` (when it looked), ``sent`` (the numbers of the evening's notifications),
``said`` (each open request with the last close it was said with), ``waited`` and ``late`` (the stocks it waits for)."""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from typing import Any, Callable, Dict, Iterable, List, Mapping, NamedTuple, Optional, Sequence, Tuple

from core import desk_store, notify, provider_errors
from core.market.calendar import CLOSE_SETTLE, SHANGHAI, SessionClock
from core.market.instruments import MARKETS, parse
from core.routines import evening_notice, scheduler
from core.my_rule import words
from core.texts import msg

logger = logging.getLogger(__name__)

KIND = 'my_rule'
TITLE = msg('我的规则')
DUE_TIME = time(17, 30)
LOOK_AGAIN = (time(18, 40), time(19, 50))        # the last one leaves an hour and forty minutes before New York opens in summer
BETWEEN_LOOKS = timedelta(hours=1)               # sooner, the sources would not be asked again (backtesting.data.repository.RECHECK_INTERVAL)
DOWNLOAD_SECONDS = 600
LONG_PAUSE = 3                                   # days without a session; after more of them the open requests are said once more
MOST_LINES = 20                                  # stocks named in one notification
DISABLE_ENV = 'TRACKER_MY_RULE'
HREF = '/review'                                 # the block with the reasons and 已经卖了，去记上 stands there, without any money
MONTH_HREF = '/trades?view=rule&rule=mine'       # where 回看 stands


# -- when it runs ----------------------------------------------------------------------------------------

def due(clock: SessionClock) -> Optional[datetime]:
    """17:30 Beijing today when there is something new since 17:30 of the weekday before, otherwise None."""
    return _run_on(clock, clock.local_date())


def _run_on(clock: SessionClock, day: date) -> Optional[datetime]:
    if day.weekday() > 4:
        return None
    before = day - timedelta(days=3 if day.weekday() == 0 else 1)
    since, until = _at(before, DUE_TIME), _at(day, DUE_TIME)
    for market in MARKETS:
        for back in range((day - before).days + 1):
            closed = clock.close_final(market, day - timedelta(days=back))
            if closed is not None and since < closed + CLOSE_SETTLE <= until:       # the moment its daily bar is final (store.bar_final_at)
                return until
    return None


def _at(day: date, moment: time) -> datetime:
    return datetime.combine(day, moment, tzinfo=SHANGHAI)


def _reopens(clock: SessionClock, market: str, evening: datetime) -> bool:
    """The market opens before the next evening run, after more than ``LONG_PAUSE`` days without a session."""
    opens = clock.next_open(market, evening)
    first = clock.local_date(market, opens)
    if (first - clock.previous_trading_day(market, first)).days - 1 <= LONG_PAUSE:
        return False
    following = evening + timedelta(days=1)
    while _run_on(clock, following.date()) is None:
        following += timedelta(days=1)
    return opens < following


def _next_look(evening: str, now: datetime) -> Optional[datetime]:
    moments = (_at(date.fromisoformat(evening), at) for at in LOOK_AGAIN)
    return next((moment for moment in moments if moment - now >= BETWEEN_LOOKS), None)


def retry_until(trading_date: str) -> Optional[datetime]:
    """Midnight after the day: what is said belongs to its evening. None once there was a look: what was still to come (a late close) is then no
    failure to tell him of, and ``run`` ends the day without a word."""
    return None if 'at' in _detail(scheduler.run_for(KIND, trading_date)) else _midnight_after(trading_date)


def _midnight_after(trading_date: str) -> datetime:
    return _at(date.fromisoformat(trading_date) + timedelta(days=1), time(0, 0))


def enabled() -> bool:
    return os.environ.get(DISABLE_ENV, '').strip().lower() not in {'0', 'off', 'false', 'no'}


def settings() -> Dict[str, Any]:
    """The switch and the time, for ``GET /api/routines/status``."""
    return {'enabled': enabled(), 'time': f'{DUE_TIME:%H:%M}', 'env': {'enabled': DISABLE_ENV}}


def _off() -> str:
    return msg('已关闭（{variable}=0）', variable=DISABLE_ENV)


# -- what it says ----------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Notice:
    """What one evening says: a line for each stock of which there is something new, one for all the others. No amount, no number of
    shares, no account."""
    level: str
    title: str
    lines: Tuple[str, ...]
    names: Tuple[str, ...] = ()          # every stock it speaks of
    href: str = HREF

    @property
    def body(self) -> str:
        return msg('\n').join(self.lines)


class Asked(NamedTuple):
    """One sale the rule asks for this evening."""
    id: str
    ticker: str
    name: str
    new: bool
    request: Optional[Mapping]           # None: a purchase nobody asked for, of which only the day is known
    bought: Optional[str] = None
    known: bool = False                  # an earlier notification of the evening spoke of it

    @property
    def spelled_out(self) -> bool:
        """It is said with its reason: he does not know it yet, or it speaks again, after 想好了 or after its reason was gone for a while."""
        return not self.known and (self.new or self.request is not None and (self.request['again'] or self.request['woken']) is not None)

    @property
    def added(self) -> Optional[str]:
        """The day on which he bought more of it, as long as the evenings have not spoken of that."""
        added = self.request['added'] if self.request is not None and not self.known else None
        return added['day'] if added is not None and added['new'] else None


def asked(state: Mapping) -> List[Asked]:
    """Every sale the state says the rule asks for, in the order of its ``asks``."""
    found = [Asked((item.get('sale') or item)['id'], item['ticker'], item['name'], True, item.get('sale'), item['day'])
             for item in state['news'] if item['asks_sale']]
    found += [Asked(item['id'], item['ticker'], item['name'], item['new'], item) for item in state['requests']]
    place = {name: number for number, name in reversed([*enumerate(state['asks'])])}
    return sorted(found, key=lambda item: place.get(item.name, len(place)))


def notice(state: Mapping, evening: str, only: Optional[Iterable[str]] = None, told: Iterable[str] = ()) -> Optional[Notice]:
    """What is said on ``evening`` (YYYY-MM-DD) of the sales the rule asks for, or of those with an id in ``only``; None without any.
    ``told``: ids an earlier notification of the evening spoke of; they are named in the short line, however new they are."""
    ids, known_ids = None if only is None else {*only}, {*told}
    items = [item for item in asked(state) if ids is None or item.id in ids]
    if not items:
        return None
    if ids is not None:
        items = [item._replace(known=item.id not in ids) for item in asked(state) if item.id in ids | known_ids]
    stocks: Dict[str, List[Asked]] = {}
    for item in items:
        stocks.setdefault(item.ticker, []).append(item)
    first = [group for group in stocks.values() if any(item.spelled_out for item in group)]
    known = [group for group in stocks.values() if group not in first]
    lines = [msg('{name}：{what}', name=group[0].name, what=_about(group, evening)) for group in first[:MOST_LINES]]
    if len(first) > MOST_LINES:
        lines.append(msg('还有 {count} 只，点开看全部。', count=len(first) - MOST_LINES))
    if known:
        lines.append(_known(known, bool(first)))
    lines += [msg('{name}：{day}又买的不在里面，从买入价另算。', name=group[0].name, day=_day(day, evening))
              for group in stocks.values() for day in [next((item.added for item in group if item.added), None)] if day is not None]
    return Notice('warning' if first else 'info', evening_notice.asks_to_sell([group[0].name for group in first or known]), tuple(lines),
                  tuple(group[0].name for group in [*first, *known]))


def _known(groups: Sequence[Sequence[Asked]], more: bool) -> str:
    """The stocks he was told of before, together. ``more``: others stand above them."""
    names = msg('、').join([group[0].name for group in groups[:MOST_LINES]])
    if more:
        return msg('还有 {count} 只之前就要求卖：{names}。', count=len(groups), names=names)
    return msg('都是之前就要求卖的，还没有卖：{names}。', names=names) if len(groups) > 1 else msg('之前就要求卖的，还没有卖。')


def _about(group: Sequence[Asked], evening: str) -> str:
    """What is new of one stock, in one line. The same sentence for two accounts stands there once."""
    told, *others = dict.fromkeys(_sentence(item, evening) for item in group if item.spelled_out)
    for other in others:
        told += msg('另外，{what}', what=other)
    return told


def _sentence(item: Asked, evening: str) -> str:
    request = item.request
    if request is None:
        return msg('{day}买入，规则没有要求买，现在就满足卖出条件。', day=_day(item.bought, evening))
    if request['problem'] is not None:           # the reason may quote a price he paid: it stands on the page
        return msg('{day}规则要求卖，还没有了结，现在核对不了。', day=_day(request['decided'], evening))
    if request['again'] is not None:
        return _again(request, evening)
    if request['woken'] is not None and not item.new:
        return _woken(request, evening)
    what, days = _why(request, evening), [part['day'] for part in request['parts']]
    waited = max((part['sessions'] or 0 for part in request['parts']), default=0)
    if days and (None in days or not waited):
        return msg('{what}。按规则，{parts}。', what=what, parts=msg('，').join(_part(day, request, evening) for day in days))
    if days:
        return msg('{what}，最早该卖的一部分已经过了 {count} 个交易日。', what=what, count=waited)
    return msg('{what}，已经过了 {count} 个交易日。', what=what, count=request['sessions']) if request['sessions'] else \
        msg('{what}。{when}', what=what, when=_when(request, evening))


def _part(day: Optional[str], request: Mapping, evening: str) -> str:
    """Shares that are not all to be sold on one day: when these are. How many they are stands on the page."""
    if day is None:
        return msg('一部分等能卖的那天开盘卖') if request['wait'] in ('limit', 'halt', 'missing') else msg('一部分下一个交易日开盘卖')
    return msg('一部分当天就该卖') if day == request['decided'] else msg('一部分 {day}开盘该卖', day=_day(day, evening))


def _why(request: Mapping, evening: str) -> str:
    """What made the rule ask, with the day: 3 月 6 日收盘价小于 9.5. Of a level only the percentage: the price would tell what he paid."""
    day, pct = _day(request['decided'], evening), (request['level'] or {}).get('pct')
    if request['reason'] == 'stop':
        return msg('{day}到了止损价（止损 {pct}%）', day=day, pct=pct)
    if request['reason'] == 'target':
        return msg('{day}到了止盈价（止盈 {pct}%）', day=day, pct=pct)
    if request['reason'] == 'trailing':
        return msg('{day}从最高价回落了 {pct}%', day=day, pct=pct)
    return msg('{day}{what}', day=day, what=words.conditions(request['because']))


def _when(request: Mapping, evening: str) -> str:
    """When it was, or is, to be sold, while no session has passed since."""
    if request['day'] is None:
        if request['wait'] == 'missing':
            return msg('{day}的收盘价还没有，可能停牌。能卖的那天开盘卖。', day=_day(request['due_on'], evening))
        return {'limit': msg('一字跌停，那天卖不掉。能卖的那天开盘卖。'),
                'halt': msg('停牌，卖不掉。复牌那天开盘卖。')}.get(request['wait'], msg('按规则，下一个交易日开盘卖。'))
    if request['day'] == request['decided']:
        return msg('按规则，当天就该卖。')
    return msg('按规则，{day}开盘该卖。', day=_day(request['day'], evening))


def _again(request: Mapping, evening: str) -> str:
    """Why it speaks again although he had said 这次不按规则."""
    from core.trade_review import SHORT_DAYS
    again = request['again']
    since = {'fallen': msg('又跌了 {pct}%', pct=again['pct']), 'true_again': msg('卖出条件又成立了'),
             'later': msg('过了 {count} 个交易日，卖出条件还成立', count=SHORT_DAYS)}[again['kind']]
    return msg('从你 {day}说这次不按规则起，{since}。', day=_day(again['on'], evening), since=since)


def _woken(request: Mapping, evening: str) -> str:
    """It was said to rest, and that it would be said when it is true again."""
    day, pct = _day(request['woken']['day'], evening), (request['level'] or {}).get('pct')
    if request['reason'] == 'stop':
        return msg('{day}收盘又到了止损价（止损 {pct}%）。', day=day, pct=pct)
    if request['reason'] == 'target':
        return msg('{day}收盘又到了止盈价（止盈 {pct}%）。', day=day, pct=pct)
    if request['reason'] == 'trailing':
        return msg('{day}收盘又从最高价回落了 {pct}%。', day=day, pct=pct)
    return msg('{day}卖出条件又成立了：{what}。', day=day, what=words.conditions(request['because']))


def month_before(clock: SessionClock, evening: str) -> Optional[evening_notice.Words]:
    """None when an evening of this month has looked already, or when nothing of the month before is a case. Of a month nobody looked after,
    which may be a long time ago, nothing is said."""
    if any('at' in _detail(row) for row in scheduler.runs(KIND, scheduler.MAX_LIMIT) if row['trading_date'][:7] == evening[:7]):
        return None
    from core.my_rule import service
    before = (date.fromisoformat(evening).replace(day=1) - timedelta(days=1)).isoformat()[:7]
    counts = service.month(clock, before)
    if counts is None:
        return None
    return evening_notice.Words('info', msg('{month}的回看好了', month=MONTHS[int(before[5:]) - 1]),
                                (msg('照做 {followed} 次，没照做 {departed} 次。', **counts),), MONTH_HREF)


MONTHS = (msg('1 月'), msg('2 月'), msg('3 月'), msg('4 月'), msg('5 月'), msg('6 月'),
          msg('7 月'), msg('8 月'), msg('9 月'), msg('10 月'), msg('11 月'), msg('12 月'))


def _day(day: str, evening: str) -> str:
    """3 月 6 日; of another year than that of the evening 2025 年 12 月 30 日."""
    year, month, number = day.split('-')
    told = msg('{month} {day} 日', month=MONTHS[int(month) - 1], day=int(number))
    return told if year == evening[:4] else msg('{year} 年 {day}', year=year, day=told)


# -- the run ---------------------------------------------------------------------------------------------

def run(trading_date: str) -> scheduler.Outcome:
    """One look on the evening of ``trading_date``: the first, or one after a wait (the row then has the ``detail`` of the look before)."""
    if os.environ.get('TRACKER_DEMO_MODE') == '1':
        return scheduler.skipped(msg('演示模式'), 'demo')
    if not enabled():
        return scheduler.skipped(_off(), 'disabled')
    from core.trade_review import ReviewUnavailable
    before = _detail(scheduler.run_for(KIND, trading_date))
    if 'at' in before and _now() >= _midnight_after(trading_date):         # the computer slept; the next evening says what came late
        return scheduler.ok(msg('那天晚上没有再看，后来到的收盘价算在下一次里'), before)
    try:
        return _look(trading_date, before)
    except ReviewUnavailable as exc:
        return scheduler.failed(exc.reason, 'ledger_unavailable', before or None)
    except Exception as exc:                     # as the scheduler does, but the next attempt still knows what was said this evening
        logger.warning('the evening run of the standing rule failed: %s', type(exc).__name__)
        return scheduler.failed(msg('内部错误：{error}', error=provider_errors.classify(exc)), 'internal', before or None)


def _now() -> datetime:
    from core.market.runtime import get_market_runtime
    return get_market_runtime().clock.now()


def _look(evening: str, before: Mapping) -> scheduler.Outcome:
    from core.market.runtime import get_market_runtime
    from core.my_rule import look, service, store
    clock = get_market_runtime().clock
    began = clock.now()
    state = service.state(clock, evening)
    if state['rule'] is None:
        rows = look.to_tell(state, store.told(), evening)             # a rule that was stopped ends what was open
        why = msg('规则还没有开始') if state['next'] is not None else msg('现在没有在用的规则')
        outcome = scheduler.skipped(why, 'no_rule', {**before, 'at': _stamp(clock)} if rows else before or None)
        return replace(outcome, commit=_all_or_nothing(lambda db: store.put_told(db, rows), before)) if rows else outcome
    state, late = _with_prices(lambda: service.state(clock, evening), state, clock, before.get('late'))
    sent = before.get('sent') or []
    now, said = _to_say(state, before, len(sent), clock, evening)
    told, month = notice(state, evening, now, (before.get('said') or {}) if sent else ()), month_before(clock, evening)
    if month is not None and told is None:                                   # beside the month, what still stands is said again
        told = notice(state, evening)
    detail = {'at': _stamp(clock), 'sent': sent, 'said': said, 'waited': before.get('waited', 0), 'late': late}
    wait = _next_look(evening, began) if late else None
    summary = _summary(len({item.ticker for item in asked(state)}), len(late))
    outcome = scheduler.ok(summary, detail) if wait is None else scheduler.waiting(
        msg('{summary}；{time} 再看', summary=summary, time=f'{wait:%H:%M}'), wait, {**detail, 'waited': detail['waited'] + 1})
    # What only a third look finds is in no notification of this evening: it stays new for the next one.
    unsaid = {item.id for item in asked(state)} - said.keys()
    rows = [row for row in look.to_tell(state, store.told(), evening) if row.subject not in unsaid]

    def leave(db) -> Optional[scheduler.Outcome]:
        store.put_told(db, rows)
        if told is None and month is None and asked(state):              # nothing new, and what was said last is still so
            return None
        older = _last_told(evening)                                      # one is waiting for him, not ten, and none once nothing is asked for
        seq = None if told is None and month is None else evening_notice.publish(
            evening_notice.RULE, evening, told and evening_notice.Words(told.level, told.title, told.lines, told.href), told.names if told else (),
            late=bool(sent), older=older, data={'kind': KIND}, month=month)
        if seq is None:
            evening_notice.retire(older)
        return replace(outcome, detail={**outcome.detail, 'sent': [*sent, *([] if seq is None else [seq])]}, commit=None)

    return replace(outcome, commit=_all_or_nothing(leave, before))


def _all_or_nothing(leave, before: Mapping):
    """``leave(db)`` as a run's ``commit``. The scheduler records a failure in the same transaction, so what was written until then has to go."""
    def commit() -> Optional[scheduler.Outcome]:
        try:
            with desk_store.transaction() as db:
                return leave(db)
        except Exception as exc:
            logger.warning('the evening run of the standing rule could not be kept: %s', type(exc).__name__)
            return scheduler.failed(msg('结果未能保存'), 'internal', dict(before) or None)
    return commit


def _to_say(state: Mapping, before: Mapping, sent: int, clock: SessionClock, evening: str) -> Tuple[List[str], Dict[str, str]]:
    """The ids of what is said now, and each open request with the last close it was said with.

    There is something to say of what was never said, of what has a close it was not said with, and before a market opens again after a long
    pause. The first notification of an evening then names every open request, as the pages do. There is one more, of what the first could not
    know: a close that came late; not when it would only repeat names. It takes the place of the first one, whose stocks it names in a line."""
    items, moment = asked(state), _at(date.fromisoformat(evening), DUE_TIME)
    closes = {item.id: state.last_days.get(item.id) or '' for item in items}
    said = before['said'] if 'said' in before else _earlier('said', evening) or {}
    now = [item for item in items if item.id not in said or closes[item.id] > said[item.id]
           or not sent and _reopens(clock, parse(item.ticker).market, moment)] if sent <= 1 else []
    if sent and all(item.id in said and not item.spelled_out for item in now):
        now = []
    named = [item.id for item in (items if now and not sent else now)]
    return named, {name: close if name in named else said[name] for name, close in closes.items() if name in named or name in said}


def _summary(stocks: int, late: int) -> str:
    told = msg('规则正要求卖 {count} 只', count=stocks) if stocks else msg('规则现在没有要求卖的')
    return msg('{summary}；{count} 只还没有最近一个交易日的收盘价', summary=told, count=late) if late else told


def _stamp(clock: SessionClock) -> str:
    return clock.now().isoformat(timespec='seconds')


def _detail(row: Optional[Mapping]) -> Dict[str, Any]:
    detail = row['detail'] if row is not None else None
    return detail if isinstance(detail, dict) else {}


def _earlier(name: str, evening: str) -> Any:
    """What the newest evening before this one left under ``name`` in its detail; None when none did."""
    details = (_detail(row) for row in scheduler.runs(KIND, scheduler.MAX_LIMIT) if row['trading_date'] < evening)
    return next((detail[name] for detail in details if detail.get(name) or name == 'said' and name in detail), None)


def _last_told(before: Optional[str] = None) -> Optional[str]:
    """The newest evening, or the newest one before ``before``, that sent a notification."""
    return next((row['trading_date'] for row in scheduler.runs(KIND, scheduler.MAX_LIMIT)
                 if (before is None or row['trading_date'] < before) and _detail(row).get('sent')), None)


def withdraw() -> None:
    """The rule was stopped: what the newest evening said waits for nobody any more."""
    evening_notice.retire(_last_told())


def still_asked(clock: SessionClock, evening: str) -> Optional[Tuple[str, ...]]:
    """The names of the stocks this evening's run spoke of whose sale the rule asks for at this moment: he may have booked it, or stopped the
    rule, since. None when the run has not spoken, or the records cannot be read just now. Reads stored prices only."""
    if not enabled():
        return ()
    detail = _detail(scheduler.run_for(KIND, evening))
    if not detail.get('sent'):
        return None
    from core.my_rule import service
    try:
        found = asked(service.state(clock, evening))
    except Exception as exc:                     # the notification of 17:30 is then taken at its word
        logger.warning('the standing rule could not be asked again this evening: %s', type(exc).__name__)
        return None
    return tuple(dict.fromkeys(item.name for item in found if item.id in detail.get('said', {})))


def looked() -> Optional[Tuple[str, str]]:
    """(evening, time) of the run's newest look, also of one that still waits for a late close; None before the first."""
    return next(((row['trading_date'], detail['at']) for row in scheduler.runs(KIND, scheduler.MAX_LIMIT)
                 for detail in [_detail(row)] if 'at' in detail), None)


def expected() -> Optional[Dict[str, int]]:
    """``{stocks, trades}``: of how many stocks to be sold, and trades unlike the rule, the block on the brief page will probably speak; from what
    is stored, without working the rule out. None while no rule is in force. It is what the newest evening asked for and he has not answered
    with 想好了, and the trades it was the first to see. When no evening has looked since the rule began (the backend was off, or this is the
    demo), it is what the newest notification of the rule named, or one."""
    from core.my_rule import store
    versions, now = store.versions(), _now()
    if not versions or versions[-1].stopped:
        return None
    last, first = looked(), _at(date.fromisoformat(min(versions[-1].starts.values())), DUE_TIME)
    if now >= first and (last is None or datetime.fromisoformat(last[1]) < first):
        newest = next((item['seq'] for item in notify.list_notifications(limit=notify.MAX_LIMIT) if item['kind'] == KIND), 0)
        named = [len(item['kept'].get(evening_notice.RULE, {}).get('names', ())) for item in notify.find(seqs=[newest])]
        return {'stocks': max(1, *named) if named else 1, 'trades': 0}
    if last is None:
        return {'stocks': 0, 'trades': 0}
    answers, rows = store.answers(), store.told().values()
    asks = {row.ticker for row in rows if row.kind == 'ask' and row.ended is None and row.last_on == last[0]
            and not (row.subject in answers and answers[row.subject][-1].code == 'on_purpose')}
    return {'stocks': len(asks), 'trades': sum(row.kind in ('sale', 'buy') and row.first_on == last[0] for row in rows)}


# -- the prices ------------------------------------------------------------------------------------------

def _with_prices(again: Callable[[], Mapping], state: Mapping, clock: SessionClock, only: Optional[Sequence[str]]) -> Tuple[Mapping, List[str]]:
    """The state with the prices the sources have now (``again`` works it out anew), and the stocks whose last close may still come.
    ``only``: a later look asks for these alone."""
    if os.environ.get('TRACKER_QUOTE_SOURCE', '').strip().lower() == 'fake':       # scripted quotes: nothing is asked of a source
        return state, []
    asked_for: Dict[str, str] = {}               # from which day on; once the last closes are there a rule may turn out to look back further
    while True:
        update = state['update'] or {'tickers': (), 'start': None}
        lacking = [ticker for ticker in update['tickers'] if only is None or ticker in only]
        start = update['start'] or '9999'
        new = [ticker for ticker in lacking if start < asked_for.get(ticker, '99999')]
        if not new:
            return state, _still_to_come(lacking, clock)
        _download(new, update['start'], clock)
        asked_for.update(dict.fromkeys(new, start))
        state = again()


def _download(tickers: Sequence[str], start: Optional[str], clock: SessionClock) -> None:
    """Bring the stored prices of these stocks up to date, a few at a time. What cannot be had stays as it is: the state says so."""
    from backtesting.data.repository import BarRepository
    from backtesting.data.updates import UpdateService
    updates = UpdateService(lambda: BarRepository(now=clock.now), now=clock.now)
    job = updates.start(tickers, start)
    if updates.wait(job['id'], DOWNLOAD_SECONDS)['status'] == 'running':
        logger.warning('the evening run of the standing rule: the prices took too long')
        updates.cancel(job['id'])


def _still_to_come(tickers: Iterable[str], clock: SessionClock) -> List[str]:
    """Those that lack the last session only. One that lacks the session before as well had no bar on the evening before: halted, not late."""
    from backtesting.data.repository import last_settled_session
    found = []
    for ticker, last in _last_bars(tickers).items():
        market = parse(ticker).market
        session = last_settled_session(market, clock.local_date(market), clock.now())
        if session is not None and last == clock.previous_trading_day(market, session.date()).isoformat():
            found.append(ticker)
    return found


def _last_bars(tickers: Iterable[str]) -> Dict[str, str]:
    """The day of each stock's last stored bar; '' without one."""
    from backtesting import storage
    from backtesting.data.repository import BarRepository
    from backtesting.data.store import DataStore
    from backtesting.data.symbols import SymbolError
    with storage.for_reading():
        store = DataStore()
    repository, found = BarRepository(store, loader=object()), dict.fromkeys(tickers, '')
    for ticker in () if store.absent else found:
        try:
            found[ticker] = (repository.available(ticker).get('') or {'last': ''})['last']
        except SymbolError:                      # a code there are no prices of
            continue
    return found


scheduler.register(KIND, due, run, title=TITLE, retry_until=retry_until, refuse=lambda: None if enabled() else _off())
