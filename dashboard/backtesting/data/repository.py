"""行情仓库: 回测取数的唯一入口, 并说明这次用了哪些数据.

    repo = BarRepository()
    market = repo.load_market("SHA:600519", "2023-11-17", "2026-11-16", warmup_bars=60)        # contracts.MarketData
    bars, coverage = repo.load("SHA:600519", "2023-11-17", "2026-11-16", adjust="qfq", warmup_bars=60)

``load_market`` gives everything a run needs: the traded prices, the dividends, splits and rights, the exchange's days, what is known
about the instrument, and the checks of the data. ``load`` gives one table: adjust "" the traded prices, "qfq" / "hfq" the same
prices worked out with the events (contracts.adjust_frame); its bars have the columns open/high/low/close/volume/amount/pct_change/
turnover (volume 单位为股), and pct_change is always worked out from the closes of the table.

Only traded prices and events are downloaded and stored. An adjusted series that the owner imported is served as it is, when it holds
the window: 来源 import, with the caveat that it cannot be checked. It is never mixed with worked-out prices, and ``load_market``
never uses it.

不复权 K 线的取数顺序:
  1. ``symbols.resolve`` 得到规范键; 依次查找规范键和旧版键 (别名), 已记录的覆盖
     区间包含 [start - 预热, end] 的第一个键直接命中, 不下载.
  2. 有预热期, 而只有 [start, end] 在某个键的一段覆盖区间里: 用这个键 (依次查找
     的第一个) 的这一段, 预热期只取这一段里 start 之前的 K 线; 这一段里的预热 K 线够用时不为预热下载.
     例外: 这一段里 start 之前的 K 线不够预热期 (例如这一段是为更短的预热下载的), 或这个键在这一段之前还有 K 线
     (来自另一次下载, 中间可能缺 K 线, 不能拼在前面): 允许下载就按 3 下载整个区间, 与没有缓存时得到同样的数据; 不允许或
     下载失败时预热期只用这一段, 有更早的 K 线时 ``warmup_seam`` 记下这一段的起始日.
     这时都是 ``offline=False`` (请求区间本身完整), 原因写入 ``warnings``; 有
     ``warmup_seam`` 或预热期没取够时 ``complete=False`` (预热扩展不完整), 这一段里取够了
     预热期时 ``complete=True`` (用到的数据都核对过).
  3. 未命中且允许下载: 按规范键下载整个区间, 核对 (见下) 后写入缓存并记录下载区间, 再从缓存读回. 数据源更正过的价格覆盖旧的.
  4. 下载不允许或失败: 返回本地已有的部分 (规范键优先, 否则行数最多的别名),
     ``offline=True, complete=False``, 原因写入 ``warnings``; 本地也没有就抛出
     ``BarsUnavailableError``. 是否拒绝运行由调用方决定.
  返回的数据、``store_key`` 和各个标志说的都是同一个键的同一段数据.

What a download has to pass before it is stored: the shape of its bars (data/quality.py); amount / volume near the price; for a
US stock, no constant factor against the bars stored before (the day of a split, when a source's prices and its list of splits do
not belong together yet); the closes that were stored before and that a second source has confirmed: more than FEW_CHANGED others are
only taken when a second source has them too; and another source's closes, when one answers: a series that is far apart on many days
is another instrument's. Up to MAX_REPAIRED days that only the other source has are taken from it and named (check ``half_days``); a
bar of it that repeats the one of the day before in every figure is a halt.

What the owner imported is his (data/imports.py): a download is stored beside his bars and never over them, and is compared with them.
When the two do not belong together it is not stored, the check ``imported`` is ``bad``, and he chooses (``choose``).

What was compared belongs to the prices it was compared with: their fingerprint is kept with the result, and once other prices are
stored nobody has confirmed them until the second source is asked again (``_comparison``, ``_compare_late``).

分红、拆合股、配股: asked for when the stored ones do not reach the last bar, or are older than EVENTS_KEPT and the window ends within
the last days, or were read by other rules than today's (actions.read_by), whatever the window. An answer in which a source was silent
never replaces one for which all had answered: it stands for the other days, before and after, and for as long as those are needed
every source is asked again (EVENTS_KEPT_DOUBTFUL). ``ActionsUnavailable`` when they are
needed and neither the sources nor the store have them: a run without them would show every dividend as a loss. A loader without
``get_actions`` (the demo's, a test's) has no events by definition.

``Coverage`` 记录本次数据的来源、实际区间、是否完整、是否离线、下载时间和
``sha256`` (``market_sha256``: 同样的行情和分红得到同样的哈希, 用于复现一次回测).

临时 K 线: 交易所时间今天收盘价确定之前 (store.bar_final_at: 交易日历
SessionClock.close_final 加发布余量), 今天的日 K 线还会变, 是临时数据. 它不写入缓存、
不计入覆盖区间, 也不出现在返回的数据里 (缓存里已有的同类行在读取时去掉); 请求区间
包含今天时 ``provisional_last_bar=True`` 并写入 ``warnings``. 收盘后的请求会重新下载,
拿到当天的最终 K 线. 这时 ``complete`` 仍按截至最后一个已收盘的交易日的数据判断.
判断用的是数据真正下载的时间: 加载器给出的帧带 ``attrs["fetched_at"]`` (较早取得、
被保留下来的帧) 时按那个时间, 那时还是临时的行不保存. 早先版本或收盘前导入的 CSV
在当天收盘前写入缓存的行 (DataStore.provisional_dates) 不算覆盖: 允许下载就重新下载
(下载没有返回的这类行被删除), 否则去掉并 ``complete=False``, 日期写入
``dropped_provisional``.

数据截止日: 数据源在收盘后过一段时间才发布当天的日 K 线, 收盘后不久的下载可能还没有
这一天, 而下载区间照样整段记录 (DataStore.record_download). ``last_session`` 是请求区间内
最后一个已收盘 (SessionClock.close_settled) 且日 K 线已确定的交易日. 返回的数据止于它之前,
又没有一次记录在案、在它收盘 ``PROVIDER_LAG`` 之后才做的下载 (那时数据源没有的就是真的没有:
停牌, 或休市表没有收录的假日) 时: 数据来自缓存且允许下载就重新下载整个区间, 但这个序列在
``RECHECK_INTERVAL`` 之内 (收盘之后) 已经下载过一次时不再下载 (重复提交沿用那次检查); 仍然 (或
无法) 取到时 ``ends_early=True``, ``complete=False``, 写入 ``warnings``. 重新下载失败时用原来的
缓存, 不算离线.
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
import numbers
import re
from datetime import datetime, timedelta
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from backtesting.contracts import ActionsUnavailable, BarsUnavailableError, CorporateAction, DataCheck, MarketData, NoBars
from backtesting.data import checks, imports, instruments
from backtesting.data.actions import SINA, SOURCE_LABELS, TENCENT, Actions, Note, adjusted, for_days, in_doubt, read_by, second_source_of, with_the_tables
from backtesting.data.quality import (
    SUPPORTED_ADJUSTMENTS, DataQualityError, require_valid_daily_bars, scan_corporate_action_gaps,
)
from backtesting.data.store import (
    IMPORT, MARKETS, UNNAMED, DataStore, _aware, _exchange_clock, _session_clock, bar_final_at, market_of,
)
from backtesting.data.sessions import SESSION_INDEX, expected_sessions, session_days, table_begins
from backtesting.data.symbols import INDEX, PROVIDER_TENCENT, Symbol, SymbolError, resolve
from backtesting.storage import why_not_written
from core.market.polite import Pause, pause_of
from core.provider_errors import ERR_CONNECTION, ERR_PARSE, ERR_TIMEOUT, classify, log_failure
from core.texts import msg

logger = logging.getLogger(__name__)

BAR_COLUMNS = ("open", "high", "low", "close", "volume", "amount", "pct_change", "turnover")
_FIGURES = ["open", "high", "low", "close", "volume"]
# bars_sha256 hashes these columns first, in this order, then any other column of the frame.
HASH_COLUMNS = BAR_COLUMNS
# The rule of Coverage.sha256. 1: bars_sha256 over open/high/low/close/volume/amount. 2: bars_sha256 over every column handed to
# the strategy and broker. 3: market_sha256, traded prices on the tick, volume, events and sessions.
HASH_VERSION = 3



# What the loader itself says when a provider has no bars or cannot serve the request (data/loader.py): a person can act on
# it, so it is kept. Matched as a whole: nothing an upstream library said fits.
_CODE = r"[A-Za-z0-9_.:^-]{1,40}"
_DAYS = r"\d{4}-\d{2}-\d{2}~\d{4}-\d{2}-\d{2}"
_LOADER_TEXT = re.compile(
    rf"{_CODE} 没有返回 {_CODE}( 在 {_DAYS})? 的数据|[\u4e00-\u9fffA-Za-z0-9_.]{{1,40}}在 \d{{4}}-\d\d-\d\d 到 \d{{4}}-\d\d-\d\d 没有 {_CODE} 的行情"
    rf"|{_CODE} 在 {_DAYS} 没有 {_CODE} 的数据|yfinance 没拉取到数据: {_CODE}"
    rf"|yfinance 不提供后复权 \(hfq\) 数据; 美股请用前复权 \(qfq\) 或不复权"
    rf"|当前安装的 akshare 没有 {_CODE} 接口, 无法下载 {_CODE}; 请升级 akshare")


def _why_failed(ticker: str, exc: BaseException) -> str:
    """Why a download failed, in the application's own words; what a library raised goes to the log only."""
    unwritten = why_not_written(exc)
    if unwritten:
        logger.error("[Backtest] the download of %s could not be stored", ticker, exc_info=exc)
        return unwritten
    fixed = log_failure(logger, f"[Backtest] the download of {ticker}", exc)
    own = str(exc)
    return own if isinstance(exc, DataQualityError) or _LOADER_TEXT.fullmatch(own) else fixed


class _RefreshFailed(RuntimeError):
    """The download of a cached range that ends early failed (the message is the reason)."""


# A download made this long after a session's close settled holds every bar the provider
# will publish for it: a bar it lacks then is not late (a suspension, or a holiday the
# session table does not list). Before that the day's bar may not be published yet.
PROVIDER_LAG = pd.Timedelta(hours=24)
# A series that ends early is downloaded again at most this often: a download of it made after
# the session settled, less than this long ago, is the check (repeated runs reuse it).
RECHECK_INTERVAL = pd.Timedelta(hours=1)

# Events are asked for again when they are older than this and the window ends within the last RECENT days (a dividend can be
# corrected after its ex-date), or sooner when a source was silent the last time.
EVENTS_KEPT, EVENTS_KEPT_DOUBTFUL, RECENT = timedelta(hours=24), timedelta(hours=1), pd.Timedelta(days=10)
# Days missing from a download that another source has: so many are taken from there, more of them are a check that fails.
MAX_REPAIRED, MAX_REPAIRED_SHARE = 5, 0.01
# A second source that did not answer is asked again by a later run, this long after.
COMPARE_AGAIN = timedelta(minutes=10)
# So many closes that were confirmed may become others in one download without a second source that has the new ones too.
FEW_CHANGED = 5
# How far a download reaches over the owner's bars, so that the two can be compared. Tencent's US bars before 2018 have holes and wrong prices.
COMPARED_YEARS, US_TENCENT_FROM = 11, "2018-01-01"
# Where bars before the start are looked for when the window begins after a long halt: a good year earlier, then everything there is.
FURTHER_BACK, FIRST_DAY = pd.Timedelta(days=400), pd.Timestamp("1990-01-01")


def last_settled_session(market: Optional[str], end, now) -> Optional[pd.Timestamp]:
    """The last trading day on or before `end` whose close has settled at `now`
    (core.market.calendar.SessionClock.close_settled) and whose daily bar is final
    (DataStore.last_complete_day): where a complete series of a window ending `end`
    stops. None for a market without a session calendar."""
    if market not in MARKETS:
        return None
    clock = _session_clock()
    moment = _exchange_clock(now, market)
    day = min(pd.Timestamp(end).normalize(), DataStore.last_complete_day(now, market))
    for _ in range(40):                  # longer than any exchange closure
        settled = clock.close_settled(market, day.date())
        if settled is not None and settled <= moment:
            return day
        day -= pd.Timedelta(days=1)
    return None


@dataclass
class Coverage:
    """What one ``BarRepository.load`` call returned, for caveats and the run manifest."""
    ticker: str                     # 规范键
    adjust: str                     # 实际使用的复权方式 (指数总是 "")
    source: str                     # 数据来源: 接口名 / "import" (CSV) / "unknown" (旧缓存无记录); 多个用 + 连接
    requested_start: str
    requested_end: str
    first: Optional[str]            # 返回的第一根 K 线 (含预热)
    last: Optional[str]
    rows: int
    complete: bool                  # 请求区间 (含预热扩展) 已完整下载过
    offline: bool                   # 需要下载但没有下载 (不允许或失败), 用的是本地已有部分
    fetched_at: Optional[str]       # 数据的下载时间 (缓存命中时为该覆盖区间的记录时间)
    sha256: str
    store_key: str = ""             # 读取的缓存键 (规范键或旧版别名)
    cached: bool = False            # 数据来自已有缓存, 不是本次下载
    warmup_bars: int = 0            # 请求的预热 K 线数
    warmup_rows: int = 0            # 实际返回的 start 之前的 K 线数
    suspected_corporate_actions: List[str] = field(default_factory=list)  # 不复权序列的疑似除权日
    warnings: List[str] = field(default_factory=list)
    # 请求区间包含今天 (交易所时间), 而今天还没收盘: 今天的 K 线是临时的, 未存入缓存,
    # 也不在返回的数据里 (返回的数据截至上一个已收盘的交易日)
    provisional_last_bar: bool = False
    # 预热期止于这一天 (请求区间所在覆盖区间的起始日): 缓存里更早的 K 线来自另一次
    # 下载, 没有和这一段核对过 (复权锚点可能不同), 没有拼在前面 (没有下载或下载失败). 否则为 None
    warmup_seam: Optional[str] = None
    # 返回的数据里来自更早一次下载、本次下载没有的复权 K 线的日期 (无法核对复权锚点)
    unverified: List[str] = field(default_factory=list)
    # 返回的数据在这些日期从一次下载换到另一次 (新旧两段交界后的第一天)
    splice_seams: List[str] = field(default_factory=list)
    # 去掉的 K 线: 当天收盘价确定之前取得或存入的临时数据, 没能重新下载
    dropped_provisional: List[str] = field(default_factory=list)
    # 请求区间内最后一个已收盘 (SessionClock.close_settled) 的交易日; 没有交易日历的市场为 None
    last_session: Optional[str] = None
    # 数据止于 last_session 之前, 而且不能确定数据源没有这一天的 K 线 (见 load: 数据截止日)
    ends_early: bool = False
    # 开始日期之前一根 K 线也没有时: True 之前确实没有 (那天上市), False 不能确定 (没有取到更早的). 有 K 线或没有要预热时为 None
    nothing_before: Optional[bool] = None
    # 分红、拆合股、配股: {"count": 返回区间内的次数, "sources": [来源名称], "checked": 是否都有两处来源; 来源不提供时为 None}.
    # 不复权的 load 没有用到它们, 为 None
    actions: Optional[Dict[str, Any]] = None

    def to_dict(self) -> dict:
        return asdict(self)


def bars_sha256(df: pd.DataFrame) -> str:
    """Hash of exactly the bars a run hands to the strategy and the broker, every column (Coverage.sha256 of HASH_VERSION 2).

    The sha256 of this UTF-8 text, one line per row:

        bars-v2
        date,<column>,<column>,...
        <date>,<cell>,<cell>,...

    Columns: the eight BAR_COLUMNS in that order (a column the frame does not have is
    "nan" in every row, so a missing column and a column of zeros differ), then every
    other column of the frame in sorted order of its name. The repository's Coverage
    hashes the bars it returns, before the engine adds its derived features; those come
    from code, so the run service also hashes the frame handed to the strategy, features
    included (manifest coverage features_sha256, data_hash_version 3).
    Rows: sorted by date; the date as YYYY-MM-DD, or ISO 8601 with the time when it is
    not midnight. Row and column order of the frame do not matter.
    Cells: a number (int, float or bool) as Python's shortest round-trip repr of its
    float value ("100.0", "0.1", "1e-05"; -0.0 as "0.0"), "nan" for a missing value,
    "inf" / "-inf"; any other value as the JSON string of str(value).
    """
    digest = hashlib.sha256()
    frame = df if df is not None else pd.DataFrame()
    names = list(frame.columns)
    first = {}
    for position, name in enumerate(names):
        first.setdefault(name, position)
    extra = sorted((p for p, name in enumerate(names) if name not in BAR_COLUMNS), key=lambda p: (str(names[p]), p))
    positions = [first.get(name) for name in BAR_COLUMNS] + extra
    header = list(BAR_COLUMNS) + [str(names[p]) for p in extra]
    digest.update(("bars-v2\ndate," + ",".join(header) + "\n").encode("utf-8"))
    if frame.empty:
        return digest.hexdigest()
    order = sorted(range(len(frame)), key=lambda i: pd.Timestamp(frame.index[i]))
    columns = [["nan"] * len(frame) if p is None else _hash_cells(frame.iloc[:, p]) for p in positions]
    for i in order:
        day = pd.Timestamp(frame.index[i])
        text = day.strftime("%Y-%m-%d") if day == day.normalize() else day.isoformat()
        digest.update((text + "," + ",".join(column[i] for column in columns) + "\n").encode("utf-8"))
    return digest.hexdigest()


def market_sha256(raw: pd.DataFrame, actions: Iterable[CorporateAction] = (), sessions: Optional[Iterable] = None,
                  tick: Optional[float] = None, mode: str = "") -> str:
    """Hash of what a run is made of (HASH_VERSION 3): the same prices, events and days give the same one, whoever delivered them.

    The sha256 of this UTF-8 text, one item per line:

        bars-v3 <mode>
        <date>,<open>,<high>,<low>,<close>,<volume>      prices as a number of ticks (without a tick: 7 digits), whole shares
        events
        <ex_date>,<cash>,<share_ratio>,<rights_ratio>,<rights_price>,<reference_factor>,<pay_date>[,<spun>,<spun_part>]
        sessions
        <date>

    amount, pct_change and turnover are not part of it: sources round them differently, and what is made of them is in the hash of
    the frame with its features (bars_sha256)."""
    lines = [f"bars-v3 {mode}".rstrip()]
    if raw is not None and len(raw):
        frame = raw.sort_index()
        prices = frame[["open", "high", "low", "close"]].to_numpy(dtype=float)
        cells = np.floor(prices / tick + 0.5 + 1e-6).astype(np.int64).astype(str) if tick else \
            [[f"{value:.7g}" for value in row] for row in prices.tolist()]
        volumes = ["nan" if math.isnan(value) else str(round(value)) for value in frame["volume"].to_numpy(dtype=float).tolist()]
        lines += [",".join((day, *row, volume)) for day, row, volume in zip(frame.index.strftime("%Y-%m-%d"), cells, volumes)]
    lines.append("events")
    for action in actions:
        numbers = (action.cash, action.share_ratio, action.rights_ratio, action.rights_price, action.reference_factor)
        spun = () if action.spun_part is None else (repr(action.spun), repr(action.spun_part))
        lines.append(",".join([action.ex_date, *("" if value is None else repr(float(value) + 0.0) for value in numbers), action.pay_date or "", *spun]))
    lines.append("sessions")
    lines += [] if sessions is None else pd.DatetimeIndex(sessions).strftime("%Y-%m-%d").tolist()
    return hashlib.sha256(("\n".join(lines) + "\n").encode("utf-8")).hexdigest()


def _hash_cells(values: pd.Series) -> List[str]:
    if pd.api.types.is_bool_dtype(values) or pd.api.types.is_numeric_dtype(values):
        return [repr(float(v) + 0.0) for v in values.to_numpy(dtype=float)]
    out = []
    for value in values.tolist():
        if isinstance(value, (bool, numbers.Real)):
            out.append(repr(float(value) + 0.0))
        elif value is None or (not isinstance(value, (list, dict, tuple)) and pd.isna(value)):
            out.append("nan")
        else:
            out.append(json.dumps(str(value), ensure_ascii=False))
    return out


def union_calendar(frames: Mapping[str, pd.DataFrame]) -> pd.DatetimeIndex:
    """Trading days of a multi-symbol run: every day any symbol has a bar.

    A day missing from one symbol (suspended) is still a day for the others.
    """
    days = pd.DatetimeIndex([])
    for frame in frames.values():
        days = days.union(pd.DatetimeIndex(frame.index).normalize())
    return days.sort_values().unique()


def normalize_adjust(adjust) -> str:
    value = "" if adjust is None else str(adjust).strip().lower()
    if value == "none":
        value = ""
    if value not in SUPPORTED_ADJUSTMENTS:
        raise ValueError(msg("不支持的复权方式 {adjust}; 可选 qfq (前复权) / hfq (后复权) / 空 (不复权)", adjust=f"{adjust!r}"))
    return value


def warmup_calendar_days(bars: int) -> int:
    """Calendar days that hold about `bars` trading days (A-shares trade ~242 of 365)."""
    return 0 if bars <= 0 else math.ceil(bars * 1.5) + 15


class BarRepository:
    #: False: a MarketData without its checks, for who only wants to know whether bars are still the same (Unchecked).
    checked = True

    def __init__(self, store: Optional[DataStore] = None, loader=None,
                 now: Optional[Callable[[], pd.Timestamp]] = None):
        self._now = now or pd.Timestamp.now
        if loader is None:
            from backtesting.data.loader import DataLoader
            loader = DataLoader(source="akshare", now=self._now)
        self.store = store if store is not None else DataStore()
        self.loader = loader
        self._downloaded: Optional[Tuple[str, str]] = None       # the range the last _bars call downloaded
        self.refused: Optional[str] = None                       # why the last download was not stored, a sentence; None: it was, or none came
        self.corrected = 0                                       # stored closes that the downloads of this repository made others
        self.events_asked, self.events_renewed = False, True     # by the last load_market: they were asked for just now; False: nobody answered

    # ------------------------------------------------------------------ #
    #  公开 API
    # ------------------------------------------------------------------ #

    def load(
        self,
        ticker,
        start,
        end,
        adjust: str = "qfq",
        warmup_bars: int = 0,
        allow_download: bool = True,
    ) -> Tuple[pd.DataFrame, Coverage]:
        """Bars for [start, end] plus up to `warmup_bars` bars before start.

        Raises SymbolError (a ValueError) for an unknown symbol, ValueError for an
        invalid request, BarsUnavailableError when there is nothing to return, and
        ActionsUnavailable (one of those) when the prices cannot be adjusted.
        """
        sym, adjust = resolve(ticker), normalize_adjust(adjust)
        if not adjust or not sym.adjustable:
            out, coverage, _ = self._bars(sym, start, end, "", warmup_bars, allow_download)
            return out, coverage
        if self._imported(sym, adjust, start, end):
            out, coverage, _ = self._bars(sym, start, end, adjust, warmup_bars, False)
            return out, coverage
        try:
            raw, coverage, asked = self._bars(sym, start, end, "", warmup_bars, allow_download, target=adjust)
        except BarsUnavailableError as exc:
            if adjust not in self.available(sym):
                raise
            try:                                 # an imported series that holds a part of the window
                out, coverage, _ = self._bars(sym, start, end, adjust, warmup_bars, False)
            except BarsUnavailableError:
                raise exc from None
            return out, coverage
        if raw.empty:
            return raw, replace(coverage, adjust=adjust)
        found = self._events(sym, raw, allow_download, coverage, asked)
        coverage.warnings = coverage.warnings + found.warnings
        out = adjusted(raw, found.actions, adjust)
        out.attrs["factor_sources"] = found.sources
        return out, replace(coverage, adjust=adjust, actions=found.summary(), sha256=market_sha256(
            raw, found.actions, tick=_tick_of(sym), mode=adjust))

    def load_market(self, ticker, start, end, warmup_bars: int = 0, allow_download: bool = True, now=None, again: bool = False,
                    events_again: bool = False) -> MarketData:
        """Everything a run on [start, end] needs, with up to `warmup_bars` bars before start (contracts.MarketData): traded bars,
        events, the exchange's days, facts and checks. ``coverage.adjust`` is "real".

        again: the owner wants the whole series anew. It is downloaded whatever is stored, takes the place of every bar he did not
        import himself, also where it says something else than before, and the events are asked for as well. events_again: only these are.

        Raises like ``load``. A check that is ``bad`` is in ``checks``: whether to run on it is the caller's decision."""
        sym = resolve(ticker)
        forget = getattr(self.loader, "forget", None)
        if (again or events_again) and forget is not None:
            forget(sym.ticker)
        anew = self.fetch_whole(sym, start, end, now, again=True) if again else None
        raw, coverage, asked = self._bars(sym, start, end, "", warmup_bars, allow_download, now=now, target="real")
        asked = asked or anew
        if raw.empty:
            raise BarsUnavailableError(msg("{ticker} 在 {first} 到 {last} 没有行情。请换一段日期。", ticker=sym.ticker,
                                           first=coverage.requested_start, last=coverage.requested_end))
        found = self._events(sym, raw, allow_download, coverage, asked, now=now, again=again or events_again)
        self.events_asked, self.events_renewed = found.fetched, found.renewed
        if allow_download and (asked is not None or instruments.lot_missing(sym.ticker, self._directory)):
            self._refresh_facts(sym)
        late = asked is None and allow_download and any([self._compare_late(sym, now), self._look_at_import(sym, now)])
        until = pd.Timestamp(coverage.last_session) if coverage.last_session and not coverage.ends_early else raw.index[-1]
        expected = self._sessions(sym, raw.index[0], max(until, raw.index[-1]), allow_download, now)
        market = self._assembled(sym, raw, found, expected, coverage)
        if asked is not None or found.fetched or late:
            self._review(sym, now)
        return market

    def market_without_events(self, ticker, start, end, warmup_bars: int = 0, allow_download: bool = True, now=None) -> MarketData:
        """load_market for a run that leaves dividends and splits out, when nobody knows them: the traded prices with their checks, no events, and in
        ``coverage.suspected_corporate_actions`` the days whose price jumps and stays there."""
        sym = resolve(ticker)
        raw, coverage, _ = self._bars(sym, start, end, "", warmup_bars, allow_download, now=now, target="real")
        if raw.empty:
            raise BarsUnavailableError(msg("{ticker} 在 {first} 到 {last} 没有行情。请换一段日期。", ticker=sym.ticker,
                                           first=coverage.requested_start, last=coverage.requested_end))
        until = pd.Timestamp(coverage.last_session) if coverage.last_session and not coverage.ends_early else raw.index[-1]
        expected = self._sessions(sym, raw.index[0], max(until, raw.index[-1]), allow_download, now)
        coverage.suspected_corporate_actions = _gaps_of(raw, sym)
        return self._assembled(sym, raw, _Events(asked=None), expected, coverage)

    def imported_market(self, ticker, start, end, adjust: str, warmup_bars: int = 0) -> MarketData:
        """A run on the adjusted series that the owner imported: its bars as they are and no events. The exchange's days are known, so that a hole
        in the file is not taken for a series without one: ``bad`` where the traded prices stored beside it have a trade."""
        sym = resolve(ticker)
        bars, coverage, _ = self._bars(sym, start, end, adjust, warmup_bars, False)
        if bars.empty:
            raise BarsUnavailableError(msg("{ticker} 在 {first} 到 {last} 没有行情。请换一段日期。", ticker=sym.ticker,
                                           first=coverage.requested_start, last=coverage.requested_end))
        until = pd.Timestamp(coverage.last_session) if coverage.last_session and not coverage.ends_early else bars.index[-1]
        until = max(until, bars.index[-1])
        expected = self._sessions(sym, bars.index[0], until, False)
        market = MarketData.build(sym.ticker, bars, sessions=expected)
        market.coverage = coverage
        market.checks = [checks.sessions(bars, expected, self._traded_beside(sym, bars, until), until, imported=True), checks.not_compared()]
        return market

    def _traded_beside(self, sym: Symbol, bars: pd.DataFrame, until: pd.Timestamp) -> Optional[checks.Comparison]:
        """Which days of an imported series the traded prices of the same instrument have too; None without any."""
        found = [frame for key in self.store.stored_symbols(sym.store_keys) if len(frame := self._read(key, bars.index[0], until, ""))]
        if not found:
            return None
        frame = max(found, key=len)
        traded = frame.index[frame["volume"] > 0]
        return checks.Comparison(
            source=msg("另外存着的真实价格"), compare="level", first=_day(frame.index[0]), last=_day(frame.index[-1]), same=0, compared=0, differences=[], far=0,
            only_there=[_day(day) for day in traded.difference(bars.index)], only_here=[])

    def stored_market(self, ticker, now=None, start: Optional[str] = None, end: Optional[str] = None) -> Optional[MarketData]:
        """Everything that is stored of an instrument, or its days from ``start`` to ``end``, with its checks; None when no traded prices are.
        Nothing is downloaded or written: the data page's GET routes use it."""
        sym = resolve(ticker)
        series = self.available(sym).get("")
        first, last = (max(series["first"], start or ""), min(series["last"], end or "9")) if series is not None else ("9", "")
        if first > last:
            return None
        raw, coverage, _ = self._bars(sym, first, last, "", 0, False, now=now, target="real")
        if raw.empty:
            return None
        stored = self.store.load_actions(sym.ticker)
        found = _Events(asked=False) if not sym.adjustable else _Events(asked=None) if stored is None else \
            _Events.of_the_store(stored, sym, raw).asked_for(stored, _day(raw.index[0]), _day(raw.index[-1]))
        coverage.ends_early, coverage.last_session = self._behind(sym, raw, series["store_key"], now)
        expected = self._sessions(sym, raw.index[0], raw.index[-1], False, now)
        return self._assembled(sym, raw, found, expected, coverage, unasked=self._never_asked(series["store_key"], expected))

    def _never_asked(self, key: str, expected: Optional[pd.DatetimeIndex]) -> pd.DatetimeIndex:
        """The sessions between two downloads that nobody has asked a source for: several short runs leave them. They are not lacking."""
        spans = self.store.get_coverage(key, "")
        if expected is None or not spans:
            return pd.DatetimeIndex([])
        days = expected.strftime("%Y-%m-%d")
        return expected[[not any(start <= day <= end for start, end, _ in spans) for day in days]]

    def _behind(self, sym: Symbol, raw: pd.DataFrame, key: str, now) -> Tuple[bool, Optional[str]]:
        """(a bar is still to come, the last session the stored bars were asked for). What nobody asked for is not missing: only
        the list of the data page says that a series could be brought up to date."""
        now = now if now is not None else self._now()
        until = max((end for _, end, _ in self.store.get_coverage(key, "")), default=None)
        if until is None:
            return False, None
        session = last_settled_session(sym.market, min(pd.Timestamp(until), DataStore.last_complete_day(now, sym.market)), now)
        return (False, None) if session is None else (self._ends_early(raw, session, key, "", sym.market), _day(session))

    # ------------------------------------------------------------------ #
    #  不复权 K 线, 或一份导入的复权 K 线
    # ------------------------------------------------------------------ #

    def _imported(self, sym: Symbol, adjust: str, start, end) -> bool:
        """The owner imported this adjusted series, and it holds the window."""
        try:
            first, last = _day(start), _day(end)
        except (TypeError, ValueError):
            return False
        now = self._now()
        return any(self.store.is_data_available(key, first, last, adjust, now=now)
                   and self.store.get_sources(key, adjust, first, last) == [IMPORT]
                   for key in self.store.stored_symbols(sym.store_keys))

    def _bars(self, sym: Symbol, start, end, adjust: str, warmup_bars: int, allow_download: bool, *, now=None,
              target: str = "") -> Tuple[pd.DataFrame, Coverage, Optional[Tuple[str, str]]]:
        """(bars, coverage, the range downloaded by this call or None) of the stored series ``adjust``: "" the traded prices, else
        one the owner imported. ``target``: what the bars are for ("real", "qfq", "hfq"; "": they are used as they are)."""
        if isinstance(warmup_bars, bool) or not isinstance(warmup_bars, numbers.Integral) or warmup_bars < 0:
            raise ValueError(f"warmup_bars 必须是非负整数, 收到 {warmup_bars!r}")
        warmup_bars = int(warmup_bars)
        try:
            start_ts = pd.Timestamp(start).normalize()
            end_ts = pd.Timestamp(end).normalize()
        except (TypeError, ValueError) as exc:
            raise ValueError(f"日期格式不正确: {start!r} ~ {end!r}") from exc
        if pd.isna(start_ts) or pd.isna(end_ts):
            raise ValueError(f"日期格式不正确: {start!r} ~ {end!r}")
        if end_ts < start_ts:
            raise ValueError(f"结束日期 {_day(end_ts)} 早于开始日期 {_day(start_ts)}")
        now = now if now is not None else self._now()
        if not isinstance(now, datetime):
            now = pd.Timestamp(now)
        # An aware datetime is kept as is: no pandas time-zone conversion (see DataStore._moment).
        hints = self._other_adjustments(sym, adjust, target) if sym.adjustable else []
        self._downloaded = None

        load_start = start_ts - pd.Timedelta(days=warmup_calendar_days(warmup_bars))
        final_day = DataStore.last_complete_day(now, sym.market)
        today = DataStore.exchange_day(now, sym.market)
        # A day the exchange is closed has no bar to wait for.
        provisional = end_ts >= today > final_day and _session_clock().is_trading_day(sym.market, today.date())
        try:
            frame, info = self._load_range(sym, load_start, end_ts, adjust, allow_download, now, start_ts,
                                           need_before=warmup_bars)
        except BarsUnavailableError as exc:
            if not hints:
                raise
            raise BarsUnavailableError(msg(" ").join([str(exc), *hints])) from None
        before = frame[frame.index < start_ts]
        if warmup_bars and len(before) < warmup_bars and len(frame) \
                and frame.index[0] <= load_start + pd.Timedelta(days=10):
            # The data reaches the extended start, so there is probably more before it.
            load_start -= pd.Timedelta(days=warmup_calendar_days(warmup_bars - len(before)) + 30)
            frame, info = self._load_range(sym, load_start, end_ts, adjust, allow_download, now, start_ts,
                                           need_before=warmup_bars)
            before = frame[frame.index < start_ts]
        if warmup_bars and not adjust and len(before) < warmup_bars and len(frame) and not info["offline"]:
            load_start, frame, info = self._further_back(sym, load_start, start_ts, end_ts, frame, info, allow_download, now, warmup_bars)
            before = frame[frame.index < start_ts]

        # The data end (module notes): a cached series that stops before the last settled
        # session may only have been fetched before the provider published that session.
        # Up to the last day the bar cache itself takes as final for this key: a ticker the cache
        # cannot place in a market (the demo's) has no final bar of today there.
        session = last_settled_session(
            sym.market, min(end_ts, DataStore.last_complete_day(now, market_of(sym.ticker))), now)
        refresh_failed = None
        checked = self._checked_since(session, info["store_key"], adjust, sym.market, now) \
            if session is not None else None
        if session is not None and allow_download and info["cached"] and not info["offline"] and checked is None \
                and self._ends_early(frame, session, info["store_key"], adjust, sym.market):
            try:
                frame, info = self._load_range(sym, load_start, end_ts, adjust, allow_download, now, start_ts,
                                               need_before=warmup_bars, refresh=True)
            except _RefreshFailed as exc:
                refresh_failed = str(exc)
            before = frame[frame.index < start_ts]
        ends_early = session is not None and self._ends_early(frame, session, info["store_key"], adjust,
                                                              sym.market)

        warnings = hints + info["warnings"]
        if provisional:
            settled = bar_final_at(today, sym.market).strftime("%H:%M")
            warnings.append(
                f"{_day(today)} 的日 K 线要到收盘后 (交易所时间 {settled}) 才是最终数据, 现在是临时的: "
                f"未存入缓存, 也不在返回的数据里, 数据截至 {_day(final_day)}; 收盘后再运行会重新下载"
            )
        elif info.get("dropped"):
            warnings.append(f"去掉了 {_list_days(info['dropped'])} 的 K 线: 晚于最后一个已收盘的交易日 {_day(final_day)}")
        inside = frame[(frame.index >= start_ts) & (frame.index <= end_ts)]
        kept = before.iloc[len(before) - min(warmup_bars, len(before)):] if warmup_bars else before.iloc[:0]
        out = pd.concat([kept, inside]) if len(kept) else inside.copy()
        complete = info["complete"]
        if info.get("window_only") and not info.get("warmup_seam") and len(kept) >= warmup_bars:
            # The window's interval held every warm-up bar asked for: nothing the run
            # uses is missing or from another download.
            complete = True
        returned = {_day(day) for day in out.index}
        # Left out of the bars returned (from their first date on; not an earlier
        # warm-up bar the run would not have used anyway).
        since = min(out.index[0], start_ts) if len(out) else start_ts
        stale = sorted({day for day in info.get("stale", [])
                        if since <= pd.Timestamp(day) <= final_day and day not in returned})
        if stale:
            complete = False
            warnings.append(
                f"去掉了 {_list_days(stale)} 的 K 线: 它们是当天收盘前取得或存入的临时数据, 不是当天最终的"
                f" K 线, 也没能重新下载; 数据不完整"
            )
        if ends_early:
            complete = False
            settled = _session_clock().close_settled(sym.market, session.date())
            why = (f"重新下载失败 ({refresh_failed})" if refresh_failed else
                   "未允许下载" if not allow_download else
                   f"{checked.strftime('%H:%M')} 下载时数据源也没有" if checked is not None and info["cached"]
                   else "重新下载也没有")
            warnings.append(
                f"数据截至 {_day(out.index[-1]) if len(out) else '(无)'}, 而 {_day(session)} 已收盘 "
                f"(交易所时间 {settled.strftime('%H:%M')}): 本地缓存没有这一天的 K 线, {why}; 数据源可能还没"
                f"发布 (也可能停牌), 数据不完整, 稍后再运行会重新下载"
            )
        if warmup_bars and len(kept) < warmup_bars:
            warnings.append(
                f"预热期只取到 {len(kept)}/{warmup_bars} 根 K 线"
                + (f" (数据从 {_day(frame.index[0])} 开始)" if len(frame) else "")
            )
        if inside.empty:
            warnings.append(f"{_day(start_ts)}~{_day(end_ts)} 区间内没有 K 线")
        suspected = []
        if adjust:
            warnings.append(IMPORTED_NOTE)
        elif not target:
            # Always, whatever the gap scan below finds (it never sees cash dividends).
            warnings.append(UNADJUSTED_INDEX_NOTE if sym.kind == INDEX else UNADJUSTED_NOTE)
        if adjust == "" and not target and sym.kind != INDEX:
            for event in scan_corporate_action_gaps(out, symbol=sym):
                suspected.append(event.date)
                warnings.append(
                    f"疑似除权/拆合股 {event.date}: 不复权价格较前一日 {event.change:+.1%}, 之后未回到原价位; "
                    f"回测会把它当成真实涨跌, 请改用真实价格"
                )

        coverage = Coverage(
            ticker=sym.ticker,
            adjust=adjust or (target if target == "real" else ""),
            source=info["source"],
            requested_start=_day(start_ts),
            requested_end=_day(end_ts),
            first=_day(out.index[0]) if len(out) else None,
            last=_day(out.index[-1]) if len(out) else None,
            rows=len(out),
            complete=complete,
            offline=info["offline"],
            fetched_at=info["fetched_at"],
            # Of bars that something is made from (target), it is worked out with their events, by who makes it.
            sha256="" if target and len(out) else market_sha256(out, tick=None if adjust else _tick_of(sym), mode=adjust),
            store_key=info["store_key"],
            cached=info["cached"],
            warmup_bars=warmup_bars,
            warmup_rows=len(kept),
            suspected_corporate_actions=suspected,
            warnings=warnings,
            provisional_last_bar=provisional,
            warmup_seam=info.get("warmup_seam"),
            dropped_provisional=stale,
            last_session=_day(session) if session is not None else None,
            ends_early=ends_early,
            nothing_before=None if len(before) or not warmup_bars or not len(frame) else self._nothing_before(sym, frame),
        )
        out = out.copy()
        out.attrs = {"source": info["source"], "ticker": sym.ticker, "volume_unit": "shares"}
        out["pct_change"] = (out["close"] / out["close"].shift(1) - 1) * 100
        return out, coverage, self._downloaded

    def _further_back(self, sym: Symbol, load_start: pd.Timestamp, start: pd.Timestamp, end: pd.Timestamp, frame: pd.DataFrame, info: dict,
                      allow_download: bool, now, wanted: int):
        """(load_start, frame, info) from further back, when the days before the window hold fewer bars than ``wanted`` and are not known to
        begin where the data begins: the instrument was halted for long, or was listed just then. The run needs the last bar before the window,
        whenever it was, to decide on for the first day.

        The same steps every time, whatever is stored: a good year, then everything there is, until there are enough bars, or at least one after
        the first step. So a second run has the bars of the first one. Without a download the stored days that join the window are used."""
        for first in (load_start - FURTHER_BACK, FIRST_DAY):
            have = int((frame.index < start).sum())
            if have >= wanted or have and first == FIRST_DAY or first >= load_start or self._nothing_before(sym, frame):
                break
            allow_download = allow_download and not info.get("failed")           # one wait for a source that is silent, not three
            try:
                wider, about = self._load_range(sym, first, end, "", allow_download, now, start, need_before=wanted)
            except BarsUnavailableError:
                break
            if about["offline"]:
                break
            about["failed"] = about.get("failed") or info.get("failed")
            if len(wider) and wider.index[0] < frame.index[0]:
                load_start, frame, info = first, wider, about
            elif first == FIRST_DAY and not about.get("window_only") and not self.store.read_only:
                self.store.save_facts(sym.ticker, {FIRST_BAR: _day(frame.index[0])})
            info["failed"] = about["failed"]
        return load_start, frame, info

    def _nothing_before(self, sym: Symbol, frame: pd.DataFrame) -> bool:
        """The bars begin on the first day of trading, or with the first bar any source has: everything was asked for once."""
        known = self.store.load_facts(sym.ticker)
        begins = max((day for day in (known.get("listed"), known.get(FIRST_BAR)) if day), default=None)
        return begins is not None and begins >= _day(frame.index[0])

    def available(self, ticker) -> dict:
        """Adjustments with local bars for this instrument, canonical key first.

        {"": {"store_key": "600519", "rows": 242, "first": ..., "last": ...,
              "coverage": [[start, end], ...], "sources": ["import"]}, "qfq": {...}}
        Callers use it to offer the adjustment that has data (e.g. a CSV import,
        stored as 不复权) instead of downloading another one over it.
        """
        sym = resolve(ticker)
        keys = self.store.stored_symbols(sym.store_keys)
        by_key = {item["symbol"]: item["adjustments"] for item in self.store.list_available(keys)}
        found = {}
        for key in keys:
            for item in by_key.get(key, []):
                if item["adjust"] not in found:
                    found[item["adjust"]] = {"store_key": key, **{k: v for k, v in item.items() if k != "adjust"}}
        return found

    # ------------------------------------------------------------------ #
    #  内部方法
    # ------------------------------------------------------------------ #

    def _other_adjustments(self, sym: Symbol, adjust: str, target: str = "") -> List[str]:
        """Hints about local data stored under other adjustments, when none is under `adjust`. For an adjusted ``target`` there
        are none: its bars are worked out from the traded prices, and an imported series of its own was looked at before."""
        available = self.available(sym) if target in ("", "real") else {adjust: None}
        if adjust in available:
            return []
        return [
            msg("本地另有{adjusted}数据 ({key}, {first}~{last}, 来源 {sources}) 未使用; 要用它请选择{adjusted}",
                adjusted=_ADJUST_NAMES[other], key=info["store_key"], first=info["first"], last=info["last"],
                sources="+".join(info["sources"]))
            for other, info in available.items() if other in _ADJUST_NAMES
        ]

    # -- a download, before and after it is stored ------------------------

    def fetch_whole(self, ticker, start, end, now=None, again: bool = False) -> Tuple[str, str]:
        """Download everything that is stored and [start, end] once more, and hold it against what is there as any download; with
        ``again`` it takes its place whatever it says. The range; BarsUnavailableError says why that did not work."""
        sym, now = resolve(ticker), now if now is not None else self._now()
        if self.keeps_his(sym):
            raise BarsUnavailableError(ONLY_HIS)
        first, last = self.store.get_date_range(sym.ticker, "")
        lo, hi = min(_day(start), first or _day(start)), max(_day(end), last or _day(end))
        self._downloaded = None
        try:
            self._load_range(sym, pd.Timestamp(lo), pd.Timestamp(hi), "", True, now, refresh=True, again=again)
        except _RefreshFailed as exc:
            raise BarsUnavailableError(self.refused or msg("没有重新下载成功，已经存的行情没有变：{why}。请稍后再试。", why=str(exc))) from None
        return self._downloaded or (lo, hi)

    # -- the owner's own bars --------------------------------------------

    def keeps_his(self, sym: Symbol) -> bool:
        """The owner chose his own prices of this instrument: nothing is downloaded beside them."""
        return self.store.load_checks(sym.ticker).get(sym.ticker, {}).get(CHOICE, {}).get("data", {}).get("keep") == imports.KEEP

    def choose(self, ticker, keep: str, now=None) -> int:
        """The owner's answer when his prices and the downloaded ones do not belong together. "import": only his stay, and nothing is
        downloaded any more; "download": his are deleted, the next update fetches them. The number of bars that are gone; None in
        ``imported_days`` afterwards means that he has none."""
        sym = resolve(ticker)
        gone = self.store.delete_downloaded(sym.ticker) if keep == imports.KEEP else self.store.delete_imported(sym.ticker)
        self.store.drop_checks(sym.ticker, (CHOICE, _HIS_COMPARED, imports.ID) if keep != imports.KEEP else ())
        if keep == imports.KEEP:
            self.store.save_check(sym.ticker, CHOICE, "ok", {"keep": keep}, _aware(now if now is not None else self._now()).isoformat(timespec="seconds"))
        self._review(sym, now)
        return gone

    def downloaded_beside(self, ticker, bars: pd.DataFrame) -> pd.DataFrame:
        """The stored bars of the days of ``bars`` that were downloaded, with their ``source``; empty without any."""
        sym = resolve(ticker)
        first, last = _day(bars.index[0]), _day(bars.index[-1])
        stored = self._read(sym.ticker, pd.Timestamp(first), pd.Timestamp(last), "")
        stored = stored[stored.index.isin(bars.index) & ~stored.index.isin(pd.DatetimeIndex(self.store.imported_days(sym.ticker)))]
        stored.attrs = {"source": next((name for name in self.store.get_sources(sym.ticker, "", first, last) if name != IMPORT), sym.provider), "compare": "level"}
        return stored

    def compare_his(self, ticker, bars: pd.DataFrame, other: pd.DataFrame) -> Optional[checks.Comparison]:
        """The owner's closes against downloaded ones of the same days, with every difference; None without a common day."""
        return self._compare(resolve(ticker), bars, other, most=None) if len(bars) and len(other) else None

    def imported_anew(self, ticker, now=None, beside: Optional[pd.DataFrame] = None) -> None:
        """A file was imported: what was chosen and compared before was about another one. ``beside``: the downloaded bars whose places it took
        (downloaded_beside, asked before): they are gone, and what they said about the file is kept."""
        sym = resolve(ticker)
        self.store.drop_checks(sym.ticker, (CHOICE, _HIS_COMPARED))
        if beside is not None and len(beside) >= imports.OVERLAP:
            self._keep_his(sym, self.store.imported_days(sym.ticker), beside, now if now is not None else self._now())
        self._review(sym, now)

    def volumes_in_shares(self, ticker, now=None) -> int:
        """The owner's volumes, which are in lots, times what the comparison with a download says. The number of days; 0 when they are in shares."""
        sym = resolve(ticker)
        row = self.store.load_checks(sym.ticker).get(sym.ticker, {}).get(_HIS_COMPARED)
        factor = row["data"].get("volume") if row is not None else None
        if not factor:
            return 0
        his = self.store.imported_days(sym.ticker)
        self.store.scale_volume(sym.ticker, "", his, factor)
        self.store.save_check(sym.ticker, _HIS_COMPARED, row["status"], {**row["data"], "volume": None}, row["checked_at"])
        self._review(sym, now)
        return len(his)

    # -- days he says are real -------------------------------------------

    def confirm(self, ticker, day: str, real: bool, now=None) -> MarketData:
        """The owner looked at a day whose price jumped, and says that it really did (or takes that back). It is kept with the change it was
        about: when the stored price of the day becomes another one, he has not said anything about that. The stored market with its checks.
        KeyError when there is nothing to say about the day: no check doubts it."""
        sym = resolve(ticker)
        market = self.stored_market(sym, now)
        check = next((check for check in market.checks if check.id == "moves"), None) if market is not None else None
        row = next((row for row in (check.detail.get("days") or () if check is not None else ()) if row["date"] == day), None)
        kept = self.store.load_checks(sym.ticker).get(sym.ticker, {}).get(_REAL, {}).get("data", {}).get("days", [])
        if row is None or real and not (row["can_confirm"] or row["confirmed"]) or not real and not any(said["day"] == day for said in kept):
            raise KeyError(day)
        stamp = _aware(now if now is not None else self._now()).isoformat(timespec="seconds")
        kept = [said for said in kept if said["day"] != day] + ([{"day": day, "change": row["change"], "said_at": stamp}] if real else [])
        self.store.save_check(sym.ticker, _REAL, "ok", {"days": sorted(kept, key=lambda said: said["day"])}, stamp)
        self._review(sym, now)
        return self.stored_market(sym, now)

    def _reach(self, sym: Symbol, lo: pd.Timestamp, hi: pd.Timestamp, his: Sequence[str]) -> Tuple[pd.Timestamp, pd.Timestamp]:
        """[lo, hi] and the owner's bars around it: only prices of common days can be compared."""
        if not his:
            return lo, hi
        last = max(hi, pd.Timestamp(his[-1]))
        least = max(his[0], _day(last - pd.DateOffset(years=COMPARED_YEARS)))
        return min(lo, pd.Timestamp(least)), last

    def _his_against(self, sym: Symbol, his: Sequence[str], frame: pd.DataFrame, now) -> Optional[checks.Comparison]:
        """The owner's closes against downloaded ones, kept with the prices it was about."""
        source, other = frame.attrs.get("source") or sym.provider, frame.copy()
        tencent = frame.index[-1] if source == PROVIDER_TENCENT else pd.Timestamp(frame.attrs.get("earlier", (FIRST_DAY,))[0])
        if sym.market == "US":
            other = other[(other.index >= US_TENCENT_FROM) | (other.index > tencent)]
        other.attrs = {"source": source, "compare": "level"}
        return self._keep_his(sym, his, other, now)

    def _keep_his(self, sym: Symbol, his: Sequence[str], other: pd.DataFrame, now) -> Optional[checks.Comparison]:
        ours = self._read(sym.ticker, pd.Timestamp(his[0]), pd.Timestamp(his[-1]), "")
        ours = ours[ours.index.isin(pd.DatetimeIndex(his))]
        found = self.compare_his(sym, ours, other)
        if found is not None:
            self.store.save_check(sym.ticker, _HIS_COMPARED, "ok", {
                **found.to_dict(), "closes": _closes_sha(ours, found.first, found.last), "volume": imports.volume_factor(ours, other)}, _stamp(now))
        return found

    def _not_his(self, sym: Symbol, found: Optional[checks.Comparison]) -> bool:
        """What was downloaded is not the same kind of prices as the owner's: the two are not put into one series."""
        if found is None or not found.differences:
            return False
        stored = self.store.load_actions(sym.ticker)
        his = self._read(sym.ticker, pd.Timestamp(found.first), pd.Timestamp(found.last), "")
        his = his[his.index.isin(pd.DatetimeIndex(self.store.imported_days(sym.ticker)))]
        return imports.verdict(found) == "bad" or imports.judge(his, found, stored["actions"] if stored is not None else []).kind in ("adjusted", "mixed")

    def _look_at_import(self, sym: Symbol, now) -> bool:
        """The owner's bars were never held against anybody's, because nothing had to be downloaded: ask for them once."""
        if not sym.adjustable or self.store.read_only or self.keeps_his(sym):
            return False
        his = self.store.imported_days(sym.ticker)
        if not his:
            return False
        row = self.store.load_checks(sym.ticker).get(sym.ticker, {}).get(_HIS_COMPARED)
        now = _aware(now if now is not None else self._now())
        if row is not None and (self._his_comparison(sym, his, row) is not None or timedelta(0) <= now - _aware(row["checked_at"]) < COMPARE_AGAIN):
            return False
        lo, hi = self._reach(sym, pd.Timestamp(his[-1]), pd.Timestamp(his[-1]), his)
        try:
            frame = self.loader.get_daily(sym.ticker, _day(lo), _day(hi), "")
            require_valid_daily_bars(frame, symbol=sym.ticker, adjust="")
            found = self._his_against(sym, his, frame, now)
        except Exception as exc:                 # noqa: BLE001 (a check, never a condition)
            log_failure(logger, f"[Backtest] prices to compare the imported ones of {sym.ticker} with", exc)
            found = None
        if found is None:
            self.store.save_check(sym.ticker, _HIS_COMPARED, "unknown", {}, _stamp(now))
        return True

    def _his_comparison(self, sym: Symbol, his: Sequence[str], row: Optional[Mapping[str, Any]]) -> Optional[checks.Comparison]:
        """The kept comparison of the owner's bars, when they are still the ones it was made with."""
        if row is None or not row["data"].get("closes"):
            return None
        found = checks.Comparison.from_dict(row["data"])
        ours = self._read(sym.ticker, pd.Timestamp(found.first), pd.Timestamp(found.last), "")
        return found if _closes_sha(ours[ours.index.isin(pd.DatetimeIndex(his))], found.first, found.last) == row["data"]["closes"] else None

    def imported_check(self, ticker) -> Optional[DataCheck]:
        """What is to be said about the owner's bars of an instrument, all of them; None when he imported none."""
        sym = resolve(ticker)
        his = self.store.imported_days(sym.ticker) if sym.adjustable else []
        if not his:
            return None
        rows = self.store.load_checks(sym.ticker).get(sym.ticker, {})
        bars = self._read(sym.ticker, pd.Timestamp(his[0]), pd.Timestamp(his[-1]), "")
        stored = self.store.load_actions(sym.ticker)
        found = self._his_comparison(sym, his, rows.get(_HIS_COMPARED))
        return imports.check(bars[bars.index.isin(pd.DatetimeIndex(his))], stored["actions"] if stored is not None else [], found,
                             rows.get(CHOICE, {}).get("data", {}).get("keep"), rows[_HIS_COMPARED]["data"].get("volume") if found is not None else None)

    # -- a download against what is there ----------------------------------

    @staticmethod
    def _compare(sym: Symbol, ours: pd.DataFrame, other: pd.DataFrame, own: Sequence[Tuple[str, str]] = (),
                 most: Optional[int] = checks.DIFFERENCES_KEPT) -> Optional[checks.Comparison]:
        """checks.compare, without the days on which the other source only repeats its bar of the day before and we have none: the
        instrument was halted, and nobody traded the same number of shares at the same four prices again. ``own``: the days on which
        our bars are the other source's own; that it agrees with itself is no comparison."""
        repeats = lambda bars: (bars[_FIGURES] == bars[_FIGURES].shift(1)).all(axis=1)                # noqa: E731
        copies = repeats(other) & ~other.index.isin(ours.index)
        if copies.any() and repeats(ours).mean() < 0.5:          # where our own bars repeat all the time, it says nothing
            attrs, other = other.attrs, other[~copies]
            other.attrs = attrs
        for lo, hi in own:
            ours, other = (table[(table.index < lo) | (table.index > hi)] for table in (ours, other))
        return checks.compare(ours, other, checks.tolerance_of(sym), most)

    def _comparison(self, sym: Symbol, rows: Mapping[str, Mapping[str, Any]]) -> Optional[checks.Comparison]:
        """The kept comparison with the second source, when the prices it was made with are still the ones that are stored."""
        data = rows.get("comparison", {}).get("data")
        if data is None or not data.get("closes"):
            return None
        found = checks.Comparison.from_dict(data)
        ours = self._read(sym.ticker, pd.Timestamp(found.first), pd.Timestamp(found.last), "")
        return found if _closes_sha(ours, found.first, found.last) == data["closes"] else None

    def _refuse_contradiction(self, sym: Symbol, frame: pd.DataFrame, stored: pd.DataFrame, other: Optional[pd.DataFrame]) -> None:
        """DataQualityError when a download says something else than what is stored on more than a few days, and nobody else says so
        too: a source that answers with another stock, or in another unit, must not take the place of prices that were confirmed."""
        ours, theirs = stored[stored["volume"] > 0]["close"], frame[frame["volume"] > 0]["close"]
        shared = ours.index.intersection(theirs.index)
        gap = (ours[shared] - theirs[shared]).abs()
        changed, far = gap.index[gap > checks.tolerance_of(sym)], gap.index[gap > checks.FAR_APART * ours[shared]]
        confirmed = self._comparison(sym, self.store.load_checks(sym.ticker).get(sym.ticker, {}))
        if confirmed is not None and confirmed.compare == "level":
            doubtful = {row[0] for row in confirmed.differences}
            sure = [day for day in changed if confirmed.holds(_day(day)) and _day(day) not in doubtful]
        else:
            sure = []
        if len(sure) <= FEW_CHANGED and len(far) <= max(FEW_CHANGED, checks.MOSTLY * len(shared)):
            return
        apart = changed if len(sure) > FEW_CHANGED else far
        if other is not None and other.attrs.get("compare", "level") == "level":
            both = other["close"].reindex(apart).dropna()
            if len(both) >= min(len(apart), checks_needed(len(apart))) \
                    and ((both - theirs[both.index]).abs() <= checks.tolerance_of(sym)).mean() >= 0.9:
                return                           # the second source has the new prices too: the old ones were corrected
        day = apart[-1]
        said = msg("{source}这次给的收盘价和已经存的有 {count} 天不同（例如 {day}：原来 {before}，现在 {after}），没有别的来源能证明新的才对，所以没有保存。"
                           "过一会儿再更新；要是确定新的才对，就在“看数据”里删掉这只股票，再下载一次。", source=imports.label(frame.attrs.get("source") or sym.provider),
                           count=len(apart), day=_day(day), before=f"{ours[day]:g}", after=f"{theirs[day]:g}")
        raise DataQualityError(said)

    def _vetted(self, sym: Symbol, frame: pd.DataFrame, lo: pd.Timestamp, hi: pd.Timestamp, now=None,
                again: bool = False) -> Tuple[pd.DataFrame, Optional[pd.DataFrame]]:
        """(the download, with days another source has and it lacks; that source's bars). DataQualityError when it must not be
        stored (module notes). ``again``: the owner wants the new prices whatever the stored ones say."""
        if not sym.adjustable:                   # an index: its amount belongs to other shares, and nobody is asked for it twice
            return frame, None
        units = checks.scale(frame)
        if units.status == "bad":
            raise DataQualityError(units.text)
        held = self.store.get_date_range(sym.ticker, "")
        stored, his = self._read(sym.ticker, lo, hi, ""), self.store.imported_days(sym.ticker) if held[0] is not None else []
        if his:
            if self._not_his(sym, self._his_against(sym, his, frame, now)):
                self._review(sym, now)           # the list of the data page says it as well
                raise DataQualityError(msg("你导入的价格和下载的不是一回事，下载的没有接在后面。请在“看数据”里打开这只股票，选一份：用导入的，还是换成下载的。"))
            stored = stored[~stored.index.isin(pd.DatetimeIndex(his))]
        if sym.market == "US" and len(stored) and not again:
            _refuse_another_scale(sym, frame, stored)
        other = self._second_source(sym, min(_day(lo), held[0] or _day(lo)), max(_day(hi), held[1] or _day(hi)))
        if len(stored) and not again:
            self._refuse_contradiction(sym, frame, stored, other)
        if other is None:
            return frame, None
        found = self._compare(sym, frame, other)
        if checks.not_the_same(found):
            raise DataQualityError(msg("{ticker} 的价格和{source}有 {count} 天相差超过 1%，没有保存。请稍后再试。", ticker=sym.ticker,
                                       source=checks.source_label(found.source), count=found.far))
        lacking = found.only_there if found is not None and found.compare == "level" else []
        if not lacking or len(lacking) > min(MAX_REPAIRED, MAX_REPAIRED_SHARE * len(frame)):
            return frame, other
        rows = other.loc[pd.DatetimeIndex(lacking), ["open", "high", "low", "close", "volume"]]
        attrs = {**frame.attrs, "repaired": (list(lacking), found.source)}
        frame = pd.concat([frame[~frame.index.isin(rows.index)], rows]).sort_index().rename_axis("date")
        frame.attrs = attrs
        require_valid_daily_bars(frame, symbol=sym.ticker, adjust="")
        return frame, other

    def _second_source(self, sym: Symbol, first: str, last: str, *beside: str) -> Optional[pd.DataFrame]:
        """Another source's bars; None when there is none, or when it did not answer now or a moment ago. ``beside``: the source of the
        stored bars, when it is not the usual one."""
        ask, pause = getattr(self.loader, "get_second_source", None), self._second_pause(sym)
        if ask is None or pause.active:
            return None
        try:
            other = ask(sym.ticker, first, last, *beside)
        except Exception as exc:                 # noqa: BLE001 (the comparison is a check, never a condition)
            log_failure(logger, f"[Backtest] the second source of {sym.ticker}", exc)
            if classify(exc) in (ERR_CONNECTION, ERR_TIMEOUT):
                pause.dropped()
            return None
        pause.reset()
        return other

    def _second_pause(self, sym: Symbol) -> Pause:
        return pause_of(f"{type(self.loader).__name__} second source {sym.market}")

    def _compared(self, sym: Symbol, other: Optional[pd.DataFrame], stamp: str, ask: bool = True) -> bool:
        """Compare the whole stored series with ``other`` and keep the result; None: keep that it was tried, and who is silent, or
        that there is nobody to ask. Whether there is something to compare with. ``ask``: False when Sina was silent a moment ago."""
        first, last = self.store.get_date_range(sym.ticker, "")
        ours, second = self._read(sym.ticker, pd.Timestamp(first), pd.Timestamp(last), ""), second_source_of(sym.market)
        stand_in = self._stand_in(sym)
        if stand_in:
            other, own, waiting = self._by_stretch(sym, ours, other, stand_in, ask)
        else:
            own, waiting = self.store.days_from(sym.ticker, "", other.attrs["source"]) if other is not None else [], []
        found = self._compare(sym, ours, other, [*own, *waiting]) if other is not None else None
        if found is not None:
            found = found._replace(asked=(first, last), own=tuple(own), waiting=tuple(waiting))
            self.store.save_check(sym.ticker, "comparison", "ok", {**found.to_dict(), "closes": _closes_sha(ours, found.first, found.last)}, stamp)
        silent = found is None or bool(waiting)
        self.store.save_check(sym.ticker, "comparison_tried", "unknown" if silent and second else "ok",
                              {"source": SINA if second and stand_in and (found is None or waiting == stand_in) else second}, stamp)
        return found is not None

    def _stand_in(self, sym: Symbol) -> List[Tuple[str, str]]:
        """US bars are Sina's and compared with Tencent's. The days on which Tencent's stand in for them, because Sina was silent when they were
        fetched or does not have them, are the ones to compare with Sina's."""
        return self.store.days_from(sym.ticker, "", TENCENT) if sym.market == "US" else []

    def _by_stretch(self, sym: Symbol, ours: pd.DataFrame, other: Optional[pd.DataFrame], stand_in: List[Tuple[str, str]], ask: bool):
        """(the bars to compare with: Sina's on the days of ``stand_in`` and ``other``, Tencent's, on the rest; the days nobody else has; the days
        whose source is silent)."""
        first, last = _day(ours.index[0]), _day(ours.index[-1])
        inside = lambda bars: np.logical_or.reduce([(bars.index >= lo) & (bars.index <= hi) for lo, hi in stand_in])          # noqa: E731
        sina = self._second_source(sym, first, last, PROVIDER_TENCENT) if ask else None
        own, waiting, parts, names = [], [], [], []
        if sina is None:
            waiting += stand_in
        elif inside(sina).any():
            parts.append(sina[inside(sina)]), names.append(sina.attrs["source"])
        else:
            own += stand_in
        if other is not None and not inside(other).all():
            parts.append(other[~inside(other)]), names.append(other.attrs["source"])
        elif other is None and not inside(ours).all():
            waiting += [(_day(run.index[0]), _day(run.index[-1])) for run in _runs(ours, ~inside(ours))]
        if not parts:
            return None, own, waiting
        bars = pd.concat(parts).sort_index() if len(parts) > 1 else parts[0].copy()
        bars.attrs = {"source": "+".join(names), "compare": "level"}
        return bars, own, waiting

    def _compare_late(self, sym: Symbol, now) -> bool:
        """The second source did not answer when the bars were downloaded, or they are others since it did, or more of them than it was asked
        for, or they were stored before anybody was asked (4.2.0), or imported: ask it (again), every COMPARE_AGAIN at most."""
        if not sym.adjustable or second_source_of(sym.market) is None or self.store.read_only or self._second_pause(sym).active \
                or getattr(self.loader, "get_second_source", None) is None:
            return False
        rows = self.store.load_checks(sym.ticker).get(sym.ticker, {})
        row = rows.get("comparison_tried")
        now = _aware(now if now is not None else self._now())
        if row is None:
            due = self.store.get_date_range(sym.ticker, "")[0] is not None
        else:
            due = (row["status"] == "unknown" or "comparison" in rows and not self._compared_for_all(sym, self._comparison(sym, rows))) \
                and not timedelta(0) <= now - _aware(row["checked_at"]) < COMPARE_AGAIN
        if not due:
            return False
        first, last = self.store.get_date_range(sym.ticker, "")
        whole = any(lo <= first and hi >= last for lo, hi in self._stand_in(sym))                # then nobody has to be asked for Tencent's
        return self._compared(sym, None if whole else self._second_source(sym, first, last), now.isoformat(timespec="seconds"))

    def _compared_for_all(self, sym: Symbol, found: Optional[checks.Comparison]) -> bool:
        """The second source was asked for every day that is stored, and the prices are still those it was compared with."""
        first, last = self.store.get_date_range(sym.ticker, "")
        return found is not None and found.asked is not None and found.asked[0] <= first and found.asked[1] >= last and not found.waiting

    def _remember(self, sym: Symbol, frame: pd.DataFrame, other: Optional[pd.DataFrame], lo, hi, fetched_at: str) -> None:
        """Keep what the download showed beside its bars: the first day of trading, repaired days, the comparison of the whole
        stored series with the other source."""
        learned = {name: value for name, value in (("listed", frame.attrs.get("listed")), ("name", instruments.tidy_name(frame.attrs.get("name")))) if value}
        if learned:
            self.store.save_facts(sym.ticker, learned, fetched_at)
        repaired, source = frame.attrs.get("repaired", ([], None))
        repaired = [day for day in repaired if self.store.last_save is None or day not in self.store.last_save.imported]
        earlier = self.store.load_checks(sym.ticker).get(sym.ticker, {}).get("repaired", {}).get("data", {"days": [], "source": None})
        days = sorted({day for day in earlier["days"] if not _day(lo) <= day <= _day(hi)} | set(repaired))
        if days or earlier["days"]:
            self.store.save_check(sym.ticker, "repaired", "ok", {"days": days, "source": source or earlier["source"]}, fetched_at)
        repeated = frame.attrs.get("repeated") or {}
        earlier = self.store.load_checks(sym.ticker).get(sym.ticker, {}).get("repeated", {}).get("data", {})
        if repeated or earlier:
            self.store.save_check(sym.ticker, "repeated", "ok", {"source": repeated.get("source") or earlier.get("source"), **{
                name: sorted({day for day in earlier.get(name, ()) if not _day(lo) <= day <= _day(hi)} | set(repeated.get(name, ())))
                for name in ("taken", "left_out")}}, fetched_at)
        if sym.adjustable and getattr(self.loader, "get_second_source", None) is not None:
            self._compared(sym, other, fetched_at, ask=sym.market != "US" or frame.attrs.get("source") != PROVIDER_TENCENT)

    def _refresh_facts(self, sym: Symbol) -> None:
        refresh = getattr(self.loader, "refresh_facts", None)
        if refresh is not None:
            try:
                refresh(sym.ticker, self._directory)
            except Exception as exc:             # noqa: BLE001 (a missing lot is assumed, and said)
                log_failure(logger, f"[Backtest] the facts of {sym.ticker}", exc)

    @property
    def _directory(self) -> Path:
        return Path(self.store.db_path).parent

    # -- events -----------------------------------------------------------

    def _events(self, sym: Symbol, raw: pd.DataFrame, allow_download: bool, coverage: Coverage,
                asked: Optional[Tuple[str, str]], now=None, again: bool = False) -> "_Events":
        """The corporate actions of the bars, from the store or the loader. ``asked``: the range just downloaded; ``again``: they are
        asked for although the stored ones are young."""
        first, last = _day(raw.index[0]), _day(raw.index[-1])
        get = getattr(self.loader, "get_actions", None)
        stored = self.store.load_actions(sym.ticker)
        if not sym.adjustable or get is None and stored is None:
            return _Events(asked=False)
        now = _aware(now if now is not None else self._now())
        covers = stored is not None and stored["start"] <= first and stored["end"] >= last
        as_today = stored is not None and stored["rules"] == read_by(sym.market, sym.code)
        if covers and (not allow_download or get is None or as_today and not again and not self._outdated(stored, first, last, now)):
            return _Events.of_the_store(stored, sym, raw).within(first, last)
        if not allow_download or get is None:
            raise ActionsUnavailable(msg("本地没有 {ticker} 在 {first}~{last} 的分红和拆合股，且未允许下载。请联网重试；"
                                         "不复权可以直接运行，但会把分红当成亏损。", ticker=sym.ticker, first=first, last=last))
        lo, hi = min(first, asked[0]) if asked else first, max(last, asked[1]) if asked else last
        if stored is not None:                   # one interval per instrument: the days in between are asked for as well
            lo, hi = min(lo, stored["start"]), max(hi, stored["end"])
        lo = min(lo, self.store.get_date_range(sym.ticker, "")[0] or lo)                         # and for bars that were stored while nobody answered
        try:
            found = get(sym.ticker, lo, hi)
        except Exception as exc:                 # noqa: BLE001 (a loader of somebody else may raise anything)
            why = log_failure(logger, f"[Backtest] the events of {sym.ticker}", exc)
            if covers:
                kept = replace(_Events.of_the_store(stored, sym, raw).within(first, last), renewed=False)
                kept.warnings.append(msg("分红和拆合股没有更新成功，用的是 {fetched_at} 取得的。", fetched_at=stored["fetched_at"][:16].replace("T", " ")))
                return kept
            if isinstance(exc, ActionsUnavailable):
                raise
            raise ActionsUnavailable(msg("没有取到 {ticker} 的分红和拆合股：{why}。请稍后再试。", ticker=sym.ticker, why=why)) from exc
        end = max(last, stored["end"]) if stored is not None else last
        whole = stored["whole"] if as_today else None
        fresh = _Events.of_the_loader(found, now).until(end)
        if fresh.silent and whole is not None:
            fresh = fresh.around(_Events.of_the_store(stored, sym, raw), whole)
        self.store.save_actions(sym.ticker, lo, end, fresh.actions, fetched_at=fresh.fetched_at, answered=fresh.answered, silent=fresh.silent,
                                notes=[note.to_dict() for note in fresh.notes], rules=read_by(sym.market, sym.code), whole=whole)
        return fresh.within(first, last)

    @staticmethod
    def _outdated(stored: Mapping[str, Any], first: str, last: str, now: datetime) -> bool:
        """The days for which a source was silent are doubtful, however long ago they are: another source's list can lack a dividend. So is what
        stands on one source alone, counted or not: that source may have been wrong for an hour."""
        whole = stored["whole"]
        doubtful = whole is None or first < whole[0] or last > whole[1]
        unsure = in_doubt([action for action in stored["actions"] if first < action.ex_date <= last],
                          [note for note in stored["notes"] or () if not note.get("day") or first <= note["day"] <= last])
        if not doubtful and not unsure and pd.Timestamp(last) < pd.Timestamp(now.date()) - RECENT:
            return False
        try:
            age = now - _aware(stored["fetched_at"])
        except (TypeError, ValueError):
            return True
        return not timedelta(0) <= age < (EVENTS_KEPT_DOUBTFUL if doubtful or stored["silent"] else EVENTS_KEPT)

    # -- sessions, facts and checks ----------------------------------------

    def _sessions(self, sym: Symbol, first: pd.Timestamp, last: pd.Timestamp, allow_download: bool, now=None) -> Optional[pd.DatetimeIndex]:
        """The exchange's days in [first, last]; before the holiday table begins, those of the market's index."""
        begins, index_days = table_begins(sym.market), None
        if begins is None:
            return None
        if first < begins:
            index = resolve(SESSION_INDEX[sym.market])
            pause = pause_of(f"sessions {sym.market}")
            now = now if now is not None else self._now()
            kept = self._downloaded, self.refused, self.corrected            # they speak of the instrument, not of the index
            self._downloaded = None
            try:
                bars, info = self._load_range(index, first, min(last, begins - pd.Timedelta(days=1)), "",
                                              allow_download and not pause.active, now)
                index_days = session_days(bars)
                if info["offline"] and allow_download:
                    pause.dropped()              # nobody answered: the next runs do not wait for it again
            except BarsUnavailableError:
                if allow_download:
                    pause.dropped()
            finally:
                self._downloaded, self.refused, self.corrected = kept
        return expected_sessions(sym.market, first, last, index_days)

    def _assembled(self, sym: Symbol, raw: pd.DataFrame, found: "_Events", expected: Optional[pd.DatetimeIndex],
                   coverage: Coverage, unasked: Optional[pd.DatetimeIndex] = None) -> MarketData:
        """The MarketData of these bars, with their checks. ``unasked``: sessions that no download has covered yet."""
        first, last = _day(raw.index[0]), _day(raw.index[-1])
        found = found.within(first, last)
        if not self.checked:
            market = MarketData.build(sym.ticker, raw, found.actions, sessions=expected, coverage=coverage)
            coverage.sha256 = market_sha256(market.raw, market.actions, market.sessions, tick=_tick_of(sym), mode="real")
            return market
        rows = self.store.load_checks(sym.ticker).get(sym.ticker, {})
        comparison = self._comparison(sym, rows)
        repaired = rows.get("repaired", {}).get("data", {"days": [], "source": None})
        repeated = {name: [day for day in rows.get("repeated", {}).get("data", {}).get(name, ()) if first <= day <= last] for name in ("taken", "left_out")}
        facts = instruments.facts(sym.ticker, known=self.store.load_facts(sym.ticker), directory=self._directory)
        idle = raw.index[(raw["volume"] == 0) & (raw["high"] == raw["low"])] if (raw["volume"] > 0).any() else raw.index[:0]
        market = MarketData.build(sym.ticker, raw, found.actions, sessions=expected, facts=facts, tick=_ticks(sym, facts),
                                  listed=facts.listed if facts.listed and facts.listed >= first else None, coverage=coverage)
        if checks.is_wide_fund(sym, facts, market.raw, market.reference, market.actions):
            facts = market.facts = replace(facts, limit_class="fund20")
        until = pd.Timestamp(coverage.last_session) if coverage.last_session and not coverage.ends_early else None
        tried = rows.get("comparison_tried", {"status": "ok"})
        why = msg("{source}没有给出价格，还没有核对。", source=SOURCE_LABELS.get(tried["data"].get("source"), "")) \
            if tried["status"] == "unknown" and second_source_of(sym.market) else \
            msg("行情后来更新过，新的还没有和第二来源核对。") if "comparison" in rows and comparison is None else None
        unasked = unasked if unasked is not None else pd.DatetimeIndex([])
        reference = market.reference
        if len(unasked):                         # what a price did over days nobody asked for is no jump of one day
            after = market.raw.index[np.unique(market.raw.index.searchsorted(unasked))]
            reference = reference.copy()
            reference[after] = np.nan
        own = self.imported_check(sym) if IMPORT in coverage.source.split("+") else None
        # What is said about a money market fund has the income of the days that were asked for, not of the days read before them.
        notes = _each_once(for_days(found.notes, max(first, coverage.requested_start or first), last))
        since = self._base_day(raw, expected, coverage.requested_start)
        done = [] if sym.kind == INDEX else [
            checks.moves(sym, facts, market.raw, reference, market.actions, comparison, blind=any(note.kind in ("blind", "table") for note in notes),
                         real=_still_real(rows, market)),
            checks.events(market.actions, notes, found.answered, found.silent, asked=found.asked, since=since),
            checks.second_source(comparison, [_day(day) for day in market.raw.index if since is None or _day(day) >= since], why=why,
                                 expected=checks.explained(market)),
            checks.half_days([day for day in repaired["days"] if first <= day <= last], [_day(day) for day in idle], repaired["source"],
                             repeated={**repeated, "source": rows.get("repeated", {}).get("data", {}).get("source")}),
            checks.scale(market.raw, doubted=own is not None and own.detail["volume"] is not None), *([own] if own is not None else [])]
        if found.asked is None and done:         # a run without dividends stops at each of these days, so he must be able to say of each that it is real
            done[0] = _all_to_confirm(done[0], _gaps_of(raw, sym), _still_real(rows, market), market)
        if own is not None and own.detail["keep"]:       # he knows that others have other prices, and wants his: it is said, and no reason to refuse
            done = [replace(check, status="warn") if check.status == "bad" and check.id in ("moves", "second_source") else check for check in done]
        days, wanted = None, expected.difference(unasked) if expected is not None else None
        for from_day in (None, coverage.requested_start if since else None):         # a day that is lost is wrong in the warm-up too; a halt that was over is not
            if days is None or days.status != "bad":
                days = checks.sessions(market.raw, wanted, comparison, until, left_out=repeated["left_out"], since=from_day)
        market.checks = [_not_downloaded(days, unasked), *done, checks.fresh(last, coverage.last_session, early=coverage.ends_early)]
        coverage.actions = found.summary()
        coverage.warnings = coverage.warnings + found.warnings
        coverage.sha256 = market_sha256(market.raw, market.actions, market.sessions, tick=_tick_of(sym), mode="real")
        return market

    @staticmethod
    def _base_day(raw: pd.DataFrame, expected: Optional[pd.DatetimeIndex], start: Optional[str]) -> Optional[str]:
        """The day a run from ``start`` is counted from, the last session before it; None when the bars begin later. The bars before are its
        warm-up: how much of them was compared says nothing about the run."""
        for days in (expected, raw.index):       # the exchange's days of long ago can be unknown
            before = days[days < start] if days is not None else ()
            if len(before):
                return _day(before[-1])
        return None

    def _review(self, sym: Symbol, now=None) -> None:
        """Check the whole stored series after a download and keep the result for the list of the data page."""
        if self.store.read_only:
            return
        try:
            market = self.stored_market(sym, now)
            stamp = _aware(now if now is not None else self._now()).isoformat(timespec="seconds")
            made = market.checks if market is not None else ()
            for check in made:
                self.store.save_check(sym.ticker, check.id, check.status, {**check.to_dict(), "dates": list(check.dates)}, stamp)
            if all(check.id != imports.ID for check in made):
                self.store.drop_checks(sym.ticker, (imports.ID,))
            if market is not None and market.facts.limit_class == "fund20":
                self.store.save_facts(sym.ticker, {"limit_class": "fund20"}, stamp)
        except Exception as exc:                 # noqa: BLE001 (the run has its own checks; this is for a page)
            log_failure(logger, f"[Backtest] the review of {sym.ticker}", exc)

    def _checked_since(self, session: pd.Timestamp, key: str, adjust: str, market: str, now) -> Optional[datetime]:
        """When the latest download recorded for `key` that holds `session` was made, on the
        exchange's clock, if that was after the session settled and less than RECHECK_INTERVAL
        before `now` (a recent check: the series is not downloaded again), else None."""
        settled = _session_clock().close_settled(market, session.date())
        if settled is None:
            return None
        moment, latest = _exchange_clock(now, market), None
        for fetched in self.store.download_times(key, adjust, _day(session)):
            try:
                when = _exchange_clock(fetched, market)
            except (TypeError, ValueError):
                continue
            if settled <= when <= moment and moment - when < RECHECK_INTERVAL and (latest is None or when > latest):
                latest = when
        return latest

    def _ends_early(self, frame: pd.DataFrame, session: pd.Timestamp, key: str, adjust: str, market: str) -> bool:
        """The bars stop before `session` and no download recorded for `key` that holds the
        session was made PROVIDER_LAG after its close settled (module notes: the data end)."""
        if len(frame) and frame.index[-1] >= session:
            return False
        settled = _session_clock().close_settled(market, session.date())
        if settled is None:
            return False
        for fetched in self.store.download_times(key, adjust, _day(session)):
            try:
                if _aware(fetched) >= settled + PROVIDER_LAG:
                    return False
            except (TypeError, ValueError):
                continue
        return True

    def _load_range(self, sym: Symbol, lo: pd.Timestamp, hi: pd.Timestamp, adjust: str,
                    allow_download: bool, now: pd.Timestamp, window_start: Optional[pd.Timestamp] = None,
                    *, need_before: int = 0, refresh: bool = False, again: bool = False):
        """Bars for [lo, hi] up to the last final trading day; info["dropped"] lists
        later rows left out (provisional, never cached or returned). window_start:
        where the requested window begins when [lo, window_start) is warm-up, of which
        `need_before` bars are wanted. refresh: download, whatever the cache holds
        (_RefreshFailed when the download fails); again: and let it take the place of every
        downloaded bar of the range, whatever they said."""
        final_day = DataStore.last_complete_day(now, sym.market)
        stale: List[str] = []
        frame, info = self._load_range_raw(sym, lo, hi, adjust, allow_download, now, final_day, window_start, stale,
                                           need_before=need_before, refresh=refresh, again=again)
        late = frame.index > final_day
        info["dropped"] = info.get("dropped", []) + [_day(day) for day in frame.index[late]]
        info["stale"] = info.get("stale", []) + stale
        return frame[~late], info

    def _load_range_raw(self, sym: Symbol, lo: pd.Timestamp, hi: pd.Timestamp, adjust: str,
                        allow_download: bool, now: pd.Timestamp, final_day: pd.Timestamp,
                        window_start: Optional[pd.Timestamp] = None, stale: Optional[List[str]] = None,
                        *, need_before: int = 0, refresh: bool = False, again: bool = False):
        """`stale` collects the dates of bars left out because they were fetched or
        stored before the day's bar was final (DataStore.provisional_dates)."""
        store = self.store
        stale = stale if stale is not None else []
        keys = store.stored_symbols(sym.store_keys)
        why_not = msg("未允许下载")
        if allow_download and not adjust and sym.ticker in keys and self.keeps_his(sym):
            allow_download, why_not = False, ONLY_HIS
        for key in keys if not refresh else []:
            if store.is_data_available(key, _day(lo), _day(hi), adjust, now=now):
                return self._read(key, lo, hi, adjust, stale), {
                    "store_key": key, "cached": True, "complete": True, "offline": False,
                    "fetched_at": self._fetched_at(key, adjust, lo, hi, now=now),
                    "source": self._source(key, adjust, lo, hi), "warnings": [],
                }

        # Only the window is recorded (step 2 of the module notes): that key's interval.
        held = self._window_interval(keys, window_start, lo, hi, adjust, now) \
            if window_start is not None and window_start > lo and not refresh else None
        # Its warm-up bars fall short of what is wanted (it was fetched for a shorter one):
        # download the whole range, as without a cache.
        short = held is not None and allow_download and not held["seam"] and need_before > 0 \
            and len(self._read(held["key"], held["since"], window_start - pd.Timedelta(days=1), adjust)) < need_before
        if held is not None and not short and (not held["seam"] or not allow_download):
            return self._read_window(held, hi, adjust, now, None if allow_download else why_not, stale)

        warnings: List[str] = []
        reason, nothing = why_not, None
        if allow_download:
            self.refused = None
            asked_lo, asked_hi = lo, hi
            try:
                lo, hi = self._reach(sym, lo, hi, store.imported_days(sym.ticker) if sym.adjustable and sym.ticker in keys else [])
                frame = self.loader.get_daily(sym.ticker, _day(lo), _day(hi), "")
                require_valid_daily_bars(frame, symbol=sym.ticker, adjust="")
                frame, other = self._vetted(sym, frame, lo, hi, now, again)
            except Exception as exc:  # network, provider or validation failure
                lo, hi = asked_lo, asked_hi
                why = _why_failed(sym.ticker, exc)
                if isinstance(exc, DataQualityError):
                    self.refused = why
                    reason = msg("下载的行情没有采用（{why}）", why=why)
                else:
                    reason, nothing = msg("下载失败（{why}）", why=why), why if isinstance(exc, NoBars) else None
            else:
                # Judged at the time the frame was fetched: a loader may hand back a
                # frame it fetched earlier (attrs["fetched_at"]). A bar dated after the
                # last session settled then (today before the close) is provisional: it
                # is never written as final. One dated on a day that is final by now
                # is missing from this download (stale).
                fetched = _fetched_time(frame, now)
                fetched_at = fetched.isoformat(timespec="seconds")
                # Whoever answered. US bars have a name of store.OURS: earlier versions wrote others for prices divided by later splits.
                source = frame.attrs.get("source") or (UNNAMED if sym.market == "US" and sym.adjustable else sym.provider)
                fetched_final = min(final_day, DataStore.last_complete_day(fetched, sym.market))
                late = frame.index > fetched_final
                dropped = [_day(day) for day in frame.index[late & (frame.index > final_day)]]
                stale += [_day(day) for day in frame.index[late & (frame.index <= final_day)]]
                frame = frame[~late]
                store.save_daily(sym.ticker, frame, "", fetched_at=fetched, over_import=False,
                                 instead_of=(_day(frame.index[0]), _day(frame.index[-1])) if again else None)
                self.corrected += len(store.last_save.corrected)
                # Rows of the range written while provisional that the download did not
                # replace: the provider has no bar for that day (any more).
                store.discard_provisional(sym.ticker, "", lo, min(hi, fetched_final))
                # Its first years can be another source's, which cannot confirm them.
                store.record_download(sym.ticker, "", _day(lo), _day(hi), fetched_at=fetched_at, source=source, earlier=frame.attrs.get("earlier"))
                if frame.attrs.get("earlier") or store.last_save.imported:
                    source = self._source(sym.ticker, "", asked_lo, asked_hi)
                self._downloaded = (_day(lo), _day(hi))
                self._remember(sym, frame, other, lo, hi, fetched_at)
                return self._read(sym.ticker, asked_lo, asked_hi, "", stale), {
                    "store_key": sym.ticker, "cached": False, "complete": True, "offline": False,
                    "fetched_at": fetched_at, "source": source, "warnings": warnings, "dropped": dropped,
                }

        if refresh:
            raise _RefreshFailed(reason)
        if held is not None:
            # The download that was to replace the unverified warm-up, or to fetch the
            # warm-up the interval lacks, failed: the window's own interval is complete,
            # the warm-up stops at its start.
            return self._read_window(held, hi, adjust, now, reason, stale, wanted_more=short, failed=allow_download)

        # Offline: the canonical key if it has rows, otherwise the alias with the most.
        best, best_frame, best_stale = None, None, []
        for key in keys:
            left_out: List[str] = []
            frame = self._read(key, lo, hi, adjust, left_out)
            if len(frame) and (best_frame is None or len(frame) > len(best_frame)):
                best, best_frame, best_stale = key, frame, left_out
            if best == sym.ticker:
                break
        stale += best_stale
        if best is None and nothing is not None:
            raise BarsUnavailableError(msg("{why}。看看代码有没有写错，或者换一段日期。", why=nothing))
        if best is None and str(ERR_PARSE) in str(reason) and self.store.get_date_range(sym.ticker)[0] is None:          # how some sources say that there is none
            raise BarsUnavailableError(msg("没有取到 {ticker} 的行情，{reason}。看看代码有没有写错；没写错就过一会儿再试，或者导入 CSV。", ticker=sym.ticker, reason=reason))
        if best is None:
            raise BarsUnavailableError(
                msg("{ticker} 从 {first} 到 {last} 的行情还没有存下，{reason}。请联网重试，或者导入包含这段时间的 CSV。", ticker=sym.ticker,
                    first=_day(lo), last=_day(hi), reason=reason)
            )
        warnings.append(
            f"离线: 只用本地缓存 {_day(best_frame.index[0])}~{_day(best_frame.index[-1])} "
            f"({len(best_frame)} 根), 请求 {_day(lo)}~{_day(hi)} 未完整覆盖; {reason}"
        )
        return best_frame, {
            "store_key": best, "cached": True, "complete": False, "offline": True,
            "fetched_at": self._fetched_at(best, adjust, lo, hi),
            "source": self._source(best, adjust, lo, hi), "warnings": warnings,
        }

    def _window_interval(self, keys: List[str], window_start: pd.Timestamp, lo: pd.Timestamp,
                         hi: pd.Timestamp, adjust: str, now) -> Optional[dict]:
        """The first key whose recorded coverage holds the window [window_start, hi]:
        {"key", "since": the start of that interval (the latest one, if several hold
        the window), "seam": dates of the key's bars in [lo, since) - from another
        download, never compared with that interval}. None if no key holds the window."""
        for key in keys:
            if not self.store.is_data_available(key, _day(window_start), _day(hi), adjust, now=now):
                continue
            top = _day(min(hi, DataStore.last_complete_day(now, market_of(key))))
            since = max(pd.Timestamp(start) for start, end, _ in self.store.get_coverage(key, adjust)
                        if start <= _day(window_start) and end >= top)
            earlier = self._read(key, lo, since - pd.Timedelta(days=1), adjust) if since > lo else None
            return {"key": key, "since": max(since, lo),
                    "seam": [_day(day) for day in earlier.index] if earlier is not None else []}
        return None

    def _read_window(self, held: dict, hi: pd.Timestamp, adjust: str, now, reason: Optional[str],
                     stale: Optional[List[str]] = None, wanted_more: bool = False, failed: bool = False):
        """Bars of the interval that holds the window, from its start (step 2 of the
        module notes); `reason` says why earlier bars were not replaced by a download
        (wanted_more: a download for the warm-up the interval lacks; failed: it was tried)."""
        key, since, seam = held["key"], held["since"], held["seam"]
        if seam:
            note = (f"预热期没有用缓存里 {seam[0]}~{seam[-1]} 的 {len(seam)} 根 K 线: 它们来自另一次下载, "
                    f"没有和请求区间所在的覆盖区间 (从 {_day(since)} 开始) 核对过 (复权锚点可能不同, 中间也可能缺 "
                    f"K 线), 拼在前面可能出现假跳空; {reason}, 预热期只用 {_day(since)} 起的数据")
        elif wanted_more:
            note = (f"请求区间已在本地缓存中 (覆盖区间从 {_day(since)} 开始), 但这一段里的预热 K 线不够; "
                    f"更早的 K 线{reason}, 预热期只用这一段里更早的数据")
        else:
            note = f"请求区间已在本地缓存中 (覆盖区间从 {_day(since)} 开始); 预热期只用这一段里更早的数据, 未为预热下载"
        return self._read(key, since, hi, adjust, stale), {
            "store_key": key, "cached": True, "complete": False, "offline": False,
            "fetched_at": self._fetched_at(key, adjust, since, hi, now=now),
            "source": self._source(key, adjust, since, hi), "warnings": [note],
            "warmup_seam": _day(since) if seam else None, "window_only": True, "failed": failed,
        }

    def _read(self, key: str, lo: pd.Timestamp, hi: pd.Timestamp, adjust: str,
              stale: Optional[List[str]] = None) -> pd.DataFrame:
        """Stored bars of `key` in [lo, hi], without rows written while provisional
        (their dates are added to `stale`)."""
        frame = self.store.load_daily(key, _day(lo), _day(hi), adjust)
        if frame.empty:
            empty = pd.DataFrame(columns=list(BAR_COLUMNS), dtype=float)
            empty.index = pd.DatetimeIndex([], name="date")
            return empty
        provisional = self.store.provisional_dates(key, adjust, lo, hi)
        if provisional:
            if stale is not None:
                stale.extend(provisional)
            frame = frame[~frame.index.isin(pd.DatetimeIndex(pd.to_datetime(provisional)))]
        return frame

    def _fetched_at(self, key: str, adjust: str, lo, hi, now=None) -> Optional[str]:
        """Latest fetch time of the recorded intervals that contain [lo, hi] (with now),
        or that overlap it (offline fallback, now=None)."""
        lo = _day(lo)
        hi = (_day(min(pd.Timestamp(hi), DataStore.last_complete_day(now, market_of(key))))
              if now is not None else _day(hi))
        stamps = [fetched for start, end, fetched in self.store.get_coverage(key, adjust)
                  if (start <= lo and end >= hi if now is not None else start <= hi and end >= lo)]
        return max(stamps) if stamps else None

    def _source(self, key: str, adjust: str, lo, hi) -> str:
        sources = self.store.get_sources(key, adjust, lo, hi)
        return "+".join(sources) if sources else "unknown"


@dataclass
class _Events:
    """The corporate actions of a range and how they were found."""
    actions: List[CorporateAction] = field(default_factory=list)
    answered: Sequence[str] = ()
    silent: Sequence[str] = ()
    notes: List[Note] = field(default_factory=list)
    fetched_at: Optional[str] = None
    asked: Optional[bool] = True         # False: the loader has no events by definition; None: nobody was asked yet
    span: Optional[Tuple[str, str]] = None        # the days that were asked for, when they are not all of the bars
    fetched: bool = False                # by this call
    renewed: bool = True                 # False: they were asked for and nobody answered, so they are the stored ones
    warnings: List[str] = field(default_factory=list)

    @classmethod
    def of_the_store(cls, stored: Mapping[str, Any], sym: Symbol, raw: pd.DataFrame) -> "_Events":
        """Those that were read by other rules than today's come with a note: what they say may be wrong. The days that the tables of the application
        know are put right by them, or refused: that takes no source."""
        actions, notes = list(stored["actions"]), [Note.from_dict(note) for note in stored["notes"]]
        if stored["rules"] != read_by(sym.market, sym.code):
            known = with_the_tables(sym.market, sym.code, raw, actions, notes)
            actions, notes = list(known), [Note("unchecked", READ_BEFORE), *known.notes]
        return cls(actions, stored["answered"], stored["silent"], notes, stored["fetched_at"])

    @classmethod
    def of_the_loader(cls, found: Iterable[CorporateAction], now: datetime) -> "_Events":
        """What ``get_actions`` returned: ``Actions``, or a plain list, whose events then name their sources themselves."""
        report = found if isinstance(found, Actions) else Actions(found)
        answered = report.answered or tuple(dict.fromkeys(name for action in report for name in action.sources))
        return cls(sorted(report, key=lambda action: action.ex_date), answered, report.silent, list(report.notes),
                   now.isoformat(timespec="seconds"), fetched=True)

    def asked_for(self, stored: Mapping[str, Any], first: str, last: str) -> "_Events":
        """With what is to be said when the bars [first, last] reach over the days that were asked for."""
        if stored["start"] <= first and stored["end"] >= last:
            return self
        text = msg("只问过 {first} 到 {last} 的分红和拆股，别的日子的收益不含分红。更新这只股票就会问。", first=stored["start"], last=stored["end"])
        return replace(self, span=(stored["start"], stored["end"]), notes=[Note("unchecked", text), *self.notes])

    def until(self, last: str) -> "_Events":
        return replace(self, actions=[action for action in self.actions if action.ex_date <= last],
                       notes=[note for note in self.notes if note.day is None or note.day <= last])

    def within(self, first: str, last: str) -> "_Events":
        """An event on the first bar or before it moves no price of the range."""
        return replace(self, actions=[action for action in self.actions if first < action.ex_date <= last],
                       notes=[note for note in self.notes if note.day is None or first < note.day <= last])

    def around(self, old: "_Events", whole: Tuple[str, str]) -> "_Events":
        """An answer without all of its sources does not replace a whole one: for the days of that one (``whole``) it stays, and this one says
        what was before and after. An event on the first bar of the old answer had no close before it there, so it is taken from this one."""
        first, last = whole
        kept = old.within(first, last)
        others = [note for note in self.notes if note.day is not None and not first < note.day <= last]
        return replace(self, actions=sorted([*kept.actions, *(action for action in self.actions if not first < action.ex_date <= last)],
                                            key=lambda action: action.ex_date),
                       notes=_each_once([*(note for note in self.notes if note.day is None), *kept.notes, *others]))

    @property
    def sources(self) -> List[str]:
        return [SOURCE_LABELS.get(name, name) for name in self.answered]

    def summary(self) -> Dict[str, Any]:
        """Coverage.actions."""
        if not self.asked:                       # "asked": False: they may be there, and nobody knows
            return {"count": 0, "sources": [], "checked": None, **({"asked": False} if self.asked is None else {})}
        out = {"count": len(self.actions), "sources": self.sources, "checked": all(action.checked for action in self.actions)}
        return out if self.span is None else {**out, "asked_for": list(self.span)}


def _still_real(rows: Mapping[str, Mapping[str, Any]], market: MarketData) -> List[str]:
    """The days the owner called real, as long as they moved by what he saw then."""
    said = rows.get(_REAL, {}).get("data", {}).get("days", [])
    if not said:
        return []
    change = {day.strftime("%Y-%m-%d"): float(value) for day, value in (market.raw["close"] / market.reference - 1).items()}
    return [row["day"] for row in said if row["day"] in change and abs(change[row["day"]] - row["change"]) < 0.0005]


def _gaps_of(raw: pd.DataFrame, sym: Symbol) -> List[str]:
    """The days on which traded prices jump and stay there: a split nobody listed, or news."""
    return [event.date for event in scan_corporate_action_gaps(raw, symbol=sym)]


def _all_to_confirm(check: DataCheck, gaps: Iterable[str], real: Iterable[str], market: MarketData) -> DataCheck:
    """The check of the moves of a stock whose dividends and splits nobody knows: every day it names and every one of ``gaps`` can be called real."""
    named, real = {row["date"]: row for row in check.detail.get("days", ())}, set(real)
    change = (market.raw["close"] / market.reference - 1).round(6)
    more = {day: {"date": day, "change": float(change[pd.Timestamp(day)])} for day in gaps if day not in named}
    days = [{**row, "confirmed": day in real, "can_confirm": day not in real} for day, row in sorted({**named, **more}.items())]
    left = sorted(set(more) - real)
    if left and check.status == "ok":
        text = msg("{days}，价格大幅跳空，而这只股票的分红和拆合股还没有问到，分不清是真实的涨跌还是除权。", days=checks.list_days(left))
        check = replace(check, status="warn", text=text, count=len(left), dates=tuple(left[:checks.DATES_SHOWN]))
    return replace(check, detail={**check.detail, "days": days})


def _each_once(notes: Iterable[Note]) -> List[Note]:
    """What two answers say in the same words is said once."""
    return list({(note.kind, note.day, str(note.text)): note for note in notes}.values())


def _runs(bars: pd.DataFrame, wanted: np.ndarray) -> List[pd.DataFrame]:
    """The rows that are ``wanted``, cut where others lie between them."""
    at = np.flatnonzero(wanted)
    return [bars.iloc[part] for part in np.split(at, np.flatnonzero(np.diff(at) != 1) + 1)] if len(at) else []


def _tick_of(sym: Symbol) -> float:
    """The tick a hash rounds with; an invented ticker (the demo's) has cents."""
    from backtesting.broker.market_rules import price_tick
    try:
        return float(price_tick(sym.ticker))
    except SymbolError:
        return 0.01


def _ticks(sym: Symbol, facts) -> Any:
    """What MarketData.build rounds reference prices with: the dated rule by day and price."""
    from backtesting.broker.market_rules import tick_size
    return lambda day, price: tick_size(sym.ticker, day, price, facts)


def _refuse_another_scale(sym: Symbol, frame: pd.DataFrame, stored: pd.DataFrame) -> None:
    """DataQualityError when the new closes are the stored ones times one constant factor. On the day of a split a source's prices
    can be divided already while its list of splits is not longer yet; stored rows would be replaced by wrong ones."""
    ratio = (frame["close"] / stored["close"]).dropna()
    if len(ratio) < 5:
        return
    middle = float(ratio.median())
    if abs(middle - 1) > 0.02 and ((ratio / middle - 1).abs() < 0.005).mean() > 0.9:
        raise DataQualityError(msg("{ticker} 新下载的价格是已存价格的 {ratio} 倍，多半是刚拆合股、来源还没有更新完，没有保存。请过几小时再试。",
                                   ticker=sym.ticker, ratio=f"{middle:.4g}"))


_ADJUST_NAMES = {"qfq": msg("前复权"), "hfq": msg("后复权"), "": msg("不复权")}

class Unchecked(BarRepository):
    """Reads stored bars and works out their fingerprint, and nothing else."""
    checked = False


#: Of instrument_facts: the first bar there is, known once everything has been asked for. "begins" of a store from before was not that: it was written
#: after the first step of _further_back.
FIRST_BAR = "first_bar"
#: Rows of data_checks: what the owner chose, and his bars held against a download.
CHOICE, _HIS_COMPARED = "import_choice", "import_compared"
#: The days of which he said that the price really moved like that: {days: [{day, change, said_at}]}.
_REAL = "real_moves"
READ_BEFORE = msg("存着的分红和拆合股是按以前的规则整理的，可能不对。联网更新这只股票，就会重新整理。")

ONLY_HIS = msg("你选了只用自己导入的价格，没有下载别的。要改，就在“看数据”里打开这只股票，换成下载的。")

UNADJUSTED_NOTE = (
    "不复权价格: 分红、送转、拆合股和配股都没有计入, 除权日的价格下跳会被当成亏损, 分红现金也不会到账, "
    "收益被低估或扭曲; 疑似除权日扫描只能发现大幅跳空, 发现不了现金分红, 没有发现不代表数据可靠. "
    "要得到可靠的收益请用前复权 (qfq)"
)
IMPORTED_NOTE = msg("导入的复权价，无法核对")
UNADJUSTED_INDEX_NOTE = "价格指数不含成分股分红: 按它计算的收益低于跟踪该指数的全收益投资"


def _day(value) -> str:
    return pd.Timestamp(value).strftime("%Y-%m-%d")


def _stamp(now) -> str:
    return _aware(now).isoformat(timespec="seconds")


def _closes_sha(bars: pd.DataFrame, first: str, last: str) -> str:
    """The fingerprint of the closes of the traded days in [first, last]."""
    traded = bars[(bars["volume"] > 0) & (bars.index >= pd.Timestamp(first)) & (bars.index <= pd.Timestamp(last))]
    lines = [f"{day},{close:.7g}" for day, close in zip(traded.index.strftime("%Y-%m-%d"), traded["close"].tolist())]
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()


def checks_needed(days: int) -> int:
    """On how many of ``days`` a second source must have a price, to speak for all of them."""
    return max(3, days // 2)


def _not_downloaded(check: DataCheck, unasked: pd.DatetimeIndex) -> DataCheck:
    """The check of the sessions with the ones nobody has asked for: they can be fetched, and say nothing against the others."""
    if not len(unasked):
        return check
    text = msg("有 {count} 个交易日还没有下载过（{first} 到 {last} 之间）。更新这只股票就会补上。", count=len(unasked), first=_day(unasked[0]), last=_day(unasked[-1]))
    if check.status != "ok":
        text = msg("{text}另外{more}", text=check.text, more=text)
    return replace(check, status="warn" if check.status in ("ok", "unknown") else check.status, text=text, count=check.count if check.status != "ok" else len(unasked),
                   dates=check.dates if check.status != "ok" else tuple(_day(day) for day in unasked[:checks.DATES_SHOWN]),
                   detail={**check.detail, "not_downloaded": len(unasked)})


def _fetched_time(frame: pd.DataFrame, now):
    """When `frame` was fetched: its attrs["fetched_at"] when the loader states an
    earlier time than `now` (a frame it kept), otherwise `now`."""
    stated = getattr(frame, "attrs", {}).get("fetched_at")
    if not stated:
        return now
    try:
        when = datetime.fromisoformat(str(stated))
        mine = now.to_pydatetime() if isinstance(now, pd.Timestamp) else now
        earlier = (when if when.tzinfo else when.astimezone()) < (mine if mine.tzinfo else mine.astimezone())
    except (AttributeError, TypeError, ValueError):
        return now
    return when if earlier else now


def _list_days(days, limit: int = 5) -> str:
    shown = "、".join(days[:limit])
    return shown + (f" 等 {len(days)} 天" if len(days) > limit else "")
