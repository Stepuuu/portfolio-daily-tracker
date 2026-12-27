"""What was checked about a result, in fixed words: the trust panel of the result page.

``build_trust`` puts the answers of the checks together: the data layer's checks, the referee, the look-ahead dates, the second run,
the number of trades, an unseen period, the number of tries. It decides nothing itself: every sentence says what was done and what came
out of it. The words are those of the pages contract (review-pages.md, part 10); a passed check proves only that nothing was found.

Status of a check: ok, warn, bad, unknown (tried, could not tell), skipped (not made, the text says why), running. The verdict is bad when any
is bad, else running when any is, else warn when one of DOUBTS is warn or unknown (not PARTLY), else ok. Few trades, many tries or a part of the time on which it
did not win are no doubt about the figures: the title and the checks themselves say them."""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Mapping, NamedTuple, Optional, Sequence, Tuple

from backtesting.analyzer import measures
from backtesting.analyzer.ahead import EQUAL, FEW_TRADES, MANY_DAYS, SURE, days_text, range_text, speaks_against
from backtesting.analyzer.caveats import REASON_TEXT, money_fund_note
from backtesting.analyzer.referee import BOOKS, RULES, RefereeReport
from core.texts import msg

IDS = ("data", "books", "rules", "lookahead", "repeat", "sample", "out_of_sample", "tries")
TITLES = {
    "data": msg("数据"), "books": msg("账目"), "rules": msg("成交"), "lookahead": msg("未来数据"), "repeat": msg("可重复"),
    "sample": msg("笔数"), "out_of_sample": msg("样本外"), "tries": msg("试了几次"),
}
ROUGH_TRADES = 30
#: The one title that speaks for a method; ahead.speaks_against has its conditions.
LEADS = msg("这段历史里领先")
#: The checks that can make the figures themselves doubtful (DECISIONS 64).
DOUBTS = ("data", "books", "rules", "lookahead", "repeat")
#: ``remark`` of a look-ahead check that is no more than a remark: the code asks the calendar, or it has dates of its own; of ``tries``: many.
#: ROUNDING: orders change with the level of adjusted prices by what rounding to a cent makes of them. PARTLY, of ``data``: a part of the days was compared,
#: nothing was wrong with it, and nobody has the rest.
CALENDAR, TYPED, MANY, ROUNDING, PARTLY = "calendar", "typed_days", "many_tries", "rounding", "partly"
#: The part of the days that was compared with a second source from which on the rest is no doubt, when nobody has it.
FAIR_PART = 0.5
#: The checks of the data layer that must have an answer before the prices can be called in order.
ESSENTIAL = ("sessions", "moves", "events", "second_source")
MANY_TRIES, MANY_ELSEWHERE = 4, 5
MOST_EVIDENCE = 20
#: Problems with what is said about an order that rightly did not fill: no fill and no amount depends on them.
LABELS = ("wrong_reason", "status")


class LookAhead(NamedTuple):
    """How far the look-ahead test is. ``changed``: (date, rows of lookahead.compare_orders or compare_positions)."""
    total: int
    done: int
    changed: Sequence[Tuple[str, Sequence[Mapping[str, Any]]]] = ()
    finished: bool = True                                  # False: still running; stopped with less than total: no answer
    whole: bool = True                                     # everything was tested, not only the dates
    days: int = 0                                          # so many days were the last one known for what the code works out at once
    times: Optional[float] = None                          # by what all adjusted prices were multiplied; None: that was not needed
    level: Sequence[Mapping[str, Any]] = ()                # the orders that this changed (lookahead.compare_sides)
    few: bool = False                                      # these are only a few of many, or only what rounding to a cent makes of them
    rounding: bool = False                                 # the latter (lookahead.only_rounding)
    columns: Sequence[str] = ()                            # dates on which an own column changed, though no order did
    calendar: Sequence[str] = ()                           # dates on which something changed only when all later days were gone, not with other prices


class Unseen(NamedTuple):
    """The part of the time a choice was not made on, and the returns there. ``chosen`` False: a search looked at this setting there too, but it
    was not the one its first part had picked, so that part proves nothing for it."""
    span: str
    own: Optional[float]
    same: Optional[float]
    chosen: bool = True


def _number(value: Any) -> str:
    """A price or a number of shares as people write it."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return str(value)
    if float(value).is_integer():
        return f"{value:,.0f}"
    text = f"{value:,.4f}".rstrip("0")
    return text + "0" if text[-2] == "." else text


def _money(value: float, sign: str) -> str:
    return f"{sign}{value:,.2f}"


#: What a problem with a fill says, by the referee's code: (what the record has, what the referee found) -> text.
_RULE_TEXT = {
    "outside_day": lambda got, expected: msg("成交价 {got} 不在当天最低价和最高价之间", got=got),
    "beyond_limit": lambda got, expected: msg("成交价 {got} 超出当天的涨跌停价", got=got),
    "limit_closed": lambda got, expected: msg("当天一直封在涨跌停价，不可能成交"),
    "halt": lambda got, expected: msg("当天停牌，不可能成交"),
    "t_plus_one": lambda got, expected: msg("卖出了当天买入的股票"),
    "lot": lambda got, expected: msg("{got} 股不符合整手规则", got=got),
    "tick": lambda got, expected: msg("成交价 {got} 不在报价单位上", got=got),
    "volume": lambda got, expected: msg("成交 {got} 股，超过当天成交量允许的 {expected} 股", got=got, expected=expected),
    "oversold": lambda got, expected: msg("卖出 {got} 股，但只持有 {expected} 股", got=got, expected=expected),
    "overspent": lambda got, expected: msg("买入花的钱超过当时的现金"),
    "too_early": lambda got, expected: msg("下单当天或更早就成交了"),
    "dead_order": lambda got, expected: msg("已经失效的委托又成交了"),
    "missed_fill": lambda got, expected: msg("委托到了价却没有成交"),
    "not_reached": lambda got, expected: msg("没有到价，委托却成交了"),
    "price": lambda got, expected: msg("成交价是 {got}，按规则应该是 {expected}", got=got, expected=expected),
    "quantity": lambda got, expected: msg("成交 {got} 股，按规则应该是 {expected} 股", got=got, expected=expected),
    "signal_missing": lambda got, expected: msg("条件满足了，却没有下单"),
    "signal_extra": lambda got, expected: msg("条件没有满足，却下了单"),
    "signal_size": lambda got, expected: msg("下单 {got} 股，按规则应该是 {expected} 股", got=got, expected=expected),
    "sequence": lambda got, expected: msg("同一个开盘的几笔成交，先后次序和规则不一样（先卖后买）"),
    "side": lambda got, expected: msg("成交的方向和委托的不一样"),
    "phase": lambda got, expected: msg("开盘成交还是盘中成交，和按当天行情算出来的不一样"),
    "basis": lambda got, expected: msg("算滑点以前的价格是 {got}，按规则应该是 {expected}", got=got, expected=expected),
    "fill_reason": lambda got, expected: msg("记下的卖出原因和委托的不一样"),
    "ambiguous": lambda got, expected: msg("止损和止盈同一天都到了价，先后没有按规则算"),
}
_LABEL_TEXT = {
    **REASON_TEXT, "filled": msg("全部成交"), "partial": msg("部分成交"), "expired": msg("过期"), "cancelled": msg("撤销"), "rejected": msg("被拒"),
    "open_at_end": msg("到最后还在等"),
}
#: What the two programs disagree about, by the referee's code.
_BOOK_NAMES = {
    "cash": msg("现金"), "receivable": msg("还没到账的分红"), "total": msg("净值"), "shares": msg("持股"), "mark": msg("持股的估值价格"),
    "fees": msg("费用"), "dividend_tax": msg("股息税"), "interest": msg("利息"), "final_value": msg("期末净值"), "event": msg("分红和拆股"),
    "event_missing": msg("分红和拆股"), "event_extra": msg("分红和拆股"), "end_valuation": msg("期末估值"), "end_mark": msg("期末估值"),
    "stale": msg("停牌天数"), "sessions": msg("交易日"),
}
_MONEY_CODES = {"cash", "receivable", "total", "fees", "dividend_tax", "interest", "final_value"}
#: What the referee left open, by its code, and the check it belongs to.
_OPEN_TEXT = {
    "cash_rates": ("books", msg("没有这个币种的利率表，利息没有核对。")),
    "reverse_split_lots": ("books", msg("分几次买入后遇到合股，股息税没有核对。")),
    "currencies": ("books", msg("账户里有几种货币，没有核对。")),
    "limit_doubted": ("rules", msg("有的交易日价格超出了按规则算出的涨跌停价，那几天的涨跌停没有核对。")),
    "cancelled_when": ("rules", msg("有的撤单没有写明日期，没有核对。")),
    "hk_fund_tick": ("rules", msg("港股基金的报价单位没有核对。")),
    "rules_not_read": ("rules", msg("买卖条件没有用另一套程序重算。")),
}


def referee_codes() -> Tuple[str, ...]:
    return (*BOOKS, *RULES)


def rule_text(problem: Mapping[str, Any]) -> str:
    """One problem of the referee with a fill or an order, in words, without a full stop."""
    expected = problem["expected"]
    if isinstance(expected, dict):
        expected = expected.get("quantity")
    text = _RULE_TEXT.get(problem["code"])
    return text(_number(problem["got"]), _number(expected)) if text else msg("和另一套程序算出的不一样（{code}）", code=problem["code"])


# ------------------------------------------------------------------ #
#  The checks
# ------------------------------------------------------------------ #

def _check(name: str, status: str, text: str, evidence: Iterable[Tuple[Optional[str], str]] = ()) -> Dict[str, Any]:
    return {"id": name, "status": status, "title": TITLES[name], "text": text,
            "evidence": [{"date": day, "text": said} for day, said in list(evidence)[:MOST_EVIDENCE]]}


def _unfinished(name: str) -> Dict[str, Any]:
    return _check(name, "unknown", msg("检查没有做完，没有结论。"))


def data_check(checks: Sequence[Any], days: int, events: int, halted: int = 0, announced: bool = False) -> Dict[str, Any]:
    """From the data layer's checks (contracts.DataCheck): the worst of them speaks. ``halted``: how many of the ``days`` had no trade; that is no
    doubt when two sources say so. ``announced``: some event stands in a notice of the company instead of at two sources."""
    rows = [check if isinstance(check, Mapping) else check.to_dict() for check in checks]
    rows.sort(key=lambda row: money_fund_note([row]) is None)               # of several doubts this one explains the figure
    by_status = {status: [row for row in rows if row["status"] == status] for status in ("bad", "warn", "unknown", "ok")}
    evidence = [(row["dates"][0] if row["dates"] else None, row["text"]) for status in ("bad", "warn", "unknown") for row in by_status[status]]
    count = lambda found: sum(max(row["count"], 1) for row in found)                                # noqa: E731
    if by_status["bad"]:
        lacking = [row for row in by_status["bad"] if row["id"] == "sessions"]
        if lacking:
            return _check("data", "bad", msg("缺 {count} 个交易日的行情，结果不能用。", count=count(lacking)), evidence)
        return _check("data", "bad", msg("行情有 {count} 处错误，结果不能用：{first}", count=count(by_status["bad"]), first=by_status["bad"][0]["text"]),
                      evidence)
    if by_status["warn"]:
        found, first = count(by_status["warn"]), by_status["warn"][0]["text"]
        said = msg("行情有 {count} 处疑问，数字可能受影响：{first}", count=found, first=first) if first.endswith("。") else \
            msg("行情有 {count} 处疑问，数字可能受影响：{first}。", count=found, first=first)
        return _check("data", "warn", said, evidence)
    fine = {row["id"] for row in by_status["ok"]}
    if not fine.issuperset(ESSENTIAL):
        one_source = not rows or fine.issuperset(set(ESSENTIAL) - {"second_source"})
        part = next((row for row in by_status["unknown"] if (row.get("detail") or {}).get("partly")), None)       # some days were compared: it says how many
        partly = part and part["text"]
        first = partly or (msg("行情只有一个来源，没有核对过。") if one_source or not by_status["unknown"] else by_status["unknown"][0]["text"])
        return {**_check("data", "unknown", first, evidence), **({"remark": PARTLY} if part and one_source and _as_far_as_it_goes(part["detail"]) else {})}
    there = msg("{days} 个交易日里 {halted} 天停牌（两处来源都没有成交），其余都有行情；", days=days, halted=halted) if halted else \
        msg("{days} 个交易日都有行情；", days=days)
    seen = next((row.get("detail") or {} for row in by_status["ok"] if row["id"] == "second_source"), {})
    if seen.get("compared") and seen["compared"] < seen.get("days", 0):          # a tick speaks for days nobody could compare: they are counted
        there = msg("{there}其中 {count} 天和第二处来源核对过价格（{first} 到 {last}）；", there=there, count=seen["compared"], first=seen["first"], last=seen["last"])
    if not events:
        return _check("data", "ok", there + msg("这段时间没有分红和拆股。"))
    return _check("data", "ok", there + (msg("{events} 次分红和拆股，每次都有两处来源一致，或者写在公司公告里。", events=events) if announced else
                                         msg("{events} 次分红和拆股，两处来源一致。", events=events)))


def _as_far_as_it_goes(compared: Mapping[str, Any]) -> bool:
    """Whether prices were compared on every day the second source has, and that is a fair part of the time: nothing more can be done about the rest.
    One day of 2,500, or days it was not asked for yet, leave the doubt."""
    return not compared.get("unasked") and compared.get("compared", 0) >= FAIR_PART * compared.get("days", 1)


def books_check(report: Optional[RefereeReport], sign: str = "") -> Dict[str, Any]:
    if report is None:
        return _unfinished("books")
    wrong = report.of(BOOKS)
    if wrong:
        shown = lambda row, value: "-" if value is None else _money(value, sign) if row["code"] in _MONEY_CODES and isinstance(value, (int, float)) \
            else _number(value)                                                                     # noqa: E731
        name = lambda row: _BOOK_NAMES.get(row["code"], row["field"] or row["code"])                # noqa: E731
        evidence = [(row["date"], msg("{what}：{ours} 和 {theirs}", what=name(row), ours=shown(row, row["got"]), theirs=shown(row, row["expected"])))
                    for row in wrong]
        first = next((row for row in wrong if row["code"] == "total"), wrong[0])
        if first["date"] is None or first["code"] not in _BOOK_NAMES:
            return _check("books", "bad", msg("运行的记录和设定或行情对不上（{what}）。结果不能用。", what=first["field"] or first["code"]), evidence)
        return _check("books", "bad", msg("两套程序对不上：{date} 的{what}，一个是 {ours}，一个是 {theirs}。结果不能用。", date=first["date"], what=name(first),
                                          ours=shown(first, first["got"]), theirs=shown(first, first["expected"])), evidence)
    done = msg("用另一套程序重算了 {days} 天的现金、持股和净值，最大相差 {max}。", days=report.compared_days, max=_money(report.max_difference, sign))
    return _with_open("books", done, report)


#: What a fill is held to besides the prices of its day, by market.
_KEPT_RULES = {
    "CN": msg("也符合当天的涨跌停、停牌、T+1 和整手规则"), "HK": msg("也符合停牌、每手股数和报价单位的规则"), "US": msg("也符合停牌和成交量的限制"),
}
#: The same when the person typed another number of shares for a lot.
_KEPT_BUT_LOT = {
    "CN": msg("也符合当天的涨跌停、停牌和 T+1 规则"), "HK": msg("也符合停牌和报价单位的规则"), "US": msg("也符合停牌和成交量的限制"),
}


class Lot(NamedTuple):
    """The shares of a lot that a person typed, and what the exchange takes: at least ``least`` shares, then in steps of ``step``."""
    typed: int
    least: int
    step: int = 1


def lot_text(lot: Optional[Lot]) -> Optional[str]:
    """What is wrong with a typed lot: orders that the exchange would not have taken. None when there is nothing."""
    if lot is None:
        return None
    if lot.typed < lot.least:
        return msg("交易所规定一手 {least} 股，买得比这少的单子实际上下不了。", least=lot.least)
    if any((times * lot.typed - lot.least) % lot.step for times in (1, 2)):
        return msg("交易所规定买入要是 {step} 股的整数倍，每手 {lot} 股凑出来的单子有的实际上下不了。", step=lot.step, lot=lot.typed)
    return None


def rules_check(report: Optional[RefereeReport], unfilled: int = 0, market: str = "CN", lot: Optional[Lot] = None) -> Dict[str, Any]:
    """``unfilled``: the rows of the page's list of orders that did not fill, or not in full on the day. ``market``: CN, HK or US. ``lot``: the one
    that the person typed; None: that of the exchange was used."""
    if report is None:
        return _unfinished("rules")
    wrong = [problem for problem in report.problems if problem["code"] not in BOOKS]
    if wrong and all(problem["code"] in LABELS for problem in wrong):
        return _check("rules", "warn", msg("{count} 个委托写明的结果和另一套程序的判断不一样；成交和金额都对得上。", count=len(wrong)),
                      [(row["date"], msg("委托 {order} 写的是：{got}", order=row["order_id"] or "-", got=_LABEL_TEXT.get(row["got"], _number(row["got"]))))
                       for row in wrong])
    if wrong:
        first = next((row for row in wrong if row["code"] in _RULE_TEXT), wrong[0])
        return _check("rules", "bad", msg("{date} 的一笔成交不合规则：{what}。结果不能用。", date=first["date"], what=rule_text(first)),
                      [(row["date"], rule_text(row)) for row in wrong])
    if not report.fills:
        done = msg("没有成交。")
    elif lot is None:
        done = msg("{fills} 笔成交都在当天最高价和最低价之间，{rules}。", fills=report.fills, rules=_KEPT_RULES[market])
    else:
        done = msg("{fills} 笔成交都在当天最高价和最低价之间，{rules}；每手按你设的 {lot} 股算。", fills=report.fills, rules=_KEPT_BUT_LOT[market], lot=lot.typed)
    if unfilled:
        done = done + msg("另有 {count} 次想买卖却没有成交，或没有当天全部成交。", count=unfilled)
    check, wrong_lot = _with_open("rules", done, report), lot_text(lot)
    # Fills that the exchange would not have taken: what they earned could not have been earned.
    return check if wrong_lot is None or not report.fills else {**check, "status": "warn", "text": check["text"] + wrong_lot}


def _with_open(name: str, done: str, report: RefereeReport) -> Dict[str, Any]:
    """The text of a passed check, and what the referee could not decide."""
    left = [(row["date"], _OPEN_TEXT[row["code"]][1]) for row in report.unchecked if row["code"] in _OPEN_TEXT and _OPEN_TEXT[row["code"]][0] == name]
    if not left:
        return _check(name, "ok", done)
    return _check(name, "unknown", done + msg("还有没核对到的：{what}", what=left[0][1]), left)


def _order_text(row: Mapping[str, Any], level: bool = False) -> str:
    """An order of the look-ahead test, or a day with another wanted position. ``level``: other prices made the difference, not other days."""
    if "only" not in row:
        return msg("想要的仓位从 {before} 变成 {after}", before=_number(row["before"]), after=_number(row["after"]))
    shares = msg("{count} 股", count=_number(row["quantity"])) if row["quantity"] is not None else msg("全部")
    order = msg("买入{shares}", shares=shares) if row["side"] == "buy" else msg("卖出{shares}", shares=shares)
    if level:
        return msg("原来有这个委托，换了价位就没有了：{order}", order=order) if row["only"] == "before" else msg("原来没有这个委托，换了价位才有：{order}", order=order)
    return msg("原来有这个委托，换掉之后的行情就没有了：{order}", order=order) if row["only"] == "before" else \
        msg("原来没有这个委托，换掉之后的行情才有：{order}", order=order)


#: Why a method that is no Python of the owner is not run again. ``rule``: put together from the listed indicators by a person.
_NOT_AGAIN = {
    ("lookahead", "rule"): msg("规则里只能写当天和以前的数据，所以没有单独再跑。"),
    ("repeat", "rule"): msg("规则里没有随机数，也不看现在几点，所以没有再跑一次。"),
    ("lookahead", "own"): msg("程序自带的方法，这次没有单独再跑；自动测试换掉后面的行情检查过它。"),
    ("repeat", "own"): msg("程序自带的方法，这次没有单独再跑；自动测试跑过两遍检查过它。"),
}


def _not_again(name: str, rule: bool) -> Dict[str, Any]:
    return _check(name, "skipped", _NOT_AGAIN[name, "rule" if rule else "own"])


#: What settles a doubt about the level of adjusted prices: a run on those that were traded (a Fix of the pages contract).
REAL_PRICES = {"label": msg("改用真实价格"), "set": {"adjust": "real"}}


def only_calendar(check: Mapping[str, Any]) -> bool:
    """Whether a look-ahead check that is no plain "ok" found nothing but a question about the calendar."""
    return check.get("remark") == CALENDAR


def _level_text(state: LookAhead, rule: bool) -> str:
    """Why orders that change with the level of forward-adjusted prices make a result unusable."""
    times = _number(round(state.times, 3))
    return msg(
        "把前复权价格全部乘以 {times}（回到开始那天真实的价位）重跑，下单就变了：规则里拿价格和固定的数比，而前复权的价位是后来的拆股和分红算出来的，当时没有人知道。"
        "结果不能用；请把价格改成“真实价格”，或者只比较涨跌幅。", times=times) if rule else msg(
        "把前复权价格全部乘以 {times}（回到开始那天真实的价位）重跑，下单就变了：代码里有固定的价格，或者把价格四舍五入到分、用固定的股数算金额，而前复权的价位是后来的拆股和分红算出来的，当时没有人知道。"
        "结果不能用；请把价格改成“真实价格”，或者只比较涨跌幅。", times=times)


def lookahead_check(state: Optional[LookAhead], *, built_in: bool, repeats: Optional[bool], rule: bool = False, typed: int = 0) -> Dict[str, Any]:
    """``typed``: how many dates stand in the owner's code. For a rule only the level of the prices is asked (``state.times``, ``state.level``)."""
    if built_in:
        if state is None or state.times is None:
            return _not_again("lookahead", rule)
        if not state.finished:
            return _check("lookahead", "running", msg("正在换一个价位重跑，看规则里有没有固定的价格。"))
        if not state.whole:
            return _unfinished("lookahead")
        if state.level and not state.few:
            return {**_check("lookahead", "bad", _level_text(state, rule=True), [(row["date"], _order_text(row, level=True)) for row in state.level]), "fix": REAL_PRICES}
        return _check("lookahead", "ok", msg("把前复权价格全部乘以 {times} 重跑，下单一样；规则里只能写当天和以前的数据，别的没有单独再跑。", times=_number(round(state.times, 3))))
    if repeats is False:
        return _check("lookahead", "skipped", msg("同样的行情两次下单就不一样，看不出有没有用到未来数据。"))
    if state is not None and state.changed:
        day, rows = state.changed[0]
        return _check("lookahead", "bad", msg("换掉 {date} 之后的行情，之前的下单就变了：策略用到了当时还不知道的数据。结果不能用。", date=day),
                      [(row["date"], _order_text(row)) for _, found in state.changed for row in found])
    if state is not None and state.level and not state.few:
        return {**_check("lookahead", "bad", _level_text(state, rule=False), [(row["date"], _order_text(row, level=True)) for row in state.level]), "fix": REAL_PRICES}
    if state is not None and not state.finished:
        return _check("lookahead", "running", msg("正在换掉后面的行情重跑（{done}/{total}）。", done=state.done, total=state.total))
    if state is None or state.done < state.total or not state.done or not state.whole:
        return _unfinished("lookahead")
    if state.columns:
        return _check("lookahead", "warn", msg(
            "换掉 {date} 之后的行情，代码里算的一列数在那天以前就变了，下单没有变：这一列用到了后面的行情。请改成只用当天和以前的。", date=state.columns[0]))
    if state.level:
        return {**({"remark": ROUNDING} if state.rounding else {}), **_check("lookahead", "warn", msg(
            "把前复权价格全部乘以 {times} 重跑，有几次下单变了：代码里有和价位有关的数，例如把价格四舍五入到分。前复权的价位是后来的拆股和分红算出来的；"
            "请把价格改成“真实价格”再看。", times=_number(round(state.times, 3))), [(row["date"], _order_text(row, level=True)) for row in state.level]), "fix": REAL_PRICES}
    done = msg("在 {count} 个日期把之后的行情换成大涨、大跌，再整段删掉，各重跑一次，之前的下单都一样；", count=state.done)
    if state.days:
        done += msg("又把 {days} 天逐一当成最后一天重算，结果也一样；", days=state.days)
    if state.times is not None:
        done += msg("把前复权价格全部乘以 {times} 重跑，下单也一样；", times=_number(round(state.times, 3)))
    # What no rerun can find is said too: this is no promise.
    if typed >= MANY_DAYS:
        return {**_check("lookahead", "warn", done + msg("{why}，这里查不出来。", why=days_text(typed))), "remark": TYPED}
    if state.calendar:
        return {**_check("lookahead", "warn", msg(
            "把 {date} 之后的日子整段删掉，那天以前的下单会变；换成大涨、大跌的行情，下单都不变。所以代码没有用到后来的价格，只是问了下一个交易日是哪天。交易所的日历事先就知道，这个结果可以看。"
            "写成 bars.last_of_month（每月最后一个交易日）、bars.last_of_week 或 bars.first_of_month，这一项就能完全通过。", date=state.calendar[0])), "remark": CALENDAR}
    return _check("lookahead", "ok", done + msg("没有发现用到未来数据。照着走势图写进代码的日期和价格，这里查不出来。"))


def repeat_check(same: Optional[bool], *, built_in: bool, running: bool, changed: Sequence[Mapping[str, Any]] = (), rule: bool = False) -> Dict[str, Any]:
    if built_in:
        return _not_again("repeat", rule)
    if same is None:
        return _check("repeat", "running", msg("正在用同样的行情再跑一次。")) if running else _unfinished("repeat")
    if same:
        return _check("repeat", "ok", msg("同样的行情再跑一次，下单完全一样。"))
    return _check("repeat", "bad", msg("同样的行情再跑一次，下单不一样，可能用了随机数或当前时间。"), [(row["date"], _order_text(row)) for row in changed])


def sample_check(row: Mapping[str, Any], *, single: bool, sold: bool = True, bought: bool = True) -> Dict[str, Any]:
    """``row``: the CoreRow of the strategy; ``single``: the method buys once by design; ``sold``, ``bought``: whether it ever did."""
    if not bought:
        return _check("sample", "warn", msg("这段时间一次都没有买入。"))
    if single:
        return _check("sample", "skipped", msg("一直持有只买一次，不看笔数。"))
    count = row["closed_trades"] or 0
    if not count:
        return _check("sample", "warn", msg("还没有一笔从买入到全部卖出的交易，看不出这个方法好不好。") if sold else
                      msg("一直没有卖出，看不出这个方法的买卖好不好。"))
    if count < FEW_TRADES or row["win_low"] is None:
        return _check("sample", "warn", msg("只完成 {count} 笔交易，看不出这个方法好不好。", count=count))
    low, high = (f"{row[name] * 100:.0f}%" for name in ("win_low", "win_high"))
    if count < ROUGH_TRADES:
        return _check("sample", "warn", msg("只完成 {count} 笔交易，真实胜率大约在 {low} 到 {high} 之间，很粗略。", count=count, low=low, high=high))
    return _check("sample", "ok", msg("完成 {count} 笔交易，真实胜率大约在 {low} 到 {high} 之间。", count=count, low=low, high=high))


def _points(value: float) -> str:
    return f"{abs(value) * 100:.1f}"


def unseen_check(unseen: Optional[Unseen]) -> Dict[str, Any]:
    if unseen is None:
        return _check("out_of_sample", "skipped", msg("没有留出一段没见过的数据来检验。"))
    if not unseen.chosen:
        return _check("out_of_sample", "skipped", msg("搜索留出了 {span} 来检验，但这组参数不是训练期选出的第一名，那一段对它就不算没见过。", span=unseen.span))
    if unseen.own is None or unseen.same is None:
        return _check("out_of_sample", "unknown", msg("搜索留出了 {span} 来检验，但这组参数在那一段没有可比的结果，多半是没有买入。", span=unseen.span))
    ahead = unseen.own - unseen.same
    if ahead > 0:
        return _check("out_of_sample", "ok", msg("在挑选时没见过的 {span} 里，比同样仓位多 {points} 个百分点。", span=unseen.span, points=_points(ahead)))
    return _check("out_of_sample", "warn", msg("在挑选时没见过的 {span} 里，比同样仓位少 {points} 个百分点。", span=unseen.span, points=_points(ahead)))


def tries_check(tries: int, stocks: int = 0, elsewhere: int = 0, single: bool = False) -> Dict[str, Any]:
    """``tries``: on this stock and period, another setting or another stretch of time each; ``stocks``: how many others the setting was tried on;
    ``elsewhere``: tries on other stretches of this stock, which are named and not counted (DECISIONS 63); ``single``: holding, which nobody picks
    for its luck."""
    tries = max(tries, 1)
    here = msg("这只股票的这段时间，第 {count} 次试", count=tries) if tries < MANY_TRIES else \
        msg("这只股票的这段时间，已经试过 {count} 次（换设定、换起止日期都算）", count=tries)
    said = msg("{here}；同样的设定还在另外 {stocks} 只股票上试过。", here=here, stocks=stocks) if stocks else here + msg("。")
    if elsewhere >= MANY_ELSEWHERE:
        said += elsewhere_text(elsewhere)
    if tries + stocks < MANY_TRIES or single:
        return _check("tries", "ok", said)
    # No doubt about the figures: a quiet word of its own (DECISIONS 64).
    return {**_check("tries", "ok", said + msg("试得越多，越容易碰巧挑到好看的。")), "remark": MANY}


def elsewhere_text(count: int) -> str:
    return msg("这只股票在别的时间段还试过 {count} 次。", count=count)


# ------------------------------------------------------------------ #
#  All of it
# ------------------------------------------------------------------ #

def build_trust(*, core: Mapping[str, Optional[Mapping[str, Any]]], bought: bool, data: Sequence[Any] = (), events: int = 0, halted: int = 0,
                report: Optional[RefereeReport] = None, built_in: bool = True, lookahead: Optional[LookAhead] = None,
                repeats: Optional[bool] = None, repeat_changed: Sequence[Mapping[str, Any]] = (), running: Optional[Tuple[int, int]] = None,
                single: bool = False, sold: bool = True, unfilled: int = 0, unseen: Optional[Unseen] = None, tries: int = 1, stocks: int = 0,
                chance: Optional[float] = None, sign: str = "", market: str = "CN", lot: Optional[Lot] = None,
                rule: bool = False, typed: int = 0, announced: bool = False, price: Optional[str] = None, elsewhere: int = 0) -> Dict[str, Any]:
    """The Trust record of the pages contract.

    core            {"strategy", "hold", "same_exposure"}: CoreRows (measures.core_row)
    bought          whether anything was bought at all
    data, events, halted    the data layer's checks, and in the period the number of corporate actions and of sessions without a trade; ``announced``:
                    an event of them was read in a notice of the company
    report          the referee's; None: it did not finish
    built_in        a method of the application: its own tests stand for the look-ahead dates and the second run; with ``rule`` one
                    that a person put together from the listed indicators, which cannot name a later day (but a price: ``lookahead`` then says
                    what the level of the prices did)
    lookahead, repeats, repeat_changed    what is known so far of the reruns of the owner's code; repeats None: not known yet
    running         (done, total) of all later checks while they run; None: nothing runs any more
    single, sold    the method buys once by design (holding, a buy date); a share was sold before the end
    unfilled        how many rows the page's list of orders without a (full) fill has
    unseen          an unseen part of the time
    tries, stocks, chance    what was tried on this stock and period, on how many others this setting was, and robust.chance_of for them: the chance
                    that the method beats the same exposure at all. Without it nothing is called ahead
    sign, market, lot    the currency sign in front of amounts; CN, HK or US; as in rules_check
    typed           how many dates stand in the owner's code
    price           what the stock by itself is called (measures.price_label)
    elsewhere       tries on other stretches of this stock, as in tries_check"""
    still = running is not None
    checks = [
        data_check(data, report.compared_days if report is not None else 0, events, halted, announced), books_check(report, sign),
        rules_check(report, unfilled, market, lot),
        lookahead_check(lookahead if lookahead is not None or not still else LookAhead(running[1], 0, (), False),
                        built_in=built_in, repeats=repeats, rule=rule, typed=typed),
        repeat_check(repeats, built_in=built_in, running=still, changed=repeat_changed, rule=rule),
        sample_check(core["strategy"], single=single, sold=sold, bought=bought), unseen_check(unseen), tries_check(tries, stocks, elsewhere, single)]
    title, text = _sentence(checks, core, bought, single, sold, running, chance, tries, stocks, typed, price or measures.price_label())
    if title == LEADS:
        if unseen is not None and unseen_check(unseen)["status"] == "warn":      # ahead over all of the time, most of which it was chosen on, and not on the rest
            title = msg("后面没有跑赢")
            text += msg("但在挑选时没见过的 {span} 里，比同样仓位少 {points} 个百分点。", span=unseen.span, points=_points(unseen.own - unseen.same))
        text += elsewhere_text(elsewhere) if elsewhere >= MANY_ELSEWHERE else ""
    return _panel(checks, title, text)


def legacy_trust(data: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """For a saved run of an engine before 3: on prices adjusted by the data vendor, and before there was a referee. ``data``: its check
    of the prices, when one was stored."""
    checks = [dict(data) if name == "data" and data is not None else _check(name, "skipped", msg("这是旧版本的结果，没有做过这项检查。")) for name in IDS]
    out = _panel(checks, msg("旧算法，收益不可靠"), msg("当时用的是数据商改过的价格，分红没有算对。请重新运行。"))
    return {**out, "verdict": "bad"}


def _panel(checks: List[Dict[str, Any]], title: str, text: str) -> Dict[str, Any]:
    states = [check["status"] for check in checks]
    verdict = "bad" if "bad" in states else "running" if "running" in states else \
        "warn" if any(check["status"] in ("warn", "unknown") and check.get("remark") != PARTLY for check in checks if check["id"] in DOUBTS) else "ok"
    done = sum(state in ("ok", "warn", "bad") for state in states)
    return {"verdict": verdict, "title": title, "reason": text, "text": text + msg("做了 {done} 项检查，{open} 项没有做。", done=done, open=len(states) - done),
            "checks": checks}


def _against(value: float, more: str, less: str, equal: str) -> str:
    """The half sentence for a difference: ``more`` and ``less`` take ``points``."""
    return equal if abs(value) < EQUAL else (more if value > 0 else less).format(points=_points(value))


def _halves(ahead: Optional[float], over: Optional[float], share: Optional[float], price: Optional[str] = None) -> str:
    """Against holding and against holding the same average amount: always both, in one sentence without its end.

    ``ahead``, ``over``: the differences in total return, None when there is nothing to compare with; ``share``: the average part invested;
    ``price``: ``ahead`` is against the price by itself, called so, because always holding could not buy enough (DECISIONS 18)."""
    points = None if ahead is None else _points(ahead)
    words = (msg("比{price}多 {points} 个百分点", price=price, points=points), msg("比{price}少 {points} 个百分点", price=price, points=points),
             msg("和{price}一样", price=price)) if price else \
        (msg("比一直持有多 {points} 个百分点", points=points), msg("比一直持有少 {points} 个百分点", points=points), msg("和一直持有一样"))
    hold = None if ahead is None else words[2] if abs(ahead) < EQUAL else words[0] if ahead > 0 else words[1]
    if over is None:
        return hold or msg("没有可以比较的持有")
    average = msg("同样仓位") if share is None else msg("同样仓位（平均 {share}）", share=f"{share * 100:.0f}%")
    if hold is None:
        turned = False
    else:
        turned = (ahead >= EQUAL) != (over >= EQUAL)
    same = msg("比{average}多 {points} 个百分点", average=average, points=_points(over)) if over >= EQUAL else \
        msg("比{average}少 {points} 个百分点", average=average, points=_points(over)) if over <= -EQUAL else msg("和{average}一样", average=average)
    return same if hold is None else msg("{hold}，但{same}", hold=hold, same=same) if turned else msg("{hold}，{same}", hold=hold, same=same)


def _lucky(chance: Optional[float], tries: int, stocks: int) -> Optional[str]:
    """Why a lead over the same exposure may be luck, a half sentence; None when the chance that it is real, after the luck of the best of all
    tries, reaches SURE."""
    if chance is None:
        return msg("算不出比同样仓位好的把握，分不清是不是运气")
    if chance >= SURE:
        return None
    sure = f"{int(chance * 100)}%"               # 0.947 is not shown as 95 %: it did not reach it
    if tries + stocks <= 1:
        return msg("比同样仓位好的把握是 {chance}，要到 95% 才算数", chance=sure)
    among = msg("试过 {tries} 次、另外 {stocks} 只股票", tries=max(tries, 1), stocks=stocks) if stocks else msg("试过 {tries} 次", tries=tries)
    return msg("{among}，扣除碰巧的成分后，比同样仓位好的把握是 {chance}，要到 95% 才算数", among=among, chance=sure)


def _sentence(checks: Sequence[Mapping[str, Any]], core: Mapping[str, Any], bought: bool, single: bool, sold: bool,
              running: Optional[Tuple[int, int]], chance: Optional[float], tries: int, stocks: int, typed: int, price: str) -> Tuple[str, str]:
    """(title, text): the first line of the table that fits. Whenever there are figures, the text says both halves, against holding and against
    the same exposure, and what speaks against taking a lead for proof stands in the same sentence. Nothing good is said of a method that
    lost money, of own code before the look-ahead test has an answer, or of code full of dates. LEADS is said where ahead.speaks_against has
    nothing to say, the same answer that a search and a list give."""
    bad = next((check for check in checks if check["status"] == "bad"), None)
    if bad is not None:
        return msg("不能用"), bad["text"]
    if any(check["status"] == "running" for check in checks):
        done, total = running or (0, 0)
        return msg("还在检查"), msg("数字已经算好，还在检查有没有用到未来数据（{done}/{total}），先别下结论。", done=done, total=total)
    if not bought:
        return msg("没有交易"), msg("这段时间一次都没有买入。")
    mine, held, same = (core.get(name) or {} for name in ("strategy", "hold", "same_exposure"))
    hold = measures.compared(core) or {}                   # always holding, or the price by itself when that could not buy enough

    less = lambda row: None if row.get("total_return") is None or mine["total_return"] is None else mine["total_return"] - row["total_return"]     # noqa: E731
    ahead, over, itself = less(hold), less(same), less(held)
    if single and itself is not None and abs(itself) < EQUAL:
        return msg("就是一直持有"), msg("这个方法买入后一直拿着，和对照的持有是同一回事。") + (held.get("note") or "")
    said = _halves(ahead, over, mine.get("exposure"), price if hold and hold is core.get("stock") else None)
    count = mine["closed_trades"] or 0
    if count < FEW_TRADES and not single:
        few = msg("只完成 {count} 笔交易", count=count) if count else msg("还没有一笔从买入到全部卖出的交易") if sold else msg("一直没有卖出")
        return msg("看不出好坏"), msg("{few}：{halves}。", few=few, halves=said)
    if ahead is None:
        return msg("没有对照"), msg("缺少一直持有的收益，没法和它比较；{halves}。", halves=said) if over is not None else msg("缺少一直持有的收益，没法比较。")
    better, timed = ahead >= EQUAL, over is None or over >= EQUAL
    if not better and (over is None or not timed):
        deeper = (mine["max_drawdown"] or 0.0) - (hold["max_drawdown"] or 0.0)
        depth = _against(-deeper, msg("最深跌得多 {points} 个百分点"), msg("最深跌得少 {points} 个百分点"), msg("最深跌得一样多"))
        return msg("没有跑赢持有"), msg("{halves}；{more}。", halves=said, more=depth)
    # Something speaks for it: what weakens that is said in the same breath.
    looked = next(check for check in checks if check["id"] == "lookahead")
    if looked["status"] == "unknown":
        return msg("还没查完有没有用到未来数据"), msg("{halves}；代码有没有用到未来数据没有查完，这个结果先别当真。", halves=said)
    if looked["status"] == "warn" and looked.get("remark") is None:
        return msg("可能用到了未来数据"), msg("{halves}；代码可能用到了后来的行情或价位，这个结果先别当真。", halves=said)
    if mine["total_return"] <= 0:
        title = msg("亏得比持有少") if better else msg("没有跑赢持有，但比同样仓位好")
        return title, msg("{halves}；还是亏了 {points}%，不能算好。", halves=said, points=_points(mine["total_return"]))
    around = None if mine["sharpe_low"] is None else (mine["sharpe_low"], mine["sharpe_high"])
    against = speaks_against(trades=count, total=mine["total_return"], hold=hold["total_return"], same=same.get("total_return"), around=around,
                             chance=chance, typed=typed)
    caution = days_text(typed) if typed >= MANY_DAYS else range_text(around) if around is None or around[0] <= 0 else \
        _lucky(chance, tries, stocks) if timed else None
    if not better:
        title = msg("没有跑赢持有，但比同样仓位好")
    elif not timed:
        title = msg("多赚的不是靠买卖时机")
    elif against is None:
        title = LEADS
    elif against == "trades":                              # a method that buys once: the others with few trades were told so above
        title, caution = msg("看不出好坏"), msg("只买了一次，看不出是不是运气")
    elif against == "unknown":
        title, caution = msg("没有对照"), msg("算不出每天保持同样仓位的收益，少了这个对照")
    else:
        title = msg("日期是写进代码的") if against == "days" else msg("分不清是不是运气")
    text = msg("{halves}；{more}。", halves=said, more=caution or msg("只说明过去，不代表以后"))
    return title, text + msg("有几次下单会随前复权的价位改变，请换成“真实价格”再测一遍。") if looked.get("remark") == ROUNDING else text
