"""Daily bars from a CSV file somebody made: read, or refused with the line and what is wrong with it.

    found = read_bars(content, "SHA:600519")
    found.frame                   date-indexed open, high, low, close, volume and what else the file has
    found.sorted, found.ignored   the rows were not in the order of the days; columns nobody asked for
    look(content)                 the same reading for the eyes, before anything is stored: which columns, how many days, the newest three, or what is wrong

Taken: UTF-8 or the Chinese encoding of Excel (GBK), commas, tabs or semicolons, English or Chinese column names, dates as 2024-01-31,
2024/1/31, 20240131 or 2024年1月31日, numbers with thousands separators, prices with their currency in brackets (开盘价(元)), volumes in shares or, in
a column that says so (成交量(手)), in lots of 100, a title above the column names, and a last line that only names the program. Never guessed: a date
that can be read two ways, a unit that contradicts the turnover, a price that is missing."""
from __future__ import annotations

import csv
import io
import re
from datetime import date
from typing import Any, Dict, List, NamedTuple, Optional, Sequence, Tuple

import pandas as pd

from core.texts import msg

SHOWN = 3                      # mistakes that are named; the rest are counted
SAMPLE = 3                     # days a look at the file shows
REQUIRED = ("date", "open", "high", "low", "close", "volume")
PRICES = ("open", "high", "low", "close")
LABELS = {"date": msg("日期"), "open": msg("开盘价"), "high": msg("最高价"), "low": msg("最低价"), "close": msg("收盘价"), "volume": msg("成交量"),
          "amount": msg("成交额"), "turnover": msg("换手率")}
#: Names a column may have, in lower case and without spaces.
COLUMNS = {
    "date": ("date", "day", "time", "datetime", "timestamp", "trade_date", "日期", "交易日期", "时间", "交易日"),
    "open": ("open", "开盘", "开盘价", "今开"), "high": ("high", "最高", "最高价"), "low": ("low", "最低", "最低价"),
    "close": ("close", "收盘", "收盘价"), "volume": ("volume", "vol", "成交量", "成交量(股)", "总手(股)"),
    "lots": ("成交量(手)", "总手", "成交量手"), "amount": ("amount", "成交额", "成交额(元)", "成交金额"), "turnover": ("turnover", "换手率", "换手率(%)", "换手率%")}
_DATE = re.compile(r"(\d{4})(?:([-/.])(\d{1,2})\2(\d{1,2})|年(\d{1,2})月(\d{1,2})日?|(\d{2})(\d{2}))(?:[ T]\d{1,2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?)?")
_WEEKDAYS = (msg("星期六"), msg("星期日"))
#: The currency behind the name of a price: 开盘价(元). Anything else in brackets can say what kind of price it is, and is not left out.
_MONEY = re.compile(r"\((?:元|元/股|人民币元?|港元|港币|美元|yuan|rmb|cny|hkd|usd|hk\$|us\$|[$¥￥])\)$")


class CsvRefused(ValueError):
    """The file is not taken. The message is a sentence for people; ``errors`` the mistakes by line."""

    def __init__(self, message: str, errors: Sequence[Dict[str, Any]] = ()):
        super().__init__(message)
        self.errors = list(errors)


class Found(NamedTuple):
    frame: pd.DataFrame
    sorted: bool
    ignored: List[str]
    lots: bool = False                           # the volumes were in lots of 100 shares and are shares now


def read_bars(content: bytes, today: Optional[date] = None, in_lots: Optional[bool] = None) -> Found:
    """The bars of a file. CsvRefused for everything a person can correct. ``in_lots``: whether the volumes are in lots of 100 shares; None: as
    the name of the column says, or as the turnover proves: many programs count lots in a column that is only called 成交量."""
    rows, title = _table(_text(content))
    names, lots, ignored = _header(rows[0][1])
    said, lots = lots, lots if in_lots is None else in_lots
    if len(rows) < 2:
        raise CsvRefused(msg("文件里只有列名，没有行情。"))
    bars, wrong = [], _Mistakes()
    for number, cells in rows[1:]:
        bar = _bar(number, cells, names, lots, wrong, today)
        if bar is not None:
            bars.append((number, bar))
    _twice(bars, wrong)
    wrong.refuse()
    if in_lots is None and _off([bar for _, bar in bars]) == (0.01 if said else 100):
        lots = not said
        for _, bar in bars:
            bar["volume"] = bar["volume"] * 100 if lots else bar["volume"] / 100
    _units([bar for _, bar in bars], lots)
    frame = pd.DataFrame([bar for _, bar in bars]).set_index("date")
    frame.index = pd.DatetimeIndex(frame.index, name="date")
    ordered = frame.index.is_monotonic_increasing
    return Found(frame if ordered else frame.sort_index(), not ordered, title + ignored, lots)


def look(content: bytes, today: Optional[date] = None) -> Dict[str, Any]:
    """What the import would read, or why it would not: {rows, first, last, columns: {column: its name in the file}, lots, sorted, ignored, sample,
    problem, errors}. ``sample``: the newest days as [date, open, high, low, close, volume in shares]. Nothing is stored, and a file that is not
    taken is an answer too, no error."""
    out: Dict[str, Any] = {"rows": 0, "first": None, "last": None, "columns": {}, "lots": False, "sorted": False, "ignored": [], "sample": [],
                           "problem": None, "errors": []}
    try:
        rows, title = _table(_text(content))
        names, lots, ignored = _header(rows[0][1])
        out.update(columns={name: rows[0][1][at] for name, at in names.items()}, lots=lots, ignored=title + ignored)
        found = read_bars(content, today)
    except CsvRefused as exc:
        return {**out, "problem": exc.args[0], "errors": exc.errors}
    newest = found.frame.iloc[::-1][:SAMPLE]
    sample = [[day.strftime("%Y-%m-%d"), *(float(row[name]) for name in PRICES), int(round(row["volume"]))] for day, row in newest.iterrows()]
    first, last = (day.strftime("%Y-%m-%d") for day in (found.frame.index[0], found.frame.index[-1]))
    return {**out, "rows": len(found.frame), "first": first, "last": last, "lots": found.lots, "sorted": found.sorted, "sample": sample}


# ------------------------------------------------------------------ #
#  Text and columns
# ------------------------------------------------------------------ #

def _text(content: bytes) -> str:
    if not content.strip():
        raise CsvRefused(msg("文件是空的。"))
    if content.startswith((b"PK\x03\x04", b"\xd0\xcf\x11\xe0")):
        raise CsvRefused(msg("这是 Excel 文件。请在 Excel 里另存为 CSV，再导入。"))
    encodings = ("utf-16",) if content.startswith((b"\xff\xfe", b"\xfe\xff")) else ("utf-8-sig", "gb18030")
    for encoding in encodings:
        try:
            text = content.decode(encoding)
        except UnicodeDecodeError:
            continue
        if "\x00" not in text:
            return text.lstrip("\ufeff")
    raise CsvRefused(msg("文件里的文字读不出来。请另存为 UTF-8 编码的 CSV，再导入。"))


def _table(text: str) -> Tuple[List[Tuple[int, List[str]]], List[str]]:
    """([(line, cells)] without empty lines, from the names of the columns on; the title that stood above them, []: none). The separator is the one
    the first lines have most of."""
    lines = [line for line in text.splitlines() if line.strip()][:2]
    separator = max(",\t;", key=lambda mark: max(line.count(mark) for line in lines))
    reader = csv.reader(io.StringIO(text), delimiter=separator)
    out = []
    try:
        for cells in reader:
            if any(cell.strip() for cell in cells):
                out.append((reader.line_num, [cell.strip() for cell in cells]))
    except csv.Error:
        raise CsvRefused(msg("第 {line} 行读不出来，看看有没有多出来的引号。", line=reader.line_num)) from None
    title: List[str] = []
    if len(out) > 1 and len(_known(out[0][1])) < 2 <= len(_known(out[1][1])):            # "000651 格力电器 日线 不复权"
        title = [" ".join(cell for cell in out.pop(0)[1] if cell)]
    last = [cell for cell in out[-1][1] if cell] if out else []
    if len(out) > 1 and len(last) == 1 and not last[0][:1].isdigit():                      # "#数据来源:通达信"
        out.pop()
    return out, title


def _plain(name: str) -> str:
    """A name of a column as COLUMNS has it: in lower case, without spaces, a price without its currency."""
    name = re.sub(r"\s", "", name).lower().replace("（", "(").replace("）", ")")
    bare = _MONEY.sub("", name)
    return bare if any(bare in COLUMNS[price] for price in PRICES) else name


def _known(cells: Sequence[str]) -> List[str]:
    """The cells that are names of columns."""
    return [cell for cell in cells if any(_plain(cell) in names for names in COLUMNS.values())]


def _header(cells: Sequence[str]) -> Tuple[Dict[str, int], bool, List[str]]:
    """({column: position}, the volume is in lots, names that are not used)."""
    if _DATE.fullmatch(cells[0]):
        raise CsvRefused(msg("第一行要写列名，例如 date,open,high,low,close,volume。"))
    known = {name: column for column, names in COLUMNS.items() for name in names}
    found: Dict[str, int] = {}
    ignored, twice = [], []
    for at, cell in enumerate(cells):
        column = known.get(_plain(cell))
        if column is None:
            ignored += [cell] if cell else []
        elif column in found:
            twice.append(cell)
        else:
            found[column] = at
    if twice:
        raise CsvRefused(msg("CSV 表头有重复列名: {names}; 请删除或重命名重复的列", names=", ".join(twice)))
    lots = "lots" in found
    if lots and "volume" in found:
        ignored.append(cells[found.pop("lots")])
        lots = False
    elif lots:
        found["volume"] = found.pop("lots")
    missing = [name for name in REQUIRED if name not in found]
    if missing:
        raise CsvRefused(msg("CSV 缺少必要列: {missing}。第一行要有这些列名：{needed}。", missing=msg("、").join(
            [msg("{label}（{name}）", label=LABELS[name], name=name) for name in missing]), needed=", ".join(REQUIRED)))
    return found, lots, ignored


# ------------------------------------------------------------------ #
#  Rows
# ------------------------------------------------------------------ #

class _Mistakes:
    def __init__(self):
        self.errors: List[Dict[str, Any]] = []

    def add(self, line: int, message: str) -> None:
        self.errors.append({"line": line, "message": message})

    def refuse(self) -> None:
        if not self.errors:
            return
        self.errors.sort(key=lambda error: error["line"])
        said = [msg("第 {line} 行：{message}", **error) for error in self.errors[:SHOWN]]
        more = len(self.errors) - len(said)
        raise CsvRefused(msg("；").join(said) + (msg("；另外还有 {count} 处。", count=more) if more else msg("。")), self.errors[:50])


def _bar(line: int, cells: Sequence[str], names: Dict[str, int], lots: bool, wrong: _Mistakes, today: Optional[date]) -> Optional[Dict[str, Any]]:
    """The bar of a line, or None when something is wrong with it."""
    before = len(wrong.errors)
    if len(cells) <= max(names.values()):
        wrong.add(line, msg("只有 {count} 格，比列名少", count=len(cells)))
        return None
    day = _day(line, cells[names["date"]], wrong, today)
    values: Dict[str, Any] = {"date": day}
    for name in ("open", "high", "low", "close", "volume", "amount", "turnover"):
        if name in names:
            values[name] = _number(line, name, cells[names[name]], wrong, needed=name in REQUIRED)
    if len(wrong.errors) > before:
        return None
    low, high = values["low"], values["high"]
    for name in PRICES:
        if values[name] <= 0:
            wrong.add(line, msg("{label}是 {value}，价格要大于 0", label=LABELS[name], value=cells[names[name]]))
            return None
    if values["volume"] < 0:
        wrong.add(line, msg("成交量是负数"))
    elif high < low:
        wrong.add(line, msg("最高价 {high} 低于最低价 {low}", high=f"{high:g}", low=f"{low:g}"))
    else:
        for name in ("open", "close"):
            if not low * (1 - 1e-9) <= values[name] <= high * (1 + 1e-9):
                wrong.add(line, msg("{label} {value} 不在最低价 {low} 和最高价 {high} 之间", label=LABELS[name], value=f"{values[name]:g}", low=f"{low:g}",
                                    high=f"{high:g}"))
                break
    if lots:
        values["volume"] *= 100
    return values if len(wrong.errors) == before else None


def _day(line: int, text: str, wrong: _Mistakes, today: Optional[date]) -> Optional[pd.Timestamp]:
    found = _DATE.fullmatch(text)
    try:
        if found is None:
            raise ValueError
        year, _, month, day, *others = found.groups()
        month, day = (month, day) if month else others[:2] if others[0] else others[2:]
        when = date(int(year), int(month), int(day))
    except ValueError:
        wrong.add(line, msg("日期 {text} 看不懂，请写成 2024-01-31 这样", text=text[:20] or msg("（空）")))
        return None
    if when.weekday() > 4:
        wrong.add(line, msg("{day} 是{weekday}，没有交易；看看日期是不是差了一天", day=when.isoformat(), weekday=_WEEKDAYS[when.weekday() - 5]))
        return None
    if today is not None and when > today:
        wrong.add(line, msg("{day} 还没有到", day=when.isoformat()))
        return None
    return pd.Timestamp(when)


def _number(line: int, name: str, text: str, wrong: _Mistakes, needed: bool) -> float:
    """NaN for a figure that may be missing."""
    plain = text.replace(",", "").rstrip("%")
    if plain.lower() in ("", "-", "--", "nan", "null", "none", "n/a"):
        if needed:
            wrong.add(line, msg("没有{label}", label=LABELS[name]))
        return float("nan")
    try:
        value = float(plain)
        if value in (float("inf"), float("-inf")):
            raise ValueError
        return value
    except ValueError:
        wrong.add(line, msg("{label} {text} 不是数字", label=LABELS[name], text=text[:20]))
        return float("nan")


def _twice(bars: Sequence[Tuple[int, Dict[str, Any]]], wrong: _Mistakes) -> None:
    if len({bar["date"] for _, bar in bars}) * 2 <= len(bars) and len(bars) > 2:
        raise CsvRefused(msg("同一天有很多行，像是分钟行情；这里只收日线，一天一行。"))
    seen: Dict[Any, int] = {}
    for line, bar in bars:
        if bar["date"] in seen:
            wrong.add(line, msg("{day} 重复了，第 {other} 行已经有这一天", day=bar["date"].strftime("%Y-%m-%d"), other=seen[bar["date"]]))
        seen.setdefault(bar["date"], line)


def _off(bars: Sequence[Dict[str, Any]]) -> Optional[float]:
    """How many times too small the volumes are by the turnover: 100, 0.01, or None when they fit or there is no turnover to tell."""
    ratios = sorted(bar["amount"] / bar["volume"] / bar["close"] for bar in bars if bar.get("amount") and bar["amount"] > 0 and bar["volume"] > 0)
    if len(ratios) < max(len(bars) // 2, 1):
        return None
    middle = ratios[len(ratios) // 2]
    return 100 if 50 < middle < 200 else 0.01 if 0.005 < middle < 0.02 else None


def _units(bars: Sequence[Dict[str, Any]], lots: bool) -> None:
    """Refuse volumes that the turnover contradicts by a factor of a hundred: lots that were called shares, or the other way round."""
    off = _off(bars)
    if off == 100:
        raise CsvRefused(msg("成交量像是按“手”写的：成交额除以成交量大约是价格的 100 倍。请换算成股数，或者把列名写成 成交量(手)。"))
    if off == 0.01:
        raise CsvRefused(msg("成交量大了 100 倍：成交额除以成交量只有价格的百分之一。请写成股数。") if not lots else
                         msg("成交量这一列看起来已经是股数，不是手数。请把列名写成 成交量。"))


def contradiction(stored: pd.DataFrame, new: pd.DataFrame) -> Optional[str]:
    """Why a file must not be written over what is stored under the same adjustment: its closes are others on many of the common days, so
    one of the two is adjusted or belongs to another stock. None when they agree, or differ here and there as corrections do."""
    pairs = pd.concat([stored["close"], new["close"]], axis=1, keys=("ours", "theirs")).dropna()
    apart = pairs[(pairs["ours"] - pairs["theirs"]).abs() > pairs["ours"].abs() * 0.001 + 0.0111]              # a cent here and there is rounding
    if len(apart) < 3 or len(apart) <= 0.05 * len(pairs):
        return None
    day = apart.index[-1]
    return msg("和已经存的行情对不上：两边都有的 {common} 天里，{count} 天的收盘价不一样，例如 {day} 文件里是 {theirs}，已存的是 {ours}。"
               "先看看代码和复权方式选得对不对；要换成这份文件，就先删除已存的行情，再导入。", common=len(pairs), count=len(apart),
               day=day.strftime("%Y-%m-%d"), theirs=f"{apart['theirs'].iloc[-1]:g}", ours=f"{apart['ours'].iloc[-1]:g}")
