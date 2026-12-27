"""Own strategies in a child process (sandbox.py, sandbox_child.py): what comes back, mistakes with their line and day, limits, stopping, the places and the
spare child, the repetition and the look-ahead test. The mistakes are tried in this process where that says the same; processes are tested as such."""
import importlib.util
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from backtesting import sandbox, sandbox_child
from backtesting.contracts import CorporateAction, StrategyError, validate_record
from core.texts import english
from tests.backtesting.strategy_runs import children, fills, market, prices  # noqa: F401 - children is a fixture

HEAD = "from backtesting.write import *\n"
RAW = prices(300)
DAYS = [day.strftime("%Y-%m-%d") for day in RAW.index]
MARKET = market(RAW, [CorporateAction(DAYS[180], cash=1.0)])
CONFIG = {"market": "us", "slippage_pct": 0.0}


def method(*lines):
    """``lines`` are lines 7, 8 ... of the file."""
    return HEAD + "class Mine(Strategy):\n    days = Param(20, 5, 60, '天数')\n    def init(self):\n        self.ma = self.I.sma(self.days)\n    def next(self):\n" + \
        "".join(f"        {line}\n" for line in lines)


TREND = method("if self.data.close > self.ma and not self.position:", "    self.buy()", "    self.log('买', self.today)", "elif self.data.close < self.ma:",
               "    self.close()")
SHARES = HEAD + "名称 = '均线'\ndef position(bars, days=Param(20, 5, 60, '天数')):\n    return bars.close > sma(bars.close, days)\n"


def payload(source, **more):
    return sandbox.run_payload(source, MARKET, DAYS[100], DAYS[-1], **{"warmup": 100, "config": CONFIG, "verify": False, "capital": 100_000, **more})


class Collected:
    """The answers of a job done in this process."""

    def __init__(self):
        self.rows = []

    def send(self, type_, **content):
        self.rows.append(json.loads(json.dumps({"type": type_, **content}, default=sandbox_child._plain)))

    def pass_on(self, line):
        self.rows.append(json.loads(line))

    def progress(self, stage, share):
        pass

    def of(self, type_):
        return [row for row in self.rows if row["type"] == type_]


def do(kind, source, **more):
    """The answers to one job, done here."""
    answers = Collected()
    limits = more.pop("limits", {"run": 20, "checks": 60})
    given = {"source": source, **more} if kind == "load" else payload(source, **more)
    random_state = __import__("random").getstate()
    try:
        sandbox_child.Job({"kind": kind, "payload": json.loads(json.dumps(given)), "limits": limits}, answers).do()
    finally:
        __import__("random").setstate(random_state)
        sys.modules.pop("own_strategy", None)
    return answers


# -- a run and its answers ------------------------------------------------------- #

def test_a_run_in_a_child_gives_the_record(children):  # noqa: F811
    seen, stages = [], []
    answer = children.run_job("run", payload(TREND, verify=True, seed=7), on_answer=lambda row: seen.append(row["type"]),
                              on_progress=lambda stage, share: stages.append(stage))
    record = answer["record"]
    validate_record(record)
    assert record["seed"] == 7 and record["strategy"] == {"name": "Mine", "class": "Mine"} and record["parameters"] == {"days": 20}
    assert len(fills(record)) > 5 and record["logs"][0]["text"].startswith("买 2023-") and record["logs"][0]["line"] == 9
    assert answer["complete"] and answer["look_back"] == 20 and answer["repeat"]["same"] is True
    assert seen[:2] == ["record", "repeat"] and set(seen[2:]) == {"cut", "days", "level"} and 33 <= len(answer["cuts"]) <= 36
    assert {row["how"] for row in answer["cuts"]} == {"up", "down", "removed"} and len({row["day"] for row in answer["cuts"]}) in (11, 12)
    assert not any(row["differences"] or row["problem"] or row["columns"] or row["extra"] for row in answer["cuts"])
    assert stages[0] in ("queued", "starting") and "simulate" in stages


def test_the_texts_of_a_problem_can_still_be_shown_in_english(children):  # noqa: F811
    with pytest.raises(StrategyError) as caught:
        children.run_job("run", payload(method("if self.today > '2023-06-01':", "    self.log('先写这一行')", "    self.buy(95)")))
    error, problem = caught.value, caught.value.problem
    assert (problem["kind"], problem["line"], problem["message"]) == ("order", 9, "weight=95 超过了全部资金")
    assert problem["bar_date"] == next(day for day in DAYS if day > "2023-06-01")
    assert problem["frames"] == [{"line": 9, "name": "next", "text": "self.buy(95)"}]
    assert error.logs[0]["text"] == "先写这一行" and error.logs_dropped == 0
    assert english(problem["message"]) == "weight=95 is more than all the money"


def test_parameters_and_the_function_form():
    one, two = do("run", SHARES).of("record")[0], do("run", SHARES, params={"days": 50}).of("record")[0]
    assert one["record"]["strategy"]["name"] == "均线" and two["record"]["parameters"] == {"days": 50}
    assert fills(one["record"]) != fills(two["record"]) and (one["look_back"], two["look_back"]) == (20, 50)
    [problem] = do("run", SHARES, params={"days": 99}).of("problem")
    assert problem["problem"]["message"] == "「天数」应在 5 到 60 之间, 收到 99" and problem["problem"]["kind"] == "load"


def test_one_of_several_classes_is_named():
    source = TREND + "\nclass Other(Strategy):\n    def next(self):\n        self.buy()\n"
    assert do("run", source).of("record")[0]["record"]["strategy"]["class"] == "Mine"
    assert do("run", source, class_name="Other").of("record")[0]["record"]["strategy"]["class"] == "Other"
    assert "有的是 Mine、Other。" == do("run", source, class_name="Third").of("problem")[0]["problem"]["hint"]


def test_a_search_goes_on_after_a_run_that_failed(children):  # noqa: F811
    source = method("if self.days == 30: self.buy(self.days)", "elif self.data.close > self.ma: self.buy()")
    tasks = [{"params": {"days": 10}}, {"params": {"days": 30}}, {"params": {"days": 40}, "start": DAYS[200]}]
    answer = children.run_job("search", payload(source, tasks=tasks))
    assert [(row["index"], "record" in row) for row in answer["records"]] == [(0, True), (1, False), (2, True)] and answer["complete"]
    assert answer["records"][0]["record"]["indicators"] == [] and answer["records"][2]["record"]["dates"][0] == DAYS[200]
    assert answer["records"][1]["problem"]["message"] == "weight=30 超过了全部资金"


def test_one_run_leaves_nothing_for_the_next():
    source = HEAD + "seen = []\nclass Mine(Strategy):\n    def next(self):\n        seen.append(1)\n        self.log(len(seen))\n"
    rows = do("search", source, tasks=[{}, {}], slim=False).of("record")
    assert rows[0]["record"]["logs"][0]["text"] == rows[1]["record"]["logs"][0]["text"] == "1"


# -- mistakes while it runs --------------------------------------------------------- #

RUNTIME = [
    ("x = 1 / self.position.quantity", "runtime", "除数是 0", "if x != 0"),
    ("x = int(self.data.close(250))", "runtime", "空值（NaN）不能变成整数", ""),
    ("x = [1, 2][5]", "runtime", "超出了范围", "len(x)"),
    ("x = self.data.history(5)['Close']", "runtime", "没有 'Close' 这一项", "'close'"),
    ("x = self.data.history['close']", "runtime", "函数后面少了括号", "self.data.close(1)"),
    ("x = None > 5", "runtime", "None（没有值）和数字之间不能用 >", "is not None"),
    ("x = None.close", "name", "这里是 None（没有值），没有 close", ""),
    ("x = 'a' + 5", "runtime", "文字和数字不能直接相加", "self.log"),
    ("x = 5()", "runtime", "数字后面不能加括号", ""),
    ("a, b = 1, 2, 3", "runtime", "右边的值比左边的 2 个名字多", "boll"),
    ("a, b = [1]", "runtime", "左边有 2 个名字，右边只有 1 个值", ""),
    ("import math; x = math.log(-1)", "runtime", "取对数", ""),
    ("x = cross_above(self.ma)", "runtime", "cross_above 的括号里少写了 right", "cross_above(self.data.close, self.ma)"),
    ("self.buy(0, 5)", "runtime", "buy 的括号里写了 2 项，不写名字的最多 1 项", "0.5"),
    ("x = later; later = 1", "name", "later 还没有值就用了", "self.later"),
    ("self.next()", "runtime", "一直在调用它自己", "next"),
    ("raise ValueError('没有行情')", "runtime", "策略自己停下来了：没有行情", ""),
    ("raise SystemExit", "refused", "不能退出程序", "return"),
    ("assert self.days > 50", "runtime", "assert 没有成立", ""),
    ("import collections; x = collections.nothing", "name", "collections 里没有 nothing", ""),
    ("x = __import__('os')", "import", "不能引用 os", ""),
    # self.today is a text: what to write instead of comparing it with a date, asking for its month or counting days with it.
    ("import datetime; x = self.today >= datetime.date(2025, 6, 1)", "runtime", "文字和日期之间不能用 >=", 'self.today >= "2025-06-01"'),
    ("import pandas as pd; x = pd.Timestamp('2025-06-01') < self.today", "runtime", "日期和文字之间不能用", "self.position.days"),
    ("x = self.today.weekday()", "name", "文字里没有 weekday", "int(self.today[5:7])"),
    ("x = self.data.date.month", "name", "文字里没有 month", "int(self.today[5:7])"),
    ("x = self.today - '2025-01-01' > 10", "runtime", "文字和文字之间不能用 -", "self.position.days"),
    ("x = 'a' - 'b'", "runtime", "文字和文字之间不能用 -", "self.today"),
    ("x = 'a' * 1.5", "runtime", "", ""),
    ("x = self.data.close > self.data.history(5)['close'].mean", "runtime", "不能和函数比较或计算", '["close"].mean()'),
    ("x = self.data.history(5)['close'].mean > 5", "runtime", "函数和数字之间不能用 >", '["close"].mean()'),
    ("self.data.history(5)['close'].plot()", "import", "不能用 matplotlib 画图", "self.plot"),
    ("x = self.data.history(5).to_markdown()", "import", "另外安装的工具 tabulate", "self.log"),
    ("x = self.data.last_of_month()", "runtime", "是或否后面不能加括号", "self.data.last_of_month"),
    ("import time", "import", "不能引用 time", "删掉这一行就行"),
    ("x = self.ma", "", "", ""),
    ("import copy, bisect, heapq, calendar, warnings, string, abc, json; warnings.filterwarnings('ignore'); x = json.dumps(self.data.history(5).to_csv())", "", "", ""),
]


@pytest.mark.parametrize("line, kind, words, hint", RUNTIME)
def test_a_mistake_names_its_line_its_day_and_what_to_write(line, kind, words, hint):
    if any(call in line and importlib.util.find_spec(tool) for call, tool in (("to_markdown", "tabulate"), ("plot()", "matplotlib"))):
        pytest.skip("the tool that is missing elsewhere is installed here")
    answers = do("run", method(line))
    if not kind:
        assert answers.of("record")
        return
    [row] = answers.of("problem")
    problem = row["problem"]
    assert (problem["kind"], problem["line"], problem["bar_date"]) == (kind, 7, DAYS[99]), problem
    assert words in problem["message"] and hint in (problem["hint"] or "") and problem["frames"][-1]["name"] == "next"
    if sys.version_info >= (3, 11) and "raise" not in line and "later" not in line:
        assert problem["column"] and problem["end_column"] > problem["column"]


@pytest.mark.parametrize("line", ["raise ValueError('y' * 3_000_000)", "assert False, 'y' * 3_000_000", "x = {}['y' * 3_000_000]", "self.buy(weight='y' * 3_000_000)",
                                  "class Odd(Exception): pass; raise Odd('y' * 3_000_000)".replace("; ", "\n        ")])
def test_the_text_of_an_error_is_cut_like_every_other(line):
    """30 million letters in an error made an answer of 60 MB, and every look at the run as large again."""
    answers = do("run", method(line))
    [row] = answers.of("problem")
    assert len(json.dumps(row)) < 10_000 and row["problem"]["line"] == 7 + line.count("\n")
    if "buy" not in line:
        assert "yyy" in row["problem"]["message"] and row["problem"]["message"].endswith("…") or "没有 'yyy" in row["problem"]["message"]


def test_what_position_gave_back_is_told_on_its_return():
    [row] = do("run", HEAD + "def position(bars):\n    x = 5\n    return x\n").of("problem")
    assert (row["problem"]["line"], row["problem"]["message"]) == (4, "position 返回了 5，要返回每天一个值的一列")
    [row] = do("run", HEAD + "def position(bars):\n    big = (bars.close > 0) * 95\n    return big\n").of("problem")
    assert (row["problem"]["line"], row["problem"]["bar_date"]) == (4, DAYS[0]) and "0.95" in row["problem"]["hint"]


def test_print_goes_to_the_log():
    source = HEAD + "print('读入')\n" + method("print('今天', self.today, sep='：')").split("\n", 1)[1]
    logs = do("run", source).of("record")[0]["record"]["logs"]
    assert [(row["date"], row["text"], row["line"]) for row in logs[:2]] == [(None, "读入", 2), (DAYS[99], f"今天：{DAYS[99]}", 8)]


def test_a_fault_of_the_application_is_not_put_on_the_strategy(monkeypatch):
    module = importlib.import_module("backtesting.engine")
    monkeypatch.setattr(module.BacktestEngine, "add_data", lambda *args, **more: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        do("run", TREND)


# -- repetition and look-ahead --------------------------------------------------------- #

def cheats(source, **more):
    answers = do("run", source, verify=True, **more)
    return answers.of("repeat")[0]["same"], sum(1 for row in answers.of("cut") if row["differences"] or row["problem"])


def test_later_prices_are_found_wherever_they_come_from():
    same, found = cheats(HEAD + "def position(bars):\n    return bars.close < bars.close.max() * 0.8\n")
    assert same and found >= 6
    same, found = cheats(HEAD + "import numpy as np\ndef position(bars):\n    c = bars.close.to_numpy()\n    return np.append(c[1:] > c[:-1], False)\n")
    assert same and found >= 6
    same, found = cheats(method("later = self._feed.whole_table()['close']", "if later.iloc[-1] > later.iloc[self._feed.current_index]: self.buy()", "else: self.close()"))
    assert same and found >= 6, "a class that reaches for the whole table"


def test_an_error_that_only_the_missing_future_makes_is_a_difference():
    answers = do("run", HEAD + "def position(bars):\n    x = bars.close.iloc[250]\n    return bars.close > x * 0.5\n", verify=True)
    removed = [row for row in answers.of("cut") if row["how"] == "removed" and row["day"] < DAYS[250]]
    assert removed and all(row["problem"]["message"] == "要的那一个超出了范围" for row in removed)


def test_random_numbers_that_are_not_fixed_stop_the_checks():
    source = method("if RNG.random() > 0.5: self.buy()", "else: self.close()")
    loose = "import numpy as np\nRNG = np.random.default_rng()\n" + source
    answers = do("run", loose, verify=True)
    assert answers.of("repeat")[0]["same"] is False and answers.of("cut") == []
    fixed = "import random\nRNG = random\n" + source
    assert cheats(fixed) == (True, 0), "random is seeded before every run"


def test_checks_that_run_out_of_time_leave_the_result():
    slow = method("sum(range(4000))", "if self.data.close > self.ma: self.buy()", "else: self.close()")
    answers = do("run", slow, verify=True, limits={"run": 30, "checks": 0.3})
    assert answers.of("record") and answers.rows[-1] == {"type": "end", "complete": False}


# -- limits, in real processes ------------------------------------------------------------- #

@pytest.mark.parametrize("lines", [("while True:", "    x = 1"), ("while True:", "    try: x = 1", "    except: pass", "    finally: continue")])
def test_a_loop_without_end_is_stopped_with_its_line_and_day(children, lines):  # noqa: F811
    begin = time.monotonic()
    with pytest.raises(StrategyError) as caught:
        children.run_job("run", payload(method("x = 0", *lines)), timeout=1)
    problem = caught.value.problem
    assert problem["kind"] == "timeout" and problem["line"] in (8, 9, 10, 11) and problem["bar_date"] == DAYS[99]
    assert problem["message"] == "1 秒内没有算完，已经停下" and time.monotonic() - begin < 20


def test_a_wait_that_nothing_interrupts_is_ended_from_outside(children, monkeypatch):  # noqa: F811
    monkeypatch.setattr(children, "GRACE", 1)
    source = method("import re", "re.match('(a+)+$', 'a' * 40 + 'b')")                    # one call of a library written in C, for years
    begin = time.monotonic()
    with pytest.raises(StrategyError) as caught:
        children.run_job("run", payload(source), timeout=1)
    assert caught.value.problem["kind"] == "timeout" and time.monotonic() - begin < 20


@pytest.mark.skipif(sys.platform != "linux", reason="the address space is limited on Linux; elsewhere the memory is watched")
def test_too_much_memory_is_told_with_its_line(children):  # noqa: F811
    with pytest.raises(StrategyError) as caught:
        children.run_job("run", payload(method("import numpy as np", "self.big = np.ones((30000, 30000))")))
    assert (caught.value.problem["kind"], caught.value.problem["line"]) == ("memory", 8)


def test_a_process_that_dies_is_an_answer_too(children):  # noqa: F811
    source = method("import numpy as np", "np.lib.stride_tricks.as_strided(np.ones(1), (10 ** 12,)).sum()")
    with pytest.raises(StrategyError) as caught:
        children.run_job("run", payload(source))
    assert caught.value.problem["kind"] in ("runtime", "memory") and caught.value.problem["hint"]


def test_a_run_can_be_stopped(children):  # noqa: F811
    begin = time.monotonic()
    with pytest.raises(children.Stopped):
        children.run_job("run", payload(method("while True: x = 1")), should_stop=lambda: time.monotonic() - begin > 1)
    assert time.monotonic() - begin < 15


def test_a_stop_during_the_checks_keeps_the_result(children):  # noqa: F811
    done = []
    answer = children.run_job("run", payload(TREND, verify=True), on_answer=lambda row: done.append(row["type"]), should_stop=lambda: "record" in done)
    assert answer["record"] is not None and answer["complete"] is False


def test_a_child_knows_nothing_of_the_server(children, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setenv("SOME_API_KEY", "not for strategies")
    monkeypatch.setenv("TRACKER_BACKTEST_DIR", str(tmp_path))
    source = method("import numpy as np", "import backtesting.strategies.mistakes as base", "env = base.sys.modules['os'].environ",
                    "self.log(sorted(env))", "self.log(base.sys.modules['os'].getcwd())")
    record = children.run_job("run", payload(source))["record"]
    names, place = record["logs"][0]["text"], record["logs"][1]["text"]
    assert "SOME_API_KEY" not in names and "backtest-child-" in place and not Path(place).exists()
    assert list(tmp_path.iterdir()) == [], "and it keeps no files"


# -- places ------------------------------------------------------------------------------------- #

class Fake:
    """A child that answers nothing."""
    made = []

    def __init__(self):
        self.closed = False
        Fake.made.append(self)

    alive = property(lambda self: not self.closed)

    def close(self):
        self.closed = True


@pytest.fixture
def places(monkeypatch):
    Fake.made = []
    monkeypatch.setattr(sandbox, "_Child", Fake)
    found = sandbox._Places()
    yield found
    found.stop_spare()


def test_four_children_and_no_more(places):
    held = [places.take(None, lambda: False, lambda: None) for _ in range(4)]
    waited = []
    with pytest.raises(sandbox.Busy, match="现在有 4 个策略在运行"):
        places.take(0.25, lambda: False, lambda: waited.append(1))
    assert waited and len(Fake.made) == 4
    with pytest.raises(sandbox.Stopped):
        places.take(None, lambda: True, lambda: None)
    threading.Timer(0.2, lambda: places.leave(held[0])).start()
    assert places.take(5, lambda: False, lambda: None) is Fake.made[4] and held[0].closed


def test_the_spare_child_is_taken_first_and_counts(places):
    places.refill()
    places.refill()
    spare = Fake.made[0]
    assert len(Fake.made) == 1 and places.taken == 1
    assert places.take(None, lambda: False, lambda: None) is spare and places.spare is None
    others = [places.take(None, lambda: False, lambda: None) for _ in range(3)]
    places.refill()
    assert places.spare is None and len(Fake.made) == 4, "four are there: no place for a spare one"
    places.leave(others[0])
    places.refill()
    places.stop_spare()
    assert Fake.made[4].closed and places.taken == 3


def test_a_spare_child_that_was_still_starting_goes_too(places, monkeypatch):
    """The server stops while a thread starts one."""
    stops = places.stops
    monkeypatch.setattr(places, "_started", lambda stops=None: (places.stop_spare(), Fake())[1])
    places.refill()
    assert Fake.made[0].closed and places.spare is None and places.taken == 0
    places.refill(stops)
    assert len(Fake.made) == 1, "asked for before the stop"


def test_a_spare_child_that_died_is_replaced(places):
    places.refill()
    Fake.made[0].close()
    assert places.take(None, lambda: False, lambda: None) is Fake.made[1] and places.taken == 1


def test_the_spare_child_goes_when_nothing_comes(places, monkeypatch):
    monkeypatch.setattr(sandbox, "SPARE_SECONDS", 0.05)
    places.refill()
    end = time.monotonic() + 5
    while not Fake.made[0].closed and time.monotonic() < end:
        time.sleep(0.01)
    assert Fake.made[0].closed and places.taken == 0


def test_nothing_starts_by_itself():
    """Importing the module starts no process, and the server does not even import it when it starts."""
    code = "import sys; import backtesting.sandbox as s; print(s._places.taken, s._places.spare)"
    env = {**os.environ, "PYTHONPATH": str(Path(sandbox.__file__).resolve().parents[1])}
    assert subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, check=True).stdout.split() == ["0", "None"]
    source = (Path(sandbox.__file__).resolve().parents[1] / "backend" / "main.py").read_text("utf-8")
    assert "sandbox" not in source and "strategies.library" not in source


# -- describing a source ---------------------------------------------------------------------------- #

def test_load_describes_the_strategies_of_a_file():
    source = '"""说明"""\n' + SHARES + "\n" + TREND.split("\n", 1)[1].replace("self.log('买', self.today)", "self.top = self.data.close")
    [row] = do("load", source).of("descriptor")
    shares, mine = row["descriptor"]["classes"]
    assert (shares["class"], shares["form"], shares["name"], shares["warmup_bars"], shares["price_mode"]) == ("position", "function", "均线", 26, "real")
    assert (mine["class"], mine["form"], mine["remembers_prices"], mine["price_mode"]) == ("Mine", "class", True, "qfq")
    assert [item["key"] for item in mine["params"]] == ["days"]
    assert [(item["level"], "class Mine 不会运行" in item["message"]) for item in row["problems"]] == [("warning", True)], "position is what runs of the two"
    assert list(row["descriptor"]["imports"]) == ["backtesting.write"] and len(row["descriptor"]["source_sha256"]) == 64


def test_load_measures_the_warm_up_of_every_set_of_parameters():
    [row] = do("load", SHARES, param_sets=[{"days": 5}, {"days": 60}]).of("descriptor")
    assert row["descriptor"]["classes"][0]["warmups"] == [11, 66]
    source = HEAD + "def position(bars):\n    return ema(bars.close, 200) > ema(bars.close, 100)\n"
    assert do("load", source).of("descriptor")[0]["descriptor"]["classes"][0]["warmup_bars"] == 706


def test_load_describes_the_older_style():
    source = ("from backtesting.strategies.base import Strategy\nclass Old(Strategy):\n    '''旧的写法'''\n    name = '旧'\n    warmup_bars = 80\n"
              "    parameters = {'n': 5, 'on': True, 'how': 'x', 'list': [1]}\n    def on_bar(self):\n        self.buy(pct_cash=0.5)\n")
    [row] = do("load", source).of("descriptor")
    [old] = row["descriptor"]["classes"]
    assert (old["name"], old["form"], old["doc"], old["warmup_bars"]) == ("旧", "legacy", "旧的写法", 86)
    assert [(item["key"], item["type"]) for item in old["params"]] == [("n", "integer"), ("on", "boolean"), ("how", "choice")]


def test_a_trial_run_tells_what_is_surely_wrong_from_what_may_be():
    [row] = do("load", method("self.buy(95)")).of("descriptor")
    assert [(item["level"], item["kind"], item["line"], item["bar_date"]) for item in row["problems"]] == [("error", "order", 7, None)]
    [row] = do("load", method("x = 1 / self.position.quantity")).of("descriptor")
    assert row["problems"][0]["level"] == "warning" and row["problems"][0]["message"] == "用一段虚构的行情试跑时出错：除数是 0"


def test_load_is_remembered_by_the_text(children, monkeypatch):  # noqa: F811
    first = children.load(SHARES)
    monkeypatch.setattr(children, "run_job", lambda *args, **more: pytest.fail("known already"))
    again = children.load(SHARES)
    assert again == first and again["descriptor"]["classes"][0]["warmup_bars"] == 26
    broken = children.load(SHARES.replace(")):", "))"))
    assert broken["descriptor"]["classes"] == [] and broken["problems"][0]["kind"] == "syntax", "nothing is loaded for a mistake that can be read"
