"""
数据加载器 - 从多种数据源获取历史 K 线数据
灵感: qlib 的数据获取模块 + RQAlpha 的 bundle 思路

支持数据源:
  - AKShare (东方财富接口: A 股、ETF、A 股指数、港股; 腾讯接口: A 股、ETF 的备用)
  - 腾讯财经 (A 股指数的备用, core.market.tencent_bars 直接请求)
  - yfinance (美股、港美指数; 港股前复权的备用)
  - CSV 文件 (本地历史数据)

路由: 先用 backtesting.data.symbols.resolve() 把代码统一成规范键, 再按标的种类
选择接口. 所有路由输出同一套列 (date/open/high/low/close/volume/amount, 另有
pct_change/turnover 等), 成交量一律换算成"股/份", 成交额为当地货币元
(券商的成交量占比上限按股计算).

| 标的                 | 接口                       | 复权参数             | 成交量原始单位 | 换算 | 成交额      |
|----------------------|----------------------------|----------------------|----------------|------|-------------|
| 沪深股票 SHA/SHE      | akshare.stock_zh_a_hist    | "" / qfq / hfq       | 手 (100 股)    | ×100 | 元          |
| 场内 ETF             | akshare.fund_etf_hist_em   | "" / qfq / hfq       | 手 (100 份)    | ×100 | 元          |
| A 股指数 IDX:000300  | akshare.index_zh_a_hist    | 无 (指数不复权)      | 手 (100 股)    | ×100 | 元          |
| 港股 HKG             | akshare.stock_hk_hist      | "" / qfq / hfq       | 股             | ×1   | 港元        |
| 美股 US, 港美指数    | yfinance.download          | auto_adjust; 无 hfq  | 股             | ×1   | 无, 按 volume×close 估算 |

单位核对 (2024-11-08 实时数据, 成交额 / (成交量 × 收盘价)): stock_zh_a_hist 112
(前复权价低于原始价, 约 100 即"手"), fund_etf_hist_em 106, stock_hk_hist 1.04;
index_zh_a_hist 每单位成交量约 2071 元, 即成分股均价约 20.7 元/股, 说明单位是手.

yfinance 的 end 是开区间: 请求 end + 1 天, 再丢弃区间外的行.

东方财富断开连接后 (短时间内请求过多, 继续请求会延长限流), 有备用数据源的请求在一段暂停
(EastmoneyPause) 里先问备用数据源: 30 秒, 之后每次再断开加倍, 最长 10 分钟; 它一有回应就恢复. 没有备用数据源的请求
(如港股不复权) 照常问东方财富; 备用数据源也失败时, 东方财富作为最后的办法再问一次.

东方财富也可能接受连接却一直不回答: 有备用数据源时最多等 EASTMONEY_LIMIT 秒 (没有时 EASTMONEY_ALONE 秒), 这样在
调用方自己的时限 (日线 30 秒, 对比指数 20 秒) 之前还来得及问备用数据源. 超时与断开连接一样开始一段暂停.

akshare 1.20 的指数日线接口先下载东方财富的全部指数清单 (约 20 页, 页间有停顿, 同时来的请求各下载一遍), 只为查出
指数属于哪个交易所. 上证 000 段和深证 399 段的交易所由代码就能确定, 这里直接请求一次日线 (_eastmoney_index).

A 股指数的备用数据源原来是新浪 (akshare.index_zh_daily_sina). 它的回答要在 V8 引擎 (py_mini_racer) 里运行网页脚本才能
解开, 多个线程同时用时会让整个进程崩溃, 所以改为腾讯 (JSON). 这里调用的 akshare 接口都不需要脚本引擎
(tests/test_no_js_engine.py). 以前从新浪取得并存进缓存的指数日线照常可用, 来源仍写着原来的名称.
"""
import logging
import threading
import time
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, List, Optional
import pandas as pd
from backtesting.data.quality import require_valid_daily_bars
from backtesting.data.symbols import (
    INDEX, PROVIDER_A_INDEX, PROVIDER_A_STOCK, PROVIDER_ETF, PROVIDER_HK, PROVIDER_YAHOO, resolve,
)
from core.isolated_call import CallBusy, CallTimeout, IsolatedCalls
from core.market import tencent_bars
from core.provider_errors import ERR_CONNECTION, ERR_TIMEOUT, classify
from core.texts import msg

logger = logging.getLogger(__name__)

# akshare 1.20 renamed its Eastmoney daily-bar functions (same parameters, columns and units). The
# names on the left stay the source ids of cached bars (symbols.PROVIDER_*); either name is called.
AKSHARE_RENAMED = {
    "stock_zh_a_hist": "stock_zh_a_hist_em",
    "index_zh_a_hist": "index_zh_hist_em",
    "stock_hk_hist": "stock_hk_hist_em",
}

# Eastmoney drops the connection of an address after a few requests, for minutes at a time. These
# answer instead: Tencent (stocks and ETFs through akshare, indices directly), Yahoo (Hong Kong, 前复权).
PROVIDER_TENCENT = "akshare.stock_zh_a_hist_tx"
PROVIDER_TENCENT_INDEX = "tencent.newfqkline"
FALLBACK_PROVIDERS = {
    PROVIDER_A_STOCK: PROVIDER_TENCENT, PROVIDER_ETF: PROVIDER_TENCENT,
    PROVIDER_A_INDEX: PROVIDER_TENCENT_INDEX, PROVIDER_HK: PROVIDER_YAHOO,
}
EASTMONEY_PROVIDERS = frozenset({PROVIDER_A_STOCK, PROVIDER_ETF, PROVIDER_A_INDEX, PROVIDER_HK})

EASTMONEY_LIMIT = 8.0            # seconds one Eastmoney request may take when somebody else can answer,
EASTMONEY_ALONE = 18.0           # ... and when nobody can: less than its callers wait
EASTMONEY_KLINE = "https://push2his.eastmoney.com/api/qt/stock/kline/get"
_EASTMONEY_CALLS = IsolatedCalls("eastmoney daily bars", max_threads=16)
TENCENT_INDEX_LIMIT = 8.0        # seconds for all pages: after Eastmoney's, still less than its callers wait
_TENCENT_INDEX_CALLS = IsolatedCalls("tencent index bars", max_threads=16)


YAHOO_RECENT = pd.Timedelta(days=14)     # a longer holiday than any market's: within it a session may still be missing


class EastmoneyPause:
    """How long Eastmoney is left alone after it dropped a connection: ``first`` seconds, twice as long after each
    further drop, at most ``longest``. All its daily-bar functions share one server, so they share one pause."""

    def __init__(self, first: float = 30.0, longest: float = 600.0, clock: Callable[[], float] = time.monotonic):
        self.first, self.longest = first, longest
        self._clock = clock
        self._lock = threading.Lock()
        self.reset()

    def reset(self) -> None:
        """As if nothing had happened: after an answer, and in tests."""
        with self._lock:
            self._length, self._until = 0.0, None

    @property
    def active(self) -> bool:
        with self._lock:
            return self._until is not None and self._clock() < self._until


    def dropped(self) -> None:
        with self._lock:
            now = self._clock()
            if self._until is not None and now < self._until:
                return                    # requests that were on their way together count once
            self._length = min(self._length * 2, self.longest) if self._length else self.first
            self._until = now + self._length


EASTMONEY_PAUSE = EastmoneyPause()        # DataLoader's: one for the process, a loader often lives for one request



def _connection_dropped(exc: BaseException) -> bool:
    """Eastmoney did not answer at all. An answer that cannot be used (no rows, a page instead of JSON) does not count:
    it came at once, so the next request may well ask again, and the fallback has already answered this one."""
    return classify(exc) in (ERR_CONNECTION, ERR_TIMEOUT)


def _in_time(work: Callable[[], pd.DataFrame], limit: float, calls: IsolatedCalls = _EASTMONEY_CALLS,
             name: str = "东方财富") -> pd.DataFrame:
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


def _tencent_index(code: str, start_date: str, end_date: str) -> pd.DataFrame:
    """An index's daily bars from Tencent, in our columns: shares and yuan."""
    first, last = (pd.Timestamp(day).strftime("%Y-%m-%d") for day in (start_date, end_date))
    bars = _in_time(lambda: tencent_bars.index_bars(code, first, last), TENCENT_INDEX_LIMIT, _TENCENT_INDEX_CALLS, "腾讯财经")
    frame = pd.DataFrame(bars, columns=["date", "open", "high", "low", "close", "volume", "amount"])
    return frame.astype({"amount": float})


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


class DataLoader:
    """
    数据加载器
    
    类似 qlib 的 DataHandler 思路,统一数据获取接口.
    """

    eastmoney_pause = EASTMONEY_PAUSE

    def __init_subclass__(cls, **kwargs):
        """A subclass replaces provider calls, so what its Eastmoney did says nothing about the real one."""
        super().__init_subclass__(**kwargs)
        cls.eastmoney_pause = EastmoneyPause()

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

        A downloaded frame is kept for the same request only when every bar in it
        was final when it was fetched: a frame with today's bar before the market's
        close is final (DataStore.last_complete_day) is fetched again next time, so a
        loader kept across the close never hands back the morning's values.
        """
        cache_key = f"{symbol}_{start_date}_{end_date}_{adjust}"
        if cache_key in self._cache:
            return self._cache[cache_key].copy()

        fetched = self._now() if self._now is not None else datetime.now().astimezone()
        if self.source == "akshare":
            df = self._fetch_routed(symbol, start_date, end_date, adjust)
        elif self.source == "csv":
            raise ValueError("CSV 模式请直接使用 DataLoader.from_csv()")
        else:
            raise ValueError(f"不支持的数据源: {self.source}")

        df = self._standardize(df)
        stamp = fetched if isinstance(fetched, datetime) else pd.Timestamp(fetched).to_pydatetime()
        df.attrs["fetched_at"] = stamp.isoformat(timespec="seconds")
        if not self._has_provisional_bars(symbol, df, fetched):
            self._cache[cache_key] = df
        return df.copy()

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
        loader = cls.__new__(cls)
        loader.source = "csv"
        loader._now = None
        loader._cache = {}
        return loader._standardize(df)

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
    #  内部方法
    # ------------------------------------------------------------------ #

    def _fetch_routed(self, symbol: str, start_date: str, end_date: str, adjust: str) -> pd.DataFrame:
        """Resolve the symbol and call the provider its instrument kind needs, else its fallback.

        attrs["source"] names the provider that answered. During the Eastmoney pause the fallback
        is asked first. If both fail, the error of the instrument's own provider is raised.
        """
        sym = resolve(symbol)
        if sym.kind == INDEX:
            adjust = ""  # indices have no corporate actions; the index API takes no adjust
        eastmoney = sym.provider in EASTMONEY_PROVIDERS
        fallback = FALLBACK_PROVIDERS.get(sym.provider)
        if fallback == PROVIDER_YAHOO and adjust != "qfq":
            fallback = None                   # Yahoo's raw prices are split-adjusted, and it has no hfq
        sources = [sym.provider] + ([fallback] if fallback else [])
        if fallback and eastmoney and self.eastmoney_pause.active:
            sources.reverse()
        errors: Dict[str, Exception] = {}
        for source in sources:

            try:
                if source == sym.provider and eastmoney:
                    df = _in_time(lambda: self._fetch_primary(sym, start_date, end_date, adjust),
                                  EASTMONEY_LIMIT if fallback else EASTMONEY_ALONE)
                elif source == sym.provider:
                    df = self._fetch_primary(sym, start_date, end_date, adjust)
                else:
                    df = self._fetch_fallback(sym, source, start_date, end_date, adjust)
            except Exception as exc:
                errors[source] = exc
                if source != sym.provider:
                    logger.error(f"备用数据源 {source} 获取 {sym.ticker} 失败: {exc}")
                elif eastmoney and _connection_dropped(exc):
                    self.eastmoney_pause.dropped()
                continue
            if source != sym.provider:
                logger.warning(f"{sym.ticker} 改用备用数据源 {source}")
            elif eastmoney:
                self.eastmoney_pause.reset()
            df.attrs["source"] = source
            df.attrs["ticker"] = sym.ticker
            return df
        raise errors[sym.provider]

    def _fetch_fallback(self, sym, source: str, start_date: str, end_date: str, adjust: str) -> pd.DataFrame:
        exchange, code = sym.ticker.split(":", 1)
        if source == PROVIDER_YAHOO:
            return self._fetch_yahoo_daily(f"{int(code):04d}.HK", start_date, end_date, adjust)
        if source == PROVIDER_TENCENT_INDEX:
            df = _tencent_index(code, start_date, end_date)
        else:
            import akshare as ak
            df = ak.stock_zh_a_hist_tx(symbol=("sh" if exchange == "SHA" else "sz") + code, adjust=adjust,
                                       start_date=start_date.replace("-", ""), end_date=end_date.replace("-", ""))
        if df is None or df.empty:
            raise ValueError(msg("{source} 没有返回 {ticker} 的数据", source=source, ticker=sym.ticker))
        df = df[[c for c in ("date", "open", "high", "low", "close", "volume", "amount") if c in df.columns]].copy()
        df["date"] = pd.to_datetime(df["date"])
        df = df[(df["date"] >= pd.Timestamp(start_date)) & (df["date"] <= pd.Timestamp(end_date))]
        if df.empty:
            raise ValueError(msg("{source} 在 {start_date}~{end_date} 没有 {ticker} 的数据", source=source,
                                 start_date=start_date, end_date=end_date, ticker=sym.ticker))
        df["volume"] = pd.to_numeric(df["volume"], errors="raise").astype(float)  # shares, whoever answered
        df.attrs["volume_unit"] = "shares"
        df["symbol"] = code
        return df

    def _fetch_primary(self, sym, start_date: str, end_date: str, adjust: str) -> pd.DataFrame:
        if sym.provider == PROVIDER_A_STOCK:
            df = self._fetch_akshare_daily(sym.provider_symbol, start_date, end_date, adjust)
        elif sym.provider == PROVIDER_ETF:
            df = self._fetch_akshare_em("fund_etf_hist_em", sym.provider_symbol, start_date, end_date,
                                        adjust=adjust, lots=True)
        elif sym.provider == PROVIDER_A_INDEX:
            df = self._fetch_akshare_em("index_zh_a_hist", sym.provider_symbol, start_date, end_date,
                                        lots=True)
        elif sym.provider == PROVIDER_HK:
            df = self._fetch_akshare_em("stock_hk_hist", sym.provider_symbol, start_date, end_date,
                                        adjust=adjust, lots=False)
        else:
            df = self._fetch_yahoo_daily(sym.provider_symbol, start_date, end_date, adjust)
        return df

    def _today(self) -> pd.Timestamp:
        """The loader's clock's day in Shanghai, which begins before any exchange's we ask about."""
        now = pd.Timestamp(self._now() if self._now is not None else datetime.now().astimezone())
        return (now if now.tz is None else now.tz_convert("Asia/Shanghai").tz_localize(None)).normalize()

    def _fetch_yahoo_daily(
        self, symbol: str, start_date: str, end_date: str, adjust: str
    ) -> pd.DataFrame:
        """通过 yfinance 获取美股 / 港美指数日 K 线 (symbol 为 Yahoo 代码)"""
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
