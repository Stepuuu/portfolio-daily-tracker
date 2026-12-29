"""One run over the listings he holds or has traded: ask, store, and write down how far each list is complete.

``run(evening, clock)`` reads, in this order:

* the announcements of every listing, from three days before the day its list is complete to, the first time three years back. A list
  that was not read last time, or never, comes first. One that says nothing new still has to hold something that was known before:
  the source gives an empty list too when something is wrong with it (``_Run._ask``);
* the booked results days of the mainland listings: every day in the months in which reports are booked and come out, else once a week;
* in the evening the text of the newest board meeting notice of a Hong Kong company while its day is not known, at most ``TEXTS_A_RUN``
  texts, those that were refused before first;
* in the evening the table of results of a mainland company whose new report has no figures yet, else once a week.

With ``since`` a run goes on with what an earlier one left: a list that was read well at that moment or later is not asked for again.

What a request brought is stored before the next one is made. A run that ends early loses nothing: what is not complete is asked for
again from the same day on. A source that does not answer is no exception here, it is the ``problem`` of the listings it left unread
(``store.save_cover``). Exceptions are only ``trade_review.ReviewUnavailable`` (his records cannot be read), ``web.Stopped`` and what
the store raises.

The log has numbers of listings and announcements, never which ones.
"""
from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Dict, List, Mapping, Optional, Tuple
from urllib.parse import urlsplit

from core.facts import days, notices, reports, store, titles, web
from core.facts.model import SOURCE_DAYS, SOURCE_FIGURES, SOURCE_NOTICES, WINDOW_DAYS, Cover, Notice, Result, ResultsDay
from core.importers.codes import a_share
from core.market.calendar import SHANGHAI, SessionClock
from core.market.instruments import CN, HK, US, InstrumentError, parse
from core.provider_errors import ERR_CONNECTION, ERR_PARSE, ERR_PROVIDER, ERR_TIMEOUT
from core.trade_review import Records, load_records

logger = logging.getLogger(__name__)

OVERLAP_DAYS = 3                         # read again each time: a filing may reach the source hours after its publication
FIRST_DAYS = 3 * 366 + WINDOW_DAYS       # the three years of the picture and the days before its first trade
KNOWN = 3                                # announcements a list goes back over: the source may have taken one of them back
WEEK = 7
BOOKING_MONTHS = frozenset({1, 2, 3, 4, 7, 8, 10})        # when reports are booked, moved and published
NEW_REPORT_DAYS = 14                     # so long the table is asked every evening for a report it does not have yet
NO_TEXT_DAYS = 3                         # after so long a notice without a text is one whose text does not come
MEETING_AHEAD = 120                      # days between the notice of a board meeting and the meeting, at most
SILENT = frozenset({ERR_CONNECTION, ERR_TIMEOUT, ERR_PROVIDER})

_one_run = threading.Lock()


@dataclass(frozen=True)
class Listing:
    key: str
    market: str
    held: bool


def listings(clock: SessionClock) -> List[Listing]:
    """What is asked for: everything held now or ever traded, in the ledger or the snapshots, once each. Not mainland funds, whose code
    says what they are; a foreign fund is asked for like a company, because only its announcements tell it from a property trust."""
    return listings_of(load_records(clock.local_date().isoformat()))


def listings_of(records: Records) -> List[Listing]:
    held: Dict[str, bool] = {}
    markets: Dict[str, str] = {}
    for line in records.lines:
        try:
            instrument = parse(line.ticker)
        except InstrumentError:          # an entry nobody can quote either
            continue
        if instrument.kind != 'equity' or instrument.symbol_problem:
            continue
        if instrument.market == CN and a_share(instrument.code).kind in ('etf', 'fund'):
            continue
        key = instrument.quote_key
        markets[key] = instrument.market
        held[key] = held.get(key, False) or bool(line.now)
    return [Listing(key, markets[key], held[key]) for key in sorted(held)]


def run(evening: bool, clock: SessionClock, *, since: Optional[datetime] = None, stop: Optional[threading.Event] = None) -> Result:
    """Read what is new for every listing, but for those read since ``since`` (they count as read). ``stop`` ends the run at its next
    request (``web.Stopped``)."""
    with _one_run:                       # the morning's run may still be going when a delayed evening's begins
        asked = listings(clock)
        if not asked:
            return Result((), (), 0)
        store.relabel(titles.classify, titles.VERSION)
        covers = store.covers([item.key for item in asked])
        with web.asking(web.Budget(careful=_silent_hosts(covers), stop=stop)) as budget:
            result = _Run(asked, evening, clock.local_date().isoformat(), covers, budget, since).all()
        logger.info('facts: %s run: %s listings read, %s not, %s new announcements, %s requests', 'evening' if evening else 'morning',
                    len(result.read), len(result.unread), result.new, budget.requests)
        return result


def _silent_hosts(covers: Mapping[Tuple[str, str], Cover]) -> set:
    """The hosts that did not answer the last time they were asked: the run begins with one request there."""
    return {_host(key, source) for (key, source), cover in covers.items() if cover.problem in SILENT}


def _host(key: str, source: str) -> str:
    if source == SOURCE_NOTICES:
        return urlsplit(notices.URL).netloc
    return urlsplit(days.TEXTS if parse(key).market == HK else web.TABLES).netloc


def _shifted(day: str, by: int) -> str:
    return (date.fromisoformat(day) + timedelta(days=by)).isoformat()


class _Run:
    def __init__(self, asked: List[Listing], evening: bool, today: str, covers: Mapping[Tuple[str, str], Cover], budget: web.Budget,
                 since: Optional[datetime] = None):
        self.asked, self.evening, self.today, self.covers, self.budget, self.since = asked, evening, today, covers, budget, since
        self.new, self.problem = 0, None

    def all(self) -> Result:
        read, unread = self._read_notices()
        mainland = [item for item in self.asked if item.market == CN]
        for item in mainland:
            self._read_booking(item.key)
        if self.evening:
            self._read_meetings([item for item in self.asked if item.market == HK])
            for item in mainland:
                if item.key in read:     # a figure stored without its report would stay without its time and link
                    self._read_figures(item.key)
        return Result(tuple(read), tuple(unread), self.new, self.problem)

    def _turn(self, item: Listing) -> tuple:
        cover = self.covers.get((item.key, SOURCE_NOTICES))
        return cover is not None and cover.last_ok == cover.checked_at, not item.held

    # -- announcements ------------------------------------------------------------------------------------

    def _read_notices(self) -> Tuple[List[str], List[str]]:
        """``(the listings whose list was read, those whose list was not)``."""
        read, unread, empty = [], [], []
        for item in sorted(self.asked, key=self._turn):
            if self._was_read(item.key):
                read.append(item.key)
                continue
            answer = self._ask(item)
            if answer.complete and not answer.received:
                empty.append((item, answer))
            else:
                (read if self._keep(item.key, answer, answer.problem) else unread).append(item.key)
        # A source that has lost what it must have is not believed about the listings either that may really have nothing.
        lost = any(self._must_have_some(item) for item, _ in empty)
        for item, answer in empty:
            (read if self._keep(item.key, answer, ERR_PARSE if lost else None) else unread).append(item.key)
        return read, unread

    def _was_read(self, key: str) -> bool:
        cover = self.covers.get((key, SOURCE_NOTICES))
        return bool(self.since and cover and cover.last_ok and not cover.problem and datetime.fromisoformat(cover.last_ok) >= self.since)

    def _ask(self, item: Listing) -> notices.Answer:
        """The list from ``OVERLAP_DAYS`` days before the day it is complete to, and so far back that it holds ``KNOWN`` announcements
        that are stored already (all of it when there are none): then an empty one is no answer. This makes a list a few rows longer.
        Not in New York, where a bank files a hundred papers a day that are not stored: there the longer one is asked for only when the
        short one is empty."""
        cover, begin = self.covers.get((item.key, SOURCE_NOTICES)), _shifted(self.today, -FIRST_DAYS)
        if cover is None or cover.last_day is None:
            return notices.fetch(item.key, begin, self.today, long=self.evening)
        first, known = _shifted(cover.last_day, -OVERLAP_DAYS), self._known_from(item.key) or begin
        answer = notices.fetch(item.key, first if item.market == US else min(first, known), self.today, long=self.evening)
        if answer.complete and not answer.received and known < answer.first:
            answer = notices.fetch(item.key, known, self.today, long=self.evening)
        return answer

    @staticmethod
    def _known_from(key: str) -> Optional[str]:
        """The formal day of the last but some of the announcements that are stored, None without any."""
        stored = sorted((notice.formal_on or notice.published_on for notice in store.notices(key)), reverse=True)
        return stored[min(len(stored), KNOWN) - 1] if stored else None

    @staticmethod
    def _must_have_some(item: Listing) -> bool:
        """Whether an empty list cannot be true: something of it is stored, or it is a mainland share, which has reports every quarter."""
        return item.market == CN and a_share(parse(item.key).code).kind == 'stock' or bool(store.notices(item.key))

    def _keep(self, key: str, answer: notices.Answer, problem: Optional[str]) -> bool:
        """Store what came and how far the list is complete now; whether it was read."""
        self.new += len(store.save_notices(answer.rows))
        complete = answer.complete and problem is None
        store.save_cover(key, SOURCE_NOTICES, first=answer.first, last=self.today, ok=complete, problem=problem, waiting=int(answer.too_many))
        self.problem = self.problem or problem
        return complete

    # -- results days -------------------------------------------------------------------------------------

    def _read_booking(self, key: str) -> None:
        daily = date.fromisoformat(self.today).month in BOOKING_MONTHS
        if not self._is_due((key, SOURCE_DAYS), 1 if daily else WEEK):
            return
        try:
            booked = days.booked(key)
        except web.Refused as exc:
            store.save_cover(key, SOURCE_DAYS, ok=False, problem=exc.kind)
            return
        for row in booked:
            store.save_day(row)
        store.save_cover(key, SOURCE_DAYS, last=self.today, ok=True)

    def _is_due(self, which: Tuple[str, str], every: int) -> bool:
        """Whether a table was not read yet, not at the last try, or ``every`` days ago or longer."""
        cover = self.covers.get(which)
        if cover is None or cover.last_ok is None or cover.problem:
            return True
        read_on = datetime.fromisoformat(cover.last_ok).astimezone(SHANGHAI).date().isoformat()
        return read_on <= _shifted(self.today, -every)

    def _read_meetings(self, companies: List[Listing]) -> None:
        """The days in the newest notices of board meetings. Those whose text was refused before come first, the oldest of them first."""
        unread = []
        for item in companies:
            notice, cover = store.next_day(item.key, self.today)[2], self.covers.get((item.key, SOURCE_DAYS))
            waiting = bool(cover and cover.waiting)
            if notice is not None:
                unread.append((not waiting, not item.held, notice.published_at or notice.published_on, item.key, notice))
            elif waiting:                # the results came before the text did
                store.save_cover(item.key, SOURCE_DAYS, last=self.today, ok=True)
        for _, _, _, key, notice in sorted(unread, key=lambda entry: entry[:4]):
            self._read_meeting(key, notice)

    def _read_meeting(self, key: str, notice: Notice) -> None:
        text = store.page(notice.source_id, 1)
        if text is None:
            try:
                text = self._meeting_text(notice)
            except web.Refused as exc:
                store.save_cover(key, SOURCE_DAYS, ok=False, problem=exc.kind, waiting=1)
                return
            if text is None:
                store.save_cover(key, SOURCE_DAYS, ok=False, waiting=1)
                return
        day = days.board_day(text)
        if day and notice.published_on <= day.isoformat() <= _shifted(notice.published_on, MEETING_AHEAD):
            store.save_day(ResultsDay(key, None, day.isoformat(), 'announced', SOURCE_NOTICES, notice.source_id))
        store.save_cover(key, SOURCE_DAYS, last=self.today, ok=True)

    def _meeting_text(self, notice: Notice) -> Optional[str]:
        """The text, kept so that it is never asked for again; None when it has to wait."""
        if not self.budget.take_text():
            return None
        text, pages = days.board_text(notice.source_id)
        if not text.strip() and notice.published_on > _shifted(self.today, -NO_TEXT_DAYS):
            return None                  # the source has only the file so far
        store.save_page(notice.source_id, 1, pages, text)
        return text

    # -- figures ------------------------------------------------------------------------------------------

    def _read_figures(self, key: str) -> None:
        said = [notice for notice in store.notices(key, level=1) if reports.report_of(notice)]
        if not self._is_due((key, SOURCE_FIGURES), WEEK) and not self._has_new_report(key, said):
            return
        try:
            found = reports.match(reports.fetch(key), said)
        except web.Refused as exc:
            store.save_cover(key, SOURCE_FIGURES, ok=False, problem=exc.kind)
            return
        # A new row whose report is not in the list yet waits for it: stored now, it would never get its time and link.
        store.save_figures(row for row in found if row.source_id or row.published_on < _shifted(self.today, -NEW_REPORT_DAYS))
        store.save_cover(key, SOURCE_FIGURES, last=self.today, ok=True)

    def _has_new_report(self, key: str, said: List[Notice]) -> bool:
        """Whether a report of the last days has no figures yet. The same report published twice on one day counts once."""
        with_figures = {figure.source_id for figure in store.figures(key)}
        done = {(reports.report_of(notice), notice.formal_on) for notice in said if notice.source_id in with_figures}
        return any((reports.report_of(notice), notice.formal_on) not in done for notice in said
                   if notice.published_on >= _shifted(self.today, -NEW_REPORT_DAYS))
