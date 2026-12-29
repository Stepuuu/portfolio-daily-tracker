"""One trade says the same wherever it stands: in the picture 买卖当时, in 按规则对账, in 回看, in the review of his trades and in the morning's page.

The large demo is asked through the real routes: three months of a rule, sales in time, too early, too late and not done, two reports of one
evening, a Hong Kong share, a US share whose days nobody has named, a fund. Everything is invented."""
import json
from collections import Counter, defaultdict
from datetime import date, datetime
from decimal import Decimal

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend import features
from core import notify
from core.ledger import read_confirmed
from core.market.runtime import set_market_runtime
from core.market.sources_fake import FILE_NAME
from core.my_rule import demo, look, store
from core.rule_check import service as check
from create_large_demo import STOCKS, create_large_demo

ACCOUNT = '长持账户'
DAYS = [date(2026, 12, 28), date(2026, 11, 17), date(2027, 2, 16), date(2027, 5, 9)]       # also after Spring Festival, and on a Sunday


@pytest.fixture(scope='module', params=DAYS, ids=str)
def folder(request, tmp_path_factory):
    directory = tmp_path_factory.mktemp('tour') / 'portfolio'
    create_large_demo(directory, today=request.param)
    script = json.loads((directory / FILE_NAME).read_text('utf8'))
    (directory / FILE_NAME).write_text(json.dumps({**script, 'now': f'{request.param}T12:00:00+08:00'}, ensure_ascii=False), encoding='utf8')
    return directory


@pytest.fixture
def ask(folder, monkeypatch):
    monkeypatch.setenv('PORTFOLIO_DIR', str(folder))
    monkeypatch.setenv('TRACKER_DEMO_MODE', '1')
    set_market_runtime(None)
    check.forget()
    app = FastAPI()
    for router, prefix, tags in features.routers():
        app.include_router(router, prefix=prefix, tags=tags)
    client = TestClient(app)

    def answer(path, **params):
        found = client.get(f'/api/{path}', params=params)
        assert found.status_code == 200, (path, params, found.text[:300])
        return found.json()
    yield answer
    check.forget()
    set_market_runtime(None)


def booked(folder):
    """``{(ticker, account, day, side): [(shares, price)]}`` of the ledger, without what was reversed."""
    events = read_confirmed(folder, timeout=10).history()
    gone, found = {event['target_id'] for event in events if event['kind'] == 'reverse'}, defaultdict(list)
    for event in events:
        if event['kind'] in ('buy', 'sell') and event['id'] not in gone:
            found[event['ticker'], event['account'], event['date'], event['kind']].append((Decimal(event['quantity']), Decimal(event['price'])))
    return found


def average(fills):
    return sum(shares * price for shares, price in fills) / sum(shares for shares, _ in fills)


def test_the_picture_has_every_booked_trade_once_with_the_ledger_s_figures(folder, ask):
    wanted, drawn = booked(folder), {}
    for ticker in STOCKS:
        for trade in ask('facts/timeline', ticker=ticker)['trades']:
            if not trade['estimated']:
                key = (ticker, trade['account'], trade['day'], trade['side'])
                assert key not in drawn
                drawn[key] = trade
    assert drawn.keys() == wanted.keys()
    for key, trade in drawn.items():
        assert (Decimal(trade['shares']), trade['fills']) == (sum(shares for shares, _ in wanted[key]), len(wanted[key])), key
        assert abs(Decimal(trade['price']) - average(wanted[key])) <= Decimal('0.005'), key


def test_the_review_and_the_picture_have_the_same_trades(ask):
    for ticker in STOCKS:
        shown = defaultdict(list)
        for trade in ask('trades/review', ticker=ticker)['trades']:
            shown[trade['account'], trade['date'], trade['side'], trade['estimated']].append((Decimal(trade['quantity']), Decimal(trade['price'])))
        drawn = {(trade['account'], trade['day'], trade['side'], trade['estimated']): trade for trade in ask('facts/timeline', ticker=ticker)['trades']}
        assert drawn.keys() == shown.keys(), ticker
        for key, trade in drawn.items():
            assert Decimal(trade['shares']) == sum(shares for shares, _ in shown[key]) and abs(Decimal(trade['price']) - average(shown[key])) <= Decimal('0.005'), key


def test_a_sale_beside_the_rule_is_the_sale_of_the_picture(ask):
    answer = ask('rule-check', rule='mine', range='all')
    pictures = {ticker: ask('facts/timeline', ticker=ticker) for ticker in demo.TOUR_UNDER}
    sold = Counter()
    for row in answer['rows']:
        if row['actual'] is not None and row['actual'].get('event_id'):
            trade = next(trade for trade in pictures[row['ticker']]['trades'] if (trade['account'], trade['day'], trade['side']) == (row['account'], row['actual']['day'], 'sell'))
            assert Decimal(trade['price']) == Decimal(row['actual']['price']), row['id']
            sold[row['ticker'], trade['id'], trade['shares']] += int(row['shares']['actual'])
        if row['buy']['day'] is not None:
            assert any((trade['day'], trade['side']) == (row['buy']['day'], 'buy') for trade in pictures[row['ticker']]['trades']), row['id']
    assert len(sold) >= 5 and all(count == int(shares) for (_, _, shares), count in sold.items())


def test_looking_back_adds_up_to_the_page_and_leads_to_its_rows(ask):
    answer, back = ask('rule-check', rule='mine', range='all'), ask('my-rule/reflection', range='all')
    rows, parts, why = {row['id']: row for row in answer['rows']}, answer['total']['parts'], ask('my-rule/why')
    followed, departed = back['followed'], back['departed']
    assert (followed['count'], departed['count']) == (parts['on_time']['count'], sum(parts[name]['count'] for name in ('missed', 'late', 'early', 'bought')))
    assert departed['cny'] == answer['total']['departed_cny']
    assert sum(Decimal(departed[name]['cny']) for name in ('more', 'less', 'open')) == Decimal(departed['cny'])
    # Every sort of case, over three months, and far too few to judge: that is what it says.
    assert Counter(case['what'] for case in back['cases']) == {'missed': 4, 'late': 2, 'early': 2, 'on_time': 2}
    assert [said['code'] for said in back['say']] == ['few'] and (date.fromisoformat(back['to']) - date.fromisoformat(back['since'])).days >= 85
    for case in back['cases']:
        for name in case['rows']:
            row = rows[name]
            assert (row['ticker'], row['account'], row['status']) == (case['ticker'], case['account'], case['what'])
            assert case['day'] == (row['actual']['day'] if case['what'] in ('early', 'on_time') else row['rule']['decided'])
            given = why[name]['answers']
            assert case['answer'] == (given[-1] if given else None) and why[name]['told'] is not None, 'an evening spoke of every one of them'
    kinds = {'late': 'ask', 'missed': 'ask', 'early': 'sale', 'bought': 'buy'}
    shown = Counter((kinds[c['what']], c['answer']['code']) for c in back['cases'] if not c['followed'] and c['answer'])
    assert {(r['kind'], r['code']): r['count'] for r in back['reasons']} == shown


def test_the_morning_names_the_stocks_and_days_of_the_open_rows(folder, ask):
    state, answer, back = ask('my-rule'), ask('rule-check', rule='mine', range='all'), ask('my-rule/reflection', range='all')
    held = defaultdict(int)
    for row in answer['rows']:
        if row['status'] in ('missed', 'due') and row['again'] is None:
            held[row['ticker'], row['account'], row['rule']['decided'], row['rule']['day'], row['rule']['price'], row['sessions']] += int(row['shares']['actual'])
    asked = {(one['ticker'], one['account'], one['decided'], one['day'], one['price'], one['sessions']): int(one['shares']) for one in state['requests'] + state['quiet']}
    assert asked == held and {one['ticker'] for one in state['quiet']} == {demo.TOUR_LEFT}
    assert {(case['ticker'], case['day']) for case in back['cases'] if case['what'] == 'missed'} == {(ticker, decided) for ticker, _, decided, *_ in held}
    assert set(state['asks']) == {STOCKS[ticker].name for ticker in demo.TOUR_KEPT}
    # What the last evening is said to have written down is what it would have; on a trading day there is one more close by now.
    kept, moving = store.told(), {'price', 'now', 'sessions', 'texts'}
    for one in state['requests']:
        said, now = kept[one['id']].last_said, look._to_keep(one)
        assert {name: value for name, value in said.items() if name not in moving} == {name: value for name, value in now.items() if name not in moving}
        assert now['sessions'] - said['sessions'] == (now['now']['day'] != said['now']['day']) and said['texts']['because']
    assert {name: row.ended for name, row in kept.items() if row.ended} == {row.subject: 'sold' for row in kept.values() if row.ticker == demo.TOUR_SOLD}
    told = next(item for item in notify.list_notifications(limit=200) if item['kind'] == 'facts')
    assert all(name in told['body'] for name in state['asks'])


def test_the_brief_and_the_picture_have_the_same_announcements(ask):
    page = ask('briefs', date=ask('briefs')['latest_date'])
    [section] = [part for part in page['items']['premarket']['brief']['sections'] if part['id'] == 'company_events']
    printed = [item for fact in section['facts'] for item in fact.get('items', ()) if 'title' in item]
    assert len(printed) >= 6
    for item in printed:
        ticker = item['ref']['ticker']
        listed = [event for level in (1, 2, 0) for event in ask('facts/events', ticker=ticker, level=level)['items']]
        [event] = [event for event in listed if (event['title'], event['published'][:16].replace('T', ' ')) == (item['title']['untrusted_text'], item['published'])]
        assert event['label'] + (f"（{event['form']}）" if event['form'] else '') == item['label'], item
    status = {stock['ticker']: stock for stock in ask('facts/status')['stocks']}
    booked_day = date.fromisoformat(status['HKG:HX0901']['next']['day'])
    soon = next(fact for fact in section['facts'] if fact['metric'] == 'results_soon_count' and fact['value'])
    assert f'{booked_day.month} 月 {booked_day.day} 日' in soon['items'][0]['text'] and booked_day.weekday() < 5


def test_the_tour_has_a_share_of_every_sort(ask):
    pictures = {ticker: ask('facts/timeline', ticker=ticker) for ticker in STOCKS}
    evenings = Counter(figure['published'][:10] for figure in pictures['SHA:LX6102']['lanes']['company']['figures'])
    assert max(evenings.values()) == 2, 'two reports of one evening'
    assert pictures['SHA:LX5101']['kind'] == 'fund' and pictures['HKG:HX0901']['lanes']['company']['cover']['reason'] == 'not_connected'
    asked = pictures['NASDAQ:SAMPLHAL']
    newest = asked['trades'][-1]
    assert asked['us_days'] == {newest['account']: None} and len(newest['events']['same_day']) == 2, 'whose days they are makes a difference here'
    evening = datetime.fromisoformat(next(event['published'] for event in asked['lanes']['events']['items'] if event['id'] == newest['events']['same_day'][0]))
    assert evening.date() == date.fromisoformat(newest['first_day']) and evening.hour == 16
