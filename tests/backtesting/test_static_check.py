"""strategies/static_check.py: what is said about a file without running it, on which line and column, and what the page has to know of it."""
import pytest

from backtesting.strategies import static_check
from backtesting.strategies.static_check import check, errors

HEAD = "from backtesting.write import *\n"


def function(*lines, args="bars"):
    return HEAD + f"def position({args}):\n" + "".join(f"    {line}\n" for line in lines)


def method(*lines, init="self.ma = self.I.sma(self.days)"):
    """``lines`` are lines 7, 8 ... of the file."""
    return HEAD + "class Mine(Strategy):\n    days = Param(20, 5, 60, '天数')\n    def init(self):\n        " + init + "\n    def next(self):\n" + \
        "".join(f"        {line}\n" for line in lines)


GOOD = [
    function("return sma(bars.close, 10) > sma(bars.close, 30)"),
    function("ma = sma(bars.close, days)", "return (bars.close > ma) & (bars.volume > 2 * bars.volume.rolling(20).mean())", args='bars, days=Param(20, 5, 120, "天数")'),
    function("window = bars.close.rolling(20)", "top = window.max()", "return bars.close >= top"),
    function("import numpy as np", "return np.where(bars.close > bars.close.shift(1), 1, 0)"),
    function("out = [0.0]", "for i in range(1, len(bars)):", "    out.append(1.0 if bars.close.iloc[i] > bars.close.iloc[i - 1] else out[-1])", "return out"),
    function("rows = [x for x in range(3)]", "return bars.close > max(rows)"),
    method("if self.data.close > self.ma and not self.position:", "    self.buy(stop_pct=8)", "elif self.data.close < self.ma(1):", "    self.close()"),
    method("top, middle, low = self.I.boll(20)", "for item in (top, low):", "    self.log(item)", "self.plot('x', self.p.days)"),
    HEAD + "import math\nLIMIT = 3\n\ndef helper(x):\n    return x * LIMIT\n\nclass Mine(Strategy):\n    def next(self):\n        self.count = getattr(self, 'count', 0) + helper(1)\n"
           "        if self.count > math.pi:\n            self.buy()\n",
    "from backtesting.strategies.base import Strategy\nfrom backtesting.factors.technical import TechnicalFactors\n\nclass Old(Strategy):\n    name = '旧'\n    parameters = {'n': 5}\n"
    "    def on_init(self):\n        self.sma_col = 'x'\n        self.data.add_factor(self.sma_col, TechnicalFactors.sma(self.data.get_series('close'), self.parameters['n']))\n"
    "    def on_bar(self):\n        if self.data.close(0) > self.data.get_factor(self.sma_col, 1) and not self.get_position():\n            self.buy(pct_cash=0.9)\n",
]


@pytest.mark.parametrize("source", GOOD)
def test_nothing_is_said_about_a_file_that_is_right(source):
    report = check(source)
    assert report.problems == [] and report.ok and report.form in ("function", "class", "legacy")


def marked(source, problem):
    """The letters a problem marks."""
    line = source.splitlines()[problem["line"] - 1]
    return line[(problem["column"] or 1) - 1:(problem["end_column"] or len(line) + 1) - 1]


# (source, kind, line, the letters that are marked or None, words of the message, words of the hint)
SYNTAX = [
    (HEAD + "def position(bars)\n    return 1\n", 2, " ", "少了冒号", "英文冒号"),
    (method("if self.data.close > self.ma", "    self.buy()"), 7, None, "少了冒号", ""),
    (method("if self.position：", "    self.close()"), 7, "：", "中文符号 ：", "英文的 :"),
    (function("return sma(bars.close， 5) > 1"), 3, "，", "中文符号 ，", "英文的 ,"),
    (method("self.log(“买”)"), 7, "“", "中文符号 “", '英文的 "'),
    (method('self.log("买”)'), 7, "”", "引号是中文的 ”", ""),
    (method("self.log('买)"), 7, None, "少了一个引号", ""),
    (method("if self.position:", "self.close()"), 8, None, "第 7 行的冒号后面", "pass"),
    (method("x = 1", "   self.buy()"), 8, None, "缩进多了", ""),
    (HEAD + "class A(Strategy):\n    def next(self):\n        x = 1\n      y = 2\n", 5, None, "对不上", "4 个空格"),
    (HEAD + "class A(Strategy):\n    def next(self):\n        if self.position:\n\t\tself.close()\n", 5, None, "混用了 Tab", ""),
    (method("if self.days = 5:", "    self.buy()"), 7, "self.days", "两个等号", ""),
    (method("if self.position:", "    self.close()", "else if self.days > 5:", "    self.buy()"), 9, "else if", "没有 else if", "elif"),
    (method("if self.days > 5 && self.days < 9:", "    self.buy()"), 7, "&&", "没有 &&", "and"),
    (method("if self.days > 5 || self.days < 9:", "    self.buy()"), 7, "||", "没有 ||", "or"),
    (method("if self.days => 5:", "    self.buy()"), 7, "=>", "写反了", ">="),
    (method("if !self.position:", "    self.buy()"), 7, None, "没有 !", "not"),
    (method("self.count++"), 7, None, "没有 ++", "+= 1"),
    (method("self.buy(stop_pct=8", "self.log('x')"), 7, "(", "没有对应的 )", ""),
    (method("self.buy())"), 7, ")", "前面没有对应的左括号", ""),
    (method("self.buy(stop_pct=8, 0.5)"), 7, None, "没有名字的一项要写在前面", ""),
    (method("self.buy(stop_pct=8%)"), 7, "8%", "不能写 8%", "stop_pct=8"),
    (method("print '买'"), 7, None, "print 要加括号", "self.log"),
    (method("self.days + 1 = 5"), 7, None, "等号左边要是一个名字", ""),
    (method("x = 5日"), 7, None, "数字写得不对", ""),
    (HEAD + "return 5\n", 2, None, "return 写在了不该写的地方", "缩进"),
    (">>> x = 1\n", 1, None, "开头有 >>>", ""),
    (method("买入 茅台"), 7, None, "是文字，不是代码", "最前面加 #"),
    (method("self days 5"), 7, None, "看不懂", ""),
]


@pytest.mark.parametrize("source, line, letters, words, hint", SYNTAX)
def test_text_that_python_cannot_read(source, line, letters, words, hint):
    report = check(source)
    assert not report.ok and len(report.problems) == 1
    problem = report.problems[0]
    assert (problem["kind"], problem["level"], problem["line"]) == ("syntax", "error", line)
    assert words in problem["message"] and hint in (problem["hint"] or "")
    if letters is not None and letters.strip():
        assert marked(source, problem) == letters


ERRORS = [
    (function("return bars.clsoe > 5"), "name", 3, "clsoe", "bars 里没有 clsoe", "bars.close"),
    (function("return smaa(bars.close, 5) > 5"), "name", 3, "smaa", "没有 smaa 这个名字", "是不是 sma"),
    (function("fast = 5", "return bars.close > fats"), "name", 4, "fats", "没有 fats", "fast"),
    (function("return true"), "name", 3, "true", "没有 true", "True"),
    ("def position(bars):\n    return sma(bars.close, 5) > 5\n", "name", 2, "sma", "没有 sma", "from backtesting.write import sma"),
    (function("return np.where(bars.close > 5, 1, 0)"), "name", 3, "np", "没有 np", "import numpy as np"),
    (function("return close > 5"), "name", 3, "close", "没有 close", "bars.close"),
    (method("if ma > 5: self.buy()"), "name", 7, "ma", "没有 ma", "self.ma"),
    (method("buy()"), "name", 7, "buy", "没有 buy", "self.buy"),
    (method("self.closs()"), "name", 7, "closs", "self 里没有 closs", "self.close"),
    (method("self.data.clsoe"), "name", 7, "clsoe", "self.data 里没有 clsoe", "self.data.close"),
    (method("self.x = self.data.sma(5)"), "name", 7, "sma", "self.data 里没有 sma", "self.I.sma(…)"),
    (method("self.x = self.p.day"), "name", 7, "day", "没有参数 day", "self.p.days"),
    (method("self.x = self.position.qty"), "name", 7, "qty", "self.position 里没有 qty", "self.position.quantity"),
    (method("pass", init="self.ma = self.I.ma(5)"), "name", 5, "ma", "没有 ma 这个指标", "self.I.sma"),
    (method("if self.close > self.ma: self.buy()"), "name", 7, "self.close", "self.close 是卖出", "self.data.close"),
    (method("self.buy"), "name", 7, "self.buy", "少了括号", "self.buy()"),
    (method("x == 5"), "name", 7, "x", "== 是比较", "一个等号"),
    (method("foo(1) > 5"), "name", 7, "foo", "没有 foo", ""),
    (method("self.buy(stop_loss=8)"), "order", 7, "stop_loss=8", "没有 stop_loss 这一项", "stop_pct"),
    ("import os\n" + method("pass"), "import", 1, "import os", "不能引用 os", "文件、网络"),
    ("import talib\n" + method("pass"), "import", 1, None, "不能引用 talib", "self.I.sma(20)"),
    ("from backtesting.write import Strategi\n" + GOOD[0], "import", 1, None, "没有 Strategi", "Strategy"),
    (method("open('a')"), "refused", 7, "open('a')", "不能用 open（读写文件）", "self.log"),
    (method("exit()"), "refused", 7, None, "不能用 exit", "return"),
    (method("import pandas as pd", "pd.read_csv('a')"), "refused", 8, None, "不能读写文件（read_csv）", ""),
    (function("return bars.close.shift(-1) > bars.close"), "future", 3, "bars.close.shift(-1)", "shift(-1) 是以后的数据", "shift(1)"),
    (function("return bars.close.rolling(5, center=True).mean() > 5"), "future", 3, None, "center=True", ""),
    (function("return bars.close.bfill() > bars.open"), "future", 3, None, "bfill", "ffill"),
    (method("self.x = self.data.close(-1)"), "future", 7, "self.data.close(-1)", "self.data.close(-1) 是以后的数据", "self.data.close(1)"),
    (method("self.x = self.data._df"), "future", 7, "_df", "以后的数据", "self.I.sma"),
    (function("return bars.close > 5 and bars.volume > 5"), "runtime", 3, None, "不能用 and", "&"),
    (function("return not bars.close > 5"), "runtime", 3, None, "不能用 not", "~"),
    (function("return bars.close > sma(bars.close, 5) & bars.volume > 0"), "runtime", 3, None, "没有加括号", ""),
    (method("while True:", "    x = 1"), "timeout", 7, None, "没有出口", "break"),
    (function("sma(bars.close, 5)"), "load", 2, None, "没有 return", "return"),
    (function("return 1", args=""), "load", 2, None, "要先写 bars", "def position(bars):"),
    (function("return bars.close > n", args="bars, n"), "load", 2, "n", "参数 n 没有默认值", "Param"),
    (function("return bars.close > n", args="bars, n=Param(5, 10, 20, 'n')"), "load", 2, None, "不在 10 到 20 之间", ""),
    (HEAD + "def postion(bars):\n    return bars.close > 5\n", "load", 2, None, "名字要是 position", ""),
    (HEAD + "class A:\n    def next(self):\n        pass\n", "load", 2, None, "class A 不是策略", "class A(Strategy):"),
    (HEAD + "class A(Strategy):\n    def nxt(self):\n        pass\n", "load", 3, None, "没有写 next(self)", "把 nxt 改名为 next"),
    (HEAD + "class A(Strategy):\n    def next():\n        pass\n", "load", 3, None, "少了 self", "def next(self):"),
    (HEAD + "class A(Strategy):\n    def __init__(self):\n        self.x = 1\n    def next(self):\n        pass\n", "load", 3, None, "不要写 __init__", "init(self)"),
    (HEAD + "class A(Strategy):\n    def position(self, bars):\n        return 1\n", "load", 3, None, "写在了 class 里面", ""),
    (HEAD + "class A(Strategy):\n    def close(self):\n        pass\n    def next(self):\n        pass\n", "name", 3, None, "close 是系统的名字", "my_close"),
    ("", "load", None, None, "文件是空的", "def position(bars):"),
    ("x = 1\n", "load", None, None, "没有找到策略", ""),
]


@pytest.mark.parametrize("source, kind, line, letters, words, hint", ERRORS)
def test_a_mistake_is_found_with_its_place(source, kind, line, letters, words, hint):
    report = check(source)
    assert not report.ok
    problem = next(item for item in report.problems if item["level"] == "error")
    assert (problem["kind"], problem["line"]) == (kind, line), report.problems
    assert words in problem["message"] and hint in (problem["hint"] or "")
    if letters is not None:
        assert marked(source, problem) == letters


@pytest.mark.parametrize("source, line, words", [
    (function("return bars.close < bars.close.max() * 0.8"), 3, "max() 把整段行情都算进去了"),
    (function("ma = bars.close", "return bars.close > ma.mean()"), 4, "mean() 把整段"),
    (function("import numpy as np", "return bars.close > np.mean(bars.close)"), 4, "mean() 把整段"),
    (function("return bars.close > bars.close.iloc[-1]"), 3, "最后一天的值"),
    (function("x = bars.close.values", "return [x[i + 1] > x[i] if i < len(x) - 1 else 0 for i in range(len(x))]"), 4, None),
    (function("return bars.close.iloc[::-1] > 5"), 3, "时间倒过来"),
    (function("return bars.close > 100"), 3, "bars.close 是复权后的价格"),
    (method("import datetime", "self.x = datetime.date.today()"), 8, "是今天，不是回测走到的那一天"),
])
def test_signs_of_future_data_are_warnings(source, line, words):
    report = check(source)
    assert report.ok
    if words is None:                                        # not seen by this check: the look-ahead test of the run finds it
        assert report.problems == []
        return
    [problem] = report.problems
    assert (problem["level"], problem["kind"], problem["line"]) == ("warning", "future", line) and words in problem["message"]


PIECES = ["self", ".", "(", ")", "[", "]", ":", ",", "=", "==", ">", "-", "-1", "*", "**", "x", "None", "not ", "and ", "lambda x: ", "for x in ", "if ", "else ", "\n", "\n    ",
          "    ", "return ", "await ", "yield ", "@", "'", '"', "{", "}", "% ", ":=", "del ", "global x", "import os", "，", "买", "\t", "\\", "#", "f'{x}'", "0", "class ", "def "]


@pytest.mark.parametrize("seed", range(8))
def test_nonsense_never_breaks_the_check(seed):
    """Working files with a few pieces removed, repeated and thrown in: an answer every time, with places that exist."""
    import random
    rng, sources = random.Random(seed), [*GOOD, *(row[0] for row in ERRORS)]
    for _ in range(150):
        text = rng.choice(sources)
        for _ in range(rng.randint(1, 4)):
            at, size = rng.randrange(len(text) + 1), rng.choice([0, 0, 1, 1, 3, 8])
            text = text[:at] + rng.choice(["", *PIECES, text[at:at + size] * 2]) + text[at + size:]
        report = check(text)
        for problem in report.problems:
            assert problem["message"] and (problem["line"] is None or 1 <= problem["line"] <= len(text.splitlines()) + 1), text


def test_a_percentage_written_as_a_share_is_mentioned():
    source = method("self.buy(stop_pct=0.08, target_pct=20)")
    [problem] = check(source).problems
    assert (problem["level"], problem["kind"], marked(source, problem)) == ("warning", "order", "stop_pct=0.08")
    assert problem["message"] == "stop_pct=0.08 是 0.08%，不是 8%。要 8% 请写 8。"


def test_columns_count_letters_not_bytes():
    source = method("self.log('买入', self.data.clsoe)")
    [problem] = check(source).problems
    assert marked(source, problem) == "clsoe" and problem["column"] == len("        self.log('买入', self.data.") + 1


def test_every_mistake_is_told_errors_first():
    report = check(function("top = bars.close.max()", "return bars.clsoe > foo"))
    assert [(problem["level"], problem["line"]) for problem in report.problems] == [("error", 4), ("error", 4), ("warning", 3)]


def test_a_very_deep_expression_is_no_crash():
    assert not check(function("return " + "(" * 5000 + "1" + ")" * 5000)).ok


# -- what the page has to know ---------------------------------------------------- #

def test_name_form_and_plain_parameters():
    report = check('"""说明"""\n' + HEAD + '名称 = "双均线"\n\ndef position(bars, fast=参数(10, 2, 60, "快线"), days=20):\n    return sma(bars.close, fast) > sma(bars.close, days)\n')
    assert (report.name, report.form, report.classes, report.doc) == ("双均线", "function", ["position"], "说明")
    assert [(row["key"], row["label"], row["default"], row["min"]) for row in report.params] == [("fast", "快线", 10, 2), ("days", "days", 20, None)]
    assert len(report.sha256) == 64 and report.imports == ["backtesting.write"]


def test_parameters_that_are_worked_out_are_left_to_the_child_process():
    assert check(function("return bars.close > sma(bars.close, n)", args="bars, n=Param(4 * 5 if 1 else 2, 1, 60, 'n')")).params is None


def test_a_file_with_several_strategies():
    source = HEAD + "class Base(Strategy):\n    def next(self):\n        self.top = self.data.close\n\nclass A(Base):\n    a = Param(5)\n\nclass B(Strategy):\n    b = Param(6)\n    def next(self):\n        pass\n"
    report = check(source)
    assert report.problems == [] and report.classes == ["A", "B"], "what others are made of is no strategy of its own"
    assert ([row["key"] for row in report.params], report.remembers_prices) == (["a"], True)
    other = check(source, "B")
    assert ([row["key"] for row in other.params], other.remembers_prices, other.classes) == (["b"], False, ["A", "B"])


@pytest.mark.parametrize("lines, remembers", [
    (["self.top = self.data.close"], True), (["price = self.data.close", "self.stop = price * 0.9"], True), (["self.stop = self.position.avg_cost * 0.92"], True),
    (["self.levels = []", "self.levels.append(self.data.high)"], True), (["self.top = max(self.top, self.data.high)"], True), (["self.stop = self.ma"], True),
    (["self.width = self.I.atr(14)"], True), (["global top", "top = self.data.close"], True), (["self.day = {}", "self.day['x'] = self.data.close"], True),
    (["self.up = self.data.close > self.ma"], False), (["self.gain = self.data.close / self.data.close(1) - 1"], False), (["self.count = 5"], False),
    (["self.was = self.I.rsi(14)"], False), (["self.money = self.position.quantity * self.data.close"], False), (["price = self.data.close", "self.log(price)"], False),
    (["self.buy(limit=self.data.close * 0.99)"], False), (["self.held = self.position.quantity"], False), (["self.vol = self.data.volume"], False),
])
def test_whether_a_price_is_kept_to_the_next_day(lines, remembers):
    report = check(method(*lines))
    assert report.remembers_prices is remembers and report.price_mode == ("qfq" if remembers else "real")


def test_who_says_what_an_ex_date_does_to_his_price_may_use_real_ones():
    report = check(method("self.top = self.data.close", "    pass") if False else
                   method("self.top = self.data.close") + "    def on_corporate_action(self, event, price_factor):\n        self.top *= price_factor\n")
    assert report.remembers_prices and report.defines_on_corporate_action and report.price_mode == "real"


def test_the_older_examples_of_the_application():
    from pathlib import Path

    import backtesting.strategies.examples as examples
    for name in ("sma_cross", "rsi_mean_reversion", "dual_ma"):
        report = check((Path(examples.__file__).parent / f"{name}.py").read_text("utf-8"))
        assert report.form == "legacy" and report.problems == [], report.problems


def test_it_takes_milliseconds():
    import time
    source = method(*["self.x = self.data.close + self.ma"] * 300)
    begin = time.process_time()                  # its own time: other tests run beside it
    static_check.check(source)
    assert time.process_time() - begin < 1.0


def test_a_loop_over_the_days_compares_numbers_and_not_columns():
    """close[at] is one number: ``and`` is right there, and the mean of the days up to it holds no later one."""
    loop = "from backtesting.write import *\nimport numpy as np\ndef position(bars, days=Param(20, 5, 60, 'days')):\n    close = bars.close.to_numpy()\n    out, held = np.zeros(len(close)), False\n" \
           "    for at in range(len(close)):\n        if {}:\n            held = True\n        out[at] = held\n    return out\n"
    for fine in ("not held and close[at] > close[at - 19:at + 1].mean()", "at > 20 and close[at] > np.mean(close[:at])", "len(bars) > 100 and at > days and close[at] > close[at - days]",
                 "bars.close.iloc[at] > 5 and bars.volume.iloc[at] > 1000", "float(close[at]) > 1 and held", "(close[:at] > 5).any() and close[at] > 3"):
        assert check(loop.format(fine)).problems == [], fine
    column = "from backtesting.write import *\ndef position(bars):\n    close = bars.close\n    return {}\n"
    for wrong in ("close > 5 and close < 9", "close.rolling(5).mean() > 3 and bars.volume > 2", "close[close > 3] > 1 and close > 2", "bars['close'] > 1 and close > 2"):
        assert [row["kind"] for row in check(column.format(wrong)).problems if row["level"] == "error"] == ["runtime"], wrong
    assert "整段" in check(column.format("close > close.mean()")).problems[0]["message"]
    assert "整段" in check(column.format("close > close[:-1].max()")).problems[0]["message"], "all days but the last"


@pytest.mark.parametrize("line", [
    "r = pd.concat([bars.high - bars.low, (bars.high - bars.close.shift()).abs()], axis=1).max(axis=1); return bars.close > r",
    "t = pd.DataFrame({'a': bars.close, 'b': bars.open}); return t.mean(1) > t.min(axis='columns')",
    "past = np.sort(bars.close.to_numpy()[n - 9:n + 1]); return bars.close > np.median(past)"])
def test_a_statistic_across_a_table_or_of_a_window_is_no_look_ahead(line):
    source = f"from backtesting.write import *\nimport numpy as np\nimport pandas as pd\ndef position(bars, n=20):\n    {line}\n"
    assert static_check.check(source).problems == []


def test_the_largest_of_all_days_is_still_remarked_on():
    for call in ("bars.close.quantile(1)", "bars.close.max()", "np.max(bars.close)", "np.sort(bars.close).max()"):
        source = f"from backtesting.write import *\nimport numpy as np\ndef position(bars):\n    return bars.close > {call} * 0.9\n"
        assert ["整段行情" in row["message"] for row in static_check.check(source).problems] == [True], call


def test_a_generator_that_waits_for_the_next_day_is_no_endless_loop():
    source = "from backtesting.write import *\ndef machine():\n    while True:\n        x = {}\n"
    assert static_check.check(source.format("yield 1") + "class A(Strategy):\n    def next(self): self.buy()\n").problems == []
    assert "没有出口" in static_check.check(source.format("1") + "class A(Strategy):\n    def next(self): self.buy()\n").problems[0]["message"]


# -- what stands twice, what can simply go, and dates -------------------------------------------------- #

def warned(source):
    report = check(source)
    assert not errors(report.problems), report.problems
    return [(row["line"], row["message"], row["hint"]) for row in report.problems if row["level"] == "warning"]


TWICE = HEAD + """class Two(Strategy):
    def init(self):
        self.ma = self.I.sma(20)
    def next(self):
        if self.data.close > self.ma: self.buy()
    def next(self):
        if self.data.close < self.ma: self.close()
"""


@pytest.mark.parametrize("source, line, words, hint", [
    (TWICE, 5, "这里的 next 被第 7 行的 next 盖掉了，不会运行", "写进同一个 next"),
    (TWICE.replace("    def next(self):\n        if self.data.close <", "    def init(self):\n        if self.data.close <"), 3, "这里的 init 被第 7 行的 init 盖掉了", "同一个 init"),
    (function("return bars.close > 5") + function("return bars.close > 7")[len(HEAD):], 2, "这里的 position 被第 4 行的 position 盖掉了", "同一个 position"),
    (GOOD_CLASS := method("self.buy()"), None, "", ""),
    (GOOD_CLASS + GOOD_CLASS[len(HEAD):], 2, "盖掉了，不会运行", "两个 class 不能同名"),
])
def test_what_is_written_twice_is_told_at_the_first_place(source, line, words, hint):
    """A beginner writes two rules as two functions next: only the last one runs, and the page said that nothing was ever bought."""
    found = [row for row in warned(source) if "盖掉" in row[1]]
    assert len(check(source).twice) == len(found)
    assert found == [] if line is None else [(row[0], words in row[1], hint in row[2]) for row in found] == [(line, True, True)], found


@pytest.mark.parametrize("lines, told", [
    (["last = bars.dates.month != pd.Series(bars.dates.month).shift(-1)"], True), (["last = bars.close.index.to_series().dt.month.diff(-1) != 0"], True),
    (["m = pd.Series(bars.dates.month, index=bars.dates)", "last = m != m.shift(-1)"], True), (["m = bars.dates.to_series().dt.month", "last = m.shift(-1) != m"], True),
    (["d = pd.Series(bars.dates, index=bars.close.index)", "last = (d.shift(-1) - d).dt.days > 3"], True), (["p = pd.Series(bars.dates.to_period('M'))", "last = p != p.shift(-1)"], True),
    (["y = pd.Series(bars.dates.year)", "k = y * 12 + pd.Series(bars.dates.month)", "last = k.diff(-1) != 0"], True),
    (["last = bars.close.shift(-1) > bars.close"], False), (["last = bars.close.groupby(bars.dates.month).last().shift(-1)"], False),
    (["m = bars.dates.month * bars.close", "last = m != m.shift(-1)"], False), (["m = pd.Series(bars.dates.month)", "m = bars.close", "last = m != m.shift(-1)"], False),
    (["m = m2", "m2 = m", "last = m != m.shift(-1)"], False)])
def test_looking_for_the_last_day_of_a_month_gets_the_column_for_it(lines, told):
    """However the question is put, also through a name. shift(1) would mark the first day of the month: another strategy."""
    [problem] = errors(check("import pandas as pd\n" + function(*lines, "return last")).problems)
    assert problem["kind"] == "future" and ("bars.last_of_month" in problem["hint"], "前一天写" in problem["hint"]) == (told, not told)


def test_functions_of_one_name_in_different_places_are_no_doubles():
    source = HEAD + "def helper(x):\n    return x\nclass A(Strategy):\n    def helper(self):\n        return 1\n    def next(self):\n        self.helper()\n" \
        "class B(Strategy):\n    @property\n    def size(self):\n        return 1\n    @size.setter\n    def size(self, x):\n        pass\n    def next(self):\n        self.buy()\n"
    assert not [row for row in warned(source) if "盖掉" in row[1]]


@pytest.mark.parametrize("line", ["import warnings; warnings.filterwarnings('ignore')", "import copy, bisect, heapq, calendar, string, abc, json", "from copy import deepcopy",
                                  "print(pd.DataFrame().to_csv())", "print(pd.DataFrame().to_json(orient='records'))", "print(pd.DataFrame().to_csv(sep=';'))"])
def test_harmless_lines_of_a_notebook_are_let_through(line):
    assert errors(check("import pandas as pd\n" + line + "\n" + function("return bars.close > 5")).problems) == []


@pytest.mark.parametrize("line, words, hint", [
    ("import time", "不能引用 time", "删掉这一行就行"), ("from tqdm import tqdm", "不能引用 tqdm", "删掉这一行就行"), ("import logging", "不能引用 logging", "self.log"),
    ("import matplotlib.pyplot as plt", "不能引用 matplotlib.pyplot", "self.plot"), ("import pandas_ta as ta", "不能引用 pandas_ta", "self.I.sma(20)"),
    ("import akshare as ak", "不能引用 akshare", "股票和区间在页面上选"), ("import requests", "不能引用 requests", "文件、网络"), ("import scipy", "不能引用 scipy", "numpy"),
    ("import backtesting.engine", "不能引用 backtesting.engine", "from backtesting.write import *"),
    ("import pandas as pd; pd.DataFrame().to_csv('x.csv')", "不能读写文件（to_csv）", "self.log"),
    ("import pandas as pd; pd.DataFrame().to_csv(path_or_buf='x.csv')", "不能读写文件（to_csv）", "self.log")])
def test_what_is_refused_says_what_to_do_about_it(line, words, hint):
    [problem] = [row for row in errors(check(line + "\n" + function("return bars.close > 5")).problems)]
    assert words in problem["message"] and hint in problem["hint"] and problem["line"] == 1


@pytest.mark.parametrize("written, count", [
    ('["2022-03-15", "2022-06-01", "2022/9/2", "2023.1.3", "2023-05-05", "2023-08-08"]', 6), ("[20220315, 20220601, 20220902, 20230103, 20230505]", 5),
    ('"220315 220601 220902 230103 230505 230808"', 6), ("[220315, 220601, 220902, 230103, 230505, 230808, 231201]", 7),
    ('["2024年1月17日", "2024 年 2 月 3 号", "2024年3月4日", "2024年5月6日", "2024年7月8日", "2024年9月10日"]', 6),
    ('["01/17/2024", "02/03/2024", "17/01/2023", "3-4-2022", "5.6.2021", "7/8/2020"]', 6),
    ("[(2024, 1, 17), (2024, 2, 3), [2024, 3, 4], (2024, 5, 6), (2024, 7, 8), (2024, 9, 10)]", 6),
    ("[pd.Timestamp(2024, 1, 17), pd.Period('2024-02-03'), pd.Timestamp('2024-03-04')]", 3),
    ('["2022-03-15", "2022-03-15", "20220315"]', 1),                                                     # one day, however often
    ("[600519, 300750, 688981, 601398, 220315, 688036]", 0), ("[100000, 250000, 120000, 500000, 110101, 220202]", 0),       # codes and amounts
    ("[(1, 2, 3), (12, 26, 9), (20, 5, 120)]", 0), ('"12/26/9"', 0), ("[2024, 1, 170]", 0),
    ('["2024年3月12日", "2024年3月15日", "2024年3月18日", "24年3月19日", "2024年3月2日", "2024年3月20日"]', 6),               # the second figure of a day belongs to it
    ('["24-01-17", "24-02-03", "23-11-30"]', 3), ('["1/17/24", "2/3/24", "11/30/23", "12/1/23"]', 4), ('"1.2.24"', 0), ('["1.0.2", "0.9.1", "2.1.0"]', 0),
    ('["Jan 17, 2024", "February 3 2024", "3 Mar 2024", "Sept. 9, 2023", "17-Dec-2023", "May 5th, 2022"]', 6), ('["market 10 2024", "mayor 5 2024"]', 0),
    ("[pd.Timestamp(year=2024, month=1, day=17), pd.Timestamp(year=2024, month=2, day=3, hour=9)]", 2),
    ('{"2023": ["01-17", "05-09", "11-30"], "2024": ["01-17", "02/03", "7-8"]}', 6), ('("05-01", "10-31")', 0), ('["50-60", "10-20", "20-40", "5-10"]', 0),
    ('["1月17日", "3月2日", "7月8日"]', 3), ('"7月8日"', 0)])
def test_dates_in_the_code_are_counted_however_they_are_written(written, count):
    source = HEAD + f"import pandas as pd\nSET = {written}\ndef position(bars):\n    return bars.dates.isin(SET)\n"
    report = check(source)
    assert report.typed_days == count, written
    assert any("个日期" in row["message"] for row in report.problems) == (count >= 6)


@pytest.mark.parametrize("line, words", [("if self.today == 20240102:", "20240102"), ("if self.data.date in (20240102, 20240103):", "20240102"), ("if self.today != 20240102:", "20240102"),
                                         ('if self.today == "2024-01-02":', None), ("if self.today[:4] == 2024:", None), ("if self.position.days == 20:", None)])
def test_a_day_is_never_equal_to_a_number(line, words):
    """The sale that never comes because self.today is a text: nothing else would tell."""
    found = [row for row in warned(method(line, "    self.buy()")) if "永远不相等" in row[1]]
    assert [(words in row[1], "self.today >=" in row[2]) for row in found] == ([(True, True)] if words else [])


def test_a_class_beside_position_is_told_that_it_does_not_run():
    both = GOOD_CLASS + function("return bars.close > 5")[len(HEAD):]
    [row] = [row for row in warned(both) if "不会运行" in row[1]]
    assert "class" in row[1] and "删掉 position" in row[2] and row[0] == 2
    assert len(check(both).twice) == 1 and check(both).form == "function"
    chosen = check(both, check(GOOD_CLASS).classes[0])
    assert chosen.twice == [] and chosen.form == "class", "he picked the class from the list: that is what runs"
    assert check(both, "position").twice == []
