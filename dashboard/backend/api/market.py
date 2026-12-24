"""
行情 API 路由

``GET /bars?ticker=&days=``  daily bars for the stock page's chart (read-only), from the same
                             source as the assistant's price-history tool (``core.market.bars``)::

    {ticker, currency, source, provider, adjust, adjust_label, adjust_note, volume_label, demo,
     fetched_at, data_date, last_bar_provisional, calendar, cached, stale, coverage, notes[],
     bars: [{date, open, high, low, close, volume}]}

``days`` is 5 to 800, 120 without it. ``bars`` are oldest first. ``last_bar_provisional`` is true when
the newest bar is today's and the instrument's exchange has not closed yet (it still changes).
``volume_label`` is what the volume counts: 股, or 份 for a fund. The bars are kept in memory:
``cached`` is true when no provider was asked for this answer, ``stale`` when one was and failed, so
that the bars are those of ``fetched_at``. ``coverage`` has the days asked for and served
(``requested_days``, ``rows``, ``first``, ``last``, ``complete``) and ``latest_expected``, the last
session whose bar every provider should have by now: when ``data_date`` is before it, that session's
bar is missing. ``notes`` are sentences to show (why the bars are stale, that the last session is
missing).

A stock's bars are adjusted (``adjust``: ``qfq`` or ``yahoo_auto_adjust``). An index (``IDX:000300``) has
levels only, ``none``; one without any daily source is a 422 that says so.

Errors are ``{"detail": "<中文说明>"}``: 422 (not an ``EXCH:CODE`` ticker, ``days`` out of range, an
index without bars), 502 (the data source failed and nothing is kept; the detail names it), 503
(scripted quotes without scripted bars).

With scripted quotes (demo mode or ``TRACKER_QUOTE_SOURCE=fake``) the network is never used: bars come
from ``PORTFOLIO_DIR/fake_bars.json`` (``{"SHA:DEMO": [{date, open, high, low, close, volume}, ...]}``)
and the scripted clock, which is "now" for them: a bar dated after the scripted clock's date at the
instrument's own exchange does not exist yet and is left out before the window is taken (so
``coverage`` and ``last_bar_provisional`` describe what is served), and a script for the ticker that is
not a list of rows each with a ``YYYY-MM-DD`` date is a 502 that says so. In demo mode a ticker the file
does not have gets the invented bars of ``core.market.demo_bars``: ``source`` 虚构日线, ``demo`` true, raw
prices (``adjust`` ``none``) like the demo's trades.
"""
import json
import logging
import os
import re
from datetime import date, datetime
from typing import List
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from core.provider_errors import log_failure
from core.texts import msg

router = APIRouter()
logger = logging.getLogger(__name__)

FAKE_BARS_FILE = 'fake_bars.json'
ADJUST_LABELS = {'qfq': msg('前复权'), 'yahoo_auto_adjust': msg('复权（雅虎）'), 'none': msg('不复权')}
INDEX_LABEL, INDEX_NOTE = msg('指数点位'), msg('指数点位，不含分红。')
DEMO_NOTE = msg('演示用的虚构日线，不是真实行情。')
NO_FAKE_BARS = msg('模拟行情不联网，没有日线数据。')
SCRIPTED_LABEL = msg('模拟日线')


class QuoteRequest(BaseModel):
    """行情请求"""
    symbol: str
    market: str = "a_share"


class BatchQuoteRequest(BaseModel):
    """批量行情请求"""
    symbols: List[dict]  # [{"symbol": "600519", "market": "a_share"}, ...]


def get_service():
    """获取 Agent 服务实例"""
    from backend.main import get_agent_service
    service = get_agent_service()
    if service is None:
        raise HTTPException(status_code=503, detail=msg('服务尚未初始化'))
    return service


@router.get("/overview")
async def get_market_overview():
    """获取市场概览，兼容旧版前端轮询入口。

    只返回主要指数。曾经附带的固定“热门股票”列表已移除：它与用户无关，
    关注的标的请用自选（/api/watchlist）。
    """
    service = get_service()

    indices = await service.get_quotes(["000001", "399001", "399006"], "a_share")

    return {
        "indices": indices,
        "updated_at": datetime.utcnow().isoformat()
    }


@router.get("/quote/{symbol}")
async def get_quote(symbol: str, market: str = "a_share"):
    """获取单只股票行情"""
    print(f"[API] 收到行情请求: symbol={symbol}, market={market}")
    service = get_service()
    quote = await service.get_quote(symbol, market)

    if quote:
        print(f"[API] 返回行情: {quote['name']} - {quote['price']}")
    else:
        print(f"[API] 未找到行情: {symbol}")

    if quote is None:
        raise HTTPException(status_code=404, detail=msg('未找到股票: {symbol}', symbol=symbol))

    return quote


@router.post("/quotes")
async def get_quotes(request: BatchQuoteRequest):
    """批量获取行情"""
    service = get_service()
    grouped_symbols: dict[str, List[str]] = {}
    ordered_requests: List[tuple[str, str]] = []

    for item in request.symbols:
        symbol = item.get("symbol")
        market = item.get("market", "a_share")
        if not symbol:
            continue
        grouped_symbols.setdefault(market, []).append(symbol)
        ordered_requests.append((symbol, market))

    quote_map = {}
    results = []

    for market, symbols in grouped_symbols.items():
        try:
            quotes = await service.get_quotes(symbols, market)
            for quote in quotes:
                quote_map[(quote["symbol"], market)] = quote
        except Exception as e:
            # A fixed text: the provider's message stays in the log.
            reason = log_failure(logger, f"legacy quotes {market}", e)
            for symbol in symbols:
                results.append({
                    "symbol": symbol,
                    "market": market,
                    "error": reason
                })

    for symbol, market in ordered_requests:
        quote = quote_map.get((symbol, market))
        if quote:
            results.append(quote)
        elif not any(item.get("symbol") == symbol and item.get("market") == market for item in results):
            results.append({
                "symbol": symbol,
                "market": market,
                "error": msg('未找到数据')
            })

    return {"quotes": results}


@router.get("/indices")
async def get_market_indices():
    """获取主要指数行情"""
    service = get_service()
    results = await service.get_quotes(["000001", "399001", "399006"], "a_share")
    return {"indices": results}


@router.get("/search/{keyword}")
async def search_stocks(keyword: str):
    """搜索股票"""
    # TODO: 实现股票搜索功能
    # 目前返回空结果
    return {
        "results": [],
        "message": msg('搜索功能开发中')
    }


def _scripted_bars(instrument):
    """``(FakeBarSource, clock)`` reading ``fake_bars.json`` for ``instrument``, without the bars dated
    after the scripted clock's date at that instrument's exchange; the demo's invented bars when demo
    mode has no script for it; HTTP 503 when there is no script otherwise, 502 when the instrument's
    script is malformed."""
    from core.ledger import portfolio_directory
    from core.market.bars import DemoBarSource, FakeBarSource
    from core.market.runtime import get_market_runtime
    path = portfolio_directory() / FAKE_BARS_FILE
    try:
        script = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        script = None
    clock = get_market_runtime().clock
    if os.environ.get('TRACKER_DEMO_MODE') == '1' and (not isinstance(script, dict) or instrument.ticker not in script):
        return DemoBarSource(clock), clock
    if not isinstance(script, dict):
        raise HTTPException(503, NO_FAKE_BARS)
    today = clock.local_date(instrument.market)
    rows = script.get(instrument.ticker)
    if rows is not None:
        if not isinstance(rows, list) or not all(isinstance(row, dict) and _iso_date(row.get('date')) for row in rows):
            raise HTTPException(502, msg('日线暂不可用：{scripted_label}的数据格式不正确（每一行都需要 YYYY-MM-DD 格式的日期）',
                                         scripted_label=SCRIPTED_LABEL))
        rows = [row for row in rows if _iso_date(row['date']) <= today]
    return FakeBarSource({instrument.ticker: rows} if rows is not None else {}, today=today, label=SCRIPTED_LABEL), clock


def _iso_date(value):
    """The date of a ``YYYY-MM-DD`` string, else ``None``."""
    if not isinstance(value, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


@router.get("/bars")
async def get_daily_bars(ticker: str = Query(..., max_length=40), days: int = Query(120, ge=5, le=800)):
    """Daily bars for one ticker (see the module docstring)."""
    from core.agent_tools.market_tools import ADJUST_NOTES, _session
    from core.market.bars import (ADJUST_NONE, ADJUST_QFQ, INDICES_WITHOUT_BARS, BarError, DemoBarSource,
                                  get_bar_source, latest_session)
    from core.market.calendar import SessionClock
    from core.market.instruments import InstrumentError, parse
    from core.market.runtime import fake_requested
    from core.market.today import moment
    try:
        instrument = parse(ticker)
    except InstrumentError:
        raise HTTPException(422, msg('代码格式不正确，请使用“交易所:代码”，例如 SHA:600519。')) from None
    if instrument.ticker in INDICES_WITHOUT_BARS:
        raise HTTPException(422, msg('{indices_without_bars}目前没有可用的日线来源。',
                                     indices_without_bars=INDICES_WITHOUT_BARS[instrument.ticker]))
    index = instrument.kind == 'index'
    clock = None
    if fake_requested():
        source, clock = _scripted_bars(instrument)
    else:
        source = get_bar_source()
    try:
        result = await source.get_daily(instrument.ticker, days, ADJUST_NONE if index else ADJUST_QFQ)
    except BarError as exc:
        where = msg('（{source}）', source=exc.source) if exc.source and exc.source != 'bars' else ''
        raise HTTPException(502, msg('日线暂不可用：{exc}{where}', exc=exc, where=where)) from None
    if clock is not None:
        # The scripted clock is "now" for scripted data, so a bar of today is judged against it.
        result.fetched_at = moment(clock.now())
    if not result.bars:
        raise HTTPException(502, msg('日线暂不可用：数据源没有返回日线（{source}）', source=result.source))
    demo = isinstance(source, DemoBarSource)
    provisional, calendar, _notes = _session(result)
    data_date = result.bars[-1]['date']
    coverage = dict(result.coverage)
    if 'latest_expected' not in coverage:
        coverage['latest_expected'] = latest_session(clock or SessionClock(), instrument.market).isoformat()
    notes = list(result.notes)
    if data_date < coverage['latest_expected']:
        notes.append(msg('日线截至 {data_date}，最近交易日（{latest_expected}）的数据还没有。', data_date=data_date,
                         latest_expected=coverage["latest_expected"]))
    adjust_label = INDEX_LABEL if index else ADJUST_LABELS.get(result.adjust, result.adjust)
    adjust_note = DEMO_NOTE if demo else INDEX_NOTE if index else ADJUST_NOTES.get(result.adjust, '')
    columns = ('open', 'high', 'low', 'close', 'volume')
    return {
        'ticker': result.ticker, 'currency': result.currency, 'source': result.source,
        'provider': getattr(result, 'provider', '') or '', 'adjust': result.adjust,
        'adjust_label': adjust_label, 'adjust_note': adjust_note, 'volume_label': result.volume_label, 'demo': demo,
        'fetched_at': result.fetched_at, 'data_date': data_date, 'last_bar_provisional': provisional,
        'calendar': calendar, 'cached': result.cached, 'stale': result.stale, 'coverage': coverage, 'notes': notes,
        'bars': [{'date': bar['date'], **{name: bar.get(name) for name in columns}} for bar in result.bars],
    }
