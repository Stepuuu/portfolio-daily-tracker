"""When a result may be called "ahead": the one answer for the title of a run, the verdict of a search and every row of a list (DECISIONS 41).

    speaks_against(...) -> None: ahead; else the first of these words that is true

    "trades"    fewer than ``few`` finished trades
    "unknown"   there is nothing to compare with
    "same"      not more than the same exposure held every day
    "loss"      it lost money
    "hold"      not more than always holding, or than the price by itself where that could not buy enough (DECISIONS 18)
    "days"      so many dates stand in the code that it can have been written from the chart (DECISIONS 45)
    "range"     the range of its Sharpe ratio reaches 0
    "chance"    the chance that it beats the same exposure at all, after the luck of the best of all tries, is below SURE

What else has to be known first, that the books agree and that the look-ahead test found nothing, is asked where the checks are (trust.py)."""
from __future__ import annotations

from typing import Optional, Tuple

from core.texts import msg

FEW_TRADES = 10
SURE = 0.95
#: Two returns less than this apart (0.05 points, less than is shown) are the same.
EQUAL = 0.0005
#: So many dates written into the code: more than a rule for a season or a crisis needs.
MANY_DAYS = 6


def speaks_against(*, trades: Optional[int], total: Optional[float], hold: Optional[float], same: Optional[float],
                   around: Optional[Tuple[float, float]], chance: Optional[float], typed: int = 0, few: int = FEW_TRADES) -> Optional[str]:
    """``trades``: finished ones; ``total``, ``hold``, ``same``: returns of the method, of holding and of the same exposure over the same days;
    ``around``: the range of the yearly Sharpe ratio (robust.sharpe_range); ``chance``: robust.chance_of; ``typed``: dates in the code;
    ``few``: fewer say nothing. For several stocks in one account decisions that traded are counted, and fewer are enough (portfolio/trust.py)."""
    if (trades or 0) < few:
        return "trades"
    if total is None or hold is None or same is None:
        return "unknown"
    if total - same < EQUAL:
        return "same"
    if total <= 0:
        return "loss"
    if total - hold < EQUAL:
        return "hold"
    if typed >= MANY_DAYS:
        return "days"
    if around is None or around[0] <= 0:
        return "range"
    return "chance" if chance is None or chance < SURE else None


def range_text(around: Optional[Tuple[float, float]]) -> str:
    """Why the earnings may be luck although the figure is high, a half sentence."""
    if around is None:
        return msg("时间太短，算不出夏普的范围，分不清是不是运气")
    return msg("夏普大约在 {low} 到 {high} 之间，分不清是不是运气", low=f"{around[0]:.1f}", high=f"{around[1]:.1f}")


def days_text(count: int) -> str:
    """Why dates in the code take the worth from a result, a half sentence."""
    return msg("代码里写了 {count} 个日期，如果是看着走势图挑的，这个结果说明不了什么", count=count)
