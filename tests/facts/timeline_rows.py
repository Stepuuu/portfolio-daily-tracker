"""The rows behind ``dashboard/frontend/tests/fixtures/facts.json``: his invented records and what two looks a day would have stored, so
that the program gives the answers the page is built against. The announcements and figures are read out of that file; what it only counts
(the less important ones) is made up here on days that give these counts."""
import json
import re
from datetime import datetime, timedelta
from pathlib import Path

from core import desk_store
from core.facts import reports, store
from core.facts.model import (BOARD_NOTICE_TYPE, PROFIT, REPORT_TYPES, REVENUE, SOURCE_DAYS, SOURCE_FIGURES, SOURCE_NOTICES, Figure, Notice,
                              ResultsDay)
from core.market.calendar import SHANGHAI, SessionClock
from core.market.instruments import parse
from core.provider_errors import ERR_CONNECTION
from tests.fakes import build_ledger, opening, trade
from tests.test_portfolio_days import group, write_snapshot

FIXTURE = Path(__file__).resolve().parents[2] / 'dashboard/frontend/tests/fixtures/facts.json'
LONG, RESEARCH = '长期账户', '研究账户'
CN, HK, US, ETF = 'SHA:DEMO1', 'HKG:09999', 'NASDAQ:DEMOS', 'SHA:510000'
NAMES = {CN: '示例电子', HK: '示例控股', US: '示例软件', ETF: '示例宽基'}
NOW = datetime(2026, 12, 25, 22, 0, tzinfo=SHANGHAI)
CLOCK = SessionClock(lambda: NOW)

# (evening or moment, how many, level): before, between and after his trades, and one on the day of the sale.
OTHERS = {
    CN: [('2025-11-20 19:00', 59, 2), ('2025-11-20 19:01', 6, 3), ('2026-02-10 19:00', 14, 0), ('2026-03-05 19:00', 7, 3),
         ('2026-04-10 19:00', 31, 0), ('2026-06-01 19:00', 60, 3), ('2026-08-05 19:00', 25, 0), ('2026-09-20 19:00', 37, 0),
         ('2026-10-30 10:00', 1, 0), ('2026-11-10 19:00', 33, 0)],
    HK: [('2026-06-01 19:00', 7, 2), ('2026-06-01 19:01', 30, 0), ('2026-08-03 19:00', 3, 0), ('2026-09-11 19:00', 1, 0), ('2026-09-28 19:00', 3, 0)],
    US: [('2026-04-01 09:00', 11, 2), ('2026-04-01 09:01', 8, 0), ('2026-07-08 09:00', 2, 3), ('2026-08-27 09:00', 1, 0), ('2026-09-10 09:00', 9, 0)],
}


def fixture() -> dict:
    return json.loads(FIXTURE.read_text('utf8'))


def notice_of(ticker: str, event: dict, codes=()) -> Notice:
    """The stored announcement of an event of the answer."""
    moment = datetime.fromisoformat(event['published']).astimezone(SHANGHAI)
    return Notice(ticker, SOURCE_NOTICES, event['id'][2:], event['title'], tuple(codes), event['form'], moment.isoformat(),
                  moment.date().isoformat(), (moment.date() + timedelta(days=1)).isoformat(), event['kind'], event['level'])


def report_codes(figures, event) -> tuple:
    kinds = {kind: code for code, kind in REPORT_TYPES.items()}
    return tuple(kinds[figure['report']] for figure in figures if figure['url'] == event['url'])


def others(ticker: str) -> list:
    """The announcements that are only counted; their time is given on the exchange's clock."""
    from core.market.calendar import ZONES
    rows = []
    for when, count, level in OTHERS.get(ticker, ()):
        moment = datetime.fromisoformat(when).replace(tzinfo=ZONES[parse(ticker).market]).astimezone(SHANGHAI)
        rows += [Notice(ticker, SOURCE_NOTICES, f'AN{re.sub(r"[^0-9]", "", when)}{level}{number:07d}', '示例：日常事项的公告', ('x',), None,
                        moment.isoformat(), moment.date().isoformat(), moment.date().isoformat(), 'N' if level != 2 else 'O', level)
                 for number in range(count)]
    return rows


def figures_of(ticker: str, answer: dict) -> list:
    """The rows of the source's table: the formal day is the one after the publication, a touched row has the day of next year's report."""
    rows = []
    for figure in answer['lanes']['company']['figures']:
        formal = (datetime.fromisoformat(figure['published']).date() + timedelta(days=1)).isoformat()
        for metric in (REVENUE, PROFIT):
            number = figure[metric]
            rows.append(Figure(ticker, metric, f'{figure["period_end"][:4]}-01-01', figure['period_end'], number['value'], None, number['growth'],
                               'CNY', None, formal, number['grade'], SOURCE_FIGURES, None,
                               formal if number['grade'] == 'untouched' else '2026-10-30'))
    return rows


def fill_store() -> None:
    answers = fixture()
    timelines = {CN: answers['timeline'], HK: answers['timeline_hk'], US: answers['timeline_us']}
    board = answers['status']['stocks'][1]['next']['url'].rsplit('/', 1)[1].removesuffix('.html')
    with desk_store.pinned_now(datetime(2026, 12, 25, 21, 41, tzinfo=SHANGHAI)):
        for ticker, answer in timelines.items():
            lanes = answer['lanes']
            store.save_notices([notice_of(ticker, event, report_codes(lanes['company']['figures'], event)) for event in lanes['events']['items']]
                               + others(ticker))
        store.save_notices([notice_of(CN, event) for event in answers['events']['items']])
        store.save_notices([Notice(HK, SOURCE_NOTICES, board, '董事会会议通告', (BOARD_NOTICE_TYPE,), None, '2026-12-18T17:05:00+08:00',
                                   '2026-12-18', '2026-12-18', 'N', 0)])
        store.save_figures(reports.match(figures_of(CN, timelines[CN]), store.notices(CN)))
        store.save_day(ResultsDay(CN, '2026-12-31', '2027-03-26', 'booked', SOURCE_DAYS))
        store.save_cover(CN, SOURCE_NOTICES, first='2025-10-01', last='2026-12-25', ok=True)
    with desk_store.pinned_now(datetime(2026, 10, 12, 21, 44, tzinfo=SHANGHAI)):
        store.save_cover(HK, SOURCE_NOTICES, first='2025-06-01', last='2026-10-12', ok=True)
    with desk_store.pinned_now(datetime(2026, 12, 25, 21, 42, tzinfo=SHANGHAI)):
        store.save_cover(HK, SOURCE_NOTICES, ok=False, problem=ERR_CONNECTION)
        store.save_cover(US, SOURCE_NOTICES, first='2023-12-26', last='2026-12-25', ok=True)
    with desk_store.pinned_now(datetime(2026, 12, 25, 21, 43, tzinfo=SHANGHAI)):
        store.save_cover(CN, SOURCE_FIGURES, first='2025-10-01', last='2026-12-25', ok=True)


def fill_records(directory) -> None:
    """His ledger, and one account that has only daily snapshots."""
    def one(kind, ticker, shares, price, day, currency='CNY'):
        return {**trade(kind, ticker, shares, price, currency=currency, account=LONG, date=day), 'name': NAMES[ticker]}
    build_ledger(directory, [
        opening(LONG, cash={'CNY': '1000000', 'USD': '100000'}, date='2026-01-05'),
        one('buy', CN, '1000', '10.00', '2026-03-03'), one('buy', CN, '800', '12.90', '2026-05-12'), one('buy', ETF, '2000', '3.950', '2026-06-16'),
        one('buy', US, '50', '120.00', '2026-08-27', 'USD'), one('buy', CN, '500', '12.40', '2026-08-31'),
        one('sell', CN, '300', '11.10', '2026-10-30'), one('sell', CN, '300', '11.30', '2026-10-30')])
    for day, shares in (('2025-06-02', 300), ('2026-09-10', 300), ('2026-09-14', 600), ('2026-12-25', 600)):
        write_snapshot(Path(directory), day, {RESEARCH: group({
            'ticker': HK, 'name': NAMES[HK], 'currency': 'HKD', 'quantity': shares, 'cost_price': 40.0, 'current_price': 41.2,
            'fx_rate': 0.9, 'market_value_cny': round(shares * 41.2 * 0.9, 2)})})
