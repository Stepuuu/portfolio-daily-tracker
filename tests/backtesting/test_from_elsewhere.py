"""strategies/from_elsewhere.py: what is said to somebody who pastes a strategy of another platform, a formula or a sentence. All texts are invented."""
import re

import pytest

from backtesting.strategies import from_elsewhere
from backtesting.strategies.static_check import check

JOINQUANT = '''# 导入函数库
from jqdata import *


def initialize(context):
    set_benchmark('000300.XSHG')
    set_option('use_real_price', True)
    set_order_cost(OrderCost(close_tax=0.001, min_commission=5), type='stock')
    log.info('start')
    g.security = '000001.XSHE'
    run_daily(market_open, time='open')


def market_open(context):
    close_data = attribute_history(g.security, 5, '1d', ['close'])
    ma5 = close_data['close'].mean()
    cash = context.portfolio.available_cash
    if close_data['close'][-1] > 1.01 * ma5 and cash > 0:
        order_value(g.security, cash)
    elif context.portfolio.positions[g.security].closeable_amount > 0:
        order_target(g.security, 0)
'''

RICEQUANT = '''def init(context):
    context.s1 = "000001.XSHE"


def handle_bar(context, bar_dict):
    prices = history_bars(context.s1, 20, '1d', 'close')
    if prices[-1] > prices.mean():
        order_target_percent(context.s1, 1)
'''

BACKTRADER = '''import backtrader as bt


class SmaCross(bt.Strategy):
    params = dict(pfast=10, pslow=30)

    def log(self, txt):
        print(self.datas[0].datetime.date(0).isoformat(), txt)

    def __init__(self):
        self.dataclose = self.datas[0].close
        self.order = None
        sma1 = bt.ind.SMA(period=self.p.pfast)
        sma2 = bt.ind.SMA(period=self.params.pslow)
        self.crossover = bt.ind.CrossOver(sma1, sma2)

    def notify_order(self, order):
        self.order = None

    def next(self):
        if self.order:
            return
        if self.dataclose[0] > self.dataclose[-1] and self.crossover > 0:
            self.order = self.buy(size=100)


if __name__ == '__main__':
    cerebro = bt.Cerebro()
    cerebro.addstrategy(SmaCross)
    cerebro.broker.setcash(100000.0)
    cerebro.run()
'''


def told(source):
    return [(item["line"], item["message"], item["hint"]) for item in check(source).problems]


def on(source, words):
    """The line of the first place these words stand in."""
    return next(number for number, line in enumerate(source.splitlines(), 1) if words in line)


@pytest.mark.parametrize("source, words, message, hint", [
    (JOINQUANT, "jqdata", "没有 jqdata", "from backtesting.write import *"),
    (JOINQUANT, "jqdata", "聚宽", "class"),
    (JOINQUANT, "def initialize", "initialize 在这里不会被调用", "def init(self):"),
    (JOINQUANT, "set_benchmark", "set_benchmark", "页面上方选"),
    (JOINQUANT, "OrderCost", "OrderCost", "页面上方选"),
    (JOINQUANT, "log.info", "log 是别处", "self.log("),
    (JOINQUANT, "g.security", "g 是别处", "self.…"),
    (JOINQUANT, "run_daily", "run_daily", "每个交易日收盘后"),
    (JOINQUANT, "def market_open", "market_open 在这里不会被调用", "def next(self):"),
    (JOINQUANT, "attribute_history", "attribute_history", "self.data.history(20)"),
    (JOINQUANT, "available_cash", "context.portfolio.available_cash", "self.cash"),
    (JOINQUANT, "positions", "context.portfolio.positions", "self.position.quantity"),
    (JOINQUANT, "order_value", "order_value", "self.buy(amount=20000)"),
    (JOINQUANT, "order_target(", "order_target", "self.close()"),
    (RICEQUANT, "def init", "init 在这里不会被调用", "def init(self):"),
    (RICEQUANT, "def handle_bar", "handle_bar 在这里不会被调用", "def next(self):"),
    (RICEQUANT, "history_bars", "history_bars", "self.data.history(20)"),
    (RICEQUANT, "order_target_percent", "order_target_percent", "self.buy(weight=0.5)"),
    (BACKTRADER, "import backtrader", "backtrader", "from backtesting.write import *"),
    (BACKTRADER, "params =", "params", "pfast = Param(10)；pslow = Param(30)"),
    (BACKTRADER, "def log", "log 在这里不用自己写", "self.log("),
    (BACKTRADER, "def __init__", "不要写 __init__", "def init(self):"),
    (BACKTRADER, "self.datas[0].close", "self.datas", "self.data.close"),
    (BACKTRADER, "self.params", "self.params", "self.p"),
    (BACKTRADER, "bt.ind.SMA", "bt.ind.SMA", "self.I.sma(20)"),
    (BACKTRADER, "CrossOver", "CrossOver", "cross_above(a, b)"),
    (BACKTRADER, "def notify_order", "notify_order", "on_trade"),
    (BACKTRADER, "dataclose[0]", "[0]", "self.dataclose(1)"),
    (BACKTRADER, "size=100", "self.buy 没有 size", "quantity"),
    (BACKTRADER, "__main__", "cerebro", "页面上方选"),
])
def test_the_words_of_other_platforms_are_translated_where_they_stand(source, words, message, hint):
    line = on(source, words) if words != "self.datas[0].close" else 8           # said once, at the first place
    assert any(line == at and message in said and hint in (help or "") for at, said, help in told(source)), told(source)


@pytest.mark.parametrize("source", [JOINQUANT, RICEQUANT, BACKTRADER])
def test_a_foreign_strategy_gets_no_misleading_hint(source):
    problems = told(source)
    assert not any("先给它一个值再用" in (hint or "") or "没有参数" in message or "函数的名字要是 position" in message for _, message, hint in problems)
    assert len(problems) == len({(line, message) for line, message, _ in problems}) <= 20
    assert not check(source).ok


def test_what_the_hints_say_can_be_run_here():
    """The hints followed to the letter: the strategy of backtrader and the one of 聚宽 as they are written here."""
    for source in ('''from backtesting.write import *


class SmaCross(Strategy):
    pfast = Param(10)
    pslow = Param(30)

    def init(self):
        self.sma1 = self.I.sma(self.p.pfast)
        self.sma2 = self.I.sma(self.p.pslow)

    def next(self):
        if self.data.close > self.data.close(1) and cross_above(self.sma1, self.sma2):
            self.buy(quantity=100)
            self.log("买")
''', '''from backtesting.write import *


class 我的策略(Strategy):
    def init(self):
        self.ma = self.I.sma(5)

    def next(self):
        week = self.data.history(5)
        if self.data.close > 1.01 * self.ma and self.cash > 0 and len(week) == 5:
            self.buy(amount=self.cash)
        elif self.position.quantity > 0 and self.position.days >= 1 and self.position.avg_cost > 0:
            self.close()
        self.plot("总资产", self.equity)
'''):
        assert told(source) == []


def test_a_single_word_from_elsewhere_in_a_strategy_of_ours():
    source = ('from backtesting.write import *\n\n\nclass 我的(Strategy):\n    def next(self):\n        if self.datas[0].close > 5 and context.portfolio.cash > 0:\n'
              '            order_target_percent(1.0)\n        order_book = 3\n        self.log(order_book)\n')
    assert [(line, hint) for line, _, hint in told(source)] == [
        (6, "写成 self.data，例如 self.data.close。"), (6, "可用的现金写 self.cash。"), (7, "满仓写 self.buy()，半仓写 self.buy(weight=0.5)，全部卖出写 self.close()。")]


def test_names_that_are_somebodys_own_stay_unmarked():
    """history, record, g and order are fine names for a variable or a function of one's own."""
    source = ('from backtesting.write import *\n\n\ndef history(bars, g):\n    return sma(bars.close, g)\n\n\ndef position(bars):\n    order = history(bars, 20)\n'
              '    context = {"cash": 1}\n    return bars.close > order * context["cash"]\n')
    assert told(source) == []


def test_waiting_for_an_order_that_never_comes_back_is_told_in_a_strategy_of_ours_too():
    body = "        if self.order:\n            return\n        if self.data.close > 5:\n            self.order = self.buy()\n"
    source = "from backtesting.write import *\n\n\nclass A(Strategy):\n    def init(self):\n        self.order = None\n\n    def next(self):\n" + body
    assert [(line, message) for line, message, _ in told(source)] == [(9, "self.order 记下以后一直成立，后面的代码再也不会运行")]
    assert told(source.replace("self.order = self.buy()", "self.buy()")) == []


TEXTS = [
    ("我想在股价跌破 20 日均线的时候卖出，\n涨回来再买。\n", "这是一段文字，不是代码", "用规则"),
    ("策略：收盘价大于20日均线时买入，否则空仓。", "这是一段文字，不是代码", "用规则"),
    ("收盘价大于20日均线时买入", "这是一段文字，不是代码", "用规则"),
    ("Buy when the close is above its 20 day average and sell when it falls below", "这是一段文字，不是代码", "用规则"),
    ("```python\nfrom backtesting.write import *\n\ndef position(bars):\n    return bars.close > 5\n```\n", "标记代码用的 ```", "删掉"),
    ("MA20:=MA(CLOSE,20);\nB:CROSS(C,MA20);\n", "通达信", "sma(bars.close, 20)"),
    ("//@version=5\nstrategy(\"x\", overlay=true)\nfast = ta.sma(close, 10)\n", "Pine", "cross_above(a, b)"),
]


@pytest.mark.parametrize("text, message, hint", TEXTS)
def test_what_is_no_code_is_told_so_and_what_to_do_instead(text, message, hint):
    report = check(text)
    assert len(report.problems) == 1 and not report.ok
    problem = report.problems[0]
    assert problem["kind"] == "load" and problem["line"] == 1 and message in problem["message"] and hint in problem["hint"]


def test_a_sentence_inside_a_strategy_is_marked_and_the_strategy_is_not_called_a_text():
    source = "from backtesting.write import *\n\n\ndef position(bars):\n    跌破均线就卖出，不要犹豫\n    return bars.close > 5\n"
    [problem] = check(source).problems
    assert (problem["line"], problem["message"], problem["hint"]) == (5, "这一行是文字，不是代码", "要留着，就在这一行最前面加 #；不要就删掉。")


@pytest.mark.parametrize("source", [
    "x = 1  # 今天的收盘价大于均线时买入，跌破就卖出\n", "均线天数 = 20\n", 'print("收盘价大于均线时买入 跌破就卖出")\n', "def 收盘价大于均线(bars):\n    return 1\n",
    "class 我的均线策略:\n    pass\n", "# 这是我的第一个策略，什么都还没有写\n", '"""我的第一个策略，什么都还没有写。"""\n', "for 天数 in range(3):\n    pass\n",
    "from numpy import array as numbers\n", "if 1:\n    pass\nelse:\n    pass\n", "(1, 2)\n", "@staticmethod\ndef x(): pass\n",
])
def test_code_with_chinese_names_and_comments_is_no_prose(source):
    assert from_elsewhere.not_code(source) is None
    assert not any("文字，不是代码" in message for _, message, _ in told(source))


def test_the_templates_are_no_text_from_elsewhere():
    from backtesting.strategies import templates
    for item in templates.listed():
        assert from_elsewhere.not_code(item["code"]) is None and not re.search("别处", str(told(item["code"])))


def test_a_class_that_uses_the_word_of_a_function_is_told_the_one_of_a_class():
    source = "from backtesting.write import *\n\n\nclass 我的策略(Strategy):\n    def next(self):\n        if self.bars.close > 10:\n            self.buy()\n"
    problem, = check(source).problems
    assert problem["line"] == 6 and "self.data.close" in problem["hint"]
