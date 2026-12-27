"""参数搜索的排名和结论: 哪组参数在训练期排第一, 剩下的数据和运气说明了什么.

    summarise(rows, train, test, metric, tries=None) -> 一个标的的结果, 按训练期排好
    said(reason, ...)                                -> 一句话: 为什么还不能说领先, 或者领先
    verdict(best, hold, rank, count, luck=None)      -> {code, text, closed_trades, ...}
    walk_forward(active, choose, test)               -> 滚动挑选: 前一段挑, 后一段用, 接成一条
    active_returns(curve, same)                      -> 每天比同样仓位的持有多赚多少 (measures.Curve)

A search always finds something: among enough settings one looks good by chance, and in a rising stock every method that holds
shares does. "ahead" is therefore said only when both are ruled out, by the same conditions as in the title of a run (analyzer/ahead.py):

    active return = the setting's return - the return of the stock held every day for the setting's average share
    (a) over the whole range: the deflated Sharpe ratio of the active returns is at least 0.95 (robust.chance_of), which is what is left after
        the luck of the best of all tries, those of this grid, what was tried before on the same stock and dates, and the other stocks;
        and the range of the setting's own Sharpe ratio lies above 0
    (b) in the test part the setting earned more than the same exposure and more than holding there, and it did not lose money

Needs per row ``active`` (one value per session, training and test part together), ``around`` (robust.sharpe_range over the same days) and
``test["same_exposure_return"]``. Without them, as in a search that kept no daily returns, nothing can be said about luck and the
verdict is never "ahead".

Codes: ahead, no_evidence, behind, few_trades, no_trades, unknown; without daily returns also unstable."""
from __future__ import annotations

from typing import Any, Dict, List, Mapping, NamedTuple, Optional, Sequence, Tuple

import numpy as np

from backtesting.analyzer import measures, robust
from backtesting.analyzer.ahead import FEW_TRADES, days_text, range_text, speaks_against
from core.texts import msg

FEW_TEST_TRADES = 5            # fewer closed out-of-sample trades say nothing about the parameters
FEW_TRAIN_TRADES = 5           # and a pick that rests on fewer closed trades is picked by luck
FEW_SETTINGS = 5               # fewer: the spread of their Sharpe ratios is not known, that of chance is taken


class Luck(NamedTuple):
    """What the daily active returns of a grid say about its best row."""
    chance: Optional[float]                      # deflated Sharpe ratio, 0..1; None: it cannot be worked out
    tries: int                                   # different settings on this stock
    sharpe: Optional[float]                      # yearly, of the active returns
    stocks: int = 0                              # others on which the same setting was tried


def active_returns(curve: Any, same: Any) -> List[float]:
    """Per session the return of a run less that of the same exposure (both measures.Curve of the same dates)."""
    if curve.dates != same.dates:
        raise ValueError("the two curves have different days")
    return (curve.returns - same.returns).tolist()


def luck_of(rows: Sequence[Mapping[str, Any]], best: Mapping[str, Any], tries: Optional[int] = None, stocks: int = 0,
            spread: Optional[float] = None) -> Optional[Luck]:
    """``tries``: distinct settings tried on this stock and overlapping dates, this grid included; never fewer than its rows. ``stocks``: how
    many others the setting was tried on, which are tries too. ``spread``: of the results of all of them; None: that of this grid. None
    without daily returns."""
    if any(row.get("active") is None for row in rows) or not rows:
        return None
    if spread is None:
        ratios = [robust.daily_sharpe(row["active"]) for row in rows]
        known = [value for value in ratios if value is not None]
        spread = float(np.var(known, ddof=1)) * (len(best["active"]) - 1) if len(known) >= FEW_SETTINGS else None
    count = max(tries or 0, len(rows))
    return Luck(robust.chance_of(best["active"], count + stocks, spread), count, robust.yearly_sharpe(best["active"]), stocks)


def tried_text(tries: int, stocks: int) -> str:
    """Among how many it was chosen, a half sentence."""
    return msg("试了 {tries} 组，这一组还在另外 {stocks} 只股票上试过", tries=tries, stocks=stocks) if stocks else msg("试了 {tries} 组", tries=tries)


def _ranked(rows: List[Dict[str, Any]], part: str, metric: str) -> List[int]:
    """Row indices, best first; an undefined figure ranks last. Ties keep the grid's order.

    In the training part a combination that never traded comes after all the others: its return of zero is no result,
    and it would otherwise be picked wherever the ones that did trade lost money."""
    def key(index):
        value = rows[index][part][metric]
        idle = part == "train" and not rows[index][part]["fills"]
        return (idle, value is None, -(value if value is not None else 0.0))
    return sorted(range(len(rows)), key=key)


def in_training(rows: List[Dict[str, Any]], metric: str) -> Tuple[List[int], str]:
    """(the row indices as the training part ranks them, the metric that did it: the total return where no row has the one asked for)."""
    used = "total_return" if all(row["train"][metric] is None for row in rows) else metric
    return _ranked(rows, "train", used), used


def _percent(value: Optional[float]) -> str:
    return msg("不可用") if value is None else f"{value * 100:+.1f}%"


def _whole_percent(value: float) -> str:
    """0.947 is not shown as 95 %: it did not reach it."""
    return f"{int(value * 100)}%"


#: What a verdict is called, by what speaks against "ahead" (ahead.speaks_against).
CODES = {None: "ahead", "trades": "few_trades", "unknown": "unknown", "same": "behind", "loss": "no_evidence", "hold": "no_evidence", "days": "no_evidence",
         "range": "no_evidence", "chance": "no_evidence"}


def said(reason: Optional[str], compared: str, *, trades: int, around, chance: Optional[float], typed: int, tried: str, price: Optional[str], picked: bool) -> str:
    """The sentence of a verdict. ``compared``: the figures, without a full stop; ``tried``: among how many (tried_text); ``picked``: the setting was
    chosen by a search, which looked at it on days that it did not choose on; ``price``: compared with the price by itself, which is called so
    (measures.price_label); None: with always holding."""
    if reason == "trades":
        return msg("整段时间只完成 {trades} 笔交易（少于 {few} 笔），看不出这组参数好不好。{compared}。", trades=trades, few=FEW_TRADES, compared=compared) if picked else \
            msg("只完成 {trades} 笔交易（少于 {few} 笔），看不出好坏。{compared}。", trades=trades, few=FEW_TRADES, compared=compared)
    if reason == "unknown":
        return msg("样本外缺少可比较的收益，无法判断。") if picked else msg("缺少可比较的收益，无法判断。")
    if reason == "same":
        return msg("{compared}，没有跑赢同样仓位的持有。", compared=compared)
    if reason == "loss":
        return msg("{compared}：亏得比同样仓位的持有少，但还是亏了钱，不能算更好。", compared=compared)
    if reason == "hold":
        return msg("{compared}：比同样仓位的持有好，但没有跑赢{price}，不能算领先。", compared=compared, price=price) if price else \
            msg("{compared}：比同样仓位的持有好，但没有跑赢一直持有，不能算领先。", compared=compared)
    if reason in ("days", "range"):
        return msg("{compared}。数字更高，但{why}。", compared=compared, why=days_text(typed) if reason == "days" else range_text(around))
    if chance is None:
        return msg("{compared}。数字更高，但算不出比同样仓位好的把握，分不清是不是运气。", compared=compared)
    sure = _whole_percent(chance)
    if reason == "chance":
        return msg("没有证据说明它比同样仓位的持有更好：{tried}，扣除碰巧挑中的成分后，把握是 {chance}，要到 95% 才算数。{compared}。", tried=tried, chance=sure,
                   compared=compared) if picked else \
            msg("{compared}。数字更高，但{among}，扣除碰巧的成分后把握是 {chance}，要到 95% 才算数。", compared=compared, among=tried, chance=sure)
    return msg("{compared}。{tried}，扣除碰巧挑中的成分后，它比同样仓位的持有更好的把握是 {chance}；这只是一段历史，不代表以后也会这样。", compared=compared, tried=tried,
               chance=sure) if picked else \
        msg("{compared}。{among}，扣除碰巧的成分后，它比同样仓位的持有更好的把握是 {chance}；这只是一段历史，不代表以后也会这样。", compared=compared, among=tried, chance=sure)


def verdict(best: Dict[str, Any], hold: Optional[float], rank: int, count: int, luck: Optional[Luck] = None, price: Optional[str] = None,
            typed: int = 0) -> Dict[str, Any]:
    """What the data says about the parameters picked on the training part: {code, text, closed_trades}, with ``luck`` also
    {deflated_sharpe, tries, other_stocks, same_exposure_return}. ``price``: ``hold`` is the price by itself, called so, because always holding
    could not buy enough (DECISIONS 18). ``typed``: dates written into own code."""
    test, train = best["test"], best.get("train")
    same = test.get("same_exposure_return")

    def says(code: str, text: str) -> Dict[str, Any]:
        out = {"code": code, "text": text, "closed_trades": test["closed_trades"]}
        if luck is not None:
            out.update(deflated_sharpe=None if luck.chance is None else round(luck.chance, 4), tries=luck.tries, other_stocks=luck.stocks,
                       same_exposure_return=same)
        return out

    if train is not None and not train["fills"]:
        return says("unknown", msg("训练期没有一组参数交易过，挑不出参数：排第一只是因为在搜索范围里列在最前，样本外的结果也说明不了它好不好。"))
    if luck is not None and same is not None:
        return _against_luck(best, hold, luck, says, price, typed)
    out = _out_of_sample(test, hold, rank, count, says, price)
    if train is not None and train["closed_trades"] < FEW_TRAIN_TRADES:
        out["text"] += msg("另外，它在训练期只完成 {trades} 笔交易（少于 {few} 笔），排到第一本身就可能是碰巧。",
                           trades=train["closed_trades"], few=FEW_TRAIN_TRADES)
    return out


def _against_luck(best: Dict[str, Any], hold: Optional[float], luck: Luck, says, price: Optional[str] = None, typed: int = 0) -> Dict[str, Any]:
    test, same = best["test"], best["test"]["same_exposure_return"]
    if not test["fills"]:
        return says("no_trades", msg("样本外一次都没有交易，无法检验这组参数。"))
    if luck.chance is None:
        return says("unknown", said("unknown", "", trades=0, around=None, chance=None, typed=0, tried="", price=price, picked=True))
    figures = {"own": _percent(test["total_return"]), "same": _percent(same), "hold": _percent(hold)}
    compared = msg("样本外收益 {own}，每天保持同样仓位是 {same}，{price}是 {hold}", price=price, **figures) if price else \
        msg("样本外收益 {own}，每天保持同样仓位是 {same}，一直持有是 {hold}", **figures)
    trades, around = test["closed_trades"] + (best.get("train") or {}).get("closed_trades", 0), best.get("around")
    reason = speaks_against(trades=trades, total=test["total_return"], hold=hold, same=same, around=around, chance=luck.chance, typed=typed)
    return says(CODES[reason], said(reason, compared, trades=trades, around=around, chance=luck.chance, typed=typed, tried=tried_text(luck.tries, luck.stocks),
                                    price=price, picked=True))


def _out_of_sample(test: Dict[str, Any], hold: Optional[float], rank: int, count: int, says, price: Optional[str] = None) -> Dict[str, Any]:
    """The verdict of a search that kept no daily returns: it can find against a setting, not for it."""
    trades = test["closed_trades"]
    if not test["fills"]:
        return says("no_trades", msg("样本外一次都没有交易，无法检验这组参数。"))
    if hold is None or test["total_return"] is None:
        return says("unknown", msg("样本外缺少可比较的收益，无法判断。"))
    figures = {"own": _percent(test["total_return"]), "hold": _percent(hold)}
    compared = msg("样本外收益 {own}，同期{price} {hold}", price=price, **figures) if price else msg("样本外收益 {own}，同期一直持有 {hold}", **figures)
    if trades < FEW_TEST_TRADES:
        done = msg("样本外只完成 {trades} 笔交易（少于 {few} 笔）", trades=trades, few=FEW_TEST_TRADES) if trades \
            else msg("样本外买入后到最后还没有卖出，没有一笔完整交易")
        return says("few_trades", msg("{done}，结果多半是运气，说明不了这组参数好不好。{compared}。", done=done,
                                      compared=compared))
    if count >= 4 and rank > count / 2:
        return says("unstable", msg("{compared}；训练期第一的参数在样本外只排第 {rank}/{count}，很可能是碰巧挑中的。",
                                    compared=compared, rank=rank, count=count))
    if test["total_return"] <= hold:
        return says("behind", msg("{compared}，没有跑赢{price}。", compared=compared, price=price) if price else msg("{compared}，没有跑赢一直持有。", compared=compared))
    return says("unknown", msg("{compared}，数字更高，但没有扣除碰巧挑中的成分，还不能算证据。", compared=compared))


def summarise(rows: List[Dict[str, Any]], train: Dict[str, Any], test: Dict[str, Any], metric: str, tries: Optional[int] = None,
              stocks: int = 0, spread: Optional[float] = None, typed: int = 0, dividends: bool = True) -> Dict[str, Any]:
    """The rows ranked on the training part and the verdict on the first (``tries``, ``stocks`` and ``spread`` as in luck_of, ``typed`` as in
    verdict; ``dividends``: known, as in measures.price_label). The daily returns and the range of the Sharpe ratio stay out of the answer."""
    order, used = in_training(rows, metric)
    test_rank = {index: place for place, index in enumerate(_ranked(rows, "test", used), 1)}
    ordered = [{**rows[index], "train_rank": place, "test_rank": test_rank[index]}
               for place, index in enumerate(order, 1)]
    best = ordered[0]
    judged = verdict(best, test["hold_return"], best["test_rank"], len(ordered), luck_of(ordered, best, tries, stocks, spread),
                     price=measures.price_label(dividends) if test.get("hold_note") is not None else None, typed=typed)
    return {"train": train, "test": test, "metric_used": used,
            "rows": [{name: value for name, value in row.items() if name not in ("active", "around")} for row in ordered], "verdict": judged}


# ------------------------------------------------------------------ #
#  Rolling choice
# ------------------------------------------------------------------ #

def walk_forward(active: Sequence[Sequence[float]], choose: int = 504, test: int = 126) -> Dict[str, Any]:
    """Chooses again and again as one would have done: the setting with the best Sharpe ratio on the last ``choose`` sessions is used
    for the next ``test``, and the used parts are joined. {returns, picks: [{first, last, index}]} with positions in the input rows
    (``active``: one row of daily returns per setting; plain returns work too). Empty when there is less than one round.

    The joined line was never chosen on, so no correction for the number of settings is needed on it, only for what else was tried."""
    table = np.asarray(active, dtype=float)
    sessions = table.shape[1] if table.ndim == 2 else 0
    returns: List[float] = []
    picks: List[Dict[str, int]] = []
    for begin in range(choose, sessions, test):
        end = min(begin + test, sessions)
        ratios = [robust.daily_sharpe(row[begin - choose:begin]) for row in table]
        best = max(range(len(ratios)), key=lambda at: -np.inf if ratios[at] is None else ratios[at])
        returns += table[best, begin:end].tolist()
        picks.append({"first": begin, "last": end - 1, "index": int(best)})
    return {"returns": returns, "picks": picks}
