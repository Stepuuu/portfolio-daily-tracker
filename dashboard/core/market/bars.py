"""Daily bars for the stock page's chart and the agent's data tools.

``BarSource`` is the one seam between them and wherever bars come from.
``LoaderBarSource`` wraps the backtest ``DataLoader`` (read only, run in a
worker thread, a fresh loader per call so the loader's in-memory cache and the
backtest ``DataStore`` are never on this path). ``CachedBarSource`` keeps what
another source answered in this process's memory; ``get_bar_source()`` is the
two together. ``DemoBarSource`` serves the demo's invented bars and
``FakeBarSource`` scripted ones for tests.

Every result states the provider and adjustment that were ACTUALLY used (read
from the loader's result, ``frame.attrs["source"]``, never assumed from the
market) and what range it covers::

    result = await get_bar_source().get_daily('SHE:000001', days=60)
    result.adjust        # 'qfq'
    result.coverage      # {first, last, rows, requested_start, requested_end, complete}

Tickers are the ledger's ``EXCH:CODE``. An A-share code is taken from the
exchange prefix and checked against it, never guessed from a bare code
(``SHE:000001`` is 平安银行, the 上证指数 is ``IDX:000001``). An index has no
adjustment: its bars are asked for with ``ADJUST_NONE``, everything else with
``ADJUST_QFQ`` (what the agent's tools ask for, so they still refuse an index).
前复权 is worked out by the loader from the traded prices and the dividends; when
those cannot be fetched the traded prices are shown, with ``adjust`` ``none``
and a note, never a source's own adjusted ones.
Failures raise ``BarError``; callers turn that into ``{error, source}``.
"""
from __future__ import annotations

import asyncio
import logging
import math
import re
import threading
from collections import OrderedDict
from concurrent.futures import Future
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Mapping, Optional, Protocol, Sequence, Tuple, Union

from core.isolated_call import BUSY_TEXT, RESTART_TEXT, CallBusy, CallRestartRequired, CallTimeout, IsolatedCalls
from core.provider_errors import log_failure
from core.texts import msg

from .calendar import CLOSE_SETTLE, SHANGHAI, SessionClock
from .instruments import Instrument, InstrumentError, parse

logger = logging.getLogger(__name__)

_SHANGHAI = timezone(timedelta(hours=8))

ADJUST_QFQ = 'qfq'                  # 前复权, every market
ADJUST_NONE = 'none'                # an index's levels, traded prices without their dividends, and the demo's

# What the loader says it called (``frame.attrs["source"]``) -> what to cite, and what its volume counts.
PROVIDER_LABELS = {
    'akshare.stock_zh_a_hist': msg('akshare.stock_zh_a_hist（东方财富）'),
    'akshare.fund_etf_hist_em': msg('akshare.fund_etf_hist_em（东方财富场内ETF）'),
    'akshare.stock_hk_hist': msg('akshare.stock_hk_hist（东方财富港股）'),
    'akshare.stock_zh_a_hist_tx': msg('akshare.stock_zh_a_hist_tx（腾讯财经）'),
    'akshare.index_zh_a_hist': msg('akshare.index_zh_a_hist（东方财富指数）'),
    'tencent.newfqkline': msg('tencent.newfqkline（腾讯财经）'),
    'akshare.index_zh_daily_sina': msg('akshare.index_zh_daily_sina（新浪财经指数）'),     # only bars cached before 2026-12-24
    'yfinance': msg('yfinance（雅虎财经）'),
    'yfinance.unsplit': msg('yfinance.unsplit（雅虎财经，已还原拆股）'),
    'sina.us_daily': msg('sina.us_daily（新浪财经美股）'),
    'csindex.perf': msg('csindex.perf（中证指数公司）'),
}
# Whom the loader asks first (backtesting.data.loader), by the endpoint of the routing table: the label before any answer.
FIRST_ASKED = {
    'akshare.stock_zh_a_hist': 'tencent.newfqkline', 'akshare.fund_etf_hist_em': 'tencent.newfqkline',
    'akshare.stock_hk_hist': 'tencent.newfqkline', 'yfinance': 'sina.us_daily',
}
VOLUME_LABELS = {'akshare.fund_etf_hist_em': msg('份')}      # everything else counts shares: 股
DEMO_LABEL = msg('虚构日线')

# After a long holiday the newest bar can be this many calendar days old and
# still be the latest session.
_MAX_LAST_BAR_AGE_DAYS = 10
# Two providers may differ by a few suspended days; with less than this share of the kept bars one has a gap or a limit.
SHORTER = 0.9
_PRICES = ('open', 'high', 'low', 'close')
_COLUMNS = (*_PRICES, 'volume')


class BarError(Exception):
    """Bars could not be produced. The message is safe to show to the model."""

    def __init__(self, message: str, source: str = 'bars'):
        super().__init__(message)
        self.source = source


@dataclass
class BarResult:
    ticker: str
    source: str
    adjust: str
    currency: str
    bars: List[Dict[str, Any]]            # oldest first: date, open, high, low, close, volume
    coverage: Dict[str, Any]
    fetched_at: str                       # ISO time with +08:00 offset
    volume_unit: str = 'shares'
    notes: List[str] = field(default_factory=list)
    provider: str = ''                    # the endpoint the loader reports having called
    market: str = ''                      # CN, HK or US: whose session clock applies
    volume_label: str = msg('股')              # what one unit of volume is, for the model: 股 or 份
    cached: bool = False                  # answered from memory, no provider was asked for it
    stale: bool = False                   # newer bars were asked for and did not come; ``notes`` says why
    unadjusted: bool = False              # traded prices although 前复权 was asked for: the dividends did not come


class BarSource(Protocol):
    name: str

    def source_label(self, ticker: str) -> str:
        """What to cite for this ticker, usable even when a fetch fails."""

    async def get_daily(self, ticker: str, days: int, adjust: str = ADJUST_QFQ) -> BarResult:
        """The last ``days`` daily bars. Raise ``BarError`` on any failure."""


def _today(now: Optional[Callable[[], datetime]]) -> date:
    moment = now() if now else datetime.now(_SHANGHAI)
    return moment.date()


def _window_start(end: date, days: int) -> date:
    """A day early enough for ``days`` sessions to lie between it and ``end``."""
    return end - timedelta(days=int(days * 1.6) + 14)


def bar_final(clock: SessionClock, market: str, day: date) -> datetime:
    """When the daily bar of the trading day ``day`` no longer changes: the close plus the time the providers take to
    publish it (the moment of ``backtesting.data.store.bar_final_at``, without loading that package)."""
    return clock.close_final(market, day) + CLOSE_SETTLE


def latest_session(clock: SessionClock, market: str, at: Optional[datetime] = None) -> date:
    """The market's last session whose daily bar is final at ``at`` (default: now), so every provider should have it."""
    now = at if at is not None else clock.now()
    day = clock.session_of(market, now)
    while bar_final(clock, market, day) > now:
        day = clock.previous_trading_day(market, day)
    return day


def _clean_number(value: Any) -> Optional[float]:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return round(number, 4) if math.isfinite(number) else None


def build_coverage(bars: Sequence[Mapping[str, Any]], days: int, start: date, end: date) -> Dict[str, Any]:
    """``complete`` means: as many bars as asked for, and the newest is recent."""
    rows = len(bars)
    first = bars[0]['date'] if rows else None
    last = bars[-1]['date'] if rows else None
    recent = False
    if last:
        recent = (end - date.fromisoformat(last)).days <= _MAX_LAST_BAR_AGE_DAYS
    return {'first': first, 'last': last, 'rows': rows, 'requested_days': days,
            'requested_start': start.isoformat(), 'requested_end': end.isoformat(),
            'complete': bool(rows >= days and recent)}


def a_share_code(inst: Union[str, Instrument]) -> str:
    """The bare six-digit code of a mainland equity, taken from its exchange prefix.

    Raises ``BarError`` for indices, other markets, malformed codes and codes
    that cannot exist on the stated exchange (Shanghai codes start 5/6/9,
    Shenzhen 0/1/2/3): a mismatch is a typo that would otherwise silently
    return a different security.
    """
    try:
        inst = parse(inst)
    except InstrumentError as exc:
        raise BarError(str(exc), 'bars') from None
    if inst.kind != 'equity' or inst.exchange not in ('SHA', 'SHE'):
        raise BarError(msg('此数据目前只支持A股个股，代码格式如 SHA:600519 或 SHE:000001'), 'bars')
    if not re.fullmatch(r'\d{6}', inst.code):
        raise BarError(msg('{ticker} 不是有效的A股代码', ticker=inst.ticker), 'bars')
    if inst.code[0] not in ('569' if inst.exchange == 'SHA' else '0123'):
        raise BarError(msg('代码 {code} 与交易所 {exchange} 不匹配', code=inst.code, exchange=inst.exchange), 'bars')
    return inst.code


def _routed_provider(symbol: str, inst: Instrument) -> str:
    """The endpoint the loader's own routing table picks for ``symbol`` (before any fetch)."""
    try:
        from backtesting.data.symbols import resolve   # lazy: pulls in the backtest package
        return resolve(symbol).provider
    except Exception:
        if inst.market == 'HK':
            return 'akshare.stock_hk_hist'
        return 'akshare.stock_zh_a_hist' if inst.market == 'CN' else 'yfinance'


def _symbol_for_loader(inst: Instrument, adjust: str = ADJUST_QFQ) -> tuple:
    """(symbol handed to DataLoader, the endpoint it will probably route to)."""
    if inst.kind == 'index':
        if adjust != ADJUST_NONE:
            raise BarError(msg('指数日线暂不支持，请使用个股代码'), 'bars')
        return inst.ticker, _routed_provider(inst.ticker, inst)
    if inst.exchange in ('SHA', 'SHE'):
        try:
            symbol = a_share_code(inst)
        except BarError as exc:
            raise BarError(str(exc), PROVIDER_LABELS['akshare.stock_zh_a_hist']) from None
    else:
        symbol = inst.yahoo_symbol
        if not symbol:
            raise BarError(msg('{ticker} 无法映射到数据源代码', ticker=inst.ticker), PROVIDER_LABELS['yfinance'])
    return symbol, _routed_provider(symbol, inst)


def _label(routed: str, inst: Instrument) -> str:
    """What to cite before anybody has answered."""
    return PROVIDER_LABELS.get(routed if inst.kind == 'index' else FIRST_ASKED.get(routed, routed), msg('akshare（东方财富）'))


class LoaderBarSource:
    """Bars from ``backtesting.data.loader.DataLoader``, off the event loop."""

    name = 'backtest-loader'

    def __init__(self, loader_factory: Optional[Callable[[], Any]] = None,
                 now: Optional[Callable[[], datetime]] = None, timeout: float = 30.0):
        self._loader_factory = loader_factory
        self._now = now
        self.timeout = timeout
        self._pools: Dict[str, IsolatedCalls] = {}

    def _pool_for(self, function: str) -> IsolatedCalls:
        """The call budget of one upstream function: a hung endpoint cannot starve the others."""
        if function not in self._pools:
            self._pools[function] = IsolatedCalls(function)
        return self._pools[function]

    def source_label(self, ticker: str) -> str:
        try:
            inst = parse(ticker)
            return _label(_symbol_for_loader(inst)[1], inst)
        except (BarError, InstrumentError):
            return msg('akshare（东方财富）')

    def _make_loader(self):
        if self._loader_factory:
            return self._loader_factory()
        from backtesting.data.loader import DataLoader   # lazy: pandas and friends
        return DataLoader()

    def _load(self, symbol: str, start: date, end: date, adjust: str):
        """The loader's frame; traded prices marked ``adjust`` ``none`` when the dividends for 前复权 did not come."""
        from backtesting.contracts import ActionsUnavailable
        loader = self._make_loader()
        try:
            return loader.get_daily(symbol, start.isoformat(), end.isoformat(), adjust=adjust)
        except ActionsUnavailable as exc:
            logger.warning('[bars] %s without its dividends: %s', symbol, exc)
            frame = loader.get_daily(symbol, start.isoformat(), end.isoformat(), adjust='')
            frame.attrs['adjust'] = ADJUST_NONE
            return frame

    async def get_daily(self, ticker: str, days: int, adjust: str = ADJUST_QFQ) -> BarResult:
        try:
            inst = parse(ticker)
        except InstrumentError as exc:
            raise BarError(str(exc), 'bars') from None
        symbol, routed = _symbol_for_loader(inst, adjust)
        label = _label(routed, inst)
        index = inst.kind == 'index'
        if adjust != ADJUST_QFQ and not index:
            raise BarError(msg('目前只提供前复权(qfq)日线'), label)
        end = _today(self._now)
        start = _window_start(end, days)
        try:
            frame = await self._pool_for(routed).run(
                lambda: self._load(symbol, start, end, '' if index else 'qfq'), self.timeout)
        except CallTimeout:
            raise BarError(msg('数据源超时（{timeout} 秒）', timeout=f'{self.timeout:g}'), label) from None
        except CallRestartRequired:
            raise BarError(RESTART_TEXT, label) from None
        except CallBusy:
            raise BarError(BUSY_TEXT, label) from None
        except Exception as exc:
            reason = log_failure(logger, 'bars ' + routed, exc)
            raise BarError(msg('日线获取失败：{reason}', reason=reason), label) from None
        provider, adjust_used, unit, notes = self._provenance(frame, routed, label)
        if index:
            adjust_used = ADJUST_NONE
        label = PROVIDER_LABELS[provider]
        bars = _to_bars(frame, days, label)
        if not bars:
            raise BarError(msg('数据源没有返回该代码的日线（代码错误、停牌或尚未上市）'), label)
        return BarResult(
            ticker=inst.ticker, source=label, adjust=adjust_used, currency=inst.currency, bars=bars,
            coverage=build_coverage(bars, days, start, end),
            fetched_at=(datetime.now(_SHANGHAI) if not self._now else self._now()).isoformat(timespec='seconds'),
            volume_unit=unit, notes=notes, provider=provider, market=inst.market,
            unadjusted=adjust_used == ADJUST_NONE and not index,
            # An ETF counts 份 whoever answers: its fallback also serves stocks.
            volume_label=VOLUME_LABELS.get(provider) or VOLUME_LABELS.get(routed, msg('股')))

    @staticmethod
    def _provenance(frame: Any, routed: str, label: str) -> tuple:
        """(provider, adjust, volume unit, notes) as the loader's result declares them.

        The loader sets ``attrs["source"]`` (the endpoint it called),
        ``attrs["volume_unit"]`` and, for 前复权, ``attrs["adjust"]``; a frame that says
        nothing about the adjustment has the one that was asked for. A result that
        declares nothing falls back to the loader's routing table, and says so.
        """
        attrs = getattr(frame, 'attrs', None) or {}
        notes: List[str] = []
        declared, unit = attrs.get('source'), attrs.get('volume_unit')
        if declared is None or unit is None:
            notes.append(msg('加载器未声明数据接口或成交量单位：接口按其代码段路由表推断，成交量按“股/份”处理。'))
        provider = declared if declared is not None else routed
        if provider not in PROVIDER_LABELS:
            raise BarError(msg('日线数据来源未识别'), label)
        if unit not in (None, 'shares'):
            raise BarError(msg('日线成交量单位未识别'), PROVIDER_LABELS[provider])
        # An index endpoint has none: LoaderBarSource names the adjustment of an index itself.
        adjust = attrs.get('adjust', ADJUST_QFQ)
        if adjust not in (ADJUST_QFQ, ADJUST_NONE):
            raise BarError(msg('日线复权方式未识别'), PROVIDER_LABELS[provider])
        if adjust == ADJUST_NONE:
            notes.append(msg('分红和拆合股这次没有取到，以下是不复权的成交价：除权那天会有跳空。'))
        return provider, adjust, unit or 'shares', notes


def _to_bars(frame: Any, days: int, label: str) -> List[Dict[str, Any]]:
    """The last ``days`` rows of a provider's frame as bars, oldest first."""
    try:
        bars = []
        for stamp, *values in frame.tail(days)[list(_COLUMNS)].itertuples():
            item: Dict[str, Any] = {'date': stamp.strftime('%Y-%m-%d')}
            item.update(zip(_COLUMNS, map(_clean_number, values)))
            if any(item[c] is None for c in _PRICES):
                raise ValueError('non-finite price')
            bars.append(item)
        return bars
    except Exception as exc:
        log_failure(logger, 'bars frame', exc)
        raise BarError(msg('日线数据格式异常'), label) from None


# -- bars kept in memory -----------------------------------------------------------------------------

@dataclass(frozen=True)
class _Series:
    """What is known about one listing with one adjustment."""
    result: BarResult                     # the source's last answer: provider, labels, fetched_at
    settled: List[Dict[str, Any]]         # bars that were final when they were read, oldest first
    moving: List[Dict[str, Any]]          # bars read before their session's bar was final (today's)
    days: int                             # how many bars were asked for
    read: datetime                        # when, just before asking
    failed: Optional[Tuple[datetime, str]] = None    # a later request that got nothing, and why


class CachedBarSource:
    """Keeps what ``source`` answered, in this process's memory, per listing and adjustment.

    * Finished sessions are kept until the market's next session is final (``bar_final``). While a session is under way
      its bar is read again after ``PROVISIONAL_SECONDS``; when the latest session is missing at the provider, after
      ``RETRY_SECONDS``.
    * Reading again asks for the last few weeks only. When one of the finished sessions in them no longer agrees with
      what is kept, or another provider answers, the whole series is fetched anew: a forward adjustment rewrites every
      earlier price, and one series never mixes two providers. An answer that ends before the kept bars do (a fallback
      that is days behind) is no update: it counts as a failure, and so does another provider's much shorter one.
    * One request per listing and adjustment is on its way; other callers wait for it, and one that goes away does not
      stop it for the others.
    * When the source fails, the kept bars are returned with ``stale`` and a note that says why and from when they are,
      and the source is left alone for ``FAILED_SECONDS``. A failure with nothing kept is raised, and never remembered.
      A source that takes longer than ``PATIENCE`` seconds counts as failed for the reader who waits, when bars are
      kept; its answer is kept for the next one.
    """

    name = 'cached-bars'
    STEPS = (320, 800)                    # bars to ask for: a year and three, with 60 before them for an average
    OVERLAP = 20                          # days read again before the newest kept bar
    PROVISIONAL_SECONDS = 60.0
    RETRY_SECONDS = 600.0
    FAILED_SECONDS = 60.0
    PATIENCE = 6.0
    KEPT = 64                             # series in memory

    def __init__(self, source: BarSource, now: Optional[Callable[[], datetime]] = None):
        self._source = source
        self._clock = SessionClock(now)
        self._lock = threading.Lock()
        self._kept: 'OrderedDict[Tuple[str, str], _Series]' = OrderedDict()
        self._on_the_way: Dict[Tuple[str, str], 'Future[_Series]'] = {}
        self._tasks: set = set()          # a running task needs a reference of its own

    def source_label(self, ticker: str) -> str:
        return self._source.source_label(ticker)

    async def get_daily(self, ticker: str, days: int, adjust: str = ADJUST_QFQ) -> BarResult:
        try:
            inst = parse(ticker)
        except InstrumentError as exc:
            raise BarError(str(exc), 'bars') from None
        key, waited = (inst.quote_key, adjust), False
        while True:
            now = self._clock.now()
            with self._lock:
                kept = self._kept.get(key)
                if kept is not None and self._serves(kept, inst.market, days, now):
                    self._kept.move_to_end(key)
                    return self._answer(kept, inst, days, now, cached=not waited)
                running = self._on_the_way.get(key) or self._start(key, inst, days, adjust, kept)
            enough = kept is not None and kept.days >= days
            try:
                series = await asyncio.wait_for(asyncio.wrap_future(running), self.PATIENCE if enough else None)
            except asyncio.TimeoutError:
                if not enough:
                    raise
                return self._answer(kept, inst, days, self._clock.now(), cached=True, late=True)
            waited = True
            if series.days >= days or series.failed is not None:
                return self._answer(series, inst, days, self._clock.now(), cached=series.failed is not None)

    # -- is what is kept good enough -------------------------------------------------

    def _fresh(self, series: _Series, market: str, now: datetime) -> bool:
        """Nothing newer can be expected from the source yet."""
        age = (now - series.read).total_seconds()
        if age < 0:
            return False                  # the clock was set back
        session = self._clock.session_of(market, now)
        final = bar_final(self._clock, market, session)
        if now < final:
            return age < self.PROVISIONAL_SECONDS
        if series.read < final:
            return False
        if series.result.unadjusted:              # the dividends may come with the next request
            return age < self.RETRY_SECONDS
        has_it = bool(series.settled) and series.settled[-1]['date'] >= session.isoformat()
        return has_it or age < self.RETRY_SECONDS

    def _serves(self, series: _Series, market: str, days: int, now: datetime) -> bool:
        if series.failed is not None and 0 <= (now - series.failed[0]).total_seconds() < self.FAILED_SECONDS:
            return True
        return series.days >= days and self._fresh(series, market, now)

    # -- asking the source -----------------------------------------------------------

    def _start(self, key: Tuple[str, str], inst: Instrument, days: int, adjust: str,
               kept: Optional[_Series]) -> 'Future[_Series]':
        """Start the one request for ``key`` (call with the lock held)."""
        running: 'Future[_Series]' = Future()
        running.set_running_or_notify_cancel()       # so that one waiter going away cannot cancel it
        self._on_the_way[key] = running

        def finished(task: 'asyncio.Task[_Series]') -> None:
            with self._lock:
                self._on_the_way.pop(key, None)
            self._tasks.discard(task)
            if task.cancelled():                     # the event loop is closing
                running.set_exception(BarError(msg('日线请求被中断，请重试'), self.source_label(inst.ticker)))
            elif task.exception() is not None:
                running.set_exception(task.exception())
            else:
                running.set_result(task.result())

        task = asyncio.ensure_future(self._refresh(key, inst, days, adjust, kept))
        self._tasks.add(task)
        task.add_done_callback(finished)
        return running

    async def _refresh(self, key: Tuple[str, str], inst: Instrument, days: int, adjust: str,
                       kept: Optional[_Series]) -> _Series:
        read = self._clock.now()
        size = max(next((step for step in self.STEPS if step >= days), days), kept.days if kept is not None else 0)
        try:
            result, bars = await self._continued(inst, size, adjust, kept, read)
            if bars is None:
                result = await self._source.get_daily(inst.ticker, size, adjust)
                if kept is not None and kept.days >= days:       # for more days an older end is worth having
                    _not_behind(result, kept)
                    _not_shorter(result, kept, size)
                    if result.unadjusted and not kept.result.unadjusted:
                        raise BarError(msg('分红和拆合股这次没有取到'), result.source)
                bars = result.bars
        except BarError as exc:
            if kept is None:
                raise
            series = replace(kept, failed=(read, str(exc)))
        else:
            final = latest_session(self._clock, inst.market, read).isoformat()
            bars = bars[-size:]
            series = _Series(replace(result, bars=[]), [bar for bar in bars if bar['date'] <= final],
                             [bar for bar in bars if bar['date'] > final], size, read)
        with self._lock:
            self._kept[key] = series
            self._kept.move_to_end(key)
            while len(self._kept) > self.KEPT:
                self._kept.popitem(last=False)
        return series

    async def _continued(self, inst: Instrument, size: int, adjust: str, kept: Optional[_Series],
                         read: datetime) -> Tuple[Optional[BarResult], Optional[List[Dict[str, Any]]]]:
        """The kept series with the newest bars read again, or ``(…, None)`` when the whole series is needed."""
        if kept is None or kept.days < size or not kept.settled:
            return None, None
        window = (read.date() - date.fromisoformat(kept.settled[-1]['date'])).days + self.OVERLAP
        if window >= size:
            return None, None
        result = await self._source.get_daily(inst.ticker, window, adjust)
        _not_behind(result, kept)
        known = kept.result
        same = (result.provider, result.source, result.adjust) == (known.provider, known.source, known.adjust)
        return result, _joined(kept.settled, result.bars) if same else None

    # -- the answer -------------------------------------------------------------------

    def _answer(self, series: _Series, inst: Instrument, days: int, now: datetime, cached: bool,
                late: bool = False) -> BarResult:
        fresh = self._fresh(series, inst.market, now)
        bars = [dict(bar) for bar in series.settled + [bar for bar in series.moving
                                                       if self._still_shown(bar, series, inst.market, now)]][-days:]
        notes, stale = list(series.result.notes), not fresh and (late or series.failed is not None)
        if stale:
            what = msg('还没有返回') if late else msg('没有成功（{failed}）', failed=series.failed[1])
            notes.append(msg('最近一次更新{what}，以下是 {read} 取得的日线。', what=what,
                             read=f'{series.read.astimezone(SHANGHAI):%Y-%m-%d %H:%M}'))
        elif series.failed is not None:
            notes.append(msg('更早的日线这次没有取到（{failed}）。', failed=series.failed[1]))
        if not bars:
            raise BarError(notes[-1] if notes else msg('数据源没有返回日线'), series.result.source)
        end = now.astimezone(SHANGHAI).date()
        coverage = build_coverage(bars, days, _window_start(end, days), end)
        coverage['latest_expected'] = latest_session(self._clock, inst.market, now).isoformat()
        return replace(series.result, ticker=inst.ticker, bars=bars, coverage=coverage, notes=notes, cached=cached,
                       stale=stale)

    def _still_shown(self, bar: Mapping[str, Any], series: _Series, market: str, now: datetime) -> bool:
        """A bar read during its session is half a day's: once that session is over it is no daily bar any more."""
        closed = self._clock.close_settled(market, date.fromisoformat(bar['date']))
        return closed is None or series.read >= closed or now < closed


def _not_behind(result: BarResult, kept: _Series) -> None:
    last = result.bars[-1]['date'] if result.bars else None
    if kept.settled and (last is None or last < kept.settled[-1]['date']):
        raise BarError(msg('数据源这次只给到 {last}', last=last) if last else msg('数据源没有返回日线'), result.source)


def _not_shorter(result: BarResult, kept: _Series, size: int) -> None:
    """Another provider's whole answer must not cut the kept series short. (The same provider's may be shorter: it
    corrected itself.)"""
    before, after = min(len(kept.settled), size), len(result.bars)
    if result.provider != kept.result.provider and after < before * SHORTER:
        raise BarError(msg('备用数据源这次只给了 {after} 根日线，少于已有的 {before} 根', after=after, before=before), result.source)


def _joined(settled: Sequence[Dict[str, Any]], recent: Sequence[Dict[str, Any]]) -> Optional[List[Dict[str, Any]]]:
    """``settled`` continued by ``recent``; ``None`` when they do not meet or disagree about a finished session."""
    if not recent or recent[0]['date'] > settled[-1]['date']:
        return None
    first, last = recent[0]['date'], settled[-1]['date']
    before = {bar['date']: bar for bar in settled if bar['date'] >= first}
    again = {bar['date']: bar for bar in recent if bar['date'] <= last}
    if before.keys() != again.keys() or any(_moved(before[day], again[day]) for day in again):
        return None
    return [bar for bar in settled if bar['date'] < first] + list(recent)


def _moved(before: Mapping[str, Any], after: Mapping[str, Any]) -> bool:
    """A price differs by more than the noise of the providers' 32-bit floats."""
    return any(abs(after[name] - before[name]) > max(0.0002, 0.00005 * abs(before[name])) for name in _PRICES)


# -- invented and scripted bars ----------------------------------------------------------------------

class DemoBarSource:
    """Demo mode: the invented bars of ``demo_bars``, on the demo's own clock. They are raw prices, like the demo's
    trades and snapshots, whatever adjustment is asked for."""

    name = 'demo-bars'

    def __init__(self, clock: SessionClock):
        self._clock = clock

    def source_label(self, ticker: str) -> str:
        return DEMO_LABEL

    async def get_daily(self, ticker: str, days: int, adjust: str = ADJUST_QFQ) -> BarResult:
        from core.portfolio_days import RecordsUnreadable
        from .demo_bars import demo_bars           # imported here: pandas and the backtest package
        try:
            inst = parse(ticker)
        except InstrumentError as exc:
            raise BarError(str(exc), DEMO_LABEL) from None
        now = self._clock.now()
        try:
            frame = await asyncio.to_thread(demo_bars, inst.ticker, None, self._clock.local_date(inst.market, now))
        except RecordsUnreadable as exc:
            log_failure(logger, 'demo bars', exc)
            raise BarError(msg('演示数据这次没有读出来，请稍后重试'), 'bars') from None
        bars = _to_bars(frame, days, DEMO_LABEL)
        if not bars:
            raise BarError(msg('演示数据里没有这个代码的行情'), 'bars')
        end = now.astimezone(SHANGHAI).date()
        return BarResult(
            ticker=inst.ticker, source=DEMO_LABEL, adjust=ADJUST_NONE, currency=inst.currency, bars=bars,
            coverage=build_coverage(bars, days, _window_start(end, days), end),
            fetched_at=now.astimezone(SHANGHAI).isoformat(timespec='seconds'), market=inst.market)



class FakeBarSource:
    """Scripted bars for tests.

    ``script`` maps ``EXCH:CODE`` to a list of bar dicts (oldest first), to an
    exception to raise, or to a callable ``(days) -> list``. Unknown tickers
    raise ``BarError``: the fake never invents data.
    """

    name = 'fake-bars'

    def __init__(self, script: Optional[Mapping[str, Any]] = None, adjust: str = ADJUST_QFQ,
                 today: Union[str, date] = '2026-11-17', label: str = 'fake-bars'):
        self.script = dict(script or {})
        self.adjust = adjust
        self.today = date.fromisoformat(today) if isinstance(today, str) else today
        self.label = label
        self.calls: List[tuple] = []

    def source_label(self, ticker: str) -> str:
        return self.label

    async def get_daily(self, ticker: str, days: int, adjust: str = ADJUST_QFQ) -> BarResult:
        self.calls.append((ticker, days, adjust))
        try:
            inst = parse(ticker)
        except InstrumentError as exc:
            raise BarError(str(exc), self.label) from None
        entry = self.script.get(inst.ticker)
        if isinstance(entry, BaseException):
            raise entry
        if callable(entry):
            entry = entry(days)
        if entry is None:
            raise BarError(msg('没有该代码的日线'), self.label)
        bars = [dict(bar) for bar in list(entry)[-days:]]
        start = _window_start(self.today, days)
        return BarResult(
            ticker=inst.ticker, source=self.label, adjust=self.adjust, currency=inst.currency, bars=bars,
            market=inst.market,
            coverage=build_coverage(bars, days, start, self.today),
            fetched_at=datetime.combine(self.today, datetime.min.time(), _SHANGHAI).replace(hour=15, minute=30)
            .isoformat(timespec='seconds'))


_bar_source: Optional[BarSource] = None


def get_bar_source() -> BarSource:
    """The process-wide source: the loader's bars, kept in memory, unless a test set another."""
    global _bar_source
    if _bar_source is None:
        _bar_source = CachedBarSource(LoaderBarSource())
    return _bar_source


def set_bar_source(source: Optional[BarSource]) -> None:
    global _bar_source
    _bar_source = source
