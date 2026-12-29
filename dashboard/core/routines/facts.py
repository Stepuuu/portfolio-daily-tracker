"""Routines ``facts_morning`` and ``facts_evening``: the announcements, results days and figures of his listings, read from the public
source twice on every calendar day (``core.facts.collect``).

``facts_morning``  08:15 Asia/Shanghai, half an hour before the pre-market brief. A morning's run that is still to be made when the
                   evening's is due is left out: the evening's reads the same and more.
``facts_evening``  21:40, when most of the evening's announcements are out. After it the one notice an evening (``core.facts.tell``).
                   A notice that cannot be made is logged; what was read is stored all the same.

What a run reports: ``ok`` when every listing was read. While some could not be, or none: ``failed`` (category ``provider``), and the
scheduler tries again; the next attempt asks only for what is missing. The last attempt says ``ok`` when at least one was read, with the
number of those that were not, so that a single listing nobody can read is no alarm twice a day. The notice waits for the attempt that
says ``ok``. ``skipped`` in demo mode, with scripted quotes, when switched off with ``TRACKER_FACTS=0``, and while there are no stocks.
The summaries have numbers of stocks only.

When the backend stops, a run ends at its next request. Everything it read so far is stored.

The pre-market brief asks here whether the look it needs is just being made (``being_read``), and when the next one is (``next_look``):
after a start later than 08:45 both begin in the same minute.
"""
from __future__ import annotations

import asyncio
import logging
import os
import threading
from datetime import date, datetime, time, timedelta
from typing import Optional, Tuple

from core.facts import brief, collect, web
from core.market.calendar import SHANGHAI, SessionClock
from core.market.runtime import fake_requested
from core.provider_errors import log_failure
from core.routines import scheduler
from core.texts import msg
from core.trade_review import ReviewUnavailable

logger = logging.getLogger(__name__)

MORNING, EVENING = 'facts_morning', 'facts_evening'
TITLES = {MORNING: msg('公告与财报日（早）'), EVENING: msg('公告与业绩（晚）')}
AT = {MORNING: brief.MORNING, EVENING: time(21, 40)}
DISABLE_ENV = brief.ENV
RETRIES = scheduler.DEFAULT_RETRY_DELAYS
TAKES = timedelta(minutes=10)               # a run over ten or twenty listings takes a minute or two; the first one longer
SOON = timedelta(seconds=50)                # by the scheduler's next round, which comes after a minute


def settings() -> dict:
    """What ``GET /api/routines/status`` shows for both: one switch, and times that are fixed."""
    return {kind: {'enabled': brief.enabled(), 'time': f'{at:%H:%M}', 'env': {'enabled': DISABLE_ENV}} for kind, at in AT.items()}


def due_at(kind: str, day: date) -> datetime:
    return datetime.combine(day, AT[kind], tzinfo=SHANGHAI)


def due_morning(clock: SessionClock) -> datetime:
    return due_at(MORNING, clock.local_date())


def due_evening(clock: SessionClock) -> datetime:
    return due_at(EVENING, clock.local_date())


def next_routine(clock: SessionClock) -> Optional[datetime]:
    """When the program looks at the sources next by its timetable; None while it does not look at all."""
    now, today = clock.now(), clock.local_date()
    return None if _off() is not None else min(due_at(kind, day) for kind in AT for day in (today, today + timedelta(days=1))
                                               if due_at(kind, day) > now)


def _off() -> Optional[scheduler.Outcome]:
    if os.environ.get('TRACKER_DEMO_MODE') == '1':
        return scheduler.skipped(msg('演示模式'), 'demo')
    if fake_requested():
        return scheduler.skipped(msg('模拟行情模式（TRACKER_QUOTE_SOURCE=fake）不联网查询公告与新闻'), 'fake_quotes')
    if not brief.enabled():
        return scheduler.skipped(msg('已关闭（{variable}=0）', variable=DISABLE_ENV), 'disabled')
    return None


async def morning(trading_date: str) -> scheduler.Outcome:
    off = _off()
    if off is not None:
        return off
    clock = _clock()
    if clock.now() >= due_at(EVENING, date.fromisoformat(trading_date)):
        return scheduler.skipped(msg('已到晚上那次的时间，由它一起读取'), 'evening')
    return await _collect(MORNING, trading_date, clock)


async def evening(trading_date: str) -> scheduler.Outcome:
    off = _off()
    if off is not None:
        return off
    clock = _clock()
    outcome = await _collect(EVENING, trading_date, clock)
    if outcome.status == 'ok':
        await asyncio.to_thread(_tell, clock, trading_date)
    return outcome


def _clock() -> SessionClock:
    return SessionClock(scheduler.wall_clock)


async def _collect(kind: str, trading_date: str, clock: SessionClock) -> scheduler.Outcome:
    stop, row = threading.Event(), await asyncio.to_thread(scheduler.run_for, kind, trading_date)
    since = due_at(kind, date.fromisoformat(trading_date))
    try:
        result = await asyncio.to_thread(collect.run, kind == EVENING, clock, since=since, stop=stop)
    except asyncio.CancelledError:
        stop.set()                       # the thread itself cannot be cancelled: it stops before its next request
        raise
    except web.Stopped:
        return scheduler.failed(scheduler.INTERRUPTED, 'interrupted')
    except ReviewUnavailable as exc:
        return scheduler.failed(msg('读不到持仓记录：{reason}', reason=exc.reason), 'records')
    read, unread = len(result.read), len(result.unread)
    new = result.new + ((row or {}).get('detail') or {}).get('new', 0)       # with what earlier attempts of this run brought
    detail = {'read': read, 'unread': unread, 'new': new}
    if not read and not unread:
        return scheduler.skipped(msg('还没有股票持仓或买卖，没有要读取的公告'), 'no_data')
    if not read and result.problem is None:
        return scheduler.ok(msg('{n} 只的公告很多，第一次读取留给晚上那次', n=unread), detail)
    if not read:
        return scheduler.failed(msg('{n} 只的公告都没有读到：{problem}', n=unread, problem=result.problem), 'provider', detail)
    if unread:
        summary = msg('读了 {n} 只，{unread} 只没有读到', n=read, unread=unread)
        again = result.problem is not None and row is not None and row['attempts'] <= len(RETRIES)
        return scheduler.failed(summary, 'provider', detail) if again else scheduler.ok(summary, detail)
    return scheduler.ok(msg('读了 {n} 只，新公告 {new} 条', n=read, new=new), detail)


# -- what the pre-market brief asks (core.routines.premarket) ------------------------------------------------

def _look_of(trading_date: str) -> Tuple[Optional[dict], bool, datetime]:
    """``(the row of the look that is due by now, whether it is still to be claimed, now)``: the morning's look, from 21:40 on the
    evening's. Only the scheduler that is running can claim it, and only when it has this routine."""
    now, day, running = scheduler.wall_clock(), date.fromisoformat(trading_date), scheduler.current()
    kind = EVENING if now >= due_at(EVENING, day) else MORNING
    if _off() is not None or now < due_at(kind, day):
        return None, False, now
    row = scheduler.run_for(kind, trading_date)
    return row, row is None and running is not None and kind in running.routines(), now


def being_read(trading_date: str, since: datetime) -> bool:
    """Whether the look that is due is being made, or begins with the scheduler's next round. It is said for ``TAKES`` at most; of a look
    that has no row yet, counted from ``since``, when the brief's own run was first claimed."""
    row, coming, now = _look_of(trading_date)
    if row is None:
        return coming and now - since < TAKES
    begins = row['started_at'] if row['status'] == 'running' else row['next_attempt_at']
    return begins is not None and now - TAKES < datetime.fromisoformat(begins) <= now + SOON


def next_look(trading_date: str) -> Optional[datetime]:
    """When a brief that lacks announcements can have them: after the look that is still being made, or at the next attempt. None when
    none is to come today."""
    row, _, now = _look_of(trading_date)
    if row is None:
        return None
    if row['status'] == 'running':
        return now + TAKES if now - datetime.fromisoformat(row['started_at']) < 6 * TAKES else None
    return max(datetime.fromisoformat(row['next_attempt_at']), now + SOON) if row['next_attempt_at'] else None


def _tell(clock: SessionClock, trading_date: str) -> None:
    try:
        from core.facts import tell
        tell.tell(clock, trading_date)
    except Exception as exc:             # noqa: BLE001 (the announcements are stored and stand in the brief)
        log_failure(logger, 'facts: the notice of the evening', exc)


scheduler.register(MORNING, due_morning, morning, title=TITLES[MORNING], retry_delays=RETRIES)
scheduler.register(EVENING, due_evening, evening, title=TITLES[EVENING], retry_delays=RETRIES)
