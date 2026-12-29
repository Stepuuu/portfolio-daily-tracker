"""Latest available company financials. The valuation at a past trade uses core.facts separately.

Reading never touches the network or creates a file. A successful refresh replaces
one normalized cache atomically. Values stay in the issuer's reporting currency.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import threading
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, localcontext
from pathlib import Path
from zoneinfo import ZoneInfo

from backtesting.storage import demo_mode
from core.facts import statements, store, web
from core.facts.brief import url_of
from core.facts.kind import kind_of
from core.facts.model import FUND, PROFIT, REVENUE
from core.facts.reports import REPORT_OF_MONTH
from core.importers.codes import a_share
from core.ledger import portfolio_directory
from core.market import names
from core.market.instruments import CN, Instrument, InstrumentError, parse
from core.texts import msg

MAX_AGE = timedelta(days=1)
METRICS = ('revenue', 'operating_revenue', 'operating_cost', 'gross_profit', 'operating_profit', 'net_profit',
           'assets', 'liabilities', 'equity', 'cash', 'receivables', 'inventory',
           'operating_cash', 'investing_cash', 'financing_cash', 'capex', 'free_cash')
CORE = {'revenue', 'net_profit', 'assets', 'liabilities', 'equity', 'operating_cash', 'investing_cash', 'financing_cash'}
_REFRESH = threading.Lock()


def _instrument(ticker: str) -> Instrument:
    stock = parse(ticker)
    if (stock.kind != 'equity' or stock.symbol_problem or not stock.code[0].isalnum()
            or '..' in stock.code or (stock.yahoo_symbol is None and not demo_mode())):
        raise InstrumentError('not a listing')
    if stock.market == CN and a_share(stock.code).ticker not in (None, stock.ticker):
        raise InstrumentError('wrong exchange')
    return stock


def _cache(stock: Instrument) -> Path:
    return portfolio_directory() / 'financials' / (stock.quote_key.replace(':', '_') + '.json')


def _cached(stock: Instrument):
    path = _cache(stock)
    try:
        if path.is_symlink() or path.stat().st_size > 256_000:
            return None, []
        data = json.loads(path.read_text(encoding='utf-8'))
        when = datetime.fromisoformat(data['fetched_at'])
        if data['key'] != stock.quote_key or when.tzinfo is None or when > datetime.now(timezone.utc):
            return None, []
        rows = data['periods']
        today = datetime.now(ZoneInfo('Asia/Shanghai')).date().isoformat()
        if not isinstance(rows, list) or not rows or len(rows) > 20:
            return None, []
        for row in rows:
            if (not statements.day(row['end']) or statements.day(row['end']) != row['end'] or row['end'] > today
                    or row['period'] not in statements.TYPES.values()
                    or type(row['fiscal_year']) is not int or not re.fullmatch('[A-Z]{3}', row['currency'])
                    or row['published'] is not None and (not statements.day(row['published']) or not row['end'] <= row['published'] <= today)
                    or not isinstance(row['values'], dict) or not row['values']
                    or any(statements.amount(v) is None for v in row['values'].values())):
                return None, []
        if [r['end'] for r in rows] != sorted({r['end'] for r in rows}, reverse=True):
            return None, []
        return when, rows
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return None, []


def _save(stock: Instrument, rows: list[dict]) -> None:
    path = _cache(stock)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    data = dict(key=stock.quote_key, periods=rows, fetched_at=datetime.now(timezone.utc).isoformat(timespec='seconds'))
    with tempfile.NamedTemporaryFile('w', dir=path.parent, delete=False, encoding='utf-8') as tmp:
        try:
            json.dump(data, tmp, allow_nan=False)
            tmp.close()
            os.replace(tmp.name, path)
        finally:
            Path(tmp.name).unlink(missing_ok=True)


def _archive(stock, notices):
    """When a new release reaches the existing revenue/profit feed before a full refresh, show its actual scope."""
    rows, links = {}, {}
    if stock.market == CN:
        for figure in store.figures(stock.quote_key):
            label = REPORT_OF_MONTH.get(figure.period_end[5:7])
            if not label or figure.metric not in (REVENUE, PROFIT) or figure.unit != 'CNY':
                continue
            notice = notices.get(figure.source_id)
            if notice:
                links[figure.period_end] = (notice.published_on, url_of(notice))
            if statements.amount(figure.value) is not None:
                row = rows.setdefault(figure.period_end, dict(
                    end=figure.period_end, period=label, fiscal_year=int(figure.period_end[:4]),
                    published=figure.published_on, currency='CNY', values={}))
                row['values']['revenue' if figure.metric == REVENUE else 'net_profit'] = figure.value
    return rows, links


def _growth(current, previous):
    """Percent change against the same period in the previous fiscal year."""
    if current is None or previous is None or previous <= 0:
        return None
    with localcontext() as ctx:
        ctx.prec = 64
        return format(((current / previous - 1) * 100).quantize(Decimal('0.01')), 'f')


def _present(rows, links):
    index = {(r['fiscal_year'], r['period']): r for r in rows}
    for row in rows:
        previous = index.get((row['fiscal_year'] - 1, row['period']))
        values = {k: statements.amount(row['values'].get(k)) for k in METRICS}
        # Allow ordinary 52/53-week years, but exclude fiscal-calendar changes and stub years.
        comparable = (previous and previous['currency'] == row['currency']
                      and 350 <= (date.fromisoformat(row['end']) - date.fromisoformat(previous['end'])).days <= 380)
        before = previous['values'] if comparable else {}
        published, url = links.get(row['end'], (row['published'], None))
        yield dict(end=row['end'], period=row['period'], fiscal_year=row['fiscal_year'], currency=row['currency'],
                   published=published, url=url,
                   values={k: format(v, 'f') if v is not None else None for k, v in values.items()},
                   yoy={k: _growth(v, statements.amount(before.get(k))) for k, v in values.items()})


def read(ticker: str) -> dict:
    stock = _instrument(ticker)
    demo = demo_mode()
    name = names.listed([stock.ticker]).get(stock.ticker)
    notices = {n.source_id: n for n in store.notices(stock.quote_key) if n.kind == 'R'}
    kind = kind_of(stock.ticker, name, notices.values(), None)
    base = dict(ticker=stock.ticker, market=stock.market, kind=kind, currency=None, fetched_at=None,
                url=None if demo else statements.link(stock), source=msg('演示财报') if demo else msg('东方财富'),
                periods=[], stale=False, reason=None)
    if kind == FUND:
        return {**base, 'status': 'fund', 'url': None, 'reason': msg('基金没有上市公司的三张财务报表。')}
    archived, links = _archive(stock, notices)
    when, cached = (None, []) if demo else _cached(stock)
    by_day = {**archived, **{row['end']: row for row in cached}}
    if not by_day:
        return {**base, 'status': 'empty', 'reason': msg('尚未取得财报数据。')}
    ordered = sorted(by_day.values(), key=lambda r: r['end'], reverse=True)
    unit = ordered[0]['currency']
    rows = [row for row in ordered if row['currency'] == unit]
    recent = rows[0]
    archived_only = not cached or recent['end'] > cached[0]['end']
    stale = not demo and (archived_only or not when or datetime.now(timezone.utc) - when >= MAX_AGE)
    reason = None
    if archived_only:
        reason = msg('最新一期仅有已存档的业绩数据。')
    elif len(ordered) != len(rows):
        reason = msg('报告币种有变化，仅显示与最近一期币种相同的报告。')
    elif not CORE.issubset(recent['values']):
        reason = msg('本期部分科目未取得，缺项保留为空。')
    return {**base, 'currency': unit, 'periods': list(_present(rows, links))[:16], 'reason': reason,
            'status': 'partial' if reason else 'ok', 'stale': stale, 'fetched_at': when.isoformat() if when else None}


def refresh(ticker: str) -> dict:
    """Use a shared gate to avoid stampedes when multiple pages request the same listing."""
    stock = _instrument(ticker)
    with _REFRESH:
        current = read(ticker)
        if demo_mode() or current['status'] == 'fund' or (current['fetched_at'] and not current['stale']):
            return current
        try:
            rows = statements.fetch(stock)
        except (web.Refused, ValueError, ArithmeticError, TypeError, KeyError):
            rows = []
        if not rows or _incomplete(stock, rows):
            reason = msg('本次未取得完整财报，仍显示已有记录。') if current['periods'] else msg('本次没有取得财报，请稍后再试。')
            return {**current, 'reason': reason, 'stale': True}
        _save(stock, rows)
        return read(ticker)


def _incomplete(stock: Instrument, rows: list[dict]) -> bool:
    """A shorter response or a missing statement must not destroy a more complete cache."""
    _, old = _cached(stock)
    by_day = {row['end']: row for row in rows}
    if old and (old[0]['end'] > rows[0]['end'] or len(rows) < len(old)):
        return True
    for prior in old:
        new = by_day.get(prior['end'])
        if new and (CORE & prior['values'].keys()) - new['values'].keys():
            return True
    return False
