"""Research readers are bounded by publication and acquisition and never modify their sources."""
import asyncio
from datetime import datetime
import json
import sqlite3

import httpx
import pytest

from core.market.instruments import parse
from core.portfolio_research import evidence, public_feeds

STAMP = '2025-06-05T10:00:00+08:00'
NOW = datetime.fromisoformat(STAMP)
SYMBOL = 'NASDAQ:EXAMPLE'


@pytest.fixture
def portfolio(monkeypatch, tmp_path):
    monkeypatch.setenv('PORTFOLIO_DIR', str(tmp_path))
    monkeypatch.delenv('TRACKER_NEWS_SIGNALS_DB', raising=False)
    monkeypatch.delenv('TRACKER_DEMO_MODE', raising=False)
    monkeypatch.delenv('TRACKER_QUOTE_SOURCE', raising=False)
    monkeypatch.setattr(evidence, '_financial', lambda *args: None)
    return tmp_path


def test_empty_portfolio_read_also_leaves_directory_empty(portfolio):
    assert not evidence.collect([SYMBOL], as_of=NOW)['items']
    assert not list(portfolio.iterdir())


def test_news_date_fence_duplicate_titles_and_untrusted_urls(portfolio, monkeypatch):
    news = portfolio / 'news.db'
    db = sqlite3.connect(news)
    db.execute('CREATE TABLE signals(id INTEGER PRIMARY KEY,source,source_name,content,url,published_at,created_at)')
    base = 'https://paper.example/news/'
    for index, (headline, url, day, hour) in enumerate([
            ('AI industry update for EXAMPLE', base, '05', '01'),
            ('AI industry update for EXAMPLE', base + '2', '05', '01'),
            ('Fed policy decision ahead', base + '3', '06', '01'),
            ('央行发布政策', base + '4', '05', '03'),
            ('行业新动态', 'http://localhost:7777/test', '05', '01'),
            ('行业报告', base + '?token=hidden', '05', '01'),
            ('能源数据', base, '01', '06')]):
        db.execute('INSERT INTO signals VALUES (?,?,?,?,?,?,?)',
                   (index, 'rss', 'Example', headline, url, f'2025-06-{day}T08:00:00+08:00', f'2025-06-05 {hour}:00:00'))
    db.commit()
    db.close()
    before = news.read_bytes()
    monkeypatch.setenv('TRACKER_NEWS_SIGNALS_DB', str(news))
    [item] = evidence.collect([SYMBOL], as_of=NOW)['items']
    assert item['tickers'] == [SYMBOL] and 'industry' in item['kinds'] and item['url'] == base + '2'
    assert news.read_bytes() == before and list(portfolio.iterdir()) == [news]


def test_no_cash_or_cost_crosses_the_quote_boundary(portfolio):
    folder = portfolio / 'snapshots'
    folder.mkdir()
    row = {'ticker': SYMBOL, 'currency': 'USD', 'quantity': 'secret-count', 'cost_price': 'secret-basis',
           'name': 'secret-alias', 'estimated_reason': 'secret-reason', 'current_price': '9.85', 'price_source': 'yahoo'}
    for day, hour in [('2025-06-04', '11'), ('2025-06-05', '14')]:
        path = folder / (day + '.json')
        row['current_price'] = '9.85' if hour == '11' else '10.25'
        path.write_text(json.dumps({'date': day, 'generated_at': f'{day}T{hour}:00:00+08:00',
                                    'groups': {'secret-account': {'positions': [row]}}}))
    [item] = evidence.collect([SYMBOL], as_of=NOW)['items']
    assert '9.85' in item['text'] and 'secret' not in json.dumps(item)
    assert item['published_at'].startswith('2025-06-04')


def test_statement_first_seen_after_cutoff_and_unverified_date():
    inst = parse(SYMBOL)
    row = dict(periods=[dict(end='2025-03-31', published='2025-05-01', values={'net_profit': '-10'}, yoy={})],
               source='Example', currency='USD', stale=False, fetched_at='2025-06-07T10:00:00+08:00')
    assert evidence._statement(inst, NOW, row) is None
    row['fetched_at'] = STAMP
    assert '-10' in evidence._statement(inst, NOW, row)['text']
    row['periods'][0]['published'] = '2025-06-05'
    assert evidence._statement(inst, NOW, row) is None
    row['periods'][0]['published'] = None
    item = evidence._statement(inst, NOW, row)
    assert '公开日未知' in item['title'] and item['published_at'] == STAMP


def test_government_lists_use_display_date_and_only_their_own_links():
    html = '<li><a href="./202501/t20250105_1234.html" title="通知">通知</a><span>2025/01/08</span></li>'
    [row] = public_feeds.parse_feed('ndrc', html)
    assert row['published_at'] == '2025-01-08' and row['url'].endswith('/202501/t20250105_1234.html')
    xml = ('<item><title>Release</title><pubDate>Tue, 1 Jul 2025 19:00:00 GMT</pubDate>'
           '<link>https://www.federalreserve.gov/example</link></item>')
    [row] = public_feeds.parse_feed('fed', xml)
    assert row['published_at'] == '2025-07-02T03:00:00+08:00'
    assert not public_feeds.parse_feed('fed', xml.replace('www.federalreserve.gov', 'elsewhere.example'))
    assert not public_feeds.parse_feed('fed', '<!DOCTYPE doc>' + xml)


def test_failed_source_keeps_last_good_copy_and_does_not_retry(portfolio, monkeypatch):
    cache = {'fed': {'attempted_at': STAMP, 'rows': [{'title': 'A past meeting'}], 'fetched_at': STAMP}}
    public_feeds._path().write_text(json.dumps(cache))
    calls = []

    async def fail(keys):
        calls.extend(keys)
        return {key: [] for key in keys}

    monkeypatch.setattr(public_feeds, '_fetch', fail)
    assert evidence.refresh([SYMBOL])
    evidence.refresh(['HKG:09999'])
    assert sorted(calls) == sorted(public_feeds.SOURCES)
    assert public_feeds.read()['fed']['rows'] == cache['fed']['rows']


def test_details_skip_banner_and_keep_nested_notice_text():
    statement = 'The Committee voted to maintain the target range for the federal funds rate.'
    page = f"<p>Official websites use .gov</p><p>{statement}</p><p>Contact us</p>"
    assert public_feeds._excerpt('fed', page) == statement
    html = '<div class=TRS_Editor><div>标题</div><div>一、具体举措</div></div><div class="attachment">附件</div>'
    assert public_feeds._excerpt('ndrc', html) == '一、具体举措'


def test_one_request_per_refused_host_no_redirect_or_private_argument(portfolio, monkeypatch):
    real = httpx.AsyncClient
    paths = []

    def reply(req):
        paths.append(str(req.url))
        return httpx.Response(302, headers={'location': 'https://elsewhere.example/request'})

    monkeypatch.setattr(public_feeds.httpx, 'AsyncClient', lambda **kwargs: real(transport=httpx.MockTransport(reply), **kwargs))
    assert len(evidence.refresh([SYMBOL])) == len(public_feeds.SOURCES)
    assert sorted(paths) == sorted(info[1] for info in public_feeds.SOURCES.values())


def test_official_headlines_survive_unavailable_details():
    feed = ('<item><title>Federal Reserve issues FOMC statement</title><pubDate>Tue, 1 Jul 2025 19:00:00 GMT</pubDate>'
            '<link>https://www.federalreserve.gov/newsevents/pressreleases/monetary20250701a.htm</link></item>')
    paths = []

    def reply(request):
        paths.append(request.url.path)
        return httpx.Response(200, text=feed) if request.url.path.endswith('.xml') else httpx.Response(403)

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as client:
            return await public_feeds._load(client, 'fed')

    [item] = asyncio.run(run())
    assert item['title'] == item['text'] == 'Federal Reserve issues FOMC statement'
    assert len(paths) == 2
