"""Reading an own strategy without running it, in a few milliseconds: mistakes with their line, names that do not exist, signs of future
data, and what the page has to know before a run.

    report = check(source)
    report.problems      problem records of contracts.py, errors first; an error stops a save and a run, a warning does not
    report.form          "function" (position(bars)), "class" (init / next), "legacy" (on_bar), None: no strategy found
    report.classes       the strategies in the file, in order; report.name: what the file calls itself
    report.params        the parameters written with plain numbers, as the pages contract lists them; None when they are not
    report.remembers_prices, report.defines_on_corporate_action, report.price_mode

It guards against accidents. It is not a wall against someone who wants to get around it: own strategies run with the rights of the application's
user, in a child process (sandbox.py), and only when they were switched on.

What it says about future data are signs ("可能"): shift(-1), statistics over a whole column, iloc[i + 1]. The look-ahead test of the run looks at
what the code does; what a person saw on the chart and wrote down as a date or a price is known to nobody but that person, so it is only remarked on.

The work is bounded for every text that may be sent (the page asks while somebody types, inside the server): a text whose tree is too large or too
deep is not read, MOST_PROBLEMS problems are told, and for MOST_HINTS names what may have been meant.
"""
from __future__ import annotations

import ast
import builtins
import hashlib
import logging
import re
from bisect import bisect_left
from dataclasses import dataclass, field
from functools import cached_property
from itertools import accumulate
from typing import Any, Callable, Dict, Iterable, Iterator, List, Mapping, Optional, Sequence, Set, Tuple, Union

from backtesting.analyzer.ahead import MANY_DAYS
from backtesting.contracts import problem_record
from backtesting.strategies import authoring, columns, from_elsewhere
from backtesting.strategies.authoring import DATA_COLUMNS, INDICATOR_NAMES, STRATEGY_FILE, STRATEGY_NAMES, Param, did_you_mean, meant
from backtesting.strategies.mistakes import A_DAY, CALLED, DRAWING, name_hint, syntax_problem
from core.texts import msg

#: What an own strategy may import; everything below these packages too.
ALLOWED = ("numpy", "pandas", "math", "statistics", "datetime", "collections", "itertools", "functools", "typing", "dataclasses", "random",
           "operator", "enum", "re", "decimal", "copy", "bisect", "heapq", "calendar", "warnings", "string", "abc", "json", "fractions", "numbers",
           "__future__", "backtesting.write", "backtesting.strategies", "backtesting.factors")
_USE_DATA = msg("行情用 self.data 或 bars，要看的内容用 self.log(…)。")
_USE_RETURN = msg("去掉这一行；这一天不想做什么就写 return。")
_REFUSED_CALLS = {"open": msg("读写文件"), "exec": msg("执行文字里的代码"), "eval": msg("执行文字里的代码"), "compile": msg("执行文字里的代码"),
                  "__import__": msg("引用别的模块"), "input": msg("等待输入"), "exit": msg("退出程序"), "quit": msg("退出程序"),
                  "breakpoint": msg("停下来调试")}
_FILE_METHODS = ("read_csv", "read_excel", "read_json", "read_parquet", "read_pickle", "read_sql", "read_html", "read_table", "to_csv", "to_excel",
                 "to_json", "to_parquet", "to_pickle", "to_sql", "savetxt", "loadtxt", "save", "load", "genfromtxt", "fromfile", "tofile")
#: These give a text when no file is named.
_TEXT_WITHOUT_FILE = ("to_csv", "to_json")
#: What stands at the head of many notebooks and is not there, by what to do instead.
_NO_DATA_NEEDED = msg("行情不用自己取：股票和区间在页面上选，行情用 self.data 或 bars。")
_JUST_DELETE = msg("删掉这一行就行，用到它的地方也去掉。")
_INSTEAD = {
    **dict.fromkeys(("os", "sys", "subprocess", "shutil", "pathlib", "io", "socket", "requests", "urllib", "http", "sqlite3"),
                    msg("策略不能碰文件、网络和系统；行情用 self.data 或 bars。")),
    **dict.fromkeys(("time", "timeit", "tqdm", "gc", "traceback", "IPython", "pickle", "typing_extensions", "locale", "pytz"), _JUST_DELETE),
    **dict.fromkeys(("logging", "pprint", "loguru", "tabulate"), msg("删掉这一行就行；要看的内容用 self.log(…) 或 print(…)。")),
    **dict.fromkeys(("matplotlib", "seaborn", "plotly", "mplfinance", "pyecharts", "bokeh"), DRAWING),
    **dict.fromkeys(("talib", "pandas_ta", "ta", "MyTT", "stockstats", "tulipy", "finta"),
                    msg("常用的指标这里都有：sma、ema、rsi、macd、boll、atr、kdj、highest、lowest。在 position 里写 sma(bars.close, 20)，在类里写 self.I.sma(20)。")),
    **dict.fromkeys(("yfinance", "akshare", "tushare", "baostock", "efinance", "adata", "qstock", "easyquotation", "pandas_datareader"), _NO_DATA_NEEDED)}
#: Statistics that take in the whole column they are called on.
_WHOLE = ("mean", "std", "var", "max", "min", "sum", "median", "quantile", "rank", "idxmax", "idxmin", "describe", "corr", "cov", "mode", "skew", "kurt",
          "sort_values", "nlargest", "nsmallest")
_WINDOWS = ("rolling", "expanding", "ewm", "resample", "groupby")
_ONE = ("len", "any", "all", "item", "float", "int", "bool")            # answers that are one value whatever they are asked of
#: A name an own number is kept from, for ``remembers_prices``.
_PRICE_WORDS = {"close", "open", "high", "low", "price", "avg_cost", "entry_price", "vwap", "prev_close", "sma", "ema", "boll", "boll_upper", "boll_mid",
                "boll_lower", "atr", "highest", "lowest", "highest_close", "lowest_close", "macd", "macd_dif", "macd_dea", "macd_hist"}
_NOT_PRICES = {"rsi", "kdj", "kdj_k", "kdj_d", "change_pct", "volatility", "volume_sma", "volume", "amount", "pct_change"}
_CALLBACKS = ("next", "on_bar", "on_trade", "on_order", "on_start")
_KEEPS = ("append", "appendleft", "add", "insert", "extend", "update", "setdefault")
_OLD_BASE = {"on_init", "on_start", "on_bar", "on_order", "on_trade", "on_stop", "on_corporate_action", "get_data", "get_position", "close_position",
             "cancel_order", "get_pending_orders", "has_pending_order", "portfolio_value", "symbols", "parameters", "name", "sma", "ema", "rsi", "atr"}
#: A day somebody wrote down: 2024-03-01, 2024/3/1, 20240301; and how many of them are a list of days, not a period.
_MONTH, _OF_MONTH = r"(0?[1-9]|1[0-2])", r"(0?[1-9]|[12]\d|3[01])"
#: A date as people write it, each with the places of year, month and day among the groups: 2024-1-17, 20240117, 2024年1月17日, 01/17/2024.
_DAYS = (
    (re.compile(rf"(?<!\d)((?:19|20)\d\d)([-/.]){_MONTH}\2{_OF_MONTH}(?!\d)"), (1, 3, 4)),
    (re.compile(r"(?<!\d)((?:19|20)\d\d)(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])(?!\d)"), (1, 2, 3)),
    (re.compile(rf"(?<!\d)((?:19|20)?\d\d)\s*年\s*{_MONTH}\s*月\s*{_OF_MONTH}(?!\d)\s*[日号]?"), (1, 2, 3)),
    (re.compile(rf"(?<!\d){_MONTH}([-/.]){_OF_MONTH}\2((?:19|20)\d\d)(?!\d)"), (4, 1, 3)),
    (re.compile(rf"(?<!\d){_OF_MONTH}([-/.]){_MONTH}\2((?:19|20)\d\d)(?!\d)"), (4, 3, 1)),
)
_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
_MONTH_NAME = r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\b\.?"
#: Jan 17, 2024 and 17 Jan 2024.
_NAMED_DAYS = (
    (re.compile(rf"\b{_MONTH_NAME}\s*{_OF_MONTH}(?:st|nd|rd|th)?\s*,?\s*((?:19|20)\d\d)(?!\d)", re.I), (3, 1, 2)),
    (re.compile(rf"(?<!\d){_OF_MONTH}(?:st|nd|rd|th)?[\s-]*{_MONTH_NAME}[\s,-]*((?:19|20)\d\d)(?!\d)", re.I), (3, 2, 1)),
)
_SHORT_DAY = re.compile(r"(?:0[5-9]|[12]\d)(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])")


def _day_of_a_short_year(found: "re.Match") -> bool:
    """24-01-17, 1/17/24 or 17.1.24."""
    one, two, three = int(found[1]), int(found[3]), int(found[4])
    year, month, day = lambda number: 5 <= number <= 39, lambda number: 1 <= number <= 12, lambda number: 1 <= number <= 31      # noqa: E731
    return year(one) and month(two) and day(three) or year(three) and (month(one) and day(two) or day(one) and month(two))


def _day_of_a_month(found: "re.Match") -> bool:
    return 1 <= int(found[1]) <= 12 and 1 <= int(found[2]) <= 31


#: What can be a date and many other things: (the shape, whether a text must be that and nothing else, whether it can be a date, whether each place
#: counts: 01-17 below 2023 and below 2024 are two days). They are dates when at least so many of one shape stand in the code, and nearly all of
#: them can be one: 220315; 24-01-17 and 1/17/24; the 01-17 of {"2024": ["01-17", ...]}; 1月17日.
_SHORT_DAYS = 3
_UNSURE = (
    (re.compile(r"(?<!\d)\d{6}(?!\d)"), False, lambda found: _SHORT_DAY.fullmatch(found[0]) is not None, False),
    (re.compile(r"(?<!\d)(\d{1,2})([-/.])(\d{1,2})\2(\d{1,2})(?!\d)"), False, _day_of_a_short_year, False),
    (re.compile(r"\s*(\d{1,2})[-/](\d{1,2})\s*"), True, _day_of_a_month, True),
    (re.compile(r"(?<!\d)(?<!年)(?<!年\s)(\d{1,2})\s*月\s*(\d{1,2})\s*[日号]"), False, _day_of_a_month, True),
)

MOST_PROBLEMS = 50
MOST_HINTS = 20
MOST_STRATEGIES = 30
MOST_LETTERS = 200                     # of one name
MOST_WORK = 3_000_000                  # all parts of the tree, each counted once for every level it is deep; a long file of a person has 200,000
DEEPEST = 300

logger = logging.getLogger(__name__)


#: What is made of its first argument: pd.Series(bars.dates.month), np.asarray(bars.dates).
_MADE_OF = ("Series", "Index", "DatetimeIndex", "to_datetime", "array", "asarray")


def _asks_the_calendar(node: Optional[ast.AST], named: Mapping[str, Sequence[ast.AST]], depth: int = 0) -> bool:
    """bars.dates.month, bars.close.index.to_series().dt.month, pd.Series(bars.dates.month), year * 12 + month: a column that comes from the days and
    from nothing else, no price among it. ``named``: what every name of the file was given; a name stands for all of that."""
    if depth > 12 or node is None:
        return False
    again = lambda item: _asks_the_calendar(item, named, depth + 1)                                 # noqa: E731
    if isinstance(node, ast.Name):
        return bool(named.get(node.id)) and all(map(again, named[node.id]))
    if isinstance(node, ast.Attribute):
        return node.attr in ("dates", "index") or again(node.value)
    if isinstance(node, ast.Subscript):
        return again(node.value)
    if isinstance(node, ast.BinOp):
        sides = [side for side in (node.left, node.right) if _number(side) is None]
        return bool(sides) and all(map(again, sides))
    if isinstance(node, ast.Call):
        if (_dotted(node.func) or "").split(".")[-1] in _MADE_OF and node.args:
            return again(node.args[0])
        return isinstance(node.func, ast.Attribute) and not node.func.attr == "groupby" and again(node.func.value)
    return False


@dataclass
class Report:
    problems: List[Dict[str, Any]] = field(default_factory=list)
    form: Optional[str] = None
    classes: List[str] = field(default_factory=list)
    name: Optional[str] = None
    doc: str = ""
    params: Optional[List[Dict[str, Any]]] = None
    imports: List[str] = field(default_factory=list)
    names: List[str] = field(default_factory=list)               # what the file defines, for hints about errors of the run
    remembers_prices: bool = False
    defines_on_corporate_action: bool = False
    answer_line: Optional[int] = None                            # position(): the line of its last return
    typed_days: int = 0                                          # how many different dates stand in it
    twice: List[str] = field(default_factory=list)               # what never runs because the same name stands again further down, in sentences
    sha256: str = ""

    @property
    def ok(self) -> bool:
        return not any(problem["level"] == "error" for problem in self.problems)

    @property
    def price_mode(self) -> str:
        """How a run reads prices unless the person says otherwise (DECISIONS 7): "qfq" for a strategy that keeps a price from one day to the
        next and does not say what becomes of it on an ex-date, else "real"."""
        return "qfq" if self.remembers_prices and not self.defines_on_corporate_action else "real"


def _days_in(text: str) -> Set[str]:
    """The dates in a text, each as yyyymmdd. 05/01/2024 is one date, whichever of its two numbers is the month."""
    found, places = set(), set()
    for pattern, groups in (*_DAYS, *_NAMED_DAYS):
        for match in pattern.finditer(text):
            if match.start() not in places:
                places.add(match.start())
                year, month, day = (_MONTHS.index(match[group][:3].lower()) + 1 if match[group][0].isalpha() else int(match[group]) for group in groups)
                found.add(f"{year + 2000 if year < 100 else year:04d}{month:02d}{day:02d}")
    return found


def refused_hint(name: str) -> str:
    return _USE_RETURN if name in ("exit", "quit") else msg("数字写成参数：n = Param(20, 5, 120, \"天数\")。") if name == "input" else _USE_DATA


def import_hint(module: str) -> str:
    """What to do about a line that imports what a strategy cannot have."""
    if module.startswith(("backtesting", ".")):
        return msg("策略要用的都写在这一行：from backtesting.write import *")
    return _INSTEAD.get(module.split(".")[0]) or msg("可以用 numpy、pandas、math、statistics、datetime、collections、random 等；自己的函数直接写在这个文件里。")


def source_sha256(source: str) -> str:
    return hashlib.sha256(source.encode("utf-8")).hexdigest()


def check(source: str, strategy: Optional[str] = None) -> Report:
    """What can be said about ``source`` without running it. Never raises for a mistake in it. ``strategy``: the class that form, parameters and
    remembered prices are told of, when the file has several; None: the first."""
    report = Report(sha256=source_sha256(source))
    told = from_elsewhere.not_code(source)
    if told is not None:
        report.problems.append(told)
        return report
    try:
        tree = ast.parse(source, STRATEGY_FILE)
        compile(tree, STRATEGY_FILE, "exec")                         # finds what the grammar allows and Python does not: a return outside a function
    except (SyntaxError, ValueError) as error:
        report.problems.append(syntax_problem(error, source))
        if from_elsewhere.prose_at(source, report.problems[0]["line"]):
            report.problems[0].update(message=msg("这一行是文字，不是代码"), hint=msg("要留着，就在这一行最前面加 #；不要就删掉。"))
        return report
    except (RecursionError, MemoryError):                            # Python's parser says the one or the other
        report.problems.append(_too_deep())
        return report
    too_large = _too_large(tree)
    if too_large is not None:
        report.problems.append(too_large)
        return report
    try:
        _Reader(source, tree, report, strategy).read()
    except RecursionError:
        report.problems.append(_too_deep())
    except (ValueError, OverflowError):                              # a number that cannot even be written down
        logger.warning("an own strategy could not be read to its end", exc_info=True)
        report.problems.append(problem_record(msg("代码里有一个数字大得读不了"), kind="syntax"))
    report.problems.sort(key=lambda problem: (problem["level"] != "error", problem["line"] or 10 ** 9, problem["column"] or 0))
    return report


def _too_deep() -> Dict[str, Any]:
    return problem_record(msg("这段代码套得太深，读不了"), kind="syntax", hint=msg("把长算式拆成几行，每一行先存成一个名字。"))


def _too_large(tree: ast.AST) -> Optional[Dict[str, Any]]:
    """The problem of a text that nobody typed: it is not read any further."""
    work, stack = 0, [(tree, 1)]
    while stack:
        node, depth = stack.pop()
        work += depth
        if depth > DEEPEST:
            return _too_deep()
        if work > MOST_WORK:
            return problem_record(msg("这段代码太长，检查不了"), kind="syntax", hint=msg("只留要用的部分；一长串数据写不进策略。"))
        for name in ("id", "attr", "name", "arg", "asname"):
            word = getattr(node, name, None)
            if isinstance(word, str) and len(word) > MOST_LETTERS:
                return problem_record(msg("有一个名字太长，最多 {count} 个字", count=MOST_LETTERS), kind="syntax", line=getattr(node, "lineno", None))
        stack.extend((item, depth + 1) for item in ast.iter_child_nodes(node))
    return None


# ------------------------------------------------------------------ #
#  Helpers for the tree
# ------------------------------------------------------------------ #

def _dotted(node: ast.AST) -> Optional[str]:
    """self.data.close of such an expression, else None."""
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        return ".".join([node.id, *reversed(parts)])
    return None


def _number(node: ast.AST) -> Optional[float]:
    """The number an expression is, a minus sign included."""
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        value = _number(node.operand)
        return None if value is None else -value if isinstance(node.op, ast.USub) else value
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool) else None


def _by_name(node: ast.Call, names: Sequence[str]) -> List[ast.AST]:
    """The values of these keywords, in this order; [] when one is missing."""
    given = {item.arg: item.value for item in node.keywords}
    return [given[name] for name in names] if set(names) <= set(given) else []


def _inside(node: ast.AST) -> Iterator[ast.AST]:
    """Everything in a function or class body except what belongs to a function or class of its own, top to bottom."""
    stack = [*ast.iter_child_nodes(node)][::-1]
    while stack:
        item = stack.pop()
        yield item
        if not isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            stack.extend([*ast.iter_child_nodes(item)][::-1])


def _targets(node: ast.AST) -> Iterator[ast.AST]:
    if isinstance(node, (ast.Tuple, ast.List)):
        for item in node.elts:
            yield from _targets(item)
    elif isinstance(node, ast.Starred):
        yield from _targets(node.value)
    else:
        yield node


class _Reader:
    def __init__(self, source: str, tree: ast.Module, report: Report, wanted: Optional[str] = None):
        self.lines, self.tree, self.report, self.wanted = source.splitlines(), tree, report, wanted
        self.all_known = False                   # a name could come from somewhere this cannot see (import * of another module)
        self.written: Dict[str, str] = {}        # local name -> what it is in backtesting.write
        self.libraries: Set[str] = set()         # what numpy and pandas are called here
        self.borrowed: Dict[str, str] = {}       # local name -> what it is in numpy or pandas
        self.told: Set[Tuple[Optional[int], str]] = set()
        self.places: Dict[int, Optional[List[int]]] = {}             # line -> at which byte each of its letters begins
        self.hints = MOST_HINTS

    # -- problems ------------------------------------------------------- #

    @property
    def full(self) -> bool:
        """Enough was found. Whoever has mended these asks again."""
        return len(self.report.problems) >= MOST_PROBLEMS

    def note(self, node: ast.AST, message: str, hint: Union[str, Callable[[], Optional[str]], None] = None, *, kind: str = "name", level: str = "error") -> None:
        """One problem at ``node``, once for a line. ``hint``: a function when it takes work to find it."""
        line, start = getattr(node, "lineno", None), getattr(node, "col_offset", None)
        if (line, message) in self.told or self.full:
            return
        self.told.add((line, message))
        end = getattr(node, "end_col_offset", None) if getattr(node, "end_lineno", None) == line else None
        column = lambda offset: None if offset is None or line is None else self._column(line, offset)       # noqa: E731
        self.report.problems.append(problem_record(message, kind=kind, level=level, hint=hint() if callable(hint) else hint, line=line, column=column(start),
                                                   end_column=column(end)))

    def _column(self, line: int, offset: int) -> int:
        """From the bytes of the tree to the letters of the page."""
        if line not in self.places:
            text = self.lines[line - 1] if line <= len(self.lines) else ""
            self.places[line] = None if text.isascii() else list(accumulate((len(letter.encode("utf-8", "replace")) for letter in text), initial=0))
        starts = self.places[line]
        return offset + 1 if starts is None else bisect_left(starts, offset) + 1

    def name_only(self, node: ast.Attribute) -> ast.AST:
        """The place of the last name of a.b.c, to mark that alone."""
        place = ast.Name(id=node.attr)
        place.lineno = place.end_lineno = node.end_lineno
        place.end_col_offset = node.end_col_offset
        place.col_offset = node.end_col_offset - len(node.attr.encode("utf-8"))
        return place

    # -- the file ------------------------------------------------------- #

    def read(self) -> None:
        report = self.report
        self.imports()
        self.find()
        report.doc = (ast.get_docstring(self.strategy) or ast.get_docstring(self.tree) or "").strip() if self.strategy is not None else ""
        self.undefined()
        self.refused()
        for node in ast.walk(self.tree):
            self.everywhere(node)
        self.days()
        if isinstance(self.strategy, ast.FunctionDef):
            _Position(self, self.strategy).read()
        if len(self.classes) > MOST_STRATEGIES:
            self.note(self.classes[MOST_STRATEGIES], msg("一个文件里最多写 {count} 个策略", count=MOST_STRATEGIES), msg("把后面的放进另一个文件。"), kind="load")
        for item in self.classes[:MOST_STRATEGIES]:
            form = report.form
            report.form = self.forms[item.name]
            _Class(self, item).read()
            report.form = form
        self.name()
        self.parameters()
        from_elsewhere.translate(self)

    def imports(self) -> None:
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Import):
                for item in node.names:
                    self._import(node, item.name)
                    if item.name == "backtesting.write":
                        self.all_known = True
                    if item.name.split(".")[0] in ("numpy", "pandas"):
                        self.libraries.add(item.asname or item.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                self._import(node, "." * node.level + module)
                if module.split(".")[0] in ("numpy", "pandas"):
                    self.borrowed.update({item.asname or item.name: item.name for item in node.names})
                if module == "backtesting.write":
                    from backtesting import write
                    for item in node.names:
                        if item.name == "*":
                            self.written.update({name: name for name in write.__all__})
                        elif item.name in write.__all__:
                            self.written[item.asname or item.name] = item.name
                        else:
                            self.note(node, msg("backtesting.write 里没有 {name}", name=item.name), lambda: did_you_mean(item.name, write.__all__), kind="import")   # noqa: B023
                elif any(item.name == "*" for item in node.names):
                    self.all_known = True

    def _import(self, node: ast.AST, module: str) -> None:
        if module and module not in self.report.imports:
            self.report.imports.append(module)
        if not any(module == name or module.startswith(name + ".") for name in ALLOWED):
            self.note(node, msg("策略不能引用 {module}", module=module), import_hint(module), kind="import")

    def written_twice(self, body: List[ast.stmt]) -> None:
        """Functions and classes of one name: Python keeps the last one and says nothing, and half of the strategy never runs."""
        last: Dict[str, ast.AST] = {}
        for item in body:
            if not isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) or item.decorator_list:
                continue
            if item.name in last:
                self.note(last[item.name], msg("这里的 {name} 被第 {line} 行的 {name} 盖掉了，不会运行", name=item.name, line=item.lineno),
                          msg("两个 class 不能同名：给其中一个改名，或者删掉一个。") if isinstance(item, ast.ClassDef) else
                          msg("把两段写进同一个 {name} 里。", name=item.name), kind="load", level="warning")
                self.report.twice.append(msg("代码里有两个 {name}：第 {first} 行的被第 {line} 行的盖掉了，没有运行。", name=item.name, first=last[item.name].lineno,
                                             line=item.lineno))
            last[item.name] = item

    def find(self) -> None:
        """The strategies of the file: a function position, or classes derived from Strategy."""
        report, self.classes, self.strategy = self.report, [], None
        self.written_twice(self.tree.body)
        for item in self.tree.body:
            if isinstance(item, ast.ClassDef):
                self.written_twice(item.body)
        functions = {node.name: node for node in self.tree.body if isinstance(node, ast.FunctionDef)}
        bases: Dict[str, ast.ClassDef] = {node.name: node for node in self.tree.body if isinstance(node, ast.ClassDef)}
        old = {alias.asname or alias.name for node in ast.walk(self.tree) if isinstance(node, ast.ImportFrom)
               and (node.module or "").startswith("backtesting") and node.module != "backtesting.write" for alias in node.names}

        forms: Dict[str, Optional[str]] = {}

        def root(item: ast.ClassDef) -> Optional[str]:
            if item.name in forms:
                return forms[item.name]
            forms[item.name] = None                                      # for a class that comes back to itself
            for base in item.bases:
                name = (_dotted(base) or "").split(".")[-1]
                if self.written.get(name) == "Strategy" or name == "Strategy" and name not in old:
                    found = "class"
                elif name == "Strategy" or name in old and name.endswith("Strategy"):
                    found = "legacy"
                else:
                    found = root(bases[name]) if name in bases else None
                if found:
                    forms[item.name] = found
                    break
            return forms[item.name]
        for item in bases.values():
            root(item)
        self.forms = forms
        derived_from = {(_dotted(base) or "").split(".")[-1] for item in bases.values() for base in item.bases}
        self.classes = [item for name, item in bases.items() if forms[name] and name not in derived_from]
        chosen = next((item for item in self.classes if item.name == self.wanted), None)
        if chosen is not None and "position" in functions or chosen is not None and self.classes[0] is not chosen:
            self.strategy = chosen
            report.form = forms[chosen.name]
            report.classes = [*(["position"] if "position" in functions else []), *[item.name for item in self.classes]]
        elif self.wanted == "weights" and "weights" in functions:
            # The portfolio runner has its own contract, including its own arguments and return values.
            report.form, report.classes = "portfolio", ["weights"]
        elif "position" in functions:
            self.strategy = functions["position"]
            report.form, report.classes = "function", ["position"]
            if self.classes:
                report.classes += [item.name for item in self.classes]
                if self.wanted is None:                                  # else he chose between them
                    self.note(self.classes[0], msg("文件里也有 position，运行的是它，这里的 class {name} 不会运行", name=self.classes[0].name),
                              msg("只留一种写法：要用 class，就删掉 position。"), kind="load", level="warning")
                    report.twice.append(msg("代码里既有 position 又有 class {name}：运行的是 position，class 没有运行。", name=self.classes[0].name))
        elif self.classes:
            self.strategy = self.classes[0]
            report.form, report.classes = forms[self.classes[0].name], [item.name for item in self.classes]
        else:
            self._nothing(functions, bases)

    def _nothing(self, functions: Dict[str, ast.FunctionDef], bases: Dict[str, ast.ClassDef]) -> None:
        example = msg("写一个函数 def position(bars):，返回每天要不要持有；或者写 class 名字(Strategy):，里面有 init 和 next。")
        if not self.tree.body:
            self.report.problems.append(problem_record(msg("文件是空的"), kind="load", hint=example))
        elif bases:
            item = next(iter(bases.values()))
            self.note(item, msg("class {name} 不是策略：括号里没有写 Strategy", name=item.name), msg("写成 class {name}(Strategy):", name=item.name), kind="load")
        elif functions:
            near = meant("position", functions) or next(iter(functions))
            self.note(functions[near], msg("没有找到策略：函数的名字要是 position", name=near), msg("写成 def position(bars):"), kind="load")
        else:
            self.report.problems.append(problem_record(msg("没有找到策略"), kind="load", hint=example))

    # -- names ------------------------------------------------------------ #

    def undefined(self) -> None:
        """Names that are read and nowhere given a value, function by function."""
        top = _bound(self.tree) | set(self.written) | set(dir(builtins)) | {"__name__", "__file__", "__doc__"}
        self.report.names = sorted(_bound(self.tree) - set(self.written))
        if self.all_known:
            return
        everywhere = {name for node in ast.walk(self.tree) for name in ([node.id] if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store) else [])}
        # x == 5 on a line of its own, with an x that does not exist, was meant to give x a value: said once, by ``everywhere``
        meant_to_set = {id(node.value.left) for node in ast.walk(self.tree) 
                        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Compare) and isinstance(node.value.left, ast.Name)}
        of_self = {node.attr for node in ast.walk(self.tree) if isinstance(node, ast.Attribute) and _dotted(node.value) == "self" and isinstance(node.ctx, ast.Store)}
        of_self |= {name for item in self.classes[:MOST_STRATEGIES] for name in _bound(item)}

        def hint(name: str, known: Tuple[Set[str], ...]) -> Optional[str]:
            if name in of_self:
                return msg("在类里写 self.{name}。", name=name)
            if self.hints <= 0:
                return None
            self.hints -= 1
            return name_hint(name, set().union(*known, everywhere) - set(dir(builtins)) - set(self.written))

        def visit(node: ast.AST, known: Tuple[Set[str], ...]) -> None:
            """``known``: the names of the file, of every function around this, and of the class it stands in."""
            for item in _inside(node):
                if self.full:
                    return
                if isinstance(item, ast.Name) and isinstance(item.ctx, ast.Load) and not any(item.id in names for names in known):
                    if id(item) in meant_to_set:
                        self.note(item, msg("没有 {name} 这个名字：== 是比较，不是保存", name=item.id), msg("要存一个数写一个等号：x = 5。"))
                    else:
                        self.note(item, msg("没有 {name} 这个名字", name=item.id), lambda: hint(item.id, known))          # noqa: B023 - asked at once
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                    visit_function(item, known)
                elif isinstance(item, ast.ClassDef):
                    for part in (*item.bases, *(keyword.value for keyword in item.keywords), *item.decorator_list):
                        visit(ast.Expr(part), known)
                    # Names of a class are not known in its functions: the last place is for them, and empty for a function.
                    visit(ast.Module(item.body, []), (*known[:-1], _bound(item)))

        def visit_function(item: Any, known: Tuple[Set[str], ...]) -> None:
            for part in (*item.args.defaults, *(value for value in item.args.kw_defaults if value is not None)):
                visit(ast.Expr(part), known)
            body = ast.Module(item.body, []) if not isinstance(item, ast.Lambda) else ast.Expr(item.body)
            visit(body, (*known[:-1], _bound(item) | {arg.arg for arg in _args(item)}, set()))
        visit(self.tree, (top, set()))

    def refused(self) -> None:
        for node in ast.walk(self.tree):
            if not isinstance(node, ast.Call):
                continue
            name = node.func.id if isinstance(node.func, ast.Name) else None
            if self.borrowed.get(name) in _FILE_METHODS:
                self.note(node, msg("策略里不能读写文件（{name}）", name=self.borrowed[name]), _USE_DATA, kind="refused")
            elif name in _REFUSED_CALLS:
                self.note(node, msg("策略里不能用 {name}（{what}）", name=name, what=_REFUSED_CALLS[name]), refused_hint(name), kind="refused")
            elif isinstance(node.func, ast.Attribute) and node.func.attr in _TEXT_WITHOUT_FILE and not node.args and \
                    not any(keyword.arg in (None, "path_or_buf") for keyword in node.keywords):
                continue
            elif isinstance(node.func, ast.Attribute) and node.func.attr in _FILE_METHODS and \
                    (_dotted(node.func.value) in {"pd", "np", *self.libraries} or node.func.attr.startswith("to_") or node.func.attr == "tofile"):
                self.note(node, msg("策略里不能读写文件（{name}）", name=node.func.attr), _USE_DATA, kind="refused")

    def days(self) -> None:
        """Days that are written into the code, as texts, as numbers, as date(2024, 3, 1) or (2024, 3, 1). Where they come from only the writer knows.
        Their number goes with the report: the verdict of a run asks for it (analyzer/ahead.py)."""
        found: Set[str] = set()
        shapes: List[Tuple[Set[str], Set[str]]] = [(set(), set()) for _ in _UNSURE]                  # per shape: all of it, and what can be a date
        first: Optional[ast.AST] = None
        first_unsure: Optional[ast.AST] = None
        quoted = {id(node.value) for node in ast.walk(self.tree) if isinstance(node, ast.Expr)}                 # what stands alone is a remark
        for node in ast.walk(self.tree):
            days: Set[str] = set()
            if isinstance(node, ast.Constant) and isinstance(node.value, (str, int)) and not isinstance(node.value, bool) and id(node) not in quoted:
                text = str(node.value)[:20_000]
                days = _days_in(text)
                for (pattern, alone, can_be, every), (seen, good) in zip(_UNSURE, shapes):
                    for match in ([pattern.fullmatch(text)] if alone else pattern.finditer(text)):
                        if match is not None:
                            key = f"{node.lineno}:{node.col_offset}:{match.start()}:{match[0]}" if every else match[0]
                            seen.add(key)
                            if can_be(match):
                                good.add(key)
                                first_unsure = first_unsure or node
            else:
                parts = (node.args or _by_name(node, ("year", "month", "day"))) if isinstance(node, ast.Call) and \
                    (_dotted(node.func) or "").split(".")[-1] in ("date", "datetime", "Timestamp", "Period") \
                    else node.elts if isinstance(node, (ast.Tuple, ast.List)) and len(node.elts) == 3 else ()
                numbers = [_number(item) for item in parts[:3]]
                if len(numbers) == 3 and None not in numbers and all(float(number).is_integer() for number in numbers):
                    days = _days_in("-".join(f"{number:g}" for number in numbers))
            if days and first is None:
                first = node
            found |= days
        for seen, good in shapes:
            if len(good) >= _SHORT_DAYS and len(good) >= 0.8 * len(seen):
                found |= {f"20{text}" for text in good}
        self.report.typed_days = len(found)
        if len(found) >= MANY_DAYS:
            self.note(first or first_unsure, msg("代码里写了 {count} 个日期", count=len(found)),
                      msg("如果是看着走势图挑的，这次回测的收益说明不了什么：当时没有人知道是这几天。检查也查不出来，所以结果不会说它领先。"), kind="future",
                      level="warning")

    @cached_property
    def named(self) -> Dict[str, List[ast.AST]]:
        """Name -> everything it is given in the file with a plain ``name = ...``."""
        out: Dict[str, List[ast.AST]] = {}
        for node in ast.walk(self.tree):
            if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)) and node.value is not None:
                for target in node.targets if isinstance(node, ast.Assign) else [node.target]:
                    if isinstance(target, ast.Name):
                        out.setdefault(target.id, []).append(node.value)
        return out

    # -- things that are wrong anywhere ----------------------------------- #

    def everywhere(self, node: ast.AST) -> None:
        if isinstance(node, ast.Expr):
            value = node.value
            if isinstance(value, ast.Compare) and not any(other["line"] == node.lineno for other in self.report.problems):
                self.note(node, msg("这一行只比较，没有保存结果，等于没写"), msg("要存一个数写一个等号：x = 5。"), kind="load", level="warning")
            elif isinstance(value, ast.Attribute) and (_dotted(value) or "") in ("self.buy", "self.sell", "self.close", "self.close_position", "self.position.close"):
                self.note(node, msg("{name} 后面少了括号，什么也不会做", name=_dotted(value)), msg("写成 {name}()。", name=_dotted(value)))
        elif isinstance(node, ast.While) and isinstance(node.test, ast.Constant) and node.test.value:
            if not any(isinstance(item, (ast.Break, ast.Return, ast.Raise, ast.Yield, ast.YieldFrom)) for item in _inside(node)):
                self.note(node, msg("这个循环没有出口，会一直转下去"), msg("next 每天会自动调用一次，不用自己循环；要循环就写 break。"), kind="timeout")
        elif isinstance(node, ast.Attribute):
            path = _dotted(node) or ""
            if node.attr.startswith("_") and not node.attr.startswith("__") and (path.startswith("self.data.") or path.startswith("self._feed")
                                                                                  or node.attr in ("_df", "_feed", "_engine", "_data", "_table")):
                self.note(self.name_only(node), msg("{name} 里有以后的数据，不能用", name=node.attr),
                          msg("指标写 self.I.sma(20)，最近的行情写 self.data.history(60)。"), kind="future")
        elif isinstance(node, ast.Compare):
            self._compared(node)
            self._a_day_and_a_number(node)
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            self._backwards(node)
            self._not_the_day(node)

    def _compared(self, node: ast.Compare) -> None:
        """a > b & c > d without brackets, and == nan."""
        if any(isinstance(side, ast.BinOp) and isinstance(side.op, (ast.BitAnd, ast.BitOr)) for side in (node.left, *node.comparators)):
            self.note(node, msg("& 和 | 两边的条件没有加括号"), msg("写成 (条件一) & (条件二)，每个条件加括号。"), kind="runtime")
        elif any(isinstance(op, (ast.Eq, ast.NotEq)) for op in node.ops) and any(
                (_dotted(side) or "").split(".")[-1] in ("nan", "NaN", "NAN") for side in (node.left, *node.comparators)):
            self.note(node, msg("和 nan 比较，永远不相等"), msg("判断有没有值写 x == x：没有值时不成立。"), kind="runtime", level="warning")

    def _a_day_and_a_number(self, node: ast.Compare) -> None:
        """self.today == 20240102: a text is never equal to a number, and Python says nothing about it."""
        sides = (node.left, *node.comparators)
        day = next((path for path in map(_dotted, sides) if path in ("self.today", "self.data.date", "self.data.today")), None)
        if day is None or not all(isinstance(op, (ast.Eq, ast.NotEq, ast.In, ast.NotIn)) for op in node.ops):
            return
        number = next((value for side in sides for item in (side.elts if isinstance(side, (ast.List, ast.Tuple, ast.Set)) else (side,))
                       if (value := _number(item)) is not None), None)
        if number is not None:
            self.note(node, msg("{name} 是文字，和数字 {number} 永远不相等", name=day, number=f"{number:g}" if abs(number) < 1e5 else f"{number:.0f}"), A_DAY, kind="runtime",
                      level="warning")

    def _not_the_day(self, node: ast.Call) -> None:
        """The clock of the computer, and random numbers that differ from run to run."""
        path = _dotted(node.func) or ""
        if path.split(".")[-1] in ("now", "today", "utcnow") and path.split(".")[0] in ("datetime", "date", "pd", "dt"):
            self.note(node, msg("{call} 是今天，不是回测走到的那一天", call=f"{path}()"), msg("回测里的日期写 self.today，在 position 里写 bars.dates。"), kind="future", level="warning")
        elif path.endswith("random.default_rng") and not node.args and not node.keywords:
            self.note(node, msg("随机数没有固定，每次运行的结果都不一样"), msg("写上一个数字，例如 np.random.default_rng(1)。"), kind="runtime", level="warning")

    def _backwards(self, node: ast.Call) -> None:
        """Calls that reach forward whatever they are used on."""
        name = node.func.attr
        first = node.args[0] if node.args else next((item.value for item in node.keywords if item.arg == "periods"), None)
        number = None if first is None else _number(first)
        keyword = lambda key: next((item.value for item in node.keywords if item.arg == key), None)              # noqa: E731
        if name in ("shift", "diff", "pct_change") and number is not None and number < 0:
            hint = msg("前一天写 {call}。", call=f"{name}({-number:g})")
            if _asks_the_calendar(node.func.value, self.named):      # shift(1) would mark the first day of the month
                hint = msg("要找每月最后一个交易日，写 {bars}.last_of_month；每周最后一个是 {bars}.last_of_week，每月第一个是 {bars}.first_of_month。交易所的日历事先就知道。",
                           bars="bars" if self.report.form == "function" else "self.data")
            self.note(node, msg("{call} 是以后的数据，当天还不知道", call=f"{name}({number:g})"), hint, kind="future")
        elif name == "rolling" and isinstance(keyword("center"), ast.Constant) and keyword("center").value is True:
            self.note(node, msg("{call} 是以后的数据，当天还不知道", call="rolling(center=True)"), msg("去掉 center=True，只看以前的天数。"), kind="future")
        elif name in ("bfill", "backfill", "interpolate") or name == "fillna" and isinstance(keyword("method"), ast.Constant) \
                and keyword("method").value in ("bfill", "backfill"):
            self.note(node, msg("{call} 用以后的值填前面的空，当天还不知道", call=name), msg("用以前的值填写 .ffill()，或者填一个数 .fillna(0)。"), kind="future")
        elif (_dotted(node.func) or "").startswith("self.data.") and number is not None and number < 0 and name in (*DATA_COLUMNS, "history", "get_series"):
            self.note(node, msg("{call} 是以后的数据，当天还不知道", call=f"self.data.{name}({number:g})"),
                      msg("括号里是几天前：{call} 是前一天。", call=f"self.data.{name}(1)"), kind="future")

    # -- what the page has to know ------------------------------------------ #

    def name(self) -> None:
        """名称 = "…" of the file, or of its class."""
        for body in ([self.tree.body] if self.report.form == "function" else []) + [item.body for item in self.classes[:1]] + [self.tree.body]:
            for node in body:
                if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str) \
                        and any(isinstance(target, ast.Name) and target.id in ("名称", "name") for target in node.targets):
                    self.report.name = node.value.value.strip()[:60] or None
                    if self.report.name:
                        return

    def parameters(self) -> None:
        """The parameters as far as they are plain numbers; None when one is worked out."""
        report, found = self.report, []
        if isinstance(self.strategy, ast.FunctionDef):
            args = [arg.arg for arg in (*self.strategy.args.posonlyargs, *self.strategy.args.args)]
            pairs = list(zip(args[len(args) - len(self.strategy.args.defaults):], self.strategy.args.defaults))
            pairs += [(arg.arg, value) for arg, value in zip(self.strategy.args.kwonlyargs, self.strategy.args.kw_defaults) if value is not None]
        elif self.strategy is not None and report.form == "class":
            pairs = [(target.id, node.value) for node in self.strategy.body if isinstance(node, ast.Assign) for target in node.targets
                     if isinstance(target, ast.Name) and isinstance(node.value, ast.Call) and self._is_param(node.value)]
        else:
            return
        for key, value in pairs:
            param = self._param(value)
            if param is None:
                return
            found.append(param.describe(key))
        report.params = found

    def _is_param(self, node: ast.Call) -> bool:
        return self.written.get((_dotted(node.func) or "").split(".")[-1]) in ("Param", "参数")

    def _param(self, node: ast.AST) -> Optional[Param]:
        try:
            if isinstance(node, ast.Call) and self._is_param(node):
                return Param(*[ast.literal_eval(item) for item in node.args], **{item.arg: ast.literal_eval(item.value) for item in node.keywords})
            return Param(ast.literal_eval(node))
        except authoring.StrategyError as error:
            self.note(node, error.problem["message"], error.problem["hint"], kind="load")
        except (ValueError, TypeError, SyntaxError, MemoryError):
            pass
        return None


def _args(node: Any) -> List[ast.arg]:
    args = node.args
    return [*args.posonlyargs, *args.args, *args.kwonlyargs, *([args.vararg] if args.vararg else []), *([args.kwarg] if args.kwarg else [])]


def _takes(node: ast.FunctionDef, count: int) -> bool:
    """Whether a function can be called with ``count`` values in a row."""
    args = node.args
    most, least = len(args.posonlyargs) + len(args.args), len(args.posonlyargs) + len(args.args) - len(args.defaults)
    return least <= count and (count <= most or args.vararg is not None) and all(value is not None for value in args.kw_defaults)


def _bound(node: ast.AST) -> Set[str]:
    """Names given a value directly in a module, class or function."""
    names: Set[str] = set()
    for item in _inside(node):
        if isinstance(item, ast.Name) and isinstance(item.ctx, (ast.Store, ast.Del)):
            names.add(item.id)
        elif isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(item.name)
        elif isinstance(item, (ast.Import, ast.ImportFrom)):
            names |= {(alias.asname or alias.name).split(".")[0] for alias in item.names if alias.name != "*"}
        elif isinstance(item, ast.ExceptHandler) and item.name:
            names.add(item.name)
        elif isinstance(item, (ast.Global, ast.Nonlocal)):
            names |= set(item.names)
        elif isinstance(item, (ast.MatchAs, ast.MatchStar)) and item.name:
            names.add(item.name)
    return names


# ------------------------------------------------------------------ #
#  position(bars)
# ------------------------------------------------------------------ #

class _Position:
    """The function form: names of bars, whole-column statistics, fixed prices."""

    def __init__(self, reader: _Reader, node: ast.FunctionDef):
        self.reader, self.node = reader, node
        args = [arg.arg for arg in (*node.args.posonlyargs, *node.args.args)]
        self.bars = args[0] if args else None
        self.column_names = {self.bars} if self.bars else set()          # names that hold columns made of bars
        self.window_names: Set[str] = set()

    def read(self) -> None:
        note, node = self.reader.note, self.node
        if self.bars is None:
            note(node, msg("position 的括号里要先写 bars"), "def position(bars):", kind="load")
            return
        for arg, value in zip([arg.arg for arg in node.args.args][1:len(node.args.args) - len(node.args.defaults)], [None] * 99):
            place = next(item for item in node.args.args if item.arg == arg)
            note(place, msg("参数 {name} 没有默认值", name=arg), msg('写成 {name}=Param(20, 5, 120, "名字") 或 {name}=20。', name=arg), kind="load")
        returns = [item for item in _inside(node) if isinstance(item, ast.Return)]
        self.reader.report.answer_line = max((item.lineno for item in returns if item.value is not None), default=node.lineno)
        yields = any(isinstance(item, (ast.Yield, ast.YieldFrom)) for item in _inside(node))
        if not any(item.value is not None for item in returns) and not yields:
            note(node, msg("position 没有 return，不会返回任何东西"), msg("最后一行写 return 一列，例如 return sma(bars.close, 10) > sma(bars.close, 30)。"), kind="load")
        statements = sorted((item for item in ast.walk(node) if isinstance(item, (ast.Assign, ast.AugAssign, ast.AnnAssign))), key=lambda item: item.lineno)
        for item in statements * 2:                                      # twice: a name may be used above its line in a loop
            self._assigned(item)
        for item in ast.walk(node):
            self._bars_name(item)
            self._whole(item)
            self._last(item)
            self._fixed_price(item)
            if isinstance(item, ast.BoolOp) and any(isinstance(side, ast.Compare) and self._column(side) for side in item.values):
                word = "and" if isinstance(item.op, ast.And) else "or"
                note(item, msg("两列条件不能用 {word} 连接", word=word),
                     msg("写成 (条件一) {sign} (条件二)，每个条件加括号。", sign="&" if word == "and" else "|"), kind="runtime")
            elif isinstance(item, ast.UnaryOp) and isinstance(item.op, ast.Not) and isinstance(item.operand, ast.Compare) and self._column(item.operand):
                note(item, msg("一列条件不能用 not"), msg("写成 ~(条件)，条件加括号。"), kind="runtime")

    def _assigned(self, item: Any) -> None:
        value = item.value
        if value is None:
            return
        names = {target.id for part in (item.targets if isinstance(item, ast.Assign) else [item.target]) for target in _targets(part) if isinstance(target, ast.Name)}
        if self._window(value):
            self.window_names |= names
        elif self._column(value):
            self.column_names |= names

    def _window(self, node: ast.AST) -> bool:
        """rolling(20) and the like, or a name for one: a statistic on it looks at a window. np.sort(window) is one too."""
        while True:
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                if node.func.attr in _WINDOWS:
                    return True
                node = node.args[0] if node.args and _dotted(node.func.value) in {"np", "numpy", *self.reader.libraries} else node.func.value
            elif isinstance(node, ast.Subscript) and self._some_days(node):
                return True
            elif isinstance(node, (ast.Attribute, ast.Subscript)):
                node = node.value
            else:
                return isinstance(node, ast.Name) and node.id in self.window_names

    def _some_days(self, node: ast.AST) -> bool:
        """close[at - 19:at + 1]: the days up to one that a loop is at."""
        return isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Slice) and node.slice.upper is not None and (_number(node.slice.step) or 1) > 0 \
            and any(isinstance(item, ast.Name) and item.id not in self.column_names for item in ast.walk(node.slice.upper))

    def _column(self, node: ast.AST) -> bool:
        """Whether the expression is made of a column of bars, and is not one number: the mean of it, its length, its value on one day."""
        if isinstance(node, ast.Name):
            return node.id in self.column_names
        if isinstance(node, ast.Call):
            name = node.func.attr if isinstance(node.func, ast.Attribute) else node.func.id if isinstance(node.func, ast.Name) else ""
            if name in _ONE and (isinstance(node.func, ast.Name) or not self._window(node.func.value)) or \
                    name in _WHOLE and isinstance(node.func, ast.Attribute) and (not self._window(node.func.value) or self._some_days(node.func.value)):
                return False
        elif isinstance(node, ast.Subscript) and not isinstance(node.slice, (ast.Slice, ast.Tuple)) and not self._column(node.slice) \
                and not (isinstance(node.slice, ast.Constant) and isinstance(node.slice.value, str)):
            return False
        return any(self._column(item) for item in ast.iter_child_nodes(node))

    def _bars_name(self, item: ast.AST) -> None:
        if isinstance(item, ast.Attribute) and isinstance(item.value, ast.Name) and item.value.id == self.bars:
            name = item.attr.replace("raw_", "real_", 1) if item.attr.startswith("raw_") else item.attr
            if name not in (*columns.BAR_NAMES, "index") and not item.attr.startswith("_"):
                self.reader.note(self.reader.name_only(item), msg("bars 里没有 {name}", name=item.attr),
                                 lambda: did_you_mean(item.attr, columns.BAR_NAMES, lambda found: f"bars.{found}"))

    def _whole(self, item: ast.AST) -> None:
        """mean(), max() ... of a whole column, and np.mean(column): they contain the days to come."""
        if not isinstance(item, ast.Call):
            return
        name = item.func.attr if isinstance(item.func, ast.Attribute) else item.func.id if isinstance(item.func, ast.Name) else None
        if name not in _WHOLE:
            return
        owner = item.func.value if isinstance(item.func, ast.Attribute) else None
        axis = next((word.value for word in item.keywords if word.arg == "axis"), item.args[0] if len(item.args) == 1 and name not in ("quantile", "nlargest", "nsmallest") else None)
        if _number(axis) in (1, -1) or isinstance(axis, ast.Constant) and axis.value == "columns":
            return                                                       # across the columns of a table, day by day
        if owner is not None and self._column(owner) and not self._window(owner) or \
                (owner is None or _dotted(owner) in ("np", "numpy")) and len(item.args) == 1 and self._column(item.args[0]) and not self._window(item.args[0]):
            self.reader.note(item, msg("{call} 把整段行情都算进去了，可能用到未来数据", call=f"{name}()"),
                             msg("只看以前的天数：sma(x, 20)、x.rolling(20).{name}() 或 x.expanding().{name}()。", name=name), kind="future", level="warning")

    def _last(self, item: ast.AST) -> None:
        """x.iloc[-1] is the last day of the whole period; iloc[i + 1] the next one; [::-1] turns time around."""
        if not isinstance(item, ast.Subscript) or not self._column(item.value) or self._window(item.value):
            return
        index, by_place = item.slice, isinstance(item.value, ast.Attribute) and item.value.attr in ("iloc", "values", "iat")
        if isinstance(index, ast.Slice):
            if index.step is not None and (_number(index.step) or 0) < 0:
                self.reader.note(item, msg("把时间倒过来以后，前面的天就用到了未来数据"), msg("保持从早到晚的顺序。"), kind="future", level="warning")
        elif by_place and (_number(index) or 0) < 0:
            self.reader.note(item, msg("{call} 是整段行情最后一天的值，可能用到未来数据", call=f"[{_number(index):g}]"),
                             msg("position 一次算出每一天，整列一起比较，不用取某一天。"), kind="future", level="warning")
        elif by_place and isinstance(index, ast.BinOp) and isinstance(index.op, ast.Add):
            self.reader.note(item, msg("往后取一天，可能用到未来数据"), msg("前一天写 .shift(1)。"), kind="future", level="warning")

    def _fixed_price(self, item: ast.AST) -> None:
        """bars.close > 100: the column is on a scale of its own, 100 is a price someone paid."""
        if not isinstance(item, ast.Compare) or len(item.ops) != 1:
            return
        for side, other in ((item.left, item.comparators[0]), (item.comparators[0], item.left)):
            number = _number(other)
            if number and abs(number) < 1e300 and isinstance(side, ast.Attribute) and isinstance(side.value, ast.Name) and side.value.id == self.bars \
                    and side.attr in ("close", "open", "high", "low"):
                self.reader.note(item, msg("bars.{name} 是复权后的价格，除权以后不能和固定的价格 {number} 比", name=side.attr, number=f"{number:g}"),
                                 msg("真实成交价写 bars.real_{name}。", name=side.attr), kind="future", level="warning")


# ------------------------------------------------------------------ #
#  Classes
# ------------------------------------------------------------------ #

_KNOWN_METHODS = ("init", "next", "on_trade", "on_order", "on_corporate_action", "on_start", "on_stop", "on_bar", "on_init")


class _Class:
    """The class form and the older on_bar strategies: names behind self., keywords of orders, remembered prices."""

    def __init__(self, reader: _Reader, node: ast.ClassDef):
        self.reader, self.node = reader, node
        bases = {item.name: item for item in reader.tree.body if isinstance(item, ast.ClassDef)}
        self.family, pending, self.foreign = [node], [node], False
        while pending:
            for base in pending.pop().bases:
                name = (_dotted(base) or "").split(".")[-1]
                if name in bases and bases[name] not in self.family:
                    self.family.append(bases[name])
                    pending.append(bases[name])
                elif name != "Strategy":
                    self.foreign = True                                  # names could come from a class this cannot see
        self.methods = {item.name: item for owner in reversed(self.family) for item in owner.body if isinstance(item, ast.FunctionDef)}
        self.old = reader.report.form == "legacy" and "next" not in self.methods

    def read(self) -> None:
        note, methods = self.reader.note, self.methods
        if "position" in methods and "next" not in methods and not self.old:
            note(methods["position"], msg("position 写在了 class 里面"), msg("把 def position(bars): 写到最外面，不缩进，去掉 class 那一行。"), kind="load")
            self.foreign = True
            return
        needed = "on_bar" if self.old else "next"
        if "on_bar" not in methods and "next" not in methods and not self.foreign:
            near = meant("next", methods) or meant("on_bar", methods) or next((name for name in methods if name.lower() in ("onbar", "on_bars", "bar", "handle_bar",
                                                                                                                            "handle_data", "run", "main")), None)
            note(methods[near] if near else self.node, msg("class {name} 没有写 {needed}(self)", name=self.node.name, needed=needed),
                 msg("把 {near} 改名为 {needed}。", near=near, needed=needed) if near else msg("每天收盘后要做的判断写在 def {needed}(self): 里。", needed=needed), kind="load")
        if not self.old:
            for name, item in [*methods.items(), *[(target.id, node) for owner in self.family for node in owner.body if isinstance(node, ast.Assign)
                                                   for target in node.targets if isinstance(target, ast.Name)]]:
                if name in authoring.TAKEN:
                    note(item, msg("{name} 是系统的名字，不能定义成别的", name=name), msg("换个名字，例如 my_{name}。", name=name))
        if "__init__" in methods and not self.old:
            note(methods["__init__"], msg("不要写 __init__"), msg("把里面的内容写到 def init(self): 里。"), kind="load")
        for name, item in methods.items():
            static = any(_dotted(part) in ("staticmethod", "classmethod") for part in item.decorator_list)
            first = next((arg.arg for arg in (*item.args.posonlyargs, *item.args.args)), None)
            if not static and first != "self" and (first is None or name in _KNOWN_METHODS):
                note(item, msg("def {name}() 的括号里少了 self", name=name), msg("写成 def {name}(self):", name=name), kind="load")
            elif not static and name in CALLED and not self.foreign and not _takes(item, CALLED[name].count(",") + 1):
                note(item, msg("def {name} 的括号里写得不对", name=name),
                     msg("写成 {usage} 当天的行情是 self.data。", usage=CALLED[name]) if name in ("next", "on_bar") else msg("写成 {usage}", usage=CALLED[name]), kind="load")
        if any(isinstance(item, ast.Call) and _dotted(item.func) in ("setattr", "vars") for owner in self.family for item in ast.walk(owner)) or \
                "__getattr__" in methods:
            self.foreign = True
        self.attributes()
        if self.node is self.reader.strategy:
            self.reader.report.defines_on_corporate_action = "on_corporate_action" in methods
            self.reader.report.remembers_prices = self.remembers()
            if self.reader.report.price_mode == "qfq":
                self.fixed_price()

    def fixed_price(self) -> None:
        """self.data.close < 16 in a strategy that runs with prices adjusted to today: the 16 may exist only because of a split that came later."""
        for item in (item for method in self.methods.values() for item in ast.walk(method) if isinstance(item, ast.Compare)):
            sides = (item.left, *item.comparators)
            price = next((side for side in sides if (_dotted(side.func if isinstance(side, ast.Call) else side) or "") in _DAILY_PRICES), None)
            number = next((value for value in map(_number, sides) if value and abs(value) < 1e300), None)
            if price is not None and number is not None:
                self.reader.note(item, msg("把价格和固定的数 {number} 比：这个策略默认用前复权价格，以前的价位会随后来的拆股和分红变", number=f"{number:g}"),
                                 msg("要和真实的价位比，请把价格改成“真实价格”；或者只比较涨跌幅、均线。"), kind="future", level="warning")

    # -- names -------------------------------------------------------------- #

    def attributes(self) -> None:
        own = {name for owner in self.family for name in _bound(owner)}
        for owner in self.family:
            for item in ast.walk(owner):
                if isinstance(item, ast.Attribute) and isinstance(item.ctx, (ast.Store, ast.Del)) and _dotted(item.value) == "self":
                    own.add(item.attr)
        self.own = own
        params = {name for name, value in self._class_values() if isinstance(value, ast.Call) and self.reader._is_param(value)}
        params |= {key.value for name, value in self._class_values() if name == "parameters" and isinstance(value, ast.Dict)
                   for key in value.keys if isinstance(key, ast.Constant)}
        for item in ast.walk(self.node):
            if isinstance(item, ast.Attribute) and isinstance(item.ctx, ast.Load):
                self._attribute(item, params)
            elif isinstance(item, ast.Subscript) and _dotted(item.value) in ("self.parameters", "self.p") and isinstance(item.slice, ast.Constant) \
                    and params and item.slice.value not in params:
                self.reader.note(item, msg("没有参数 {name}", name=repr(item.slice.value)[:80]), lambda: did_you_mean(str(item.slice.value), params))        # noqa: B023
            elif isinstance(item, ast.Call) and not self.old:
                self._order(item)
            elif isinstance(item, ast.Compare) and not self.old:
                self._price_word(item)

    def _class_values(self) -> List[Tuple[str, ast.AST]]:
        return [(target.id, item.value) for owner in self.family for item in owner.body if isinstance(item, ast.Assign) for target in item.targets
                if isinstance(target, ast.Name)]

    def _attribute(self, item: ast.Attribute, params: Set[str]) -> None:
        owner, name, note = _dotted(item.value), item.attr, self.reader.note
        if name.startswith("_") or owner is None or not owner.startswith("self"):
            return
        place = self.reader.name_only(item)
        if owner == "self" and not self.foreign:
            if name not in self.own and name not in (_BASE_NAMES if self.old else _OLD_BASE) and (self.old or name not in authoring.TAKEN):
                if name in ("bars", "df", "kline", "ohlcv") and not self.old:              # the word a function has for them
                    note(place, msg("self 里没有 {name}", name=name), msg("行情写成 self.data.{name}。", name="close"))
                    return
                note(place, msg("self 里没有 {name}", name=name), lambda: authoring.unknown_name(name, self.own).problem["hint"] if not self.old else
                     did_you_mean(name, {*self.own, *_BASE_NAMES}, lambda found: f"self.{found}", usual=("data", "buy", "close_position", "sma", "log")))
        elif owner == "self.I" and not self.old and name not in (*INDICATOR_NAMES, *DATA_COLUMNS):
            note(place, msg("没有 {name} 这个指标", name=name), lambda: did_you_mean(name, INDICATOR_NAMES, lambda found: f"self.I.{found}"))
        elif owner == "self.data" and name not in _DATA_NAMES:
            found = name if name in INDICATOR_NAMES else None
            note(place, msg("self.data 里没有 {name}", name=name), msg("指标写成 self.I.{name}(…)。", name=found) if found and not self.old else
                 lambda: did_you_mean(name, _DATA_NAMES, lambda found: f"self.data.{found}", [*DATA_COLUMNS, "history"]))
        elif owner == "self.p" and not self.old and name not in params:
            note(place, msg("没有参数 {name}", name=name), (lambda: did_you_mean(name, params, lambda found: f"self.p.{found}")) if params else
                 msg('在类里加一行 {name} = Param(20, 5, 120, "名字")。', name=name))
        elif owner == "self.position" and not self.old and name not in (*authoring.HOLDING_NAMES, "size"):
            note(place, msg("self.position 里没有 {name}", name=name),
                 lambda: did_you_mean(name, authoring.HOLDING_NAMES, lambda found: f"self.position.{found}"))

    def _order(self, item: ast.Call) -> None:
        """Keywords of self.buy and self.sell, and a percentage written as a share (stop_pct=0.08)."""
        name = _dotted(item.func)
        if name not in ("self.buy", "self.sell"):
            return
        known = authoring._BUY_KEYS if name == "self.buy" else authoring._SELL_KEYS
        for keyword in item.keywords:
            if keyword.arg is not None and keyword.arg not in (*known, *authoring._OLD_KEYS):
                self.reader.note(keyword, msg("{what} 没有 {key} 这一项", what=name, key=keyword.arg),
                                 lambda: did_you_mean(keyword.arg, known, lambda found: f"{found}=…"), kind="order")                         # noqa: B023
            elif keyword.arg in ("stop_pct", "target_pct", "trailing_pct") and isinstance(keyword.value, ast.Constant) \
                    and isinstance(keyword.value.value, float) and 0 < keyword.value.value < 0.5:
                value = keyword.value.value
                self.reader.note(keyword, msg("{key}={value} 是 {value}%，不是 {percent}%。要 {percent}% 请写 {percent}。", key=keyword.arg,
                                              value=f"{value:g}", percent=f"{value * 100:g}"), kind="order", level="warning")

    def _price_word(self, item: ast.Compare) -> None:
        """self.close > x: the sale, not the close."""
        for side in (item.left, *item.comparators):
            if _dotted(side) == "self.close" and "close" not in self.own:
                self.reader.note(side, msg("self.close 是卖出，不是收盘价"), msg("收盘价写 self.data.close。"))

    # -- remembered prices ---------------------------------------------------- #

    def remembers(self) -> bool:
        """Whether a price is kept from one day to the next (DECISIONS 7): an attribute of self, a list in one, or a global, given a value made of a
        price in a method that runs day by day. Not sure means yes."""
        if self.foreign:
            return True
        lines = self._indicator_lines()
        for name, method in self.methods.items():
            if name in ("init", "on_init", "__init__", "on_corporate_action", "on_stop"):
                continue
            prices = self._price_names(method, lines)
            shared = {word for item in ast.walk(method) if isinstance(item, (ast.Global, ast.Nonlocal)) for word in item.names}
            for item in ast.walk(method):
                if isinstance(item, (ast.Assign, ast.AugAssign, ast.AnnAssign)) and item.value is not None and self._priced(item.value, prices, lines):
                    parts = item.targets if isinstance(item, ast.Assign) else [item.target]
                    for target in (found for part in parts for found in _targets(part)):
                        root = target
                        while isinstance(root, ast.Subscript):
                            root = root.value
                        if isinstance(root, ast.Attribute) and (_dotted(root) or "").startswith("self.") or isinstance(root, ast.Name) and (
                                root.id in shared or root is not target and root.id not in _bound(method)):
                            return True
                elif isinstance(item, ast.Call) and isinstance(item.func, ast.Attribute) and item.func.attr in _KEEPS:
                    kept = _dotted(item.func.value) or ""
                    if (kept.startswith("self.") or kept and kept not in _bound(method)) and any(self._priced(arg, prices, lines) for arg in item.args):
                        return True
                elif isinstance(item, ast.Call) and _dotted(item.func) == "setattr":
                    return True
        return False

    def _indicator_lines(self) -> Set[str]:
        """Attributes that init gives a line in prices: self.ma = self.I.sma(20)."""
        out: Set[str] = set()
        for name in ("init", "on_init"):
            method = self.methods.get(name)
            for item in ast.walk(method) if method is not None else ():
                if isinstance(item, ast.Assign) and self._priced(item.value, set(), out):
                    out |= {target.attr for part in item.targets for target in _targets(part) if isinstance(target, ast.Attribute)}
        return out

    def _price_names(self, method: ast.FunctionDef, lines: Set[str]) -> Set[str]:
        names: Set[str] = set()
        for _ in range(3):                       # a = close; b = a; c = b
            for item in ast.walk(method):
                if isinstance(item, (ast.Assign, ast.AugAssign, ast.AnnAssign, ast.NamedExpr)) and item.value is not None and self._priced(item.value, names, lines):
                    parts = item.targets if isinstance(item, ast.Assign) else [item.target]
                    names |= {target.id for part in parts for target in _targets(part) if isinstance(target, ast.Name)}
                elif isinstance(item, (ast.For, ast.comprehension)) and self._priced(item.iter, names, lines):
                    names |= {target.id for target in _targets(item.target) if isinstance(target, ast.Name)}
        return names

    def _priced(self, node: ast.AST, names: Set[str], lines: Set[str]) -> bool:
        """Whether a value contains a price. A comparison, a ratio of two prices and a count do not."""
        if isinstance(node, (ast.Compare, ast.BoolOp)) or isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            return False
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mult) and any(
                (_dotted(side) or "").split(".")[-1] in ("quantity", "size", "shares", "qty") for side in (node.left, node.right)):
            return False                                                 # shares times a price is money
        if isinstance(node, ast.BinOp):                                  # each side is asked once: a long row of / must not double the work each time
            left, right = self._priced(node.left, names, lines), self._priced(node.right, names, lines)
            return left != right if isinstance(node.op, (ast.Div, ast.FloorDiv)) else left or right
        if isinstance(node, ast.Name):
            return node.id in names
        if isinstance(node, ast.IfExp):
            return self._priced(node.body, names, lines) or self._priced(node.orelse, names, lines)
        if isinstance(node, ast.Attribute):
            path = _dotted(node)
            if path is not None and path.startswith("self.") and path.count(".") == 1:
                return node.attr in lines or node.attr in _PRICE_WORDS and node.attr not in ("close",) and node.attr not in self._numbers()
            return node.attr in _PRICE_WORDS or path is None and self._priced(node.value, names, lines)
        if isinstance(node, ast.Call):
            called = node.func.attr if isinstance(node.func, ast.Attribute) else node.func.id if isinstance(node.func, ast.Name) else ""
            if called in _NOT_PRICES or called in ("len", "bool", "str", "log", "buy", "sell", "close_position") or _dotted(node.func) == "self.close":
                return False
            if called in _PRICE_WORDS and called not in ("open",) or called == "open" and isinstance(node.func, ast.Attribute):
                return True
            if called in ("history", "get_window", "get_series"):
                return not any(isinstance(arg, ast.Constant) and arg.value in _NOT_PRICES for arg in node.args)
            if isinstance(node.func, ast.Attribute) and self._priced(node.func.value, names, lines):
                return True
            return any(self._priced(arg, names, lines) for arg in (*node.args, *(item.value for item in node.keywords)))
        if isinstance(node, ast.Subscript):
            if isinstance(node.slice, ast.Constant) and isinstance(node.slice.value, str):
                return node.slice.value in _PRICE_WORDS
            return self._priced(node.value, names, lines)
        return any(self._priced(item, names, lines) for item in ast.iter_child_nodes(node) if isinstance(item, ast.expr))

    def _numbers(self) -> Set[str]:
        """Class attributes that are parameters or plain numbers: self.atr = 14 is no price."""
        return {name for name, value in self._class_values()}


_DAILY_PRICES = {f"self.data.{name}" for name in ("open", "high", "low", "close")}
_BASE_NAMES = {name for name in dir(authoring._Base) if not name.startswith("_")} | {"parameters", "log_rows", "logs_dropped", "plot"}
_DATA_NAMES = (*DATA_COLUMNS, *authoring._MORE_COLUMNS, *authoring.CALENDAR_COLUMNS, "history", "date", "today", "symbol", "current_bar", "current_index", "get_window", "get_series", "get_factor",
               "add_factor", "indicator", "add_indicator", "warmup", "is_warmup")


def problems_of(source: str) -> List[Dict[str, Any]]:
    return check(source).problems


def errors(problems: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [problem for problem in problems if problem["level"] == "error"]
