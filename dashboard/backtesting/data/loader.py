"""
数据加载器 - 从多种数据源获取历史 K 线, 以及分红、拆合股和配股
灵感: qlib 的数据获取模块 + RQAlpha 的 bundle 思路

Two things are fetched, never a third: the prices as they were traded, and what was paid out or changed on each ex-date
(``backtesting.data.actions``). 前复权 and 后复权 are worked out here from the two; no source's own adjusted prices are used as
prices, because Tencent's and Eastmoney's subtract the dividends instead of scaling, which makes every return wrong.

代码先用 backtesting.data.symbols.resolve() 统一成规范键. 所有来源输出同一套列 (date/open/high/low/close/volume/amount, 另有
turnover 等), 成交量一律换算成"股/份", 成交额为当地货币元 (券商的成交量占比上限按股计算).

| 标的                 | 不复权 K 线, 依次询问                          | 分红、拆合股、配股                              | 第二来源 (核对)      |
|----------------------|------------------------------------------------|-------------------------------------------------|----------------------|
| 沪深股票             | 腾讯; 东方财富 (akshare.stock_zh_a_hist)       | 腾讯的除权说明 + 新浪除权价 + 东方财富配股、分红、股本变动表; 破产重整看公司公告的表 (notices.py) | 新浪日线 (1970 天) |
| 场内基金             | 腾讯; 东方财富 (akshare.fund_etf_hist_em)      | 新浪 + 东方财富基金页; 不一致时从腾讯前复权推算 | 新浪日线             |
| 港股                 | 腾讯; 东方财富 (akshare.stock_hk_hist)         | 新浪 + 东方财富 + 腾讯说明; 分拆看 spin_offs.py | 无                   |
| 美股                 | 新浪; 缺的日子、换交易所以前和备用: 腾讯       | 东方财富 + 腾讯说明; 拆股看新浪; 分拆看公司公告的表 (spin_offs.py) | 腾讯 (2018 年起) |
| A 股指数 IDX:000300  | 东方财富 (akshare.index_zh_a_hist); 腾讯       | 无                                              | 无                   |
| 港美指数             | 标普500、恒指、恒生科技: 腾讯; 纳指、道指: 新浪; 另一家备用 (恒指没有) | 无                              | 无                   |
| 全收益指数           | 中证指数公司 IDX:H00300                        | 无                                              | 无                   |

The table of capital changes is asked for only when the period has bonus shares, rights, an ex-day without words, or a day that opened
outside its limits without an event. A money market
fund that pays its income in units (MONEY_FUNDS) has no return in its price: the events say so, with the income it published.

Yahoo is not asked (sources.YAHOO_ASKED says why). While it was, it gave a sight of all spin-offs, a check of Hong Kong's rights and
shares in kind, Hong Kong's second prices and the S&P 500 with dividends (symbols.WITHOUT_SOURCE). All this code still knows what to do with its answers.

Time: every source gets a few seconds (``*_LIMIT``), the sources of the events are asked at the same time, so
that a chart (30 s) and the comparison index (20 s) are answered, or refused, in time.

东方财富断开连接后 (短时间内请求过多, 继续请求会延长限流), 有别的来源的请求在一段暂停 (EastmoneyPause) 里先问别的来源: 30 秒, 之后每次
再断开加倍, 最长 10 分钟; 它一有回应就恢复. 别的来源也失败时, 东方财富作为最后的办法再问一次. 它也可能接受连接却一直不回答:
最多等 EASTMONEY_LIMIT 秒. 超时与断开连接一样开始一段暂停.

akshare 1.20 的指数日线接口先下载东方财富的全部指数清单 (约 20 页, 页间有停顿, 同时来的请求各下载一遍), 只为查出
指数属于哪个交易所. 上证 000 段和深证 399 段的交易所由代码就能确定, 这里直接请求一次日线 (_eastmoney_index).

A 股指数的备用数据源原来是新浪 (akshare.index_zh_daily_sina). 它的回答要在 V8 引擎 (py_mini_racer) 里运行网页脚本才能
解开, 多个线程同时用时会让整个进程崩溃, 所以改为腾讯 (JSON). 这里调用的接口都不需要脚本引擎
(tests/test_no_js_engine.py). 以前从新浪取得并存进缓存的指数日线照常可用, 来源仍写着原来的名称.
"""
import logging
import re
import threading
from collections import OrderedDict
from concurrent.futures import Future
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, List, NamedTuple, Optional, Tuple
import numpy as np
import pandas as pd
from backtesting.contracts import ActionsUnavailable, InstrumentFacts, NoBars
from backtesting.data import actions as events
from backtesting.data import checks, instruments, notices, sources, spin_offs
from backtesting.data.actions import Actions, Note
from backtesting.data.quality import SUPPORTED_ADJUSTMENTS, DataQualityError, require_valid_daily_bars
from backtesting.data.sources import EASTMONEY, SINA, YAHOO, YahooChart
from backtesting.data.symbols import (
    ABROAD, ETF, INDEX, PROVIDER_A_INDEX, PROVIDER_A_STOCK, PROVIDER_CSI, PROVIDER_ETF, PROVIDER_HK, PROVIDER_SINA_US, PROVIDER_TENCENT, PROVIDER_YAHOO,
    Symbol, is_benchmark, resolve,
)
from core.isolated_call import CallBusy, CallTimeout, IsolatedCalls
from core.market import polite, tencent_bars
from core.market.names import lasting
from core.provider_errors import ERR_CONNECTION, ERR_TIMEOUT, classify, log_failure
from core.texts import msg

logger = logging.getLogger(__name__)

# akshare 1.20 renamed its Eastmoney daily-bar functions (same parameters, columns and units). The
# names on the left stay the source ids of cached bars (symbols.PROVIDER_*); either name is called.
AKSHARE_RENAMED = {
    "stock_zh_a_hist": "stock_zh_a_hist_em",
    "index_zh_a_hist": "index_zh_hist_em",
    "stock_hk_hist": "stock_hk_hist_em",
}


PROVIDER_YAHOO_RAW = "yfinance.unsplit"        # Yahoo's US bars with every later split undone: the traded prices
EASTMONEY_PROVIDERS = frozenset({PROVIDER_A_STOCK, PROVIDER_ETF, PROVIDER_A_INDEX, PROVIDER_HK})
#: Who is asked for the bars, in this order (US stocks: Yahoo and Tencent at the same time).
RAW_PROVIDERS = {
    PROVIDER_A_STOCK: (PROVIDER_TENCENT, PROVIDER_A_STOCK), PROVIDER_ETF: (PROVIDER_TENCENT, PROVIDER_ETF),
    PROVIDER_HK: (PROVIDER_TENCENT, PROVIDER_HK), PROVIDER_A_INDEX: (PROVIDER_A_INDEX, PROVIDER_TENCENT),
}

#: Days on which the exchanges of the US were closed (a holiday, the storm of 2012) and a source has a bar of an index all the same.
US_SHUT = pd.DatetimeIndex(["2009-09-07", "2012-10-29", "2012-10-30", "2016-11-24"])

EASTMONEY_LIMIT = 8.0            # seconds one Eastmoney request may take
EASTMONEY_KLINE = "https://push2his.eastmoney.com/api/qt/stock/kline/get"
_EASTMONEY_CALLS = IsolatedCalls("eastmoney daily bars", max_threads=16)
TENCENT_LIMIT = 8.0              # seconds for all pages of one series
_TENCENT_CALLS = IsolatedCalls("tencent bars", max_threads=16)
US_LIMIT = 14.0                  # seconds for the bars of a US stock, forty years in one answer
YAHOO_LIMIT = 14.0               # seconds for Yahoo's bars and events: it is reached through a proxy
EVENTS_LIMIT = 10.0              # seconds for all sources of the events, asked at the same time
SECOND_LIMIT = 8.0               # seconds for the bars another source is compared with

YAHOO_RECENT = pd.Timedelta(days=14)     # a longer holiday than any market's: within it a session may still be missing
US_EXCHANGES = (".N", ".OQ", ".AM")      # how Tencent ends the codes of New York, Nasdaq and the smaller exchanges
MOVED_WITHIN = pd.Timedelta(days=10)     # the last day at one exchange and the first at the next
OTHER_LINE = 0.25                        # of the volume: a thinner row of the day is another line of the stock (when issued)
#: Of two equal days the one whose bar a document proves. 2012-02-23: Sina has the bars of that day also on 2012-02-22 for the stocks of Nasdaq
#: (AAPL, NVDA, TSLA, ASML; not KO or SPY). Apple closed at 513.04 on 2012-02-22, says https://www.sec.gov/Archives/edgar/data/0001114446/000111444612002159/stp394730f_1fwp.htm, and both bars have 516.39.
PROVEN_DAYS = frozenset({"2012-02-23"})
REPEATS_WITHIN = 10                      # bars: a US bar that is one of so many before it in all five numbers was copied
US_TENCENT_FROM = "2018-01-01"           # before it Tencent's US bars have holes and wrong prices
QFQ_MAY_LACK = 0.02                      # of a fund's days, when its events are read out of Tencent's adjusted prices
OUT_OF_STEP = 0.02                       # Yahoo's closes and its list of splits do not belong together (the day of a split)

#: Exchange-traded money market funds. Shanghai: 511600-511999, Guide No. 4 of its business guides, allocation of code segments, third
#: revision of 2026 (2026-08-31), https://www.sse.com.cn/lawandrules/guide/stock/jyglywznylc/zn/c/c_20260831_10830435.shtml. Shenzhen has no
#: segment for them: the money market funds of its fund list on 2026-12-25, https://fund.szse.cn/marketdata/fundslist/index.html. A later one
#: is recognised by its name (货币).
MONEY_FUNDS = re.compile(r"SHA:511[6-9]\d\d|SHE:15900[135]")
MONEY_FUND_PAR = 0.01                    # of the price: so little do nearly all closes of a fund differ that pays its income in units

EVENTS_KEPT = timedelta(hours=24)        # how long events stay in memory for the charts,
EVENTS_KEPT_DOUBTFUL = timedelta(minutes=10)     # ... and when a source was silent
_ANSWERS_KEPT = timedelta(minutes=2)     # a loader uses one answer again (bars, then events, then the comparison)


class EastmoneyPause(polite.Pause):
    """How long Eastmoney is left alone after it dropped a connection. All its daily-bar functions share one server, so they
    share one pause."""


EASTMONEY_PAUSE = EastmoneyPause()        # DataLoader's: one for the process, a loader often lives for one request


def _connection_dropped(exc: BaseException) -> bool:
    """Eastmoney did not answer at all. An answer that cannot be used (no rows, a page instead of JSON) does not count:
    it came at once, so the next request may well ask again, and the other source has already answered this one."""
    return classify(exc) in (ERR_CONNECTION, ERR_TIMEOUT)


def _in_time(work: Callable[[], Any], limit: float, calls: IsolatedCalls = _EASTMONEY_CALLS, name: str = "东方财富") -> Any:
    """``work()``, given up after ``limit`` seconds: akshare itself waits up to a minute for each piece of an answer."""
    try:
        return calls.call(work, limit)
    except CallTimeout:
        raise TimeoutError(f"{name} {limit:g} 秒内没有回答") from None
    except CallBusy:
        raise TimeoutError(f"{name}此前的请求仍未返回") from None


def _eastmoney_market(code: str) -> Optional[int]:
    """Eastmoney's number for the exchange of a mainland index; ``None`` when the code does not tell."""
    return 0 if code.startswith("399") else 1 if code.startswith("000") else None


def _eastmoney_index(symbol: str, period: str, start_date: str, end_date: str) -> pd.DataFrame:
    """An index's daily bars in one request, in akshare's columns (see the module's docstring)."""
    import requests
    fields = {"f51": "日期", "f52": "开盘", "f53": "收盘", "f54": "最高", "f55": "最低", "f56": "成交量", "f57": "成交额",
              "f58": "振幅", "f59": "涨跌幅", "f60": "涨跌额", "f61": "换手率"}
    answer = requests.get(EASTMONEY_KLINE, timeout=(5, EASTMONEY_LIMIT), params={
        "secid": f"{_eastmoney_market(symbol)}.{symbol}", "klt": {"daily": "101"}[period], "fqt": "0",
        "beg": start_date, "end": end_date, "fields1": "f1,f2,f3,f4,f5,f6", "fields2": ",".join(fields),
        "ut": "7eea3edcaed734bea9cbfc24409ed989"})               # the web page's own constant, as akshare sends it
    answer.raise_for_status()
    lines = (answer.json().get("data") or {}).get("klines") or []
    frame = pd.DataFrame([line.split(",") for line in lines], columns=list(fields.values()))
    for name in frame.columns[1:]:
        frame[name] = pd.to_numeric(frame[name], errors="coerce")
    return frame


# Eastmoney (akshare *_hist) column names -> ours. Unmapped columns are kept as is.
EM_COLUMNS = {
    "日期": "date",
    "开盘": "open",
    "最高": "high",
    "最低": "low",
    "收盘": "close",
    "成交量": "volume",
    "成交额": "amount",
    "涨跌幅": "pct_change",
    "涨跌额": "change",
    "换手率": "turnover",
}


@dataclass
class _Fetched:
    """Traded bars as one source answered them, with what else it said about the same days."""
    frame: pd.DataFrame                                    # date, open, high, low, close, volume, amount ... not standardised yet
    source: str
    texts: Optional[Dict[str, events.Text]] = None         # Tencent's words on the ex-dates; None when somebody else answered
    listed: Optional[str] = None                           # the first bar is the first day of trading
    name: str = ""                                         # what Tencent calls it
    earlier: Optional[Tuple[str, str]] = None              # (day, source): the bars up to this day are of another source than ``source``
    repeated: Optional[Dict[str, Any]] = None              # US bars that only repeated an earlier one: _named


class _Kept(NamedTuple):
    actions: Actions
    first: str                           # asked for from this day on,
    last: str                            # ... up to this bar
    at: datetime


class _Memory:
    """The events of the tickers looked at last, for the charts: a chart never opens the store."""

    def __init__(self, most: int = 256):
        self._lock, self._kept, self._most = threading.Lock(), OrderedDict(), most

    def get(self, ticker: str, first: str, now: datetime) -> Optional[_Kept]:
        with self._lock:
            kept = self._kept.get(ticker)
        if kept is None or kept.first > first:
            return None
        good = EVENTS_KEPT_DOUBTFUL if kept.actions.silent else EVENTS_KEPT
        return kept if timedelta(0) <= now - kept.at < good else None

    def put(self, ticker: str, kept: _Kept) -> None:
        with self._lock:
            self._kept[ticker] = kept
            self._kept.move_to_end(ticker)
            while len(self._kept) > self._most:
                self._kept.popitem(last=False)

    def drop(self, ticker: str) -> None:
        with self._lock:
            self._kept.pop(ticker, None)

    def clear(self) -> None:
        with self._lock:
            self._kept.clear()


EVENTS_MEMORY = _Memory()                 # one for the process, as the pause


class DataLoader:
    """
    数据加载器

    类似 qlib 的 DataHandler 思路,统一数据获取接口.
    """

    eastmoney_pause = EASTMONEY_PAUSE
    events_memory = EVENTS_MEMORY

    def __init_subclass__(cls, **kwargs):
        """A subclass replaces provider calls, so what its Eastmoney did, or its events, say nothing about the real ones."""
        super().__init_subclass__(**kwargs)
        cls.eastmoney_pause, cls.events_memory = EastmoneyPause(), _Memory()

    def __init__(self, source: str = "akshare", now: Optional[Callable[[], Any]] = None):
        """
        Args:
            source: 数据源, 支持 "akshare" / "csv"
            now:    clock that stamps each fetch (attrs["fetched_at"]) and decides
                    which bars were final when fetched (default: the current time)
        """
        self.source = source
        self._now = now
        self._cache: Dict[str, pd.DataFrame] = {}
        self._texts: Dict[str, Optional[Dict[str, events.Text]]] = {}
        self._answers: Dict[tuple, Tuple[datetime, Future]] = {}
        self._yahoo_out_of_step: set = set()               # tickers whose Yahoo is not used by this loader
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ #
    #  公开 API
    # ------------------------------------------------------------------ #

    def get_daily(
        self,
        symbol: str,
        start_date: str,
        end_date: str,
        adjust: str = "qfq",  # 前复权
    ) -> pd.DataFrame:
        """
        获取日 K 线数据.

        symbol 可以是 backtesting.data.symbols 接受的任意写法 (600519、SHE:000001、
        ETF:510300、IDX:000300、0700.HK、AAPL ...); 无法识别时抛出 SymbolError.
        返回 DataFrame, 列: date/open/high/low/close/volume/amount
        index 为 pd.DatetimeIndex; volume 单位为股 (attrs["volume_unit"]),
        attrs["source"] 为实际调用的接口, attrs["fetched_at"] 为下载时间 (ISO 8601).

        adjust "" gives the prices as traded, in every market. "qfq" and "hfq" are worked out from them and the
        corporate actions (contracts.adjust_frame): 前复权 leaves the last bar as traded, 后复权 the first one of the
        range asked for. Such a frame also has attrs["adjust"] and attrs["factor_sources"]. ActionsUnavailable when the
        actions cannot be fetched; an index has none and is never adjusted.

        A downloaded frame is kept for the same request only when every bar in it
        was final when it was fetched: a frame with today's bar before the market's
        close is final (DataStore.last_complete_day) is fetched again next time, so a
        loader kept across the close never hands back the morning's values.
        """
        if adjust not in SUPPORTED_ADJUSTMENTS:
            raise ValueError(f"adjust must be one of {sorted(SUPPORTED_ADJUSTMENTS)}, got {adjust!r}")
        if self.source == "csv":
            raise ValueError("CSV 模式请直接使用 DataLoader.from_csv()")
        if self.source != "akshare":
            raise ValueError(f"不支持的数据源: {self.source}")
        sym = resolve(symbol)
        if not adjust or not sym.adjustable:
            return self._raw(sym, start_date, end_date).copy()
        if self.events_memory.get(sym.ticker, start_date, self._clock()) is None:
            self._ask_for_events(sym, start_date)                # on their way while the bars are fetched
        raw = self._raw(sym, start_date, end_date)
        actions = self.get_actions(symbol, start_date, end_date)
        out = events.adjusted(raw, actions, adjust)
        out.attrs["factor_sources"] = [events.SOURCE_LABELS.get(name, name) for name in actions.answered]
        return out

    def get_actions(self, symbol: str, start_date: str, end_date: str) -> Actions:
        """What the instrument paid out or changed on each ex-date after the first bar of the range, up to its last bar.

        An empty list means that the sources answered and there was nothing. ActionsUnavailable when too few of them answered
        to know. ``Actions`` also names the sources and holds the notes for the check of the events."""
        sym = resolve(symbol)
        if not sym.adjustable:
            return Actions(fetched_at=self._clock().isoformat(timespec="seconds"))
        kept = self.events_memory.get(sym.ticker, start_date, self._clock())
        if kept is None:
            self._ask_for_events(sym, start_date)
        try:
            raw = self._raw(sym, start_date, end_date)
        except Exception as exc:                 # noqa: BLE001 (every provider raises its own)
            reason = log_failure(logger, f"[DataLoader] bars for the events of {sym.ticker}", exc)
            raise ActionsUnavailable(msg("没有取到 {ticker} 的分红和拆合股：日线{reason}。请稍后再试。", ticker=sym.ticker,
                                         reason=reason)) from exc
        first, last = (day.strftime("%Y-%m-%d") for day in (raw.index[0], raw.index[-1]))
        if kept is not None and kept.last >= last:
            return kept.actions.within(first, last)
        actions = self._actions(sym, raw, self._texts.get(self._key(sym, start_date, end_date)), start_date)
        actions.fetched_at = raw.attrs.get("fetched_at")
        self.events_memory.put(sym.ticker, _Kept(actions, start_date, last, self._clock()))
        return actions.within(first, last)

    def get_second_source(self, symbol: str, start_date: str, end_date: str, beside: Optional[str] = None) -> Optional[pd.DataFrame]:
        """Traded bars of the same instrument from another source than ``get_daily``'s, to compare with: open, high, low, close,
        volume, with attrs["source"] (of actions.SOURCE_LABELS) and attrs["compare"]: "level", or "steps" when only the change
        from day to day is comparable (Yahoo's Hong Kong prices are divided by later events). None when there is no other
        source. It may cover a part of the range only: Sina has the last 1,970 sessions of a mainland stock, Tencent's US bars are used
        from 2018 and not where ``get_daily`` has them from there. ``beside``: the source of the bars to compare, when it is not the usual one."""
        sym = resolve(symbol)
        if not sym.adjustable or events.second_source_of(sym.market) is None:
            return None
        how, compare = events.SECOND_SOURCES[sym.market], "steps" if sym.market == "HK" else "level"
        if sym.market == "US" and beside == PROVIDER_TENCENT:
            how, frame = SINA, polite.Together({SINA: lambda: self._sina_us(sym)}, US_LIMIT).of(SINA)
            if frame is None:
                return None
        elif sym.market == "US":
            raw = self._raw(sym, start_date, end_date)
            if raw.attrs["source"] == PROVIDER_TENCENT:
                return None                      # the first source is silent: nobody is left to compare with
            since = max(start_date, US_TENCENT_FROM)
            rows = self._tencent_rows(sym, since, end_date).rows
            frame = _table(rows).set_index("date")
            ours = raw.loc[pd.Timestamp(since):]
            if len(ours) and (frame.empty or frame.index[0] > ours.index[0] + MOVED_WITHIN):       # it moved, or its code has two lines
                every = [frame, *(_table(found).set_index("date") for found in self._elsewhere(sym, since, end_date)[0])]
                frame = pd.concat(every).sort_values("volume").loc[lambda table: ~table.index.duplicated(keep="last")].sort_index()
            volume = ours["volume"].reindex(frame.index)
            frame = frame[~(frame["volume"] < OTHER_LINE * volume)]
            if "earlier" in raw.attrs:           # these bars are Tencent's already
                frame = frame[frame.index > raw.attrs["earlier"][0]]
        elif sym.market == "HK":
            bars = self._yahoo(sym, start_date).bars
            frame = bars[bars["volume"] > 0].dropna()
        else:
            work = lambda: sources.sina_bars(_tencent_symbol(sym))        # noqa: E731
            frame = polite.Together({SINA: work}, SECOND_LIMIT).of(SINA)
        frame = frame.loc[pd.Timestamp(start_date):pd.Timestamp(end_date), ["open", "high", "low", "close", "volume"]].copy()
        frame.attrs.update(source=how, compare=compare)
        return frame

    def forget(self, symbol: str) -> None:
        """The next questions about this instrument go to the sources, whatever they answered a moment ago."""
        self.events_memory.drop(resolve(symbol).ticker)
        self._cache.clear()
        self._texts.clear()
        with self._lock:
            self._answers.clear()

    def refresh_facts(self, symbol: str, directory=None) -> None:
        """Bring the board lot of a Hong Kong stock up to date in ``directory`` (instruments.refresh_hk_lot)."""
        sym = resolve(symbol)
        if sym.market == "HK" and sym.kind != INDEX:
            instruments.refresh_hk_lot(sym.code, directory, self._clock())

    @staticmethod
    def _has_provisional_bars(symbol, df: pd.DataFrame, fetched) -> bool:
        """True when `df` has a bar dated after the last session that was final at `fetched`."""
        from backtesting.data.store import DataStore
        try:
            market = resolve(symbol).market
        except ValueError:
            market = None
        if df.empty or not isinstance(df.index, pd.DatetimeIndex):
            return False
        return bool((df.index.normalize() > DataStore.last_complete_day(fetched, market)).any())

    @classmethod
    def from_csv(cls, filepath: str, symbol: str = "custom") -> pd.DataFrame:
        """
        从 CSV 文件加载数据.

        CSV 需包含列: date, open, high, low, close, volume
        """
        df = pd.read_csv(filepath, parse_dates=["date"])
        df["symbol"] = symbol
        return cls(source="csv")._standardize(df)

    def get_index_components(self, index_code: str = "000300") -> List[str]:
        """
        获取指数成分股列表 (沪深300 / 中证500 等).
        返回: ["600519", "000858", ...]
        """
        try:
            import akshare as ak
            if index_code == "000300":
                df = ak.index_stock_cons_weight_csindex(symbol="000300")
                return df["成分券代码"].tolist()
            elif index_code == "000905":
                df = ak.index_stock_cons_weight_csindex(symbol="000905")
                return df["成分券代码"].tolist()
            else:
                logger.warning(f"不支持的指数 {index_code}, 返回空列表")
                return []
        except Exception as e:
            logger.error(f"获取成分股失败: {e}")
            return []

    # ------------------------------------------------------------------ #
    #  不复权 K 线
    # ------------------------------------------------------------------ #

    @staticmethod
    def _key(sym: Symbol, start_date: str, end_date: str) -> str:
        return f"{sym.ticker}_{start_date}_{end_date}"

    def _clock(self) -> datetime:
        from backtesting.data.store import _aware
        return _aware(self._now() if self._now is not None else None)

    def _raw(self, sym: Symbol, start_date: str, end_date: str) -> pd.DataFrame:
        """The traded bars of the range, checked; kept with their texts while every bar in them is final. Not a copy."""
        key = self._key(sym, start_date, end_date)
        if key in self._cache:
            return self._cache[key]
        fetched = self._now() if self._now is not None else datetime.now().astimezone()
        got = self._once(("raw", key), lambda: self._fetch_routed(sym, start_date, end_date))
        df = self._standardize(got.frame)
        stamp = fetched if isinstance(fetched, datetime) else pd.Timestamp(fetched).to_pydatetime()
        df.attrs.update(source=got.source, ticker=sym.ticker, volume_unit="shares", fetched_at=stamp.isoformat(timespec="seconds"))
        name = lasting(got.name, sym.ticker)               # without the exchange's mark of a day (XD, N)
        df.attrs.update({key: value for key, value in (("listed", got.listed), ("name", name), ("earlier", got.earlier), ("repeated", got.repeated)) if value})
        self._texts[key] = got.texts
        if not self._has_provisional_bars(sym, df, fetched):
            self._cache[key] = df
        return df

    def _once(self, key: tuple, work: Callable[[], Any]) -> Any:
        """``work()``, asked once in a while, also by two threads: bars, events and the comparison need the same answers. A failure
        is not kept."""
        now = self._clock()
        with self._lock:
            at, answer = self._answers.get(key, (None, None))
            mine = at is None or not timedelta(0) <= now - at < _ANSWERS_KEPT
            if mine:
                answer = Future()
                self._answers[key] = (now, answer)
        if mine:
            try:
                answer.set_result(work())
            except BaseException as exc:
                self._forget(key)
                answer.set_exception(exc)
        return answer.result()

    def _forget(self, key: tuple) -> None:
        with self._lock:
            self._answers.pop(key, None)

    def _fetch_routed(self, symbol, start_date: str, end_date: str) -> _Fetched:
        """The traded bars from the first source that answers. During the Eastmoney pause Eastmoney is asked last. If all fail,
        the error of the first one in the table is raised."""
        sym = resolve(symbol)
        if is_benchmark(sym):
            return self._fetch_benchmark(sym, start_date, end_date)
        if sym.market == "US" and sym.adjustable:
            return self._fetch_us(sym, start_date, end_date)
        if sym.kind == INDEX and sym.code in ABROAD:
            return self._fetch_index_abroad(sym, start_date, end_date)
        providers = list(RAW_PROVIDERS[sym.provider])
        if self.eastmoney_pause.active:
            providers.sort(key=lambda name: name in EASTMONEY_PROVIDERS)
        errors: Dict[str, Exception] = {}
        for source in providers:
            try:
                if source == PROVIDER_TENCENT:
                    got = self._fetch_tencent(sym, start_date, end_date)
                else:
                    got = _Fetched(_in_time(lambda: self._fetch_primary(sym, start_date, end_date), EASTMONEY_LIMIT), source)
            except Exception as exc:
                errors[source] = exc
                if source != PROVIDER_TENCENT and _connection_dropped(exc):
                    self.eastmoney_pause.dropped()
                logger.log(logging.ERROR if len(errors) == len(providers) else logging.WARNING,
                           f"数据源 {source} 获取 {sym.ticker} 失败: {type(exc).__name__}: {str(exc)[:300]}")
                continue
            if source != PROVIDER_TENCENT:
                self.eastmoney_pause.reset()
            if errors:
                logger.warning(f"{sym.ticker} 改用数据源 {source}")
            if sym.kind == INDEX:
                got.frame = _no_idle_days(got.frame)
            return got
        raise errors[RAW_PROVIDERS[sym.provider][0]]

    def _tencent_rows(self, sym: Symbol, start_date: str, end_date: str, adjust: str = "") -> tencent_bars.History:
        """Tencent's rows with volume in shares and money in whole units, within TENCENT_LIMIT. Of its adjusted prices, which only show the
        events, a bar that contradicts itself is left out: 510050 and 510880 have one in 2005 and 2008."""
        mainland = sym.market == "CN"
        lot = tencent_bars.LOT if mainland and not sym.code.startswith(("688", "689")) else 1
        unit = tencent_bars.AMOUNT_UNIT if sym.market != "US" else 1

        def work():
            return tencent_bars.daily_rows(_tencent_symbol(sym), _iso(start_date), _iso(end_date), adjust=adjust, lot=lot, unit=unit,
                                           lenient=sym.market == "US" or bool(adjust))
        return self._once(("tencent", sym.ticker, start_date, end_date, adjust),
                          lambda: _in_time(work, TENCENT_LIMIT, _TENCENT_CALLS, "腾讯财经"))

    def _fetch_tencent(self, sym: Symbol, start_date: str, end_date: str) -> _Fetched:
        if sym.kind == INDEX:
            bars = _in_time(lambda: tencent_bars.index_bars(sym.code, _iso(start_date), _iso(end_date)), TENCENT_LIMIT, _TENCENT_CALLS,
                            "腾讯财经")
            if not bars:
                raise NoBars(_nothing(PROVIDER_TENCENT, sym.ticker, start_date, end_date))
            frame = pd.DataFrame(bars, columns=["date", "open", "high", "low", "close", "volume", "amount"])
            return _Fetched(frame.astype({"date": "datetime64[ns]", "amount": float}), PROVIDER_TENCENT)
        history = self._tencent_rows(sym, start_date, end_date)
        # Hong Kong: a row without volume is a halt or a day the exchange was closed for a storm.
        rows = [row for row in history.rows if row.volume or sym.market != "HK"]
        if not rows:
            raise NoBars(_nothing(PROVIDER_TENCENT, sym.ticker, start_date, end_date))
        texts = events.hk_texts(rows) if sym.market == "HK" else events.a_texts(rows)
        return _Fetched(_table(rows), PROVIDER_TENCENT, texts, rows[0].day if history.whole else None, history.name)

    def _fetch_index_abroad(self, sym: Symbol, start_date: str, end_date: str) -> _Fetched:
        """An index of Hong Kong or the US from the first source that has it (symbols.ABROAD). A bar whose high or low does not hold its open
        or close is widened: of an index the closes count, and a missing day would leave a hole."""
        def tencent(code):
            rows = _in_time(lambda: tencent_bars.daily_rows(code, _iso(start_date), _iso(end_date), lenient=True, widen=True),
                            TENCENT_LIMIT, _TENCENT_CALLS, "腾讯财经").rows
            return _table(rows) if rows else None

        def sina(code):
            whole = polite.Together({SINA: lambda: self._once((sources.SINA_US, sym.ticker), lambda: sources.sina_us_bars(code))}, US_LIMIT).of(SINA)
            return None if whole is None else whole.loc[pd.Timestamp(start_date):pd.Timestamp(end_date)].reset_index()
        failure: Optional[Exception] = None
        for provider, code in ABROAD[sym.code]:
            try:
                frame = (tencent if provider == PROVIDER_TENCENT else sina)(code)
            except Exception as exc:                 # noqa: BLE001 - the next one is asked, and the first failure is told
                failure = failure or exc
                log_failure(logger, f"[DataLoader] {provider}, bars of {sym.ticker}", exc)
                continue
            if frame is not None and sym.market == "US":
                frame = frame[~frame["date"].isin(US_SHUT)]
            if frame is not None and len(frame):
                return _Fetched(_no_idle_days(frame.reset_index(drop=True)), provider)
        raise failure or NoBars(_nothing(sym.provider, sym.ticker, start_date, end_date))

    def _fetch_primary(self, sym, start_date: str, end_date: str) -> pd.DataFrame:
        """The traded bars from Eastmoney."""
        if sym.provider == PROVIDER_A_STOCK:
            return self._fetch_akshare_daily(sym.provider_symbol, start_date, end_date, "")
        if sym.provider == PROVIDER_ETF:
            return self._fetch_akshare_em("fund_etf_hist_em", sym.provider_symbol, start_date, end_date, adjust="", lots=True)
        if sym.provider == PROVIDER_A_INDEX:
            return self._fetch_akshare_em("index_zh_a_hist", sym.provider_symbol, start_date, end_date, lots=True)
        return self._fetch_akshare_em("stock_hk_hist", sym.provider_symbol, start_date, end_date, adjust="", lots=False)

    # -- United States ---------------------------------------------------

    def _yahoo(self, sym: Symbol, start_date: str) -> YahooChart:
        """Yahoo's bars and events from ``start_date`` up to now (a window that ended earlier would hide later splits)."""
        symbol = f"{int(sym.code):04d}.HK" if sym.market == "HK" else sym.provider_symbol
        return self._once(("yahoo", symbol, start_date), lambda: sources.yahoo_chart(symbol, _iso(start_date), self._clock()))

    def _sina_us(self, sym: Symbol) -> Optional[pd.DataFrame]:
        return self._once((sources.SINA_US, sym.ticker), lambda: sources.sina_us_bars(sym.code))

    def _elsewhere(self, sym: Symbol, start_date: str, end_date: str) -> Tuple[List[List[tencent_bars.Row]], bool]:
        """Tencent's rows of the stock under the codes of the exchanges it is not listed at now: there it keeps the years before a move.
        Also whether it answered for all of them."""
        try:
            own, found, sure = _tencent_symbol(sym), [], True
        except Exception as exc:                 # noqa: BLE001
            log_failure(logger, f"[DataLoader] Tencent's code of {sym.ticker}", exc)
            return [], False
        for ending in US_EXCHANGES:
            other = own.rsplit(".", 1)[0] + ending
            if other == own:
                continue
            try:
                rows = _in_time(lambda: tencent_bars.daily_rows(other, _iso(start_date), _iso(end_date), lenient=True).rows, TENCENT_LIMIT,
                                _TENCENT_CALLS, "腾讯财经")
            except Exception as exc:             # noqa: BLE001
                log_failure(logger, f"[DataLoader] {other} at Tencent", exc)
                sure = False
                continue
            found += [rows] if rows else []
        return found, sure

    def _fetch_us(self, sym: Symbol, start_date: str, end_date: str) -> _Fetched:
        """Sina's bars; the time before a move to another exchange from Tencent's code of the old one; everything from Tencent when Sina
        is silent or does not know the stock. A single day that Sina lacks is filled where the two are compared (data/repository.py). A bar that
        only repeats an earlier one is Tencent's when it has another one, else the day is left out (attrs["repeated"])."""
        if sources.YAHOO_ASKED:
            return self._fetch_us_yahoo(sym, start_date, end_date)
        asked = polite.Together({SINA: lambda: self._sina_us(sym), events.TENCENT: lambda: self._tencent_rows(sym, start_date, end_date)}, US_LIMIT)
        answers, failure = {}, None
        for name in (SINA, events.TENCENT):
            try:
                answers[name] = asked.of(name)
            except Exception as exc:             # noqa: BLE001
                log_failure(logger, f"[DataLoader] {name}'s bars of {sym.ticker}", exc)
                failure = failure or exc
        first, last = pd.Timestamp(start_date), pd.Timestamp(end_date)
        whole, history, copies = answers.get(SINA), answers.get(events.TENCENT), []
        rows = list(history.rows) if history is not None else []
        begins = whole.index[0] if whole is not None else pd.Timestamp(rows[0].day) if rows else None
        if begins is None:
            raise failure or NoBars(_nothing(PROVIDER_SINA_US, sym.ticker, start_date, end_date))
        moved, sure = False, True
        if begins > first + MOVED_WITHIN:        # a new listing, or the stock came from another exchange
            before, sure = self._elsewhere(sym, start_date, (begins - pd.Timedelta(days=1)).strftime("%Y-%m-%d"))
            before = [found for found in before if begins - pd.Timestamp(found[-1].day) <= MOVED_WITHIN]
            moved = bool(before)
            rows = (max(before, key=lambda found: found[-1].volume) if moved else []) + [row for row in rows if pd.Timestamp(row.day) >= begins]
        theirs, earlier = _table(rows).set_index("date") if rows else None, None
        if whole is None:
            frame, source = _without_repeats(theirs[["open", "high", "low", "close", "volume", "amount"]], None, copies), PROVIDER_TENCENT
        else:
            whole = _without_repeats(whole, theirs, copies)
            frame, source = whole.loc[first:last], PROVIDER_SINA_US
            old = _without_repeats(theirs[(theirs.index < begins) & (theirs["volume"] > 0)], None, copies) if moved else ()
            if len(old) and len(frame):
                earlier = (old.index[-1].strftime("%Y-%m-%d"), PROVIDER_TENCENT)
                frame = pd.concat([old[frame.columns], frame])
            elif len(old):
                frame, source = old[frame.columns], PROVIDER_TENCENT
        if frame.empty:
            raise NoBars(_nothing(source, sym.ticker, start_date, end_date))
        frame = frame.assign(amount=frame["amount"].fillna(frame["volume"] * frame["close"])).rename_axis("date").reset_index()
        texts, name = (events.us_texts(rows), history.name) if history is not None else (None, "")
        listed = begins.strftime("%Y-%m-%d") if begins >= first and sure and not moved and (whole is not None or history.whole) else None
        copies = [(day, taken) for day, taken in copies if _iso(start_date) <= day <= _iso(end_date)]
        return _Fetched(frame, source, texts, listed, name, earlier, _named(copies))

    def _fetch_us_yahoo(self, sym: Symbol, start_date: str, end_date: str) -> _Fetched:
        """Yahoo's bars with every later split undone; the days it lacks from Tencent, and everything from there when Yahoo is
        silent or its prices and its list of splits do not belong together (for some hours on the day of a split)."""
        jobs = {YAHOO: lambda: self._yahoo(sym, start_date), events.TENCENT: lambda: self._tencent_rows(sym, start_date, end_date)}
        if not sources.YAHOO_ASKED:
            del jobs[YAHOO]
        asked, chart, failure = polite.Together(jobs, YAHOO_LIMIT), None, None
        try:
            chart = asked.of(YAHOO) if YAHOO in asked else None
        except Exception as exc:                 # noqa: BLE001
            log_failure(logger, f"[DataLoader] Yahoo's bars of {sym.ticker}", exc)
            failure = exc
        try:
            history = asked.of(events.TENCENT)
        except Exception as exc:                 # noqa: BLE001
            log_failure(logger, f"[DataLoader] Tencent's bars of {sym.ticker}", exc)
            history, failure = None, failure or exc
        first, last = pd.Timestamp(start_date), pd.Timestamp(end_date)
        theirs = _table(history.rows) if history is not None and history.rows else None
        if chart is not None:
            frame = events.unsplit(chart).loc[first:last]
            if theirs is not None and _out_of_step(frame["close"], theirs.set_index("date")["close"]):
                logger.warning(f"{sym.ticker}: 雅虎的价格和它的拆股记录对不上, 改用腾讯")
                chart = None
                self._yahoo_out_of_step.add(sym.ticker)          # nor are its events used
        if chart is None and theirs is None:
            raise failure or NoBars(_nothing(PROVIDER_YAHOO_RAW if YAHOO in asked else PROVIDER_TENCENT, sym.ticker, start_date, end_date))
        texts, name = (events.us_texts(history.rows), history.name) if history is not None else (None, "")
        if chart is None:
            theirs["amount"] = theirs["amount"].fillna(theirs["volume"] * theirs["close"])
            return _Fetched(theirs, PROVIDER_TENCENT, texts, theirs["date"].iloc[0].strftime("%Y-%m-%d") if history.whole else None, name)
        frame = frame.rename_axis("date").reset_index()
        if theirs is not None:
            begins = frame["date"].min() if len(frame) else first           # before it the code may have been another company's
            lacking = theirs[~theirs["date"].isin(frame["date"]) & (theirs["volume"] > 0) & (theirs["date"] >= begins)]
            frame = frame.merge(theirs[["date", "amount"]], on="date", how="left")
            if len(lacking):
                frame = pd.concat([frame, lacking[frame.columns]]).sort_values("date", ignore_index=True)
        if frame.empty:
            raise NoBars(_nothing(PROVIDER_YAHOO_RAW, sym.ticker, start_date, end_date))
        estimate = frame["volume"] * frame["close"]              # Yahoo has no amount
        frame["amount"] = frame["amount"].fillna(estimate) if "amount" in frame else estimate
        begins = chart.listed == frame["date"].iloc[0].strftime("%Y-%m-%d")
        return _Fetched(frame, PROVIDER_YAHOO_RAW, texts, chart.listed if begins else None, name)

    # -- total return indices ---------------------------------------------

    def _fetch_benchmark(self, sym: Symbol, start_date: str, end_date: str) -> _Fetched:
        """A total return index: only its close is published, so every price of a bar is that close, and it has no volume."""
        if sym.provider == PROVIDER_CSI:
            work = lambda: sources.csi_closes(sym.provider_symbol, _iso(start_date), _iso(end_date))        # noqa: E731
        else:
            work = lambda: self._yahoo(sym, start_date).bars["close"].dropna()                             # noqa: E731
        closes = polite.Together({sym.provider: work}, YAHOO_LIMIT).of(sym.provider)
        closes = closes[(closes.index >= pd.Timestamp(start_date)) & (closes.index <= pd.Timestamp(end_date))]
        if sym.provider == PROVIDER_CSI:
            closes = _begun_on_a_session(closes, sym.market)
        if closes.empty:
            raise NoBars(_nothing(sym.provider, sym.ticker, start_date, end_date))
        frame = pd.DataFrame({name: closes.to_numpy(dtype=float) for name in ("open", "high", "low", "close")})
        frame.insert(0, "date", closes.index)
        return _Fetched(frame.assign(volume=0.0, amount=np.nan), sym.provider)

    # ------------------------------------------------------------------ #
    #  分红、拆合股、配股
    # ------------------------------------------------------------------ #

    def _ask_for_events(self, sym: Symbol, start_date: str) -> polite.Together:
        """All sources of the events at the same time; asked once for a while, so the first call can go out before the bars."""
        code = sym.code
        yahoo = {YAHOO: lambda: self._yahoo(sym, start_date)} if sources.YAHOO_ASKED else {}
        if sym.kind == ETF:
            jobs = {SINA: lambda: sources.sina_fund(_tencent_symbol(sym)), EASTMONEY: lambda: sources.em_fund(code)}
        elif sym.market == "CN":
            jobs = {SINA: lambda: sources.sina_stock(_tencent_symbol(sym)), EASTMONEY: lambda: sources.em_a_dividends(code),
                    "rights": lambda: sources.em_rights(code)}
        elif sym.market == "HK":
            jobs = {SINA: lambda: sources.sina_hk(code), EASTMONEY: lambda: sources.em_hk(code), **yahoo}
        else:
            jobs = {SINA: lambda: sources.sina_us(code), EASTMONEY: lambda: _eastmoney_us(code), **yahoo}
        return self._once(("events", sym.ticker, start_date), lambda: polite.Together(jobs, max(EVENTS_LIMIT, YAHOO_LIMIT)
                                                                                      if sym.market == "US" else EVENTS_LIMIT))

    def _actions(self, sym: Symbol, raw: pd.DataFrame, texts: Optional[Dict[str, events.Text]], start_date: str) -> Actions:
        """The events of ``raw`` from what the sources answered (module table); ActionsUnavailable when that is too little."""
        asked = self._ask_for_events(sym, start_date)
        answered, silent = ([events.TENCENT] if texts is not None and sym.kind != ETF else []), []         # of a fund only its adjusted prices tell

        def of(name: str) -> Any:
            """The answer of one source, None when it has none: a failed request is never taken for "no events"."""
            if name not in asked:
                return None
            try:
                answer = asked.of(name) if name != YAHOO or sym.ticker not in self._yahoo_out_of_step else None
            except Exception as exc:             # noqa: BLE001
                log_failure(logger, f"[DataLoader] {name}'s events of {sym.ticker}", exc)
                answer = None
            (answered if answer is not None else silent).append(EASTMONEY if name == "rights" else name)
            return answer

        def refuse(*names: str) -> ActionsUnavailable:
            who = [events.SOURCE_LABELS[name] for name in names if name in asked or name == events.TENCENT]
            why = msg("{who}都没有回答", who=msg("、").join(who)) if len(who) > 1 else msg("{who}没有回答", who=who[0])
            return ActionsUnavailable(msg("没有取到 {ticker} 的分红和拆合股：{why}。没有它们就算不出真实收益，请稍后再试。", ticker=sym.ticker, why=why))
        traded = raw[raw["volume"] > 0] if (raw["volume"] > 0).any() else raw
        try:
            if sym.kind == ETF:
                found = self._fund_actions(sym, traded, of, refuse, start_date)
            elif sym.market == "CN":
                found = self._stock_actions(sym, traded, texts, of, refuse)
            elif sym.market == "HK":
                sina, table = of(SINA), of(EASTMONEY)
                fund = sina is None and self._answered_without_a_file(asked, SINA)      # funds and REITs have none
                if fund:
                    silent.remove(SINA)
                yahoo = of(YAHOO)
                if sina is None and table is None and not fund:
                    raise refuse(SINA, EASTMONEY)
                if fund and not table and texts is None and yahoo is None:
                    raise refuse(events.TENCENT, YAHOO)
                found = events.hk(traded, texts, {} if fund else sina, table, yahoo, spin_offs.of(sym.code, "HK"), notices.others("HK", sym.code),
                                  _iso(self._today()))
            else:
                sina, table, yahoo = of(SINA), of(EASTMONEY), of(YAHOO)
                if table is None and yahoo is None:
                    raise refuse(EASTMONEY, YAHOO)
                if sina is None and self._answered_without_a_file(asked, SINA):
                    silent.remove(SINA)
                    sina = {}
                if sina is None and yahoo is None:
                    raise refuse(SINA, YAHOO)
                found = events.us(traded, yahoo, sina, table, texts, spin_offs.of(sym.code), notices.others("US", sym.code), _iso(self._today()))
        except (ActionsUnavailable, TimeoutError):
            raise
        except ValueError as exc:                # two sources contradict each other in a way nobody can book
            logger.warning("[DataLoader] the events of %s do not fit together: %s", sym.ticker, exc)
            raise ActionsUnavailable(msg("{ticker} 的分红和拆合股各处对不上，算不出真实收益。请稍后再试。", ticker=sym.ticker)) from exc
        finally:
            if silent:                           # the next request asks again
                self._forget(("events", sym.ticker, start_date))
        found.silent = tuple(dict.fromkeys(([] if texts is not None else [events.TENCENT]) + silent + list(found.silent)))
        found.answered = tuple(name for name in dict.fromkeys([*found.answered, *answered]) if name not in found.silent)
        return found

    @staticmethod
    def _answered_without_a_file(asked: polite.Together, name: str) -> bool:
        """The source answered that it does not know the instrument, which is not the same as silence."""
        try:
            return asked.of(name) is None
        except Exception:                        # noqa: BLE001
            return False

    def _stock_actions(self, sym: Symbol, raw: pd.DataFrame, texts, of, refuse) -> Actions:
        factors, table, rights = of(SINA), of(EASTMONEY), of("rights")
        if texts is None and table is None:
            raise refuse(events.TENCENT, EASTMONEY)
        if rights is None and any(text.empty for text in (texts or {}).values()):
            raise ActionsUnavailable(msg("{ticker} 在这段时间配过股，而{source}没有回答配股的价格。请稍后再试。", ticker=sym.ticker,
                                         source=events.SOURCE_LABELS[EASTMONEY]))
        told = notices.reorganisations(sym.code)
        today = _iso(self._today())
        found = events.a_stock(raw, texts, factors, rights, table, exchange=sym.exchange, told=told, today=today)
        leapt = _leapt(sym, raw, found)
        if not found.unsettled and not leapt and not any(item.share_ratio or item.rights_ratio and sym.exchange == "SHE" for item in found):
            return found
        try:
            work = lambda: polite.Together({EASTMONEY: lambda: sources.em_capital(sym.code)}, EVENTS_LIMIT).of(EASTMONEY)        # noqa: E731
            capital = self._once(("capital", sym.ticker), work)
        except Exception as exc:                 # noqa: BLE001
            log_failure(logger, f"[DataLoader] the capital changes of {sym.ticker}", exc)
            if found.unsettled:                  # nothing, or many new shares: not to be guessed
                raise ActionsUnavailable(msg("{ticker} 在 {day} 除权，要看股本变动记录才知道持有人有没有收到股份，而{source}没有回答。请稍后再试。",
                                             ticker=sym.ticker, day=found.unsettled[0], source=events.SOURCE_LABELS[EASTMONEY])) from exc
            found.silent = (EASTMONEY,) if leapt else ()         # else only the limits of the ex-days are a little less exact
            return found
        return events.a_stock(raw, texts, factors, rights, table, capital, sym.exchange, told, leapt, today)

    def _fund_actions(self, sym: Symbol, raw: pd.DataFrame, of, refuse, start_date: str) -> Actions:
        listed, page, today = of(SINA), of(EASTMONEY), _iso(self._today())
        found = events.fund(raw, listed, page, today=today) if listed is not None or page is not None else None
        if None in (listed, page) or any(not item.checked for item in found) or any(note.kind in checks.MISSING for note in found.notes):
            try:
                rows = self._tencent_rows(sym, start_date, raw.index[-1].strftime("%Y-%m-%d"), "qfq").rows
                qfq = _table(rows).set_index("date")
                if len(raw.index.difference(qfq.index)) > QFQ_MAY_LACK * len(raw):       # an event on such a day would not be seen
                    raise ValueError("Tencent's adjusted prices lack days")
                found = events.from_qfq(raw, qfq) if found is None else events.fund(raw, listed, page, events.events_in_qfq(raw, qfq), today)
                found.answered = (events.TENCENT,)
            except Exception as exc:             # noqa: BLE001
                log_failure(logger, f"[DataLoader] the derived events of {sym.ticker}", exc)
                if found is None:
                    raise refuse(SINA, EASTMONEY) from exc
                found.silent += (events.TENCENT,)        # the third was not there to settle it: all are asked again soon
        ever_paid = bool(page and page.dividends) or any(cash for cash, _ in (listed or {}).values())
        if _pays_in_units(sym, raw) and not ever_paid:
            found.notes.insert(0, events.money_fund(self._income(sym)))
        return found

    def _income(self, sym: Symbol) -> Optional[pd.Series]:
        """What a money market fund published for each day, yuan for 10,000 units; None when Eastmoney did not answer."""
        try:
            work = lambda: polite.Together({EASTMONEY: lambda: sources.em_fund_income(sym.code)}, EVENTS_LIMIT).of(EASTMONEY)        # noqa: E731
            return self._once(("income", sym.ticker), work)
        except Exception as exc:                 # noqa: BLE001 (the sentence is right without the figure)
            log_failure(logger, f"[DataLoader] the income of {sym.ticker}", exc)
            return None

    # ------------------------------------------------------------------ #
    #  内部方法
    # ------------------------------------------------------------------ #

    def _today(self) -> pd.Timestamp:
        """The loader's clock's day in Shanghai, which begins before any exchange's we ask about."""
        now = pd.Timestamp(self._now() if self._now is not None else datetime.now().astimezone())
        return (now if now.tz is None else now.tz_convert("Asia/Shanghai").tz_localize(None)).normalize()

    def _fetch_yahoo_daily(
        self, symbol: str, start_date: str, end_date: str, adjust: str
    ) -> pd.DataFrame:
        """通过 yfinance 获取港美指数日 K 线 (symbol 为 Yahoo 代码).

        For a stock its prices are divided by every later split (``adjust=""``; dividends are left in), so they are not the
        traded ones: ``core.market.closes`` compares them with other Yahoo prices and says so, the backtest never uses them."""
        if adjust == "hfq":
            raise ValueError(msg("yfinance 不提供后复权 (hfq) 数据; 美股请用前复权 (qfq) 或不复权"))
        try:
            import yfinance as yf

            # adjust: qfq -> auto_adjust=True (splits and dividends, anchored at the download day)
            auto_adj = (adjust != "")
            start = pd.Timestamp(start_date).normalize()
            end = pd.Timestamp(end_date).normalize()
            # yfinance's end is exclusive: ask for one more day so end_date is included.
            asked_until = end + pd.Timedelta(days=1)
            # yfinance answers a range that ended more than half an hour ago from its own memory for as long as the
            # process lives. A session Yahoo lists late would never appear: a recent range is asked for up to
            # tomorrow, which it always downloads, and cut below.
            tomorrow = self._today() + pd.Timedelta(days=1)
            if tomorrow - asked_until <= YAHOO_RECENT:
                asked_until = max(asked_until, tomorrow)
            end_exclusive = asked_until.strftime("%Y-%m-%d")

            df = yf.download(symbol, start=start.strftime("%Y-%m-%d"), end=end_exclusive,
                             auto_adjust=auto_adj, multi_level_index=False, progress=False)
            if df is None or df.empty:
                raise ValueError(msg("yfinance 没拉取到数据: {symbol}", symbol=symbol))

            df = df.reset_index()
            # 重命名列
            col_map = {
                "Date": "date",
                "Datetime": "date",
                "Open": "open",
                "High": "high",
                "Low": "low",
                "Close": "close",
                "Volume": "volume",
            }
            df = df.rename(columns=col_map)
            dates = pd.to_datetime(df["date"])
            if getattr(dates.dt, "tz", None) is not None:
                dates = dates.dt.tz_localize(None)
            df["date"] = dates.dt.normalize()
            df = df[(df["date"] >= start) & (df["date"] <= end)].copy()
            # Yahoo can list the latest session before all its prices: a row with a volume only, or
            # without its close. That day has no bar yet; a price missing anywhere else is still
            # refused as bad data.
            if len(df) and df.iloc[-1][["open", "high", "low", "close"]].isna().any():
                df = df.iloc[:-1].copy()
            if df.empty:
                raise ValueError(msg("yfinance 在 {start_date}~{end_date} 没有 {symbol} 的数据", start_date=start_date,
                                     end_date=end_date, symbol=symbol))
            df["volume"] = pd.to_numeric(df["volume"], errors="raise").astype(float)  # shares
            # yfinance 可能没有 amount
            if "amount" not in df.columns and "volume" in df.columns and "close" in df.columns:
                df["amount"] = df["volume"] * df["close"]
            df.attrs["volume_unit"] = "shares"
            df["symbol"] = symbol
            return df

        except Exception as e:
            logger.error(f"Yahoo 获取 {symbol} 数据失败: {e}")
            raise

    def _fetch_akshare_daily(
        self, symbol: str, start_date: str, end_date: str, adjust: str
    ) -> pd.DataFrame:
        """通过 AKShare 获取 A 股股票日 K 线 (stock_zh_a_hist)"""
        # 去掉市场后缀 (600519.SH -> 600519)
        clean_symbol = symbol.split(".")[0]
        df = self._fetch_akshare_em("stock_zh_a_hist", clean_symbol, start_date, end_date,
                                    adjust=adjust, lots=True)
        df["symbol"] = clean_symbol
        return df

    def _fetch_akshare_em(
        self, function: str, symbol: str, start_date: str, end_date: str,
        adjust: Optional[str] = None, lots: bool = True,
    ) -> pd.DataFrame:
        """Call one of akshare's Eastmoney *_hist functions and normalise its frame.

        lots=True: the provider reports volume in lots of 100 shares (see the
        module table). Convert only here, at the provider boundary, never on
        cached frames.
        """
        try:
            import akshare as ak

            fetch = getattr(ak, function, None)
            if fetch is None and function == PROVIDER_A_INDEX.split(".")[1] and _eastmoney_market(symbol) is not None:
                fetch = _eastmoney_index
            fetch = fetch or getattr(ak, AKSHARE_RENAMED.get(function, function), None)
            if fetch is None:
                raise RuntimeError(msg("当前安装的 akshare 没有 {function} 接口, 无法下载 {symbol}; 请升级 akshare",
                                       function=function, symbol=symbol))

            kwargs = dict(
                symbol=symbol,
                period="daily",
                # AKShare 日期格式: YYYYMMDD
                start_date=start_date.replace("-", ""),
                end_date=end_date.replace("-", ""),
            )
            if adjust is not None:
                kwargs["adjust"] = adjust
            df = fetch(**kwargs)
            if df is None or df.empty:
                raise ValueError(msg("{function} 没有返回 {symbol} 在 {start_date}~{end_date} 的数据", function=function,
                                     symbol=symbol, start_date=start_date, end_date=end_date))

            df = df.rename(columns=EM_COLUMNS)
            volume = pd.to_numeric(df["volume"], errors="raise").astype(float)
            df["volume"] = volume * 100 if lots else volume
            df.attrs["volume_unit"] = "shares"
            df["symbol"] = symbol
            return df

        except Exception as e:
            logger.error(f"AKShare {function} 获取 {symbol} 数据失败: {e}")
            raise

    def _standardize(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        标准化 DataFrame:
          - date 列转为 DatetimeIndex
          - 数值列转 float
          - 拒绝乱序、重复日期及无效 OHLCV；不静默修复行情
        """
        required_cols = ["date", "open", "high", "low", "close", "volume"]
        missing = [c for c in required_cols if c not in df.columns]
        if missing:
            raise ValueError(f"数据缺少必要列: {missing}")

        df = df.copy()

        # 日期处理
        if not pd.api.types.is_datetime64_any_dtype(df["date"]):
            df["date"] = pd.to_datetime(df["date"])

        # 数值列类型
        for col in ["open", "high", "low", "close", "volume"]:
            df[col] = pd.to_numeric(df[col], errors="coerce")

        if "amount" in df.columns:
            df["amount"] = pd.to_numeric(df["amount"], errors="coerce")

        # 设置日期为 index
        df = df.set_index("date")
        require_valid_daily_bars(df)
        return df


def _without_repeats(frame: pd.DataFrame, theirs: Optional[pd.DataFrame], copies: List[Tuple[str, bool]]) -> pd.DataFrame:
    """US bars without those that repeat one of the REPEATS_WITHIN bars before in all five numbers: a source had no bar for the day and wrote
    another one there, of the day before or of the day after. ``theirs``: Tencent's bars. A day on which these have another price is taken from
    there, one on which the exchange was closed is dropped, and the bar belongs to the one day that is left. When nothing tells whose bar it is, all of the equal days are left out: one of them
    has the prices of another day. PROVEN_DAYS stay. What was done is added to ``copies``: (day, whether another bar was taken)."""
    prices = ["open", "high", "low", "close"]
    values, repeats = frame[prices + ["volume"]].to_numpy(dtype=float), {}
    for back in range(1, min(REPEATS_WITHIN, len(frame) - 1) + 1):
        for at in np.flatnonzero((values[back:] == values[:-back]).all(axis=1) & (values[back:, 1] > values[back:, 2])) + back:
            repeats.setdefault(int(at), int(at) - back)
    if not repeats:
        return frame
    other = lambda day: theirs is not None and day in theirs.index and theirs.at[day, "volume"] > 0 \
        and bool((abs(theirs.loc[day, prices] - frame.loc[day, prices]) > 0.0051).any())                # noqa: E731
    equal: Dict[int, List[int]] = {}
    for at in sorted(repeats):
        first = repeats[at] = repeats.get(repeats[at], repeats[at])          # the first of a row of equal days
        equal.setdefault(first, [first]).append(at)
    from backtesting.data.sessions import was_closed
    frame, left = frame.copy(), []
    for days in ([frame.index[at] for at in places] for places in equal.values()):
        shut = [day for day in days if day in US_SHUT or was_closed("US", day)]
        taken = [day for day in days if day not in shut and _iso(day) not in PROVEN_DAYS and other(day)]
        rest = [day for day in days if day not in taken and day not in shut]
        for day in taken:
            names = [name for name in frame.columns if name in theirs.columns]
            frame.loc[day, names] = theirs.loc[day, names].astype(float)
        out = shut + ([] if (taken or shut) and len(rest) == 1 else [day for day in rest if _iso(day) not in PROVEN_DAYS])
        left += out
        copies += [(_iso(day), True) for day in taken] + [(_iso(day), False) for day in out]
    return frame.drop(left)


def _named(copies: List[Tuple[str, bool]]) -> Optional[Dict[str, Any]]:
    """attrs["repeated"]; None when there was nothing."""
    days = lambda taken: sorted({day for day, there in copies if there is taken})                       # noqa: E731
    return {"taken": days(True), "left_out": days(False), "source": events.TENCENT} if copies else None


def _leapt(sym: Symbol, raw: pd.DataFrame, found: Actions) -> List[str]:
    """Days on which a mainland stock opened outside its limits although nobody lists an event: the first bars of a listing have none."""
    ordinary = pd.Series(1.0, index=raw.index)
    for action in found:
        at = raw.index.searchsorted(pd.Timestamp(action.ex_date))
        if 0 < at < len(raw):
            ordinary.iloc[at] *= action.limit_factor(float(raw["close"].iloc[at - 1]) * ordinary.iloc[at])
    move = (raw["open"] / (raw["close"].shift(1) * ordinary) - 1).abs()
    wrong = move > checks.limits(sym, InstrumentFacts(), raw.index) + 0.015 / raw["close"].shift(1)
    if raw.attrs.get("listed"):
        wrong.iloc[:6] = False
    return [_iso(day) for day in raw.index[wrong]]


def _pays_in_units(sym: Symbol, raw: pd.DataFrame) -> bool:
    """A money market fund whose price stays at par. Its kind follows from code or name (MONEY_FUNDS), never from the price alone: a short
    bond fund hardly moves either. A few odd trades do not count; a fund whose price grows with its income (511880) is not meant."""
    if not MONEY_FUNDS.fullmatch(sym.ticker) and "货币" not in str(raw.attrs.get("name") or ""):
        return False
    middle = raw["close"].median()
    return bool(((raw["close"] / middle - 1).abs() < MONEY_FUND_PAR / 2).mean() > 0.95)


def _iso(day) -> str:
    return pd.Timestamp(day).strftime("%Y-%m-%d")


def _nothing(source: str, ticker: str, start_date: str, end_date: str) -> str:
    from core.market.closes import SOURCE_NAMES               # it reads its closes through this file
    return msg("{source}在 {start_date} 到 {end_date} 没有 {ticker} 的行情", source=SOURCE_NAMES.get(source, source), start_date=start_date, end_date=end_date,
               ticker=ticker)


def _begun_on_a_session(closes: pd.Series, market: str) -> pd.Series:
    """The closes without a first row that is no session: asked from a day on which the exchange was closed, CSI answers with a row on that day
    that holds the close of the next session. In years without a holiday table a first close that is exactly the second one is that row."""
    from backtesting.data.sessions import was_closed
    if not len(closes):
        return closes
    closed = was_closed(market, closes.index[0])
    if closed is None:
        closed = len(closes) > 1 and closes.iloc[0] == closes.iloc[1]
    return closes.iloc[1:] if closed else closes


def _tencent_symbol(sym: Symbol) -> str:
    """``sh600519``, ``sz159915``, ``hk00700``, ``usAAPL.OQ``; Sina uses the mainland's too."""
    if sym.market == "US":
        return tencent_bars.us_symbol(sym.code)
    return {"SHA": "sh", "SHE": "sz", "HKG": "hk"}[sym.exchange] + sym.code


def _eastmoney_us(code: str) -> Dict[str, sources.UsDividend]:
    """Eastmoney's dividends of a US stock. Its codes end in the exchange, which Tencent knows; when it does not answer, the
    three are tried. An empty table counts as an answer: most codes without a dividend have none."""
    try:
        exchanges = [tencent_bars.us_symbol(code).rsplit(".", 1)[1][:1]]
    except Exception:                            # noqa: BLE001
        exchanges = ["O", "N", "A"]
    found: Dict[str, sources.UsDividend] = {}
    for exchange in exchanges:
        found = found or sources.em_us(code, exchange)
    return found


def _table(rows: List[tencent_bars.Row]) -> pd.DataFrame:
    """Tencent's rows as columns; what is not known is NaN."""
    frame = pd.DataFrame([row[:8] for row in rows],
                         columns=["date", "open", "high", "low", "close", "volume", "amount", "turnover"])
    frame["date"] = pd.to_datetime(frame["date"])
    return frame.astype({name: float for name in frame.columns[1:]})


def _no_idle_days(frame: pd.DataFrame) -> pd.DataFrame:
    """An index without the rows of days on which nothing was traded: some sources repeat the last level on a day the exchange
    was closed. An index that never has a volume keeps its rows."""
    volume = pd.to_numeric(frame["volume"], errors="coerce")
    if not (volume > 0).any():
        return frame
    prices = frame[["open", "high", "low", "close"]].apply(pd.to_numeric, errors="coerce")
    out = frame[~((volume == 0) & prices.eq(prices["close"], axis=0).all(axis=1))]
    out.attrs.update(frame.attrs)
    return out


def _out_of_step(ours: pd.Series, theirs: pd.Series) -> bool:
    """Yahoo's closes differ from Tencent's by one constant factor over more than a week: a split is in one of its prices and
    its list, not in the other."""
    ratio = (ours / theirs[theirs.index >= pd.Timestamp(US_TENCENT_FROM)]).dropna()
    off = ratio[(ratio - 1).abs() > OUT_OF_STEP]
    if len(off) <= 5:
        return False
    return bool(((off / off.median() - 1).abs() < 0.005).mean() > 0.9)
