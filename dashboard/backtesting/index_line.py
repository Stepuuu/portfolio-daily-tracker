"""The index a run is compared with: with its dividends where a series of that exists, on the days of the run, or why there is none.

    line = IndexReader(repository_of).line("IDX:000300", symbol, days, capital, rate)       -> IndexLine

``days``: the base day and every day of the run. The curve is worth the capital on the base day. The index of the mainland is taken with
dividends (IDX:H00300); when that series cannot be read, or has holes in the period, the price index stands in for it, and the label says
that it has no dividends. An index whose data cannot be trusted is not compared at all."""
from __future__ import annotations

import functools
import logging
import time
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import pandas as pd

from backtesting.analyzer import measures
from backtesting.data.repository import BarsUnavailableError
from backtesting.data.symbols import BENCHMARK_SERIES, Symbol, resolve
from core.texts import msg

logger = logging.getLogger(__name__)

INDEX_BENCHMARKS = {"CN": "IDX:000300", "HK": "IDX:HSI", "US": "IDX:SPX"}


INDEX_NAMES = {
    "IDX:000001": msg("上证指数"), "IDX:000016": msg("上证50"), "IDX:000300": msg("沪深300"), "IDX:000688": msg("科创50"),
    "IDX:000852": msg("中证1000"), "IDX:000905": msg("中证500"), "IDX:399001": msg("深证成指"), "IDX:399006": msg("创业板指"),
    "IDX:HSI": msg("恒生指数"), "IDX:HSTECH": msg("恒生科技指数"), "IDX:IXIC": msg("纳斯达克综合指数"),
    "IDX:DJIA": msg("道琼斯工业平均"), "IDX:SPX": msg("标普500"),
    **{f"IDX:{code}": entry[0] for code, entry in BENCHMARK_SERIES.items()},
}

#: The series with dividends of an index. The one of the S&P 500 (IDX:SPXTR) has only Yahoo, who is not asked: no run promises it.
TOTAL_RETURN = {"IDX:000300": "IDX:H00300"}
#: How long a series that could not be read is not asked for again: a run must not wait for the same failure every time.
FORGET_SECONDS = 600


@dataclass
class IndexLine:
    """The index a run is compared with, or why there is none."""
    ticker: Optional[str] = None                 # as it was chosen: IDX:000300
    name: Optional[str] = None                   # as the headline says it: 沪深300
    label: Optional[str] = None                  # with what it is: 沪深300（含分红）
    series: Optional[str] = None                 # the series that was read: IDX:H00300
    curve: Optional[measures.Curve] = None
    closed: Sequence[str] = ()                   # days of the run on which its exchange was closed
    coverage: Optional[Dict[str, Any]] = None
    source: Optional[str] = None
    offline: bool = False
    dividends: bool = False
    reason: Optional[str] = None                 # why it is not compared

    @property
    def total(self) -> Optional[float]:
        return None if self.curve is None else self.curve.total


def index_name(ticker: Optional[str]) -> Optional[str]:
    return INDEX_NAMES.get(ticker, ticker) if ticker else None


def index_label(ticker: str, dividends: Optional[bool] = None) -> str:
    """沪深300（含分红） for a series with dividends, else 恒生指数（不含分红）; ``dividends`` None: what would be read first."""
    name = INDEX_NAMES.get(ticker, ticker)
    if ticker.split(":", 1)[-1] in BENCHMARK_SERIES:
        return name
    dividends = ticker in TOTAL_RETURN if dividends is None else dividends
    return msg("{name}（含分红）", name=name) if dividends else msg("{name}（不含分红）", name=name)


@functools.lru_cache(maxsize=1)
def _holiday_table() -> Dict[str, Dict[int, frozenset]]:
    try:
        from core.market.calendar import load_holidays
        return load_holidays()
    except Exception:                      # no table: no closure can be confirmed
        logger.exception("[Backtest] the holiday table could not be read")
        return {}


def index_market_closed(day, index_market: str) -> Optional[bool]:
    """Whether the index's exchange was closed on `day`: True on a weekend or a day the
    shipped holiday table (core/market/holidays.json) lists for that market and year,
    False on a weekday the table covers and does not list, None when the table has no
    data for that year (unknown, never assumed either way)."""
    moment = pd.Timestamp(day)
    if moment.weekday() >= 5:
        return True
    listed = _holiday_table().get(index_market, {}).get(moment.year)
    if listed is None:
        return None
    return moment.date() in listed


def index_session_gaps(equity_days: List[str], index_days: List[str], *, same_calendar: bool,
                       index_market: str) -> Tuple[List[str], List[str], List[str]]:
    """(gaps, closed, contradicted) for comparing a run with an index.

    gaps: the run's trading days without an index bar that the index cannot stand in
    for; closed: those it can (its exchange was closed; it keeps its last close);
    contradicted: index sessions inside the run that are absent from the run's calendar
    and fall on a day the index's own exchange was closed (a weekend, or a closure the
    holiday table lists), so its data cannot be trusted for the comparison. The
    comparison needs gaps and contradicted to be empty.

    The rule:
      * The index needs a bar on or before the first trading day (the base); without
        one every day is a gap.
      * Same exchange calendar (the index of the stock's own market): every trading day
        of the stock is a session of the index's exchange, so every missing bar is a
        gap. No forward fill.
      * Another market's index has its own holidays. A missing day is a closure only
        when index_market_closed says so (a weekend, or a closure the shipped holiday
        table lists for that market and year). Where the table has no data for the
        year nothing explains the missing bar: it is a gap, never an assumed holiday.
      * Index sessions between the first and the last trading day that are absent from
        the run's calendar (the index's market traded while the stock's was closed, or
        the stock had no bar) never enter the curve directly, but they are checked
        against the same calendar: a bar on a day the index's exchange was closed
        contradicts it.
    """
    if not equity_days:
        return [], [], []
    have = sorted(set(index_days))
    present = set(have)
    stamps = [pd.Timestamp(day) for day in have]
    first, last = pd.Timestamp(equity_days[0]), pd.Timestamp(equity_days[-1])
    if not stamps or stamps[0] > first:
        return [day for day in equity_days if day not in present] or list(equity_days[:1]), [], []
    gaps, closed = [], []
    for day in equity_days:
        if day in present:
            continue
        if same_calendar or index_market_closed(day, index_market) is not True:
            gaps.append(day)
        else:
            closed.append(day)
    run_days = set(equity_days)
    contradicted = [day for day, stamp in zip(have, stamps)
                    if first <= stamp <= last and day not in run_days
                    and index_market_closed(stamp, index_market) is True]
    return gaps, closed, contradicted


def _listed(dates: Sequence[str]) -> str:
    shown = msg("、").join(dates[:5])
    return msg("{days} 等 {count} 天", days=shown, count=len(dates)) if len(dates) > 5 else shown


def _refused(name: str, coverage, index_market: str, abroad: bool, days: Sequence[str], gaps, contradicted) -> Optional[str]:
    """Why the bars of an index are no comparison: they must be as trustworthy as those of the run. A splice of two downloads (a false jump
    at the seam) or provisional bars dropped inside the run is none, nor is a session of the run without a bar. ``abroad``: the days of the
    run are not simply those of the index's exchange."""
    if coverage.unverified or coverage.splice_seams:
        seams = list(coverage.splice_seams or coverage.unverified)
        return msg("{name} 的行情在 {days} 处由本地缓存里两次下载拼接而成，无法核对复权锚点，拼接处可能有假的涨跌；"
                   "没有和指数比较。指数一栏显示为不可用，不是 0。", name=name, days=_listed(seams))
    dropped = [day for day in coverage.dropped_provisional or [] if days[0] <= day <= days[-1]]
    if dropped:
        return msg("{name} 在 {days} 的 K 线是收盘前取得的临时数据，已去掉，也没能重新下载；"
                   "这些天没有指数的最终行情，没有和指数比较。指数一栏显示为不可用，不是 0。", name=name, days=_listed(dropped))
    if gaps:
        unknown = sorted({pd.Timestamp(day).year for day in gaps
                          if abroad and index_market_closed(day, index_market) is None})
        why = msg("（这些是回测期间的交易日；{years} 年没有{name}所在市场的休市表，无法确认这些天休市）",
                  years=msg("、").join(map(str, unknown)), name=name) if unknown \
            else msg("（这些是回测期间的交易日，不是{name}所在市场的休市日）", name=name)
        return msg("{name} 在 {days} 没有行情{why}，本地有 {first}~{last}；不能用前一天的收盘价代替，"
                   "没有和指数比较。指数一栏显示为不可用，不是 0。", name=name, days=_listed(gaps), why=why,
                   first=coverage.first, last=coverage.last)
    if contradicted:
        return msg("{name} 在 {days} 有行情，但按休市表那几天{name}所在市场休市；指数数据与交易日历矛盾，"
                   "没有和指数比较。指数一栏显示为不可用，不是 0。", name=name, days=_listed(contradicted))
    return None



def _read(repository, ticker: str, series: str, symbol: Symbol, days: Sequence[str], capital: float, rate: Callable[[str], float], foreign: bool) -> IndexLine:
    """The line of one series; BarsUnavailableError or ValueError when it cannot be loaded."""
    name, dividends = INDEX_NAMES.get(ticker, ticker), series != ticker or ticker.split(":", 1)[-1] in BENCHMARK_SERIES
    since = (pd.Timestamp(days[0]) - pd.Timedelta(days=15)).strftime("%Y-%m-%d")
    bars, coverage = repository.load(series, since, days[-1], adjust="")
    closes = bars["close"].astype(float)
    closes.index = pd.DatetimeIndex(closes.index).normalize()
    market = resolve(series).market
    abroad = foreign or market != symbol.market
    closes = closes[~closes.index.duplicated(keep="last")].dropna()
    known = [day.strftime("%Y-%m-%d") for day in closes.index]
    gaps, closed, contradicted = index_session_gaps(days, known, same_calendar=not abroad, index_market=market)
    line = IndexLine(ticker=ticker, name=name, label=index_label(ticker, dividends), series=series, closed=closed, coverage=coverage.to_dict(),
                     source=coverage.source, offline=coverage.offline, dividends=dividends,
                     reason=_refused(name, coverage, market, abroad, days, gaps, contradicted))
    if line.reason is None:
        line.curve = measures.index_curve(days, known, closes.tolist(), capital, rate)
    return line


class IndexReader:
    """Reads the index of a run; remembers for a while which series could not be read."""

    def __init__(self):
        self._failed: Dict[str, float] = {}

    def line(self, repository, ticker: str, symbol: Symbol, days: Sequence[str], capital: float, rate: Callable[[str], float],
             series: Optional[str] = None, foreign: bool = False) -> IndexLine:
        """``series``: the one to read (a rerun reads what the saved run read); None: with dividends first, then the price index.
        ``foreign``: treat it as the index of another market, also when it is the one of ``symbol``: a list of stocks in several markets has days on
        which only one of them was open."""
        name = INDEX_NAMES.get(ticker, ticker)
        first: Optional[IndexLine] = None
        for wanted in dict.fromkeys([series] if series else [TOTAL_RETURN.get(ticker, ticker), ticker]):
            twin = wanted != ticker
            if twin and time.monotonic() < self._failed.get(wanted, 0.0):
                continue
            try:
                line = _read(repository, ticker, wanted, symbol, days, capital, rate, foreign)
            except (BarsUnavailableError, ValueError) as error:
                logger.info("[Backtest] index %s unavailable (%s)", wanted, type(error).__name__)
                if twin:
                    self._failed[wanted] = time.monotonic() + FORGET_SECONDS
                continue
            if line.curve is not None:
                return line
            first = line                         # the price index speaks last: it is the one that was asked for
        return first or IndexLine(ticker=ticker, name=name, reason=msg(
            "{name} 行情无法获取（本地没有，下载也没有成功），没有和指数比较；指数一栏显示为不可用，不是 0。", name=name))
