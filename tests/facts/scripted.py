"""A source that answers from a script, and a clock that only waiting moves: for the tests of what reads announcements. No network."""
import json
from contextlib import contextmanager
from datetime import date, timedelta
from urllib.parse import urlsplit

import httpx

from core.facts import web
from core.market import http, polite

NOTICES = 'np-anotice-stock.eastmoney.com'
TABLES = 'datacenter-web.eastmoney.com'
TEXTS = 'np-cnotice-stock.eastmoney.com'


class Waits:
    """Stands for the event that stops a run: waiting takes no time and is written down."""

    def __init__(self):
        self.now, self.waits, self.stopped = 1000.0, [], False

    def wait(self, seconds):
        self.now += seconds
        self.waits.append(round(seconds, 3))
        return self.stopped

    def is_set(self):
        return self.stopped


class Source:
    """``answer(host, params)`` gives an object, an ``httpx.Response`` or an exception to raise. ``seen`` has every request."""

    def __init__(self, monkeypatch, answer):
        self.answer, self.seen, self.waits = answer, [], Waits()
        monkeypatch.setattr(web, '_now', lambda: self.waits.now)
        monkeypatch.setattr(web, '_hosts', {})
        monkeypatch.setattr(web, 'open_client', self._client)
        polite.forget()

    def _client(self, **options):
        assert options.pop('use_env_proxy') is False, 'the connection is direct'
        return http.open_client(**options, use_env_proxy=False, transport=httpx.MockTransport(self._handle))

    def _handle(self, request):
        host, params = urlsplit(str(request.url)).netloc, dict(request.url.params)
        self.seen.append((host, params, dict(request.headers), self.waits.now))
        self.waits.now += 0.3            # an answer takes a moment
        found = self.answer(host, params)
        if isinstance(found, Exception):
            raise found
        return found if isinstance(found, httpx.Response) else httpx.Response(200, content=json.dumps(found))

    def budget(self, texts=20, **options):
        return web.Budget(texts, stop=self.waits, **options)

    @contextmanager
    def run(self, texts=20, **options):
        with web.asking(self.budget(texts, **options)) as budget:
            yield budget

    def asked(self, host=None):
        return [params for at, params, _, _ in self.seen if host in (None, at)]


FULL_REPORTS = {'fy': '001001001001001', 'h1': '001001001002001', 'q1': '001001001003001', 'q3': '001001001004001'}


class World:
    """What the three hosts know: lists of announcements, texts, bookings and figures by code. ``down`` names hosts that do not answer;
    ``answer`` is for ``Source``."""

    def __init__(self):
        self.lists, self.texts, self.bookings, self.figures, self.down, self.number = {}, {}, {}, {}, {}, 0

    def announce(self, code, title, at, formal=None, types=(('001002009', '其它'),)):
        """One more announcement; its id. ``at`` is Beijing's time, ``formal`` the formal day (else the next one)."""
        self.number += 1
        source_id = f'AN2026{self.number:014d}'
        self.lists.setdefault(code, []).append({
            'art_code': source_id, 'title': title, 'codes': [{'stock_code': code}], 'eiTime': f'{at}:00:000',
            'notice_date': f'{formal or date.fromisoformat(at[:10]) + timedelta(days=1)} 00:00:00',
            'columns': [{'column_code': a, 'column_name': b} for a, b in types]})
        return source_id

    def report(self, code, report, at, title='示例:定期报告', formal=None):
        return self.announce(code, title, at, formal, [(FULL_REPORTS[report], '报告全文')])

    def meeting(self, code, at, day):
        """A notice of a board meeting with its text; ``day`` None: the text has no day."""
        source_id = self.announce(code, '董事会会议召开日期', at, at[:10], [('011001003002', '董事會會議召開日期')])
        self.texts[source_id] = f'本公司董事會謹定於{day.year}年{day.month}月{day.day}日舉行董事會會議' if day else '日期另行公佈'
        return source_id

    def answer(self, host, params):
        if host in self.down:
            return self.down[host]
        if host == NOTICES:
            rows = [row for row in self.lists.get(params['stock_list'], [])
                    if params['begin_time'] <= row['notice_date'][:10] <= params['end_time']]
            rows.sort(key=lambda row: row['notice_date'], reverse=True)
            page = int(params['page_index'])
            return {'data': {'list': rows[(page - 1) * 100:page * 100], 'total_hits': len(rows)}}
        if host == TEXTS:
            return {'data': {'art_code': params['art_code'], 'notice_content': self.texts[params['art_code']], 'page_size': 1}}
        table = {'RPT_PUBLIC_BS_APPOIN': self.bookings, 'RPT_LICO_FN_CPD': self.figures}[params['reportName']]
        code = params['filter'].split('"')[1]
        rows = [{'SECURITY_CODE': code, **row} for row in table.get(code, [])]
        return {'result': {'data': rows}, 'code': 0} if rows else {'result': None, 'code': 9201}
