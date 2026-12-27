"""The notice after the evening's look at the sources: at most one an evening, and none on most. When the brief or the standing rule has
left an unread one on the same day, it comes in its place (``core.routines.evening_notice``).

It tells of what is new and cannot wait for the morning: an announcement at level 1 of a kind in ``URGENT`` of a company he holds, or
results that are due tomorrow. While the mainland has a holiday and Hong Kong or New York trade before the next brief, every
announcement at level 1 of a company listed there. *New* is what was seen for the first time after the evening before was told, and
stands in no stored brief yet; so on the mainland's holidays, when no brief is made, he still hears of it within a day.

It leads to the page of the next brief, which shows what was seen so far until that brief is made (``core.routines.premarket.so_far``).

A notice is short and leaves the house (it can be pushed to a telephone): names, the program's words for the kinds, and times. Never
a title of a third party, an amount or a number of shares. ``facts:<day of the evening>`` keeps a repeated run from saying it twice.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from typing import Collection, Dict, List, Optional, Sequence, Set, Tuple

from core import notify
from core.facts import store
from core.facts.brief import (Company, companies, day_text, enabled, expected_on, in_zone, published, published_since, seen_between,
                              stop_word, why_text)
from core.facts.model import BRIEF_DAYS, HK_RESULTS, LABELS, URGENT, US_RESULTS, Notice, ResultsDay
from core.market import names
from core.market.calendar import CN, HK, US
from core.routines import brief_inputs as inputs
from core.routines import briefs, evening_notice, scheduler
from core.texts import msg

KIND = 'facts'
EVENING = 'facts_evening'                   # the routine that calls this (core/routines/facts.py)
MOST = 10                                   # companies named in one notice
LATE = timedelta(days=1)                    # an announcement can reach the source later than it was published
PROFIT_WARNING = msg('盈利警告')
# Labels that are lists of their own, read as one: '监管、问询' among other kinds looked like two of them.
SHORT = {'G': msg('监管问询'), 'E': msg('减值、差错或非标意见'), 'W': msg('债务兑付'), 'S': msg('停牌或退市风险'),
         'M': msg('并购、出售或要约'), 'I': msg('发股或可转债')}


def tell(clock, trading_date: str) -> Optional[int]:
    """Publish the notice of the evening ``trading_date`` when there is something to tell; its ``seq``, else None."""
    if not enabled() or briefs.demo_mode():
        return None
    found, _ = companies(_held(trading_date))
    if not found:
        return None
    now, evening, next_brief = clock.now(), date.fromisoformat(trading_date), _next_brief(clock, trading_date)
    news = _news(found, clock, trading_date, now, _trading_before(clock, evening, next_brief))
    # After midnight "tomorrow" would be a wrong word, and the brief of that day has it.
    due = _due(found, evening + timedelta(days=1)) if clock.local_date() == evening else []
    if not news and not due:
        return None
    title, body = _words(news, due, clock.local_date())
    from core.my_rule import evening as standing_rule
    words = evening_notice.Words('info', title, (body,), f'/review?date={next_brief.isoformat()}')
    return evening_notice.publish(evening_notice.NEWS, trading_date, words, tuple(dict.fromkeys(item.name for item, *_ in [*news, *due])),
                                  still=standing_rule.still_asked(clock, trading_date))


def _held(trading_date: str) -> List[Tuple[str, str, str]]:
    """What the ledger holds on that day; nothing when it cannot be read (the brief says so, a notice would be about no one)."""
    try:
        view = inputs.ledger_view(inputs.read_snapshot(), trading_date)
    except inputs.InputUnavailable:
        return []
    held = view.held()
    nameless = [ticker for _, ticker, name in held if name == ticker]
    return view.held(names.look_up(nameless)) if nameless else held


# -- what is new -----------------------------------------------------------------

def _news(found: Sequence[Company], clock, trading_date: str, now: datetime, abroad: Collection[str]) -> List[Tuple[Company, List[Notice]]]:
    """The announcements that are new and cannot wait, by company, newest first. Those of the markets ``abroad`` cannot wait at all."""
    since = _told_until(clock, trading_date, now) or now - LATE
    markets, first_seen = {item.key: item.market for item in found}, store.first_seen(item.key for item in found)
    by_key: Dict[str, List[Notice]] = {}
    for notice in seen_between(since, now, list(markets)):
        if notice.level != 1 or notice.kind not in URGENT and markets[notice.key] not in abroad:
            continue
        # The first reading of a listing brings three years at once. What a later one brings was missed until now, however long.
        history = notice.seen_at == first_seen[notice.key]
        if published_since(notice, since - LATE if history else now - timedelta(days=BRIEF_DAYS)):
            by_key.setdefault(notice.key, []).append(notice)
    return [(item, by_key[item.key]) for item in found if item.key in by_key]


def _trading_before(clock, evening: date, next_brief: date) -> Set[str]:
    """The markets abroad with a day of trading between this evening and the day of the next brief: while the mainland has a holiday."""
    between = [evening + timedelta(days=n) for n in range(1, (next_brief - evening).days)]
    return {market for market in (HK, US) if any(clock.is_trading_day(market, day) for day in between)}


def _told_until(clock, trading_date: str, now: datetime) -> Optional[datetime]:
    """Up to when he has been told: the evening before, or the last pre-market brief when that is later."""
    moments = [moment for moment in (_last_evening(trading_date), _last_brief(clock, trading_date, now)) if moment is not None]
    return max(moments, default=None)


def _last_evening(trading_date: str) -> Optional[datetime]:
    """When the last evening before this one was told: its notice, or the end of a run that had nothing to tell.

    A run repeated by hand later that evening cannot tell a second time; what it found is new for this one.
    """
    notices = [(item['data']['trading_date'], item['created_at']) for item in notify.list_notifications(limit=notify.MAX_LIMIT)
               if item['kind'] == KIND and (item['data'] or {}).get('trading_date', trading_date) < trading_date]
    runs = [(row['trading_date'], row['finished_at']) for row in scheduler.runs(EVENING, limit=40)
            if row['status'] == 'ok' and row['trading_date'] < trading_date and row['finished_at']]
    last = max([*notices[:1], *runs[:1]], key=lambda pair: pair[0], default=None)     # both on one day: the notice, it comes first
    return datetime.fromisoformat(last[1]) if last else None


def _last_brief(clock, trading_date: str, now: datetime) -> Optional[datetime]:
    """When the newest stored pre-market brief was made, today's included."""
    today = date.fromisoformat(trading_date)
    day = today if clock.is_trading_day(CN, today) else clock.previous_trading_day(CN, today)
    while (today - day).days <= 14:
        brief = briefs.load(briefs.PREMARKET, day.isoformat())
        if brief is not None and datetime.fromisoformat(brief['generated_at']) <= now:
            return datetime.fromisoformat(brief['generated_at'])
        day = clock.previous_trading_day(CN, day)
    return None


Due = Tuple[Company, ResultsDay, str]       # with what is known about the day


def _due(found: Sequence[Company], tomorrow: date) -> List[Due]:
    """The companies whose results are expected on that day; a report booked for the day after it comes on its evening."""
    due = []
    for item in found:
        row, earlier, _ = store.next_day(item.key, tomorrow)
        if row is not None and expected_on(row) == tomorrow:
            due.append((item, row, why_text(row, earlier)))
    return due


# -- how it is said --------------------------------------------------------------

def _next_brief(clock, trading_date: str) -> date:
    """The mainland's next trading day: a brief is made on it."""
    day = date.fromisoformat(trading_date) + timedelta(days=1)
    while not clock.is_trading_day(CN, day):
        day += timedelta(days=1)
    return day


def _label(notice: Notice, market: str) -> str:
    """The kind in a word or two. Where one kind has two meanings the title decides which is said; the title itself is not."""
    if notice.kind == 'F' and market == HK and re.search('警告|盈警|warning', notice.title, re.IGNORECASE):
        return PROFIT_WARNING
    if notice.kind == 'R' and market != CN:
        filed = market == US and not (notice.form or '').startswith(('8-K', '6-K'))
        return LABELS['R'] if filed else US_RESULTS if market == US else HK_RESULTS
    return notice.kind == 'S' and stop_word(notice) or SHORT.get(notice.kind) or LABELS[notice.kind]


def _time(notice: Notice, market: str, today: date) -> str:
    """'19:32' of the day on which it is told, '1 月 26 日 19:32' of another, on the exchange's clock."""
    day, clock = published(notice, market)
    if clock is None:
        return day_text(day)
    return in_zone(clock if day == today else msg('{day} {time}', day=day_text(day), time=clock), market)


def _listed(item: Company, notices: Sequence[Notice], today: date) -> str:
    """'20:05 业绩快报，19:00 监管问询'."""
    return msg('，').join(msg('{time} {label}', time=_time(notice, item.market, today), label=_label(notice, item.market))
                         for notice in notices)


def _words(news: Sequence[Tuple[Company, List[Notice]]], due: Sequence[Due], today: date) -> Tuple[str, str]:
    """Title and text of the notice."""
    if not news:
        return _due_title(due), msg('{text}。', text=due[0][2] if len(due) == 1 else _due_list(due))
    if len(news) == 1:
        title, body = _of_one(*news[0], today)
    else:
        title = msg('{count} 只股票有重要公告', count=len(news))
        rows = [msg('{name}：{listed}', name=item.name, listed=_listed(item, notices, today)) for item, notices in news[:MOST]]
        if len(news) > MOST:
            rows.append(msg('另有 {count} 只', count=len(news) - MOST))
        body = msg('{text}。', text=msg('；').join(rows))
    body = body + msg('点开可看标题和原文。')
    return title, body + msg('{title}。', title=_due_title(due, _due_list(due))) if due else body


def _due_title(due: Sequence[Due], listed: Optional[str] = None) -> str:
    """'明天公布业绩：…', of a booked report '预计明天晚上公布业绩：…'; with the names, or with ``listed``."""
    listed = listed or msg('、').join(item.name for item, _, _ in due)
    sure = {row.sure == 'booked' for _, row, _ in due}
    if sure == {True}:
        return msg('预计明天晚上公布业绩：{listed}', listed=listed)
    return msg('明天公布业绩：{listed}', listed=listed) if sure == {False} else msg('预计明天公布业绩：{listed}', listed=listed)


def _due_list(due: Sequence[Due]) -> str:
    return msg('；').join(msg('{name}（{why}）', name=item.name, why=why) for item, _, why in due)


def _of_one(item: Company, notices: Sequence[Notice], today: date) -> Tuple[str, str]:
    if len(notices) > 1:
        return (msg('{name}：{count} 件重要公告', name=item.name, count=len(notices)),
                msg('{text}。', text=_listed(item, notices, today)))
    [notice] = notices
    return (msg('{name}：{label}', name=item.name, label=_label(notice, item.market)),
            msg('{time} 公布。', time=_time(notice, item.market, today)))
