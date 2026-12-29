"""What the demo's pre-market brief shows under 财报日与公司大事: invented announcements of the invented companies. What they published in the
years before, for 买卖当时 on their pages, is in ``core.facts.demo_past``.

``seed(day, say)`` writes what the program's two looks a day would have stored, up to the morning of the brief, through the store's own
functions. Everything is made up. An announcement has no page at the source and therefore no link. In both demos one company publishes
something that cannot wait: the evening on which it was first seen has a notification (``core.demo_seed.seed_evening``).

Only companies that the demo holds get rows, so that the small demo (``engine/scripts/create_demo.py``) and the large one
(``create_large_demo.py``) can both call it. The small one holds an index fund and a US company: one with other announcements only,
one with results; it has nobody whose results day is known in advance and no silent source, which the large one has.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Callable, Dict, List, Mapping, NamedTuple, Optional, Tuple

from core import desk_store
from core.facts import demo_past, store
from core.facts.collect import FIRST_DAYS
from core.facts.model import BOARD_NOTICE_TYPE, SOURCE_DAYS, SOURCE_FIGURES, SOURCE_NOTICES, URGENT, Notice, ResultsDay
from core.market.calendar import CN, HK, SHANGHAI, US, ZONES, SessionClock
from core.market.instruments import parse
from core.provider_errors import ERR_CONNECTION
from core.routines import brief_inputs as inputs

EVENING, MORNING = time(21, 40), time(8, 15)
BRIEF_LOOKS_BACK = 14                       # days; what was published before is of the past (``demo_past``) and was seen before
BOARD_IN = 9                                # days from the brief to the board meeting on the results, or to the next day of trading after them


class Paper(NamedTuple):
    """An invented announcement: its time on the exchange's clock, its kind and level, its title in the demo's two languages."""
    at: str
    kind: str
    level: int
    title: str
    english: str
    form: Optional[str] = None
    codes: Tuple[str, ...] = ()


PAPERS: Dict[str, Tuple[Paper, ...]] = {
    # the small demo
    'SHA:DEMO': (
        Paper('17:32', 'N', 0, '关于新增流动性服务商的公告', 'One more liquidity provider'),
        Paper('17:31', 'N', 0, '关于调整申购赎回清单的公告', 'A change to the list for creations and redemptions')),
    'NASDAQ:DEMO': (
        Paper('07:12', 'R', 1, 'Current report, items 2.02 and 9.01', 'Current report, items 2.02 and 9.01', '8-K 2.02'),
        Paper('16:42', 'R', 1, 'Quarterly report [Sections 13 or 15(d)]', 'Quarterly report [Sections 13 or 15(d)]', '10-Q')),
    # the large demo
    'SHA:LX6101': (
        Paper('19:26', 'C', 1, '关于签订重大销售合同的公告', 'A major sales contract was signed'),
        Paper('18:04', 'H', 1, '关于持股5%以上股东减持股份计划的公告', 'A holder of more than 5% plans to reduce its stake'),
        Paper('18:03', 'N', 0, '关于召开临时股东会的通知', 'Notice of an extraordinary general meeting')),
    'SHA:LX6102': (
        Paper('19:32', 'F', 1, '业绩预告公告', 'Results forecast'),),
    'SHA:LX6103': (
        Paper('17:48', 'O', 2, '关于月度经营数据的公告', 'Operating figures of the month'),
        Paper('17:47', 'N', 0, '董事会决议公告', 'Resolutions of the board')),
    'HKG:HX0901': (
        Paper('17:05', 'N', 0, '董事会会议通告', 'Notice of board meeting', None, (BOARD_NOTICE_TYPE,)),),
    'NASDAQ:SAMPLHAL': (
        Paper('16:08', 'R', 1, 'Current report, items 2.02 and 9.01', 'Current report, items 2.02 and 9.01', '8-K 2.02'),),
}
BOARD_MEETS = 'HKG:HX0901'                  # its results are due in the days after the brief
SILENT = 'SHE:LX3003'                       # its list could not be read on the morning of the brief


def seed(day: Mapping[int, date], say: Callable[[str], str]) -> date:
    """Fill the store for the brief of ``day[1]`` (``{k: the k-th trading day back}``); ``say`` puts the demo's names into its language.
    The day on whose evening the first announcement that cannot wait was seen.

    Needs the ledger. Nothing is dated after the morning of that brief but the day of a board meeting.
    """
    brief_day, clock = day[1], SessionClock()
    instruments = {ticker: parse(ticker) for _, ticker, _ in inputs.ledger_view(inputs.read_snapshot(), brief_day.isoformat()).held()}
    papers = {ticker: _notices(ticker, clock, brief_day, _english(say)) for ticker in instruments}
    told = min(date.fromisoformat(notice.published_on) for rows in papers.values() for notice in rows if notice.level == 1 and notice.kind in URGENT)
    evening = brief_day - timedelta(days=1)
    past = brief_day - timedelta(days=BRIEF_LOOKS_BACK + 1)
    with desk_store.pinned_now(datetime.combine(past, EVENING, tzinfo=SHANGHAI)):
        listed = demo_past.seed(brief_day, past, _english(say))
    *evenings, morning = (datetime.combine(on, at, tzinfo=SHANGHAI) for on, at in
                          (*((on, EVENING) for on in sorted({told, evening})), (brief_day, MORNING)))
    for look in (*evenings, morning):
        with desk_store.pinned_now(look):
            store.save_notices(notice for rows in papers.values() for notice in rows if datetime.fromisoformat(notice.published_at) <= look)
            for key in listed:
                silent = key == SILENT and look == morning
                for source in (SOURCE_NOTICES, SOURCE_DAYS, SOURCE_FIGURES) if parse(key).market == CN else (SOURCE_NOTICES,):
                    store.save_cover(key, source, first=look.date() - timedelta(days=FIRST_DAYS), last=look.date(),
                                     ok=not silent, problem=ERR_CONNECTION if silent else None)
    if BOARD_MEETS in instruments:
        [notice] = papers[BOARD_MEETS]
        meets = brief_day + timedelta(days=BOARD_IN)
        while not clock.is_trading_day(HK, meets):
            meets += timedelta(days=1)
        with desk_store.pinned_now(evenings[-1]):
            store.save_day(ResultsDay(notice.key, None, meets.isoformat(), 'announced', SOURCE_NOTICES,
                                      notice.source_id))
    return told


def _english(say: Callable[[str], str]) -> bool:
    return say('示例宽基') != '示例宽基'


def _notices(ticker: str, clock: SessionClock, brief_day: date, english: bool) -> List[Notice]:
    """The papers of a listing, published on the last day of trading before the brief, at its exchange or in the mainland."""
    instrument = parse(ticker)
    on = max(clock.previous_trading_day(market, brief_day) for market in (instrument.market, CN))
    rows = []
    for number, paper in enumerate(PAPERS.get(ticker, ()), 1):
        moment = datetime.combine(on, time.fromisoformat(paper.at), tzinfo=ZONES[instrument.market])
        local = moment.astimezone(SHANGHAI)
        rows.append(Notice(
            key=instrument.quote_key, source=SOURCE_NOTICES, source_id=f'demo-{instrument.quote_key}-{number}',
            title=paper.english if english else paper.title, codes=paper.codes, form=paper.form, published_at=local.isoformat(),
            published_on=local.date().isoformat(), formal_on=on.isoformat(), kind=paper.kind, level=paper.level))
    return rows
