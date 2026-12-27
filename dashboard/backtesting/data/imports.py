"""The prices the owner put in himself, held against what a download and the dividends say. What he put in is never overwritten; when the
two do not belong together he chooses (POST /data/imported), and until then no run is made on a mixture of them.

    judge(bars, found, actions)       his closes beside those of a download: traded prices, adjusted ones (of all days or of some), or others
    looks_adjusted(bars, actions)     without a download: "not adjusted" prices that do not fall on the days of dividends; None: nobody can tell
    volume_factor(bars, other)        what his volumes have to be multiplied by, when they are not in shares
    check(bars, actions, found, ...)  the DataCheck "imported" of the data page and of a run
    not_traded(bars, found, actions)  why a file is not taken as traded prices, from the downloaded prices of the same days

Two prices of one day say more than any night does. Where both are the same the file has traded prices, whatever the nights look like, and closes
that are a cent beside the other ones here and there change nothing about that. Where they differ by a fixed ratio (or a fixed amount) on all days
of a stretch, it is adjusted, also when that is a cent and a dividend explains it: prices of another kind differ by something else each day.

Nothing here fetches or stores."""
from __future__ import annotations

import math
from typing import Any, Dict, Iterable, List, NamedTuple, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from backtesting.contracts import CorporateAction, DataCheck
from backtesting.data.actions import SOURCE_LABELS
from backtesting.data.checks import DATES_SHOWN, ENOUGH, MOSTLY, Comparison, list_days
from core.market.closes import SOURCE_NAMES
from core.texts import msg

ID, TITLE = "imported", msg("自己导入的行情")
KEEP = "import"                          # the owner's choice: only his own prices
WAYS = {"qfq": msg("前复权"), "hfq": msg("后复权")}
UNIT_NAMES = {100: msg("手记的（一手 100 股）"), 1000: msg("千股记的"), 10000: msg("万股记的")}
#: Of the common days: so many closes that are far apart are another stock's.
ANOTHER_STOCK = 0.9
#: Common days a download should have with an import, so that the two can be compared at all.
OVERLAP = 20
#: How many days may be far apart by a mistake here and there.
FEW = 3
_USUAL_LEAST = 0.002                     # of the price: what a night moves at the least
_SURE = 12.0                             # the likelihood ratio, as a logarithm
_MOST = 4.0                              # a single night counts at most like so many usual ones
_TELLING = 0.5                           # what a night has to say at the least to count as one that says something
_ROUNDED = 0.0056                        # half a cent and a little: his prices are rounded, and the other source's may be
_LEAST_DAYS = 6                          # a fixed ratio of fewer days is a mistake, unless it begins or ends on the day of a dividend
_LINE_DAYS = 6                           # so many days at the least make a straight line
_TICK = 2 * _ROUNDED                     # closes no further apart can be one price, rounded by two people
_CENTS = 0.035                           # so little on a few days is no dividend, also beside an ex-date
_SOME = 0.1                              # of the days with the very same close: then the level of the others is only a cent here and there
_UNITS = (100, 1000, 10000)              # shares that one unit of his volume can be: a lot, a thousand, 万
_LIKE_IT = (0.7, 1.4)                    # his volume times the unit, over the downloaded one: the two never count quite the same


class Steps(NamedTuple):
    """How a series behaves on the days of its dividends and splits."""
    adjusted: Optional[bool]             # None: too little happened on these days to tell
    days: Tuple[str, ...]                # the days on which the price should have fallen by a known step and did not


class Judged(NamedTuple):
    """What his closes are, beside those of a download."""
    kind: str                            # traded: the same prices; adjusted; mixed: adjusted on some days, traded on others;
    #                                      scaled: the traded ones times one number no event explains; other: something else
    first: Optional[str] = None          # the days on which they are not the traded ones
    last: Optional[str] = None
    ratio: Optional[float] = None        # scaled: his over theirs
    way: Optional[str] = None            # adjusted: "qfq", lower the older they are, or "hfq", higher the younger


class _Stretch(NamedTuple):
    """Days, by their places, on which his price differs from the other one by one ratio, or by one amount."""
    begin: int
    end: int                             # the last day
    low: float                           # the level is between these
    high: float
    none: bool                           # they are the same prices: no difference fits, but for the rounding


def label(source: str) -> str:
    return SOURCE_LABELS.get(source) or SOURCE_NAMES.get(source, source)


# -- beside a download --------------------------------------------------------------------------------------

def judge(bars: pd.DataFrame, found: Comparison, actions: Iterable[CorporateAction]) -> Judged:
    """``bars``: his own; ``found``: their comparison with a download, with every difference in it."""
    if not found.differences:
        return Judged("traded")
    closes = {day.strftime("%Y-%m-%d"): float(close) for day, close in bars["close"].items()}
    days, other = [day for day in closes if found.holds(day)], {row[0]: row[2] for row in found.differences}
    his = np.array([closes[day] for day in days])
    theirs = np.array([other.get(day, closes[day]) for day in days])
    same, gap = np.array([day not in other for day in days]), np.abs(his - theirs)
    apart = [day for day in days if day in other]
    if not apart:                                        # the differing days are not his any more
        return Judged("traded")
    events, last = _on_days(actions, days, theirs), len(days) - 1
    ratios = {at: _ratio(some, float(theirs[at - 1])) for at, some in events.items()}
    amounts = {at: sum(action.cash for action in some) for at, some in events.items()}
    by_ratio = _stretches(np.log(his / theirs), _ROUNDED / his + 1e-6, ratios, same, gap)
    by_amount = _stretches(his - theirs, np.full(len(his), _ROUNDED), amounts, same, gap)
    stretches = min((way for way in (by_ratio, by_amount) if way), key=len, default=None)
    if stretches is not None:
        if stretches is by_ratio and len(stretches) == 1 and stretches[0].end == last:
            level, tight = (stretches[0].low + stretches[0].high) / 2, stretches[0].high - stretches[0].low + 0.002
            later = np.cumsum([0.0, *(_ratio([action], float(theirs[-1])) for action in actions if action.ex_date > days[-1])])
            if not (np.abs(later[1:] + level) <= tight).any():
                return Judged("scaled", days[0], days[-1], math.exp(level))
        # An adjusted file changes its level on ex-dates only. One that changes it on another day was put together from two.
        seams = [piece.begin for piece in stretches[1:] if not any(abs(piece.begin - at) <= 1 for at in events)]
        return Judged("mixed" if seams and events and any(piece.none for piece in stretches) else "adjusted", apart[0], apart[-1], way=_way(his, theirs))
    return Judged(_by_lines(his, theirs, sorted(events)), apart[0], apart[-1], way=_way(his, theirs))


def _way(his: np.ndarray, theirs: np.ndarray) -> str:
    """Which of its ends has the traded prices: the last day of forward adjusted ones, the first of backward adjusted ones. Neither: a dividend takes
    the price down, so the lower ones are adjusted forwards."""
    first, last = (np.median(np.abs(his - theirs)[days]) <= _ROUNDED for days in (slice(0, 5), slice(-5, None)))
    return ("qfq" if last else "hfq") if first != last else "qfq" if np.median(his - theirs) < 0 else "hfq"


def _by_lines(his: np.ndarray, theirs: np.ndarray, places: Sequence[int]) -> str:
    """adjusted, mixed or other. Programs that take a dividend off as an amount and divide by a later split (通达信) leave neither a fixed ratio nor
    a fixed amount, but a straight line between two events: his = a * theirs + b."""
    kinds: List[Tuple[str, int]] = []
    for begin, end in zip([0, *places], [*places, len(his)]):
        x, y = theirs[begin:end], his[begin:end]
        if len(x) < _LINE_DAYS or np.ptp(x) == 0:
            continue
        slope, level = np.polyfit(x - x.mean(), y, 1)
        fits = np.mean(np.abs(slope * (x - x.mean()) + level - y) <= _TICK) >= 0.95
        kinds.append(("other" if not fits else "traded" if np.mean(np.abs(x - y) <= _TICK) >= 0.95 else "adjusted", end - begin))
    days = {kind: sum(count for this, count in kinds if this == kind) for kind in ("other", "traded", "adjusted")}
    if days["adjusted"] < OVERLAP or days["other"] > days["adjusted"]:
        return "other"
    return "mixed" if days["other"] or any(kind == "traded" for kind, _ in kinds[:-1]) else "adjusted"


def _on_days(actions: Iterable[CorporateAction], days: Sequence[str], theirs: np.ndarray) -> Dict[int, List[CorporateAction]]:
    """The first of ``days`` on which an event counts -> the events."""
    out: Dict[int, List[CorporateAction]] = {}
    for action in actions:
        at = int(np.searchsorted(days, action.ex_date))
        if 0 < at < len(days) and _factor(action, float(theirs[at - 1])):
            out.setdefault(at, []).append(action)
    return out


def _factor(action: CorporateAction, price: float) -> Optional[float]:
    """What the price is multiplied by on the ex-date; None when the event pays more than ``price``."""
    try:
        return action.price_factor(price)
    except ValueError:
        return None


def _ratio(actions: Sequence[CorporateAction], price: float) -> float:
    """What the logarithm of adjusted over traded price goes up by on the ex-date."""
    factor = 1.0
    for action in actions:
        factor *= _factor(action, price * factor) or 1.0
    return -math.log(factor)


def _stretches(values: np.ndarray, slack: np.ndarray, due: Dict[int, float], same: np.ndarray, gap: np.ndarray) -> List[_Stretch]:
    """The days cut where the level of ``values`` changes, and on the days of the events. Empty when it changes all the time, so that there is no
    level, or when the only level is none. A few days of another level are a mistake, unless a dividend explains the change and it is more than some cents.

    ``same``: the days with the very same close; ``gap``: by how much the two differ, in money. A close is a whole number of cents, so
    a level of half a cent fits days without a difference and days with one of a cent alike, and is none: no adjustment is that small. A cent on all days
    of a stretch is one only where a dividend of that size explains it."""
    explained = {at for at, step in due.items() if abs(float(values[at] - values[at - 1]) - step) <= 0.1 * abs(step) + 2 * float(slack[at - 1])}

    def piece_of(begin: int, end: int, low: float, high: float) -> _Stretch:
        days = slice(begin, end + 1)
        told = begin in explained or end + 1 in explained
        return _Stretch(begin, end, low, high, low <= 0 <= high or same[days].mean() > _SOME
                        or gap[days].max() <= _TICK and not (told and end - begin + 1 >= _LEAST_DAYS))
    pieces: List[_Stretch] = []
    begin, low, high = 0, -math.inf, math.inf
    for at, value in enumerate(values):
        lower, upper = float(value - slack[at]), float(value + slack[at])
        if lower > high or upper < low or at in due:
            pieces.append(piece_of(begin, at - 1, low, high))
            begin, low, high = at, lower, upper
        else:
            low, high = max(low, lower), min(high, upper)
    pieces.append(piece_of(begin, len(values) - 1, low, high))
    out: List[_Stretch] = []
    mistakes = 0
    for piece in pieces:
        before = out[-1] if out else None
        told = (piece.begin in explained or piece.end + 1 in explained) and gap[piece.begin:piece.end + 1].max() > _CENTS
        if before is not None and piece.none and before.none:
            out[-1] = before._replace(end=piece.end)
        elif before is not None and piece.none == before.none and piece.low <= before.high and piece.high >= before.low:       # it goes on after a mistake
            out[-1] = _Stretch(before.begin, piece.end, max(before.low, piece.low), min(before.high, piece.high), False)
        elif not piece.none and piece.end - piece.begin + 1 < _LEAST_DAYS and not told:
            mistakes += piece.end - piece.begin + 1
        else:
            out.append(piece)
    return out if mistakes <= max(FEW, 0.02 * len(values)) and len(out) <= len(due) + FEW and any(not piece.none for piece in out) else []


def not_traded(bars: pd.DataFrame, found: Optional[Comparison], actions: Iterable[CorporateAction]) -> Optional[str]:
    """Why a file of "not adjusted" prices is not imported as such, when the downloaded prices of the same days show it; None: they do not."""
    judged = judge(bars, found, actions) if found is not None else None
    if judged is None or judged.kind not in ("adjusted", "mixed"):
        return None
    said = _adjusted_text(judged, found)
    return msg("{said}请换一份不复权的文件。", said=said) if judged.kind == "mixed" else \
        msg("{said}请换一份不复权的文件；要用这一份，复权方式就选{mode}。", said=said, mode=WAYS[judged.way])


def _adjusted_text(judged: Judged, found: Comparison) -> str:
    day, his, theirs = next(row for row in found.differences if judged.first <= row[0] <= judged.last)
    text = msg("这些价格里 {first} 到 {last} 的是复权价，不是当时的成交价：和{source}的收盘价差的是分红或拆股，例如 {day} 文件里是 {his}，{source}是 {theirs}。",
               first=judged.first, last=judged.last, source=label(found.source), day=day, his=f"{his:g}", theirs=f"{theirs:g}")
    return msg("{text}别的日子是成交价，两种混在一起。", text=text) if judged.kind == "mixed" else text


# -- alone --------------------------------------------------------------------------------------------------

def looks_adjusted(bars: pd.DataFrame, actions: Iterable[CorporateAction]) -> Steps:
    """Traded prices open lower by the dividend, adjusted ones do not. Each night before an ex-date is held against both, in units of a
    usual night of the stock. One night says nothing, the stock may have risen by as much: two at least have to, and together they have to say it
    clearly. Of 3,000 pieces of real stocks 15 were still called adjusted that are not, so this never refuses a file."""
    places = {day.strftime("%Y-%m-%d"): at for at, day in enumerate(bars.index)}
    closes, opens = bars["close"].to_numpy(dtype=float), bars["open"].to_numpy(dtype=float)
    if len(bars) < 2:
        return Steps(None, ())
    nights = np.log(opens[1:] / closes[:-1])
    steps: List[Tuple[str, float, float]] = []           # day, what the price should do, what it did
    for action in actions:
        at = places.get(action.ex_date)
        if not at:                                       # not a day of the series, or its first
            continue
        # What the market opened at follows the exchange's own reference price, where there is one.
        factor = action.reference_factor if action.reference_factor is not None else _factor(action, float(closes[at - 1]))
        if factor is None:                               # it pays more than the price: no traded price is that low
            steps.append((action.ex_date, -1.0, float(nights[at - 1])))
        elif factor > 0 and abs(math.log(factor)) > 1e-4:
            steps.append((action.ex_date, math.log(factor), float(nights[at - 1])))
    event_nights = {places[day] - 1 for day, _, _ in steps}
    others = np.array([night for at, night in enumerate(nights) if at not in event_nights])
    usual = max(1.4826 * float(np.median(np.abs(others - np.median(others)))) if len(others) >= 5 else 0.01, _USUAL_LEAST)
    far = lambda distance: min(abs(distance) / usual, _MOST) ** 2 / 2                               # noqa: E731
    said = [(day, far(seen) - far(seen - due)) for day, due, seen in steps]
    telling = [says for _, says in said if abs(says) > _TELLING]
    score = sum(says for _, says in said)
    if len(telling) < 2 or abs(score) < _SURE:
        return Steps(None, ())
    return Steps(score < 0, tuple(day for day, says in said if says < 0) if score < 0 else ())


def volume_factor(bars: pd.DataFrame, other: pd.DataFrame) -> Optional[int]:
    """How many shares one unit of his volumes is beside those of a download, one of _UNITS: lots of 100, thousands, or ten thousands. None when they
    are shares, or too few days are common to tell."""
    his, theirs = bars["volume"], other["volume"]
    shared = his.index[his > 0].intersection(theirs.index[theirs > 0])
    if len(shared) < OVERLAP:
        return None
    share = float((his[shared] / theirs[shared]).median())
    return next((unit for unit in _UNITS if _LIKE_IT[0] <= share * unit <= _LIKE_IT[1]), None)


# -- what is said -------------------------------------------------------------------------------------------

def verdict(found: Optional[Comparison]) -> str:
    """bad: so many closes are far apart that the two are not the same prices; warn: some are, or many a little."""
    if found is None:
        return "unknown"
    if found.far and (found.far == found.compared or found.far >= FEW and found.far > MOSTLY * found.compared):
        return "bad"
    return "warn" if found.differences else "ok"


def difference(found: Comparison) -> str:
    """2024-05-06 你的是 10.2，下载的是 20.4"""
    day, his, theirs = next((row for row in reversed(found.differences) if abs(row[1] - row[2]) > 0.01 * row[1]), found.differences[-1])
    return msg("例如 {day} 你的收盘价是 {his}，{source}是 {theirs}", day=day, his=f"{his:g}", source=label(found.source), theirs=f"{theirs:g}")


def check(bars: pd.DataFrame, actions: Sequence[CorporateAction], found: Optional[Comparison], keep: Optional[str] = None,
          factor: Optional[int] = None) -> DataCheck:
    """``bars``: his own, whole; ``actions``: the events that are known; ``found``: his closes against a download; ``keep``: his choice; ``factor``:
    what his volumes have to be multiplied by to be shares."""
    made = _check(bars, actions, found, keep)
    made.detail["volume"] = None
    if factor is None or found is None:
        return made
    said = msg("你导入的成交量大约是{source}的 1/{factor}，像是按{unit}：回测会以为市场上几乎没有成交，单子只能成交一小部分。请先换算成股。",
               source=label(found.source), factor=factor, unit=UNIT_NAMES[factor])
    made.detail["volume"] = {"factor": factor, "text": said}
    if made.status == "bad":
        return made
    return DataCheck(ID, "warn", TITLE, msg("{text}{more}", text=made.text, more=said) if made.status == "warn" else said, count=made.count, dates=made.dates,
                     detail=made.detail)


def _check(bars: pd.DataFrame, actions: Sequence[CorporateAction], found: Optional[Comparison], keep: Optional[str]) -> DataCheck:
    first, last = (day.strftime("%Y-%m-%d") for day in (bars.index[0], bars.index[-1]))
    detail: Dict[str, Any] = {"days": len(bars), "first": first, "last": last, "keep": keep, "choose": False, "can_keep": True, "advice": None, "other_stock": False}
    judged, steps = judge(bars, found, actions) if found is not None else None, Steps(None, ())
    paid = judged is not None and judged.kind == "scaled" and any(first < action.ex_date <= last for action in actions)
    if judged is not None and (judged.kind in ("adjusted", "mixed") or paid):       # no choice makes these right
        detail.update(choose=True, can_keep=False, advice="download")
        if paid:
            text = msg("你导入的价格每天都是{source}的 {ratio} 倍，像是按后来的拆股或分红改过，{example}。分红却是按当时的股价发的，算出来的收益不对，所以不能用。请换成下载的。",
                       source=label(found.source), ratio=f"{judged.ratio:.4g}", example=difference(found))
        else:
            text = msg("{said}分红和拆股会算两遍，所以不能用。请换成下载的。", said=_adjusted_text(judged, found))
            if judged.kind == "adjusted":
                text = msg("{said}分红和拆股会算两遍，所以不能用。请换成下载的；要用这份文件，就重新导入，复权方式选{mode}。", said=_adjusted_text(judged, found),
                           mode=WAYS[judged.way])
        return DataCheck(ID, "bad", TITLE, text, count=len(found.differences), dates=tuple(row[0] for row in found.differences[:DATES_SHOWN]), detail=detail)
    state = verdict(found)
    if state == "unknown":
        steps = looks_adjusted(bars, actions)
    days: Tuple[str, ...] = tuple(row[0] for row in found.differences) if state in ("bad", "warn") else ()
    if steps.adjusted:
        status, days = "bad", steps.days
        text = msg("你导入的价格在除权日没有下跌（{days}），像是复权价，不是当时的成交价：那样分红和拆股会算两遍。还没有和下载的价格比过，不能确定；联网更新一次就会比。",
                   days=list_days(steps.days))
    elif state == "bad":
        status, other = "bad", found.far > ANOTHER_STOCK * found.compared
        text = msg("你导入的价格和下载的不是一回事：两边都有的 {count} 天里，{far} 天相差超过 1%，{example}。", count=found.compared, far=found.far, example=difference(found))
        if other:
            text = msg("多半是另一只股票的文件，或者单位不对。{text}", text=text)
        detail.update(other_stock=other, advice="download" if other else None)
    elif state == "warn" and found.far:
        status = "warn"
        text = msg("你导入的价格有 {far} 天和下载的相差超过 1%，{example}。用的是你导入的。", far=found.far, example=difference(found))
    elif state == "warn":
        status = "warn"
        text = msg("两边都有的 {count} 天里，你导入的收盘价有 {off} 天和下载的不同，都没有超过 1%，{example}。用的是你导入的。", count=found.compared,
                   off=len(found.differences), example=difference(found))
    elif state == "ok":
        whole = found.compared >= ENOUGH * int((bars["volume"] > 0).sum())
        status = "ok" if whole else "unknown"
        text = msg("你导入的 {count} 天没有被改动；和{source}两边都有的 {both} 天，收盘价一致。", count=len(bars), source=label(found.source), both=found.compared)
        text = text if whole else msg("{text}别的日子没有核对过。", text=text)
    else:
        status = "unknown"
        text = msg("你导入的 {count} 天还没有和下载的价格比过，联网更新一次就会比。", count=len(bars))
    if status == "bad" and keep == KEEP:
        status, text = "warn", msg("{text}你选了只用导入的，不再下载。", text=text)
    elif status == "bad":
        detail["choose"] = True
        text = msg("{text}建议换成下载的；确定自己的文件没有错，才用导入的。", text=text) if detail["advice"] else msg("{text}请选一份：用导入的，还是换成下载的。", text=text)
    elif keep == KEEP:
        text = msg("{text}你选了只用导入的，不再下载。", text=text)
    return DataCheck(ID, status, TITLE, text, count=len(days), dates=days[:DATES_SHOWN], detail=detail)
