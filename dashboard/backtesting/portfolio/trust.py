"""What was checked about a run with several stocks, and the verdict: the trust panel of its page, in the ids and words of analyzer/trust.py.

    build(core=..., reports=..., record=..., stocks=..., method=..., schedule=..., active=..., tried=...) -> Trust of the pages contract

Checks: data (each stock's own), books and rules (the second program, portfolio/referee.py, for the method and for the line it is compared with),
lookahead and repeat (methods of the program), tries. Nothing is checked later.

The verdict is the first row of the table that fits (``_sentence``). The method is judged against 买入后不动, or against 这些股票本身 where that line could not
buy enough (measures.compared), and against the same exposure. Who puts the same parts back again and again (``fixed``) chooses nothing: there it is
only asked whether that earned more than leaving them alone. LEADS is said where ahead.speaks_against has nothing to say, and nowhere else."""
from __future__ import annotations

from bisect import bisect_right
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from backtesting.analyzer import measures, robust, trust
from backtesting.analyzer.ahead import EQUAL, range_text, speaks_against
from backtesting.analyzer.referee import RefereeReport
from backtesting.analyzer.trust import LEADS, MANY, MANY_ELSEWHERE, MANY_TRIES, PARTLY
from backtesting.data.actions import COMPANY
from backtesting.history.attempts import Tried
from backtesting.portfolio.compare import HOLD, STOCK, gone_day, listed
from backtesting.portfolio.contracts import Holding, PortfolioRecord, Schedule
from backtesting.portfolio.referee import BOOKS, LABELS
from core.texts import msg

IDS = ("data", "books", "rules", "lookahead", "repeat", "tries")
#: With fewer decisions that led to a trade nothing is said about a method.
FEW_DECISIONS = 6
#: Who bought once and ends this close to the line 买入后不动 did the same as it.
ALIKE = 0.005
#: The methods that choose among the stocks; ``fixed`` only puts the parts back.
CHOOSING = ("top", "above", "score", "code")

#: What the two programs disagree about, by the code of the referee.
_NAMES = {
    "event_missing": msg("分红和拆股"), "event_extra": msg("分红和拆股"), "event": msg("分红和拆股"), "fees": msg("费用"), "costs": msg("点差和冲击"),
    "dividend_tax": msg("股息税"), "rate": msg("汇率"), "exchange": msg("换汇的代价"), "shares": msg("持股"), "mark": msg("持股的估值价格"), "cash": msg("现金"),
    "receivable": msg("还没到账的分红"), "total": msg("净值"), "earned": msg("赚了多少"), "sessions": msg("交易日"), "data": msg("行情"),
    "spent": msg("买成股票的钱"), "missed_fill": msg("成交股数"), "extra_fill": msg("成交股数"), "quantity": msg("成交股数"), "price": msg("成交价"),
    "sequence": msg("成交的先后"), "decision_day": msg("调仓的日子"), "weights": msg("比例"), "target": msg("目标股数"), "order": msg("委托股数"),
    "left_alone": msg("不用动的股票"), "status": msg("委托的结果"), "wrong_reason": msg("没有成交的原因"),
}
_MONEY = {"fees", "costs", "dividend_tax", "exchange", "cash", "receivable", "total", "earned"}


# ------------------------------------------------------------------ #
#  The checks
# ------------------------------------------------------------------ #

def data_check(stocks: Sequence[Holding], dates: Sequence[str]) -> Dict[str, Any]:
    """The checks of every stock, the worst one speaks; among doubts that of a stock without prices at the end, which is counted at its last one."""
    found = [(holding, _one_stock(holding, dates)) for holding in stocks]
    worst = next((status for status in ("bad", "warn", "unknown") if any(check["status"] == status for _, check in found)), "ok")
    if worst == "ok":
        return trust._check("data", "ok", msg("{count} 只股票的行情都核对过，没有发现问题。", count=len(stocks)))
    open_ones = [(holding, check) for holding, check in found if check["status"] != "ok"]
    holding, first = max(((holding, check) for holding, check in open_ones if check["status"] == worst), key=lambda row: bool(row[1].get("named")))
    said = first["text"] if first.get("named") else msg("{name}：{text}", name=holding.name, text=first["text"])
    if len(open_ones) > 1:
        said = msg("{count} 只股票的行情有疑问。", count=len(open_ones)) + said
    evidence = [(row["date"], msg("{name}：{text}", name=one.name, text=row["text"])) for one, check in open_ones for row in check["evidence"] or
                [{"date": None, "text": check["text"]}]]
    whole = worst == "unknown" and all(check.get("remark") == PARTLY for _, check in open_ones)
    return {**trust._check("data", worst, said, evidence), **({"remark": PARTLY} if whole else {})}


def _one_stock(holding: Holding, dates: Sequence[str]) -> Dict[str, Any]:
    market, last = holding.market, dates[-1]
    days = [day for day in market.sessions.strftime("%Y-%m-%d").tolist() if dates[0] < day <= last]
    traded = market.raw.index.strftime("%Y-%m-%d").tolist()
    there = traded[:bisect_right(traded, last)]
    events = [action for action in market.actions if dates[0] < action.ex_date <= last]
    check = trust.data_check(market.checks, len(days), len(events), len(set(days) - set(there)), any(COMPANY in action.sources for action in events))
    text = gone_text(holding, dates)
    if text is None or check["status"] == "bad":
        return check
    return {**check, "status": "warn", "text": text, "evidence": [{"date": next(day for day in days if not there or day > there[-1]), "text": text}, *check["evidence"]],
            "named": True}


def gone_text(holding: Holding, dates: Sequence[str]) -> Optional[str]:
    """What is said of a stock that has had no price for long (compare.gone_day); None of any other."""
    day = gone_day(holding, dates)
    return None if day is None else msg("{name} 从 {day} 起没有行情（停牌或退市），按最后的价格算，真实的可能低得多。", name=holding.name, day=day)


def _shown(row: Mapping[str, Any], value: Any, sign: str) -> str:
    if value is None:
        return "-"
    if isinstance(value, bool):
        return msg("有这一天") if value else msg("没有这一天")
    if row["code"] == "weights":
        return f"{value * 100:.4g}%"
    return trust._money(value, sign) if row["code"] in _MONEY and isinstance(value, (int, float)) else trust._number(value)


def _wrong(name: str, rows: Sequence[Mapping[str, Any]], names: Mapping[str, str], sign: str) -> Dict[str, Any]:
    """Two programs that disagree: the first difference in the sentence, all of them beside it."""
    what = lambda row: _NAMES.get(row["code"], row["field"] or row["code"]) if row["symbol"] is None else \
        msg("{name}的{what}", name=names.get(row["symbol"], row["symbol"]), what=_NAMES.get(row["code"], row["code"]))              # noqa: E731
    evidence = [(row["date"], msg("{what}：{ours} 和 {theirs}", what=what(row), ours=_shown(row, row["got"], sign), theirs=_shown(row, row["expected"], sign)))
                for row in rows]
    first = rows[0]
    if first["date"] is None:
        return trust._check(name, "bad", msg("运行的记录和设定或行情对不上（{what}）。结果不能用。", what=first["field"] or first["code"]), evidence)
    return trust._check(name, "bad", msg("两套程序对不上：{date} 的{what}，一个是 {ours}，一个是 {theirs}。结果不能用。", date=first["date"], what=what(first),
                                         ours=_shown(first, first["got"], sign), theirs=_shown(first, first["expected"], sign)), evidence)


def _books_and_rules(reports: Sequence[Optional[RefereeReport]], names: Mapping[str, str], sign: str) -> List[Dict[str, Any]]:
    """``reports``: the one of the method, then that of the hold line. None: it could not be made."""
    own = reports[0]
    if own is None or any(report is None for report in reports):
        return [trust._unfinished("books"), trust._unfinished("rules")]
    books = [row for report in reports for row in report.problems if row["code"] in BOOKS]
    rules = [row for report in reports for row in report.problems if row["code"] not in BOOKS]
    out = [_wrong("books", books, names, sign) if books else trust._check("books", "ok", msg(
        "用另一套程序重算了 {days} 天的现金、持股和净值，最大相差 {max}。", days=own.compared_days, max=trust._money(max(report.max_difference for report in reports), sign)))]
    if [row for row in rules if row["code"] not in LABELS]:
        out.append(_wrong("rules", [row for row in rules if row["code"] not in LABELS], names, sign))
    elif rules:
        out.append(trust._check("rules", "warn", msg("{count} 个委托写明的结果和另一套程序的判断不一样；成交和金额都对得上。", count=len(rules)),
                                _wrong_labels(rules, names, sign)))
    elif not own.fills:
        out.append(trust._check("rules", "ok", msg("没有成交。")))
    elif books:                                            # the fills agree, their money does not: that is said beside it
        out.append(trust._check("rules", "ok", msg("另一个程序从比例重新算了一遍，{fills} 笔成交的日子、股数和价格都一样。", fills=own.fills)))
    else:
        out.append(trust._check("rules", "ok", msg("另一个程序从比例重新算了一遍，{fills} 笔成交和每天的净值一分不差。", fills=own.fills)))
    return out


def _wrong_labels(rows: Sequence[Mapping[str, Any]], names: Mapping[str, str], sign: str) -> List[Tuple[Optional[str], str]]:
    return [(row["date"], row["text"]) for row in _wrong("rules", rows, names, sign)["evidence"]]


def tries_check(tried: Tried) -> Dict[str, Any]:
    """Every setting counts that was tried on a list with half of these stocks (history.attempts.tried_lists)."""
    count = max(tried.count, 1)
    said = msg("这些股票的这段时间，第 {count} 次试。", count=count) if count < MANY_TRIES else \
        msg("这些股票的这段时间，已经试过 {count} 次（换设定、换起止日期、换掉几只股票都算）。", count=count)
    if tried.elsewhere >= MANY_ELSEWHERE:
        said += msg("这些股票在别的时间段还试过 {count} 次。", count=tried.elsewhere)
    return trust._check("tries", "ok", said) if count < MANY_TRIES else \
        {**trust._check("tries", "ok", said + msg("试得越多，越容易碰巧挑到好看的。")), "remark": MANY}


# ------------------------------------------------------------------ #
#  The verdict
# ------------------------------------------------------------------ #

def _against(value: float, line: str) -> str:
    points = trust._points(value)
    return msg("和{line}一样", line=line) if abs(value) < EQUAL else msg("比{line}多 {points} 个百分点", line=line, points=points) if value > 0 else \
        msg("比{line}少 {points} 个百分点", line=line, points=points)


def _deeper(mine: Mapping[str, Any], other: Mapping[str, Any]) -> str:
    more = -((mine["max_drawdown"] or 0.0) - (other["max_drawdown"] or 0.0))
    points = trust._points(more)
    return msg("最深跌得一样多") if abs(more) < EQUAL else msg("最深跌得多 {points} 个百分点", points=points) if more > 0 else \
        msg("最深跌得少 {points} 个百分点", points=points)


def _missed(record: PortfolioRecord, held: Optional[PortfolioRecord], names: Mapping[str, str]) -> Tuple[List[str], List[str]]:
    """The stocks that the first decision wanted and did not get at all, and those of which it did not get all; only where the hold line got more."""
    bought = {order["ticker"]: order["filled"] for order in (held["orders"] if held is not None else ())}
    short = [order for order in record["orders"] if order["side"] == "buy" and order["decided"] == record["dates"][0] and order["status"] != "filled"
             and bought.get(order["ticker"], 0) > order["filled"]]
    return [names[order["ticker"]] for order in short if not order["filled"]], [names[order["ticker"]] for order in short if order["filled"]]


def _why_not_alike(missed: Tuple[Sequence[str], Sequence[str]]) -> str:
    """Why one purchase at the beginning did not end where the line 买入后不动 did: that one goes on buying what it could not get."""
    none, some = missed
    if none:
        return msg("{names}那天没有买到，后来没有再买，对照的“买入后不动”后来买了", names=listed(none))
    if some:
        return msg("{names}那天没有买够，后来没有再买，对照的“买入后不动”买得更多", names=listed(some))
    return msg("买的股数和日子不完全一样")


def _sentence(checks: Sequence[Mapping[str, Any]], core: Mapping[str, Any], kind: str, schedule: Schedule, decisions: int, traded: int, bought: bool,
              chance: Optional[float], tried: Tried, missed: Tuple[Sequence[str], Sequence[str]] = ((), ())) -> Tuple[str, str]:
    """(title, text): the first row that fits. ``missed``: what the first decision did not get (``_missed``)."""
    bad = next((check for check in checks if check["status"] == "bad"), None)
    if bad is not None:
        return msg("不能用"), bad["text"]
    if not bought:
        return msg("没有交易"), msg("这段时间一次都没有买入。")
    mine, other = core["strategy"], measures.compared(core)
    line, total = HOLD if other is core["hold"] else STOCK, mine["total_return"]
    if kind not in CHOOSING and (decisions == 1 if schedule.band else schedule.every == "once"):          # (who chose once chose other stocks than all of them)
        away, still = total - (other["total_return"] or 0.0), msg("一直没有偏离超过 {band} 个百分点，只在开始时买了一次。", band=f"{schedule.band * 100:g}")
        if line is HOLD and abs(away) < ALIKE:
            return msg("就是买入后不动"), still if schedule.band else msg("只在开始时买了一次，和对照的“买入后不动”是同一回事。")
        why = msg("{halves}；{more}。", halves=_against(away, line), more=_why_not_alike(missed)) if line is HOLD else msg("{halves}。", halves=_against(away, line))
        return msg("只在开始时买了一次"), still + why if schedule.band else why
    same = (core["same_exposure"] or {}).get("total_return")
    ahead, over = total - (other["total_return"] or 0.0), None if same is None else total - same
    better, chosen = ahead >= EQUAL, over is None or over >= EQUAL
    beside = _against(ahead, line)
    halves = beside if over is None else msg("{hold}，{same}", hold=beside, same=_against(over, msg("同样仓位")))
    lost = msg("还是亏了 {points}%，不能算好", points=trust._points(total))
    if traded < FEW_DECISIONS and not schedule.band:
        return msg("看不出好坏"), msg("只调过 {count} 次仓：{halves}。", count=traded, halves=halves)
    if kind not in CHOOSING:
        if not better:
            return msg("调仓没有多赚"), msg("{halves}；{more}。", halves=beside, more=_deeper(mine, other))
        if total <= 0:
            return msg("亏得比{line}少", line=line), msg("{halves}；{more}。", halves=beside, more=lost)
        return msg("调仓多赚了"), msg("{halves}；{more}。", halves=beside, more=msg("只说明过去，不代表以后"))
    if not better and (over is None or not chosen):
        return msg("没有跑赢{line}", line=line), msg("{halves}；{more}。", halves=halves, more=_deeper(mine, other))
    if total <= 0:
        return msg("亏得比{line}少", line=line) if better else msg("没有跑赢{line}，但比同样仓位好", line=line), msg("{halves}；{more}。", halves=halves, more=lost)
    around = None if mine["sharpe_low"] is None else (mine["sharpe_low"], mine["sharpe_high"])
    caution = range_text(around) if around is None or around[0] <= 0 else trust._lucky(chance, tried.settings, tried.stocks) if chosen else None
    if not better:
        title = msg("没有跑赢{line}，但比同样仓位好", line=line)
    elif not chosen:
        title = msg("多赚的不是靠挑股票")
    elif speaks_against(trades=traded, total=total, hold=other["total_return"], same=same, around=around, chance=chance, few=FEW_DECISIONS) is None:
        title = LEADS
    else:
        title = msg("分不清是不是运气")
    return title, msg("{halves}；{more}。", halves=halves, more=caution or msg("只说明过去，不代表以后"))


def with_code_checks(checks: Sequence[dict], count: int) -> List[dict]:
    """Accounting and order checks are independent. Only the user's decisions themselves are sampled."""
    tested = {"lookahead": trust._check("lookahead", "ok", msg("每次只传入截至决策日收盘的行情副本，未检查代码里写死的日期和价格。")),
              "repeat": trust._check("repeat", "ok", msg("倒序重算了 {count} 个日期，目标比例一致。", count=count))}
    return [tested.get(row["id"], row) for row in checks]


def build(*, core: Mapping[str, Any], reports: Sequence[Optional[RefereeReport]], record: PortfolioRecord, stocks: Sequence[Holding],
          method: Mapping[str, Any], schedule: Schedule, active: Optional[Sequence[float]], tried: Tried = Tried(), sign: str = "",
          held: Optional[PortfolioRecord] = None, code_checks: Optional[int] = None) -> Dict[str, Any]:
    """The Trust record of the page.

    core            the CoreRows of compare.compare
    reports         referee.check of the run and referee.check_hold of the hold line; None for one that could not be made
    method          as in the request: its ``kind`` counts
    active          Compared.active: what the method earned beyond the same exposure, day by day
    tried           history.attempts.tried_lists, this run among them
    sign            the currency sign in front of amounts
    held            the record of the hold line, for what a single purchase at the beginning did not get and that line did"""
    names = {holding.ticker: holding.name for holding in stocks}
    chance = None if active is None else robust.chance_of(active, tried.count, tried.spread)
    checks = [data_check(stocks, record["dates"]), *_books_and_rules(reports, names, sign), trust.lookahead_check(None, built_in=True, repeats=None),
              trust.repeat_check(None, built_in=True, running=False), tries_check(tried)]
    if code_checks is not None:
        checks = with_code_checks(checks, code_checks)
    bought = any(fill["side"] == "buy" for fill in record["fills"])
    title, text = _sentence(checks, core, method.get("kind", "fixed"), schedule, len(record["decisions"]), len({fill["decided"] for fill in record["fills"]}),
                            bought, chance, tried, _missed(record, held, names))
    return trust._panel(checks, title, text)
