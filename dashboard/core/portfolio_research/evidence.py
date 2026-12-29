"""Dated public evidence for a selection of listings. Collection only reads local stores.

A source's availability time and publication time must both be at or before the
cutoff. A date without a clock is conservative: the day must have ended.
The optional news store is opened read-only. It is never attached to the desk.
"""
from __future__ import annotations

from contextlib import closing
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, InvalidOperation
import json
import os
from pathlib import Path
import re
import sqlite3
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from core import desk_store
from core.facts import store
from core.facts.brief import label_of, url_of
from core.facts.model import SOURCE_NOTICES
from core.ledger import portfolio_directory
from core.market.instruments import InstrumentError, parse
from core.market.search import get_symbol_index
from core.portfolio_research import public_feeds
from core.portfolio_research.public_feeds import BEIJING, plain
from core.routines import briefs

# Hints for selecting articles, never evidence of a particular company's exposure.
MACRO = re.compile(r'利率|降息|加息|国债|汇率|降准|消费信心|央行|货币政策|失业率|非农|通胀|价格指数|工业增加值|社零|进出口|'
                   r'\b(?:GDP|CPI|PPI|PMI|PCE|Fed|FOMC|yields?|inflation|central banks?|payrolls|rate cuts?|interest rates?)\b', re.I)
POLICY = re.compile(r'监管|证监会|发改委|国务院|工信部|商务部|财政部|关税|出口管制|征求意见|政策|条例|制裁|'
                    r'\b(?:tariffs?|regulat(?:or|ion)s?|sanctions?|export controls?|legislation|antitrust|subsidies)\b', re.I)
INDUSTRY = re.compile(r'产业|行业|产能|供应链|需求|算力|芯片|服务器|半导体|云计算|电商|医药|创新药|汽车|消费电子|'
                     r'人工智能|数据中心|互联网|新能源|光模块|机器人|能源|制造业|'
                     r'\b(?:AI|semiconductors?|chips?|supply chain|industry|pharma|EVs?|datacenters?|data cent(?:er|re)s?)\b', re.I)
BAD = re.compile(r'https?://\S+|\b(?:sk|ghp|oc|ou)[_-]\w{8,}|\b(?:Bearer|token|api[_-]?key)\s*[:= ]\s*\S+', re.I)
READ_ERRORS = (OSError, ValueError, TypeError, IndexError, KeyError, sqlite3.Error, desk_store.DeskStoreError)
INDEXES = ('IDX:000300', 'IDX:HSI', 'IDX:IXIC', 'IDX:SPX')
SOURCE_NAMES = {'yahoo': 'Yahoo Finance', 'tencent': '腾讯财经', 'eastmoney': '东方财富', 'snapshot': '历史行情快照'}


def _time(value, zone=BEIJING):
    if not isinstance(value, str):
        return None
    try:
        if len(value) == 10:
            return datetime.combine(date.fromisoformat(value), time.max, zone)
        moment = datetime.fromisoformat(value.replace('Z', '+00:00'))
        return moment if moment.tzinfo else moment.replace(tzinfo=zone)
    except (ValueError, OverflowError):
        return None


def _url(value):
    if not isinstance(value, str) or len(value) > 1500 or re.search(r'[\s\\<>]', value):
        return None
    try:
        parsed = urlsplit(value)
        host = (parsed.hostname or '').rstrip('.').lower()
        if parsed.scheme not in ('https', 'http') or not host or parsed.username is not None or parsed.port not in (None, 80, 443):
            return None
        if not re.fullmatch(r'[a-z0-9.-]+\.[a-z]{2,}', host) or host.endswith(('.internal', '.local', '.localhost')):
            return None
        if BAD.search(parsed.path) or re.search(r'(?i)(token|signature|password|api[_-]?key|auth|secret)=', parsed.query):
            return None
        return value
    except ValueError:
        return None


def _number(value):
    try:
        n = Decimal(str(value))
        return str(n) if n.is_finite() else None
    except (InvalidOperation, ValueError):
        return None


def _entry(now, kinds, tickers, title, text, source, url, stamp, lifetime, *, seen=None, zone=BEIJING, stale=False):
    published = _time(stamp, zone)
    observed = _time(seen) if seen else None
    if not published or published > now or (seen and (not observed or observed > now)):
        return None
    title, text = (plain(BAD.sub('', str(value)), size) for value, size in ((title, 180), (text, 480)))
    if not title or not text:
        return None
    return dict(category=kinds[0], kinds=kinds, tickers=tickers, title=title, text=text, source=plain(BAD.sub('', source), 90),
                url=_url(url), published_at=stamp, stale=bool(stale or now - published > timedelta(days=lifetime)))


def _zone(inst):
    return ZoneInfo('America/New_York') if inst.market == 'US' else BEIJING


def _filings(inst, now):
    notices = store.notices(inst.quote_key, since=(now.date() - timedelta(days=180)).isoformat())
    result = []
    for notice in reversed(notices):
        if notice.source != SOURCE_NOTICES or not notice.seen_at or notice.level not in (1, 2):
            continue
        row = _entry(now, ['company'], [inst.ticker], f'{inst.ticker} · {label_of(notice, inst.market)}', notice.title,
                     '东方财富公告', url_of(notice), notice.published_at or notice.published_on, 90,
                     seen=notice.seen_at, zone=_zone(inst))
        if row:
            result.append(row)
        if len(result) == 2:
            break
    return result


def _stored_figures(inst, now):
    """When tables are unavailable use the separately archived, verified figures only."""
    if inst.market != 'CN':
        return None
    from core.facts import state
    eligible = {}
    for value in store.figures(inst.quote_key):
        publication = value.published_at or value.published_on
        if (value.metric not in ('revenue', 'profit') or value.period_end > now.date().isoformat()
                or not value.seen_at or not _time(value.seen_at) or _time(value.seen_at) > now
                or not _time(publication) or _time(publication) > now):
            continue
        eligible.setdefault(value.period_end, {}).setdefault(value.metric, []).append(value)
    if not eligible:
        return None
    end = max(eligible)
    values, stamps = [], []
    for metric, rows in eligible[end].items():
        checked = state.evidence(rows, now.date())
        if checked.grade == 'later':
            continue
        row = checked.row
        amount = _number(row.value)
        growth = _number(row.growth)
        if amount or growth:
            label = '营业收入' if metric == 'revenue' else '归母净利润'
            values.append(label + (f' {amount} {row.unit}' if amount else '') + (f'（同比 {growth}%）' if growth else ''))
            stamps.append(row.published_at or row.published_on)
    if values:
        return _entry(now, ['financial', 'company'], [inst.ticker], f'{inst.ticker} · {end} 财报摘要',
                      '年初至期末，' + '，'.join(values), '东方财富业绩报表', None, max(stamps, key=_time), 240)
    return None


def _financial(inst, now):
    from core import financials
    return _statement(inst, now, financials.read(inst.ticker))


def _statement(inst, now, statement):
    if not statement.get('fetched_at'):
        return None
    for period in statement.get('periods', []):
        if not period.get('end') or period['end'] > now.date().isoformat():
            continue
        numbers = []
        for key, label in (('revenue', '营收'), ('net_profit', '归母净利润'), ('operating_cash', '经营现金流'),
                           ('free_cash', '自由现金流'), ('cash', '期末现金'), ('liabilities', '期末负债')):
            value = _number(period['values'].get(key))
            change = _number((period.get('yoy') or {}).get(key))
            if value:
                numbers.append(f'{label} {value}' + (f'（同比 {change}%）' if change else ''))
        if numbers:
            published = period.get('published')
            title = f"{inst.ticker} · {period['end']} 财报"
            if not published:
                title += '（公开日未知，时间为抓取时点）'
            end = date.fromisoformat(period['end'])
            stale = statement.get('stale') or (now.date() - end).days > 300
            row = _entry(now, ['financial', 'company'], [inst.ticker], title,
                         f"{statement['currency']}，年初至期末。" + '，'.join(numbers), statement['source'],
                         period.get('url') or statement.get('url'), published or statement['fetched_at'], 240,
                         seen=statement['fetched_at'], stale=stale, zone=_zone(inst))
            if row:
                return row
    return None


def _prices(instruments, now):
    folder = portfolio_directory() / 'snapshots'
    for offset in range(8):
        day = (now.date() - timedelta(days=offset)).isoformat()
        path = folder / (day + '.json')
        if not path.is_file() or path.is_symlink() or path.stat().st_size > 10_000_000:
            continue
        snapshot = json.loads(path.read_text(encoding='utf8'))
        made = _time(snapshot.get('generated_at'))
        if not made or made > now or snapshot.get('date') != day:
            continue
        stamp = snapshot.get('valuation_at') or snapshot['generated_at']
        found = {}
        for account in snapshot['groups'].values():
            for pos in account.get('positions', []):
                try:
                    key = parse(pos.get('ticker', '')).quote_key
                except InstrumentError:
                    continue
                inst = instruments.get(key)
                value = _number(pos.get('current_price'))
                if not inst or inst.currency != pos.get('currency') or not value or Decimal(value) <= 0:
                    continue
                # Never return an account, position name, quantity, weight, cost, or trade history.
                source = SOURCE_NAMES.get(pos.get('price_source'), '行情快照')
                note = '（含估算）' if pos.get('estimated_reason') else ''
                found[key] = _entry(now, ['market'], [inst.ticker], f'{inst.ticker} · {day} 估值快照',
                                    f'快照价格 {value} {inst.currency}{note}，时间为估值时点。', source, None, stamp, 4)
        return list(found.values())
    return []


def _indices(now):
    for offset in range(7):
        brief = briefs.load('premarket', (now.date() - timedelta(days=offset)).isoformat())
        if not brief or not _time(brief.get('generated_at')) or _time(brief['generated_at']) > now:
            continue
        found = []
        for section in brief.get('sections', []):
            if section.get('id') != 'overnight':
                continue
            for fact in section.get('facts', []):
                key = (fact.get('ref') or {}).get('ticker')
                pct = _number(fact.get('value'))
                if key not in INDEXES or fact.get('metric') != 'index_change_pct' or not pct:
                    continue
                found.append(_entry(now, ['market', 'macro'], [], f'{key} · 指数涨跌幅', f"{fact['label']} {pct}%",
                                    SOURCE_NAMES.get(fact.get('source'), '盘前指数快照'), None, fact.get('as_of'), 4))
        if found:
            return found
    return []


def _official(now, warnings):
    out = []
    for key, info in public_feeds.read().items():
        seen = _time(info.get('fetched_at'))
        source, url, types = public_feeds.SOURCES[key]
        attempted = _time(info.get('attempted_at'))
        if info.get('failed') and attempted and attempted <= now:
            warnings.append(f'{source}暂未取得新资料。')
        if not seen or seen > now:
            continue
        items = []
        for data in info.get('rows', []):
            if (not isinstance(data, dict) or not _url(data.get('url'))
                    or urlsplit(data['url']).netloc != urlsplit(url).netloc
                    or not all(isinstance(data.get(field), str) for field in ('title', 'text', 'published_at'))):
                continue
            kinds = list(types)
            if INDUSTRY.search(data['title']):
                kinds.append('industry')
            item = _entry(now, kinds, [], data['title'], data['text'], source, data['url'], data['published_at'], 90,
                          stale=now - seen > timedelta(days=2))
            if item:
                items.append(item)
        out.extend(items[:5])
    return out


def _news(instruments, now):
    path = os.environ.get('TRACKER_NEWS_SIGNALS_DB')
    if not path or os.getenv('TRACKER_DEMO_MODE') == '1' or os.getenv('TRACKER_QUOTE_SOURCE') == 'fake':
        return []
    dbfile = Path(path).expanduser()
    if not dbfile.is_absolute() or not dbfile.is_file() or dbfile.is_symlink():
        raise ValueError('No news store')
    lookup = get_symbol_index().names([inst.code for inst in instruments.values() if inst.market == 'CN'])
    aliases = []
    for inst in instruments.values():
        if inst.market == 'US':
            code = r'(?<!\w)\$?' + re.escape(inst.code) + r'(?!\w)' if len(inst.code) > 2 else r'\$' + re.escape(inst.code) + r'\b'
        elif inst.market == 'HK':
            code = r'(?<!\d)0*' + inst.code.lstrip('0') + r'\.HK\b'
        else:
            code = r'(?<!\d)' + inst.code + r'(?!\d)'
            if lookup.get(inst.code):
                code += '|' + re.escape(lookup[inst.code])
        aliases.append((re.compile(code), inst.ticker))
    counts = dict(company=0, macro=0, policy=0, industry=0)
    unique, out = set(), []
    with closing(sqlite3.connect(dbfile.as_uri() + '?mode=ro', uri=True, timeout=.4)) as db:
        db.execute('PRAGMA query_only=ON')
        db.execute('PRAGMA trusted_schema=OFF')
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='signals'").fetchone():
            raise ValueError('No signals table')
        rows = db.execute("""SELECT source, source_name, substr(content,1,600), url, published_at, created_at
            FROM signals WHERE source IN ('rss', 'cls', 'twitter', 'xueqiu', 'weibo') AND created_at<=?
            ORDER BY id DESC LIMIT 3500""", (now.astimezone(timezone.utc).strftime('%Y-%m-%d %H:%M:%S'),))
        for channel, source, body, url, published, created in rows:
            when = _time(published)
            seen = _time(created, timezone.utc)
            if not when or not seen or seen > now or when > now or now - when > timedelta(days=7) or not _url(url):
                continue
            title = plain(BAD.sub('', body or ''), 175)
            if not title or title in unique:
                continue
            linked = [ticker for pattern, ticker in aliases if pattern.search(title)]
            tags = [tag for tag, check in (('company', linked), ('industry', INDUSTRY.search(title)),
                                           ('macro', MACRO.search(title)), ('policy', POLICY.search(title))) if check]
            if not tags or all(counts[tag] >= 5 for tag in tags):
                continue
            unique.add(title)
            for tag in tags:
                counts[tag] += 1
            out.append(_entry(now, tags, linked, title, body, '媒体报道 · ' + (source or channel), url, published, 7))
            if min(counts.values()) >= 5:
                break
    return out


def refresh(tickers: list[str]) -> list[str]:
    """Optional network step for the job, independent of which symbols were selected."""
    return public_feeds.refresh()


def collect(tickers: list[str], *, as_of: datetime | None = None) -> dict:
    """Return the run's local snapshot with stable citation ids, without any requests."""
    now = as_of or datetime.now(BEIJING)
    if now.tzinfo is None:
        raise ValueError('A timezone is required for evidence collection')
    now = min(now.astimezone(BEIJING), datetime.now(BEIJING))
    instruments = {}
    for ticker in tickers:
        inst = parse(ticker)
        if inst.kind == 'equity':
            instruments.setdefault(inst.quote_key, inst)

    items, warnings = [], []
    with desk_store.read_deadline(3):
        for inst in instruments.values():
            try:
                items.extend(_filings(inst, now))
            except READ_ERRORS:
                warnings.append('公司公告暂时无法读取。')
            try:
                financial = _financial(inst, now)
                if financial is None or financial['stale']:
                    financial = _stored_figures(inst, now) or financial
                items.append(financial)
            except READ_ERRORS:
                warnings.append('财务报表暂时无法读取。')
        for reader, warning in (
            (lambda: _prices(instruments, now), '行情快照暂时无法读取。'),
            (lambda: _indices(now), '盘前指数暂时无法读取。'),
            (lambda: _official(now, warnings), '公开发布列表暂时无法读取。'),
            (lambda: _news(instruments, now), '本地新闻库暂时无法读取。'),
        ):
            try:
                items.extend(reader())
            except READ_ERRORS:
                warnings.append(warning)
    selected = [item for item in items if item]
    return {'items': [dict(row, id=f'E{n}') for n, row in enumerate(selected, 1)],
            'warnings': list(dict.fromkeys(warnings)), 'as_of': now.isoformat()}
