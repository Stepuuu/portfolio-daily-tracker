"""Words for a text that is no code of ours: prose, a formula of 通达信 or TradingView, a strategy written for 聚宽 or backtrader.

    not_code(source)             a problem record for a text that is no Python at all, else None; asked before Python's own error is told
    prose_at(source, line)       whether that line is a sentence somebody forgot to put behind a #
    translate(reader)            for a strategy of 聚宽, 米筐 or backtrader: one problem for each of its words, with what is written here instead,
                                 in the place of the many "没有 … 这个名字" that say less

The words are looked up in the tree, nothing is run and nothing is rewritten: a translation that is wrong in one place would be worse than none.
"""
from __future__ import annotations

import ast
import re
from typing import Any, Dict, Iterator, List, Optional, Set, Tuple

from backtesting.contracts import problem_record
from core.texts import msg

# ------------------------------------------------------------------ #
#  No Python at all
# ------------------------------------------------------------------ #

_CODE_LINE = re.compile(
    r"\s*(?:(?:from|import)\s+[\w.]+|(?:def|class)\s+\w+|@\w|(?:if|elif|while|for|with|except)\b.*:\s*(?:#.*)?$|(?:else|try|finally)\s*:|"
    r"(?:return|pass|break|continue|raise|yield|global|nonlocal|del|assert)\b|[\w.\[\]'\", *]+[-+*/]?=(?!=)|[A-Za-z_][\w.]*\s*[(\[]|[)\]}])")
#: Letters of a line that these are asked about: they take the square of that.
_LONGEST = 400
_HAN = re.compile(r"[\u4e00-\u9fff]")
_FORMULA = re.compile(r"\s*\w+\s*:=?.*\b(?:MA|EMA|SMA|CROSS|REF|HHV|LLV|CLOSE|OPEN|HIGH|LOW|VOL|IF|COUNT)\b.*;\s*$", re.IGNORECASE)
_PINE = re.compile(r"\s*//\s*@version|\s*(?:strategy|indicator)\s*\(|.*\bta\.\w+\s*\(", re.IGNORECASE)


def _bare(line: str) -> str:
    """Without quoted text and without a comment."""
    return re.sub(r"\"[^\"]*\"|'[^']*'|#.*", "", line)


def _prose(line: str) -> bool:
    bare = _bare(line)
    if _CODE_LINE.match(bare):
        return False
    return len(_HAN.findall(bare)) >= 3 or len(re.findall(r"(?<![\w.])[A-Za-z']{2,}(?![\w(.=])", bare)) >= 4 and not re.search(r"[=()\[\]{}]", bare)


def prose_at(source: str, line: Optional[int]) -> bool:
    lines = source.splitlines()
    return line is not None and 0 < line <= len(lines) and _prose(lines[line - 1][:_LONGEST])


def not_code(source: str) -> Optional[Dict[str, Any]]:
    lines = [(number, line[:_LONGEST]) for number, line in enumerate(source.splitlines(), 1) if line.strip()]

    def told(number: int, line: str, message: str, hint: str) -> Dict[str, Any]:
        start = len(line) - len(line.lstrip())
        return problem_record(message, kind="load", hint=hint, line=number, column=start + 1, end_column=len(line.rstrip()) + 1)

    for number, line in lines:
        if line.lstrip().startswith("```"):
            return told(number, line, msg("这一行是网页上标记代码用的 ```，不是代码"), msg("把开头和结尾的 ``` 两行都删掉。"))
    pine = [row for row in lines if _PINE.match(row[1])]
    if pine and any(re.match(r"\s*//", line) for _, line in lines) and not any(re.match(r"\s*(?:def|class|import|from)\s", line) for _, line in lines):
        return told(*pine[0], msg("这是 TradingView 的 Pine 代码，不是 Python"),
                    msg("对照着写：ta.sma(close, 20) 是 sma(bars.close, 20)，ta.crossover(a, b) 是 cross_above(a, b)。从一个模板改起最快。"))
    formula = [row for row in lines if _FORMULA.match(row[1])]
    if formula:
        return told(*formula[0], msg("这是通达信、同花顺的公式，不是 Python"),
                    msg("对照着写：MA(C,20) 是 sma(bars.close, 20)，REF(C,1) 是 bars.close.shift(1)，REF(HHV(H,20),1) 是 highest(bars.high, 20)，CROSS(A,B) 是 cross_above(a, b)。"))
    said = [row for row in lines if _prose(row[1])]
    if said and not any(_CODE_LINE.match(_bare(line)) for _, line in lines):
        return told(*said[0], msg("这是一段文字，不是代码"),
                    msg("不会写代码没关系：在策略列表里点“新建”，选“用规则”，挑条件、填数字就行。想写代码，从一个模板改起最快。"))
    return None


# ------------------------------------------------------------------ #
#  聚宽, 米筐, backtrader
# ------------------------------------------------------------------ #

_ALL_ABOVE = msg("不用写，删掉就行：股票、区间、本金、费用和滑点都在页面上方选。")
_EVERY_DAY = msg("写成 def next(self):，每个交易日收盘后运行一次，买卖在第二天开盘成交。")
_ONE_STOCK = msg("这里一次只测一只股票，股票在页面上方选，不能在代码里选股。")

#: The functions 聚宽 and 米筐 call, by name.
_THEIR_FUNCTIONS = {
    "initialize": msg("写成 class 里的 def init(self):，把指标算好；g.x 写成 self.x。"), "init": msg("写成 class 里的 def init(self):，把指标算好；context.x 写成 self.x。"),
    "handle_data": _EVERY_DAY, "handle_bar": _EVERY_DAY,
    "before_trading_start": msg("开盘前要做的，放进 def next(self): 的开头。"), "after_trading_end": msg("收盘后要做的，放进 def next(self): 的结尾。"),
    "before_trading": msg("开盘前要做的，放进 def next(self): 的开头。"), "after_trading": msg("收盘后要做的，放进 def next(self): 的结尾。"),
}
_ORDER_SHARE = msg("满仓写 self.buy()，半仓写 self.buy(weight=0.5)，全部卖出写 self.close()。")
_HISTORY = msg("最近 20 天的表写 self.data.history(20)；只要均线，在 init 里写 self.ma = self.I.sma(20)。")
#: Names they give a strategy.
_THEIR_NAMES = {
    "order": msg("买入写 self.buy(quantity=100)，卖出写 self.sell(quantity=100)。"), "order_shares": msg("买入写 self.buy(quantity=100)，卖出写 self.sell(quantity=100)。"),
    "order_lots": msg("买入写 self.buy(quantity=100)，卖出写 self.sell(quantity=100)。"),
    "order_value": msg("写成 self.buy(amount=20000)，括号里是钱数；用全部现金写 self.buy()。"),
    "order_target": msg("全部卖出写 self.close()，买入写 self.buy(quantity=100)。"), "order_target_value": msg("写成 self.buy(amount=20000)，全部卖出写 self.close()。"),
    "order_target_percent": _ORDER_SHARE, "order_target_pct": _ORDER_SHARE, "order_percent": _ORDER_SHARE,
    "attribute_history": _HISTORY, "history": _HISTORY, "history_bars": _HISTORY, "get_price": _HISTORY, "get_bars": _HISTORY,
    "run_daily": msg("不用写：next 每个交易日收盘后自动运行一次。"), "run_weekly": msg("不用写：next 每个交易日收盘后自动运行一次。一周只做一次，就在里面判断日期。"),
    "run_monthly": msg("不用写：next 每个交易日收盘后自动运行一次。一个月只做一次，就在里面判断日期。"),
    "get_current_data": msg("不用写：停牌和涨跌停时买不进、卖不出，回测自己会处理。"),
    "record": msg("要画一条线，写 self.plot(\"名字\", 数字)。"),
    "get_index_stocks": _ONE_STOCK, "get_all_securities": _ONE_STOCK, "get_fundamentals": _ONE_STOCK, "get_industry_stocks": _ONE_STOCK, "query": _ONE_STOCK, "scheduler": _EVERY_DAY,
    **{name: _ALL_ABOVE for name in ("set_benchmark", "set_option", "set_order_cost", "set_slippage", "set_commission", "set_universe", "OrderCost", "PerTrade",
                                     "FixedSlippage", "PriceRelatedSlippage", "update_universe")},
}
_POSITIONS = msg("持仓写 self.position：有没有持仓写 if self.position:，股数写 self.position.quantity，成本写 self.position.avg_cost。")
#: What stands behind the context, most special first.
_CONTEXT = (("cash", msg("可用的现金写 self.cash。")), ("total_value", msg("总资产写 self.equity。")), ("portfolio_value", msg("总资产写 self.equity。")),
            ("positions", _POSITIONS), ("current_dt", msg("今天的日期写 self.today。")), ("now", msg("今天的日期写 self.today。")),
            ("previous_date", msg("今天的日期写 self.today。")))
_DATAS = msg("写成 self.data，例如 self.data.close。")
_CROSS = msg("在 next 里写 cross_above(a, b) 和 cross_below(a, b)：a 今天上穿、下穿 b。")
#: backtrader's indicators, small letters.
_INDICATORS = {
    **{name: "self.I.sma(20)" for name in ("sma", "simplemovingaverage", "movingaveragesimple")}, **{name: "self.I.ema(20)" for name in ("ema", "exponentialmovingaverage", "movingaverageexponential")},
    **{name: "self.I.rsi(14)" for name in ("rsi", "rsi_sma", "rsi_safe", "rsi_ema", "relativestrengthindex")}, **{name: "self.I.macd(12, 26, 9)" for name in ("macd", "macdhisto")},
    **{name: "self.I.boll(20, 2)" for name in ("bollingerbands", "bbands")}, **{name: "self.I.atr(14)" for name in ("atr", "averagetruerange")},
    "highest": "self.I.highest(20)", "maxn": "self.I.highest(20)", "lowest": "self.I.lowest(20)", "minn": "self.I.lowest(20)", "stochastic": "self.I.kdj(9, 3, 3)",
}
_THEIR_METHODS = {"notify_order": msg("不会被调用。成交以后要做什么，写 def on_trade(self, trade):；没有要做的就删掉。"), "stop": msg("结束时要做的写 def on_stop(self):。"),
                  "prenext": msg("不用写：指标够算以后才开始运行 next。"), "nextstart": msg("不用写：指标够算以后才开始运行 next。"),
                  "log": msg("已经有了：删掉这个函数，直接写 self.log(\"…\")，日期会自己带上。")}
_THEIR_METHODS["notify_trade"] = _THEIR_METHODS["notify_order"]


_THEIR_MODULES = {"jqdata", "jqdatasdk", "jqlib", "jqfactor", "kuanke", "rqalpha"}


def _module(node: ast.AST) -> str:
    return node.module or "" if isinstance(node, ast.ImportFrom) else node.names[0].name


def _dotted(node: ast.AST) -> str:
    parts = []
    while isinstance(node, (ast.Attribute, ast.Subscript, ast.Call)):
        if isinstance(node, ast.Attribute):
            parts.append(node.attr)
        node = node.func if isinstance(node, ast.Call) else node.value
    return ".".join([node.id, *reversed(parts)]) if isinstance(node, ast.Name) else ""


def translate(reader: Any) -> None:
    """``reader``: static_check._Reader after it has read the file."""
    modules = {module.split(".")[0] for module in reader.report.imports}
    top = {node.name: node for node in reader.tree.body if isinstance(node, ast.FunctionDef)}
    theirs = [node for name, node in top.items() if name in ("initialize", "handle_data", "handle_bar") or name == "init" and _first(node) == "context"]
    if modules & {"backtrader", "bt"} or any(_dotted(base).startswith(("bt.", "backtrader.")) for node in reader.tree.body if isinstance(node, ast.ClassDef) for base in node.bases):
        _Backtrader(reader).read()
    elif theirs or modules & _THEIR_MODULES:
        _JoinQuant(reader, theirs, top).read()
    else:
        _Mixed(reader, [], top).read()
    _waits_for_an_order(reader)


def _first(node: ast.FunctionDef) -> Optional[str]:
    return node.args.args[0].arg if node.args.args else None


class _Words:
    """One problem for each foreign word, at its first place; the general problems of the same places are taken back."""

    def __init__(self, reader: Any):
        self.reader, self.tree = reader, reader.tree
        self.said: Set[str] = set()
        self.places: Set[Tuple[Optional[int], Optional[int]]] = set()
        self.blocks: List[Tuple[int, int]] = []
        self.own: List[Tuple[ast.AST, str, str, str, str]] = []

    def cover(self, node: ast.AST) -> None:
        for place in [node, *([self.reader.name_only(node)] if isinstance(node, ast.Attribute) and node.end_lineno is not None else [])]:
            line, offset = getattr(place, "lineno", None), getattr(place, "col_offset", None)
            if line is not None:
                self.places.add((line, self.reader._column(line, offset or 0)))

    def word(self, node: ast.AST, name: str, hint: str, message: Optional[str] = None, level: str = "error", kind: str = "name") -> None:
        self.cover(node)
        if name not in self.said:
            self.said.add(name)
            self.own.append((node, message or msg("{name} 是别处的写法", name=name), hint, level, kind))

    def finish(self, lost: bool) -> None:
        """``lost``: no strategy was found, which the first problem here says better."""
        report = self.reader.report
        covered = lambda item: (item["line"], item["column"]) in self.places or item["line"] is not None and any(  # noqa: E731
            first <= item["line"] <= last for first, last in self.blocks) or lost and item["kind"] == "load"
        report.problems = [item for item in report.problems if item["kind"] == "syntax" or not covered(item)]
        for node, message, hint, level, kind in self.own:
            self.reader.note(node, message, hint, kind=kind, level=level)


class _JoinQuant(_Words):
    """聚宽, 米筐 and others with initialize(context) and handle_data(context, data)."""

    def __init__(self, reader: Any, theirs: List[ast.FunctionDef], top: Dict[str, ast.FunctionDef]):
        super().__init__(reader)
        self.theirs, self.top = theirs, top

    def read(self) -> None:
        first = next((node for node in self.tree.body if isinstance(node, (ast.Import, ast.ImportFrom)) and _module(node).split(".")[0] in _THEIR_MODULES), None) \
            or min(self.theirs, key=lambda node: node.lineno)
        self.word(first, "", msg("放进一个 class：第一行写 from backtesting.write import *，接着写 class 我的策略(Strategy):，里面写 def init(self): 和 def next(self):。逐个对照着改下面标出来的。"),
                  msg("这是聚宽一类平台的写法，要改写几处才能在这里运行"), kind="load")
        scheduled = {arg.id for node in ast.walk(self.tree) if isinstance(node, ast.Call) and _dotted(node.func).startswith(("run_", "scheduler.run_"))
                     for arg in node.args if isinstance(arg, ast.Name)}
        for node in _in_order(self.tree):
            self._node(node, scheduled)
        self.finish(lost=self.reader.strategy is None)

    def _node(self, node: ast.AST, scheduled: Set[str]) -> None:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            module = _module(node)
            if module.split(".")[0] in _THEIR_MODULES:
                self.word(node, module, msg("换成 from backtesting.write import *。"), msg("这里没有 {name}", name=module), kind="import")
        elif isinstance(node, ast.FunctionDef) and self.top.get(node.name) is node and (node.name in _THEIR_FUNCTIONS and _first(node) == "context" or node.name in scheduled):
            self.word(node, f"def {node.name}", _THEIR_FUNCTIONS.get(node.name, _EVERY_DAY), msg("{name} 在这里不会被调用", name=node.name))
        elif isinstance(node, ast.Name) and node.id == "g" and isinstance(node.ctx, ast.Load):
            self.word(node, "g", msg("要记到第二天的数写成 self.…，在 init 里先给它一个值。"))
        elif isinstance(node, ast.Name) and node.id in _THEIR_NAMES and node.id not in self.top and isinstance(node.ctx, ast.Load):
            self.word(node, node.id, _THEIR_NAMES[node.id])
        elif isinstance(node, ast.Attribute):
            self._path(node, _dotted(node))

    def _path(self, node: ast.Attribute, path: str) -> None:
        owner = path.split(".")[0]
        if owner == "context":
            hint = next((text for word, text in _CONTEXT if word in path), None)
            if hint is not None:
                self.word(node, path if "positions" not in path else "context.portfolio.positions", hint)
        elif owner == "log" and node.attr in ("info", "warn", "warning", "error", "debug"):
            self.word(node, "log", msg("写成 self.log(\"…\")，日期会自己带上。"))
        elif owner in ("data", "bar_dict") and isinstance(node.value, ast.Subscript):
            self.word(node, "mavg" if node.attr == "mavg" else "data[…]", msg("均线在 init 里写 self.ma = self.I.sma(20)。") if node.attr == "mavg" else
                      msg("今天的收盘价写 self.data.close，前一天写 self.data.close(1)。"))


class _Mixed(_JoinQuant):
    """A strategy of ours with single words from elsewhere: only what the check calls unknown is translated, for the names may be the writer's own."""

    def read(self) -> None:
        unknown = {(item["line"], item["column"]) for item in self.reader.report.problems if item["kind"] == "name"}
        here = lambda node: (node.lineno, self.reader._column(node.lineno, node.col_offset)) in unknown       # noqa: E731
        for node in _in_order(self.tree):
            if isinstance(node, ast.Name) and node.id == "cerebro" and here(node):
                self.word(node, "cerebro", _ALL_ABOVE)
            elif isinstance(node, ast.Name) and here(node) or isinstance(node, ast.Attribute) and _dotted(node).startswith("context.") and here(node):
                self._node(node, set())
            elif isinstance(node, ast.Attribute) and _dotted(node) == "self.datas" and here(self.reader.name_only(node)):
                self.word(node, "self.datas", _DATAS)
        self.finish(lost=False)


class _Backtrader(_Words):
    def read(self) -> None:
        start = next((node for node in ast.walk(self.tree) if isinstance(node, (ast.Import, ast.ImportFrom)) and "backtrader" in ast.dump(node)), self.tree.body[0])
        self.word(start, "", msg("这一行换成 from backtesting.write import *，class 的括号里写 Strategy。再对照着改下面标出来的。"),
                  msg("这是 backtrader 的写法，改几处就能在这里运行"), kind="import")
        for node in self.tree.body:
            if isinstance(node, ast.If) and "__main__" in ast.dump(node.test) or "Cerebro" in ast.dump(node) and not isinstance(node, (ast.ClassDef, ast.Import, ast.ImportFrom)):
                self.blocks.append((node.lineno, node.end_lineno or node.lineno))
                self.word(node, "cerebro", _ALL_ABOVE, msg("cerebro 这一段在这里没有用"))
            elif isinstance(node, (ast.Expr, ast.Assign)) and _dotted(node.value).startswith("cerebro."):
                self.blocks.append((node.lineno, node.end_lineno or node.lineno))
        params = self._params()
        classes = [node for node in self.tree.body if isinstance(node, ast.ClassDef)]
        for owner in classes:
            for method in owner.body:
                if isinstance(method, ast.FunctionDef) and method.name in _THEIR_METHODS:
                    self.word(method, method.name, _THEIR_METHODS[method.name], msg("{name} 在这里不用自己写", name=method.name), kind="load")
                    if method.name != "stop":
                        self.blocks.append((method.lineno, method.end_lineno or method.lineno))
            for node in _in_order(owner):
                self._node(node, params)
        self.finish(lost=self.reader.strategy is None)

    def _params(self) -> Set[str]:
        """The names in params = dict(fast=10) or (("fast", 10),), said once with the lines that take their place."""
        names: Set[str] = set()
        for node in (item for owner in self.tree.body if isinstance(owner, ast.ClassDef) for item in owner.body if isinstance(item, ast.Assign)):
            if not any(isinstance(target, ast.Name) and target.id == "params" for target in node.targets):
                continue
            pairs: List[Tuple[str, str]] = []
            if isinstance(node.value, ast.Call):
                pairs = [(item.arg, ast.unparse(item.value)) for item in node.value.keywords if item.arg]
            elif isinstance(node.value, ast.Dict):
                pairs = [(str(key.value), ast.unparse(value)) for key, value in zip(node.value.keys, node.value.values) if isinstance(key, ast.Constant)]
            elif isinstance(node.value, (ast.Tuple, ast.List)):
                pairs = [(str(item.elts[0].value), ast.unparse(item.elts[1])) for item in node.value.elts
                         if isinstance(item, (ast.Tuple, ast.List)) and len(item.elts) == 2 and isinstance(item.elts[0], ast.Constant)]
            names |= {name for name, _ in pairs}
            lines = msg("；").join([f"{name} = Param({value})" for name, value in pairs[:4]]) or "days = Param(20)"
            self.word(node, "params", msg("每个参数写成单独一行：{lines}。用的时候写 self.p.名字。", lines=lines), msg("params 要换一种写法"), kind="load")
        return names

    def _node(self, node: ast.AST, params: Set[str]) -> None:
        if isinstance(node, ast.Subscript):
            self._index(node)
        elif isinstance(node, ast.Call) and _dotted(node.func) == "len" and node.args and _dotted(node.args[0]) == "self":
            self.word(node, "len(self)", msg("拿了几天写 self.position.days，今天的日期写 self.today。"))
        elif isinstance(node, ast.Attribute):
            self._path(node, _dotted(node), params)

    def _index(self, node: ast.Subscript) -> None:
        """self.data.close[0] and self.sma[-1]: today and the day before."""
        number = node.slice.operand.value if isinstance(node.slice, ast.UnaryOp) and isinstance(node.slice.operand, ast.Constant) else \
            node.slice.value if isinstance(node.slice, ast.Constant) else None
        path = _dotted(node.value)
        if isinstance(number, int) and path.startswith("self.") and not path.startswith("self.datas") and not isinstance(node.value, ast.Subscript):
            self.word(node, "[0]", msg("方括号换成圆括号：今天写 {name}，前一天写 {name}(1)，两天前写 {name}(2)。", name=path), msg("这里不用 [0] 和 [-1]"))

    def _path(self, node: ast.Attribute, path: str, params: Set[str]) -> None:
        parts = path.split(".")
        if parts[0] in ("bt", "btind", "backtrader"):
            self._library(node, path, parts)
        elif parts[0] != "self" or len(parts) < 2:
            return
        elif parts[1] == "datas" or re.fullmatch(r"data\d+", parts[1]):
            if node.attr in ("datetime", "date"):
                self.word(node, "datetime", msg("今天的日期写 self.today。"))
            elif node.attr == parts[1]:
                self.word(node, "self.datas", _DATAS)
            self.cover(node)
        elif parts[1] == "data" and node.attr == "datetime":
            self.word(node, "datetime", msg("今天的日期写 self.today。"))
        elif parts[1] == "params":
            self.word(node, "self.params", msg("写成 self.p。"))
        elif parts[1] == "p" and node.attr in params:
            self.cover(node)
        elif parts[1] == "broker":
            hint = msg("总资产写 self.equity。") if "value" in node.attr.lower() else msg("可用的现金写 self.cash。") if node.attr in ("cash", "getcash", "get_cash") else _ALL_ABOVE
            if node.attr != "broker":
                self.word(node, path, hint)
            self.cover(node)

    def _library(self, node: ast.Attribute, path: str, parts: List[str]) -> None:
        self.cover(node)
        name = node.attr
        if name in ("bt", "ind", "indicators", "talib", "Strategy", "backtrader"):
            return
        plain = name.lower()
        if plain.startswith("cross"):
            self.word(node, "CrossOver", _CROSS)
        elif plain in _INDICATORS:
            self.word(node, path, msg("写成 {here}。", here=_INDICATORS[plain]))
        elif any(part in ("ind", "indicators", "talib", "btind") for part in parts):
            self.word(node, path, msg("在下面的“说明”里找一个同样的指标，写成 self.I.名字(天数)。"))
        else:
            self.word(node, path, msg("这里没有 backtrader；下单的写法在下面的“说明”里：self.buy()、self.sell()、self.close()。"))


def _in_order(tree: ast.AST) -> Iterator[ast.AST]:
    """Top to bottom, so that a word is told at its first place."""
    return iter(sorted((node for node in ast.walk(tree) if hasattr(node, "lineno")), key=lambda node: (node.lineno, node.col_offset)))


def _waits_for_an_order(reader: Any) -> None:
    """``if self.order: return`` with ``self.order = self.buy()``: backtrader clears it in notify_order, which nobody calls here, so the strategy would
    buy once and never decide again. Told also when everything else has been translated."""
    kept = {target.attr for node in ast.walk(reader.tree) if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call)
            and _dotted(node.value.func) in ("self.buy", "self.sell", "self.close") for target in node.targets
            if isinstance(target, ast.Attribute) and _dotted(target.value) == "self"}
    orders = {f"self.{name}" for name in kept}
    for node in ast.walk(reader.tree):
        if isinstance(node, ast.If) and isinstance(node.test, ast.Attribute) and _dotted(node.test) in orders \
                and any(isinstance(item, ast.Return) for item in node.body):
            reader.note(node.test, msg("{name} 记下以后一直成立，后面的代码再也不会运行", name=_dotted(node.test)),
                        msg("不用等委托成交：删掉这个 if，也不用记 {name}。已经持有时 self.buy() 不会重复买。", name=_dotted(node.test)), kind="order")
