"""Checks of the data of one instrument, for the data page and the panel of a run.

Each function gets what it needs and returns one ``DataCheck``; nothing here fetches or stores. ``bad`` means that a run on the data
would be wrong; ``warn`` that the user should look; ``unknown`` that nobody could check it.

    sessions         days the exchange was open and the instrument has no bar
    moves            jumps no session can make, and that no dividend or split explains
    events           what the sources said about dividends, splits and rights
    second_source    another source's prices of the same days
    half_days        rows without a trade
    scale            amount / volume against the price: a wrong unit
    fresh            how far the data reaches
"""
from __future__ import annotations

import math
from typing import Any, Dict, Iterable, List, Mapping, NamedTuple, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from backtesting.contracts import CorporateAction, DataCheck, InstrumentFacts, MarketData
from backtesting.data.actions import COMPANY, SOURCE_LABELS, Note, money_of
from backtesting.data.symbols import ETF, INDEX, Symbol
from core.texts import msg, without

TITLES = {
    "sessions": msg("交易日是否齐全"), "moves": msg("涨跌是否合理"), "events": msg("分红和拆合股"), "second_source": msg("和第二来源核对"),
    "half_days": msg("没有成交的日子"), "scale": msg("成交量的单位"), "fresh": msg("数据的截止日"), "demo": msg("演示数据"),
}
#: Without an answer to these nobody can say that the data is in order.
ESSENTIAL = ("sessions", "moves", "events", "second_source")
DATES_SHOWN = 200                        # a check names at most so many days; ``count`` has them all
DIFFERENCES_KEPT = 1000

HALF_CENT, HALF_MILL = 0.0051, 0.00051   # half a tick and a little: sources round differently
STEP_AGREES = 0.004                      # Hong Kong: the day's change at two sources
FAR_APART = 0.01                         # a difference that is more than rounding
MOSTLY = 0.05                            # so many days far apart: not the same instrument, or not the same prices
ENOUGH = 0.75                            # of the days compared with the second source: then the rest needs only to be said
HK_US_JUMP = 0.40
SPLIT_LIKE = 0.08                        # a jump so near a simple ratio (1:2, 1:3, 5:2 ...) can be a split nobody lists
PLAIN_SPLIT = 3                          # from 3:1 on it is enough that the open or the close is near the ratio, or that the ratio lies between them
BESIDE_IT = 0.25                        # ... with neither further from it than this
REAL_NEWS = 5.0                          # times the usual money, on a day the price fell: a split alone brings no such trading, news does
REAL_RISE = 10.0                         # ... times the usual shares, on a day it rose: at a higher price the same shares are more money already
LONG_HALT = 30                           # days: what a price did over such a halt is no jump of one day
SPIN_OFF_GAP = 0.10
#: Days on which the fund on the S&P 500 (SPY) opened 3 % or more below its close before, 2007 to 2026: a stock that fell with the whole
#: market says nothing about a spin-off.
MARKET_FELL = pd.DatetimeIndex([
    "2008-01-22", "2008-09-15", "2008-10-10", "2008-10-24", "2009-02-17", "2015-08-24", "2016-06-24", "2020-02-24", "2020-03-06",
    "2020-03-09", "2020-03-12", "2020-03-16", "2020-03-18", "2020-03-27", "2020-04-01", "2024-08-05", "2025-04-03", "2025-04-07"])


def _start_after(text: str, days: Iterable[Any]) -> str:
    """``text`` with the way out: a run that starts after the last of the days does not meet them."""
    last = max(day if isinstance(day, str) else pd.Timestamp(day).strftime("%Y-%m-%d") for day in days)
    return msg("{text}从 {day} 之后开始回测，就不会碰到这样的日子；方法要先看前面几十天的价格时，再往后挪同样多的天数。", text=text, day=last)


def finding(text: str) -> str:
    """What a check found, without the way out of ``_start_after``: for pages that lay a rule over trades of the past and have no start to choose."""
    return without(text, _start_after("", [""]).key)


def _check(name: str, status: str, text: str, dates: Iterable = (), count: Optional[int] = None, **detail: Any) -> DataCheck:
    days = [day if isinstance(day, str) else pd.Timestamp(day).strftime("%Y-%m-%d") for day in dates]
    return DataCheck(name, status, TITLES[name], text, count=len(days) if count is None else count, dates=tuple(days[:DATES_SHOWN]),
                     detail=detail)


def list_days(days: Sequence[Any], limit: int = 3) -> str:
    """2024-05-06、2024-05-07 等 5 天"""
    texts = [day if isinstance(day, str) else pd.Timestamp(day).strftime("%Y-%m-%d") for day in days]
    shown = msg("、").join(texts[:limit])
    return msg("{days} 等 {count} 天", days=shown, count=len(texts)) if len(texts) > limit else shown


# ------------------------------------------------------------------ #
#  Another source's bars
# ------------------------------------------------------------------ #

class Comparison(NamedTuple):
    """A whole stored series against another source's bars, kept with the series."""
    source: str
    compare: str                                                  # level or steps
    first: str                                                    # the days compared
    last: str
    same: int
    compared: int
    differences: List[Tuple[str, float, float]]                   # day, ours, theirs (closes; steps: the change in %)
    far: int                                                      # of them more than rounding
    only_there: List[str]                                         # days with a trade there and no bar here
    only_here: List[str]
    asked: Optional[Tuple[str, str]] = None                       # the days the source was asked for; None: not kept, or no source but another file
    own: Sequence[Tuple[str, str]] = ()                           # intervals in which our bars are that source's own, and nobody else has them
    waiting: Sequence[Tuple[str, str]] = ()                       # intervals whose own second source did not answer: compared with nobody yet

    def to_dict(self) -> Dict[str, Any]:
        return {**self._asdict(), "differences": [list(row) for row in self.differences]}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Comparison":
        asked = data.get("asked")
        return cls(**{name: data[name] for name in cls._fields if name not in ("differences", "asked", "own", "waiting")},
                   differences=[tuple(row) for row in data["differences"]], asked=tuple(asked) if asked else None,
                   **{name: tuple(tuple(span) for span in data.get(name, ())) for name in ("own", "waiting")})

    def holds(self, day: str) -> bool:
        """The two were compared on this day of ours."""
        return self.first <= day <= self.last and day not in self.only_here and not any(first <= day <= last for first, last in (*self.own, *self.waiting))


def source_label(source: Optional[str]) -> str:
    """腾讯财经; of a comparison in which each stretch of days was held against the source it does not come from ("sina+tencent"), both."""
    names = [SOURCE_LABELS.get(name, name) for name in (source or "").split("+")]
    return names[0] if len(names) == 1 else msg("另一处来源（{names}）", names=msg("、").join(names))


def compare(raw: pd.DataFrame, other: pd.DataFrame, tolerance: float, most: Optional[int] = DIFFERENCES_KEPT) -> Optional[Comparison]:
    """None when they have no day in common. ``most``: so many differing days are kept, the first ones; None: all of them."""
    source, how = other.attrs["source"], other.attrs.get("compare", "level")
    ours, theirs = raw[raw["volume"] > 0], other[other["volume"] > 0]
    shared = ours.index.intersection(theirs.index)
    if not len(shared):
        return None
    first, last = shared[0], shared[-1]
    mine, yours = ours["close"].loc[shared], theirs["close"].loc[shared]
    if how == "steps":
        mine, yours = (mine / mine.shift(1) - 1).iloc[1:] * 100, (yours / yours.shift(1) - 1).iloc[1:] * 100
        apart = (mine - yours).abs()
        off, far = apart > STEP_AGREES * 100, apart > FAR_APART * 100
    else:
        apart = (mine - yours).abs()
        off, far = apart > tolerance, apart > FAR_APART * mine
    inside = lambda days: [day.strftime("%Y-%m-%d") for day in days if first <= day <= last]            # noqa: E731
    return Comparison(
        source=source, compare=how, first=first.strftime("%Y-%m-%d"), last=last.strftime("%Y-%m-%d"), same=int((~off).sum()),
        compared=len(mine), far=int(far.sum()),
        differences=[(day.strftime("%Y-%m-%d"), round(float(mine[day]), 6), round(float(yours[day]), 6))
                     for day in mine.index[off]][:most],
        only_there=inside(theirs.index.difference(ours.index)), only_here=inside(ours.index.difference(theirs.index)))


def tolerance_of(sym: Symbol) -> float:
    return HALF_MILL if sym.kind == ETF else HALF_CENT


def not_the_same(found: Optional[Comparison]) -> bool:
    """So many days are far apart that one of the two is another instrument's, or in other units: nothing of it is stored."""
    return found is not None and found.compared >= 20 and found.far > MOSTLY * found.compared and found.compare == "level"


def explained(market: MarketData) -> Dict[str, float]:
    """Ex-date -> the day's change in percent against the reference price. Yahoo lowers its older Hong Kong prices for splits, rights
    issues and shares in kind, so its change on such a day is this one."""
    days = pd.DatetimeIndex([action.ex_date for action in market.actions if action.share_ratio or action.rights_ratio or "in_kind" in action.kinds])
    change = (market.raw["close"] / market.reference - 1)[market.raw.index.isin(days)] * 100
    return {day.strftime("%Y-%m-%d"): float(value) for day, value in change.items()}


def second_source(found: Optional[Comparison], traded: Sequence[str], *, why: Optional[str] = None,
                  expected: Optional[Mapping[str, float]] = None) -> DataCheck:
    """The comparison, for the days of a run on which there was a trade (``traded``, in order). ``ok`` needs ENOUGH of them compared and the
    source asked for all of them; with less it is ``unknown`` and says how much was compared (``detail["partly"]``): a tick would speak for days
    nobody looked at. ``expected``: changes that the events explain (``explained``)."""
    if found is None or not traded:
        return _check("second_source", "unknown", why or msg("没有第二处来源的价格可以核对。"))
    label, asked = source_label(found.source), found.asked or (found.first, found.last)
    compared = [day for day in traded if found.holds(day)]
    unasked = sum(not asked[0] <= day <= asked[1] or any(first <= day <= last for first, last in found.waiting) for day in traded)
    own = sum(first <= day <= last for day in traded for first, last in found.own)
    detail = {"source": label, "compare": found.compare, "days": len(traded), "compared": len(compared), "unasked": unasked,
              "lacking": len(traded) - len(compared) - unasked - own}
    if not compared:
        text = why or msg("这段时间的价格还没有和第二来源核对，下次运行或更新会再问。") if unasked else \
            msg("{source}只有 {first} 到 {last} 的价格，和这段时间没有重合。", source=label, first=found.first, last=found.last)
        return _check("second_source", "unknown", text, **detail)
    steps = found.compare == "steps"
    known = expected if steps and expected else {}
    fits = {row[0] for row in found.differences if row[0] in known and abs(known[row[0]] - row[2]) <= STEP_AGREES * 100}
    differences = [row for row in found.differences if compared[0] <= row[0] <= compared[-1] and row[0] not in fits]
    detail.update(first=compared[0], last=compared[-1], same=len(compared) - len(differences),
                  differences=[{"date": day, "ours": ours, "theirs": theirs} for day, ours, theirs in differences[:DATES_SHOWN]])
    said = {"first": compared[0], "last": compared[-1], "what": msg("每日涨跌") if steps else msg("收盘价"), "source": label}
    days = [row[0] for row in differences]
    text = msg("{first} 到 {last} 的{what}都和{source}一致，共比了 {count} 天。", **said, count=len(compared)) if not days else \
        msg("{first} 到 {last} 的{what}有 {count} 天和{source}不同：{days}。共比了 {compared} 天。", **said, count=len(days), days=list_days(days),
            compared=len(compared))
    for count, more in ((detail["lacking"], msg("另外 {count} 天{source}没有，没有核对。", count=detail["lacking"], source=label)),
                        (own, msg("另外 {count} 天的价格就是{source}的，没有别的来源可以核对。", count=own, source=label)),
                        (unasked, msg("另外 {count} 天还没有核对，下次运行或更新会再问。", count=unasked))):
        text = msg("{text}{more}", text=text, more=more) if count else text
    if not_the_same(found):
        return _check("second_source", "bad", msg("{text}多半不是同一只，或者其中一处的单位不对。", text=text), days, **detail)
    far = [row for row in differences if abs(row[1] - row[2]) > (FAR_APART * 100 if steps else FAR_APART * row[1])]
    if far or len(days) > 0.02 * len(compared):
        return _check("second_source", "warn", text, days, **detail)
    if days:
        text = msg("{text}相差都不到 1%。", text=text)
    if unasked or len(compared) < ENOUGH * len(traded):
        return _check("second_source", "unknown", msg("只核对了一部分：{days} 天里比了 {count} 天。{text}", days=len(traded), count=len(compared), text=text), days,
                      **detail, partly=True)
    return _check("second_source", "ok", text, days, **detail)


# ------------------------------------------------------------------ #
#  Days
# ------------------------------------------------------------------ #

def sessions(raw: pd.DataFrame, expected: Optional[pd.DatetimeIndex], found: Optional[Comparison] = None,
             until: Optional[pd.Timestamp] = None, imported: bool = False, left_out: Sequence[str] = (), since: Optional[str] = None) -> DataCheck:
    """``until``: the last session that should have a bar, when it is later than the last bar. ``imported``: a file of the owner's, which can
    simply lack days. ``left_out``: days whose bar was not taken because it was the same as another one: ``half_days`` names them. ``since``: the
    base day of a run; what was missing before it, a halt that was over then, is no doubt about the run. None: every day counts."""
    if raw.empty or expected is None or not len(expected):
        return _check("sessions", "unknown", msg("不知道这段时间交易所哪些天开市，没有检查缺不缺日子。"))
    first, last = raw.index[0], max(raw.index[-1], until if until is not None else raw.index[-1])
    known = max(first, expected[0], pd.Timestamp(since) if since else first)
    days = expected[(expected >= known) & (expected <= last)].difference(pd.DatetimeIndex(list(left_out)))
    lacking = days.difference(raw.index)
    strange = raw.index[raw.index >= known].difference(days)
    detail = {"expected": len(days), "known_from": known.strftime("%Y-%m-%d"), "unexpected": [day.strftime("%Y-%m-%d") for day in strange]}
    since = msg("（{day} 之前不知道交易所哪些天开市）", day=known.strftime("%Y-%m-%d")) if known == expected[0] > first else ""
    if not len(lacking):
        if len(strange):
            return _check("sessions", "warn", msg("有 {count} 天交易所休市却有行情：{days}。", count=len(strange), days=list_days(strange)),
                          strange, **detail)
        return _check("sessions", "ok", msg("{count} 个交易日都有行情{since}。", count=len(days), since=since), **detail)
    traded = set(found.only_there) if found is not None else set()
    lost = [day for day in lacking if day.strftime("%Y-%m-%d") in traded]
    halted = confirmed_halts(lacking, found)
    detail.update(lost=[day.strftime("%Y-%m-%d") for day in lost], halted=len(halted))
    if lost:
        return _check("sessions", "bad", msg("缺 {count} 个交易日的行情：{days}。{source}在这些天有成交。", count=len(lost), days=list_days(lost),
                                             source=source_label(found.source)), lost, **detail)
    unsure = lacking.difference(halted)
    if not len(unsure):
        return _check("sessions", "ok", msg("{days} 个交易日里 {count} 天停牌，两处来源那些天都没有成交；其余的都有行情{since}。", days=len(days), count=len(halted),
                                            since=since), lacking, **detail)
    reach = msg("没有第二处来源可以确认") if found is None else \
        msg("{source}的价格只有 {first} 到 {last}，这些天不在里面，不能确认", source=source_label(found.source), first=found.first, last=found.last)
    guess = msg("可能是停牌，也可能是导入的文件里缺了这些天") if imported else msg("可能是停牌，也可能是来源缺了这些天；{reach}", reach=reach)
    text = msg("{count} 个交易日没有行情：{days}。{guess}{since}。", count=len(unsure), days=list_days(unsure), guess=guess, since=since)
    if len(halted):
        text = msg("{text}另有 {count} 天停牌，两处来源都没有成交。", text=text, count=len(halted))
    return _check("sessions", "warn", text, unsure, **detail)


def not_compared() -> DataCheck:
    """second_source of a series that the owner imported adjusted."""
    return _check("second_source", "unknown", msg("自己导入的复权价，没有别的来源可以核对。"))


def confirmed_halts(lacking: pd.DatetimeIndex, found: Optional[Comparison]) -> pd.DatetimeIndex:
    """The sessions without a bar on which the second source, which covers the day, has no trade either: the instrument was halted."""
    if found is None:
        return lacking[:0]
    traded = set(found.only_there)
    return lacking[[found.holds(day) and day not in traded for day in lacking.strftime("%Y-%m-%d")]]


def half_days(repaired: Sequence[str], halted: Sequence[str], source: Optional[str] = None, repeated: Optional[Mapping[str, Any]] = None) -> DataCheck:
    """``repaired``: days whose bar came from the second source; ``halted``: rows without a trade that were left out. ``repeated``: what the loader
    says of US bars that are the same on two days (attrs["repeated"]): ``left_out``, and ``taken`` from ``source`` instead."""
    left, taken = ((repeated or {}).get(name) or () for name in ("left_out", "taken"))
    if left or taken:
        said = [msg("{count} 天的行情和邻近的另一天一模一样：来源把一天的行情写了两次，这些天没有采用，也不成交：{days}。", count=len(left), days=list_days(left))] if left else []
        said += [msg("{count} 天的行情和邻近的另一天一模一样，是来源重复了，改用{source}的：{days}。", count=len(taken), days=list_days(taken),
                     source=SOURCE_LABELS.get(repeated.get("source"), repeated.get("source")))] if taken else []
        rest = half_days(repaired, halted, source)
        return _check("half_days", "warn", msg(" ").join([*said, *([rest.text] if rest.count else [])]), sorted({*left, *taken, *(repaired or ())}))
    if repaired:
        return _check("half_days", "warn", msg("{count} 天的行情缺失或没有成交，改用{source}的：{days}。", count=len(repaired),
                                               source=SOURCE_LABELS.get(source, source), days=list_days(repaired)), repaired)
    if halted:
        return _check("half_days", "ok", msg("{count} 天没有成交，按停牌处理：{days}。", count=len(halted), days=list_days(halted)), halted)
    return _check("half_days", "ok", msg("每天都有成交。"))


def fresh(last: Optional[str], session: Optional[str], *, early: bool = False, wanted: Optional[str] = None) -> DataCheck:
    """``session``: the last session of the window that is over; ``early``: the data stops before it and may still come."""
    if last is None:
        return _check("fresh", "bad", msg("没有行情。"))
    if early and session is not None:
        return _check("fresh", "warn", msg("数据只到 {last}，{session} 已经收盘。来源可能还没有发布，也可能停牌。", last=last, session=session))
    return _check("fresh", "ok", msg("数据到 {last}。", last=last))


# ------------------------------------------------------------------ #
#  Prices
# ------------------------------------------------------------------ #

def limits(sym: Symbol, facts: InstrumentFacts, days: pd.DatetimeIndex) -> np.ndarray:
    """The day's limit as a fraction. ST stocks have a narrower one, which cannot make a move look wrong here."""
    from backtesting.broker.market_rules import price_limit_pct
    if facts.limit_class == "fund20":
        return np.full(len(days), 0.20)
    cache: Dict[Tuple[int, int], float] = {}
    out = np.empty(len(days))
    for at, day in enumerate(days):
        key = (day.year, day.month)
        if key not in cache or (day.year, day.month) == (2020, 8):       # ChiNext changed in the middle of that month
            cache[key] = price_limit_pct(sym.ticker, day) or np.inf
        out[at] = cache[key]
    return out


def outside_the_limit(sym: Symbol, facts: InstrumentFacts, raw: pd.DataFrame, reference: pd.Series,
                      actions: Iterable[CorporateAction] = ()) -> pd.DataFrame:
    """The bars of a mainland instrument whose open or close no session could reach: columns move and limit. Left out are the first
    days after a listing, which have no limit or a wider one, and a day after a long halt (a restructured company)."""
    empty = pd.DataFrame({"move": [], "limit": []}, index=pd.DatetimeIndex([]))
    if sym.market != "CN" or sym.kind == INDEX or len(raw) < 2:
        return empty
    limit = limits(sym, facts, raw.index)
    tick = 0.001 if sym.kind == ETF else 0.01
    ratio = pd.concat([raw["open"], raw["close"]], axis=1).div(reference, axis=0) - 1
    move = ratio.abs().max(axis=1)
    slack = 1.5 * tick / reference
    splits = {action.ex_date for action in actions if action.share_ratio}
    if sym.kind == ETF and splits:                       # the exchange's reference after a split can be 2 % beside ours
        slack = slack + np.where([day.strftime("%Y-%m-%d") in splits for day in raw.index], 0.02, 0.0)
    wrong = (move > limit + slack).to_numpy().copy()
    listed = facts.listed is not None and facts.listed >= raw.index[0].strftime("%Y-%m-%d")
    if listed:
        wrong[:6] = False
    wrong &= (raw.index.to_series().diff().dt.days.fillna(0) <= 30).to_numpy()
    return pd.DataFrame({"move": move[wrong], "limit": limit[wrong]})


def is_wide_fund(sym: Symbol, facts: InstrumentFacts, raw: pd.DataFrame, reference: pd.Series, actions: Iterable[CorporateAction]) -> bool:
    """A Shenzhen fund that moved more than 10.5 % on a day without an event has the 20 % limit of ChiNext: its data prove it."""
    if sym.kind != ETF or facts.limit_class is not None:
        return False
    found = outside_the_limit(sym, facts, raw, reference, actions)
    events = {action.ex_date for action in actions}
    plain = found[[day.strftime("%Y-%m-%d") not in events for day in found.index]]
    return bool(len(plain) and (plain["move"] > 0.105).any() and (found["move"] <= 0.205).all())


def moves(sym: Symbol, facts: InstrumentFacts, raw: pd.DataFrame, reference: pd.Series, actions: Sequence[CorporateAction],
          found: Optional[Comparison] = None, blind: bool = False, real: Iterable[str] = ()) -> DataCheck:
    """``blind``: no source could show spin-offs. ``real``: days of which the owner said that the price really moved like that. ``detail["days"]``:
    every day the check names, with whether he may say so (``can_confirm``: the day is the reason of ``bad``) and whether he did."""
    if len(raw) < 2:
        return _check("moves", "unknown", msg("行情太少，没有检查涨跌。"))
    if sym.kind == INDEX:
        return _check("moves", "ok", msg("指数没有除权，也没有涨跌幅限制。"))
    other, real = {row[0] for row in found.differences} if found is not None else set(), set(real)

    def compared(day: pd.Timestamp) -> bool:
        """Not on the first day the two share: the close before it is of one source only, and so is the jump. Nor where our bars are its own."""
        text = day.strftime("%Y-%m-%d")
        return found is not None and found.first < text and (found.holds(text) or text in found.only_here)

    def confirmed(day: pd.Timestamp) -> bool:
        """The second source has the same price that day and compares levels, so the price is no mistake. A split it does not rule out: both
        state the prices as they were traded."""
        text = day.strftime("%Y-%m-%d")
        return compared(day) and text not in other and text not in found.only_here
    change = raw["close"] / reference - 1

    def answer(status: str, text: str, days: Iterable[pd.Timestamp], refused: Iterable[pd.Timestamp] = (), his: Iterable[pd.Timestamp] = ()) -> DataCheck:
        named, refused, his = sorted({*days, *his}), set(refused), set(his)
        text = msg("{text}{days}，是你确认过的真实涨跌，照你说的计算。", text=text, days=list_days(sorted(his))) if his else text
        return _check("moves", status, text, sorted(refused) if status == "bad" else named, days=[
            {"date": day.strftime("%Y-%m-%d"), "change": round(float(change[day]), 6), "confirmed": day in his, "can_confirm": day in refused} for day in named])
    if sym.market == "CN":
        wrong = outside_the_limit(sym, facts, raw, reference, actions)
        if wrong.empty:
            return _check("moves", "ok", msg("每天的开盘和收盘都在涨跌停价以内。"))
        his = [day for day in wrong.index if day.strftime("%Y-%m-%d") in real]
        doubtful = [day for day in wrong.index if not confirmed(day) and day not in his]
        denied = [day for day in doubtful if compared(day)]
        text = msg("{days}，价格超出了当天的涨跌停：", days=list_days(wrong.index))
        if denied:                               # not merely older than the second source: many a day of the share reform had no limit
            text = _start_after(msg("{text}可能漏了分红或拆分，也可能是价格有错。", text=text), denied)
            return answer("bad", text, wrong.index, denied, his)
        return answer("warn", msg("{text}两处来源的价格相同，可能是复牌或退市整理的日子。", text=text) if not doubtful and not his else
                      msg("{text}可能是新上市、复牌，也可能漏了分红或拆分。", text=text), wrong.index, his=his)
    jumps = change.index[(change.abs() > HK_US_JUMP) & ((raw["open"] / reference - 1).abs() > HK_US_JUMP / 2)]
    halted = jumps[(raw.index.to_series().diff().dt.days > LONG_HALT).reindex(jumps).to_numpy(dtype=bool)]
    # A close a cent beside ours that fell by as much denies no jump (US:SAVA on 2024-11-25: 84 % at both sources).
    theirs = {row[0]: row[2] for row in found.differences} if found is not None and found.compare == "level" else {}
    other = {row for row in other if row not in theirs or abs(theirs[row] / reference.get(pd.Timestamp(row), np.nan) - 1) < HK_US_JUMP / 2}
    denied = [day for day in jumps if day.strftime("%Y-%m-%d") in other]
    doubtful = [day for day in jumps if day in denied or day not in halted and _like_a_split(raw, reference, day)]
    his = [day for day in doubtful if day.strftime("%Y-%m-%d") in real]
    doubtful = [day for day in doubtful if day not in his]
    if doubtful:
        text = msg("{days}，一天涨跌超过 40%，而且没有拆合股的记录", days=list_days(doubtful))
        if any(day in denied for day in doubtful):
            text = msg("{text}，两处来源的价格也不一样。按它算的收益会错。", text=text)
        else:
            text = msg("{text}，幅度又接近整数倍。可能漏了一次拆合股，按它算的收益会错。", text=text)
        text = _start_after(text, doubtful)
        return answer("bad", msg("{text}要是你查过、确定是真实的涨跌，可以在“看数据”里这只股票下面确认。", text=text), jumps, doubtful, his)
    said, days = [], list(jumps)
    plain = [day for day in jumps if day not in halted and day not in his]
    if plain:
        said.append(msg("{days}，一天涨跌超过 40%，没有查到拆合股。幅度不接近整数倍，或者成交比平时大很多，按真实的涨跌计算。", days=list_days(plain)))
    if len(halted):
        said.append(msg("{days}，是停牌一个月以上之后的第一天，和停牌前相差超过 40%，按真实的涨跌计算；停牌期间要是有过来源没有记的拆合股，收益会算错。",
                        days=list_days(halted)))
    # A fall of a third is the size of three shares for two, a common split, and of eight for five; it is too common a fall to refuse it.
    third = [day for day in change.index[(change < -0.25) & (change > -0.45)] if day not in jumps and any(_near_all(raw, reference, day, times) for times in (1.5, 1.6))
             and not _busy(raw, day, rose=False)]
    if third:
        said.append(msg("{days}，开盘就跌了约三分之一：可能是消息引起的大跌，也可能是来源漏了一次拆股（例如每 2 股变 3 股）；要是拆股，这里会少算收益。", days=list_days(third)))
        days = sorted([*days, *third])
    if blind:
        gaps = raw.index[((raw["open"] / reference - 1) < -SPIN_OFF_GAP) & ~raw.index.isin(days) & ~raw.index.isin(MARKET_FELL)]
        if len(gaps):
            said.append(msg("{days}，开盘比前一天的收盘低 10% 以上，多半是消息引起的大跌；如果是表里没有的公司分拆，这里会少算收益。", days=list_days(gaps)))
            days = sorted([*days, *gaps])
    return answer("warn", msg(" ").join(said), days, his=his) if said or his else _check("moves", "ok", msg("没有原因不明的大幅跳空。"))


def _near_all(raw: pd.DataFrame, reference: pd.Series, day: pd.Timestamp, times: float) -> bool:
    """Both the open and the close are near the close before divided by ``times``."""
    return all(abs(float(reference[day] / raw.at[day, name]) / times - 1) <= SPLIT_LIKE for name in ("open", "close"))


def _busy(raw: pd.DataFrame, day: pd.Timestamp, rose: bool) -> bool:
    """Far more was traded than usual. A split changes the price and the number of shares, not the money. The volumes before it can be in old
    shares or in new ones: of a fall the money is then no more than usual, of a rise the shares are."""
    money = (raw["volume"] * raw["close"]) if "amount" not in raw or raw["amount"].isna().all() else raw["amount"]
    traded, times = (raw["volume"], REAL_RISE) if rose else (money, REAL_NEWS)
    at = raw.index.get_loc(day)
    usual = traded.iloc[max(0, at - 20):at].median()
    return bool(usual > 0 and traded.iloc[at] > times * usual)


def _like_a_split(raw: pd.DataFrame, reference: pd.Series, day: pd.Timestamp) -> bool:
    """The jump of the day is what a split or a merger of the shares makes, and no more was traded than usual. From PLAIN_SPLIT:1 on the open or the
    close near the ratio is enough, or the ratio between them (US:TSLA, 5:1 on 2020-08-31: 4.98 at the open, 4.44 at the close); below that, where
    news moves prices as far, both must be near the same ratio."""
    rose = raw.at[day, "close"] > reference[day]
    low, high = sorted(float(raw.at[day, name] / reference[day]) ** (1 if rose else -1) for name in ("open", "close"))
    if low <= 1:
        return False                             # it opened the other way: no change of the shares does that
    near = lambda price, times, within=SPLIT_LIKE: abs(price / times - 1) <= within        # noqa: E731
    like = any(near(low, times) or near(high, times) or low <= times <= high and near(low, times, BESIDE_IT) and near(high, times, BESIDE_IT)
               for times in range(PLAIN_SPLIT, max(PLAIN_SPLIT, math.ceil(high * (1 + SPLIT_LIKE))) + 1)) \
        or any(near(low, times) and near(high, times) for times in ((2,) if rose else (2, 2.5)))
    return like and not _busy(raw, day, rose)


def scale(raw: pd.DataFrame, doubted: bool = False) -> DataCheck:
    """amount / volume is the average price of the day: it must lie near the bar when the volume is in shares. ``doubted``: the owner's volumes are
    in another unit by the comparison with a download, so nothing is called right here."""
    if "amount" not in raw:
        return _check("scale", "unknown", msg("没有成交额，没有检查成交量的单位。"))
    traded = raw[(raw["volume"] > 0) & (raw["amount"] > 0)]
    # Under 100 shares the amount, stated in ten thousands, is too coarse.
    traded = traded[traded["amount"] >= 1e6]
    if len(traded) < 5:
        return _check("scale", "unknown", msg("没有成交额，没有检查成交量的单位。"))
    average = traded["amount"] / traded["volume"]
    ratio = float((average / traded["close"]).median())
    if not 0.9 < ratio < 1.1:
        return _check("scale", "bad", msg("成交额除以成交量是收盘价的 {ratio} 倍：成交量或成交额的单位不对。", ratio=f"{ratio:.3g}"), ratio=ratio)
    outside = traded.index[(average > traded["high"] * 1.02) | (average < traded["low"] * 0.98)]
    if len(outside) > 0.02 * len(traded):
        return _check("scale", "warn", msg("有 {count} 天的成交均价不在当天的最高价和最低价之间：{days}。", count=len(outside),
                                           days=list_days(outside)), outside, ratio=ratio)
    days = int((raw["volume"] > 0).sum())
    detail = {"ratio": ratio, "checked": len(traded), "days": days}
    if doubted:
        return _check("scale", "unknown", msg("你导入的成交量不是股数，要先换算。有成交额的 {count} 天，成交额和成交量对得上。", count=len(traded)), **detail)
    text = msg("成交额和成交量对得上，查了 {count} 天。", count=len(traded))
    text = text if len(traded) == days else msg("{text}另外 {count} 天没有成交额，或者成交太少，没有查。", text=text, count=days - len(traded))
    return _check("scale", "ok", text, **detail)


# ------------------------------------------------------------------ #
#  Events
# ------------------------------------------------------------------ #

#: Kinds of notes that say what was not counted, or that nobody knows it: they come first. No doubt about the data are SAID.
MISSING, SAID = ("no_amount", "left_out"), ("table", "known", "info")
NOTES_SHOWN = 3


def events(actions: Sequence[CorporateAction], notes: Sequence[Note] = (), answered: Sequence[str] = (), silent: Sequence[str] = (),
           *, asked: Optional[bool] = True, since: Optional[str] = None) -> DataCheck:
    """``since``: the base day of a run: the number in the sentence is that of the ex-days after it, as in the table of the run. The remarks are
    all of them: the method saw the prices before it too. ``asked``: None when nobody was asked yet, False when the source has no events to give. ``detail``: ``notes``, every remark as a text;
    ``remarks``, the same with its day and kind ("missing": it is not in the result, or nobody knows; "remark"), both with what is missing first;
    ``not_counted``, how many dividends were left out and their sum per share."""
    if asked is None:
        return _check("events", "unknown", msg("还没有问过分红和拆股，所以这里的收益不含分红。更新这只股票就会问。"))
    if not asked:
        return _check("events", "unknown", msg("这个数据来源不提供分红和拆合股，按没有计算。"))
    named = lambda names: msg("、").join(SOURCE_LABELS.get(name, name) for name in names)            # noqa: E731
    order = lambda note: MISSING.index(note.kind) if note.kind in MISSING else len(MISSING) + (note.kind in SAID)         # noqa: E731
    notes = sorted(notes, key=order)
    left = [note for note in notes if note.kind == "left_out"]
    detail = {"sources": [SOURCE_LABELS.get(name, name) for name in answered], "silent": [SOURCE_LABELS.get(name, name) for name in silent],
              "checked": sum(action.checked for action in actions), "notes": [str(note.text) for note in notes],
              "remarks": [{"date": note.day, "text": note.text, "kind": "missing" if note.kind in MISSING else "remark"} for note in notes],
              "not_counted": _sum_left_out(left)}
    missing = [note for note in notes if note.kind == "no_amount"]
    doubts = [note for note in notes if note.kind not in ("no_amount", *SAID)]
    count = sum(since is None or action.ex_date > since for action in actions)
    if missing:
        days = [note.day for note in missing if note.day]
        text = msg(" ").join(note.text for note in missing[:NOTES_SHOWN])
        if days:
            text = _start_after(text, days)
        return _check("events", "bad", text, days, count=len(missing), **detail)
    head = msg("{count} 次分红、拆合股或配股", count=count) if count else msg("这段时间没有分红、拆合股或配股")
    if doubts:
        first = msg(" ").join([*([_left_out_words(left, detail["not_counted"])] if left else []), *(note.text for note in doubts[:NOTES_SHOWN])])
        more = len(doubts) - NOTES_SHOWN
        text = msg("{head}，有 {doubts} 处要留意。{first}", head=head, doubts=len(doubts), first=first)
        text = msg("{text}还有 {more} 处，在“看数据”里这只股票下面都能看到。", text=text, more=more) if more > 0 else text
        return _check("events", "warn", text, [note.day for note in doubts if note.day], count=len(doubts), **detail)
    loose = [action.ex_date for action in actions if not action.checked]
    if loose:
        return _check("events", "warn", msg("{head}，其中只有一处来源的：{days}。", head=head, days=list_days(loose)), loose, **detail)
    who = named(answered)
    if silent and not count and len(answered) < 2:           # one source that lists nothing is no proof that there was nothing
        text = msg("{head}：只有{sources}回答了，{silent}这次没有给出能用的回答，所以没有核对过。", head=head, sources=who, silent=named(silent)) if answered else \
            msg("{silent}这次没有给出能用的回答，所以不知道有没有分红。", silent=named(silent))
        return _check("events", "warn", text, **detail)
    told = any(COMPANY in action.sources for action in actions)
    text = msg("{head}，每次都有两处来源一致，或者写在公司公告里（{sources}）。", head=head, sources=who) if told else \
        msg("{head}，每次都至少有两处来源一致（{sources}）。", head=head, sources=who) if count else msg("{head}（{sources}）。", head=head, sources=who)
    if silent:
        text = msg("{text}{silent}这次没有给出能用的回答。", text=text, silent=named(silent))
    text = msg(" ").join([text, *(note.text for note in notes if note.kind in ("known", "table"))])
    return _check("events", "ok", text, count=count, **detail)


def _sum_left_out(left: Sequence[Note]) -> Optional[Dict[str, Any]]:
    """{count, sum per share, currency} of the notes of dividends that were not counted; the sum is None when one has no amount."""
    if not left:
        return None
    amounts = [note.amount for note in left]
    whole = all(amounts) and len({note.currency for note in left}) == 1
    return {"count": len(left), "sum": round(sum(amounts), 4) if whole else None, "currency": left[0].currency if whole else None}


def _left_out_words(left: Sequence[Note], found: Mapping[str, Any]) -> str:
    if found["sum"] is None:
        return msg("其中 {count} 次没有计入。", count=len(left))
    return msg("其中 {count} 次没有计入，共每股 {cash} {money}。", count=len(left), cash=f"{found['sum']:.4g}", money=money_of(found["currency"]))


def demo() -> DataCheck:
    return _check("demo", "unknown", msg("演示数据，不核对"))


def overall(states: Mapping[str, str]) -> str:
    """The status of the whole, from {check id: status}: bad, warn, unknown when one of ESSENTIAL could not be checked, else ok."""
    for status in ("bad", "warn"):
        if status in states.values():
            return status
    return "ok" if all(states.get(name) == "ok" for name in ESSENTIAL) else "unknown"
