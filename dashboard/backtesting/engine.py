"""
回测引擎 - 核心调度器
灵感: backtrader 的 Cerebro + vnpy 的事件驱动引擎

Cerebro 式的调度:
  engine.add_data(symbol, df)
  engine.add_strategy(MyStrategy)
  result = engine.run()
  engine.plot()
"""
import copy
import dataclasses
import math
import numbers
import os
import tempfile
import uuid
import logging
from typing import Callable, Iterable, Optional, Type, Dict, List, Any
from datetime import datetime
import pandas as pd

from .data import store as _store_module
from .data.feed import DataFeed, FeedView
from .data.loader import DataLoader
from .data.cleaner import DataCleaner
from .data.store import DataStore
from .data.quality import validate_daily_bars, require_valid_daily_bars, scan_corporate_action_gaps
from .data.repository import (
    BarRepository, BarsUnavailableError, Coverage, bars_sha256, warmup_calendar_days as _repository_warmup_days,
)
from .data.symbols import resolve
from .contracts import CorporateAction, InstrumentFacts, MarketData, StrategyError, as_day, normalize_mode
from .run_record import EventView, build_record
from .strategies.base import Strategy, Order, Position, Trade
from .broker import market_rules
from .broker.simulated import SimulatedBroker, BrokerConfig, HoldEntry, Terms
from .analyzer.stats import BacktestStats, ANNUALIZATION_NOTE, TRADE_STATS_NOTE
from .analyzer.caveats import INFO, WARNING, build_caveats, caveat
from .analyzer.measures import hurdle
from .analyzer.trades import withheld
from .broker.fees import default_schedule, fees_assumption_text
from .summary import data_caveats
from core.texts import msg

logger = logging.getLogger(__name__)

# Recorded in every run manifest; bump when a change can alter results on the same bars.
ENGINE_VERSION = "3.1.0"


#: No exchange stays closed for longer between two sessions: a longer time without a bar is a halt.
LONGEST_CLOSURE = pd.Timedelta(days=14)

#: result["assumptions"]["prices"]
PRICE_NOTES = {
    "real": ("traded prices; dividends, bonus shares, splits and rights issues are booked in the account on their ex-date, a dividend "
             "can be spent from the session after its pay date on"),
    "qfq": "prices adjusted backwards from the latest bar; no corporate action is booked",
    "hfq": "prices adjusted forwards from the first bar; no corporate action is booked",
    "": "prices as given; no corporate action is booked",
}


class MarketDataUnavailableError(BarsUnavailableError):
    """The requested range is not covered by the cache and could not be downloaded."""


class RunCancelled(RuntimeError):
    """The run was cancelled through the engine's should_stop callback."""


def _day(value) -> str:
    return pd.Timestamp(value).strftime("%Y-%m-%d")


class _EngineLoader:
    """The loader as the engine's repositories call it.

    While add_data loads bars, the first download reports ("prepare_data",
    "download") - the repository, not the engine, decides whether one is needed -
    and a frame from the provider that fails the quality gate is remembered, so a
    run without the cache (use_cache=False) is refused with that error instead
    of a generic "unavailable". Outside add_data (e.g. the service loading an
    index through ``engine.repository``) it only passes the call on. The
    engine's own loader is looked up on every call, so a replaced ``get_daily``
    is used."""

    def __init__(self, engine: "BacktestEngine"):
        self._engine = engine

    def get_daily(self, symbol, start_date, end_date, adjust="qfq"):
        state = self._engine._loading
        if state is not None and not state["downloaded"]:
            state["downloaded"] = True
            self._engine._report("prepare_data", "download")
        frame = self._engine._loader.get_daily(symbol, start_date, end_date, adjust)
        if state is not None:
            try:
                require_valid_daily_bars(frame, symbol=symbol, adjust=adjust)
            except ValueError as exc:
                state["invalid"] = exc
                raise
        return frame

    def __getattr__(self, name):
        """What else the engine's loader can do (get_actions, get_facts ...). Not when its get_daily was replaced: events must come from
        where the bars come from, and that source has none to offer."""
        loader = self.__dict__["_engine"]._loader if "_engine" in self.__dict__ else None
        if loader is None or "get_daily" in getattr(loader, "__dict__", {}):
            raise AttributeError(name)
        return getattr(loader, name)


class _Desk:
    """What a strategy reaches of the engine: orders, positions, cash. Not the data feeds, which hold later bars, and not the
    account, which only fills and events may change."""
    __slots__ = ("__engine",)

    def __init__(self, engine: "BacktestEngine"):
        self.__engine = engine

    def submit_order(self, *args, **kwargs):
        return self.__engine.submit_order(*args, **kwargs)

    def submit_exit(self, *args, **kwargs):
        return self.__engine.submit_exit(*args, **kwargs)

    def whole_lots(self, symbol, quantity):
        return self.__engine.whole_lots(symbol, quantity)

    def get_pending_orders(self, symbol=None):
        return self.__engine.get_pending_orders(symbol)

    def cancel_order(self, order):
        return self.__engine.cancel_order(order)

    def get_position(self, symbol):
        held = self.__engine.get_position(symbol)
        return dataclasses.replace(held) if held is not None else None

    cash = property(lambda self: self.__engine.cash)
    total_value = property(lambda self: self.__engine.total_value)


class BacktestEngine:
    """
    回测引擎 (Cerebro)
    
    使用示例:
    --------
    engine = BacktestEngine(initial_cash=500_000)
    engine.add_data("600519", "2020-01-01", "2024-01-01")
    engine.add_strategy(SmaCrossStrategy, fast_period=10, slow_period=30)
    result = engine.run()
    print(result.summary())
    """

    def __init__(
        self,
        initial_cash: float = 1_000_000,
        broker_config: Optional[BrokerConfig] = None,
        use_cache: bool = True,
        *,
        loader=None,
        now: Optional[Callable[[], pd.Timestamp]] = None,
        run_id: Optional[str] = None,
        progress: Optional[Callable[[str, Any], None]] = None,
        should_stop: Optional[Callable[[], bool]] = None,
        first_decision: str = "first_bar",
    ):
        """
        Args:
            use_cache:   True: bars come from BarRepository (cache, then download).
                         False: downloaded through a BarRepository over a throwaway store;
                         the local cache is neither read nor written.
            loader:      object with get_daily(ticker, start, end, adjust) (default DataLoader)
            now:         clock that decides which daily bars are final: a bar dated today
                         before the exchange's close is final (data.store.bar_final_at:
                         the session calendar's close plus the publication margin) is
                         left out of the run and the cache, whether it was downloaded,
                         cached or passed in as a DataFrame (default: the current time)
            run_id:      id of this run (default: random)
            progress:    progress(stage, detail) callback: ("prepare_data", "cache" | "download"),
                         ("simulate", fraction 0..1)
            should_stop: checked before loading and on every bar; True raises RunCancelled
            first_decision: when the strategy decides first. "first_bar": at the close of the first bar from the start on.
                         "before_start": at the close of the last session before the start (the base day T0), so its orders fill
                         on the first day of the window; the equity curve then begins with the row (T0, capital). It decides on
                         the last bar there is by then, also when that is from before a long halt. Where no earlier bar exists,
                         or an indicator the strategy declared has no value yet, T0 is the first bar on which it can decide
        """
        if first_decision not in ("first_bar", "before_start"):
            raise ValueError(f"first_decision must be first_bar or before_start, got {first_decision!r}")
        self.first_decision = first_decision
        self.initial_cash = initial_cash
        self.broker_config = copy.copy(broker_config) if broker_config is not None else BrokerConfig()
        self.broker_config._facts = {}                # what this run knows about its symbols: not shared with other runs
        self.use_cache = use_cache

        self._strategy_class: Optional[Type[Strategy]] = None
        self._strategy_params: Dict[str, Any] = {}
        self._strategy: Optional[Strategy] = None

        self._data_feeds: Dict[str, DataFeed] = {}  # symbol -> DataFeed
        self._primary_symbol: Optional[str] = None

        self.broker = SimulatedBroker(initial_cash, self.broker_config)
        self._store_instance: Optional[DataStore] = None    # the bar cache, opened on first use
        self._loader = loader if loader is not None else DataLoader(source="akshare", now=now)
        self._bar_loader = _EngineLoader(self)
        self._loading: Optional[Dict[str, Any]] = None   # set while add_data loads bars
        self._now = now
        self._repository: Optional[BarRepository] = None
        self._progress = progress
        self._should_stop = should_stop

        self._run_id = run_id or str(uuid.uuid4())[:8]
        self._run_date: Optional[str] = None
        self._data_quality_reports: Dict[str, Any] = {}
        self._warmup_info: Dict[str, Dict[str, Any]] = {}
        self._end_marks: List[Dict[str, Any]] = []
        self._stale_prices: Dict[str, Dict[str, Any]] = {}   # symbol -> days held without a bar
        self._current_day: Optional[pd.Timestamp] = None    # the day run() is simulating
        self._coverage: Dict[str, Coverage] = {}      # symbol -> what the bars are
        self._adjust: Dict[str, str] = {}
        self._kinds: Dict[str, str] = {}
        self._loaded: Dict[str, pd.DataFrame] = {}    # symbol -> the frame as handed over (copy)
        self._markets: Dict[str, MarketData] = {}     # symbol -> traded bars, events and sessions, when they are known
        self._sessions: Dict[str, pd.DatetimeIndex] = {}      # symbol -> days its exchange was open
        self._base: Optional[int] = None              # the bar of the primary symbol the first decision is made on (before_start only)
        self._base_day: Optional[pd.Timestamp] = None        # T0: the day of that bar, or after a halt the last session before the start
        self._booked: Dict[str, int] = {}             # symbol -> number of its events that were booked
        self._beside: Optional[MarketData] = None     # the traded bars of the adjusted series loaded last
        self._tickers: Dict[str, str] = {}
        self._starts: Dict[str, str] = {}             # symbol -> the first day asked for

    @property
    def _store(self) -> DataStore:
        """The local bar cache, opened (and created) only when a load needs it: an engine
        that never reads the cache (use_cache=False, a DataFrame) never creates it."""
        if self._store_instance is None:
            self._store_instance = DataStore()
        return self._store_instance

    @property
    def repository(self) -> BarRepository:
        """The bar repository over this engine's store and loader."""
        if self._repository is None:
            self._repository = BarRepository(store=self._store, loader=self._bar_loader, now=self._now)
        return self._repository

    @property
    def coverage(self) -> Dict[str, Coverage]:
        return dict(self._coverage)

    def _check_stop(self) -> None:
        if self._should_stop is not None and self._should_stop():
            raise RunCancelled("回测已取消")

    def _report(self, stage: str, detail: Any = None) -> None:
        if self._progress is not None:
            self._progress(stage, detail)

    # ------------------------------------------------------------------ #
    #  配置接口
    # ------------------------------------------------------------------ #

    def add_data(
        self,
        symbol: str,
        start_date: str,
        end_date: str,
        adjust: str = "qfq",
        df: Optional[pd.DataFrame] = None,
        is_primary: bool = True,
        warmup: int = 60,
        *,
        ticker=None,
        allow_partial: bool = False,
        allow_download: bool = True,
        market: Optional[MarketData] = None,
        actions: Optional[Iterable[CorporateAction]] = None,
        sessions: Optional[Iterable[Any]] = None,
        facts: Optional[InstrumentFacts] = None,
    ):
        """
        添加标的数据.

        Price modes (``adjust``). "real": the strategy reads prices as seen from its own day, orders fill at the prices that were
        traded, dividends, splits and rights are booked in the account. "qfq" / "hfq": everything on proportionally adjusted
        prices, events are part of the prices. "": traded prices, events ignored. A run has either real prices or not: symbols
        of both kinds do not mix.

        The requested window [start_date, end_date] is traded and measured in full:
        `warmup` bars before start_date are loaded for the indicators and are
        neither traded nor counted in the statistics. With too little history
        before the start the strategy begins once `warmup` bars exist and the
        result carries a warmup_short caveat. Without a start_date (a DataFrame
        passed as is) the first `warmup` bars of the frame are the warm-up.

        Without `df` the bars come from BarRepository under the canonical ticker
        (``symbols.resolve``; legacy cache keys are read as aliases), and the
        repository alone picks the stored series (one key, one recorded coverage
        interval). When the cache already covers [start_date, end_date] nothing
        is downloaded, not even to extend the warm-up (cached and imported data
        keep working offline): the warm-up is what that interval holds before
        the start. Earlier cached bars of another download (an adjusted-series
        seam) are never prepended: the window plus the warm-up is downloaded
        instead, and when that is not possible the warm-up stops at the start of
        the window's interval (warmup_seam and warmup_short caveats). A window
        that is not covered is downloaded with its warm-up. If that is not
        possible the run is refused, unless `allow_partial` is set: then the
        local fragment is used and the result carries an offline_cache caveat.
        The same holds for a download that leaves older adjusted rows the
        provider no longer returns among the bars (an unverified splice:
        unverified_splice caveat naming the seam) and for rows stored while
        provisional that could not be downloaded again (provisional_dropped).
        Today's bar before the exchange's close is never used (provisional_bar
        caveat), downloaded, cached or passed in as `df`. What the bars are (source, dates, hash, offline, suspected
        corporate actions) is kept as a Coverage per symbol (``coverage``).

        Args:
            symbol:         label of the symbol in this run (trades, feeds, results)
            start_date:     开始日期 "YYYY-MM-DD" ("" = 从数据第一根开始, 仅限传入 df)
            end_date:       结束日期 "YYYY-MM-DD" ("" = 到数据最后一根, 仅限传入 df)
            adjust:         价格口径 "real"/"qfq"/"hfq"/"" ("none" = "")
            df:             直接传入 DataFrame (跳过数据下载); 早于 start_date 的行用作预热. Prices of the mode; traded prices
                            for "real", and for every mode when `actions` are given
            market:         MarketData with traded bars, events and sessions, for any mode, instead of `df`
            actions:        the dividends, splits and rights of `df`
            sessions:       the days the exchange was open, for `df`: one without a bar is a halt. None: every bar is a session
                            and no other day is
            facts:          what is known about the instrument beyond its code (lot, limits, resale)
            is_primary:     是否为主标的
            warmup:         预热期 bar 数 (非负整数)
            ticker:         what to load (any form symbols.resolve accepts, or a Symbol);
                            default: `symbol`
            allow_partial:  run on the local fragment when the download fails
            allow_download: False: never download (demo, reruns that must not refresh)
        """
        if isinstance(warmup, bool) or not isinstance(warmup, numbers.Integral) or warmup < 0:
            # A negative value would slice the benchmark from the end (iloc[-n:]).
            raise ValueError(f"warmup must be a nonnegative integer, got {warmup!r}")
        # The base day T0 is a bar before the start: one is loaded even for a method without indicators.
        warmup = max(int(warmup), 1) if self.first_decision == "before_start" else int(warmup)
        adjust = normalize_mode(adjust)
        if self._adjust and (adjust == "real") != ("real" in self._adjust.values()):
            raise ValueError("one run has either real prices (adjust=\"real\") or adjusted ones for all its symbols")
        self._check_stop()
        provisional: List[str] = []
        if df is not None and market is None and (adjust == "real" or actions is not None):
            df, provisional = self._without_provisional_bars(symbol, ticker, df)
            market = self._market_from_frame(symbol, ticker, df, actions, sessions, facts)
        if market is None and adjust == "real":
            market = self._load_market(ticker if ticker is not None else symbol, start_date, end_date, warmup,
                                       allow_partial=allow_partial, allow_download=allow_download)
        if market is not None:
            self._add_market(symbol, market, ticker, start_date, end_date, adjust, is_primary, warmup, provisional)
            return
        if df is None:
            df, coverage = self._load_bars(symbol, ticker if ticker is not None else symbol,
                                           start_date, end_date, adjust, warmup,
                                           allow_partial=allow_partial, allow_download=allow_download)
        else:
            coverage = None
            df, provisional = self._without_provisional_bars(symbol, ticker, df)

        whole = df
        df, warmup_info = self._trim_to_window(df, start_date, end_date, warmup)
        if coverage is None:
            coverage = self._frame_coverage(symbol, df, start_date, end_date, adjust, warmup_info, provisional)

        self._check_quality(symbol, df, adjust)
        # Derived columns are computed here, on the exact bars the run uses, whether
        # they were downloaded, cached or passed in: same bars -> same features.
        traded, self._beside = self._beside, None
        if traded is not None and traded.raw.index.equals(whole.index):
            feed = self._adjusted_feed(symbol, df, warmup, traded)
            self._sessions[symbol] = traded.sessions
            self.broker.know_market(symbol, traded)
            self._know(symbol, facts or traded.facts)
        else:
            feed = DataFeed(symbol, self.with_features(df), warmup=warmup)
            self._know(symbol, facts)
            if sessions is not None:
                self._sessions[symbol] = pd.DatetimeIndex([as_day(day) for day in sessions])
        self._take(symbol, feed, coverage, adjust, warmup_info, ticker, start_date, is_primary)

    def _check_quality(self, symbol: str, df: pd.DataFrame, adjust: str) -> None:
        quality_report = validate_daily_bars(df, symbol=symbol, adjust=adjust)
        self._data_quality_reports[symbol] = quality_report
        quality_report.raise_if_failed()
        for warning in quality_report.warnings:
            logger.warning("[Engine] 数据质量警告 %s: %s", symbol, warning)

    def _know(self, symbol: str, facts: Optional[InstrumentFacts]) -> None:
        self.broker.config.know(symbol, facts)

    def _take(self, symbol: str, feed: DataFeed, coverage: Optional[Coverage], adjust: str, warmup_info: Dict[str, Any],
              ticker, start_date: str, is_primary: bool) -> None:
        """Make ``feed`` a symbol of the run."""
        self._data_feeds[symbol] = feed
        self._loaded[symbol] = feed._df.copy(deep=True)
        self._warmup_info[symbol] = warmup_info
        self._coverage[symbol] = coverage
        self._adjust[symbol] = adjust
        self._kinds[symbol] = self._kind_of(ticker if ticker is not None else symbol)
        self._tickers[symbol] = coverage.ticker if coverage is not None and coverage.source != "dataframe" else self._ticker_of(symbol, ticker)
        if self.first_decision == "before_start":
            # T0, the last bar before the start (run() moves it when an indicator needs more bars).
            first = pd.Timestamp(start_date) if start_date else feed.days[min(feed.warmup, feed.total_bars - 1)]
            feed.warmup = max(sum(day < first for day in feed.days) - 1, 0)
            self._starts[symbol] = as_day(first)
        if adjust == "real":
            self.broker.use_real_prices(symbol)
        else:
            # Limits are compared on the same series, as a ratio, when prices are adjusted and the traded ones not known.
            self.broker.set_price_basis(symbol, "adjusted" if adjust in ("qfq", "hfq") else "raw")

        feed.sessions = self._sessions.get(symbol)               # the exchange's calendar, for bars.last_of_month and the like

        if is_primary or self._primary_symbol is None:
            self._primary_symbol = symbol

        logger.info(f"[Engine] 添加数据: {symbol} ({feed.total_bars} 个交易日, 其中预热 {warmup_info['available']} 根)")

    # -- traded bars with their events ---------------------------------- #

    def _ticker_of(self, symbol: str, ticker) -> str:
        try:
            return resolve(ticker if ticker is not None else symbol).ticker
        except ValueError:
            return str(symbol)

    def _market_from_frame(self, symbol: str, ticker, df: pd.DataFrame, actions, sessions, facts) -> MarketData:
        """MarketData of traded bars passed in. The reference prices take the ticks of the instrument."""
        self._check_quality(symbol, df, "qfq")
        self._know(symbol, facts)
        terms = Terms(symbol, self.broker.config, real=True)
        return MarketData.build(self._ticker_of(symbol, ticker), df, actions or (), sessions=sessions, facts=facts,
                                tick=lambda day, price: float(terms.tick(day, price)))

    def _load_market(self, ticker, start_date: str, end_date: str, warmup: int, *, allow_partial: bool, allow_download: bool) -> MarketData:
        """Traded bars, events and sessions from the repository, under the rules of _load_bars."""
        if not start_date or not end_date:
            raise ValueError("加载行情需要开始和结束日期 (YYYY-MM-DD)")
        sym, scratch = resolve(ticker), None
        self._loading = {"invalid": None, "downloaded": False}
        try:
            if not self.use_cache:
                scratch = tempfile.TemporaryDirectory(prefix="backtest-bars-")
            repository = self.repository if scratch is None else BarRepository(
                store=_store_module.DataStore(os.path.join(scratch.name, "bars.sqlite")), loader=self._bar_loader, now=self._now)
            market = repository.load_market(sym, start_date, end_date, warmup_bars=warmup, allow_download=allow_download)
            if self.use_cache and not self._loading["downloaded"]:
                self._report("prepare_data", "cache")
        except BarsUnavailableError as exc:
            if self._loading["invalid"] is not None:
                raise self._loading["invalid"]
            raise MarketDataUnavailableError(str(exc)) from exc
        finally:
            self._loading = None
            if scratch is not None:
                scratch.cleanup()
        coverage = market.coverage
        if coverage is not None and not allow_partial:
            if coverage.offline:
                raise MarketDataUnavailableError(self._uncovered_message(sym, start_date, end_date, "", coverage))
            self._refuse_incomplete(sym, "", coverage)
        return market

    def _add_market(self, symbol: str, market: MarketData, ticker, start_date: str, end_date: str, adjust: str, is_primary: bool,
                    warmup: int, provisional: List[str]) -> None:
        if end_date and market.sessions[-1] > pd.Timestamp(end_date):
            market = market.cut(end_date)
        self._check_quality(symbol, market.raw, "" if adjust == "" else "qfq")       # "": its warnings are about events nobody books
        self._know(symbol, market.facts)
        coverage, real = market.coverage, adjust == "real"
        frame = market.frame("hfq" if real else adjust)
        info = self._trim_to_window(frame, start_date, end_date, warmup)[1]
        # Every bar before the start is warm-up, in every mode: more of them only make the indicators better.
        before = max(int((frame.index < pd.Timestamp(start_date)).sum()) if start_date else 0, warmup)
        feed = self._real_feed(symbol, market, before) if real else self._adjusted_feed(symbol, frame, before, market)
        if coverage is None:
            coverage = self._frame_coverage(symbol, market.raw if real else frame, start_date, end_date, adjust, info, provisional)
        self._sessions[symbol], self._markets[symbol] = market.sessions, market
        self.broker.know_market(symbol, market)
        self._take(symbol, feed, coverage, adjust, info, ticker if ticker is not None else market.ticker, start_date, is_primary)

    @staticmethod
    def _listed_at(market: MarketData) -> Optional[int]:
        """Row of the first trading day after the listing, when the data show it."""
        if market.listed is None:
            return None
        at = int(market.raw.index.searchsorted(pd.Timestamp(market.listed)))
        return at if at < len(market.raw) and as_day(market.raw.index[at]) == market.listed else None

    def _priced(self, frame: pd.DataFrame, market: MarketData) -> pd.DataFrame:
        """``frame`` with every feature. Its average price is the traded one on the scale of the frame: money / shares of an
        adjusted frame would miss what was paid out."""
        raw = market.raw.loc[frame.index]
        frame = frame.copy()
        frame["vwap"] = raw["amount"] / raw["volume"].where(raw["volume"] > 0) * (frame["close"] / raw["close"])
        return self.with_features(frame)

    def _real_feed(self, symbol: str, market: MarketData, warmup: int) -> DataFeed:
        return DataFeed(symbol, self._priced(market.frame("hfq"), market), warmup=warmup, factors=market.factors,
                        share_factors=market.share_factors, raw=market.raw, reference=market.reference, listed=self._listed_at(market))

    def _adjusted_feed(self, symbol: str, frame: pd.DataFrame, warmup: int, market: MarketData) -> DataFeed:
        """An adjusted (or unadjusted) frame with the traded bars beside it, which the limit prices are made of."""
        listed, dropped = self._listed_at(market), int(market.raw.index.searchsorted(frame.index[0])) if len(frame) else 0
        return DataFeed(symbol, self._priced(frame, market), warmup=warmup, raw=market.raw.loc[frame.index],
                        reference=market.reference.loc[frame.index], listed=None if listed is None else listed - dropped)

    def loaded_frame(self, symbol: str) -> pd.DataFrame:
        """A copy of the frame add_data handed to `symbol`'s feed: the bars the run
        uses (warm-up included) plus the engine's derived features, as they were
        before any strategy ran (real mode: the traded bars, features in each day's own prices). Whatever a strategy does to its feed's frame
        (add_factor, overwriting a column) never reaches it. A new copy each call;
        KeyError for a symbol that was not added."""
        return self._loaded[symbol].copy(deep=True)

    @staticmethod
    def warmup_calendar_days(warmup: int) -> int:
        """Calendar days loaded before the start to hold `warmup` trading days
        (the repository's rule; it reaches further back when they are not enough)."""
        return _repository_warmup_days(warmup)

    def _load_bars(self, symbol: str, ticker, start_date: str, end_date: str, adjust: str, warmup: int,
                   *, allow_partial: bool, allow_download: bool):
        """(bars from the warm-up through end_date, Coverage), always through a
        BarRepository: its validation, warm-up and provisional-bar rules apply to
        every run (today's bar before the close is never simulated or cached)."""
        if not start_date or not end_date:
            raise ValueError("加载行情需要开始和结束日期 (YYYY-MM-DD)")
        sym = resolve(ticker)
        self._loading = {"invalid": None, "downloaded": False}
        try:
            if not self.use_cache:
                bars, coverage = self._load_direct(sym, start_date, end_date, adjust, warmup,
                                                   allow_download=allow_download)
            else:
                bars, coverage = self._load_cached(sym, start_date, end_date, adjust, warmup,
                                                   allow_partial=allow_partial, allow_download=allow_download)
        finally:
            self._loading = None
        if not allow_partial:
            self._refuse_incomplete(sym, adjust, coverage)
        return bars, coverage

    @staticmethod
    def _refuse_incomplete(sym, adjust: str, coverage: Coverage) -> None:
        """Without allow_partial, bars the repository marked incomplete are not run on
        (offline bars are refused in _load_cached): an unverified splice of two
        downloads (their adjustment anchors could not be compared) anywhere in the
        bars, or provisional rows dropped inside the window."""
        label = f"{sym.ticker} ({adjust or '不复权'})"
        if coverage.unverified:
            raise MarketDataUnavailableError(
                f"{label} 本地缓存里 {', '.join(coverage.unverified[:5])} 的 K 线来自更早的一次下载, 本次下载没有这些"
                f"日期, 无法核对复权锚点; 数据在 {', '.join(coverage.splice_seams[:5])} 处拼接了两次下载, 锚点不同就会"
                f"出现假的涨跌. 未用未经核对的拼接数据运行; 请重新下载完整区间 (或允许使用不完整数据)."
            )
        start, end = coverage.requested_start, coverage.requested_end
        missing = [day for day in coverage.dropped_provisional if start <= day <= end]
        if missing:
            raise MarketDataUnavailableError(
                f"{label} {', '.join(missing[:5])} 的 K 线是当天收盘前取得或存入的临时数据, 不是当天最终的 K 线, "
                f"也没能重新下载; 未用不完整的数据运行. 请联网重试.")

    def _load_cached(self, sym, start_date: str, end_date: str, adjust: str, warmup: int,
                     *, allow_partial: bool, allow_download: bool):
        """Through the engine's BarRepository. The repository alone decides which stored
        series serves the window and its warm-up (one key, one coverage interval: a
        cached window is not re-downloaded for the warm-up, and warm-up bars from
        another download are never prepended; see data/repository.py), and the
        Coverage it returns describes exactly those bars. Partial bars (offline) are
        refused unless allow_partial."""
        try:
            bars, coverage = self.repository.load(sym, start_date, end_date, adjust, warmup_bars=warmup,
                                                  allow_download=allow_download)
        except BarsUnavailableError as exc:
            raise MarketDataUnavailableError(str(exc)) from exc
        if not self._loading["downloaded"]:
            self._report("prepare_data", "cache")
        if coverage.offline and not allow_partial:
            raise MarketDataUnavailableError(self._uncovered_message(sym, start_date, end_date, adjust, coverage))
        self._beside = self._traded_bars(self.repository, sym, start_date, end_date, warmup)
        logger.info("[Engine] %s %s~%s: %s, %d 根 (source %s)", sym.ticker, coverage.first, coverage.last,
                    "缓存" if coverage.cached else "下载", coverage.rows, coverage.source)
        return bars, coverage

    @staticmethod
    def _traded_bars(repository, sym, start_date: str, end_date: str, warmup: int) -> Optional[MarketData]:
        """The traded bars and the sessions of a series that was loaded in another mode, when the store has them: price limits
        are set in traded prices, and only the calendar shows a halt. Never a reason to download or to fail."""
        try:
            return repository.load_market(sym, start_date, end_date, warmup_bars=warmup, allow_download=False)
        except (BarsUnavailableError, ValueError):
            return None

    def _load_direct(self, sym, start_date: str, end_date: str, adjust: str, warmup: int, *, allow_download: bool):
        """use_cache=False: the same BarRepository load over a throwaway store, so the
        local cache is neither read nor written."""
        state = self._loading
        with tempfile.TemporaryDirectory(prefix="backtest-bars-") as folder:
            scratch = BarRepository(store=_store_module.DataStore(os.path.join(folder, "bars.sqlite")),
                                    loader=self._bar_loader, now=self._now)
            try:
                bars, coverage = scratch.load(sym, start_date, end_date, adjust, warmup_bars=warmup,
                                              allow_download=allow_download)
            except BarsUnavailableError as exc:
                if state is not None and state["invalid"] is not None:
                    raise state["invalid"]          # the provider's bars failed the quality gate
                raise MarketDataUnavailableError(msg("{exc} (未启用本地缓存)", exc=exc)) from exc
            self._beside = self._traded_bars(scratch, sym, start_date, end_date, warmup)
        logger.info("[Engine] %s %s~%s: 下载 (不写缓存), %d 根 (source %s)", sym.ticker, coverage.first,
                    coverage.last, coverage.rows, coverage.source)
        return bars, dataclasses.replace(coverage, store_key="", cached=False)

    def _without_provisional_bars(self, symbol: str, ticker, df: pd.DataFrame):
        """(df without the bars that are not final at the engine's clock, their dates).

        The rule every other path follows (data.store.bar_final_at): a bar dated
        today before the market's close is final - in the exchange's own time zone,
        whatever time of day the row is stamped with - is provisional and never
        simulated. A frame passed in has no fetch time, so it is judged now."""
        if df is None or df.empty or not isinstance(df.index, pd.DatetimeIndex):
            return df, []
        now = self._now() if self._now is not None else None
        final_day = _store_module.DataStore.last_complete_day(now, self._market_of(symbol, ticker))
        late = df.index.normalize() > final_day
        if not late.any():
            return df, []
        dates = sorted({_day(day) for day in df.index[late]})
        logger.info("[Engine] %s: 去掉了 %s 的临时 K 线 (收盘前, 不是当天最终数据)", symbol, ", ".join(dates))
        return df[~late], dates

    def _market_of(self, symbol: str, ticker) -> Optional[str]:
        """CN / HK / US of the instrument (the configured market for a label that does
        not resolve), None when unknown."""
        try:
            return resolve(ticker if ticker is not None else symbol).market
        except ValueError:
            pass
        try:
            return {"a_share": "CN", "hk": "HK", "us": "US"}.get(self.broker.config.market_for(symbol))
        except ValueError:
            return None

    def _frame_coverage(self, symbol: str, df: pd.DataFrame, start_date: str, end_date: str,
                        adjust: str, warmup_info: Dict[str, Any], provisional: Optional[List[str]] = None) -> Coverage:
        """Coverage of a DataFrame passed in (source "dataframe"); `provisional`: dates
        of bars left out because they were not final yet."""
        dated = isinstance(df.index, pd.DatetimeIndex) and len(df)
        suspected = []
        if adjust == "" and dated:
            try:
                suspected = [e.date for e in scan_corporate_action_gaps(df, symbol=symbol)]
            except Exception:       # an unknown label (e.g. "TEST") is scanned without a board
                suspected = [e.date for e in scan_corporate_action_gaps(df)]
        return Coverage(
            ticker=str(symbol), adjust=adjust, source="dataframe",
            requested_start=start_date or (_day(df.index[0]) if dated else ""),
            requested_end=end_date or (_day(df.index[-1]) if dated else ""),
            first=_day(df.index[0]) if dated else None, last=_day(df.index[-1]) if dated else None,
            rows=len(df), complete=True, offline=False, fetched_at=None,
            sha256=bars_sha256(df) if dated else "", warmup_bars=warmup_info.get("bars", 0),
            warmup_rows=warmup_info.get("available", 0), suspected_corporate_actions=suspected,
            provisional_last_bar=bool(provisional),
            warnings=[f"去掉了 {', '.join(provisional)} 的 K 线: 收盘价确定之前的临时数据, 不是当天最终的 K 线"]
            if provisional else [],
        )

    @staticmethod
    def _kind_of(ticker) -> str:
        try:
            return resolve(ticker).kind
        except ValueError:
            return "stock"

    @staticmethod
    def with_features(df: pd.DataFrame) -> pd.DataFrame:
        """Add the derived feature columns (returns, prev_close, change, ma_*, ema_*,
        macd_*, rsi_14, hist_vol_20, bb_*_20, atr_14, volume/amount means, vwap).

        Columns the frame already has are kept as they are. Every feature is a
        rolling or shifted value, so a bar's features only use that bar and
        earlier ones.
        """
        if df.empty:
            return df
        computed = DataCleaner(df).add_returns().add_derived_features().add_feature_cache().result
        out = df.copy()
        for column in computed.columns:
            if column not in out.columns:
                out[column] = computed[column]
        return out

    @staticmethod
    def _trim_to_window(df: pd.DataFrame, start_date: str, end_date: str, warmup: int):
        """Keep at most `warmup` bars before start_date (all of them when there are
        fewer), then the window up to end_date."""
        if df.empty or not isinstance(df.index, pd.DatetimeIndex):
            # Nothing to trim; validate_daily_bars reports a missing date index.
            return df, {"bars": warmup, "available": 0, "requested_start": start_date or None, "first_date": None}
        if end_date:
            df = df[df.index.normalize() <= pd.Timestamp(end_date).normalize()]
        if start_date:
            start = pd.Timestamp(start_date).normalize()
            before = df[df.index.normalize() < start]
            # max(.., 0): with fewer bars than `warmup`, len - warmup is negative and
            # iloc[-k:] would keep only the last k of them.
            kept = before.iloc[max(len(before) - warmup, 0):] if warmup > 0 else before.iloc[0:0]
            df = pd.concat([kept, df[df.index.normalize() >= start]])
            available = len(kept)
        else:
            available = min(warmup, len(df))
        first = df.index[warmup] if len(df) > warmup else None
        info = {
            "bars": warmup,
            "available": available,
            "requested_start": start_date or None,
            "first_date": first.strftime("%Y-%m-%d") if first is not None else None,
        }
        return df, info

    def _uncovered_message(self, sym, start_date, end_date, adjust, coverage: Coverage) -> str:
        recorded = []
        for key in self._store.stored_symbols(sym.store_keys):
            try:
                recorded += [f"{start}~{end}" for start, end, _ in self._store.get_coverage(key, adjust)]
            except Exception:
                pass
        reasons = [w.split("; ", 1)[1] for w in coverage.warnings if w.startswith("离线") and "; " in w]
        return (
            f"{sym.ticker} ({adjust or '不复权'}) {start_date}~{end_date} 的行情不在本地缓存已记录的完整区间内 "
            f"(已记录: {', '.join(recorded) or '无'}; 本地只有 {coverage.first}~{coverage.last}), "
            f"{reasons[0] if reasons else '未能下载'}. "
            f"未使用不完整的缓存数据运行; 请联网重试, 或导入覆盖该区间的 CSV."
        )

    def add_strategy(
        self,
        strategy_class: Type[Strategy],
        **params,
    ):
        """
        添加策略.
        
        Args:
            strategy_class: 策略类
            **params:       覆盖策略默认参数
        """
        self._strategy_class = strategy_class
        self._strategy_params = params

    # ------------------------------------------------------------------ #
    #  下单接口 (由策略调用)
    # ------------------------------------------------------------------ #

    def whole_lots(self, symbol: str, quantity: float) -> float:
        """The largest sale of at most ``quantity`` shares that the exchange takes, out of what is held; 0 when that is less than a lot.
        A quantity below 0 is a purchase beside what is held: whole lots of it, below 0 as well."""
        held = self.broker.get_position(symbol)
        return self.broker_config.lot_rule_for(symbol).round_sell(quantity, held.quantity) if held else 0

    def submit_order(
        self,
        strategy: Strategy,
        symbol: str,
        direction: str,
        quantity: Optional[float],
        price: float,
        order_type: str,
        pct_cash: Optional[float] = None,
        *,
        weight: Optional[float] = None,
        stop_pct: Optional[float] = None,
        target_pct: Optional[float] = None,
        trailing_pct: Optional[float] = None,
        not_before=None,
        reason: Optional[str] = None,
    ) -> Optional[Order]:
        """处理策略下单请求"""
        self._check_order(quantity, pct_cash, weight, reason, stop_pct=stop_pct, target_pct=target_pct, trailing_pct=trailing_pct)
        feed = self._data_feeds.get(symbol)
        if feed is None or feed.current_bar is None:
            return None

        signal_day, sized = self._signal_day(feed), quantity is None and direction == "buy" and (pct_cash is not None or weight is not None)
        # "Own it from that day on": bought further on the days after when one day's volume does not give it all.
        holds = sized and weight is not None and not_before not in (None, "") and order_type == "market" and not (stop_pct or target_pct or trailing_pct)
        order = (HoldEntry if holds else Order)(
            order_id=self.broker.new_id("o"), symbol=symbol, direction=direction, order_type=order_type, quantity=0, price=price,
            timestamp=signal_day, not_before=self._first_day(not_before, feed) if direction == "buy" else None,
            stop_pct=stop_pct, target_pct=target_pct, trailing_pct=trailing_pct,
            exit_reason=reason if direction == "sell" else None)
        if sized:
            order.pct_cash, order.weight = pct_cash, weight
            # Whole lots whose cost plus commission, taxes and levies fit in the budget, at the symbol's last close
            # (on a day it has no bar, the close before).
            last_price = self.broker.ledger.marks.get(symbol, feed.current_bar.close)
            quantity = self.broker.affordable_quantity(symbol, last_price, self.broker.budget(pct_cash, weight), signal_day, order_type)
            if quantity <= 0 and order.not_before is None:
                self.broker.log_unaffordable(order, last_price, signal_day)
                return None
        elif quantity is None:
            # 卖出时, 默认全部持仓
            pos = self.broker.get_position(symbol)
            quantity = pos.quantity if pos else 0
        if self.broker.ledger.exact and math.isfinite(quantity):
            quantity = math.floor(quantity + 1e-9)          # shares are whole; a sale of a part of one is no sale
        if quantity <= 0 and not (sized and order.not_before is not None):
            return None

        order.quantity = quantity
        submitted = self.broker.submit_order(order)
        if submitted.status == "rejected":
            strategy.log(msg("委托没有发出：{side} {symbol}，数量 {quantity}，价格 {price}，类型 {kind}。请检查这些数。",
                             side=msg("买入") if direction == "buy" else msg("卖出"), symbol=symbol, quantity=quantity, price=price,
                             kind=order_type), level="warn")
        elif direction == "sell":                           # sold from: the purchase that still goes on is over
            for old in self.broker.pending_orders(symbol):
                if isinstance(old, HoldEntry) and old.begun and self.broker.cancel_order(old, self._current_day):
                    strategy.on_order(old)
        strategy.on_order(submitted)
        return submitted

    def _first_day(self, not_before, feed: DataFeed) -> Optional[str]:
        """``not_before`` as a day. At the first decision after a halt the bar the strategy counts from is an old one: "from tomorrow on" is then
        the day after T0."""
        if not_before is None or not_before == "":
            return None
        try:
            first = as_day(not_before)
            if self._current_day is not None and self._current_day == self._base_day and _day(feed.current_bar.date) < _day(self._base_day):
                first = max(first, _day(self._base_day + pd.Timedelta(days=1)))
            return first
        except ValueError:
            raise StrategyError(msg("not_before 要写成日期，收到的是 {value}。", value=repr(not_before)), kind="order",
                                hint=msg("请写成 not_before=\"2024-06-05\" 这样的年-月-日。")) from None

    @staticmethod
    def _check_order(quantity, pct_cash, weight, reason, **exits) -> None:
        """StrategyError for an order that cannot be meant."""
        def number(value) -> bool:
            return isinstance(value, numbers.Real) and not isinstance(value, bool) and math.isfinite(value)

        for name, value in (("quantity", quantity), ("pct_cash", pct_cash), ("weight", weight), *exits.items()):
            if value is not None and not number(value) and not (name == "quantity" and value != value):
                raise StrategyError(msg("下单时 {name} 不是一个数：{value}。", name=name, value=repr(value)), kind="order",
                                    hint=msg("常见的原因是指标还没有数值，或者除以了 0。请先检查这个数，再下单。"))
        if sum(value is not None for value in (quantity, pct_cash, weight)) > 1 and weight is not None:
            raise StrategyError(msg("买多少只能写一种：quantity、pct_cash、weight 里选一个。"), kind="order",
                                hint=msg("例如 buy(weight=0.5) 是用一半的总资产买入。"))
        if weight is not None and not 0 <= weight <= 1:
            raise StrategyError(msg("weight 要在 0 和 1 之间，收到的是 {value}。", value=weight), kind="order",
                                hint=msg("0.5 是一半的总资产，1 是全部。"))
        for name, value in exits.items():
            if value is not None and (value < 0 or name != "target_pct" and value >= 100):
                raise StrategyError(msg("{name} 是百分之几，要大于 0、小于 100，收到的是 {value}。", name=name, value=value), kind="order",
                                    hint=msg("8 是 8%。不要写成负数。"))
        if reason not in (None, "signal", "max_hold"):
            raise StrategyError(msg("卖出的 reason 只能是 \"signal\" 或 \"max_hold\"，收到的是 {value}。", value=repr(reason)), kind="order",
                                hint=msg("想记下别的原因，请用 self.log(\"...\")。"))

    def _note_stale_prices(self, day, moved: List[str], last_bars: Dict[str, Any]) -> None:
        """Count a day on which a held symbol has no bar and is valued at its last close."""
        for sym, pos in self.broker.positions.items():
            if pos.quantity > 0 and sym not in moved and sym in last_bars:
                mark = self._stale_prices.setdefault(sym, {"symbol": sym, "days": 0, "first": None, "last": None})
                mark["days"] += 1
                mark["first"] = mark["first"] or _day(day)
                mark["last"] = _day(day)

    def _signal_day(self, feed: DataFeed):
        """The day an order is sent: the day being simulated (a symbol without a bar
        that day still has yesterday's bar as its current one)."""
        return self._current_day if self._current_day is not None else feed.current_bar.date

    def get_position(self, symbol: str) -> Optional[Position]:
        return self.broker.get_position(symbol)

    @property
    def cash(self) -> float:
        return self.broker.cash

    @property
    def total_value(self) -> float:
        return self.broker.total_value

    @property
    def current_day(self) -> Optional[str]:
        """The session run() is simulating (YYYY-MM-DD); None outside a run."""
        return None if self._current_day is None else _day(self._current_day)

    def submit_exit(self, strategy: Strategy, symbol: str, kind: str, price: float,
                    quantity: Optional[float] = None) -> Optional[Order]:
        """Place a stop or target sell for `symbol`, replacing the working one of that kind."""
        self._check_order(quantity, None, None, None)
        feed = self._data_feeds.get(symbol)
        if feed is None or feed.current_bar is None:
            return None
        for old in self.broker.pending_orders(symbol):
            if old.order_type == kind:
                old.reason = "replaced"
                if self.broker.cancel_order(old, self._current_day):
                    strategy.on_order(old)
        order = Order(
            order_id=self.broker.new_id("o"),
            symbol=symbol,
            direction="sell",
            order_type=kind,
            quantity=float(quantity) if quantity is not None else 0.0,
            price=float(price),
            timestamp=self._signal_day(feed),
            follow_position=quantity is None,
        )
        submitted = self.broker.submit_order(order)
        strategy.on_order(submitted)
        return submitted

    def get_pending_orders(self, symbol: Optional[str] = None) -> List[Order]:
        """Working orders of the strategy (the purchases of reinvested dividends are the engine's own)."""
        return [order for order in self.broker.pending_orders(symbol) if order.order_type != "reinvest"]

    def cancel_order(self, order: Order) -> bool:
        return self.broker.cancel_order(order, self._current_day)

    # ------------------------------------------------------------------ #
    #  运行引擎
    # ------------------------------------------------------------------ #

    def run(self) -> "BacktestResult":
        """
        执行回测. 返回 BacktestResult 对象.

        The run walks the trading days of all loaded symbols together (the union
        of their dates and, where the caller gave them, of their exchanges'
        sessions). Order of events inside one day T, P being the day before:

          0. Before the open: dated entries (not_before) that may fill on T are
             sized with P's close and P's cash, but for those that only want to
             own the stock from then on (broker.simulated.HoldEntry): they are
             sized at the open that sells them the first shares, and go on
             buying at the opens after it. The cash of P earns interest for
             the calendar days since (cash_rate). Real prices only: corporate
             actions with an ex-date after P and up to T are booked for the
             shares held, also for a symbol that is halted on T, and working
             orders are restated.
          1. Bars: every symbol with a bar dated T moves to it; the others keep
             their last bar.
          2. Matching, for every symbol, before any callback: orders working
             before T are matched against T's bar (SimulatedBroker.process_bars:
             market orders at the open, gaps through stops, then stops, limits
             and targets inside the bar). The opening fills of every symbol come
             before any symbol's fills inside the bar, each in the order the
             orders were sent (all sales at the open before all
             purchases), whatever the order the data was added in: cash
             from a sale inside the bar never pays for a purchase at that
             morning's open. A symbol without a bar on T while its
             market traded is suspended: its purchases end, its sales go on
             waiting (the day does not count for their lifetime), stops,
             targets, dated entries and a HoldEntry wait. On a day its market
             was closed (only other markets traded) its orders just wait.
             Then dividends that are due become cash: they can be spent from
             the next open on.
          3. Valuation at T's close; a held symbol without a bar on T is valued
             at its last close, restated by corporate actions since (counted in
             ``stale_valuations``, with a caveat). Trailing lines move up for T's
             highs; they count from the next bar on.
          4. Callbacks: on_corporate_action for the events of step 0, then
             on_order / on_trade for everything step 2 changed,
             symbol by symbol in the order the data was added. They run at T's
             close, after all of T's matching: an order or a cancellation sent
             from a callback takes effect from that symbol's next bar and can
             never use any price of bar T, whatever symbol it is for.
          5. Equity is recorded for T once the primary symbol's warm-up is over.
          6. on_bar(), only on a day the primary symbol has a bar (after its
             warm-up). On a day it has none (suspended, or its market closed
             while another symbol's traded) on_bar is not called - the primary
             data has nothing new, and a strategy would read yesterday's bar
             again - but steps 2-5 run for every symbol. Orders sent from
             on_bar are matched from the next bar on.

        With first_decision="before_start" the last session before the start (or the
        first one on which every indicator the strategy declared has a value) gets
        an on_bar too: its orders fill on the first day of the window, and the
        equity starts with the capital on that day (BacktestResult.base_date). When
        the primary symbol was halted that day, the last bar before the halt is what
        the strategy reads, and the months of the halt are no part of the run: no
        interest, no equity. Corporate actions since that bar are booked in the first
        session after T0, so orders sent in its prices are restated with it.

        After the last day, orders still working are logged as open_at_end, and
        each open position is valued at its own last close (end_mark; blocked
        "suspended" when its market traded after that bar, "limit_down" on a
        one-price limit-down board, "t_plus_one" for A-shares bought that day,
        with blocked_quantity the shares the reason applies to).
        """
        if self._strategy_class is None:
            raise ValueError("请先调用 add_strategy() 添加策略")
        if not self._data_feeds:
            raise ValueError("请先调用 add_data() 添加数据")

        self._run_date = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        logger.info(f"[Engine] 开始回测 run_id={self._run_id}")

        # 初始化策略
        self._strategy = self._strategy_class()
        self._strategy.parameters = {
            **self._strategy.parameters,
            **self._strategy_params,
        }
        primary_feed = self._data_feeds[self._primary_symbol]
        views = {sym: FeedView(feed) for sym, feed in self._data_feeds.items()}
        self._strategy._set_engine(_Desk(self))
        self._strategy._set_data(views[self._primary_symbol], views, feed=primary_feed)
        self._strategy.on_init()
        self._strategy.on_start()

        # 重置所有 feed
        for feed in self._data_feeds.values():
            feed.reset()
        if self.first_decision == "before_start":
            self._place_base(primary_feed)

        # Snapshot existing feed state; an engine instance represents one run.
        if self.broker.trades or self.broker.equity_curve:
            raise ValueError("Create a new engine for each independent run")

        calendar, open_on = self._calendar()
        try:
            self._simulate(calendar, open_on, primary_feed)
            self._close_everything(calendar)
            self._strategy.on_stop()
        except StrategyError as exc:
            if exc.problem["bar_date"] is None and self._current_day is not None:
                exc.problem["bar_date"] = _day(self._current_day)
            raise
        finally:
            self._current_day = None
        self.broker.ledger.check()
        logger.info(
            f"[Engine] 回测完成 共 {len(calendar)} bars, "
            f"成交 {len(self.broker.trades)} 笔"
        )

        return BacktestResult(
            run_id=self._run_id,
            run_date=self._run_date,
            strategy_name=self._strategy.name,
            strategy_params=self._strategy.parameters,
            primary_symbol=self._primary_symbol,
            broker=self.broker,
            strategy=self._strategy,
            data_feeds=self._data_feeds,
            data_quality_reports=self._data_quality_reports,
            warmup_info=self._warmup_info,
            end_marks=self._end_marks,
            coverage=self._coverage,
            adjust=self._adjust,
            kinds=self._kinds,
            stale_valuations=list(self._stale_prices.values()),
            markets=self._markets,
            tickers=self._tickers,
            base=self._base,
            base_day=None if self._base_day is None else _day(self._base_day),
            starts=self._starts,
        )

    def _place_base(self, feed: DataFeed) -> None:
        """The bar of the first decision: the last one before the start, or the first one on which every indicator the strategy declared has a
        value. T0 is the last session before the start when that bar is from before a halt."""
        for other in self._data_feeds.values():
            ready = other.ready_at()
            if ready is not None:
                at = ready if other is feed else sum(day < other.days[ready] for day in feed.days)
                feed.warmup = max(feed.warmup, min(at, feed.total_bars - 2))
        self._base = feed.warmup
        bar, start = pd.Timestamp(feed.days[self._base]).normalize(), pd.Timestamp(self._starts[self._primary_symbol])
        known, self._base_day = self._sessions.get(self._primary_symbol), bar
        halted = known[(known > bar) & (known < start)] if known is not None else ()
        if len(halted):
            self._base_day = halted[-1].normalize()
        elif start - bar > LONGEST_CLOSURE and self._coverage[self._primary_symbol].source != "dataframe":
            self._base_day = start - pd.offsets.BDay(1)      # a halt from years whose calendar is not known

    def _calendar(self):
        """(every session of the run in order, {market: its sessions}). A symbol's market was open on the days its calendar
        names and on every day one of the market's symbols has a bar."""
        open_on: Dict[str, set] = {}
        for sym, feed in self._data_feeds.items():
            days = pd.DatetimeIndex(feed.days).normalize()
            if sym in self._sessions:
                known = self._sessions[sym]
                days = days.union(known[known >= days[0]])
            if sym == self._primary_symbol and self._base_day is not None:
                days = days.union(pd.DatetimeIndex([self._base_day]))
            open_on.setdefault(self.broker.config.market_for(sym), set()).update(days)
        return sorted(set().union(*open_on.values())), open_on

    def _simulate(self, calendar, open_on: Dict[str, set], primary_feed: DataFeed) -> None:
        """Every session of the run, in the order run() describes."""
        feeds, broker, strategy = self._data_feeds, self.broker, self._strategy
        markets = {sym: broker.config.market_for(sym) for sym in feeds}
        self._last_bars: Dict[str, Any] = {}
        self._market_days: Dict[str, pd.Timestamp] = {}      # market -> the last day it traded
        total_days, previous = max(len(calendar), 1), None   # previous: the session before, once the account runs
        days = {sym: [day.normalize() for day in feed.days] for sym, feed in feeds.items()}
        begins = self._base_day if self._base_day is not None else \
            days[self._primary_symbol][primary_feed.warmup] if primary_feed.warmup < primary_feed.total_bars else None
        decided = days[self._primary_symbol][self._base] if self._base is not None else begins       # the bar of the first decision
        for count, day in enumerate(calendar):
            self._check_stop()
            if self._progress is not None and count % 50 == 0:
                self._report("simulate", round(count / total_days, 3))
            self._current_day = day
            open_symbols = [sym for sym in feeds if day in open_on[markets[sym]]]
            self._market_days.update((markets[sym], day) for sym in open_symbols)

            # 0. Before the open: dated entries are sized, interest, corporate actions.
            if previous is not None:
                broker.size_dated_entries(open_symbols, _day(day), _day(previous))
                broker.accrue(self._primary_symbol, previous, day)
            since = open_symbols if begins is None or not decided < day <= begins else [sym for sym in open_symbols if sym != self._primary_symbol]
            booked = self._book_events(since, day, recorded=begins is not None and (day > begins or day == begins and self._base is None))

            # 1. Bars of day T.
            moved = {}
            for sym, feed in feeds.items():
                following = feed.current_index + 1
                if following < feed.total_bars and days[sym][following] == day:
                    feed.advance()
                    moved[sym] = self._last_bars[sym] = feed.session_bar()

            # 2. Matching for every symbol (yesterday's signals, today's prices): the
            #    opening fills of all symbols, then the fills inside the bar. Then dividends that are due become cash.
            matched = broker.process_bars(moved)
            for sym in open_symbols:
                if sym not in moved:
                    matched[sym] = ([], broker.process_missing_bar(sym, day))
            broker.settle(day)

            # 3. Valuation at the close (a symbol without a bar today: its last close, restated by the events since).
            for sym, bar in moved.items():
                broker.update_positions_price(sym, bar.close)
            broker.move_trailing_lines(moved)

            # 4. Callbacks, after all of T's matching.
            for row in booked:
                strategy.on_corporate_action(EventView(row), row["price_factor"])
            for sym in feeds:
                if sym in matched:
                    self._tell(*matched[sym])

            # 预热期只用于指标: 不交易, 也不记录净值 (统计从第一根可交易 bar 起)
            if begins is not None and day >= begins:
                self._note_stale_prices(day, moved, self._last_bars)
                broker.record_equity(day, {})                     # 5.
                previous = day
                if self._primary_symbol in moved or day == self._base_day:
                    strategy.on_bar()                             # 6.

    def _book_events(self, symbols: List[str], day, recorded: bool) -> List[Dict[str, Any]]:
        """Corporate actions with an ex-date since the last session, in date order (real mode); also during a halt."""
        rows, today = [], _day(day)
        for sym in symbols:
            if self._adjust[sym] != "real":
                continue
            actions, at = self._markets[sym].actions, self._booked.get(sym, 0)
            while at < len(actions) and actions[at].ex_date <= today:
                row = self.broker.book_event(sym, actions[at], today, recorded)
                if row is not None and recorded:
                    rows.append(row)
                at += 1
            self._booked[sym] = at
        return rows

    def _tell(self, trades: List[Trade], changed: List[Order]) -> None:
        """on_order and on_trade. The strategy gets a copy of the trade: it may name a reason of its own, nothing else counts."""
        for order in changed:
            if order.order_type != "reinvest":
                self._strategy.on_order(order)
        for trade in trades:
            shown = dataclasses.replace(trade, fees=dict(trade.fees))
            self._strategy.on_trade(shown)
            trade.reason = shown.reason

    def _close_everything(self, calendar) -> None:
        """结束: 按最后一根K线收盘价强制平仓，便于得到完整已实现收益"""
        broker, final_day = self.broker, calendar[-1] if calendar else None
        broker.closing, self._current_day = True, None
        # Orders still working when the data ends are logged (open_at_end), then dropped.
        self._tell([], broker.close_pending(final_day))
        marked = False
        for sym in self._data_feeds:
            pos, last_bar = broker.get_position(sym), self._last_bars.get(sym)
            if not pos or pos.quantity <= 0 or last_bar is None:
                continue
            # The valuation is flagged (end_mark): no slippage, and on a one-price
            # limit-down board, or when its market traded after its last bar
            # (suspended), the position could not really be sold; nor could
            # A-shares bought that same day (t_plus_one, blocked_quantity of them).
            # A market that was simply closed on the run's last days is not a
            # suspension.
            own_day = pd.Timestamp(last_bar.date).normalize()
            last_session = self._market_days.get(broker.config.market_for(sym), own_day)
            blocked = "suspended" if last_session > own_day else broker.sell_block_reason(sym, last_bar)
            blocked_quantity = pos.quantity if blocked else 0.0
            locked = broker.t_plus_one_locked(sym, last_bar.date) if blocked is None else 0.0
            if locked > 0:
                blocked, blocked_quantity = "t_plus_one", locked
            when = final_day if self._adjust[sym] == "real" else last_bar.date      # held to the end of the run: fees and tax of that day
            trade = broker.force_close(sym, broker.ledger.marks.get(sym, last_bar.close), when)
            if trade:
                marked = True
                self._tell([trade], [])
                self._end_marks.append({
                    "symbol": sym,
                    "date": pd.Timestamp(last_bar.date).strftime("%Y-%m-%d"),
                    "quantity": trade.quantity,
                    "price": round(trade.price, 4),
                    "pnl": round(trade.pnl, 2),
                    # suspended / limit_down / t_plus_one / None, and how many of the
                    # shares that reason kept from being sold on that day
                    "blocked": blocked,
                    "blocked_quantity": blocked_quantity,
                })
        if marked and final_day is not None:
            broker.record_final_value(final_day)

class BacktestResult:
    """
    回测结果容器
    
    提供:
      - summary()   文字摘要
      - stats       BacktestStats 详细统计
      - trades      成交记录列表
      - equity_df   净值曲线 DataFrame
    """

    def __init__(
        self,
        run_id: str,
        run_date: str,
        strategy_name: str,
        strategy_params: Dict,
        primary_symbol: str,
        broker: SimulatedBroker,
        strategy: Strategy,
        data_feeds: Dict[str, DataFeed],
        data_quality_reports: Optional[Dict[str, Any]] = None,
        warmup_info: Optional[Dict[str, Dict[str, Any]]] = None,
        end_marks: Optional[List[Dict[str, Any]]] = None,
        coverage: Optional[Dict[str, Coverage]] = None,
        adjust: Optional[Dict[str, str]] = None,
        kinds: Optional[Dict[str, str]] = None,
        stale_valuations: Optional[List[Dict[str, Any]]] = None,
        markets: Optional[Dict[str, MarketData]] = None,
        tickers: Optional[Dict[str, str]] = None,
        base: Optional[int] = None,
        base_day: Optional[str] = None,
        starts: Optional[Dict[str, str]] = None,
    ):
        self.run_id = run_id
        self.run_date = run_date
        self.strategy_name = strategy_name
        self.strategy_params = strategy_params
        self.primary_symbol = primary_symbol
        self._broker = broker
        self._strategy = strategy
        self._data_feeds = data_feeds
        self.data_quality_reports = data_quality_reports or {}
        self.warmup_info = warmup_info or {}
        self.end_marks = end_marks or []
        self.coverage = dict(coverage or {})
        self.adjust = dict(adjust or {})
        self.kinds = dict(kinds or {})
        # Held symbols valued at an older close on days they had no bar:
        # [{"symbol", "days", "first", "last"}]
        self.stale_valuations = [dict(item) for item in stale_valuations or []]

        self.markets = dict(markets or {})
        self._tickers = dict(tickers or {})
        self._first_bar = base                       # the bar of the first decision; None: first_decision="first_bar", or see _base
        self._base_day = base_day                    # T0; it has no bar of its own after a halt
        self._starts = dict(starts or {})

        # 延迟计算统计
        self._record: Optional[Dict[str, Any]] = None
        self._stats: Optional[BacktestStats] = None
        self._caveats: Optional[List[Dict[str, str]]] = None

    @property
    def _base(self) -> Optional[int]:
        """The bar of the primary symbol the first decision was made on, the last one up to T0; None with first_decision="first_bar". A result
        made from a record finds it by the day."""
        if self._first_bar is None and self.base_date is not None:
            self._first_bar = max(sum(as_day(day) <= self.base_date for day in self._data_feeds[self.primary_symbol].days) - 1, 0)
        return self._first_bar

    @property
    def stats(self) -> BacktestStats:
        if self._stats is None:
            # 提取基准价格（主标的收盘价序列 = buy-and-hold, dividends included in real mode）
            # 预热期内策略不会被调用, 基准从第一根可交易 bar 起算,
            # 否则预热期的涨跌会被算进超额收益
            feed = self._data_feeds.get(self.primary_symbol)
            self._stats = BacktestStats(
                equity_curve=self._broker.equity_curve,
                trades=self._broker.trades,
                initial_cash=self._broker.initial_cash,
                benchmark_prices=feed.closes[feed.warmup if self._base is None else self._base:] if feed is not None else None,
                **self._more_for_stats(),
            )
        return self._stats

    def _more_for_stats(self) -> Dict[str, Any]:
        """Real mode: the corporate actions, so round trips run across splits, and what each day's return is measured against
        (the dated risk-free rate, on the whole account)."""
        if self.price_mode != "real":
            return {}
        record = self.record()
        free = hurdle(record, self._broker.terms(self.primary_symbol).cash_rate)
        # Without a base day the hurdle also has the day from the capital to the first close, which is no return here.
        return {"events": [{**row, "tax": withheld(record, row)} for row in record["events"]],
                "risk_free": free if self._base is not None else free[1:]}

    @property
    def price_mode(self) -> str:
        """real, qfq, hfq or "" (contracts.PRICE_MODES)."""
        return self.adjust.get(self.primary_symbol, "")

    @property
    def base_date(self) -> Optional[str]:
        """T0, the close at which the strategy decided first; None with first_decision="first_bar"."""
        if self._base_day is None and self._record is not None:
            self._base_day = self._record["base_date"]
        return self._base_day

    def record(self) -> Dict[str, Any]:
        """The run as one plain record (contracts.RunRecord); it passes contracts.validate_record. The same object each time."""
        if self._record is None:
            market = self.markets.get(self.primary_symbol)
            self._record = build_record(
                engine_version=ENGINE_VERSION, mode=self.price_mode, symbol=self.primary_symbol,
                ticker=self._tickers.get(self.primary_symbol, self.primary_symbol), broker=self._broker, strategy=self._strategy,
                feed=self._data_feeds[self.primary_symbol], facts=self._broker.config._facts.get(self.primary_symbol) or
                (market.facts if market is not None else None),
                base_day=self.base_date, end_marks=self.end_marks, stale=self.stale_valuations)
        return self._record

    @property
    def equity_df(self) -> pd.DataFrame:
        """净值曲线 DataFrame"""
        if not self._broker.equity_curve:
            return pd.DataFrame()
        df = pd.DataFrame(
            self._broker.equity_curve,
            columns=["date", "total_value", "cash", "market_value"],
        )
        df["date"] = pd.to_datetime(df["date"])
        df = df.set_index("date")
        df["net_value"] = df["total_value"] / self._broker.initial_cash
        df["drawdown"] = df["net_value"] / df["net_value"].cummax() - 1
        return df

    @property
    def trades(self):
        return self._broker.trades

    @property
    def round_trips(self) -> List[Dict[str, Any]]:
        """Completed and end-marked round trips (flat -> position -> flat)."""
        return self.stats.round_trips

    @property
    def end_mark(self) -> Optional[Dict[str, Any]]:
        """Positions still open at the end, valued at the last close (not a real sale). ``pnl`` is the profit of the whole trade, as in the table of
        trades: its dividends and their tax are in it, and what was sold of it before."""
        if not self.end_marks:
            return None
        whole = {trip["symbol"]: trip["pnl"] for trip in self.round_trips if trip["end_mark"]}
        positions = [{**mark, "pnl": round(whole.get(mark["symbol"], mark["pnl"]), 2)} for mark in self.end_marks]
        return {"date": max(mark["date"] for mark in positions), "pnl": round(sum(mark["pnl"] for mark in positions), 2), "positions": positions}

    @property
    def period(self) -> Dict[str, Any]:
        """The dates the equity curve and every statistic cover."""
        curve = self._broker.equity_curve
        if not curve:
            return {"first_date": None, "last_date": None, "calendar_days": 0, "bars": 0}
        first, last, base = pd.Timestamp(curve[0][0]), pd.Timestamp(curve[-1][0]), self.base_date
        out = {"first_date": first.strftime("%Y-%m-%d"), "last_date": last.strftime("%Y-%m-%d"),
               "calendar_days": int((last - first).days), "bars": len(curve)}
        if base is not None:                         # the curve begins with the capital at the close of T0, no day of the run
            traded = [day for day, *_ in curve[1:]] or [first]
            out.update(base_date=base, first_date=_day(traded[0]), bars=len(curve) - 1)
        return out

    @property
    def unfilled(self) -> List[Dict[str, Any]]:
        """Signals that did not fill in full, with reason and outcome."""
        return self._broker.unfilled

    @property
    def caveats(self) -> List[Dict[str, str]]:
        """Rule-generated warnings about how far the numbers can be trusted."""
        if self._caveats is None:
            extra = []
            # What each symbol's bars are (an index is always unadjusted, and named by
            # its IDX: ticker so that it gets the index wording).
            adjustments = {}
            for symbol, coverage in self.coverage.items():
                index = self.kinds.get(symbol) == "index"
                mode = self.adjust.get(symbol, coverage.adjust)
                adjustments[coverage.ticker if index else symbol] = mode
                # build_caveats states unadjusted prices itself, as a warning (adjustments=).
                extra += [item for item in data_caveats(coverage.to_dict(), adjust=mode,
                                                        kind=self.kinds.get(symbol, "stock"))
                          if item["code"] != "unadjusted_prices"]
                extra += self._loading_caveats(symbol, coverage)
            extra += self._stale_caveats() + self._event_caveats() + self._st_caveats() + self._first_value_caveats() + self._currency_caveats()
            self._caveats = build_caveats(
                unfilled=self.unfilled,
                symbols=list(self._data_feeds),
                config=self._broker.config,
                warmup_info=self.warmup_info if self._base is None else {},
                bar_counts={symbol: feed.total_bars for symbol, feed in self._data_feeds.items()},
                end_mark=self.end_mark,
                closed_trades=self.stats.closed_trades,
                fee_assumptions=self._broker.fee_assumptions,
                extra=extra,
                adjustments=adjustments,
                single_entry=bool(getattr(self._strategy, "single_entry", False)),
                events=self.record()["events"] if self.price_mode == "real" else (),
                first_day=self.period["first_date"],
            )
        return self._caveats

    @staticmethod
    def _loading_caveats(symbol: str, coverage: Coverage) -> List[Dict[str, str]]:
        """Caveats about how one symbol's bars were loaded (codes: provisional_bar,
        provisional_dropped, unverified_splice, warmup_seam, data_ends_early)."""
        out = []
        if getattr(coverage, "ends_early", False):
            out.append(caveat(
                "data_ends_early", WARNING,
                msg("{symbol}：行情只到 {last}，而 {last_session} 已经收盘，取到的数据里没有这一天的日 K 线（数据源可能还没发布，也可能停牌）；结果截至 {last}，"
                    "不含之后的交易日，稍后再运行会重新下载。", symbol=symbol, last=coverage.last or msg("（无）"),
                    last_session=coverage.last_session),
            ))
        if coverage.unverified:
            out.append(caveat(
                "unverified_splice", WARNING,
                msg("{symbol}：{days} 的 K 线来自本地缓存里更早的一次下载，本次下载没有这些日期，无法核对复权锚点；"
                    "数据在 {seams} 处由两次下载拼接而成，锚点不同就会在拼接处出现假的涨跌，结果可能失真。", symbol=symbol,
                    days=msg("、").join(coverage.unverified[:5]), seams=msg("、").join(coverage.splice_seams[:5])),
            ))
        if coverage.dropped_provisional:
            out.append(caveat(
                "provisional_dropped", WARNING,
                msg("{symbol}：{days} 的 K 线是当天收盘前取得或存入的临时数据，不是当天最终的 K 线，没有用于回测，"
                    "也没能重新下载；这些交易日没有行情，结果按缺少这些天计算。", symbol=symbol,
                    days=msg("、").join(coverage.dropped_provisional[:5])),
            ))
        if coverage.warmup_seam:
            out.append(caveat(
                "warmup_seam", WARNING,
                msg("{symbol}：本地缓存里 {day} 之前的 K 线来自另一次下载，没有和回测区间所在的那段数据核对过（复权锚点可能不同，中间也可能缺 K 线），"
                    "拼在一起可能出现假的涨跌，所以没有用作预热，也没能重新下载连贯的历史；预热期只用了 {day} 起的数据。", symbol=symbol,
                    day=coverage.warmup_seam),
            ))
        if coverage.provisional_last_bar:
            out.append(caveat(
                "provisional_bar", INFO,
                msg("{symbol}：请求区间包含今天，今天的日 K 线要等收盘后才是最终数据，没有用于回测，也没有存入缓存；"
                    "结果截至最后一个已收盘的交易日 {last}。", symbol=symbol, last=coverage.last),
            ))
        return out

    def _st_caveats(self) -> List[Dict[str, str]]:
        """Days taken for the locked 5% limit of an ST share: nobody tells which days those were (market_rules.st_limits)."""
        out, config = [], self._broker.config
        for symbol, market in self.markets.items() if config.enforce_price_limits and config.block_one_word_limit else ():
            first, last = self.period["first_date"], self.period["last_date"]
            raw = market.raw[(market.raw["high"] == market.raw["low"]) & (market.raw["volume"] > 0)]
            days = []
            for day, close in zip(raw.index.strftime("%Y-%m-%d"), raw["close"]):
                if first and first <= day <= last:
                    limits = market_rules.st_limits(self._tickers.get(symbol, symbol), day, market.reference.get(pd.Timestamp(day)), facts=market.facts,
                                                    market=config.market)
                    days += [day] if limits and min(abs(close - limit) for limit in limits) < 1e-6 else []
            if days:
                shown = msg("、").join(days[:3])
                out.append(caveat("st_assumed", INFO, msg(
                    "{symbol}：{days} 全天只有一个价，正好是 5% 的涨跌停价，按 ST 股封死处理，当天不成交。行情里没有哪天是 ST 的记录，别的日子按 10% 的涨跌停算。",
                    symbol=symbol, days=shown if len(days) <= 3 else msg("{days} 等 {count} 天", days=shown, count=len(days)))))
        return out

    def _stale_caveats(self) -> List[Dict[str, str]]:
        """stale_price: a held symbol valued at an older close on days it had no bar."""
        return [caveat(
            "stale_price", INFO,
            msg("{symbol} 有 {days} 个交易日（{first}~{last}）仍持有但没有当日行情（停牌、休市或数据缺失）："
                "这些天按它此前最后一个收盘价估值，净值没有反映它在这些天的涨跌。",
                symbol=item['symbol'], days=item['days'], first=item['first'], last=item['last']),
        ) for item in self.stale_valuations]

    def _event_caveats(self) -> List[Dict[str, str]]:
        """What corporate actions did to a position that the numbers alone do not show (real mode)."""
        out = []
        for event in self._broker.events:
            if event["value_lost"] > 0:
                out.append(caveat("rights_not_taken", WARNING, msg(
                    "{symbol} 在 {date} 配股：可以认购 {offered} 股，实际认购 {taken} 股；没有认购的部分在除权后损失约 {lost} 元。",
                    symbol=event["symbol"], date=event["ex_date"], offered=event["rights_offered"], taken=event["rights_taken"],
                    lost=f"{event['value_lost']:,.2f}")))
        moved = [event["ex_date"] for event in self._broker.events if event["shares_before"] and abs(1 - event["price_factor"]) > 0.005]
        if moved and getattr(self._strategy, "remembers_prices", True) \
                and type(self._strategy).on_corporate_action is Strategy.on_corporate_action:
            out.append(caveat("stale_levels", WARNING, msg(
                "策略里自己记住的价格在 {date} 除权后没有跟着调整，请用 stop_pct，或写 on_corporate_action。", date=msg("、").join(moved[:3]))))
        return out

    def _currency_caveats(self) -> List[Dict[str, str]]:
        """This account knows no exchange rates: it adds the amounts of all its symbols (portfolio/ has accounts that do)."""
        if len({self._broker.terms(symbol).market for symbol in self._data_feeds if self.kinds.get(symbol) != "index"}) < 2:
            return []
        return [caveat("mixed_currencies", WARNING, msg("这些股票的货币不一样，金额是直接加在一起的，结果不能用。"))]

    def _first_value_caveats(self) -> List[Dict[str, str]]:
        """warmup_short with a base day: an indicator had no value yet on the first day asked for. no_day_before: there was no bar before
        that day (a new listing, a long halt), so it is the day of the first decision and not of the first trade."""
        if self._base is None:
            return []
        out = []
        for symbol, feed in self._data_feeds.items():
            asked = max(sum(day < pd.Timestamp(self._starts[symbol]) for day in feed.days) - 1, 0)
            late = {name: at for name, at in feed.first_values().items() if at is None or at > asked}
            waited = [name for name, at in late.items() if at is not None]
            if not waited and as_day(feed.days[asked]) >= self._starts[symbol]:
                sure = getattr(self.coverage.get(symbol), "nothing_before", None) is not False
                out.append(caveat("no_day_before", INFO if sure else WARNING, msg(
                    "{symbol}：{start} 之前没有行情，所以 {day} 收盘后才做第一次决定，最早下一个交易日成交。", symbol=symbol, start=self._starts[symbol],
                    day=as_day(feed.days[asked])) if sure else msg(
                    "{symbol}：没有取到 {start} 之前的行情，不知道那时有没有成交，所以 {day} 收盘后才做第一次决定。联网再运行一次，结果可能不同。", symbol=symbol,
                    start=self._starts[symbol], day=as_day(feed.days[asked]))))
            elif symbol == self.primary_symbol and self._base == asked and as_day(feed.days[asked]) < self.base_date:
                out.append(caveat("halted_before", INFO, msg(
                    "{symbol}：{last} 以后停牌，到 {base} 还没有复牌。第一次决定用 {last} 的收盘价；收益、利息和指数都从 {base} 收盘起算。",
                    symbol=symbol, last=as_day(feed.days[asked]), base=self.base_date)))
            if waited:
                name = max(waited, key=late.get)
                out.append(caveat("warmup_short", WARNING, msg(
                    "{symbol}：之前的行情不够长，指标 {name} 到 {day} 收盘才有第一个数值，在这之前用到它的条件不会成立；收益从 {base} 收盘起算。"
                    "可以把开始日期往后推，或把“提前读的天数”加大。",
                    symbol=symbol, name=feed.label_of(name), day=as_day(feed.days[late[name]]), base=self.base_date)))
            out += [caveat("warmup_short", WARNING, msg(
                "{symbol}：指标 {name} 在这段行情里一直没有数值（周期比行情还长，或者算不出来），用到它的条件不会成立。", symbol=symbol, name=feed.label_of(name)))
                for name, at in late.items() if at is None]
        return out

    @property
    def fees_total(self) -> float:
        """Every commission, tax and levy paid, end mark included (trade currency)."""
        return round(sum(float(trade.commission) for trade in self.trades), 2)

    def summary(self) -> str:
        """生成文字摘要 (a statistic without a value is shown as 不可用, never 0)"""
        s = self.stats

        def shown(name, spec, unit=""):
            value = getattr(s, name)
            if name in s.undefined or value is None or not math.isfinite(value):
                return f"{'不可用':>11}"
            return format(value, spec) + unit

        lines = [
            f"{'='*60}",
            f"  回测结果摘要  [{self.run_date}]",
            f"{'='*60}",
            f"策略:     {self.strategy_name}",
            f"标的:     {self.primary_symbol}",
            f"参数:     {self.strategy_params}",
            f"区间:     {self.period['first_date']} ~ {self.period['last_date']} ({self.period['bars']} 个交易日)",
            f"{'─'*60}",
            f"初始资金: {self._broker.initial_cash:>15,.0f} 元",
            f"最终净值: {s.final_value:>15,.0f} 元",
            f"总收益率: {s.total_return:>14.2%}",
            f"年化收益: {shown('annualized_return', '>14.2%')}  (按日历天数)",
            f"基准收益: {shown('benchmark_return', '>14.2%')}  (持有不动)",
            f"超额收益: {shown('alpha', '>14.2%')}",
            f"{'─'*60}",
            f"夏普比率: {shown('sharpe_ratio', '>14.4f')}  (少于 60 个交易日不计算)",
            f"索提诺率: {shown('sortino_ratio', '>14.4f')}",
            f"卡玛比率: {shown('calmar_ratio', '>14.4f')}",
            f"最大回撤: {shown('max_drawdown', '>14.2%')}",
            f"{'─'*60}",
            f"交易次数: {s.total_trades:>14d}  (回合; 完整 {s.closed_trades} 笔)",
            f"胜率:     {shown('win_rate', '>14.2%')}  (完整交易, 持平不计)",
            f"盈亏比:   {shown('payoff_ratio', '>14.4f')}  (平均盈利/平均亏损)",
            f"利润因子: {shown('profit_factor', '>14.4f')}  (总盈利/总亏损)",
            f"平均盈利: {shown('avg_profit', '>14.2f', ' 元')}",
            f"平均亏损: {shown('avg_loss', '>14.2f', ' 元')}",
            f"最大单笔盈利: {s.max_single_profit:>10.2f} 元",
            f"最大单笔亏损: {s.max_single_loss:>10.2f} 元",
        ]
        if self.end_mark:
            lines.append(f"期末估值: {self.end_mark['pnl']:>14.2f} 元  (未平仓按收盘价估值, 不计入胜率)")
        for item in self.caveats:
            lines.append(f"[{'注意' if item['level'] == 'warning' else '说明'}] {item['text']}")
        lines.append(f"{'='*60}")
        return "\n".join(lines)

    def to_dict(self) -> Dict:
        """转为字典 (用于 API 返回).

        Every statistic is BacktestStats.to_dict()'s value: one without a value
        (zero denominator or empty sample, e.g. Calmar without a drawdown, win
        rate without a decided trade) is null, and `undefined` maps its name to
        the reason. It is never reported as 0.
        """
        metrics = self.stats.to_dict()
        config = self._broker.config
        schedule = config.fee_schedule or default_schedule()
        return {
            "run_id": self.run_id,
            "run_date": self.run_date,
            "strategy_name": self.strategy_name,
            "strategy_params": self.strategy_params,
            "primary_symbol": self.primary_symbol,
            "initial_cash": self._broker.initial_cash,
            **metrics,
            "period": self.period,
            "round_trips": self.round_trips,
            "end_mark": self.end_mark,
            "stale_valuations": [dict(item) for item in self.stale_valuations],
            "data_quality": {symbol: {"errors": report.errors, "warnings": report.warnings,
                                        "metrics": report.metrics} for symbol, report in self.data_quality_reports.items()},
            "caveats": self.caveats,
            "unfilled": self.unfilled,
            "warmup": self.warmup_info.get(self.primary_symbol),
            "coverage": {symbol: coverage.to_dict() for symbol, coverage in self.coverage.items()},
            "fees_total": self.fees_total,
            "engine_version": ENGINE_VERSION,
            "price_mode": self.price_mode or "none",
            "assumptions": {
                "frequency": "daily",
                "market_rules": self._broker.config.market,
                "end_of_run": ("positions still open at the end are valued at the last observed close, "
                               "net of sell fees and without slippage (end_mark); this is not a real sale"),
                "prices": PRICE_NOTES[self.price_mode],
                "calendar": ("the run steps through every session of the exchange and every day any loaded symbol has a bar; "
                             "on_bar runs only on days the primary symbol has one; a held symbol without a bar on a day is "
                             "valued at its last close (stale_valuations)"),
                "same_bar": ("every symbol's orders are matched against the day's bar before any callback; "
                             "the opening fills of all symbols come before any fill inside the bar (sales before purchases, "
                             "each in the order the orders were sent), so a sale inside the bar never "
                             "pays for a buy at that open; "
                             "orders and cancellations sent from on_order/on_trade or on_bar take effect from the "
                             "symbol's next bar, never at a price of the bar on which they were sent"),
                "annualization": ANNUALIZATION_NOTE,
                "trade_statistics": TRADE_STATS_NOTE,
                "fees": fees_assumption_text(schedule),
                "fee_schedule_version": schedule.version,
                "order_lifecycle": (f"market orders fill at the next open{' +/- slippage' if config.cost_model == 'fixed' else ''}; "
                                    "an unfilled buy expires after "
                                    f"{config.buy_expiry_bars} bar(s) or on the first halted session, a sell retries for up to "
                                    f"{config.sell_retry_bars} bars, halted sessions not counted; an entry with a date waits as "
                                    "long as it takes, and when it is a share of the account without exits of its own it goes on buying at "
                                    "the next opens until the number of shares is reached that its money paid at the first one; "
                                    "stops fill at min(open, stop), "
                                    "targets at max(open, target), the stop first when both are touched in one bar; "
                                    "exits that come with a purchase are measured from its fill and work from it on, in T+1 "
                                    "markets from the next session on; mainland shares and funds are T+1, but for the funds the "
                                    "exchange lets be sold on the day they were bought"),
                "lots": ("the board lot of the instrument; where it is not known: A-share 100 shares (STAR at least 200 then 1, "
                         "BSE at least 100 then 1), HK 100 (an assumption), US 1"),
                "price_limits": ("mainland limits by board and date (broker/market_rules.py), rounded to the tick and tested on "
                                 "the traded prices where the run has them; an adjusted series without them is compared as a ratio "
                                 "to the previous close; no source says on which past days a stock was ST: until 2026-07-03 a day with one "
                                 "price that is exactly the 5% limit of a main-board share (previous close x 1.05 or 0.95, to the "
                                 "cent) counts as such a stock's locked day, every other day has the 10% limit; bars beyond the "
                                 "limits of the rule are taken as days without a limit"),
                "cost_currency": "single quote currency; mixed currency portfolios need external conversion",
            },
        }
