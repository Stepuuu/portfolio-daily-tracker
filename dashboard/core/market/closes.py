"""Unadjusted daily prices of a stock or an index, for comparing the portfolio's own figures with the market.

``daily_closes(ticker, start, end)`` -> ``Closes``. It never raises for a provider: without prices ``frame`` is
``None`` and ``reason`` says why and when that was tried. It writes nothing in the portfolio or backtest directories:
the bars live in this process's memory only (``backtesting``'s ``BarRepository`` would write ``backtesting.db`` from a
GET and mix these unadjusted bars into the backtests' data). The yfinance library keeps a small cache of its own in the
user's cache directory (``~/.cache/py-yfinance``: time zones and cookies, no prices).

* Only sessions that are over are returned, so a value never changes under the same date. Bars are kept until the
  market's next session is final (``bar_final_at``), and asked for again after ``RETRY_SECONDS`` while the latest one
  is missing at the provider.
* One request per ticker is on its way at a time; other callers wait for it. Each provider function runs in its own
  ``IsolatedCalls`` with ``TIMEOUT``; when all its slots are taken a call waits ``BUSY_WAIT`` seconds for one. A failure
  is remembered for ``FAILED_SECONDS``, a busy provider is not. When a refresh fails, the earlier bars are returned and
  ``note`` says so.
* When earlier days are asked for than the kept bars cover and the provider fails, the days nobody could read are never
  called days without bars: ``missing_before`` names the first day that is covered (``note`` says it in words), and a
  range wholly before it has the failure as its ``reason``.
* Providers: ``DataLoader.get_daily(adjust='')`` for the mainland (Tencent, then Eastmoney) and for every index, the loader's own
  Yahoo function for the stocks of New York and Hong Kong, and ``get_daily`` again when Yahoo fails for a Hong Kong stock.
* Prices are as traded, so a dividend or a split shows as a gap (``gaps``: suspected dates). Yahoo's are already
  divided by later splits: ``split_adjusted``; a trade made before a split does not lie in that day's range there.
* Demo mode: ``demo_bars``, with ``demo`` set.
"""
from __future__ import annotations

import logging
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, replace
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Callable, Dict, List, Optional, Tuple

from core.isolated_call import BUSY_TEXT, RESTART_TEXT, CallBusy, CallRestartRequired, CallTimeout, IsolatedCalls
from core.provider_errors import ERR_TIMEOUT, log_failure
from core.texts import msg

from .calendar import SHANGHAI, SessionClock
from .instruments import Instrument, InstrumentError, parse
from .runtime import fake_requested

logger = logging.getLogger(__name__)

TIMEOUT = 20.0               # seconds one provider may take
RETRY_SECONDS = 600.0        # the provider did not have the latest session yet
FAILED_SECONDS = 60.0
BUSY_WAIT = 15.0             # many tickers asked at once: how long one waits for a free slot
_KEPT = 64                   # tickers kept in memory
PRICES = ('open', 'high', 'low', 'close')

YAHOO, TENCENT = 'yfinance', 'tencent.newfqkline'
SOURCE_NAMES = {
    'akshare.stock_zh_a_hist': msg('东方财富'), 'akshare.fund_etf_hist_em': msg('东方财富'), 'akshare.index_zh_a_hist': msg('东方财富'),
    'akshare.stock_hk_hist': msg('东方财富'), 'akshare.stock_zh_a_hist_tx': msg('腾讯财经'), TENCENT: msg('腾讯财经'),
    YAHOO: msg('雅虎财经'), 'yfinance.unsplit': msg('雅虎财经'), 'sina.us_daily': msg('新浪财经'), 'csindex.perf': msg('中证指数公司'),
}
INDEX_NAMES = {'IDX:000300': msg('沪深300'), 'IDX:HSI': msg('恒生指数'), 'IDX:SPX': msg('标普500')}

NOTE_RAW = msg('不复权价格：分红、送转或拆股当天会跳空')
NOTE_YAHOO = msg('收盘价已按拆股折算，未按分红调整')
NOTE_INDEX = msg('指数点位，不含分红')
NOTE_DEMO = msg('演示用的虚构日线，不是真实行情')
DEMO_UNKNOWN = msg('演示数据里没有这个代码的行情')
UNKNOWN_CODE = msg('代码无法识别，写法如 SHA:600519、HKG:00700、NASDAQ:AAPL 或 IDX:000300')


@dataclass(frozen=True)
class Closes:
    frame: Optional[Any]             # DataFrame: open, high, low, close (float), oldest first, a DatetimeIndex; never empty
    source: Optional[str]            # in Chinese, to show
    fetched_at: Optional[str]        # Shanghai time
    last_date: Optional[str]         # the last bar of ``frame``
    gaps: Tuple[str, ...]            # days whose jump looks like a dividend or a split
    note: Optional[str]
    demo: bool
    reason: Optional[str]            # why ``frame`` is None
    split_adjusted: bool = False     # prices before a split are already divided by it
    missing_before: Optional[str] = None     # the days before this one were asked for, but could not be read

    def on(self, day) -> Optional[Tuple[str, Decimal]]:
        """``(date, close)`` of ``day`` (a date or ``YYYY-MM-DD``), or of the last bar before it; ``None`` when there is
        none. After the last bar it is still that bar: compare with ``last_date``."""
        if self.frame is None:
            return None
        position = self.frame.index.searchsorted(_stamp(day), side='right') - 1
        if position < 0:
            return None
        return self.frame.index[position].strftime('%Y-%m-%d'), Decimal(repr(float(self.frame['close'].iloc[position])))


@dataclass(frozen=True)
class _Kept:
    since: date                      # bars were asked for from this day on
    expected: date                   # the last session that was over then
    result: Closes                   # the whole frame
    read: float                      # monotonic


@dataclass(frozen=True)
class _Failed:
    since: date
    reason: str
    until: float


_lock = threading.Lock()
_kept: 'OrderedDict[str, _Kept]' = OrderedDict()
_failed: Dict[str, _Failed] = {}
_on_the_way: Dict[str, threading.Event] = {}
_pools: Dict[str, IsolatedCalls] = {}


def index_name(ticker: str) -> str:
    """The index's name to show; in demo mode it says that the series is invented."""
    name = INDEX_NAMES.get(ticker, ticker)
    return msg('{name}（虚构）', name=name) if fake_requested() else name


def forget() -> None:
    """Drop everything kept in memory (tests)."""
    with _lock:
        _kept.clear()
        _failed.clear()
        _pools.clear()


def daily_closes(ticker: str, start=None, end=None, *, clock: Optional[SessionClock] = None) -> Closes:
    """Daily prices of ``ticker`` in ``[start, end]`` (dates or ``YYYY-MM-DD``; by default from last year's first day to
    the last session that is over). It may wait for a provider: call it in a worker thread."""
    try:
        instrument = parse(ticker)
    except InstrumentError:
        return _without(UNKNOWN_CODE)
    first, last = _date(start), _date(end)
    if fake_requested():
        return _demo(instrument, first, last)
    clock = clock or SessionClock()
    routes = _routes(instrument)
    if not routes:
        return _without(msg('{ticker} 没有可用的日线来源', ticker=instrument.ticker))
    expected = _last_over(clock, instrument.market)
    # A whole number of years, so that other ranges find the same bars.
    since = date(min((first or expected).year, expected.year - 1), 1, 1)
    whole, missing = _whole(instrument, routes, since, expected, clock)
    return _part(whole, instrument.ticker, first, last, missing)


# -- the bars kept in memory -------------------------------------------------------------------------

# A whole answer: the bars, and when they start later than asked because the provider failed, (their first day asked
# for, that failure).
_Whole = Tuple[Closes, Optional[Tuple[date, str]]]


def _whole(instrument: Instrument, routes, since: date, expected: date, clock: SessionClock) -> _Whole:
    key = instrument.ticker
    deadline = time.monotonic() + (TIMEOUT + BUSY_WAIT) * len(routes) + 5
    while True:
        with _lock:
            ready = _ready(key, since, expected)
            if ready is not None:
                return ready
            running = _on_the_way.get(key)
            if running is None:
                mine = _on_the_way[key] = threading.Event()
                break
        if not running.wait(max(deadline - time.monotonic(), 0)):
            return _without(_tried(BUSY_TEXT, clock)), None
    try:
        return _fetch(instrument, routes, since, expected, clock)
    finally:
        with _lock:
            _on_the_way.pop(key, None)
        mine.set()


def _ready(key: str, since: date, expected: date) -> Optional[_Whole]:
    """What is in memory and still good (call with the lock held)."""
    now = time.monotonic()
    kept, failed = _kept.get(key), _failed.get(key)
    if kept is not None and kept.since <= since:
        complete = kept.result.last_date is not None and kept.result.last_date >= expected.isoformat()
        if kept.expected >= expected and (complete or now - kept.read < RETRY_SECONDS):
            _kept.move_to_end(key)
            return kept.result, None
    if failed is not None and now < failed.until and failed.since <= since:
        return _older(kept, failed.reason, since)
    return None


def _older(kept: Optional[_Kept], reason: str, since: date) -> _Whole:
    """What is left when the provider failed: the earlier bars, or the reason."""
    if kept is None:
        return _without(reason), None
    note = msg('最近一次更新没有成功（{reason}），以下是 {fetched_at} 取得的日线', reason=reason,
               fetched_at=kept.result.fetched_at[:16].replace("T", " "))
    return replace(kept.result, note=_notes(kept.result.note, note)), (kept.since, reason) if kept.since > since else None


def _notes(*notes: Optional[str]) -> str:
    return msg('；').join(filter(None, notes))


def _called(provider: str, work: Callable[[], Any]) -> Any:
    """``work()`` in the provider's own pool, waiting a while for a free slot when many tickers are asked at once."""
    pool, deadline = _pool(provider), time.monotonic() + BUSY_WAIT
    while True:
        try:
            return pool.call(work, TIMEOUT)
        except CallRestartRequired:
            raise
        except CallBusy:
            if time.monotonic() >= deadline:
                raise
        time.sleep(0.1)


def _fetch(instrument: Instrument, routes, since: date, expected: date, clock: SessionClock) -> _Whole:
    key, reasons, busy = instrument.ticker, [], 0
    for provider, call in routes:
        try:
            frame = _called(provider, lambda: call(since.isoformat(), expected.isoformat()))
            result = _cleaned(instrument, frame, provider, expected, clock)
        except CallTimeout:
            reasons.append(msg('{source_names}：{err_timeout}', source_names=SOURCE_NAMES[provider],
                               err_timeout=ERR_TIMEOUT))
        except CallRestartRequired:
            reasons.append(msg('{source_names}：{restart_text}', source_names=SOURCE_NAMES[provider],
                               restart_text=RESTART_TEXT))
        except CallBusy:
            busy += 1
            reasons.append(msg('{source_names}：{busy_text}', source_names=SOURCE_NAMES[provider], busy_text=BUSY_TEXT))
        except Exception as exc:               # whatever a provider library raises
            reasons.append(msg('{source_names}：{log_failure}', source_names=SOURCE_NAMES[provider],
                               log_failure=log_failure(logger, "closes " + provider, exc)))
        else:
            with _lock:
                _failed.pop(key, None)
                _kept[key] = _Kept(since, expected, result, time.monotonic())
                _kept.move_to_end(key)
                while len(_kept) > _KEPT:
                    _kept.popitem(last=False)
            return result, None
    reason = _tried(msg('；').join(reasons), clock)
    with _lock:
        now = time.monotonic()
        for old in [name for name, entry in _failed.items() if entry.until <= now]:
            del _failed[old]
        if busy < len(routes):               # nobody was asked: the next call may try at once
            _failed[key] = _Failed(since, reason, now + FAILED_SECONDS)
        return _older(_kept.get(key), reason, since)


def _pool(provider: str) -> IsolatedCalls:
    with _lock:
        if provider not in _pools:
            _pools[provider] = IsolatedCalls(f'closes {provider}')
        return _pools[provider]


# -- providers ---------------------------------------------------------------------------------------

def _loader():
    from backtesting.data.loader import DataLoader      # imported here: pandas and the backtest package
    return DataLoader()


def _routes(instrument: Instrument) -> List[Tuple[str, Callable[[str, str], Any]]]:
    """``[(provider, call(start, end) -> frame)]`` in the order to try them; ``[]`` for a code nobody knows."""
    from backtesting.data.symbols import SymbolError, resolve
    ticker, yahoo = instrument.ticker, instrument.yahoo_symbol
    if yahoo is None:
        return []

    def routed(start: str, end: str):
        return _loader().get_daily(ticker, start, end, adjust='')

    def from_yahoo(start: str, end: str):
        loader = _loader()
        frame = loader._fetch_yahoo_daily(yahoo, start, end, '')
        # For hours after a session Yahoo may list it without its close: that day has no bar yet.
        if frame.iloc[-1][list(PRICES)].isna().any():
            frame = frame.iloc[:-1]
        frame = loader._standardize(frame)
        frame.attrs['source'] = YAHOO
        return frame

    if instrument.kind != 'index' and instrument.market == 'HK':
        return [(YAHOO, from_yahoo), (TENCENT, routed)]
    try:
        provider = resolve(ticker).provider
    except SymbolError:
        return []
    if provider == YAHOO:
        return [(YAHOO, from_yahoo)]
    return [(provider if instrument.kind == 'index' else TENCENT, routed)]           # whom the loader asks first


def _cleaned(instrument: Instrument, frame, provider: str, expected: date, clock: SessionClock) -> Closes:
    """The provider's bars of finished sessions, prices to four decimals (Yahoo's are 32-bit floats)."""
    from backtesting.data.quality import scan_corporate_action_gaps
    provider = frame.attrs.get('source') or provider
    bars = frame.loc[:_stamp(expected), list(PRICES)].astype(float).round(4)
    if bars.empty:
        raise ValueError('no finished session')
    bars.index = bars.index.normalize().rename('date')
    bars.attrs = {}
    index = instrument.kind == 'index'
    adjusted = provider == YAHOO and not index
    gaps = () if index else tuple(event.date for event in scan_corporate_action_gaps(bars, symbol=instrument.ticker))
    return Closes(frame=bars, source=SOURCE_NAMES.get(provider, provider), fetched_at=_text(clock.now()),
                  last_date=bars.index[-1].strftime('%Y-%m-%d'), gaps=gaps,
                  note=NOTE_INDEX if index else NOTE_YAHOO if adjusted else NOTE_RAW, demo=False, reason=None,
                  split_adjusted=adjusted)


# -- demo mode ---------------------------------------------------------------------------------------

def _demo(instrument: Instrument, first: Optional[date], last: Optional[date]) -> Closes:
    from backtesting.data.quality import scan_corporate_action_gaps
    from core.ledger import portfolio_directory
    from .demo_bars import SOURCE, demo_bars
    from .sources_fake import FakeQuoteSource
    source = FakeQuoteSource(portfolio_directory())
    if not source.path.is_file():
        return replace(_without(DEMO_UNKNOWN), demo=True)
    clock = SessionClock(source.now)
    expected = _last_over(clock, instrument.market)
    since = first or date(expected.year - 1, 1, 1)
    bars = demo_bars(instrument.ticker, end=expected)[list(PRICES)]
    if bars.empty:
        return replace(_without(DEMO_UNKNOWN), demo=True)
    bars = bars.loc[_stamp(date(min(since.year, expected.year - 1), 1, 1)):]
    gaps = () if instrument.kind == 'index' else tuple(
        event.date for event in scan_corporate_action_gaps(bars, symbol=instrument.ticker))
    whole = Closes(frame=bars, source=SOURCE, fetched_at=_text(clock.now()), last_date=None, gaps=gaps, note=NOTE_DEMO,
                   demo=True, reason=None)
    return _part(whole, instrument.ticker, first, last)


# -- small helpers -----------------------------------------------------------------------------------

def _last_over(clock: SessionClock, market: str) -> date:
    """The market's last session whose daily bar is final, with the providers' own delay."""
    from backtesting.data.store import bar_final_at
    day, now = clock.session_of(market), clock.now()
    while bar_final_at(day, market) > now:
        day = clock.previous_trading_day(market, day)
    return day


def _part(whole: Closes, ticker: str, first: Optional[date], last: Optional[date],
          missing: Optional[Tuple[date, str]] = None) -> Closes:
    """The bars of ``[first, last]``: the caller's own copy. ``missing``: ``(first day covered, why not earlier)``."""
    if whole.frame is None:
        return whole
    unread = missing is not None and first is not None and first < missing[0]
    if unread:
        covered = missing[0].isoformat()
        whole = replace(whole, missing_before=covered, note=_notes(whole.note, msg('{covered} 之前的日线这次没有取到',
                                                                                   covered=covered)))
    low, high = _stamp(first) if first else None, _stamp(last) if last else None
    frame = whole.frame.loc[low:high].copy()
    if frame.empty:
        if unread:                             # not "no bars": nobody could look
            return replace(_without(missing[1]), missing_before=whole.missing_before)
        between = msg('{first} 至 {last}', first=first or msg('最早'), last=last or whole.last_date or msg('最近'))
        return replace(whole, frame=None, last_date=None, gaps=(), reason=msg('{ticker} 在 {between} 没有日线',
                                                                              ticker=ticker, between=between))
    since, until = frame.index[0].strftime('%Y-%m-%d'), frame.index[-1].strftime('%Y-%m-%d')
    return replace(whole, frame=frame, last_date=until, gaps=tuple(day for day in whole.gaps if since <= day <= until))


def _without(reason: str) -> Closes:
    return Closes(frame=None, source=None, fetched_at=None, last_date=None, gaps=(), note=None, demo=False, reason=reason)


def _tried(what: str, clock: SessionClock) -> str:
    return msg('{what}（{clock} 尝试）', what=what, clock=f'{clock.now().astimezone(SHANGHAI):%Y-%m-%d %H:%M}')


def _text(moment: datetime) -> str:
    return moment.astimezone(SHANGHAI).isoformat(timespec='seconds')


def _date(value) -> Optional[date]:
    if value is None or isinstance(value, date) and not isinstance(value, datetime):
        return value
    return value.date() if isinstance(value, datetime) else date.fromisoformat(value)


def _stamp(day):
    import pandas as pd
    return pd.Timestamp(day)
