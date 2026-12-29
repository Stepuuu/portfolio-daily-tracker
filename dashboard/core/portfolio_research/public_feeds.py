"""Short, dated extracts from fixed public lists. One statement per policy source may be read from the same site.

There are no listing identifiers, search terms or portfolio fields in the requests.
The cache keeps the last good results on failure, and distinguishes them from a fresh read.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import unescape
import json
import os
from pathlib import Path
import re
import tempfile
from threading import Lock
from urllib.parse import urljoin, urlsplit
from xml.etree import ElementTree

import httpx

from core.ledger import portfolio_directory

BEIJING = timezone(timedelta(hours=8))
SOURCES = {
    'nbs': ('国家统计局', 'https://www.stats.gov.cn/sj/zxfb/rss.xml', ['macro']),
    'ndrc': ('国家发展改革委', 'https://www.ndrc.gov.cn/xxgk/zcfb/tz/', ['policy']),
    'fed': ('Federal Reserve', 'https://www.federalreserve.gov/feeds/press_monetary.xml', ['policy', 'macro']),
}
MAX_BYTES = 1_000_000
_LOCK = Lock()


def plain(value: str, length: int) -> str:
    text = re.sub(r'<[^>]{1,500}>', ' ', unescape(value or ''))
    return ' '.join(text.split())[:length].strip()


def _rss(body: str, key: str):
    # The NBS feed embeds articles and can be several MB long. Read only complete items in the bounded prefix.
    if re.search(r'<!\s*(?:DOCTYPE|ENTITY)', body, re.I):
        return
    for part in re.findall(r'<item\b[^>]*>.*?</item>', body, flags=re.S)[:30]:
        try:
            item = ElementTree.fromstring(part)
            raw = (item.findtext('pubDate') or '').strip()
            if key == 'nbs':
                stamp = datetime.strptime(raw, '%Y-%m-%d %H:%M:%S').replace(tzinfo=BEIJING)
            else:
                stamp = parsedate_to_datetime(raw)
                if not stamp or stamp.tzinfo is None:
                    continue
            yield (item.findtext('title'), item.findtext('description'), item.findtext('link'),
                   stamp.astimezone(BEIJING).isoformat(timespec='seconds'))
        except (ElementTree.ParseError, TypeError, ValueError, OverflowError):
            continue


def _notices(body: str):
    # The displayed release day, not the file name (which can be the previous day).
    entries = re.split(r'<li>\s*<a\s+href="(\./\d{6}/t\d{8}_\d+\.html)"', body)
    for url, entry in zip(entries[1::2], entries[2::2]):
        title = re.search(r'title="([^"]+)"', entry)
        day = re.search(r'<span>\s*(\d{4}/\d{2}/\d{2})\s*</span>', entry)
        if title and day:
            yield title[1], '', url, day[1].replace('/', '-')


def parse_feed(key: str, body: str) -> list[dict]:
    name, base, kinds = SOURCES[key]
    rows = []
    for title, description, link, stamp in (_notices(body) if key == 'ndrc' else _rss(body, key)):
        title, text = plain(title, 180), plain(description, 400)
        if not title or not link:
            continue
        url = urljoin(base, link.strip())
        parsed = urlsplit(url)
        if parsed.scheme != 'https' or parsed.netloc != urlsplit(base).netloc or parsed.query:
            continue
        rows.append(dict(title=title, text=text or title, source=name, url=url, published_at=stamp, kinds=kinds, tickers=[]))
    return rows


async def _download(client: httpx.AsyncClient, url: str) -> str:
    body = bytearray()
    async with client.stream('GET', url) as response:
        if response.status_code != 200:
            return ""
        async for part in response.aiter_bytes(chunk_size=32768):
            body.extend(part)
            if len(body) >= MAX_BYTES:
                break
    return body.decode('utf-8', 'ignore')


# Never follow a link supplied by a news source or a redirect, including redirects on the same host.
DETAIL = {
    'fed': re.compile(r'https://www\.federalreserve\.gov/newsevents/pressreleases/monetary[0-9]{8}[a-z]\.htm'),
    'ndrc': re.compile(r'https://www\.ndrc\.gov\.cn/xxgk/zcfb/tz/[0-9]{6}/t[0-9]{8}_[0-9]+\.html'),
}


def _excerpt(key, page):
    if key == 'fed':
        # Ignore the US-government banner, navigation and contacts. Leading paragraphs
        # differ between meetings, but the policy decision names the target range.
        paragraphs = [plain(t, 430) for t in re.findall(r'<p>(.*?)</p>', page, re.S)]
        return next((t for t in paragraphs if 'target range for the federal funds rate' in t.lower()), '')
    editor = re.search(r'<div\s+class=["\']?TRS_Editor["\']?[^>]*>', page)
    if not editor:
        return ''
    article = page[editor.end():].split('<div class="attachment"', 1)[0].split('<script', 1)[0]
    body = plain(article, 3000)
    # The title and addressees can be longer than a whole excerpt.
    start = re.search(r'一、|[：:]\s*为', body)
    return (body[start.start():] if start else body).lstrip('：: ')[:400]


async def _load(client: httpx.AsyncClient, key: str) -> list[dict]:
    rows = parse_feed(key, await _download(client, SOURCES[key][1]))
    if key in DETAIL:
        for row in rows:
            if not DETAIL[key].fullmatch(row['url']):
                continue
            if key == 'fed' and 'FOMC statement' not in row['title']:
                continue
            try:
                page = await asyncio.wait_for(_download(client, row['url']), timeout=3)
                row['text'] = _excerpt(key, page) or row['text']
            except (asyncio.TimeoutError, httpx.HTTPError):
                pass  # A dated headline with its original link remains useful.
            break
    return rows


async def _fetch(keys: list[str]) -> dict:
    async with httpx.AsyncClient(trust_env=False, follow_redirects=False, timeout=5,
                                 headers={'User-Agent': 'reports-reader/1.0', 'Accept-Encoding': 'identity'}) as client:
        tasks = [asyncio.wait_for(_load(client, key), timeout=9) for key in keys]
        results = await asyncio.gather(*tasks, return_exceptions=True)
    return {key: rows if isinstance(rows, list) else [] for key, rows in zip(keys, results)}


def _path() -> Path:
    return portfolio_directory() / 'research-public-feeds.json'


def read() -> dict:
    try:
        path = _path()
        if path.is_symlink() or path.stat().st_size > MAX_BYTES:
            return {}
        cache = json.loads(path.read_text(encoding='utf-8'))
        return {key: info for key, info in cache.items() if key in SOURCES and isinstance(info, dict)} if isinstance(cache, dict) else {}
    except (OSError, ValueError):
        return {}


def refresh() -> list[str]:
    """The background worker calls once per research job. A refused source rests for six hours too."""
    if os.getenv('TRACKER_DEMO_MODE') == '1' or os.getenv('TRACKER_QUOTE_SOURCE') == 'fake':
        return []
    with _LOCK:
        cache = read()
        now = datetime.now(BEIJING)
        due = []
        for key in SOURCES:
            try:
                elapsed = now - datetime.fromisoformat(cache[key]['attempted_at'])
                if timedelta(0) <= elapsed < timedelta(hours=6):
                    continue
            except (ValueError, KeyError, TypeError):
                pass
            due.append(key)
        if not due:
            return []
        results = asyncio.run(_fetch(due))
        stamp = datetime.now(BEIJING).isoformat(timespec='seconds')
        for key, rows in results.items():
            info = cache.setdefault(key, {})
            info.update(attempted_at=stamp, failed=not rows)
            if rows:
                info.update(fetched_at=stamp, rows=rows)
        path = _path()
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as out:
            try:
                json.dump(cache, out, ensure_ascii=False)
                out.flush()
                os.replace(out.name, path)
            finally:
                Path(out.name).unlink(missing_ok=True)
        return [f'{SOURCES[k][0]}暂未取得新资料。' for k in due if not results[k]]
