"""标的代码解析: 把用户输入的各种写法统一成一个规范键 ``EXCH:CODE``.

回测的缓存、下载路由和运行记录都按规范键识别标的. 规范键与项目账本的
``EXCH:CODE`` 写法一致 (解析交易所前缀用 ``core.market.instruments``), 只有
两处不同:

* 美股统一写成 ``US:CODE``. 美股代码在各交易所之间唯一, 账本里的
  ``NASDAQ:AAPL`` / ``NYSE:KO`` 与裸代码 ``AAPL`` 指向同一份缓存.
* 场内 ETF 归在所属交易所下 (``ETF:510300`` -> ``SHA:510300``), ``kind`` 为 ``etf``.

接受的写法::

    A 股     SHA:600519  600519  600519.SH  600519.SS  SH600519  (深市同理 SHE/SZ)
    ETF      ETF:510300  510300  SHA:510300  159915.SZ
    指数     IDX:000300  IDX:399001  IDX:HSI  IDX:SPX  ^GSPC (仅限已收录指数)
    港股     HKG:00700  HKG:700  0700.HK  00700  700  5  (1 到 5 位数字都当作港股, 规范为 5 位代码)
    美股     AAPL  AAPL.US  NASDAQ:AAPL  NYSE:BRK.B  BRK-B

名称 (腾讯、茅台) 由 ``data/find.py`` 找代码.

裸 6 位代码按代码段判断为股票或 ETF, 绝不当作指数 (``000001`` 是深市平安银行,
上证指数要写 ``IDX:000001``). 上交所 000 段、深交所 399 段只有指数, 写成
``SHA:000001`` / ``000001.SH`` / ``399001`` 会报错并提示 ``IDX:`` 写法, 不猜.

已知限制: 北交所、B 股、LOF 与封闭式基金暂不支持; 港股、美股的 ETF 不单独识别
(``kind`` 为 ``stock``, 行情接口相同).

``legacy_keys`` 是旧版本可能写入缓存的键 (旧版按用户原样输入存储), 读取时作为
规范键的别名, 旧缓存因此继续可用.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Tuple

from core.market.instruments import INDICES, InstrumentError, parse as parse_instrument
from core.texts import msg

STOCK, ETF, INDEX = "stock", "etf", "index"

PROVIDER_A_STOCK = "akshare.stock_zh_a_hist"
PROVIDER_TENCENT = "tencent.newfqkline"
PROVIDER_ETF = "akshare.fund_etf_hist_em"
PROVIDER_A_INDEX = "akshare.index_zh_a_hist"
PROVIDER_HK = "akshare.stock_hk_hist"
PROVIDER_YAHOO = "yfinance"
PROVIDER_SINA_US = "sina.us_daily"
PROVIDER_CSI = "csindex.perf"

#: Total return indices to compare a run with: {code: (name, market, currency, provider, provider's symbol)}. They have a close
#: only and no quote, so they are not in ``core.market.instruments.INDICES`` and no search offers them.
BENCHMARK_SERIES = {
    "H00300": (msg("沪深300全收益"), "CN", "CNY", PROVIDER_CSI, "H00300"),
    "SPXTR": (msg("标普500全收益"), "US", "USD", PROVIDER_YAHOO, "^SP500TR"),
}

#: The indices of Hong Kong and the US: who has their daily bars, by which symbol, in the order they are asked. Tencent has the S&P 500 from
#: 1985 and the Hang Seng from 1989; of the other two of the US it has less than Sina, which begins in 2004.
ABROAD = {
    "SPX": ((PROVIDER_TENCENT, "us.INX"), (PROVIDER_SINA_US, ".INX")), "IXIC": ((PROVIDER_SINA_US, ".IXIC"), (PROVIDER_TENCENT, "us.IXIC")),
    "DJIA": ((PROVIDER_SINA_US, ".DJI"), (PROVIDER_TENCENT, "us.DJI")), "HSI": ((PROVIDER_TENCENT, "hkHSI"),),
    "HSTECH": ((PROVIDER_TENCENT, "hkHSTECH"),),
}

#: Of these no source the program may ask has the closes: they are refused like an index nobody knows. The name stays, for older records.
WITHOUT_SOURCE = frozenset({"SPXTR"})

EXAMPLES = msg("00700、600519、AAPL")

# Prefix spellings accepted for each canonical exchange.
_PREFIXES = {
    "SHA": "SHA", "SH": "SHA", "SSE": "SHA",
    "SHE": "SHE", "SZ": "SHE", "SZSE": "SHE",
    "HKG": "HKG", "HK": "HKG", "HKEX": "HKG",
    "US": "US", "NASDAQ": "US", "NYSE": "US", "AMEX": "US",
    "ETF": "ETF", "IDX": "IDX",
}

# A-share code ranges: (prefixes, exchange, kind). Checked in order.
_CN_RANGES = (
    (("600", "601", "603", "605", "688", "689"), "SHA", STOCK),
    (("000", "001", "002", "003", "300", "301", "302"), "SHE", STOCK),
    (("51", "520", "526", "530", "551", "56", "58"), "SHA", ETF),
    (("158", "159"), "SHE", ETF),
)

_YAHOO_INDICES = {row[3]: code for code, row in INDICES.items() if row[3].startswith("^")}

_US_CODE = re.compile(r"[A-Z][A-Z0-9]{0,9}(?:[.\-][A-Z])?")


class SymbolError(ValueError):
    """The text is not a symbol the backtest data layer can route."""


@dataclass(frozen=True)
class Symbol:
    ticker: str            # 规范键, 也是新写入缓存的 symbol: SHA:600519 / HKG:00700 / US:AAPL / IDX:000300
    exchange: str          # SHA, SHE, HKG, US or IDX
    code: str
    market: str            # CN, HK or US
    kind: str              # stock, etf or index
    currency: str
    provider: str          # PROVIDER_* : 下载时调用的接口
    provider_symbol: str   # 传给该接口的代码: 600519 / 510300 / 000300 / 00700 / AAPL / ^GSPC
    legacy_keys: Tuple[str, ...] = ()

    @property
    def store_keys(self) -> Tuple[str, ...]:
        """Keys to look up in the cache, canonical first."""
        return (self.ticker,) + self.legacy_keys

    @property
    def adjustable(self) -> bool:
        """Indices have no corporate actions: qfq/hfq do not apply."""
        return self.kind != INDEX


def is_benchmark(symbol) -> bool:
    """A total return index of BENCHMARK_SERIES, by its ``Symbol`` or ticker."""
    ticker = symbol.ticker if isinstance(symbol, Symbol) else str(symbol).strip().upper()
    return ticker.startswith("IDX:") and ticker[4:] in BENCHMARK_SERIES


def benchmark_name(ticker: str) -> str:
    """What to call a total return index: 沪深300全收益."""
    return BENCHMARK_SERIES[ticker.split(":", 1)[1]][0]


def resolve(text) -> Symbol:
    """Resolve any accepted form to a ``Symbol``; raise ``SymbolError`` otherwise."""
    if isinstance(text, Symbol):
        return text
    if not isinstance(text, str):
        raise SymbolError(msg("代码要写成文字，例如 {examples}。", examples=EXAMPLES))
    raw = text.strip().upper().replace("：", ":")
    if not raw:
        raise SymbolError(msg("还没有填代码。写全代码，例如 {examples}。", examples=EXAMPLES))

    if ":" in raw:
        prefix, code = (part.strip() for part in raw.split(":", 1))
        exchange = _PREFIXES.get(prefix)
        if exchange is None:
            raise SymbolError(unknown(text))
        if exchange == "IDX":
            return _index(code, text)
        if exchange == "ETF":
            return _cn_etf(code, text)
        if exchange in ("SHA", "SHE"):
            return _cn(code, exchange, text)
        if exchange == "HKG":
            return _hk(code, text)
        return _us(code, text)

    if raw.startswith("^"):
        if raw == BENCHMARK_SERIES["SPXTR"][4]:
            return _index("SPXTR", text)
        if raw in _YAHOO_INDICES:
            return _index(_YAHOO_INDICES[raw], text)
        raise SymbolError(msg("没有收录指数 {text}。可以用：{codes}。", text=_said(text),
                              codes=msg("、").join(f"IDX:{c}" for c in INDICES)))
    match = re.fullmatch(r"(\d{6})\.(SH|SS|SZ)", raw)
    if match:
        return _cn(match.group(1), "SHE" if match.group(2) == "SZ" else "SHA", text)
    match = re.fullmatch(r"(SH|SZ)(\d{6})", raw)
    if match:
        return _cn(match.group(2), "SHE" if match.group(1) == "SZ" else "SHA", text)
    match = re.fullmatch(r"(\d{1,5})\.HK", raw)
    if match:
        return _hk(match.group(1), text)
    if raw.endswith(".US"):
        return _us(raw[:-3], text)
    if re.fullmatch(r"\d{6}", raw):
        return _cn(raw, None, text)
    if re.fullmatch(r"\d{1,5}", raw):
        return _hk(raw, text)
    if re.fullmatch(r"[A-Z][A-Z0-9]*\.[A-Z]{2,}", raw):
        raise SymbolError(msg("{text} 所在的市场还不能回测。可以用 A 股、港股和美股，例如 {examples}。", text=_said(text), examples=EXAMPLES))
    if _US_CODE.fullmatch(raw):
        return _us(raw, text)
    raise SymbolError(unknown(text))


def _said(text) -> str:
    """What was typed, short enough for a sentence."""
    text = " ".join(str(text).split())
    return text if len(text) <= 20 else text[:19] + "…"


def unknown(text) -> str:
    """没有认出 7x：写全代码，例如 00700、600519、AAPL。"""
    return msg("没有认出 {text}。写全代码，例如 {examples}。", text=_said(text), examples=EXAMPLES)


def _cn_range(code: str):
    for prefixes, exchange, kind in _CN_RANGES:
        if code.startswith(prefixes):
            return exchange, kind
    return None


def _cn_reject(code: str, exchange, text) -> None:
    """Raise the most helpful error for a 6-digit code outside the supported ranges."""
    if (exchange in (None, "SHE") and code.startswith("399")) or (exchange == "SHA" and code.startswith("000")):
        if exchange is None or code.startswith("399"):
            raise SymbolError(msg("{text} 是指数，不能买卖。可以回测跟踪它的 ETF，例如 510300。", text=_said(text)))
        raise SymbolError(msg("{text} 是上海的指数，不能买卖。要深圳的股票，直接写 {code}。", text=_said(text), code=code))
    if code.startswith(("4", "8", "92")):
        raise SymbolError(msg("{text} 是北交所的，还不能回测。", text=_said(text)))
    if code.startswith(("900", "200")):
        raise SymbolError(msg("{text} 是 B 股，还不能回测。", text=_said(text)))
    if code.startswith(("16", "18", "50", "52")):
        raise SymbolError(msg("{text} 是 LOF 或封闭式基金，还不能回测。场内 ETF 可以，例如 510300。", text=_said(text)))
    raise SymbolError(unknown(text))


def _cn(code: str, exchange, text) -> Symbol:
    if not re.fullmatch(r"\d{6}", code):
        raise SymbolError(msg("A 股代码是 6 位数字，{text} 不是。例如 600519。", text=_said(text)))
    found = _cn_range(code)
    if found is None or (exchange == "SHA" and code.startswith("000")):
        _cn_reject(code, exchange, text)
    actual, kind = found
    if exchange is not None and exchange != actual:
        names = {"SHA": msg("上交所"), "SHE": msg("深交所")}
        raise SymbolError(msg("{code} 是{market}的代码。直接写 {code} 就行，不用写交易所。", code=code, market=names[actual]))
    return _cn_symbol(actual, code, kind)


def _cn_etf(code: str, text) -> Symbol:
    found = _cn_range(code) if re.fullmatch(r"\d{6}", code) else None
    if found is None or found[1] != ETF:
        raise SymbolError(msg("{text} 不是场内 ETF 的代码。例如 510300、159915。", text=_said(text)))
    return _cn_symbol(found[0], code, ETF)


def _cn_symbol(exchange: str, code: str, kind: str) -> Symbol:
    ticker = f"{exchange}:{code}"
    parse_instrument(ticker)  # the project's canonical parser must accept it
    suffixes = (".SH", ".SS") if exchange == "SHA" else (".SZ",)
    short = "SH" if exchange == "SHA" else "SZ"
    legacy = [code] + [code + s for s in suffixes] + [short + code, f"{short}:{code}"]
    if kind == ETF:
        legacy.append(f"ETF:{code}")
    provider = PROVIDER_ETF if kind == ETF else PROVIDER_A_STOCK
    return Symbol(ticker, exchange, code, "CN", kind, "CNY", provider, code, _unique(ticker, legacy))


def _index(code: str, text) -> Symbol:
    if code in WITHOUT_SOURCE:
        raise SymbolError(msg("{name}（{text}）没有允许程序查询的来源，不能用。可以用不含分红的 IDX:SPX，或者直接回测标普500的基金 SPY。",
                              name=BENCHMARK_SERIES[code][0], text=f"IDX:{code}"))
    if code in BENCHMARK_SERIES:
        _, market, currency, provider, theirs = BENCHMARK_SERIES[code]
        return Symbol(f"IDX:{code}", "IDX", code, market, INDEX, currency, provider, theirs)
    try:
        instrument = parse_instrument(f"IDX:{code}")
    except InstrumentError:
        raise SymbolError(msg("没有收录指数 {text}。可以用：{codes}。", text=_said(text),
                              codes=msg("、").join(f"IDX:{c}" for c in INDICES))) from None
    if instrument.market == "CN":
        provider, provider_symbol, legacy = PROVIDER_A_INDEX, instrument.code, []
    else:
        (provider, provider_symbol), legacy = ABROAD[instrument.code][0], [instrument.yahoo_symbol]
    return Symbol(instrument.ticker, "IDX", instrument.code, instrument.market, INDEX,
                  instrument.currency, provider, provider_symbol, _unique(instrument.ticker, legacy))


def _hk(code: str, text) -> Symbol:
    if not re.fullmatch(r"\d{1,5}", code) or int(code) == 0:
        raise SymbolError(msg("港股代码是 1 到 5 位数字，{text} 不是。例如 00700。", text=_said(text)))
    number = int(code)
    five, four, plain = f"{number:05d}", f"{number:04d}", str(number)
    ticker = f"HKG:{five}"
    parse_instrument(ticker)
    legacy = [f"{four}.HK", f"{five}.HK", f"{plain}.HK", five, four,
              f"HKG:{four}", f"HKG:{plain}", f"HK:{five}"]
    return Symbol(ticker, "HKG", five, "HK", STOCK, "HKD", PROVIDER_HK, five, _unique(ticker, legacy))


def _us(code: str, text) -> Symbol:
    code = code.strip().replace("-", ".")
    if not _US_CODE.fullmatch(code):
        raise SymbolError(msg("没有认出美股 {text}。例如 AAPL、BRK.B。", text=_said(text)))
    parse_instrument(f"NASDAQ:{code}")
    ticker = f"US:{code}"
    yahoo = code.replace(".", "-")
    legacy = [code, yahoo, f"{code}.US", f"NASDAQ:{code}", f"NYSE:{code}", f"AMEX:{code}"]
    return Symbol(ticker, "US", code, "US", STOCK, "USD", PROVIDER_YAHOO, yahoo, _unique(ticker, legacy))


def _unique(ticker: str, keys) -> Tuple[str, ...]:
    seen, out = {ticker}, []
    for key in keys:
        if key not in seen:
            seen.add(key)
            out.append(key)
    return tuple(out)
