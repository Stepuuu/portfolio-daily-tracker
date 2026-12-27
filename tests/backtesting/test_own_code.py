"""What is said of own code (rulings 21 and 25): a slip that uses tomorrow is found, a correct method is never accused, a price level nobody knew is not
knowledge, files, the network and other programs are refused while it runs, and nothing it started or wrote outlives it. Most of these run in real
processes: what one process keeps from the next is the point."""
import contextlib
import json
import os
import signal
import subprocess
import sys
import textwrap
import threading
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from backtesting import presets, sandbox, sandbox_child, sandbox_guard
from backtesting.analyzer import lookahead, trust
from backtesting.contracts import CorporateAction, StrategyError
from backtesting.strategies import base, spec, static_check, templates
from tests.backtesting.money_strategies import MONEY
from tests.backtesting.ordinary_strategies import ORDINARY
from tests.backtesting.strategy_runs import children, market, prices  # noqa: F401 - children is a fixture

HEAD = "from backtesting.write import *\nimport numpy as np\nimport pandas as pd\n"
LINUX = pytest.mark.skipif(sys.platform != "linux", reason="needs /proc")


def split_market(seed=3, days=700, times=4.0):
    """A walk with a 4:1 split and two dividends: in prices adjusted to today its first years stand at a quarter of what people paid."""
    raw = prices(days, seed=seed, base=80.0)
    after = raw.index >= raw.index[days - 200]
    raw.loc[after, ["open", "high", "low", "close"]] = (raw.loc[after, ["open", "high", "low", "close"]] / times).round(2)
    name = [day.strftime("%Y-%m-%d") for day in raw.index]
    return raw, market(raw, [CorporateAction(name[days - 200], share_ratio=times - 1), CorporateAction(name[150], cash=0.5), CorporateAction(name[400], cash=0.5)]), name


RAW, MARKET, DAYS = split_market()


def job(source, data=MARKET, days=DAYS, **more):
    return sandbox.run_payload(source, data, days[120], days[-1], **{"warmup": 120, "config": {"market": "us", "slippage_pct": 0.001}, "verify": True,
                                                                      "capital": 100_000, **more})


def method(init, *lines):
    return HEAD + "class Mine(Strategy):\n    def init(self):\n" + "".join(f"        {line}\n" for line in init) + "    def next(self):\n" + \
        "".join(f"        {line}\n" for line in lines)


ENDLESS = method(["pass"], "while True: x = 1")


def accused(answer):
    """What the checks held against a run: dates with other orders, and the level of its prices."""
    assert answer["complete"] and answer["repeat"]["same"] and answer["days"] and answer["level"], "every part of the check was made"
    return sorted({row["day"] for row in answer["cuts"] if row["differences"] or row["problem"]}), answer["level"]["differences"]


# -- A5: tomorrow ---------------------------------------------------------------------------- #

FALLS = HEAD + textwrap.dedent('''
    def position(bars):
        close = bars.close.to_numpy()
        change = np.diff(close) / close[:-1] * 100
        change = {pad}
        return (bars.close > sma(bars.close, 20)) & (change > -4)
''')
ONE_OFF, RIGHT = FALLS.format(pad="np.append(change, 0)"), FALLS.format(pad="np.insert(change, 0, 0)")


def test_the_slip_of_one_day_in_a_column_is_found(children):  # noqa: F811
    """np.append where np.insert belongs: out of the market one day before every fall of 4 %. On an ordinary next day it changes nothing."""
    days, _ = accused(children.run_job("run", job(ONE_OFF)))
    assert days
    answer = children.run_job("run", job(RIGHT))
    assert accused(answer) == ([], []) and answer["days"]["tested"] == answer["days"]["total"] == len(answer["record"]["dates"])


@pytest.mark.parametrize("way", ["self.I", "by hand"])
def test_the_same_slip_in_a_class_is_found(children, way):  # noqa: F811
    init = ["self.ma = self.I.sma(50)", "self.d = self.I(lambda bars: pd.Series(np.r_[np.diff(np.log(bars.close.to_numpy())), 0.0], index=bars.dates))"] if way == "self.I" \
        else ["self.ma = self.I.sma(50)", "c = self._feed.whole_table()['close']", "self.all = pd.Series(np.r_[np.diff(np.log(c.to_numpy())), 0.0], index=c.index)"]
    now = "d = self.d" if way == "self.I" else "d = self.all[pd.Timestamp(self.today)]"
    source = method(init, now, "if self.data.close > self.ma and not self.position: self.buy()",
                    "elif self.position and (d < -0.045 or self.data.close < self.ma): self.close()")
    found = [accused(children.run_job("run", job(source, *split_market(seed)[1:])))[0] for seed in (3, 4, 5)]
    assert all(found), found


def test_a_day_that_every_day_points_at_is_run_again_before_anything_is_said(children):  # noqa: F811
    """An own function that counts how often it was called gives other values each time: it knows nothing of tomorrow."""
    source = method(["calls = []", "def count(bars):", "    calls.append(1)", "    return pd.Series(float(len(calls)), index=bars.dates)", "self.n = self.I(count)",
                     "self.ma = self.I.sma(20)"], "if self.data.close > self.ma: self.buy()", "else: self.close()")
    answer = children.run_job("run", job(source))
    assert accused(answer) == ([], []) and answer["days"]["tested"] == 0, "and nothing is claimed for the days either"
    assert any(row["extra"] for row in answer["cuts"]) and not any(row["columns"] for row in answer["cuts"])


def test_a_column_that_looks_ahead_without_an_order_is_not_praised(children):  # noqa: F811
    source = method(["self.ma = self.I.sma(20)", "self.high = self.I(lambda bars: bars.close / bars.close.max())"],
                    "if self.data.close > self.ma and self.high > 0: self.buy()", "elif self.data.close < self.ma: self.close()")
    answer = children.run_job("run", job(source))
    assert accused(answer) == ([], []) and any(row["columns"] for row in answer["cuts"])


def test_the_next_day_is_an_extreme_one_in_both_directions():
    plan = lookahead.cut_plan([DAYS[100], DAYS[300], DAYS[420]], DAYS[120])
    assert [how for _, how, _ in plan] == ["up", "down", "up", "down", "removed", "up", "down", "removed"], "with all days removed there is no run before its first"
    assert [day for day, _, _ in plan] == sorted(day for day, _, _ in plan) and {abs(change) for _, _, change in plan if change} == {0.21, 0.11, 0.07}
    for day, how, change in plan[:4]:
        other = lookahead.other_future(MARKET, day, 1, how, change)
        at = DAYS.index(day)
        was, now = other.raw["close"].iloc[at], other.raw["close"].iloc[at + 1]
        assert now / was - 1 == pytest.approx(change, abs=0.001) and np.array_equal(other.raw["close"].iloc[:at + 1], RAW["close"].iloc[:at + 1])
        usual = RAW["volume"].iloc[max(at - 249, 0):at + 1]
        assert other.raw["volume"].iloc[at + 1] > usual.max() if change > 0 else other.raw["volume"].iloc[at + 1] < usual.min()


def test_every_day_finds_the_day_and_the_direction():
    table = pd.DataFrame({name: RAW[name] for name in ("open", "high", "low", "close", "volume")})
    rising = lambda bars: np.r_[(np.diff(bars["close"]) > 0.05 * bars["close"].to_numpy()[:-1]).astype(float), 0.0]                                     # noqa: E731
    right = lambda bars: bars["close"].rolling(5).mean().to_numpy()                                                                                    # noqa: E731
    calm = lookahead.every_day([right], table, 100, 30)
    assert calm == (len(table) - 1 - 100, [])
    got = lookahead.every_day([right, rising], table, 100, 30, enough=10 ** 6)
    rose = {at for at in range(len(table) - 1) if table["close"].iloc[at + 1] > 1.05 * table["close"].iloc[at]}
    assert {at for at, _ in got.found} == set(range(100, len(table) - 1)) and all((change < 0) == (at in rose) for at, change in got.found)
    assert lookahead.every_day([right], table, 100, 0).tested == 0


# -- A6: a level nobody knew ----------------------------------------------------------------- #

def test_a_fixed_price_in_adjusted_prices_is_told(children):  # noqa: F811
    level = float(RAW["close"].iloc[-1])                     # about what it costs today; before the split nobody paid so little
    source = method(["self.entry = 0"], "c = self.data.close", f"if not self.position and c < {level}:", "    self.buy()", "    self.entry = c",
                    "elif self.position and c > self.entry * 1.3: self.close()")
    assert static_check.check(source).price_mode == "qfq", "chosen by the program, not by the person"
    answer = children.run_job("run", job(source, price_mode="qfq"))
    days, orders = accused(answer)
    assert days == [] and orders and answer["level"]["times"] == pytest.approx(4, rel=0.05) and answer["level"]["changed"] >= len(orders)
    assert accused(children.run_job("run", job(source, price_mode="real"))) == ([], []), "with the prices of the time it is an ordinary rule"


def test_a_fixed_price_that_was_never_reached_from_above_is_told_too(children):  # noqa: F811
    """It bought on the first day, as the adjusted price stood below 50 already: at lower prices nothing changes, at those of the time it never buys."""
    level = round(float(RAW["close"].iloc[120]) / 4 * 1.2, 2)
    source = method(["self.entry = 0"], "c = self.data.close", f"if not self.position and c < {level}:", "    self.buy()", "    self.entry = c")
    answer = children.run_job("run", job(source, price_mode="qfq"))
    assert accused(answer)[0] == [] and answer["level"]["changed"] == 1, answer["level"]


def test_only_a_method_that_compares_with_a_fixed_price_is_warned_of_it():
    keeps = method(["self.entry = 0"], "c = self.data.close", "if self.position and c < self.entry * 0.9: self.close()", "elif {}: self.buy(); self.entry = c")
    warned = [row for row in static_check.check(keeps.format("self.data.close < 16")).problems if "固定的数" in row["message"]]
    assert warned and warned[0]["level"] == "warning" and warned[0]["line"] == 10 and "真实价格" in warned[0]["hint"]
    assert static_check.check(keeps.format("c < self.data.close(20) * 0.9")).problems == []
    # A class that keeps no price runs with the prices of the time: there a fixed price is a price.
    assert static_check.check(method(["pass"], "if self.data.close < 16: self.buy()")).problems == []


def test_amounts_fees_and_rounding_are_no_knowledge(children):  # noqa: F811
    """Money has a level too: a fixed amount, a fixed number of shares, and nearly ruined by costs."""
    monthly = method(["self.month = None"], "if self.today[:7] != self.month:", "    self.month = self.today[:7]", "    self.buy(amount=6000)")
    shares = method(["self.ma = self.I.sma(5)"], "if self.data.close > self.ma and not self.position: self.buy(quantity=100)", "elif self.data.close < self.ma: self.close()")
    ruined = method(["self.ma = self.I.sma(5)"], "if self.data.close > self.ma: self.buy()", "else: self.close()")
    small = method(["self.ma = self.I.sma(20)"], "if self.data.close > self.ma and not self.position: self.buy(amount=150)", "elif self.data.close < self.ma: self.close()")
    enough = small.replace("150", "9000")
    for source, config in ((monthly, {}), (shares, {}), (small, {}), (enough, {}), (ruined, {"slippage_pct": 0.1})):
        answer = children.run_job("run", job(source, price_mode="qfq", config={"market": "us", "slippage_pct": 0.001, **config}))
        assert accused(answer) == ([], []) and answer["level"]["times"], source


# -- never accused --------------------------------------------------------------------------- #

def honest():
    out = {f"template {row['id']}": templates.template(row["id"])["code"] for row in templates.listed()}
    out.update({f"preset {row['id']}": spec.to_python(presets.spec(row["id"])) for row in presets.describe()})
    folder = Path(base.__file__).parent / "examples"
    out.update({f"example {path.stem}": path.read_text("utf-8") for path in sorted(folder.glob("[a-z]*.py"))})
    out["loop over the days"] = HEAD + textwrap.dedent('''
        def position(bars):
            close = bars.close.to_numpy()
            out, held, top = np.zeros(len(close)), False, 0.0
            for at in range(20, len(close)):
                if not held and close[at] > close[at - 19:at + 1].mean():
                    held, top = True, close[at]
                elif held:
                    top = max(top, close[at])
                    held = close[at] >= top * 0.9
                out[at] = held
            return out
    ''')
    out["share by volatility"] = HEAD + textwrap.dedent('''
        def position(bars):
            swings = bars.close.pct_change().rolling(20).std() * np.sqrt(252)
            return (0.2 / swings).clip(0, 1).where(bars.close > sma(bars.close, 60), 0).round(2)
    ''')
    out["random, with a seed"] = HEAD + "def position(bars):\n    return (np.random.random(len(bars.close)) > 0.5) & (bars.close > sma(bars.close, 10))\n"
    out["days of the month"] = method(["self.day = self.I(lambda bars: bars.close.groupby([bars.dates.year, bars.dates.month]).cumcount() + 1)"],
                                      "if self.day == 1: self.buy()", "elif self.day == 10: self.close()")
    out["own entry and top"] = method(["self.entry = self.top = 0", "self.a = self.I.atr(14)"], "c = self.data.close",
                                      "if not self.position and c >= self.data.high(1):", "    self.buy()", "    self.entry = self.top = c",
                                      "elif self.position:", "    self.top = max(self.top, c)", "    if c < self.top - 3 * self.a: self.close()")
    out["the last forty days"] = method(["pass"], "h = self.data.history(40)", "if len(h) < 40: return", "z = (h['close'].iloc[-1] - h['close'].mean()) / h['close'].std()",
                                        "if z < -1.5 and not self.position: self.buy(weight=0.5)", "elif z > 0.5 and self.position: self.close()")
    out["limit, stop and target"] = method(["self.ma = self.I.sma(30)"], "c = self.data.close",
                                           "if c > self.ma and not self.position: self.buy(limit=c * 0.99, stop_pct=6, target_pct=15)",
                                           "elif c < self.ma * 0.97 and self.position: self.close()")
    out["slope of a line"] = HEAD + textwrap.dedent('''
        def position(bars, days=Param(60, 10, 250, "days")):
            x = np.arange(days)
            return np.log(bars.close).rolling(days).apply(lambda y: np.polyfit(x, y, 1)[0], raw=True) > 0
    ''')
    out.update(ORDINARY)
    out.update(MONEY)
    out["much volume, by all days so far"] = HEAD + "def position(bars):\n    v = bars.volume\n    return (v > v.expanding(60).quantile(0.9)).rolling(10).max() > 0\n"
    return out


HONEST = honest()


@pytest.mark.parametrize("name", HONEST)
def test_a_correct_method_is_never_accused(children, name):  # noqa: F811
    source, seed = HONEST[name], 11 + list(HONEST).index(name)
    _, data, days = split_market(seed)
    assert not static_check.errors(static_check.check(source).problems)
    answer = children.run_job("run", job(source, data, days, price_mode="qfq"))         # in adjusted prices the level is tested as well
    assert accused(answer) == ([], []) and not any(row["columns"] for row in answer["cuts"]), name
    assert answer["level"]["times"] is not None


# -- A7: files, the network, other programs, and what a process keeps --------------------------- #

@pytest.mark.parametrize("way, said", [
    ("from pandas import read_csv as r\nX = r({path!r})", "读写文件"), ("import pandas as q\nX = q.read_csv({path!r})", "读写文件"),
    ("from numpy import loadtxt\nX = loadtxt({path!r}, dtype=str)", "读写文件"), ("get = pd.__dict__['read_' + 'csv']\nX = get({path!r})", "读写文件"),
    ("get = getattr(np, 'fromfile')\nX = get({path!r})", "读写文件"), ("np.lib.npyio.DataSource().open({path!r})", "读写文件"),
    ("from numpy import save\nsave('kept.npy', np.ones(3))", "读写文件"), ("pd.Series([1]).__getattribute__('to_' + 'csv')({path!r} + 'x')", "读写文件"),
    ("get = pd.__dict__['read_' + 'csv']\nX = get('http://127.0.0.1:9/x.csv')", "不能"),
])
def test_files_and_the_network_are_refused_whatever_the_call_is_named(children, tmp_path, way, said):  # noqa: F811
    path = tmp_path / "signals.csv"
    path.write_text("date,buy\n2024-01-02,1\n")
    source = HEAD + way.format(path=str(path)) + "\ndef position(bars):\n    return bars.close > 0\n"
    with pytest.raises(StrategyError) as caught:
        children.run_job("run", job(source))
    problem = caught.value.problem
    assert problem["kind"] == "refused" and said in problem["message"] and problem["line"] in (4, 5) and "self.data" in problem["hint"]
    assert not (tmp_path / "signals.csvx").exists()


def test_a_file_that_is_opened_only_while_it_trades_is_refused_too(children, tmp_path):  # noqa: F811
    (tmp_path / "s.csv").write_text("x\n1\n")
    source = method([f"self.get = lambda: pd.__dict__['read_' + 'csv']({str(tmp_path / 's.csv')!r})"], "if self.data.close > 0: self.get()")
    with pytest.raises(StrategyError) as caught:
        children.run_job("run", job(source))
    assert caught.value.problem["kind"] == "refused" and caught.value.problem["bar_date"] == DAYS[119]


def test_a_table_beside_the_strategies_of_the_person_is_no_part_of_the_application(tmp_path):
    """The usual folder of own strategies lies inside the application, whose own files may be read."""
    folder = Path(base.__file__).parent / "custom"
    code = ("from backtesting import sandbox_guard as g; k = g.Guard(); k.active = True\n"
            f"print(k._harmless('open', ({str(folder / 'signals.csv')!r}, 'r', 0)), k._harmless('open', ({base.__file__!r}, 'r', 0)))")
    where = str(Path(sandbox.__file__).resolve().parent.parent)
    said = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env={**os.environ, "PYTHONPATH": where}, timeout=60)
    assert said.stdout.split() == ["False", "True"], said.stderr


def test_what_datetime_imports_for_itself_is_not_held_against_the_strategy(children):  # noqa: F811
    source = HEAD + "from datetime import datetime\n" + method(
        ["pass"], "day = datetime.strptime(self.today, '%Y-%m-%d')", "self.log(day.strftime('%Y-%m') + f' {day:%d}')", "if day.day == 3: self.buy()")[len(HEAD):]
    record = children.run_job("run", job(source, verify=False))["record"]
    assert record["logs"][0]["text"] == f"{DAYS[119][:7]} {DAYS[119][8:]}"
    with pytest.raises(StrategyError) as caught:
        children.run_job("run", job(HEAD + "import time\n" + source[len(HEAD):], verify=False))
    assert caught.value.problem["kind"] == "import" and "time" in caught.value.problem["message"]


@pytest.mark.parametrize("wrong, right", [
    ("next(self, bar)", "next(self)"), ("init(self, x)", "init(self)"), ("on_trade(self)", "on_trade(self, trade)"),
    ("on_corporate_action(self, action)", "on_corporate_action(self, event, price_factor)")])
def test_a_function_with_other_brackets_is_a_mistake_of_the_text_not_of_the_program(children, wrong, right):  # noqa: F811
    """Without a line of its own on the way to the error it was called a fault of the application, and the page said to look into the log of the server."""
    methods = {"next": "    def next(self):\n        self.buy()\n"}
    methods[wrong.split("(")[0]] = f"    def {wrong}:\n        pass\n"
    source = HEAD + "class Mine(Strategy):\n" + "".join(methods.values())
    if "next" in wrong:
        source += "    def on_stop(self):\n        self.log('end')\n"
    found = static_check.check(source).problems
    assert len(found) == 1 and found[0]["level"] == "error" and right in found[0]["hint"] and wrong.split("(")[0] in found[0]["message"]
    if "on_trade" not in wrong:
        with pytest.raises(StrategyError) as caught:                          # as it may get past the check of the text
            children.run_job("run", job(source, verify=False))
        assert right in caught.value.problem["hint"]
    assert static_check.check(source.replace(wrong, right)).problems == []
    more = right.replace(")", ", more=None)") if "," in right else right.replace("self", "self, *rest")
    assert static_check.check(source.replace(wrong, more)).problems == [], "it can be called like that"


def test_names_from_numpy_and_pandas_are_treated_like_attributes():
    refused = lambda text: [row["line"] for row in static_check.check(HEAD + text + "\ndef position(bars):\n    return bars.close > 0\n").problems if row["kind"] == "refused"]   # noqa: E731
    assert refused("from pandas import read_csv\nX = read_csv('a.csv')") == [5]
    assert refused("from numpy import save as keep, load\nkeep('a', 1)\nload('a')") == [5, 6]
    assert refused("import pandas as other\nX = other.read_parquet('a')") == [5]
    assert refused("def load(name):\n    return name\nX = load('a')") == [], "a function of the file's own"


@pytest.mark.parametrize("place", ["np", "statistics", "pd.DataFrame"])
def test_what_an_earlier_run_kept_does_not_hide_the_future(children, place):  # noqa: F811
    """The first run puts the whole history away in a library; the reruns look it up there and are never surprised by other prices."""
    source = HEAD + "import statistics\n" + textwrap.dedent(f'''
        def position(bars):
            if getattr({place}, 'seen', None) is None:
                {place}.seen = bars.close.copy()
            c = {place}.seen.to_numpy()
            tomorrow = np.append(c[1:], c[-1])[:len(bars.close)]
            return tomorrow > c[:len(bars.close)]
    ''')
    days, _ = accused(children.run_job("run", job(source)))
    assert len(days) >= 6


def test_a_search_does_not_hand_things_from_run_to_run(children):  # noqa: F811
    source = HEAD + "np.count = getattr(np, 'count', 0) + 1\nclass Mine(Strategy):\n    def next(self):\n        self.log(np.count)\n"
    answer = children.run_job("search", job(source, tasks=[{}, {}], slim=False))
    assert [row["record"]["logs"][0]["text"] for row in answer["records"]] == ["1", "1"]


def test_the_checks_work_without_a_copy_of_the_process(children, monkeypatch):  # noqa: F811
    """As on macOS and Windows: a new process is started for the dates."""
    monkeypatch.setenv("BACKTEST_NO_FORK", "1")
    start = sandbox._Child.__init__
    monkeypatch.setattr(sandbox, "COMMAND", [sys.executable, "-c", "import os, runpy; os.environ['BACKTEST_NO_FORK'] = '1'; import sys; sys.argv = ['x']; "
                                             "runpy.run_module('backtesting.sandbox_child', run_name='__main__')"])
    assert start is sandbox._Child.__init__
    assert accused(children.run_job("run", job(ONE_OFF)))[0] and accused(children.run_job("run", job(RIGHT))) == ([], [])


def test_the_guard_lets_python_and_the_libraries_read_their_own_files():
    code = ("from backtesting import sandbox_guard as g; import numpy, pandas; k = g.Guard(); k.on(); import statistics, zoneinfo, numpy.fft; "
            "zoneinfo.ZoneInfo('Asia/Shanghai'); open('/dev/null', 'w').close()\n"
            "for what in (lambda: open('/etc/hosts'), lambda: open(numpy.__file__, 'a'), lambda: __import__('socket').socket(), lambda: __import__('os').system('true'),"
            " lambda: __import__('subprocess').run(['true']), lambda: __import__('os').listdir('/'), lambda: __import__('sqlite3').connect('x.db')):\n"
            "    try: what()\n    except Exception as e: print(type(e).__name__, e)\n    else: print('nothing')\n"
            "with k.off(): print(len(open('/etc/hosts').read()) > 0)\n")
    where = str(Path(sandbox.__file__).resolve().parent.parent)
    said = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env={**os.environ, "PYTHONPATH": where}, timeout=60)
    rows = said.stdout.splitlines()
    assert rows[-1] == "True" and all(row.startswith("StrategyError 策略里不能") for row in rows[:-1]) and len(rows) == 8, said.stdout + said.stderr


# -- A8: without the whole check nothing is praised ----------------------------------------------- #

def test_a_check_that_was_stopped_early_is_no_answer(children):  # noqa: F811
    source = method(["self.ma = self.I.sma(20)"], "sum(range(3000))", "if self.data.close > self.ma: self.buy()", "else: self.close()")
    answer = children.run_job("run", job(source), check_seconds=1.0)
    assert answer["record"] and answer["complete"] is False
    assert trust.lookahead_check(trust.LookAhead(12, 5, whole=False), built_in=False, repeats=True)["status"] == "unknown"


# -- A15: days that were read off the chart -------------------------------------------------------- #

def test_a_list_of_days_is_remarked_on():
    days = ["2024-01-17", "2024-02-05", "2024-09-18", "2024-10-08", "2025-01-10", "2025-04-07"]
    texts = [f"BUY = {days!r}", "BUY = '" + ",".join(days) + "'.split(',')", f"BUY = {[int(day.replace('-', '')) for day in days]!r}",
             "import datetime\nBUY = [" + ", ".join("datetime.date({}, {}, {})".format(*map(int, day.split("-"))) for day in days) + "]"]
    for text in texts:
        found = [row for row in static_check.check(HEAD + text + "\nclass Mine(Strategy):\n    def next(self):\n        self.buy()\n").problems if "个日期" in row["message"]]
        assert len(found) == 1 and found[0]["message"] == "代码里写了 6 个日期" and found[0]["level"] == "warning" and "走势图" in found[0]["hint"], text
    few = HEAD + f'"""Tried on {" ".join(days)}."""\nclass Mine(Strategy):\n    def next(self):\n        if self.today > "2024-01-17": self.buy()\n'
    assert static_check.check(few).problems == [], "days in a remark, and a single one"


# -- S4: the log ----------------------------------------------------------------------------------- #

def test_a_long_line_and_a_large_log_are_cut_and_counted(children):  # noqa: F811
    source = method(["pass"], "self.log('字' * 5000)")
    record = children.run_job("run", job(source, verify=False))["record"]
    line, told = record["logs"][:2]
    assert line["text"].startswith("字" * 2000 + " …") and line["text"].endswith("[2000 / 5000]") and len(line["text"]) < 2050
    assert told["level"] == "warn" and "只留了前 2000 个字" in told["text"] and sum("只留了前" in row["text"] for row in record["logs"]) == 1, "said once"
    size = len(json.dumps(record["logs"], ensure_ascii=False).encode())
    assert size < 1_100_000 and record["logs_dropped"] + len(record["logs"]) - 1 == len(record["dates"]) + 1


@pytest.mark.parametrize("words", ["print(self.data.history(60).to_string())", "self.log(self.data.history(60).to_string())"])
def test_a_table_printed_every_day_stays_small(children, words):  # noqa: F811
    record = children.run_job("run", job(method(["pass"], words), verify=False))["record"]
    assert len(json.dumps(record["logs"]).encode()) < 1_300_000 and record["logs"] and "2000 / " in record["logs"][5]["text"]


def test_what_a_failed_run_wrote_is_limited_too(children):  # noqa: F811
    source = HEAD + "for at in range(3000):\n    print('x' * 100_000)\n" + "def position(bars):\n    return 1 / 0\n"
    with pytest.raises(StrategyError) as caught:
        children.run_job("run", job(source))
    assert sum(len(row["text"]) for row in caught.value.logs) < 1_100_000 and caught.value.logs_dropped + len(caught.value.logs) == 3000


def test_an_answer_without_end_is_not_taken_in(children, monkeypatch):  # noqa: F811
    monkeypatch.setattr(sandbox, "LONGEST", 20_000)
    with pytest.raises(StrategyError) as caught:
        children.run_job("run", job(RIGHT, verify=False))
    assert "太大" in caught.value.problem["message"] and "self.log" in caught.value.problem["hint"]


# -- S5: memory -------------------------------------------------------------------------------------- #

def test_the_memory_of_a_strategy_and_their_number_follow_the_machine():
    giga = 1024 ** 3
    assert [sandbox_guard.share(int(total * giga)) / giga for total in (0.5, 1, 2, 4, 8, 64)] == [0.25, 0.25, 0.5, 1, 2, 2]
    assert [sandbox_guard.places(int(total * giga)) for total in (1, 2, 3.8, 7.6, 12, 64)] == [1, 2, 3, 3, 4, 4]
    for total in (1, 2, 4, 8, 12, 64):
        runs, whole = sandbox_guard.places(total * giga), total * giga
        assert sandbox_guard.share(whole) * runs <= whole * 0.75 and sandbox_guard.family(whole) * runs <= whole * 0.75, "a quarter is left for the rest"
        assert sandbox_guard.family(whole) >= sandbox_guard.share(whole)
    assert sandbox_guard.places(64 * giga, most=2) == 2


KEEPS = HEAD + textwrap.dedent("""
    class Mine(Strategy):
        def init(self):
            self.kept = []
        def next(self):
            if len(self.kept) < {}: self.kept.append(np.ones(131_072))
            elif not self.position: self.buy()
            elif self.position.days > 5: self.close()
""")


@LINUX
@pytest.mark.parametrize("kept, least, bound", [(150, 300, 1200), (300, 300, 850)])
def test_the_processes_of_a_check_share_the_memory_of_a_small_machine(children, monkeypatch, kept, least, bound):  # noqa: F811
    """512 MB for a process on 2 GB: threads that only wait took most of it as addresses, each run stood in memory beside the one before it, and four
    processes at once had what each may have. A process that ran out of memory was then no answer, or worse, one about later days."""
    monkeypatch.setattr(sandbox_guard, "machine_memory", lambda: 2 * 1024 ** 3)
    most, stop, page = [0], threading.Event(), os.sysconf("SC_PAGE_SIZE")

    def watch():
        while not stop.wait(0.05):
            used = 0
            for pid in sandbox_guard.descendants(os.getpid()):
                with contextlib.suppress(OSError, ValueError):
                    used += int(Path(f"/proc/{pid}/statm").read_text().split()[1]) * page
            most[0] = max(most[0], used)
    thread = threading.Thread(target=watch, daemon=True)
    thread.start()
    try:
        answer = children.run_job("run", job(KEEPS.format(kept)))
    finally:
        stop.set()
        thread.join()
    assert accused(answer) == ([], []) and len(answer["cuts"]) >= 30
    assert least < most[0] / 1024 ** 2 < bound, "two processes with the 150 MB, and the spare one; or one at a time with the 300 MB"


def test_too_little_memory_for_a_rerun_is_no_finding_about_later_days(children):  # noqa: F811
    source = HEAD + "class Mine(Strategy):\n    def next(self):\n        self.buy()\n        if self.data.history(3)['close'].iloc[-1] < 0 or self._engine is None: pass\n"
    runs = sandbox_child.Job({"kind": "run", "payload": job(source)}, None)
    runs.module = sandbox_child.Module(source)

    class Full:
        strategy = None
        day = staticmethod(lambda: None)

        def run(self, *args, **more):
            raise MemoryError
    runs.runner = Full()
    with pytest.raises(MemoryError):
        runs.cut(MARKET, None, DAYS[120], DAYS[300], "removed", DAYS[-1], {"orders": [], "wanted": None})


@LINUX
def test_the_limit_of_a_container_counts(monkeypatch, tmp_path):
    real = Path.read_text
    given = {"/proc/self/cgroup": "0::/a/b\n", "/sys/fs/cgroup/a/b/memory.max": "max\n", "/sys/fs/cgroup/a/memory.max": f"{2 * 1024 ** 3}\n"}

    def read(self, *args, **more):
        if str(self) in given:
            return given[str(self)]
        if str(self).startswith("/sys/fs/cgroup"):
            raise FileNotFoundError(str(self))
        return real(self, *args, **more)
    monkeypatch.setattr(Path, "read_text", read)
    assert sandbox_guard.machine_memory() == 2 * 1024 ** 3
    given.update({"/proc/self/cgroup": "5:cpu:/x\n4:memory:/docker/abc\n", "/sys/fs/cgroup/memory/docker/abc/memory.limit_in_bytes": f"{1024 ** 3}\n"})
    assert sandbox_guard.machine_memory() == 1024 ** 3


@LINUX
def test_a_strategy_gets_its_share_and_no_more_and_goes_first(children, monkeypatch):  # noqa: F811
    monkeypatch.setattr(sandbox_guard, "machine_memory", lambda: 2 * 1024 ** 3)
    keeps = method(["self.big = np.ones({})"], "self.log(1)")
    assert children.run_job("run", job(keeps.format(20_000_000), verify=False))["record"], "160 MB of the 512 MB"
    with pytest.raises(StrategyError) as caught:
        children.run_job("run", job(keeps.format(80_000_000), verify=False))
    assert caught.value.problem["kind"] == "memory"
    child = sandbox._Child()
    try:
        assert child.rows.get(timeout=30)["type"] == "ready"
        assert Path(f"/proc/{child.process.pid}/oom_score_adj").read_text().strip() == "900"
    finally:
        child.close()


# -- S10: any text ------------------------------------------------------------------------------------ #

def _texts():
    head = "from backtesting.write import *\n"
    tail = "\ndef position(bars):\n    return bars.close > 0\n"
    cls = "class Mine(Strategy):\n    def next(self):\n        "
    yield "names that do not exist", head + "\n".join(f"a{at} = b{at}" for at in range(12_000)) + tail
    yield "the same in a class", head + cls + "\n        ".join(f"self.a{at} = self.b{at}" for at in range(6_000)) + "\n"
    yield "minus signs", "x = " + "-" * 90_000 + "1"
    yield "brackets", "x = " + "(" * 90_000
    yield "a long sum", head + "x = " + " + ".join(["1"] * 60_000) + tail
    yield "divided again and again", head + cls.replace("next(self):\n", "next(self):\n        c = self.data.close\n") + "self.x = c" + " / 2" * 250 + "\n"
    yield "many functions", head + "\n".join(f"def f{at}(): return g{at}" for at in range(6_000)) + tail
    yield "many classes", head + "\n".join(f"class C{at}(Strategy): pass" for at in range(6_000))
    yield "a chain of classes", head + "class C0(Strategy): pass\n" + "\n".join(f"class C{at}(C{at - 1}): pass" for at in range(1, 5_000))
    yield "one long line", head + "x = [" + ", ".join(f"y{at}" for at in range(20_000)) + "]" + tail
    yield "one long line in Chinese", head + "x = [" + ", ".join(f"价{at}" for at in range(18_000)) + "]" + tail
    yield "a very long name", head + "x" * 150_000 + " = 1\n" + "x" * 150_000 + "y" + tail
    yield "digits", head + "x = " + "1" * 190_000 + tail
    yield "digits that are no number", "x = " + "1" * 190_000 + "%a"
    yield "a large number", head + "def position(bars):\n    return bars.close > 0x" + "f" * 150_000 + "\n"
    yield "a formula", "MA:" + "MA " * 60_000
    yield "prose", "how do i do this " * 10_000
    yield "dots", head + "x = a" + ".b" * 80_000 + tail
    yield "deep in every line", head + cls + "\n        ".join("self.x = " + "-" * 150 + "self.data.close" for _ in range(1_100)) + "\n"
    yield "calls", head + "x = f(" + "f(" * 80 + "1" + ")" * 81 + tail
    yield "days", head + "x = [" + ", ".join(["'2024-01-02'"] * 14_000) + "]" + tail
    yield "waits", head + cls + "\n        ".join(f"self.o{at} = self.buy()\n        if self.o{at}: return" for at in range(2_500)) + "\n"


TEXTS = dict(_texts())


@pytest.mark.parametrize("name", TEXTS)
def test_the_check_of_any_text_ends_soon(name):
    """The page asks while somebody types, in the process that serves everybody."""
    begin = time.process_time()
    report = static_check.check(TEXTS[name])
    assert time.process_time() - begin < 15, name             # 2 seconds alone, 7 beside many other tests
    assert len(report.problems) <= static_check.MOST_PROBLEMS + 1 and all(len(row["message"]) < 1000 and len(row["hint"] or "") < 2000 for row in report.problems)
    assert name in ("divided again and again", "a large number", "days") or report.problems, name


def test_an_ordinary_mistake_still_gets_its_hint_among_many():
    report = static_check.check(HEAD + "def position(bars):\n    fast = sma(bars.close, 5)\n    return fsat > bars.close\n")
    assert [(row["message"], row["hint"]) for row in report.problems] == [("没有 fsat 这个名字", "是不是 fast？")]
    many = static_check.check(HEAD + "\n".join(f"a{at} = b{at}" for at in range(300)) + "\ndef position(bars):\n    return bars.close > 0\n").problems
    assert len(many) == static_check.MOST_PROBLEMS and sum(bool(row["hint"]) for row in many) == static_check.MOST_HINTS


# -- S13: what is left behind ------------------------------------------------------------------------- #

def _runs(pid):
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:
        return False


@LINUX
def test_what_a_child_started_ends_with_it(tmp_path):
    """Also a process that left its group, and one whose parent has ended: that is how a program goes to the background."""
    note = tmp_path / "pids"
    code = textwrap.dedent(f'''
        import os, subprocess, time
        from backtesting import sandbox_guard
        sandbox_guard.adopt()
        subprocess.Popen(["sleep", "300"], start_new_session=True)
        subprocess.run(["sh", "-c", "setsid sleep 300 & setsid sh -c 'sleep 300 & sleep 300' &"])
        time.sleep(0.5)
        open({str(note)!r}, "w").write(" ".join(map(str, sandbox_guard.descendants(os.getpid()))))
        print('{{"type": "ready"}}', flush=True)
        time.sleep(300)
    ''')
    before = sandbox.COMMAND
    sandbox.COMMAND = [sys.executable, "-c", code]
    try:
        child = sandbox._Child()
    finally:
        sandbox.COMMAND = before
    try:
        assert child.rows.get(timeout=30)["type"] == "ready"
        started = [int(pid) for pid in note.read_text().split()]
        assert len(started) >= 4 and all(map(_runs, started))
    finally:
        child.close()
    end = time.monotonic() + 5
    while any(map(_runs, started)) and time.monotonic() < end:
        time.sleep(0.05)
    assert not any(map(_runs, started)) and not Path(child.directory).exists()


@LINUX
def test_a_child_ends_when_its_server_is_killed(tmp_path):
    """A server that is killed can clear nothing away: the child does, and the next server sweeps what is left."""
    code = textwrap.dedent('''
        import sys, threading
        from backtesting import sandbox
        from tests.backtesting import test_own_code as t
        threading.Thread(target=lambda: sandbox.run_job("run", t.job(t.ENDLESS), timeout=100), daemon=True).start()
        import time
        time.sleep(4)
        for child in sandbox._places.children: print(child.process.pid, child.directory, flush=True)
        print("", flush=True)
        time.sleep(100)
    ''')
    server = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True, cwd=Path(__file__).resolve().parents[2],
                              env={**os.environ, "TMPDIR": str(tmp_path), "PYTHONPATH": os.pathsep.join(sys.path)})
    try:
        rows = [line.split() for line in iter(server.stdout.readline, "\n")]
        pids, folders = [int(pid) for pid, _ in rows], [Path(folder) for _, folder in rows]
        assert len(rows) == 2 and all(map(_runs, pids)), "the one at work and the spare one"
        assert all(folder.is_dir() and folder.name.startswith(f"backtest-child-{server.pid}-") for folder in folders)
    finally:
        server.send_signal(signal.SIGKILL)
        server.wait()
    end = time.monotonic() + 10
    while (any(map(_runs, pids)) or any(folder.exists() for folder in folders)) and time.monotonic() < end:
        time.sleep(0.1)
    assert not any(map(_runs, pids)) and not any(folder.exists() for folder in folders)


@pytest.mark.parametrize("asked", [False, True])
def test_a_child_whose_answers_nobody_reads_clears_its_folder_away(tmp_path, asked):
    """The server went while the child was still importing, or just before an answer: the pipe says so earlier than the look for the parent."""
    folder = tmp_path / "backtest-child-1-abc"
    folder.mkdir()
    env = {**sandbox._Child._environment(type("Any", (), {"directory": str(folder)})()), "BACKTEST_SERVER": "0"}
    child = subprocess.Popen(sandbox.COMMAND, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=folder, env=env)
    if asked:
        assert b"ready" in child.stdout.readline()
    child.stdout.close()
    if asked:
        child.stdin.write(json.dumps({"kind": "run", "payload": job(RIGHT), "limits": {}}).encode() + b"\n")
        child.stdin.flush()
    assert child.wait(60) == 0 and b"Traceback" not in child.stderr.read()
    assert not folder.exists()
    child.stdin.close()
    child.stderr.close()


def test_a_spare_child_that_is_being_started_ends_with_the_application_too(monkeypatch, tmp_path):
    monkeypatch.setattr(sandbox_guard.tempfile, "tempdir", str(tmp_path))
    places, begun, go_on = sandbox._Places(), threading.Event(), threading.Event()
    make = sandbox._Child.__init__

    def slowly(self):
        begun.set()
        go_on.wait(10)
        make(self)
    monkeypatch.setattr(sandbox._Child, "__init__", slowly)
    threads = [threading.Thread(target=places.refill, args=(places.stops,), daemon=True)]
    threads[0].start()
    assert begun.wait(10)
    threads.append(threading.Thread(target=places.end_all, daemon=True))
    threads[1].start()
    time.sleep(0.2)
    go_on.set()
    for thread in threads:
        thread.join(20)
    assert places.taken == 0 and places.spare is None and list(tmp_path.iterdir()) == []
    places.refill(places.stops - 1)
    assert places.taken == 0 and places.spare is None, "asked for before the end: none is started after it"


def test_who_ends_a_child_waits_for_somebody_who_is_at_it(monkeypatch):
    """The job that was stopped clears its child away in a thread; the application must not be gone before that is done."""
    child, slow = sandbox._Child(), threading.Event()
    clear = sandbox.shutil.rmtree

    def slowly(*args, **more):
        slow.set()
        time.sleep(0.5)
        clear(*args, **more)
    monkeypatch.setattr(sandbox.shutil, "rmtree", slowly)
    threading.Thread(target=child.close, daemon=True).start()
    assert slow.wait(10)
    child.close()
    assert not Path(child.directory).exists()


def test_folders_of_servers_that_are_gone_are_removed(monkeypatch, tmp_path):
    monkeypatch.setattr(sandbox_guard.tempfile, "tempdir", str(tmp_path))
    gone = subprocess.Popen([sys.executable, "-c", ""])
    gone.wait()
    old, recent = tmp_path / "backtest-child-abcd1234", tmp_path / "backtest-child-efgh5678"
    kept = [Path(sandbox_guard.folder()), recent, tmp_path / "backtest-children", tmp_path / "other"]
    for folder in (tmp_path / f"backtest-child-{gone.pid}-x1", old, *kept[1:]):
        folder.mkdir()
    os.utime(old, (time.time() - 200_000,) * 2)
    assert sandbox_guard.sweep() == 2 and sorted(tmp_path.iterdir()) == sorted(kept)


@pytest.mark.parametrize("starting", [True, False], ids=["while it starts", "while it runs"])
def test_the_end_of_the_application_ends_every_child(monkeypatch, starting):
    stopped, there, begun = [], threading.Event(), threading.Event()

    def told(stage, share):
        there.set()
        if stage != "starting":
            begun.set()

    def work():
        try:
            sandbox.run_job("run", job(ENDLESS), timeout=100, on_progress=told)
        except Exception as error:
            stopped.append(error)
    thread = threading.Thread(target=work, daemon=True)
    thread.start()
    assert (there if starting else begun).wait(60)
    folders = [Path(child.directory) for child in sandbox._places.children if not child.closed]
    assert folders and all(folder.is_dir() for folder in folders)
    sandbox.shutdown()
    thread.join(20)
    assert [type(error) for error in stopped] == [sandbox.Stopped] and not any(folder.exists() for folder in folders), "not that the memory was full"

