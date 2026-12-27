"""The trust panel (analyzer/trust.py): the exact words of the pages contract in both languages, and which of them is said when."""
import itertools
import re

import pytest

from backtesting.analyzer import trust
from backtesting.analyzer.referee import RefereeReport
from backtesting.analyzer.trust import LookAhead, Lot, Unseen, build_trust, legacy_trust
from backtesting.contracts import DataCheck
from core.texts import english

GOOD = RefereeReport(compared_days=726, compared_fills=65, fills=64, compared_orders=70, blocked=3, max_difference=0.0)
CHECKED = [DataCheck(name, "ok", name, "没有发现问题。") for name in trust.ESSENTIAL]
ONE_SOURCE = [*CHECKED[:3], DataCheck("second_source", "unknown", "和第二来源核对", "没有第二处来源的价格可以核对。")]


def line(**changes):
    return {"total_return": 0.30, "max_drawdown": -0.20, "closed_trades": 32, "win_low": 0.31, "win_high": 0.62, "sharpe_low": 0.2, "sharpe_high": 2.1,
            "exposure": 0.6, **changes}


def panel(strategy=None, hold=None, same=None, **changes):
    core = {"strategy": line(**(strategy or {})), "hold": line(**{"total_return": 0.20, "max_drawdown": -0.30, **(hold or {})}),
            "same_exposure": line(**{"total_return": 0.10, **(same or {})})}
    return build_trust(**{"core": core, "bought": True, "data": CHECKED, "events": 3, "report": GOOD, "built_in": False, "repeats": True,
                          "lookahead": LookAhead(12, 12), "unseen": Unseen("2024 年", 0.12, 0.10), "tries": 1, "chance": 0.97, "sign": "¥", **changes})


def problem(code, **more):
    return {"date": "2024-03-04", "code": code, "symbol": "SHA:600000", "order_id": "o00001", "field": None, "expected": None, "got": None, **more}


def report(*problems, **more):
    return RefereeReport(compared_days=726, fills=64, blocked=3, problems=list(problems), **more)


def check(out, name):
    return next(item for item in out["checks"] if item["id"] == name)


# ------------------------------------------------------------------ the words

# (check, what is known, status, Chinese, English) as in part 10 of the pages contract
WORDS = [
    ("data", {}, "ok", "726 个交易日都有行情；3 次分红和拆股，两处来源一致。", "Prices for all 726 trading days. Two sources agree on 3 dividends and splits."),
    ("data", {"halted": 12}, "ok", "726 个交易日里 12 天停牌（两处来源都没有成交），其余都有行情；3 次分红和拆股，两处来源一致。",
     "Trading was suspended on 12 of 726 trading days (no trade at either source), with prices for all the others. Two sources agree on 3 dividends and splits."),
    ("data", {"announced": True}, "ok", "726 个交易日都有行情；3 次分红和拆股，每次都有两处来源一致，或者写在公司公告里。",
     "Prices for all 726 trading days. 3 dividends and splits, each with two sources that agree or a notice of the company."),
    ("data", {"data": ONE_SOURCE}, "unknown", "行情只有一个来源，没有核对过。", "Prices come from one source only and were not cross-checked."),
    ("data", {"data": []}, "unknown", "行情只有一个来源，没有核对过。", "Prices come from one source only and were not cross-checked."),
    ("data", {"data": CHECKED[:3]}, "unknown", "行情只有一个来源，没有核对过。", None),
    ("data", {"data": [*CHECKED[:3], DataCheck("second_source", "unknown", "和第二来源核对", "2024 年", detail={"partly": True})]}, "unknown", "2024 年", None),
    ("data", {"data": [*CHECKED, DataCheck("fresh", "unknown", "数据的截止日", "不知道。")]}, "ok", "726 个交易日都有行情；3 次分红和拆股，两处来源一致。", None),
    ("data", {"data": [DataCheck("moves", "warn", "涨跌是否合理", "3 月 4 日跳空", count=2, dates=["2024-03-04"])]}, "warn",
     "行情有 2 处疑问，数字可能受影响：3 月 4 日跳空。", "2 doubtful points in the prices may affect the figures: 3 月 4 日跳空."),
    ("data", {"data": [DataCheck("moves", "warn", "涨跌是否合理", "3 月 4 日跳空。", count=1, dates=["2024-03-04"])]}, "warn",
     "行情有 1 处疑问，数字可能受影响：3 月 4 日跳空。", None),
    ("data", {"data": [DataCheck("sessions", "bad", "交易日是否齐全", "少了 4 天", count=4, dates=["2024-03-04"])]}, "bad", "缺 4 个交易日的行情，结果不能用。",
     "Prices for 4 trading days are missing. Do not use this result."),
    ("books", {}, "ok", "用另一套程序重算了 726 天的现金、持股和净值，最大相差 ¥0.00。",
     "A second program recomputed cash, shares and net value for 726 days. Largest difference: ¥0.00."),
    ("books", {"report": report(problem("total", got=100234.5, expected=100233.5))}, "bad",
     "两套程序对不上：2024-03-04 的净值，一个是 ¥100,234.50，一个是 ¥100,233.50。结果不能用。",
     "The two programs disagree on 2024-03-04: net value ¥100,234.50 against ¥100,233.50. Do not use this result."),
    ("books", {"report": None}, "unknown", "检查没有做完，没有结论。", "The check did not finish, so there is no answer."),
    ("rules", {}, "ok", "64 笔成交都在当天最高价和最低价之间，也符合当天的涨跌停、停牌、T+1 和整手规则。",
     "64 fills lie between the high and the low of the day and follow that day's price limits, halts, T+1 and lot rules."),
    ("rules", {"unfilled": 13}, "ok", "64 笔成交都在当天最高价和最低价之间，也符合当天的涨跌停、停牌、T+1 和整手规则。另有 13 次想买卖却没有成交，或没有当天全部成交。",
     "64 fills lie between the high and the low of the day and follow that day's price limits, halts, T+1 and lot rules. On 13 more occasions an order did not fill, or not in full that day."),
    ("rules", {"report": report(problem("t_plus_one"))}, "bad", "2024-03-04 的一笔成交不合规则：卖出了当天买入的股票。结果不能用。", None),
    ("lookahead", {"lookahead": LookAhead(12, 3, (), False), "running": (3, 13)}, "running", "正在换掉后面的行情重跑（3/12）。", "Rerunning with other prices after some dates (3 of 12)."),
    ("lookahead", {}, "ok", "在 12 个日期把之后的行情换成大涨、大跌，再整段删掉，各重跑一次，之前的下单都一样；没有发现用到未来数据。照着走势图写进代码的日期和价格，这里查不出来。",
     "At 12 dates the later prices were exchanged for a sharp rise, for a sharp fall, and removed; every earlier order was the same; no use of future data was found. "
     "Dates and prices that were read off the chart and written into the code cannot be found this way."),
    ("lookahead", {"lookahead": LookAhead(12, 12, days=1213, times=40.25)}, "ok",
     "在 12 个日期把之后的行情换成大涨、大跌，再整段删掉，各重跑一次，之前的下单都一样；又把 1213 天逐一当成最后一天重算，结果也一样；"
     "把前复权价格全部乘以 40.25 重跑，下单也一样；没有发现用到未来数据。照着走势图写进代码的日期和价格，这里查不出来。", None),
    ("lookahead", {"lookahead": LookAhead(12, 12, times=40.25, level=[{"only": "before", "date": "2024-05-02", "side": "buy", "quantity": 100}])}, "bad",
     "把前复权价格全部乘以 40.25（回到开始那天真实的价位）重跑，下单就变了：代码里有固定的价格，或者把价格四舍五入到分、用固定的股数算金额，而前复权的价位是后来的拆股和分红算出来的，当时没有人知道。"
     "结果不能用；请把价格改成“真实价格”，或者只比较涨跌幅。", None),
    ("lookahead", {"lookahead": LookAhead(12, 12, times=40.25, level=[{"only": "before", "date": "2024-05-02", "side": "buy", "quantity": 100}], few=True)}, "warn",
     "把前复权价格全部乘以 40.25 重跑，有几次下单变了：代码里有和价位有关的数，例如把价格四舍五入到分。前复权的价位是后来的拆股和分红算出来的；请把价格改成“真实价格”再看。", None),
    ("lookahead", {"lookahead": LookAhead(12, 12, columns=["2024-06-03"])}, "warn",
     "换掉 2024-06-03 之后的行情，代码里算的一列数在那天以前就变了，下单没有变：这一列用到了后面的行情。请改成只用当天和以前的。", None),
    # All dates are done, and the rest is not: that is no answer yet, and none when the time was over.
    ("lookahead", {"lookahead": LookAhead(12, 12, finished=False, whole=False), "running": (37, 39)}, "running", "正在换掉后面的行情重跑（12/12）。", None),
    ("lookahead", {"lookahead": LookAhead(12, 12, whole=False)}, "unknown", "检查没有做完，没有结论。", None),
    ("lookahead", {"lookahead": LookAhead(12, 4, [("2024-06-03", [{"only": "before", "date": "2024-05-02", "side": "buy", "quantity": 100}])])}, "bad",
     "换掉 2024-06-03 之后的行情，之前的下单就变了：策略用到了当时还不知道的数据。结果不能用。",
     "With other prices after 2024-06-03, earlier orders change: the strategy uses data nobody had yet. Do not use this result."),
    ("lookahead", {"built_in": True}, "skipped", "程序自带的方法，这次没有单独再跑；自动测试换掉后面的行情检查过它。",
     "A method of the application: not run again. The program's own tests exchanged the later prices to check it."),
    ("lookahead", {"built_in": True, "rule": True}, "skipped", "规则里只能写当天和以前的数据，所以没有单独再跑。", "A rule can only use the day and what came before, so it was not run again."),
    ("repeat", {"built_in": True}, "skipped", "程序自带的方法，这次没有单独再跑；自动测试跑过两遍检查过它。", None),
    ("repeat", {"built_in": True, "rule": True}, "skipped", "规则里没有随机数，也不看现在几点，所以没有再跑一次。", None),
    ("data", {"data": [*[row for row in CHECKED if row.id != "second_source"], DataCheck("second_source", "ok", "第二处来源", "。", detail={"days": 726, "compared": 600, "first": "2024-07-01", "last": "2026-12-24"})]}, "ok",
     "726 个交易日都有行情；其中 600 天和第二处来源核对过价格（2024-07-01 到 2026-12-24）；3 次分红和拆股，两处来源一致。",
     "Prices for all 726 trading days. The prices of 600 of them (2024-07-01 to 2026-12-24) were compared with a second source. Two sources agree on 3 dividends and splits."),
    ("data", {"events": 0}, "ok", "726 个交易日都有行情；这段时间没有分红和拆股。", "Prices for all 726 trading days. No dividends or splits in this time."),
    ("rules", {"market": "HK"}, "ok", "64 笔成交都在当天最高价和最低价之间，也符合停牌、每手股数和报价单位的规则。", None),
    ("rules", {"market": "US", "unfilled": 1}, "ok", "64 笔成交都在当天最高价和最低价之间，也符合停牌和成交量的限制。另有 1 次想买卖却没有成交，或没有当天全部成交。",
     "64 fills lie between the high and the low of the day and follow the limits set by halts and volume. On 1 more occasion an order did not fill, or not in full that day."),
    ("lookahead", {"lookahead": LookAhead(12, 5)}, "unknown", "检查没有做完，没有结论。", "The check did not finish, so there is no answer."),
    ("lookahead", {"lookahead": None}, "unknown", "检查没有做完，没有结论。", "The check did not finish, so there is no answer."),
    ("repeat", {}, "ok", "同样的行情再跑一次，下单完全一样。", "A second run on the same prices sent the same orders."),
    ("repeat", {"repeats": False}, "bad", "同样的行情再跑一次，下单不一样，可能用了随机数或当前时间。",
     "A second run on the same prices sent different orders. It may use random numbers or the current time."),
    ("sample", {"strategy": {"closed_trades": 4}}, "warn", "只完成 4 笔交易，看不出这个方法好不好。", "Only 4 completed trades: too few to judge the method."),
    ("sample", {"strategy": {"closed_trades": 9}}, "warn", "只完成 9 笔交易，看不出这个方法好不好。", None),
    ("sample", {"strategy": {"closed_trades": 10}}, "warn", "只完成 10 笔交易，真实胜率大约在 31% 到 62% 之间，很粗略。",
     "Only 10 completed trades. The true win rate is roughly between 31% and 62%."),
    ("sample", {"strategy": {"closed_trades": 29}}, "warn", "只完成 29 笔交易，真实胜率大约在 31% 到 62% 之间，很粗略。", None),
    ("sample", {"strategy": {"closed_trades": 30}}, "ok", "完成 30 笔交易，真实胜率大约在 31% 到 62% 之间。", "30 completed trades. The true win rate is roughly between 31% and 62%."),
    ("sample", {"strategy": {"closed_trades": 0}, "sold": False}, "warn", "一直没有卖出，看不出这个方法的买卖好不好。", "Nothing was ever sold, so nothing can be said about its timing."),
    ("sample", {"strategy": {"closed_trades": 0}}, "warn", "还没有一笔从买入到全部卖出的交易，看不出这个方法好不好。", None),
    ("sample", {"single": True}, "skipped", "一直持有只买一次，不看笔数。", "Holding buys once, so the number of trades says nothing."),
    ("out_of_sample", {"unseen": None}, "skipped", "没有留出一段没见过的数据来检验。", "No unseen period was kept for a test."),
    ("out_of_sample", {}, "ok", "在挑选时没见过的 2024 年 里，比同样仓位多 2.0 个百分点。", None),
    ("out_of_sample", {"unseen": Unseen("2024 年", 0.10, 0.10)}, "warn", "在挑选时没见过的 2024 年 里，比同样仓位少 0.0 个百分点。", None),
    ("out_of_sample", {"unseen": Unseen("2024 年", 0.12, 0.10, chosen=False)}, "skipped",
     "搜索留出了 2024 年 来检验，但这组参数不是训练期选出的第一名，那一段对它就不算没见过。", None),
    ("out_of_sample", {"unseen": Unseen("2024 年", None, None)}, "unknown", "搜索留出了 2024 年 来检验，但这组参数在那一段没有可比的结果，多半是没有买入。", None),
    ("tries", {"tries": 3}, "ok", "这只股票的这段时间，第 3 次试。", "Try number 3 on this stock and period."),
    ("tries", {"tries": 4}, "ok", "这只股票的这段时间，已经试过 4 次（换设定、换起止日期都算）。试得越多，越容易碰巧挑到好看的。",
     "4 tries on this stock and period (another setting and another start or end count alike). The more you try, the easier a lucky one looks good."),
    ("tries", {"tries": 1, "stocks": 2}, "ok", "这只股票的这段时间，第 1 次试；同样的设定还在另外 2 只股票上试过。",
     "Try number 1 on this stock and period; the same setting was tried on 2 other stocks too."),
    # Who looks at one setting on thirty stocks has chosen from thirty.
    ("tries", {"tries": 1, "elsewhere": 4}, "ok", "这只股票的这段时间，第 1 次试。", None),
    ("tries", {"tries": 1, "elsewhere": 24}, "ok", "这只股票的这段时间，第 1 次试。这只股票在别的时间段还试过 24 次。",
     "Try number 1 on this stock and period. On other stretches of time this stock was tried 24 more times. "),
    ("tries", {"tries": 1, "stocks": 29}, "ok", "这只股票的这段时间，第 1 次试；同样的设定还在另外 29 只股票上试过。试得越多，越容易碰巧挑到好看的。", None),
    ("rules", {"lot": Lot(1, 100, 100)}, "warn", "64 笔成交都在当天最高价和最低价之间，也符合当天的涨跌停、停牌和 T+1 规则；每手按你设的 1 股算。交易所规定一手 100 股，买得比这少的单子实际上下不了。",
     "64 fills lie between the high and the low of the day and follow that day's price limits, halts and T+1; a lot is the 1 share you typed. "
     "The exchange takes no purchase below 100 shares, so the smaller ones could not really be made."),
    ("rules", {"lot": Lot(200, 100, 100)}, "ok", "64 笔成交都在当天最高价和最低价之间，也符合当天的涨跌停、停牌和 T+1 规则；每手按你设的 200 股算。", None),
    ("rules", {"lot": Lot(1, 100, 100), "report": RefereeReport(compared_days=726, fills=0, blocked=0, problems=[])}, "ok", "没有成交。", None),
    ("rules", {"lot": Lot(250, 100, 100)}, "warn", "64 笔成交都在当天最高价和最低价之间，也符合当天的涨跌停、停牌和 T+1 规则；每手按你设的 250 股算。交易所规定买入要是 100 股的整数倍，每手 250 股凑出来的单子有的实际上下不了。",
     None),
    # Every code of the second program has its sentence: none is shown as a word of the program.
    ("rules", {"report": report(problem("sequence"))}, "bad", "2024-03-04 的一笔成交不合规则：同一个开盘的几笔成交，先后次序和规则不一样（先卖后买）。结果不能用。", None),
    # A rule of the page on adjusted prices: it can compare them with a fixed number (DECISIONS 42).
    ("lookahead", {"built_in": True, "rule": True, "lookahead": LookAhead(0, 0, times=40.25, level=[{"only": "before", "date": "2024-05-02", "side": "buy", "quantity": 100}])}, "bad",
     "把前复权价格全部乘以 40.25（回到开始那天真实的价位）重跑，下单就变了：规则里拿价格和固定的数比，而前复权的价位是后来的拆股和分红算出来的，当时没有人知道。"
     "结果不能用；请把价格改成“真实价格”，或者只比较涨跌幅。", None),
    ("lookahead", {"built_in": True, "rule": True, "lookahead": LookAhead(0, 0, times=40.25)}, "ok",
     "把前复权价格全部乘以 40.25 重跑，下单一样；规则里只能写当天和以前的数据，别的没有单独再跑。", None),
    ("lookahead", {"built_in": True, "rule": True, "lookahead": LookAhead(0, 0, times=40.25, finished=False)}, "running", "正在换一个价位重跑，看规则里有没有固定的价格。", None),
    ("lookahead", {"built_in": True, "rule": True, "lookahead": None}, "skipped", "规则里只能写当天和以前的数据，所以没有单独再跑。", None),
    # Knowing the calendar is no look-ahead (DECISIONS 44); dates in the code are nothing that a rerun finds (45).
    ("lookahead", {"lookahead": LookAhead(12, 12, calendar=["2024-06-28"])}, "warn",
     "把 2024-06-28 之后的日子整段删掉，那天以前的下单会变；换成大涨、大跌的行情，下单都不变。所以代码没有用到后来的价格，只是问了下一个交易日是哪天。交易所的日历事先就知道，这个结果可以看。"
     "写成 bars.last_of_month（每月最后一个交易日）、bars.last_of_week 或 bars.first_of_month，这一项就能完全通过。", None),
    ("lookahead", {"lookahead": LookAhead(12, 12), "typed": 63}, "warn",
     "在 12 个日期把之后的行情换成大涨、大跌，再整段删掉，各重跑一次，之前的下单都一样；代码里写了 63 个日期，如果是看着走势图挑的，这个结果说明不了什么，这里查不出来。", None),
]


@pytest.mark.parametrize("code", ["sequence", "side", "phase", "basis", "fill_reason", "ambiguous"])
def test_the_codes_of_the_second_program_are_told_in_words(code):
    text = trust.rule_text(problem(code, got=9.87, expected=9.86))
    assert code not in text and re.search("[一-鿿]", text) and not re.search("[一-鿿]", english(text))


@pytest.mark.parametrize("name, known, status, chinese, translated", WORDS, ids=[f"{row[0]}-{row[2]}-{at}" for at, row in enumerate(WORDS)])
def test_the_words_of_a_check(name, known, status, chinese, translated):
    found = check(panel(**known), name)
    assert (found["status"], found["text"]) == (status, chinese)
    assert english(found["text"]) == translated if translated else not re.search("[一-鿿]", re.sub("2024 年|3 月 4 日跳空", "", english(found["text"])))


def test_every_check_is_there_with_its_title():
    out = panel()
    assert [(item["id"], item["title"]) for item in out["checks"]] == [
        ("data", "数据"), ("books", "账目"), ("rules", "成交"), ("lookahead", "未来数据"), ("repeat", "可重复"), ("sample", "笔数"), ("out_of_sample", "样本外"),
        ("tries", "试了几次")]
    assert all(set(item) == {"id", "status", "title", "text", "evidence"} for item in out["checks"])


# (what is known, title, first sentence, English): the first line of the table that fits
SENTENCES = [
    ({"report": report(problem("t_plus_one")), "running": (3, 13), "bought": False}, "不能用", "2024-03-04 的一笔成交不合规则：卖出了当天买入的股票。结果不能用。", None),
    ({"running": (3, 13), "lookahead": LookAhead(12, 3, (), False), "bought": False}, "还在检查", "数字已经算好，还在检查有没有用到未来数据（3/13），先别下结论。",
     "The figures are ready, the test for future data is running (3 of 13). Wait before you conclude."),
    ({"bought": False, "strategy": {"closed_trades": 0}}, "没有交易", "这段时间一次都没有买入。", "Nothing was bought in this period."),
    ({"strategy": {"closed_trades": 4}}, "看不出好坏", "只完成 4 笔交易：比一直持有多 10.0 个百分点，比同样仓位（平均 60%）多 20.0 个百分点。",
     "With only 4 completed trades: 10.0 points ahead of holding, 20.0 points ahead of the same exposure (60% on average)."),
    ({"strategy": {"closed_trades": 0}, "sold": False}, "看不出好坏", "一直没有卖出：比一直持有多 10.0 个百分点，比同样仓位（平均 60%）多 20.0 个百分点。", None),
    ({"strategy": {"closed_trades": 0}}, "看不出好坏", "还没有一笔从买入到全部卖出的交易：比一直持有多 10.0 个百分点，比同样仓位（平均 60%）多 20.0 个百分点。", None),
    ({"strategy": {"total_return": 0.05}}, "没有跑赢持有", "比一直持有少 15.0 个百分点，比同样仓位（平均 60%）少 5.0 个百分点；最深跌得少 10.0 个百分点。",
     "15.0 points behind holding, 5.0 points behind the same exposure (60% on average); its deepest fall was 10.0 points smaller."),
    ({"strategy": {"total_return": 0.05, "max_drawdown": -0.35}}, "没有跑赢持有", "比一直持有少 15.0 个百分点，比同样仓位（平均 60%）少 5.0 个百分点；最深跌得多 5.0 个百分点。", None),
    # The run of the walk: 30 % invested, less than holding, a good deal more than 30 % held every day.
    ({"strategy": {"total_return": 0.531, "exposure": 0.3}, "hold": {"total_return": 0.978}, "same": {"total_return": 0.2834}}, "没有跑赢持有，但比同样仓位好",
     "比一直持有少 44.7 个百分点，但比同样仓位（平均 30%）多 24.8 个百分点；只说明过去，不代表以后。",
     "44.7 points behind holding, but 24.8 points ahead of the same exposure (30% on average); this is about the past only."),
    ({"strategy": {"total_return": 0.15, "sharpe_low": -0.4, "sharpe_high": 1.8}}, "没有跑赢持有，但比同样仓位好",
     "比一直持有少 5.0 个百分点，但比同样仓位（平均 60%）多 5.0 个百分点；夏普大约在 -0.4 到 1.8 之间，分不清是不是运气。",
     "5.0 points behind holding, but 5.0 points ahead of the same exposure (60% on average); the Sharpe ratio is roughly between -0.4 and 1.8, so it could be luck."),
    ({"same": {"total_return": 0.36}}, "多赚的不是靠买卖时机", "比一直持有多 10.0 个百分点，但比同样仓位（平均 60%）少 6.0 个百分点；只说明过去，不代表以后。",
     "10.0 points ahead of holding, but 6.0 points behind the same exposure (60% on average); this is about the past only."),
    ({"strategy": {"sharpe_low": -0.4, "sharpe_high": 1.8}}, "分不清是不是运气",
     "比一直持有多 10.0 个百分点，比同样仓位（平均 60%）多 20.0 个百分点；夏普大约在 -0.4 到 1.8 之间，分不清是不是运气。", None),
    ({}, "这段历史里领先", "比一直持有多 10.0 个百分点，比同样仓位（平均 60%）多 20.0 个百分点；只说明过去，不代表以后。",
     "10.0 points ahead of holding, 20.0 points ahead of the same exposure (60% on average); this is about the past only."),
    ({"strategy": {"sharpe_low": None, "sharpe_high": None}}, "分不清是不是运气",
     "比一直持有多 10.0 个百分点，比同样仓位（平均 60%）多 20.0 个百分点；时间太短，算不出夏普的范围，分不清是不是运气。", None),
    # Ahead only when the lead over the same exposure is more than the luck of the best of all tries.
    ({"chance": 0.63, "tries": 49}, "分不清是不是运气", "比一直持有多 10.0 个百分点，比同样仓位（平均 60%）多 20.0 个百分点；试过 49 次，扣除碰巧的成分后，比同样仓位好的把握是 63%，要到 95% 才算数。",
     "10.0 points ahead of holding, 20.0 points ahead of the same exposure (60% on average); after 49 tries, less what luck explains, the chance that it beats the "
     "same exposure is 63%; it has to reach 95%."),
    ({"chance": 0.949, "tries": 1, "stocks": 29}, "分不清是不是运气", "比一直持有多 10.0 个百分点，比同样仓位（平均 60%）多 20.0 个百分点；试过 1 次、另外 29 只股票，扣除碰巧的成分后，比同样仓位好的把握是 94%，要到 95% 才算数。",
     None),
    ({"chance": 0.9}, "分不清是不是运气", "比一直持有多 10.0 个百分点，比同样仓位（平均 60%）多 20.0 个百分点；比同样仓位好的把握是 90%，要到 95% 才算数。", None),
    ({"chance": None}, "分不清是不是运气", "比一直持有多 10.0 个百分点，比同样仓位（平均 60%）多 20.0 个百分点；算不出比同样仓位好的把握，分不清是不是运气。", None),
    # Six dates in the code can have been read off the chart: never ahead, whatever the figures (DECISIONS 45).
    ({"typed": 63}, "日期是写进代码的", "比一直持有多 10.0 个百分点，比同样仓位（平均 60%）多 20.0 个百分点；代码里写了 63 个日期，如果是看着走势图挑的，这个结果说明不了什么。",
     "10.0 points ahead of holding, 20.0 points ahead of the same exposure (60% on average); 63 dates are written into the code; if they were picked from the "
     "chart, this result says nothing."),
    ({"typed": 5}, "这段历史里领先", "比一直持有多 10.0 个百分点，比同样仓位（平均 60%）多 20.0 个百分点；只说明过去，不代表以后。", None),
    # What only asked the calendar is judged like any other.
    ({"lookahead": LookAhead(12, 12, calendar=["2024-06-28"])}, "这段历史里领先", "比一直持有多 10.0 个百分点，比同样仓位（平均 60%）多 20.0 个百分点；只说明过去，不代表以后。", None),
    ({"single": True, "strategy": {"closed_trades": 1}}, "看不出好坏", "比一直持有多 10.0 个百分点，比同样仓位（平均 60%）多 20.0 个百分点；只买了一次，看不出是不是运气。", None),
    ({"chance": 0.63, "strategy": {"total_return": 0.15}}, "没有跑赢持有，但比同样仓位好",
     "比一直持有少 5.0 个百分点，但比同样仓位（平均 60%）多 5.0 个百分点；比同样仓位好的把握是 63%，要到 95% 才算数。", None),
    ({"chance": 0.2, "same": {"total_return": 0.36}}, "多赚的不是靠买卖时机", "比一直持有多 10.0 个百分点，但比同样仓位（平均 60%）少 6.0 个百分点；只说明过去，不代表以后。", None),
    # What lost money is not ahead of anything.
    ({"strategy": {"total_return": -0.05}, "hold": {"total_return": -0.3}, "same": {"total_return": -0.2}}, "亏得比持有少",
     "比一直持有多 25.0 个百分点，比同样仓位（平均 60%）多 15.0 个百分点；还是亏了 5.0%，不能算好。",
     "25.0 points ahead of holding, 15.0 points ahead of the same exposure (60% on average); it still lost 5.0%, which is not good."),
    ({"strategy": {"total_return": -0.05}, "hold": {"total_return": 0.1}, "same": {"total_return": -0.2}}, "没有跑赢持有，但比同样仓位好",
     "比一直持有少 15.0 个百分点，但比同样仓位（平均 60%）多 15.0 个百分点；还是亏了 5.0%，不能算好。", None),
    # Own code whose look-ahead check was cut short: nothing good is said of it.
    ({"lookahead": LookAhead(12, 4)}, "还没查完有没有用到未来数据", "比一直持有多 10.0 个百分点，比同样仓位（平均 60%）多 20.0 个百分点；代码有没有用到未来数据没有查完，这个结果先别当真。",
     "10.0 points ahead of holding, 20.0 points ahead of the same exposure (60% on average); whether the code uses future data was not checked to the end, so do not "
     "rely on this yet."),
    ({"lookahead": None, "same": {"total_return": 0.36}}, "还没查完有没有用到未来数据", "比一直持有多 10.0 个百分点，但比同样仓位（平均 60%）少 6.0 个百分点；代码有没有用到未来数据没有查完，这个结果先别当真。", None),
    ({"lookahead": LookAhead(12, 12, columns=["2024-06-03"])}, "可能用到了未来数据",
     "比一直持有多 10.0 个百分点，比同样仓位（平均 60%）多 20.0 个百分点；代码可能用到了后来的行情或价位，这个结果先别当真。",
     "10.0 points ahead of holding, 20.0 points ahead of the same exposure (60% on average); the code may use later prices or a price level that came later, so do "
     "not rely on this yet."),
    ({"lookahead": LookAhead(12, 4), "strategy": {"total_return": 0.05}}, "没有跑赢持有", "比一直持有少 15.0 个百分点，比同样仓位（平均 60%）少 5.0 个百分点；最深跌得少 10.0 个百分点。", None),
    ({"hold": {"total_return": None}}, "没有对照", "缺少一直持有的收益，没法和它比较；比同样仓位（平均 60%）多 20.0 个百分点。", None),
    ({"hold": {"total_return": None}, "same": {"total_return": None}}, "没有对照", "缺少一直持有的收益，没法比较。", None),
    ({"single": True, "strategy": {"total_return": 0.2, "closed_trades": 0}}, "就是一直持有", "这个方法买入后一直拿着，和对照的持有是同一回事。", None),
    ({"single": True, "strategy": {"total_return": 0.05, "closed_trades": 1}}, "没有跑赢持有", "比一直持有少 15.0 个百分点，比同样仓位（平均 60%）少 5.0 个百分点；最深跌得少 10.0 个百分点。", None),
]

# Every combination of what the sentence depends on: the difference to holding and to the same exposure (0: equal, None: nothing to compare with),
# the completed trades, the range of the Sharpe ratio, whether the method buys once by design.
TABLE = list(itertools.product((0.2, 0.0, -0.2, None), (0.1, 0.0, -0.1, None), (0, 4, 12), ((0.2, 2.1), (-0.4, 1.8), (None, None)), (False, True)))


def _title(ahead, over, trades, low, single):
    """The title as the review of the pages has it, written down once more."""
    if single and ahead == 0:
        return "就是一直持有"
    if trades < 10 and not single:
        return "看不出好坏"
    if ahead is None:
        return "没有对照"
    if ahead > 0:
        if over is not None and over <= 0:
            return "多赚的不是靠买卖时机"
        return "看不出好坏" if trades < 10 else "没有对照" if over is None else "这段历史里领先" if low else "分不清是不是运气"
    return "没有跑赢持有，但比同样仓位好" if over is not None and over > 0 else "没有跑赢持有"


def test_both_halves_are_said_in_every_combination():
    for ahead, over, trades, (low, high), single in TABLE:
        case = (ahead, over, trades, low, single)
        own = line(total_return=0.3, closed_trades=trades, sharpe_low=low, sharpe_high=high, exposure=0.42)
        core = {"strategy": own, "hold": None if ahead is None else line(total_return=0.3 - ahead), "same_exposure": None if over is None else line(total_return=0.3 - over)}
        out = build_trust(core=core, bought=True, data=CHECKED, events=0, report=GOOD, built_in=True, single=single, chance=0.97)
        text = out["text"].split("做了 ")[0]
        assert out["title"] == _title(ahead, over, trades, low if low and low > 0 else None, single), case
        assert not re.search("[一-鿿]", english(out["title"]) + english(out["text"])), case
        if out["title"] == "就是一直持有":
            continue
        assert text.count("。") == 1 and text.endswith("。"), f"{case}: one sentence, so that no half stands alone: {text}"
        words = {0.2: "比一直持有多 20.0 个百分点", 0.0: "和一直持有一样", -0.2: "比一直持有少 20.0 个百分点", None: None}[ahead]
        assert words is None or words in text, (case, text)
        words = {0.1: "比同样仓位（平均 42%）多 10.0 个百分点", 0.0: "和同样仓位（平均 42%）一样", -0.1: "比同样仓位（平均 42%）少 10.0 个百分点", None: None}[over]
        assert words is None or words in text, (case, text)
        assert ("，但" in text) == (None not in (ahead, over) and (ahead > 0) != (over > 0)), (case, text)
        lead = (ahead or 0) > 0 or (over or 0) > 0
        few = trades < 10 and (not single or (ahead or 0) > 0 and (over is None or over > 0))
        assert (out["title"] == "看不出好坏") == few and "看不出好坏" not in text, "the title says it, once"
        assert ("只买了一次" in text) == (few and single), "a method that buys once by design was right once"
        if lead and ahead is not None and not few and out["title"] != "没有对照":
            assert ("分不清是不是运气" in text) == (not (low and low > 0)), (case, text)
        if "分不清是不是运气" in text:
            assert "夏普" in text and lead, (case, text)


@pytest.mark.parametrize("known, title, chinese, translated", SENTENCES, ids=range(len(SENTENCES)))
def test_the_sentence_is_the_first_that_fits(known, title, chinese, translated):
    out = panel(**known)
    assert out["title"] == title and out["text"].startswith(chinese) and not re.search("[一-鿿]", english(out["title"]))
    tail = out["text"][len(chinese):]
    done = sum(item["status"] in ("ok", "warn", "bad") for item in out["checks"])
    assert tail == f"做了 {done} 项检查，{8 - done} 项没有做。"
    if translated:
        assert english(out["text"]) == f"{translated} {done} checks made, {8 - done} not made."


# ------------------------------------------------------------------ the verdict

@pytest.mark.parametrize("known, verdict", [
    ({}, "ok"), ({"tries": 9}, "ok"), ({"stocks": 30}, "ok"), ({"strategy": {"closed_trades": 4}}, "ok"), ({"unseen": Unseen("2024 年", 0.1, 0.2)}, "ok"), ({"built_in": True}, "ok"), ({"report": None}, "warn"), ({"running": (0, 13), "lookahead": None, "repeats": None}, "running"),
    ({"running": (0, 13), "lookahead": None, "repeats": None, "tries": 9}, "running"), ({"running": (1, 13), "repeats": False}, "bad"),
    ({"unseen": None, "single": True, "built_in": True}, "ok")])
def test_the_verdict(known, verdict):
    """warn is a doubt about the figures: data, books, fills, look-ahead. Many tries, few trades and an unseen part that was not won have words of
    their own (DECISIONS 64)."""
    assert panel(**known)["verdict"] == verdict


def test_many_tries_have_a_word_of_their_own():
    said = lambda **known: next(check for check in panel(**known)["checks"] if check["id"] == "tries")          # noqa: E731
    assert [said(**known).get("remark") for known in ({"tries": 3}, {"tries": 4}, {"tries": 1, "stocks": 3}, {"tries": 1, "elsewhere": 99})] == [None, "many_tries", "many_tries", None]


def test_a_setting_that_lost_where_it_was_not_chosen_is_not_called_ahead():
    """A search said "it did not keep ahead" and the page of the same setting "ahead in this history" (lu-9)."""
    out = panel(unseen=Unseen("2024", 0.213, 0.502))
    assert out["title"] == "后面没有跑赢" and "但在挑选时没见过的 2024 里，比同样仓位少 28.9 个百分点。" in out["reason"] and "比一直持有多" in out["reason"]
    assert not re.search("[一-鿿]", english(out["text"]))
    for other in (Unseen("2024 年", 0.12, 0.10), Unseen("2024 年", 0.1, 0.5, chosen=False), Unseen("2024 年", None, None), None):
        assert panel(unseen=other)["title"] == "这段历史里领先", other


def test_tries_on_other_stretches_stand_beside_the_title():
    """28 looks at one stock through seven windows, and no page said more than four (lu-6). They are named, not counted."""
    for count in (0, 4, 5, 24):
        out = panel(elsewhere=count)
        assert out["title"] == "这段历史里领先" and (f"这只股票在别的时间段还试过 {count} 次。" in out["reason"]) == (count >= 5)
    assert "别的时间段" not in panel(elsewhere=24, chance=0.5)["reason"], "only a good word needs it"


def test_an_old_result():
    out = legacy_trust()
    assert (out["verdict"], out["title"], out["text"]) == ("bad", "旧算法，收益不可靠", "当时用的是数据商改过的价格，分红没有算对。请重新运行。做了 0 项检查，8 项没有做。")
    assert english(out["title"]) == "Old method, returns unreliable" and {item["status"] for item in out["checks"]} == {"skipped"}
    assert legacy_trust({"id": "data", "status": "warn", "title": "数据", "text": "x", "evidence": []})["checks"][0]["status"] == "warn"


def test_nothing_known_is_not_a_good_result():
    """A panel made of nothing says that nothing was checked."""
    core = {"strategy": line(), "hold": None, "same_exposure": None}
    out = build_trust(core=core, bought=True, built_in=False)
    assert out["verdict"] == "warn" and [item["status"] for item in out["checks"]] == ["unknown"] * 5 + ["ok", "skipped", "ok"]


def test_before_the_first_rerun_the_checks_are_running():
    out = panel(running=(0, 13), lookahead=None, repeats=None)
    assert check(out, "lookahead")["text"] == "正在换掉后面的行情重跑（0/13）。" and check(out, "repeat")["status"] == "running"


def test_a_method_that_does_not_repeat_cannot_be_tested_for_future_data():
    out = panel(repeats=False, lookahead=LookAhead(12, 3, [("2024-06-03", [])]))
    assert check(out, "lookahead")["status"] == "skipped" and check(out, "repeat")["status"] == "bad"


# ------------------------------------------------------------------ evidence

def test_evidence_names_the_day_and_what_was_found():
    out = panel(report=report(problem("cash", got=10.0, expected=12.5), problem("shares", got=300, expected=200, date="2024-03-05"), problem("outside_day", got=9.87),
                              problem("missed_fill", expected={"quantity": 200, "price": 9.8})))
    books, rules = check(out, "books"), check(out, "rules")
    assert [(item["date"], item["text"]) for item in books["evidence"]] == [("2024-03-04", "现金：¥10.00 和 ¥12.50"), ("2024-03-05", "持股：300 和 200")]
    assert [item["text"] for item in rules["evidence"]] == ["成交价 9.87 不在当天最低价和最高价之间", "委托到了价却没有成交"]
    assert out["title"] == "不能用" and out["text"].startswith("两套程序对不上")


def test_a_wrong_word_about_an_order_is_a_warning():
    """No fill and no amount depends on why an order says it did not fill."""
    out = panel(report=report(problem("wrong_reason", got="limit_up", expected=["volume_cap"]), problem("status", got="rejected")))
    rules = check(out, "rules")
    assert rules["status"] == "warn" and rules["text"] == "2 个委托写明的结果和另一套程序的判断不一样；成交和金额都对得上。"
    assert [item["text"] for item in rules["evidence"]] == ["委托 o00001 写的是：涨停买不进", "委托 o00001 写的是：被拒"]
    assert check(panel(report=report(problem("wrong_reason", got="limit_up"), problem("missed_fill"))), "rules")["status"] == "bad"


def test_what_the_referee_left_open_is_said():
    left = report(unchecked=[{"code": "reverse_split_lots", "date": "2024-03-04", "symbol": None}, {"code": "limit_doubted", "date": None, "symbol": None}])
    out = panel(report=left)
    books, rules = check(out, "books"), check(out, "rules")
    assert books["status"] == rules["status"] == "unknown" and "还有没核对到的" in books["text"] and len(books["evidence"]) == 1


def test_evidence_is_not_endless():
    out = panel(report=report(*[problem("cash", got=1.0, expected=2.0)] * 500))
    assert len(check(out, "books")["evidence"]) == trust.MOST_EVIDENCE


@pytest.mark.parametrize("code", sorted(set(trust.referee_codes())))
def test_every_code_of_the_referee_has_words(code):
    """Each can stand in a panel, in both languages, without a hole."""
    for got, expected in ((3, 5), (None, None), ("limit_up", ["volume_cap"]), (1.5, {"quantity": 100, "price": 2.0})):
        out = panel(report=report(problem(code, got=got, expected=expected, field="market")))
        assert out["verdict"] in ("bad", "warn") and all(item["text"] for item in out["checks"])
        assert not re.search("[一-鿿]", english(out["text"])), english(out["text"])


def test_words_that_promise_too_much_are_never_used():
    with open(trust.__file__, encoding="utf8") as source:
        texts = re.findall(r'"([^"]*[一-鿿][^"]*)"', source.read())
    allowed = "旧算法，收益不可靠"                             # of the contract, and it promises nothing
    assert len(texts) > 80
    for text in texts:
        assert text == allowed or not re.search("有效|可靠|可信|验证通过|没有未来函数|稳赚|最优", text), text


def test_a_row_of_a_list_is_ahead_exactly_when_the_title_of_its_page_says_so():
    """a1-2: of 30 rows called ahead with 97 to 99 % on random walks, the pages of 25 said that it could be luck. Four thousand random results, asked both ways."""
    import random

    import numpy as np

    from backtesting.analyzer import robust
    from backtesting.sweep_stock import verdict_of_one
    dice, ahead = random.Random(5), 0
    noise = np.random.default_rng(5).standard_normal(1000)
    noise = (noise - noise.mean()) / noise.std(ddof=1)
    for _ in range(4000):
        own, hold, same = (round(dice.uniform(-0.3, 0.6), 4) for _ in range(3))
        around = dice.choice([None, (round(dice.uniform(-0.3, 0.6), 3), 1.8), (0.4, 1.8)])
        count, typed, tries, stocks = dice.choice([4, 10, 32]), dice.choice([0, 0, 5, 6]), dice.choice([1, 7, 40]), dice.choice([0, 0, 3])
        active = noise + dice.choice([0.03, 0.08, 0.15])
        chance = robust.chance_of(active, tries + stocks)
        title = panel(strategy={"total_return": own, "closed_trades": count, "sharpe_low": around and around[0], "sharpe_high": around and around[1]},
                      hold={"total_return": hold}, same={"total_return": same}, chance=chance, typed=typed, tries=tries, stocks=stocks)["title"]
        row = verdict_of_one({"fills": 40, "closed_trades": count, "total_return": own, "same_exposure_return": same}, hold, active, tries, stocks, around=around, typed=typed)
        assert (title == trust.LEADS) == (row["code"] == "ahead"), (title, row)
        ahead += title == trust.LEADS
    assert ahead > 40


# ------------------------------------------------------------------ what is no doubt

LEVEL = [{"only": "before", "date": "2024-05-02", "side": "buy", "quantity": 100}]


def test_what_only_rounding_changes_keeps_its_title_and_the_remark():
    """KO, a noted cost rounded to a cent: the program had found that only rounding was left, and the title still said 可能用到了未来数据."""
    out = panel(lookahead=LookAhead(12, 12, times=40.25, level=LEVEL, few=True, rounding=True))
    assert out["title"] == "这段历史里领先" and out["verdict"] == "warn"
    looked = check(out, "lookahead")
    assert (looked["status"], looked["remark"], looked["fix"]) == ("warn", "rounding", trust.REAL_PRICES)
    assert "请换成“真实价格”再测一遍。" in out["text"], "numbers known afterwards can look like rounding"
    assert panel(lookahead=LookAhead(12, 12, times=40.25, level=LEVEL, few=True))["title"] == "可能用到了未来数据", "a few of many is not known to be rounding"
    assert panel(lookahead=LookAhead(12, 12, times=40.25, level=LEVEL))["title"] == "不能用"


def test_days_the_second_source_does_not_have_are_no_doubt():
    """AAPL, 2017 to 2019: 503 of 755 days compared, all alike, and nobody has the rest. The list said 有疑问."""
    second = lambda **detail: DataCheck("second_source", "unknown", "和第二来源核对", "755 天里比了 503 天。", detail=detail)          # noqa: E731
    most = dict(partly=True, days=755, compared=503, unasked=0)
    out = panel(data=[*CHECKED[:3], second(**most)])
    assert out["verdict"] == "ok" and check(out, "data")["status"] == "unknown"
    for doubtful in (dict(most, compared=1), dict(most, compared=377), dict(most, unasked=1)):
        out = panel(data=[*CHECKED[:3], second(**doubtful)])
        assert out["verdict"] == "warn" and "remark" not in check(out, "data"), "one day of 755, or days that nobody asked for yet"
    assert panel(data=[*CHECKED[:3], second()])["verdict"] == "warn", "nothing was compared at all"
    doubt = DataCheck("moves", "warn", "涨跌是否合理", "跳空", count=1)
    assert panel(data=[*CHECKED[:3], second(**most), doubt])["verdict"] == "warn"
    assert panel(data=[*CHECKED[:2], DataCheck("events", "unknown", "分红", "没有问过。"), second(**most)])["verdict"] == "warn", "another thing nobody looked at"


def test_nobody_picks_holding_for_its_luck_and_what_never_bought_did_not_fail_to_sell():
    assert check(panel(tries=20), "tries")["remark"] == "many_tries" and "remark" not in check(panel(tries=20, single=True), "tries")
    assert check(panel(bought=False, sold=False, strategy={"closed_trades": 0}), "sample")["text"] == "这段时间一次都没有买入。"
    assert check(panel(sold=False, strategy={"closed_trades": 0}), "sample")["text"].startswith("一直没有卖出")
