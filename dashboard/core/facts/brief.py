"""财报日与公司大事: a section of the pre-market brief, from what ``core.facts.store`` holds. It asks no source.

It says of every company he holds one of these things, so that no share is passed over in silence:

* what it announced that is important (level 1): one fact per company, its announcements as items;
* when it publishes results, within ``BRIEF_DAYS`` days;
* that it announced nothing, or how many other things: the last fact, for all that are not named before it;
* that its announcements or results days could not be read, since when and why.

**Window.** Announcements seen for the first time after the last stored pre-market brief of an *earlier* trading day was made, up to the
moment of this one, and published in the last ``BRIEF_DAYS`` days. So each stands in exactly one brief, over the mainland's holidays
too, and a brief made again on the same day holds the same ones. After a longer pause the older ones are counted in a line of their own.

**Read or not.** That a company announced nothing is said only of a list that was read after that last brief, on this morning, and
before the moment of this one; with the time of the reading. A list that was read while the brief was being made counts as not read:
what it brought stands in the next brief, or in this one when it is made again (``core.routines.premarket``).

A fact reads as ``label`` and ``text`` one after the other. An item has ``text`` (when), ``label`` (what kind, the program's word), the
title as ``untrusted_text`` and ``url``; the items of a fact with ``fold`` stand behind 看标题. Funds have no company announcements:
they are named in the note.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from typing import Dict, List, Mapping, Optional, Sequence, Set, Tuple

from core.agent_tools._envelope import untrusted
from core.facts import store
from core.facts.kind import kind_of
from core.facts.model import (BRIEF_DAYS, FOREIGN_REPORT, FRESH_HOURS, FUND, HK_RESULTS, LABELS, SOURCE_DAYS, SOURCE_NOTICES, US_RESULTS,
                              Cover, Notice, ResultsDay)
from core.market.calendar import CN, HK, SHANGHAI, US, ZONES
from core.market.instruments import MARKETS, InstrumentError, parse
from core.provider_errors import ERROR_KINDS
from core.routines import briefs
from core.texts import msg, recognised

SECTION_ID = 'company_events'
TITLE = msg('财报日与公司大事')
UNREADABLE = msg('公告和业绩日的记录暂时无法读取')
SOURCE = 'eastmoney'
ENV = 'TRACKER_FACTS'
MOST = 30                                   # titles listed for one fact, the newest
MORNING = time(8, 15)                       # when the routine facts_morning looks: a brief made later counts only what it read
DAYS_FRESH = timedelta(days=8)              # results days are asked for at least once a week
LOOK_BACK = timedelta(days=92)              # so old the last brief may be that this one goes on from
STILL_NEW = timedelta(hours=1)              # after so long a brief says that nobody has looked since

US_DAYS_MISSING = msg('美股哪天公布业绩，程序目前查不到。')
US_NOT_STORED = msg('美股的内部人买卖和票据募集书这类文件没有收进来（424B、FWP 和表格 3、4、5、144）。')      # core/facts/titles.py
HK_DAYS_LATE = msg('港股要等公司公告董事会日期，才知道哪天公布业绩。')
NOTE = msg('标题是公告原文，分类是程序按标题判断的，可能有错。没有列出不代表没有发生。')
FORMAL_DAY_NOTE = msg('时间是实际发布的时间；沪深公告在来源那里写的公告日期，常常是第二天。')
BOOKED_NOTE = msg('沪深公司的定期报告一般在预约披露日的前一天晚上发布。')      # measured: 29 of 30 reports of 7 companies
JANUARY_NOTE = msg('预计亏损、扭亏，或者利润比上年增减一半以上的沪深公司，要在 1 月 31 日前发业绩预告（有例外）；没有发，不等于没有变化。')
MONTHS = (msg('1 月'), msg('2 月'), msg('3 月'), msg('4 月'), msg('5 月'), msg('6 月'), msg('7 月'), msg('8 月'), msg('9 月'),
          msg('10 月'), msg('11 月'), msg('12 月'))
REPORTS = {'03': msg('一季报'), '06': msg('半年报'), '09': msg('三季报'), '12': msg('年报')}      # by the end of the period
LINK = 'https://data.eastmoney.com/notices/detail/{code}/{notice}.html'
_NOTICE_ID = re.compile(r'AN\d{6,32}')
_OFF = {'0', 'off', 'false', 'no'}

# Kind S puts together what is not the same thing; form or title say which it is.
STOPPED, DELISTED, WARNED, PUT_OFF = msg('停复牌'), msg('退市或退市风险'), msg('风险警示'), msg('推迟交报告')
_STOP = re.compile('停牌|[复復]牌|(?:暂停|恢复|停止)买卖')
_OUT = re.compile('退市|(?:终止|取消|撤销)上市|除牌')
_LATE = re.compile('延迟|推迟|延期(?:披露|刊发)|(?:未能|无法).{0,12}(?:披露|刊发)')


def enabled() -> bool:
    return os.environ.get(ENV, '').strip().lower() not in _OFF


# -- days and times as they are written ------------------------------------------

def day_text(day: date) -> str:
    """'1 月 27 日'."""
    return msg('{month} {day} 日', month=MONTHS[day.month - 1], day=day.day)


def clock_text(moment: datetime) -> str:
    """'8:45', Beijing's time."""
    local = moment.astimezone(SHANGHAI)
    return f'{local.hour}:{local:%M}'


def moment_text(moment: datetime) -> str:
    """'1 月 27 日 8:45', Beijing's time."""
    return msg('{day} {time}', day=day_text(moment.astimezone(SHANGHAI).date()), time=clock_text(moment))


def in_zone(text: str, market: str) -> str:
    """``text``, a time of the exchange; New York's is named, the others are Beijing's too."""
    return msg('{time}（纽约）', time=text) if market == US else text


def published(notice: Notice, market: str) -> Tuple[date, Optional[str]]:
    """The day and, when it is known, the time of publication ('19:32') on the exchange's clock."""
    if notice.published_at is None:
        return date.fromisoformat(notice.published_on), None
    local = datetime.fromisoformat(notice.published_at).astimezone(ZONES[market])
    return local.date(), f'{local:%H:%M}'


def published_since(notice: Notice, limit: datetime) -> bool:
    """Whether it was published at ``limit`` or later; on that day or later when only the day is known."""
    if notice.published_at is None:
        return notice.published_on >= limit.astimezone(SHANGHAI).date().isoformat()
    return datetime.fromisoformat(notice.published_at) >= limit


def _when(notice: Notice, market: str) -> str:
    """'01-27 19:32', '01-27 16:21（纽约）'; '01-27' when only the day is known."""
    day, clock = published(notice, market)
    return in_zone(f'{day:%m-%d} {clock}', market) if clock else f'{day:%m-%d}'


# -- one announcement ------------------------------------------------------------

def stop_word(notice: Notice) -> Optional[str]:
    """What an announcement of the kind S is about; None when neither form nor title say it, or the title says more than one."""
    form, title = notice.form or '', re.sub(r'\s+', '', notice.title)
    if form.startswith('NT '):
        return PUT_OFF
    if form.split('/')[0] == '25' or form.endswith(' 3.01'):
        return DELISTED
    said = [word for word, found in ((STOPPED, _STOP.search(title)), (DELISTED, _OUT.search(title.replace('退市风险警示', ''))),
                                     (WARNED, '风险警示' in title)) if found]
    if not said:
        return PUT_OFF if _LATE.search(title) else None
    return said[0] if len(said) == 1 else None


def word_of(notice: Notice, market: str) -> str:
    """The program's word for the kind of an announcement."""
    form = notice.form or ''
    if market == HK and notice.kind == 'R' and notice.level == 1:
        return HK_RESULTS
    if market == US and form.startswith('6-K') and notice.kind != 'R':
        return FOREIGN_REPORT
    if market == US and form.startswith(('8-K', '6-K')) and notice.kind == 'R':
        return US_RESULTS
    return notice.kind == 'S' and stop_word(notice) or LABELS.get(notice.kind, LABELS['N'])


def label_of(notice: Notice, market: str) -> str:
    """The word for its kind; that of a US filing with its form, for its title says little."""
    word = word_of(notice, market)
    if market != US or not notice.form or word == FOREIGN_REPORT:
        return word
    return msg('{label}（{form}）', label=word, form=notice.form)


def url_of(notice: Notice) -> Optional[str]:
    """The page of the source for a person to open, or None for an id that is not one of its announcements."""
    if notice.source != SOURCE_NOTICES or not _NOTICE_ID.fullmatch(notice.source_id):
        return None
    return LINK.format(code=re.sub(r'[.\-]', '_', notice.key.split(':', 1)[1]), notice=notice.source_id)


# -- the companies ---------------------------------------------------------------

@dataclass(frozen=True)
class Company:
    key: str
    ticker: str                             # as the ledger spells it
    name: str
    market: str
    wrong: Optional[str] = None             # why no source can be asked about this code (core.facts.collect leaves it out)
    important: Tuple[Notice, ...] = ()      # of the window, newest first
    other: Tuple[Notice, ...] = ()


def companies(held: Sequence[Tuple[str, str, str]]) -> Tuple[List[Company], List[Company]]:
    """``(companies, funds)`` among the holdings ``(account, ticker, name)``, each listing once: mainland, Hong Kong, New York."""
    found: Dict[str, Company] = {}
    for _, ticker, name in held:
        try:
            instrument = parse(ticker)
        except InstrumentError:
            continue
        if instrument.kind == 'equity':
            found.setdefault(instrument.quote_key, Company(instrument.quote_key, ticker, name, instrument.market, instrument.symbol_problem))
    covers = store.covers(found)
    sorted_out: Tuple[List[Company], List[Company]] = ([], [])
    for item in sorted(found.values(), key=lambda item: MARKETS.index(item.market)):
        kind = kind_of(item.ticker, item.name, store.notices(item.key), covers.get((item.key, SOURCE_NOTICES)))
        sorted_out[kind == FUND].append(item)
    return sorted_out


def covered(held: Sequence[Tuple[str, str, str]], clock) -> Set[str]:
    """The quote keys of the listings this section speaks for, also when it has nothing fresh about them; none when it is off."""
    return {item.key for item in companies(held)[0]} if enabled() else set()


def looked_up(held: Sequence[Tuple[str, str, str]]) -> bool:
    """Whether the program has ever tried to read the announcements of one of these holdings."""
    return bool(store.covers(item.key for item in companies(held)[0]))


# -- the window ------------------------------------------------------------------

def window_start(clock, trading_date: str) -> datetime:
    """When the last stored pre-market brief of an earlier trading day was made; without one, the mainland's previous close."""
    today, newest = date.fromisoformat(trading_date), briefs.latest_date(briefs.PREMARKET)
    previous = clock.previous_trading_day(CN, today)
    day = min(previous, date.fromisoformat(newest)) if newest else None     # over a pause in one step
    while day and today - day <= LOOK_BACK:
        brief = briefs.load(briefs.PREMARKET, day.isoformat())
        if brief is not None:
            return datetime.fromisoformat(brief['generated_at'])
        day = clock.previous_trading_day(CN, day)
    return clock.session_end(CN, previous)


def seen_between(start: datetime, end: datetime, keys: Sequence[str]) -> List[Notice]:
    """What was seen for the first time after ``start`` and up to ``end``, newest publication first."""
    return [notice for notice in reversed(store.seen_after(start, keys)) if datetime.fromisoformat(notice.seen_at) <= end]


# -- how far the sources were read -----------------------------------------------

def _notices_fresh(cover: Optional[Cover], start: datetime, now: datetime) -> bool:
    """Whether nothing found means nothing there: the last look went well, after the last brief and before the moment of this one, and
    it is this morning's once its time has come."""
    if cover is None or cover.problem or not cover.last_ok:
        return False
    read, morning = datetime.fromisoformat(cover.last_ok), datetime.combine(now.astimezone(SHANGHAI).date(), MORNING, tzinfo=SHANGHAI)
    return start < read <= now and read >= (morning if now >= morning else now - timedelta(hours=FRESH_HOURS))


def _days_fresh(cover: Optional[Cover], now: datetime) -> bool:
    return bool(cover and cover.last_ok and not cover.problem and datetime.fromisoformat(cover.last_ok) >= now - DAYS_FRESH)


def _silent_text(source: str, last_ok: Optional[str], problem: Optional[str], waiting: bool, now: datetime) -> str:
    """Since when a list was not read, and why when a try failed. ``waiting``: it was too long for the run that tried."""
    of_days = source == SOURCE_DAYS
    if last_ok is not None and not problem and not of_days and datetime.fromisoformat(last_ok) > now:
        return msg('做这份简报时公告还在读取，这里还没有')
    if waiting and not problem and not of_days:
        return (msg('公告很多，第一次读取还没有做完') if last_ok is None
                else msg('公告很多，{moment} 以后的还没有读', moment=moment_text(datetime.fromisoformat(last_ok))))
    if last_ok is None:
        if problem:
            return (msg('还没有取到预约的业绩日：{reason}', reason=problem) if of_days
                    else msg('还没有取到公告：{reason}', reason=problem))
        return msg('还没有取过预约的业绩日') if of_days else msg('还没有取过公告')
    since = moment_text(datetime.fromisoformat(last_ok))
    if problem:
        return (msg('{moment} 以后没有取到预约的业绩日：{reason}', moment=since, reason=problem) if of_days
                else msg('{moment} 以后没有取到公告：{reason}', moment=since, reason=problem))
    return msg('{moment} 以后没有取过预约的业绩日', moment=since) if of_days else msg('{moment} 以后没有取过公告', moment=since)


def _silent(source: str, silent: Sequence[Company], covers: Dict, now: datetime) -> List[dict]:
    """One fact for all companies whose list was last read in the same run and is missing for the same reason."""
    groups: List[Tuple[Optional[str], Optional[str], bool, List[str]]] = []
    known = [(covers.get((item.key, source)), item.name) for item in silent]
    for cover, name in sorted(known, key=lambda pair: (pair[0] and pair[0].last_ok or '', pair[0] and pair[0].problem or '')):
        last_ok, problem, waiting = (cover.last_ok, cover.problem, bool(cover.waiting)) if cover else (None, None, False)
        for first, reason, too_long, names in groups:
            if (reason, too_long) == (problem, waiting) and _same_run(first, last_ok) and _is_later(first, now) == _is_later(last_ok, now):
                names.append(name)
                break
        else:
            groups.append((last_ok, problem, waiting, [name]))
    facts = []
    for last_ok, problem, waiting, names in groups:
        text = _silent_text(source, last_ok, problem and recognised(problem, ERROR_KINDS), waiting, now)
        facts.append(briefs.fact(msg('、').join(names), None, text, source=SOURCE, as_of=briefs.stamp(now), unit='count',
                                 status=briefs.unavailable_status(text),
                                 metric='results_soon_count' if source == SOURCE_DAYS else 'company_notice_count'))
    return facts


def _wrong(items: Sequence[Company], stamp: str) -> List[dict]:
    """Holdings whose code is no share's: nothing was asked about them, and nothing will be until the code is right."""
    facts = []
    for item in items:
        text = msg('没有查公告：{reason}', reason=item.wrong)
        facts.append(briefs.fact(item.name, None, text, source=None, as_of=stamp, unit='count', status=briefs.unavailable_status(text),
                                 metric='company_notice_count', ref={'ticker': item.ticker}))
    return facts


def _same_run(first: Optional[str], other: Optional[str]) -> bool:
    if first is None or other is None:
        return first is other
    return datetime.fromisoformat(other) - datetime.fromisoformat(first) < timedelta(hours=1)


def _is_later(read: Optional[str], now: datetime) -> bool:
    return read is not None and datetime.fromisoformat(read) > now


def unread(brief: Mapping) -> bool:
    """Whether a brief says of a company that its announcements were not read: made again after the next look it would say more."""
    return any(fact['value'] is None and fact['metric'] == 'company_notice_count' and fact['source'] == SOURCE
               for part in brief['sections'] if part['id'] == SECTION_ID for fact in part['facts'])


# -- results days ----------------------------------------------------------------

def expected_on(row: ResultsDay) -> date:
    """The day in whose course, or on whose evening, the results are out: a booked report comes on the evening before its day."""
    day = date.fromisoformat(row.day)
    return day - timedelta(days=1) if row.sure == 'booked' else day


def why_text(row: ResultsDay, earlier: Optional[str]) -> str:
    """What is known about a results day that is still ahead: '年报，预约披露日 2 月 4 日，可能改期'."""
    before = day_text(date.fromisoformat(earlier)) if earlier else None
    if row.sure == 'announced':
        return msg('公司已公告董事会日期，改过期，原来是 {day}', day=before) if before else msg('公司已公告董事会日期')
    report, day = REPORTS.get((row.period_end or '')[5:7], LABELS['R']), day_text(date.fromisoformat(row.day))
    return (msg('{report}，改过期：预约披露日 {day}，原来是 {before}', report=report, day=day, before=before) if before
            else msg('{report}，预约披露日 {day}，可能改期', report=report, day=day))


def _when_expected(row: ResultsDay, today: date) -> str:
    day = expected_on(row)
    if row.sure != 'booked':
        return msg('今天') if day == today else day_text(day)
    return msg('今天晚上前后') if day == today else msg('{day}晚上前后', day=day_text(day))


def _results_row(company: Company, today: date) -> Optional[Tuple[str, dict]]:
    """``(order, item)`` of a company that publishes results in the next ``BRIEF_DAYS`` days, or has announced a day nobody has read."""
    row, earlier, notice = store.next_day(company.key, today)
    ref = {'ticker': company.ticker}
    if row is not None and date.fromisoformat(row.day) <= today + timedelta(days=BRIEF_DAYS):
        if expected_on(row) < today:         # its booked day, and it was not seen on the evening before
            when, why = msg('今天'), msg('{report}，已预约', report=REPORTS.get((row.period_end or '')[5:7], LABELS['R']))
        else:
            when, why = _when_expected(row, today), why_text(row, earlier)
        # On one day a report that comes in the evening stands after a board's results, which can come at noon.
        return f'{expected_on(row)} {row.sure}', {'ref': ref, 'text': msg('{name}　{when}（{why}）', name=company.name, when=when, why=why)}
    if notice is None:
        return None
    item = {'ref': ref, 'text': msg('{name}　公司已发董事会通知，日期没有读到', name=company.name)}
    url = url_of(notice)
    return '9999-12-31', {**item, 'url': url} if url else item


# -- the facts -------------------------------------------------------------------

@dataclass(frozen=True)
class Reading:
    """What the store gives for one brief."""
    items: Tuple[Company, ...]
    funds: Tuple[Company, ...]
    results: Dict[str, Tuple[str, dict]]    # by key, see _results_row; the first part puts them in order
    booked: bool                            # whether one of these is a day booked with an exchange
    silent: Tuple[Company, ...]             # whose announcements were not read as they should have been
    days_silent: Tuple[Company, ...]        # the same for the booked results days, but for codes that are wrong
    covers: Dict[Tuple[str, str], Cover]
    before: Tuple[Company, ...]             # with what came since the last brief and is too old to be listed (``important``, ``other``)
    start: datetime
    now: datetime

    @property
    def besides(self) -> List[Company]:
        """Companies named for something else that announced more than that."""
        return [item for item in self.items if item.other and item not in self.quiet]

    @property
    def quiet(self) -> List[Company]:
        """Companies nothing else is said of."""
        return [item for item in self.items if not item.important and item.key not in self.results and item not in self.silent]

    @property
    def oldest(self) -> datetime:
        """From when on announcements are listed."""
        return self.now - timedelta(days=BRIEF_DAYS)

    @property
    def as_of(self) -> str:
        """When the oldest of the lists that count was read; without one, now."""
        return briefs.stamp(self.read_to([item for item in self.items if item not in self.silent]))

    def read_to(self, items: Sequence[Company]) -> datetime:
        return min((datetime.fromisoformat(self.covers[item.key, SOURCE_NOTICES].last_ok) for item in items), default=self.now)


def _read(held: Sequence[Tuple[str, str, str]], clock, trading_date: str, now: datetime) -> Reading:
    found, funds = companies(held)
    keys, start, oldest = [item.key for item in found], window_start(clock, trading_date), now - timedelta(days=BRIEF_DAYS)
    new = seen_between(start, now, keys)
    items = _with(found, [notice for notice in new if published_since(notice, oldest)])
    missed = [notice for notice in new if not published_since(notice, oldest) and published_since(notice, start - timedelta(days=1))]
    covers = store.covers(keys)
    # The brief is of today; what is seen so far of a coming one (``premarket.so_far``) is read today as well.
    rows = {item.key: _results_row(item, now.astimezone(SHANGHAI).date()) for item in items}
    results = {key: row for key, row in rows.items() if row is not None}
    markets = {item.key: item.market for item in items}
    return Reading(
        items=tuple(items), funds=tuple(funds), results=results, booked=any(markets[key] == CN for key in results),
        silent=tuple(item for item in items if not _notices_fresh(covers.get((item.key, SOURCE_NOTICES)), start, now)),
        days_silent=tuple(item for item in items if item.market == CN and not item.wrong
                          and not _days_fresh(covers.get((item.key, SOURCE_DAYS)), now)),
        covers=covers, before=tuple(item for item in _with(found, missed) if item.important or item.other), start=start, now=now)


def _with(found: Sequence[Company], notices: Sequence[Notice]) -> List[Company]:
    """The companies with these announcements, in the order given."""
    return [replace(item, important=tuple(notice for notice in notices if notice.key == item.key and notice.level == 1),
                    other=tuple(notice for notice in notices if notice.key == item.key and notice.level != 1)) for item in found]


def _fact(day: Reading, label: str, value: int, text: str, metric: str, rows: List[dict], *, ticker: Optional[str] = None,
          fold: bool = False) -> dict:
    fact = briefs.fact(label, value, text, source=SOURCE, as_of=day.as_of, unit='count', metric=metric, items=rows, ref={'ticker': ticker})
    return {**fact, 'fold': True} if fold and rows else fact


def _title_row(notice: Notice, company: Company, *, named: bool = False) -> dict:
    when, (day, clock), url = _when(notice, company.market), published(notice, company.market), url_of(notice)
    row = {'ref': {'ticker': company.ticker}, 'text': msg('{name} {time}', name=company.name, time=when) if named else when,
           'label': label_of(notice, company.market), 'title': untrusted(notice.title, 300, markup=False),
           'published': f'{day} {clock}' if clock else f'{day}'}
    return {**row, 'url': url} if url else row


def _company_fact(day: Reading, item: Company) -> dict:
    count = len(item.important)
    text = (msg('{count} 件', count=count) if count <= MOST
            else msg('{count} 件，列出最新的 {listed} 件', count=count, listed=MOST))
    return _fact(day, item.name, count, text, 'company_notice_count', [_title_row(notice, item) for notice in item.important[:MOST]],
                 ticker=item.ticker)


def _results_fact(day: Reading) -> dict:
    rows = []
    for item in sorted((item for item in day.items if item.key in day.results), key=lambda item: day.results[item.key][0]):
        row = day.results[item.key][1]
        # Named here it is not among the others below: whether it announced something is said here too.
        if not (item.important or item.other or item in day.silent):
            row = {**row, 'text': msg('{row}　没有新公告', row=row['text'])}
        rows.append(row)
    if any(item.market == US for item in day.items):
        rows.append({'text': US_DAYS_MISSING})
    count = len(day.results)
    return _fact(day, msg('快公布业绩'), count, msg('{count} 只', count=count), 'results_soon_count', rows)


def _folded(owners: Sequence[Company], *, important_first: bool = False) -> List[dict]:
    """The titles of these companies that are not listed openly, the newest ``MOST``; how many there are when that is not all."""
    found = [(notice, item) for item in owners for notice in (*(item.important if important_first else ()), *item.other)]
    found.sort(key=lambda pair: (pair[0].published_at or pair[0].published_on, pair[0].id or 0), reverse=True)
    if important_first:
        found.sort(key=lambda pair: pair[0].level != 1)
    rows = [_title_row(notice, item, named=True) for notice, item in found[:MOST]]
    if len(found) > MOST:
        rows.insert(0, {'text': msg('共 {total} 条，列出最新的 {listed} 条', total=len(found), listed=MOST)})
    return rows


def _counts(owners: Sequence[Company]) -> str:
    return msg('、').join(msg('{name} {count} 条', name=item.name, count=len(item.other)) for item in owners)


def _besides_fact(day: Reading) -> dict:
    owners = day.besides
    return _fact(day, msg('另有其他公告'), sum(len(item.other) for item in owners), _counts(owners), 'other_notice_count',
                 _folded(owners), fold=True)


def _quiet_text(quiet: Sequence[Company]) -> str:
    """What companies without an important announcement did announce."""
    more, none = [item for item in quiet if item.other], [item for item in quiet if not item.other]
    abroad = any(item.market == US for item in none)         # of these not everything is collected
    if not more:
        return msg('没有公告（美股的内部人买卖等文件不收）。') if abroad else msg('没有公告。')
    text = msg('有公告，但程序看标题没有判断为重要：{listed}（可能判断错，点开看标题）。', listed=_counts(more))
    if not none:
        return text
    return text + (msg('另外 {count} 只没有公告（美股的内部人买卖等文件不收）。', count=len(none)) if abroad
                   else msg('另外 {count} 只没有公告。', count=len(none)))


def _period(day: Reading, read_to: datetime) -> str:
    """'1 月 27 日 8:45 到今天 8:15': what the line of the others is about, up to the oldest reading that counts."""
    since = moment_text(max(day.start, day.oldest))
    if _is_today(read_to, day.now):
        return msg('{since} 到今天 {time}', since=since, time=clock_text(read_to))
    return msg('{since} 到 {until}', since=since, until=moment_text(read_to))


def _is_today(moment: datetime, now: datetime) -> bool:
    return moment.astimezone(SHANGHAI).date() == now.astimezone(SHANGHAI).date()


def _older(day: Reading, items: Sequence[Company]) -> bool:
    """Whether something stands here that was published well before the window: seen only now, as on the first morning."""
    limit = day.start - timedelta(days=2)
    return any(notice.published_at and datetime.fromisoformat(notice.published_at) < limit
               for item in items for notice in (*item.important, *item.other))


def _older_text(day: Reading) -> str:
    return msg('有些公告是 {day}以前发布的，程序这次才第一次看到（最多往前看 14 天）。', day=day_text(day.start.astimezone(SHANGHAI).date()))


def _quiet_fact(day: Reading, others_named: bool) -> dict:
    """What there is of the companies nothing else is said of, and until when that is known; on a day without anything one line, which
    speaks of the results too."""
    quiet, count, read_to = day.quiet, len(day.quiet), day.read_to(day.quiet)
    period, rows, markets = _period(day, read_to), _folded(quiet), {item.market for item in quiet}
    after = []
    if _older(day, quiet):
        after.append(_older_text(day))                       # the line has just named the moment from which it counts
    if others_named:
        label, text = msg('其余 {count} 只（{period}）', count=count, period=period), _quiet_text(quiet)
    elif rows or day.days_silent or markets != {CN}:
        label, text = msg('{count} 只持仓（{period}）', count=count, period=period), _quiet_text(quiet)
        if _none_due(day):
            after.append(msg('没有查到 14 天内要公布业绩的。'))
    else:
        label = msg('{count} 只持仓', count=count)
        text = (msg('都没有公告，14 天内也没有公布业绩的（{period}）', period=period) if count > 1
                else msg('没有公告，14 天内也没有公布业绩的（{period}）', period=period))
        after = [msg('。')] if day.now - read_to > STILL_NEW else []
    if day.now - read_to > STILL_NEW:
        after.append(msg('{time} 以后还没有再看。', time=clock_text(read_to) if _is_today(read_to, day.now) else moment_text(read_to)))
    return _fact(day, label, count, msg('').join([text, *after]) if after else text, 'quiet_company_count', rows, fold=True)


def _none_due(day: Reading) -> bool:
    """Whether it can be said that no results are due: not where the days could not be read, nor of New York alone."""
    return not day.results and not day.days_silent and {item.market for item in day.items} != {US}


def _before_fact(day: Reading) -> dict:
    """After a pause of more than ``BRIEF_DAYS`` days: what was published in it and is too old to be listed above."""
    important, other = (sum(len(getattr(item, which)) for item in day.before) for which in ('important', 'other'))
    parts = ([msg('{count} 件重要的', count=important)] if important else []) + ([msg('{count} 条其他的', count=other)] if other else [])
    text = msg('还有 {counts}，程序这次才看到，没有列在上面', counts=msg('、').join(parts))
    return _fact(day, msg('{day}以前', day=day_text(day.oldest.astimezone(SHANGHAI).date())), important + other, text, 'earlier_notice_count',
                 _folded(day.before, important_first=True), fold=True)


def _days_fact(day: Reading, none_named: bool) -> Optional[dict]:
    """While no results are due: of which companies the program would not know it. ``none_named``: the line of the others spoke of it."""
    unknown = [item for item in day.items if item.market == US or (item.market == HK and none_named and _none_due(day))]
    if day.results or not unknown:
        return None
    markets = {item.market for item in unknown}
    text = msg('').join(([HK_DAYS_LATE] if HK in markets else []) + ([US_DAYS_MISSING] if US in markets else []))
    return _fact(day, msg('业绩日'), len(unknown), text, 'results_unknown_count', [])


def _note(day: Reading, trading_date: str) -> str:
    parts, markets = [NOTE], {item.market for item in day.items}
    if CN in markets:
        parts.append(FORMAL_DAY_NOTE)
    if US in markets:
        parts.append(US_NOT_STORED)                          # else 没有公告 would be wrong of them
    if day.booked:
        parts.append(BOOKED_NOTE)
    if _older(day, day.items) and not _older(day, day.quiet):
        parts.append(_older_text(day))
    if day.funds:
        parts.append(msg('按代码或名称看是基金的，没有公司公告，不在这里：{names}。', names=msg('、').join(item.name for item in day.funds)))
    if trading_date[5:7] == '01' and CN in markets:
        parts.append(JANUARY_NOTE)
    return msg('').join(parts) if len(parts) > 1 else NOTE


def section(held: Sequence[Tuple[str, str, str]], clock, trading_date: str, now: Optional[datetime] = None) -> Optional[dict]:
    """The section for the holdings ``(account, ticker, name)``; None when it is off or no company is among them.

    ``now`` is the moment the brief is made for (its ``generated_at``): what is first seen later stands in the next one.
    """
    if not covered(held, clock):
        return None
    day = _read(held, clock, trading_date, now or clock.now())
    facts = [_company_fact(day, item) for item in day.items if item.important]
    if day.results:
        facts.append(_results_fact(day))
    if day.besides:
        facts.append(_besides_fact(day))
    others_named = bool(facts or day.silent)
    if day.quiet:
        facts.append(_quiet_fact(day, others_named))
    if day.before:
        facts.append(_before_fact(day))
    if facts:
        facts += [fact for fact in [_days_fact(day, not others_named)] if fact]
    stamp = briefs.stamp(day.now)
    unknown = (_silent(SOURCE_NOTICES, [item for item in day.silent if not item.wrong], day.covers, day.now)
               + _silent(SOURCE_DAYS, day.days_silent, day.covers, day.now) + _wrong([item for item in day.silent if item.wrong], stamp))
    return briefs.section(SECTION_ID, TITLE, facts + unknown, note=_note(day, trading_date),
                          status=None if facts else briefs.unavailable_status(unknown[0]['text']))


def unreadable(now: datetime) -> dict:
    """The section when the records themselves cannot be read."""
    status = briefs.unavailable_status(UNREADABLE)
    return briefs.section(SECTION_ID, TITLE, [briefs.fact(
        TITLE, None, msg('不可用：{reason}', reason=UNREADABLE), source=None, as_of=briefs.stamp(now), unit='count', status=status,
        metric='company_notice_count')], status=status)
