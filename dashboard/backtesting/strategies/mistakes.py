"""A mistake in an own strategy, in words its author can act on: what is wrong, on which line, on which day, what to write instead.

``syntax_problem`` for text Python cannot read, ``error_problem`` for an exception while the strategy ran. Both give the problem record of
contracts.py; frames, line and column speak of the author's own file only. The sentences do not assume that the reader knows Python's
own error messages; one that is not known here is shown as Python said it, behind a plain sentence."""
from __future__ import annotations

import builtins
import re
import sys
import traceback
from types import FrameType, TracebackType
from typing import Any, Dict, Iterable, List, Optional, Tuple

from backtesting.contracts import StrategyError, problem_record
from backtesting.strategies.authoring import BRACKETS, STRATEGY_FILE, did_you_mean, meant
from core.texts import msg

#: Punctuation of a Chinese keyboard and what the code needs.
PUNCTUATION = {"，": ",", "。": ".", "：": ":", "；": ";", "（": "(", "）": ")", "【": "[", "】": "]", "｛": "{", "｝": "}", "“": '"', "”": '"',
               "‘": "'", "’": "'", "＝": "=", "＞": ">", "＜": "<", "！": "!", "＋": "+", "－": "-", "—": "-", "–": "-", "×": "*", "÷": "/",
               "％": "%", "≥": ">=", "≤": "<=", "≠": "!=", "、": ",", "\u3000": " ", "\u00a0": " ", "＊": "*", "／": "/", "＿": "_", "￥": "",
               "《": "<", "》": ">", "～": "~", "｜": "|", "＆": "&"}


#: Letters of a line that are looked at for signs of a mistake: some of the patterns take the square of that.
LONGEST_LINE = 1000
#: Letters of a text out of the strategy, an error of its own for example, that are shown; and of a whole sentence with such texts in it.
LONGEST_TEXT, LONGEST_SENTENCE = 300, 1000


def cut_text(text: str, most: int = LONGEST_TEXT) -> str:
    """The text as far as anybody reads it. What somebody writes into an error can be as large as his data, and every look at the run repeats it."""
    return text if len(text) <= most else str(text)[:most] + "…"


def _cut(problem: Dict[str, Any]) -> Dict[str, Any]:
    """The problem with no sentence longer than a sentence, whoever wrote it."""
    for key in ("message", "hint"):
        if problem.get(key):
            problem[key] = cut_text(problem[key], LONGEST_SENTENCE)
    return problem


# ------------------------------------------------------------------ #
#  Text Python cannot read
# ------------------------------------------------------------------ #

def syntax_problem(error: SyntaxError, source: str) -> Dict[str, Any]:
    """The problem record of a SyntaxError (IndentationError and TabError too) or of the ValueError about zero bytes."""
    if not isinstance(error, SyntaxError):
        return problem_record(msg("文件里有读不出来的字符"), kind="syntax", hint=msg("把这段代码重新粘贴成纯文字。"))
    line, text = error.lineno or None, ""
    lines = source.splitlines()
    if line and line <= len(lines):
        text = lines[line - 1][:LONGEST_LINE]
    message, hint, moved = _syntax_words(error, text, lines)
    column = error.offset if error.offset and error.offset > 0 else None
    end = error.end_offset if getattr(error, "end_lineno", None) == line and error.end_offset and column and error.end_offset > column else None
    if moved is not None:
        line, column, end = moved
    if column and end is None:
        end = column + 1
    return problem_record(message, kind="syntax", hint=hint, line=line, column=column, end_column=end)


def _syntax_words(error: SyntaxError, text: str, lines: List[str]) -> Tuple[str, Optional[str], Optional[Tuple[int, int, int]]]:
    """(message, hint, a better place than Python's or None)."""
    said, bare = str(error.msg or ""), text.strip()
    code = _without_strings(text)

    if bare.startswith((">>>", "...")):
        return msg("这一行开头有 {sign}", sign=bare[:3]), msg("那是命令行的提示符，不是代码：每一行都去掉它。"), None
    found = re.search(r"invalid (?:non-printable )?character (?:'(.)' )?\(?U\+([0-9A-Fa-f]{4,6})", said)
    if found:
        sign = chr(int(found[2], 16))
        if sign in PUNCTUATION:
            wanted = PUNCTUATION[sign]
            if sign in "\u3000\u00a0":
                return msg("这一行有一个不是英文的空格"), msg("删掉它，用英文输入法重新打空格。"), None
            return msg("这一行有中文符号 {sign}", sign=sign), msg("换成英文的 {wanted}", wanted=wanted), None
        return msg("这一行有 Python 不认识的字符 {sign}", sign=sign if sign.isprintable() else f"U+{found[2].upper()}"), \
            msg("删掉它，或者用英文输入法重新输入。"), None
    if isinstance(error, TabError):
        return msg("这一行的缩进混用了 Tab 和空格"), msg("整个文件都用 4 个空格缩进。"), None
    found = re.match(r"expected an indented block(?: after (.*) on line (\d+))?", said)
    if found:
        after = msg("第 {line} 行的冒号后面，下一行要往右缩进 4 个空格", line=found[2]) if found[2] else msg("冒号后面的下一行要往右缩进 4 个空格")
        return after, msg("还没想好写什么，就先写 pass。"), None
    if said.startswith("unexpected indent"):
        return msg("这一行缩进多了"), msg("和上一行对齐；只有冒号后面的下一行才往右缩进。"), None
    if said.startswith("unindent does not match"):
        return msg("这一行的缩进和上面哪一层都对不上"), msg("每一层是 4 个空格，和同一层的上一行对齐。"), None

    chinese = next((sign for sign in code if sign in "“”‘’"), None)
    if chinese:
        at = text.index(chinese) + 1
        return msg("这一行的引号是中文的 {sign}", sign=chinese), msg("换成英文的 {wanted}", wanted=PUNCTUATION[chinese]), (error.lineno, at, at + 1)
    if said.startswith("unterminated triple-quoted"):
        return msg("三个引号开始的文字没有结束"), msg("在文字最后再写三个引号。"), None
    if said.startswith(("unterminated string", "unterminated f-string", "EOL while scanning")):
        return msg("这一行的文字少了一个引号"), msg("文字两边要各有一个同样的引号，例如 \"快线\"。"), None

    found = re.search(r"(\d+(?:\.\d+)?)\s*%\s*(?=[),:]|$)", code)
    if found and said.startswith("invalid syntax"):
        at = text.index(found[0]) + 1
        return msg("代码里不能写 {number}%", number=found[1]), msg("止损写 stop_pct={number}，就是 {number}%；仓位和倍数写成小数。", number=found[1]), \
            (error.lineno, at, at + len(found[0].rstrip()))
    if re.match(r"else\s+if\b", bare):
        at = text.index("else") + 1
        return msg("Python 里没有 else if"), msg("写成 elif。"), (error.lineno, at, at + len(re.match(r"else\s+if", bare)[0]))
    for sign, message, hint in (("&&", msg("Python 里没有 &&"), msg("并且写 and。")), ("||", msg("Python 里没有 ||"), msg("或者写 or。")),
                                ("++", msg("Python 里没有 ++"), msg("加 1 写成 x += 1。")), ("--", msg("Python 里没有 --"), msg("减 1 写成 x -= 1。"))):
        if sign in code and said.startswith(("invalid syntax", "expected")):
            at = text.index(sign) + 1
            return message, hint, (error.lineno, at, at + 2)
    if re.search(r"(^|[^=!<>])!(?!=)", code) and said.startswith("invalid syntax"):
        return msg("Python 里没有 !"), msg("不是写 not，不等于写 !=。"), None
    found = re.search(r"=>|=<", code)
    if found and said.startswith("invalid syntax"):
        return msg("比较符号写反了：{sign}", sign=found[0]), msg("写成 {wanted}。", wanted=found[0][::-1]), \
            (error.lineno, text.index(found[0]) + 1, text.index(found[0]) + 3)

    if "Maybe you meant '=='" in said or 'perhaps you meant "=="' in said or "Maybe you meant '==' or ':='" in said:
        if re.match(r"(if|elif|while|return|assert)\b", bare):
            return msg("判断相等要写两个等号 =="), msg("一个 = 是把右边存到左边。"), None
        return msg("等号左边要是一个名字，不能是算式"), msg("存一个数写 x = …；判断相等写 ==。"), None
    if said.startswith("expected ':'") or _lacks_colon(code, said):
        at = len(text.split("#")[0].rstrip()) + 1 if _lacks_colon(code, said) or error.offset is None else error.offset
        return msg("这一行少了冒号"), msg("if、elif、else、for、while、def、class 这样的行要以英文冒号 : 结尾。"), (error.lineno, at, at + 1)
    found = re.match(r"'(.)' was never closed", said)
    if found:
        pair = {"(": ")", "[": "]", "{": "}"}[found[1]]
        return msg("这一行的 {sign} 没有对应的 {pair}", sign=found[1], pair=pair), msg("数一数括号，少一个 {pair}。", pair=pair), None
    found = re.match(r"unmatched '(.)'|closing parenthesis '(.)' does not match", said)
    if found:
        return msg("这一行的 {sign} 前面没有对应的左括号", sign=found[1] or found[2]), msg("数一数括号，左右要一样多。"), None
    if said.startswith("Missing parentheses in call to 'print'"):
        return msg("print 要加括号"), msg("写成 print(…)；写进日志用 self.log(…)。"), None
    if "Perhaps you forgot a comma" in said:
        return msg("这里可能少了一个逗号"), msg("括号里的几项之间用英文逗号隔开。"), None
    if said.startswith("positional argument follows keyword argument"):
        return msg("没有名字的一项要写在前面"), msg("例如 self.buy(0.5, stop_pct=8)，不是 self.buy(stop_pct=8, 0.5)。"), None
    if said.startswith("keyword argument repeated"):
        return msg("括号里同一项写了两次"), msg("删掉其中一个。"), None
    if said.startswith("invalid syntax") and re.search(r"\d[\u4e00-\u9fff]", code) or said.startswith(("invalid decimal literal", "invalid imaginary", "invalid octal", "invalid hexadecimal", "leading zeros")):
        return msg("这一行有一个数字写得不对"), msg("数字和后面的字要分开；百分之八写 0.08 或 8，名字不能用数字开头。"), None
    if "outside function" in said or "outside loop" in said or "not properly in loop" in said:
        word = re.match(r"'(\w+)'", said)
        return msg("{word} 写在了不该写的地方", word=word[1] if word else bare.split()[0] if bare else ""), \
            msg("return 要在 def 里面，break 和 continue 要在循环里面；检查这一行的缩进。"), None
    if said.startswith("cannot assign to") or said.startswith("cannot delete"):
        return msg("等号左边要是一个名字，不能是算式"), msg("存一个数写 x = …；判断相等写 ==。"), None
    if said.startswith(("f-string", "expecting '}'")):
        return msg("f\"…\" 里的大括号写得不对"), msg("每个 { 都要有 }，里面写一个名字，例如 f\"收盘 {x:.2f}\"。"), None
    if said.startswith(("expected 'except'", "expected 'finally'")):
        return msg("try 后面少了 except"), None, None
    if "duplicate argument" in said:
        return msg("括号里有两个参数同名"), None, None
    word = re.match(r"(\w+)\s+(\w+)", bare)
    if word and word[1] in ("class", "def", "for") and said.startswith("invalid syntax"):
        return msg("这一行的写法不对"), {"class": msg("写成 class 名字(Strategy):"), "def": msg("写成 def next(self):"),
                                        "for": msg("写成 for i in range(5):")}[word[1]], None
    if said.startswith("invalid syntax"):
        return msg("这一行看不懂"), msg("看看标出来的地方前后有没有少逗号、括号、引号或者运算符。"), None
    return msg("这一行写得不对：{text}", text=said), None, None


def _without_strings(text: str) -> str:
    """The line without what stands in English quotes and comments."""
    return re.sub(r"\"[^\"]*\"|'[^']*'|#.*", "", text)


def _lacks_colon(code: str, said: str) -> bool:
    return said.startswith("invalid syntax") and bool(re.match(r"\s*(if|elif|else|for|while|def|class|try|with)\b", code)) \
        and not code.rstrip().endswith((":", ",", "(", "\\")) and code.count("(") == code.count(")")


# ------------------------------------------------------------------ #
#  Errors while it runs
# ------------------------------------------------------------------ #

def own_frames(tb: Optional[TracebackType], source: str) -> List[Dict[str, Any]]:
    """The author's own lines on the way to the error, innermost last, with columns where Python knows them (3.11 and later)."""
    lines, out = source.splitlines(), []
    for frame, line in traceback.walk_tb(tb):
        if frame.f_code.co_filename == STRATEGY_FILE:
            out.append(_frame(frame.f_code.co_name, line, lines))
    if out and hasattr(traceback.FrameSummary, "colno") or sys.version_info >= (3, 11):
        found = [item for item in traceback.extract_tb(tb) if item.filename == STRATEGY_FILE]
        for row, item in zip(out, found):
            start, end = getattr(item, "colno", None), getattr(item, "end_colno", None)
            if start is not None and end is not None and getattr(item, "end_lineno", None) == item.lineno and item.lineno <= len(lines):
                raw = lines[item.lineno - 1].encode("utf-8")
                row["column"], row["end_column"] = len(raw[:start].decode("utf-8", "replace")) + 1, len(raw[:end].decode("utf-8", "replace")) + 1
    return out


def stack_frames(frame: Optional[FrameType], source: str) -> List[Dict[str, Any]]:
    """The same for a running frame: where a loop is that does not end."""
    lines, out = source.splitlines(), []
    while frame is not None:
        if frame.f_code.co_filename == STRATEGY_FILE:
            out.append(_frame(frame.f_code.co_name, frame.f_lineno, lines))
        frame = frame.f_back
    return out[::-1]


def _frame(name: str, line: int, lines: List[str]) -> Dict[str, Any]:
    return {"line": line, "name": name, "text": lines[line - 1].strip()[:200] if 0 < line <= len(lines) else "", "column": None, "end_column": None}


def place(frames: List[Dict[str, Any]]) -> Dict[str, Any]:
    """line, column, end_column and frames of a problem record."""
    last = frames[-1] if frames else {"line": None, "column": None, "end_column": None}
    return {"line": last["line"], "column": last["column"], "end_column": last["end_column"],
            "frames": [{key: row[key] for key in ("line", "name", "text")} for row in frames]}


#: The functions that the application calls, and how their first line looks.
CALLED = {"init": "def init(self):", "next": "def next(self):", "on_trade": "def on_trade(self, trade):", "on_order": "def on_order(self, order):",
          "on_corporate_action": "def on_corporate_action(self, event, price_factor):", "on_start": "def on_start(self):", "on_stop": "def on_stop(self):",
          "on_init": "def on_init(self):", "on_bar": "def on_bar(self):", "position": "def position(bars):"}


def wrong_brackets(error: BaseException) -> Optional[str]:
    """The function of CALLED that asks for something else than it is given: it never began, so no line of the strategy is on the way to the error."""
    found = re.match(r"(?:[\w<>]+\.)*(\w+)\(\) (?:takes|missing|got) ", str(error)) if isinstance(error, TypeError) else None
    return found[1] if found and found[1] in CALLED else None


def error_problem(error: BaseException, source: str, day: Optional[str] = None, names: Iterable[str] = ()) -> Dict[str, Any]:
    """The problem record of an exception a strategy ended with. ``day``: the day it was on. ``names``: what its file defines, for hints."""
    return _cut(_error_problem(error, source, day, names))


def _error_problem(error: BaseException, source: str, day: Optional[str], names: Iterable[str]) -> Dict[str, Any]:
    frames = own_frames(error.__traceback__, source)
    if isinstance(error, StrategyError):
        problem = dict(error.problem)
        if problem["line"] is None:
            problem.update(place(frames))
        problem["bar_date"] = problem["bar_date"] or day
        return problem
    if isinstance(error, SyntaxError) and error.filename == STRATEGY_FILE:
        return syntax_problem(error, source)
    name = wrong_brackets(error) if not frames else None
    if name:
        return problem_record(msg("def {name} 的括号里写得不对", name=name), kind="load", hint=msg("写成 {usage}", usage=CALLED[name]), bar_date=day)
    kind, message, hint = _words(error, frames, names)
    return problem_record(message, kind=kind, hint=hint, bar_date=day, **place(frames))


def _words(error: BaseException, frames: List[Dict[str, Any]], names: Iterable[str]) -> Tuple[str, str, Optional[str]]:
    said, line = cut_text(str(error)), frames[-1]["text"] if frames else ""
    if isinstance(error, SystemExit):
        return "refused", msg("策略里不能退出程序"), msg("去掉这一行；这一天不想做什么就写 return。")
    if frames and line.startswith("raise ") and not isinstance(error, (NameError, AttributeError)):
        return "runtime", msg("策略自己停下来了：{text}", text=said or type(error).__name__), None
    if isinstance(error, MemoryError):
        return "memory", msg("内存用完了"), msg("这一行要的数据太大；不要在 next 里越存越多，也不要生成很大的表。")
    if isinstance(error, RecursionError):
        return "runtime", msg("函数一直在调用它自己，停不下来"), msg("看看 {name} 里是不是又写了 {name}(…)。", name=frames[-1]["name"] if frames else "next")
    if isinstance(error, UnboundLocalError):
        name = _named(said)
        return "name", msg("{name} 还没有值就用了", name=name), msg("在用它之前先写 {name} = …；要记到第二天的数写成 self.{name}。", name=name)
    if isinstance(error, NameError):
        name = getattr(error, "name", None) or _named(said)
        return "name", msg("没有 {name} 这个名字", name=name), name_hint(name, names)
    if isinstance(error, AttributeError):
        return ("name", *_attribute(error, said, line))
    if isinstance(error, ImportError) and re.search(r"matplotlib|plotting", said):
        return "import", msg("策略里不能用 matplotlib 画图"), DRAWING
    if isinstance(error, ImportError) and re.search(r"[Oo]ptional dependency|\bpip\b|\bconda\b", said):
        return "import", msg("这一步要另外安装的工具 {name}，这里没有", name=_named(said.replace("`", "'").replace("Import ", ""))[:40]), \
            msg("要看一张表，直接写 self.log(表)；不用它就删掉这一行。")
    if isinstance(error, ImportError) and (found := re.match(r"cannot import name '(\w+)' from '([\w.]+)'", said)):
        return "import", msg("{where} 里没有 {name}", where=found[2], name=found[1]), msg("策略要用的都写在这一行：from backtesting.write import *")
    if isinstance(error, ImportError):
        return "import", msg("引用不到 {name}", name=getattr(error, "name", None) or said), \
            msg("策略要用的都写在这一行：from backtesting.write import *")
    if isinstance(error, ZeroDivisionError):
        return "runtime", msg("除数是 0"), msg("先判断：if x != 0: …")
    if isinstance(error, KeyError):
        key = error.args[0] if error.args else ""
        known = [*("open", "high", "low", "close", "volume", "amount"), *names]
        found = meant(str(key), known) if isinstance(key, str) else None
        return "runtime", msg("没有 {key} 这一项", key=cut_text(repr(key))), msg("是不是 {name}？", name=repr(found)) if found else \
            msg("看看方括号里的名字有没有写错。")
    if isinstance(error, IndexError):
        return "runtime", msg("要的那一个超出了范围"), msg("前几天还没有那么多数据：先判断 if len(x) > n，或者用 self.I 的指标，它会自己准备好以前的数据。")
    if isinstance(error, TypeError):
        return ("runtime", *_types(said, line))
    if isinstance(error, ValueError):
        return ("runtime", *_values(said))
    if isinstance(error, OverflowError):
        return "runtime", msg("数字太大，算不出来"), None
    if isinstance(error, (OSError, EOFError)):
        return "refused", msg("策略里不能读写文件"), msg("行情用 self.data 或 bars，要记的内容用 self.log(…)。")
    if isinstance(error, AssertionError):
        return "runtime", msg("assert 没有成立：{text}", text=said or line), None
    return "runtime", msg("运行出错：{kind}：{text}", kind=type(error).__name__, text=said), None


def _named(said: str) -> str:
    found = re.search(r"'([^']+)'", said)
    return found[1] if found else said


def name_hint(name: str, names: Iterable[str]) -> str:
    """What was meant by a name that does not exist: something of the file, of backtesting.write, or of the class."""
    from backtesting import write
    from backtesting.strategies.authoring import DATA_COLUMNS, STRATEGY_NAMES
    found = {"np": "import numpy as np", "pd": "import pandas as pd", "numpy": "import numpy as np", "pandas": "import pandas as pd",
             "math": "import math", "datetime": "import datetime"}.get(name)
    if found:
        return msg("在文件开头加一行：{line}", line=found)
    if name in write.__all__:
        return msg("在文件开头加一行：{line}", line=f"from backtesting.write import {name}")
    if name in ("true", "false", "null", "none", "TRUE", "FALSE", "NULL"):
        return msg("写成 {name}。", name={"true": "True", "false": "False"}.get(name.lower(), "None"))
    own = [item for item in names if not item.startswith("_")]
    found = meant(name, own)
    if found:
        return msg("是不是 {name}？", name=found)
    column = meant(name, DATA_COLUMNS)
    if column and (name in DATA_COLUMNS or not meant(name, write.__all__)):
        return msg("在 position 里写 bars.{name}，在类里写 self.data.{name}。", name=column)
    if name in STRATEGY_NAMES:
        return msg("在类里写 self.{name}。", name=name)
    found = meant(name, write.__all__) or meant(name, [item for item in dir(builtins) if not item.startswith("_") and item[0].islower()])
    if found:
        return msg("是不是 {name}？", name=found)
    return msg("先给它一个值再用：{name} = …；文字要加引号。", name=name)


#: What to do instead of drawing with a library.
DRAWING = msg("画线用 self.plot(\"名字\", x)，它会画在 K 线图下面。")
#: self.today and self.data.date are texts, and a text and a date do not go together.
A_DAY = msg("self.today 是文字，例如 \"2025-06-01\"。比较写 self.today >= \"2025-06-01\"；要月份写 int(self.today[5:7])；拿了几天写 self.position.days。")
#: What is asked of a date.
_OF_A_DATE = frozenset({"year", "month", "day", "weekday", "isoweekday", "dayofweek", "day_of_week", "dayofyear", "quarter", "week", "isocalendar", "strftime",
                        "is_month_end", "is_month_start", "date", "days", "toordinal", "timestamp"})


def _attribute(error: AttributeError, said: str, line: str = "") -> Tuple[str, Optional[str]]:
    name, thing = getattr(error, "name", None), getattr(error, "obj", None)
    found = re.match(r"'(\w+)' object has no attribute '(\w+)'", said)
    kind = found[1] if found else type(thing).__name__
    name = name or (found[2] if found else _named(said))
    if kind == "NoneType":
        return msg("这里是 None（没有值），没有 {name}", name=name), msg("先判断它有没有值：if x is not None: …")
    if kind in ("function", "method"):
        return msg("少了括号：这是一个函数，没有 {name}", name=name), msg("先调用它，例如 self.data.history(20)。")
    if kind == "str" and name in _OF_A_DATE:
        return msg("文字里没有 {name}", name=name), A_DAY
    known = [item for item in dir(thing) if not item.startswith("_")] if thing is not None else []
    if kind in ("float", "int", "Number", "bool") and name in ("shift", "rolling", "mean", "iloc", "values"):
        return msg("这是一个数，不是一列，没有 {name}", name=name), msg("前几天的值写 x(1)；一段时间的表写 self.data.history(20)。")
    where = {"module": getattr(thing, "__name__", kind), "Column": msg("一列数据"), "Series": msg("一列数据"), "DataFrame": msg("一张表"),
             "str": msg("文字"), "list": msg("列表"), "Number": msg("一个数"), "float": msg("一个数")}.get(kind, kind)
    return msg("{where} 里没有 {name}", where=where, name=name), did_you_mean(name, known) if meant(name, known) else None


_TYPES = {"NoneType": msg("None（没有值）"), "str": msg("文字"), "float": msg("数字"), "int": msg("数字"), "Number": msg("数字"), "bool": msg("是或否"),
          "list": msg("列表"), "tuple": msg("几个值"), "dict": msg("字典"), "Column": msg("一列数据"), "Series": msg("一列数据"), "DataFrame": msg("一张表"),
          "method": msg("函数"), "function": msg("函数"), "builtin_function_or_method": msg("函数"), "date": msg("日期"), "datetime": msg("日期"),
          "Timestamp": msg("日期"), "timedelta": msg("天数"), "Timedelta": msg("天数"), "float64": msg("数字"), "int64": msg("数字"), "bool_": msg("是或否"),
          "ndarray": msg("一列数据"), "set": msg("几个值")}
_DATES = {"date", "datetime", "Timestamp", "timedelta", "Timedelta"}


_USAGE = {"cross_above": "cross_above(self.data.close, self.ma)", "cross_below": "cross_below(self.data.close, self.ma)",
          "hold": "hold(bars.close > ma, bars.close < ma)", "log": 'self.log("买入", self.data.close)', "plot": 'self.plot("差", x)',
          "history": "self.data.history(60)", "next": "def next(self):", "init": "def init(self):", "on_trade": "def on_trade(self, trade):",
          "position": "def position(bars):"}


def _types(said: str, line: str) -> Tuple[str, Optional[str]]:
    last = lambda name: name.rsplit(".", 1)[-1]                                                     # noqa: E731 - datetime.date and pandas say where a type is from
    kind = lambda name: _TYPES.get(last(name), name)                                                # noqa: E731
    found = re.search(r"(?:(\w+)\.)?([\w<>]+)\(\) got an unexpected keyword argument '(\w+)'", said)
    if found:
        return msg("{what} 没有 {key} 这一项", what=found[2], key=found[3]), msg("看看等号左边的名字有没有写错。")
    found = re.search(r"([\w<>]+)\(\) missing \d+ required (?:positional|keyword-only) arguments?: (.*)", said)
    if found:
        what = found[1].split(".")[-1]
        return msg("{what} 的括号里少写了 {names}", what=what, names=found[2].replace("'", "").replace(" and ", "、").replace(", ", "、")), \
            msg("例如 {example}。", example=_USAGE[what]) if what in _USAGE else None
    found = re.search(r"([\w<>.]+)\(\) takes (?:from \d+ to )?(\d+) positional arguments? but (\d+) (?:was|were) given", said)
    if found:
        if found[2] == "0" and found[1].split(".")[-1] in ("next", "init", "on_trade", "on_order", "on_bar", "on_init"):
            return msg("def {name}() 的括号里少了 self", name=found[1]), msg("写成 def {name}(self):", name=found[1])
        own = 1 if "." in found[1] else 0                            # self is counted by Python, not by the person
        what = found[1].split(".")[-1]
        return msg("{what} 的括号里写了 {given} 项，不写名字的最多 {count} 项", what=what, given=int(found[3]) - own, count=int(found[2]) - own), \
            msg("小数点要写成 0.5，不是 0,5；其他的项写上名字，例如 self.buy(0.5, stop_pct=8)。") if what == "buy" else \
            msg("例如 {example}。", example=_USAGE[what]) if what in _USAGE else None
    found = re.search(r"unsupported operand type\(s\) for (\S+): '([\w.]+)' and '([\w.]+)'", said) or \
        re.search(r"'(\S+)' not supported between instances of '([\w.]+)' and '([\w.]+)'", said)
    if found:
        sides = (last(found[2]), last(found[3]))
        hint = msg("其中一个没有值：先判断 if x is not None。") if "NoneType" in sides else \
            BRACKETS if {"method", "function", "builtin_function_or_method"} & set(sides) else \
            msg("每个条件都加括号：(a > b) & (c > d)。") if found[1] in ("&", "|", "&:", "|:") else \
            A_DAY if "str" in sides and (_DATES & set(sides) or sides == ("str", "str") or re.search(r"\b(today|date)\b", line)) else \
            msg("文字不能参与计算；数字不要加引号，拼接文字用 f\"…{x}\"。") if "str" in sides else None
        return msg("{left}和{right}之间不能用 {sign}", left=kind(sides[0]), right=kind(sides[1]), sign=found[1].rstrip(":")), hint
    found = re.search(r"Invalid comparison between dtype=datetime64\S* and (\w+)", said)
    if found:
        return msg("日期和{right}不能这样比较", right=kind(found[1])), msg("日期和文字比：bars.dates >= \"2025-06-01\"。")
    found = re.search(r"'([\w.]+)' object is not (callable|subscriptable|iterable)", said)
    if found:
        what = kind(found[1])
        if found[2] == "callable":
            if last(found[1]) in ("bool", "bool_") and re.search(r"last_of_|first_of_", line):
                return msg("{what}后面不能加括号", what=what), msg("直接写 self.data.last_of_month：今天是不是这个月最后一个交易日。")
            return msg("{what}后面不能加括号", what=what), msg("去掉括号；如果本来是一个函数，看看是不是有变量和它同名。")
        if found[1] in ("method", "function", "builtin_function_or_method"):
            return msg("函数后面少了括号"), msg("写成 名字(…)，例如 self.data.close(1) 是前一天的收盘价。")
        return (msg("{what}后面不能用方括号", what=what) if found[2] == "subscriptable" else msg("{what}不能一个一个地取", what=what)), \
            msg("前几天的值写 x(1)；一段时间的表写 self.data.history(20)。") if found[1] in ("float", "int", "Number") else None
    if "can only concatenate str" in said or "must be str, not" in said:
        return msg("文字和数字不能直接相加"), msg("写成 f\"收盘 {x}\"，或者 self.log(\"收盘\", x)。")
    if "bad operand type for unary" in said:
        return msg("这里不能取反"), msg("~ 只能用在一列比较的结果上，例如 ~(a > b)；单个条件写 not。")
    if "cannot unpack non-iterable" in said:
        return msg("等号左边有几个名字，右边只有一个值"), msg("左边只写一个名字。")
    if "cannot be interpreted as an integer" in said:
        return msg("这里要一个整数"), msg("用 int(x) 变成整数。")
    return msg("类型不对：{text}", text=said), None


def _values(said: str) -> Tuple[str, Optional[str]]:
    if re.search(r"(invalid literal for int|could not convert string to float).*'\d{4}-\d\d-\d\d'", said):
        return msg("日期是文字，不能直接变成数字"), A_DAY
    if "NaN to integer" in said or "infinity to integer" in said:
        return msg("空值（NaN）不能变成整数"), msg("先判断 if x == x: …（没有值时不成立），或者少往前看几天。")
    if "truth value of a" in said:
        return msg("一整列不能直接当成是或否"), msg("几个条件一起用时写 (条件一) & (条件二)，或者用 |，每个条件加括号；不能用 and、or、not、if。")
    if "math domain error" in said or "expected a positive input" in said or "expected a nonnegative input" in said:
        return msg("对负数或 0 取对数、开方，算不出来"), msg("先判断 if x > 0: …")
    found = re.search(r"too many values to unpack \(expected (\d+)", said)
    if found:
        return msg("右边的值比左边的 {count} 个名字多", count=found[1]), msg("左边的名字要和右边一样多，例如 上, 中, 下 = boll(bars.close)。")
    found = re.search(r"not enough values to unpack \(expected (?:at least )?(\d+), got (\d+)", said)
    if found:
        return msg("左边有 {count} 个名字，右边只有 {given} 个值", count=found[1], given=found[2]), None
    if "Can only compare identically-labeled" in said or "Length of values" in said or "could not be broadcast" in said:
        return msg("两列的天数不一样，不能一起算"), msg("不要删掉某些天（dropna、切片）；空值会自动当作「不成立」。")
    if "History offset" in said or "Window length" in said:
        return msg("括号里要写几天前，是 0 或更大的整数"), msg("前一天写 self.data.close(1)。")
    return msg("数值不对：{text}", text=said), None
